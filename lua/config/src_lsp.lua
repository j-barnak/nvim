-- Language servers inside the :Docs source trees (stdpath("data")/src/<project>/<version>,
-- cloned by lua/config/src.lua), kept apart from the owner's own LSP setup.
--
-- A buffer whose file lives under the src directory is a source-tree buffer.
-- Those buffers, and only those, get:
--   * their own clients, one per tree and language, named src-clangd,
--     src-rust-analyzer and src-ty, with root_dir = the tree. clangd runs with
--     a low-priority background index (-j=2) kept in <tree>/.cache/clangd;
--     at most MAX_CLANGD of them are alive at once (least recently used goes,
--     with a note). A tree's clients stop when its last buffer is unloaded.
--   * no diagnostics, formatting, rename or code actions (the capabilities
--     are removed when the server starts and refused if registered later),
--     'readonly' + 'nomodifiable', no conform / nvim-lint.
--   * one set of keys (gd, gr, <leader>k, <leader>fs, <leader>fS): the
--     language server when one is attached and ready, else the ctags index
--     (.srctags, :tjump), else ripgrep. <C-]>/<C-t> stay on ctags.
-- The owner's servers (vim.lsp.enable in config/lsp.lua, rustaceanvim) are
-- kept off these paths by M.guard_enabled / M.is_src_path; src clients are
-- started only here, for source-tree buffers, so they never reach a normal
-- project.
--
-- Compile databases etc. come from Resources/tools/src_prepare.py, which
-- M.prepare runs in the background after a clone; clients of that tree are
-- restarted when it finishes so they pick the new database up.
--
-- This module is required at startup by config/lsp.lua; everything heavy is
-- inside functions, so loading it costs nothing measurable.
local M = {}
-- one row, never "Press ENTER" (lua/config/docs/msg.lua)
local notify = require("config.docs.msg").notify

