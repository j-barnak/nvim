-- The docs language server: an in-process LSP server (no binary, no
-- process) that answers from the :Docs symbol indexes, for the owner's own
-- code. Hover kmalloc in a driver, MachineState in QEMU code, cs_disasm,
-- asyncio.TaskGroup, std::vector, Vec::push ... and get the :Docs entry; the
-- definition opens the :Docs page at the line that documents it.
--
-- Safety, because it shares buffers with the real servers:
--   * OFF on every start. `:DocsLsp on|off|status` (the stub is in
--     config/init.lua; nothing here loads at startup).
--   * Attaches only to c, cpp, rust, python, sh/bash, make and asm buffers that
--     are real files (buftype ""), never to a :Docs page (docs://, nofile),
--     a :Src source tree (stdpath("data")/src), the docs library itself
--     (stdpath("data")/docs, Resources/docs) or anything under stdpath("cache").
--   * Its server advertises hover, definition and workspace symbols only: no
--     diagnostics, formatting, completion, code actions, rename, semantic
--     tokens, inlay hints, text sync. On the client side those three are
--     masked as soon as it initialises (on_init), so vim.lsp.buf.hover() /
--     definition() / workspace_symbol(), the default tagfunc/K, fzf-lua's LSP
--     pickers and every other plugin that asks "who supports X" never see it:
--     the owner's gd and <leader>k stay with the real servers, exactly as with
--     docs off. config/lsp.lua's LspAttach also skips this client by name, so
--     none of the owner's LSP keys are bound on its behalf.
--   * It is reached through its own buffer-local keys only, set when it
--     attaches and removed when it detaches:
--       <leader>dk   docs hover (a float rendered like the :Docs preview)
--       <leader>dd   open the :Docs page at the symbol (docs definition)
--
-- The index. The :DocsSymbol list cache (stdpath("cache")/docs-files/
-- symbols.tsv, ~600k rows, every built site, the frozen sets, the man pages)
-- plus the header API sets that list does not carry (capstone, libbpf,
-- unicorn, keystone, xen, edk2: <data>/<name>/<ver>/api/symbols.tsv, newest
-- version) are turned once, in a child nvim in the background, into a sorted
-- key file (stdpath("cache")/docs-ls/keys.tsv): one line per exact name and
-- per qualified suffix (std::vec::Vec::push -> Vec::push, push), with the set,
-- kind and the byte offset of the full row. A lookup is a binary search over
-- that file with a handful of seeks (no table of 600k names in memory, nothing
-- per keystroke), then one seek per row it shows. Rows are verified against
-- their offsets, and a changed source cache rebuilds the key file in the
-- background.
local M = {}
-- one row, never "Press ENTER" (lua/config/docs/msg.lua)
local notify = require("config.docs.msg").notify

local uv = vim.uv
local CACHE = vim.fn.stdpath("cache") .. "/docs-ls"
local KEYS = CACHE .. "/keys.tsv"
local EXTRA = CACHE .. "/extra.tsv"
local META = CACHE .. "/meta.json"
local SYMS = vim.fn.stdpath("cache") .. "/docs-files/symbols.tsv"
local NAME = "docs"

M.FILETYPES = { c = true, cpp = true, rust = true, python = true, sh = true, bash = true, make = true, asm = true }

-- ── where it never attaches ───────────────────────────────────────────────
local function norm(p)
	return p and p ~= "" and vim.fs.normalize(p) or nil
end
local function excluded_roots()
	local roots = {
		vim.fn.stdpath("data"), -- the docs library (data/docs) and :Src trees (data/src)
		vim.fn.stdpath("cache"),
		vim.fn.stdpath("config") .. "/Resources/docs",
		norm(vim.env.NVIM_DOCS_DATA),
		norm(vim.env.NVIM_DOCS_FROZEN),
	}
	local out = {}
	for _, r in pairs(roots) do
		if r then
			out[#out + 1] = r
			local real = uv.fs_realpath(r)
			if real and real ~= r then
				out[#out + 1] = real
			end
		end
	end
	return out
end

-- Why `buf` gets no docs client (nil when it may have one).
function M.refuse(buf)
	if not vim.api.nvim_buf_is_valid(buf) then
		return "invalid buffer"
	end
	if not M.FILETYPES[vim.bo[buf].filetype] then
		return "filetype"
	end
	if vim.bo[buf].buftype ~= "" then
		return "not a file buffer"
	end
	local name = vim.api.nvim_buf_get_name(buf)
	if name:match("^%a[%w+.-]*://") then
		return "not a file (" .. name:match("^[^:]+") .. "://)"
	end
	if vim.b[buf].docs_src or vim.b[buf].docs_dir then
		return ":Docs page"
	end
	if name ~= "" then
		local paths = { vim.fs.normalize(name) }
		local real = uv.fs_realpath(name)
		if real then
			paths[2] = real
		end
		for _, root in ipairs(excluded_roots()) do
			for _, p in ipairs(paths) do
				if p == root or p:sub(1, #root + 1) == root .. "/" then
					return "inside " .. root
				end
			end
		end
	end
	return nil
end

-- A cached row's path: "@D/..." (the data root) and "@F/..." (the frozen
-- root) are search.lua's short forms (M._long_path); the roots are the ones
-- docs.lua uses, NVIM_DOCS_DATA / NVIM_DOCS_FROZEN included.
local function long_path(p)
	local D = package.loaded["config.docs"]
	if type(D) == "table" and D._long_path then
		return D._long_path(p)
	end
	if p:sub(1, 3) == "@D/" then
		return (norm(vim.env.NVIM_DOCS_DATA) or (vim.fn.stdpath("data") .. "/docs")) .. "/" .. p:sub(4)
	elseif p:sub(1, 3) == "@F/" then
		return (norm(vim.env.NVIM_DOCS_FROZEN) or (vim.fn.stdpath("config") .. "/Resources/docs")) .. "/" .. p:sub(4)
	end
	return p
end
M._long_path = long_path

-- ── the key file ──────────────────────────────────────────────────────────
-- keys.tsv line: key, e|s (exact name / qualified suffix; a|b the same for
-- a name repaired from the page, below), g|x (the row is in the symbol list
-- cache / in extra.tsv), byte offset of the row, set, kind, length of the
-- row's name, 1 for a generated api/ header page, length of the name keyed.
-- pydoc's rendered pages' symbol file (:DocsPython): its own stamp, so a
-- newly rendered module reaches the key file without a :DocsSymbol rebuild
function M._pydoc_stamp()
	local root = (vim.env.NVIM_DOCS_DATA and vim.env.NVIM_DOCS_DATA ~= "") and vim.fs.normalize(vim.env.NVIM_DOCS_DATA)
		or (vim.fn.stdpath("data") .. "/docs")
	local out = {}
	for _, f in ipairs({ "/.webcache/local/symbols.tsv", "/.webcache/local/pydoc-names/list.tsv" }) do
		local st = uv.fs_stat(root .. f)
		out[#out + 1] = st and (st.mtime.sec .. "." .. st.mtime.nsec .. ":" .. st.size) or ""
	end
	return table.concat(out, ";")
end

local function file_stamp(path)
	local st = uv.fs_stat(path)
	return st and (st.mtime.sec .. "." .. st.size) or nil
end

local function read_meta()
	local f = io.open(META, "r")
	if not f then
		return nil
	end
	local s = f:read("*a")
	f:close()
	local ok, t = pcall(vim.json.decode, s)
	return ok and t or nil
end

-- Byte-wise compare (keys.tsv is sorted with LC_ALL=C sort).
local function less(a, b)
	local n = math.min(#a, #b)
	for i = 1, n do
		local x, y = a:byte(i), b:byte(i)
		if x ~= y then
			return x < y
		end
	end
	return #a < #b
end

-- The first line starting at or after byte `pos`, and where it starts.
local function line_at(f, pos, size)
	if pos >= size then
		return nil, size
	end
	if pos > 0 then
		f:seek("set", pos - 1)
		f:read("*l") -- the rest of the line `pos` falls in (empty at a line start)
	else
		f:seek("set", 0)
	end
	local start = f:seek("cur")
	return f:read("*l"), start
end

-- Every key line whose key equals `key` (or, with `prefix`, starts with it),
-- at most `limit` of them.
local function scan(key, prefix, limit)
	local f = io.open(KEYS, "rb")
	if not f then
		return {}
	end
	local size = f:seek("end")
	local lo, hi = 0, size
	while lo < hi do
		local mid = math.floor((lo + hi) / 2)
		local ln, start = line_at(f, mid, size)
		local k = ln and ln:match("^[^\t]*")
		if not k or not less(k, key) then
			hi = mid
		else
			lo = start + #ln + 1
		end
	end
	local out = {}
	local ln = line_at(f, lo, size)
	while ln and #out < limit do
		local k = ln:match("^[^\t]*")
		if k == key or (prefix and k:sub(1, #key) == key) then
			out[#out + 1] = ln
		else
			break
		end
		ln = f:read("*l")
	end
	f:close()
	return out
end

local function parse_key(ln)
	local k, tag, src, off, set, kind, nlen, api, flen =
		ln:match("^([^\t]*)\t(%a)\t(%a)\t(%d+)\t([^\t]*)\t([^\t]*)\t(%d+)\t(%d)\t(%d+)")
	if not k then
		return nil
	end
	return {
		key = k, exact = tag == "e" or tag == "a", alias = tag == "a" or tag == "b", src = src, off = tonumber(off),
		set = set, kind = kind, nlen = tonumber(nlen), api = api == "1", flen = tonumber(flen),
	}
end

-- The full :DocsSymbol row a key points at (nil when the cache moved on).
local function read_row(e)
	local path = e.src == "x" and EXTRA or SYMS
	local f = io.open(path, "rb")
	if not f then
		return nil
	end
	f:seek("set", e.off)
	local ln = f:read("*l")
	f:close()
	local name = ln and ln:match("^[^\t]*")
	if not name or #name ~= e.nlen or (not e.alias and name:sub(-#e.key) ~= e.key) then
		M._stale = true
		return nil
	end
	return ln
end

-- ── building the key file (runs in a child nvim: M._build_index) ─────────
-- Qualified suffixes of a name: std::vec::Vec::push -> vec::Vec::push,
-- Vec::push, push; asyncio.TaskGroup -> TaskGroup.
local function suffixes(name)
	local out = {}
	if name:find("[%s(]") or #name > 160 then
		return out
	end
	local i = 1
	while true do
		local a, b = name:find("::", i, true)
		local c = name:find(".", i, true)
		local s
		if a and (not c or a < c) then
			s = b + 1
		elseif c then
			s = c + 1
		else
			break
		end
		if s <= #name then
			out[#out + 1] = name:sub(s)
		end
		i = s
	end
	return out
end
M._suffixes = suffixes

function M._build_index()
	local D = require("config.docs")
	vim.fn.mkdir(CACHE, "p")
	if vim.fn.filereadable(SYMS) ~= 1 then
		D._symbol_cache_build()
	end
	local newest, versions = {}, D._list_versions()
	for _, v in ipairs(versions) do
		if newest[v.prov] == nil then
			newest[v.prov] = v.ver -- listed newest first
		end
	end
	-- frozen sets kept one per release (gdb-python-18.1, -17.1): the newest
	newest["gdb-python"] = D._gdbpy and D._gdbpy.versions()[1] or nil
	local keys = assert(io.open(KEYS .. ".unsorted", "wb"))
	local function emit(name, src, off, set, kind, api, alias, nlen)
		local tail = "\t" .. src .. "\t" .. off .. "\t" .. set .. "\t" .. kind .. "\t" .. (nlen or #name) .. "\t"
			.. (api and "1" or "0") .. "\t" .. #name .. "\n"
		keys:write(name, alias and "\ta" or "\te", tail)
		-- (no suffixes of a name cut inside its template arguments)
		for _, s in ipairs(name:find("[<>]") and {} or suffixes(name)) do
			keys:write(s, alias and "\tb" or "\ts", tail)
		end
	end
	-- cppreference's index splits a title at its comma, so
	-- `std::vector<T,Allocator>::push_back` is listed as `Allocator>::push_back`
	-- (and `std::vector<T`). Such a row is also keyed by its page's own title,
	-- template arguments dropped: std::vector::push_back, push_back.
	local function page_alias(name, path)
		if not (name:find(">", 1, true) or name:find("<", 1, true)) then
			return nil
		end
		local pf = io.open(path, "r")
		local head = pf and pf:read("*l")
		if pf then
			pf:close()
		end
		local t = head and head:match("^#%s+`?([^`]+)`?%s*$")
		if not t then
			return nil
		end
		local prev
		repeat
			prev, t = t, t:gsub("%b<>", "")
		until t == prev
		t = vim.trim(t)
		return (t ~= "" and t ~= name and not t:find("[%s<>,]")) and t or nil
	end
	local function clean(x)
		return (tostring(x or ""):gsub("[\t\n]", " "))
	end
	-- 1. the header API sets the :DocsSymbol list leaves out, as rows of the
	-- same shape (name, "  (kind)  [set ver] page", then file_row's fields)
	local extra = assert(io.open(EXTRA .. ".tmp", "wb"))
	local xoff = 0
	for _, v in ipairs(versions) do
		local symf = v.dir .. "/api/symbols.tsv"
		if v.ver == newest[v.prov] and vim.fn.filereadable(symf) == 1
			and not vim.tbl_contains(D._version_symbol_files(v.prov, v.dir), symf) then
			for ln in io.lines(symf) do
				local sym, kind, rel, lnum = ln:match("^([^\t]+)\t([^\t]*)\t([^\t]+)\t(%d+)$")
				if sym and kind ~= "c:functionParam" and not rel:match("^https?://") then
					local row = table.concat({
						clean(sym), clean(string.format("  (%s)  [%s %s] api/%s", kind, v.prov, v.ver, rel)), "f",
						clean(v.dir .. "/api/" .. rel), lnum, "1", "", "", clean(sym), "1", "l", "", "", "", "", "",
					}, "\t") .. "\n"
					emit(sym, "x", xoff, v.prov, kind, true)
					extra:write(row)
					xoff = xoff + #row
				end
			end
		end
	end
	-- 1b. the names on pydoc's rendered pages, at their lines (first: an equal
	-- name of the name index below ranks after them)
	local psym = D._fly_symbol_index and D._fly_symbol_index(nil)
	if psym then
		local reg = D._rendered()
		for ln in io.lines(psym) do
			local sym, kind, rel, lnum = ln:match("^([^\t]+)\t([^\t]*)\t([^\t]+)\t(%d+)$")
			local m = sym and reg[rel:sub(1, -5)]
			if m then
				local row = table.concat({
					clean(sym), clean(string.format("  (%s)  [pydoc] %s", kind, m.title)), "r",
					clean(vim.fs.dirname(psym) .. "/" .. rel), lnum, "1", "pydoc", clean(m.title), clean(sym), "1", "l",
					"", "", "", "markdown", "",
				}, "\t") .. "\n"
				emit(sym, "x", xoff, "pydoc", kind, false)
				extra:write(row)
				xoff = xoff + #row
			end
		end
	end
	-- 1c. pydoc's name index: every name of every installed Python package
	-- (rows already in this form; opening one renders its page at the name)
	local plist = D._pydoc_names_dir and (D._pydoc_names_dir .. "/list.tsv")
	if plist and uv.fs_stat(plist) then
		for ln in io.lines(plist) do
			local name, kind = ln:match("^([^\t]+)\t  %(([^)]*)%)")
			if name then
				local row = ln .. "\n"
				emit(name, "x", xoff, "pydoc", kind, false)
				extra:write(row)
				xoff = xoff + #row
			end
		end
	end
	extra:close()
	-- 2. the :DocsSymbol list itself
	local f = assert(io.open(SYMS, "rb"))
	local off = 0
	for ln in f:lines() do
		local name, rest, kl = ln:match("^([^\t]*)\t([^\t]*)\t(%a)\t")
		if name and name ~= "" and kl ~= "u" then
			local kind = rest:match("%(([^)]*)%)") or ""
			local label = rest:match("%[([^%]]+)%]") or ""
			local set, ver = label:match("^(%S+)%s+(%S+)$")
			set = set or label
			local fam, fver = set:match("^(gdb%-python)%-(%d[%d.]*)$")
			if fam then
				set, ver = fam, fver
			end
			-- one version of a provider: the newest (python lists all five)
			if not (ver and newest[set] and ver ~= newest[set]) then
				local api = rest:match("%] api/") ~= nil
				emit(name, "g", off, set, kind, api)
				local alias = set == "cppreference" and page_alias(name, long_path(ln:match("^[^\t]*\t[^\t]*\t%a\t([^\t]*)") or ""))
				if alias then
					emit(alias, "g", off, set, kind, api, true, #name)
				end
			end
		end
		off = off + #ln + 1
	end
	f:close()
	keys:close()
	local r = vim.system({ "sort", "-t", "\t", "-k1,1", "-s", "-S", "25%", "-T", CACHE, "-o", KEYS .. ".tmp", KEYS .. ".unsorted" },
		{ env = { LC_ALL = "C" }, text = true }):wait()
	os.remove(KEYS .. ".unsorted")
	if r.code ~= 0 then
		error("sort failed: " .. (r.stderr or ""))
	end
	assert(uv.fs_rename(EXTRA .. ".tmp", EXTRA))
	assert(uv.fs_rename(KEYS .. ".tmp", KEYS))
	local mf = assert(io.open(META, "w"))
	mf:write(vim.json.encode({ syms = file_stamp(SYMS), pydoc = M._pydoc_stamp(), built = os.time(), version = 2 }))
	mf:close()
end

-- ── index state in the editor ─────────────────────────────────────────────
local state = { building = false, job = nil }

function M._building()
	return state.building
end

local function index_ready()
	return uv.fs_stat(KEYS) ~= nil and uv.fs_stat(SYMS) ~= nil
end

local function index_fresh()
	local meta = read_meta()
	return meta and meta.version == 2 and meta.syms == file_stamp(SYMS) and uv.fs_stat(KEYS) ~= nil
		and (meta.pydoc or "") == M._pydoc_stamp()
end

-- (Re)build the key file in a child nvim, in the background.
function M.build(on_done)
	if state.building then
		return
	end
	state.building = true
	M._stale = false
	local cfg = vim.fn.stdpath("config")
	local cmd = {
		vim.v.progpath, "--headless", "--clean", "--cmd", "set rtp^=" .. vim.fn.fnameescape(cfg),
		"-c", "lua local ok, e = pcall(require('config.docs_ls')._build_index) if not ok then io.stderr:write(tostring(e)) vim.cmd('cq 1') end",
		"-c", "qa!",
	}
	state.job = vim.system(cmd, { text = true }, function(r)
		vim.schedule(function()
			state.building, state.job = false, nil
			if r.code ~= 0 then
				notify("DocsLsp: index build failed: " .. vim.trim((r.stderr or "") .. (r.stdout or "")), vim.log.levels.WARN)
			end
			if on_done then
				on_done(r.code == 0)
			end
		end)
	end)
end

local function ensure_index()
	if not index_fresh() then
		M.build()
	end
end

-- ── symbol resolution ─────────────────────────────────────────────────────
-- Sets a language reaches for first (the set name is the first word of the
-- row's [set version] label).
local PREF = {
	c = { "linux", "qemu", "libbpf", "ebpf", "glibc", "glibc-malloc", "man", "cppreference", "capstone", "unicorn",
		"keystone", "uefi", "xen", "sqlite-docs", "sqlite", "sdl3", "sdl2", "wdkddi", "gcc-manual" },
	cpp = { "cppreference", "qbdi-docs", "lief-docs", "llvm", "clang", "sfml-docs", "capstone", "unicorn", "keystone",
		"linux", "qemu", "man", "gcc-manual" },
	python = { "python", "pwntools-docs", "angr-docs", "lief-docs", "drgn-docs", "z3py-api", "qbindiff-docs",
		"pyelftools", "volatility", "frida-docs", "miasm-docs", "pydoc", "gdb-python" },
	rust = { "rust-std", "libafl-api", "aya-api", "aya", "crate-docs", "rust", "rust-books" },
	sh = { "man", "systemd", "bashguide", "abs", "docker", "ansible-modules" },
	make = { "makefile-tutorial", "gnu-make", "make", "man" },
	asm = { "gnu-as", "man", "gnu-binutils", "gnu-ld" },
}
PREF.bash = PREF.sh
-- Sets that document one language's API, for rows whose kind does not say.
local FAMILY = {}
for _, s in ipairs({ "python", "pwntools-docs", "angr-docs", "drgn-docs", "z3py-api", "qbindiff-docs", "pyelftools",
	"volatility", "miasm-docs", "angr", "pydoc", "gdb-python" }) do
	FAMILY[s] = "python"
end
for _, s in ipairs({ "rust-std", "libafl-api", "aya-api", "aya", "crate-docs", "rust", "rust-books", "libafl" }) do
	FAMILY[s] = "rust"
end

-- The language a row documents: c, cpp, python, rust, sh, or "any".
local function row_lang(e, name_has_std)
	local k = e.kind
	if k:match("^py:") then
		return "python"
	elseif k:match("^rust:") then
		return "rust"
	elseif k:match("^cpp:") then
		return "cpp"
	elseif k:match("^c:") or k:match("function$") or k:match("struct") then
		return FAMILY[e.set] or "c"
	end
	local sec = k:match("^man (%d)")
	if sec then
		return (sec == "2" or sec == "3") and "c" or (sec == "1" or sec == "8") and "sh" or "any"
	end
	if e.set == "cppreference" then
		return name_has_std and "cpp" or "c"
	end
	return FAMILY[e.set] or "any"
end

-- How well a row of language `rl` serves a buffer of language `bl`
-- (lower is better), or nil when it does not.
local function lang_fit(bl, rl)
	if rl == bl then
		return 0
	end
	if bl == "cpp" and rl == "c" then
		return 1
	end
	if bl == "bash" and rl == "sh" then
		return 0
	end
	if rl == "any" and (bl == "c" or bl == "cpp" or bl == "sh" or bl == "bash" or bl == "make" or bl == "asm") then
		return 2
	end
	if (bl == "make" or bl == "asm") and (rl == "c" or rl == "sh") then
		return 3
	end
	return nil
end

local KIND_RANK = {
	["function"] = 0, method = 0, struct = 0, class = 0, macro = 1, type = 1, enum = 1, module = 1, trait = 1,
	tymethod = 1, data = 2, attribute = 2, property = 2, member = 2, var = 2, exception = 1, enumerator = 2,
}
local function kind_rank(kind)
	local tail = kind:match("[%w]+$") or kind
	return KIND_RANK[tail] or (kind:match("^man") and 1) or 3
end

-- Sets this buffer's own code points at (its #includes / imports / uses),
-- ranked before the language's defaults. Read once per buffer.
local HINTS = {
	c = { { '#%s*include%s*[<"]qemu/', "qemu" }, { '#%s*include%s*"hw/', "qemu" }, { "#%s*include%s*<linux/module%.h>", "linux" },
		{ "#%s*include%s*<capstone/", "capstone" }, { "#%s*include%s*<bpf/", "libbpf" }, { "#%s*include%s*<unicorn/", "unicorn" },
		{ "#%s*include%s*<keystone/", "keystone" }, { "#%s*include%s*<Uefi", "uefi" }, { "#%s*include%s*<sqlite3%.h>", "sqlite-docs" } },
	python = { { "^%s*from%s+pwn", "pwntools-docs" }, { "^%s*import%s+pwn", "pwntools-docs" }, { "^%s*import%s+angr", "angr-docs" },
		{ "^%s*from%s+angr", "angr-docs" }, { "^%s*import%s+lief", "lief-docs" }, { "^%s*from%s+lief", "lief-docs" },
		{ "^%s*import%s+gdb%f[^%w_]", "gdb-python" }, { "^%s*from%s+gdb[%s.]", "gdb-python" },
		{ "^%s*import%s+drgn", "drgn-docs" }, { "^%s*from%s+drgn", "drgn-docs" }, { "^%s*from%s+z3", "z3py-api" },
		{ "^%s*import%s+z3", "z3py-api" }, { "^%s*from%s+elftools", "pyelftools" }, { "^%s*import%s+qbindiff", "qbindiff-docs" } },
	rust = { { "^%s*use%s+libafl", "libafl-api" }, { "^%s*use%s+aya", "aya-api" } },
}
HINTS.cpp = HINTS.c
local hint_memo = {}
local function buffer_prefs(buf, lang)
	local tick = vim.b[buf].changedtick
	local memo = hint_memo[buf]
	if memo and memo.tick == tick then
		return memo.rank
	end
	local first = {}
	if HINTS[lang] then
		for _, l in ipairs(vim.api.nvim_buf_get_lines(buf, 0, math.min(300, vim.api.nvim_buf_line_count(buf)), false)) do
			for _, h in ipairs(HINTS[lang]) do
				if not vim.tbl_contains(first, h[2]) and l:match(h[1]) then
					first[#first + 1] = h[2]
				end
			end
		end
	end
	local rank, n = {}, 0
	for _, s in ipairs(first) do
		n = n + 1
		rank[s] = rank[s] or n
	end
	for _, s in ipairs(PREF[lang] or {}) do
		n = n + 1
		rank[s] = rank[s] or n
	end
	hint_memo[buf] = { tick = tick, rank = rank }
	return rank
end

-- The qualified name under (and up to the end of) the cursor's word, with
-- its byte columns: `asyncio.TaskGroup`, `std::vector`, `Vec::push`.
local WORD = {
	c = "[%w_]", cpp = "[%w_:]", rust = "[%w_:]", python = "[%w_.]", sh = "[%w_%-]", bash = "[%w_%-]",
	make = "[%w_%-.]", asm = "[%w_.]",
}
function M.token(line, col, lang)
	local cls = WORD[lang] or "[%w_]"
	local word = "[%w_]"
	col = col + 1 -- 1-based
	if col > #line or not line:sub(col, col):match(cls) then
		-- just past a word (cursor on the `(` of `foo(`)
		if col > 1 and line:sub(col - 1, col - 1):match(word) then
			col = col - 1
		else
			return nil
		end
	end
	local s, e = col, col
	while s > 1 and line:sub(s - 1, s - 1):match(cls) do
		s = s - 1
	end
	if line:sub(col, col):match(word) then
		while e < #line and line:sub(e + 1, e + 1):match(word) do
			e = e + 1
		end
	end
	local tok = line:sub(s, e)
	-- strip separators left at either end (`::foo`, `foo.`)
	local lead = tok:match("^[:.%-]*")
	tok = tok:sub(#lead + 1):gsub("[:.]+$", "")
	s = s + #lead
	if tok == "" or not tok:match("[%a_]") then
		return nil
	end
	return tok, s - 1, s - 1 + #tok
end

-- The candidate names for a token, most qualified first, each with whether a
-- qualified-suffix match is wanted (C has no namespaces: exact only).
local function candidates(tok, lang)
	local out = { tok }
	if lang == "c" or lang == "sh" or lang == "bash" or lang == "make" or lang == "asm" then
		return out, false
	end
	local rest = tok
	while true do
		local a, b = rest:find("::", 1, true)
		local c = rest:find(".", 1, true)
		local cut
		if a and (not c or a < c) then
			cut = b + 1
		elseif c then
			cut = c + 1
		end
		if not cut or cut > #rest then
			break
		end
		rest = rest:sub(cut)
		out[#out + 1] = rest
	end
	return out, true
end

-- The ranked entries for the symbol `tok` in a buffer of language `lang`:
-- { e = key entry, row = full :DocsSymbol row }..., best first.
-- The type of a method call's receiver, when this buffer says it (Rust:
-- `let mut v: Vec<i32>`, `let v = Vec::new()`, `let v = vec![...]`): the
-- type's last path component, else nil. `s` is the token's 0-based column.
function M.receiver_type(buf, line, s, lang)
	if lang ~= "rust" or s < 2 or line:sub(s, s) ~= "." then
		return nil
	end
	local var = line:sub(1, s - 1):match("([%a_][%w_]*)%s*$")
	if not var or var == "self" then
		return nil
	end
	local n = vim.api.nvim_buf_line_count(buf)
	local lines = vim.api.nvim_buf_get_lines(buf, 0, math.min(n, 2000), false)
	local pv = vim.pesc(var)
	for _, l in ipairs(lines) do
		local t = l:match("let%s+mut%s+" .. pv .. "%s*:%s*&?%s*m?u?t?%s*([%a_][%w_:]*)")
			or l:match("let%s+" .. pv .. "%s*:%s*&?%s*m?u?t?%s*([%a_][%w_:]*)")
			or l:match("let%s+mut%s+" .. pv .. "%s*=%s*([%u][%w_:]*)::")
			or l:match("let%s+" .. pv .. "%s*=%s*([%u][%w_:]*)::")
		if not t and (l:match("let%s+mut%s+" .. pv .. "%s*=%s*vec!") or l:match("let%s+" .. pv .. "%s*=%s*vec!")) then
			t = "Vec"
		end
		if t then
			t = t:gsub("::$", "")
			return t:match("([%w_]+)$")
		end
	end
	return nil
end

function M.resolve(tok, lang, buf, want, recv)
	if not tok or not index_ready() then
		return {}
	end
	want = want or 5
	local rank = buffer_prefs(buf, lang)
	local cands, suffix = candidates(tok, lang)
	for depth, name in ipairs(cands) do
		local pool = {}
		local lines = scan(name, false, 4000)
		for _, ln in ipairs(lines) do
			local e = parse_key(ln)
			if e and (e.exact or suffix) then
				local full_std = e.set == "cppreference" and (not e.exact or name:find("::", 1, true))
				local fit = lang_fit(lang, row_lang(e, full_std))
				if fit then
					e.score = {
						fit, rank[e.set] or 1000, e.exact and 0 or 1, e.api and 1 or 0, kind_rank(e.kind), e.flen, #pool,
					}
					pool[#pool + 1] = e
				end
			end
		end
		if #pool > 0 then
			table.sort(pool, function(a, b)
				for i = 1, #a.score do
					if a.score[i] ~= b.score[i] then
						return a.score[i] < b.score[i]
					end
				end
				return false
			end)
			if recv and depth == 1 and not tok:find("::", 1, true) then
				-- a method on a receiver of known type (v.push with `v: Vec<i32>`):
				-- the rows on that type's own page first (Vec::push, not the
				-- Deref copy on ByteString's page); the order is kept otherwise
				local mine, rest = {}, {}
				for i, e in ipairs(pool) do
					local row = i <= 400 and read_row(e)
					local title = row and row:match("^[^\t]*\t[^\t]*%]%s+([^\t]-)%s*\t")
					if title and (title:match("[%s:]" .. vim.pesc(recv) .. "$") or title == recv) then
						mine[#mine + 1] = e
					else
						rest[#rest + 1] = e
					end
				end
				if #mine > 0 then
					pool = vim.list_extend(mine, rest)
				end
			end
			local out, seen = {}, {}
			for _, e in ipairs(pool) do
				local id = e.src .. e.off
				if not seen[id] then
					seen[id] = true
					local row = read_row(e)
					local at = row and row:match("^[^\t]*\t[^\t]*\t%a\t([^\t]*\t%d+)")
					if row and not seen[at] then
						seen[at or id] = true
						out[#out + 1] = { e = e, row = row, depth = depth }
						if #out >= want then
							break
						end
					end
				end
			end
			if #out > 0 then
				if M._stale and not state.building then
					M.build()
				end
				return out
			end
		end
	end
	if M._stale and not state.building then
		M.build()
	end
	return {}
end

-- ── a row's fields and its page ───────────────────────────────────────────
local function row_fields(row)
	local f = vim.split(row, "\t", { plain = true })
	local rest = f[2] or ""
	return {
		name = f[1], kind = rest:match("%(([^)]*)%)") or "", label = rest:match("%[([^%]]+)%]") or "",
		page = rest:match("%]%s+(.+)$"), kl = f[3], path = f[4] and long_path(f[4]), lnum = tonumber(f[5]) or 1, title = f[8],
	}
end

-- Lines `from`.. of a page (raw text, as stored), read lazily.
local function page_lines(path, from, count)
	local out, title = {}, nil
	local f = path and io.open(path, "r")
	if not f then
		return out, nil
	end
	local i = 0
	for l in f:lines() do
		i = i + 1
		if not title and i <= 40 and l:match("^# ") then
			title = l:gsub("^#%s+", ""):gsub("`", "")
		end
		if i >= from then
			out[#out + 1] = l
			if #out >= count then
				break
			end
		end
	end
	f:close()
	return out, title
end

-- The documenting section's opening: its heading / signature and the first
-- paragraph (with what sits between them: a code block, a parameter list),
-- at most 24 lines.
function M.snippet(lines)
	local out, fence, prose, seen = {}, false, 0, false
	local level = (lines[1] or ""):match("^(#+)%s")
	level = level and #level or nil
	for i, l in ipairs(lines) do
		if i > 1 and not fence then
			local h = l:match("^(#+)%s")
			if h and (not level or #h <= level) then
				break
			end
		end
		out[#out + 1] = l
		if l:match("^%s*```") or l:match("^%s*~~~") then
			fence = not fence
		elseif not fence then
			local t = vim.trim(l)
			if t ~= "" and i > 1 and not t:match("^#") and not t:match("^%*%*") and not t:match("^%- %*%*")
				and not t:match("^%[source%]") and not t:match("^>") then
				prose, seen = prose + #t, true
			elseif t == "" and seen and prose >= 60 then
				break
			end
		end
		if #out >= 24 then
			break
		end
	end
	if fence then
		out[#out + 1] = "```"
	end
	while #out > 0 and vim.trim(out[#out]) == "" do
		out[#out] = nil
	end
	return out
end

-- The hover text for ranked entries: name, kind, set and version, page title,
-- then the opening of the documenting section, as Markdown.
function M.hover_markdown(found)
	local top = row_fields(found[1].row)
	local is_man = top.kind:match("^man") ~= nil
	local body, title = page_lines(top.path, top.lnum, 80)
	local md = {}
	-- a name cut inside its template arguments (`N>::push_back`): the page's own
	local shown = top.name:find("[<>]") and title and title:find(top.name, 1, true) and title or top.name
	-- Several rows can name the same spot (Rust: `std::vec::Vec::push`,
	-- `Vec::push`, `push` all on push's heading): show the most qualified one.
	if shown == top.name then
		for i = 2, #found do
			local r = row_fields(found[i].row)
			if r.path == top.path and r.lnum == top.lnum and #r.name > #shown
				and r.name:sub(-#top.name) == top.name then
				shown = r.name
			end
		end
		-- rustdoc pages are titled "Struct std::vec::Vec": `Vec::push` on that
		-- page is `std::vec::Vec::push`.
		local tpath = (title or top.title or ""):match("^%a[%w ]*%s([%w_]+::[%w_:]+)$")
		local first = shown:match("^([%w_]+)::")
		if tpath and first and tpath:match("::" .. first .. "$") then
			shown = tpath:gsub("[%w_]+$", "") .. shown
		elseif tpath and not shown:find("::", 1, true) and top.kind:match("^rust:")
			and top.kind:match("method$") or (tpath and top.kind:match("^rust:.*field$")) then
			-- the bare member row (`push` on Vec's page): std::vec::Vec::push
			shown = tpath .. "::" .. shown
		end
	end
	md[#md + 1] = string.format("**%s**  `%s`  ·  %s", shown:gsub("%*", "\\*"), top.kind, top.label)
	local where = title or top.title
	if top.page and top.page ~= "" then
		where = (where and where ~= top.name) and (where .. "  ·  " .. top.page) or top.page
	end
	if where and where ~= "" then
		md[#md + 1] = "*" .. where:gsub("%*", "\\*") .. "*"
	end
	local also, seen = {}, { [top.label] = true }
	for i = 2, #found do
		local r = row_fields(found[i].row)
		if not seen[r.label] then
			seen[r.label] = true
			also[#also + 1] = r.label
		end
	end
	if #also > 0 then
		md[#md + 1] = "also in: " .. table.concat(also, ", ")
	end
	md[#md + 1] = ""
	md[#md + 1] = "---"
	md[#md + 1] = ""
	if top.kl == "z" and (not body or #body == 0) then
		md[#md + 1] = "*(its page is made when opened: <leader>dd)*"
	elseif is_man then
		md[#md + 1] = "```man"
		for i = 1, math.min(#body, 24) do
			md[#md + 1] = body[i]
		end
		md[#md + 1] = "```"
	else
		vim.list_extend(md, M.snippet(body))
	end
	return table.concat(md, "\n")
end

-- ── the server ────────────────────────────────────────────────────────────
local CAPABILITIES = {
	positionEncoding = "utf-8",
	textDocumentSync = { openClose = false, change = 0 },
	hoverProvider = true,
	definitionProvider = true,
	workspaceSymbolProvider = true,
}
M.CAPABILITIES = CAPABILITIES

local SYMBOL_KIND = {
	["function"] = 12, method = 6, tymethod = 6, struct = 23, class = 5, exception = 5, macro = 14, constant = 14,
	associatedconstant = 14, enum = 10, enumerator = 22, variant = 22, member = 8, field = 8, attribute = 7, property = 7,
	var = 13, data = 13, type = 26, typedef = 26, associatedtype = 26, module = 2, trait = 11, union = 23, option = 20,
	cmdoption = 20,
}
local function symbol_kind(kind)
	return SYMBOL_KIND[kind:match("[%w]+$") or ""] or 13
end

local function location(row)
	local r = row_fields(row)
	if not r.path or r.path == "" then
		-- a page made when opened (pydoc's name index: kind z): a stand-in
		-- place, which M.definition maps back to the row and opens
		if r.kl == "z" then
			return { uri = "file:///docs-unrendered/" .. vim.fn.sha256(row):sub(1, 16),
				range = { start = { line = 0, character = 0 }, ["end"] = { line = 0, character = 0 } } }
		end
		return nil
	end
	return { uri = vim.uri_from_fname(r.path), range = { start = { line = r.lnum - 1, character = 0 }, ["end"] = { line = r.lnum - 1, character = 0 } } }
end

-- The entries for a textDocument position (buffer, language, token, range).
local function at_position(params)
	local buf = vim.uri_to_bufnr(params.textDocument.uri)
	if not vim.api.nvim_buf_is_loaded(buf) then
		return nil
	end
	local lang = vim.bo[buf].filetype
	local lnum = params.position.line
	local line = vim.api.nvim_buf_get_lines(buf, lnum, lnum + 1, false)[1] or ""
	local tok, s, e = M.token(line, params.position.character, lang)
	if not tok then
		return nil
	end
	local found = M.resolve(tok, lang, buf, 5, M.receiver_type(buf, line, s, lang))
	if #found == 0 then
		return nil
	end
	return found, { start = { line = lnum, character = s }, ["end"] = { line = lnum, character = e } }, tok
end

-- Rows behind the locations the server last answered with, so <leader>dd
-- opens the :Docs entry itself (with its set, title and landing line).
M._def_rows = {}

local HANDLERS = {
	initialize = function()
		return { capabilities = CAPABILITIES, serverInfo = { name = NAME, version = "1" } }
	end,
	shutdown = function()
		return vim.NIL
	end,
	["textDocument/hover"] = function(params)
		local found, range = at_position(params)
		if not found then
			return vim.NIL
		end
		return { contents = { kind = "markdown", value = M.hover_markdown(found) }, range = range }
	end,
	["textDocument/definition"] = function(params)
		local found = at_position(params)
		if not found then
			return vim.NIL
		end
		local loc = location(found[1].row)
		if not loc then
			return vim.NIL
		end
		M._def_rows[loc.uri .. ":" .. loc.range.start.line] = found[1].row
		return { loc }
	end,
	["workspace/symbol"] = function(params)
		local q = params.query or ""
		if #q < 2 or not index_ready() then
			return {}
		end
		local out, seen = {}, {}
		for _, ln in ipairs(scan(q, true, 400)) do
			local e = parse_key(ln)
			local id = e and (e.src .. e.off)
			if e and not seen[id] then
				seen[id] = true
				local row = read_row(e)
				local loc = row and location(row)
				if loc then
					local r = row_fields(row)
					M._def_rows[loc.uri .. ":" .. loc.range.start.line] = row
					out[#out + 1] = { name = r.name, kind = symbol_kind(r.kind), location = loc, containerName = r.label }
					if #out >= 200 then
						break
					end
				end
			end
		end
		return out
	end,
}

-- vim.lsp.rpc-compatible dispatcher: requests are answered synchronously
-- (vim.lsp supports in-process servers that do).
local function server(dispatchers)
	local closing, next_id = false, 0
	local srv = {}
	function srv.request(method, params, callback, notify_reply_callback)
		next_id = next_id + 1
		local id = next_id
		local h = HANDLERS[method]
		local err, result
		if closing and method ~= "shutdown" then
			err = { code = -32600, message = "server is shutting down" }
		elseif not h then
			err = { code = -32601, message = "docs: method not supported: " .. method }
		else
			local ok, res = pcall(h, params or {})
			if ok then
				result = res
			else
				err = { code = -32603, message = "docs: " .. tostring(res) }
			end
		end
		if notify_reply_callback then
			notify_reply_callback(id)
		end
		callback(err, result ~= vim.NIL and result or nil, id)
		return true, id
	end
	function srv.notify(method)
		if method == "exit" then
			closing = true
			vim.schedule(function()
				dispatchers.on_exit(0, 0)
			end)
		end
		return true
	end
	function srv.is_closing()
		return closing
	end
	function srv.terminate()
		if not closing then
			closing = true
			vim.schedule(function()
				dispatchers.on_exit(0, 15)
			end)
		end
	end
	return srv
end

-- ── the client side: keys, attach, toggle ─────────────────────────────────

local function client()
	return vim.lsp.get_clients({ name = NAME })[1]
end

local function docs_request(buf, method, cb)
	local c = vim.lsp.get_clients({ name = NAME, bufnr = buf })[1]
	if not c then
		return notify("DocsLsp: not attached to this buffer", vim.log.levels.WARN)
	end
	if not index_ready() then
		return notify("DocsLsp: the docs index is still being built", vim.log.levels.INFO)
	end
	local params = vim.lsp.util.make_position_params(0, c.offset_encoding)
	c:request(method, params, function(err, result)
		if err then
			return notify("DocsLsp: " .. (err.message or vim.inspect(err)), vim.log.levels.WARN)
		end
		cb(result)
	end, buf)
end

-- Open a :DocsSymbol row with the :Docs opener (the one :DocsSymbol's Enter
-- runs: viewer, set, title, landing line, ctrl-g back).
function M.open_row(row)
	local D = require("config.docs")
	local open = D._open_entry
	if not open then
		-- search.lua keeps that opener local; it is :DocsSymbol's Enter action,
		-- so take it from the picker call without showing the picker (whichever
		-- way the picker is built: the docs list helper or fzf-lua directly).
		if not M._open_entry then
			local fl = package.loaded["fzf-lua"] or (pcall(require, "fzf-lua") and package.loaded["fzf-lua"]) or nil
			local saved = { exec = D._docs_fzf_exec }
			local function grab(_, opts)
				M._open_entry = M._open_entry or (opts and opts.actions and opts.actions["default"])
			end
			D._docs_fzf_exec = grab
			if type(fl) == "table" then
				saved.fe, saved.fl = fl.fzf_exec, fl.fzf_live
				fl.fzf_exec, fl.fzf_live = grab, grab
			end
			local bdir = vim.b.docs_dir
			vim.b.docs_dir = nil
			pcall(D.symbols)
			vim.b.docs_dir = bdir
			D._docs_fzf_exec = saved.exec
			if type(fl) == "table" then
				fl.fzf_exec, fl.fzf_live = saved.fe, saved.fl
			end
			if type(M._open_entry) ~= "function" then
				M._open_entry = nil
			end
		end
		open = M._open_entry
	end
	if not open then
		return notify("DocsLsp: could not reach the :Docs opener", vim.log.levels.WARN)
	end
	open({ row })
end

function M.hover()
	docs_request(vim.api.nvim_get_current_buf(), "textDocument/hover", function(result)
		if not (result and result.contents) then
			return notify("DocsLsp: no :Docs entry for this symbol", vim.log.levels.INFO)
		end
		local lines = vim.split(result.contents.value or "", "\n", { plain = true })
		vim.lsp.util.open_floating_preview(lines, "markdown", {
			border = "rounded", focus_id = "docs_ls_hover", max_width = 100, max_height = 30, title = " :Docs ",
		})
	end)
end

-- The docs lookup without the language server, for buffers it never
-- attaches to (a :Docs page itself: pydoc's pages bind <leader>dk /
-- <leader>dd to these). `lang` is the language of the names there.
local function here(lang)
	if not index_ready() then
		if not state.building then
			M.build()
		end
		notify("DocsLsp: the docs index is being built; try again in a moment", vim.log.levels.INFO)
		return nil
	end
	local line = vim.api.nvim_get_current_line()
	local tok, s = M.token(line, vim.api.nvim_win_get_cursor(0)[2], lang)
	local buf = vim.api.nvim_get_current_buf()
	local found = tok and M.resolve(tok, lang, buf, 5, M.receiver_type(buf, line, s, lang)) or {}
	if #found == 0 then
		notify("DocsLsp: no :Docs entry for " .. (tok or "this"), vim.log.levels.INFO)
		return nil
	end
	return found
end
function M.hover_here(lang)
	local found = here(lang)
	if found then
		vim.lsp.util.open_floating_preview(vim.split(M.hover_markdown(found), "\n", { plain = true }), "markdown", {
			border = "rounded", focus_id = "docs_ls_hover", max_width = 100, max_height = 30, title = " :Docs ",
		})
	end
end
function M.definition_here(lang)
	local found = here(lang)
	if found then
		M.open_row(found[1].row)
	end
end

function M.definition()
	docs_request(vim.api.nvim_get_current_buf(), "textDocument/definition", function(result)
		local loc = result and result[1]
		local row = loc and M._def_rows[loc.uri .. ":" .. loc.range.start.line]
		if not row then
			return notify("DocsLsp: no :Docs entry for this symbol", vim.log.levels.INFO)
		end
		M.open_row(row)
	end)
end

local function set_keys(buf)
	local function map(lhs, fn, desc)
		vim.keymap.set("n", lhs, fn, { buffer = buf, silent = true, desc = "DocsLsp: " .. desc })
	end
	map("<leader>dk", M.hover, "docs hover")
	map("<leader>dd", M.definition, "open the :Docs page at the symbol")
end

local function clear_keys(buf)
	if not vim.api.nvim_buf_is_valid(buf) then
		return
	end
	for _, m in ipairs(vim.api.nvim_buf_get_keymap(buf, "n")) do
		if (m.desc or ""):match("^DocsLsp:") then
			pcall(vim.api.nvim_buf_del_keymap, buf, "n", m.lhs)
		end
	end
end

M.enabled = false
local GROUP = "jb.docs_ls"

function M.attach(buf)
	buf = buf or vim.api.nvim_get_current_buf()
	if not M.enabled or M.refuse(buf) then
		return nil
	end
	return vim.lsp.start({
		name = NAME,
		cmd = server,
		root_dir = vim.fn.getcwd(),
		workspace_folders = nil,
		-- one client for every buffer
		reuse_client = function(c, conf)
			return c.name == conf.name
		end,
		on_init = function(c)
			-- Advertised by the server, masked for everyone else (see the top).
			c._docs_advertised = vim.deepcopy(c.server_capabilities)
			c.server_capabilities.hoverProvider = false
			c.server_capabilities.definitionProvider = false
			c.server_capabilities.workspaceSymbolProvider = false
		end,
		on_attach = function(_, b)
			set_keys(b)
		end,
	}, { bufnr = buf })
end

function M.enable()
	if M.enabled then
		return
	end
	M.enabled = true
	ensure_index()
	local g = vim.api.nvim_create_augroup(GROUP, { clear = true })
	vim.api.nvim_create_autocmd("FileType", {
		group = g,
		pattern = vim.tbl_keys(M.FILETYPES),
		callback = function(ev)
			-- after the FileType handlers (a :Docs page sets its markers then)
			vim.schedule(function()
				M.attach(ev.buf)
			end)
		end,
	})
	vim.api.nvim_create_autocmd("LspDetach", {
		group = g,
		callback = function(ev)
			local c = vim.lsp.get_client_by_id(ev.data.client_id)
			if c and c.name == NAME then
				clear_keys(ev.buf)
			end
		end,
	})
	for _, b in ipairs(vim.api.nvim_list_bufs()) do
		if vim.api.nvim_buf_is_loaded(b) then
			M.attach(b)
		end
	end
end

function M.disable()
	M.enabled = false
	pcall(vim.api.nvim_del_augroup_by_name, GROUP)
	for _, c in ipairs(vim.lsp.get_clients({ name = NAME })) do
		for b in pairs(c.attached_buffers) do
			clear_keys(b)
		end
		c:stop(true)
	end
	if state.job then
		pcall(function()
			state.job:kill(15)
		end)
	end
	M._def_rows = {}
	M._open_entry = nil
	hint_memo = {}
end

function M.status()
	local c = client()
	local bufs = {}
	if c then
		for b in pairs(c.attached_buffers) do
			bufs[#bufs + 1] = vim.fs.basename(vim.api.nvim_buf_get_name(b)) .. "#" .. b
		end
	end
	local meta = read_meta()
	local msg = {
		"DocsLsp: " .. (M.enabled and "on" or "off"),
		"client: " .. (c and ("id " .. c.id .. ", attached to " .. (#bufs > 0 and table.concat(bufs, ", ") or "no buffer")) or "none"),
		"index: " .. (state.building and "building" or index_ready() and ((index_fresh() and "ready" or "stale") .. (meta and (", built " .. os.date("%F %T", meta.built)) or "")) or "missing"),
		"keys: <leader>dk docs hover, <leader>dd open the :Docs page",
	}
	-- The buffer the user is working in: when :DocsLsp runs from a floating
	-- window (e.g. the previous status float, which takes focus), describe the
	-- file window behind it, not the float ("not attached (filetype)" was a
	-- false alarm about the float itself).
	local cur = vim.api.nvim_get_current_win()
	if vim.api.nvim_win_get_config(cur).relative ~= "" then
		for _, w in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
			if vim.api.nvim_win_get_config(w).relative == "" then
				cur = w
				break
			end
		end
	end
	local why = M.refuse(vim.api.nvim_win_get_buf(cur))
	if M.enabled and why then
		msg[#msg + 1] = "this buffer: not attached (" .. why .. ")"
	end
	require("config.docs.msg").report(msg, "DocsLsp")
	return msg
end

function M.command(args)
	local a = args[1] or "status"
	if a == "on" then
		M.enable()
		M.status()
	elseif a == "off" then
		M.disable()
		notify("DocsLsp: off", vim.log.levels.INFO)
	elseif a == "status" then
		M.status()
	elseif a == "rebuild" then
		M.build(function(ok)
			notify("DocsLsp: index " .. (ok and "rebuilt" or "rebuild failed"), vim.log.levels.INFO)
		end)
	else
		notify("DocsLsp: on | off | status | rebuild", vim.log.levels.WARN)
	end
end

return M
