-- :Docs (a small documentation browser).
--   :Docs                 -> provider menu (fzf)
--   :Docs kernel | bcc    -> jump straight to a provider
--     • Linux Kernel -> version -> Browse Documentation (.rst -> Markdown)
--                                or API reference (16k+ kernel-doc symbols,
--                                extracted per-symbol with scripts/kernel-doc)
--     • BCC / QEMU / libbpf -> browse docs (+ examples) at latest (master)
-- Everything is fetched lazily and cached under stdpath("data")/docs, one
-- blobless+treeless sparse checkout per source/version. Files render in a
-- reused right vsplit: .rst via pandoc, .md as-is, code with its filetype.

local M = {}

-- Every :Docs message goes through M.notify (lua/config/docs/msg.lua), never
-- vim.notify directly: one screen row, given once a typed command's line has
-- gone, so no message ever stops at "Press ENTER".
M.notify = require("config.docs.msg").notify

local repo = "https://github.com/torvalds/linux"
-- ctags skips only non-code dirs for the kernel (keep every arch + driver: the
-- user does cross-arch and driver work). Declared here, beside `repo`, because
-- both the kernel version menu and gs_source need it and they sit far apart.
local KERNEL_EXCLUDE = { "Documentation", "samples", "tools", "scripts" }
-- NVIM_DOCS_DATA / NVIM_DOCS_FROZEN (when set) point the viewer at another
-- library: the update pipeline's staged copies and its tests use them.
local data_root = (vim.env.NVIM_DOCS_DATA and vim.env.NVIM_DOCS_DATA ~= "") and vim.fs.normalize(vim.env.NVIM_DOCS_DATA)
	or (vim.fn.stdpath("data") .. "/docs")
-- The book library is pre-built and committed to the repo under Resources/docs;
-- it is read directly (no epub/pdf build step). stdpath("config") keeps this
-- portable. Other providers still fetch/convert into the volatile data_root.
local frozen_root = (vim.env.NVIM_DOCS_FROZEN and vim.env.NVIM_DOCS_FROZEN ~= "") and vim.fs.normalize(vim.env.NVIM_DOCS_FROZEN)
	or (vim.fn.stdpath("config") .. "/Resources/docs")
-- The build scripts (PDF splitters, doxygen pipeline, kernel-doc index, aya
-- crate index) live as files under Resources/tools
-- and are read only when a build actually runs; nothing is parsed at startup.
local tools_src = vim.fn.stdpath("config") .. "/Resources/tools"
local function tool_script(name)
	local ok, lines = pcall(vim.fn.readfile, tools_src .. "/" .. name)
	if not ok or #lines == 0 then
		-- Callers run this under `sh -c` and report a non-zero exit with its
		-- stderr, so a failing stub surfaces as a normal build error instead of
		-- a Lua traceback out of an async callback.
		return 'echo "docs: build tool missing: ' .. tools_src .. "/" .. name .. '" >&2; exit 1'
	end
	return table.concat(lines, "\n")
end
-- Shared helpers (config/util.lua). shq is POSIX single-quote escaping: every command string here runs under `sh`
-- (vim.system {"sh","-c",...}, and fzf-lua forces SHELL=sh for its streamed
-- commands), whereas shq() quotes for the user's 'shell': with
-- fish it doubles backslashes, which turned python's '\n' into '\\n'.
local util = require("config.util")
local shq, have, fzf = util.shq, util.have, util.fzf

-- mkdir -p that reports instead of throwing: vim.fn.mkdir raises, and an
-- unwritable cache directory turned any :Docs call into an E739 traceback.
-- Returns true when the directory exists afterwards.
-- `quiet` for best-effort cache writes, which already ran under pcall and
-- should not produce an error notification on every single document open.
local function mkdir(path, quiet)
	if vim.fn.isdirectory(path) == 1 then
		return true
	end
	local ok = pcall(vim.fn.mkdir, path, "p")
	if not ok and not quiet then
		M.notify("Docs: cannot create " .. path, vim.log.levels.ERROR)
	end
	return ok
end

-- ── frozen-first path resolution ─────────────────────────────────────────
-- A doc set can live in two places: committed under Resources/docs (frozen, so
-- it survives a bare `git clone` onto a new machine) or fetched into the
-- volatile cache under data_root. The frozen copy always wins, because it is
-- the one that exists everywhere; the cache is the fallback, and a fetch is
-- the last resort. Writes always go to data_root: the frozen tree is read-only
-- at runtime, so a build never touches the repo.
--   rel     the path a provider uses under EITHER root ("bcc/master", "std/dwarf5")
--   marker  optional entry that proves the copy is real rather than a
--           half-finished directory (the same marker the fetch checks)
-- Returns dir, "frozen"|"cached" -- or nil, nil when neither root has it.
local function resolve_docs(rel, marker)
	local function present(root)
		local p = root .. "/" .. rel
		local probe = marker and (p .. "/" .. marker) or p
		return vim.fn.isdirectory(probe) == 1 or vim.fn.filereadable(probe) == 1
	end
	if present(frozen_root) then
		return frozen_root .. "/" .. rel, "frozen"
	end
	if present(data_root) then
		return data_root .. "/" .. rel, "cached"
	end
	return nil, nil
end

local cache_root = data_root .. "/linux"
local tags_cache = cache_root .. "/tags.txt"

local viewer_win -- reused doc-viewer window handle
local viewer_seq = 0 -- for unique scratch buffer names

-- ── figure viewer: show a book's image inline (snacks.image) ──────────────
-- snacks renders PNG natively via the kitty graphics protocol (works over
-- SSH+tmux with allow-passthrough), no ImageMagick needed. Opening the PNG
-- in a float lets snacks' image hijack render it. Falls back to xdg-open.
local fig_win -- floating window currently showing a figure
local function clear_figure()
	if fig_win and vim.api.nvim_win_is_valid(fig_win) then
		pcall(vim.api.nvim_win_close, fig_win, true)
	end
	fig_win = nil
end

local function show_figure(png)
	local ok, snacks = pcall(require, "snacks")
	if ok and snacks.image and snacks.image.supports_file(png) and snacks.image.supports_terminal() then
		clear_figure()
		local cols, rows = vim.o.columns, vim.o.lines
		local W = math.max(40, math.floor(cols * 0.62))
		local H = math.max(10, math.floor((rows - 4) * 0.9))
		local win = vim.api.nvim_open_win(vim.api.nvim_create_buf(false, true), true, {
			relative = "editor",
			width = W,
			height = H,
			row = math.floor((rows - H) / 2 - 1),
			col = math.floor((cols - W) / 2),
			style = "minimal",
			border = "rounded",
			title = " " .. vim.fs.basename(png):gsub("%.png$", "") .. "  (q closes) ",
		})
		fig_win = win
		-- Open the image file in the float; snacks' BufReadCmd hijack renders it.
		vim.api.nvim_win_call(win, function()
			vim.cmd("edit " .. vim.fn.fnameescape(png))
			local b = vim.api.nvim_get_current_buf()
			vim.bo[b].bufhidden = "wipe"
			for _, k in ipairs({ "q", "<Esc>" }) do
				vim.keymap.set("n", k, clear_figure, { buffer = b, nowait = true, silent = true, desc = "docs: close figure" })
			end
		end)
		return
	end
	-- vim.ui.open (not xdg-open directly): the platform's opener, and the one
	-- seam test harnesses stub so a test never opens a window on the desktop.
	if vim.ui.open and pcall(vim.ui.open, png) then
		return M.notify("Opened " .. vim.fs.basename(png) .. " externally", vim.log.levels.INFO)
	end
	M.notify("Figure image at " .. png, vim.log.levels.INFO)
end

-- Image destinations lifted out of the page text (M._delink): "i:N" in the
-- buffer, the real path or URL here. One registry for the session, so a page
-- and its preview give an image the same token.
M._imgs = { n = 0, by_dest = {}, by_tok = {} }
M._img_token = function(dest)
	local t = M._imgs.by_dest[dest]
	if not t then
		M._imgs.n = M._imgs.n + 1
		t = "i:" .. M._imgs.n
		M._imgs.by_dest[dest], M._imgs.by_tok[t] = t, dest
	end
	return t
end
-- The destination an image token stands for (nil for anything else).
M._img_real = function(tok)
	return tok and M._imgs.by_tok[vim.trim(tok)]
end
-- Where a remote figure is kept once fetched: <data_root>/.img/<sha>/<name>.
M._img_cache = function(url)
	local ext = (url:gsub("[?#].*$", ""):match("%.(%w+)$") or "png"):lower()
	if not ({ png = 1, jpg = 1, jpeg = 1, gif = 1, webp = 1, svg = 1, bmp = 1 })[ext] then
		ext = "png"
	end
	-- (under the image's own file name, which the figure window and the
	-- external viewer show)
	local base = (url:gsub("[?#].*$", ""):match("([^/]+)$") or "figure"):gsub("[^%w._-]", "_"):gsub("%.%w+$", "")
	return data_root .. "/.img/" .. vim.fn.sha256(url):sub(1, 16) .. "/" .. base:sub(1, 80) .. "." .. ext
end
-- Show the figure `dest` (an image's destination, or its "i:N" token): a
-- local file at once; a remote one is fetched once into the cache and then
-- shown the same way, in the figure float (snacks.image). Only when it cannot
-- be fetched does the platform opener (vim.ui.open) get the URL.
M._show_image = function(dest, dir)
	dest = M._img_real(dest) or dest
	dest = vim.trim(dest):gsub("^<(.-)>$", "%1"):gsub("%s+[\"'(].*$", "")
	if dest:match("^//") then
		dest = "https:" .. dest
	end
	if not dest:match("^%a[%w+.-]*://") then
		local p = dest:sub(1, 1) == "/" and dest or (dir and vim.fs.normalize(dir .. "/" .. dest))
		if p and vim.fn.filereadable(p) == 1 then
			show_figure(p)
			return true
		end
		return false
	end
	if not dest:match("^https?://") then
		return false
	end
	local cache = M._img_cache(dest)
	if vim.fn.filereadable(cache) == 1 then
		show_figure(cache)
		return true
	end
	local function fallback(why)
		if vim.ui.open and pcall(vim.ui.open, dest) then
			return M.notify("Figure " .. why .. "; opened " .. dest, vim.log.levels.INFO)
		end
		M.notify("Figure " .. why .. ": " .. dest, vim.log.levels.WARN)
	end
	if not have("curl") or not mkdir(vim.fs.dirname(cache), true) then
		fallback("not fetched (no curl)")
		return true
	end
	M.notify("Fetching the figure …")
	local tmp = cache .. ".part"
	vim.system({ "curl", "-fsSL", "--max-time", "60", "-A", "Mozilla/5.0", "-o", tmp, dest }, {}, function(res)
		vim.schedule(function()
			local size = res.code == 0 and vim.fn.getfsize(tmp) or -1
			if size > 0 and vim.uv.fs_rename(tmp, cache) then
				return show_figure(cache)
			end
			pcall(os.remove, tmp)
			fallback("could not be fetched")
		end)
	end)
	return true
end
-- snacks.image draws a page's images from the buffer, where the destination
-- is now a token: resolve it to the real file (or the fetched copy of a
-- remote one, else the URL, which snacks fetches itself).
M._hook_snacks = function()
	if M._snacks_hooked then
		return
	end
	local ok, snacks = pcall(require, "snacks")
	if not (ok and snacks.image and snacks.image.config) then
		return
	end
	M._snacks_hooked = true
	local prev = snacks.image.config.resolve
	snacks.image.config.resolve = function(file, src)
		local real = M._img_real(src)
		if real then
			real = real:gsub("%s+[\"'(].*$", "")
			if real:match("^https?://") then
				local c = M._img_cache(real)
				return vim.fn.filereadable(c) == 1 and c or real
			end
			return real
		end
		return prev and prev(file, src) or nil
	end
end

-- ── table of contents: fuzzy-jump the current doc's headings (<leader>fs) ─
-- Handles markdown ("## Heading") and pdftotext-split specs' numbered sections
-- ("4.1   PAGING MODES AND CONTROL BITS": section number, 2+ spaces, title;
-- inline refs like "4.10 provides ..." use a single space and are excluded).
local docs_fzf_exec -- forward declaration: docs_toc (below) runs before its definition
local function docs_toc()
	local win = vim.api.nvim_get_current_win()
	local lines = vim.api.nvim_buf_get_lines(0, 0, -1, false)
	local entries = {}
	-- Heading heuristics apply to prose only: in a C header `# define X`
	-- matched the Markdown heading pattern (26 false entries on sqlite3.h)
	-- and hid the treesitter symbol picker below.
	local ft = vim.bo.filetype
	local prose = ft == "" or ft == "markdown" or ft == "rst" or ft == "text" or ft == "man"
	-- A fenced block's lines are code, never headings: "# comment" in a shell
	-- listing and "2.006698 ARP ..." in a trace dump were listed as sections.
	local fence
	for i, L in ipairs(prose and lines or {}) do
		local title, depth
		local fm = ft == "markdown" and L:match("^[ \t>]*([`~][`~][`~]+)")
		if fm then
			if not fence then
				fence = fm
			elseif fm:sub(1, 1) == fence:sub(1, 1) and #fm >= #fence then
				fence = nil
			end
			L = ""
		elseif fence then
			L = ""
		end
		-- Leading whitespace allowed: pdftotext -layout indents the section
		-- headers of the C/C++/DWARF/ABI chapters, which left their TOC empty.
		local hashes, htext = L:match("^%s*(#+)%s+(.+)$")
		if hashes then
			depth, title = #hashes, htext
		else
			local num, sect = L:match("^%s*([%dA-Z][%d.]*%.%d[%d.]*)%s%s+([%u%d].*)$")
			if num then
				depth = select(2, num:gsub("%.", "")) + 1
				title = num .. "  " .. sect
			else
				-- RISC-V (and other asciidoc-set) specs number their sections
				-- "9.1. Base Vector Architecture": the number ends in a dot and is
				-- followed by a SINGLE space, so the Intel form above (no trailing
				-- dot, two spaces) matches none of them and every RISC-V chapter's
				-- TOC came up empty. Require an internal dot ("9.1", not a bare
				-- "1.") so ordered-list items in prose are not swept in, allow the
				-- trailing dot, and take a title that starts with a letter or digit.
				local rnum, rsect = L:match("^%s*(%d+%.[%d.]*%d)%.?%s+([%u%d].*)$")
				if rnum then
					depth = select(2, rnum:gsub("%.", "")) + 1
					title = rnum .. "  " .. rsect
				elseif L:match("^%s*%u[%u][%u &/,()'-]*$") then
					depth, title = 1, L -- man-page section header (NAME, SEE ALSO, …)
				end
			end
		end
		if title then
			title = M._plain_title(title:gsub("%s+$", ""))
			-- A signature's name ends where its "(" starts: a space there makes
			-- the name its own word for fzf, so the exact name wins the
			-- (shorter matched chunk) tiebreak: `recvuntil` lists
			-- "recvuntil (delims, ...)" above "recvuntilS (*a, **kw)".
			title = title:gsub("^([%w_%.:~]+)%(", "%1 (", 1)
			entries[#entries + 1] = string.format("%d\t%s%s", i, string.rep("  ", depth - 1), title)
		end
	end
	if #entries == 0 then
		-- A code example (no headings): fall back to a treesitter symbol picker,
		-- which reads the read-only scratch buffer's syntax tree (no file needed).
		if not prose and pcall(function() fzf().treesitter() end) then
			return
		end
		return M.notify("No headings or symbols in this document", vim.log.levels.INFO)
	end
	docs_fzf_exec(entries, {
		prompt = "TOC> ",
		-- ctrl-g closes the TOC and leaves the reader on the page (it is not a
		-- level of the picker chain: it went to the :Docs root), and choosing a
		-- heading opens no picker, so it is never anyone's parent
		back = function()
			if vim.api.nvim_win_is_valid(win) then
				vim.api.nvim_set_current_win(win)
			end
		end,
		leaf = true,
		fzf_opts = { ["--with-nth"] = "2..", ["--delimiter"] = "\\t", ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				local lnum = sel and sel[1] and tonumber(sel[1]:match("^(%d+)"))
				if lnum and vim.api.nvim_win_is_valid(win) then
					vim.api.nvim_set_current_win(win)
					-- Clamp: the buffer may have been replaced by a shorter doc
					-- since the picker was built, and an out-of-range line throws.
					lnum = math.min(lnum, vim.api.nvim_buf_line_count(vim.api.nvim_win_get_buf(win)))
					vim.api.nvim_win_set_cursor(win, { lnum, 0 })
					vim.cmd.normal({ "zz", bang = true })
				end
			end,
		},
	})
end

-- A heading's text as the reader sees it: code spans, emphasis, links and
-- backslash escapes taken out ("Translating PowerPC `stw` into IR" listed its
-- backticks in the TOC).
M._plain_title = function(t)
	-- a signature heading's optional source link (ruling 12) is not its title
	t = t:gsub("%s+%[source%]%b()%s*$", "")
	t = t:gsub("^(`.*`)%s+source%s*$", "%1") -- (the same once delinked)
	t = t:gsub("!?%[([^%]]*)%]%b()", "%1")
	-- Code spans first, and kept out of the rest: `recvuntilS(*a, **kw)` lost
	-- its asterisks to the emphasis rule ("a, *kw"), and a backslash inside
	-- code is the author's own.
	local code = {}
	t = t:gsub("(`+)(.-)%1", function(_, body)
		code[#code + 1] = body
		return "\0" .. #code .. "\0"
	end)
	-- (an escaped character is literal: kept aside like the code spans)
	t = t:gsub("\\(%p)", function(c)
		code[#code + 1] = c
		return "\0" .. #code .. "\0"
	end)
	t = t:gsub("%*%*(.-)%*%*", "%1"):gsub("__(.-)__", "%1")
	t = t:gsub("%f[%w%*]%*([^%*]+)%*", "%1"):gsub("%f[%w_]_([^_]+)_%f[^%w_]", "%1")
	-- HTML entities a source page kept (Ghidra's "launcher &mdash; ...")
	local ENT = { mdash = "—", ndash = "–", amp = "&", lt = "<", gt = ">", quot = '"', apos = "'", nbsp = " ", hellip = "…", rarr = "→", larr = "←" }
	t = t:gsub("&(%a+);", function(n) return ENT[n] end)
	t = t:gsub("&#(%d+);", function(n) return vim.fn.nr2char(tonumber(n)) end)
	t = t:gsub("%z(%d+)%z", function(i) return code[tonumber(i)] end)
	return t
end
local follow_link -- forward declaration; assigned after open_file is defined
local render_shell -- forward declaration; gd on a man page (render_lines) renders through it
local gs_source -- forward declaration; assigned after the `simple` table exists
-- Version pickers keyed by provider name, populated as versioned providers are
-- registered (register_versioned below, plus the hand-rolled kernel/glibc/ghidra
-- pickers). `:V` in a docs buffer re-opens the CURRENT provider's picker; the
-- provider is the first path segment of the doc dir, exactly as gs_source reads it.
local VERSIONED_PICK = {}
local function version_repick(dir)
	local name = dir and dir:match("/docs/([^/]+)")
	local f = name and VERSIONED_PICK[name]
	if f then
		return f()
	end
	M.notify("No versioned document here (:V / :Version)", vim.log.levels.INFO)
end
local last_picker -- re-open the current provider's fuzzy finder (ctrl-g in a doc)
-- The ROOT of the picker chain the reader is in: the :Docs menu for everything
-- started from :Docs / :DocsGrep / :DocsFile, the crate list for :DocsRust. Set
-- by those entry points, reached from anywhere by ctrl-g in a picker, <leader>R
-- in a rendered doc, or :DocsRoot. Where last_picker steps back one level,
-- M.root jumps to the top. Kept on M (not as main-chunk locals): the chunk is
-- at Lua's 200-local cap.
function M.root()
	if M.root_picker then
		return M.root_picker()
	end
	return M.open()
end
-- Every picker in this module goes through here (never fzf().fzf_exec directly):
-- the ctrl-g -> root action, the header hint and one matching rule for every
-- picker. The body is M._docs_fzf_exec in lua/config/docs/search.lua.
docs_fzf_exec = function(entries, opts)
	return M._docs_fzf_exec(entries, opts)
end
-- Docs-only live grep (<leader>fg in a docs buffer / :DocsGrep) and its
-- file-finder twin (<leader>ff / :DocsFile), plus :DocsRust. These are the only
-- main-chunk locals they need visible to render_lines; the rest live in
-- do-blocks below (Lua caps a chunk at 200 locals).
local docs_grep, docs_file, docs_rust, jump_to_match, pending_grep_jump
-- Bumped on every user-initiated open; an async render (pandoc/curl) checks it
-- before drawing so a slow conversion cannot clobber a doc opened after it.
local render_seq = 0

-- ── markdown link scanner ────────────────────────────────────────────────
-- Find the `[label](destination)` spans on a line. Neither pattern form is
-- correct here: "%[[^%]]*%]" cannot cross the escaped bracket in a caption like
-- "![The (Modern) Boot Process \[0x01\]](media/x.gif)" and reports no link at
-- all, while "%[.-%]" walks past it but then lets a NON-link "![phrase]" earlier
-- on the line swallow a later real link's label. So close the label by hand,
-- honouring the backslash escape, and only then require the "(" that makes it a
-- link. One scanner, used by every caller, so the three sites cannot drift.
--   line   text to scan
--   init   1-based index to start from
--   image  true to accept only image links (a "!" immediately before the "[")
-- Returns start, stop, destination, destination_start -- or nil when the line
-- holds no further link. `start` is the "[" (the "!" for an image link) and
-- `stop` the closing ")", so a caller can test the cursor against the span.
local function md_link(line, init, image)
	local i = init or 1
	while i <= #line do
		local open = line:find("[", i, true)
		if not open then
			return nil
		end
		i = open + 1
		local bang = open > 1 and line:sub(open - 1, open - 1) == "!"
		if not image or bang then
			-- Walk the label to the "]" that really closes it: "\]" is an
			-- escaped bracket inside the text, not the terminator.
			-- Brackets nest, as CommonMark allows: ruling 1's citation
			-- reference `[[N]](#id)` is a link whose text is "[N]" (it showed
			-- as raw markup), and its definition `[[N](#back)] text` a bracket
			-- around a link.
			local j, close, depth = open + 1, nil, 1
			while j <= #line do
				local c = line:sub(j, j)
				if c == "\\" then
					j = j + 2 -- skip the escape AND the character it escapes
				elseif c == "[" then
					depth = depth + 1
					j = j + 1
				elseif c == "]" then
					depth = depth - 1
					if depth == 0 then
						close = j
						break
					end
					j = j + 1
				else
					j = j + 1
				end
			end
			if close and line:sub(close + 1, close + 1) == "(" then
				-- Balance the destination's own parentheses, as CommonMark
				-- requires. Stopping at the first ")" truncated every path that
				-- contains one -- the Linternals captures are literally named
				-- "Linternals_ The (Modern) Boot Process ...", so <CR> looked
				-- for a file called "…Linternals_ The (Modern".
				local depth, k, stop = 1, close + 2, nil
				while k <= #line do
					local c = line:sub(k, k)
					if c == "\\" then
						k = k + 1
					elseif c == "(" then
						depth = depth + 1
					elseif c == ")" then
						depth = depth - 1
						if depth == 0 then
							stop = k
							break
						end
					end
					k = k + 1
				end
				if stop then
					return (bang and open - 1 or open), stop, line:sub(close + 2, stop - 1), close + 2
				end
			end
		end
	end
end

-- Inline links are shown as their text alone. `[text](https://a/long/url)` in
-- the buffer made every paragraph wrap at the wrong place: Neovim breaks a
-- line by its real length, so a sentence with three links wrapped after a few
-- words and left a lone "." on the next row, even with the URL concealed. So
-- the destination is taken OUT of the buffer and kept in a side table
-- (M._links[buf][lnum] = { {first_col, last_col, destination}, ... }, 1-based
-- byte columns of the link text), which `gd` / <CR> consult first. Images are
-- left as written (show_figure reads them from the line), as are code blocks
-- and code spans.
M._links = {}
-- A bracketed text that is not a link, `[1]`, `[User] DOS`, `[^2]`, is a
-- "shortcut link" to the markdown parser, and its brackets are concealed
-- (conceallevel=2): ruling 1's citation `[[1]](refs.md#ref-1)`, shown as
-- "[1]" once its target is lifted out, read "Avatar21". Such brackets are
-- written escaped (`\[1\]`): the escapes are concealed instead, so the reader
-- sees "[1]". Not touched: images, a reference link `[text][id]` and its
-- definition `[id]: url`, code spans, an already escaped bracket. `spans`
-- (the line's lifted links, byte columns) shift with the inserted escapes.
-- Returns the line and the spans.
M._escape_shortcuts = function(line, spans)
	if not line:find("[", 1, true) then
		return line, spans
	end
	local code = {}
	local pos = 1
	while true do
		local a, b, ticks = line:find("(`+)", pos)
		if not a then break end
		local c, d = line:find(ticks, b + 1, true)
		if not c then break end
		code[#code + 1] = { a, d }
		pos = d + 1
	end
	local function in_code(i)
		for _, r in ipairs(code) do
			if i >= r[1] and i <= r[2] then return true end
		end
	end
	-- the byte positions to escape
	local esc = {}
	local i = 1
	while i <= #line do
		local c = line:sub(i, i)
		if c == "\\" then
			i = i + 2
		elseif c == "[" and not in_code(i) and line:sub(i - 1, i - 1) ~= "!" and line:sub(i - 1, i - 1) ~= "]" then
			-- its closing bracket, nesting balanced
			local j, depth = i + 1, 1
			while j <= #line do
				local cj = line:sub(j, j)
				if cj == "\\" then
					j = j + 1
				elseif cj == "[" then
					depth = depth + 1
				elseif cj == "]" then
					depth = depth - 1
					if depth == 0 then break end
				end
				j = j + 1
			end
			local nxt = line:sub(j + 1, j + 1)
			if j <= #line and nxt ~= "(" and nxt ~= "[" and nxt ~= ":" then
				esc[i], esc[j] = true, true
			end
			i = i + 1
		else
			i = i + 1
		end
	end
	if not next(esc) then
		return line, spans
	end
	local pieces, shift = {}, {}
	local added = 0
	for k = 1, #line do
		if esc[k] then
			pieces[#pieces + 1] = "\\"
			added = added + 1
		end
		pieces[#pieces + 1] = line:sub(k, k)
		shift[k] = added -- escapes inserted at or before byte k
	end
	if spans then
		for _, sp in ipairs(spans) do
			-- (an escape inserted AT the span's first byte is inside it)
			sp[1] = sp[1] + (shift[sp[1]] or added) - (esc[sp[1]] and 1 or 0)
			sp[2] = sp[2] + (shift[sp[2]] or added)
		end
	end
	return table.concat(pieces), spans
end
M._delink = function(lines)
	local out, table_ = {}, {}
	local fence
	for n, line in ipairs(lines) do
		local fm = line:match("^[ \t>]*([`~][`~][`~]+)")
		if fm then
			if not fence then
				fence = fm
			elseif fm:sub(1, 1) == fence:sub(1, 1) and #fm >= #fence then
				fence = nil
			end
			out[n] = line
		elseif fence then
			out[n] = line
		elseif not line:find("](", 1, true) then
			out[n] = line:find("[", 1, true) and M._escape_shortcuts(line, nil) or line
		else
			-- Byte ranges of code spans, so a "[x](y)" quoted as code is kept.
			local code = {}
			local pos = 1
			while true do
				local a, b, ticks = line:find("(`+)", pos)
				if not a then break end
				local c, d = line:find(ticks, b + 1, true)
				-- the closing run must be exactly as long as the opening one
				while c and (line:sub(d + 1, d + 1) == "`" or line:sub(c - 1, c - 1) == "`") do
					c, d = line:find(ticks, d + 1, true)
				end
				if not c then break end
				code[#code + 1] = { a, d }
				pos = d + 1
			end
			local function in_code(i)
				for _, r in ipairs(code) do
					if i > r[1] and i < r[2] then return true end
				end
				return false
			end
			local pieces, spans, last, s, width = {}, {}, 1, 1, 0
			while true do
				local a, b, dest, dstart = md_link(line, s)
				if not a then break end
				local label = line:sub(a + 1, dstart - 3)
				if line:sub(a, a) == "!" and not in_code(a) and dest ~= "" then
					-- An image keeps its markup (snacks.image draws it from the
					-- buffer) but not its destination: a long URL or absolute
					-- path, concealed, still counted toward the wrapped line's
					-- height and left a blank screen row under the figure. A
					-- short token ("i:3", M._img_token) stands in for it, and
					-- the span maps the whole image to the real destination.
					local before = line:sub(last, a - 1)
					local img = "![" .. line:sub(a + 2, dstart - 3) .. "](" .. M._img_token(dest) .. ")"
					pieces[#pieces + 1] = before
					pieces[#pieces + 1] = img
					spans[#spans + 1] = { width + #before + 1, width + #before + #img, dest, img = true }
					width = width + #before + #img
					last, s = b + 1, b + 1
				elseif line:sub(a, a) == "!" or in_code(a) or label:find("![", 1, true) or label == "" then
					s = (line:sub(a, a) == "!" or label == "") and (b + 1) or (a + 1)
				else
					local before = line:sub(last, a - 1)
					pieces[#pieces + 1] = before
					width = width + #before
					-- A code-span name whose argument list is a code span of its
					-- own (javadoc / rustdoc: [`launch`](#…)`(Layout l, …)`): with
					-- the link gone the two spans touch, "`launch``(…)`", and the
					-- screen shows a stray backtick pair. Made one span,
					-- "`launch(…)`", the link still on the name.
					local after = b + 1
					local merge = label:match("^`[^`]+`$") and line:sub(b + 1, b + 1) == "`" and line:sub(b + 2, b + 2) ~= "`"
					if merge then
						label = label:sub(1, -2)
						after = b + 2
					end
					pieces[#pieces + 1] = label
					spans[#spans + 1] = { width + 1, width + #label, dest }
					width = width + #label
					last, s = after, b + 1
				end
			end
			if #spans > 0 then
				pieces[#pieces + 1] = line:sub(last)
				out[n], table_[n] = M._escape_shortcuts(table.concat(pieces), spans)
			else
				out[n] = M._escape_shortcuts(line, nil)
			end
		end
	end
	return out, table_
end

-- Put the cursor on a search hit after its page has rendered. `j` is
-- { needle = the hit's line as ripgrep printed it, lnum = its line in the
-- file that was searched, exact = true when that file IS the rendered text }.
--
-- The file searched and the buffer shown are often not line-for-line the same:
-- an RST source is converted on open (188 source lines became 71), and even a
-- stored page loses a line when front matter is stripped. Searching the buffer
-- for the raw hit text failed whenever markup differed, and falling back to
-- the source line number then landed somewhere unrelated. So: compare text
-- with the markup taken out on both sides, and among the lines that match
-- choose the one nearest to where the hit should be.
-- The line of `lines` (a page as displayed) that the hit `j` lands on. Pure,
-- so the picker preview centres on exactly the line the open will.
M._match_line = function(lines, j)
	local function plain_key(s)
		s = s:gsub("%[([^%]]*)%]%b()", "%1") -- [text](url) -> text
		s = s:gsub("</?%a[%w:_.-]*[^<>]*>", " ") -- XML / HTML tags (DocBook, HTML sources)
		s = s:gsub("%s<%a[%w+.-]*:[^>]*>", " ") -- an RST link's target: `text <url>`_
		s = s:gsub("\\([%p])", "%1")
		s = s:gsub("[`*_~|>#]", " ")
		s = s:gsub(":[%w:]+:", " ") -- :role: markers in RST source
		s = s:gsub("%s+", " ")
		return vim.trim(s):lower()
	end
	local n = #lines
	local target = math.max(1, math.min(j.lnum or 1, n))
	local key = j.needle and plain_key(j.needle) or ""
	-- each line reduced once, however many keys are tried against it
	local plain = {}
	local function matches(i, k)
		if k == "" then
			return false
		end
		plain[i] = plain[i] or plain_key(lines[i])
		return plain[i]:find(k, 1, true) ~= nil
	end
	local best
	if j.exact and (key == "" or matches(target, key)) then
		best = target
	elseif key ~= "" then
		-- Scale the source line to the buffer when the two differ in length.
		local guess = target
		if j.path and not j.exact then
			local ok, src = pcall(vim.fn.readfile, j.path)
			if ok and #src > 0 and j.lnum then
				guess = math.max(1, math.floor(j.lnum * n / #src + 0.5))
			end
		end
		-- The whole hit line first, then its longest run of words (a hit in
		-- a long line may be only partly on one buffer line, or its markup
		-- may have been rewritten around it).
		local keys = { key }
		local longest = ""
		for run in key:gmatch("[%w][%w ._%-]*[%w]") do
			if #run > #longest then
				longest = run
			end
		end
		if #longest >= 6 and longest ~= key then
			keys[#keys + 1] = longest
		end
		-- Then ever shorter runs of its words from either end: a source
		-- line that ends in an RST substitution ("... a bus network. |ns3|",
		-- shown as "ns-3") or starts mid-construct still lands on its line.
		local words = vim.split(key, " ", { trimempty = true })
		for len = #words - 1, 3, -1 do
			for _, from in ipairs({ 1, #words - len + 1 }) do
				local k = table.concat(words, " ", from, from + len - 1)
				if #k >= 12 then
					keys[#keys + 1] = k
				end
			end
		end
		for _, k in ipairs(keys) do
			local dist
			for i = 1, n do
				if matches(i, k) then
					local d = math.abs(i - guess)
					if not dist or d < dist then
						best, dist = i, d
					end
				end
			end
			if best then
				break
			end
		end
		best = best or guess
	else
		best = target
	end
	return math.max(1, best)
end
jump_to_match = function(j, legacy_lnum)
	if type(j) ~= "table" then
		j = { needle = j, lnum = legacy_lnum }
	end
	local win = viewer_win
	if not (win and vim.api.nvim_win_is_valid(win)) then
		return
	end
	vim.api.nvim_win_call(win, function()
		local buf = vim.api.nvim_win_get_buf(win)
		local best = M._match_line(vim.api.nvim_buf_get_lines(buf, 0, -1, false), j)
		-- (a page returned to by <C-o>/<C-i>: the very column and screen
		-- position it was left at, as a browser's Back restores them)
		if j.col and j.topline and best == j.lnum then
			pcall(vim.fn.winrestview, { lnum = best, col = j.col, topline = j.topline })
			return
		end
		pcall(vim.api.nvim_win_set_cursor, win, { best, j.col or 0 })
		vim.cmd("normal! zz")
	end)
end

-- The docs picker fzf-lua ran last (its resume data), or nil when the last
-- picker was not a docs one: every docs picker carries the ctrl-g -> root
-- action (docs_fzf_exec), which no other picker binds.
M._resume_snapshot = function()
	local ok, cfg = pcall(require, "fzf-lua.config")
	local rd = ok and cfg.__resume_data
	local o = rd and rd.opts
	if type(o) ~= "table" or not rd.contents or type(o.actions) ~= "table" or not o.actions["ctrl-g"] then
		return nil
	end
	return { opts = o, contents = rd.contents, query = o.query or rd.last_query }
end
-- Reopen a snapshot with fzf-lua's resume: its rows, prompt and the query the
-- reader had typed. Another picker may have run since, so the snapshot is put
-- back as fzf-lua's resume data first. False when it could not.
M._resume = function(snap)
	local ok = pcall(function()
		-- The picker fzf-lua keeps hidden after an Enter is this very one (a
		-- page's ctrl-g straight after opening it): unhide it, which brings
		-- back everything as it was, rows, query and cursor, a live search's
		-- results included.
		local W = require("fzf-lua.win")
		local me = W.__SELF and W.__SELF()
		if me and me._o == snap.opts and me.hidden and me:hidden() then
			require("fzf-lua").resume()
			return
		end
		local cfg = require("fzf-lua.config")
		cfg.__resume_data = cfg.__resume_data or {}
		cfg.__resume_data.opts = snap.opts
		cfg.__resume_data.contents = snap.contents
		cfg.__resume_data.last_query = snap.query
		snap.opts.query = snap.query
		-- and the cursor on the row that was picked: its place in the list as
		-- fzf filters it for that query (fzf's own order, so fzf --filter with
		-- the picker's matching options gives it), applied when the list loads
		-- (a keymap entry, not fzf_opts["--bind"]: fzf-lua rebuilds --bind from
		-- opts.keymap.fzf on every start)
		local o = snap.opts
		o.keymap = o.keymap or {}
		o.keymap.fzf = o.keymap.fzf or {}
		if o._docs_pos_bind then
			-- (drop the previous resume's own binding before adding a new one)
			o.keymap.fzf.load = o._docs_pos_bind.prev
			o._docs_pos_bind = nil
		end
		local pos = M._row_pos(snap)
		if pos and pos > 1 then
			o._docs_pos_bind = { prev = o.keymap.fzf.load }
			o.keymap.fzf.load = (o.keymap.fzf.load and (o.keymap.fzf.load .. "+") or "+") .. "pos(" .. pos .. ")"
		end
		-- Not fzf-lua's resume(): that first UNHIDES the picker it last hid
		-- (the one ctrl-g was pressed in), so walking up stayed put. Its body
		-- minus the unhide: a new window, the hidden one discarded.
		local core = require("fzf-lua.core")
		if core.fzf_wrap then
			o.cwd = o.cwd and require("fzf-lua.libuv").expand(o.cwd) or nil
			core.fzf_wrap(snap.contents, o)
		else
			require("fzf-lua").resume()
		end
	end)
	return ok
end
-- The 1-based place of snap.sel (the row picked) among the rows the picker
-- shows for snap.query, or nil (rows from a command, or not found).
M._row_pos = function(snap)
	if not (snap.sel and type(snap.contents) == "table") then
		return nil
	end
	if not snap.query or snap.query == "" then
		for i, r in ipairs(snap.contents) do
			if r == snap.sel or (M._strip_typo and M._strip_typo(r) == snap.sel) then
				return i
			end
		end
		return nil
	end
	local args = { "fzf", "--filter", snap.query }
	for _, k in ipairs({ "--exact", "--tiebreak", "--nth", "--delimiter", "--scheme", "--no-sort", "--with-nth", "-i", "+i", "--literal" }) do
		local v = snap.opts.fzf_opts and snap.opts.fzf_opts[k]
		if v == true then
			args[#args + 1] = k
		elseif v then
			args[#args + 1] = k .. "=" .. tostring(v)
		end
	end
	local ok, res = pcall(function()
		return vim.system(args, { stdin = table.concat(snap.contents, "\n"), text = true, timeout = 3000 }):wait()
	end)
	if not ok or not res.stdout then
		return nil
	end
	local i = 0
	for line in res.stdout:gmatch("[^\n]+") do
		i = i + 1
		if line == snap.sel or (M._strip_typo and M._strip_typo(line) == snap.sel) then
			return i
		end
	end
end

-- Page-to-page history for <C-o> / <C-i>. Every page is a fresh scratch
-- buffer (bufhidden=wipe), so Neovim's jumplist entry for the page a gd left
-- died with it and <C-o> fell through to the empty start buffer. Instead the
-- viewer window keeps its own list: the page (its stored file, directory,
-- title and cursor line) a link left is pushed here when the next page draws,
-- and the page keys walk it, using the native jumplist first while it still
-- has a place on the page being read (an in-page #anchor jump).
M._hist = {}
M._page_history = function(win, prev)
	local nav = M._hist_nav
	M._hist_nav = nil
	local from_link = M._link_nav
	M._link_nav = false
	if not (from_link or nav) or not vim.api.nvim_buf_is_valid(prev) then
		return
	end
	local src = vim.b[prev].docs_src
	if not src then
		return
	end
	local h = M._hist[win] or { back = {}, fwd = {} }
	M._hist[win] = h
	local cur = vim.api.nvim_win_get_cursor(win)
	local e = {
		src = src, dir = vim.b[prev].docs_dir, line = cur[1], col = cur[2],
		topline = vim.fn.getwininfo(win)[1].topline,
		title = (vim.api.nvim_buf_get_name(prev):gsub("^docs://%d+/", "")),
	}
	if nav == "back" then
		table.insert(h.fwd, e)
	elseif nav == "fwd" then
		table.insert(h.back, e)
	else
		table.insert(h.back, e)
		h.fwd = {} -- a new step drops the pages ahead, as a browser does
	end
end
-- <C-o> ("back") / <C-i> ("fwd") on a page.
M._page_jump = function(dir_)
	local win = vim.api.nvim_get_current_win()
	local buf = vim.api.nvim_get_current_buf()
	-- the native jumplist first, while it has a place on this very page
	local jl, pos = unpack(vim.fn.getjumplist())
	pos = pos + 1 -- 1-based index of the current position
	local native = false
	if dir_ == "back" then
		for i = pos - 1, 1, -1 do
			if jl[i] and jl[i].bufnr == buf then native = true break end
		end
	else
		for i = pos + 1, #jl do
			if jl[i] and jl[i].bufnr == buf then native = true break end
		end
	end
	local h = M._hist[win]
	local list = h and (dir_ == "back" and h.back or h.fwd)
	if native or not (list and #list > 0) then
		-- (normal!, not feedkeys: the jump is done when this returns)
		local key = dir_ == "back" and "\15" or "\t"
		return pcall(vim.cmd, "normal! " .. vim.v.count1 .. key)
	end
	local e = table.remove(list)
	M._hist_nav = dir_
	pending_grep_jump = { lnum = e.line, col = e.col, topline = e.topline, exact = true, path = e.src }
	M._expire_jump(pending_grep_jump)
	if e.src:find("/.webcache/", 1, true) then
		return M._page(e.src, e.dir, e.title)
	end
	return M._open(e.src) -- (open_file, defined below)
end

-- ── render lines in a reused right vsplit with the given filetype ─────────
-- Every caller that renders synchronously bumps render_seq through this, so an
-- async render still in flight cannot overwrite what the user is now reading.
local function render_lines(lines, ft, dir, title, src)
	render_seq = render_seq + 1
	if not lines or #lines == 0 then
		return M.notify("Nothing to render", vim.log.levels.WARN)
	end
	-- `src`: the stored file these lines came from, when there is one. Its
	-- anchors (<file>.anc, written at build time) are what #fragment links and
	-- the symbol index resolve against.
	local links
	if (ft or "markdown") == "markdown" then
		lines, links = M._delink(lines)
	end
	-- Capture the picker that produced this doc, so ctrl-g reopens THIS provider's
	-- finder even after another provider has since been browsed (last_picker is
	-- module-global; at render time it still points at this doc's provider).
	local reopen = last_picker
	-- ... and the picker itself as fzf-lua last ran it (opts, rows, the query
	-- typed): ctrl-g resumes exactly that picker, query and all, instead of
	-- rebuilding it empty (V2), one level up (V5) or relabelled (V7).
	local la = M._last_action
	M._last_action = nil
	local resume = (la and la.snap and vim.uv.now() - la.t < 600000) and la.snap or M._resume_snapshot()
	M._parent_cand = nil -- the action opened a page, not a child picker

	-- Reuse the tracked viewer window if still valid, else recover it by tag,
	-- else open a new split.
	local win = viewer_win
	if not (win and vim.api.nvim_win_is_valid(win)) then
		win = nil
		for _, w in ipairs(vim.api.nvim_list_wins()) do
			if vim.w[w].docs_viewer then
				win = w
				break
			end
		end
	end
	if win then
		-- Focus it only when it is on this tabpage: a slow render that lands
		-- after the user has moved on should fill the viewer, not drag them
		-- back (and never switch tabpage under them).
		if vim.api.nvim_win_get_tabpage(win) == vim.api.nvim_get_current_tabpage() then
			vim.api.nvim_set_current_win(win)
		end
	else
		vim.cmd.vsplit({ mods = { split = "belowright" } })
		win = vim.api.nvim_get_current_win()
	end
	viewer_win = win
	vim.w[win].docs_viewer = true

	-- Scratch buffer: buftype=nofile, noswapfile, nomodeline, unlisted are the
	-- defaults for nvim_create_buf(false, true); only bufhidden needs override.
	local buf = vim.api.nvim_create_buf(false, true)
	vim.bo[buf].bufhidden = "wipe"
	viewer_seq = viewer_seq + 1
	pcall(vim.api.nvim_buf_set_name, buf, string.format("docs://%d/%s", viewer_seq, title or "doc"))
	-- Fill and guard the buffer BEFORE mutating the window. readfile() renders an
	-- embedded NUL as a literal newline, which nvim_buf_set_lines rejects; if that
	-- threw after the buffer was already swapped in, the user would be left with an
	-- empty, modifiable, keymap-less scratch buffer on top of the previous doc.
	-- Aborting here leaves the current doc untouched. (is_binary catches the known
	-- cases up front; this is the backstop for a binary it does not recognise.)
	if not pcall(vim.api.nvim_buf_set_lines, buf, 0, -1, false, lines) then
		pcall(vim.api.nvim_buf_delete, buf, { force = true })
		return M.notify("Could not render " .. (title or "doc") .. " (unreadable content)", vim.log.levels.WARN)
	end
	-- Wiping the previous doc buffer re-sourced syntax/markdown.vim (the
	-- TSHighlighter teardown re-runs the syntaxset FileType autocmd), ~14 ms on
	-- every open whatever the size. Clearing its filetype first makes the wipe
	-- free (measured: median open 20.5 -> 8.4 ms).
	-- Only when this window is its last one: a doc the user :vsplit stays
	-- highlighted in the other split.
	local prev = vim.api.nvim_win_get_buf(win)
	M._page_history(win, prev)
	if
		prev ~= buf
		and vim.api.nvim_buf_is_valid(prev)
		and vim.api.nvim_buf_get_name(prev):match("^docs://")
		and #vim.fn.win_findbuf(prev) == 1
	then
		-- (its b:undo_ftplugin dropped first: the buffer is about to be wiped,
		-- so nothing needs restoring, and markdown.vim's undo, "sil! nunmap
		-- <buffer> [[ ...", left "E31: No such mapping" in v:errmsg on every
		-- page open)
		pcall(function()
			vim.b[prev].undo_ftplugin = nil
			vim.bo[prev].filetype = ""
		end)
	end
	vim.api.nvim_win_set_buf(win, buf)
	vim.b[buf].docs_src = src
	M._hook_snacks()
	if links and next(links) then
		M._links[buf] = links
		M._link_ns = M._link_ns or vim.api.nvim_create_namespace("jb.docs.links")
		vim.api.nvim_set_hl(0, "DocsLink", { default = true, link = "Underlined" })
		for lnum, spans in pairs(links) do
			for _, sp in ipairs(spans) do
				pcall(vim.api.nvim_buf_set_extmark, buf, M._link_ns, lnum - 1, sp[1] - 1,
					{ end_col = sp[2], hl_group = "DocsLink", priority = 200 })
			end
		end
		vim.api.nvim_create_autocmd("BufWipeout", {
			buffer = buf,
			once = true,
			callback = function() M._links[buf] = nil end,
		})
	end

	-- Prose-friendly window-local viewport (wrap only for prose, not code).
	local prose = ft == nil or ft == "" or ft == "markdown" or ft == "rst"
	local wo = {
		number = false,
		relativenumber = false,
		signcolumn = "no",
		foldcolumn = "0",
		foldenable = false,
		list = false,
		cursorline = true,
		wrap = prose,
		linebreak = prose,
		-- A code line longer than the pane wraps (one window cannot wrap prose
		-- and not code), so its continuation rows start at the line's own
		-- indent rather than at column 0, and the code's shape stays readable;
		-- a list item's continuation likewise hangs under its text.
		breakindent = prose,
		breakindentopt = "list:-1",
		colorcolumn = "", -- no 72/80-col ruler in the reading pane
	}
	for k, v in pairs(wo) do
		vim.api.nvim_set_option_value(k, v, { scope = "local", win = win })
	end
	-- 'breakat' (global-only): a wrapped line breaks at blanks, "-" and "/"
	-- only. The default also breaks after ":", ".", "!", "?", ";", ",", so a
	-- smiley ":)" or "e.g." was split across rows. (Every other window here
	-- is 'nowrap', which ignores it.)
	vim.o.breakat = " \t-/"

	-- vim-sleuth runs its indent heuristics on FileType for any named buffer;
	-- pointless on a read-only doc and 5-14 ms a pop. (With the wipe fix above:
	-- median open 3.5 ms, max 8 ms across the whole library.)
	vim.b[buf].sleuth_automatic = 0
	local is_md = (ft or "markdown") == "markdown"
	-- filetype last, while `win` is current, so ftplugin setlocal stays scoped.
	vim.bo[buf].filetype = ft or "markdown"
	vim.bo[buf].modifiable = false
	if is_md then
		-- Hide what is markup, not text: link destinations, emphasis markers,
		-- backslash escapes. The cursor line stays rendered in normal mode
		-- (concealcursor) so moving through a page does not make it jump;
		-- `gd` still reads the link under the cursor from the buffer text.
		vim.api.nvim_set_option_value("conceallevel", 2, { scope = "local", win = win })
		-- (and in visual mode: ruling 13, no markdown escape is ever shown,
		-- the cursor line included)
		vim.api.nvim_set_option_value("concealcursor", "nvc", { scope = "local", win = win })
	else
		vim.api.nvim_set_option_value("conceallevel", 0, { scope = "local", win = win })
	end
	-- Re-clear colorcolumn AFTER filetype: a markdown/ftplugin FileType autocmd
	-- re-applies the user's global ruler (cc=72) onto this window otherwise.
	vim.api.nvim_set_option_value("colorcolumn", "", { scope = "local", win = win })

	vim.keymap.set("n", "q", function()
		render_seq = render_seq + 1 -- an in-flight render must not reopen a closed viewer
		pcall(vim.api.nvim_win_close, 0, true)
	end, { buffer = buf, nowait = true, silent = true, desc = "Close docs viewer" })
	vim.keymap.set("n", "<leader>fs", docs_toc, { buffer = buf, desc = "Docs: table of contents" })
	vim.keymap.set("n", "<leader>fg", function() docs_grep() end,
		{ buffer = buf, nowait = true, silent = true, desc = "Docs: grep the docs library" })
	vim.keymap.set("n", "<leader>ff", function() docs_file() end,
		{ buffer = buf, nowait = true, silent = true, desc = "Docs: find a doc by name" })
	vim.keymap.set("n", "<leader>fa", function() M.symbols() end,
		{ buffer = buf, nowait = true, silent = true, desc = "Docs: find an API by name" })
	-- ctrl-g (the one "back" key, in pages and pickers alike) resumes the
	-- picker that produced this doc, with its query. Bound for every viewer:
	-- web articles and man pages render with no dir. (D, the old key, is
	-- Neovim's own again: it was easy to hit by accident.)
	vim.keymap.set("n", "<C-g>", function()
		if resume and M._resume(resume) then
			last_picker = reopen or last_picker
			return
		end
		if reopen then
			reopen()
		end
	end, { buffer = buf, nowait = true, silent = true, desc = "Docs: reopen this provider's fuzzy finder" })
	vim.keymap.set("n", "<leader>R", M.root,
		{ buffer = buf, nowait = true, silent = true, desc = "Docs: back to the root picker" })
	vim.keymap.set("n", "<C-o>", function() M._page_jump("back") end,
		{ buffer = buf, silent = true, desc = "Docs: back (in the page, then the page a link left)" })
	vim.keymap.set("n", "<C-i>", function() M._page_jump("fwd") end,
		{ buffer = buf, silent = true, desc = "Docs: forward (in the page, then the page <C-o> left)" })
	if ft == "man" then
		-- gd follows the cross-reference under the cursor (e.g. gd on `read`
		-- opens read's man page) in a new split, so this page is not replaced.
		vim.keymap.set("n", "gd", function()
			-- Not :Man: man.lua reuses the current window when its filetype is
			-- already "man", which edited man:// over this viewer and, with
			-- bufhidden=wipe, destroyed the doc. Render into a fresh split with
			-- the same viewer (cached like the man pickers).
			local word = vim.fn.expand("<cword>")
			if word == "" then
				return
			end
			-- Confirm the page exists BEFORE splitting: splitting first leaked
			-- a window (marked docs_viewer, so later renders could land in it)
			-- every time the word under the cursor had no man page.
			vim.system({ "man", "-w", word }, { text = true, timeout = 5000 }, function(res)
				vim.schedule(function()
					if res.code ~= 0 then
						return M.notify("No man page for " .. word, vim.log.levels.INFO)
					end
					vim.cmd.vsplit({ mods = { split = "belowright" } })
					-- Hand the new split over as the viewer, otherwise
					-- render_lines follows the tracked viewer_win and puts the
					-- new page back in the old window, leaving the stale one
					-- here and leaking a window on every jump.
					viewer_win = vim.api.nvim_get_current_win()
					vim.w[viewer_win].docs_viewer = true
					-- The section `man -w` resolved (…/man3/read.3.gz): the man N
					-- picker's own row and key, so the page has ONE cache file
					-- (a sectionless "man::read" key was a second copy of it).
					local sec = (res.stdout or ""):match("/man([%w]+)/[^/\n]*\n?$")
					if sec then
						return M._fly_open(M._man_row(sec, word))
					end
					render_shell("MANWIDTH=90 man --nh --nj " .. shq(word) .. " 2>/dev/null | col -bx", word, "man", "man::" .. word, "man")
				end)
			end)
		end, { buffer = buf, nowait = true, silent = true, desc = "Docs: follow man cross-reference" })
	end
	if is_md and not dir then
		-- A page rendered with no directory (render_shell: OCaml, crates,
		-- Multiboot, GNU Make; Hoogle) still shows its links: follow the
		-- absolute and #fragment ones (follow_link handles a nil dir).
		vim.keymap.set("n", "gd", function()
			follow_link()
		end, { buffer = buf, nowait = true, silent = true, desc = "Docs: follow link under cursor" })
	end
	if dir then
		vim.b[buf].docs_dir = dir
		vim.keymap.set("n", "gd", function()
			follow_link()
		end, { buffer = buf, nowait = true, silent = true, desc = "Docs: follow link under cursor" })
		vim.keymap.set("n", "gs", function()
			gs_source(dir)
		end, { buffer = buf, silent = true, desc = "Docs: explore this project's source" })
		-- :Src, buffer-local so it exists only inside a docs viewer (not globally).
		vim.api.nvim_buf_create_user_command(buf, "Src", function()
			gs_source(dir)
		end, { desc = "Explore this project's source (docs viewer only)" })
		-- :V / :Ver / :Version — re-open THIS provider's version picker so you can
		-- jump to another release of the doc/source you are reading. Buffer-local,
		-- so it does nothing (a note) outside a versioned document.
		for _, alias in ipairs({ "V", "Ver", "Version" }) do
			vim.api.nvim_buf_create_user_command(buf, alias, function()
				version_repick(dir)
			end, { desc = "Pick a version of this doc/source (docs viewer only)" })
		end
		vim.keymap.set("n", "<leader>fe", function()
			require("oil").toggle_float(dir)
		end, { buffer = buf, desc = "Oil (this doc's directory)" })
	end
	-- <CR> in every viewer (the global <CR> is `ciw`, which raised E21 on
	-- these read-only buffers): an image link on the line shows that image,
	-- anything else follows the link under the cursor.
	vim.keymap.set("n", "<CR>", function()
		-- md_link, not a pattern: the third and last site that used
		-- "!%[[^%]]*%]%(" and so found no image on a line whose caption holds an
		-- escaped bracket. It recovered by falling through to follow_link, which
		-- is why nothing looked broken, but the fall-through is not the answer.
		-- (the image's destination is a token since M._delink; M._show_image
		-- resolves it, and fetches a remote figure once into the cache)
		local _, _, dest = md_link(vim.api.nvim_get_current_line(), 1, true)
		if dest and M._show_image(dest, dir) then
			return
		end
		if dir or is_md then
			return follow_link()
		end
	end, { buffer = buf, nowait = true, silent = true, desc = "Docs: show figure or follow link" })
	-- The jump belongs to the page it was set up for: a slow conversion
	-- (pandoc / the Sphinx converter on a loaded machine) can take longer
	-- than any timer, and another page rendered meanwhile must not take it.
	if pending_grep_jump and (not pending_grep_jump.path or not src or pending_grep_jump.path == src) then
		local j = pending_grep_jump
		pending_grep_jump = nil
		vim.schedule(function() jump_to_match(j) end)
	end
	if M._pending_anchor then
		local frag = M._pending_anchor
		M._pending_anchor = nil
		vim.schedule(function() M._goto_anchor(frag, true) end)
	end
end

-- The lines a stored markdown page shows, for a preview pane: the same
-- pipeline as opening it (M._page / open_file) up to the buffer, so preview
-- and page cannot disagree. The last few pages are kept, because moving
-- through a list of hits previews the same page again and again.
-- Every picker preview (pick_files, :DocsGrep, :DocsFile, :DocsSymbol, the web
-- indexes) goes through M._view_lines, which runs the very functions the open
-- runs (M._page_shown for a cached web page, M._conv_key / M._convert +
-- M._shown for a stored file, then M._delink), so the two cannot drift.
-- Returns (lines, ft), or nil when the file is not text (image, binary). With
-- `cb`, a conversion not cached yet runs async: the call returns (nil,
-- "pending") and cb(lines, ft) follows; without it, it converts in place.
M._pv = { order = {}, lines = {} }
M._view_lines = function(path, dir, cb)
	-- (a converted file's key names its conversion: a converter edit is a
	-- different page)
	local key = path .. "\0" .. tostring(dir) .. "\0" .. vim.fn.getftime(path)
		.. (M._conv_from(path) and ("\0" .. M._conv_key(path) .. vim.fn.getftime(M._conv_anc(path))) or "")
	local hit = M._pv.lines[key]
	if hit then
		return hit[1], hit[2]
	end
	if vim.fn.filereadable(path) ~= 1 then
		return nil
	end
	local function finish(lines, ft)
		if ft == "markdown" then
			lines = (M._delink(lines))
		end
		M._pv.lines[key] = { lines, ft }
		table.insert(M._pv.order, key)
		if #M._pv.order > 8 then
			M._pv.lines[table.remove(M._pv.order, 1)] = nil
		end
		return lines, ft
	end
	if path:find("/.webcache/", 1, true) then
		return finish(M._page_shown(path, dir))
	end
	local ext = (path:match("%.([%w]+)$") or ""):lower()
	if ({ png = 1, jpg = 1, jpeg = 1, gif = 1, svg = 1, webp = 1 })[ext] or M._is_binary(path) then
		return nil
	end
	local function from_conv(conv)
		return finish(M._shown(path, conv, conv and #conv > 0 and "markdown" or nil))
	end
	if not M._conv_from(path) then
		return from_conv(nil)
	end
	local cf = M._conv_key(path)
	if vim.fn.filereadable(cf) == 1 then
		return from_conv(vim.fn.readfile(cf))
	end
	if cb then
		-- the open uses these very lines when the conversion failed (raw file)
		M._convert(path, function(conv)
			cb(from_conv(conv))
		end)
		return nil, "pending"
	end
	return from_conv(M._convert(path))
end
M._preview_lines = function(path, dir)
	return (M._view_lines(path, dir))
end
-- A refused open (binary, image) never renders, so a pending jump is dropped
-- after a while, unless it was already replaced. Two minutes: the longest
-- conversion has to finish first.
M._expire_jump = function(j)
	vim.defer_fn(function()
		if pending_grep_jump == j then
			pending_grep_jump = nil
		end
	end, 120000)
end
-- Where opening a picker entry lands (the pending jump the open sets up), or
-- nil for "the top of the page". An entry listed by name (:DocsFile,
-- :DocsSymbol) jumps to its line only; a search hit is found by its text.
M._jump_of = function(info)
	if info.listed then
		if info.lnum and info.lnum > 1 then
			return { lnum = info.lnum, exact = true, path = info.path }
		end
		return nil
	end
	if not (info.lnum or info.text) then
		return nil
	end
	return {
		needle = info.text, lnum = info.lnum, path = info.path,
		exact = info.exact or info.webcache or (info.path and info.path:find("/site/", 1, true) ~= nil),
	}
end
-- A stored doc at `base`, with the extensions links leave out.
M._find_doc = function(base)
	for _, cand in ipairs({ base, base .. ".md", base .. ".markdown", base .. ".rst", base .. ".txt", base .. ".html", (base:gsub("%.html$", ".md")) }) do
		if vim.fn.filereadable(cand) == 1 then
			return cand
		end
	end
end
-- The web address of the page the viewer shows from `src`: a cached web
-- page's index URL, or the URL a page was rendered from (a docs.rs item).
M._page_url = function(src)
	local sha = src and src:match("/%.webcache/(%x+)%.txt$")
	if not sha then
		return nil
	end
	local meta = M._sha_meta and M._sha_meta(sha)
	if meta and meta.url then
		return meta.url
	end
	local r = M._rendered and M._rendered()[sha]
	if r and r.key:match("^https?://") then
		return (r.key:gsub("#.*$", ""))
	end
end
-- `rel` (a link written on the page at `base`) as an absolute URL.
M._join_url = function(base, rel)
	if rel:match("^%a[%w+.-]*://") then
		return rel
	end
	local root = base:match("^(%a[%w+.-]*://[^/]+)")
	if rel:sub(1, 1) == "/" then
		return root .. rel
	end
	local path = (base:sub(#root + 1):gsub("[?#].*$", ""):gsub("[^/]*$", ""))
	if path == "" then
		path = "/"
	end
	local frag = rel:match("#.*$") or ""
	local parts = {}
	for seg in (path .. rel:gsub("#.*$", "")):gmatch("[^/]+") do
		if seg == ".." then
			table.remove(parts)
		elseif seg ~= "." then
			parts[#parts + 1] = seg
		end
	end
	local out = root .. "/" .. table.concat(parts, "/")
	if rel:gsub("#.*$", ""):sub(-1) == "/" then
		out = out .. "/"
	end
	return out .. frag
end
-- The root of the git clone `dir` belongs to (the directory holding .git),
-- or nil outside one. Never above the docs roots.
M._clone_root = function(dir)
	if not dir or dir == "" then
		return nil
	end
	M._croot_memo = M._croot_memo or {}
	if M._croot_memo[dir] ~= nil then
		return M._croot_memo[dir] or nil
	end
	local d, found = dir, false
	while d and #d > #data_root and d:sub(1, #data_root + 1) == data_root .. "/" do
		if vim.uv.fs_stat(d .. "/.git") then
			found = d
			break
		end
		local up = vim.fs.dirname(d)
		if up == d then
			break
		end
		d = up
	end
	M._croot_memo[dir] = found
	return found or nil
end
-- The web view of `rel` in the clone at `root`, at the commit checked out
-- (GitHub / GitLab / Codeberg style "<repo>/blob/<commit>/<rel>"), or nil.
M._clone_web = function(root, rel)
	M._cweb_memo = M._cweb_memo or {}
	local base = M._cweb_memo[root]
	if base == nil then
		base = false
		local r = vim.system({ "git", "-C", root, "config", "--get", "remote.origin.url" }, { text = true }):wait()
		local c = vim.system({ "git", "-C", root, "rev-parse", "HEAD" }, { text = true }):wait()
		local remote, commit = vim.trim(r.stdout or ""), vim.trim(c.stdout or "")
		remote = remote:gsub("^git@([^:]+):", "https://%1/"):gsub("%.git$", ""):gsub("/$", "")
		if remote:match("^https://") and commit:match("^%x+$")
			and (remote:find("github.com", 1, true) or remote:find("gitlab", 1, true) or remote:find("codeberg.org", 1, true)) then
			base = remote .. "/blob/" .. commit .. "/"
		end
		M._cweb_memo[root] = base
	end
	return base and (base .. rel) or nil
end
-- The web site a clone's pages are published on (a spec's `site`), or nil.
M._clone_site = function(croot)
	local prov = croot and croot:sub(#data_root + 2):match("^([^/]+)")
	local cs = prov and M._clone_sites and M._clone_sites[prov]
	return cs and cs.site or nil
end
-- The stored page for a site-absolute path on `site`, in whichever downloaded
-- set publishes that part of the site ("/windows/win32/api/debugapi/nf-..."
-- from a WDK page opens the Win32 API set's own page), or nil.
M._site_local = function(site, rel)
	local want = rel:gsub("#.*$", ""):gsub("^/%a%a%-%a%a/", "/"):lower() -- drop a /en-us/ locale
	for name, cs in pairs(M._clone_sites or {}) do
		if cs.site == site then
			for prefix, sub in pairs(cs.map) do
				if want:sub(1, #prefix) == prefix:lower() then
					local root = resolve_docs(name .. "/master")
					local tail = want:sub(#prefix + 1)
					if root and tail ~= "" then
						local base = root .. "/" .. sub .. tail
						local hit = M._find_doc(base)
						if not hit then
							-- the site lowercases; the repo keeps "Dbghelp/" etc.
							local d, leaf = vim.fs.dirname(base), vim.fs.basename(base)
							pcall(function()
								for n, t in vim.fs.dir(d) do
									local l = n:lower()
									if t == "file" and (l == leaf or l == leaf .. ".md") then
										hit = d .. "/" .. n
										return
									end
								end
							end)
						end
						if hit then
							return hit
						end
					end
				end
			end
		end
	end
end
-- The preview window's title for a picker entry (fzf-lua shows entry.title
-- when set, else the file path, which for a cached web page is a sha256 file
-- name): the page's title, from the entry, its index row, its render
-- registry row, or its first heading; a stored file keeps its name.
M._preview_title = function(info)
	local t = info and info.title
	local sha = info and info.path and info.path:match("/%.webcache/[%w/]-(%x+)%.txt$")
	if (not t or t == "") and sha then
		local meta = M._sha_meta and M._sha_meta(sha)
		local r = not meta and M._rendered and M._rendered()[sha]
		t = (meta and meta.title) or (r and r.title)
		if not t or t == "" then
			local ok, first = pcall(vim.fn.readfile, info.path, "", 1)
			t = ok and first[1] and first[1]:gsub("^#+%s*", ""):gsub("`", "") or nil
		end
	end
	if (not t or t == "") and info and info.path then
		t = vim.fs.basename(info.path)
	end
	return t and t ~= "" and (" " .. t .. " ") or nil
end
-- The page directory an entry opens with (what M._page gets for a cached web
-- page: image paths are made absolute against it).
M._entry_dir = function(info)
	if info.pdir then
		return info.pdir
	end
	if info.webcache and info.provider then
		return resolve_docs(info.provider) or (frozen_root .. "/" .. info.provider)
	end
	if info.path and not info.webcache then
		return vim.fs.dirname(info.path)
	end
	return nil
end
-- Mark the landing line of a preview, and on it the text searched for (the
-- live query when the picker has one, else the hit's own words).
M._preview_hl = function(buf, lnum, needle)
	local ns = vim.api.nvim_create_namespace("jb.docs.preview")
	pcall(vim.api.nvim_buf_clear_namespace, buf, ns, 0, -1)
	local line = vim.api.nvim_buf_get_lines(buf, lnum - 1, lnum, false)[1] or ""
	pcall(vim.api.nvim_buf_set_extmark, buf, ns, lnum - 1, 0, { line_hl_group = "CursorLine", priority = 150 })
	local ok, q = pcall(function() return fzf().get_last_query() end)
	local low = line:lower()
	for _, want in ipairs({ ok and type(q) == "string" and q or "", needle or "" }) do
		want = vim.trim(want:gsub("\\(%p)", "%1")):lower()
		if #want >= 2 then
			local a, b = low:find(want, 1, true)
			if not a then
				-- the first word of it, when markup sits between the words
				local w = want:match("[%w_%.%-]+")
				if w and #w >= 3 then
					a, b = low:find(w, 1, true)
				end
			end
			if a then
				pcall(vim.api.nvim_buf_set_extmark, buf, ns, lnum - 1, a - 1, { end_col = b, hl_group = "IncSearch", priority = 160 })
				return
			end
		end
	end
end
-- The preview of a menu that does not bring its own (docs_fzf_exec asks for
-- it when `previewer` is nil): every row that opens a page previews that
-- page, as the viewer shows it, and a row that opens a submenu or runs an
-- action says what it holds or does. A picker states its rows through
-- `preview_row(row)` -> info for M._previewer_spec ({ path = ... } for a
-- page, { fly = true, lines = {...} } for a description, false for none);
-- without it, a "title<TAB>url" row previews the cached page of that URL
-- (`preview_dir`: the directory the open passes, for image paths). Nil when
-- no row of the menu has anything to show, so no empty pane opens.
M._menu_previewer = function(entries, opts)
	if type(entries) ~= "table" or #entries == 0 then
		return nil
	end
	local by_row = opts.preview_row
	if not by_row then
		local any = false
		for i = 1, math.min(#entries, 50) do
			if type(entries[i]) == "string" and entries[i]:find("\t%a[%w+.-]*://") then
				any = true
				break
			end
		end
		if not any then
			return nil
		end
	end
	local pdir = opts.preview_dir
	return M._previewer_spec(function(row)
		if type(row) ~= "string" then
			return nil
		end
		if by_row then
			local info = by_row(row)
			if info ~= nil then
				return info or { fly = true, lines = { (row:gsub("\t.*$", "")) } }
			end
		end
		local t, u = row:match("^([^\t]+)\t(%a[%w+.-]*://%S+)")
		if u then
			local cf, frag = M._web_cf(u)
			if not cf then
				return { missing = true, url = u }
			end
			return { path = cf, webcache = true, pdir = pdir, listed = true, lnum = 1, frag = frag, title = t }
		end
		return { fly = true, lines = { (row:gsub("\t.*$", "")) } }
	end)
end
-- The preview of a row that opens a submenu: its name and the rows it lists.
M._submenu_preview = function(label, rows)
	local lines = { label, "" }
	for i, r in ipairs(rows or {}) do
		if i > 400 then
			lines[#lines + 1] = "  … " .. (#rows - 400) .. " more"
			break
		end
		lines[#lines + 1] = "  " .. (tostring(r):gsub("\t.*$", ""))
	end
	return { fly = true, lines = lines }
end
-- The preview of a page listed from a provider's own index that has never
-- been rendered (a man page not opened yet, a pydoc module): no text exists,
-- so say what opening it does instead of showing nothing.
M._fly_placeholder = function(info)
	return {
		info.title or "",
		"",
		"Not rendered yet: opening it renders it (" .. (info.fly_set or "on the fly") .. ").",
		"Once opened it is cached, and :DocsGrep finds its text.",
	}
end

-- The stored page `cf` in the viewer. A page built with anchors (<file>.anc
-- beside it) is shown exactly as stored, so those line numbers stay true; an
-- older page still goes through clean_markdown.
M._page = function(cf, dir, title)
	local lines, ft = M._page_shown(cf, dir)
	if ft ~= "markdown" then
		-- a man / pydoc / texinfo page cached by render_shell: same viewer as
		-- the provider that rendered it (gd follows man references there)
		dir = nil
	end
	return render_lines(lines, ft, dir, title, cf)
end
-- The lines and filetype M._page shows for the cached page `cf`.
M._page_shown = function(cf, dir)
	local lines = vim.fn.readfile(cf)
	local meta = M._rendered and M._rendered()[cf:match("(%x+)%.txt$") or ""]
	-- A local/ page cached before the registry existed can only be a man page.
	local ft = meta and meta.ft ~= "" and meta.ft
		or ((cf:find("/.webcache/local/", 1, true) or cf:find(data_root .. "/man/", 1, true)) and "man") or "markdown"
	if ft == "markdown" and vim.fn.filereadable((cf:gsub("%.[%w]+$", ".anc"))) ~= 1 and M._clean_markdown then
		lines = M._clean_markdown(lines, dir)
	elseif ft == "markdown" and dir and M._abs_images_all then
		lines = M._abs_images_all(lines, dir) -- anchored: image paths only
	end
	return lines, ft
end

-- Move to the element `frag` names on the page in the viewer: its line comes
-- from the page's anchor file, and failing that from a heading whose text
-- slugifies to the fragment (GitHub-style anchors of the markdown repos).
-- `landing`: the page was just opened by a link to `frag` on it. Then the
-- open itself is the step back (M._page_history keeps the page and line the
-- link left), and no jumplist mark is set at the new page's line 1: <C-o>
-- walks a page's own jumplist first, so that mark made the first <C-o> after
-- a cross-page #anchor link go to the top of the new page, not back.
M._goto_anchor = function(frag, landing)
	local win = viewer_win
	if not (win and vim.api.nvim_win_is_valid(win)) then
		return false
	end
	local buf = vim.api.nvim_win_get_buf(win)
	local line = M._anchor_line(vim.b[buf].docs_src, frag, vim.api.nvim_buf_get_lines(buf, 0, -1, false))
	if not line then
		return false
	end
	-- m' first: an in-page jump is a jumplist step, so <C-o> returns to the link
	if not landing then
		vim.api.nvim_win_call(win, function() vim.cmd("normal! m'") end)
	end
	pcall(vim.api.nvim_win_set_cursor, win, { math.min(line, vim.api.nvim_buf_line_count(buf)), 0 })
	vim.api.nvim_win_call(win, function() vim.cmd("normal! zt") end)
	return true
end
-- The line of the element `frag` names on the page shown from `src` as
-- `lines`: from the page's anchor file, else a heading that slugifies to it.
-- Shared by gd (M._goto_anchor) and the picker preview of a #fragment row.
M._anchor_line = function(src, frag, lines)
	frag = frag:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)
	local line
	local anc = src and src:gsub("%.[%w]+$", ".anc")
	if anc and vim.fn.filereadable(anc) ~= 1 and M._conv_from(src) then
		anc = M._conv_anc(src) -- a converted page's anchors (rst_convert.py)
	end
	if anc and vim.fn.filereadable(anc) == 1 then
		for _, row in ipairs(vim.fn.readfile(anc)) do
			local id, n = row:match("^(.-)\t(%d+)$")
			if id == frag then
				line = tonumber(n)
				break
			end
		end
	end
	if not line then
		local want = frag:lower()
		for i, l in ipairs(lines or {}) do
			local h = l:match("^#+%s+(.*)$")
			if h then
				-- GitHub's slug: punctuation other than "_" and "-" dropped, each
				-- space (not each run) a hyphen: "Events & Arguments" ->
				-- "events--arguments", "foo_bar" stays "foo_bar".
				local slug = h:lower():gsub("[`*]", ""):gsub("[^%w%s_-]", ""):gsub("%s", "-")
				if slug == want then
					line = i
					break
				end
			end
		end
	end
	return line
end
-- The cached page for `url`, and the fragment still to find on it when the
-- page is cached under the URL without it (drgn's API chapter rows), or nil.
M._web_cf = function(url)
	if not url then
		return nil
	end
	local cf = resolve_docs(".webcache/" .. vim.fn.sha256(url) .. ".txt")
	if cf then
		return cf, nil
	end
	local u, frag = url:match("^([^#]+)#(.+)$")
	cf = u and resolve_docs(".webcache/" .. vim.fn.sha256(u) .. ".txt")
	if cf then
		return cf, frag
	end
end

-- Drop a leading YAML front-matter block (MS Learn, Jekyll, Sphinx docs),
-- which is metadata noise when reading a page.
local function strip_frontmatter(lines)
	if lines[1] == "---" then
		for i = 2, math.min(#lines, 80) do
			if lines[i] == "---" then
				return vim.list_slice(lines, i + 1)
			end
		end
	end
	return lines
end

-- Pick the requested slice of an included file: "" = whole file; "N", "N:",
-- ":M", "N:M" = 1-based inclusive line range; a name = an mdBook ANCHOR block
-- (lines between "ANCHOR: name" and "ANCHOR_END: name", markers dropped).
local function include_select(body, sel)
	-- mdBook's own rule: a marker is "ANCHOR: name" / "ANCHOR_END: name"
	-- ANYWHERE on the line (the name ends at the first non [A-Za-z0-9_-]),
	-- so it may sit inside any comment form: "// ANCHOR: use", LibAFL's
	-- "/* ANCHOR: use */", "# ANCHOR: x", "<!-- ANCHOR: x -->". A marker line
	-- is never shown, whatever part of the file is included.
	local function marker(l)
		return (l:find("ANCHOR:%s*[%w_-]") or l:find("ANCHOR_END:%s*[%w_-]")) ~= nil
	end
	local function unmarked(lines)
		return vim.tbl_filter(function(l) return not marker(l) end, lines)
	end
	if not sel or sel == "" then
		return unmarked(body)
	end
	local a, colon, b = sel:match("^(%d*)(:?)(%d*)$")
	if a and (a ~= "" or colon == ":") then
		local s = tonumber(a) or 1
		local e = (b ~= "" and tonumber(b)) or (colon == ":" and #body) or s
		local sub = {}
		for i = s, math.min(e, #body) do
			sub[#sub + 1] = body[i]
		end
		return unmarked(sub)
	end
	local name = vim.pesc(sel) .. "%f[^%w_%-]"
	local keep, inside, found = {}, false, false
	for _, l in ipairs(body) do
		if l:match("ANCHOR:%s*" .. name) then
			inside, found = true, true
		elseif l:match("ANCHOR_END:%s*" .. name) then
			inside = false
		elseif inside and not marker(l) then
			keep[#keep + 1] = l
		end
	end
	-- An unknown anchor: the whole file (still without its marker lines).
	return found and keep or unmarked(body)
end
M._include_select = include_select

-- Single-pass markdown cleanup (was four separate passes; the extra passes cost
-- ~40ms on the largest chapters). Per line it: expands mdBook {{#include}} /
-- {{#rustdoc_include}} / {{#playground}} (the Aya tutorials keep code under the
-- repo's examples/, resolved relative to the page) and drops {{#title}}; turns
-- Jekyll/Liquid tags into Markdown; normalizes ```lang,attr fences and GitHub
-- ">[!NOTE]" callouts; strips trailing {#anchor}/{:attrs} noise; absolutizes
-- True when `path` resolves inside one of the doc trees. Both gd and the
-- mdBook {{#include}} expansion use it, so a crafted ../-laden target cannot
-- pull an arbitrary file into the viewer. Defined here, above its first use
-- in clean_markdown, so the closure captures it as an upvalue.
-- Binary formats whose first bytes identify them. A NUL scan alone is not
-- enough: a PDF's header is ASCII and two of the cached specs carry no NUL in
-- their first 200 KB, so they were read into the viewer as "text" and threw
-- on the embedded newlines, wiping the doc that was on screen.
local BINARY_MAGIC = {
	"%PDF", -- pdf
	"PK\3\4", -- zip, epub, docx
	"PK\5\6",
	"\31\139", -- gzip
	"BZh", -- bzip2
	"\253\55zXZ", -- xz
	"\127ELF", -- elf
	"\137PNG",
	"\255\216\255", -- jpeg
	"GIF8",
	"OggS",
	"Rar!",
	"\0asm", -- wasm
	"!<arch>", -- ar / deb
}

local function is_binary(path)
	local fh = io.open(path, "rb")
	if not fh then
		return false
	end
	-- 200 KB, not 64 KB: some cached PDF specs carry no NUL in their first
	-- ~150 KB, and the generic NUL scan below is the only guard for a binary
	-- whose header is not in BINARY_MAGIC. A short window would pass such a file
	-- to the reader as text (the wedged-buffer case render_lines now also guards).
	local head = fh:read(204800) or ""
	fh:close()
	for _, magic in ipairs(BINARY_MAGIC) do
		if head:sub(1, #magic) == magic then
			return true
		end
	end
	return head:find("\0", 1, true) ~= nil
end

local function within_docs(path)
	local real = vim.uv.fs_realpath(path) or path
	for _, r in ipairs({ data_root, frozen_root }) do
		local root = vim.uv.fs_realpath(r) or r
		if real:sub(1, #root + 1) == root .. "/" then
			return true
		end
	end
	return false
end

-- A figure is one block: an image alone on its line followed (after at most
-- one blank line) by its caption, `*Figure 8.1*` or "Figure 20.1: Page 41",
-- showed the alt text, an empty line and then the same words again (the PDF
-- books). The caption becomes the image's text and the blank and caption
-- lines go. Only where the caption repeats or extends the alt text, so a
-- paragraph that merely follows an image is left alone.
M._figures = function(lines)
	local out, i = {}, 1
	local function plain(t)
		return vim.trim((t:gsub("[*_]", ""):gsub("%s+", " ")))
	end
	while i <= #lines do
		local l = lines[i]
		local pre, alt, rest = l:match("^(%s*!%[)(.-)(%]%([^)]*%)%s*)$")
		if pre then
			local j = i + 1
			if lines[j] and lines[j]:match("^%s*$") then
				j = j + 1
			end
			local cap = lines[j] and plain(lines[j]) or ""
			local a = plain(alt)
			if cap ~= "" and a ~= "" and cap:sub(1, #a) == a and #cap < 300 and not lines[j]:match("^%s*[#>|`!-]") then
				out[#out + 1] = pre .. cap:gsub("%]", "\\]") .. rest
				i = j + 1
				goto continue
			end
		end
		out[#out + 1] = l
		i = i + 1
		::continue::
	end
	return out
end
-- relative image links (so snacks.image finds them); and drops Sphinx ".. only::"
-- residue (Cilium's "not (...)" line + unreleased banner). Then trims leading
-- blanks. Runs after strip_frontmatter.
-- Make a line's relative image paths absolute against `dir` (snacks.image and
-- <CR> read them from the line). Rebuilt through md_link rather than one gsub.
-- "[^%]]*" for the alt text could not cross an escaped bracket, so an image
-- captioned "The (Modern) Boot Process \[0x01\]" was left relative and never
-- resolved (10 references across the markdown books); "%.-" crosses it but
-- lets a non-link "![phrase]" earlier on the line swallow a later real link.
-- `post` keeps an optional pandoc link title (`media/x.png "caption"`).
-- Guarded on "![" so the ~99% of lines with no image pay one plain-text find
-- and nothing else. Same line, so it never shifts an anchor.
M._abs_images = function(l, dir)
	if not (dir and l:find("![", 1, true)) then
		return l
	end
	local pieces, keep, from = {}, 1, 1
	while true do
		local _, stop, dest, dstart = md_link(l, from, true)
		if not stop then
			break
		end
		local url, post = dest:match("^(%S*)(.*)$")
		if url ~= "" and not url:match("^%a[%w+.-]*://") and not url:match("^data:") and url:sub(1, 1) ~= "/" then
			url = vim.fs.normalize(dir .. "/" .. (url:gsub("^%./", "")))
		end
		pieces[#pieces + 1] = l:sub(keep, dstart - 1) -- through the "("
		pieces[#pieces + 1] = url .. post
		keep, from = stop, stop + 1 -- next chunk resumes at the ")"
	end
	if #pieces > 0 then
		pieces[#pieces + 1] = l:sub(keep)
		l = table.concat(pieces)
	end
	return l
end
-- A page shown as stored (it has anchors): only its image paths change,
-- line for line, which clean_markdown (skipped there) used to do for it.
M._abs_images_all = function(lines, dir)
	local out = {}
	for i, l in ipairs(lines) do
		out[i] = M._abs_images(l, dir)
	end
	return out
end
local function clean_markdown(lines, dir)
	-- Rewrite one line; returns the transformed line, or nil to drop it.
	local function xform(l)
		-- Fast path: most lines are plain prose with none of the trigger
		-- characters, so skip the dozen regex tries below (this, not the pass
		-- count, is what the postprocess spends its time on).
		if not l:find("[{`!>]") and not l:find("^%s*not %(") and not l:find("unreleased") then
			return l
		end
		local lang = l:match("^%s*{%%%s*highlight%s+(%S+)%s*%%}%s*$")
		if lang then
			l = "```" .. lang
		elseif l:match("^%s*{%%%s*endhighlight%s*%%}%s*$") then
			l = "```"
		elseif l:match("^%s*{%%.-%%}%s*$") then
			l = ""
		elseif l:match("^%s*```[%w_+-]+,") then
			l = l:gsub("^(%s*```[%w_+-]+),.*$", "%1") -- ```rust,ignore -> ```rust
		elseif l:match("^%s*>%s*%[!%u+%]%s*$") then
			l = l:gsub("^(%s*>%s*)%[!(%u)(%u*)%]%s*$", function(pre, h, t)
				return pre .. "**" .. h .. t:lower() .. "**"
			end)
		else
			l = l:gsub("%s*{[#:][^}]*}%s*$", "") -- trailing {#anchor}/{:attrs}
		end
		if dir then
			l = M._abs_images(l, dir)
		end
		if l:match("^%s*not %(.-or.-%)%s*$") or l:match("You are looking at unreleased.-documentation") then
			return nil -- Sphinx only:: residue / unreleased banner
		end
		return l
	end
	local out = {}
	local function push(l)
		local x = xform(l)
		if x ~= nil then
			out[#out + 1] = x
		end
	end
	for _, l in ipairs(lines) do
		local spec = dir
			and (l:match("^%s*{{#include%s+(.-)%s*}}%s*$")
				or l:match("^%s*{{#rustdoc_include%s+(.-)%s*}}%s*$")
				or l:match("^%s*{{#playground%s+(.-)%s*}}%s*$"))
		if spec then
			local rel, sel = spec:match("^([^:]+):?(.*)$")
			local full = vim.fs.normalize(dir .. "/" .. rel)
			-- Same containment as gd: an include must not reach outside the
			-- doc trees (a ../-laden target otherwise read any file), and must
			-- not pull in a binary (which throws on its embedded newlines).
			if vim.fn.filereadable(full) == 1 and within_docs(full) and not is_binary(full) then
				for _, cl in ipairs(include_select(vim.fn.readfile(full), sel)) do
					push(cl)
				end
			else
				push(l) -- target missing: keep the marker, not a silent gap
			end
		elseif not (dir and l:match("^%s*{{#title%s+.-}}%s*$")) then
			push(l)
		end
	end
	while out[1] and out[1]:match("^%s*$") do
		table.remove(out, 1)
	end
	return M._figures(out)
end
M._clean_markdown = clean_markdown
M._strip_frontmatter = strip_frontmatter
M._is_binary = is_binary

-- ── render a doc or source file, by extension ────────────────────────────
--   .rst -> pandoc to Markdown (raw rst as `rst` if pandoc is missing);
--   .md -> as-is; anything else (code examples) -> raw with detected filetype.
-- Converted-markdown cache: pandoc (rst/xml/html -> gfm) dominates a doc open
-- (95%+ of a big .rst) and was run synchronously, freezing the UI for up to a
-- second on large kernel/python pages. Cache the conversion keyed by path+mtime
-- (a re-clone or new version reconverts) and run it async on a cache miss.
local convcache_dir = data_root .. "/.convcache"

-- One conversion, three callers: open_file, the picker previews and the
-- background prewarm (PREWARM_SH) must produce the same markdown under the same
-- cache key, or a preview shows text the page does not, and a prewarmed file is
-- never found again. Sphinx RST from a git clone without a built site goes
-- through the Sphinx fallback converter when it is there:
--   Resources/tools/rst_convert.py FILE ANC_OUT  (rst_prepass.py, pandoc with
--   --lua-filter rst_sphinx_filter.lua, webextract's clean pass, mdnorm);
--   markdown on stdout, the page's ids ("id<TAB>line") in ANC_OUT, exit 1
--   with nothing on stdout when it failed;
-- failing that, the two pieces alone (`rst_prepass.py FILE < FILE | pandoc
-- --lua-filter rst_sphinx_filter.lua`). Every tool file the output depends on
-- is hashed into the cache key, so editing any of them reconverts every RST
-- page on its next open (and the prewarm redoes the set).
M._rst_tools = function()
	local function f(n)
		local p = tools_src .. "/" .. n
		return vim.fn.filereadable(p) == 1 and p or nil
	end
	local conv, pre, flt = f("rst_convert.py"), f("rst_prepass.py"), f("rst_sphinx_filter.lua")
	local deps = {}
	if conv then
		deps = { conv, pre or "", flt or "", f("webextract.py") or "", f("mdnorm.py") or "" }
	elseif pre or flt then
		deps = { pre or "", flt or "" }
	end
	-- Hashing them on every open is cheap but pointless; key the memo on
	-- their mtimes so an edit is still seen without restarting Neovim.
	local stamp = {}
	for i, d in ipairs(deps) do
		stamp[i] = d ~= "" and (d .. "@" .. vim.fn.getftime(d)) or "-"
	end
	stamp = table.concat(stamp, ";")
	local memo = M._rst_tools_memo
	if not (memo and memo.stamp == stamp) then
		local h = ""
		if #deps > 0 then
			local parts = {}
			for _, d in ipairs(deps) do
				parts[#parts + 1] = d ~= "" and table.concat(vim.fn.readfile(d, "b"), "\n") or ""
			end
			h = vim.fn.sha256(table.concat(parts, "\0")):sub(1, 16)
		end
		memo = { stamp = stamp, conv = conv, pre = not conv and pre or nil, flt = not conv and flt or nil, hash = h }
		M._rst_tools_memo = memo
	end
	return memo.pre, memo.flt, memo.hash, memo.conv
end
-- pandoc's input format for a file the viewer converts, or nil (shown raw):
-- .rst via pandoc rst, .xml via DocBook (OpenGL refpages), .html via HTML
-- (Ghidra CheatSheet, doxygen pages).
-- MkDocs source trees: a provider spec with `mkdocs = true` registers its
-- clone here (ebpf-docs: the sparse clone has no mkdocs.yml); any other tree
-- counts when an mkdocs.yml sits above the file. Memoised per directory.
M._mkdocs_roots = M._mkdocs_roots or {}
M._mkdocs_dirs = {}
M._is_mkdocs = function(path)
	local dir = vim.fs.dirname(path)
	local hit = M._mkdocs_dirs[dir]
	if hit == nil then
		hit = false
		for root in pairs(M._mkdocs_roots) do
			if dir == root or dir:sub(1, #root + 1) == root .. "/" then
				hit = true
				break
			end
		end
		if not hit and (dir:sub(1, #data_root + 1) == data_root .. "/") then
			hit = #vim.fs.find({ "mkdocs.yml", "mkdocs.yaml" }, { upward = true, path = dir, stop = data_root, limit = 1 }) > 0
		end
		M._mkdocs_dirs[dir] = hit
	end
	return hit
end
M._conv_from = function(path)
	-- A Ghidra release's GhidraDocs page (.html/.htm/.md): ghidra_docs_convert.py
	-- (docsbuild's pipeline: real tables, fenced code, entities decoded).
	if path:find("/ghidra/Ghidra_[^/]+/GhidraDocs/") and have("python3") and have("pandoc") then
		local e = (path:match("%.([%w]+)$") or ""):lower()
		if e == "html" or e == "htm" or e == "md" then
			return "ghidra"
		end
	end
	-- markdown written for MkDocs: mkdocs_md.py's pre-pass (md_convert.py)
	if path:sub(-3):lower() == ".md" then
		return M._is_mkdocs(path) and have("python3") and "mkdocs" or nil
	end
	if not have("pandoc") then
		return nil
	end
	local ext = (path:match("%.([%w]+)$") or ""):lower()
	-- .pod / .pod.in (Xen's man pages): perl's core Pod::Simple::XHTML, then
	-- pandoc from HTML (M._conv_argv); .mediawiki (GitHub wikis): pandoc's own
	-- MediaWiki reader. Both then take the normal markdown clean path.
	if ext == "pod" or path:lower():match("%.pod%.in$") then
		return have("perl") and "pod" or nil
	end
	return ext == "rst" and "rst" or ext == "xml" and "docbook" or (ext == "html" or ext == "htm") and "html"
		or ext == "mediawiki" and "mediawiki" or nil
end
-- The convcache file for `path`: sha256(path:mtime), plus ":<tools hash>" for
-- RST when the Sphinx tools exist (without them the key is the old one, so an
-- existing cache stays valid). PREWARM_SH computes the very same string. The
-- page's anchors, when the converter wrote them, sit beside it as <key>.anc.
M._conv_key = function(path)
	local k = path .. ":" .. vim.fn.getftime(path)
	local from = M._conv_from(path)
	if from == "pod" or from == "mediawiki" or from == "mkdocs" then
		k = k .. ":mdc" .. vim.fn.getftime(tools_src .. "/md_convert.py")
		if from == "mkdocs" then
			k = k .. ":" .. vim.fn.getftime(tools_src .. "/mkdocs_md.py")
		end
	end
	if from == "rst" then
		local _, _, h = M._rst_tools()
		if h ~= "" then
			k = k .. ":" .. h
		end
	end
	if from == "ghidra" then
		k = k .. ":ghidra" .. vim.fn.getftime(tools_src .. "/ghidra_docs_convert.py")
			.. ":" .. vim.fn.getftime(tools_src .. "/webextract.py") .. ":" .. vim.fn.getftime(tools_src .. "/mdnorm.py")
	end
	return convcache_dir .. "/" .. vim.fn.sha256(k) .. ".md"
end
M._conv_anc = function(path)
	return (M._conv_key(path):gsub("%.md$", ".anc"))
end
-- argv converting `path` to markdown on stdout (and, for RST through
-- rst_convert.py, its anchors into `anc`); run it with cwd = the file's
-- directory (Sphinx trees resolve `.. include:: replace.txt` relative to the
-- document, and pandoc resolves it relative to its cwd).
M._conv_argv = function(path, anc)
	local from = M._conv_from(path)
	local base = vim.fs.basename(path)
	local pre, flt, conv
	if from == "rst" then
		local _h
		pre, flt, _h, conv = M._rst_tools()
	end
	if conv then
		return { "python3", conv, base, anc }
	end
	if from == "ghidra" then
		return { "python3", tools_src .. "/ghidra_docs_convert.py", base, anc }
	end
	if from == "pod" or from == "mediawiki" or from == "mkdocs" then
		-- md_convert.py: perl's Pod::Simple::XHTML or pandoc's MediaWiki
		-- reader, then webextract's clean pass and mdnorm like any web page.
		return { "python3", tools_src .. "/md_convert.py", from, base }
	end
	local pandoc = { "pandoc", "-f", from, "-t", "gfm-raw_html", "--wrap=none" }
	if flt then
		vim.list_extend(pandoc, { "--lua-filter", flt })
	end
	if not pre then
		pandoc[#pandoc + 1] = base
		return pandoc
	end
	-- prepass FILE < FILE > rst on stdout, piped into pandoc (same cwd).
	return { "sh", "-c", "python3 \"$1\" \"$2\" < \"$2\" | " .. table.concat(vim.tbl_map(shq, pandoc), " "), "conv", pre, base }
end
-- Convert `path` (sync when `cb` is nil, else async and cb(lines) later),
-- caching a clean exit in the convcache. Returns the lines when sync.
M._convert = function(path, cb)
	local cf = M._conv_key(path)
	local anc = (cf:gsub("%.md$", ".anc"))
	local tmp_anc = anc .. ".tmp" .. vim.uv.os_getpid()
	pcall(mkdir, convcache_dir, true)
	local function done(res)
		local lines = vim.split(res.stdout or "", "\n")
		while #lines > 0 and lines[#lines] == "" do
			lines[#lines] = nil
		end
		-- Only cache a clean exit: pandoc can print half a document and
		-- then fail, and that truncation would be served forever.
		if res.code == 0 and #lines > 0 then
			pcall(function()
				vim.fn.writefile(lines, cf)
				if vim.fn.filereadable(tmp_anc) == 1 then
					vim.uv.fs_rename(tmp_anc, anc)
				end
			end)
		end
		pcall(vim.fn.delete, tmp_anc)
		return lines
	end
	local argv = M._conv_argv(path, tmp_anc)
	local opts = { text = true, timeout = 120000, cwd = vim.fs.dirname(path) }
	if not cb then
		local ok, job = pcall(vim.system, argv, opts)
		return ok and done(job:wait()) or {}
	end
	local ok = pcall(vim.system, argv, opts, function(res)
		vim.schedule(function() cb(done(res)) end)
	end)
	if not ok then
		cb({})
	end
end
-- The lines and filetype open_file shows for the stored file `path`, given
-- its converted markdown (`lines`, nil or empty = show the raw file).
M._shown = function(path, lines, ft)
	local ext = (path:match("%.([%w]+)$") or ""):lower()
	local converted = lines and #lines > 0
	if not lines or #lines == 0 then
		lines = vim.fn.filereadable(path) == 1 and vim.fn.readfile(path) or {}
		if ext == "md" or ext == "markdown" or ext == "pandoc" then
			ft = "markdown"
		elseif ext == "rst" then
			ft = "rst"
		else
			ft = vim.filetype.match({ filename = path, contents = lines }) or ""
		end
	end
	-- A page of a built site (it has an anchor file beside it), or one the
	-- Sphinx converter made with its anchors, is already final; changing its
	-- lines here would shift every anchor.
	-- (Decided by which converter made the lines, not by whether its anchor
	-- file is there yet, so the page and its preview always agree.)
	if ft == "markdown" then
		-- (the Rust Reference's pages its mdBook preprocessor generates)
		lines = require("config.docs.rustref").expand(path, lines)
	end
	if ft == "markdown" and vim.fn.filereadable((path:gsub("%.[%w]+$", ".anc"))) ~= 1
		and not (converted and M._conv_from(path) == "rst" and select(4, M._rst_tools())) then
		lines = clean_markdown(strip_frontmatter(lines), vim.fs.dirname(path))
	elseif ft == "markdown" then
		lines = M._abs_images_all(lines, vim.fs.dirname(path))
	end
	return lines, ft
end

local function open_file(path)
	render_seq = render_seq + 1
	local myseq = render_seq -- a later open supersedes this one's async render
	local ext = (path:match("%.([%w]+)$") or ""):lower()
	local dir = vim.fs.dirname(path)
	local base = vim.fs.basename(path)
	local from = M._conv_from(path)

	-- Render `lines`/`ft`; nil lines means "fall back to the raw file".
	local function finish(lines, ft)
		lines, ft = M._shown(path, lines, ft)
		render_lines(lines, ft, dir, base, path)
	end

	-- An image is shown as a figure, never read into the text viewer (a PNG
	-- as "text" threw on newlines in the replacement and left an empty,
	-- modifiable buffer).
	if ({ png = 1, jpg = 1, jpeg = 1, gif = 1, svg = 1, webp = 1 })[ext] then
		return show_figure(path)
	end
	-- Any other binary (a tarball or PDF reached through a link) would throw
	-- the same way, so refuse it rather than wiping the current doc for it.
	if is_binary(path) then
		return M.notify("Not a text document: " .. vim.fs.basename(path), vim.log.levels.WARN)
	end
	if not from then
		return finish(nil, nil) -- markdown / code: raw read is already instant
	end

	local cf = M._conv_key(path)
	if vim.fn.filereadable(cf) == 1 then
		return finish(vim.fn.readfile(cf), "markdown")
	end
	-- cwd = the file's directory (M._convert): from Neovim's cwd every Sphinx
	-- include silently failed and the substitutions came out as literal "|ns3|".
	-- The result is cached even if a newer open won the race.
	M._convert(path, function(lines)
		if myseq ~= render_seq then
			return -- superseded by a later open; do not clobber the viewer
		end
		if #lines == 0 then
			return finish(nil, nil) -- conversion empty: show raw source
		end
		finish(lines, "markdown")
	end)
end

-- Footnotes, both ways: gd on a reference goes to its definition, gd on a
-- definition's marker to the first reference. GFM writes `[^id]` / `[^id]:`
-- (no link at all, so gd did nothing); ruling 1's site-labelled citations
-- show as `[N]` (reference) and a line starting `[N]` (definition), whose
-- #targets the page may not record. Returns the line to go to, or nil.
M._footnote_target = function(lines, lnum, col)
	-- markers are shown escaped (`\[1\]`, M._escape_shortcuts): match them
	-- without the escapes, the cursor column moved to match
	local raw = lines[lnum] or ""
	local before = 0
	for p in raw:gmatch("()\\[%[%]]") do
		if p <= col then
			before = before + 1
		end
	end
	col = col - before
	lines = vim.tbl_map(function(l) return (l:gsub("\\([%[%]])", "%1")) end, lines)
	local line = lines[lnum] or ""
	local marker
	for _, pat in ipairs({ "()(%[%^[^%]]+%])()", "()(%[%d+%])()", "()(%[[%a][%w_%-]*%])()" }) do
		for a, m, b in line:gmatch(pat) do
			if col + 1 >= a and col + 1 < b then
				marker = m
				break
			end
		end
		if marker then
			break
		end
	end
	if not marker then
		return nil
	end
	local esc = vim.pesc(marker)
	local function is_def(l)
		return l:match("^[%s>]*" .. esc .. ":") or (not marker:find("^%[%^") and l:match("^[%s>]*" .. esc .. "%s"))
	end
	if is_def(line) and line:find(esc) == (line:find("[^%s>]") or 1) and col + 1 <= (line:find(esc) + #marker) then
		-- on a definition's own marker: the first reference
		for i, l in ipairs(lines) do
			if i ~= lnum and l:find(esc) and not is_def(l) then
				return i
			end
		end
		return nil
	end
	for i, l in ipairs(lines) do
		if i ~= lnum and is_def(l) then
			return i
		end
	end
end

-- gd: follow the Markdown/rst link under the cursor to another doc in this set.
follow_link = function()
	-- a page this opens is a step <C-o> walks back over (M._page_history)
	M._link_nav = true
	vim.defer_fn(function() M._link_nav = false end, 120000)
	local dir = vim.b.docs_dir -- nil on a page rendered without a directory
	local line = vim.api.nvim_get_current_line()
	local cur = vim.api.nvim_win_get_cursor(0)
	local col = cur[2]
	local function footnote()
		local lines = vim.api.nvim_buf_get_lines(0, 0, -1, false)
		local t = M._footnote_target(lines, cur[1], col)
		if not t then
			-- A DocBook footnote: the reference is a link whose text is just
			-- its number ("platforms1", #FTN.AEN32) and the definition a line
			-- that starts with a link of that same number. When the page's
			-- anchors lack the id, the numbers still pair them.
			local spans = (M._links[vim.api.nvim_get_current_buf()] or {})
			local here
			for _, sp in ipairs(spans[cur[1]] or {}) do
				if col + 1 >= sp[1] and col + 1 <= sp[2] then
					here = line:sub(sp[1], sp[2])
				end
			end
			if here and here:match("^%d+$") then
				for i, l in ipairs(lines) do
					local first = (spans[i] or {})[1]
					local lead = #(l:match("^[%s>]*") or "")
					if i ~= cur[1] and first and first[1] == lead + 1 and l:sub(first[1], first[2]) == here then
						t = i
						break
					end
				end
			end
		end
		if t then
			vim.cmd("normal! m'")
			vim.api.nvim_win_set_cursor(0, { t, 0 })
			return true
		end
	end
	local pick, first
	-- Links whose destination was lifted out of the text (M._delink).
	local spans = (M._links[vim.api.nvim_get_current_buf()] or {})[cur[1]]
	if spans then
		first = spans[1][3]
		for _, sp in ipairs(spans) do
			if col + 1 >= sp[1] and col + 1 <= sp[2] then
				pick = sp[3]
				break
			end
		end
	end
	local s = 1
	while not pick do
		-- md_link, not a pattern: a link or image whose text holds an escaped
		-- bracket ("![... \[0x01\]](media/x.gif)") looked like no link at all
		-- under "[^%]]*" and gd answered "No link on this line", while "%.-"
		-- would let an earlier non-link "[phrase]" swallow this one's label.
		local a, b, url = md_link(line, s)
		if not a then
			break
		end
		first = first or url
		if col >= a - 1 and col <= b then
			pick = url
			break
		end
		s = b + 1
	end
	-- an image (its destination lifted out by M._delink) is shown, not followed
	if pick or first then
		for _, sp in ipairs(spans or {}) do
			if sp.img and sp[3] == (pick or first) and M._show_image(sp[3], dir) then
				return
			end
		end
		local real = M._img_real(pick or first)
		if real and M._show_image(real, dir) then
			return
		end
	end
	local url = pick or first
	if not url then
		-- Reference-style link ([text][id], resolved by a "[id]: target" line
		-- elsewhere in the page), which the Rust mdBooks use heavily. The id
		-- under the cursor wins; otherwise the first on the line.
		local ids, under = {}, nil
		for a, id, b in line:gmatch("()%]%[([^%]]+)%]()") do
			ids[#ids + 1] = id
			if col >= a - 1 and col < b then
				under = id
			end
		end
		if under then
			table.insert(ids, 1, under)
		end
		for _, id in ipairs(ids) do
			local pat = "^%s*%[" .. id:gsub("%p", "%%%0") .. "%]:%s*(%S+)"
			for _, L in ipairs(vim.api.nvim_buf_get_lines(0, 0, -1, false)) do
				local t = L:match(pat)
				if t then
					url = t
					break
				end
			end
			if url then
				break
			end
		end
	end
	if not url then
		-- Autolinks (<https://...>) and bare URLs are external, not "not found";
		-- prefer the one under the cursor, else the first on the line.
		local firsturl
		for a, u, b in line:gmatch("()(%a[%w+.-]*://[^%s<>\"')%]]+)()") do
			firsturl = firsturl or u
			if col >= a - 1 and col < b then
				url = u
				break
			end
		end
		url = url or firsturl
	end
	if not url or (not pick and line:find("[^", 1, true)) then
		-- a GFM footnote marker is not a link: the cursor on one jumps
		if footnote() then
			return
		end
	end
	if not url then
		return M.notify("No link on this line", vim.log.levels.INFO)
	end
	-- CommonMark destination forms: <path with spaces>, an optional quoted
	-- title after whitespace, a #fragment, and %XX escapes (decoded last, so
	-- %23 survives as a literal # in a file name).
	-- Normalise BEFORE deciding external vs local. Testing the raw destination
	-- first mis-reported two perfectly good external links as "Link target not
	-- found", because neither starts with a scheme until it is trimmed: the
	-- angle-bracket autolink `<https://…>` and a destination written with a
	-- leading space. Both are faithful to their source, so the bug was purely
	-- this ordering.
	url = url:gsub("^%s+", ""):gsub("%s+$", "")
	url = url:match("^<(.-)>%s*$") or url
	url = url:gsub("^%s+", ""):gsub("%s+$", "")
	url = url:gsub("%s+[\"'(][^\"')]*[\"')]%s*$", "") -- trailing link title
	-- If we froze the page this URL points at (any web book: rustdoc, the
	-- Sphinx/doxygen sites, ...), open the cached copy so frozen docs
	-- cross-navigate offline instead of dead-ending at "External link".
	-- Cache key is sha256 of the URL without its #fragment.
	local function external(target)
		-- a pydoc page's link to another module: rendered on demand
		if target:match("^pydoc://") and M._pydoc_link and M._pydoc_link(target) then
			return
		end
		local u = target:gsub("#.*$", "")
		-- a site's pages are cached under the URL the index gave, which may
		-- differ from the link by a trailing slash or ".html"
		-- (first a page rendered on the fly through the recipe converter,
		-- cached under its URL plus M._web_rev)
		-- (and the other format of the same page: the source of a blog links
		-- `tcg_p1.md#...` where the site publishes tcg_p1.html)
		for _, cand in ipairs({ u .. M._web_rev, u, u .. "/", (u:gsub("/$", "")), u .. ".html", (u:gsub("%.html$", "")),
			(u:gsub("%.md$", ".html")), (u:gsub("%.html$", ".md")) }) do
			local cf = resolve_docs(".webcache/" .. vim.fn.sha256(cand) .. ".txt")
			if cf then
				local lines = vim.fn.readfile(cf, "", 1)
				local title = (lines[1] or ""):gsub("^#+%s*", ""):gsub("`", "")
				if title == "" then
					title = vim.fs.basename((u:gsub("/$", "")))
				end
				M._pending_anchor = target:match("#(.+)$")
				return M._page(cf, dir, title)
			end
		end
		return M.notify("External link: " .. target, vim.log.levels.INFO)
	end
	if url:match("^//[%w-]+%.[%w.-]+/") then
		url = "https:" .. url -- protocol-relative
	end
	if url:match("^%a[%w+.-]*://") or url:match("^mailto:") then
		return external(url)
	end
	-- Where this page lives: its web address (a cached web page, or a page
	-- rendered from a URL) and, for a page of a git clone, the clone's root.
	local src = vim.b.docs_src
	local page_url = M._page_url(src)
	local croot = M._clone_root(dir or (src and vim.fs.dirname(src)))
	local site = page_url and page_url:match("^(%a[%w+.-]*://[^/]+)") or M._clone_site(croot)
	-- A site-absolute link ("/docs/syzbot.md", "/windows/desktop/api/...",
	-- "/AUTOMATIC_BOOT_ASSESSMENT") is relative to the site's root, not the
	-- filesystem's: a clone's own file when it has one, else the page's site.
	if url:sub(1, 1) == "/" and vim.fn.filereadable((url:gsub("#.*$", ""))) ~= 1 then
		local rel = url:gsub("#.*$", "")
		local hit = croot and M._find_doc(croot .. rel)
		local mapped = not hit and site and M._site_local(site, rel)
		if hit then
			url = croot .. url
		elseif mapped then
			if not within_docs(mapped) then
				return M.notify("Link escapes the docs tree: " .. url, vim.log.levels.WARN)
			end
			M._pending_anchor = url:match("#(.+)$")
			return open_file(mapped)
		elseif site then
			return external(site .. url)
		elseif croot and M._clone_web(croot, rel:sub(2)) then
			return external(M._clone_web(croot, rel:sub(2)) .. (url:match("#.*$") or ""))
		end
	end
	-- A link into this page, or into another page at a given place.
	local frag = url:match("#(.+)$")
	if url:sub(1, 1) == "#" then
		if not (frag and M._goto_anchor(frag)) and not footnote() then
			M.notify("No such place on this page: #" .. (frag or ""), vim.log.levels.INFO)
		end
		return
	end
	if not dir then
		if page_url then
			return external(M._join_url(page_url, url))
		end
		return M.notify("Relative link with no local copy: " .. url, vim.log.levels.INFO)
	end
	local raw_url = url
	M._pending_anchor = frag
	url = url:gsub("#.*$", ""):gsub("%s+$", "")
	url = url:gsub("%%(%x%x)", function(h)
		return string.char(tonumber(h, 16))
	end)
	if url == "" then
		-- "[Cilium Slack]()": the converter kept the text of a link whose
		-- target it could not resolve; say so rather than doing nothing
		return M.notify("This link has no target (empty in the page's source)", vim.log.levels.INFO)
	end
	-- clean_markdown already absolutized image links; don't re-join those to dir.
	local base = url:sub(1, 1) == "/" and url or vim.fs.normalize(dir .. "/" .. url:gsub("^%./", ""))
	-- Wiki links often omit the extension ([SDL_Event](SDL_Event) -> SDL_Event.md);
	-- mdBook cross-links point at the rendered .html of a source .md.
	local path
	for _, cand in ipairs({ base, base .. ".md", base .. ".markdown", base .. ".rst", base .. ".txt", base .. ".html", (base:gsub("%.html$", ".md")) }) do
		if vim.fn.filereadable(cand) == 1 then
			path = cand
			break
		end
	end
	if not path then
		-- case-insensitive fallback within the target's directory
		local d, want = vim.fs.dirname(base), vim.fs.basename(base):lower()
		pcall(function()
			for name, t in vim.fs.dir(d) do
				if t == "file" and (name:lower() == want or name:gsub("%.[%w]+$", ""):lower() == want) then
					path = d .. "/" .. name
					return
				end
			end
		end)
	end
	if path then
		-- Containment: a crafted ../-laden link must not escape the docs trees
		-- and open an arbitrary file. Resolve symlinks/.. and require the target
		-- stay under the volatile cache (data_root) or the committed frozen
		-- library (frozen_root); cross-section links within either are fine.
		if not within_docs(path) then
			return M.notify("Link escapes the docs tree: " .. url, vim.log.levels.WARN)
		end
		open_file(path)
	elseif page_url then
		-- not stored locally: the page's own site has it (cached, or external)
		return external(M._join_url(page_url, raw_url))
	elseif croot and base:sub(1, #croot + 1) == croot .. "/" and M._clone_web(croot, base:sub(#croot + 2)) then
		-- a file the sparse clone did not check out (libbpf's SYNC.md, a
		-- README's LICENSE): it is in the repository, at this very commit
		return external(M._clone_web(croot, base:sub(#croot + 2)) .. (frag and ("#" .. frag) or ""))
	else
		M.notify("Link target not found: " .. url, vim.log.levels.WARN)
	end
end

-- ── extract one kernel-doc symbol and render it (async) ──────────────────
local function open_api(dir, name, file)
	render_seq = render_seq + 1
	local myseq = render_seq -- a later open supersedes this (up to 15 s) render
	-- kernel-doc is perl on older trees and Python (needing the kdoc package on
	-- PYTHONPATH) on recent ones; pick the interpreter by shebang so both work.
	local cmd = string.format(
		"cd %s && KD=scripts/kernel-doc && "
			.. "if head -1 \"$KD\" 2>/dev/null | grep -qi perl; then perl \"$KD\" -rst -function %s %s 2>/dev/null; "
			.. "else PYTHONPATH=tools/lib/python python3 \"$KD\" -rst -function %s %s 2>/dev/null; fi "
			.. "| pandoc -f rst -t gfm-raw_html --wrap=none 2>/dev/null",
		shq(dir),
		shq(name),
		shq(file),
		shq(name),
		shq(file)
	)
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 15000 }, function(res)
		vim.schedule(function()
			local out = vim.split(res.stdout or "", "\n", { trimempty = true })
			if #out == 0 then
				return M.notify("kernel-doc: nothing for " .. name .. "\n" .. (res.stderr or ""), vim.log.levels.WARN)
			end
			if myseq ~= render_seq then
				return -- something newer was opened while kernel-doc ran
			end
			render_lines(out, "markdown", dir, name)
		end)
	end)
end

-- Background pre-conversion of a browsed doc set's .rst/.xml/.html into the
-- convcache, so the first open of a big page (kernel kvm/api.rst: 1 s of
-- pandoc) is instant too. One nice'd sequential loop per set, sets queued one
-- at a time; the key must match open_file's sha256(path .. ":" .. mtime).
-- Skips what is already cached, so a re-run after a pull converts only the
-- changed files.
local PREWARM_SH = [[
# One find over the set (paths + mtimes) hashed into a stamp: an unchanged,
# already-converted set costs one process instead of three per file (~6 s of
# CPU for a kernel tree on every session). The stamp is written only after a
# complete pass, so an interrupted run re-scans.
# $3 = hash of the RST tools ("" when absent), $4 = rst_prepass.py, $5 =
# rst_sphinx_filter.lua, $6 = rst_convert.py (each "" when absent or unused):
# the same key and pipeline as M._conv_key / M._conv_argv, and part of the
# stamp, so a tool edit reconverts.
sig=$( { printf 'tools %s\n' "$3"; find "$1" -type f \( -name '*.rst' -o -name '*.xml' -o -name '*.html' -o -name '*.htm' \) -printf '%p %Ts\n' 2>/dev/null | sort; } | sha256sum | cut -d' ' -f1)
mkdir -p "$2/.stamps"
stamp="$2/.stamps/$(printf '%s' "$1" | sha256sum | cut -d' ' -f1)"
[ -f "$stamp" ] && [ "$(cat "$stamp")" = "$sig" ] && exit 0
find "$1" -type f \( -name '*.rst' -o -name '*.xml' -o -name '*.html' -o -name '*.htm' \) 2>/dev/null |
while IFS= read -r f; do
  m=$(stat -c %Y "$f" 2>/dev/null) || continue
  case "$f" in *.rst) from=rst ;; *.xml) from=docbook ;; *) from=html ;; esac
  if [ "$from" = rst ] && [ -n "$3" ]; then
    key=$(printf '%s:%s:%s' "$f" "$m" "$3" | sha256sum | cut -d' ' -f1)
  else
    key=$(printf '%s:%s' "$f" "$m" | sha256sum | cut -d' ' -f1)
  fi
  out="$2/$key.md"
  [ -s "$out" ] && continue
  # conv FILE PREPASS FILTER CONVERTER ANC (all optional, RST only)
  conv() {
    b=$1; pre=$2; flt=$3; cv=$4; anc=$5
    if [ "$from" != rst ]; then pre=; flt=; cv=; fi
    if [ -n "$cv" ]; then python3 "$cv" "$b" "$anc"; return; fi
    if [ -n "$flt" ]; then set -- --lua-filter "$flt"; else set --; fi
    if [ -n "$pre" ]; then python3 "$pre" "$b" < "$b" | pandoc -f "$from" -t gfm-raw_html --wrap=none "$@"
    else pandoc -f "$from" -t gfm-raw_html --wrap=none "$@" "$b"; fi
  }
  rm -f "$out.anc.tmp"
  if (cd "$(dirname "$f")" && conv "$(basename "$f")" "$4" "$5" "$6" "$out.anc.tmp") >"$out.tmp" 2>/dev/null && [ -s "$out.tmp" ]; then
    [ -f "$out.anc.tmp" ] && mv "$out.anc.tmp" "${out%.md}.anc"
    mv "$out.tmp" "$out"
  else
    rm -f "$out.tmp" "$out.anc.tmp"
  fi
done
printf '%s' "$sig" > "$stamp"
]]
local prewarm_queue, prewarm_done, prewarm_busy, prewarm_job = {}, {}, false, nil
local function prewarm_next()
	local dir = table.remove(prewarm_queue, 1)
	if not dir then
		prewarm_busy = false
		return
	end
	prewarm_busy = true
	mkdir(convcache_dir)
	-- pcall: a spawn failure must not abort the picker or wedge the queue.
	-- setsid puts the loop, its subshell and every pandoc in their own
	-- process group, so the kill on exit reaches all of them (a plain kill
	-- of the parent sh left pandoc running after :qa).
	local pre, flt, th, cv = M._rst_tools()
	local ok, job = pcall(vim.system, { "setsid", "nice", "-n", "19", "sh", "-c", PREWARM_SH, "prewarm", dir, convcache_dir, th, pre or "", flt or "", cv or "" }, {}, function()
		prewarm_job = nil
		vim.schedule(prewarm_next)
	end)
	if ok then
		prewarm_job = job
	else
		prewarm_busy = false
	end
end
-- The loop would otherwise outlive Neovim (a kernel Documentation/ tree is
-- minutes of pandoc); stop it with the editor. It resumes from the cache
-- next time the set is browsed.
vim.api.nvim_create_autocmd("VimLeavePre", {
	group = vim.api.nvim_create_augroup("DocsPrewarm", { clear = true }),
	callback = function()
		if prewarm_job and prewarm_job.pid then
			pcall(vim.uv.kill, -prewarm_job.pid, "sigterm") -- the whole process group
		end
	end,
})
-- Opt out with `vim.g.docs_prewarm = false`.
local function prewarm_convcache(dir)
	if
		prewarm_done[dir]
		or vim.g.docs_prewarm == false
		or dir:sub(1, #frozen_root) == frozen_root -- the frozen library is markdown/text already
		or not (have("pandoc") and have("sha256sum") and have("nice") and have("setsid"))
	then
		return
	end
	prewarm_done[dir] = true
	prewarm_queue[#prewarm_queue + 1] = dir
	if not prewarm_busy then
		prewarm_next()
	end
end

-- ── search pickers: lua/config/docs/search.lua ─────────────────────────────
-- :DocsGrep / :DocsFile / :DocsSymbol, the rows and previewer, the set names.
require("config.docs.search").setup(M, {
	data_root = data_root, frozen_root = frozen_root, tools_src = tools_src,
	shq = shq, have = have, fzf = fzf, util = util, resolve_docs = resolve_docs,
	open_file = function(...) return open_file(...) end,
	docs_fzf_exec = function(...) return docs_fzf_exec(...) end,
	set_last_picker = function(f) last_picker = f end,
	set_pending_jump = function(j) pending_grep_jump = j end,
	providers = function() return M._search_providers() end,
})
docs_grep, docs_file = M._docs_grep, M._docs_file
-- Nyx's guest interface (the hypercalls, the nyx device's properties) is
-- documented in the kAFL docs ("kAFL/Nyx Hypercall API"): :DocsGrep nyx and
-- :DocsSymbol nyx search them with the nyx-fuzz docs.
if M._SCOPE_COMPANIONS then
	M._SCOPE_COMPANIONS.nyx = M._SCOPE_COMPANIONS.nyx or { "kafl-docs" }
	M._SCOPE_COMPANIONS["qemu-nyx"] = M._SCOPE_COMPANIONS["qemu-nyx"] or { "kafl-docs" }
end
-- :DocsPython, the pydoc entry's package browser: lua/config/docs/pydoc.lua
require("config.docs.pydoc").setup(M, {
	data_root = data_root, tools_src = tools_src, shq = shq, have = have, fzf = fzf,
	docs_fzf_exec = function(...) return docs_fzf_exec(...) end,
	set_last_picker = function(f) last_picker = f end,
})

-- ── :DocsRust: rustdoc, crate by crate ───────────────────────────────────
-- The crates with rustdoc on this machine: the toolchain's (std, core, alloc,
-- proc_macro, test under <sysroot>/share/doc/rust/html, from the rust-docs
-- component) and, inside a Cargo project, the project's own crates and its
-- dependencies under target/doc. A crate is a directory with an all.html. The
-- picker goes crate -> item (every rustdoc page, shown as a Rust path with its
-- kind: "std::vec::Vec  (struct)"), and a page is the rustdoc HTML's
-- #main-content pulled out with xmllint and turned into Markdown by pandoc,
-- shown in the standard viewer (q, ctrl-g back to the item list, <leader>fs TOC,
-- gd, <leader>fg/<leader>ff). When the project has no target/doc yet,
-- `cargo doc` (dependencies included) runs first and the picker opens when it
-- is done. Replaces the old <leader>K in after/ftplugin/rust.lua, which was one
-- flat list of every page of every crate with its own viewer.
do
	local EXTRACT = [[xmllint --html --xpath "//*[@id='main-content']" %s 2>/dev/null | pandoc -f html -t gfm-raw_html --wrap=none 2>/dev/null]]

	local function sysroot_html()
		if not have("rustc") then
			return nil
		end
		-- Cached: the sysroot is fixed for the session, and this is the only
		-- blocking call on this path.
		if vim.g.rust_sysroot == nil then
			vim.g.rust_sysroot = vim.fn.trim(vim.fn.system({ "rustc", "--print", "sysroot" }))
		end
		local d = vim.g.rust_sysroot .. "/share/doc/rust/html"
		return vim.fn.isdirectory(d) == 1 and d or nil
	end

	-- Every crate directory (has all.html) under a rustdoc root.
	local function crates_in(root, tag)
		local out = {}
		for _, f in ipairs(vim.fn.glob(root .. "/*/all.html", false, true)) do
			local dir = vim.fs.dirname(f)
			out[#out + 1] = { name = vim.fs.basename(dir), dir = dir, tag = tag }
		end
		table.sort(out, function(a, b) return a.name < b.name end)
		return out
	end

	-- "vec/struct.Vec.html" -> "std::vec::Vec  (struct)"; "vec/index.html" ->
	-- "std::vec  (module)"; the crate's own index/all pages are named as such.
	local function item_label(crate, rel)
		local dir, file = rel:match("^(.-)([^/]+)$")
		local mods = {}
		for seg in dir:gmatch("[^/]+") do
			mods[#mods + 1] = seg
		end
		local modpath = crate .. (#mods > 0 and ("::" .. table.concat(mods, "::")) or "")
		if file == "all.html" and #mods == 0 then
			return crate .. "  (all items)"
		elseif file == "index.html" then
			return modpath .. (#mods == 0 and "  (crate root)" or "  (module)")
		end
		local kind, name = file:match("^(%w+)%.(.+)%.html$")
		if kind and name then
			return modpath .. "::" .. name .. "  (" .. kind .. ")"
		end
		return crate .. "/" .. rel
	end

	local function open_page(path, title, crate_dir, reopen)
		if not (have("xmllint") and have("pandoc")) then
			return M.notify("xmllint and pandoc are needed to render rustdoc pages", vim.log.levels.WARN)
		end
		render_seq = render_seq + 1
		local myseq = render_seq -- a later open supersedes this render
		vim.system({ "sh", "-c", EXTRACT:format(shq(path)) }, { text = true, timeout = 30000 }, function(res)
			vim.schedule(function()
				if myseq ~= render_seq then
					return
				end
				local lines = vim.split(res.stdout or "", "\n")
				while #lines > 0 and lines[#lines]:match("^%s*$") do
					lines[#lines] = nil
				end
				if #lines == 0 then
					return M.notify("Could not render " .. vim.fs.basename(path), vim.log.levels.WARN)
				end
				last_picker = reopen
				render_lines(lines, "markdown", crate_dir, title)
			end)
		end)
	end

	local function pick_items(crate, back)
		local cmd = util.find_cmd(crate.dir, "-e html")
		if not cmd then
			return M.notify("fd/find not found (needed to list rustdoc pages)", vim.log.levels.WARN)
		end
		local res = vim.system({ "sh", "-c", cmd }, { text = true, timeout = 30000 }):wait()
		local rels = vim.split(res.stdout or "", "\n", { trimempty = true })
		table.sort(rels)
		local labels, map = {}, {}
		for _, rel in ipairs(rels) do
			local l = item_label(crate.name, rel)
			if not map[l] then
				map[l] = rel
				labels[#labels + 1] = l
			end
		end
		local function show()
			last_picker = show
			docs_fzf_exec(labels, {
				prompt = crate.name .. "> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						if not (sel and sel[1] and map[sel[1]]) then
							return
						end
						local title = sel[1]:gsub("%s+%b()$", "")
						open_page(crate.dir .. "/" .. map[sel[1]], title, crate.dir, show)
					end,
					-- ctrl-h: back up to the crate list
					["ctrl-h"] = function() back() end,
				},
			})
		end
		show()
	end

	-- The project's own package name, as rustdoc spells it (hyphens become
	-- underscores), so it sorts first among the target/doc crates.
	local function package_name(root)
		for _, ln in ipairs(vim.fn.readfile(root .. "/Cargo.toml", "", 60)) do
			local n = ln:match('^name%s*=%s*"([^"]+)"')
			if n then
				return (n:gsub("-", "_"))
			end
		end
	end

	local function pick_crates(crates)
		local labels, map = {}, {}
		for _, c in ipairs(crates) do
			local l = string.format("%-28s %s", c.name, c.tag)
			labels[#labels + 1] = l
			map[l] = c
		end
		local function show()
			last_picker = show
			M.root_picker = show
			docs_fzf_exec(labels, {
				prompt = "Rust crates> ",
				root = true,
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						if sel and sel[1] and map[sel[1]] then
							pick_items(map[sel[1]], show)
						end
					end,
				},
			})
		end
		show()
	end

	docs_rust = function()
		local from = vim.api.nvim_buf_get_name(0)
		local root = vim.fs.root(from ~= "" and 0 or vim.fn.getcwd(), "Cargo.toml")
		local sys = sysroot_html()
		local function go()
			local crates = {}
			if root then
				local own = package_name(root)
				local project = crates_in(root .. "/target/doc", "(" .. vim.fs.basename(root) .. ", target/doc)")
				table.sort(project, function(a, b)
					if (a.name == own) ~= (b.name == own) then return a.name == own end
					return a.name < b.name
				end)
				for _, c in ipairs(project) do crates[#crates + 1] = c end
			end
			if sys then
				for _, c in ipairs(crates_in(sys, "(toolchain)")) do crates[#crates + 1] = c end
			end
			if #crates == 0 then
				return M.notify("No rustdoc found: `rustup component add rust-docs` for std, `cargo doc` in a project", vim.log.levels.WARN)
			end
			pick_crates(crates)
		end
		if root and #vim.fn.glob(root .. "/target/doc/*/all.html", false, true) == 0 then
			if not have("cargo") then
				M.notify("cargo not found: showing the toolchain crates only", vim.log.levels.WARN)
				return go()
			end
			M.notify("Building rustdoc for " .. vim.fs.basename(root) .. " (cargo doc) …")
			vim.system({ "cargo", "doc" }, { cwd = root, text = true, timeout = 900000 }, function(res)
				vim.schedule(function()
					if res.code ~= 0 then
						M.notify("cargo doc failed:\n" .. (res.stderr or ""):sub(-600), vim.log.levels.ERROR)
					end
					go()
				end)
			end)
			return
		end
		if not root then
			M.notify("Not inside a Cargo project: toolchain crates only", vim.log.levels.INFO)
		end
		go()
	end
end

-- ── fuzzy-browse doc/source files under a directory ──────────────────────
local function pick_files(dir, fd_args, prompt)
	-- fd, fdfind, or a find translation of the same arguments (util.find_cmd).
	local cmd = util.find_cmd(dir, fd_args)
	if not cmd then
		return M.notify("fd not found (needed to browse docs: install fd-find)", vim.log.levels.WARN)
	end
	prewarm_convcache(dir)
	-- remember this picker so ctrl-g in an opened doc reopens the same fuzzy finder
	last_picker = function()
		pick_files(dir, fd_args, prompt)
	end
	-- The command carries its own search root (fzf-lua's cwd isn't applied to
	-- the raw command). The preview is the page as open_file shows it (the
	-- converted .rst/.xml/.html, front matter stripped, links as their text),
	-- not the raw file fzf-lua's stock "builtin" previewer showed.
	docs_fzf_exec(cmd, {
		prompt = prompt,
		cwd = dir,
		previewer = M._previewer_spec(function(row)
			return { path = dir .. "/" .. row, listed = true, lnum = 1 }
		end),
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if sel and sel[1] then
					open_file(dir .. "/" .. sel[1])
				end
			end,
		},
	})
end

local function api_search(dir)
	last_picker = function()
		api_search(dir) -- ctrl-g in a kernel-API doc reopens this search, not an older picker
	end
	docs_fzf_exec("cat " .. shq(dir .. "/api-index.tsv"), {
		prompt = "Kernel API> ",
		fzf_opts = { ["--delimiter"] = "\t", ["--with-nth"] = "1..2", ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if sel and sel[1] then
					local name, file = sel[1]:match("^(.-)\t(.+)$")
					if name and file then
						open_api(dir, name, file)
					end
				end
			end,
		},
	})
end

-- ── lazy sparse-clone: Documentation only ────────────────────────────────
local function ensure_docs(version, cb)
	local dir = cache_root .. "/" .. version
	local docdir = dir .. "/Documentation"
	if vim.fn.isdirectory(docdir) == 1 then
		return cb(dir, docdir)
	end
	if not mkdir(cache_root) then
		return
	end
	M.notify("Cloning kernel Documentation @ " .. version .. " … (first time only)")
	local tmp = dir .. ".tmp"
	local script = table.concat({
		"rm -rf " .. shq(tmp) .. " " .. shq(dir),
		"git -c core.autocrlf=false clone -n --depth=1 --filter=blob:none --branch "
			.. shq(version) .. " " .. repo .. " " .. shq(tmp),
		"git -C " .. shq(tmp) .. " sparse-checkout set --no-cone /Documentation",
		"git -C " .. shq(tmp) .. " checkout",
		"mv " .. shq(tmp) .. " " .. shq(dir),
	}, " && ")
	vim.system({ "sh", "-c", script }, { text = true, timeout = 180000 }, function(res)
		vim.schedule(function()
			if res.code == 0 and vim.fn.isdirectory(docdir) == 1 then
				cb(dir, docdir)
			else
				M.notify("Clone failed:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
		end)
	end)
end

-- ── lazy: add scripts/ + referenced sources, build the API symbol index ──

local function ensure_api(version, cb)
	ensure_docs(version, function(dir, _)
		local index = dir .. "/api-index.tsv"
		if vim.fn.filereadable(index) == 1 then
			return cb(dir)
		end
		M.notify("Fetching kernel API sources @ " .. version .. " … (first time, ~1-2 min)")
		vim.system(
			{ "sh", "-c", tool_script("api_build.sh"), "api", dir }, -- argv, not string.format (a % in the script would corrupt it)
			{ text = true, timeout = 600000 },
			function(res)
				vim.schedule(function()
					if res.code == 0 and vim.fn.filereadable(index) == 1 then
						cb(dir)
					else
						M.notify("API index build failed:\n" .. (res.stderr or ""):sub(1, 400), vim.log.levels.ERROR)
					end
				end)
			end
		)
	end)
end

-- ── version submenu (cached release-tag list) ────────────────────────────
local function with_versions(cb)
	if vim.fn.filereadable(tags_cache) == 1 then
		return cb(vim.fn.readfile(tags_cache))
	end
	-- Versions already cloned are usable with no network; see versioned_tags.
	if not have("git") then
		local ondisk = {}
		for _, d in ipairs(vim.fn.glob(cache_root .. "/*", false, true)) do
			local v = vim.fs.basename(d)
			if vim.fn.isdirectory(d) == 1 and v:match("^v%d") then
				ondisk[#ondisk + 1] = v
			end
		end
		if #ondisk > 0 then
			table.sort(ondisk, function(a, b) return a > b end)
			return cb(ondisk)
		end
	end
	if not mkdir(cache_root) then
		return
	end
	M.notify("Fetching kernel versions …")
	-- Every release tag from v4.0 on, newest first. -rc tags drop out because the
	-- pattern anchors at end of line. Older majors (v2.6.x, v3.x) are cut: they
	-- predate the docs layout this provider browses and would add ~400 entries
	-- nobody scrolls to. awk does the major-version test rather than a character
	-- class, so a future v10 still sorts in instead of being silently excluded.
	local cmd = "git ls-remote --tags --refs " .. repo
		.. " | grep -oE 'v[0-9]+\\.[0-9]+(\\.[0-9]+)?$'"
		.. " | awk -F. '{ m = $1; sub(/^v/, \"\", m); if (m + 0 >= 4) print }'"
		.. " | sort -Vr"
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 30000 }, function(res)
		local list = vim.split(res.stdout or "", "\n", { trimempty = true })
		vim.schedule(function()
			if #list == 0 then
				return M.notify("Could not list kernel versions:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
			vim.fn.writefile(list, tags_cache)
			vim.fn.writefile({ cmd }, (tags_cache:gsub("%.txt$", ".cmd"))) -- :DocsUpdate re-runs it (refresh_tags)
			cb(list)
		end)
	end)
end

-- The third entry clones the FULL tree at this same tag, under src/linux/<tag>,
-- so the source you explore is the source the docs describe. Reachable here as
-- well as through gs/:Src from a doc page, because wanting to read the source
-- at a version is not always preceded by wanting to read its documentation.
-- Each version is a separate shallow checkout, so this costs disk per version.
-- Devicetree bindings: Documentation/devicetree/bindings/**/*.yaml rendered
-- to pages (title, compatible strings, properties table, required, examples)
-- by dt_bindings_build.py into Documentation/devicetree/rendered/, with a
-- symbols.tsv beside them (compatible strings, binding-specific properties)
-- that :DocsSymbol reads for the version. Built once per version, on demand.
M._dt_bindings = function(dir, version)
	local dt = dir .. "/Documentation/devicetree"
	local idx = dt .. "/rendered/index.tsv"
	local function pick()
		local rows = {}
		for _, ln in ipairs(vim.fn.readfile(idx)) do
			local sec, title, rel = ln:match("^([^\t]*)\t([^\t]*)\t(.+)$")
			if rel then
				rows[#rows + 1] = title .. "  [" .. sec .. "]\t" .. rel
			end
		end
		table.sort(rows)
		docs_fzf_exec(rows, {
			prompt = "DT bindings " .. version .. "> ",
			fzf_opts = { ["--delimiter"] = "\t", ["--with-nth"] = "1", ["--no-multi"] = true },
			previewer = M._previewer_spec(function(row)
				return { path = dt .. "/rendered/" .. (row:match("\t(.+)$") or ""), listed = true, lnum = 1 }
			end),
			actions = { ["default"] = function(sel)
				local rel = sel and sel[1] and sel[1]:match("\t(.+)$")
				if rel then
					open_file(dt .. "/rendered/" .. rel)
				end
			end },
		})
	end
	if vim.fn.filereadable(idx) == 1 then
		return pick()
	end
	M.notify("Rendering the devicetree bindings @ " .. version .. " … (first time)")
	vim.system({ "python3", tools_src .. "/dt_bindings_build.py", dir }, { text = true, timeout = 300000 }, function(res)
		vim.schedule(function()
			if res.code == 0 and vim.fn.filereadable(idx) == 1 then
				pick()
			else
				M.notify("DT bindings render failed:\n" .. (res.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
			end
		end)
	end)
end
local function kernel_menu(version)
	-- One menu per version. (It used to be two: "Browse Documentation" opened
	-- a second menu that repeated "Browse documentation" and the API index.)
	local entries = {
		"Browse documentation",
		"API index (every documented name)",
		"Source API (kernel-doc, include/ + exported .c)",
		"Devicetree bindings (rendered schemas)",
		"Search this version",
		"Raw Documentation/ tree (netlink specs, ABI, untranslated files)",
		"Explore source",
	}
	local function run()
		last_picker = run
		docs_fzf_exec(entries, {
			prompt = "Linux " .. version .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					local s = sel and sel[1]
					if not s then
						return
					end
					if s:match("^Source API") then
						return M._source_api("linux", version)
					elseif s:match("^Devicetree bindings") then
						return ensure_docs(version, function(dir)
							M._dt_bindings(dir, version)
						end)
					elseif s == "Explore source" then
						return require("config.src").open("linux/" .. version, repo, nil, KERNEL_EXCLUDE, version)
					elseif s:match("^Raw Documentation") then
						return ensure_docs(version, function(_, docdir)
							pick_files(docdir, "--no-ignore", "Kernel Documentation/> ")
						end)
					end
					-- The rest read the published build for this release series
					-- (v4.8 on); without one, the raw Documentation/ tree. A search
					-- never builds a site: it searches what is there.
					local built = vim.fn.filereadable(M._site_dir("linux", version) .. "/index.tsv") == 1
					if s == "Search this version" and not built then
						return ensure_docs(version, function(_, docdir)
							docs_grep({ scope = docdir })
						end)
					end
					M._ensure_site("linux", version, function(site, why)
						if why == "declined" then
							return
						end
						if s == "Browse documentation" then
							if site then
								return M._site_browse("linux", version, site)
							end
							return ensure_docs(version, function(_, docdir)
								pick_files(docdir, "--extension rst", "Kernel docs> ")
							end)
						elseif s:match("^API index") then
							if not site then
								return ensure_api(version, api_search)
							end
							local saved = vim.b.docs_dir
							vim.b.docs_dir = site
							M.symbols()
							vim.b.docs_dir = saved
						elseif s == "Search this version" then
							if site then
								return docs_grep({ scope = site })
							end
							return ensure_docs(version, function(_, docdir)
								docs_grep({ scope = docdir })
							end)
						end
					end)
				end,
			},
		})
	end
	run()
end

local function pick_kernel_version()
	if not have("git") then
		return M.notify("git not found (needed to fetch kernel docs)", vim.log.levels.WARN)
	end
	with_versions(function(list)
		docs_fzf_exec(list, {
			prompt = "Kernel version> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if sel and sel[1] then
						kernel_menu(sel[1])
					end
				end,
			},
		})
	end)
end

-- ── simple providers: sparse-clone a repo's docs at latest (master) ──────
-- Lazily sparse-clone `sparse` paths of `url` into `dir`; cb(dir) once the
-- `marker` subdir exists.
-- The marker proves a finished checkout; it may be a directory ("examples")
-- or a file ("README.md": tinyinst, wtf), so test both. On M: the main
-- chunk is at Lua's 200-local cap.
M._have_marker = function(dir, marker)
	local p = dir .. "/" .. marker
	return vim.fn.isdirectory(p) == 1 or vim.fn.filereadable(p) == 1
end
local function ensure_repo(dir, url, sparse, marker, cb, ref)
	if M._have_marker(dir, marker) then
		return cb(dir)
	end
	mkdir(vim.fs.dirname(dir))
	-- Clone name: <name>/master -> "<name>"; a flat data_root/<name> -> "<name>".
	local label = vim.fs.basename(dir)
	-- "master" or a version ("v8.2.0") names no project, so prefix the parent:
	-- otherwise a versioned clone announces "Cloning v8.2.0 docs" and the user
	-- cannot tell what is being fetched.
	if label == "master" then
		label = vim.fs.basename(vim.fs.dirname(dir))
	elseif label:match("^v?%d") then
		label = vim.fs.basename(vim.fs.dirname(dir)) .. " " .. label
	end
	M.notify("Cloning " .. label .. " docs … (first time only)")
	-- Kill-atomic: build into <dir>.tmp then rename, so a clone/checkout killed
	-- midway never leaves a partial tree that the marker check treats as done.
	local tmp = dir .. ".tmp"
	-- What was already in <dir> but is not part of the clone (a Source API
	-- set built there first: api/, symbols.tsv, …) is carried into the new
	-- tree before the swap; deleting <dir> up front used to wipe it.
	local keep = 'for f in "$1"/* "$1"/.[!.]*; do [ -e "$f" ] || continue; b=${f##*/}; '
		.. '[ -e "$2/$b" ] || mv "$f" "$2/"; done'
	local script = table.concat({
		"rm -rf " .. shq(tmp),
		"git -c core.autocrlf=false clone -n --depth=1 --filter=blob:none "
			.. (ref and ("--branch " .. shq(ref) .. " ") or "")
			.. shq(url) .. " " .. shq(tmp),
		"git -C " .. shq(tmp) .. " sparse-checkout set --no-cone " .. table.concat(vim.tbl_map(shq, vim.split(sparse, " ", { trimempty = true })), " "),
		"git -C " .. shq(tmp) .. " checkout",
		"{ [ ! -d " .. shq(dir) .. " ] || sh -c " .. shq(keep) .. " keep " .. shq(dir) .. " " .. shq(tmp) .. "; }",
		"rm -rf " .. shq(dir),
		"mv " .. shq(tmp) .. " " .. shq(dir),
	}, " && ")
	vim.system({ "sh", "-c", script }, { text = true, timeout = 180000 }, function(res)
		vim.schedule(function()
			if res.code == 0 and M._have_marker(dir, marker) then
				cb(dir)
			else
				M.notify("Clone failed:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
		end)
	end)
end

M._ensure_repo = ensure_repo -- (tests)

-- name -> { url, sparse (checkout paths), marker (dir proving success),
--          browse (subdir to fuzzy-browse, "" = whole clone), exts, prompt }
local simple = {
	bcc = {
		url = "https://github.com/iovisor/bcc",
		sparse = "/docs /examples /tools /README.md /QUICKSTART.md /INSTALL.md /FAQ.txt /LINKS.md",
		marker = "examples",
		browse = "",
		exts = "-e md -e rst -e txt",
		prompt = "BCC> ",
	},
	-- Bochs: the x86/x64 emulator. The manuals are the frozen "Bochs
	-- Documentation" web book (rendered from sourceforge's DocBook HTML); this
	-- entry is the SOURCE explorer - clone the emulator tree so gs/:Src can jump
	-- through the C++ (cpu, iodev, memory, gui, cpu/decoder ...) and the READMEs.
	bochs = {
		url = "https://github.com/bochs-emu/Bochs",
		sparse = "/bochs",
		marker = "bochs/cpu",
		browse = "/bochs",
		exts = "-e cc -e cpp -e h -e c -e txt -e README -e dbk",
		prompt = "Bochs source> ",
	},
	-- The tools' own tree: herd/libdir holds the .cat memory models (aarch64,
	-- x86tso, riscv, linux-kernel, C11 ...), doc holds the manual sources and
	-- 47 worked .litmus examples, catalogue holds the per-model test suites.
	-- Read with the manuals in the herd7 provider.
	herdtools7 = {
		url = "https://github.com/herd/herdtools7",
		sparse = "/doc /herd/libdir /catalogue /readers-guide /asllib/doc /asllib/README.md /README.md /INSTALL.md /CHANGES.txt",
		marker = "herd/libdir",
		browse = "",
		exts = "-e cat -e litmus -e md -e txt -e tex -e cfg -e def -e bell -e asl",
		prompt = "herdtools7> ",
	},
	qemu = {
		url = "https://github.com/qemu/qemu",
		sparse = "/docs /README.rst",
		marker = "docs",
		browse = "/docs",
		exts = "-e rst -e md -e txt",
		prompt = "QEMU> ",
	},
	libbpf = {
		-- /docs is thin sphinx autodoc; the real API is the header comments in /src.
		url = "https://github.com/libbpf/libbpf",
		sparse = "/docs /src /README.md",
		marker = "docs",
		browse = "",
		exts = "-e rst -e md",
		prompt = "libbpf> ",
	},
	drgn = {
		url = "https://github.com/osandov/drgn",
		sparse = "/docs /README.rst",
		marker = "docs",
		browse = "/docs",
		exts = "-e rst -e md", -- no -e py: helper scripts are :Src only
		prompt = "drgn> ",
	},
	sdl2 = {
		url = "https://github.com/libsdl-org/sdlwiki",
		sparse = "/SDL2",
		marker = "SDL2",
		browse = "/SDL2",
		exts = "-e md",
		prompt = "SDL2> ",
	},
	sdl3 = {
		url = "https://github.com/libsdl-org/sdlwiki",
		sparse = "/SDL3",
		marker = "SDL3",
		browse = "/SDL3",
		exts = "-e md",
		prompt = "SDL3> ",
	},
	opengl = {
		url = "https://github.com/KhronosGroup/OpenGL-Refpages",
		sparse = "/gl4",
		marker = "gl4",
		browse = "/gl4",
		exts = "-e xml",
		prompt = "OpenGL> ",
	},
	aflpp = {
		-- All AFL++ docs across the repo: the mode docs (qemu/unicorn/frida/nyx/
		-- coresight), instrumentation, custom mutators, utils. (The submodules
		-- are the QEMU/Unicorn/Frida forks, covered by their own providers.)
		url = "https://github.com/AFLplusplus/AFLplusplus",
		sparse = "/README.md /docs /instrumentation /qemu_mode /unicorn_mode /frida_mode /nyx_mode /coresight_mode /custom_mutators /utils /dictionaries",
		marker = "docs",
		browse = "",
		exts = "-e md -e rst -e txt -e adoc", -- READMEs across the mode dirs; C/py source is :Src only
		prompt = "AFL++> ",
	},
	python = {
		url = "https://github.com/python/cpython",
		sparse = "/Doc",
		marker = "Doc",
		browse = "/Doc/library",
		exts = "-e rst",
		prompt = "Python> ",
	},
	llvm = {
		url = "https://github.com/llvm/llvm-project",
		sparse = "/llvm/docs /clang/docs /clang-tools-extra/docs /lld/docs /lldb/docs /flang/docs /mlir/docs /polly/docs /bolt/docs /compiler-rt/docs /libc/docs /libcxx/docs /libunwind/docs /openmp/docs /offload/docs /orc-rt/docs /utils/docs /libsycl/docs /llvm-libgcc/docs",
		marker = "llvm/docs",
		browse = "",
		exts = "-e rst -e md",
		prompt = "LLVM> ",
	},
	xen = {
		url = "https://github.com/xen-project/xen",
		sparse = "/docs",
		marker = "docs",
		browse = "/docs",
		-- pod.in: the xl man pages (xl.cfg(5), xl(1), xl.conf(5)) are templates
		-- with @PATH@ placeholders; rendered like any .pod (M._conv_from).
		exts = "-e rst -e md -e pandoc -e pod -e pod.in -e txt",
		prompt = "Xen> ",
	},
	-- reverse-engineering / binary-analysis / fuzzing tooling
	frida = {
		-- /_docs are Jekyll "{% tf %}" wrappers; the real prose is in _i18n/en.
		url = "https://github.com/frida/frida-website",
		sparse = "/_i18n/en/_docs",
		marker = "_i18n/en/_docs",
		browse = "/_i18n/en/_docs",
		exts = "-e md",
		prompt = "Frida> ",
	},
	triton = {
		-- Triton has no in-repo prose docs; its C++ API headers (doxygen comments) are the reference.
		url = "https://github.com/JonathanSalwan/Triton",
		sparse = "/src/libtriton/includes /README.md",
		marker = "src",
		browse = "/src/libtriton/includes",
		exts = "-e hpp -e h",
		prompt = "Triton (C++ API)> ",
	},
	angr = {
		url = "https://github.com/angr/angr",
		sparse = "/docs /README.md",
		marker = "docs",
		browse = "/docs",
		exts = "-e rst -e md",
		prompt = "angr> ",
	},
	qbdi = {
		url = "https://github.com/QBDI/QBDI",
		sparse = "/docs /examples /README.rst",
		marker = "docs",
		browse = "",
		exts = "-e rst -e md -e txt",
		prompt = "QBDI> ",
	},
	capstone = {
		url = "https://github.com/capstone-engine/capstone",
		sparse = "/docs /include /bindings /README.md /BUILDING.md",
		marker = "docs",
		browse = "",
		exts = "-e md -e rst -e txt",
		prompt = "Capstone> ",
	},
	-- Rizin (radare2-successor RE framework). Docs are the online Rizin Handbook
	-- (book.rizin.re), frozen as a web book; only the SOURCE is versioned, so the
	-- sparse/marker/exts below are unused (docs_mode = "latest" in the registry).
	rizin = {
		url = "https://github.com/rizinorg/rizin",
		sparse = "/doc /README.md",
		marker = "doc",
		browse = "",
		exts = "-e md -e rst -e txt",
		prompt = "Rizin> ",
	},
	binja = {
		url = "https://github.com/Vector35/binaryninja-api",
		sparse = "/docs /examples /python /rust",
		marker = "docs",
		browse = "",
		exts = "-e md -e rst",
		prompt = "Binary Ninja> ",
	},
	lief = {
		url = "https://github.com/lief-project/LIEF",
		sparse = "/doc /examples /api/python/examples",
		marker = "doc",
		browse = "",
		exts = "-e rst -e md -e txt",
		prompt = "LIEF> ",
	},
	pyelftools = {
		url = "https://github.com/eliben/pyelftools",
		sparse = "/doc /examples /scripts /README.md",
		marker = "doc",
		browse = "",
		exts = "-e rst -e md -e txt",
		prompt = "pyelftools> ",
	},
	qbindiff = {
		url = "https://github.com/quarkslab/qbindiff",
		sparse = "/doc /README.md",
		marker = "doc",
		browse = "/doc",
		exts = "-e rst -e md", -- no -e py: example scripts are :Src only
		prompt = "QBinDiff> ",
	},
	qiling = {
		-- Upstream /docs/*.md are just redirect stubs to docs.qiling.io; the real,
		-- runnable documentation is the example scripts, so browse those.
		url = "https://github.com/qilingframework/qiling",
		sparse = "/docs /examples /README.md /ARCHITECTURE.md /ARCHITECTURE", marker = "docs", browse = "",
		exts = "-e md -e rst -e txt",
		prompt = "Qiling example> ",
	},
	panda = {
		-- /docs is QEMU-inherited; PANDA's own docs live in /panda/docs.
		url = "https://github.com/panda-re/panda",
		sparse = "/panda/docs /panda/plugins /panda/python /README.md",
		marker = "panda/docs",
		browse = "/panda/docs",
		exts = "-e md -e rst -e txt",
		prompt = "PANDA> ",
	},
	volatility = {
		url = "https://github.com/volatilityfoundation/volatility3",
		sparse = "/doc /README.md /API_CHANGES.md",
		marker = "doc",
		browse = "/doc",
		exts = "-e rst -e md -e txt",
		prompt = "Volatility> ",
	},
	syzkaller = {
		url = "https://github.com/google/syzkaller",
		sparse = "/docs /README.md",
		marker = "docs",
		browse = "/docs",
		exts = "-e md",
		prompt = "syzkaller> ",
	},
	unicorn = {
		-- Docs are ONLY the in-tree docs/ (COMPILE/FAQ/... markdown) - clean and
		-- helpful. The bindings, tests and samples are reached with :Src / "Explore
		-- source", which clones the whole engine at the chosen tag.
		url = "https://github.com/unicorn-engine/unicorn",
		sparse = "/docs /README.md",
		marker = "docs",
		browse = "/docs",
		exts = "-e md -e rst -e txt",
		prompt = "Unicorn> ",
	},
	keystone = {
		-- include/keystone/keystone.h is the actual API; bindings/samples show use.
		url = "https://github.com/keystone-engine/keystone",
		sparse = "/docs /samples /include /bindings /README.md",
		marker = "docs",
		browse = "",
		exts = "-e md -e rst -e txt",
		prompt = "Keystone> ",
	},
	android = {
		-- In-depth Android systems docs: bionic (libc + dynamic linker),
		-- ELF-TLS/ABI/fortify notes. (Framework/SDK is web-only.)
		-- Prose only. This used to list "-e md -e h", which made the picker 95%
		-- header files (262 .h against 14 .md) and buried the documentation.
		-- The headers are source, so they belong to :Src, which already resolves
		-- this provider to the same repo.
		url = "https://github.com/aosp-mirror/platform_bionic",
		sparse = "/docs /linker /android-changes-for-ndk-developers.md /README.md",
		marker = "docs",
		browse = "",
		exts = "-e md",
		prompt = "Android (bionic)> ",
	},
	pwntools = {
		url = "https://github.com/Gallopsled/pwntools",
		sparse = "/docs /examples /README.md",
		marker = "docs",
		browse = "",
		exts = "-e rst -e md -e txt",
		prompt = "pwntools> ",
	},
	uefi = {
		-- MdePkg/Include is the UEFI/PI API (protocols, services, types).
		url = "https://github.com/tianocore/edk2",
		sparse = "/MdePkg/Include",
		marker = "MdePkg",
		browse = "/MdePkg/Include",
		exts = "-e h",
		prompt = "UEFI (edk2 MdePkg)> ",
	},
	coreboot = {
		url = "https://github.com/coreboot/coreboot",
		sparse = "/Documentation /README.md",
		marker = "Documentation",
		browse = "/Documentation",
		exts = "-e md -e rst -e txt",
		prompt = "coreboot> ",
	},
	uboot = {
		url = "https://github.com/u-boot/u-boot",
		sparse = "/doc",
		marker = "doc",
		browse = "/doc",
		exts = "-e rst -e md -e txt",
		prompt = "U-Boot> ",
	},
	nyx = {
		url = "https://github.com/nyx-fuzz/Nyx",
		sparse = "/docs /README.md",
		marker = "docs",
		browse = "/docs",
		exts = "-e md -e rst -e txt",
		prompt = "Nyx> ",
	},
	libafl = {
		-- READING docs only (source code lives in :Src): the LibAFL Book
		-- (docs/src) and every crate/util README (libafl_qemu, libafl_nyx,
		-- libafl_frida, libafl_bolts, libafl_sugar, libafl_targets, …).
		url = "https://github.com/AFLplusplus/LibAFL",
		-- all readable docs; /docs keeps docs/listings for the book's {{#include}}
		-- targets; the fuzzers/ example READMEs (62) are the book's worked
		-- examples (their source stays :Src only, via LIBAFL_SRC_SPARSE).
		sparse = "/docs /crates /utils /bindings /README.md /MIGRATION.md /CONTRIBUTING.md /TROPHIES.md /fuzzers/**/README.md",
		marker = "docs/src",
		browse = "",
		-- no -e rs: Rust source is :Src only.
		exts = "-e md -e rst -e txt -e adoc",
		prompt = "LibAFL> ",
	},
	-- DynamoRIO: open-source dynamic binary instrumentation (Intel Pin alternative)
	-- TinyInst: Project Zero's lightweight dynamic instrumentation library. It is
	-- unversioned (no release tags), so the docs are its scattered Markdown files:
	-- the root README + hook.md (dynamic instrumentation hooks) + CONTRIBUTING, and
	-- the per-platform notes under Android/ Linux/ macOS/. Browsed as docs here;
	-- gs / :Src clone the full C++ source.
	tinyinst = {
		url = "https://github.com/googleprojectzero/TinyInst",
		sparse = "/README.md /hook.md /CONTRIBUTING.md /Android/README.md /Linux/README.md /macOS/README.md /macOS/arm64e.md",
		marker = "README.md",
		browse = "",
		exts = "-e md",
		prompt = "TinyInst docs> ",
	},
	dynamorio = {
		url = "https://github.com/DynamoRIO/dynamorio",
		sparse = "/api",
		marker = "api",
		browse = "/api",
		exts = "-e dox -e md -e txt",
		prompt = "DynamoRIO> ",
	},
	codeql = {
		url = "https://github.com/github/codeql",
		sparse = "/docs",
		marker = "docs",
		browse = "/docs",
		exts = "-e md -e rst -e txt -e ql -e qll",
		prompt = "CodeQL> ",
	},
	pe = {
		-- The PE/COFF format spec (and related debug docs) from MS Learn source.
		url = "https://github.com/MicrosoftDocs/win32",
		sparse = "/desktop-src/Debug",
		marker = "desktop-src/Debug",
		browse = "/desktop-src/Debug",
		exts = "-e md",
		prompt = "PE format> ",
		-- pe_index.py: menu.tsv = the PE/COFF spec, the winnt.h IMAGE_*
		-- structures and the ImageHlp functions, titled; the other Debug pages
		-- (error handling, SEH, DbgHelp) in a sub-menu (other.tsv)
		symbols = "pe_index.py",
		menu = "menu.tsv",
		-- MS Learn pages link site-absolute ("/windows/win32/debug/..."):
		-- the site, and which of its paths this clone holds (M._site_local)
		site = "https://learn.microsoft.com",
		site_map = { ["/windows/win32/debug/"] = "desktop-src/Debug/", ["/windows/desktop/debug/"] = "desktop-src/Debug/" },
	},
	bpftrace = {
		url = "https://github.com/bpftrace/bpftrace",
		sparse = "/docs /man /tools/README.md /README.md",
		marker = "docs",
		browse = "",
		exts = "-e md -e rst -e txt -e adoc",
		prompt = "bpftrace> ",
	},
	ebpf = {
		-- The low-level eBPF ABI reference (ebpf-docs.dylanreimerink.nl): a page
		-- per helper function, kfunc, map type, program type, program context,
		-- and the bpf() syscall. (Cilium = architecture/XDP/tc guide; Aya = Rust.)
		url = "https://github.com/isovalent/ebpf-docs",
		sparse = "/docs",
		marker = "docs",
		browse = "/docs",
		exts = "-e md",
		-- the page paths are the index: :DocsSymbol ebpf (helpers, kfuncs, maps ...)
		symbols = "ebpf_symbols.py",
		-- MkDocs Material source: comments, :octicons-tag-24:, !!! admonitions
		mkdocs = true,
		prompt = "eBPF helpers/maps/program-types> ",
	},
	aya = {
		-- The Aya book (aya-rs.dev): writing eBPF programs in Rust. /examples holds
		-- the tutorial code the pages pull in via mdBook {{#include}} (expanded at
		-- render time by expand_includes), so browse /src but fetch both.
		url = "https://github.com/aya-rs/book",
		sparse = "/src /examples",
		marker = "src",
		browse = "/src",
		exts = "-e md",
		prompt = "Aya (Rust eBPF)> ",
	},
	cilium = {
		-- Cilium's BPF and XDP Reference Guide (architecture, instruction set,
		-- maps, helpers, tail calls, JIT, hardening, XDP, tc, toolchain, ...).
		url = "https://github.com/cilium/cilium",
		sparse = "/Documentation/reference-guides/bpf",
		marker = "Documentation/reference-guides/bpf",
		browse = "/Documentation/reference-guides/bpf",
		exts = "-e rst",
		prompt = "eBPF (Cilium Reference)> ",
	},
	lld = {
		url = "https://github.com/llvm/llvm-project",
		sparse = "/lld/docs",
		marker = "lld/docs",
		browse = "/lld/docs",
		exts = "-e rst -e md",
		prompt = "lld (LLVM linker)> ",
	},
	lldb = {
		url = "https://github.com/llvm/llvm-project",
		sparse = "/lldb/docs",
		marker = "lldb/docs",
		browse = "/lldb/docs",
		exts = "-e rst -e md -e txt",
		prompt = "lldb> ",
	},
	macho = {
		-- The Mach-O format definition: XNU's own mach-o headers.
		url = "https://github.com/apple-oss-distributions/xnu",
		sparse = "/EXTERNAL_HEADERS/mach-o",
		marker = "EXTERNAL_HEADERS/mach-o",
		browse = "/EXTERNAL_HEADERS/mach-o",
		exts = "-e h",
		prompt = "Mach-O> ",
	},
	winsdk = {
		url = "https://github.com/MicrosoftDocs/sdk-api",
		sparse = "/sdk-api-src",
		marker = "sdk-api-src",
		browse = "/sdk-api-src",
		exts = "-e md",
		prompt = "Win32 API> ",
		-- winsdk_index.py: menu.tsv (page titles by area, core areas first) and
		-- symbols.tsv (VirtualAlloc, IFileDialog::Show ...) from the front matter
		symbols = "winsdk_index.py",
		menu = "menu.tsv",
		site = "https://learn.microsoft.com",
		site_map = { ["/windows/win32/api/"] = "sdk-api-src/content/", ["/windows/desktop/api/"] = "sdk-api-src/content/" },
	},
	windriver = {
		url = "https://github.com/MicrosoftDocs/windows-driver-docs",
		sparse = "/windows-driver-docs-pr",
		marker = "windows-driver-docs-pr",
		browse = "/windows-driver-docs-pr",
		exts = "-e md",
		prompt = "Windows Driver> ",
		site = "https://learn.microsoft.com",
		site_map = { ["/windows-hardware/drivers/"] = "windows-driver-docs-pr/" },
	},
	-- The WDK DDI reference (every function, structure, callback, IOCTL of
	-- the kernel/driver headers), one markdown page per item; its front
	-- matter UIDs are the symbol index (Resources/tools/wdk_ddi_symbols.py).
	wdkddi = {
		url = "https://github.com/MicrosoftDocs/windows-driver-docs-ddi",
		sparse = "/wdk-ddi-src",
		marker = "wdk-ddi-src",
		browse = "/wdk-ddi-src/content",
		exts = "-e md",
		prompt = "WDK DDI> ",
		symbols = "wdk_ddi_symbols.py",
		site = "https://learn.microsoft.com",
		site_map = { ["/windows-hardware/drivers/ddi/"] = "wdk-ddi-src/content/" },
	},
}

-- A set whose browsed files are all code (its `exts` name no prose format):
-- :DocsGrep scoped to it searches those files (grep_code_docs).
M._note_code_docs = function(name, spec)
	local exts = spec and spec.exts
	if exts then
		local prose = false
		for e in exts:gmatch("%-e%s+([%w]+)") do
			if ({ md = 1, rst = 1, txt = 1, adoc = 1, html = 1, htm = 1, xml = 1, markdown = 1, texi = 1, org = 1 })[e] then
				prose = true
			end
		end
		if not prose then
			M._code_doc_sets = M._code_doc_sets or {}
			M._code_doc_sets[name] = true
		end
	end
end
M._note_code_docs("sqlite", { exts = "-e h" }) -- pick_sqlite: the sqlite.h.in header

-- A clone whose page paths are its API index (spec.symbols = a tool in
-- Resources/tools that writes <clone>/symbols.tsv, read by :DocsSymbol): build
-- it in the background when it is missing or older than the checkout.
M._clone_symbols = function(spec, d)
	if not spec.symbols or vim.fn.filereadable(tools_src .. "/" .. spec.symbols) ~= 1 then
		return
	end
	local symf = d .. "/" .. (spec.menu or "symbols.tsv")
	local head = math.max(vim.fn.getftime(d .. "/.git/index"), vim.fn.getftime(d .. "/.git/HEAD"))
	if vim.fn.filereadable(symf) == 1 and vim.fn.getftime(symf) >= head then
		return
	end
	pcall(vim.system, { "python3", tools_src .. "/" .. spec.symbols, d }, { text = true, timeout = 120000 })
end
-- A clone's picker: its generated menu (spec.menu, "display<TAB>path" rows
-- written by the spec.symbols tool: titled, grouped, core areas first) when
-- it is there, else the files under spec.browse.
-- A row's path is relative to the clone, or absolute (a page of another
-- clone: the PE menu lists winnt.h's IMAGE_* pages from the Win32 API clone);
-- "@file" opens the sub-menu in that file beside the menu.
M._pick_clone = function(spec, d, file, prompt)
	local menu = (file or spec.menu) and (d .. "/" .. (file or spec.menu))
	if not (menu and vim.fn.filereadable(menu) == 1) then
		return pick_files(d .. spec.browse, spec.exts, spec.prompt)
	end
	local function path_of(row)
		local rel = row and row:match("\t(.+)$")
		return rel and (rel:sub(1, 1) == "/" and rel or (d .. "/" .. rel)), rel
	end
	last_picker = function()
		M._pick_clone(spec, d, file, prompt)
	end
	docs_fzf_exec("cat " .. shq(menu), {
		prompt = prompt or spec.prompt,
		fzf_opts = { ["--delimiter"] = "\t", ["--with-nth"] = "1", ["--no-multi"] = true, ["--tiebreak"] = "index" },
		previewer = M._previewer_spec(function(row)
			local p, rel = path_of(row)
			return { path = (rel and rel:sub(1, 1) ~= "@") and p or "", listed = true, lnum = 1 }
		end),
		actions = { ["default"] = function(sel)
			local p, rel = path_of(sel and sel[1])
			if rel and rel:sub(1, 1) == "@" then
				return M._pick_clone(spec, d, rel:sub(2), (spec.prompt or "> "):gsub(">%s*$", "") .. " / other> ")
			elseif p then
				open_file(p)
			end
		end },
	})
end
local function make_simple(name, spec)
	M._note_code_docs(name, spec)
	if spec.mkdocs then
		M._mkdocs_roots[data_root .. "/" .. name .. "/master"] = true
		M._mkdocs_roots[frozen_root .. "/" .. name .. "/master"] = true
	end
	if spec.site then
		M._clone_sites = M._clone_sites or {}
		M._clone_sites[name] = { site = spec.site, map = spec.site_map or {} }
	end
	return function()
		-- Frozen copy first (a bare clone browses it), then the local cache: an
		-- already-present doc set browses without git (offline, or git missing).
		local found = resolve_docs(name .. "/master", spec.marker)
		if found then
			M._clone_symbols(spec, found)
			return M._pick_clone(spec, found)
		end
		local dir = data_root .. "/" .. name .. "/master" -- fetches go to the cache
		if not have("git") then
			return M.notify("git not found (needed to fetch " .. name .. " docs)", vim.log.levels.WARN)
		end
		ensure_repo(dir, spec.url, spec.sparse, spec.marker, function(d)
			M._clone_symbols(spec, d)
			M._pick_clone(spec, d)
		end)
	end
end

-- ── versioned providers: pick a release tag, then docs or source at it ────
-- Same shape as the kernel provider. The only thing cached eagerly is the TAG
-- INDEX, a text file of release tags; no version's docs or source is fetched
-- until it is chosen, and once fetched it is never re-fetched (a tag does not
-- move, which is also why `Update all cached docs` skips pulling them). That
-- command deletes the index, so the next open picks up releases made since.
-- List a project's release tags, newest first. `spec` carries the per-project
-- tag shape because the 40+ projects wired through here do NOT agree on one:
--   spec.tagre  - the ERE fed to `grep -oE` to pull tags out of `ls-remote`.
--                 Defaults to the plain "vN.N[.N]" form. Anchor it with `$` so
--                 -rc/-alpha/-beta suffixes are dropped. Examples: LLVM
--                 'llvmorg-[0-9]+\.[0-9]+\.[0-9]+$', SDL 'release-[0-9.]+$',
--                 Frida bare '[0-9]+\.[0-9]+\.[0-9]+$', GDB 'gdb-[0-9.]+-release$'.
--   spec.minmajor - only applied to the DEFAULT numeric pattern (a custom tagre
--                 is already its own filter), so an old v1/v2 major is dropped.
--   spec.diskpat - Lua pattern that recognises an already-downloaded version dir
--                 for the offline/no-network fallback. Defaults to "^v?%d"; set
--                 it for non-v tag shapes (e.g. "^llvmorg%-%d", "^release%-%d").
-- The tag INDEX (a text file of tags) is the only thing cached eagerly; no
-- version's docs/source is fetched until chosen, and a tag never moves.
-- Prefix-insensitive version sort (newest first): pull the numeric components
-- out of a tag and compare them, so a bare "6.1.10616" ranks above a
-- "v5.0.7648-stable" that plain `sort -Vr` floats to the top because 'v' > '6'.
-- Opt-in (spec.vsort) so only the one provider that mixes bare and v-prefixed
-- tag shapes (Binary Ninja: v5 stable + v6 dev) is reordered.
-- A tag can be a nested ref ("stable/6.0.10601", Binary Ninja's current
-- naming). The version is one path segment on disk, so the slash is spelled
-- "~" there (never part of a tag name): ver_dir() for the directory, ver_ref()
-- back to the ref git checks out. Flat tags pass through both unchanged.
local function ver_dir(v)
	return (v:gsub("/", "~"))
end
local function ver_ref(d)
	return (d:gsub("~", "/"))
end
local function vkey(s)
	local nums = {}
	for n in s:gmatch("%d+") do nums[#nums + 1] = tonumber(n) end
	return nums
end
local function vsort_desc(list)
	table.sort(list, function(a, b)
		local ka, kb = vkey(a), vkey(b)
		for i = 1, math.max(#ka, #kb) do
			local x, y = ka[i] or -1, kb[i] or -1
			if x ~= y then return x > y end
		end
		return a > b
	end)
	return list
end

local function versioned_tags(name, url, spec, cb)
	spec = spec or {}
	local idx = data_root .. "/" .. name .. "/tags.txt"
	local diskpat = spec.diskpat or "^v?%d"
	local function done(list) return cb(spec.vsort and vsort_desc(list) or list) end
	-- Versions already fetched stay selectable even when the remote filter would
	-- exclude them now (an old major, or a tag deleted upstream): losing access
	-- to something already on disk is never the right answer.
	-- Dedup on a version's v-stripped key so an on-disk clone from an older naming
	-- ("v2.1.4") is not listed alongside the same release fetched under the current
	-- naming ("2.1.4") - which showed up as a duplicate in the picker.
	local function withdisk(list)
		local seen = {}
		local function key(v) return (v:gsub("^v", "")) end
		for _, v in ipairs(list) do
			seen[key(v)] = true
		end
		for _, d in ipairs(vim.fn.glob(data_root .. "/" .. name .. "/*", false, true)) do
			local v = ver_ref(vim.fs.basename(d)) -- "stable~6.0.10601" on disk is the ref "stable/6.0.10601"
			if not seen[key(v)] and vim.fn.isdirectory(d) == 1 and v:match(diskpat) then
				seen[key(v)] = true
				list[#list + 1] = v
			end
		end
		return list
	end
	-- spec.tags == false: the repo's tags are not the project's (a fork that
	-- carries upstream QEMU's v* tags, none of them with the fork code): only
	-- spec.heads (and what is on disk under them) is offered.
	if spec.tags == false then
		return done(withdisk({}))
	end
	if vim.fn.filereadable(idx) == 1 then
		return done(withdisk(vim.fn.readfile(idx)))
	end
	-- No index yet, but versions may already be downloaded. Offer those rather
	-- than demanding a network fetch: refusing to open content that is sitting
	-- on disk is the worst possible answer on a machine with no network.
	local ondisk = withdisk({})
	if #ondisk > 0 and not have("git") then
		return done(ondisk)
	end
	if not have("git") then
		return M.notify("git not found (needed to list " .. name .. " versions)", vim.log.levels.WARN)
	end
	if not mkdir(vim.fs.dirname(idx)) then
		return
	end
	M.notify("Fetching " .. name .. " versions …")
	-- The tag name is everything after "refs/tags/" (a nested name like
	-- "stable/6.0.10601" stays whole: cutting at the last slash handed back a ref
	-- that does not exist) and is matched WHOLE against ^(tagre)$, so the printed
	-- string IS the exact git ref (a prefix like "llvmorg-"/"edk2-stable" stays
	-- attached too). tagre carries no anchors of its own.
	local tagre = spec.tagre or "v[0-9]+\\.[0-9]+(\\.[0-9]+)?"
	-- The awk major test only makes sense for the default numeric form; a custom
	-- tagre is already the filter (its major may sit behind a prefix like
	-- "llvmorg-"), so applying the awk there would wrongly drop everything.
	local awkf = ""
	if not spec.tagre and spec.minmajor then
		awkf = " | awk -F. '{ m = $1; sub(/^v/, \"\", m); if (m + 0 >= " .. spec.minmajor .. ") print }'"
	end
	local cmd = "git ls-remote --tags --refs " .. shq(url)
		.. " | sed 's#.*refs/tags/##'"
		.. " | grep -E " .. shq("^(" .. tagre .. ")$")
		.. awkf
		.. " | sort -Vr"
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 30000 }, function(res)
		local list = vim.split(res.stdout or "", "\n", { trimempty = true })
		vim.schedule(function()
			if #list == 0 then
				return M.notify("Could not list " .. name .. " versions:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
			vim.fn.writefile(list, idx)
			vim.fn.writefile({ cmd }, (idx:gsub("%.txt$", ".cmd"))) -- :DocsUpdate re-runs it (refresh_tags)
			done(withdisk(list))
		end)
	end)
end

-- Version picker → { Browse Documentation, Explore source }, both at the chosen
-- tag. `spec` extends the `simple` shape:
--   spec.url      - the repo the DOCS come from (sparse-checkout at the tag).
--   spec.src_url  - the repo `Explore source` / `:Src` clones. Defaults to
--                   spec.url; set it where docs and source live in different
--                   repos (SDL docs = sdlwiki, source = libsdl-org/SDL).
--   spec.tagre / spec.diskpat / spec.minmajor - the tag shape (see versioned_tags).
--   spec.docs_mode - how docs at the tag are produced: nil/"intree" = sparse
--                    clone of spec.url at the tag; "doxygen" = regenerate the
--                    doxygen set from the source at the tag; "none" = source only.
--   spec.submodules - recurse git submodules when exploring source (AFL++/LibAFL).
--   spec.excl     - extra ctags excludes passed to config.src.open.
--   spec.heads    - branch names listed ahead of the tags ({ "dev" }): a branch
--                   checks out and clones exactly like a tag, so a project whose
--                   newest work is only on a branch still gets it in the picker.
-- What a downloaded version of `name` offers: "ready" when it opens with no
-- download or build (a site provider's built site; another provider's docs
-- tree, its spec.marker, checked out), "partial" when something is on disk
-- but not that (a Source API only, a half-built site.new), nil when nothing.
M._version_state = function(name, v, spec)
	local rel = name .. "/" .. ver_dir(v)
	local dir
	for _, r in ipairs({ data_root, frozen_root }) do
		if vim.fn.isdirectory(r .. "/" .. rel) == 1 then
			dir = r .. "/" .. rel
			break
		end
	end
	if not dir then
		return nil
	end
	if M._sites and M._sites[name] then
		return vim.fn.filereadable(dir .. "/site/index.tsv") == 1 and "ready" or "partial"
	end
	local marker = spec and spec.marker
	if not marker or marker == "" or vim.uv.fs_stat(dir .. "/" .. marker) then
		return "ready"
	end
	return "partial"
end

-- Whether the current (unversioned) docs of provider `name` have a symbol
-- index: a symbols.tsv in any of its :DocsGrep scopes (a frozen set's, a
-- clone's, a built site's).
M._latest_has_symbols = function(name)
	local scopes = M._set_scopes and M._set_scopes(name) or {}
	for _, sc in ipairs(scopes) do
		for _, f in ipairs({ sc .. "/symbols.tsv", sc .. "/site/symbols.tsv" }) do
			if vim.fn.filereadable(f) == 1 then
				return true
			end
		end
	end
	return false
end
local function make_versioned(name, spec)
	M._note_code_docs(name, spec)
	local src_url = spec.src_url or spec.url
	local function menu(version)
		local choices = { "Browse Documentation", "Explore source" }
		if spec.docs_mode == "none" then
			choices = { "Explore source" }
		elseif spec.docs_mode == "latest" then
			-- the docs are not per release (a wiki, a website): say so, rather
			-- than implying the chosen tag's docs (SDL's wiki is always master)
			choices[1] = "Browse Documentation (current; not versioned, only the source is at " .. version .. ")"
			-- the same search rows as a site version's flat menu, over the
			-- current docs (their set: :DocsGrep / :DocsSymbol <key>)
			choices = { choices[1] }
			if M._latest_has_symbols(name) then
				choices[#choices + 1] = "API index (every documented name)"
			end
			choices[#choices + 1] = "Search these docs"
			choices[#choices + 1] = "Explore source"
		end
		-- spec.extra_menu: more rows at this version ({ label, run(version) }),
		-- e.g. LibAFL's frozen API reference.
		-- A project with a published build per version (M._sites) gets the
		-- build's rows right here: one menu, not "Browse Documentation" opening
		-- a second menu that repeats it.
		local site_rows = M._sites[name] and spec.docs_mode ~= "none" and spec.docs_mode ~= "latest"
		if site_rows then
			choices = { "Browse documentation", "API index (every documented name)", "Search this version", "Raw docs/ tree at this tag", "Explore source" }
		end
		for _, x in ipairs(spec.extra_menu or {}) do
			table.insert(choices, site_rows and 4 + (#choices - 5) or #choices, x.label)
		end
		docs_fzf_exec(choices, {
			prompt = version .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if not (sel and sel[1]) then
						return
					end
					if sel[1] == "Explore source" then
						return require("config.src").open(
							name .. "/" .. ver_dir(version), src_url, nil, spec.excl, version, spec.submodules, spec.src_sparse)
					end
					for _, x in ipairs(spec.extra_menu or {}) do
						if sel[1] == x.label then
							return x.run(version, spec)
						end
					end
					if spec.docs_mode == "latest" and sel[1] == "Search these docs" then
						return pcall(vim.cmd, "DocsGrep " .. name)
					elseif spec.docs_mode == "latest" and sel[1]:match("^API index") then
						return M.symbols(name)
					end
					-- docs_mode "latest": docs live in a separate repo not tagged
					-- per release (wiki/website/book) or generated from headers, so
					-- only the SOURCE is versioned; docs open at their tip.
					if spec.docs_mode == "latest" and spec.docs_fn then
						return spec.docs_fn()
					end
					local dir = data_root .. "/" .. name .. "/" .. ver_dir(version)
					-- spec.book_tree: list the tree as M._pick_book_tree does (an
					-- mdBook in SUMMARY order, then the other docs), not by path.
					local function browse(d)
						-- a version's symbol index from its own files (spec.symbols)
						M._clone_symbols(spec, d)
						if spec.book_tree then
							return M._pick_book_tree(d .. spec.browse, spec.book_tree, spec.prompt)
						end
						pick_files(d .. spec.browse, spec.exts, spec.prompt)
					end
					local function from_source()
						if M._have_marker(dir, spec.marker) then
							return browse(dir)
						end
						ensure_repo(dir, spec.url, spec.sparse, spec.marker, browse, version)
					end
					-- A project with a published build per version (M._sites)
					-- is read from that; a version with none (QEMU before 10.0)
					-- falls back to its own sources at the tag.
					if site_rows then
						local s = sel[1]
						if s == "Raw docs/ tree at this tag" then
							return from_source()
						end
						-- "Search this version" searches what is on disk (the
						-- version's raw docs tree, its Source API) when no site is
						-- built: a search must never start a build.
						if s == "Search this version" and vim.fn.filereadable(M._site_dir(name, version) .. "/index.tsv") ~= 1 then
							if vim.fn.isdirectory(dir) ~= 1 then
								return M.notify("Docs: nothing of " .. (spec.label or name) .. " " .. version
									.. " is on disk to search; Browse documentation builds it", vim.log.levels.INFO)
							end
							return docs_grep({ scope = dir })
						end
						return M._ensure_site(name, version, function(site, why)
							if why == "declined" then
								return
							end
							if not site then
								-- no published build for this version (QEMU before 10.0)
								if s == "Search this version" then
									return docs_grep({ scope = dir })
								elseif s:match("^API index") then
									return M.notify("Docs: no published " .. name .. " " .. version .. " build, so no API index; Browse documentation reads the docs at the tag", vim.log.levels.WARN)
								end
								return from_source()
							end
							if s == "Browse documentation" then
								return M._site_browse(name, version, site)
							elseif s == "Search this version" then
								return docs_grep({ scope = site })
							end
							local saved = vim.b.docs_dir
							vim.b.docs_dir = site
							M.symbols()
							vim.b.docs_dir = saved
						end)
					end
					from_source()
				end,
			},
		})
	end
	return function()
		-- No git gate here: versioned_tags needs git only when it must FETCH the
		-- index, and a version already on disk browses with no git at all.
		versioned_tags(name, src_url, spec, function(list)
			if spec.heads then
				local all = {}
				for _, h in ipairs(spec.heads) do all[#all + 1] = h end
				for _, v in ipairs(list) do all[#all + 1] = v end
				list = all
			end
			-- A downloaded branch (QEMU's `master` site) is not a tag, so
			-- versioned_tags' disk scan, which matches tag names, never
			-- offered it: list every downloaded non-tag version first. And mark
			-- what is on disk ("v11.1.4 ✓"), so a reader can tell the versions
			-- that open at once from the hundred that would be fetched.
			local seen, rows = {}, {}
			for _, v in ipairs(list) do
				seen[(v:gsub("^v", ""))] = true
			end
			local front = {}
			for _, d in ipairs(vim.fn.glob(data_root .. "/" .. name .. "/*", false, true)) do
				local v = ver_ref(vim.fs.basename(d))
				if vim.fn.isdirectory(d) == 1 and not seen[(v:gsub("^v", ""))] and not v:match("^%.") then
					seen[(v:gsub("^v", ""))] = true
					front[#front + 1] = v
				end
			end
			table.sort(front)
			list = vim.list_extend(front, list)
			-- ✓ = opens now, with no download or build (a site provider: its
			-- site is built; any other: its docs tree is checked out); ◌ = on
			-- disk but not that (QEMU v10.2.4 holds only its Source API). The
			-- mark sits in a second, unmatched field, so it changes neither
			-- what `11.1` matches nor which row wins.
			local any = false
			for i, v in ipairs(list) do
				local st = M._version_state(name, v, spec)
				any = any or st ~= nil
				rows[i] = v .. "\t" .. (st == "ready" and "✓" or st == "partial" and "◌" or "")
			end
			-- spec.top_rows: sets of the project that have no version (QEMU
			-- Internals, python-qemu-qmp), above the versions
			local top = {}
			for i, x in ipairs(spec.top_rows or {}) do
				top[x.label] = x.run
				table.insert(rows, i, x.label .. "\t")
			end
			docs_fzf_exec(rows, {
				prompt = (spec.label or name) .. " version> ",
				fzf_opts = {
					["--no-multi"] = true, ["--delimiter"] = "\t", ["--nth"] = "1", ["--tabstop"] = "2",
					["--header"] = any and "✓ opens now  ◌ on disk, needs a build  ctrl-g: back" or nil,
				},
				actions = {
					["default"] = function(sel)
						if sel and sel[1] then
							local v = sel[1]:match("^[^\t]+")
							if top[v] then
								return top[v]()
							end
							menu(v)
						end
					end,
				},
			})
		end)
	end
end

-- Build a versioned provider AND register its picker under `name` so that `:V`
-- inside one of its doc buffers re-opens it. Use this in the provider registry in
-- place of make_versioned wherever `:V` should work. `name` must equal the first
-- path segment of the doc dir (what gs_source / version_repick read).
local function register_versioned(name, spec)
	local f = make_versioned(name, spec)
	VERSIONED_PICK[name] = f
	return f
end

-- Build a versioned spec from a `simple` entry (url/sparse/marker/browse/exts/
-- prompt reused as the in-tree docs + source repo) plus a tag pattern and any
-- overrides (label, diskpat, src_url, docs_mode, submodules, excl).
local function vspec(base, tagre, extra)
	local s = {
		url = base.url, sparse = base.sparse, marker = base.marker,
		browse = base.browse, exts = base.exts, prompt = base.prompt, tagre = tagre,
	}
	for k, v in pairs(extra or {}) do s[k] = v end
	return s
end

-- Source-only provider (no doc set): open the repo's source directly at its
-- default branch. Used for the branch-tracked AFL++ submodules (libnyx, packer,
-- coresight-trace, …) that publish no release tags to version.
local function src_only(name, url)
	return function()
		require("config.src").open(name .. "/src", url, nil, nil, nil, false)
	end
end

-- Some projects keep their real docs in a GitHub *wiki* (a flat separate repo,
-- <repo>.wiki.git) where sparse-checkout-by-path doesn't help: shallow-clone it whole.
local function make_wiki(name, url, prompt)
	return function()
		if not (have("git") and have("fd")) then
			return M.notify("git and fd are needed for " .. name, vim.log.levels.WARN)
		end
		local dir = data_root .. "/" .. name .. "/wiki"
		local function browse()
			-- .mediawiki: GitHub wikis keep pages in either syntax (EDK II: 190
			-- of its 370 pages); the viewer converts them (M._conv_from).
			pick_files(dir, "-e md -e rst -e org -e txt -e mediawiki", prompt)
		end
		if #vim.fn.glob(dir .. "/*.md", false, true) > 0 then
			return browse()
		end
		mkdir(vim.fs.dirname(dir))
		M.notify("Cloning " .. name .. " wiki … (first time)")
		-- Clone into <dir>.tmp and rename, so an interrupted clone never leaves
		-- a partial dir that makes every retry fail with "already exists".
		local tmp = dir .. ".tmp"
		vim.fn.delete(tmp, "rf")
		-- rm -rf the destination too: without it `mv` nests the new clone
		-- inside a leftover directory and every retry then fails.
		vim.system(
			{ "sh", "-c", 'rm -rf "$3" && git clone --depth=1 "$1" "$2" && mv "$2" "$3"', "wiki", url, tmp, dir },
			{ text = true, timeout = 120000 },
			function(res)
			vim.schedule(function()
				if #vim.fn.glob(dir .. "/*.md", false, true) > 0 then
					browse()
				else
					M.notify(name .. " wiki clone failed:\n" .. (res.stderr or ""):sub(1, 200), vim.log.levels.ERROR)
				end
			end)
		end)
	end
end

-- gs from a docs buffer: explore that project's full source (config.src) in
-- the same split the docs occupy; `:q` on the source restores the doc there.
-- Non-`simple` providers whose docs still have a real upstream source repo, so
-- gs works from them too (doxygen libs, sqlite, rust, ghidra, the bap wiki).
local SRC_URLS = {
	-- Bochs docs are the frozen web manuals; "explore source" means the emulator.
	["bochs-docs"] = "https://github.com/bochs-emu/Bochs",
	systemd = "https://github.com/systemd/systemd",
	lkl = "https://github.com/lkl/linux",
	libnyx = "https://github.com/nyx-fuzz/libnyx",
	["nyx-packer"] = "https://github.com/nyx-fuzz/packer",
	["qemu-libafl-bridge"] = "https://github.com/AFLplusplus/qemu-libafl-bridge",
	["coresight-trace"] = "https://github.com/AFLplusplus/coresight-trace",
	["grammar-mutator"] = "https://github.com/AFLplusplus/Grammar-Mutator",
	["kvm-nyx"] = "https://github.com/nyx-fuzz/KVM-Nyx",
	libdrgn = "https://github.com/osandov/drgn",
	sfml = "https://github.com/SFML/SFML",
	sqlite = "https://github.com/sqlite/sqlite",
	rust = "https://github.com/rust-lang/rust",
	bap = "https://github.com/BinaryAnalysisPlatform/bap",
	ghidra = "https://github.com/NationalSecurityAgency/ghidra",
	-- gs from a frozen glibc manual page explores glibc source (master; the
	-- glibc provider's own menu is where a specific release is chosen).
	glibc = "https://sourceware.org/git/glibc.git", -- the GitHub mirror stopped at 2.42
	podman = "https://github.com/containers/podman",
	cryptocoding = "https://github.com/veorq/cryptocoding",
	-- gs from a Collections reference page (latest site) explores ansible-core
	-- master; a specific release is chosen in the Ansible version menu.
	["ansible-collections"] = "https://github.com/ansible/ansible",
}
-- Providers whose useful source is a different repo than their doc set: aya's
-- docs are the book, but "explore the source" means the crate itself.
local GS_OVERRIDE = {
	["binja-user-docs"] = "https://github.com/Vector35/binaryninja-api",
	["binja-dev-docs"] = "https://github.com/Vector35/binaryninja-api",
}
-- Providers whose docs are latest-only (a separate untagged wiki/website/book or
-- doxygen-from-headers) but whose SOURCE is versioned: :Src from the docs cannot
-- know which release you want, so it points you at the version picker instead.
local SRC_WARN = {
	["styx-docs"] = true, -- external docs; gs points to :V -> Explore source
	["rizin-book"] = true, -- The Rizin Handbook (book.rizin.re); source is versioned
	-- Sphinx autodoc sites frozen from their built HTML (raw in-tree RST is
	-- unrenderable); source stays versioned via :V -> Explore source.
	["pwntools-docs"] = true, ["lief-docs"] = true, ["qbdi-docs"] = true,
	["qbindiff-docs"] = true, ["drgn-docs"] = true,
	["triton-docs"] = true, ["angr-docs"] = true,
	["angr-cle-docs"] = true, ["angr-archinfo-docs"] = true, ["angr-pyvex-docs"] = true, ["angr-claripy-docs"] = true,
	["dynamorio-docs"] = true,
	sdl2 = true, sdl3 = true, frida = true, aya = true,
	bap = true, libdrgn = true, sfml = true,
}
-- Providers browsed per release tag: gs must resolve the source to the SAME tag
-- as the docs being read. The kernel keeps its own branch below because it also
-- carries ctags excludes.
-- LibAFL has ~28 crates (many tiny utility crates); the book's Crate List names
-- only the handful a fuzzer author works with. :Src sparse-checks-out exactly
-- those, plus /fuzzers so every example fuzzer is browsable (crates.html).
local LIBAFL_SRC_SPARSE = table.concat({
	"/crates/libafl", "/crates/libafl_bolts", "/crates/libafl_sugar",
	"/crates/libafl_derive", "/crates/libafl_targets", "/crates/libafl_cc",
	"/crates/libafl_frida", "/crates/libafl_qemu", "/crates/libafl_nyx",
	-- libafl_concolic is gone (removed before 0.16); trait Named and Error live
	-- in libafl_core now, the tuple helpers in tuple_list_ex.
	"/crates/libafl_core", "/crates/libafl_libfuzzer", "/crates/ll_mp",
	"/crates/shmem_providers", "/crates/libafl_asan", "/crates/tuple_list_ex", "/fuzzers",
}, " ")
local VERSIONED = {
	qemu = { url = "https://github.com/qemu/qemu" },
	-- Docs are per ACK branch, so the source must be too. The branch name is the
	-- directory name (android14-5.15), which is also the git branch to check out.
	["android-kernel"] = { url = "https://github.com/aosp-mirror/kernel_common", excl = KERNEL_EXCLUDE },
	-- Batch of source==docs (in-tree) projects converted to versioned providers:
	-- gs_source resolves :Src to the SAME tag as the docs being read.
	llvm = { url = simple.llvm.url },
	xen = { url = simple.xen.url },
	qbdi = { url = simple.qbdi.url },
	capstone = { url = simple.capstone.url },
	rizin = { url = simple.rizin.url },
	lief = { url = simple.lief.url },
	volatility = { url = simple.volatility.url },
	unicorn = { url = simple.unicorn.url },
	keystone = { url = simple.keystone.url },
	uefi = { url = simple.uefi.url },
	uboot = { url = simple.uboot.url },
	-- AFL++ vendors qemuafl/unicornafl/QEMU-Nyx/libnyx/packer/qemu-libafl-bridge/
	-- coresight-trace/grammar_mutator as git submodules; recurse so :Src carries
	-- their source (and in-tree docs) too.
	aflpp = { url = simple.aflpp.url, submodules = true },
	bcc = { url = simple.bcc.url },
	libbpf = { url = simple.libbpf.url },
	bpftrace = { url = simple.bpftrace.url },
	drgn = { url = simple.drgn.url },
	triton = { url = simple.triton.url },
	angr = { url = simple.angr.url },
	binja = { url = simple.binja.url },
	pyelftools = { url = simple.pyelftools.url },
	qbindiff = { url = simple.qbindiff.url },
	qiling = { url = simple.qiling.url },
	pwntools = { url = simple.pwntools.url },
	coreboot = { url = simple.coreboot.url },
	ns3 = { url = "https://github.com/nsnam/ns-3-dev-git" },
	-- Docs come from ansible-documentation; the source at the same branch is ansible-core.
	ansible = { url = "https://github.com/ansible/ansible" },
	codeql = { url = simple.codeql.url },
	lldb = { url = simple.lldb.url },
	dynamorio = { url = simple.dynamorio.url },
	libafl = { url = simple.libafl.url, submodules = true, src_sparse = LIBAFL_SRC_SPARSE },
}
-- Books whose companion source is a real upstream repo worth exploring. Every
-- book's docs cache lives under docs/books/<key>/<slug>, so the shared "books"
-- path segment can't identify the repo; key on the slug instead.
local BOOK_SRC = {
	-- (none at the moment; e.g. ["xv6-x86"] = "https://github.com/mit-pdos/xv6-public")
}
-- The source trees (directories under stdpath("data")/src) that an entry's
-- "Explore source" / gs / :Src opens: the tree is named after the entry's key
-- (one directory per version under it), with these exceptions: the kernel's
-- trees are linux/<tag>; kAFL's menu opens one tree per repo (kafl,
-- kafl-fuzzer, ...: every versioned "kafl-*"); pydoc's packages and
-- LKL's tree live elsewhere (site-packages, the docs clone). {} when the entry
-- has no source to explore. (For the sweep, so it does not keep its own copy.)
M._src_names = function(key)
	local OTHER = { kernel = { "linux" }, pydoc = {}, lkl = {} }
	if OTHER[key] then
		return vim.deepcopy(OTHER[key])
	end
	local SELF = { styx = true, ns3 = true, ansible = true, glibc = true, ghidra = true, gdb = true, cmake = true,
		python = true, conan = true, ["android-kernel"] = true }
	local out = {}
	if SELF[key] or VERSIONED_PICK[key] or VERSIONED[key] or simple[key] or SRC_URLS[key] or GS_OVERRIDE[key] then
		out[1] = key
	end
	if key == "kafl" then
		for n in pairs(VERSIONED_PICK) do
			if n:sub(1, 5) == "kafl-" then
				out[#out + 1] = n
			end
		end
	end
	table.sort(out)
	return out
end

gs_source = function(dir)
	if not dir then
		return
	end
	local srcname, url, excl, ref, gs_sub, gs_sparse
	-- First path segment under the docs cache is the provider name (simple
	-- providers live at <name>/master, others at <name>/… or <name>/<ver>).
	local name = dir:match("/docs/([^/]+)")
	if name and SRC_WARN[name] then
		return M.notify(
			"Source for " .. name .. " is versioned; open it with :V then \"Explore source\".",
			vim.log.levels.INFO)
	end
	if name == "books" then
		-- Books share the "books" segment; resolve the per-book repo by slug.
		local slug = dir:match("/docs/books/[^/]+/([^/]+)")
		if slug and BOOK_SRC[slug] then
			srcname, url = slug, BOOK_SRC[slug]
		end
	elseif name and GS_OVERRIDE[name] then
		srcname, url = name, GS_OVERRIDE[name]
	elseif name and VERSIONED[name] then
		-- Must precede the `simple` branch: qemu is still in `simple` (the spec is
		-- reused) and would otherwise resolve to a master clone while the reader
		-- is in a versioned doc tree.
		local ver = dir:match("/docs/" .. name .. "/([^/]+)")
		srcname = name .. (ver and ("/" .. ver) or "")
		url, excl, ref, gs_sub = VERSIONED[name].url, VERSIONED[name].excl, ver and ver_ref(ver), VERSIONED[name].submodules
		gs_sparse = VERSIONED[name].src_sparse
	elseif name and simple[name] then
		srcname, url = name, simple[name].url
	elseif name == "linux" then
		-- Kernel docs are already per-version (docs/linux/<tag>/Documentation),
		-- so the source has to be too: exploring v6.6 source while reading v6.1
		-- docs is worse than having no source, because nothing tells you they
		-- disagree. One tree per tag, checked out at that tag.
		local ver = dir:match("/docs/linux/([^/]+)")
		srcname, url, excl, ref = "linux/" .. (ver or "master"), repo, KERNEL_EXCLUDE, ver
	elseif name and SRC_URLS[name] then
		srcname, url = name, SRC_URLS[name]
	end
	if not url then
		return M.notify("Source explorer: no git source for this doc set", vim.log.levels.INFO)
	end
	local buf = vim.api.nvim_get_current_buf()
	local restore = {
		lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false),
		ft = vim.bo[buf].filetype,
		title = vim.api.nvim_buf_get_name(buf):match("([^/]+)$") or "doc",
		src = vim.b[buf].docs_src,
		line = vim.api.nvim_win_get_cursor(0)[1],
	}
	require("config.src").open(srcname, url, function()
		-- Back from the source: the page reopened from its stored file, so it
		-- has its links again (re-rendering the shown lines, links already
		-- lifted out, left a page where gd followed nothing), at the line the
		-- reader left. A page with no stored file is redrawn as it was.
		if restore.src and vim.fn.filereadable(restore.src) == 1 then
			pending_grep_jump = { lnum = restore.line, exact = true, path = restore.src }
			M._expire_jump(pending_grep_jump)
			if restore.src:find("/.webcache/", 1, true) then
				return M._page(restore.src, dir, restore.title)
			end
			return open_file(restore.src)
		end
		render_lines(restore.lines, restore.ft, dir, restore.title)
	end, excl, ref, gs_sub, gs_sparse)
end

-- ── doxygen providers: doxygen (XML) -> moxygen -> per-class/group Markdown ─
-- For libraries whose API lives in Doxygen-commented C/C++ headers (libdrgn,
-- SFML). Downloads a prebuilt doxygen binary on first use; moxygen (npm) turns
-- the XML into cross-linked per-class/per-group Markdown, browsed like the rest.
local tools_dir = data_root .. "/.tools"
-- Local book library (epub/pdf): the converted chapters are pre-built and
-- committed under Resources/docs/books, so they are read directly and a bare
-- clone browses them. ensure_book resolves them through resolve_docs, which
-- keeps a cache-built copy usable if one exists.

local function pick_doxygen(name, url, sparse, input, patterns)
	if not have("git") then
		return M.notify("git not found", vim.log.levels.WARN)
	end
	if vim.fn.executable("moxygen") == 0 then
		return M.notify("moxygen not found (run: npm install -g moxygen)", vim.log.levels.WARN)
	end
	local marker = sparse:gsub("^/", ""):gsub(" .*", "")
	ensure_repo(data_root .. "/" .. name .. "/master", url, sparse, marker, function(dir)
		local md = dir .. "/.dox"
		local function browse()
			pick_files(md, "-e md", name .. "> ")
		end
		if #vim.fn.glob(md .. "/*.md", false, true) > 0 then
			return browse()
		end
		M.notify("Building " .. name .. " API (doxygen + moxygen) … first time, ~1-2 min")
		vim.system(
			{ "sh", "-c", tool_script("dox_pipeline.sh"), "dox", dir .. input, md, tools_dir, patterns },
			-- cwd on the clone (never the nvim repo), so any stray relative
			-- output can only land in the throwaway cache, not the config repo.
			{ text = true, timeout = 300000, cwd = dir },
			function(res)
				vim.schedule(function()
					if #vim.fn.glob(md .. "/*.md", false, true) > 0 then
						browse()
					else
						M.notify("Doxygen build failed:\n" .. (res.stderr or ""):sub(1, 400), vim.log.levels.ERROR)
					end
				end)
			end
		)
	end)
end

-- ── man pages: reference at your fingertips while writing C ──────────────
-- Rendered with filetype=man, so Neovim highlights them AND `K` on any word
-- opens that word's man page (e.g. K over `read` on the open(2) page).
-- Web pages fetched over the network are the one slow interactive path (curl +
-- pandoc is seconds, and every open refetched it). `cache_key`, when given,
-- serves the previously rendered result from disk instantly and works offline;
-- `:Docs update` clears this cache so pages can be refreshed on demand.
local webcache_dir = data_root .. "/.webcache"
-- `set` names the provider for :DocsFile / :DocsGrep ("man 2", "pydoc",
-- "OCaml", ...): a cached page is registered under it (M._rendered_add), which
-- is how a page that has no stored file is listed, searched and reopened with
-- its own filetype.
render_shell = function(cmd, title, ft, cache_key, set, secs)
	render_seq = render_seq + 1
	local myseq = render_seq -- a later open supersedes this fetch's render
	ft = ft or "man"
	-- Locally generated pages (man, pydoc, texinfo) live in a `local/` subdir
	-- that :Docs update always clears, even offline; fetched web pages are only
	-- cleared after a successful update so they keep working offline.
	local cf = cache_key and M._render_cache(cache_key)
	if cf and vim.fn.filereadable(cf) == 1 and vim.fn.getfsize(cf) > 0 then
		M._rendered_add(cf, ft, title, cache_key, set)
		return M._page(cf, nil, title)
	end
	-- 60 s cap: an unreachable host otherwise hung the fetch for minutes.
	-- coreutils timeout signals the whole process group, so curl/pandoc die
	-- with the shell and stdout closes (vim.system's own timeout only killed
	-- the sh, and the callback waited until curl gave up, 70-140 s later).
	-- `secs` raises it for a converter that is slow on a big page (the GNU
	-- Make manual through the texinfo recipe: ~20 s of CPU, once).
	secs = secs or 60
	local argv = have("timeout") and { "timeout", tostring(secs), "sh", "-c", cmd } or { "sh", "-c", cmd }
	vim.system(argv, { text = true, timeout = (secs + 5) * 1000 }, function(res)
		vim.schedule(function()
			local out = vim.split(res.stdout or "", "\n")
			while #out > 0 and out[#out]:match("^%s*$") do
				out[#out] = nil
			end
			if #out == 0 then
				local err = res.stderr ~= "" and res.stderr or ("Nothing for " .. title)
				return M.notify(err, vim.log.levels.WARN)
			end
			-- Only cache a clean exit: a `timeout` kill (124) or a failing tool
			-- can still have written a partial page, and caching that would
			-- serve the truncation forever. pydoc exits 0 on a module it cannot
			-- find; that message is not a page either.
			local cached = false
			if cf and res.code == 0 and not out[1]:match("^No Python documentation found") then
				cached = pcall(function()
					mkdir(vim.fs.dirname(cf), true)
					vim.fn.writefile(out, cf)
				end)
			end
			if cached then
				M._rendered_add(cf, ft, title, cache_key, set)
			end
			if myseq ~= render_seq then
				return -- superseded by a later open; do not clobber the viewer
			end
			if cached then
				-- through the cache file, like every later open and the preview
				return M._page(cf, nil, title)
			end
			render_lines(out, ft, nil, title)
		end)
	end)
end

-- ── pages rendered on the fly: their registry and their indexes ──────────
-- Man pages, pydoc, binutils, NetBSD, GCC texinfo, OCaml, docs.rs crates,
-- Multiboot, GNU Make and Hoogle have no stored file: render_shell makes each
-- page when it is opened. Two things make them findable like every other doc:
--   * rendered.tsv beside the cache files (sha, ft, title, key, set): what a
--     cache file IS, so :DocsGrep names a hit and reopens it as man / text /
--     markdown, and :DocsFile lists it; cleared together with the cache;
--   * data_root/.flyidx/<set>.txt + .tsv: each provider's own index (apropos,
--     the module list, the tool list, a crate's items), one label per line in
--     the .txt (searched by :DocsGrep) and title, key, ft, command in the
--     .tsv (excluded from the grep, read to open the row). :DocsFile lists
--     every row, rendered or not, and opening a row renders it.
M._fly_dir = data_root .. "/.flyidx"
M._local_key = function(key)
	return key:match("^man:") or key:match("^pydoc:") or key:match("^nbsd:") or key:match("^gcc:")
end
M._render_cache = function(key)
	return webcache_dir .. (M._local_key(key) and "/local" or "") .. "/" .. vim.fn.sha256(key) .. ".txt"
end
M._rendered = function()
	local files = { webcache_dir .. "/rendered.tsv", webcache_dir .. "/local/rendered.tsv" }
	local stamp = ""
	for _, f in ipairs(files) do
		stamp = stamp .. vim.fn.getftime(f) .. ":" .. vim.fn.getfsize(f) .. ";"
	end
	local memo = M._rendered_memo
	if memo and memo.stamp == stamp then
		return memo.map
	end
	local map = {}
	for _, f in ipairs(files) do
		if vim.fn.filereadable(f) == 1 then
			local d = vim.fs.dirname(f)
			for _, ln in ipairs(vim.fn.readfile(f)) do
				local sha, ft, title, key, set = ln:match("^(%x+)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t?(.*)$")
				if sha then -- a later row (re-render) wins
					map[sha] = { ft = ft, title = title, key = key, set = set, path = d .. "/" .. sha .. ".txt" }
				end
			end
		end
	end
	M._rendered_memo = { stamp = stamp, map = map }
	return map
end
M._rendered_add = function(cf, ft, title, key, set)
	local sha = cf:match("(%x+)%.txt$")
	local m = sha and M._rendered()[sha]
	set = set or ""
	if not sha or (m and m.ft == ft and m.title == title and (set == "" or m.set == set)) then
		return
	end
	if set == "" and m then
		set = m.set -- a reopen by a path that does not know the set keeps it
	end
	local function clean(x)
		return (tostring(x or ""):gsub("[\t\n]", " "))
	end
	pcall(function()
		local fh = io.open(vim.fs.dirname(cf) .. "/rendered.tsv", "a")
		if fh then
			fh:write(table.concat({ sha, clean(ft), clean(title), clean(key), clean(set) }, "\t") .. "\n")
			fh:close()
		end
	end)
end
-- Render `lines` (made in Lua: Hoogle results, a crate overview's section)
-- as a cached page, so it is listed, searched and reopened like the rest.
M._render_cached = function(lines, ft, title, key, set)
	local cf = M._render_cache(key)
	local ok = pcall(function()
		mkdir(vim.fs.dirname(cf), true)
		vim.fn.writefile(lines, cf)
	end)
	if not ok then
		return render_lines(lines, ft, nil, title)
	end
	M._rendered_add(cf, ft, title, key, set)
	return M._page(cf, nil, title)
end
-- Open one index row { title, key, ft, cmd, set }: render_shell does the rest.
M._fly_open = function(row)
	-- a name of pydoc's name index: its module's page, at the name
	if row.key and row.key:match("^pydoc:[@.]") and M._pydoc_fly_open and M._pydoc_fly_open(row) then
		return
	end
	-- the recipe converter (M._web_render_cmd) gets the time a big page needs
	local secs = row.cmd and row.cmd:find("docsbuild.py", 1, true) and 300 or nil
	return render_shell(row.cmd, row.title, row.ft ~= "" and row.ft or nil, row.key, row.set or row.fly_set, secs)
end
-- Record a provider's index (rows: { label, title, key, ft, cmd }), rewritten
-- only when it changed.
M._fly_register = function(set, rows)
	if #rows == 0 then
		return
	end
	local slug = set:gsub("[^%w]+", "-")
	local labels, tsv = {}, {}
	for i, r in ipairs(rows) do
		local function c(x) return (tostring(x or ""):gsub("[\t\n]", " ")) end
		labels[i] = c(r.label or r.title)
		tsv[i] = table.concat({ c(r.title), c(r.key), c(r.ft), c(r.cmd), c(set) }, "\t")
	end
	local tf = M._fly_dir .. "/" .. slug .. ".tsv"
	if vim.fn.filereadable(tf) == 1 then
		local okr, old = pcall(vim.fn.readfile, tf)
		if okr and vim.deep_equal(old, tsv) then
			return
		end
	end
	pcall(function()
		mkdir(M._fly_dir, true)
		vim.fn.writefile(labels, M._fly_dir .. "/" .. slug .. ".txt")
		vim.fn.writefile(tsv, tf)
	end)
	M._fly_memo = nil
end
-- The rows of one index (by its .txt / .tsv basename), line for line.
M._fly_set_rows = function(slug)
	M._fly_memo = M._fly_memo or {}
	local tf = M._fly_dir .. "/" .. slug .. ".tsv"
	local stamp = vim.fn.getftime(tf)
	local hit = M._fly_memo[slug]
	if hit and hit.stamp == stamp then
		return hit.rows
	end
	local rows, labels = {}, {}
	local okl, l = pcall(vim.fn.readfile, M._fly_dir .. "/" .. slug .. ".txt")
	labels = okl and l or {}
	local okt, t = pcall(vim.fn.readfile, tf)
	for i, ln in ipairs(okt and t or {}) do
		local title, key, ft, cmd, set = ln:match("^([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t(.*)$")
		if title then
			rows[i] = { label = labels[i] or title, title = title, key = key, ft = ft, cmd = cmd, set = set }
		end
	end
	M._fly_memo[slug] = { stamp = stamp, rows = rows }
	return rows
end
-- Row builders shared by the providers' pickers and the generated indexes,
-- so a page opened either way has the same key (one cache file).
M._man_row = function(section, name, desc, set)
	return {
		label = name .. "(" .. section .. ")" .. (desc and desc ~= "" and (" - " .. desc) or ""),
		title = name .. "(" .. section .. ")", key = "man:" .. section .. ":" .. name, ft = "man",
		cmd = "MANWIDTH=90 man --nh --nj " .. section .. " " .. shq(name) .. " 2>/dev/null | col -bx",
		set = set or ("man " .. section),
	}
end
-- (a module of the first interpreter :DocsPython knows: lua/config/docs/pydoc.lua)
M._pydoc_row = function(mod)
	local py = M._pydoc_pythons()[1]
	local idx = py and M._pydoc_index(py.exe)
	return idx and M._pydoc_fly_row(py.exe, idx, mod) or nil
end
-- The indexes that need no network, (re)built when missing or a week old:
-- the apropos list of every man section, the importable Python modules, the
-- binutils tools, and NetBSD once its clone exists (ld / as / bash are man 1
-- rows; GCC, OCaml, the crates register their index when their picker opens).
M._fly_local = function()
	local rows = {}
	for sec = 1, 8 do
		rows["man " .. sec] = function()
			local out = {}
			if not have("apropos") then
				return out
			end
			local r = vim.system({ "sh", "-c", "apropos -s " .. sec .. " . 2>/dev/null | sort -u" }, { text = true, timeout = 20000 }):wait()
			for _, ln in ipairs(vim.split(r.stdout or "", "\n", { trimempty = true })) do
				local name, desc = ln:match("^(%S+) %b()%s+%-%s+(.*)$")
				if name then
					out[#out + 1] = M._man_row(sec, name, desc)
				end
			end
			return out
		end
	end
	-- every module of every distribution of each interpreter :DocsPython
	-- knows (lua/config/docs/pydoc.lua), and the standard library's
	rows["pydoc"] = function()
		if not have("python3") then
			return {}
		end
		return M._pydoc_index_rows()
	end
	rows["binutils"] = function()
		return vim.tbl_map(function(t)
			return M._man_row(1, t, nil, "binutils")
		end, M._BINUTILS)
	end
	for _, sec in ipairs({ "4", "9" }) do
		rows["NetBSD " .. sec] = function()
			local mandir = data_root .. "/netbsd/share/man/man" .. sec
			local out = {}
			if vim.fn.isdirectory(mandir) == 1 then
				for name, t in vim.fs.dir(mandir) do
					if t == "file" then
						out[#out + 1] = M._nbsd_row(sec, mandir .. "/" .. name)
					end
				end
				table.sort(out, function(a, b) return a.title < b.title end)
			end
			return out
		end
	end
	return rows
end
-- NetBSD documents most kernel functions on a page named after something else
-- (config_found, config_attach ... are all autoconf.9); the man dir's Makefile
-- lists those names as MLINKS ("MLINKS+=autoconf.9 config_found.9 \").
-- -> { { alias = "config_found.9", page = "autoconf.9" }, ... }
M._nbsd_mlinks = function(mandir)
	local ok, lines = pcall(vim.fn.readfile, mandir .. "/Makefile")
	if not ok then
		return {}
	end
	local out, inml = {}, false
	for _, l in ipairs(lines) do
		if l:match("^MLINKS%s*%+?=") then
			inml = true
			l = l:gsub("^MLINKS%s*%+?=", "")
		elseif not inml then
			goto continue
		end
		do
			local cont = l:match("\\%s*$") ~= nil
			local words = vim.split(vim.trim((l:gsub("\\%s*$", ""))), "%s+", { trimempty = true })
			for i = 1, #words - 1, 2 do
				if vim.fn.filereadable(mandir .. "/" .. words[i]) == 1 then
					out[#out + 1] = { alias = words[i + 1], page = words[i] }
				end
			end
			inml = cont
		end
		::continue::
	end
	return out
end
-- The NetBSD picker's rows: every page file, then every MLINKS alias as
-- "alias → page" (sorted together, so config_found sits by its name).
M._nbsd_entries = function(mandir)
	local rows, have_page = {}, {}
	for name, t in vim.fs.dir(mandir) do
		if t == "file" and name ~= "Makefile" then
			rows[#rows + 1] = name
			have_page[name] = true
		end
	end
	for _, m in ipairs(M._nbsd_mlinks(mandir)) do
		if not have_page[m.alias] then
			rows[#rows + 1] = m.alias .. " → " .. m.page
		end
	end
	table.sort(rows)
	return rows
end
M._nbsd_row = function(section, f)
	local name = vim.fs.basename(f)
	return {
		title = name, key = "nbsd:" .. section .. ":" .. name, ft = "man",
		cmd = "MANWIDTH=90 man --nh --nj -l " .. shq(f) .. " 2>/dev/null | col -bx", set = "NetBSD " .. section,
	}
end
-- A web page rendered on the fly goes through the recipes' own converter
-- (docsbuild.py page: the generator's prefilter, webextract, pandoc, the clean
-- pass and mdnorm, HTML cached and fetches throttled), so it reads like the
-- frozen sets: bare `curl | pandoc` left rustdoc's [§] permalinks, link titles
-- and "Expand description" in the crate pages, texinfo's navigation in GNU
-- Make / Multiboot. `rev` is part of the cache key, so pages cached by the
-- old pipeline are rendered again rather than served as they were.
M._web_rev = "#r2"
M._web_render_cmd = function(url, selector, opts)
	return "python3 " .. shq(tools_src .. "/docsbuild.py") .. " page " .. shq(url)
		.. " --selector " .. shq(selector) .. " --opts " .. shq(opts) .. " 2>/dev/null"
end
M._BINUTILS = { "readelf", "objdump", "nm", "strings", "objcopy", "addr2line", "size", "strip", "ar", "ranlib", "c++filt", "ld", "as" }
-- Rebuild the stale local indexes (cheap: one apropos per section, one
-- pkgutil walk; at most once a week, and never twice in a session).
M._fly_refresh = function()
	if M._fly_refreshed then
		return
	end
	M._fly_refreshed = true
	local week = 7 * 86400
	for set, gen in pairs(M._fly_local()) do
		local tf = M._fly_dir .. "/" .. set:gsub("[^%w]+", "-") .. ".tsv"
		local age = os.time() - vim.fn.getftime(tf)
		if vim.fn.filereadable(tf) ~= 1 or age > week or vim.fn.getfsize(tf) <= 0 then
			local ok, rows = pcall(gen)
			if ok and rows and #rows > 0 then
				M._fly_register(set, rows)
			end
		end
	end
	M._prerender_man()
end
-- The toolchain's man pages are rendered once, in the background, under the
-- man N picker's own key (M._man_row: one cache file per page, whichever
-- way it is opened), so their text is always searchable, not only after a
-- first open (a cleared cache is filled again on the next search).
M._TOOLCHAIN_MAN = {
	{ 1, "ld" }, { 1, "as" }, { 1, "objdump" }, { 1, "readelf" }, { 1, "nm" }, { 1, "objcopy" },
	{ 1, "strip" }, { 1, "addr2line" }, { 1, "ld.lld" }, { 8, "ld.so" }, { 1, "gcc" }, { 1, "clang" },
}
M._prerender_man = function(list)
	if not have("man") then
		return
	end
	for _, it in ipairs(list or M._TOOLCHAIN_MAN) do
		local row = M._man_row(it[1], it[2])
		local cf = M._render_cache(row.key)
		if vim.fn.getfsize(cf) <= 0 then
			vim.system({ "sh", "-c", row.cmd }, { text = true, timeout = 30000 }, function(res)
				vim.schedule(function()
					local out = vim.split(res.stdout or "", "\n")
					while #out > 0 and out[#out]:match("^%s*$") do
						out[#out] = nil
					end
					if res.code ~= 0 or #out < 5 or vim.fn.getfsize(cf) > 0 then
						return -- no such page here, or opened meanwhile
					end
					if pcall(function()
						mkdir(vim.fs.dirname(cf), true)
						vim.fn.writefile(out, cf)
					end) then
						M._rendered_add(cf, row.ft, row.title, row.key, row.set)
					end
				end)
			end)
		end
	end
end
-- Every index's rows, each with its set.
M._fly_all = function()
	local out = {}
	if vim.fn.isdirectory(M._fly_dir) ~= 1 then
		return out
	end
	local names = {}
	for name, t in vim.fs.dir(M._fly_dir) do
		if t == "file" and name:match("%.tsv$") then
			names[#names + 1] = name:gsub("%.tsv$", "")
		end
	end
	table.sort(names)
	for _, slug in ipairs(names) do
		local rows = M._fly_set_rows(slug)
		for i = 1, table.maxn(rows) do
			if rows[i] then
				out[#out + 1] = rows[i]
			end
		end
	end
	return out
end

-- Section 2 = system calls, 3 = C library functions.
local function pick_man(section)
	-- the pre-rendered pages (data/man), when built: lua/config/docs/search.lua
	if M._pick_man_rendered and M._pick_man_rendered(section) then
		return
	end
	if not have("man") then
		return M.notify("man not found", vim.log.levels.WARN)
	end
	-- Streamed straight into fzf as a shell command (like the fd browsers), not
	-- collected with systemlist first: apropos over a full manpath blocked the
	-- UI for 30-50 ms per open. When the apropos database is missing (no
	-- mandb run), fall back to listing the manpath directories.
	local cmd = ("apropos -s %s . 2>/dev/null | sort -u | grep . || { for d in $(manpath 2>/dev/null | tr ':' ' '); do ls \"$d/man%s\" 2>/dev/null; done | sed 's/\\.[0-9].*$//' | sort -u; }"):format(
		section,
		section
	)
	docs_fzf_exec(cmd, {
		prompt = "man " .. section .. "> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				local name = sel and sel[1] and sel[1]:match("^(%S+)")
				if name then
					-- Cached by page: big pages (bash(1)) take ~125 ms to format;
					-- :Docs update clears the cache after a package update.
					-- The same row :DocsFile lists (M._man_row), so one cache file.
					M._fly_open(M._man_row(section, name))
				end
			end,
		},
	})
end

-- ── NetBSD kernel (9) + driver (4) man pages ─────────────────────────────
-- NetBSD's section 9 (kernel internals) and 4 (device drivers) man pages are
-- the reason to reach for NetBSD. Sparse-clone just those two dirs from the
-- source tree and render the mdoc with the local man(1) (groff handles mdoc).
local function pick_nbsd(section)
	if not (have("git") and have("fd") and have("man")) then
		return M.notify("git, fd and man are needed for NetBSD docs", vim.log.levels.WARN)
	end
	local dir = data_root .. "/netbsd"
	ensure_repo(dir, "https://github.com/NetBSD/src", "/share/man/man9 /share/man/man4", "share/man/man9", function(d)
		local mandir = d .. "/share/man/man" .. section
		docs_fzf_exec(M._nbsd_entries(mandir), {
			prompt = "NetBSD (" .. section .. ")> ",
			cwd = mandir,
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if sel and sel[1] then
						-- an MLINKS alias row ("config_found.9 → autoconf.9") opens its page
						local page = sel[1]:match(" → (%S+)$") or sel[1]
						-- cached and registered (M._nbsd_row), so :DocsGrep finds it
						M._fly_open(M._nbsd_row(section, mandir .. "/" .. page))
					end
				end,
			},
		})
	end)
end

-- ── Haskell: search Hoogle, render the result's docs ──────────────────────
local function html_to_text(s)
	s = (s or ""):gsub("<pre>", "\n"):gsub("</pre>", "\n")
	s = s:gsub("<h%d[^>]*>", "\n"):gsub("</h%d>", "\n")
	s = s:gsub("<li>", "\n- "):gsub("</?[ou]l>", "\n"):gsub("</p>", "\n\n")
	s = s:gsub("<[^>]+>", "")
	s = s:gsub("&lt;", "<"):gsub("&gt;", ">"):gsub("&quot;", '"'):gsub("&#39;", "'"):gsub("&amp;", "&")
	return s
end

local function pick_haskell()
	if not have("curl") then
		return M.notify("curl needed for Hoogle", vim.log.levels.WARN)
	end
	vim.ui.input({ prompt = "Hoogle search: " }, function(q)
		if not q or q == "" then
			return
		end
		-- rfc2396, not the rfc3986 default: the latter leaves &, +, = and ; raw,
		-- so searching for "&&" or "(+)" built a malformed query.
		local url = "https://hoogle.haskell.org/?hoogle=" .. vim.uri_encode(q, "rfc2396") .. "&mode=json&count=100"
		vim.system({ "curl", "-sSL", url }, { text = true, timeout = 20000 }, function(res)
			vim.schedule(function()
				local ok, data = pcall(vim.json.decode, res.stdout or "")
				if not ok or type(data) ~= "table" or #data == 0 then
					return M.notify("Hoogle: no results for " .. q, vim.log.levels.WARN)
				end
				local entries, by_idx = {}, {}
				for i, r in ipairs(data) do
					local sig = html_to_text(r.item or ""):gsub("%s+", " "):gsub("^%s+", "")
					local mod = r.module and r.module.name or ""
					local pkg = r.package and r.package.name or ""
					entries[#entries + 1] = string.format("%d\t%s  (%s, %s)", i, sig, mod, pkg)
					by_idx[i] = r
				end
				docs_fzf_exec(entries, {
					prompt = "Hoogle> ",
					fzf_opts = { ["--with-nth"] = "2..", ["--delimiter"] = "\\t", ["--no-multi"] = true },
					actions = {
						["default"] = function(sel)
							local r = sel and sel[1] and by_idx[tonumber(sel[1]:match("^(%d+)"))]
							if not r then
								return
							end
							local out = { html_to_text(r.item or ""):gsub("^%s+", ""), "" }
							if r.module then
								out[#out + 1] = "Module:  " .. (r.module.name or "")
							end
							if r.package then
								out[#out + 1] = "Package: " .. (r.package.name or "")
							end
							if r.url then
								out[#out + 1] = r.url
							end
							out[#out + 1] = ""
							for _, l in ipairs(vim.split(html_to_text(r.docs or ""), "\n")) do
								out[#out + 1] = l
							end
							-- cached by the result's URL, so a rendered result is
							-- listed and searched like every other page
							M._render_cached(out, "markdown", "hoogle: " .. (r.url and out[1] or q),
								"hoogle:" .. (r.url or (q .. ":" .. tostring(out[1]))), "Hoogle")
						end,
					},
				})
			end)
		end)
	end)
end

-- ── OCaml: browse the stdlib module index, render a module's API ──────────
local OCAML_IDX = [[curl -fsSL https://ocaml.org/api/index_modules.html | grep -oE 'href="[A-Z][A-Za-z0-9_]*\.html"' | sed -E 's/.*"([^"]+)\.html".*/\1/' | sort -u]]

local function pick_ocaml()
	if not (have("curl") and have("pandoc")) then
		return M.notify("curl and pandoc are needed for OCaml docs", vim.log.levels.WARN)
	end
	local dir = data_root .. "/ocaml"
	local idxfile = dir .. "/modules.txt"
	local function row(mod)
		return {
			title = "OCaml." .. mod, label = mod, key = "ocaml:" .. mod, ft = "markdown", set = "OCaml",
			cmd = "curl -fsSL " .. shq("https://ocaml.org/api/" .. mod .. ".html")
				.. " | pandoc -f html -t gfm-raw_html --wrap=none 2>/dev/null | awk 'f||/OCaml library/{f=1}f'",
		}
	end
	local function browse()
		local mods = vim.fn.readfile(idxfile)
		M._fly_register("OCaml", vim.tbl_map(row, mods)) -- :DocsFile lists every module
		docs_fzf_exec(mods, {
			prompt = "OCaml module> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if sel and sel[1] then
						M._fly_open(row(sel[1]))
					end
				end,
			},
		})
	end
	if vim.fn.filereadable(idxfile) == 1 then
		return browse()
	end
	if not mkdir(dir) then
		return
	end
	vim.system({ "sh", "-c", OCAML_IDX }, { text = true, timeout = 20000 }, function(res)
		vim.schedule(function()
			local mods = vim.split(res.stdout or "", "\n", { trimempty = true })
			if #mods == 0 then
				return M.notify("OCaml: could not fetch the module index", vim.log.levels.WARN)
			end
			vim.fn.writefile(mods, idxfile)
			browse()
		end)
	end)
end

-- ── Aya (Rust eBPF) crate API: browse rustdoc on docs.rs ─────────────────
-- The book (provider `aya`) is the tutorial; this is the crate reference. Like
-- the kernel provider it is a submenu: pick a module, then an item, then the
-- rustdoc page renders (cached web-fetch, chrome trimmed at the first heading).
-- Index line = "module<TAB>kind Name<TAB>href".
local AYA_API = "https://docs.rs/aya/latest/aya/"

local function pick_aya_api()
	if not (have("curl") and have("pandoc")) then
		return M.notify("curl and pandoc are needed for the Aya API docs", vim.log.levels.WARN)
	end
	local dir = data_root .. "/aya-api"
	local idxfile = dir .. "/items.tsv"

	local function item_row(href, title)
		local url = AYA_API .. href
		return {
			title = title, key = url .. M._web_rev, ft = "markdown", set = "Aya API",
			cmd = M._web_render_cmd(url, "section#main-content", "rustdoc,abs"),
		}
	end
	local function render_item(href, title)
		M._fly_open(item_row(href, title))
	end
	local function register(items)
		local rows = {}
		for _, line in ipairs(items) do
			local mod, label, href = line:match("^([^\t]+)\t([^\t]+)\t(.+)$")
			if href then
				rows[#rows + 1] = item_row(href, mod .. "::" .. (label:match("%S+%s+(%S+)") or label))
			end
		end
		M._fly_register("Aya API", rows)
	end

	-- second level: the items within one module.
	local function items_in(mod, items)
		local sub = {}
		for _, line in ipairs(items) do
			if line:match("^([^\t]+)") == mod then
				sub[#sub + 1] = line
			end
		end
		docs_fzf_exec(sub, {
			prompt = mod .. "> ",
			fzf_opts = { ["--with-nth"] = "2", ["--delimiter"] = "\\t", ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if not (sel and sel[1]) then
						return
					end
					local label, href = sel[1]:match("^[^\t]+\t([^\t]+)\t(.+)$")
					if href then
						render_item(href, mod .. "::" .. (label:match("%S+%s+(%S+)") or label))
					end
				end,
			},
		})
	end

	-- first level: the module list.
	local function modules_menu(items)
		last_picker = function() modules_menu(items) end -- ctrl-g returns to the module list
		register(items)
		local mods, seen = {}, {}
		for _, line in ipairs(items) do
			local m = line:match("^([^\t]+)\t")
			if m and not seen[m] then
				seen[m] = true
				mods[#mods + 1] = m
			end
		end
		table.sort(mods)
		docs_fzf_exec(mods, {
			prompt = "Aya module> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if sel and sel[1] then
						items_in(sel[1], items)
					end
				end,
			},
		})
	end

	if vim.fn.filereadable(idxfile) == 1 then
		return modules_menu(vim.fn.readfile(idxfile))
	end
	if not mkdir(dir) then
		return
	end
	M.notify("Fetching the Aya API index (docs.rs) … (first time)")
	vim.system({ "sh", "-c", tool_script("aya_api_idx.sh") }, { text = true, timeout = 30000 }, function(res)
		vim.schedule(function()
			local items = vim.split(res.stdout or "", "\n", { trimempty = true })
			if #items == 0 then
				return M.notify("Aya API: could not fetch the item index from docs.rs", vim.log.levels.WARN)
			end
			vim.fn.writefile(items, idxfile)
			modules_menu(items)
		end)
	end)
end

-- ── generic live docs.rs crate browser (Serde / Dioxus / chumsky) ─────────
-- Crate API docs are NOT frozen (offline-clone-goal): each docs.rs page is
-- fetched live and cached by URL (render_shell), so the set fills in through
-- reading. Returns a two-entry menu picker { overview, crate items }. opts:
--   sections    the overview drills into the crate root doc's own headings
--               (Features, Example, …); otherwise it renders the root as one page.
--   items_label label for the item-browser entry (default "Crate items").
-- Items are grouped by kind (Modules, Macros, Structs, Enums, Traits, …), the
-- docs.rs sidebar layout. ctrl-g from any page returns to this crate's menu.
local function pick_crate(crate, opts)
	opts = opts or {}
	local base = "https://docs.rs/" .. crate .. "/latest/" .. crate .. "/"
	local dir = data_root .. "/crate-docs/" .. crate
	local KIND = { macro = "Macros", struct = "Structs", enum = "Enums",
		trait = "Traits", fn = "Functions", type = "Type Aliases",
		constant = "Constants", derive = "Derive Macros", attr = "Attribute Macros",
		union = "Unions", primitive = "Primitives", static = "Statics" }
	local KIND_ORDER = { "Modules", "Macros", "Structs", "Enums", "Traits",
		"Functions", "Type Aliases", "Constants", "Derive Macros",
		"Attribute Macros", "Unions", "Primitives", "Statics" }
	local menu -- forward ref: the top of this crate's doc (ctrl-g target)

	local function need_tools()
		if have("curl") and have("pandoc") and have("python3") then
			return true
		end
		M.notify("curl, pandoc and python3 are needed for crate docs", vim.log.levels.WARN)
		return false
	end
	local set = "crate " .. crate
	local function open_page(url, title)
		if not need_tools() then
			return
		end
		render_shell(M._web_render_cmd(url, "section#main-content", "rustdoc,abs"), title, "markdown", url .. M._web_rev, set, 300)
	end

	-- crate root doc split into its own headings (the "Sections" sidebar) ----
	local function sections()
		last_picker = menu
		if not need_tools() then
			return
		end
		local rooturl = base .. "index.html"
		local dockey = rooturl .. "#doc" .. M._web_rev
		local cf = webcache_dir .. "/" .. vim.fn.sha256(dockey) .. ".txt"
		local function present(lines)
			-- split at heading lines into { title -> {from,to} }, in order
			local heads, map = {}, {}
			for i, l in ipairs(lines) do
				local t = l:match("^#+%s+(.+)$")
				if t then
					t = t:gsub("%*", "")
					heads[#heads + 1] = { title = t, from = i }
				end
			end
			if #heads == 0 then
				M._rendered_add(cf, "markdown", crate .. " (crate root)", dockey, set)
				return M._page(cf, nil, crate .. " (crate root)")
			end
			local titles = {}
			for j, h in ipairs(heads) do
				h.to = heads[j + 1] and (heads[j + 1].from - 1) or #lines
				titles[#titles + 1] = h.title
				map[h.title] = h
			end
			docs_fzf_exec(titles, {
				prompt = crate .. " sections> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if not (sel and sel[1] and map[sel[1]]) then
						return
					end
					local h = map[sel[1]]
					-- each section a cached page of its own, so it is listed,
					-- searched and reopened like any other
					M._render_cached(vim.list_slice(lines, h.from, h.to), "markdown", crate .. " :: " .. h.title,
						rooturl .. "#doc:" .. h.title, set)
				end },
			})
		end
		if vim.fn.filereadable(cf) == 1 then
			return present(vim.fn.readfile(cf))
		end
		M.notify("Fetching the " .. crate .. " crate overview (docs.rs) …")
		vim.system({ "sh", "-c", M._web_render_cmd(rooturl, "div.docblock", "rustdoc,abs") }, { text = true, timeout = 300000 }, function(res)
			vim.schedule(function()
				local lines = vim.split(res.stdout or "", "\n")
				while #lines > 0 and lines[#lines]:match("^%s*$") do
					lines[#lines] = nil
				end
				if res.code ~= 0 or #lines == 0 then
					return M.notify(crate .. ": could not fetch the crate overview", vim.log.levels.WARN)
				end
				pcall(function()
					mkdir(webcache_dir, true)
					vim.fn.writefile(lines, cf)
				end)
				present(lines)
			end)
		end)
	end

	-- item browser: pick a kind, then an item of that kind -------------------
	local function items_of_kind(rows, kindlabel)
		last_picker = menu
		if kindlabel == "Modules" then
			local mods, seen = {}, {}
			for _, r in ipairs(rows) do
				local d = r:match("\t[^\t]+\t([a-z0-9_]+)/")
				if d and not seen[d] then
					seen[d] = true
					mods[#mods + 1] = d
				end
			end
			table.sort(mods)
			return docs_fzf_exec(mods, {
				prompt = crate .. " modules> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if sel and sel[1] then
						open_page(base .. sel[1] .. "/index.html", crate .. "::" .. sel[1])
					end
				end },
			})
		end
		local sub = {}
		for _, r in ipairs(rows) do
			local kw = r:match("^[^\t]+\t(%a+) ")
			if kw and KIND[kw] == kindlabel then
				sub[#sub + 1] = r
			end
		end
		table.sort(sub)
		docs_fzf_exec(sub, {
			prompt = crate .. " " .. kindlabel:lower() .. "> ",
			fzf_opts = { ["--with-nth"] = "2", ["--delimiter"] = "\\t", ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				local nm = sel[1]:match("^[^\t]+\t%a+ ([^\t]+)\t")
				local rel = sel[1]:match("\t([^\t]+)$")
				if rel then
					open_page(base .. rel, crate .. "::" .. (nm or rel))
				end
			end },
		})
	end
	local function items_menu(rows)
		last_picker = menu
		-- :DocsFile lists every item of the crate (rendered or not)
		local reg = {}
		for _, r in ipairs(rows) do
			local nm, rel = r:match("^[^\t]+\t%a+ ([^\t]+)\t([^\t]+)$")
			if rel then
				reg[#reg + 1] = { title = crate .. "::" .. nm, key = base .. rel .. M._web_rev, ft = "markdown", set = set,
					cmd = M._web_render_cmd(base .. rel, "section#main-content", "rustdoc,abs") }
			end
		end
		M._fly_register(set, reg)
		local present, has_mod = {}, false
		for _, r in ipairs(rows) do
			local kw = r:match("^[^\t]+\t(%a+) ")
			if kw and KIND[kw] then
				present[KIND[kw]] = true
			end
			if r:match("\t[^\t]+\t[a-z0-9_]+/") then
				has_mod = true
			end
		end
		local groups = {}
		if has_mod then
			groups[#groups + 1] = "Modules"
		end
		for _, k in ipairs(KIND_ORDER) do
			if k ~= "Modules" and present[k] then
				groups[#groups + 1] = k
			end
		end
		docs_fzf_exec(groups, {
			prompt = crate .. " items> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if sel and sel[1] then
					items_of_kind(rows, sel[1])
				end
			end },
		})
	end
	local function with_items(cb)
		local idxfile = dir .. "/items.tsv"
		if vim.fn.filereadable(idxfile) == 1 then
			return cb(vim.fn.readfile(idxfile))
		end
		if not (need_tools() and mkdir(dir)) then
			return
		end
		M.notify("Fetching the " .. crate .. " API index (docs.rs) … (first time)")
		-- sh -c '<script>' name <crate>  sets $1=crate for crate_api_idx.sh
		vim.system({ "sh", "-c", tool_script("crate_api_idx.sh"), "crate_api_idx.sh", crate },
			{ text = true, timeout = 30000 }, function(res)
			vim.schedule(function()
				local items = vim.split(res.stdout or "", "\n", { trimempty = true })
				if #items == 0 then
					return M.notify(crate .. " API: could not fetch the item index from docs.rs", vim.log.levels.WARN)
				end
				vim.fn.writefile(items, idxfile)
				cb(items)
			end)
		end)
	end

	menu = function()
		last_picker = menu
		local ov = opts.sections and "Sections (crate overview)" or "Overview (crate root)"
		local it = opts.items_label or "Crate items"
		docs_fzf_exec({ ov, it }, {
			prompt = crate .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				if sel[1] == ov then
					if opts.sections then
						return sections()
					end
					return open_page(base .. "index.html", crate .. " (crate root)")
				end
				with_items(items_menu)
			end },
		})
	end
	return menu
end

-- ── site-scraped tutorials: learncpp.com, rayanfam.com ───────────────────
-- No git repo, so fetch the index page, list its links, and render a picked
-- page's main article. A small bs4 helper extracts just the content container
-- (dropping nav, scripts, and the reader-comment section) before pandoc, and
-- results are cached like the other web-fetch providers.

-- opts: name, index_url, link_filter, base, content_sel, prompt
-- learncpp.com and Hypervisor From Scratch are static content; their rendered
-- articles are committed under Resources/docs (index.tsv + .webcache/<sha>.txt),
-- so the picker reads them offline - no curl/pandoc, no fetch.
-- LWN blocks bulk crawling (HTTP 429 "excessive requests"), so the Kernel Index
-- cannot be frozen by fetching all ~3900 articles up front. Instead each article
-- is fetched the first time it is opened and cached thereafter, so the offline
-- set fills in through normal reading and the rate limiter is never tripped. The
-- recipe is the one the committed LWN articles were built with: the body is
-- div.ArticleText and the `lwn` cleaner drops the reader-comment thread.
local hybrid_fetch -- generic hybrid open (assigned in the do-block after lwn_fetch)
local function lwn_fetch(url, article_title, cf, on_done)
	if not (have("curl") and have("pandoc") and have("python3")) then
		return on_done(nil, "curl, pandoc and python3 are needed to fetch LWN articles")
	end
	local we = vim.fn.stdpath("config") .. "/Resources/tools/webextract.py"
	local q = vim.fn.shellescape
	local pipe = table.concat({
		"curl -fsSL --compressed --max-time 30 -A 'Mozilla/5.0 (personal-docs-archive)' " .. q(url),
		"python3 " .. q(we) .. " content div.ArticleText " .. q(url) .. " lwn,abs",
		"pandoc -f html -t gfm-raw_html --wrap=none --preserve-tabs",
		"python3 " .. q(we) .. " clean '' ''",
	}, " | ")
	vim.system({ "sh", "-c", pipe }, { text = true, timeout = 60000 }, function(res)
		vim.schedule(function()
			local body = vim.trim(res.stdout or "")
			-- LWN's 429 block page is short and has no ArticleText, so a rate-limit
			-- (or a subscriber-only article) yields a tiny body: treat as a miss.
			if res.code ~= 0 or #body < 120 then
				return on_done(nil, "fetch failed (LWN may be rate-limiting; try again shortly)")
			end
			local out = "# " .. article_title .. "\n\n" .. body .. "\n"
			pcall(vim.fn.mkdir, vim.fn.fnamemodify(cf, ":h"), "p")
			local fh = io.open(cf, "w")
			if fh then fh:write(out); fh:close() end
			on_done(vim.split(out, "\n"))
		end)
	end)
end

-- Generic hybrid open for the big link-indexes (Linux kernel security, V8
-- resources). HTML is extracted+rendered in-editor (best-effort, multi-selector)
-- and cached; PDFs go through pdftotext; Google Docs/Slides/YouTube/trackers/
-- paywalled hosts and anything that won't render open in the browser instead.
do
	local BROWSER_HOSTS = {
		"docs.google.com", "drive.google.com", "figma.com", "youtube.com", "youtu.be",
		"slideshare.net", "speakerdeck.com", "issues.chromium.org", "linkedin.com",
		"mp.weixin.qq.com", "zhuanlan.zhihu.com",
	}
	-- Sites behind a Cloudflare JavaScript challenge, which curl can never pass
	-- (docs.ansible.com answers 429 / "Just a moment…"). The Wayback Machine's
	-- raw endpoint (web/<stamp>id_/<url>) serves the archived page byte for byte,
	-- with none of the archive's own rewriting, so it is fetched from there
	-- instead. Only the transport changes: the cache file, the absolute-link base
	-- passed to webextract and the browser fallback all keep the ORIGINAL url,
	-- so gd from one archived page to another lands on the same cache entry.
	local WAYBACK_HOSTS = { "docs.ansible.com" }
	local function fetch_url(url, host)
		for _, h in ipairs(WAYBACK_HOSTS) do
			if host == h or host:sub(-#h - 1) == "." .. h then
				return "https://web.archive.org/web/2id_/" .. url, 60
			end
		end
		return url, 30
	end
	-- The recipes.tsv "set" row whose URL prefix is the longest match for
	-- `url` ({ selector, copts, clopts, mode }), or nil. Read once.
	M._hybrid_recipe = function(url)
		if not M._recipe_rows then
			M._recipe_rows = {}
			local f = io.open(tools_src .. "/recipes.tsv", "r")
			if f then
				for line in f:lines() do
					if line ~= "" and line:sub(1, 1) ~= "#" then
						local c = vim.split(line, "\t", { plain = true })
						local pre = (c[7] or ""):match("^(https?://%S+)")
						if c[2] == "set" and pre and c[4] and c[4] ~= "-" then
							local function v(x) return (x == nil or x == "-") and "" or x end
							table.insert(M._recipe_rows, { prefix = pre, mode = v(c[3]) ~= "" and c[3] or "content",
								selector = c[4], copts = v(c[5]), clopts = v(c[6]) })
						end
					end
				end
				f:close()
			end
		end
		local best
		for _, r in ipairs(M._recipe_rows) do
			if url:sub(1, #r.prefix) == r.prefix and (not best or #r.prefix > #best.prefix) then
				best = r
			end
		end
		return best
	end
	local function open_in_browser(url)
		if vim.ui and vim.ui.open then
			local ok = pcall(vim.ui.open, url)
			if ok then return true end
		end
		return false
	end
	hybrid_fetch = function(url, title, cf, on_done)
		local host = url:match("^https?://([^/]+)") or ""
		local is_pdf = url:match("%.pdf$") ~= nil or url:match("%.pdf[?#]") ~= nil
		local browser_only = url:match("%.pptx?$") ~= nil
		for _, h in ipairs(BROWSER_HOSTS) do
			if host:find(h, 1, true) then browser_only = true break end
		end
		if browser_only then
			if open_in_browser(url) then
				M.notify("Opened in browser: " .. title)
				return on_done(nil, nil, true)
			end
			return on_done(nil, "no browser opener (install xdg-open)")
		end
		if not (have("curl") and have("pandoc") and have("python3")) then
			return on_done(nil, "curl, pandoc and python3 are needed")
		end
		local we = vim.fn.stdpath("config") .. "/Resources/tools/webextract.py"
		local q = vim.fn.shellescape
		local ua = "'Mozilla/5.0 (personal-docs-archive)'"
		local src, secs = fetch_url(url, host)
		local script
		if is_pdf then
			if not have("pdftotext") then
				if open_in_browser(url) then
					M.notify("Opened PDF in browser: " .. title)
					return on_done(nil, nil, true)
				end
				return on_done(nil, "pdftotext is needed to render PDFs")
			end
			script = "curl -fsSL --compressed --max-time " .. (secs + 15) .. " -A " .. ua .. " " .. q(src) .. " | pdftotext -nopgbrk - -"
		else
			-- A page a recipes.tsv row covers (ns-3's Doxygen, the Ansible
			-- collections) is converted the one way docsbuild converts it
			-- (its selector, generator opts such as doxygen / antsibull, the
			-- throttle and Retry-After); the generic guess below is the
			-- fallback when that fails (a host that refuses scripted fetches).
			local r = M._hybrid_recipe(url)
			local first = ""
			if r then
				first = "out=$(python3 " .. q(tools_src .. "/docsbuild.py") .. " --delay 1 page " .. q(url)
					.. " --selector " .. q(r.selector) .. " --opts " .. q(r.copts) .. " --clean " .. q(r.clopts)
					.. " --mode " .. q(r.mode) .. " 2>/dev/null) && [ ${#out} -gt 200 ] && { printf '%s' \"$out\"; exit 0; }\n"
			end
			-- fetch once, then try selectors in order; take the first substantial one
			script = first .. table.concat({
				"html=$(curl -fsSL --compressed --max-time " .. secs .. " -A " .. ua .. " " .. q(src) .. ")",
				"best=''",
				"for sel in article main 'div.post-content' 'div.entry-content' 'div.contents' 'div[itemprop=articleBody]' 'div.content' 'article.markdown-body' 'div.prose' 'div.post' body; do",
				"  out=$(printf '%s' \"$html\" | python3 " .. q(we) .. " content \"$sel\" " .. q(url)
					.. " abs 2>/dev/null | pandoc -f html -t gfm-raw_html --wrap=none --preserve-tabs 2>/dev/null | python3 "
					.. q(we) .. " clean '' '' 2>/dev/null)",
				"  if [ ${#out} -gt 600 ]; then printf '%s' \"$out\"; exit 0; fi",
				"  if [ ${#out} -gt ${#best} ]; then best=\"$out\"; fi",
				"done",
				"printf '%s' \"$best\"",
			}, "\n")
		end
		vim.system({ "sh", "-c", script }, { text = true, timeout = 90000 }, function(res)
			vim.schedule(function()
				local body = vim.trim(res.stdout or "")
				if res.code ~= 0 or #body < 200 then
					if open_in_browser(url) then
						M.notify(title .. ": couldn't render in-editor, opened in browser")
						return on_done(nil, nil, true)
					end
					return on_done(nil, "couldn't fetch/render")
				end
				local out = body:match("^#%s") and body or ("# " .. title .. "\n\n" .. body)
				pcall(vim.fn.mkdir, vim.fn.fnamemodify(cf, ":h"), "p")
				local fh = io.open(cf, "w")
				if fh then fh:write(out .. "\n"); fh:close() end
				on_done(vim.split(out, "\n"))
			end)
		end)
	end
end

-- Picker rows that would read the same: a set's index gives several pages one
-- title (LIEF's per-format "C++" / "Python" pages, the kernel site's pages all
-- titled "The Linux Kernel", kAFL's and QBDI's repeated section names). Each
-- `items[i]` = { label = shown text, file = stored page or nil, loc = url or
-- relative path }; colliding labels are rewritten in place, the way the
-- site's own navigation tells them apart: by the page's own first heading when
-- that differs (the index merely took a generic <title>), else by the part of
-- its path that differs from its namesakes ("C++  (formats/elf)").
M._uniq_labels = function(items)
	local groups = {}
	for _, it in ipairs(items) do
		groups[it.label] = groups[it.label] or {}
		table.insert(groups[it.label], it)
	end
	local function heading(f)
		if type(f) == "function" then
			f = f() -- resolved only for the rows that collide
		end
		if not (f and vim.fn.filereadable(f) == 1) then
			return nil
		end
		local ok, head = pcall(vim.fn.readfile, f, "", 60)
		for _, l in ipairs(ok and head or {}) do
			local h = l:match("^#+%s+(.-)%s*#*%s*$")
			if h then
				h = h:gsub("%[([^%]]*)%]%b()", "%1"):gsub("[`*]", ""):gsub("\\(%p)", "%1")
				return vim.trim(h)
			end
		end
	end
	local function segs(loc)
		loc = (loc or ""):gsub("^%a[%w+.-]*://[^/]+", ""):gsub("[?#].*$", "")
		loc = loc:gsub("/index%.[%w]+$", ""):gsub("%.[%w]+$", ""):gsub("/$", "")
		return vim.split(loc, "/", { trimempty = true })
	end
	for label, g in pairs(groups) do
		if #g > 1 then
			-- 1. the page's own heading, when it names the pages apart
			local heads, distinct = {}, {}
			for i, it in ipairs(g) do
				local h = heading(it.file)
				heads[i] = (h and h ~= "" and h ~= label) and h or nil
				if heads[i] then
					distinct[heads[i]] = (distinct[heads[i]] or 0) + 1
				end
			end
			-- 2. the differing tail of the path
			local parts = {}
			for i, it in ipairs(g) do
				parts[i] = segs(it.loc)
			end
			local common = 0
			while true do
				local s = parts[1][common + 1]
				local same = s ~= nil
				for i = 2, #parts do
					if parts[i][common + 1] ~= s then
						same = false
						break
					end
				end
				if not same then
					break
				end
				common = common + 1
			end
			local used = {}
			for i, it in ipairs(g) do
				local new
				if heads[i] and distinct[heads[i]] == 1 then
					new = heads[i]
				else
					local hint = table.concat(parts[i], "/", common + 1)
					new = label .. "  (" .. (hint ~= "" and hint or table.concat(parts[i], "/")) .. ")"
				end
				-- last resort: identical locations (a page listed twice)
				if used[new] then
					used[new] = used[new] + 1
					new = new .. " [" .. used[new] .. "]"
				else
					used[new] = 1
				end
				it.label = new
			end
		end
	end
	return items
end

local function frozen_web_provider(name, prompt, live)
	return function()
		-- Frozen first (the committed index is the one a bare clone gets), with
		-- the volatile cache as a fallback for an index scraped locally.
		local idxfile, where = resolve_docs(name .. "/index.tsv")
		idxfile = idxfile or (frozen_root .. "/" .. name .. "/index.tsv")
		if vim.fn.filereadable(idxfile) ~= 1 then
			return M.notify(name .. ": frozen index missing", vim.log.levels.WARN)
		end
		-- Where a page fetched live is written. A committed index's pages go
		-- into the repo's .webcache (they are candidates to commit); an index
		-- that lives only in the volatile cache (ns-3 API, Ansible collections)
		-- keeps its pages there too, so a live fetch never drops an untracked
		-- file into the repo that nothing committed references.
		local page_root = where == "cached" and data_root or frozen_root
		local function browse()
			last_picker = browse -- ctrl-g reopens the index
			-- Rows that share a title get told apart (M._uniq_labels); the
			-- url column is untouched, so the action opens the right page.
			local rows, items = vim.fn.readfile(idxfile), {}
			for i, row in ipairs(rows) do
				local title, url = row:match("^([^\t]+)\t(.+)$")
				if url then
					items[#items + 1] = { i = i, url = url, label = title, loc = url, file = function()
						return (M._web_cf(url))
					end }
				end
			end
			for _, it in ipairs(M._uniq_labels(items)) do
				rows[it.i] = it.label .. "\t" .. it.url
			end
			local ddir = resolve_docs(name) or (frozen_root .. "/" .. name)
			-- A heading row of a nested index ("1. Introduction", "API
			-- Reference": a label with no page of its own) stands for its
			-- first page below; picking one used to do nothing at all.
			local function resolve_row(row)
				if row:find("\t", 1, true) then
					return row
				end
				for i, r in ipairs(rows) do
					if r == row then
						for k = i + 1, #rows do
							if rows[k]:find("\t", 1, true) then
								return rows[k]
							end
						end
					end
				end
			end
			docs_fzf_exec(rows, {
				prompt = prompt,
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				-- the preview is the cached page as the viewer shows it
				previewer = M._previewer_spec(function(row)
					local r = resolve_row(row)
					local url = r and r:match("\t(.+)$")
					local cf, frag = M._web_cf(url)
					if not url then
						return { missing = true }
					end
					if not cf then
						return { missing = true, url = url, provider = name }
					end
					return { path = cf, webcache = true, pdir = ddir, listed = true, lnum = 1, frag = frag }
				end),
				actions = {
					["default"] = function(sel)
						if not (sel and sel[1]) then
							return
						end
						local r = resolve_row(sel[1])
						local title, url = (r or ""):match("^([^\t]+)\t(.+)$")
						if not url then
							return M.notify(vim.trim(sel[1]) .. ": no page under this heading", vim.log.levels.INFO)
						end
						title = vim.trim(title)
						local hit, frag = M._web_cf(url)
						M._pending_anchor = frag
						local cf = hit or (page_root .. "/.webcache/" .. vim.fn.sha256(url) .. ".txt")
						if vim.fn.filereadable(cf) == 1 then
							-- Pass the provider's committed docs dir (not nil) so the
							-- viewer wires :Src / gs: gs_source keys on the dir's
							-- first path segment and resolves a source repo where one
							-- is mapped (e.g. bochs-docs -> Bochs), or says so plainly
							-- where none is. Link-following and :V degrade gracefully
							-- (external links notify; unversioned docs say so).
							M._page(cf, ddir, title)
						elseif live then
							-- Not frozen yet: fetch this one entry now and cache it. Strip
							-- the "[topic]" prefix so the article's own title heads the page.
							local atitle = title:gsub("^%[.-%]%s*", "")
							local fetch = live == "hybrid" and hybrid_fetch or lwn_fetch
							M.notify("Opening " .. atitle .. " …")
							fetch(url, atitle, cf, function(lines, err, browsered)
								if browsered then return end
								if not lines then
									return M.notify(atitle .. ": " .. (err or "fetch failed"), vim.log.levels.WARN)
								end
								-- through the cache file just written, like every later
								-- open (cleaned, with its anchors) and the preview
								if vim.fn.filereadable(cf) == 1 then
									return M._page(cf, ddir, title)
								end
								render_lines(lines, "markdown", ddir, title)
							end)
						else
							M.notify(title .. ": not in the frozen cache", vim.log.levels.WARN)
						end
					end,
				},
			})
		end
		browse()
	end
end

-- learncpp.com: the full C++ tutorial (356 lessons), lesson body only.
local pick_learncpp = frozen_web_provider("learncpp", "Learn C++ lesson> ")
-- rayanfam.com: the full Hypervisor From Scratch series (8 parts).
local pick_rayanfam = frozen_web_provider("rayanfam", "Hypervisor From Scratch> ")
-- Curated reading lists assembled from many sites: the main article plus the
-- works it cites (astra), and a set of write-ups on one topic (kernel-ctf).
-- Same frozen shape as the others, so they are offline from a bare clone.
local pick_astra = frozen_web_provider("astra", "The Astra Book> ")
local pick_kernel_exploitation = frozen_web_provider("kernel-exploitation", "Linux Kernel Exploitation> ")
local pick_kernel_ctf = frozen_web_provider("kernel-ctf", "Kernel CTF> ")
local pick_packer = frozen_web_provider("packer", "Executable Packer> ")
local pick_snapshot_fuzzer = frozen_web_provider("snapshot-fuzzer", "Snapshot Fuzzer> ")
local pick_kernel_labs = frozen_web_provider("kernel-labs", "Linux Kernel Labs> ")
local pick_slub = frozen_web_provider("slub", "SLUB> ")
-- 482 chapters, the second-largest thing in the library after the OSDev wiki.
-- Titles carry their full nav ancestry ("Section / Subsection / Group / Article")
-- because the site's own hierarchy is four levels deep and flattening it loses
-- the reading order.
local pick_kernel_internals = frozen_web_provider("kernel-internals", "Kernel Internals> ")
-- diy.inria.fr: the herd7, litmus7 and diy7 reference manuals. The memory
-- models and litmus tests they describe are in the herdtools7 provider.
local pick_herd7 = frozen_web_provider("herd7", "herd7 manual> ")
-- wiki.osdev.org: the whole OSDev wiki (778 articles), from the official
-- offline dump. Titles are grouped and ordered like the Expanded Main Page
-- ("Hardware / APIC"), with everything the main page does not link under
-- "Other". That last block is the one the main page cannot order, so it is
-- alphabetical by the title the picker shows, compared case-insensitively:
-- sorting it by the URL slug instead put "AMD-Vi IOMMU" above "AMD Atombios"
-- and "C++" above "C Library", because the slug spells a space "_", which
-- sorts after every letter. The wiki is CC0, so the text is ours to carry.
local pick_osdev = frozen_web_provider("osdev", "OSDev wiki> ")
local pick_llvm_tutorial = frozen_web_provider("llvm-tutorial", "LLVM Tutorial> ")
local pick_browser_engineering = frozen_web_provider("browser-engineering", "Web Browser Engineering> ")
local pick_learnopengl = frozen_web_provider("learnopengl", "LearnOpenGL> ")
local pick_revers_hypervisor = frozen_web_provider("revers-hypervisor", "Hypervisor Development> ")
local pick_elf_series = frozen_web_provider("elf-series", "ELF Series> ")
local pick_glibc_malloc = frozen_web_provider("glibc-malloc", "glibc malloc> ")
local pick_js_exploitation = frozen_web_provider("javascript-exploitation", "JavaScript Exploitation> ")
local pick_bootloader = frozen_web_provider("bootloader-articles", "Bootloader> ")
local pick_bxd = frozen_web_provider("binary-exploitation-dojo", "Binary Exploitation Dojo> ")
local pick_makefile_tutorial = frozen_web_provider("makefile-tutorial", "Makefile> ")
local pick_abs = frozen_web_provider("abs", "Bash Guide> ")
local pick_studyplan_cpp = frozen_web_provider("studyplan-pro-cpp", "Pro C++> ")
local pick_studyplan_dsa = frozen_web_provider("studyplan-dsa", "DSA> ")
local pick_qiling_docs = frozen_web_provider("qiling-docs", "Qiling docs> ")
local pick_capstone_docs = frozen_web_provider("capstone-docs", "Capstone docs> ")
local pick_rizin_book = frozen_web_provider("rizin-book", "The Rizin Handbook> ")
local pick_sf = frozen_web_provider("software-foundations-lf", "Software Foundations> ")
local pick_lkmpg = frozen_web_provider("lkmpg", "LKMPG> ")
local pick_tco = frozen_web_provider("typeclassopedia", "Typeclassopedia> ")
local pick_hpbn = frozen_web_provider("hpbn", "HPBN> ")
local pick_cryptopals = frozen_web_provider("cryptopals", "Cryptopals> ")
local pick_lazyfoo_sdl3 = frozen_web_provider("lazyfoo-sdl3", "SDL3> ")
local pick_qemu_internals = frozen_web_provider("qemu-internals", "QEMU> ")
local pick_jit_series = frozen_web_provider("jit-series", "JIT> ")
local pick_bochs_docs = frozen_web_provider("bochs-docs", "Bochs docs> ")
local pick_emudev = frozen_web_provider("emudev", "EmuDev> ")
local pick_c10k = frozen_web_provider("c10k", "C10K> ")
local pick_bashguide = frozen_web_provider("bashguide", "BashGuide> ")
local pick_fuzzingbook = frozen_web_provider("fuzzingbook", "Fuzzing Book> ")
-- Fuzzing reading lists frozen from blog series (SRLabs, stackbits) and, for
-- AFL++ Under The Hood, one long ritsec.club article re-split at its own section
-- anchors into 16 chapters plus a 17th from core.gen.tr.
local pick_fuzzing_made_easy = frozen_web_provider("fuzzing-made-easy", "Fuzzing Made Easy> ")
local pick_fuzzing_bitdefender = frozen_web_provider("fuzzing-bitdefender", "Fuzzing BitDefender> ")
local pick_afl_under_the_hood = frozen_web_provider("afl-under-the-hood", "AFL++ Under The Hood> ")
-- syzkaller write-ups (Collabora 4-part, xairy, slavamoskvin, willsroot, LWN).
local pick_syzkaller_articles = frozen_web_provider("syzkaller-articles", "Syzkaller Articles> ")
-- LWN reading lists: Kerrisk's "Namespaces in operation" (+ the two mount-ns
-- articles) and Neil Brown's "Control groups" series. The LWN Kernel Index lists
-- every indexed article labeled by its topic ("[Memory management] Time to thrash
-- the 2.6 VM?"); picking one opens that topic's chapter (its full article list).
-- index.tsv is "[Topic] Article Title"<TAB>topic-url (the 555 topic caches are
-- shared by all the articles under them).
local pick_namespaces_lwn = frozen_web_provider("namespaces-lwn", "Namespaces (LWN)> ")
local pick_cgroups_lwn = frozen_web_provider("cgroups-lwn", "CGroups (LWN)> ")
local pick_lwn_index = frozen_web_provider("lwn-index", "LWN article [topic]> ", true)
-- Fuzzing 101 with LibAFL: epi052's 6-part series + the Atredis workshop, the
-- MobileHackingLab Android/QEMU-mode writeup, and the FuzzCon 2021 talk slides.
local pick_fuzzing_101_libafl = frozen_web_provider("fuzzing-101-libafl", "LibAFL (Articles)> ")
-- Linux ptrace-based process injection: XPN's inject-into-sshd walk-through and
-- Akamai's definitive guide (both frozen via the Wayback Machine, which is the
-- only way past their Cloudflare/JS-render walls; cached under the live URLs).
local pick_ptrace_injection = frozen_web_provider("ptrace-injection", "Ptrace Injection (Articles)> ")
-- PCIe deep-dive: two ctf.re (Gbps) tutorials plus the Wikipedia overview.
local pick_pcie_articles = frozen_web_provider("pcie-articles", "PCIe (Articles)> ")
-- Docker and systemd are frozen_nested_provider sets (category -> page),
-- wired in the providers list below: Docker = the docs.docker.com reference
-- (Dockerfile, CLI, Compose file, networking) + the guides
-- (Resources/tools/docker_set_idx.py); systemd = the freedesktop.org manual
-- pages per section + systemd.io + the blog series (systemd_man_idx.py).

-- Generic two-level frozen provider: index.tsv is
-- category<TAB>title<TAB>url, the top entry opens the category list, a category
-- opens its chapter list, a chapter renders the frozen page. Used for the whole
-- javascript.info tutorial (parts -> chapters) and the Trail of Bits Testing
-- Handbook (appsec.guide, grouped by section). Categories keep first-seen order.
local function frozen_nested_provider(name, top_prompt)
	local function run()
		local idxfile = resolve_docs(name .. "/index.tsv") or (frozen_root .. "/" .. name .. "/index.tsv")
		if vim.fn.filereadable(idxfile) ~= 1 then
			return M.notify(name .. ": frozen index missing", vim.log.levels.WARN)
		end
		local cats, order = {}, {}
		for _, l in ipairs(vim.fn.readfile(idxfile)) do
			local cat, title, url = l:match("^([^\t]+)\t([^\t]+)\t(.+)$")
			if cat then
				if not cats[cat] then cats[cat] = {}; order[#order + 1] = cat end
				cats[cat][#cats[cat] + 1] = { title = title, url = url, cat = cat }
			end
		end
		local ddir = resolve_docs(name) or (frozen_root .. "/" .. name)
		local function open_doc(title, url)
			local hit, frag = M._web_cf(url)
			M._pending_anchor = frag
			local cf = hit or (frozen_root .. "/.webcache/" .. vim.fn.sha256(url) .. ".txt")
			if vim.fn.filereadable(cf) == 1 then
				M._page(cf, ddir, title)
			else
				M.notify(title .. ": not in the frozen cache", vim.log.levels.WARN)
			end
		end
		-- `flat`: the rows carry their category in a second column (the whole
		-- set in one list, see below).
		local function pick_items(items, prompt, flat)
			last_picker = run -- ctrl-g returns to the top-level category menu
			-- Two chapters of one section with one title used to show as two
			-- identical rows that both opened the first: tell them apart.
			local labels = {}
			for i, it in ipairs(items) do
				labels[i] = { label = it.title, loc = it.url, it = it, file = function()
					return resolve_docs(".webcache/" .. vim.fn.sha256(it.url) .. ".txt")
				end }
			end
			M._uniq_labels(labels)
			if flat then
				for _, l in ipairs(labels) do
					l.label = l.label .. "\t" .. l.it.cat
				end
			end
			docs_fzf_exec(vim.tbl_map(function(l) return l.label end, labels), {
				prompt = prompt,
				fzf_opts = { ["--no-multi"] = true },
				previewer = M._previewer_spec(function(row)
					for _, l in ipairs(labels) do
						if l.label == row then
							local cf, frag = M._web_cf(l.it.url)
							if not cf then
								return { missing = true, url = l.it.url, provider = name }
							end
							return { path = cf, webcache = true, pdir = ddir, listed = true, lnum = 1, frag = frag }
						end
					end
				end),
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					for _, l in ipairs(labels) do
						if l.label == sel[1] then return open_doc(l.it.title, l.it.url) end
					end
				end },
			})
		end
		local function pick_chapter(cat)
			return pick_items(cats[cat], cat .. "> ")
		end
		-- A small set (python-qemu-qmp: 11 pages in 3 groups) is one list of its
		-- pages, each with its group beside it: a three-row group menu made the
		-- reader guess which group holds `qmp-shell`, and typing the page's name
		-- there found nothing.
		local all = {}
		for _, c in ipairs(order) do
			vim.list_extend(all, cats[c])
		end
		if #order > 1 and #all <= 40 then
			return pick_items(all, top_prompt, true)
		end
		last_picker = run
		docs_fzf_exec(order, {
			prompt = top_prompt,
			fzf_opts = { ["--no-multi"] = true },
			-- a one-page category previews its page, the others their pages' list
			preview_row = function(cat)
				local items = cats[cat]
				if not items then
					return false
				end
				if #items == 1 then
					local cf, frag = M._web_cf(items[1].url)
					return cf and { path = cf, webcache = true, pdir = ddir, listed = true, lnum = 1, frag = frag }
						or { missing = true, url = items[1].url, provider = name }
				end
				return M._submenu_preview(cat, vim.tbl_map(function(it) return it.title end, items))
			end,
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				-- A one-page category (Podman's Introduction) opens its page
				-- directly rather than through a one-row picker; ctrl-g still returns
				-- to this menu.
				local items = cats[sel[1]]
				if items and #items == 1 then return open_doc(items[1].title, items[1].url) end
				pick_chapter(sel[1])
			end },
		})
	end
	return run
end
-- A frozen docs.rs API set (crate<TAB>title<TAB>url, built by
-- Resources/tools/docsrs_set_idx.py + docsbuild.py) opened from a version
-- picker: the set is frozen at ONE version (its URLs say which); another
-- version says so instead of showing the wrong API.
M._frozen_api_at = function(set, version, label)
	local idx = resolve_docs(set .. "/index.tsv") or (frozen_root .. "/" .. set .. "/index.tsv")
	local first = vim.fn.filereadable(idx) == 1 and vim.fn.readfile(idx, "", 1)[1] or ""
	local crate, have = first:match("https://docs%.rs/([^/]+)/([^/]+)/")
	if not have then
		return M.notify(set .. ": frozen index missing", vim.log.levels.WARN)
	end
	if have ~= version then
		-- one line: a multi-line notice is a hit-enter prompt
		-- (rebuild: Resources/tools/docsrs_set_idx.py <set> <version> <crates>, then docsbuild.py set/symbols <set>)
		-- Say so, then show the frozen reference anyway (opening nothing left
		-- the row dead at every other version).
		M.notify(string.format("%s: showing the API reference of %s (not %s); %s online: https://docs.rs/%s/%s/%s/",
			label, have, version, version, crate, version, crate), vim.log.levels.WARN)
	end
	return frozen_nested_provider(set, label .. " API " .. have .. "> ")()
end
-- javascript.info (The Modern JavaScript Tutorial): 175 articles across 27
-- chapters in 3 parts. testing-handbook: Trail of Bits' appsec.guide, grouped
-- by section (Fuzzing, Static Analysis, Web/Burp, Languages, Cryptography).
local pick_javascript_info = frozen_nested_provider("javascript-info", "JavaScript.info> ")
local pick_testing_handbook = frozen_nested_provider("testing-handbook", "Testing Handbook> ")
-- Podman: docs.podman.io (Introduction, the command pages with their
-- subcommands, Reference, the GitHub Markdown tutorials) and the Python SDK
-- (podman-py.readthedocs.io), frozen by Resources/tools/podman_docs_build.sh.
local pick_podman = frozen_nested_provider("podman", "Podman> ")

-- Styx: versioned emulator. Source = github (release tags + the `main` branch);
-- docs = the external docs.styx-emulator.org site, frozen (same for every version).
-- Hand-rolled (not register_versioned) so the version list can include `main`.
local function pick_styx()
	local repo = "https://github.com/styx-emulator/styx-emulator"
	local docs = frozen_web_provider("styx-docs", "Styx docs> ")
	versioned_tags("styx", repo, { tagre = "v[0-9]+\\.[0-9]+\\.[0-9]+", diskpat = "^v?%d" }, function(tags)
		local versions = { "main" }
		for _, t in ipairs(tags) do
			versions[#versions + 1] = t
		end
		docs_fzf_exec(versions, {
			prompt = "Styx version> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				local ver = sel[1]
				docs_fzf_exec({ "Browse Documentation", "Explore source" }, {
					prompt = ver .. "> ",
					fzf_opts = { ["--no-multi"] = true },
					actions = { ["default"] = function(s2)
						if not (s2 and s2[1]) then return end
						if s2[1] == "Browse Documentation" then
							docs()
						else
							require("config.src").open("styx/" .. ver, repo, nil, nil, ver)
						end
					end },
				})
			end },
		})
	end)
end
VERSIONED_PICK["styx"] = pick_styx

-- ns-3 (network simulator): everything at one release tag. The tutorial,
-- manual, installation and contributing guides are Sphinx RST under doc/, and
-- the Model Library chapters live in src/<module>/doc/source (Sphinx gathers
-- them into doc/models only at build time), so one sparse checkout at the tag
-- serves all five and pandoc renders the .rst. The API reference is the
-- published Doxygen site (thousands of pages, built by ns-3 per release): an
-- index of its Topics (module groups) and its class list is fetched once per
-- version by Resources/tools/ns3_api_idx.py, then each page is fetched on first
-- open and cached (hybrid live mode). Both live under docs/ns3/<tag>/, so gs
-- resolves the source at the SAME tag and :V returns here. Hand-rolled like
-- pick_styx because the per-version menu has eight entries, not two.
local NS3_URL = "https://github.com/nsnam/ns-3-dev-git"
local function pick_ns3()
	local function docs(ver, sub, exts, prompt)
		local dir = data_root .. "/ns3/" .. ver
		local function browse(d)
			pick_files(d .. sub, exts, "ns-3 " .. ver .. " " .. prompt .. "> ")
		end
		if vim.fn.isdirectory(dir .. "/doc/manual") == 1 then
			return browse(dir)
		end
		if not have("git") then
			return M.notify("git not found (needed to fetch ns-3 docs)", vim.log.levels.WARN)
		end
		ensure_repo(dir, NS3_URL, "/doc/tutorial /doc/manual /doc/installation /doc/contributing /src/*/doc", "doc/manual", browse, ver)
	end
	local function api(ver, which)
		local rel = "ns3/" .. ver .. "/api-" .. which
		local open = frozen_web_provider(rel, "ns-3 " .. ver .. " API " .. which .. "> ", "hybrid")
		if resolve_docs(rel .. "/index.tsv") then
			return open()
		end
		if not have("python3") then
			return M.notify("python3 is needed to index the ns-3 API docs", vim.log.levels.WARN)
		end
		local site = ver:gsub("^ns%-", "")
		M.notify("Fetching the ns-3 " .. site .. " API index …")
		vim.system(
			{ "python3", tools_src .. "/ns3_api_idx.py", site, data_root .. "/ns3/" .. ver },
			{ text = true, timeout = 120000 },
			function(res)
				vim.schedule(function()
					if res.code == 0 and resolve_docs(rel .. "/index.tsv") then
						return open()
					end
					M.notify("ns-3 API index: " .. vim.trim(res.stderr ~= "" and res.stderr or (res.stdout or "failed")), vim.log.levels.WARN)
				end)
			end
		)
	end
	local MENU = {
		{ "Tutorial", function(v) docs(v, "/doc/tutorial/source", "-e rst", "tutorial") end },
		{ "Manual", function(v) docs(v, "/doc/manual/source", "-e rst", "manual") end },
		{ "Model Library (src/*/doc)", function(v) docs(v, "/src", "-e rst", "models") end },
		{ "Installation", function(v) docs(v, "/doc/installation/source", "-e rst", "installation") end },
		{ "Contributing", function(v) docs(v, "/doc/contributing/source", "-e rst", "contributing") end },
		{ "API: Topics (doxygen module groups)", function(v) api(v, "topics") end },
		{ "API: Classes (doxygen class list)", function(v) api(v, "classes") end },
		{ "Explore source", function(v) require("config.src").open("ns3/" .. v, NS3_URL, nil, nil, v) end },
	}
	local function menu(ver)
		local labels = {}
		for _, e in ipairs(MENU) do
			labels[#labels + 1] = e[1]
		end
		docs_fzf_exec(labels, {
			prompt = ver .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				for _, e in ipairs(MENU) do
					if e[1] == sel[1] then return e[2](ver) end
				end
			end },
		})
	end
	-- Release tags only ("ns-3.48", "ns-3.46.1"); the -RC tags are excluded.
	versioned_tags("ns3", NS3_URL, { tagre = "ns-3\\.[0-9]+(\\.[0-9]+)?", diskpat = "^ns%-3" }, function(tags)
		docs_fzf_exec(tags, {
			prompt = "ns-3 version> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if sel and sel[1] then menu(sel[1]) end
			end },
		})
	end)
end
VERSIONED_PICK.ns3 = pick_ns3

-- Ansible: the guides (getting started, playbook/inventory/vault/module guides,
-- dev guide, network, reference appendices, roadmaps) are Sphinx RST in the
-- ansible-documentation repo, one stable-2.NN branch per ansible-core release
-- plus devel, so each is a sparse checkout of docs/docsite/rst at that branch.
-- The Collections reference (every module/plugin page, ~12k for 207
-- collections) is generated at site build time and lives in no repo, and
-- docs.ansible.com itself refuses scripted fetches (Cloudflare challenge), so
-- it is an on-demand web set: Resources/tools/ansible_collections_idx.py reads
-- the site's Sphinx inventory through the Wayback Machine once (latest site
-- version, one shared index), and hybrid_fetch fetches each page when it is
-- opened (through docsbuild and the ansible-modules recipe when the site
-- answers, else the same way). The three collections people use most are
-- frozen whole (ansible-modules). Explore source is ansible-core at the same
-- branch.
local ANSIBLE_DOCS_URL = "https://github.com/ansible/ansible-documentation"
local function pick_ansible()
	local core = "https://github.com/ansible/ansible"
	local function guides(br)
		local dir = data_root .. "/ansible/" .. br
		local function browse(d)
			pick_files(d .. "/docs/docsite/rst", "-e rst", "Ansible " .. br .. "> ")
		end
		if vim.fn.isdirectory(dir .. "/docs/docsite/rst/playbook_guide") == 1 then
			return browse(dir)
		end
		if not have("git") then
			return M.notify("git not found (needed to fetch the Ansible docs)", vim.log.levels.WARN)
		end
		ensure_repo(dir, ANSIBLE_DOCS_URL, "/docs/docsite/rst", "docs/docsite/rst/playbook_guide", browse, br)
	end
	local function collections()
		local open = frozen_web_provider("ansible-collections", "Ansible collections (latest)> ", "hybrid")
		if resolve_docs("ansible-collections/index.tsv") then
			return open()
		end
		if not have("python3") then
			return M.notify("python3 is needed to index the Ansible collections", vim.log.levels.WARN)
		end
		M.notify("Fetching the Ansible collections index (via the Wayback Machine) …")
		vim.system(
			{ "python3", tools_src .. "/ansible_collections_idx.py", "latest", data_root .. "/ansible-collections" },
			{ text = true, timeout = 180000 },
			function(res)
				vim.schedule(function()
					if res.code == 0 and resolve_docs("ansible-collections/index.tsv") then
						return open()
					end
					M.notify("Ansible collections index: " .. vim.trim(res.stderr ~= "" and res.stderr or (res.stdout or "failed")), vim.log.levels.WARN)
				end)
			end
		)
	end
	local MENU = {
		-- ansible.builtin, ansible.posix and community.general frozen whole
		-- (set ansible-modules, Resources/tools/ansible_modules_idx.py): listed
		-- by collection and plugin type, searchable, every module name a symbol.
		{ "Modules: ansible.builtin, ansible.posix, community.general (frozen, searchable)", function() frozen_nested_provider("ansible-modules", "Ansible modules> ")() end },
		{ "Guides (docs/docsite/rst at this branch)", guides },
		{ "Collections reference (every collection, fetched on open; latest site)", function() collections() end },
		{ "Explore source (ansible-core at this branch)", function(br) require("config.src").open("ansible/" .. br, core, nil, nil, br) end },
	}
	local function menu(br)
		local labels = {}
		for _, e in ipairs(MENU) do
			labels[#labels + 1] = e[1]
		end
		docs_fzf_exec(labels, {
			prompt = br .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				for _, e in ipairs(MENU) do
					if e[1] == sel[1] then return e[2](br) end
				end
			end },
		})
	end
	-- "stable-2.19  (Ansible 12)": the package number readers know the site by
	-- (Ansible N ships ansible-core 2.(N+7) from 2.13/6 on); devel has none.
	local function label(br)
		local minor = tonumber(br:match("^stable%-2%.(%d+)$"))
		return minor and minor >= 13 and string.format("%s  (Ansible %d)", br, minor - 7) or br
	end
	local function pick(branches)
		local rows = vim.tbl_map(label, branches)
		docs_fzf_exec(rows, {
			prompt = "Ansible release> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if sel and sel[1] then menu(sel[1]:match("^(%S+)")) end
			end },
		})
	end
	-- Branch list: cached like a tag index (:Docs update drops it), merged with
	-- the branches already checked out so an offline machine still opens them.
	local idx = data_root .. "/ansible/tags.txt"
	local function withdisk(list)
		local seen = {}
		for _, b in ipairs(list) do seen[b] = true end
		for _, d in ipairs(vim.fn.glob(data_root .. "/ansible/*", false, true)) do
			local b = vim.fs.basename(d)
			if not seen[b] and vim.fn.isdirectory(d) == 1 and (b == "devel" or b:match("^stable%-2%.%d+$")) then
				seen[b] = true
				list[#list + 1] = b
			end
		end
		return list
	end
	if vim.fn.filereadable(idx) == 1 then
		return pick(withdisk(vim.fn.readfile(idx)))
	end
	if not have("git") then
		local ondisk = withdisk({})
		if #ondisk > 0 then return pick(ondisk) end
		return M.notify("git not found (needed to list Ansible releases)", vim.log.levels.WARN)
	end
	if not mkdir(vim.fs.dirname(idx)) then
		return
	end
	M.notify("Fetching Ansible releases …")
	local cmd = "git ls-remote --heads " .. shq(ANSIBLE_DOCS_URL)
		.. " | sed 's#.*refs/heads/##' | grep -E '^(devel|stable-2\\.[0-9]+)$' | sort -Vr"
		-- devel first, then the stable branches newest first (version order:
		-- stable-2.19 above stable-2.9). Done in the command itself, so the list
		-- :DocsUpdate refreshes from tags.cmd comes out in the same order.
		.. " | awk '/^devel$/ { d = 1; next } { a[n++] = $0 } END { if (d) print \"devel\"; for (i = 0; i < n; i++) print a[i] }'"
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 30000 }, function(res)
		vim.schedule(function()
			local list = vim.split(res.stdout or "", "\n", { trimempty = true })
			if #list == 0 then
				return M.notify("Could not list Ansible releases:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
			vim.fn.writefile(list, idx)
			vim.fn.writefile({ cmd }, (idx:gsub("%.txt$", ".cmd"))) -- :DocsUpdate re-runs it (refresh_tags)
			pick(withdisk(list))
		end)
	end)
end
VERSIONED_PICK.ansible = pick_ansible

-- LKL (Linux Kernel Library): the Linux kernel built as a userspace library
-- (github.com/lkl/linux, arch/lkl). A curated sub-picker - each option targets a
-- specific part of the repo (not a raw file dump): the in-tree manual, the public
-- API headers, the runnable examples, the syscall fuzzers, the LKL source tree,
-- and the external articles/talks. A light sparse checkout (tools/lkl, arch/lkl,
-- Documentation/lkl) backs the code views; :Src from an article clones the full
-- kernel source. gs / :Src resolve via SRC_URLS["lkl"].
local LKL_URL = "https://github.com/lkl/linux"
local LKL_SPARSE = "/tools/lkl /arch/lkl /Documentation/lkl"
local function pick_lkl()
	local function open_article()
		local idxfile = resolve_docs("lkl/index.tsv") or (frozen_root .. "/lkl/index.tsv")
		if vim.fn.filereadable(idxfile) ~= 1 then
			return M.notify("LKL: article index missing", vim.log.levels.WARN)
		end
		local ddir = resolve_docs("lkl") or (frozen_root .. "/lkl")
		last_picker = open_article
		docs_fzf_exec(vim.fn.readfile(idxfile), {
			prompt = "LKL articles> ",
			fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				local title, url = sel[1]:match("^([^\t]+)\t(.+)$")
				if not url then return end
				local cf, frag = M._web_cf(url)
				cf = cf or (frozen_root .. "/.webcache/" .. vim.fn.sha256(url) .. ".txt")
				if vim.fn.filereadable(cf) == 1 then
					M._pending_anchor = frag
					M._page(cf, ddir, title)
				else
					M.notify(title .. ": not in the frozen cache", vim.log.levels.WARN)
				end
			end },
		})
	end
	local function browse(kind)
		local function go(d)
			if kind == "docs" then
				pick_files(d .. "/Documentation/lkl", "-e txt -e rst -e md", "LKL manual> ")
			elseif kind == "api" then
				pick_files(d .. "/tools/lkl/include", "-e h", "LKL API> ")
			elseif kind == "examples" then
				pick_files(d .. "/tools/lkl/tests", "-e c -e h -e sh -e py", "LKL examples> ")
			elseif kind == "fuzzers" then
				pick_files(d .. "/tools/lkl/fuzzers", "-e c -e cpp -e cc -e h -e proto -e md", "LKL fuzzers> ")
			else
				pick_files(d, "-e c -e h -e S -e sh -e py -e rst -e txt -e proto", "LKL source> ")
			end
		end
		local found = resolve_docs("lkl/master", "tools/lkl/include/lkl.h")
		if found then return go(found) end
		if not have("git") then
			return M.notify("git is needed to fetch the LKL source", vim.log.levels.WARN)
		end
		ensure_repo(data_root .. "/lkl/master", LKL_URL, LKL_SPARSE, "tools/lkl/include/lkl.h", go)
	end
	last_picker = pick_lkl
	docs_fzf_exec({
		"Manual & Docs (Documentation/lkl)",
		"API headers (lkl.h, lkl_host.h, lkl_config.h)",
		"Examples & tests (tools/lkl/tests)",
		"Fuzzers (binder, hid)",
		"Explore source (tools/lkl + arch/lkl)",
		"Articles & talks (LWN, MobileHackingLab, LSSNA 2025)",
	}, {
		prompt = "LKL> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = { ["default"] = function(sel)
			if not (sel and sel[1]) then return end
			local c = sel[1]
			if c:match("^Manual") then browse("docs")
			elseif c:match("^API") then browse("api")
			elseif c:match("^Examples") then browse("examples")
			elseif c:match("^Fuzzers") then browse("fuzzers")
			elseif c:match("^Explore source") then browse("source")
			else open_article() end
		end },
	})
end
-- Unicorn (CPU emulator): a sub-picker like LKL. The in-tree docs, the
-- unicorn-engine.org tutorial plus three write-ups (frozen web), and the Python
-- and Rust bindings, the C test suite and the samples browsed from a light
-- sparse checkout; "Explore source" clones the full engine. gs / :Src resolve via
-- SRC_URLS["unicorn"] elsewhere. The bindings/tests carry their own tests, so
-- each binding view shows both the binding and its tests.
-- The tutorial + three write-ups are a frozen web book in Books (WEB_BOOKS).
-- Unicorn :Docs itself is the versioned provider below (register_versioned):
-- pick a release tag, then Browse Documentation (docs/ only - clean) or Explore
-- source, which clones the whole engine AT THAT TAG so the Python/Rust bindings,
-- their tests, the C test suite and the samples are all browsable through :Src.
local pick_unicorn_articles = frozen_web_provider("unicorn-articles", "Unicorn Articles & Tutorial> ")
-- Bochs top-level entry: the manuals (the frozen bochs-docs set) and the
-- emulator source live in one place, so clicking "Bochs" no longer drops
-- straight into C++. Documentation is first (and preselected) because that is
-- what most readers reach for; "Explore source" opens the tree for gs/:Src.
-- The manuals are reached only from here (they left the Books list).
local function pick_bochs()
	docs_fzf_exec({ "Documentation (User + Developer manuals)", "Explore source" }, {
		prompt = "Bochs> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				if sel[1]:match("^Documentation") then
					pick_bochs_docs()
				else
					make_simple("bochs", simple.bochs)()
				end
			end,
		},
	})
end
local pick_decompilation = frozen_web_provider("decompilation-wiki", "Decompilation> ")
local pick_philopp = frozen_web_provider("writing-an-os-in-rust", "Writing an OS in Rust> ")
local pick_algorithmica_hpc = frozen_web_provider("algorithmica-hpc", "HPC> ")

-- ── glibc: frozen manual (docs) + per-version source (:Src) ──────────────
-- Docs are the frozen latest manual (one book, same for every release). Source
-- is per version, dynamically discovered so new glibc releases appear on their
-- own. glibc's tags are "glibc-2.39", not vN.N, so this cannot reuse the
-- generic versioned_tags helper and lists them itself.
-- sourceware is glibc's own repository: the bminor/glibc GitHub mirror stopped
-- at glibc-2.42 (checked 2026-11-30), so newer releases were invisible.
local GLIBC_URL = "https://sourceware.org/git/glibc.git"
local pick_glibc_docs = frozen_web_provider("glibc", "glibc manual> ")
local function glibc_versions(cb)
	local idx = data_root .. "/glibc/tags.txt"
	-- Versions already cloned stay selectable with no network, exactly like
	-- versioned_tags(): never refuse content that is sitting on disk.
	local function withdisk(list)
		local seen = {}
		for _, v in ipairs(list) do
			seen[v] = true
		end
		for _, d in ipairs(vim.fn.glob(data_root .. "/glibc/*", false, true)) do
			local v = vim.fs.basename(d)
			if not seen[v] and vim.fn.isdirectory(d) == 1 and v:match("^glibc%-%d") then
				seen[v] = true
				list[#list + 1] = v
			end
		end
		return list
	end
	if vim.fn.filereadable(idx) == 1 then
		return cb(withdisk(vim.fn.readfile(idx)))
	end
	local ondisk = withdisk({})
	if #ondisk > 0 and not have("git") then
		return cb(ondisk)
	end
	if not have("git") then
		return M.notify("git not found (needed to list glibc versions)", vim.log.levels.WARN)
	end
	if not mkdir(vim.fs.dirname(idx)) then
		return
	end
	M.notify("Fetching glibc versions …")
	-- Release tags only, newest first. glibc marks the in-development tree after
	-- each release with a ".9000" tag (glibc-2.42.9000); those are not releases,
	-- so drop them and keep real point releases like glibc-2.3.4.
	local cmd = "git ls-remote --tags --refs " .. shq(GLIBC_URL)
		.. " | grep -oE 'glibc-[0-9]+\\.[0-9]+(\\.[0-9]+)?$'"
		.. " | grep -vE '\\.9000$'"
		.. " | sort -Vr"
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 30000 }, function(res)
		local list = vim.split(res.stdout or "", "\n", { trimempty = true })
		vim.schedule(function()
			if #list == 0 then
				return M.notify("Could not list glibc versions:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
			vim.fn.writefile(list, idx)
			vim.fn.writefile({ cmd }, (idx:gsub("%.txt$", ".cmd"))) -- :DocsUpdate re-runs it (refresh_tags)
			cb(withdisk(list))
		end)
	end)
end
local function pick_glibc()
	glibc_versions(function(list)
		docs_fzf_exec(list, {
			prompt = "glibc version> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					if not (sel and sel[1]) then
						return
					end
					local version = sel[1]
					-- Docs are frozen and version-independent, so only offer the
					-- manual when the frozen index is actually present.
					local choices = { "Explore source" }
					if resolve_docs("glibc/index.tsv") then
						table.insert(choices, 1, "Browse Documentation")
					end
					docs_fzf_exec(choices, {
						prompt = version .. "> ",
						fzf_opts = { ["--no-multi"] = true },
						actions = {
							["default"] = function(s2)
								if not (s2 and s2[1]) then
									return
								end
								if s2[1] == "Browse Documentation" then
									return pick_glibc_docs()
								end
								-- version IS the git tag (glibc-2.39); src.open checks it out.
								return require("config.src").open("glibc/" .. version, GLIBC_URL, nil, nil, version)
							end,
						},
					})
				end,
			},
		})
	end)
end

-- ── Ghidra: versioned docs + Java API (pick a release tag, all versions) ──
-- Per release tag (Ghidra_12.2_build): the GhidraDocs tree at the tag
-- (GhidraClass tutorials, the SLEIGH/p-code manual; a sparse clone), the
-- Java API reference (the release's own javadoc, docs/GhidraAPI_javadoc.zip,
-- converted by Resources/tools/ghidra_api_build.py into <tag>/api: one page
-- per class, index.tsv, symbols.tsv, .anc), and the source at the tag.
M._ghidra = {
	repo = "https://github.com/NationalSecurityAgency/ghidra",
	-- Tags are Ghidra_N.N[.N]_build; `sort -V` ranks "12.1_build" above
	-- "12.1.4_build" ('_' > '.'), so the list is sorted on a numeric key.
	-- The command is cached beside the list (tags.cmd) for :DocsUpdate.
	tags_cmd = function()
		return "git ls-remote --tags --refs " .. shq("https://github.com/NationalSecurityAgency/ghidra")
			.. " | sed 's#.*refs/tags/##' | grep -E '^Ghidra_[0-9]+(\\.[0-9]+)*_build$'"
			.. [[ | awk '{ v = $0; sub(/^Ghidra_/, "", v); sub(/_build$/, "", v); n = split(v, a, ".");]]
			.. [[ printf "%06d.%06d.%06d.%06d\t%s\n", a[1], a[2], (n > 2 ? a[3] : 0), (n > 3 ? a[4] : 0), $0 }']]
			.. " | LC_ALL=C sort -r | cut -f2"
	end,
}
M._ghidra.dir = function(tag)
	return data_root .. "/ghidra/" .. tag
end
-- A version is on disk when its docs tree or its API set is.
M._ghidra.on_disk = function(tag)
	local dir = M._ghidra.dir(tag)
	return vim.fn.isdirectory(dir .. "/GhidraDocs") == 1 or vim.fn.filereadable(dir .. "/api/index.tsv") == 1
end
M._ghidra.ondisk_list = function()
	local out = {}
	for _, d in ipairs(vim.fn.glob(data_root .. "/ghidra/Ghidra_*", false, true)) do
		local tag = vim.fs.basename(d)
		if tag:match("^Ghidra_[%d.]+_build$") and M._ghidra.on_disk(tag) then
			out[#out + 1] = tag
		end
	end
	return vsort_desc(out)
end
-- cb(tags) newest first, from the cached tags.txt, else fetched (and
-- cached with its command); versions on disk are always included.
M._ghidra.tags = function(cb, refresh)
	local idx = data_root .. "/ghidra/tags.txt"
	local function merged(list)
		local seen, out = {}, {}
		for _, t in ipairs(list) do
			if not seen[t] then
				seen[t] = true
				out[#out + 1] = t
			end
		end
		for _, t in ipairs(M._ghidra.ondisk_list()) do
			if not seen[t] then
				seen[t] = true
				out[#out + 1] = t
			end
		end
		return vsort_desc(out)
	end
	if vim.fn.filereadable(idx) == 1 and not refresh then
		return cb(merged(vim.fn.readfile(idx)))
	end
	local local_list = M._ghidra.ondisk_list()
	if not have("git") then
		if #local_list == 0 then
			return M.notify("git not found (needed to list Ghidra versions)", vim.log.levels.WARN)
		end
		return cb(local_list)
	end
	if not mkdir(data_root .. "/ghidra") then
		return
	end
	M.notify("Fetching Ghidra versions …")
	local cmd = M._ghidra.tags_cmd()
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 30000 }, function(res)
		vim.schedule(function()
			local list = vim.split(res.stdout or "", "\n", { trimempty = true })
			if res.code ~= 0 or #list == 0 then
				if #local_list > 0 then
					M.notify("Ghidra: could not list versions - showing the " .. #local_list .. " already downloaded", vim.log.levels.INFO)
					return cb(local_list)
				end
				return M.notify("Could not list Ghidra versions:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
			end
			vim.fn.writefile(list, idx)
			vim.fn.writefile({ cmd }, data_root .. "/ghidra/tags.cmd") -- :DocsUpdate re-runs it (refresh_tags)
			cb(merged(list))
		end)
	end)
end
-- The version window: the newest tag of each of the newest M._site_window
-- major.minor lines (12.2, 12.1.4, 12.0.4, 11.4.3, 11.3.2).
M._ghidra.window = function(tags)
	local out, seen = {}, {}
	for _, t in ipairs(tags) do
		local line = t:match("^Ghidra_(%d+%.%d+)")
		if line and not seen[line] then
			seen[line] = true
			out[#out + 1] = t
			if #out >= (M._site_window or 5) then
				break
			end
		end
	end
	return out
end
-- cb(ok) once <tag>/GhidraDocs is on disk. A blobless sparse clone at the
-- tag into <dir>.tmp; its GhidraDocs (the marker) is moved in last, so a
-- killed checkout never leaves a tree that looks complete, and the API set
-- beside it (<dir>/api) is never touched.
M._ghidra.fetch_docs = function(tag, cb)
	local dir = M._ghidra.dir(tag)
	if vim.fn.isdirectory(dir .. "/GhidraDocs") == 1 then
		return cb(true)
	end
	if not have("git") then
		M.notify("git is needed to fetch the Ghidra docs", vim.log.levels.WARN)
		return cb(false)
	end
	mkdir(dir)
	M.notify("Cloning Ghidra " .. tag .. " docs … (first time)")
	local tmp = dir .. ".tmp"
	local script = table.concat({
		"rm -rf " .. shq(tmp),
		"git -c core.autocrlf=false clone -n --depth=1 --filter=blob:none --branch " .. shq(tag) .. " " .. M._ghidra.repo .. " " .. shq(tmp),
		"git -C " .. shq(tmp) .. " sparse-checkout set --no-cone /GhidraDocs",
		"git -C " .. shq(tmp) .. " checkout",
		"test -d " .. shq(tmp .. "/GhidraDocs"),
		"rm -rf " .. shq(dir .. "/.git"),
		"mv " .. shq(tmp .. "/.git") .. " " .. shq(dir .. "/.git"),
		"mv " .. shq(tmp .. "/GhidraDocs") .. " " .. shq(dir .. "/GhidraDocs"),
		"rm -rf " .. shq(tmp),
	}, " && ")
	vim.system({ "sh", "-c", script }, { text = true, timeout = 300000 }, function(r)
		vim.schedule(function()
			local ok = vim.fn.isdirectory(dir .. "/GhidraDocs") == 1
			if not ok then
				M.notify("Ghidra clone failed:\n" .. (r.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
			end
			cb(ok)
		end)
	end)
end
-- cb(api_dir or nil) once the Java API set of `tag` is built (the javadoc
-- member is range-read out of the release zip, then converted; atomic).
M._ghidra.jobs = {}
M._ghidra.ensure_api = function(tag, cb)
	local api = M._ghidra.dir(tag) .. "/api"
	if vim.fn.filereadable(api .. "/index.tsv") == 1 then
		return cb(api)
	end
	if not (have("python3") and have("pandoc")) then
		M.notify("python3 and pandoc are needed to build the Ghidra API reference", vim.log.levels.WARN)
		return cb(nil)
	end
	if M._ghidra.jobs[tag] then
		return M.notify("Docs: the Ghidra " .. tag .. " API reference is still being built", vim.log.levels.INFO)
	end
	M._ghidra.jobs[tag] = true
	M.notify("Docs: building the Ghidra " .. tag .. " Java API reference (javadoc of the release; a few minutes) …")
	vim.system({ "python3", "-I", tools_src .. "/ghidra_api_build.py", tag }, { text = true }, function(res)
		vim.schedule(function()
			M._ghidra.jobs[tag] = nil
			if vim.fn.filereadable(api .. "/index.tsv") == 1 then
				M.notify("Docs: Ghidra " .. tag .. " API reference ready")
				return cb(api)
			end
			M.notify("Ghidra API build failed:\n" .. (res.stderr or ""):sub(-400), vim.log.levels.ERROR)
			cb(nil)
		end)
	end)
end
M._ghidra.MENU = {
	"Browse documentation",
	"API reference (Java, javadoc)",
	"API index (every documented name)",
	"Search this version",
	"Explore source",
}
-- The flat menu of one version.
-- Nothing is downloaded or built for a version that is not on disk without
-- asking first (typing a version name used to clone it silently).
M._ghidra.confirm = function(tag, what, yes)
	docs_fzf_exec({ what .. "?  Yes", "No" }, {
		prompt = "Not on disk> ", -- (the row names the version; a long prompt is cut)
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if sel and sel[1] and sel[1]:match("Yes$") then
					yes()
				end
			end,
		},
	})
end
M._ghidra.menu = function(tag)
	local dir = M._ghidra.dir(tag)
	local function api_row(s)
		M._ghidra.ensure_api(tag, function(api)
			if not api then
				return
			end
			if s:match("^API reference") then
				return M._site_browse("ghidra", tag, api)
			end
			local saved = vim.b.docs_dir
			vim.b.docs_dir = api
			M.symbols()
			vim.b.docs_dir = saved
		end)
	end
	local function browse()
		return M._ghidra.fetch_docs(tag, function(ok)
			if ok then
				-- Docs only (md/html/txt): the GhidraClass tutorials and the
				-- manuals, incl. GhidraDocs/languages (the SLEIGH/p-code manual).
				-- (the *_withNotes.html presenter wrappers have no text of their own)
				pick_files(dir .. "/GhidraDocs", "-e md -e html -e txt --exclude *_withNotes.html", "Ghidra " .. tag .. " docs> ")
			end
		end)
	end
	local function run()
		last_picker = run
		docs_fzf_exec(M._ghidra.MENU, {
			prompt = "Ghidra " .. tag .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = {
				["default"] = function(sel)
					local s = sel and sel[1]
					if not s then
						return
					end
					if s == "Explore source" then
						return require("config.src").open("ghidra/" .. tag, M._ghidra.repo, nil, nil, tag)
					elseif s == "Browse documentation" then
						if vim.fn.isdirectory(dir .. "/GhidraDocs") == 1 then
							return browse()
						end
						return M._ghidra.confirm(tag, "Download the Ghidra " .. tag .. " docs (GhidraDocs, sparse clone, about 16 MB)", browse)
					elseif s == "Search this version" then
						return docs_grep({ scope = dir })
					end
					if vim.fn.filereadable(dir .. "/api/index.tsv") == 1 then
						return api_row(s)
					end
					M._ghidra.confirm(tag, "Build the Ghidra " .. tag
						.. " Java API reference (about 60 MB of javadoc from the release, then minutes of conversion)",
						function() api_row(s) end)
				end,
			},
		})
	end
	run()
end

local function pick_ghidra()
	M._ghidra.tags(function(tags)
		local rows = {}
		for i, t in ipairs(tags) do
			rows[i] = M._ghidra.on_disk(t) and (t .. " ✓") or t
		end
		local function run()
			last_picker = run
			docs_fzf_exec(rows, {
				prompt = "Ghidra version> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						if sel and sel[1] then
							M._ghidra.menu((sel[1]:gsub(" ✓$", "")))
						end
					end,
				},
			})
		end
		run()
	end)
end
M._ghidra.pick = pick_ghidra

-- ── Multiboot / Multiboot2 boot protocol specs (GNU GRUB, rendered) ───────
local function pick_multiboot()
	if not (have("curl") and have("pandoc")) then
		return M.notify("curl and pandoc are needed for the Multiboot specs", vim.log.levels.WARN)
	end
	local specs = {
		["Multiboot (v1)"] = "https://www.gnu.org/software/grub/manual/multiboot/multiboot.html",
		["Multiboot2"] = "https://www.gnu.org/software/grub/manual/multiboot2/multiboot.html",
	}
	local function row(name)
		return { title = name, key = specs[name] .. M._web_rev, ft = "markdown", set = "Multiboot",
			cmd = M._web_render_cmd(specs[name], "body", "texinfo,abs") }
	end
	M._fly_register("Multiboot", vim.tbl_map(row, vim.tbl_keys(specs)))
	docs_fzf_exec(vim.tbl_keys(specs), {
		prompt = "Multiboot> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if sel and sel[1] and specs[sel[1]] then
					M._fly_open(row(sel[1]))
				end
			end,
		},
	})
end

-- ── pydoc: docs for any installed Python package (pexpect, requests, …) ───
-- Lazily covers third-party packages that the cpython stdlib docs don't have.
local function pick_pydoc()
	-- every installed distribution -> its modules -> the page; source and
	-- online docs per package (lua/config/docs/pydoc.lua)
	return M._pydoc_browser()
end

-- man-page / web providers rendered inline (no clone).
-- The preview of a man page row: the page as rendered (and cached) by its
-- open, rendered now when it never was (the same command the open runs).
M._man_preview = function(sec, name)
	local row = M._man_row(sec, name)
	if not (row and row.key) then
		return false
	end
	local cf = M._render_cache(row.key)
	if vim.fn.getfsize(cf) <= 0 and row.cmd then
		-- (as render_shell caches it: trailing blank lines dropped, a clean
		-- exit only)
		local res = vim.system({ "sh", "-c", row.cmd }, { text = true, timeout = 10000 }):wait()
		local out = vim.split(res.stdout or "", "\n")
		while #out > 0 and out[#out]:match("^%s*$") do
			out[#out] = nil
		end
		if res.code ~= 0 or #out == 0 then
			return { fly = true, title = row.title, lines = M._fly_placeholder(row) }
		end
		pcall(function()
			mkdir(vim.fs.dirname(cf), true)
			vim.fn.writefile(out, cf)
		end)
		M._rendered_add(cf, "man", row.title, row.key, row.set)
	end
	return { path = cf, webcache = true, listed = true, lnum = 1, title = row.title }
end
local function man_provider(cmd, title)
	return function()
		-- `man ld` is `man 1 ld`: the man 1 row, so one cache file and one
		-- :DocsFile entry for the page whichever way it is opened
		local name = cmd:match("^man (%S+)$")
		if not name then
			return render_shell("MANWIDTH=90 " .. cmd:gsub("^man ", "man --nh --nj ") .. " 2>/dev/null | col -bx", title, "man", "man:" .. cmd, title)
		end
		M._fly_open(M._man_row(1, name))
	end
end

-- ── generic chaptered-PDF provider (C/C++ ISO working drafts) ────────────
-- Fetch the PDF, split by the PDF outline into
-- per-clause text files (pdftotext -layout), stripping the ISO running
-- header / page numbers. Browsable, and <leader>fs gives the clause TOC.

local STD_URLS = {
	["c-draft"] = "https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf",
	["cpp-draft"] = "https://www.open-std.org/jtc1/sc22/wg21/docs/papers/2023/n4950.pdf",
	["dwarf5"] = "https://dwarfstd.org/doc/DWARF5.pdf",
	["x86-64-abi"] = "https://gitlab.com/x86-psABIs/x86-64-ABI/-/jobs/artifacts/master/raw/x86-64-ABI/abi.pdf?job=build",
	-- Drepper's "ELF Handling For Thread-Local Storage" (7 chapters by outline).
	["tls"] = "https://www.uclibc.org/docs/tls.pdf",
	-- SPDM (Security Protocol and Data Model) Specification (DMTF DSP0274,
	-- release 1.4.0): device attestation / measurement / secure sessions.
	["spdm"] = "https://www.dmtf.org/sites/default/files/standards/documents/DSP0274_1.4.0.pdf",
}

-- How pdf_build.sh splits a spec ("" = by outline clause): SPDM's clause 10 is
-- 150 pages, so it is split by section (one file per message, "10.2
-- GET_VERSION request and VERSION response messages").
M._pdf_split = { spdm = "sections" }
-- pick_pdf(name, prompt[, url]): browse a built spec cache, else fetch+split it.
-- `url` overrides STD_URLS[name] for specs whose download link is resolved at
-- build time (the Arm SystemReady docs, whose PDF URL comes from Arm's doc
-- service JSON). Browsing a already-built cache never needs the URL.
local function pick_pdf(name, prompt, url)
	local out = data_root .. "/std/" .. name
	local pdf = tools_dir .. "/" .. name .. ".pdf"
	local function browse()
		pick_files(out, "-e txt", prompt)
	end
	-- Browse a built cache first; the fetch/split tools are only needed to build.
	if vim.fn.filereadable(out .. "/.complete") == 1 then
		return browse()
	end
	for _, t in ipairs({ "curl", "mutool", "pdftotext", "pdfinfo" }) do
		if not have(t) then
			return M.notify(t .. " needed to build " .. name, vim.log.levels.WARN)
		end
	end
	mkdir(out)
	M.notify("Fetching + splitting " .. name .. " … (first time)")
	vim.system({ "sh", "-c", tool_script("pdf_build.sh"), "pdf", pdf, out, url or STD_URLS[name], M._pdf_split[name] or "" }, { text = true, timeout = 900000 }, function(res)
		vim.schedule(function()
			if vim.fn.filereadable(out .. "/.complete") == 1 then
				browse()
			else
				M.notify(name .. " build failed:\n" .. (res.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
			end
		end)
	end)
end

-- GDB: source (binutils-gdb, versioned by gdb-*-release tags), the single-page
-- User Manual (PDF, split like the other specs), and the Internals Manual
-- (a MoinMoin wiki on sourceware, opened in the browser rather than frozen).
local GDB_SRC_URL = "https://sourceware.org/git/binutils-gdb.git"
local function pick_gdb()
	docs_fzf_exec({ "User Manual (Debugging with GDB)", "Python API (gdb module)", "Internals Manual (wiki)", "Explore source (by version)" }, {
		prompt = "GDB> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				if sel[1]:match("^User Manual") then
					-- one page per node, per release (gdb-manual-<v>); the PDF split
					-- (std/gdb-manual) it replaces had no anchors, no index and
					-- pdftotext's layout
					return M._gdbman.pick() -- lua/config/docs/gdbpy.lua
				end
				if sel[1]:match("^Python API") then
					return M._gdbpy.pick() -- lua/config/docs/gdbpy.lua
				end
				if sel[1]:match("^Internals") then
					local url = "https://sourceware.org/gdb/wiki/Internals"
					if vim.ui.open and pcall(vim.ui.open, url) then
						return M.notify("Opened GDB Internals wiki in the browser")
					end
					return M.notify("GDB Internals: " .. url)
				end
				-- Explore source, versioned (gdb-N.N-release tags, newest first).
				versioned_tags("gdb", GDB_SRC_URL, { tagre = "gdb-[0-9.]+-release", diskpat = "^gdb%-%d" }, function(list)
					docs_fzf_exec(list, {
						prompt = "GDB version> ",
						fzf_opts = { ["--no-multi"] = true },
						actions = {
							["default"] = function(v)
								if v and v[1] then
									require("config.src").open("gdb/" .. v[1], GDB_SRC_URL, nil, nil, v[1])
								end
							end,
						},
					})
				end)
			end,
		},
	})
end
VERSIONED_PICK.gdb = pick_gdb
-- GDB's Python API manual, a frozen set per release (gdb-python-<version>):
-- version picker -> nodes / API index / search. lua/config/docs/gdbpy.lua
require("config.docs.gdbpy").setup(M, {
	frozen_root = frozen_root,
	docs_fzf_exec = function(...) return docs_fzf_exec(...) end,
	set_last_picker = function(f) last_picker = f end,
	frozen_nested = frozen_nested_provider,
	frozen_web = frozen_web_provider,
})
for _, v in ipairs(M._gdbpy.versions()) do
	VERSIONED_PICK["gdb-python-" .. v] = function() return M._gdbpy.pick() end -- :V on a page
end
for _, v in ipairs(M._gdbman.versions()) do
	VERSIONED_PICK["gdb-manual-" .. v] = function() return M._gdbman.pick() end
end

-- ── GCC manuals ───────────────────────────────────────────────────────────
-- The published HTML of the newest release (gcc.gnu.org/onlinedocs/gcc-X.Y.Z:
-- the GCC user manual, CPP, GCC internals) as frozen sets (gcc-manual,
-- gcc-cpp, gcc-internals; Resources/tools/texinfo_set_idx.py + docsbuild.py),
-- with their Option/Concept indices as symbols. "master" renders the
-- development manuals from a sparse clone with makeinfo, versioned by the
-- tree's own gcc/BASE-VER (it used to claim a hard-coded 15.0.0).
local function pick_gcc()
	local idx = resolve_docs("gcc-manual/index.tsv") or (frozen_root .. "/gcc-manual/index.tsv")
	local rel = vim.fn.filereadable(idx) == 1 and (vim.fn.readfile(idx, "", 1)[1] or ""):match("/gcc%-(%d[%d.]*)/") or "?"
	local frozen = {
		{ "GCC " .. rel .. " user manual (gcc)", frozen_web_provider("gcc-manual", "GCC " .. rel .. " manual> ") },
		{ "GCC " .. rel .. " preprocessor (cpp)", frozen_web_provider("gcc-cpp", "CPP " .. rel .. "> ") },
		{ "GCC " .. rel .. " internals (gccint)", frozen_web_provider("gcc-internals", "GCC " .. rel .. " internals> ") },
	}
	frozen[#frozen + 1] = { "Development manuals (master, rendered with makeinfo)", function()
		if not (have("git") and have("makeinfo")) then
			return M.notify("git and makeinfo (texinfo) are needed for the GCC master manuals", vim.log.levels.WARN)
		end
		local docs = {
			["GCC Internals (gccint), master"] = "gccint.texi",
			["GCC user manual (gcc), master"] = "gcc.texi",
			["CPP (preprocessor), master"] = "cpp.texi",
		}
		-- /libiberty/at-file.texi: gcc.texi @includes it via srcdir; /gcc/BASE-VER
		-- is the version the tree is (what gcc's own Makefile puts in gcc-vers.texi).
		ensure_repo(data_root .. "/gcc", "https://github.com/gcc-mirror/gcc", "/gcc/doc /gcc/BASE-VER /libiberty/at-file.texi", "gcc/doc", function(d)
			local function row(name)
				local cmd = table.concat({
					"cd " .. shq(d .. "/gcc/doc"),
					-- @set srcdir ..: invoke.texi does `@include @value{srcdir}/../libiberty/at-file.texi`.
					"ver=$(cat ../BASE-VER 2>/dev/null || echo unknown)",
					"printf '@set version-GCC %s\\n@set BUGURL https://gcc.gnu.org/bugs/\\n@clear DEVELOPMENT\\n@set srcdir ..\\n' \"$ver\" > gcc-vers.texi",
					"makeinfo --no-split --plaintext -I include " .. shq(docs[name]),
				}, " && ")
				return { title = name, key = "gcc:" .. docs[name], ft = "text", cmd = cmd, set = "GCC" }
			end
			local rows = {}
			for name in pairs(docs) do
				rows[#rows + 1] = row(name)
			end
			M._fly_register("GCC", rows)
			docs_fzf_exec(vim.tbl_keys(docs), {
				prompt = "GCC master> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if sel and sel[1] and docs[sel[1]] then
						M._fly_open(row(sel[1]))
					end
				end },
			})
		end)
	end }
	return M._choice_menu("GCC> ", frozen)()
end

-- ── Android Common Kernel (versioned): binder + drivers + kernel docs ────
-- The attack surface for Android kernel research: drivers/android (binder),
-- drivers/staging/android (ashmem/ion), and the admin-guide/driver-api/
-- dev-tools (kasan, kcov) docs, at a chosen ACK branch (android14-6.1, …).
local function pick_android_kernel()
	if not (have("git") and have("fd")) then
		return M.notify("git and fd are needed for the Android kernel", vim.log.levels.WARN)
	end
	local repo = "https://github.com/aosp-mirror/kernel_common"
	vim.system({ "sh", "-c", "git ls-remote --heads " .. repo .. " | sed 's#.*refs/heads/##' | grep -E '^android[0-9]+-[0-9]+\\.[0-9]+$' | sort -Vr" }, { text = true, timeout = 30000 }, function(res)
		vim.schedule(function()
			local branches = vim.split(res.stdout or "", "\n", { trimempty = true })
			if #branches == 0 then
				return M.notify("Android kernel: could not list branches", vim.log.levels.WARN)
			end
			docs_fzf_exec(branches, {
				prompt = "Android kernel (ACK)> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						if not (sel and sel[1]) then
							return
						end
						local br = sel[1]
						local dir = data_root .. "/android-kernel/" .. br
						-- The whole Documentation tree, not three subtrees of it: the
						-- old set took admin-guide, driver-api and dev-tools and left
						-- out userspace-api, networking, filesystems, bpf, core-api,
						-- mm, trace and the rest, which is most of what a reader wants.
						-- No source: drivers/android is code, so it belongs to :Src
						-- (VERSIONED routes this provider to kernel_common at the same
						-- branch), and listing 14 .c/.h files here only buried the docs.
						-- Marker is a subtree the OLD three-directory sparse set never
						-- had, so a cache made by the previous version fails the check
						-- and is re-fetched with the full tree, instead of looking
						-- complete forever.
						local marker = dir .. "/Documentation/userspace-api"
						local sparse = "/Documentation"
						local function browse()
							pick_files(dir, "-e rst -e md -e txt", "ACK " .. br .. "> ")
						end
						if vim.fn.isdirectory(marker) == 1 then
							return browse()
						end
						mkdir(vim.fs.dirname(dir))
						M.notify("Cloning Android kernel " .. br .. " … (first time)")
						-- Kill-atomic (tmp+mv), like ensure_repo/ensure_docs.
						local tmp = dir .. ".tmp"
						local script = table.concat({
							"rm -rf " .. shq(tmp) .. " " .. shq(dir),
							"git -c core.autocrlf=false clone -n --depth=1 --filter=blob:none --branch " .. shq(br) .. " " .. repo .. " " .. shq(tmp),
							"git -C " .. shq(tmp) .. " sparse-checkout set --no-cone " .. table.concat(vim.tbl_map(shq, vim.split(sparse, " ", { trimempty = true })), " "),
							"git -C " .. shq(tmp) .. " checkout",
							"mv " .. shq(tmp) .. " " .. shq(dir),
						}, " && ")
						vim.system({ "sh", "-c", script }, { text = true, timeout = 300000 }, function(r2)
							vim.schedule(function()
								if vim.fn.isdirectory(marker) == 1 then
									browse()
								else
									M.notify("Android kernel clone failed:\n" .. (r2.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
								end
							end)
						end)
					end,
				},
			})
		end)
	end)
end

-- ── Rust: pick one of the official mdbooks and browse its Markdown ───────
-- The Rust *reference* (the rust-lang books moved to Books -> Rust).
-- A small fixed menu: items = { { label, fn }, ... }; picking one runs fn.
-- items: { label, run[, preview] }; `preview()` -> the row's preview info
-- (M._menu_previewer), e.g. M._man_preview for a man page row.
M._choice_menu = function(prompt, items)
	return function()
		local any = false
		for _, it in ipairs(items) do
			any = any or it[3] ~= nil
		end
		docs_fzf_exec(vim.tbl_map(function(it) return it[1] end, items), {
			prompt = prompt,
			fzf_opts = { ["--no-multi"] = true },
			preview_row = any and function(row)
				for _, it in ipairs(items) do
					if it[1] == row and it[3] then
						return it[3]()
					end
				end
				return false
			end or nil,
			actions = { ["default"] = function(sel)
				for _, it in ipairs(items) do
					if sel and sel[1] == it[1] then
						return it[2]()
					end
				end
			end },
		})
	end
end

-- ── binutils: the analysis tools, rendered from their man pages ──────────
local function pick_binutils()
	if not have("man") then
		return M.notify("man not found", vim.log.levels.WARN)
	end
	-- The GNU manuals (frozen, sourceware.org) first, then each tool's man page.
	local manuals = {
		["Manual: GNU Binutils (objdump, readelf, nm, objcopy, ...)"] = frozen_web_provider("gnu-binutils", "GNU Binutils manual> "),
		["Manual: GNU gprof"] = frozen_web_provider("gnu-gprof", "GNU gprof manual> "),
		["Manual: GNU ld (linker scripts, options)"] = frozen_web_provider("gnu-ld", "GNU ld manual> "),
		["Manual: GNU as (directives, machine dependencies)"] = frozen_web_provider("gnu-as", "GNU as manual> "),
	}
	local rows = vim.tbl_keys(manuals)
	table.sort(rows)
	vim.list_extend(rows, M._BINUTILS)
	docs_fzf_exec(rows, {
		prompt = "binutils> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if sel and manuals[sel[1]] then
					return manuals[sel[1]]()
				end
				if sel and sel[1] then
					-- man 1 <tool>: the man 1 picker's own key, so one cache file
					M._fly_open(M._man_row(1, sel[1], nil, "binutils"))
				end
			end,
		},
	})
end

-- ── SQLite C API: the fully-documented sqlite3.h header (rendered as C) ──
local function pick_sqlite()
	if not have("git") then
		return M.notify("git needed for the SQLite API", vim.log.levels.WARN)
	end
	ensure_repo(data_root .. "/sqlite", "https://github.com/sqlite/sqlite", "/src/sqlite.h.in", "src", function(d)
		local f = d .. "/src/sqlite.h.in"
		if vim.fn.filereadable(f) == 1 then
			-- open_file, like a :DocsGrep / :DocsFile hit on it, so both show
			-- the header with one filetype
			open_file(f)
		else
			M.notify("sqlite header not found", vim.log.levels.WARN)
		end
	end)
end

-- ── local book library (epub/pdf), grouped by subject module ─────────────
-- One :Docs entry per module (books-<key>): pick a book, then a chapter. epub
-- is preferred over pdf when a book exists as both (reflowed text/code splits
-- into cleaner chapters). Duplicate copies are collapsed to one file.
local BOOKS = {
	{ module = "Rust", key = "books-rust", items = {
		{ title = "Rust by Example", fmt = "mdbook", url = "https://github.com/rust-lang/rust-by-example" },
		{ title = "Learn Rust With Entirely Too Many Linked Lists", fmt = "mdbook", url = "https://github.com/rust-unofficial/too-many-lists" },
	} },
	{ module = "Operating Systems", key = "books-os", items = {
		-- https://www.cs.cmu.edu/~410-s07/p4/p4-boot.pdf (CMU 15-410, 2007)
		{ title = "Writing a Bootloader from Scratch (CMU 15-410)", fmt = "pdf", file = "CMU 15-410 Project 4 - Writing a Bootloader from Scratch.pdf" },
	} },
	{ module = "Compilers", key = "books-compilers", items = {
		{ title = "SAT/SMT by Example (Yurichev)", fmt = "pdf", slug = "sat-smt-by-example", file = "SAT_SMT_by_example.pdf" },
	} },
	{ module = "Containers", key = "books-container", items = {
		{ title = "Build Your Own Docker (CodeCrafters)", fmt = "md", slug = "build-your-own-docker", file = "https://github.com/codecrafters-io/build-your-own-docker" },
	} },
	{ module = "Databases", key = "books-db", items = {
		{ title = "Build Your Own SQLite (CodeCrafters)", fmt = "md", slug = "build-your-own-sqlite", file = "https://github.com/codecrafters-io/build-your-own-sqlite" },
	} },
	{ module = "Linux / Drivers", key = "books-linux", items = {
		{ title = "Linux Insides (0xAX)", fmt = "md", slug = "linux-insides", file = "https://github.com/0xAX/linux-insides" },
		-- LDD3 (CC BY-SA 2.0), one PDF per chapter; docsbuild.py update ldd3 (ldd3_build.py)
		{ title = "Linux Device Drivers, 3rd Edition (LDD3)", fmt = "pdf", slug = "ldd3", file = "https://www.oreilly.com/openbook/linuxdrive3/book/" },
	} },
	{ module = "Security", key = "books-security", items = {
		{ title = "Linternals + Kernel Exploitation (sam4k)", fmt = "md", slug = "linternals-sam4k", file = "https://sam4k.com/linternals/" },
		{ title = "Nightmare: Binary Exploitation Course", fmt = "md", slug = "nightmare-binary-exploitation", file = "https://github.com/guyinatuxedo/nightmare" },
		{ title = "Heap Exploitation (Dhaval Kapil)", fmt = "md", slug = "heap-exploitation-dhaval-kapil", file = "https://github.com/DhavalKapil/heap-exploitation" },
		{ title = "ir0nstone: Binary Exploitation Notes", fmt = "md", slug = "ir0nstone-binary-exploitation", file = "https://github.com/ir0nstone/cybersec-notes" },
		-- "Tame the (q)emu: debug firmware on custom emulated board" (Cauquil, SSTIC 2024), one
		-- section per file; rebuilt by pdf_build.sh book mode (docsbuild.py BOOK_BUILDERS)
		{ title = "Tame the (Q)emu: debug firmware on custom emulated board (SSTIC 2024)", fmt = "pdf", slug = "tame-the-qemu-sstic-2024", file = "https://www.sstic.org/media/SSTIC2024/SSTIC-actes/tame_the_qemu_debug_firmware_on_custom_emulated_bo/SSTIC2024-Article-tame_the_qemu_debug_firmware_on_custom_emulated_board-cauquil_gwqDg32.pdf", prompt = "Tame the (Q)emu" },
	} },
	{ module = "Version Control", key = "books-vcs", items = {
		{ title = "Build Your Own Git (CodeCrafters)", fmt = "md", slug = "build-your-own-git", file = "https://github.com/codecrafters-io/build-your-own-git" },
	} },
}

local function book_slug(t)
	return (t:lower():gsub("[^%w]+", "-"):gsub("^%-+", ""):gsub("%-+$", ""))
end

-- Ensure a book is converted+split, then open its chapter picker.
-- Books are pre-built and committed under Resources/docs (books/ for epub+pdf,
-- rust/ for the mdBooks), so this just browses the frozen chapters - no build.
-- Browse an mdBook in SUMMARY.md reading order. A plain file list (pick_files)
-- sorts alphabetically, which scrambles a book whose filenames do not sort into
-- reading order (too-many-lists: first-drop/first-final come before
-- first-layout/first-new). Parse SUMMARY.md's "[Title](file.md)" links in their
-- listed order, prefix each nested chapter with its part ("A Bad Stack / Push")
-- so labels are unique and show the hierarchy, and open the chosen file. Falls
-- back to the file list if there is no usable SUMMARY.md.
-- `numbered` (opt-in): show mdBook-style section numbers ("2.2.1. Title",
-- indented by depth) instead of the "Section / Title" prefix. Used for books
-- whose SUMMARY is a clean nested list (Aya).
-- The chapters of an mdBook, read from its SUMMARY.md as mdBook reads it:
-- prefix chapters ("[Introduction](index.md)" with no list marker, before the
-- first list), the numbered chapters (list items, nested by indentation),
-- part titles ("# Part") between them, and suffix chapters after them. A
-- draft chapter ("- [Title]()") and a missing file have no page. Returns
-- { { ilen, title, path, kind = "prefix"|"numbered"|"suffix", part } },
-- and the indentation unit of the nesting. The list-only parse used to drop
-- the prefix chapters: Rust by Example's Introduction was unreachable.
M._mdbook_rows = function(dir)
	local rows, unit, part, seen_list = {}, nil, nil, false
	local ok, lines = pcall(vim.fn.readfile, dir .. "/SUMMARY.md")
	local first_heading = true
	for _, ln in ipairs(ok and lines or {}) do
		local h = ln:match("^#+%s+(.-)%s*$")
		if h then
			-- the first heading is the file's own title ("# Summary")
			if not first_heading then
				part = h
			end
			first_heading = false
		else
			local indent, marker, rest = ln:match("^([ \t]*)([%*%-+]?)%s*(%[.*)$")
			local title, file
			if rest then
				title, file = rest:match("^%[(.-)%]%(%s*<?([^)>]-)>?%s*%)")
			end
			if title then
				local kind = marker ~= "" and "numbered" or (seen_list and "suffix" or "prefix")
				if marker ~= "" then
					seen_list = true
				end
				file = file:gsub("#.*$", ""):gsub("^%./", "")
				local path = file ~= "" and (dir .. "/" .. file) or nil
				if path and file:match("%.md$") and vim.fn.filereadable(path) == 1 then
					local ilen = marker ~= "" and #(indent:gsub("\t", "    ")) or 0
					rows[#rows + 1] = { ilen = ilen, title = title:gsub("\\(%p)", "%1"), path = path, kind = kind, part = part }
					if ilen > 0 then
						unit = math.min(unit or ilen, ilen)
					end
				end
			end
		end
	end
	return rows, unit
end
-- path -> chapter title of an mdBook (for :DocsFile labels).
M._mdbook_titles = function(dir)
	local t = {}
	for _, r in ipairs(M._mdbook_rows(dir)) do
		t[r.path] = t[r.path] or r.title
	end
	return t
end

-- For a :DocsFile row of `rel` under `root`, when `root` is an mdBook's src
-- (it holds SUMMARY.md): the book's name (the directory above src,
-- "rust-by-example", not "src") and the chapter's SUMMARY title (nil for a
-- file SUMMARY does not list). nil for anything that is not an mdBook.
-- Titles are memoised per book.
M._mdbook_label = function(root, rel)
	if vim.fn.filereadable(root .. "/SUMMARY.md") ~= 1 then
		return nil
	end
	M._mdbook_memo = M._mdbook_memo or {}
	local t = M._mdbook_memo[root]
	if not t then
		t = M._mdbook_titles(root)
		M._mdbook_memo[root] = t
	end
	local book = vim.fs.basename(root)
	if book == "src" then
		book = vim.fs.basename(vim.fs.dirname(root))
	end
	return book, t[root .. "/" .. rel] or t[vim.fs.normalize(root .. "/" .. rel)]
end

local function pick_mdbook(dir, prompt, numbered)
	local summary = dir .. "/SUMMARY.md"
	if vim.fn.filereadable(summary) ~= 1 then
		return pick_files(dir, "-e md", prompt)
	end
	local rows, unit = M._mdbook_rows(dir)
	if #rows == 0 then
		return pick_files(dir, "-e md", prompt)
	end
	unit = unit or 2
	local entries, map, section, counters = {}, {}, nil, {}
	for _, r in ipairs(rows) do
		local disp
		if r.kind ~= "numbered" then
			disp = r.title -- a prefix / suffix chapter: unnumbered, top level
		elseif numbered then
			local d = math.floor(r.ilen / unit)
			counters[d + 1] = (counters[d + 1] or 0) + 1
			for i = d + 2, #counters do
				counters[i] = nil
			end
			local parts = {}
			for i = 1, d + 1 do
				parts[i] = tostring(counters[i] or 1)
			end
			disp = string.rep("  ", d) .. table.concat(parts, ".") .. ". " .. r.title
		else
			local nested = r.ilen > 0
			disp = (nested and section) and (section .. " / " .. r.title) or r.title
			if not nested then
				section = r.title
			end
		end
		local base, k = disp, 2
		while map[disp] do
			disp = base .. " (" .. k .. ")"
			k = k + 1
		end
		entries[#entries + 1] = disp
		map[disp] = r.path
	end
	-- remember this picker so ctrl-g in an opened chapter reopens the SUMMARY-ordered
	-- chapter list (not the book list one level up), like pick_files does.
	last_picker = function()
		pick_mdbook(dir, prompt, numbered)
	end
	docs_fzf_exec(entries, {
		prompt = prompt,
		fzf_opts = { ["--no-multi"] = true },
		-- the chapter as open_file shows it
		previewer = M._previewer_spec(function(row)
			return map[row] and { path = map[row], listed = true, lnum = 1 } or nil
		end),
		actions = {
			["default"] = function(sel)
				if sel and sel[1] and map[sel[1]] then
					open_file(map[sel[1]])
				end
			end,
		},
	})
end

-- A project tree that holds an mdBook among other docs (LibAFL: the book in
-- docs/src, crate/util READMEs, MIGRATION.md, the fuzzers/ examples), as one
-- list: the book in SUMMARY.md order with its chapter titles ("Book: Core
-- Concepts / Executor"; the unlisted prefix chapters too), then every other
-- document by path, then each example's README as "Example: fuzzers/...".
-- o.summary: SUMMARY.md relative to dir; o.exts: extensions listed;
-- o.examples: the directory whose READMEs are the examples; o.skip: other
-- top-level names to leave out.
M._book_tree_rows = function(dir, o)
	local rows, inbook = {}, {}
	local sdir = vim.fs.dirname(dir .. "/" .. o.summary)
	local section
	if vim.fn.filereadable(dir .. "/" .. o.summary) == 1 then
		for _, ln in ipairs(vim.fn.readfile(dir .. "/" .. o.summary)) do
			local indent, title, file = ln:match("^([ \t]*)[%*%-+]?%s*%[(.-)%]%(([^)]-%.md)[^)]*%)")
			if title and file then
				local path = vim.fs.normalize(sdir .. "/" .. (file:gsub("#.*$", "")))
				if vim.fn.filereadable(path) == 1 and not inbook[path] then
					local nested = #indent > 0
					title = title:gsub("`", "")
					local disp = "Book: " .. ((nested and section) and (section .. " / " .. title) or title)
					if not nested then
						section = title
					end
					inbook[path] = true
					rows[#rows + 1] = { disp = disp, path = path }
				end
			end
		end
	end
	local exts, docs, examples = {}, {}, {}
	for _, e in ipairs(o.exts or { "md" }) do exts[e] = true end
	local skip = { [".git"] = true }
	for _, x in ipairs(o.skip or {}) do skip[x] = true end
	for name, t in vim.fs.dir(dir, { depth = 8, skip = function(d)
		local base = vim.fs.basename(d)
		return not skip[d] and base:sub(1, 1) ~= "." and base ~= "node_modules" and base ~= "target"
	end }) do
		local path = dir .. "/" .. name
		if t == "file" and exts[name:match("%.(%w+)$") or ""] and not inbook[path] then
			if o.examples and vim.startswith(name, o.examples .. "/") then
				if vim.fs.basename(name) == "README.md" then
					local where = vim.fs.dirname(name)
					examples[#examples + 1] = { disp = "Example: " .. (where == o.examples and (where .. " (overview)") or where), path = path }
				end
			else
				docs[#docs + 1] = { disp = name, path = path }
			end
		end
	end
	local by = function(a, b) return a.disp < b.disp end
	table.sort(docs, by)
	table.sort(examples, by)
	vim.list_extend(rows, docs)
	vim.list_extend(rows, examples)
	return rows
end

M._pick_book_tree = function(dir, o, prompt)
	local rows = M._book_tree_rows(dir, o)
	if #rows == 0 then
		return pick_files(dir, "-e md", prompt)
	end
	local map, entries = {}, {}
	for _, r in ipairs(rows) do
		local d, k = r.disp, 2
		while map[d] do
			d = r.disp .. " (" .. k .. ")"
			k = k + 1
		end
		map[d] = r.path
		entries[#entries + 1] = d
	end
	prewarm_convcache(dir)
	last_picker = function() M._pick_book_tree(dir, o, prompt) end
	docs_fzf_exec(entries, {
		prompt = prompt,
		fzf_opts = { ["--no-multi"] = true },
		previewer = M._previewer_spec(function(row)
			return map[row] and { path = map[row], listed = true, lnum = 1 } or nil
		end),
		actions = {
			["default"] = function(sel)
				if sel and sel[1] and map[sel[1]] then
					open_file(map[sel[1]])
				end
			end,
		},
	})
end

local function ensure_book(mkey, entry)
	if entry.fmt == "mdbook" then
		-- The rust-lang mdBooks are committed under Resources/docs/rust;
		-- resolve_docs falls back to a cache copy if one was ever built there.
		local d = resolve_docs("rust/" .. entry.url:match("([^/]+)$") .. "/src") or (frozen_root .. "/rust/" .. entry.url:match("([^/]+)$") .. "/src")
		return pick_mdbook(d, (entry.prompt or entry.title) .. "> ")
	end
	local rel = "books/" .. mkey .. "/" .. (entry.slug or book_slug(entry.title))
	local out = resolve_docs(rel) or (frozen_root .. "/" .. rel)
	-- "md" books come from a git repo of markdown (a course or tutorial set)
	-- rather than an epub or pdf; the chapters are already markdown.
	-- (`prompt`: a short name for the chapter picker of a book whose title
	-- is too long for one, so the prompt is never cut)
	pick_files(out, (entry.fmt == "epub" or entry.fmt == "md") and "-e md" or "-e md -e txt", (entry.prompt or entry.title) .. "> ")
end

-- ELF (TIS): the TIS ELF specification. It is a frozen PDF chapter book like the
-- ones in Books, but it lives at the top level next to the man-page manuals
-- (readelf/objdump, ld, as, elf(5)) because that is where a reader reaches for
-- the format definition, not among the tutorials.
local function pick_elf_tis()
	local out = resolve_docs("books/books-compilers/elf-specification")
		or (frozen_root .. "/books/books-compilers/elf-specification")
	pick_files(out, "-e md -e txt", "ELF (TIS)> ")
end

-- Aya: the book (aya-rs.dev) and the crate reference (docs.rs) under one entry.
local function pick_aya()
	docs_fzf_exec({ "Book (aya-rs.dev)", "Crate reference (docs.rs)" }, {
		prompt = "Aya> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				if sel[1]:match("^Book") then
					-- the Aya book is an mdBook; browse it in SUMMARY order with
					-- mdBook section numbers (1., 2.1., 2.2.1.), not a flat file list.
					local spec = simple.aya
					local found = resolve_docs("aya/master", spec.marker)
					if found then
						return pick_mdbook(found .. "/src", spec.prompt, true)
					end
					if not have("git") then
						return M.notify("git not found (needed to fetch Aya docs)", vim.log.levels.WARN)
					end
					ensure_repo(data_root .. "/aya/master", spec.url, spec.sparse, spec.marker, function(d)
						pick_mdbook(d .. "/src", spec.prompt, true)
					end)
				else
					pick_aya_api()
				end
			end,
		},
	})
end

-- Book-shaped web providers: read cover to cover like a book, so they belong in
-- the same list as the epub/pdf ones even though they are frozen web caches
-- rather than converted chapters. Their on-disk layout is unchanged.
-- `key` is the provider's LOCATION key (usually its on-disk dir under
-- Resources/docs), so :Docs list can report each web book's own frozen status
-- and page count instead of guessing from the title. Keep it in sync with the
-- LOCATION.<key> entries below.
-- Rust std (doc.rust-lang.org/std): a frozen rustdoc site. The top picker
-- mirrors the std sidebar (an overview, the item categories, the sibling
-- crates, and a search-all); category items drill into their frozen pages, and
-- gd then cross-navigates the ~2000 frozen item pages offline (follow_link
-- resolves an absolute doc.rust-lang.org link to its cached copy). Rebuilt (to
-- update) with Resources/tools/rust_std_build.sh.
local function pick_rust_std()
	local root = resolve_docs("rust-std") or (frozen_root .. "/rust-std")
	local function open_url(url, title)
		local cf = resolve_docs(".webcache/" .. vim.fn.sha256((url:gsub("#.*$", ""))) .. ".txt")
		if not cf then
			return M.notify((title or url) .. ": not in the frozen cache", vim.log.levels.WARN)
		end
		M._pending_anchor = url:match("#(.+)$") -- (opened at the place the row names)
		M._page(cf, root, title or url)
	end
	local function list_tsv(rel, prompt)
		local f = root .. "/" .. rel
		if vim.fn.filereadable(f) ~= 1 then
			return M.notify("Rust std: " .. rel .. " missing", vim.log.levels.WARN)
		end
		-- ctrl-g from an item page returns to the top-level std menu, not this
		-- category subpicker (Primitives/Modules/Macros/...).
		last_picker = pick_rust_std
		docs_fzf_exec(vim.fn.readfile(f), {
			prompt = prompt,
			fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
			preview_dir = root,
			actions = {
				["default"] = function(sel)
					if not (sel and sel[1]) then
						return
					end
					local t, u = sel[1]:match("^([^\t]+)\t(.+)$")
					if u then
						open_url(u, t)
					end
				end,
			},
		})
	end
	last_picker = pick_rust_std
	local D = "https://doc.rust-lang.org/"
	local menu = {
		"The Rust Standard Library (overview)",
		"Primitive Types", "Modules", "Macros", "Keywords",
		"Search all std items",
		"Crate: alloc", "Crate: core", "Crate: proc_macro",
		"Crate: std_detect", "Crate: test",
	}
	local SUB = { ["Primitive Types"] = "primitives.tsv", Modules = "modules.tsv", Macros = "macros.tsv",
		Keywords = "keywords.tsv", ["Search all std items"] = "index.tsv" }
	docs_fzf_exec(menu, {
		prompt = "Rust std> ",
		fzf_opts = { ["--no-multi"] = true },
		-- a page row previews its page, a list row the list it opens
		preview_row = function(c)
			local u = c == "The Rust Standard Library (overview)" and (D .. "std/index.html")
				or (c:match("^Crate: (%S+)") and (D .. c:match("^Crate: (%S+)") .. "/index.html"))
			if u then
				local cf = M._web_cf(u)
				return cf and { path = cf, webcache = true, pdir = root, listed = true, lnum = 1 } or { missing = true, url = u }
			end
			if SUB[c] then
				local ok, rows = pcall(vim.fn.readfile, root .. "/" .. SUB[c])
				return M._submenu_preview(c, ok and rows or {})
			end
		end,
		actions = {
			["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				local c = sel[1]
				if c == "The Rust Standard Library (overview)" then
					open_url(D .. "std/index.html", "The Rust Standard Library")
				elseif c == "Primitive Types" then
					list_tsv("primitives.tsv", "std primitives> ")
				elseif c == "Modules" then
					list_tsv("modules.tsv", "std modules> ")
				elseif c == "Macros" then
					list_tsv("macros.tsv", "std macros> ")
				elseif c == "Keywords" then
					list_tsv("keywords.tsv", "std keywords> ")
				elseif c == "Search all std items" then
					list_tsv("index.tsv", "std (all items)> ")
				else
					local crate = c:match("^Crate: (%S+)")
					if crate then
						open_url(D .. crate .. "/index.html", crate)
					end
				end
			end,
		},
	})
end

local WEB_BOOKS = {
	{ title = "Hypervisor From Scratch", key = "rayanfam", run = pick_rayanfam },
	{ title = "Kernel CTF", key = "kernel-ctf", run = pick_kernel_ctf },
	{ title = "Learn C++ (learncpp.com)", key = "learncpp", run = pick_learncpp },
	{ title = "Kernel Internals", key = "kernel-internals", run = pick_kernel_internals },
	{ title = "Linux Kernel Labs", key = "kernel-labs", run = pick_kernel_labs },
	{ title = "Making Our Own Executable Packer", key = "packer", run = pick_packer },
	{ title = "SLUB", key = "slub", run = pick_slub },
	{ title = "Snapshot Fuzzer", key = "snapshot-fuzzer", run = pick_snapshot_fuzzer },
	{ title = "The Astra Book", key = "astra", run = pick_astra },
	{ title = "Linux Kernel Exploitation Dojo", key = "kernel-exploitation", run = pick_kernel_exploitation },
	{ title = "LLVM Tutorial (Kaleidoscope + ORC JIT)", key = "llvm-tutorial", run = pick_llvm_tutorial },
	{ title = "Web Browser Engineering", key = "browser-engineering", run = pick_browser_engineering },
	{ title = "LearnOpenGL", key = "learnopengl", run = pick_learnopengl },
	{ title = "Hypervisor Development (revers.engineering)", key = "revers-hypervisor", run = pick_revers_hypervisor },
	{ title = "ELF (Series)", key = "elf-series", run = pick_elf_series },
	{ title = "glibc malloc (articles, Safe-Linking, glibc NEWS)", key = "glibc-malloc", run = pick_glibc_malloc },
	-- shellphish/how2heap: the README's technique table (glibc versions) and
	-- each technique's .c file from the newest glibc it works on.
	{ title = "how2heap (heap exploitation techniques)", key = "how2heap", run = frozen_nested_provider("how2heap", "how2heap> ") },
	{ title = "JavaScript Exploitation", key = "javascript-exploitation", run = pick_js_exploitation },
	{ title = "Bootloader (Articles)", key = "bootloader-articles", run = pick_bootloader },
	{ title = "Binary Exploitation Dojo", key = "binary-exploitation-dojo", run = pick_bxd },
	{ title = "Learn Makefiles", key = "makefile-tutorial", run = pick_makefile_tutorial },
	{ title = "Advanced Bash-Scripting Guide", key = "abs", run = pick_abs },
	{ title = "Professional C++ (studyplan.dev)", key = "studyplan-pro-cpp", run = pick_studyplan_cpp },
	{ title = "Data Structures & Algorithms (studyplan.dev)", key = "studyplan-dsa", run = pick_studyplan_dsa },
	{ title = "Software Foundations: Logic Foundations", key = "software-foundations-lf", run = pick_sf },
	{ title = "Linux Kernel Module Programming Guide", key = "lkmpg", run = pick_lkmpg },
	{ title = "High Performance Browser Networking (Grigorik)", key = "hpbn", run = pick_hpbn },
	{ title = "Cryptopals Crypto Challenges", key = "cryptopals", run = pick_cryptopals },
	{ title = "LazyFoo SDL3 Tutorials", key = "lazyfoo-sdl3", run = pick_lazyfoo_sdl3 },
	{ title = "QEMU Internals (Airbus Seclab)", key = "qemu-internals", run = pick_qemu_internals },
	{ title = "JIT (Series)", key = "jit-series", run = pick_jit_series },
	{ title = "EmuDev (Emulator Development reading list)", key = "emudev", run = pick_emudev },
	{ title = "The C10K Problem (Kegel)", key = "c10k", run = pick_c10k },
	{ title = "BashGuide + Bash FAQ (Greg's Wiki)", key = "bashguide", run = pick_bashguide },
	{ title = "The Fuzzing Book (fuzzingbook.org)", key = "fuzzingbook", run = pick_fuzzingbook },
	{ title = "Fuzzing Made Easy (SRLabs)", key = "fuzzing-made-easy", run = pick_fuzzing_made_easy },
	{ title = "Fuzzing BitDefender's AntiVirus Engine (stackbits)", key = "fuzzing-bitdefender", run = pick_fuzzing_bitdefender },
	{ title = "AFL++ Under The Hood (ritsec + core.gen.tr)", key = "afl-under-the-hood", run = pick_afl_under_the_hood },
	{ title = "Syzkaller Articles (Collabora, xairy, LWN, ...)", key = "syzkaller-articles", run = pick_syzkaller_articles },
	{ title = "Namespaces in operation (LWN, Kerrisk)", key = "namespaces-lwn", run = pick_namespaces_lwn },
	{ title = "Control groups (LWN, Neil Brown)", key = "cgroups-lwn", run = pick_cgroups_lwn },
	{ title = "LWN Kernel Index (categorized reference)", key = "lwn-index", run = pick_lwn_index },
	{ title = "The Modern JavaScript Tutorial (javascript.info)", key = "javascript-info", run = pick_javascript_info },
	{ title = "Testing Handbook (Trail of Bits, appsec.guide)", key = "testing-handbook", run = pick_testing_handbook },
	{ title = "LibAFL (Articles)", key = "fuzzing-101-libafl", run = pick_fuzzing_101_libafl },
	{ title = "AFL++ Articles", key = "aflpp-articles", run = frozen_web_provider("aflpp-articles", "AFL++ Articles> ") },
	{ title = "What The Fuzz (wtf) Articles", key = "wtf-articles", run = frozen_web_provider("wtf-articles", "wtf Articles> ") },
	{ title = "Coding for SSDs (codecapsule)", key = "coding-for-ssds", run = frozen_web_provider("coding-for-ssds", "Coding for SSDs> ") },
	{ title = "Ptrace Injection (Articles)", key = "ptrace-injection", run = pick_ptrace_injection },
	{ title = "PCIe (Articles)", key = "pcie-articles", run = pick_pcie_articles },
	{ title = "Perf Wiki", key = "perf-wiki", run = frozen_web_provider("perf-wiki", "Perf Wiki> ") },
	{ title = "Intel PT (Articles)", key = "intel-pt-articles", run = frozen_web_provider("intel-pt-articles", "Intel PT (Articles)> ") },
	{ title = "Perf Ninja (Articles)", key = "perf-ninja", run = frozen_web_provider("perf-ninja", "Perf Ninja (Articles)> ") },
	{ title = "Game Networking (Articles)", key = "game-networking", run = frozen_web_provider("game-networking", "Game Networking> ") },
	{ title = "Android by 8K Sec (Series)", key = "android-8ksec", run = frozen_web_provider("android-8ksec", "Android (8KSec)> ") },
	{ title = "Memory Integrity Enforcement (Series)", key = "mie-8ksec", run = frozen_web_provider("mie-8ksec", "MIE (8KSec)> ") },
	{ title = "Advanced Frida (Series by 8ksec)", key = "advanced-frida-8ksec", run = frozen_web_provider("advanced-frida-8ksec", "Advanced Frida> ") },
	{ title = "ARM64 Reversing and Exploitation (8KSec)", key = "arm64-exploitation-8ksec", run = frozen_web_provider("arm64-exploitation-8ksec", "ARM64 Exploitation> ") },
	{ title = "Page Cache (Series)", key = "page-cache", run = frozen_web_provider("page-cache", "Page Cache> ") },
	{ title = "Write Your Own Allocators", key = "write-your-own-allocators", run = frozen_web_provider("write-your-own-allocators", "Allocators> ") },
	{ title = "Exploit Development (Connor McGarr)", key = "exploit-dev-mcgarr", run = frozen_web_provider("exploit-dev-mcgarr", "Exploit Dev (McGarr)> ") },
	{ title = "Linux Kernel Security (Index)", key = "linux-kernel-security", run = frozen_web_provider("linux-kernel-security", "Linux kernel security [topic]> ", "hybrid") },
	{ title = "Unicorn Engine (Articles & Tutorial)", key = "unicorn-articles", run = pick_unicorn_articles },
	{ title = "Decompilation (decompilation.wiki + papers)", key = "decompilation-wiki", run = pick_decompilation },
	{ title = "Writing an OS in Rust (Phil Opp)", key = "writing-an-os-in-rust", run = pick_philopp },
	{ title = "Algorithms for Modern Hardware (Algorithmica)", key = "algorithmica-hpc", run = pick_algorithmica_hpc },
}

-- All books under one entry, in ONE flat list: Books -> book -> chapter.
-- No subject submenu: fzf already narrows 60-odd titles faster than picking a
-- subject first, and a subject step only helps someone who does not know what
-- they are looking for. The subject modules still exist in BOOKS because the
-- module key IS the on-disk directory (books/<key>/<slug>), so flattening the
-- menu changes no path and no builder rule.
local function pick_books()
	-- No fd gate here: ensure_book checks fd for the chapter books that need it,
	-- while the three web books are served from the frozen cache and worked
	-- without fd before this menu existed.
	local titles, by_title, dupes = {}, {}, {}
	for _, m in ipairs(BOOKS) do
		for _, e in ipairs(m.items) do
			-- Two books sharing a title would silently shadow each other here,
			-- so keep the first and note the collision rather than lose one.
			if by_title[e.title] then
				dupes[#dupes + 1] = e.title
			else
				by_title[e.title] = { mkey = m.key, entry = e }
				titles[#titles + 1] = e.title
			end
		end
	end
	for _, w in ipairs(WEB_BOOKS) do
		if not by_title[w.title] then
			by_title[w.title] = w
			titles[#titles + 1] = w.title
		end
	end
	if #dupes > 0 then
		-- Titles are the picker's keys, so a collision makes one book
		-- unreachable. Name them once rather than per occurrence.
		M.notify("Books: unreachable duplicate title(s): " .. table.concat(dupes, ", "), vim.log.levels.WARN)
	end
	-- Case-insensitive: byte order put "glibc malloc", "ir0nstone" and "xv6"
	-- below every capitalised title, past the bottom of the list.
	table.sort(titles, function(a, b)
		return a:lower() < b:lower()
	end)
	docs_fzf_exec(titles, {
		prompt = "Books> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				if not (sel and sel[1]) then
					return
				end
				local hit = by_title[sel[1]]
				if not hit then
					return
				end
				if hit.run then
					return hit.run()
				end
				return ensure_book(hit.mkey, hit.entry)
			end,
		},
	})
end

-- Every book (chapter books and web books) as { title, open }: the :Docs menu
-- lists them under the providers, so typing a book's name in the root finds it.
M._book_rows = function()
	local out, seen = {}, {}
	for _, m in ipairs(BOOKS) do
		for _, e in ipairs(m.items) do
			if not seen[e.title] then
				seen[e.title] = true
				out[#out + 1] = { title = e.title, key = e.slug or e.key, open = function() return ensure_book(m.key, e) end }
			end
		end
	end
	for _, w in ipairs(WEB_BOOKS) do
		if not seen[w.title] then
			seen[w.title] = true
			out[#out + 1] = { title = w.title, key = w.key, open = w.run }
		end
	end
	return out
end

-- ── :Docs list — every source in one picker, with its offline status ──────
-- The question this answers is "what breaks if I clone this repo onto a new
-- machine?", so the status is about WHERE a provider's content lives, not
-- whether it happens to work right now:
--   PARTIAL       some of the set is frozen and some is missing
--   NOT FETCHED   nothing on disk; the first open clones it (needs network)
--   NETWORK       fetched from a live URL on every read; nothing to freeze
--   CACHED        only under stdpath("data")/docs -> this machine, not a clone
--   LOCAL SYSTEM  rendered from what is installed here (man pages, pydoc)
--   FROZEN        committed under Resources/docs -> survives a bare git clone
-- Status comes from resolve_docs(), never from the key string: key and cache
-- directory disagree (`kernel` browses docs/linux, `cstd` browses std/c-draft)
-- and three keys are aliases into Books.

-- Rough "how much is in here", bounded: an exact count would walk a
-- multi-gigabyte tree every time the list opens. Stops at `cap` and says so.
local function count_docs(dir, cap)
	if not dir then
		return nil
	end
	cap = cap or 2000
	local n = 0
	pcall(function()
		for name, kind in vim.fs.dir(dir, {
			depth = 12,
			-- .git is history, not documents, and its loose objects would eat
			-- the cap; media/figures are a chapter's images, not entries.
			skip = function(d)
				return d ~= ".git" and d ~= "media" and d ~= "figures"
			end,
		}) do
			if kind == "file" and not vim.fs.basename(name):match("^%.") then
				n = n + 1
				if n >= cap then
					return
				end
			end
		end
	end)
	return n, n >= cap
end

-- Where each provider's content lives, under EITHER docs root. Derived from
-- `simple` for the sparse-clone providers, then overridden for the ones whose
-- on-disk path is not "<key>/master".
local LOCATION = {}
for name, spec in pairs(simple) do
	LOCATION[name] = { rel = name .. "/master", marker = spec.marker }
end
-- Versioned sets: one directory per release tag, so the count is versions.
LOCATION.kernel = { versions = "linux", unit = "version" }
LOCATION.qemu = { versions = "qemu", marker = simple.qemu.marker, unit = "version" }
LOCATION.ghidra = { versions = "ghidra", marker = "GhidraDocs", unit = "version" }
LOCATION["android-kernel"] = { versions = "android-kernel", marker = "drivers/android", unit = "branch" }
-- Doxygen providers: the clone alone is not readable, the generated .dox is.
LOCATION.libdrgn = { rel = "libdrgn/master", marker = ".dox" }
LOCATION.sfml = { rel = "sfml/master", marker = ".dox" }
-- Split-PDF providers: `.complete` is the builder's success stamp.
for key, std in pairs({
	cstd = "c-draft",
	cppstd = "cpp-draft",
	dwarf = "dwarf5",
	abi = "x86-64-abi",
}) do
	LOCATION[key] = { rel = "std/" .. std, marker = ".complete" }
end
-- Flat clones (no /master segment).
LOCATION.rust = { rel = "rust/reference", marker = "src" }
LOCATION.sqlite = { rel = "sqlite", marker = "src" }
LOCATION.gcc = { rel = "gcc", marker = "gcc/doc" }
LOCATION.nbsd9 = { rel = "netbsd", marker = "share/man/man9" }
LOCATION.nbsd4 = { rel = "netbsd", marker = "share/man/man4" }
LOCATION.bap = { rel = "bap/wiki" }
-- Frozen web scrapes: an index.tsv of titles plus a .webcache of rendered text.
LOCATION.herd7 = { index = "herd7/index.tsv", unit = "page" }
LOCATION.osdev = { index = "osdev/index.tsv", unit = "article" }
LOCATION.learncpp = { index = "learncpp/index.tsv", unit = "lesson" }
LOCATION.rayanfam = { index = "rayanfam/index.tsv", unit = "part" }
-- The curated multi-source web books (each is a directory of the same name).
LOCATION.astra = { index = "astra/index.tsv", unit = "chapter" }
LOCATION["kernel-ctf"] = { index = "kernel-ctf/index.tsv", unit = "chapter" }
LOCATION.packer = { index = "packer/index.tsv", unit = "part" }
LOCATION["snapshot-fuzzer"] = { index = "snapshot-fuzzer/index.tsv", unit = "chapter" }
LOCATION["kernel-labs"] = { index = "kernel-labs/index.tsv", unit = "chapter" }
LOCATION.slub = { index = "slub/index.tsv", unit = "chapter" }
LOCATION["kernel-internals"] = { index = "kernel-internals/index.tsv", unit = "article" }
LOCATION["kernel-exploitation"] = { index = "kernel-exploitation/index.tsv", unit = "chapter" }
LOCATION["llvm-tutorial"] = { index = "llvm-tutorial/index.tsv", unit = "chapter" }
LOCATION["browser-engineering"] = { index = "browser-engineering/index.tsv", unit = "chapter" }
LOCATION["learnopengl"] = { index = "learnopengl/index.tsv", unit = "chapter" }
LOCATION["revers-hypervisor"] = { index = "revers-hypervisor/index.tsv", unit = "chapter" }
LOCATION["glibc"] = { index = "glibc/index.tsv", unit = "chapter" }
LOCATION["elf-series"] = { index = "elf-series/index.tsv", unit = "chapter" }
LOCATION["glibc-malloc"] = { index = "glibc-malloc/index.tsv", unit = "chapter" }
LOCATION["how2heap"] = { index = "how2heap/index.tsv", unit = "page" }
LOCATION["javascript-exploitation"] = { index = "javascript-exploitation/index.tsv", unit = "chapter" }
LOCATION["bootloader-articles"] = { index = "bootloader-articles/index.tsv", unit = "chapter" }
LOCATION["binary-exploitation-dojo"] = { index = "binary-exploitation-dojo/index.tsv", unit = "chapter" }
LOCATION["makefile-tutorial"] = { index = "makefile-tutorial/index.tsv", unit = "chapter" }
LOCATION["abs"] = { index = "abs/index.tsv", unit = "chapter" }
LOCATION["studyplan-pro-cpp"] = { index = "studyplan-pro-cpp/index.tsv", unit = "chapter" }
LOCATION["studyplan-dsa"] = { index = "studyplan-dsa/index.tsv", unit = "chapter" }
LOCATION["qiling-docs"] = { index = "qiling-docs/index.tsv", unit = "chapter" }
LOCATION["capstone-docs"] = { index = "capstone-docs/index.tsv", unit = "chapter" }
LOCATION["rizin-book"] = { index = "rizin-book/index.tsv", unit = "chapter" }
LOCATION["pwntools-docs"] = { index = "pwntools-docs/index.tsv", unit = "page" }
LOCATION["lief-docs"] = { index = "lief-docs/index.tsv", unit = "page" }
LOCATION["qbdi-docs"] = { index = "qbdi-docs/index.tsv", unit = "page" }
LOCATION["qbindiff-docs"] = { index = "qbindiff-docs/index.tsv", unit = "page" }
LOCATION["drgn-docs"] = { index = "drgn-docs/index.tsv", unit = "page" }
LOCATION["triton-docs"] = { index = "triton-docs/index.tsv", unit = "page" }
LOCATION["angr-docs"] = { index = "angr-docs/index.tsv", unit = "page" }
LOCATION["angr-cle-docs"] = { index = "angr-cle-docs/index.tsv", unit = "page" }
LOCATION["angr-archinfo-docs"] = { index = "angr-archinfo-docs/index.tsv", unit = "page" }
LOCATION["angr-pyvex-docs"] = { index = "angr-pyvex-docs/index.tsv", unit = "page" }
LOCATION["angr-claripy-docs"] = { index = "angr-claripy-docs/index.tsv", unit = "page" }
LOCATION["dynamorio-docs"] = { index = "dynamorio-docs/index.tsv", unit = "page" }
LOCATION["rust-std"] = { index = "rust-std/index.tsv", unit = "item" }
LOCATION["sel4-docs"] = { index = "sel4-docs/index.tsv", unit = "page" }
LOCATION["sel4-manual"] = { index = "sel4-manual/index.tsv", unit = "chapter" }
LOCATION["serde-guide"] = { index = "serde-guide/index.tsv", unit = "page" }
LOCATION["dioxus-guide"] = { index = "dioxus-guide/index.tsv", unit = "page" }
LOCATION["chumsky"] = { network = true } -- crate-only, live from docs.rs
LOCATION["binja-user-docs"] = { index = "binja-user-docs/index.tsv", unit = "page" }
LOCATION["binja-dev-docs"] = { index = "binja-dev-docs/index.tsv", unit = "page" }
LOCATION["software-foundations-lf"] = { index = "software-foundations-lf/index.tsv", unit = "chapter" }
LOCATION["lkmpg"] = { index = "lkmpg/index.tsv", unit = "chapter" }
LOCATION["typeclassopedia"] = { index = "typeclassopedia/index.tsv", unit = "chapter" }
LOCATION["hpbn"] = { index = "hpbn/index.tsv", unit = "chapter" }
LOCATION["cryptopals"] = { index = "cryptopals/index.tsv", unit = "chapter" }
LOCATION["x86-insns"] = { index = "x86-insns/index.tsv", unit = "page" }
LOCATION["lazyfoo-sdl3"] = { index = "lazyfoo-sdl3/index.tsv", unit = "chapter" }
LOCATION["qemu-internals"] = { index = "qemu-internals/index.tsv", unit = "chapter" }
LOCATION["jit-series"] = { index = "jit-series/index.tsv", unit = "chapter" }
LOCATION["bochs-docs"] = { index = "bochs-docs/index.tsv", unit = "chapter" }
LOCATION["emudev"] = { index = "emudev/index.tsv", unit = "chapter" }
LOCATION["c10k"] = { index = "c10k/index.tsv", unit = "chapter" }
LOCATION["bashguide"] = { index = "bashguide/index.tsv", unit = "chapter" }
LOCATION["fuzzingbook"] = { index = "fuzzingbook/index.tsv", unit = "chapter" }
LOCATION["systemd"] = { index = "systemd/index.tsv", unit = "page" }
LOCATION["lkl"] = { index = "lkl/index.tsv", unit = "chapter" }
LOCATION["fuzzing-made-easy"] = { index = "fuzzing-made-easy/index.tsv", unit = "chapter" }
LOCATION["fuzzing-bitdefender"] = { index = "fuzzing-bitdefender/index.tsv", unit = "chapter" }
LOCATION["afl-under-the-hood"] = { index = "afl-under-the-hood/index.tsv", unit = "chapter" }
LOCATION["syzkaller-articles"] = { index = "syzkaller-articles/index.tsv", unit = "chapter" }
LOCATION["namespaces-lwn"] = { index = "namespaces-lwn/index.tsv", unit = "chapter" }
LOCATION["cgroups-lwn"] = { index = "cgroups-lwn/index.tsv", unit = "chapter" }
LOCATION["lwn-index"] = { index = "lwn-index/index.tsv", unit = "chapter" }
LOCATION["unicorn-articles"] = { index = "unicorn-articles/index.tsv", unit = "chapter" }
LOCATION["pcie-articles"] = { index = "pcie-articles/index.tsv", unit = "chapter" }
LOCATION["perf-wiki"] = { index = "perf-wiki/index.tsv", unit = "chapter" }
LOCATION["intel-pt-articles"] = { index = "intel-pt-articles/index.tsv", unit = "chapter" }
LOCATION["perf-ninja"] = { index = "perf-ninja/index.tsv", unit = "chapter" }
LOCATION["game-networking"] = { index = "game-networking/index.tsv", unit = "chapter" }
LOCATION["android-8ksec"] = { index = "android-8ksec/index.tsv", unit = "chapter" }
LOCATION["libafl-api"] = { index = "libafl-api/index.tsv", unit = "item" }
LOCATION["mie-8ksec"] = { index = "mie-8ksec/index.tsv", unit = "chapter" }
LOCATION["advanced-frida-8ksec"] = { index = "advanced-frida-8ksec/index.tsv", unit = "chapter" }
LOCATION["arm64-exploitation-8ksec"] = { index = "arm64-exploitation-8ksec/index.tsv", unit = "chapter" }
LOCATION["page-cache"] = { index = "page-cache/index.tsv", unit = "chapter" }
LOCATION["write-your-own-allocators"] = { index = "write-your-own-allocators/index.tsv", unit = "chapter" }
LOCATION["exploit-dev-mcgarr"] = { index = "exploit-dev-mcgarr/index.tsv", unit = "chapter" }
LOCATION["gem5"] = { index = "gem5/index.tsv", unit = "chapter" }
LOCATION["linux-kernel-security"] = { index = "linux-kernel-security/index.tsv", unit = "article" }
LOCATION["valgrind-quickstart"] = { index = "valgrind-quickstart/index.tsv", unit = "chapter" }
LOCATION["valgrind-faq"] = { index = "valgrind-faq/index.tsv", unit = "chapter" }
LOCATION["valgrind-manual"] = { index = "valgrind-manual/index.tsv", unit = "chapter" }
LOCATION["styx-docs"] = { index = "styx-docs/index.tsv", unit = "chapter" }
LOCATION.styx = { versions = "styx", unit = "version" }
LOCATION.ns3 = { versions = "ns3", unit = "version" }
LOCATION.ansible = { versions = "ansible", unit = "branch" }
LOCATION["ansible-collections"] = { index = "ansible-collections/index.tsv", unit = "page" }
LOCATION["javascript-info"] = { index = "javascript-info/index.tsv", unit = "chapter" }
LOCATION["testing-handbook"] = { index = "testing-handbook/index.tsv", unit = "chapter" }
LOCATION["fuzzing-101-libafl"] = { index = "fuzzing-101-libafl/index.tsv", unit = "chapter" }
LOCATION["aflpp-articles"] = { index = "aflpp-articles/index.tsv", unit = "article" }
LOCATION["wtf-articles"] = { index = "wtf-articles/index.tsv", unit = "article" }
LOCATION["coding-for-ssds"] = { index = "coding-for-ssds/index.tsv", unit = "part" }
LOCATION["miasm-docs"] = { index = "miasm-docs/index.tsv", unit = "module" }
LOCATION["maskray-linker"] = { index = "maskray-linker/index.tsv", unit = "post" }
LOCATION["cryptocoding"] = { index = "cryptocoding/index.tsv", unit = "chapter" }
LOCATION["kafl-docs"] = { index = "kafl-docs/index.tsv", unit = "page" }
LOCATION["rbil"] = { index = "rbil/index.tsv", unit = "interrupt" }
LOCATION["mathematics-in-lean"] = { index = "mathematics-in-lean/index.tsv", unit = "section" }
LOCATION["programming-z3"] = { index = "programming-z3/index.tsv", unit = "section" }
LOCATION["docker"] = { index = "docker/index.tsv", unit = "page" }
LOCATION["rust-books"] = { index = "rust-books/index.tsv", unit = "chapter" }
LOCATION["ansible-modules"] = { index = "ansible-modules/index.tsv", unit = "page" }
LOCATION["sqlite-docs"] = { index = "sqlite-docs/index.tsv", unit = "page" }
LOCATION.nasm = { index = "nasm-docs/index.tsv", unit = "section" }
LOCATION["z3py-api"] = { index = "z3py-api/index.tsv", unit = "page" }
LOCATION["sfml-docs"] = { index = "sfml-docs/index.tsv", unit = "page" }
LOCATION["uefi-specs"] = { index = "uefi-specs/index.tsv", unit = "chapter" }
LOCATION["qemu-qmp"] = { index = "qemu-qmp/index.tsv", unit = "page" }
LOCATION["podman"] = { index = "podman/index.tsv", unit = "page" }
LOCATION["ptrace-injection"] = { index = "ptrace-injection/index.tsv", unit = "chapter" }
LOCATION["decompilation-wiki"] = { index = "decompilation-wiki/index.tsv", unit = "chapter" }
LOCATION["writing-an-os-in-rust"] = { index = "writing-an-os-in-rust/index.tsv", unit = "chapter" }
LOCATION["algorithmica-hpc"] = { index = "algorithmica-hpc/index.tsv", unit = "chapter" }
LOCATION["elf-tis"] = { rel = "books/books-compilers/elf-specification", marker = ".complete", unit = "chapter" }
-- Fetched from a live URL on every read; there is no on-disk set to freeze.
for _, key in ipairs({ "ocaml", "haskell", "multiboot", "make" }) do
	LOCATION[key] = { network = true }
end
-- Rendered from this machine's own installation, so they can never be frozen
-- into the repo: what you get is whatever man-db / python3 has.
for _, key in ipairs({ "man1", "man2", "man3", "man4", "man5", "man7", "man8", "binutils", "ld", "as", "bash", "pydoc" }) do
	LOCATION[key] = { system = true }
end
LOCATION.books = { books = true, unit = "book" }
-- `update` is an action, not a source, so it is left out of the list entirely.

-- "1 file", "6 versions", "5 branches": a bare .. "s" wrote "5 branchs".
local function plural(n, unit)
	if n == 1 then
		return n .. " " .. unit
	end
	local suffix = (unit:match("[sxz]$") or unit:match("[cs]h$")) and "es" or "s"
	return n .. " " .. unit .. suffix
end

-- One directory per version under either root, newest-looking first.
local function version_dirs(rel, marker)
	local frozen, cached = {}, {}
	for _, root in ipairs({ { frozen_root, frozen }, { data_root, cached } }) do
		for _, d in ipairs(vim.fn.glob(root[1] .. "/" .. rel .. "/*", false, true)) do
			local probe = marker and (d .. "/" .. marker) or d
			if vim.fn.isdirectory(probe) == 1 and vim.fs.basename(d):match("^[vA-Za-z0-9]") then
				root[2][#root[2] + 1] = d
			end
		end
	end
	return frozen, cached
end

-- status, count-text for one provider.
local function docs_status(loc)
	if not loc then
		return "UNKNOWN", ""
	end
	if loc.system then
		return "LOCAL SYSTEM", "this machine"
	end
	if loc.network then
		return "NETWORK", "live fetch"
	end
	if loc.books then
		-- Every title the Books picker offers: the converted chapter sets, the
		-- rust-lang mdBooks, and the frozen web books.
		local total, frozen_n = 0, 0
		for _, m in ipairs(BOOKS) do
			for _, e in ipairs(m.items) do
				total = total + 1
				local rel = e.fmt == "mdbook" and ("rust/" .. e.url:match("([^/]+)$") .. "/src")
					or ("books/" .. m.key .. "/" .. (e.slug or book_slug(e.title)))
				local _, where = resolve_docs(rel)
				if where == "frozen" then
					frozen_n = frozen_n + 1
				end
			end
		end
		for _, w in ipairs(WEB_BOOKS) do
			total = total + 1
			local wl = LOCATION[w.key]
			if wl and wl.index and select(2, resolve_docs(wl.index)) == "frozen" then
				frozen_n = frozen_n + 1
			end
		end
		local text = string.format("%d/%d books", frozen_n, total)
		return frozen_n == total and "FROZEN" or (frozen_n == 0 and "NOT FETCHED" or "PARTIAL"), text
	end
	if loc.index then
		local f, where = resolve_docs(loc.index)
		if not f then
			return "NOT FETCHED", ""
		end
		local ok, lines = pcall(vim.fn.readfile, f)
		return where == "frozen" and "FROZEN" or "CACHED", ok and plural(#lines, loc.unit) or ""
	end
	if loc.versions then
		local frozen, cached = version_dirs(loc.versions, loc.marker)
		local n = #frozen > 0 and #frozen or #cached
		if n == 0 then
			return "NOT FETCHED", ""
		end
		return #frozen > 0 and "FROZEN" or "CACHED", plural(n, loc.unit)
	end
	local dir, where = resolve_docs(loc.rel, loc.marker)
	if not dir then
		return "NOT FETCHED", ""
	end
	local n, capped = count_docs(dir)
	return where == "frozen" and "FROZEN" or "CACHED", n and (capped and (n .. "+ files") or plural(n, "file")) or ""
end

-- Worst first: the point of the list is spotting what would break on a new
-- workstation, so anything that needs the network sorts to the top and the
-- frozen sets (which need nothing) sink to the bottom.
local STATUS_RANK = { PARTIAL = 1, ["NOT FETCHED"] = 2, NETWORK = 3, CACHED = 4, ["LOCAL SYSTEM"] = 5, FROZEN = 6, UNKNOWN = 0 }

-- Assigned after `providers` exists (it lists them); declared here so the
-- provider entry below can reference it.
local pick_list

-- ── providers + :Docs command ────────────────────────────────────────────
-- The three hand-rolled versioned pickers predate register_versioned; register
-- them for `:V` by hand (their doc-dir path segment = the key here).
-- ── built sites: a project's own published documentation, per version ─────
-- Python, the kernel and QEMU used to be read from their raw RST with pandoc
-- and no Sphinx, which printed directives it did not know as stray text
-- ("3.3 Returns the registered subclass"), dropped class names, and had none
-- of the generated reference (the kernel's kernel-doc API pages, QEMU's whole
-- command-line reference). Resources/tools/docsbuild.py instead mirrors the
-- project's built site for one version into
--   <data_root>/<name>/<version>/site/   pages (.md), anchors (.anc),
--                                        index.tsv, symbols.tsv
-- and this section opens it: a section -> page browser in the order of the
-- site's own contents tree, a symbol picker, and a search scoped to it.
--
-- M._sites[name].source(version) lists where that version's site may be, best
-- first; an entry is { base = url, archive = url? }. A version with no
-- published build yields {} and the caller falls back to the raw sources.
M._sites = {
	python = {
		label = "Python",
		-- The first M._site_window entries are kept downloaded; the rest are
		-- built when picked.
		versions = { "3.15", "3.14", "3.13", "3.12", "3.11", "3.10", "3.9", "3.8", "3.7", "3.6", "3.5", "2.7" },
		source = function(v)
			local base = "https://docs.python.org/" .. v .. "/"
			-- docs.python.org has an HTML archive for 3.12 and newer; older
			-- series have one per final release on python.org's FTP tree
			-- (verified 2026-11-29: 3.11.18 ... 3.5.10, 2.7.18).
			local final = ({
				["3.11"] = "3.11.18", ["3.10"] = "3.10.22", ["3.9"] = "3.9.25", ["3.8"] = "3.8.20",
				["3.7"] = "3.7.17", ["3.6"] = "3.6.15", ["3.5"] = "3.5.10", ["2.7"] = "2.7.18",
			})[v]
			local archive = final
					and ("https://www.python.org/ftp/python/doc/" .. final .. "/python-" .. final .. "-docs-html.tar.bz2")
				or (base .. "archives/python-" .. v .. "-docs-html.tar.bz2")
			return { { base = base, archive = archive }, { base = base } }
		end,
	},
	linux = {
		label = "Linux kernel",
		-- kernel.org publishes one build per release series (vX.Y), from v4.8.
		source = function(tag)
			local maj, min = tag:match("^v(%d+)%.(%d+)")
			if not maj or (tonumber(maj) == 4 and tonumber(min) < 8) or tonumber(maj) < 4 then
				return {}
			end
			return { { base = "https://www.kernel.org/doc/html/v" .. maj .. "." .. min .. "/" } }
		end,
	},
	qemu = {
		label = "QEMU",
		-- Read the Docs builds a few exact tags and every stable-X.Y branch,
		-- from 10.0 on; qemu.org carries master.
		source = function(tag)
			if tag == "master" then
				return { { base = "https://www.qemu.org/docs/master/" } }
			end
			local maj, min = tag:match("^v(%d+)%.(%d+)")
			if not maj or tonumber(maj) < 10 then
				return {}
			end
			return {
				{ base = "https://qemu.readthedocs.io/en/" .. tag .. "/" },
				{ base = "https://qemu.readthedocs.io/en/stable-" .. maj .. "." .. min .. "/" },
			}
		end,
	},
}
-- More projects that publish a build per release. Each entry maps one of the
-- provider's git tags to where that release's site is (verified 2026-11-29;
-- a tag with no build yields {} and opens from its sources as before).
M._sites.llvm = {
	repo = "https://github.com/llvm/llvm-project",
	tagre = "llvmorg-[0-9]+\\.[0-9]+\\.[0-9]+",
	label = "LLVM",
	-- releases.llvm.org carries the docs of each N.1.0 only, so every tag of
	-- major N reads that build.
	source = function(tag)
		local maj = tag:match("^llvmorg%-(%d+)%.")
		if not maj or tonumber(maj) < 4 then
			return {}
		end
		return { { base = "https://releases.llvm.org/" .. maj .. ".1.0/docs/" }, { base = "https://releases.llvm.org/" .. maj .. ".0.0/docs/" } }
	end,
	line = function(tag) return tag:match("^llvmorg%-(%d+)%.") end,
}
-- Clang's manual (SanitizerCoverage, the sanitizers, the command-line
-- reference) is its own Sphinx build beside LLVM's on releases.llvm.org,
-- under tools/clang/docs/; it is read and searched as its own site (key
-- "clang"), and the LLVM entry opens the same release's copy.
M._sites.clang = {
	repo = M._sites.llvm.repo,
	tagre = M._sites.llvm.tagre,
	label = "Clang",
	source = function(tag)
		local maj = tag:match("^llvmorg%-(%d+)%.")
		if not maj or tonumber(maj) < 4 then
			return {}
		end
		local r = "https://releases.llvm.org/" .. maj
		return { { base = r .. ".1.0/tools/clang/docs/" }, { base = r .. ".0.0/tools/clang/docs/" } }
	end,
	line = M._sites.llvm.line,
}
M._sites.uboot = {
	repo = "https://github.com/u-boot/u-boot",
	tagre = "v[0-9]{4}\\.[0-9]+",
	label = "U-Boot",
	source = function(tag)
		local y = tonumber(tag:match("^v(%d%d%d%d)%."))
		if not y or y < 2020 then
			return {}
		end
		return { { base = "https://docs.u-boot.org/en/" .. tag .. "/" } }
	end,
	line = function(tag) return tag:match("^v(%d%d%d%d)%.") end,
}
M._sites.libbpf = {
	repo = "https://github.com/libbpf/libbpf",
	tagre = "v[0-9]+\\.[0-9]+\\.[0-9]+",
	label = "libbpf",
	source = function(tag)
		return { { base = "https://libbpf.readthedocs.io/en/" .. tag .. "/" } }
	end,
	line = function(tag) return tag:match("^v(%d+%.%d+)") end,
}
M._sites.volatility = {
	repo = "https://github.com/volatilityfoundation/volatility3",
	tagre = "v[0-9]+\\.[0-9]+\\.[0-9]+",
	label = "Volatility 3",
	source = function(tag)
		return { { base = "https://volatility3.readthedocs.io/en/" .. tag .. "/" } }
	end,
	line = function(tag) return tag:match("^v(%d+%.%d+)") end,
}
-- lldb.llvm.org is ONE Sphinx build, of llvm-project main (releases.llvm.org
-- carries no lldb docs), so only the "main" head (listed ahead of the
-- llvmorg tags) reads the built site; a release tag reads its raw lldb/docs
-- tree as before. Recipe row `lldb site` in Resources/tools/recipes.tsv.
M._sites.lldb = {
	repo = "https://github.com/llvm/llvm-project",
	tagre = "llvmorg-[0-9]+\\.[0-9]+\\.[0-9]+",
	label = "lldb",
	source = function(tag)
		if tag == "main" then
			return { { base = "https://lldb.llvm.org/" } }
		end
		return {}
	end,
	line = function(tag) return tag == "main" and "main" or nil end,
}
-- CMake publishes one Sphinx build per minor release, always of that line's
-- newest patch: cmake.org/cmake/help/vX.Y/ (from v3.0; /latest/ is the newest
-- vX.Y, so it is not listed twice). Verified 2026-11-30: v4.5 = 4.5.1 ...
-- v4.1 = 4.1.6, v3.31 = 3.31.12, v3.0 = 3.0.2; 2.8.12 and older have no
-- Sphinx build. Recipe row `cmake site` in Resources/tools/recipes.tsv.
M._sites.cmake = {
	label = "CMake",
	repo = "https://github.com/Kitware/CMake",
	-- newest first; the first M._site_window are kept downloaded, the rest are
	-- built when picked
	versions = {
		"4.5", "4.4", "4.3", "4.2", "4.1", "4.0",
		"3.31", "3.30", "3.29", "3.28", "3.27", "3.26", "3.25", "3.24", "3.23", "3.22", "3.21", "3.20",
		"3.19", "3.18", "3.17", "3.16", "3.15", "3.14", "3.13", "3.12", "3.11", "3.10",
		"3.9", "3.8", "3.7", "3.6", "3.5", "3.4", "3.3", "3.2", "3.1", "3.0",
	},
	source = function(v)
		return { { base = "https://cmake.org/cmake/help/v" .. v .. "/" } }
	end,
	-- cb(tag): the release the vX.Y docs are built from, i.e. the newest
	-- vX.Y.Z tag (no -rc), from the repository's tag list; offline, the newest
	-- such tree already cloned; nil when neither is there.
	tag = function(v, cb)
		local pat = "^v" .. vim.pesc(v) .. "%.(%d+)$"
		local function newest(tags)
			local best, bn
			for _, t in ipairs(tags) do
				local n = tonumber(t:match(pat))
				if n and (not bn or n > bn) then
					best, bn = t, n
				end
			end
			return best
		end
		local function on_disk()
			local dirs = vim.fn.glob(require("config.src").data_root .. "/cmake/v" .. v .. ".*", false, true)
			return newest(vim.tbl_map(vim.fs.basename, dirs))
		end
		if not have("git") then
			return cb(on_disk())
		end
		vim.system({ "git", "ls-remote", "--tags", "--refs", M._sites.cmake.repo, "v" .. v .. ".*" },
			{ text = true, timeout = 30000 }, function(res)
				local tags = {}
				for t in (res.stdout or ""):gmatch("refs/tags/(%S+)") do
					tags[#tags + 1] = t
				end
				vim.schedule(function() cb(newest(tags) or on_disk()) end)
			end)
	end,
	-- the version menu's "Explore source": Kitware/CMake at that tag
	explore = function(v)
		M._sites.cmake.tag(v, function(tag)
			if not tag then
				return M.notify("Docs: no CMake v" .. v .. ".x release tag found (offline?)", vim.log.levels.WARN)
			end
			require("config.src").open("cmake/" .. tag, M._sites.cmake.repo, nil, nil, tag)
		end)
	end,
}
-- Which release lines the window keeps: a "line" is what `line(tag)` returns
-- (default: the tag's first number), and the window is the newest tag of each
-- of the newest M._site_window lines.
M._sites.linux.line = function(tag)
	-- The current release and the long-term series people actually run; five
	-- consecutive minors would be five near-identical trees.
	local mm = tag:match("^v(%d+%.%d+)$")
	local lts = { ["6.18"] = true, ["6.12"] = true, ["6.6"] = true, ["6.1"] = true, ["5.15"] = true, ["5.10"] = true }
	return mm and (lts[mm] and mm or "current") or nil
end
M._sites.qemu.line = function(tag) return tag:match("^v(%d+%.%d+)") end
-- Conan 2 (C/C++ package manager): docs.conan.io publishes one Sphinx build
-- per 2.x minor (/2.0/ ... /2.35/; /2/ is an alias of the newest), each with
-- its objects.inv. Verified 2026-11-30: newest release 2.35.0, /2/ == /2.35/.
-- Recipe row `conan site` (skip=404.html; sitesyms=conan_site_symbols.py
-- adds every CLI command/option, conf key and conanfile method/attribute).
M._sites.conan = {
	label = "Conan",
	repo = "https://github.com/conan-io/conan",
	versions = {
		"2.35", "2.34", "2.33", "2.32", "2.31", "2.30", "2.29", "2.28", "2.27", "2.26", "2.25", "2.24",
		"2.23", "2.22", "2.21", "2.20", "2.19", "2.18", "2.17", "2.16", "2.15", "2.14", "2.13", "2.12",
		"2.11", "2.10", "2.9", "2.8", "2.7", "2.6", "2.5", "2.4", "2.3", "2.2", "2.1", "2.0",
	},
	source = function(v)
		return { { base = "https://docs.conan.io/" .. v .. "/" } }
	end,
}
-- vcpkg: the Learn docs (learn.microsoft.com/vcpkg) are not versioned; they
-- are built from their markdown source, github.com/microsoft/vcpkg-docs at
-- main, in TOC.yml order (recipe row `vcpkg site mdrepo`,
-- Resources/tools/vcpkg_docs_build.py + vcpkgdocs.py). One version,
-- "current"; :DocsUpdate pulls the clone and rebuilds through the gates.
M._sites.vcpkg = {
	label = "vcpkg",
	versions = { "current" },
	source = function(v)
		return v == "current" and { { base = "https://github.com/microsoft/vcpkg-docs" } } or {}
	end,
}

-- The tags to keep downloaded for `name`: newest tag of each of the newest
-- M._site_window lines, from the provider's cached tag list (newest first).
M._window_tags = function(name)
	local spec = M._sites[name]
	if not spec then
		return {}
	end
	if spec.versions then
		return vim.list_slice(spec.versions, 1, M._site_window)
	end
	local tf = data_root .. "/" .. name .. "/tags.txt"
	if vim.fn.filereadable(tf) ~= 1 then
		return {}
	end
	local out, seen = {}, {}
	for _, tag in ipairs(vim.fn.readfile(tf)) do
		local line = (spec.line or function(t) return t:match("(%d+)") end)(tag)
		if line and not seen[line] and #spec.source(tag) > 0 then
			seen[line] = true
			out[#out + 1] = tag
			if #out >= M._site_window then
				break
			end
		end
	end
	return out
end

-- A provider that was never opened has no tag list yet; fetch it (the same
-- list its version picker caches) so the window can be worked out.
M._ensure_tags = function(name, cb)
	local spec = M._sites[name]
	local tf = data_root .. "/" .. name .. "/tags.txt"
	if not spec or spec.versions or not spec.repo or vim.fn.filereadable(tf) == 1 or not have("git") then
		return cb()
	end
	local cmd = "git ls-remote --tags --refs " .. shq(spec.repo)
		.. " | sed 's#.*refs/tags/##' | grep -E " .. shq("^(" .. spec.tagre .. ")$") .. " | sort -Vr"
	vim.system({ "sh", "-c", cmd }, { text = true, timeout = 60000 }, function(res)
		vim.schedule(function()
			local tags = vim.split(res.stdout or "", "\n", { trimempty = true })
			if res.code == 0 and #tags > 0 then
				mkdir(data_root .. "/" .. name, true)
				vim.fn.writefile(tags, tf)
			end
			cb()
		end)
	end)
end

M._site_jobs = {}

M._site_dir = function(name, version)
	return data_root .. "/" .. name .. "/" .. (version:gsub("/", "~")) .. "/site"
end

-- cb(site_dir) once the site for `version` is on disk, building it first if
-- needed; cb(nil) when no build is published (or every source failed).
-- `opts_build`: the reader already said yes (M._ensure_site asks first).
-- cb(site) when built; cb(nil, "none") when the version has no published
-- build to make; cb(nil, "declined") when the reader (or no UI) said no.
M._ensure_site = function(name, version, cb, opts_build)
	local spec = M._sites[name]
	local site = M._site_dir(name, version)
	if vim.fn.filereadable(site .. "/index.tsv") == 1 then
		return cb(site)
	end
	local sources = spec and spec.source(version) or {}
	if #sources == 0 or not have("python3") or not have("pandoc") then
		return cb(nil, "none")
	end
	local key = name .. "/" .. version
	if M._site_jobs[key] then
		return M.notify("Docs: " .. key .. " is still being built", vim.log.levels.INFO)
	end
	-- Never build silently: a site build fetches and converts thousands of
	-- pages (minutes, network). It used to start on any row of a version
	-- with no built site ("Search this version" included), with no picker
	-- and no word, and outlived :qa. Ask first; with no UI (a test, a
	-- headless run) the answer is no.
	local label = (spec and spec.label or name) .. " " .. version
	if not opts_build then
		if #vim.api.nvim_list_uis() == 0 then
			M.notify("Docs: " .. label .. " docs are not built yet (not building without asking)", vim.log.levels.INFO)
			return cb(nil, "declined")
		end
		return vim.ui.select({ "Build them now (network; takes minutes, progress shown)", "Not now" }, {
			prompt = "Docs: " .. label .. " docs are not built yet",
		}, function(choice)
			if choice and choice:match("^Build") then
				return M._ensure_site(name, version, cb, true)
			end
			cb(nil, "declined")
		end)
	end
	M._site_jobs[key] = true
	local tool = vim.fn.stdpath("config") .. "/Resources/tools/docsbuild.py"
	local function try(i)
		local src = sources[i]
		if not src then
			M._site_jobs[key] = nil
			return cb(nil)
		end
		M.notify(string.format("Docs: building %s %s from %s (first open; this takes a while)", name, version, src.base))
		local argv = { "python3", tool, "site", name, version, src.base }
		if src.archive then
			vim.list_extend(argv, { "--archive", src.archive })
		end
		-- its own process group, so leaving Neovim stops the build and every
		-- fetch / pandoc under it (M._stop_site_jobs) instead of leaving them
		-- running
		if have("setsid") then
			table.insert(argv, 1, "setsid")
		end
		local last = 0
		M._site_procs = M._site_procs or {}
		local job
		job = vim.system(argv, {
			text = true,
			stderr = function(_, data)
				-- docsbuild prints "  250 / 4100" as it goes.
				local n, total = (data or ""):match("(%d+) / (%d+)")
				if n and vim.uv.now() - last > 4000 then
					last = vim.uv.now()
					vim.schedule(function()
						M.notify(string.format("Docs: %s %s  %s / %s pages", name, version, n, total))
					end)
				end
			end,
		}, function(res)
			vim.schedule(function()
				M._site_procs[key] = nil
				if res.code == 0 and vim.fn.filereadable(site .. "/index.tsv") == 1 then
					M._site_jobs[key] = nil
					M.notify(string.format("Docs: %s %s ready", name, version))
					return cb(site)
				end
				try(i + 1)
			end)
		end)
		M._site_procs[key] = job
	end
	try(1)
end
-- Stop every site build still running when Neovim exits (each runs in its own
-- process group: the build and its fetches / pandoc all go).
M._stop_site_jobs = function()
	for _, job in pairs(M._site_procs or {}) do
		if job and job.pid then
			pcall(vim.uv.kill, -job.pid, "sigterm")
			pcall(vim.uv.kill, job.pid, "sigterm")
		end
	end
end
vim.api.nvim_create_autocmd("VimLeavePre", {
	group = vim.api.nvim_create_augroup("DocsSiteBuilds", { clear = true }),
	callback = function() M._stop_site_jobs() end,
})

-- Section -> page browser over a site's index.tsv (section, title, path).
M._site_browse = function(name, version, site)
	local secs, order = {}, {}
	for _, l in ipairs(vim.fn.readfile(site .. "/index.tsv")) do
		local sec, title, rel = l:match("^([^\t]*)\t([^\t]*)\t(.+)$")
		if rel then
			if not secs[sec] then
				secs[sec] = {}
				order[#order + 1] = sec
			end
			secs[sec][#secs[sec] + 1] = { title = title, rel = rel }
		end
	end
	local function run()
		local function pick_page(sec, query)
			local items = secs[sec]
			local lines, labels = {}, {}
			for i, it in ipairs(items) do
				labels[i] = { label = it.title, loc = it.rel, file = site .. "/" .. it.rel }
			end
			-- the kernel site titles many pages "The Linux Kernel": name them
			-- by their own heading (or path) instead
			M._uniq_labels(labels)
			for i, it in ipairs(items) do
				lines[i] = labels[i].label .. "\t" .. it.rel
			end
			last_picker = run
			docs_fzf_exec(lines, {
				prompt = sec .. "> ",
				query = query,
				fzf_opts = { ["--no-multi"] = true, ["--delimiter"] = "\t", ["--tabstop"] = "4" },
				previewer = M._previewer_spec(function(row)
					local rel = row:match("\t(.+)$")
					return rel and { path = site .. "/" .. rel, listed = true, lnum = 1 } or nil
				end),
				actions = { ["default"] = function(sel)
					local rel = sel and sel[1] and sel[1]:match("\t(.+)$")
					if rel then
						open_file(site .. "/" .. rel)
					end
				end },
			})
		end
		last_picker = run
		if #order == 1 then
			return pick_page(order[1])
		end
		-- A section row carries its pages' titles in a second column, so the
		-- menu answers a page's name: in QEMU's Source API `log` found nothing
		-- (0/59) though "Overview" holds "-d log items". Entering a section
		-- with text typed opens its page list with that text.
		local rows = {}
		for i, sec in ipairs(order) do
			local t = {}
			for _, it in ipairs(secs[sec]) do
				t[#t + 1] = it.title
			end
			rows[i] = sec .. "\t" .. table.concat(t, " · ")
		end
		docs_fzf_exec(rows, {
			prompt = (M._sites[name] and M._sites[name].label or name) .. " " .. version .. "> ",
			fzf_opts = { ["--no-multi"] = true, ["--delimiter"] = "\t", ["--tabstop"] = "4" },
			-- the section's page as open_file shows it: a one-page section (a
			-- Source API header, `drivers/base/firmware_loader/builtin`) opens
			-- straight from this row, so this is that very page; a bigger one
			-- previews its first page
			previewer = M._previewer_spec(function(row)
				local items = secs[row:match("^[^\t]*")]
				local it = items and items[1]
				return it and { path = site .. "/" .. it.rel, listed = true, lnum = 1 } or nil
			end),
			actions = { ["default"] = function(sel)
				local sec = sel and sel[1] and sel[1]:match("^[^\t]*")
				if not sec then return end
				local items = secs[sec]
				if items and #items == 1 then
					return open_file(site .. "/" .. items[1].rel)
				end
				-- The page list starts empty (the query stays with this menu,
				-- for ctrl-g): "developer" picked "Developer Information"
				-- and then filtered its 84 pages to 4. When the text typed
				-- was a page's name rather than the section's ("log" found
				-- "Overview" by its "-d log items"), that one page opens.
				local ok, q = pcall(function() return fzf().get_last_query() end)
				q = ok and type(q) == "string" and vim.trim(q):lower() or ""
				if q ~= "" and not sec:lower():find(q, 1, true) then
					local hit
					for _, it in ipairs(items or {}) do
						if it.title:lower():find(q, 1, true) then
							if hit then hit = nil break end
							hit = it
						end
					end
					if hit then
						return open_file(site .. "/" .. hit.rel)
					end
				end
				pick_page(sec)
			end },
		})
	end
	run()
end

-- The menu for one version of a built site. `extra` is a list of
-- { label, fn } appended after the standard entries (Explore source, ...).
-- A C project's source API at a tag: <data>/<project>/<tag>/api (index.tsv
-- section, title, path; symbols.tsv), made by
-- Resources/tools/source_api_build.py from the doc comments in the tree
-- (QEMU include/ + the -d log items; Linux include/ + exported .c files),
-- built here on first use.
M._source_api = function(project, version)
	local api = data_root .. "/" .. project .. "/" .. version .. "/api"
	if vim.fn.filereadable(api .. "/index.tsv") == 1 then
		return M._site_browse(project, version, api)
	end
	if not (have("python3") and have("git")) then
		return M.notify("python3 and git are needed to build the source API", vim.log.levels.WARN)
	end
	M.notify("Docs: building the " .. project .. " " .. version .. " source API (doc comments) …")
	-- a set that is more than C headers (Python/Rust packages, Nyx's mixed
	-- sources, Unicorn's Python binding) comes from source_api_extra.py
	local tool = M._API_EXTRA[project] and "/source_api_extra.py" or "/source_api_build.py"
	vim.system({ "nice", "python3", tools_src .. tool, project, version }, { text = true }, function(res)
		vim.schedule(function()
			if vim.fn.filereadable(api .. "/index.tsv") == 1 then
				return M._site_browse(project, version, api)
			end
			M.notify("Source API build failed:\n" .. (res.stderr or ""):sub(-400), vim.log.levels.ERROR)
		end)
	end)
end
M._qemu_api = function(version) return M._source_api("qemu", version) end
-- Sets source_api_extra.py builds (Resources/tools/source_api_extra.py):
-- project -> the one version it builds at, or true when it takes the tag.
M._API_EXTRA = { angr = true, aflpp = true, unicorn = true, capstone = true, libafl = true, libnyx = "master", ["kvm-nyx"] = "master", nyx = "master" }
-- The "Source API (headers)" row of a versioned C library's menu (libbpf,
-- Unicorn, Capstone, Keystone, EDK II MdePkg, Xen public headers): the same
-- source_api_build.py pages, from that project's public headers at the tag.
M._api_menu = function(project, label)
	return { { label = label or "Source API (headers)", run = function(v) M._source_api(project, v) end } }
end
-- An unversioned entry (libnyx, KVM-Nyx: one clone at master) as a two-row
-- menu: its documentation as before, and its Source API set.
M._with_api_row = function(project, label, run)
	local menu
	menu = function()
		last_picker = menu
		docs_fzf_exec({ "Documentation", label }, {
			prompt = project .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				if sel[1] == label then
					return M._source_api(project, M._API_EXTRA[project] == true and "master" or M._API_EXTRA[project])
				end
				return run()
			end },
		})
	end
	return menu
end

-- Open another provider's site at a version (building it on first use), e.g.
-- the Clang manual from the LLVM entry.
M._open_site = function(name, version)
	M._ensure_site(name, version, function(site, why)
		if why == "declined" then
			return
		end
		if not site then
			return M.notify("Docs: no published " .. name .. " site for " .. version, vim.log.levels.WARN)
		end
		M._site_menu(name, version, site, {})
	end)
end

M._site_menu = function(name, version, site, extra)
	local entries = { "Browse documentation", "API index (every documented name)", "Search this version" }
	for _, e in ipairs(extra or {}) do
		entries[#entries + 1] = e[1]
	end
	local function run()
		last_picker = run
		docs_fzf_exec(entries, {
			prompt = (M._sites[name] and M._sites[name].label or name) .. " " .. version .. "> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				local s = sel and sel[1]
				if not s then return end
				if s == entries[1] then
					return M._site_browse(name, version, site)
				elseif s == entries[2] then
					local saved = vim.b.docs_dir
					vim.b.docs_dir = site
					M.symbols()
					vim.b.docs_dir = saved
					return
				elseif s == entries[3] then
					return docs_grep({ scope = site })
				end
				for _, e in ipairs(extra or {}) do
					if e[1] == s then return e[2]() end
				end
			end },
		})
	end
	run()
end

-- Version picker for a site whose versions are a fixed list (Python).
M._site_versions = function(name, extra)
	return function()
		local spec = M._sites[name]
		local function run()
			last_picker = run
			-- the same marks and order as every other version picker
			-- (make_versioned): versions on disk that the fixed list lacks
			-- first, ✓ opens now (site built), ◌ on disk but needs a build,
			-- the mark in an unmatched second column
			local list, seen = {}, {}
			for _, v in ipairs(spec.versions) do
				seen[v] = true
			end
			local front = {}
			for _, dd in ipairs(vim.fn.glob(data_root .. "/" .. name .. "/*", false, true)) do
				local v = vim.fs.basename(dd):gsub("~", "/")
				if vim.fn.isdirectory(dd) == 1 and not seen[v] and not v:match("^%.") then
					front[#front + 1] = v
				end
			end
			table.sort(front)
			vim.list_extend(list, front)
			vim.list_extend(list, spec.versions)
			local rows, any = {}, false
			for i, v in ipairs(list) do
				local st
				if vim.fn.filereadable(M._site_dir(name, v) .. "/index.tsv") == 1 then
					st = "✓"
				elseif vim.fn.isdirectory(data_root .. "/" .. name .. "/" .. (v:gsub("/", "~"))) == 1 then
					st = "◌"
				end
				any = any or st ~= nil
				rows[i] = v .. "\t" .. (st or "")
			end
			docs_fzf_exec(rows, {
				prompt = spec.label .. " version> ",
				fzf_opts = {
					["--no-multi"] = true, ["--delimiter"] = "\t", ["--nth"] = "1", ["--tabstop"] = "2",
					["--header"] = any and "✓ opens now  ◌ on disk, needs a build  ctrl-g: back" or nil,
				},
				actions = { ["default"] = function(sel)
					local v = sel and sel[1] and sel[1]:match("^[^\t]+")
					if not v then return end
					M._ensure_site(name, v, function(site, why)
						if why == "declined" then
							return
						end
						if not site then
							return M.notify("Docs: no published " .. spec.label .. " " .. v .. " documentation could be fetched", vim.log.levels.WARN)
						end
						M._site_menu(name, v, site, extra and extra(v) or nil)
					end)
				end },
			})
		end
		run()
	end
end

VERSIONED_PICK.linux = pick_kernel_version
VERSIONED_PICK.glibc = pick_glibc
VERSIONED_PICK.ghidra = pick_ghidra

local providers = {
	{ name = "Linux Kernel", key = "kernel", run = pick_kernel_version },
	{ name = "BCC", key = "bcc", run = register_versioned("bcc", vspec(simple.bcc, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "BCC" })) },
	{ name = "Bochs (x86/x64 emulator)", key = "bochs", run = pick_bochs },
	{ name = "Valgrind", key = "valgrind", run = function()
		docs_fzf_exec({ "Quick Start", "FAQ", "User Manual" }, {
			prompt = "Valgrind> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				if sel[1] == "Quick Start" then
					frozen_web_provider("valgrind-quickstart", "Valgrind Quick Start> ")()
				elseif sel[1] == "FAQ" then
					frozen_web_provider("valgrind-faq", "Valgrind FAQ> ")()
				else
					frozen_web_provider("valgrind-manual", "Valgrind User Manual> ")()
				end
			end },
		})
	end },
	{ name = "Styx (emulator)", key = "styx", run = pick_styx },
	{ name = "QEMU", key = "qemu", run = register_versioned("qemu", {
		url = simple.qemu.url,
		sparse = simple.qemu.sparse,
		marker = simple.qemu.marker,
		browse = simple.qemu.browse,
		exts = simple.qemu.exts,
		prompt = simple.qemu.prompt,
		label = "QEMU",
		-- v4.0 (2019) on. Older majors are 2012-2016 releases whose docs bear
		-- little relation to the ones anyone reads now; raise or drop the floor
		-- here if you want them.
		minmajor = 4,
		extra_menu = {
			-- include/**/*.h doc comments + the -d log items, at this tag
			{ label = "Source API (include/ headers, -d log items)", run = function(v) M._qemu_api(v) end },
			{ label = "python-qemu-qmp (qmp-shell, the qemu.qmp library)", run = function() frozen_nested_provider("qemu-qmp", "qemu.qmp> ")() end },
		},
		-- the QMP library above the versions: it does not depend on one.
		-- (QEMU Internals, the Airbus Seclab series, is a book: Books only.)
		top_rows = {
			{ label = "python-qemu-qmp (qmp-shell, qemu.qmp) — not versioned", run = function() frozen_nested_provider("qemu-qmp", "qemu.qmp> ")() end },
		},
	}) },
	-- python-qemu-qmp (qemu.readthedocs.io/projects/python-qemu-qmp): the
	-- qmp-shell / qmp-shell-wrap commands and the qemu.qmp API, frozen.
	{ name = "QEMU QMP Python library (qmp-shell, qemu.qmp)", key = "qemu-qmp", run = frozen_nested_provider("qemu-qmp", "qemu.qmp> ") },
	{ name = "QEMU Internals (Airbus Seclab)", key = "qemu-internals", run = pick_qemu_internals },
	{ name = "ns-3 (network simulator)", key = "ns3", run = pick_ns3 },
	{ name = "Ansible (guides per release + collections reference)", key = "ansible", run = pick_ansible },
	{ name = "glibc (manual + per-version source)", key = "glibc", run = pick_glibc },
	{ name = "libbpf", key = "libbpf", run = register_versioned("libbpf", vspec(simple.libbpf, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "libbpf", extra_menu = M._api_menu("libbpf") })) },
	{ name = "bpftrace", key = "bpftrace", run = register_versioned("bpftrace", vspec(simple.bpftrace, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "bpftrace" })) },
	{ name = "eBPF reference (helpers, kfuncs, maps, program types)", key = "ebpf", run = make_simple("ebpf", simple.ebpf) },
	{ name = "eBPF guide (Cilium: architecture, XDP, tc, toolchain)", key = "cilium", run = make_simple("cilium", simple.cilium) },
	{ name = "Aya", key = "aya", run = register_versioned("aya", { src_url = "https://github.com/aya-rs/aya", tagre = "aya-v[0-9]+\\.[0-9]+\\.[0-9]+", diskpat = "^aya%-v%d", label = "Aya", docs_mode = "latest", docs_fn = pick_aya }) },
	-- drgn docs: narrative (site nav order, "[Section] Title") + the API Reference
	-- behind a sub-picker where each api_reference section and each helpers topic
	-- is its own chapter (the site crams them onto two giant pages). Inlined
	-- closure (200-local cap), same shape as angr/frida.
	{ name = "drgn", key = "drgn", run = register_versioned("drgn", vspec(simple.drgn, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "drgn", docs_mode = "latest", docs_fn = (function()
		local narrative, api_picker
		local function open_url(root, url, title)
			-- (a row naming a place in a page, "developing.html#reporting-bugs":
			-- the page, cached without its #fragment, opened at that place; the
			-- whole URL was looked up and the row opened nothing)
			local cf, frag = M._web_cf(url)
			if not cf then
				return M.notify((title or url) .. ": not in the frozen cache", vim.log.levels.WARN)
			end
			M._pending_anchor = frag
			M._page(cf, root, title or url)
		end
		local function open_row(root, sel)
			if not (sel and sel[1]) then return end
			-- match() returns two captures; keep it OUT of an `and` chain, whose
			-- binary operator would truncate it to the first value (u -> nil) and
			-- silently open nothing.
			local t, u = sel[1]:match("^([^\t]+)\t(.+)$")
			if u then open_url(root, u, t) end
		end
		api_picker = function(root)
			-- ctrl-g from an API page returns to the top-level narrative picker (this
			-- doc's main TOC, which offers "» API Reference" to drill back in),
			-- not this subpicker.
			last_picker = narrative
			docs_fzf_exec(vim.fn.readfile(root .. "/api.tsv"), {
				prompt = "drgn API reference (chapter)> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				actions = { ["default"] = function(s) open_row(root, s) end },
			})
		end
		narrative = function()
			local root = resolve_docs("drgn-docs") or (frozen_root .. "/drgn-docs")
			local entries = vim.fn.readfile(root .. "/index.tsv")
			entries[#entries + 1] = "\u{00bb} API Reference (browse by chapter)\tAPI-REF"
			last_picker = narrative
			docs_fzf_exec(entries, {
				prompt = "drgn docs> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				-- (the API Reference row previews the list it opens)
				preview_row = function(row)
					if row:match("^\u{00bb} API Reference") then
						return M._submenu_preview(row:gsub("\t.*$", ""), vim.fn.readfile(root .. "/api.tsv"))
					end
				end,
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1]:match("^\u{00bb} API Reference") then return api_picker(root) end
					open_row(root, sel)
				end },
			})
		end
		return narrative
	end)() })) },
	{
		name = "libdrgn",
		key = "libdrgn",
		run = register_versioned("libdrgn", {
			src_url = "https://github.com/osandov/drgn", tagre = "v[0-9]+\\.[0-9]+\\.[0-9]+",
			label = "libdrgn", docs_mode = "latest",
			docs_fn = function()
				pick_doxygen("libdrgn", "https://github.com/osandov/drgn", "/libdrgn", "/libdrgn", "drgn.h")
			end,
		}),
	},
	{
		name = "SFML",
		key = "sfml",
		run = register_versioned("sfml", {
			src_url = "https://github.com/SFML/SFML", tagre = "[0-9]+\\.[0-9]+\\.[0-9]+",
			label = "SFML", diskpat = "^%d", docs_mode = "latest",
			-- The newest release's published API reference (frozen set
			-- sfml-docs, Resources/tools/sfml_docs_idx.py), or doxygen run
			-- over the headers of the master branch.
			docs_fn = function()
				local REF, HDR = "API reference (sfml-dev.org, newest release, frozen)", "Headers (doxygen from the source)"
				docs_fzf_exec({ REF, HDR }, {
					prompt = "SFML docs> ",
					fzf_opts = { ["--no-multi"] = true },
					actions = { ["default"] = function(sel)
						if not (sel and sel[1]) then return end
						if sel[1] == REF then return frozen_nested_provider("sfml-docs", "SFML> ")() end
						pick_doxygen("sfml", "https://github.com/SFML/SFML", "/include", "/include", "*.hpp *.h *.inl")
					end },
				})
			end,
		}),
	},
	{ name = "SDL2", key = "sdl2", run = register_versioned("sdl2", { src_url = "https://github.com/libsdl-org/SDL", tagre = "release-2\\.[0-9]+\\.[0-9]+", diskpat = "^release%-2", label = "SDL2", docs_mode = "latest", docs_fn = make_simple("sdl2", simple.sdl2) }) },
	{ name = "SDL3", key = "sdl3", run = register_versioned("sdl3", { src_url = "https://github.com/libsdl-org/SDL", tagre = "release-3\\.[0-9]+\\.[0-9]+", diskpat = "^release%-3", label = "SDL3", docs_mode = "latest", docs_fn = make_simple("sdl3", simple.sdl3) }) },
	{ name = "OpenGL", key = "opengl", run = make_simple("opengl", simple.opengl) },
	{ name = "AFL++", key = "aflpp", run = register_versioned("aflpp", vspec(simple.aflpp, "v[0-9]+\\.[0-9]+[a-z]?", { label = "AFL++", submodules = true, symbols = "aflpp_symbols.py", extra_menu = M._api_menu("aflpp", "Source API (include/ headers, environment, custom mutator API, tool options)") })) },
	-- AFL++ vendored submodules, each also reachable on its own. The three that
	-- publish release tags get a version picker (source-only, docs_mode "none");
	-- the branch-tracked rest open source at their default branch.
	-- qemuafl/QEMU-Nyx are QEMU forks whose /docs tree is verbatim upstream QEMU
	-- (COLO-FT, rdma, arm boards, ...) and whose only root README is the generic
	-- upstream "QEMU README" too: no fork-specific prose exists. So they are
	-- source-only (docs_mode "none"): the version picker offers just Explore
	-- source; the fork changes live in patched C, read via :Src.
	-- qemuafl / QEMU-Nyx are QEMU forks: their v* (and release_0_*) tags are
	-- upstream QEMU's and hold none of the fork code, which lives on a branch:
	-- qemuafl `master`; QEMU-Nyx `qemu-nyx-4.2.0` (the default; its `master`
	-- is upstream's) and its dev / 8.1 work branches.
	{ name = "AFL++: qemuafl", key = "qemuafl", run = register_versioned("qemuafl", { url = "https://github.com/AFLplusplus/qemuafl", heads = { "master" }, tags = false, diskpat = "^master$", label = "qemuafl", docs_mode = "none" }) },
	-- unicornafl is a thin AFL++<->Unicorn bridge (Unicorn itself is a submodule,
	-- not checked out); its own docs are the fork-specific root README and the
	-- Rust-binding README. No inherited Unicorn /docs tree exists in the repo.
	{ name = "AFL++: unicornafl", key = "unicornafl", run = register_versioned("unicornafl", { url = "https://github.com/AFLplusplus/unicornafl", tagre = "[0-9]+\\.[0-9]+\\.[0-9]+", diskpat = "^%d", label = "unicornafl", sparse = "/README.md /Readme.md /bindings/rust/README.md", marker = ".git", browse = "", exts = "-e md" }) },
	{ name = "AFL++: QEMU-Nyx", key = "qemu-nyx", run = register_versioned("qemu-nyx", { url = "https://github.com/nyx-fuzz/QEMU-Nyx", heads = { "qemu-nyx-4.2.0", "qemu-nyx-4.2.0-dev", "qemu-nyx-4.2.0-dev-intel", "qemu-nyx-8.1.0-wip" }, tags = false, diskpat = "^qemu%-nyx%-", label = "qemu-nyx", docs_mode = "none",
		-- QEMU-Nyx's nyx/ API (device properties, environment, hypercalls, headers) is part of the Nyx Source API set
		extra_menu = { { label = "Source API (nyx/ at qemu-nyx-4.2.0, in the Nyx set)", run = function() M._source_api("nyx", "master") end } } }) },
	-- libnyx/packer/KVM-Nyx: the only Nyx-specific prose is each repo's root
	-- README.md. KVM-Nyx is a full Linux-kernel fork, so the old shared sparse
	-- would have pulled the entire kernel Documentation tree via /Documentation.
	{ name = "AFL++: libnyx", key = "libnyx", run = M._with_api_row("libnyx", "Source API (C API, Rust API, config keys)", make_simple("libnyx", { url = "https://github.com/nyx-fuzz/libnyx", sparse = "/README.md /Readme.md", marker = ".git", browse = "", exts = "-e md", prompt = "libnyx> " })) },
	{ name = "AFL++: packer", key = "nyx-packer", run = make_simple("nyx-packer", { url = "https://github.com/nyx-fuzz/packer", sparse = "/README.md /Readme.md", marker = ".git", browse = "", exts = "-e md", prompt = "nyx-packer> " }) },
	-- Another QEMU fork, but unlike qemuafl/qemu-nyx it DOES carry fork-specific
	-- prose: its root README.md is "QEMU LibAFL Bridge" (the upstream readme was
	-- renamed to README.qemu.rst). Scope to that README; the inherited QEMU /docs
	-- tree is dropped. Source (patched C) is read via :Src.
	{ name = "AFL++: qemu-libafl-bridge", key = "qemu-libafl-bridge", run = make_simple("qemu-libafl-bridge", { url = "https://github.com/AFLplusplus/qemu-libafl-bridge", sparse = "/README.md", marker = ".git", browse = "", exts = "-e md", prompt = "qemu-libafl-bridge> " }) },
	{ name = "AFL++: coresight-trace", key = "coresight-trace", run = make_simple("coresight-trace", { url = "https://github.com/AFLplusplus/coresight-trace", sparse = "/docs /doc /Documentation /README.md /Readme.md /README.rst /docs/resources", marker = ".git", browse = "", exts = "-e md -e rst -e txt -e adoc", prompt = "coresight-trace> " }) },
	{ name = "AFL++: grammar-mutator", key = "grammar-mutator", run = make_simple("grammar-mutator", { url = "https://github.com/AFLplusplus/Grammar-Mutator", sparse = "/docs /doc /Documentation /README.md /Readme.md /README.rst /docs/resources", marker = ".git", browse = "", exts = "-e md -e rst -e txt -e adoc", prompt = "grammar-mutator> " }) },
	{ name = "Nyx: KVM-Nyx", key = "kvm-nyx", run = M._with_api_row("kvm-nyx", "Source API (UAPI defines KVM-Nyx adds over Linux v5.10.75)", make_simple("kvm-nyx", { url = "https://github.com/nyx-fuzz/KVM-Nyx", sparse = "/README.md", marker = ".git", browse = "", exts = "-e md", prompt = "kvm-nyx> " })) },
	{ name = "Python", key = "python", run = M._site_versions("python", function(v)
		return {
			{ "Explore source", function()
				require("config.src").open("python/v" .. v, "https://github.com/python/cpython", nil, nil, v)
			end },
		}
	end) },
	{ name = "CMake (reference, manuals, per-version)", key = "cmake", run = M._site_versions("cmake", function(v)
		return { { "Explore source", function() M._sites.cmake.explore(v) end } }
	end) },
	-- C/C++ package managers: Conan 2 (a built site per 2.x minor) and vcpkg
	-- (built from microsoft/vcpkg-docs main; one version).
	{ name = "Conan 2 (C/C++ package manager)", key = "conan", run = M._site_versions("conan", function(v)
		return { { "Explore source", function()
			require("config.src").open("conan/release-" .. v, M._sites.conan.repo, nil, nil, "release/" .. v)
		end } }
	end) },
	{ name = "vcpkg (C/C++ package manager)", key = "vcpkg", run = function()
		M._ensure_site("vcpkg", "current", function(site)
			if not site then
				return M.notify("Docs: the vcpkg docs could not be built (git, python3 with PyYAML and pandoc are needed)", vim.log.levels.WARN)
			end
			M._site_menu("vcpkg", "current (vcpkg-docs main)", site, {})
		end)
	end },
	{ name = "LLVM", key = "llvm", run = register_versioned("llvm", vspec(simple.llvm, "llvmorg-[0-9]+\\.[0-9]+\\.[0-9]+", {
		label = "LLVM", diskpat = "^llvmorg%-%d",
		extra_menu = { { label = "Clang manual (this release)", run = function(v) M._open_site("clang", v) end } },
	})) },
	{ name = "Clang (manual: sanitizers, SanitizerCoverage, options)", key = "clang", run = register_versioned("clang", {
		url = simple.llvm.url, sparse = "/clang/docs", marker = "clang/docs", browse = "/clang/docs",
		exts = "-e rst -e md -e txt", prompt = "Clang> ", tagre = "llvmorg-[0-9]+\\.[0-9]+\\.[0-9]+",
		diskpat = "^llvmorg%-%d", label = "Clang",
	}) },
	{ name = "Xen", key = "xen", run = register_versioned("xen", vspec(simple.xen, "RELEASE-[0-9]+\\.[0-9]+\\.[0-9]+", { label = "Xen", diskpat = "^RELEASE%-%d", extra_menu = M._api_menu("xen") })) },
	-- felixcloutier.com/x86: every x86/amd64 instruction is a chapter, prefixed
	-- by its index category ([Core Instruction] AAA, [SGX/SMX/VMX/Xeon Phi
	-- Instruction]). Tables span-expanded (fc_tables.py) + width-compacted at
	-- build time. Inlined (no module local) to stay under the 200-local cap.
	{ name = "x86 Instruction Reference (felixcloutier)", key = "x86-insns",
		run = frozen_web_provider("x86-insns", "x86 instruction> ") },
	-- Ralf Brown's Interrupt List (ctyme.com HTML build): one chapter per
	-- interrupt (INT 00h .. INT FFh), each page carrying all of that interrupt's
	-- BIOS/DOS/vendor function entries. The low-level firmware/DOS companion to
	-- the x86 instruction reference.
	{ name = "Ralf Brown's Interrupt List (RBIL)", key = "rbil",
		run = frozen_web_provider("rbil", "RBIL interrupt> ") },
	{ name = "C standard (C23 draft)", key = "cstd", run = function() pick_pdf("c-draft", "C draft> ") end },
	{ name = "C++ standard (draft)", key = "cppstd", run = function() pick_pdf("cpp-draft", "C++ draft> ") end },
	{ name = "DWARF 5 spec", key = "dwarf", run = function() pick_pdf("dwarf5", "DWARF 5> ") end },
	{ name = "x86-64 System V ABI (Intel/AMD64)", key = "abi", run = function() pick_pdf("x86-64-abi", "x86-64 ABI> ") end },
	{ name = "ELF Handling For Thread-Local Storage", key = "tls", run = function() pick_pdf("tls", "TLS> ") end },
	-- SPDM Specification (DMTF DSP0274, release 1.4.0): device attestation.
	{ name = "SPDM Specification (DSP0274, 1.4.0)", key = "spdm", run = function() pick_pdf("spdm", "SPDM> ") end },
	{ name = "Commands (man 1)", key = "man1", run = function() pick_man(1) end },
	{ name = "System calls (man 2)", key = "man2", run = function() pick_man(2) end },
	{ name = "Library functions (man 3)", key = "man3", run = function() pick_man(3) end },
	{ name = "Devices (man 4)", key = "man4", run = function() pick_man(4) end },
	{ name = "File formats (man 5)", key = "man5", run = function() pick_man(5) end },
	{ name = "Miscellaneous (man 7)", key = "man7", run = function() pick_man(7) end },
	{ name = "System administration (man 8)", key = "man8", run = function() pick_man(8) end },
	{ name = "POSIX (0p/1p/3p/7p)", key = "manposix", run = function() pick_man("posix") end },
	-- The C and C++ reference, frozen from the cppreference offline archive
	-- (Resources/tools/cppreference_build.py): category -> page, offline, and
	-- part of :DocsGrep like every other set. It replaces a cppman provider
	-- that asked for a symbol at a prompt, cached cppman's own numbered menu
	-- as the "page", and downloaded every page live.
	{ name = "C / C++ reference (cppreference)", key = "cppreference", run = frozen_nested_provider("cppreference", "C / C++ reference> ") },
	{ name = "herd7 / litmus7 manuals", key = "herd7", run = pick_herd7 },
	{ name = "OSDev wiki", key = "osdev", run = pick_osdev },
	{ name = "systemd (man pages, directives, systemd.io, blog)", key = "systemd", run = frozen_nested_provider("systemd", "systemd> ") },
	{ name = "LKL (Linux Kernel Library: docs, API, source, fuzzers)", key = "lkl", run = pick_lkl },
	{ name = "Docker (Dockerfile, CLI, Compose, build, storage)", key = "docker", run = frozen_nested_provider("docker", "Docker> ") },
	{ name = "Podman (docs.podman.io + Python SDK)", key = "podman", run = pick_podman },
	{ name = "herdtools7 (cat models, litmus tests)", key = "herdtools7", run = make_simple("herdtools7", simple.herdtools7) },
	{ name = "NetBSD kernel internals (man 9)", key = "nbsd9", run = function() pick_nbsd(9) end },
	{ name = "NetBSD drivers (man 4)", key = "nbsd4", run = function() pick_nbsd(4) end },
	{ name = "OCaml (stdlib)", key = "ocaml", run = pick_ocaml },
	-- seL4: a launcher for the whitepaper (PDF, one page), the reference manual
	-- (PDF split per chapter -> subpicker), the docs.sel4.systems site (frozen,
	-- "[Section] Title" -> subpicker) and the publications list (one page). All
	-- frozen. Whitepaper/publications set last_picker back to this menu; the two
	-- subpickers set their own (each doc's top). Inline IIFE (200-local cap).
	{ name = "seL4 (microkernel)", key = "sel4-docs", run = (function()
		local menu
		local WP = "https://sel4.systems/About/seL4-whitepaper.pdf"
		local PUB = "https://sel4.systems/Research/publications.html"
		-- Two pages of the set no index row names: :DocsFile / :DocsGrep from
		-- a sel4-docs page list and search them with the rest (M._set_extras).
		M._set_extras = M._set_extras or {}
		M._set_extras["sel4-docs"] = { { title = "seL4 Whitepaper", url = WP }, { title = "seL4 Publications", url = PUB } }
		local function open_frozen(url, title)
			last_picker = menu
			local cf, frag = M._web_cf(url)
			cf = cf or (frozen_root .. "/.webcache/" .. vim.fn.sha256(url) .. ".txt")
			local ddir = resolve_docs("sel4-docs") or (frozen_root .. "/sel4-docs")
			if vim.fn.filereadable(cf) == 1 then
				M._pending_anchor = frag
				M._page(cf, ddir, title)
			else
				M.notify(title .. ": not in the frozen cache", vim.log.levels.WARN)
			end
		end
		menu = function()
			last_picker = menu
			docs_fzf_exec({ "Whitepaper", "Manual", "Documentation", "Publications" }, {
				prompt = "seL4> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1] == "Whitepaper" then return open_frozen(WP, "seL4 Whitepaper") end
					if sel[1] == "Manual" then return frozen_web_provider("sel4-manual", "seL4 manual (chapter)> ")() end
					if sel[1] == "Documentation" then return frozen_web_provider("sel4-docs", "seL4 docs> ")() end
					if sel[1] == "Publications" then return open_frozen(PUB, "seL4 Publications") end
				end },
			})
		end
		return menu
	end)() },
	{ name = "Haskell (Hoogle)", key = "haskell", run = pick_haskell },
	-- One top-level "Rust" entry grouping the books (the Rust Book, the
	-- Rustonomicon, the Async Book and the Cargo Book: the frozen set
	-- rust-books) and the two language references: the Rust Reference
	-- (rust-lang/reference, browsed live) and the Standard Library (the
	-- frozen doc.rust-lang.org/std site). A launcher like the Books menu - each
	-- choice runs its own picker (which sets its own ctrl-g target), so it does not
	-- touch last_picker itself.
	{ name = "Rust", key = "rust", run = function()
		local BOOKS = "The Books: The Rust Programming Language, Rustonomicon, Async Book, Cargo Book"
		docs_fzf_exec({ BOOKS, "The Rust Reference", "The Standard Library (std)" }, {
			prompt = "Rust> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				if sel[1]:match("^The Standard Library") then return pick_rust_std() end
				-- The four mdBooks, frozen from their current-stable HTML
				-- (Resources/tools/rust_books_idx.py): book -> chapter.
				if sel[1] == BOOKS then return frozen_nested_provider("rust-books", "Rust books> ")() end
				-- The Rust Reference (rust-lang/reference), browsed live from its /src.
				if not (have("git") and have("fd")) then
					return M.notify("git and fd are needed for the Rust reference", vim.log.levels.WARN)
				end
				ensure_repo(data_root .. "/rust/reference", "https://github.com/rust-lang/reference", "/src", "src", function(d)
					pick_files(d .. "/src", "-e md", "Rust reference> ")
				end)
			end },
		})
	end },
	-- Serde: the serde.rs guide (frozen, "[Section] Title" in sidebar order)
	-- plus the crate API reference browsed live from docs.rs. Launcher like
	-- the Books menu: each choice sets its own ctrl-g target.
	{ name = "Serde", key = "serde-guide", run = function()
		docs_fzf_exec({ "Guide (serde.rs)", "Crate reference (docs.rs)" }, {
			prompt = "Serde> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				if sel[1]:match("^Crate") then return pick_crate("serde", {})() end
				return frozen_web_provider("serde-guide", "Serde guide> ")()
			end },
		})
	end },
	-- Dioxus: the crate API reference (live docs.rs) plus the dioxuslabs.com
	-- 0.7 guide (frozen, "[Section] Title" in sidebar order).
	{ name = "Dioxus", key = "dioxus-guide", run = function()
		docs_fzf_exec({ "Crate reference (docs.rs)", "Guide (dioxuslabs.com 0.7)" }, {
			prompt = "Dioxus> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				if sel[1]:match("^Crate") then return pick_crate("dioxus", {})() end
				return frozen_web_provider("dioxus-guide", "Dioxus guide> ")()
			end },
		})
	end },
	-- chumsky: crate-only (docs.rs). The crate root doc's own headings
	-- ("Sections") plus the item browser ("Crate items"), both live.
	{ name = "chumsky (parser combinators)", key = "chumsky",
		run = pick_crate("chumsky", { sections = true }) },
	-- Frida docs: the frida.re/docs handbook (site sidebar order, "[Section]
	-- Title") with the API Reference (JS/C/Gum/Core/Swift/Go) behind a separate
	-- sub-picker. Inlined closure (200-local cap), same shape as angr.
	{ name = "Frida", key = "frida", run = register_versioned("frida", { src_url = "https://github.com/frida/frida", tagre = "[0-9]+\\.[0-9]+\\.[0-9]+", diskpat = "^%d", label = "Frida", docs_mode = "latest", docs_fn = (function()
		local narrative, api_picker
		local function open_url(root, url, title)
			-- (a row naming a place in a page, "developing.html#reporting-bugs":
			-- the page, cached without its #fragment, opened at that place; the
			-- whole URL was looked up and the row opened nothing)
			local cf, frag = M._web_cf(url)
			if not cf then
				return M.notify((title or url) .. ": not in the frozen cache", vim.log.levels.WARN)
			end
			M._pending_anchor = frag
			M._page(cf, root, title or url)
		end
		local function open_row(root, sel)
			if not (sel and sel[1]) then return end
			-- match() returns two captures; keep it OUT of an `and` chain, whose
			-- binary operator would truncate it to the first value (u -> nil) and
			-- silently open nothing.
			local t, u = sel[1]:match("^([^\t]+)\t(.+)$")
			if u then open_url(root, u, t) end
		end
		api_picker = function(root)
			-- ctrl-g from an API page returns to the top-level narrative picker (this
			-- doc's main TOC, which offers "» API Reference" to drill back in),
			-- not this subpicker.
			last_picker = narrative
			docs_fzf_exec(vim.fn.readfile(root .. "/api.tsv"), {
				prompt = "Frida API reference> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				actions = { ["default"] = function(s) open_row(root, s) end },
			})
		end
		narrative = function()
			local root = resolve_docs("frida-docs") or (frozen_root .. "/frida-docs")
			local entries = vim.fn.readfile(root .. "/index.tsv")
			entries[#entries + 1] = "\u{00bb} API Reference (JavaScript / C / Gum / Core / Swift / Go)\tAPI-REF"
			last_picker = narrative
			docs_fzf_exec(entries, {
				prompt = "Frida docs> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				-- (the API Reference row previews the list it opens)
				preview_row = function(row)
					if row:match("^\u{00bb} API Reference") then
						return M._submenu_preview(row:gsub("\t.*$", ""), vim.fn.readfile(root .. "/api.tsv"))
					end
				end,
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1]:match("^\u{00bb} API Reference") then return api_picker(root) end
					open_row(root, sel)
				end },
			})
		end
		return narrative
	end)() }) },
	{ name = "Triton", key = "triton", run = register_versioned("triton", vspec(simple.triton, "v[0-9]+\\.[0-9]+(\\.[0-9]+)?", { label = "Triton", docs_mode = "latest", docs_fn = frozen_web_provider("triton-docs", "Triton (Python API)> ") })) },
	-- Miasm (cea-sec): RE framework. :Docs = a generated API reference (static
	-- ast docstring extraction of the miasm.* modules) plus the doc/ notebook
	-- guides and cheatsheets; :Src = the versioned source. No online docs site.
	{ name = "Miasm (RE framework)", key = "miasm", run = register_versioned("miasm", { src_url = "https://github.com/cea-sec/miasm", tagre = "v0\\.[0-9]+\\.[0-9]+", diskpat = "^v0", label = "miasm", docs_mode = "latest", docs_fn = frozen_web_provider("miasm-docs", "miasm docs> ") }) },
	-- What The Fuzz (wtf): 0vercl0k's snapshot fuzzer. :Docs = README +
	-- linux_mode setup guides at the chosen tag; :Src = full source. Vendored
	-- libs under /src are not in the docs sparse.
	{ name = "What The Fuzz (wtf)", key = "wtf", run = register_versioned("wtf", { url = "https://github.com/0vercl0k/wtf", tagre = "v[0-9]+\\.[0-9]+\\.[0-9]+", sparse = "/README.md /linux_mode", marker = "README.md", browse = "", exts = "-e md", prompt = "wtf docs> ", label = "wtf" }) },
	-- kAFL (IntelLabs snapshot fuzzer for full VM kernel/driver targets): one
	-- entry grouping the frozen intellabs.github.io/kAFL docs and every IntelLabs
	-- kAFL source repo (the umbrella deployment repo + the components) under
	-- sub-pickers. Scope is IntelLabs kAFL only - the nyx-fuzz org (Nyx, its
	-- QEMU-Nyx, ...) stays in its own separate entries. register_versioned still
	-- runs for each repo (VERSIONED_PICK / :V / :Src wiring preserved); built once
	-- via an IIFE so no module-chunk locals are added (200-local cap).
	{ name = "kAFL (Intel snapshot fuzzer)", key = "kafl", run = (function()
		local docs = frozen_web_provider("kafl-docs", "kAFL docs> ")
		local SRC = {
			{ "kAFL (umbrella / deployment)", register_versioned("kafl", { src_url = "https://github.com/IntelLabs/kAFL", tagre = "v[0-9]+\\.[0-9]+(\\.[0-9]+)?", diskpat = "^v%d", label = "kAFL", docs_mode = "none" }) },
			{ "kafl.fuzzer (the fuzzer)", register_versioned("kafl-fuzzer", { url = "https://github.com/IntelLabs/kafl.fuzzer", tagre = "v[0-9]+\\.[0-9]+(\\.[0-9]+)?", diskpat = "^v%d", label = "kafl.fuzzer", docs_mode = "none" }) },
			{ "kafl.targets", register_versioned("kafl-targets", { url = "https://github.com/IntelLabs/kafl.targets", tagre = "v[0-9]+\\.[0-9]+(\\.[0-9]+)?", diskpat = "^v%d", label = "kafl.targets", docs_mode = "none" }) },
			{ "kafl.qemu (IntelLabs QEMU fork)", register_versioned("kafl-qemu", { url = "https://github.com/IntelLabs/kafl.qemu", tagre = "v[0-9]+\\.[0-9]+(\\.[0-9]+)?", diskpat = "^v%d", label = "kafl.qemu", docs_mode = "none" }) },
			{ "kafl.libxdc (Intel-PT decoder)", register_versioned("kafl-libxdc", { url = "https://github.com/IntelLabs/kafl.libxdc", tagre = "v[0-9]+\\.[0-9]+(\\.[0-9]+)?", diskpat = "^v%d", label = "kafl.libxdc", docs_mode = "none" }) },
			{ "kafl.linux (KVM-Nyx host kernel)", register_versioned("kafl-linux", { url = "https://github.com/IntelLabs/kafl.linux", tagre = "kvm-nyx.*", diskpat = "^kvm%-nyx", label = "kafl.linux", docs_mode = "none" }) },
		}
		local function source_menu()
			local labels = {}
			for _, e in ipairs(SRC) do
				labels[#labels + 1] = e[1]
			end
			docs_fzf_exec(labels, {
				prompt = "kAFL source> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						if not (sel and sel[1]) then
							return
						end
						for _, e in ipairs(SRC) do
							if e[1] == sel[1] then
								return e[2]()
							end
						end
					end,
				},
			})
		end
		return function()
			docs_fzf_exec({ "Documentation", "Explore source (kAFL + components)" }, {
				prompt = "kAFL> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						if not (sel and sel[1]) then
							return
						end
						if sel[1] == "Documentation" then
							return docs()
						end
						return source_menu()
					end,
				},
			})
		end
	end)() },
	-- angr docs: narrative handbook (docs.angr.io sidebar order, "[Section] Title")
	-- with the API Reference (angr.* modules) behind a separate sub-picker. Inlined
	-- (not a module local) to stay under the 200-local main-chunk cap.
	{ name = "angr", key = "angr", run = register_versioned("angr", vspec(simple.angr, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "angr", docs_mode = "latest", docs_fn = (function()
		-- IIFE so the picker is a self-referential closure (ctrl-g/last_picker) without
		-- adding a module-chunk local (200-local cap).
		local narrative, api_picker
		local function open_url(root, url, title)
			-- (a row naming a place in a page, "developing.html#reporting-bugs":
			-- the page, cached without its #fragment, opened at that place; the
			-- whole URL was looked up and the row opened nothing)
			local cf, frag = M._web_cf(url)
			if not cf then
				return M.notify((title or url) .. ": not in the frozen cache", vim.log.levels.WARN)
			end
			M._pending_anchor = frag
			M._page(cf, root, title or url)
		end
		local function open_row(root, sel)
			if not (sel and sel[1]) then return end
			-- match() returns two captures; keep it OUT of an `and` chain, whose
			-- binary operator would truncate it to the first value (u -> nil) and
			-- silently open nothing.
			local t, u = sel[1]:match("^([^\t]+)\t(.+)$")
			if u then open_url(root, u, t) end
		end
		api_picker = function(root)
			-- ctrl-g from an API page returns to the top-level narrative picker (this
			-- doc's main TOC, which offers "» API Reference" to drill back in),
			-- not this subpicker.
			last_picker = narrative
			docs_fzf_exec(vim.fn.readfile(root .. "/api.tsv"), {
				prompt = "angr API reference (module)> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				actions = { ["default"] = function(s) open_row(root, s) end },
			})
		end
		-- The dependencies' references (docs.angr.io/projects/<dep>): one
		-- frozen set each, one row each in the angr menu, a picker of its pages.
		local deps = {
			{ set = "angr-cle-docs", label = "CLE API reference (cle: binary loader)" },
			{ set = "angr-archinfo-docs", label = "archinfo API reference (architectures)" },
			{ set = "angr-pyvex-docs", label = "PyVEX API reference (VEX IR lifter)" },
			{ set = "angr-claripy-docs", label = "claripy API reference (solver engine)" },
		}
		local function dep_root(set)
			local r = resolve_docs(set) or (frozen_root .. "/" .. set)
			return vim.fn.filereadable(r .. "/index.tsv") == 1 and r or nil
		end
		local function dep_picker(d)
			local root = dep_root(d.set)
			if not root then
				return M.notify(d.label .. ": not built", vim.log.levels.WARN)
			end
			last_picker = narrative
			docs_fzf_exec(vim.fn.readfile(root .. "/index.tsv"), {
				prompt = d.set:gsub("^angr%-", ""):gsub("%-docs$", "") .. " docs> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				actions = { ["default"] = function(s) open_row(root, s) end },
			})
		end
		narrative = function()
			local root = resolve_docs("angr-docs") or (frozen_root .. "/angr-docs")
			local entries = vim.fn.readfile(root .. "/index.tsv")
			entries[#entries + 1] = "\u{00bb} API Reference (browse angr.* modules)\tAPI-REF"
			for i, d in ipairs(deps) do
				if dep_root(d.set) then
					entries[#entries + 1] = "\u{00bb} " .. d.label .. "\tDEP-" .. i
				end
			end
			last_picker = narrative
			docs_fzf_exec(entries, {
				prompt = "angr docs> ",
				fzf_opts = { ["--with-nth"] = "1", ["--delimiter"] = "\\t", ["--no-multi"] = true },
				preview_dir = root,
				-- (the API Reference row previews the list it opens)
				preview_row = function(row)
					if row:match("^\u{00bb} API Reference") then
						return M._submenu_preview(row:gsub("\t.*$", ""), vim.fn.readfile(root .. "/api.tsv"))
					end
					local i = tonumber(row:match("\tDEP%-(%d+)$") or "")
					if i and deps[i] and dep_root(deps[i].set) then
						return M._submenu_preview(row:gsub("\t.*$", ""), vim.fn.readfile(dep_root(deps[i].set) .. "/index.tsv"))
					end
				end,
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1]:match("^\u{00bb} API Reference") then return api_picker(root) end
					local i = tonumber(sel[1]:match("\tDEP%-(%d+)$") or "")
					if i and deps[i] then return dep_picker(deps[i]) end
					open_row(root, sel)
				end },
			})
		end
		return narrative
	end)(), extra_menu = M._api_menu("angr", "Source API (every public module, class, function; from the source)") })) },
	{ name = "BAP (Binary Analysis Platform)", key = "bap", run = register_versioned("bap", { src_url = "https://github.com/BinaryAnalysisPlatform/bap", tagre = "v[0-9]+\\.[0-9]+\\.[0-9]+", label = "BAP", docs_mode = "latest", docs_fn = make_wiki("bap", "https://github.com/BinaryAnalysisPlatform/bap.wiki.git", "BAP> ") }) },
	{ name = "QBDI (Quarkslab)", key = "qbdi", run = register_versioned("qbdi", vspec(simple.qbdi, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "QBDI", docs_mode = "latest", docs_fn = frozen_web_provider("qbdi-docs", "QBDI docs> ") })) },
	{ name = "Capstone", key = "capstone", run = register_versioned("capstone", vspec(simple.capstone, "v?[0-9]+\\.[0-9]+\\.[0-9]+", { label = "Capstone", docs_mode = "latest", docs_fn = pick_capstone_docs, extra_menu = M._api_menu("capstone") })) },
	{ name = "Rizin", key = "rizin", run = register_versioned("rizin", vspec(simple.rizin, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "Rizin", docs_mode = "latest", docs_fn = pick_rizin_book })) },
	-- Binary Ninja: releases were tagged "vN.N.N-stable" up to v5.0 and
	-- "stable/N.N.N" since (stable/6.0.10601 is the newest), so both shapes are
	-- accepted and sorted numerically (vsort) so 6.0 lists above v5.0. The dev
	-- channel's ~900 "dev/N.N.N" tags would flood the picker; the `dev` branch
	-- stands in for it. Docs are the two frozen binary.ninja sites (latest
	-- only), reached from "Browse Documentation" under any version.
	{ name = "Binary Ninja", key = "binja", run = register_versioned("binja", vspec(simple.binja, "v[0-9]+\\.[0-9]+\\.[0-9]+-stable|stable/[0-9]+\\.[0-9]+\\.[0-9]+", {
		-- diskpat is a Lua pattern (no alternation): anything with a digit is a
		-- version dir under binja/ ("v5.0.7648-stable", "stable~6.0.10601").
		label = "Binary Ninja", diskpat = "%d", vsort = true, heads = { "dev" }, docs_mode = "latest",
		docs_fn = function()
			docs_fzf_exec({ "User Documentation", "Developer Documentation" }, {
				prompt = "Binary Ninja docs> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1] == "User Documentation" then
						return frozen_web_provider("binja-user-docs", "Binary Ninja (User)> ")()
					end
					frozen_web_provider("binja-dev-docs", "Binary Ninja (Dev)> ")()
				end },
			})
		end,
	})) },
	{ name = "LIEF", key = "lief", run = register_versioned("lief", vspec(simple.lief, "[0-9]+\\.[0-9]+\\.[0-9]+", { label = "LIEF", diskpat = "^%d", docs_mode = "latest", docs_fn = frozen_web_provider("lief-docs", "LIEF docs> ") })) },
	{ name = "pyelftools", key = "pyelftools", run = register_versioned("pyelftools", vspec(simple.pyelftools, "v[0-9]+\\.[0-9]+", { label = "pyelftools" })) },
	{ name = "QBinDiff", key = "qbindiff", run = register_versioned("qbindiff", vspec(simple.qbindiff, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "QBINDiff", docs_mode = "latest", docs_fn = frozen_web_provider("qbindiff-docs", "QBinDiff docs> ") })) },
	{ name = "Qiling", key = "qiling", run = register_versioned("qiling", vspec(simple.qiling, "v?[0-9]+\\.[0-9]+\\.[0-9]+", { label = "Qiling", docs_mode = "latest", docs_fn = pick_qiling_docs })) },
	{ name = "PANDA", key = "panda", run = make_simple("panda", simple.panda) },
	{ name = "Volatility", key = "volatility", run = register_versioned("volatility", vspec(simple.volatility, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "Volatility" })) },
	{ name = "syzkaller", key = "syzkaller", run = make_simple("syzkaller", simple.syzkaller) },
			{ name = "Unicorn", key = "unicorn", run = register_versioned("unicorn", vspec(simple.unicorn, "[0-9]+\\.[0-9]+(\\.[0-9]+)?", { label = "Unicorn", vsort = true, diskpat = "^v?%d", minmajor = 0, extra_menu = M._api_menu("unicorn") })) },
	{ name = "Keystone", key = "keystone", run = register_versioned("keystone", vspec(simple.keystone, "v?[0-9]+\\.[0-9]+\\.[0-9]+", { label = "Keystone", extra_menu = M._api_menu("keystone") })) },
	{ name = "pwntools", key = "pwntools", run = register_versioned("pwntools", vspec(simple.pwntools, "[0-9]+\\.[0-9]+\\.[0-9]+", { label = "pwntools", diskpat = "^%d", docs_mode = "latest", docs_fn = frozen_web_provider("pwntools-docs", "pwntools docs> ") })) },
	-- UEFI: the UEFI Forum's specifications (frozen set uefi-specs: UEFI
	-- 2.11, PI 1.10, ACPI 6.6 from uefi.org/specs; uefi_specs_idx.py) and
	-- edk2 per release tag (MdePkg API, wiki, source).
	{ name = "UEFI (UEFI / PI / ACPI specifications, edk2)", key = "uefi", run = (function()
		local edk2 = register_versioned("uefi", vspec(simple.uefi, "edk2-stable[0-9]+", { label = "UEFI (edk2)", diskpat = "^edk2%-stable%d", docs_mode = "latest", docs_fn = make_wiki("uefi-wiki", "https://github.com/tianocore/tianocore.github.io.wiki.git", "EDK II Wiki> "), extra_menu = M._api_menu("uefi") }))
		return function()
			local SPECS, EDK2 = "Specifications (UEFI 2.11, PI 1.10, ACPI 6.6)", "edk2 (per release: MdePkg API, wiki, source)"
			docs_fzf_exec({ SPECS, EDK2 }, {
				prompt = "UEFI> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1] == SPECS then return frozen_nested_provider("uefi-specs", "UEFI specs> ")() end
					edk2()
				end },
			})
		end
	end)() },
	{ name = "coreboot", key = "coreboot", run = register_versioned("coreboot", vspec(simple.coreboot, "[0-9]+\\.[0-9]+", { label = "coreboot", diskpat = "^%d" })) },
	{ name = "U-Boot", key = "uboot", run = register_versioned("uboot", vspec(simple.uboot, "v[0-9]{4}\\.[0-9]+", { label = "U-Boot" })) },
	{ name = "Android (bionic internals)", key = "android", run = make_simple("android", simple.android) },
	{ name = "Android kernel (ACK, versioned)", key = "android-kernel", run = pick_android_kernel },
	{ name = "DynamoRIO (DBI, Pin alternative)", key = "dynamorio", run = register_versioned("dynamorio", vspec(simple.dynamorio, "release_[0-9]+\\.[0-9]+\\.[0-9]+", { label = "DynamoRIO", diskpat = "^release_%d", docs_mode = "latest", docs_fn = frozen_web_provider("dynamorio-docs", "DynamoRIO docs> ") })) },
	{ name = "TinyInst (Project Zero DBI)", key = "tinyinst", run = make_simple("tinyinst", simple.tinyinst) },
	-- Nyx: a launcher for the repo documentation (nyx-fuzz/Nyx README, live) and
	-- the frozen USENIX Security 2021 paper. Inline menu (no module local).
	{ name = "Nyx (snapshot fuzzer)", key = "nyx", run = (function()
		local PAPER = "https://www.usenix.org/system/files/sec21-schumilo.pdf"
		local menu
		menu = function()
			last_picker = menu
			docs_fzf_exec({ "Documentation (nyx-fuzz/Nyx)", "Paper: Nyx - Greybox Hypervisor Fuzzing (USENIX Security 2021)",
				"Source API (nyx.h, packer options, libnyx config, QEMU-Nyx nyx/)" }, {
				prompt = "Nyx> ",
				fzf_opts = { ["--no-multi"] = true },
				-- the paper row previews the paper; the docs row what it lists
				preview_row = function(row)
					if row:match("^Paper") then
						local cf = M._web_cf(PAPER)
						return cf and { path = cf, webcache = true, listed = true, lnum = 1 } or { missing = true, url = PAPER }
					end
					return { fly = true, lines = { row, "", "The nyx-fuzz/Nyx repository's documentation (README and docs/),",
						"browsed as files of the clone." } }
				end,
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1]:match("^Source API") then
						return M._source_api("nyx", "master")
					end
					if sel[1]:match("^Paper") then
						last_picker = menu
						local cf = resolve_docs(".webcache/" .. vim.fn.sha256(PAPER) .. ".txt")
							or (frozen_root .. "/.webcache/" .. vim.fn.sha256(PAPER) .. ".txt")
						if vim.fn.filereadable(cf) == 1 then
							return M._page(cf, nil, "Nyx (USENIX Security 2021)")
						end
						return M.notify("Nyx paper: not in the frozen cache", vim.log.levels.WARN)
					end
					return make_simple("nyx", simple.nyx)()
				end },
			})
		end
		return menu
	end)() },
	{ name = "LibAFL", key = "libafl", run = register_versioned("libafl", vspec(simple.libafl, "[0-9]+\\.[0-9]+\\.[0-9]+", {
		label = "LibAFL", diskpat = "^%d", submodules = true, src_sparse = LIBAFL_SRC_SPARSE,
		-- the book in SUMMARY order, then crate/util READMEs, then fuzzers/ examples
		book_tree = { summary = "docs/src/SUMMARY.md", exts = { "md", "rst", "txt", "adoc" }, examples = "fuzzers" },
		-- the frozen rustdoc of the 11 LibAFL crates (Resources/docs/libafl-api)
		api_set = "libafl-api", -- (a string field: :DocsGrep/:DocsSymbol libafl find the set through it)
		extra_menu = { { label = "API reference (docs.rs)", run = function(v, spec) M._frozen_api_at(spec.api_set, v, "LibAFL") end },
			-- pub items docs.rs has no page for (systemmode, feature-gated), from the source
			M._api_menu("libafl", "Source API (pub items without a docs.rs page)")[1] },
	})) },
	{ name = "CodeQL", key = "codeql", run = register_versioned("codeql", vspec(simple.codeql, "v[0-9]+\\.[0-9]+\\.[0-9]+", { label = "CodeQL" })) },
	{ name = "lld (LLVM linker)", key = "lld", run = make_simple("lld", simple.lld) },
	{ name = "lldb (lldb.llvm.org at main; raw docs per release)", key = "lldb", run = register_versioned("lldb", vspec(simple.lldb, "llvmorg-[0-9]+\\.[0-9]+\\.[0-9]+", { label = "lldb", diskpat = "^llvmorg%-%d", heads = { "main" } })) },
	{ name = "Mach-O format", key = "macho", run = make_simple("macho", simple.macho) },
	{ name = "Win32 API", key = "winsdk", run = make_simple("winsdk", simple.winsdk) },
	-- Windows drivers: the WDK guides (windows-driver-docs) and the DDI
	-- reference (windows-driver-docs-ddi, with its symbol index), both live
	-- clones of their MicrosoftDocs repos.
	{ name = "Windows Driver (WDK guides + DDI reference)", key = "windriver", run = (function()
		local guides, ddi = make_simple("windriver", simple.windriver), make_simple("wdkddi", simple.wdkddi)
		return function()
			local G, D = "Guides (windows-driver-docs)", "DDI reference (windows-driver-docs-ddi: functions, structures, IOCTLs)"
			docs_fzf_exec({ D, G }, {
				prompt = "Windows Driver> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					if not (sel and sel[1]) then return end
					if sel[1] == G then return guides() end
					ddi()
				end },
			})
		end
	end)() },
	{ name = "PE / COFF format", key = "pe", run = make_simple("pe", simple.pe) },
	-- SQLite: sqlite.org's reference, frozen (the set sqlite-docs: the C
	-- interface pages, cintro and the SQL language pages, with every
	-- sqlite3_* / SQLITE_* name in its symbol index;
	-- Resources/tools/sqlite_docs_idx.py), and the annotated sqlite.h header.
	{ name = "SQLite (C API + SQL language reference, sqlite.h)", key = "sqlite", run = function()
		local REF, HDR = "Reference (sqlite.org: C interface, SQL language)", "sqlite.h (the annotated header source)"
		docs_fzf_exec({ REF, HDR }, {
			prompt = "SQLite> ",
			fzf_opts = { ["--no-multi"] = true },
			actions = { ["default"] = function(sel)
				if not (sel and sel[1]) then return end
				if sel[1] == REF then return frozen_nested_provider("sqlite-docs", "SQLite> ")() end
				pick_sqlite()
			end },
		})
	end },
	{ name = "Ghidra (docs + Java API, versioned)", key = "ghidra", run = pick_ghidra },
	{ name = "Multiboot specs", key = "multiboot", run = pick_multiboot },
	{ name = "GNU Make manual", key = "make", run = function()
		local row = { title = "GNU Make manual", key = "gnu-make-manual" .. M._web_rev, ft = "markdown", set = "GNU Make",
			cmd = M._web_render_cmd("https://www.gnu.org/software/make/manual/make.html", "body", "texinfo,abs") }
		M._fly_register("GNU Make", { row })
		M._fly_open(row)
	end },
	{ name = "GNU ld (linker)", key = "ld", run = M._choice_menu("GNU ld> ", {
		{ "Manual (sourceware.org: linker scripts, options, BFD)", frozen_web_provider("gnu-ld", "GNU ld manual> ") },
		{ "ld(1) man page", man_provider("man ld", "ld(1)") },
	}) },
	{ name = "GNU as (assembler)", key = "as", run = M._choice_menu("GNU as> ", {
		{ "Manual (sourceware.org: directives, machine dependencies)", frozen_web_provider("gnu-as", "GNU as manual> ") },
		{ "as(1) man page", man_provider("man as", "as(1)") },
	}) },
	-- NASM: the Netwide Assembler manual (nasm.us/docs/3.02, the newest
	-- release), frozen as the set nasm-docs: chapters and appendices, each
	-- opening its numbered sections (Resources/tools/nasm_set_idx.py,
	-- nasm_prefilter.py). nasm(1) / ndisasm(1) join the menu only where
	-- they are installed; the manual covers both (chapter 2, appendix B).
	{ name = "NASM (Netwide Assembler manual)", key = "nasm", run = function()
		local manual = frozen_nested_provider("nasm-docs", "NASM 3.02 manual> ")
		vim.fn.system({ "man", "-w", "nasm" })
		if vim.v.shell_error ~= 0 then
			return manual()
		end
		M._choice_menu("NASM> ", {
			{ "Manual 3.02 (nasm.us: chapters, sections, instruction list)", manual, function()
				local idx = resolve_docs("nasm-docs/index.tsv") or (frozen_root .. "/nasm-docs/index.tsv")
				local ok, rows = pcall(vim.fn.readfile, idx)
				local seen, cats = {}, {}
				for _, r in ipairs(ok and rows or {}) do
					local c = r:match("^([^\t]+)\t")
					if c and not seen[c] then
						seen[c] = true
						cats[#cats + 1] = c
					end
				end
				return M._submenu_preview("NASM 3.02 manual", cats)
			end },
			{ "nasm(1) man page", man_provider("man nasm", "nasm(1)"), function() return M._man_preview(1, "nasm") end },
			{ "ndisasm(1) man page", man_provider("man ndisasm", "ndisasm(1)"), function() return M._man_preview(1, "ndisasm") end },
		})()
	end },
	{ name = "GCC internals + manuals", key = "gcc", run = pick_gcc },
	{ name = "binutils (readelf/objdump/nm/…)", key = "binutils", run = pick_binutils },
	{ name = "GDB (manual + internals + per-version source)", key = "gdb", run = pick_gdb },
	{ name = "GDB Python API (gdb module, versioned)", key = "gdb-python", run = function() return M._gdbpy.pick() end },
	{ name = "GDB user manual (versioned)", key = "gdb-manual", run = function() return M._gdbman.pick() end },
	{ name = "ELF (TIS) specification", key = "elf-tis", run = pick_elf_tis },
	{ name = "Bash (man bash)", key = "bash", run = man_provider("man bash", "bash(1)") },
	{ name = "Python packages (pydoc: every installed distribution, its modules and source)", key = "pydoc", run = pick_pydoc },
	{ name = "List all sources (offline status)", key = "list", run = function()
		pick_list()
	end },
	{ name = "Update all cached docs", key = "update", run = function() M.update() end },
}

-- Every book under one entry, flat: Books -> book -> chapter. Includes the
-- book-shaped web providers (Hypervisor From Scratch, learncpp.com, ...),
-- which used to sit at the top level.
providers[#providers + 1] = { name = "Books", key = "books", run = pick_books }
providers[#providers + 1] = { name = "Typeclassopedia (Haskell)", key = "typeclassopedia", run = pick_tco }
-- Formal methods / SMT: Mathematics in Lean (Lean 4 + Mathlib proofs) and
-- Programming Z3 (the Z3 SMT solver internals + API). Frozen web books.
providers[#providers + 1] = { name = "Mathematics in Lean", key = "mathematics-in-lean", run = frozen_web_provider("mathematics-in-lean", "Mathematics in Lean> ") }
-- Z3: the "Programming Z3" book and the Python API reference (the set
-- z3py-api: the z3py namespace + its classes, Doxygen; z3py_idx.py).
providers[#providers + 1] = { name = "Z3 (Programming Z3 book + Python API reference)", key = "programming-z3", run = function()
	local BOOK, API = "Programming Z3 (book)", "Python API reference (z3py)"
	docs_fzf_exec({ BOOK, API }, {
		prompt = "Z3> ",
		fzf_opts = { ["--no-multi"] = true },
		actions = { ["default"] = function(sel)
			if not (sel and sel[1]) then return end
			if sel[1] == API then return frozen_nested_provider("z3py-api", "z3py> ")() end
			frozen_web_provider("programming-z3", "Programming Z3> ")()
		end },
	})
end }
-- MaskRay Linker: Fangrui Song's linker/ELF blog posts, one per chapter.
providers[#providers + 1] = { name = "MaskRay Linker (blog)", key = "maskray-linker", run = frozen_web_provider("maskray-linker", "MaskRay> ") }
-- Cryptocoding (github.com/veorq/cryptocoding): the coding rules for crypto
-- implementations (constant-time comparison, no secret-dependent branches or
-- table lookups, ...), one chapter per rule in the README's ToC order, frozen
-- by Resources/tools/cryptocoding_build.py.
providers[#providers + 1] = { name = "Cryptocoding (rules for crypto implementations)", key = "cryptocoding", run = frozen_web_provider("cryptocoding", "Cryptocoding> ") }
-- gem5 (gem5.org): Getting Started, the Learning gem5 course and the reference
-- documentation, 94 frozen chapters. A simulator manual, so it sits with the
-- other tool docs rather than in Books.
providers[#providers + 1] = { name = "gem5 (simulator docs)", key = "gem5", run = frozen_web_provider("gem5", "gem5> ") }

-- Every source in one list, each row carrying where its content lives. Rows are
-- "<index>\t<display>": fzf shows column 2, the action looks the row up by
-- index, so a name containing a tab or a status word cannot mis-dispatch.
pick_list = function()
	last_picker = pick_list
	M.root_picker = M.open
	local rows = {}
	local function add(name, key, run)
		local status, count = docs_status(LOCATION[key])
		rows[#rows + 1] = { name = name, key = key, run = run, status = status, count = count }
	end
	for _, p in ipairs(providers) do
		-- `update` and `list` are actions, not sources.
		if p.key ~= "update" and p.key ~= "list" then
			add(p.name, p.key, p.run)
		end
	end
	-- The book-shaped web providers moved under Books, but they keep their own
	-- frozen index and their own LOCATION key, so the list shows each in its own
	-- right with its true page count: "every source" has to mean every source.
	for _, w in ipairs(WEB_BOOKS) do
		add(w.title, w.key, w.run)
	end
	table.sort(rows, function(a, b)
		local ra, rb = STATUS_RANK[a.status] or 0, STATUS_RANK[b.status] or 0
		if ra ~= rb then
			return ra < rb
		end
		return a.name:lower() < b.name:lower()
	end)
	-- Pad to the widest actual name rather than a guessed constant, and by
	-- DISPLAY width rather than byte length: three provider names carry a "…"
	-- or a "→", and %-Ns pads by bytes, which shifted those rows' columns left.
	local function w(s)
		return vim.fn.strdisplaywidth(s)
	end
	local function pad(s, n)
		return s .. string.rep(" ", math.max(0, n - w(s)))
	end
	local w_name = 0
	for _, r in ipairs(rows) do
		w_name = math.max(w_name, w(r.name))
	end
	local entries = {}
	for i, r in ipairs(rows) do
		entries[i] = string.format("%d\t%s  %s  %s  %s", i, pad(r.status, 12), pad(r.name, w_name), pad(":Docs " .. r.key, 18), r.count or "")
	end
	docs_fzf_exec(entries, {
		prompt = "Sources> ",
		fzf_opts = { ["--with-nth"] = "2..", ["--delimiter"] = "\\t", ["--no-multi"] = true },
		actions = {
			["default"] = function(sel)
				local i = sel and sel[1] and tonumber(sel[1]:match("^(%d+)"))
				local r = i and rows[i]
				if r then
					last_picker = r.run
					r.run()
				end
			end,
		},
	})
end

-- Root menu groups: entries that are one family get ONE row in :Docs that opens
-- a small menu of them, instead of a run of near-identical rows ("AFL++: qemuafl",
-- "AFL++: unicornafl", ...; "Commands (man 1)" ... "(man 8)"). Their own keys
-- still work (:Docs man2, :Docs qemuafl) and they stay in completion.
-- M._root_hidden: keys reachable another way (the QMP library is a row of the
-- QEMU menu; QEMU Internals is a book, reachable only under Books), so the
-- root menu does not list them twice.
M._root_groups = {
	{ name = "Man pages (sections 1-8)", key = "manpages", prompt = "man> ",
		members = { "man1", "man2", "man3", "man4", "man5", "man7", "man8", "manposix" } },
	{ name = "AFL++ / Nyx companion repos (qemuafl, libnyx, ...)", key = "aflpp-repos", prompt = "AFL++ repos> ",
		members = { "qemuafl", "unicornafl", "qemu-nyx", "libnyx", "nyx-packer", "qemu-libafl-bridge", "coresight-trace", "grammar-mutator", "kvm-nyx" } },
}
M._root_hidden = { ["qemu-qmp"] = true, ["qemu-internals"] = true, ["gdb-python"] = true, ["gdb-manual"] = true } -- rows of the GDB menu
;(function() -- a function, not a do-block: the main chunk is at Lua's 200-local cap
	local by_key, grouped = {}, {}
	for _, p in ipairs(providers) do
		by_key[p.key or ""] = p
	end
	for _, g in ipairs(M._root_groups) do
		for _, k in ipairs(g.members) do
			grouped[k] = true
		end
		local function menu()
			local rows = {}
			for _, k in ipairs(g.members) do
				if by_key[k] then
					rows[#rows + 1] = by_key[k].name:gsub("^AFL%+%+: ", ""):gsub("^Nyx: ", "")
				end
			end
			docs_fzf_exec(rows, {
				prompt = g.prompt,
				fzf_opts = { ["--no-multi"] = true },
				actions = { ["default"] = function(sel)
					local i = sel and sel[1] and vim.fn.index(rows, sel[1]) + 1
					local p = i and i > 0 and by_key[g.members[i]]
					if p then
						last_picker = p.run
						p.run()
					end
				end },
			})
		end
		-- The group row takes the place of its first member in the list.
		for i, p in ipairs(providers) do
			if p.key == g.members[1] then
				table.insert(providers, i, { name = g.name, key = g.key, run = menu })
				break
			end
		end
	end
	M._root_grouped = grouped
end)()

-- The text of a root row: the entry's name, then (dim, in its own column) its
-- :Docs key and the words people search by (memcheck, debugger, container,
-- tianocore), so typing the key or a word finds the entry. fzf cannot search a
-- hidden field, so the key stays visible but out of the way.
M._root_row = function(p, width)
	local words = (M._root_words or {})[p.key]
	local hint = (p.key or "") .. (words and ("  " .. words) or "")
	return p.name .. string.rep(" ", math.max(2, width - vim.fn.strdisplaywidth(p.name) + 2)) .. "\27[90m" .. hint .. "\27[0m"
end

function M.open()
	M.root_picker = M.open
	-- Books first (it opens the Books menu), then every entry once.
	local list = {}
	for _, p in ipairs(providers) do
		if p.key == "books" then
			table.insert(list, 1, p)
		elseif not (M._root_hidden[p.key] or M._root_grouped[p.key]) then
			list[#list + 1] = p
		end
	end
	local width = 0
	for _, p in ipairs(list) do
		width = math.max(width, vim.fn.strdisplaywidth(p.name))
	end
	width = math.min(width, 56)
	local rows, by_row = {}, {}
	for i, p in ipairs(list) do
		rows[i] = M._root_row(p, width)
		by_row[(rows[i]:gsub("\27%[[%d;]*m", ""))] = p
	end
	docs_fzf_exec(rows, {
		prompt = "Docs> ",
		root = true,
		fzf_opts = { ["--no-multi"] = true, ["--ansi"] = true },
		actions = {
			["default"] = function(sel)
				local p = sel and sel[1] and by_row[(sel[1]:gsub("\27%[[%d;]*m", ""))]
				if p then
					-- Same default as the `:Docs <key>` path: ctrl-g reopens this
					-- provider unless it installs a narrower picker itself.
					last_picker = p.run
					return p.run()
				end
			end,
		},
	})
end

-- Keys that used to be top-level providers and now live under Books. They stay
-- reachable so a habit or a user mapping does not break, but they are not in the
-- provider list, so they do not reappear in the menu or in completion.
local KEY_ALIAS = {
	cppman = "C / C++ reference (cppreference)", -- the entry's old key
	cppref = "C / C++ reference (cppreference)",
	cpp = "Learn C++ (learncpp.com)",
	learncpp = "Learn C++ (learncpp.com)",
	rayanfam = "Hypervisor From Scratch",
}

-- :DocsUpdate [--dry-run] [--force] [--rollback] [set ...]: the verified update.
-- Everything happens in Resources/tools/docsbuild.py `update`, in the
-- background: every git clone is pulled, every frozen web set, script set,
-- built-site version and chapter book is rebuilt into a staging copy, checked
-- (conversion, content, lint, symbols, anchors, search audit, the set's own
-- tests) and only then promoted, file by file with a backup of each replaced
-- file (`:DocsUpdate --rollback [set]` restores them). The newest release of
-- each line of every built site (M._site_window lines) is passed in as a plan,
-- so missing versions are downloaded through the same gates. A set that cannot
-- be reached keeps the copy it has. Progress is notified as it goes; the
-- report is written to <state>/docs-reports/latest.md (:DocsReport opens it).
-- Nothing is committed.
M._site_window = 5
M._reports_dir = function()
	local st = vim.env.NVIM_DOCS_STATE
	return (st and st ~= "") and (vim.fs.normalize(st) .. "/docs-reports") or (vim.fn.stdpath("state") .. "/docs-reports")
end

-- The window of every site provider in `names` (all when empty), as the plan
-- docsbuild takes: [{name, version, sources = [{base, archive}]}]. Tag lists
-- are fetched again first (a new release is otherwise invisible), keeping the
-- cached list when the fetch fails. cb(plan, site_names).
M._site_plan = function(names, cb)
	local sites = {}
	for name in pairs(M._sites) do
		if #names == 0 or vim.tbl_contains(names, name) or vim.tbl_contains(names, "sites") then
			sites[#sites + 1] = name
		end
	end
	table.sort(sites)
	local pending = 0
	local function finish()
		local plan = {}
		for _, name in ipairs(sites) do
			for _, tag in ipairs(M._window_tags(name)) do
				local srcs = {}
				for _, s in ipairs(M._sites[name].source(tag) or {}) do
					srcs[#srcs + 1] = { base = s.base, archive = s.archive or vim.NIL }
				end
				if #srcs > 0 then
					plan[#plan + 1] = { name = name, version = tag, sources = srcs }
				end
			end
		end
		cb(plan, sites)
	end
	for _, name in ipairs(sites) do
		local spec = M._sites[name]
		if spec.repo and not spec.versions and have("git") then
			pending = pending + 1
			local cmd = "git ls-remote --tags --refs " .. shq(spec.repo)
				.. " | sed 's#.*refs/tags/##' | grep -E " .. shq("^(" .. spec.tagre .. ")$") .. " | sort -Vr"
			vim.system({ "sh", "-c", cmd }, { text = true, timeout = 60000 }, function(res)
				vim.schedule(function()
					local tags = vim.split(res.stdout or "", "\n", { trimempty = true })
					if res.code == 0 and #tags > 0 then
						mkdir(data_root .. "/" .. name, true)
						vim.fn.writefile(tags, data_root .. "/" .. name .. "/tags.txt")
						-- the command itself, so docsbuild's refresh_tags can rerun it
						vim.fn.writefile({ cmd }, data_root .. "/" .. name .. "/tags.cmd")
					end
					pending = pending - 1
					if pending == 0 then
						finish()
					end
				end)
			end)
		end
	end
	if pending == 0 then
		finish()
	end
end

-- The final notification of a run, from its DOCSBUILD-SUMMARY list.
M._update_summary = function(stats, res, report, dry)
	local by, bad = {}, {}
	for _, s in ipairs(stats) do
		local st = (s.status or "?"):match("^([^:]+)") or "?"
		by[st] = (by[st] or 0) + 1
		if st == "kept-old" or s.kind == "unknown" then
			bad[#bad + 1] = s.target
		end
	end
	local parts = {}
	for _, k in ipairs({ "updated", "unchanged", "kept-old", "skipped" }) do
		if by[k] then
			parts[#parts + 1] = by[k] .. " " .. k
		end
	end
	-- One row (a list of targets in a message stopped Neovim at "Press
	-- ENTER"): the counts, the targets that kept their old copy, and where the
	-- full list is.
	local msg = (dry and "Docs update (dry run, nothing promoted): " or "Docs update: ") .. #stats .. " targets, " .. table.concat(parts, ", ")
	if #stats == 0 then
		msg = msg .. "; no summary from docsbuild (exit " .. tostring(res.code) .. ")"
	end
	if #bad > 0 then
		msg = msg .. "; old copy kept: " .. table.concat(vim.list_slice(bad, 1, 4), ", ") .. (#bad > 4 and ", …" or "")
	end
	M.notify(msg .. "; :DocsReport for details", (#bad > 0 or #stats == 0) and vim.log.levels.WARN or vim.log.levels.INFO)
end

M.update = function(fargs)
	fargs = fargs or {}
	local names, flags = {}, {}
	for _, a in ipairs(fargs) do
		if a:match("^%-%-") then
			flags[#flags + 1] = a
		else
			names[#names + 1] = a
		end
	end
	local dry = vim.tbl_contains(flags, "--dry-run")
	local rollback = vim.tbl_contains(flags, "--rollback")
	for _, f in ipairs(flags) do
		if not vim.tbl_contains({ "--dry-run", "--force", "--rollback" }, f) then
			return M.notify("DocsUpdate: unknown flag " .. f .. " (--dry-run, --force, --rollback)", vim.log.levels.ERROR)
		end
	end
	if not (have("python3") and have("pandoc")) then
		return M.notify("Docs update: python3 and pandoc are needed", vim.log.levels.WARN)
	end
	if M._update_job then
		return M.notify("Docs update is already running", vim.log.levels.INFO)
	end
	local tool = vim.fn.stdpath("config") .. "/Resources/tools/docsbuild.py"
	local function run(plan)
		local argv = { "python3", tool, "update" }
		vim.list_extend(argv, flags)
		if plan and #plan > 0 then
			local pf = vim.fn.stdpath("state") .. "/docs-sites-plan.json"
			mkdir(vim.fs.dirname(pf), true)
			vim.fn.writefile({ vim.json.encode(plan) }, pf)
			vim.list_extend(argv, { "--sites-plan", pf })
		end
		vim.list_extend(argv, names)
		M.notify(string.format("Docs update%s: %s in the background", dry and " (dry run)" or "",
			rollback and ("rolling back " .. (#names > 0 and table.concat(names, ", ") or "the last run"))
				or ("checking " .. (#names > 0 and table.concat(names, ", ") or "every set, site, book and clone"))))
		local out, last, buf, state = {}, 0, "", { done = 0, total = 0 }
		M._update_job = vim.system(argv, {
			text = true,
			stdout = function(_, data)
				if data then out[#out + 1] = data end
			end,
			stderr = function(_, data)
				if not data then return end
				buf = buf .. data
				while true do
					local nl = buf:find("\n", 1, true)
					if not nl then break end
					local line = buf:sub(1, nl - 1)
					buf = buf:sub(nl + 1)
					local js = line:match("^DOCSBUILD%-PROGRESS (.+)$")
					local ok, p = pcall(vim.json.decode, js or "")
					if ok and type(p) == "table" then
						if p.phase == "start" then
							state.total = p.total or 0
						elseif p.phase == "target" then
							state.done, state.total = p.done or state.done, p.total or state.total
						end
						local msg
						if p.phase == "target" then
							msg = string.format("%d/%d  %s: %s", state.done, state.total, p.target or "?", p.status or "")
						elseif p.phase == "pages" then
							msg = string.format("%s  %d / %d pages", p.target or "?", p.done or 0, p.total or 0)
						elseif p.phase == "audit" or p.phase == "tests" or p.phase == "promote" then
							msg = string.format("%s: %s", p.target or "?", p.phase == "audit" and "search audit" or p.phase)
						end
						if msg and vim.uv.now() - last > 3000 then
							last = vim.uv.now()
							vim.schedule(function() M.notify("Docs update: " .. msg) end)
						end
					end
				end
			end,
		}, function(res)
			vim.schedule(function()
				M._update_job = nil
				local text = table.concat(out)
				local js = text:match("DOCSBUILD%-SUMMARY (%b[])")
				local report = text:match("DOCSBUILD%-REPORT ([^\n]+)")
				local ok, stats = pcall(vim.json.decode, js or "[]")
				stats = ok and stats or {}
				if M._reset_titles then M._reset_titles() end
				prewarm_done = {} -- pulled / promoted sets get re-warmed
				if res.code == 3 then
					return M.notify("Docs update: another update is already running (lock held)", vim.log.levels.WARN)
				end
				if rollback then
					local parts = {}
					for _, s in ipairs(stats) do
						parts[#parts + 1] = s.target .. " " .. tostring(s.status)
					end
					return M.notify("Docs rollback: " .. (#parts > 0 and table.concat(parts, ", ") or "nothing to roll back") .. "; :DocsReport rollback for details")
				end
				M._update_summary(stats, res, report, dry)
			end)
		end)
	end
	if rollback then
		return run(nil)
	end
	-- Site versions: only when every target is wanted or a site is named.
	local any_site = #names == 0 or vim.tbl_contains(names, "sites")
	for _, n in ipairs(names) do
		any_site = any_site or M._sites[n] ~= nil
	end
	if not any_site then
		return run(nil)
	end
	M._site_plan(names, function(plan) run(plan) end)
end

-- :DocsCheck [fast] [set ...]: verify the library as it is (no fetching):
-- docs_lint, the search audit, the unit/golden tests (a fast subset with
-- `fast`), the per-entry audit, and the integrity of every index. Runs in the
-- background; the report is <state>/docs-reports/latest-check.md.
M.check = function(fargs)
	fargs = fargs or {}
	if M._check_job then
		return M.notify("Docs check is already running", vim.log.levels.INFO)
	end
	if not have("python3") then
		return M.notify("Docs check: python3 is needed", vim.log.levels.WARN)
	end
	local argv = { "python3", vim.fn.stdpath("config") .. "/Resources/tools/docscheck.py" }
	vim.list_extend(argv, fargs)
	M.notify("Docs check: " .. (#fargs > 0 and table.concat(fargs, " ") or "full") .. " in the background")
	local out, last = {}, 0
	M._check_job = vim.system(argv, {
		text = true,
		stdout = function(_, data)
			if data then out[#out + 1] = data end
		end,
		stderr = function(_, data)
			local step = data and data:match("DOCSCHECK%-STEP ([^\n]+)")
			if step and vim.uv.now() - last > 2000 then
				last = vim.uv.now()
				vim.schedule(function() M.notify("Docs check: " .. step) end)
			end
		end,
	}, function(res)
		vim.schedule(function()
			M._check_job = nil
			local text = table.concat(out)
			local ok, sum = pcall(vim.json.decode, text:match("DOCSCHECK%-SUMMARY (%b{})") or "{}")
			sum = ok and sum or {}
			-- one row: the verdict and the steps that did not pass (the
			-- per-step table is in the report)
			local failed = {}
			for _, st in ipairs(sum.steps or {}) do
				if st.status ~= "pass" and st.status ~= "n/a" and st.status ~= "skipped" then
					failed[#failed + 1] = st.name .. " " .. tostring(st.status)
				end
			end
			local msg = "Docs check: " .. (res.code == 0 and "PASS" or "FAIL")
			if not sum.steps then
				msg = msg .. "; no summary from docscheck (exit " .. tostring(res.code) .. ")"
			elseif #failed > 0 then
				msg = msg .. " (" .. table.concat(failed, ", ") .. ")"
			end
			M.notify(msg .. "; :DocsReport check for details", res.code == 0 and vim.log.levels.INFO or vim.log.levels.WARN)
		end)
	end)
end

-- :DocsReport [check]: the latest update (or check) report, in the viewer.
M.report = function(which)
	local f = M._reports_dir() .. "/" .. ((which == "check") and "latest-check.md" or (which == "rollback") and "latest-rollback.md" or "latest.md")
	if vim.fn.filereadable(f) ~= 1 then
		return M.notify("Docs: no report yet (" .. vim.fn.fnamemodify(f, ":~") .. "); run :DocsUpdate or :DocsCheck", vim.log.levels.INFO)
	end
	open_file(f)
end

-- Open one file in the viewer (tests, the dump script, and other modules).
M._open = function(path)
	return open_file(path)
end

-- The set names :DocsGrep/:DocsFile/:DocsSymbol take (M._set_scopes) live in
-- lua/config/docs/search.lua; it reads the menu entries through this.
M._search_providers = function()
	return providers, WEB_BOOKS
end


-- :DocsGrep / :DocsFile / :DocsSymbol are registered by lua/config/docs/search.lua.
vim.api.nvim_create_user_command("DocsUpdate", function(o)
	M.update(o.fargs)
end, {
	nargs = "*",
	desc = "Verified update of every doc set (or the ones named); --dry-run, --force, --rollback",
	complete = function(lead)
		local items = { "--dry-run", "--force", "--rollback", "sets", "sites", "books", "git" }
		for _, d in ipairs(vim.fn.glob(frozen_root .. "/*/index.tsv", false, true)) do
			items[#items + 1] = vim.fs.basename(vim.fs.dirname(d))
		end
		for name in pairs(M._sites) do
			items[#items + 1] = name
		end
		return vim.tbl_filter(function(k) return vim.startswith(k, lead) end, items)
	end,
})
vim.api.nvim_create_user_command("DocsCheck", function(o)
	M.check(o.fargs)
end, { nargs = "*", desc = "Verify the :Docs library without fetching (`fast` for the quick test subset)" })
vim.api.nvim_create_user_command("DocsReport", function(o)
	M.report(o.fargs[1])
end, {
	nargs = "?",
	desc = "Open the latest :DocsUpdate report (or `check`: the latest :DocsCheck report)",
	complete = function() return { "check", "rollback" } end,
})
vim.api.nvim_create_user_command("DocsRust", function()
	docs_rust()
end, { desc = "rustdoc: pick a crate (toolchain + this Cargo project), then an item" })
vim.api.nvim_create_user_command("DocsRoot", function()
	M.root()
end, { desc = "Back to the root picker (:Docs menu, or the crate list for :DocsRust)" })

vim.api.nvim_create_user_command("Docs", function(o)
	local key = o.fargs[1]
	M.root_picker = M.open -- a direct :Docs <key> still roots at the menu
	if not key then
		return M.open()
	end
	if KEY_ALIAS[key] then
		local title = KEY_ALIAS[key]
		for _, w in ipairs(WEB_BOOKS) do
			if w.title == title then
				last_picker = w.run
				return w.run()
			end
		end
	end
	for _, p in ipairs(providers) do
		if p.key == key or (KEY_ALIAS[key] and p.name == KEY_ALIAS[key]) then
			-- Default for ctrl-g: reopen this provider. Providers with a picker
			-- of their own (a browsed dir, a module list) narrow it further.
			last_picker = p.run
			return p.run()
		end
	end
	-- A book's key works too (:Docs lkmpg, lwn-index, kernel-labs): the Books
	-- menu rows have keys of their own; a bare frozen set (index.tsv) last.
	for _, w in ipairs(WEB_BOOKS) do
		if w.key == key then
			last_picker = w.run
			return w.run()
		end
	end
	if key:match("^[%w][%w%-_.]*$") and vim.fn.filereadable(frozen_root .. "/" .. key .. "/index.tsv") == 1 then
		return frozen_web_provider(key, key .. "> ")()
	end
	M.notify("Docs: unknown provider '" .. key .. "'", vim.log.levels.ERROR)
end, {
	nargs = "?",
	desc = "Browse documentation",
	complete = function(arg_lead)
		return vim.tbl_filter(function(k)
			return vim.startswith(k, arg_lead)
		end, vim.list_extend(vim.tbl_map(function(p)
			return p.key
		end, providers), vim.tbl_map(function(w) return w.key end, WEB_BOOKS)))
	end,
})

return M