local uv = vim.uv
local root = vim.fs.normalize(vim.fn.stdpath("data") .. "/src")
local prefixes = { root .. "/" }
do
	local real = uv.fs_realpath(root)
	if real and real ~= root then
		prefixes[#prefixes + 1] = real .. "/"
	end
end
M.root = root
M.MAX_CLANGD = 2
M.GD_TIMEOUT = 3000 -- ms before gd gives up on the server and uses tags

-- ── paths ───────────────────────────────────────────────────────────────────

-- Trees that are not clones under the src directory: an installed Python
-- package's directory (site-packages, opened by :DocsPython's "Browse
-- source" through src.open_dir). Registered for the session by
-- M.register_tree; they get exactly what a cloned tree gets (read-only,
-- the keys, src-ty), with their tag file kept elsewhere (`tags`) and ty
-- pointed at the interpreter the package belongs to (`venv`).
M.extra = {}

--- Register `dir` as a source tree: { tags = tagfile, venv = prefix|nil,
--- python = interpreter }.
function M.register_tree(dir, opts)
	dir = vim.fs.normalize(dir):gsub("/$", "")
	-- several packages of one site-packages share the tree; each brings its
	-- own tag file for its own paths (opts.tagmap: { prefix, tags }...)
	local tagmap = M.extra[dir] and M.extra[dir].tagmap or {}
	for _, t in ipairs((opts or {}).tagmap or {}) do
		tagmap = vim.tbl_filter(function(x) return x.prefix ~= t.prefix end, tagmap)
		tagmap[#tagmap + 1] = t
	end
	local rec = vim.tbl_extend("force", opts or {}, { dir = dir, prefixes = { dir .. "/" }, tagmap = tagmap })
	local real = uv.fs_realpath(dir)
	if real and real ~= dir then
		rec.prefixes[#rec.prefixes + 1] = real .. "/"
	end
	M.extra[dir] = rec
	local pats = {}
	for _, p in ipairs(rec.prefixes) do
		pats[#pats + 1] = p .. "*"
	end
	-- (the src directory's own autocmds, for this tree: read-only on read, a
	-- server back on entering, the tree's servers stopped with its last buffer)
	local grp = vim.api.nvim_create_augroup("jb.src_lsp.extra:" .. dir, { clear = true })
	vim.api.nvim_create_autocmd({ "BufReadPost", "BufNewFile" }, {
		group = grp,
		pattern = pats,
		callback = function(ev)
			vim.bo[ev.buf].readonly = true
			vim.bo[ev.buf].modifiable = false
		end,
	})
	vim.api.nvim_create_autocmd("BufEnter", {
		group = grp,
		pattern = pats,
		callback = function(ev)
			if vim.b[ev.buf].src_keys and #M.clients({ bufnr = ev.buf }) == 0 then
				M.attach(ev.buf)
			end
		end,
	})
	vim.api.nvim_create_autocmd("BufUnload", {
		group = grp,
		pattern = pats,
		callback = function(ev)
			vim.schedule(function()
				for _, b in ipairs(vim.api.nvim_list_bufs()) do
					if b ~= ev.buf and vim.api.nvim_buf_is_loaded(b) and M.tree_of(vim.api.nvim_buf_get_name(b)) == dir then
						return
					end
				end
				M.stop_tree(dir)
			end)
		end,
	})
	return rec
end

--- The tag file for `path` in `tree`.
function M.tags_for(tree, path)
	local ex = M.extra[tree]
	if ex then
		for _, t in ipairs(ex.tagmap or {}) do
			if path == t.prefix or path:sub(1, #t.prefix) == t.prefix then
				return t.tags
			end
		end
		return ex.tags or ""
	end
	return tree .. "/.srctags"
end

local function extra_of(path)
	for dir, rec in pairs(M.extra) do
		for _, p in ipairs(rec.prefixes) do
			if path:sub(1, #p) == p then
				return dir, p
			end
		end
	end
end

--- True when `path` is under the src directory (any depth, tree or not),
--- or in a registered tree (M.register_tree).
function M.is_src_path(path)
	if not path or path == "" then
		return false
	end
	for _, p in ipairs(prefixes) do
		if path:sub(1, #p) == p then
			return true, p
		end
	end
	if next(M.extra) then
		local dir, p = extra_of(path)
		if dir then
			return true, p
		end
	end
	return false
end

--- The tree (checkout root) that `path` belongs to: <root>/<name> or
--- <root>/<name>/<version>, whichever holds the .git. nil outside a tree.
function M.tree_of(path)
	local ok, p = M.is_src_path(path)
	if not ok then
		return nil
	end
	if next(M.extra) then
		local dir = path and extra_of(path)
		if dir then
			return dir
		end
	end
	local a, b = path:sub(#p + 1):match("^([^/]+)/?([^/]*)")
	if not a or a:sub(1, 1) == "." or a:match("%.tmp$") then
		return nil
	end
	local base = root .. "/" .. a
	if uv.fs_stat(p .. a .. "/.git") then
		return base
	end
	if b ~= "" and not b:match("%.tmp$") and uv.fs_stat(p .. a .. "/" .. b .. "/.git") then
		return base .. "/" .. b
	end
	return nil
end

--- True when buffer `buf` shows a file under the src directory.
function M.in_tree(buf)
	buf = (buf == nil or buf == 0) and vim.api.nvim_get_current_buf() or buf
	return vim.api.nvim_buf_is_valid(buf) and M.is_src_path(vim.api.nvim_buf_get_name(buf)) or false
end

-- ── which server ────────────────────────────────────────────────────────────

local KIND = {
	c = "clangd", cpp = "clangd", objc = "clangd", objcpp = "clangd", cuda = "clangd",
	rust = "rust-analyzer",
	python = "ty",
}

local function clangd_bin()
	return require("config.util").clangd_bin()
end

local function prep_record(tree)
	local f = io.open(tree .. "/.src_prepare.json", "r")
	if not f then
		return nil
	end
	local ok, rec = pcall(vim.json.decode, f:read("*a"))
	f:close()
	return ok and type(rec) == "table" and rec or nil
end
M.prep_record = prep_record

-- What a source server must never do here; removed when it starts and
-- refused if the server registers it later.
local STRIP = {
	"documentFormattingProvider", "documentRangeFormattingProvider", "documentOnTypeFormattingProvider",
	"renameProvider", "codeActionProvider", "diagnosticProvider", "codeLensProvider",
	"executeCommandProvider",
}
local REFUSED = {
	["textDocument/formatting"] = true, ["textDocument/rangeFormatting"] = true,
	["textDocument/onTypeFormatting"] = true, ["textDocument/rename"] = true,
	["textDocument/codeAction"] = true, ["textDocument/diagnostic"] = true,
	["workspace/diagnostic"] = true, ["textDocument/codeLens"] = true,
}

local function noop() end

local function base_config(name, tree)
	local caps = vim.lsp.protocol.make_client_capabilities()
	caps.textDocument.publishDiagnostics = nil
	caps.textDocument.diagnostic = nil
	caps.workspace.diagnostics = nil
	caps.textDocument.formatting = nil
	caps.textDocument.rangeFormatting = nil
	caps.textDocument.rename = nil
	caps.textDocument.codeAction = nil
	return {
		name = name,
		root_dir = tree,
		workspace_folders = { { uri = vim.uri_from_fname(tree), name = tree } },
		capabilities = caps,
		handlers = {
			["textDocument/publishDiagnostics"] = noop,
			["client/registerCapability"] = function(err, params, ctx)
				local keep = {}
				for _, r in ipairs(params.registrations or {}) do
					if not REFUSED[r.method] then
						keep[#keep + 1] = r
					end
				end
				params.registrations = keep
				return vim.lsp.handlers["client/registerCapability"](err, params, ctx)
			end,
		},
		on_init = function(client)
			for _, k in ipairs(STRIP) do
				client.server_capabilities[k] = nil
			end
		end,
	}
end

local BUILD = {}

function BUILD.clangd(tree)
	local bin = clangd_bin()
	if not bin then
		return nil
	end
	local c = base_config("src-clangd", tree)
	c.cmd = {
		bin,
		"--background-index",
		"--background-index-priority=background",
		"-j=2",
		"--clang-tidy=false",
		-- no ~/.config/clangd/config.yaml or the tree's own .clangd: a source
		-- tree is read exactly as its database says
		"--enable-config=false",
		"--header-insertion=never",
		"--pch-storage=disk",
		"--malloc-trim",
		"--log=error",
	}
	if vim.fn.filereadable(tree .. "/compile_commands.json") == 1 then
		c.cmd[#c.cmd + 1] = "--compile-commands-dir=" .. tree
	end
	c.filetypes = { "c", "cpp", "objc", "objcpp", "cuda" }
	c.init_options = { clangdFileStatus = true }
	return c
end

-- rust-analyzer answers definition requests with nothing while it is still
-- loading the workspace; it says when it is done ("quiescent").
local quiescent = {} -- client id -> true once the workspace is loaded
M._quiescent = quiescent

BUILD["rust-analyzer"] = function(tree)
	if vim.fn.executable("rust-analyzer") == 0 then
		return nil
	end
	local c = base_config("src-rust-analyzer", tree)
	c.capabilities.experimental = { serverStatusNotification = true }
	c.handlers["experimental/serverStatus"] = function(_, res, ctx)
		quiescent[ctx.client_id] = res and res.quiescent or nil
	end
	c.cmd = { "rust-analyzer" }
	c.cmd_env = { CARGO_NET_OFFLINE = "true" }
	c.filetypes = { "rust" }
	local rec = prep_record(tree) or {}
	local rust = ((rec.results or {}).rust or {}).rust or {}
	local settings = {
		cargo = {
			buildScripts = { enable = false },
			extraEnv = { CARGO_NET_OFFLINE = "true" },
		},
		procMacro = { enable = false },
		checkOnSave = false,
		check = { workspace = false },
		diagnostics = { enable = false },
		cachePriming = { numThreads = 2 },
		numThreads = 2,
		files = { exclude = { ".git", "target", ".build", "build", ".cache" } },
		lens = { enable = false },
	}
	if type(rust.linkedProjects) == "table" and #rust.linkedProjects > 0 then
		settings.linkedProjects = rust.linkedProjects
	end
	c.settings = { ["rust-analyzer"] = settings }
	c.init_options = settings
	return c
end

function BUILD.ty(tree)
	if vim.fn.executable("ty") == 0 then
		return nil
	end
	local c = base_config("src-ty", tree)
	c.cmd = { "ty", "server" }
	c.filetypes = { "python" }
	c.settings = { ty = { diagnosticMode = "off" } }
	-- a registered site-packages tree: ty resolves imports in the
	-- environment the package is installed in
	-- (that interpreter, named in ty's configuration; and never the venv or
	-- conda environment Neovim itself was started in: a system package
	-- browsed from inside a venv resolves against the system's packages)
	local ex = M.extra[tree]
	if ex then
		if ex.venv then
			c.cmd_env = { VIRTUAL_ENV = ex.venv, CONDA_PREFIX = ex.conda and ex.venv or nil }
		elseif vim.fn.executable("env") == 1 then
			c.cmd = { "env", "-u", "VIRTUAL_ENV", "-u", "CONDA_PREFIX", "ty", "server" }
		end
		if ex.python then
			local conf = { environment = { python = ex.venv or ex.python } }
			c.settings.ty.configuration = conf
			-- (only `configuration` here: ty rejects an initializationOptions
			-- `settings` key with a multi-line "unknown options" message,
			-- a hit-enter prompt on every Browse source; diagnosticMode
			-- reaches it through workspace/configuration, c.settings)
			c.init_options = { configuration = conf }
		end
	end
	return c
end

-- ── clients ─────────────────────────────────────────────────────────────────

local last_used = {} -- client id -> uv.now() of the last time one of its buffers was entered

local function src_clients(filter)
	local out = {}
	for _, c in ipairs(vim.lsp.get_clients(filter)) do
		if c.name:sub(1, 4) == "src-" then
			out[#out + 1] = c
		end
	end
	return out
end
M.clients = src_clients

--- True when `client` is one of ours.
function M.is_src_client(client)
	return client ~= nil and type(client.name) == "string" and client.name:sub(1, 4) == "src-"
end

local function evict_for(tree)
	local alive = {}
	for _, c in ipairs(vim.lsp.get_clients({ name = "src-clangd" })) do
		if c.root_dir ~= tree and not c:is_stopped() then
			alive[#alive + 1] = c
		end
	end
	while #alive >= M.MAX_CLANGD do
		table.sort(alive, function(a, b)
			return (last_used[a.id] or 0) < (last_used[b.id] or 0)
		end)
		local victim = table.remove(alive, 1)
		notify(("Src: stopped clangd for %s (at most %d run at once); it restarts when you go back there")
			:format(vim.fn.fnamemodify(victim.root_dir or "?", ":~"), M.MAX_CLANGD))
		victim:stop()
	end
end

--- Start (or reuse) the source server for buffer `buf`. Returns the client id.
function M.attach(buf)
	if not vim.api.nvim_buf_is_valid(buf) or vim.bo[buf].buftype ~= "" then
		return nil
	end
	local tree = M.tree_of(vim.api.nvim_buf_get_name(buf))
	local kind = tree and KIND[vim.bo[buf].filetype]
	if not kind or not BUILD[kind] then
		return nil
	end
	local cfg = BUILD[kind](tree)
	if not cfg then
		return nil
	end
	for _, c in ipairs(vim.lsp.get_clients({ bufnr = buf, name = cfg.name })) do
		last_used[c.id] = uv.now()
		return c.id
	end
	if kind == "clangd" and #vim.lsp.get_clients({ name = cfg.name }) > 0 then
		local exists = false
		for _, c in ipairs(vim.lsp.get_clients({ name = cfg.name })) do
			exists = exists or c.root_dir == tree
		end
		if not exists then
			evict_for(tree)
		end
	end
	local id = vim.lsp.start(cfg, {
		bufnr = buf,
		silent = true,
		reuse_client = function(c, conf)
			return c.name == conf.name and c.root_dir == conf.root_dir and not c:is_stopped()
		end,
	})
	if id then
		last_used[id] = uv.now()
	end
	return id
end

--- The src client attached to `buf` that is initialized and answers `method`.
function M.ready_client(buf, method)
	for _, c in ipairs(src_clients({ bufnr = buf })) do
		if c.initialized and not c:is_stopped() and c:supports_method(method, buf)
			and (c.name ~= "src-rust-analyzer" or quiescent[c.id]) then
			return c
		end
	end
	return nil
end

--- Stop every src client of `tree` (the tree's last buffer went away).
function M.stop_tree(tree)
	for _, c in ipairs(src_clients()) do
		if c.root_dir == tree then
			last_used[c.id] = nil
			c:stop()
		end
	end
end

--- Restart a tree's clients (its compile database changed) and reattach the
--- tree's loaded buffers.
function M.restart_tree(tree)
	local bufs = {}
	for _, b in ipairs(vim.api.nvim_list_bufs()) do
		if vim.api.nvim_buf_is_loaded(b) and M.tree_of(vim.api.nvim_buf_get_name(b)) == tree then
			bufs[#bufs + 1] = b
		end
	end
	M.stop_tree(tree)
	if #bufs == 0 then
		return
	end
	local function again(n)
		local busy = false
		for _, c in ipairs(src_clients()) do
			busy = busy or (c.root_dir == tree and not c:is_stopped())
		end
		if busy and n > 0 then
			return vim.defer_fn(function() again(n - 1) end, 200)
		end
		for _, b in ipairs(bufs) do
			if vim.api.nvim_buf_is_valid(b) then
				M.attach(b)
			end
		end
	end
	vim.defer_fn(function() again(25) end, 100)
end

-- ── keys ────────────────────────────────────────────────────────────────────

local function fzf()
	return require("config.util").fzf()
end

-- A definition-shaped line for `w` in any of the tree's languages: a call
-- or function head, a #define, a struct/union/enum/class/typedef name, a
-- Python def/class, a Rust fn/struct/enum/trait/type/mod, a typedef's
-- closing "} w;".
local function rg_definition(tree, w)
	local pat = table.concat({
		"\\b" .. w .. "\\s*\\(",
		"#\\s*define\\s+" .. w .. "\\b",
		"\\b(struct|union|enum|class|typedef|def|fn|trait|type|mod|interface)\\s+" .. w .. "\\b",
		"^\\}\\s*" .. w .. "\\s*;",
	}, "|")
	fzf().grep({ cwd = tree, no_esc = true, search = pat, prompt = "def " .. w .. "> ",
		actions = require("config.src").back_actions(tree) })
end

local function tag_jump(w)
	if w == "" then
		return false
	end
	local ok, tags = pcall(vim.fn.taglist, "^" .. vim.fn.escape(w, "\\^$.*[]~") .. "$")
	if not (ok and #tags > 0) then
		return false
	end
	-- The definition before what merely refers to it: in Rust ctags lists each
	-- `impl X` as a tag of X (kind "c", implementation), and libafl's
	-- CMainArgs went to an impl block instead of the struct. One best tag is
	-- jumped to directly (its place in :tag's order), several equally good
	-- ones are offered by :tjump.
	local function rank(t)
		local k = t.kind or ""
		if k == "c" and (t.filename or ""):match("%.rs$") then return 3 end -- a Rust impl block
		if k == "p" or k == "x" or k == "m" then return 2 end -- C prototypes and externs, members and fields
		return 1
	end
	local best, n = nil, 0
	for i, t in ipairs(tags) do
		local r = rank(t)
		if not best or r < rank(tags[best]) then
			best, n = i, 1
		elseif r == rank(tags[best]) then
			n = n + 1
		end
	end
	if n == 1 and #tags > 1 then
		local esc = vim.fn.fnameescape(w)
		if not pcall(vim.cmd, "silent tag " .. esc) then
			return false
		end
		if best > 1 then
			pcall(vim.cmd, "silent " .. (best - 1) .. "tnext")
		end
		return true
	end
	return pcall(vim.cmd, "tjump " .. vim.fn.fnameescape(w))
end

-- gd's last two resorts, in order.
local function fallback_def(buf, w, why)
	local via
	if tag_jump(w) then
		via = "tags"
	else
		local tree = M.tree_of(vim.api.nvim_buf_get_name(buf))
		if tree then
			rg_definition(tree, w)
			via = "ripgrep"
		end
	end
	if why and via then
		notify(("src: %s; used %s"):format(why, via), vim.log.levels.INFO)
	end
	return via
end

-- Why no server answer is coming for `buf`, for the note gd shows.
local function not_ready_reason(buf)
	for _, c in ipairs(src_clients({ bufnr = buf, _uninitialized = true })) do
		local short = c.name:sub(5)
		if not c.initialized then
			return short .. " starting"
		end
		if c.name == "src-rust-analyzer" and not quiescent[c.id] then
			return short .. " loading the workspace"
		end
		return short .. " busy"
	end
	local kind = KIND[vim.bo[buf].filetype]
	if kind and BUILD[kind] then
		return kind .. " not running yet"
	end
	return nil -- no server for this file type: tags/ripgrep are the plan, no note
end

local pending = 0
--- gd: the server's definition when a src client is attached and ready,
--- else ctags, else ripgrep. Records what answered in vim.b.src_gd_via (for
--- the tests). The tag stack gets an entry either way, so <C-t> returns.
function M.goto_definition()
	local buf, win = vim.api.nvim_get_current_buf(), vim.api.nvim_get_current_win()
	local w = vim.fn.expand("<cword>")
	local client = M.ready_client(buf, "textDocument/definition")
	if not client then
		vim.b[buf].src_gd_via = fallback_def(buf, w, not_ready_reason(buf))
		return
	end
	pending = pending + 1
	local tok, done = pending, false
	local from = vim.fn.getpos(".")
	from[1] = buf
	local function give_up()
		if done or tok ~= pending then
			return
		end
		done = true
		if vim.api.nvim_get_current_buf() == buf then
			vim.b[buf].src_gd_via = fallback_def(buf, w, client.name:sub(5) .. " still indexing (no answer in "
				.. math.floor(M.GD_TIMEOUT / 1000) .. " s)")
		end
	end
	vim.defer_fn(give_up, M.GD_TIMEOUT)
	local params = vim.lsp.util.make_position_params(win, client.offset_encoding)
	local ask
	ask = function() client:request("textDocument/definition", params, function(err, result)
		if done or tok ~= pending then
			return
		end
		-- ContentModified (-32801): the server's analysis moved on while it
		-- answered (ty right after a file opens); the spec says ask again
		if err and err.code == -32801 then
			return vim.defer_fn(function()
				if not done and tok == pending then
					ask()
				end
			end, 300)
		end
		done = true
		local locs = (not err and result) and (vim.islist(result) and result or { result }) or {}
		if #locs == 0 or vim.api.nvim_get_current_buf() ~= buf then
			if vim.api.nvim_get_current_buf() == buf then
				vim.b[buf].src_gd_via = fallback_def(buf, w, client.name:sub(5)
					.. (err and (" error: " .. (err.message or "?")) or " found no definition (still indexing, or an inactive #if branch)"))
			end
			return
		end
		vim.cmd("normal! m'")
		pcall(vim.fn.settagstack, win, { items = { { tagname = w, from = from } } }, "t")
		if #locs > 1 then
			local items = vim.lsp.util.locations_to_items(locs, client.offset_encoding)
			vim.fn.setloclist(win, {}, " ", { title = "definitions of " .. w, items = items })
		end
		vim.lsp.util.show_document(locs[1], client.offset_encoding, { focus = true })
		vim.b.src_gd_via = "lsp"
		if not M._follow_forward_typedef(w) then
			M._follow_prototype(w)
		end
	end, buf) end
	ask()
end

-- clangd answers a function's DECLARATION (a prototype in a header, often a
-- generated one like QEMU's build/qapi/qapi-commands-*.h) until its index
-- has the file that defines it. When gd lands on `...name(...);` take the
-- tag index's function definition instead (the real one among several).
function M._follow_prototype(w)
	local line = vim.api.nvim_get_current_line()
	if not (line:find(w, 1, true) and line:match("%)%s*;%s*$") or line:match("[,(]%s*$")) then
		return false
	end
	if not vim.api.nvim_buf_get_name(0):match("%.h[hp]*$") then
		return false
	end
	local ok, tags = pcall(vim.fn.taglist, "^" .. w .. "$")
	local defs = {}
	for _, t in ipairs(ok and tags or {}) do
		if t.kind == "f" and t.name == w and not t.filename:match("%.h[hp]*$") then
			defs[#defs + 1] = t
		end
	end
	if #defs == 0 then
		return false
	end
	-- Several definitions (QEMU's memory_region_section_new_copy: system/
	-- memory.c and a unit test's stub): the real one is the one outside
	-- tests, stubs and mocks; when that still leaves several, the reader
	-- gets the first and the rest in the location list.
	local function rank(t)
		local p = t.filename:lower()
		local r = 0
		if p:match("^tests?/") or p:match("/tests?/") or p:match("^test") then r = r + 2 end
		if p:match("stub") or p:match("mock") or p:match("fake") or p:match("dummy") then r = r + 1 end
		return r
	end
	table.sort(defs, function(a, b)
		local ra, rb = rank(a), rank(b)
		if ra ~= rb then return ra < rb end
		return a.filename < b.filename
	end)
	if #defs > 1 and rank(defs[1]) == rank(defs[2]) then
		local tree = M.tree_of(vim.api.nvim_buf_get_name(0))
		local items = {}
		for _, d in ipairs(defs) do
			items[#items + 1] = { filename = (d.filename:match("^/") or not tree) and d.filename or (tree .. "/" .. d.filename),
				lnum = tonumber(d.line) or 1, text = d.name }
		end
		pcall(vim.fn.setloclist, 0, {}, " ", { title = "definitions of " .. w, items = items })
	end
	local t = defs[1]
	local f = t.filename
	if not f:match("^/") then
		local tree = M.tree_of(vim.api.nvim_buf_get_name(0))
		f = tree and (tree .. "/" .. f) or f
	end
	vim.cmd("normal! m'")
	vim.cmd("edit " .. vim.fn.fnameescape(f))
	if tonumber(t.line) then
		pcall(vim.api.nvim_win_set_cursor, 0, { tonumber(t.line), 0 })
	else
		local pat = (t.cmd or ""):gsub("^/%^?", ""):gsub("%$?/$", "")
		vim.fn.search("\\V" .. vim.fn.escape(pat, "\\"), "w")
	end
	vim.b.src_gd_via = "lsp+tags"
	return true
end

-- A forward typedef (`typedef struct MachineClass MachineClass;`, QEMU's
-- include/qemu/typedefs.h) is where clangd's definition of the TYPE NAME
-- lands; the reader wants the struct. When gd ends on one, ask the server
-- again from the struct tag on that line, and failing that take the tag
-- index's struct/union/enum entry.
local FWD = "^%s*typedef%s+(%a+)%s+([%w_]+)%s+([%w_]+)%s*;"
function M._follow_forward_typedef(w)
	local line = vim.api.nvim_get_current_line()
	local kw, tag, alias = line:match(FWD)
	if not (kw == "struct" or kw == "union" or kw == "enum") or (alias ~= w and tag ~= w) then
		return false
	end
	local buf, win = vim.api.nvim_get_current_buf(), vim.api.nvim_get_current_win()
	local here = vim.api.nvim_win_get_cursor(win)
	local function by_tags()
		local ok, tags = pcall(vim.fn.taglist, "^" .. tag .. "$")
		for _, t in ipairs(ok and tags or {}) do
			if (t.kind == "s" or t.kind == "u" or t.kind == "g") then
				local f = t.filename
				if not f:match("^/") then
					local tree = M.tree_of(vim.api.nvim_buf_get_name(buf))
					f = tree and (tree .. "/" .. f) or f
				end
				vim.cmd("edit " .. vim.fn.fnameescape(f))
				local pat = (t.cmd or ""):gsub("^/%^?", ""):gsub("%$?/$", "")
				if tonumber(t.line) then
					pcall(vim.api.nvim_win_set_cursor, 0, { tonumber(t.line), 0 })
				elseif pat ~= "" then
					vim.fn.search("\\V" .. vim.fn.escape(pat, "\\"), "w")
				end
				vim.b.src_gd_via = "lsp+tags"
				return true
			end
		end
		return false
	end
	local col = line:find(tag, (line:find(kw, 1, true) or 1) + #kw, true)
	local function attempt(n)
		local client = M.ready_client(buf, "textDocument/definition")
		if not client then
			if n > 0 then
				return vim.defer_fn(function() attempt(n - 1) end, 200)
			end
			return by_tags()
		end
		local params = {
			textDocument = { uri = vim.uri_from_bufnr(buf) },
			position = { line = here[1] - 1, character = col - 1 },
		}
		client:request("textDocument/definition", params, function(err, result)
			local locs = (not err and result) and (vim.islist(result) and result or { result }) or {}
			local target = locs[1]
			local uri = target and (target.targetUri or target.uri)
			local rng = target and (target.targetSelectionRange or target.range)
			if uri and not (uri == params.textDocument.uri and rng and rng.start.line == here[1] - 1) then
				vim.lsp.util.show_document(target, client.offset_encoding, { focus = true })
				vim.b.src_gd_via = "lsp"
			else
				by_tags()
			end
		end, buf)
	end
	attempt(15)
	return true
end

-- Which src clients are still building their index ($/progress), so gr
-- knows the server's answer may be partial.
local indexing = {} -- client id -> true while an index/indexing progress is open
M._indexing = indexing

function M.is_indexing(client)
	return indexing[client.id] == true
end

local function rg_refs(tree, w)
	local res = vim.system({ "rg", "--vimgrep", "-w", "-F", "--max-count", "200", "-g", "!.build", "-g", "!.cdb",
		"-g", "!build", "-g", "!.cache", "-g", "!compile_commands.json", "-g", "!*.json", w, tree },
		{ text = true }):wait(15000)
	local items = {}
	for line in (res.stdout or ""):gmatch("[^\n]+") do
		local f, l, c, txt = line:match("^(.-):(%d+):(%d+):(.*)$")
		if f then
			items[#items + 1] = { filename = f, lnum = tonumber(l), col = tonumber(c), text = txt }
			if #items >= 5000 then
				break
			end
		end
	end
	return items
end
M._rg_refs = rg_refs

--- gr: the server's references. While the server is still indexing (or
--- has none for this file type) ripgrep's whole-word matches are merged in,
--- and a note says so. Results go to the quickfix list and its picker.
--- Records how it answered in vim.b.src_gr_via (for the tests).
function M.references(opts)
	opts = opts or {}
	local buf, win = vim.api.nvim_get_current_buf(), vim.api.nvim_get_current_win()
	local tree = M.tree_of(vim.api.nvim_buf_get_name(buf))
	local w = vim.fn.expand("<cword>")
	if w == "" then
		return
	end
	local function show(items, title)
		vim.fn.setqflist({}, " ", { title = title, items = items })
		if not opts.no_ui then
			if #items == 0 then
				return notify("src: no references to " .. w, vim.log.levels.INFO)
			end
			fzf().quickfix({ prompt = "refs " .. w .. "> ", actions = require("config.src").back_actions(tree) })
		end
	end
	local client = M.ready_client(buf, "textDocument/references")
	if not client then
		local items = tree and rg_refs(tree, w) or {}
		vim.b[buf].src_gr_via = "ripgrep"
		local why = not_ready_reason(buf)
		if why then
			notify(("src: %s; references from ripgrep"):format(why), vim.log.levels.INFO)
		end
		return show(items, "references to " .. w .. " (ripgrep)")
	end
	local params = vim.lsp.util.make_position_params(win, client.offset_encoding)
	-- (declarations included: gr from a prototype, include/system/memory.h's
	-- memory_region_is_protected, listed every use but the line it started on)
	params.context = { includeDeclaration = true }
	local origin = { file = vim.fs.normalize(vim.api.nvim_buf_get_name(buf)), lnum = vim.api.nvim_win_get_cursor(win)[1] }
	client:request("textDocument/references", params, function(err, result)
		vim.schedule(function()
			local items = (not err and result) and vim.lsp.util.locations_to_items(result, client.offset_encoding) or {}
			-- (no answer counts as partial too: a server that does not index
			-- the file's project (pwntools' `unbits`, a qemuafl helper behind
			-- an #ifdef, a qapi script) said "0 references" where ripgrep finds
			-- the uses)
			-- and when the answer lacks the very use gr started from: the
			-- server does not index that file (unicorn's Haskell binding
			-- wrapper calling uc_free is in no compile database), so its other
			-- uses are missing too
			local has_origin = false
			for _, it in ipairs(items) do
				if it.lnum == origin.lnum and vim.fs.normalize(it.filename) == origin.file then
					has_origin = true
					break
				end
			end
			local partial = M.is_indexing(client) or err ~= nil or #items == 0 or not has_origin
			if not partial or not tree then
				vim.b[buf].src_gr_via = "lsp"
				return show(items, "references to " .. w)
			end
			local seen, n_lsp = {}, #items
			-- (one key per place whatever the path's spelling: a server's
			-- realpath and ripgrep's tree-relative join of one file differ)
			local function key(it)
				local fn = vim.fs.normalize(it.filename)
				return (vim.uv.fs_realpath(fn) or fn) .. ":" .. it.lnum
			end
			for _, it in ipairs(items) do
				seen[key(it)] = true
			end
			local added = 0
			for _, it in ipairs(rg_refs(tree, w)) do
				if not seen[key(it)] then
					seen[key(it)] = true
					it.text = "[rg] " .. it.text
					items[#items + 1] = it
					added = added + 1
				end
			end
			vim.b[buf].src_gr_via = "lsp+ripgrep"
			if M.is_indexing(client) then
				notify(("src: %s still indexing: %d references from the server + %d more from ripgrep ([rg])")
					:format(client.name:sub(5), n_lsp, added), vim.log.levels.INFO)
			elseif added > 0 then
				notify(("src: %s found %s; %d from ripgrep ([rg])"):format(client.name:sub(5),
					n_lsp == 0 and "no references" or (n_lsp .. " references"), added), vim.log.levels.INFO)
			end
			show(items, "references to " .. w .. " (server + ripgrep)")
		end)
	end, buf)
end

function M.hover()
	local buf = vim.api.nvim_get_current_buf()
	if M.ready_client(buf, "textDocument/hover") then
		return vim.lsp.buf.hover({ border = "rounded" })
	end
	-- no server: show the tag's line, which for C is the declaration
	local w = vim.fn.expand("<cword>")
	local ok, tags = pcall(vim.fn.taglist, "^" .. vim.fn.escape(w, "\\^$.*[]~") .. "$")
	if ok and #tags > 0 then
		local lines = {}
		for i = 1, math.min(#tags, 8) do
			local t = tags[i]
			lines[#lines + 1] = ("%s  %s"):format(t.filename, (t.cmd or ""):gsub("^/%^", ""):gsub("%$/$", ""))
		end
		vim.lsp.util.open_floating_preview(lines, "c", { border = "rounded" })
	else
		notify("No source server here yet, and no tag for " .. w, vim.log.levels.INFO)
	end
end

local function symbols(workspace)
	return function()
		local buf = vim.api.nvim_get_current_buf()
		if workspace then
			if M.ready_client(buf, "workspace/symbol") then
				return fzf().lsp_live_workspace_symbols({ actions = require("config.src").back_actions(M.tree_of(vim.api.nvim_buf_get_name(0))) })
			end
			return fzf().tags()
		end
		if M.ready_client(buf, "textDocument/documentSymbol") then
			return fzf().lsp_document_symbols({ actions = require("config.src").back_actions(M.tree_of(vim.api.nvim_buf_get_name(0))) })
		end
		return fzf().btags()
	end
end

local function readonly_note()
	notify("Source trees are read-only (no formatting or edits here)", vim.log.levels.INFO)
end

--- Everything a source-tree buffer gets: read-only, no diagnostics, the
--- tree's tag file, the keys, and its server. Idempotent.
function M.setup_buffer(buf)
	if not vim.api.nvim_buf_is_valid(buf) or vim.bo[buf].buftype ~= "" then
		return
	end
	local name = vim.api.nvim_buf_get_name(buf)
	local tree = M.tree_of(name)
	vim.bo[buf].readonly = true
	vim.bo[buf].modifiable = false
	pcall(vim.diagnostic.enable, false, { bufnr = buf })
	if tree then
		local tagfile = M.tags_for(tree, name)
		if vim.bo[buf].tags == "" or vim.bo[buf].tags == vim.go.tags then
			vim.bo[buf].tags = tagfile
		end
		vim.b[buf].src_tree = tree
	end
	if not vim.b[buf].src_keys then
		vim.b[buf].src_keys = true
		local function map(lhs, rhs, desc, mode)
			vim.keymap.set(mode or "n", lhs, rhs, { buffer = buf, silent = true, nowait = true, desc = "src: " .. desc })
		end
		map("gd", M.goto_definition, "definition (server, else tags, else ripgrep)")
		map("gr", M.references, "references (server, else ripgrep)")
		map("<leader>rr", M.references, "references (server, else ripgrep)")
		map("<leader>k", M.hover, "hover")
		map("<leader>fs", symbols(false), "document symbols")
		map("<leader>fS", symbols(true), "workspace symbols")
		-- ctrl-g is "back" in every buffer of the tree, however it was opened
		-- (the files picker, gd, gr, a tag, :buffer): to the doc or menu that
		-- opened the tree (src.lua's M._back, recorded when Explore source ran,
		-- looked up when the key is pressed); a tree opened some other way
		-- goes to the alternate file.
		map("<C-g>", function()
			local back = (require("config.src")._back or {})[vim.b[buf].src_tree or tree or ""]
			if back then
				return vim.schedule(back)
			end
			if vim.fn.bufnr("#") > 0 and vim.fn.bufnr("#") ~= buf then
				vim.cmd("buffer #")
			else
				notify("src: nothing to go back to", vim.log.levels.INFO)
			end
		end, "back (to the doc or menu that opened this tree)")
		map("<leader>fk", readonly_note, "no formatting in source trees", { "n", "x" })
		map("==", readonly_note, "no formatting in source trees", { "n", "x" })
	end
	M.attach(buf)
end

-- ── the owner's servers stay out ────────────────────────────────────────────

-- Resolved vim.lsp.config tables we have wrapped (weak keys: a config that
-- vim.lsp.config() re-resolves is a new table and gets wrapped again).
local guarded = setmetatable({}, { __mode = "k" })

--- Wrap the root_dir of every config enabled with vim.lsp.enable so that it
--- never starts (or attaches) for a file under the src directory; other
--- files see exactly the original behaviour. Runs on the FileType of a
--- source-tree buffer, before Neovim's own enable handler (config/lsp.lua
--- creates this autocmd first), so it costs nothing in normal editing.
function M.guard_enabled()
	for name in pairs(vim.lsp._enabled_configs or {}) do
		local ok, cfg = pcall(function()
			return vim.lsp.config[name]
		end)
		if ok and type(cfg) == "table" and not guarded[cfg] then
			guarded[cfg] = true
			local orig = cfg.root_dir
			cfg.root_dir = function(bufnr, on_dir)
				if M.in_tree(bufnr) then
					return
				end
				if type(orig) == "function" then
					return orig(bufnr, on_dir)
				elseif type(orig) == "string" then
					return on_dir(orig)
				end
				-- nil root: Neovim then applies root_markers itself, as before
				return on_dir(nil)
			end
		end
	end
end

--- LspAttach safety net: a client that is not ours attached to a source
--- buffer, or one of ours attached elsewhere, is detached at once (and
--- stopped if that leaves it with no buffer).
function M.check_attach(buf, client)
	-- the in-process :Docs server (config/docs_ls.lua) has no diagnostics or
	-- edits and is opt-in; it may go anywhere
	if client.name == "docs" then
		return false
	end
	local mine, here = M.is_src_client(client), M.in_tree(buf)
	if mine == here then
		return false
	end
	vim.schedule(function()
		if vim.api.nvim_buf_is_valid(buf) and vim.lsp.buf_is_attached(buf, client.id) then
			pcall(vim.lsp.buf_detach_client, buf, client.id)
		end
		if next(client.attached_buffers or {}) == nil then
			client:stop()
		end
	end)
	return true
end

-- ── autocmds ────────────────────────────────────────────────────────────────

local function tree_has_loaded(tree, except)
	for _, b in ipairs(vim.api.nvim_list_bufs()) do
		if b ~= except and vim.api.nvim_buf_is_loaded(b) and M.tree_of(vim.api.nvim_buf_get_name(b)) == tree then
			return true
		end
	end
	return false
end

local did_setup = false
--- Called once from config/lsp.lua, before vim.lsp.enable.
function M.setup()
	if did_setup then
		return
	end
	did_setup = true
	local grp = vim.api.nvim_create_augroup("jb.src_lsp", { clear = true })
	-- Must be created before Neovim's "nvim.lsp.enable" FileType autocmd.
	vim.api.nvim_create_autocmd("FileType", {
		group = grp,
		callback = function(ev)
			if M.in_tree(ev.buf) then
				M.guard_enabled()
				M.setup_buffer(ev.buf)
			end
		end,
	})
	local pats = {}
	for _, p in ipairs(prefixes) do
		pats[#pats + 1] = p .. "*"
	end
	vim.api.nvim_create_autocmd({ "BufReadPost", "BufNewFile" }, {
		group = grp,
		pattern = pats,
		callback = function(ev)
			vim.bo[ev.buf].readonly = true
			vim.bo[ev.buf].modifiable = false
		end,
	})
	vim.api.nvim_create_autocmd("BufEnter", {
		group = grp,
		pattern = pats,
		callback = function(ev)
			local any = false
			for _, c in ipairs(src_clients({ bufnr = ev.buf })) do
				last_used[c.id] = uv.now()
				any = true
			end
			-- an evicted clangd comes back when its tree is visited again
			if not any and vim.b[ev.buf].src_keys then
				M.attach(ev.buf)
			end
		end,
	})
	vim.api.nvim_create_autocmd("BufUnload", {
		group = grp,
		pattern = pats,
		callback = function(ev)
			local tree = M.tree_of(vim.api.nvim_buf_get_name(ev.buf))
			if tree then
				vim.schedule(function()
					if not tree_has_loaded(tree, ev.buf) then
						M.stop_tree(tree)
					end
				end)
			end
		end,
	})
	vim.api.nvim_create_autocmd("LspProgress", {
		group = grp,
		callback = function(ev)
			local id = ev.data and ev.data.client_id
			local c = id and vim.lsp.get_client_by_id(id)
			if not (c and M.is_src_client(c)) then
				return
			end
			local p = ev.data.params or {}
			local v = p.value or {}
			local tok = tostring(p.token or "")
			local title = tostring(v.title or "")
			if tok:find("backgroundIndexProgress", 1, true) or title:lower():find("index", 1, true) then
				if v.kind == "begin" or v.kind == "report" then
					indexing[id] = true
				elseif v.kind == "end" then
					indexing[id] = nil
				end
			end
		end,
	})
	vim.api.nvim_create_autocmd("LspDetach", {
		group = grp,
		callback = function(ev)
			local c = vim.lsp.get_client_by_id(ev.data.client_id)
			if c and c:is_stopped() then
				indexing[c.id] = nil
			end
		end,
	})
	vim.api.nvim_create_autocmd("LspAttach", {
		group = grp,
		callback = function(ev)
			local client = vim.lsp.get_client_by_id(ev.data.client_id)
			if not client or M.check_attach(ev.buf, client) then
				return
			end
			if M.is_src_client(client) then
				-- <C-]> stays on ctags (Neovim would point tagfunc at the server)
				vim.schedule(function()
					if vim.api.nvim_buf_is_valid(ev.buf) then
						vim.bo[ev.buf].tagfunc = ""
					end
				end)
			end
		end,
	})
	vim.api.nvim_create_user_command("SrcPrepare", function(o)
		M.prepare_cmd(o.args)
	end, {
		nargs = "?",
		complete = function()
			return { "status", "force", "cancel" }
		end,
		desc = "Source tree: compile database / server setup (status|force|cancel)",
	})
end

-- ── src_prepare.py ──────────────────────────────────────────────────────────

local jobs = {} -- tree -> vim.SystemObj
M._jobs = jobs

local function script()
	return vim.fn.stdpath("config") .. "/Resources/tools/src_prepare.py"
end

--- Run src_prepare.py for `tree` in the background (niced inside the script),
--- with progress notifications; restart the tree's clients when it is done.
--- `project` is the first segment of the tree's name. cb(record) optional.
function M.prepare(project, tree, opts, cb)
	opts = opts or {}
	if jobs[tree] then
		return
	end
	if vim.fn.executable("python3") == 0 then
		return
	end
	local argv = { "python3", script(), project, tree }
	if opts.force then
		table.insert(argv, 3, "--force")
	end
	local label = vim.fn.fnamemodify(tree, ":t")
	local last_note = 0
	local skipped = false
	local function note(msg, level, force)
		local now = uv.now()
		if force or now - last_note > 4000 then
			last_note = now
			notify("Src prepare " .. label .. ": " .. msg, level or vim.log.levels.INFO)
		end
	end
	local ok, job = pcall(vim.system, argv, {
		text = true,
		stdout = function(_, data)
			for line in (data or ""):gmatch("[^\n]+") do
				local st, msg = line:match("^::step (%S+)%s*(.*)")
				if st then
					vim.schedule(function()
						if st == "skip" then
							skipped = true
						elseif st == "done" then
							note(msg, nil, true)
						elseif not opts.quiet then
							note(msg)
						end
					end)
				end
			end
		end,
	}, function(res)
		vim.schedule(function()
			jobs[tree] = nil
			local rec = prep_record(tree)
			if res.code ~= 0 and res.code ~= 3 and res.signal == 0 then
				note("failed (see " .. tree .. "/.src_prepare.log)", vim.log.levels.WARN, true)
			end
			if not skipped and res.code == 0 then
				M.restart_tree(tree)
			end
			-- kernel trees then get the every-arch database, in the background
			if rec and vim.tbl_contains(rec.kinds or {}, "kernel") and not M.kernel_cdb_done(tree) then
				M.kernel_cdb_all()
			end
			if cb then
				cb(rec, res)
			end
		end)
	end)
	if ok then
		jobs[tree] = job
	end
end

function M.prepare_cmd(arg)
	local buf = vim.api.nvim_get_current_buf()
	local tree = M.tree_of(vim.api.nvim_buf_get_name(buf)) or M.tree_of(vim.fn.getcwd() .. "/x")
	if not tree then
		return notify("Not in a source tree", vim.log.levels.WARN)
	end
	if arg == "cancel" then
		if M._kjobs[tree] then
			M._kjobs[tree]:kill(15)
			notify("KernelCompileDb cancelled (resumes on the next open)")
		end
		if jobs[tree] then
			jobs[tree]:kill(15)
			return notify("Src prepare cancelled")
		end
		return notify("No prepare running for this tree")
	elseif arg == "status" or arg == "" then
		local rec = prep_record(tree)
		if not rec then
			return notify("Not prepared yet" .. (jobs[tree] and " (running)" or ""))
		end
		local lines = { ("%s  %s  %s"):format(rec.describe or "?", rec.status or "?", table.concat(rec.kinds or {}, ",")) }
		for k, r in pairs(rec.results or {}) do
			local cov = r.coverage
			lines[#lines + 1] = ("  %s: %s%s%s"):format(k, r.mode or r.status or "",
				cov and (" — %d/%d files with an entry (%d real)"):format(cov.with_entry, cov.source_files, cov.with_real_entry) or "",
				r.degraded and (" [degraded: " .. r.degraded .. "]") or "")
		end
		if rec.missing_packages and #rec.missing_packages > 0 then
			lines[#lines + 1] = "  missing packages: " .. table.concat(rec.missing_packages, " ")
		end
		for _, c in ipairs(src_clients()) do
			if c.root_dir == tree then
				lines[#lines + 1] = "  client: " .. c.name .. " (id " .. c.id .. ")"
			end
		end
		return require("config.docs.msg").report(lines, "Src prepare")
	end
	local project = tree:sub(#root + 2):match("^[^/]+")
	M.prepare(project, tree, { force = arg == "force" })
end

-- ── kernel_cdb.py: every-file compile databases for kernel trees ────────────

local function tools_dir()
	return vim.fn.stdpath("config") .. "/Resources/tools"
end

--- The kernel tree that `path` is in (Kbuild + a Makefile with `VERSION =`
--- + scripts/clang-tools), for :Docs trees and the owner's checkouts alike.
function M.kernel_root(path)
	local dir = path and path ~= "" and vim.fs.dirname(vim.fs.normalize(path)) or vim.fn.getcwd()
	if vim.fn.isdirectory(path or "") == 1 then
		dir = path
	end
	while dir and dir ~= "/" and dir ~= "" do
		if uv.fs_stat(dir .. "/Kbuild") and uv.fs_stat(dir .. "/scripts/clang-tools") then
			local f = io.open(dir .. "/Makefile", "r")
			local head = f and f:read(400) or ""
			if f then
				f:close()
			end
			if head:match("\nVERSION = %d") or head:match("^VERSION = %d") then
				return dir
			end
		end
		local up = vim.fs.dirname(dir)
		if up == dir then
			break
		end
		dir = up
	end
	return nil
end

--- True when kernel_cdb.py wrote <tree>/compile_commands.json.
function M.kernel_cdb_done(tree)
	local f = io.open(tree .. "/.cdb/generated-by", "r")
	if not f then
		return false
	end
	local ok, d = pcall(vim.json.decode, f:read("*a"))
	f:close()
	return ok and type(d) == "table" and d.out == tree .. "/compile_commands.json"
end

local function cdb_is_ours(tree)
	if not uv.fs_stat(tree .. "/compile_commands.json") then
		return true
	end
	-- kernel_cdb.py's own, or src_prepare.py's in a :Docs tree
	return M.kernel_cdb_done(tree)
		or (M.is_src_path(tree .. "/") and uv.fs_stat(tree .. "/.src_prepare.json") ~= nil)
end

local kjobs = {} -- tree -> vim.SystemObj
M._kjobs = kjobs
-- tree -> { step = the last "::step" line, started, finished, code } (for
-- :KernelCompileDb status)
M._kstate = {}

--- Run kernel_cdb.py on `tree` in the background. opts.arches ("x86_64,arm64"),
--- opts.out (default: <tree>/compile_commands.json), cb(code).
function M.kernel_cdb(tree, opts, cb)
	opts = opts or {}
	if kjobs[tree] then
		return notify("KernelCompileDb: already running for " .. tree)
	end
	local argv = { "python3", tools_dir() .. "/kernel_cdb.py", tree }
	if opts.arches and opts.arches ~= "" then
		vim.list_extend(argv, { "--arch", opts.arches })
	end
	if opts.out then
		vim.list_extend(argv, { "--out", opts.out })
	end
	local label = vim.fn.fnamemodify(tree, ":~")
	local last = 0
	local st = { started = os.time(), arches = opts.arches }
	M._kstate[tree] = st
	local ok, job = pcall(vim.system, argv, {
		text = true,
		stdout = function(_, data)
			for line in (data or ""):gmatch("[^\n]+") do
				local msg = line:match("^::step (.*)") or line:match("^::missing (.*)")
				if msg then
					st.step = msg
					vim.schedule(function()
						local now = uv.now()
						if opts.verbose ~= false and (now - last > 3000 or msg:match("^done") or msg:match("entries recorded")) then
							last = now
							notify("KernelCompileDb " .. label .. ": " .. msg)
						end
					end)
				end
			end
		end,
	}, function(res)
		vim.schedule(function()
			kjobs[tree] = nil
			st.finished, st.code, st.signal = os.time(), res.code, res.signal
			if res.code == 3 then
				notify("KernelCompileDb: missing tools:\n" .. (res.stderr or ""), vim.log.levels.WARN)
			elseif res.code ~= 0 and res.signal == 0 then
				notify("KernelCompileDb failed for " .. label .. " (see " .. tree .. "/.cdb/make-*.log)",
					vim.log.levels.WARN)
			end
			if cb then
				cb(res.code, res)
			end
		end)
	end)
	if ok then
		kjobs[tree] = job
	end
end

--- :KernelCompileDb [arches|cancel|status]: the current buffer's kernel tree (or
--- the cwd's). The database goes to <tree>/compile_commands.json only if
--- there is none or it was made by this tool / src_prepare; a real build's
--- database is replaced only when you say so, after a backup.
M.KERNEL_ARCHES = { "x86_64", "arm64", "riscv", "arm", "powerpc", "s390", "loongarch", "mips" } -- (kernel_cdb.py's)
-- One row on the database of `tree`: running (its last step), the last run's
-- result in this session, or what is on disk.
function M.kernel_cdb_status(tree)
	local label = vim.fn.fnamemodify(tree, ":~")
	local st = M._kstate[tree]
	if kjobs[tree] then
		return ("KernelCompileDb %s: running for %ds%s"):format(label, os.time() - (st and st.started or os.time()),
			st and st.step and ("; " .. st.step) or "")
	end
	local parts = {}
	if st and st.finished then
		parts[#parts + 1] = ("last run %s (%s)"):format(st.code == 0 and "finished" or (st.signal ~= 0 and "cancelled")
			or ("failed, exit " .. tostring(st.code)), os.date("%H:%M", st.finished))
	end
	local okm, meta = pcall(function()
		local fh = assert(io.open(tree .. "/.cdb/generated-by", "r"))
		local d = vim.json.decode(fh:read("*a"))
		fh:close()
		return d
	end)
	local db = uv.fs_stat(tree .. "/compile_commands.json")
	if M.kernel_cdb_done(tree) and db then
		parts[#parts + 1] = ("database by kernel_cdb.py%s, %.0f MB"):format(okm and meta.at and (" at " .. meta.at:gsub("T", " ")) or "",
			db.size / 1048576)
	elseif db then
		parts[#parts + 1] = "compile_commands.json from another build"
	else
		parts[#parts + 1] = "no database yet (:KernelCompileDb builds it)"
	end
	local done = {}
	for _, a in ipairs(M.KERNEL_ARCHES) do
		if uv.fs_stat(tree .. "/.cdb/" .. a) then
			done[#done + 1] = a
		end
	end
	if #done > 0 then
		parts[#parts + 1] = "arches: " .. table.concat(done, ",")
	end
	return ("KernelCompileDb %s: %s"):format(label, table.concat(parts, "; "))
end

function M.kernel_cdb_cmd(fargs)
	local arg = table.concat(fargs or {}, ",")
	local tree = M.kernel_root(vim.api.nvim_buf_get_name(0)) or M.kernel_root(vim.fn.getcwd() .. "/x")
	if not tree then
		return notify("KernelCompileDb: not in a kernel tree", vim.log.levels.WARN)
	end
	if arg == "status" then
		return notify(M.kernel_cdb_status(tree))
	end
	-- (anything else must be arch names: "status" was once run as an arch)
	if arg ~= "" and arg ~= "cancel" then
		local bad = {}
		for a in arg:gmatch("[^,%s]+") do
			if not vim.tbl_contains(M.KERNEL_ARCHES, a) then
				bad[#bad + 1] = a
			end
		end
		if #bad > 0 then
			return notify(("KernelCompileDb: unknown %s (status, cancel, or arches: %s)"):format(table.concat(bad, ", "),
				table.concat(M.KERNEL_ARCHES, " ")), vim.log.levels.WARN)
		end
	end
	if arg == "cancel" then
		if kjobs[tree] then
			kjobs[tree]:kill(15)
			return notify("KernelCompileDb cancelled (finished arches are kept; rerun resumes)")
		end
		return notify("KernelCompileDb: nothing running for " .. tree)
	end
	local dest = tree .. "/compile_commands.json"
	local out
	if not cdb_is_ours(tree) then
		local ans = vim.fn.confirm(
			dest .. " was not made by kernel_cdb.py (a real build's?).\nReplace it (a backup is kept)?",
			"&Replace\n&Write beside it (.cdb/compile_commands.json)\n&Cancel", 3)
		if ans == 3 or ans == 0 then
			return
		end
		if ans == 1 then
			local bak = dest .. ".bak-" .. os.date("%Y%m%d-%H%M%S")
			local okc = uv.fs_copyfile(dest, bak)
			if not okc then
				return notify("KernelCompileDb: could not back up " .. dest, vim.log.levels.ERROR)
			end
			notify("KernelCompileDb: backed up to " .. bak)
		else
			out = tree .. "/.cdb/compile_commands.json"
		end
	end
	M.kernel_cdb(tree, { arches = arg, out = out }, function(code)
		if code == 0 and M.tree_of(tree .. "/x") then
			M.restart_tree(M.tree_of(tree .. "/x"))
		end
	end)
end

--- Every kernel tree under the src directory, newest version first, gets
--- kernel_cdb.py once (in the background, one at a time). Started after a
--- kernel tree's quick src_prepare; trees already done are skipped, and an
--- interrupted one resumes at its next unfinished arch.
local kqueue_running, kqueue_no_tools = false, false
function M.kernel_cdb_all()
	if kqueue_running or kqueue_no_tools then
		return
	end
	local trees = {}
	for _, pat in ipairs({ "linux/*", "android-kernel/*", "*" }) do
		for _, d in ipairs(vim.fn.glob(root .. "/" .. pat, false, true)) do
			if vim.fn.isdirectory(d .. "/.git") == 1 and M.kernel_root(d) == d
				and not M.kernel_cdb_done(d) then
				trees[#trees + 1] = d
			end
		end
	end
	trees = vim.fn.uniq(vim.fn.sort(trees))
	local function vkey(p)
		local t = {}
		for n in vim.fs.basename(p):gmatch("%d+") do
			t[#t + 1] = tonumber(n)
		end
		return t
	end
	table.sort(trees, function(a, b)
		local x, y = vkey(a), vkey(b)
		for i = 1, math.max(#x, #y) do
			if (x[i] or -1) ~= (y[i] or -1) then
				return (x[i] or -1) > (y[i] or -1)
			end
		end
		return a < b
	end)
	if #trees == 0 then
		return
	end
	kqueue_running = true
	local i = 0
	local function nxt()
		i = i + 1
		local t = trees[i]
		if not t then
			kqueue_running = false
			return
		end
		M.kernel_cdb(t, { verbose = true }, function(code)
			if code == 0 then
				M.restart_tree(t)
			end
			if code == 3 then -- tools missing: not again this session
				kqueue_running, kqueue_no_tools = false, true
				return
			end
			nxt()
		end)
	end
	nxt()
end

return M
