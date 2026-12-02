-- What the :Docs viewer shows, dumped without a terminal.
--
--   nvim --headless -l Resources/tools/docs_dump.lua page <file> [dir] [outdir]
--   nvim --headless -l Resources/tools/docs_dump.lua roots <outfile.json>
--   nvim --headless -l Resources/tools/docs_dump.lua walk <entry> <outdir> [opts]
--
-- Everything goes through the REAL code paths of lua/config/docs.lua:
--   * a page is opened by the provider's own picker action (or M._page /
--     M._open for `page`), and what is dumped is the viewer buffer itself:
--     its lines after delinking, the link table, filetype, conceal settings,
--     whether render-markdown attached, the buffer-local keymaps;
--   * pickers are driven non-interactively: fzf-lua's fzf_exec / fzf_live are
--     replaced by a recorder, so every picker a provider would show is
--     captured (entries, prompt, previewer) and its default action is invoked
--     on chosen rows (first, middle, last, the largest page; for a version
--     picker the newest five plus the oldest), level after level;
--   * the preview of a page comes from the picker's own previewer: the
--     DocsGrepPreviewer class (:DocsGrep / :DocsFile / :DocsSymbol, and, with
--     a per-picker row reader, pick_files and the web / site indexes), fzf-lua's
--     stock "builtin" file preview (the raw file) where a picker still uses it,
--     or nothing; a page-list row's preview is compared with the page it opens;
--   * `gd`, <CR>, <leader>fs and ctrl-g (back) are the buffer-local keymaps' callbacks.
--   * search probes run :DocsGrep itself (docs_grep -> fzf_live recorder ->
--     the command it would run, its default action) and are cross-checked
--     against require("config.docs")._grep_pipeline.
--
-- `walk` entries: a root provider key (`kernel`, `bcc`, ...), or `books/<title>`
-- for one book of the Books menu. Options:
--   --pages N       pages to open per picker level (default 3, plus largest)
--   --probe-pages N pages per scope that get search probes (default 2)
--   --clone         allow a provider's first-open git clone (small repos
--                   only, newest version only; never kernel/LLVM-size trees)
--   --no-search     skip search probes
-- Network jobs that the audit must never start are refused and recorded:
-- site builds (docsbuild.py site), kernel-size clones, the kernel API build,
-- the background pandoc prewarm, `:Docs update`, and config.src.open (Explore
-- source) is recorded, not run.
--
-- Output: <outdir>/<entry-slug>.json plus <outdir>/pages/<slug>__<n>.{md,src.md}
-- (.md = buffer lines as displayed; .src.md = the same lines with each link's
-- destination put back, i.e. the markdown the viewer rendered).

local config = vim.fn.stdpath("config")
vim.opt.rtp:prepend(config)
-- DOCS_DUMP_RTP: a directory with lua/config/docs.lua to test instead (a patch)
if os.getenv("DOCS_DUMP_RTP") then vim.opt.rtp:prepend(os.getenv("DOCS_DUMP_RTP")) end
local lazy = vim.fn.stdpath("data") .. "/lazy"
for _, p in ipairs({ "fzf-lua", "render-markdown.nvim", "oil.nvim", "snacks.nvim" }) do
	if vim.fn.isdirectory(lazy .. "/" .. p) == 1 then
		vim.opt.rtp:append(lazy .. "/" .. p)
	end
end
vim.g.mapleader = " "
vim.o.columns = 300
vim.o.lines = 80
vim.o.swapfile = false
vim.o.shortmess = vim.o.shortmess .. "F"

local A = arg or {}
local mode = A[1]
-- NVIM_DOCS_DATA / NVIM_DOCS_FROZEN override this tool's own idea of the two
-- roots (docs.lua itself still uses stdpath()).
local data_root = os.getenv("NVIM_DOCS_DATA") or (vim.fn.stdpath("data") .. "/docs")
local frozen_root = os.getenv("NVIM_DOCS_FROZEN") or (config .. "/Resources/docs")

-- ── recorders ──────────────────────────────────────────────────────────────
local R = {
	captures = {}, -- every fzf_exec / fzf_live call, in order
	notes = {}, -- every vim.notify
	blocked = {}, -- refused vim.system jobs
	jobs = {}, -- jobs allowed through (summary)
	src_opens = {}, -- config.src.open calls (Explore source)
	inputs = {},
}
local OPT = { clone = false, pages = 3, probe_pages = 2, search = true, budget = 700 }
local T0 = vim.uv.hrtime()
local function over_budget() return (vim.uv.hrtime() - T0) / 1e9 > OPT.budget end
local allow_branch_clone = false

local real_notify = vim.notify
vim.notify = function(msg, level)
	R.notes[#R.notes + 1] = { msg = tostring(msg), level = level or vim.log.levels.INFO }
end
vim.notify_once = vim.notify

vim.ui.input = function(o, cb)
	R.inputs[#R.inputs + 1] = o and o.prompt or ""
	local q = os.getenv("DOCS_DUMP_INPUT") or "map"
	vim.schedule(function() cb(q) end)
end
vim.ui.open = function(url)
	R.notes[#R.notes + 1] = { msg = "ui.open " .. tostring(url), level = 2 }
	return nil, nil
end

package.loaded["config.src"] = {
	open = function(name, url, _, _, ref)
		R.src_opens[#R.src_opens + 1] = { name = name, url = url, ref = ref }
	end,
	-- (an installed package's directory: pydoc's Browse source)
	open_dir = function(dir, opts)
		R.src_opens[#R.src_opens + 1] = { name = dir, url = "file://" .. dir, ref = opts and opts.file or nil }
		return (opts and opts.tagfile) or ""
	end,
}

-- Repos too large for a first-open clone in an audit (kernel-size trees).
local BIG = {
	"torvalds/linux", "llvm/llvm-project", "llvm-project", "kernel_common", "gcc-mirror/gcc", "NetBSD/src",
	"lkl/linux", "NationalSecurityAgency/ghidra", "github/codeql", "qemu/qemu", "IntelLabs/kafl.linux",
	"nyx-fuzz/KVM-Nyx", "u-boot/u-boot", "coreboot/coreboot", "tianocore/edk2", "xen-project/xen",
	"AFLplusplus/qemuafl", "nyx-fuzz/QEMU-Nyx", "IntelLabs/kafl.qemu", "AFLplusplus/qemu-libafl-bridge",
	"rust-lang/rust",
}
local real_system = vim.system
local function fake_job(on_exit, why)
	local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED by docs_dump: " .. why }
	if on_exit then
		vim.schedule(function() on_exit(res) end)
	end
	return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
end
vim.system = function(cmd, opts, on_exit)
	if type(opts) == "function" then
		on_exit, opts = opts, nil
	end
	local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
	local why
	if s:find("docsbuild.py", 1, true) and (s:find(" site ", 1, true) or s:find(" update", 1, true)) then
		why = "site build / update"
	elseif s:find("setsid", 1, true) and s:find("prewarm", 1, true) then
		why = "background prewarm"
	elseif type(cmd) == "table" and cmd[4] == "api" then
		why = "kernel API build"
	elseif s:find("docsbuild.py", 1, true) then
		-- set / site / symbols / update builds, and `page` (a network fetch)
		why = "docsbuild (build or download)"
	elseif s:find("_build%.py") or s:find("_build%.sh") then
		-- ghidra_api_build.py, source_api_build.py, cppreference_build.py,
		-- api_build.sh, pdf_build.sh, dt_bindings_build.py, ...
		why = "build script " .. (s:match("([%w_]+_build%.%a+)") or "")
	elseif s:find("curl", 1, true) or s:find("wget", 1, true) then
		why = "download (curl/wget)"
	elseif s:find("git pull", 1, true) or s:find("git -C %S+ fetch") or s:find("git fetch", 1, true) then
		why = "git update"
	elseif s:find("clone", 1, true) and s:find("git", 1, true) then
		local url = (s:match("clone[^\n]-(https://[^%s']+)") or ""):gsub("'", "")
		for _, b in ipairs(BIG) do
			if url:find(b, 1, true) then
				why = "kernel-size clone " .. url
			end
		end
		if not why and not OPT.clone then
			why = "clone not allowed (" .. url .. ")"
		end
		if not why and s:find("--branch", 1, true) and not allow_branch_clone then
			why = "version not downloaded (" .. url .. ")"
		end
		if not why then
			R.jobs[#R.jobs + 1] = "clone " .. url
		end
	end
	if why then
		R.blocked[#R.blocked + 1] = { why = why, cmd = s:sub(1, 300) }
		return fake_job(on_exit, why)
	end
	return real_system(cmd, opts, on_exit)
end

-- fzf-lua: the real module (its previewer classes are needed), with the two
-- launchers replaced by the recorder.
local fzf = require("fzf-lua")
local function capture(kind, entries, opts)
	R.captures[#R.captures + 1] = { kind = kind, entries = entries, opts = opts or {} }
end
fzf.fzf_exec = function(entries, opts) capture("exec", entries, opts) end
fzf.fzf_live = function(fn, opts) capture("live", fn, opts) end
fzf.treesitter = function() capture("treesitter", {}, {}) end
fzf.get_last_query = function() return "" end

-- render-markdown, set up the way lazy.nvim would (lua/plugins/render-markdown.lua).
pcall(function()
	local spec = dofile(config .. "/lua/plugins/render-markdown.lua")
	vim.g.render_markdown_config = spec.opts or {}
	vim.cmd("runtime! plugin/render-markdown.lua")
end)

local docs = require("config.docs")

-- ── helpers ────────────────────────────────────────────────────────────────
local function slug(s)
	return (s:gsub("[^%w%-%.]+", "_"):sub(1, 80))
end

local function wait(ms, cond)
	return vim.wait(ms, cond or function() return false end, 30)
end

local function shell_lines(cmd, cwd)
	local r = real_system({ "sh", "-c", cmd }, { text = true, cwd = cwd, timeout = 120000 }):wait()
	return vim.split(r.stdout or "", "\n", { trimempty = true })
end

local function viewer()
	for _, w in ipairs(vim.api.nvim_list_wins()) do
		if vim.w[w].docs_viewer then
			-- the most recent docs:// buffer wins when several viewers exist
		end
	end
	local best, bseq, bwin
	for _, w in ipairs(vim.api.nvim_list_wins()) do
		local b = vim.api.nvim_win_get_buf(w)
		local seq = tonumber(vim.api.nvim_buf_get_name(b):match("^docs://(%d+)/"))
		if seq and (not bseq or seq > bseq) then
			best, bseq, bwin = b, seq, w
		end
	end
	return best, bwin, bseq
end

local function bmap(buf, lhs_pat, desc_pat)
	if not (buf and vim.api.nvim_buf_is_valid(buf)) then return nil end
	for _, m in ipairs(vim.api.nvim_buf_get_keymap(buf, "n")) do
		if (lhs_pat and m.lhs == lhs_pat) or (desc_pat and m.desc and m.desc:find(desc_pat)) then
			return m
		end
	end
end

local function page_ready(prev_seq)
	return function()
		local b, _, seq = viewer()
		return b and seq and (not prev_seq or seq > prev_seq) and bmap(b, "<C-G>") ~= nil
	end
end

-- Run fn(); wait until it produced something: a new picker, a new page, a
-- notification, or a blocked job. Returns a table describing the outcome.
local function act(fn, timeout, extra)
	local nc, nn, nb, ns = #R.captures, #R.notes, #R.blocked, #R.src_opens
	local _, _, seq = viewer()
	local ok, err = pcall(fn)
	local function changed()
		return #R.captures > nc or page_ready(seq)() or #R.blocked > nb or #R.src_opens > ns
			or (#R.notes > nn and R.notes[#R.notes].level >= vim.log.levels.WARN)
			or (extra and extra())
	end
	if ok then
		timeout = timeout or 30000
		if not wait(math.min(timeout, 20000), changed) and timeout > 20000 then
			-- a long job announced itself (a clone, an index fetch, a build)
			local busy = false
			for i = nn + 1, #R.notes do
				if R.notes[i].msg:find("Cloning") or R.notes[i].msg:find("Fetching") or R.notes[i].msg:find("uilding") or R.notes[i].msg:find("Opening") then busy = true end
			end
			if busy then wait(timeout - 20000, changed) end
		end
	end
	wait(120)
	local out = { err = (not ok) and tostring(err) or nil, notes = {} }
	for i = nn + 1, #R.notes do
		out.notes[#out.notes + 1] = R.notes[i].msg
	end
	if #R.blocked > nb then
		out.blocked = R.blocked[#R.blocked].why
	end
	if #R.src_opens > ns then
		out.src = R.src_opens[#R.src_opens]
	end
	if page_ready(seq)() then
		out.page = true
	end
	if #R.captures > nc then
		out.capture = R.captures[#R.captures]
	end
	return out
end

local function capture_rows(c)
	if type(c.entries) == "table" then
		return c.entries
	end
	if type(c.entries) == "string" then
		return shell_lines(c.entries, c.opts.cwd)
	end
	return {}
end

-- The markdown the viewer rendered: put each delinked destination back.
local function relink(lines, links)
	if not links then return lines end
	local out = {}
	for i, l in ipairs(lines) do
		local spans = links[i]
		if spans then
			local pieces, last = {}, 1
			for _, sp in ipairs(spans) do
				pieces[#pieces + 1] = l:sub(last, sp[1] - 1)
				pieces[#pieces + 1] = "[" .. l:sub(sp[1], sp[2]) .. "](" .. sp[3] .. ")"
				last = sp[2] + 1
			end
			pieces[#pieces + 1] = l:sub(last)
			out[i] = table.concat(pieces)
		else
			out[i] = l
		end
	end
	return out
end

local function rm_state(buf)
	local att, en = false, false
	pcall(function() att = require("render-markdown.core.manager").attached(buf) end)
	pcall(function() en = require("render-markdown.state").get(buf).enabled and true or false end)
	return att, en
end

-- Snapshot of the page in the viewer.
local function snapshot()
	local buf, win = viewer()
	if not buf then return nil end
	local lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false)
	local links = docs._links[buf]
	local nlinks = 0
	for _, sp in pairs(links or {}) do nlinks = nlinks + #sp end
	local att, en = rm_state(buf)
	local maps = {}
	for _, m in ipairs(vim.api.nvim_buf_get_keymap(buf, "n")) do
		maps[#maps + 1] = m.lhs:gsub("^ ", "<leader>")
	end
	return {
		buf = buf, win = win,
		title = vim.api.nvim_buf_get_name(buf):gsub("^docs://%d+/", ""),
		ft = vim.bo[buf].filetype,
		conceallevel = vim.wo[win].conceallevel,
		concealcursor = vim.wo[win].concealcursor,
		wrap = vim.wo[win].wrap,
		dir = vim.b[buf].docs_dir,
		src = vim.b[buf].docs_src,
		rm_attached = att, rm_enabled = en,
		nlines = #lines, nlinks = nlinks,
		keymaps = maps,
		cursor = vim.api.nvim_win_get_cursor(win)[1],
		lines = lines, links = links,
	}
end

-- ── gd on a sample of links ────────────────────────────────────────────────
local function sha_of(url)
	return vim.fn.sha256((url:gsub("#.*$", "")))
end
local function cached(url)
	-- the URL forms follow_link's external() also tries: a site's page is
	-- cached under the URL its index gave (trailing slash, ".html"), a page
	-- rendered on the fly under its URL plus docs._web_rev
	local u = url:gsub("#.*$", "")
	local forms = { url, u, u .. "/", (u:gsub("/$", "")), u .. ".html", (u:gsub("%.html$", "")) }
	if docs and docs._web_rev then table.insert(forms, 1, u .. docs._web_rev) end
	for _, form in ipairs(forms) do
		for _, root in ipairs({ frozen_root, data_root }) do
			local f = root .. "/.webcache/" .. sha_of(form) .. ".txt"
			if vim.fn.filereadable(f) == 1 then return f end
		end
	end
end

local reopen_page -- set per page: re-open the page under test

local function classify(dest)
	if dest:match("^#") then return "fragment" end
	if dest:match("^%a[%w+.-]*://") or dest:match("^mailto:") then
		return cached(dest) and "external-cached" or "external"
	end
	return "internal"
end

local function gd_checks(snap)
	local out = {}
	local gdmap = bmap(snap.buf, "gd")
	local spans = {}
	for lnum, sps in pairs(snap.links or {}) do
		for _, sp in ipairs(sps) do
			spans[#spans + 1] = { lnum = lnum, sp = sp, kind = classify(sp[3]) }
		end
	end
	table.sort(spans, function(a, b) return a.lnum < b.lnum end)
	if #spans > 0 and not gdmap then
		out[#out + 1] = { kind = "all", result = "NO_GD", detail = #spans .. " links shown (underlined) but gd is not mapped: links cannot be followed" }
		return out
	end
	-- up to 2 of each kind
	local per, picked = {}, {}
	for _, s in ipairs(spans) do
		per[s.kind] = (per[s.kind] or 0) + 1
		if per[s.kind] <= 2 then picked[#picked + 1] = s end
	end
	for _, s in ipairs(picked) do
		local b, w = viewer()
		if b ~= snap.buf then
			if not reopen_page then break end
			reopen_page()
			b, w = viewer()
			if not b then break end
		end
		pcall(vim.api.nvim_set_current_win, w)
		pcall(vim.api.nvim_win_set_cursor, w, { s.lnum, s.sp[1] - 1 })
		local before = vim.api.nvim_win_get_cursor(w)[1]
		local m = bmap(b, "gd")
		local nn0 = #R.notes
		local o = act(function() vim.api.nvim_win_call(w, function() m.callback() end) end, 15000, function()
			return #R.notes > nn0 or (vim.api.nvim_win_is_valid(w) and vim.api.nvim_win_get_cursor(w)[1] ~= before)
		end)
		local r = { kind = s.kind, dest = s.sp[3], line = s.lnum, text = (snap.lines[s.lnum] or ""):sub(s.sp[1], s.sp[2]) }
		local nb, nw = viewer()
		if o.page and nb ~= b then
			r.result = "OPENED"
			r.opened = vim.api.nvim_buf_get_name(nb):gsub("^docs://%d+/", "")
			local cur = vim.api.nvim_win_get_cursor(nw)[1]
			r.cursor = cur
			r.cursor_text = (vim.api.nvim_buf_get_lines(nb, cur - 1, cur, false)[1] or ""):sub(1, 120)
			local frag = s.sp[3]:match("#(.+)$")
			wait(200)
			cur = vim.api.nvim_win_get_cursor(nw)[1]
			r.cursor = cur
			r.cursor_text = (vim.api.nvim_buf_get_lines(nb, cur - 1, cur, false)[1] or ""):sub(1, 120)
			if frag then
				frag = frag:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)
				local nsrc = vim.b[nb].docs_src
				local anc = nsrc and nsrc:gsub("%.[%w]+$", ".anc")
				local aline
				if anc and vim.fn.filereadable(anc) == 1 then
					for _, row in ipairs(vim.fn.readfile(anc)) do
						local id, n = row:match("^(.-)\t(%d+)$")
						if id == frag then aline = tonumber(n) break end
					end
				end
				r.anchor_line = aline
				if aline and aline ~= cur then
					r.result = "OPENED_ANCHOR_WRONG_LINE"
				elseif not aline and cur == 1 then
					r.result = "OPENED_ANCHOR_NOT_FOUND"
				end
			end
			if s.kind == "external" then
				r.result = "OPENED_UNEXPECTED"
			end
		elseif nb == b and s.kind == "fragment" then
			local cur = vim.api.nvim_win_get_cursor(w)[1]
			r.cursor = cur
			r.cursor_text = (snap.lines[cur] or ""):sub(1, 120)
			local miss = false
			for _, n in ipairs(o.notes) do
				if n:find("No such place", 1, true) then miss = true end
			end
			if miss then
				r.result = "ANCHOR_NOT_FOUND"
			elseif cur == before and before ~= 1 then
				r.result = "NO_MOVE"
			elseif vim.trim(r.cursor_text) == "" then
				r.result = "LANDED_BLANK"
			else
				r.result = "JUMPED"
			end
		else
			local msg = table.concat(o.notes, " | ")
			r.notes = msg
			if msg:find("External link", 1, true) then
				r.result = (s.kind == "external-cached") and "CACHED_NOT_OPENED" or "EXTERNAL_OK"
			elseif msg:find("not found", 1, true) or msg:find("No link", 1, true) then
				r.result = "NOT_FOUND"
			elseif msg:find("escapes", 1, true) then
				r.result = "ESCAPES"
			elseif o.err then
				r.result = "ERROR"
				r.notes = o.err
			elseif msg:find("Not a text document", 1, true) then
				r.result = "BINARY_TARGET"
			else
				r.result = "NOTHING"
			end
		end
		out[#out + 1] = r
	end
	return out
end

-- man pages: gd on a cross-reference word (SEE ALSO), opened in a new split.
local function man_gd(snap)
	local m = bmap(snap.buf, "gd")
	if not m then return { result = "NO_GD" } end
	local target_l, target_c, word
	local in_see = false
	for i, l in ipairs(snap.lines) do
		if l:match("^SEE ALSO") then in_see = true
		elseif in_see and l:match("^%u") then break
		elseif in_see then
			local s, w = l:match("()([%a_][%w_%-%.]*)%(%d")
			if w then target_l, target_c, word = i, s - 1, w break end
		end
	end
	if not target_l then
		for i, l in ipairs(snap.lines) do
			local s, w = l:match("()([%a_][%w_]*)%(%d%a*%)")
			if w and i > 3 then target_l, target_c, word = i, s - 1, w break end
		end
	end
	if not target_l then return { result = "NO_XREF" } end
	vim.api.nvim_set_current_win(snap.win)
	vim.api.nvim_win_set_cursor(snap.win, { target_l, target_c })
	local nn0 = #R.notes
	local o = act(function() vim.api.nvim_win_call(snap.win, function() m.callback() end) end, 15000, function() return #R.notes > nn0 end)
	local nb = viewer()
	local r = { word = word, line = target_l }
	if o.page and nb ~= snap.buf then
		r.result = "OPENED"
		r.ft = vim.bo[nb].filetype
		r.title = vim.api.nvim_buf_get_name(nb):gsub("^docs://%d+/", "")
		r.first = vim.api.nvim_buf_get_lines(nb, 0, 3, false)
	else
		r.result = "NOTHING"
		r.notes = table.concat(o.notes, " | ")
	end
	return r
end

-- <leader>fs: the table of contents picker, and a jump through it.
local function toc_check(snap)
	local m = bmap(snap.buf, nil, "table of contents")
	if not m then return { result = "NO_MAP" } end
	vim.api.nvim_set_current_win(snap.win)
	local nn0 = #R.notes
	local o = act(function() vim.api.nvim_win_call(snap.win, function() m.callback() end) end, 5000, function() return #R.notes > nn0 end)
	if o.err then
		return { result = "ERROR", err = o.err:sub(1, 200) }
	end
	if not o.capture then
		return { result = "NONE", notes = table.concat(o.notes, " | ") }
	end
	if o.capture.kind == "treesitter" then
		return { result = "TREESITTER" }
	end
	local rows = capture_rows(o.capture)
	local r = { result = "OK", n = #rows, sample = vim.list_slice(rows, 1, 5) }
	if #rows > 0 then
		local row = rows[math.max(1, math.floor(#rows / 2))]
		local lnum = tonumber(row:match("^(%d+)"))
		pcall(o.capture.opts.actions.default, { row })
		wait(50)
		local cur = vim.api.nvim_win_get_cursor(snap.win)[1]
		r.jump_row, r.jump_line = row, cur
		r.jump_text = (vim.api.nvim_buf_get_lines(snap.buf, cur - 1, cur, false)[1] or ""):sub(1, 120)
		if cur ~= lnum then r.result = "JUMP_WRONG" end
		-- headings the TOC missed: markdown headings outside fences
		if snap.ft == "markdown" then
			local fence, missed = false, 0
			local listed = {}
			for _, rw in ipairs(rows) do listed[tonumber(rw:match("^(%d+)"))] = true end
			for i, l in ipairs(snap.lines) do
				if l:match("^%s*```") or l:match("^%s*~~~") then fence = not fence
				elseif not fence and l:match("^#+%s") and not listed[i] then missed = missed + 1 end
			end
			-- and comment lines in code that it took for headings
			local fake = 0
			fence = false
			for i, l in ipairs(snap.lines) do
				if l:match("^%s*```") or l:match("^%s*~~~") then fence = not fence
				elseif fence and listed[i] then fake = fake + 1 end
			end
			r.missed, r.fake_in_code = missed, fake
			if fake > 0 then r.result = "CODE_AS_HEADING" end
		end
	end
	return r
end

-- ── preview ────────────────────────────────────────────────────────────────
local previewer_class
local function docs_previewer_class(spec)
	if type(spec) == "table" and spec._ctor then
		return spec._ctor()
	end
end

-- What the DocsGrepPreviewer would put in the preview for `disp`.
local function preview_for(cls, disp)
	local obj = setmetatable({}, { __index = cls })
	local ok, e = pcall(obj.parse_entry, obj, disp)
	if not ok then return nil, "parse_entry error: " .. tostring(e) end
	if e and e._scratch_buf then
		local lines = vim.api.nvim_buf_get_lines(e._scratch_buf, 0, -1, false)
		pcall(vim.api.nvim_buf_delete, e._scratch_buf, { force = true })
		return { kind = "docs", lines = lines, line = e.line, md = e._docs_md }
	end
	if e and e.path then
		local okr, lines = pcall(vim.fn.readfile, e.path)
		return { kind = "raw-file", lines = okr and lines or {}, line = e.line, path = e.path }
	end
	return nil, "no preview"
end

local function compare(a, b)
	-- -> nil when equal, else the first differing line
	local n = math.max(#a, #b)
	for i = 1, n do
		if a[i] ~= b[i] then
			return { line = i, preview = a[i], page = b[i], npreview = #a, npage = #b }
		end
	end
end

-- DocsFile entries for a scope, with the internal map.
local fe_cache = {}
local function file_entries(scope)
	-- not cached: grep_entry_map is shared by :DocsGrep / :DocsFile, and a
	-- probe in between replaces it
	local key = tostring(scope)
	local nc = #R.captures
	local entries, map = docs._file_entries(scope)
	-- _file_entries swaps docs_fzf_exec out, so the previewer spec is taken
	-- from a real docs_file run in a scratch buffer instead
	local spec
	if not previewer_class then
		local b = vim.api.nvim_create_buf(false, true)
		vim.api.nvim_buf_call(b, function()
			vim.b[b].docs_dir = scope
			pcall(function() vim.cmd("DocsFile") end)
		end)
		if #R.captures > nc then
			spec = R.captures[#R.captures].opts.previewer
			previewer_class = docs_previewer_class(spec)
			table.remove(R.captures)
		end
		pcall(vim.api.nvim_buf_delete, b, { force = true })
	end
	local bypath = {}
	for _, d in ipairs(entries) do
		local info = map[d]
		if info and info.path then
			local p = vim.fs.normalize(info.path)
			bypath[p] = bypath[p] or d
		end
	end
	fe_cache[key] = { entries = entries, map = map, bypath = bypath }
	return fe_cache[key]
end

local function docsfile_preview(snap)
	local path = snap.src
	if not path then return { result = "NO_SRC" } end
	local fe = file_entries(snap.dir)
	local disp = fe.bypath[vim.fs.normalize(path)]
	if not disp then
		return { result = "NOT_IN_DOCSFILE", n = #fe.entries }
	end
	if not previewer_class then return { result = "NO_PREVIEWER" } end
	local pv, err = preview_for(previewer_class, disp)
	if not pv then return { result = "ERROR", err = err } end
	local diff = compare(pv.lines, snap.lines)
	return { result = diff and "DIFFERS" or "SAME", kind = pv.kind, diff = diff, entry = disp }
end

-- ── search probes ──────────────────────────────────────────────────────────
local function plain(s)
	s = s:gsub("\\(%p)", "%1")
	s = s:gsub("`", ""):gsub("%*%*", ""):gsub("__", "")
	return vim.trim(s)
end

local function pick_probes(snap)
	local L = snap.lines
	local probes = {}
	local fence = false
	local prose = {}
	for i, l in ipairs(L) do
		if l:match("^%s*```") or l:match("^%s*~~~") then
			fence = not fence
		elseif not fence then
			prose[#prose + 1] = i
		end
	end
	local function add(kind, q, line)
		if q and #q >= 3 and #q <= 80 then
			probes[#probes + 1] = { kind = kind, q = q, line = line }
		end
	end
	-- heading
	for _, i in ipairs(prose) do
		local h = L[i]:match("^#+%s+(.+)$")
		if snap.ft ~= "markdown" and not h then
			if L[i]:match("^%u[%u ]+$") == nil and #vim.trim(L[i]) > 8 then h = vim.trim(L[i]) end
		end
		if h then
			add("heading", plain(h):gsub("%s*%[source%]$", ""):sub(1, 60), i)
			break
		end
	end
	-- identifier: snake_case or CamelCase word of 6+ characters
	for _, i in ipairs(prose) do
		local id = L[i]:match("[%s`(]([%a_][%w]*_[%w_]+)[%s`),.]") or L[i]:match("%f[%w]([a-z]+[A-Z][%w]+)%f[%W]")
		if id and #id >= 6 then
			add("identifier", id, i)
			break
		end
	end
	-- a phrase as displayed, across inline markup (a link or emphasis) if any
	local found
	for _, i in ipairs(prose) do
		local sp = snap.links and snap.links[i]
		if sp and #L[i] > 60 and sp[1][1] > 12 then
			local s = sp[1][1]
			local before = L[i]:sub(1, s - 1):match("(%S+%s+%S+%s+)$")
			local label = L[i]:sub(s, sp[1][2])
			local after = L[i]:sub(sp[1][2] + 1):match("^(%s+%S+)")
			if before and after and not label:find("[`*\\]") and #label < 40 then
				add("phrase-over-link", plain(before .. label .. after), i)
				found = true
				break
			end
		end
	end
	if not found then
		for _, i in ipairs(prose) do
			local w = L[i]:match("(%a+ %*%*?%a+%*%*? %a+)")
			if w then add("phrase-over-emphasis", plain(w), i) found = true break end
		end
	end
	-- a phrase spanning a line break (hard-wrapped text: man, pdf, source)
	for k = 1, #prose - 1 do
		local i, j = prose[k], prose[k + 1]
		if j == i + 1 and not L[i]:match("^#") and not L[j]:match("^#") then
			local a = L[i]:match("(%a%a+ %a%a+)%s*$")
			local b = L[j]:match("^%s*(%a%a+ %a%a+)")
			if a and b and #L[i] > 30 then
				add("phrase-over-break", a .. " " .. b, i)
				break
			end
		end
	end
	-- a mid-paragraph phrase (soft-wrapped in the window)
	for _, i in ipairs(prose) do
		if #L[i] > 160 and not L[i]:find("|", 1, true) then
			local seg = L[i]:sub(80):match("%f[%a](%a+ %a+ %a+ %a+ %a+)")
			if seg then add("phrase-mid-paragraph", seg, i) break end
		end
	end
	-- a query that starts with "-"
	for _, i in ipairs(L) do
		local opt = i:match("%f[%S](%-%-?%a[%w%-]+)")
		if opt and #opt >= 4 then add("dash-query", opt, nil) break end
	end
	-- regex metacharacters
	for _, i in ipairs(L) do
		local tok = i:match("([%a_][%w_]*%([%w_, ]*%))") or i:match("([%a_][%w_]*%[%d+%])") or i:match("([%a_]%w*%.[%a_]%w*%.[%a_]%w*)")
		if tok and #tok >= 5 then add("regex-meta", tok, nil) break end
	end
	return probes
end

-- One probe through :DocsGrep itself.
local function run_probe(snap, p)
	local scope = snap.dir
	local nc = #R.captures
	local b = vim.api.nvim_create_buf(false, true)
	vim.api.nvim_buf_call(b, function()
		vim.b[b].docs_dir = scope
		-- no arguments: docs_grep() scoped to this buffer's docs_dir, exactly
		-- what <leader>fg does in the viewer (the query is typed into fzf)
		pcall(vim.cmd, scope and "DocsGrep" or "DocsGrep!")
	end)
	pcall(vim.api.nvim_buf_delete, b, { force = true })
	if #R.captures == nc then
		return { result = "NO_PICKER" }
	end
	local c = R.captures[#R.captures]
	if c.kind ~= "live" then return { result = "NO_PICKER" } end
	-- The live picker's content is one shell command with fzf-lua's <query>
	-- placeholder (docs_grep_fmt.py run CTX {q}); its output lines are the
	-- rows, hidden fields included (display, kind, path, lnum, ...).
	local q = vim.fn.shellescape(p.q)
	local cmd = type(c.entries) == "string" and (c.entries:gsub("<query>", function() return q end)) or nil
	if not cmd then return { result = "NO_PICKER" } end
	local cmd2 = docs._grep_pipeline(p.q, scope, { header = true })
	local r = { cmd_same = (cmd == cmd2) }
	local out = shell_lines(cmd)
	local disp, err = {}, nil
	for _, l in ipairs(out) do
		local kind = l:match("^[^\t]*\t(%a)\t")
		if kind and kind:match("[fwrmyuz]") then
			disp[#disp + 1] = l
		elseif kind == "x" and (l:find("regex parse error", 1, true) or l:find("^rg:")) then
			err = err or l:match("^[^\t]*")
		end
	end
	r.hits = #disp
	if err then
		r.result = "RG_ERROR"
		r.err = err
		return r
	end
	-- the hit that leads to this very page
	local want = snap.src and vim.fs.normalize(snap.src)
	local own
	local cls2 = docs_previewer_class(c.opts.previewer)
	for _, d in ipairs(disp) do
		local obj = setmetatable({}, { __index = cls2 })
		local okp, e = pcall(obj.parse_entry, obj, d)
		local path = okp and e and e.path
		if path and want and vim.fs.normalize(path) == want then
			own = d
			break
		end
		-- a page with no stored file (render_shell: man, pydoc, OCaml, crate
		-- docs): the hit is its render cache when that file holds this text
		if path and not want then
			local okf, fl = pcall(vim.fn.readfile, path, "", 8)
			fl = okf and (docs._delink(fl)) or {}
			if #fl > 0 and vim.deep_equal(vim.list_slice(fl, 1, 4), vim.list_slice(snap.lines, 1, 4)) then
				own = d
				r.cache_file = path
				break
			end
		end
	end
	if not want and not own then
		r.result = "MISS"
		r.sample = vim.list_slice(disp, 1, 3)
		return r
	end
	if not own then
		r.result = "MISS"
		r.sample = vim.list_slice(disp, 1, 3)
		return r
	end
	r.result = "FOUND"
	r.entry = own:sub(1, 200)
	-- preview of that hit vs the page opened from it, around the hit line
	local pv = preview_for(cls2, own)
	local o = act(function() c.opts.actions.default({ own }) end, 30000)
	local nb, nw = viewer()
	if o.page then
		wait(150)
		local cur = vim.api.nvim_win_get_cursor(nw)[1]
		local pl = vim.api.nvim_buf_get_lines(nb, 0, -1, false)
		r.open_line = cur
		r.open_ft = vim.bo[nb].filetype
		if r.open_ft ~= snap.ft then r.open_ft_differs = snap.ft .. " -> " .. r.open_ft end
		r.open_text = (pl[cur] or ""):sub(1, 160)
		local qk = p.q:lower():gsub("%s+", " ")
		local near = false
		for k = math.max(1, cur - 2), math.min(#pl, cur + 2) do
			local t = plain(pl[k] or ""):lower():gsub("%s+", " ")
			if t:find(qk:sub(1, 12), 1, true) then near = true end
		end
		r.landed_near = near
		if pv then
			r.preview_kind = pv.kind
			local l = pv.line or 1
			local a, bb = {}, {}
			for k = -2, 2 do
				a[#a + 1] = pv.lines[l + k] or ""
				bb[#bb + 1] = pl[cur + k] or ""
			end
			r.preview_same = vim.deep_equal(a, bb)
			if not r.preview_same then
				r.preview_ctx, r.page_ctx = a, bb
			end
		end
	else
		r.open = "did not open: " .. table.concat(o.notes, " | ")
	end
	return r
end

-- ── the walk ───────────────────────────────────────────────────────────────
local OUT = { pages = {}, pickers = {}, notes = {}, errors = {}, scopes = {} }
local outdir, entry_slug
local page_n = 0
local probed_scope = {}
local seen_picker = {}
local MAX_PAGES = 20

local function is_version_picker(c)
	local p = c.opts.prompt or ""
	return p:find("version> $") or p:find("release> $") or p:find("%(ACK%)> $") or p:find("Kernel version") ~= nil
end

local function previewer_kind(c)
	local pv = c.opts.previewer
	if pv == nil then return "none" end
	if pv == "builtin" then return "raw-file" end
	if type(pv) == "table" and pv._ctor then return "docs" end
	return tostring(pv)
end

local function row_path(c, row)
	local t, url = row:match("^([^\t]+)\t(https?://.+)$")
	if url then
		return cached(url), "web"
	end
	if type(c.entries) == "string" and c.opts.cwd then
		return c.opts.cwd .. "/" .. row, "file"
	end
end

local function choose_rows(c, rows)
	local idx = {}
	local function add(i) if i >= 1 and i <= #rows then idx[#idx + 1] = i end end
	if is_version_picker(c) then
		for i = 1, 5 do add(i) end
		add(#rows)
	elseif #rows <= 8 then
		for i = 1, #rows do add(i) end
	else
		local n = OPT.pages
		add(1)
		if n >= 3 then add(math.floor((#rows + 1) / 2)) end
		add(#rows)
		-- the largest page
		local best, bsz
		for i, r in ipairs(rows) do
			local p = row_path(c, r)
			if p then
				local sz = vim.fn.getfsize(p)
				if sz > 0 and (not bsz or sz > bsz) then best, bsz = i, sz end
			end
		end
		if best then add(best) end
	end
	local seen, out = {}, {}
	for _, i in ipairs(idx) do
		if not seen[i] then seen[i] = true out[#out + 1] = i end
	end
	return out
end

local SKIP_ROW = { "^Explore source", "^Search this version", "^Update all", "Explore source %(", "^kAFL source" }

local function check_page(route, how)
	local snap = snapshot()
	if not snap then return end
	page_n = page_n + 1
	local id = string.format("%s__%03d", entry_slug, page_n)
	vim.fn.writefile(snap.lines, outdir .. "/pages/" .. id .. ".md")
	vim.fn.writefile(relink(snap.lines, snap.links), outdir .. "/pages/" .. id .. ".src.md")
	local rec = {
		id = id, route = route, how = how, title = snap.title, ft = snap.ft, src = snap.src, dir = snap.dir,
		conceallevel = snap.conceallevel, concealcursor = snap.concealcursor, wrap = snap.wrap,
		rm_attached = snap.rm_attached, rm_enabled = snap.rm_enabled,
		nlines = snap.nlines, nlinks = snap.nlinks, keymaps = snap.keymaps, cursor = snap.cursor,
	}
	-- how to come back to this page after a gd took us elsewhere
	local src, dir, title, ft = snap.src, snap.dir, snap.title, snap.ft
	local plines = snap.lines
	if src and src:find("/%.webcache/") then
		reopen_page = function() act(function() docs._page(src, dir, title) end, 10000) end
	elseif src then
		reopen_page = function() act(function() docs._open(src) end, 30000) end
	else
		reopen_page = nil
	end
	if ft == "man" then
		rec.man_gd = man_gd(snap)
		if reopen_page == nil then
			-- render_shell pages: back to the first viewer by closing the split
			pcall(vim.cmd, "silent! only")
		end
	end
	local T = {}
	local t = vim.uv.hrtime()
	local function lap(k) local n = vim.uv.hrtime() T[k] = math.floor((n - t) / 1e6) t = n end
	rec.timing = T
	rec.toc = toc_check(snapshot() or snap)
	lap("toc")
	if snap.ft == "markdown" or snap.ft == "text" or snap.ft == "rst" then
		rec.preview = docsfile_preview(snap)
	end
	lap("preview")
	if OPT.search and #OUT.pages < 40 and not over_budget() then
		local key = tostring(snap.dir)
		probed_scope[key] = (probed_scope[key] or 0) + 1
		if probed_scope[key] <= OPT.probe_pages then
			rec.probes = {}
			for _, p in ipairs(pick_probes(snap)) do
				local tp = vim.uv.hrtime()
				local r = run_probe(snap, p)
				r.ms = math.floor((vim.uv.hrtime() - tp) / 1e6)
				r.kind, r.q, r.line = p.kind, p.q, p.line
				rec.probes[#rec.probes + 1] = r
				if reopen_page then
					local b = viewer()
					if b ~= snap.buf then reopen_page() snap = snapshot() or snap end
				end
			end
		end
	end
	lap("probes")
	if snap.nlinks > 0 or bmap(snap.buf, "gd") then
		local s2 = snapshot()
		if s2 and s2.buf ~= snap.buf and reopen_page then reopen_page() s2 = snapshot() end
		if s2 then rec.gd = gd_checks(s2) end
	end
	lap("gd")
	OUT.scopes[tostring(dir)] = true
	OUT.pages[#OUT.pages + 1] = rec
	pcall(vim.cmd, "silent! only")
end

local walk
walk = function(c, route, depth)
	local rows = capture_rows(c)
	local sig = (c.opts.prompt or "") .. "|" .. #rows .. "|" .. tostring(rows[1])
	local prec = {
		route = route, prompt = c.opts.prompt, kind = c.kind, n = #rows, previewer = previewer_kind(c),
		first = rows[1], last = rows[#rows], version = is_version_picker(c) and true or false,
	}
	-- every page of a page list, for the DocsFile completeness check
	local paths = {}
	for _, r in ipairs(rows) do
		local p, k = row_path(c, r)
		if p then paths[#paths + 1] = p elseif k == "web" then prec.not_cached = (prec.not_cached or 0) + 1 end
	end
	if #paths > 0 then prec.paths = paths end
	-- rows a reader cannot tell apart (the label fzf shows)
	local labels, dups = {}, 0
	for _, r in ipairs(rows) do
		local lab = r:gsub("\t.*", "")
		if labels[lab] then dups = dups + 1 if dups <= 3 then prec.dup_examples = (prec.dup_examples or "") .. lab .. "; " end end
		labels[lab] = true
	end
	prec.dups = dups
	-- raw-file preview of the first page row vs what opening it shows
	OUT.pickers[#OUT.pickers + 1] = prec
	if c.kind ~= "exec" then return end
	if seen_picker[sig] then
		prec.repeat_of = seen_picker[sig]
		return
	end
	seen_picker[sig] = table.concat(route, " > ")
	if depth > 7 or #OUT.pages >= MAX_PAGES or over_budget() then
		prec.cut = over_budget() and "time budget" or nil
		return
	end
	local chosen = choose_rows(c, rows)
	local versions = is_version_picker(c)
	prec.chosen = {}
	for k, i in ipairs(chosen) do
		if #OUT.pages >= MAX_PAGES or over_budget() then break end
		local row = rows[i]
		local skip = false
		for _, pat in ipairs(SKIP_ROW) do
			if row:find(pat) then skip = true end
		end
		local r2 = vim.deepcopy(route)
		r2[#r2 + 1] = row:gsub("\t.*", "")
		if skip then
			prec.chosen[#prec.chosen + 1] = { row = r2[#r2], outcome = "skipped (source explorer / live search)" }
		else
			-- the newest version (and everything under it) may be cloned
			local saved_allow = allow_branch_clone
			if versions then allow_branch_clone = (k == 1) end
			local o = act(function() c.opts.actions.default({ row }, c.opts) end, 200000)
			local outcome
			if o.err then
				outcome = "ERROR " .. o.err
				OUT.errors[#OUT.errors + 1] = { route = r2, err = o.err }
			elseif o.page then
				outcome = "page"
				-- preview the row the way this picker's previewer would
				local pk = previewer_kind(c)
				local pv
				if pk == "raw-file" and c.opts.cwd then
					local ok, l = pcall(vim.fn.readfile, c.opts.cwd .. "/" .. row)
					pv = ok and l or nil
				elseif pk == "docs" then
					-- the picker's own docs previewer on this very row
					local cls = docs_previewer_class(c.opts.previewer)
					local p = cls and preview_for(cls, row)
					if p then pk = p.kind pv = p.lines end
				end
				check_page(r2, "picker")
				if pv then
					local pg = OUT.pages[#OUT.pages]
					local disp = vim.fn.readfile(outdir .. "/pages/" .. pg.id .. ".md")
					local d = compare(pv, disp)
					pg.picker_preview = { kind = pk, result = d and "DIFFERS" or "SAME", diff = d }
				elseif OUT.pages[#OUT.pages] then
					OUT.pages[#OUT.pages].picker_preview = { kind = pk }
				end
			elseif o.capture then
				outcome = "picker"
			elseif o.blocked then
				outcome = "BLOCKED " .. o.blocked
			elseif o.src then
				outcome = "source explorer " .. tostring(o.src.name)
			else
				outcome = "nothing" .. (#o.notes > 0 and (": " .. table.concat(o.notes, " | ")) or "")
			end
			prec.chosen[#prec.chosen + 1] = { row = r2[#r2], outcome = outcome, notes = o.notes }
			if o.capture and not o.page then
				walk(o.capture, r2, depth + 1)
			end
			allow_branch_clone = saved_allow
		end
	end
end

-- Root entries: the :Docs menu as M.open lists it, keys from :Docs completion.
local function roots()
	local nc = #R.captures
	docs.open()
	local names = R.captures[nc + 1] and R.captures[nc + 1].entries or {}
	local keys = vim.fn.getcompletion("Docs ", "cmdline")
	return names, keys, R.captures[nc + 1]
end

local function books()
	local names, keys, c = roots()
	for i, n in ipairs(names) do
		if keys[i] == "books" then
			local nc = #R.captures
			c.opts.actions.default({ n })
			return R.captures[nc + 1]
		end
	end
end

local function json_safe(v, seen)
	local t = type(v)
	if t == "function" or t == "userdata" or t == "thread" then return nil end
	if t ~= "table" then return v end
	seen = seen or {}
	if seen[v] then return nil end
	seen[v] = true
	local out = {}
	for k, x in pairs(v) do
		out[k] = json_safe(x, seen)
	end
	seen[v] = nil
	return out
end

local function finish(file, obj)
	local ok, s = pcall(vim.json.encode, json_safe(obj))
	if not ok then s = vim.json.encode({ error = "json: " .. tostring(s) }) end
	vim.fn.writefile({ s }, file)
end

-- ── modes ──────────────────────────────────────────────────────────────────
-- walkall / searchall: the exhaustive walk (every row of every picker), in
-- Resources/tools/docs_walk_all.lua, driven by docs_walk_all.py.
if mode == "walkall" or mode == "searchall" then
	local H = {
		docs = docs, R = R, viewer = viewer, bmap = bmap, page_ready = page_ready, capture_rows = capture_rows,
		relink = relink, snapshot = snapshot, preview_for = preview_for, docs_previewer_class = docs_previewer_class,
		compare = compare, file_entries = file_entries, previewer_kind = previewer_kind,
		is_version_picker = is_version_picker, roots = roots, books = books, json_safe = json_safe,
		shell_lines = shell_lines, cached = cached,
	}
	dofile(config .. "/Resources/tools/docs_walk_all.lua")(H, A)
	vim.cmd("cquit 0")
end
if mode == "roots" then
	local names, keys = roots()
	local bc = books()
	local out = { roots = {}, books = bc and bc.entries or {} }
	for i, n in ipairs(names) do
		out.roots[i] = { name = n, key = keys[i] }
	end
	finish(A[2], out)
	vim.cmd("cquit 0")
elseif mode == "docsfile" then
	-- docsfile <scope|-> <paths-file> <out.json>: which of the paths (one per
	-- line) the :DocsFile list for that scope lacks
	local scope = A[2] ~= "-" and A[2] or nil
	local fe = file_entries(scope)
	local missing = {}
	for _, p in ipairs(vim.fn.readfile(A[3])) do
		if p ~= "" and not fe.bypath[vim.fs.normalize(p)] then missing[#missing + 1] = p end
	end
	finish(A[4], { scope = A[2], entries = #fe.entries, missing = missing })
	vim.cmd("cquit 0")
elseif mode == "page" then
	local file, dir = A[2], A[3] ~= "" and A[3] or nil
	outdir = A[4] or vim.fn.tempname()
	vim.fn.mkdir(outdir .. "/pages", "p")
	entry_slug = slug(vim.fs.basename(file))
	local o
	if file:find("/%.webcache/") then
		o = act(function() docs._page(file, dir, vim.fs.basename(file)) end, 10000)
	else
		o = act(function() docs._open(file) end, 60000)
	end
	if o.page then check_page({ file }, "direct") end
	OUT.notes = R.notes
	finish(outdir .. "/" .. entry_slug .. ".json", OUT)
	io.stdout:write(outdir .. "/" .. entry_slug .. ".json\n")
	vim.cmd("cquit 0")
elseif mode == "walk" then
	local entry = A[2]
	outdir = A[3]
	for i = 4, #A do
		if A[i] == "--clone" then OPT.clone = true
		elseif A[i] == "--no-search" then OPT.search = false
		elseif A[i] == "--pages" then OPT.pages = tonumber(A[i + 1]) or 3
		elseif A[i] == "--probe-pages" then OPT.probe_pages = tonumber(A[i + 1]) or 2
		elseif A[i] == "--budget" then OPT.budget = tonumber(A[i + 1]) or OPT.budget
		elseif A[i] == "--max-pages" then MAX_PAGES = tonumber(A[i + 1]) or MAX_PAGES end
	end
	vim.fn.mkdir(outdir .. "/pages", "p")
	entry_slug = slug(entry)
	OUT.entry = entry
	local t0 = vim.uv.hrtime()
	local start
	if entry:sub(1, 6) == "books/" then
		local title = entry:sub(7)
		local bc = books()
		start = function() bc.opts.actions.default({ title }) end
		OUT.name = title
	else
		local names, keys, rc = roots()
		for i, k in ipairs(keys) do
			if k == entry then
				OUT.name = names[i]
				start = function() rc.opts.actions.default({ names[i] }) end
			end
		end
	end
	if not start then
		OUT.errors[#OUT.errors + 1] = { err = "no such entry" }
	elseif entry == "update" then
		OUT.skipped = "action (would pull every repo and rebuild every set); not run"
	else
		local o = act(start, OPT.clone and 200000 or 60000)
		OUT.first = { notes = o.notes, blocked = o.blocked, err = o.err }
		if o.err then
			OUT.errors[#OUT.errors + 1] = { route = { OUT.name }, err = o.err }
		end
		if o.page then
			check_page({ OUT.name }, "direct")
		elseif o.capture then
			if entry == "list" then
				local rows = capture_rows(o.capture)
				OUT.pickers[#OUT.pickers + 1] = { route = { OUT.name }, prompt = o.capture.opts.prompt, n = #rows, first = rows[1], last = rows[#rows], previewer = previewer_kind(o.capture) }
			else
				walk(o.capture, { OUT.name }, 1)
			end
		end
	end
	-- DocsFile completeness per scope: every page a picker lists must be there
	OUT.docsfile = {}
	local all_paths = {}
	for _, p in ipairs(OUT.pickers) do
		for _, x in ipairs(p.paths or {}) do all_paths[vim.fs.normalize(x)] = true end
	end
	for _, pg in ipairs(OUT.pages) do
		if pg.src then all_paths[vim.fs.normalize(pg.src)] = true end
	end
	for scope in pairs(OUT.scopes) do
		local sc = scope ~= "nil" and scope or nil
		local fe = file_entries(sc)
		local missing, n = {}, 0
		local under = sc and (sc:match("(.*/books/[^/]+/[^/]+)") or sc)
		for p in pairs(all_paths) do
			-- only the pages that belong to this scope's set
			local belongs = (sc == nil) or p:sub(1, #under) == under or (p:find("/.webcache/", 1, true) and sc:find(frozen_root, 1, true))
			if belongs then
				n = n + 1
				if not fe.bypath[p] then missing[#missing + 1] = p end
			end
		end
		OUT.docsfile[#OUT.docsfile + 1] = { scope = scope, entries = #fe.entries, checked = n, missing_n = #missing, missing = vim.list_slice(missing, 1, 8) }
	end
	OUT.set_scope = {}
	OUT.blocked = R.blocked
	OUT.jobs = R.jobs
	OUT.src_opens = R.src_opens
	OUT.notes = R.notes
	OUT.seconds = (vim.uv.hrtime() - t0) / 1e9
	finish(outdir .. "/" .. entry_slug .. ".json", OUT)
	io.stdout:write(outdir .. "/" .. entry_slug .. ".json\n")
	vim.cmd("cquit 0")
else
	io.stderr:write("usage: docs_dump.lua roots <out.json> | page <file> [dir] [outdir] | walk <entry> <outdir> [--clone] [--no-search] [--pages N]\n")
	vim.cmd("cquit 2")
end
