-- The :Docs search pickers: :DocsGrep (live, ranked), :DocsFile, :DocsSymbol,
-- the matching every docs picker shares (M._docs_fzf_exec), the set names the
-- commands take (M._set_scopes) and the rows / previewer they all read.
-- Moved out of docs.lua (which sits at Lua's 200-local cap); docs.lua calls
-- setup(M, env) where the block used to be, and keeps its API: every function
-- is registered on M exactly as before.
--
-- env: data_root, frozen_root, tools_src, shq, have, fzf, util, resolve_docs,
-- open_file(path), docs_fzf_exec(entries, opts), set_last_picker(fn),
-- set_pending_jump(j), providers() -> (providers, WEB_BOOKS).
local S = {}

function S.setup(M, E)
	local data_root, frozen_root, tools_src = E.data_root, E.frozen_root, E.tools_src
	local shq, have, fzf, util, resolve_docs = E.shq, E.have, E.fzf, E.util, E.resolve_docs
	local function docs_fzf_exec(...)
		return E.docs_fzf_exec(...)
	end
	local function open_file(...)
		return E.open_file(...)
	end
	local docs_grep, docs_file

	-- Every docs picker: the list and the preview share the width, so rows
	-- (and fzf's N/M counter) are not cut at ~70 of 220 columns.
	-- Words people type for a menu entry that its name and key do not contain.
	M._root_words = {
		valgrind = "memcheck callgrind", gdb = "debugger", podman = "container", docker = "container",
		uefi = "tianocore edk2 firmware", uboot = "bootloader firmware", makefile = "make makefile",
		windriver = "kmdf wdm driver", sel4 = "camkes microkernel",
		manpages = "man man1 man2 man3 man4 man5 man6 man7 man8 syscall syscalls library posix",
		qemu = "emulator virtualization", xen = "hypervisor", bochs = "emulator",
		-- (fuzz: every fuzzer entry, the companion repos and the Books menu,
		-- which holds the fuzzing books)
		aflpp = "fuzz fuzzer fuzzing", ["aflpp-repos"] = "fuzz fuzzer fuzzing qemuafl libnyx unicornafl",
		libafl = "fuzz fuzzer fuzzing", syzkaller = "fuzz fuzzer fuzzing kernel",
		kafl = "fuzz fuzzer fuzzing", nyx = "fuzz fuzzer fuzzing snapshot", wtf = "fuzz fuzzer fuzzing snapshot",
		books = "fuzzing",
	}
	-- (no wrap in the preview: a page hard-wrapped at 80 columns, wrapped
	-- again in a narrower pane, was unreadable)
	-- (no scrollbar: fzf-lua's thumb is a one-column float of reversed
	-- blanks laid over the preview's right border, so on those rows the
	-- border looked missing, a blank where "│" belongs)
	M._docs_winopts = { preview = { layout = "horizontal", horizontal = "right:50%", wrap = false, scrollbar = false } }

	-- ── every docs picker's matching (docs_fzf_exec in docs.lua delegates here)

	-- Every picker in this module goes through here (never fzf().fzf_exec directly)
	-- so each one carries the ctrl-g -> back action and, unless it prints its own
	-- header, the hint for it. A picker that IS a root passes root = true and gets
	-- no hint.
	M._docs_fzf_exec = function(entries, opts)
		opts = vim.deepcopy(opts or {})
		local api_index = type(entries) == "string" and entries:match("^cat '([^']*/api%-index%.tsv)'$")
		if api_index then
			-- a site's API index (names in byte order: every "-B" before its "-b"):
			-- names equal but for case, lowercase first, so a lowercase query
			-- (matched case-insensitively) lists its own name first. Sorted once
			-- into the cache (keyed by the index's mtime): sorting on every open
			-- cost ~300 ms.
			local st = vim.uv.fs_stat(api_index)
			local dir = vim.fn.stdpath("cache") .. "/docs-files"
			local sorted = dir .. "/api-index-" .. vim.fn.sha256(api_index .. (st and st.mtime.sec or "")):sub(1, 16) .. ".tsv"
			if not vim.uv.fs_stat(sorted) then
				vim.fn.mkdir(dir, "p")
				vim.system({ "sh", "-c", "LC_ALL=C sort -s -t \"$(printf '\\t')\" -k1,1f -k1,1r " .. shq(api_index)
					.. " > " .. shq(sorted .. ".tmp") .. " && mv " .. shq(sorted .. ".tmp") .. " " .. shq(sorted) }):wait()
			end
			entries = "cat " .. shq(vim.uv.fs_stat(sorted) and sorted or api_index)
		end
		opts.actions = opts.actions or {}
		-- ctrl-g is the one "back" key: in a picker it goes UP ONE LEVEL, to
		-- the picker this one was opened from, resumed with its query (fzf-lua
		-- resume); repeated, it walks up to the root, and at the root it just
		-- closes. Each picker is a record whose parent is the picker whose
		-- Enter opened it (M._picker_link); a picker opened fresh (:Docs,
		-- :DocsGrep, ...) has none and goes to the :Docs root instead. The
		-- caller's own ctrl-g (the old "to the root" binding) is replaced.
		M._stack_actions(opts.actions, opts.root, opts.back, opts.leaf)
		opts.back, opts.leaf = nil, nil
		if not opts.root then
			opts.fzf_opts = opts.fzf_opts or {}
			if opts.fzf_opts["--header"] == nil then
				opts.fzf_opts["--header"] = "ctrl-g: back"
			end
		end
		opts.root = nil
		-- One matching rule for every docs picker: the typed text as a whole
		-- substring (case-insensitive unless it has a capital), never scattered
		-- single letters (`shlx` matched ENCLV[ESETCONTEXT], `spawn` 11,632 long
		-- paths); among matches the one where it starts earliest (the name, which
		-- every row puts first), then the shorter row, then list order. A list of
		-- versions keeps its own (newest-first) order instead of shortest-first,
		-- or `0.1` would put 0.1.0 above 0.16.1.
		-- (a menu with no previewer of its own: M._menu_previewer, docs.lua)
		if opts.previewer == nil and M._menu_previewer then
			opts.previewer = M._menu_previewer(entries, opts)
		end
		opts.preview_row, opts.preview_dir = nil, nil
		opts.fzf_opts = M._list_fzf_opts(entries, opts.fzf_opts)
		M._fit_prompt(opts)
		opts.winopts = vim.tbl_deep_extend("keep", opts.winopts or {}, M._docs_winopts)
		entries = M._typo_rows(entries, opts)
		return fzf().fzf_exec(entries, opts)
	end
	-- The picker stack behind ctrl-g. Every action of picker `rec` first saves
	-- where the reader is in it (rec.snap: fzf-lua's resume data, query
	-- included) and names the picker the action may open next: Enter (or a
	-- row action) makes `rec` its parent; a toggle that reopens the same
	-- picker differently (ctrl-r, ctrl-s, ...) gives the new one rec's parent.
	-- The next docs picker takes that candidate (M._take_parent); a page
	-- opened instead drops it (render_lines), and it expires on its own, so a
	-- picker opened later from a command never inherits it.
	M._picker_link = function(rec, actions)
		for k, a in pairs(actions) do
			local fn = type(a) == "function" and a or (type(a) == "table" and type(a.fn) == "function" and a.fn) or nil
			if fn and k ~= "ctrl-g" then
				local wrapped = function(sel, ...)
					-- where the reader is: the picker's resume data, the query,
					-- and the row picked (ctrl-g puts the cursor back on it)
					local snap = M._resume_snapshot()
					if snap then
						snap.sel = type(sel) == "table" and sel[1] or nil
						rec.snap = snap
					end
					-- (the page this action opens resumes this same snapshot)
					M._last_action = { snap = rec.snap, t = vim.uv.now() }
					local parent = (k == "default" or k == "enter") and rec or rec.parent
					M._parent_cand = parent and { rec = parent, t = vim.uv.now() } or nil
					return fn(sel, ...)
				end
				if type(a) == "function" then
					actions[k] = wrapped
				else
					a.fn = wrapped
				end
			end
		end
	end
	-- Make `actions` one level of the stack (the live pickers, which do not
	-- go through docs_fzf_exec, call it on their own actions). Returns them.
	-- `back`: the picker's own ctrl-g (the TOC closes onto its page); `leaf`:
	-- its actions open no picker, so it is nobody's parent.
	M._stack_actions = function(actions, is_root, back, leaf)
		local rec = { root = is_root and true or nil }
		rec.parent = not rec.root and not back and M._take_parent() or nil
		actions["ctrl-g"] = nil
		if not leaf then
			M._picker_link(rec, actions)
		end
		actions["ctrl-g"] = function()
			M._parent_cand = nil
			if back then
				return back()
			end
			local p = rec.parent
			if p and p.snap and M._resume(p.snap) then
				return
			end
			if not rec.root then
				M.root()
			end
		end
		return actions
	end
	M._take_parent = function()
		local c = M._parent_cand
		M._parent_cand = nil
		-- (ten minutes: a first open may clone or build before its picker shows)
		if c and vim.uv.now() - c.t < 600000 then
			return c.rec
		end
	end
	-- Typographic quotes and dashes (Python's titles: "What’s New In Python
	-- 3.13") cannot be typed: such a row is shown with plain ' " - instead
	-- (fzf matches what it shows), and every action and the previewer get the
	-- original row back (M._typo_back).
	-- (quotes only: a dash is not typed in a name search, and "CPUID — CPU
	-- Identification" reads better with its own dash)
	local TYPO = { ["\u{2018}"] = "'", ["\u{2019}"] = "'", ["\u{201c}"] = '"', ["\u{201d}"] = '"', ["\u{00a0}"] = " " }
	local TYPO_RX = "[\u{2018}\u{2019}\u{201c}\u{201d}\u{00a0}]"
	M._typo_back = {}
	M._typo_plain = function(t)
		if not t:find("[\194\226]") then -- (no U+00A0 / U+2018-201D lead bytes)
			return t
		end
		return vim.fn.match(t, TYPO_RX) >= 0 and vim.fn.substitute(t, TYPO_RX, [[\=g:docs_typo_map[submatch(0)] ]], "g") or t
	end
	M._strip_typo = function(row)
		return type(row) == "string" and M._typo_back[row] or row
	end
	-- How a generated API page (api/*.md) presents the entry at `lnum`:
	-- 0 documented (prose before the next heading) or defined (a body: a
	-- struct's fields, a macro's expansion), 2 a bare declaration (a
	-- prototype, "struct file_operations;"), 1 anything else.
	local api_lines = {}
	M._api_entry_rank = function(path, lnum)
		local lines = api_lines[path]
		if not lines then
			local ok, l = pcall(vim.fn.readfile, path)
			lines = ok and l or {}
			api_lines[path] = lines
		end
		local h = lines[lnum or 0]
		if not (h and h:match("^%s*#+%s")) then
			return 1
		end
		local inside, code, codeline = false, 0, nil
		for i = lnum + 1, math.min(#lines, lnum + 400) do
			local l = lines[i]
			if l:match("^%s*```") or l:match("^%s*~~~") then
				inside = not inside
			elseif inside then
				code = code + 1
				codeline = codeline or l
			elseif l:match("^%s*#+%s") then
				break
			elseif l:match("%S") and not l:match("^%s*%[source%]%(") then
				return 0
			end
		end
		if code > 1 or (codeline and not codeline:match(";%s*$")) then
			return 0
		end
		return 2
	end
	-- A file a docs tree carries that is not a page to read: a version
	-- stamp, a linker map, a licence, a dotfile, test output, data.
	local DOC_EXT = { md = true, markdown = true, rst = true, txt = true, adoc = true, asciidoc = true, html = true,
		htm = true, texi = true, texinfo = true, pod = true, org = true, tex = true, ["1"] = true, ["2"] = true,
		["3"] = true, ["4"] = true, ["5"] = true, ["6"] = true, ["7"] = true, ["8"] = true, ["9"] = true, man = true,
		mdx = true, ipynb = true, dox = true, h = true, hpp = true, inc = true }
	local DOC_NAMES = { README = true, INSTALL = true, NEWS = true, CHANGES = true, CHANGELOG = true, ChangeLog = true,
		TODO = true, FAQ = true, HACKING = true, CONTRIBUTING = true, USAGE = true, AUTHORS = false }
	M._non_doc_file = function(base, path)
		if base:sub(1, 1) == "." or path:find("/test/output/", 1, true) or path:find("/tests?/.*/outputs?/") then
			return true
		end
		local stem, ext = base:match("^(.-)%.([%w]+)$")
		if not ext then
			return not DOC_NAMES[base] -- QEMUAFL_VERSION, LICENSE, NOTICE, Makefile
		end
		if stem:match("^[Rr][Ee][Aa][Dd][Mm][Ee]") then
			return false
		end
		return not DOC_EXT[ext:lower()]
	end
	-- A long prompt ("Docs files (libafl 0.16.1 + libafl-api, +source)> ")
	-- pushed fzf's match counter out of the input line: a prompt longer than
	-- 40 columns is cut to about 30, at a word boundary (a book's title cut
	-- mid-word read "Tame The QEMU (SSTIC 2024, Ca…>"), and the counter kept
	-- at the line's right end; and a long row is not scrolled sideways to its
	-- match (that hid the file name at the row's start).
	M._fit_prompt = function(opts)
		-- The list's width for docs_grep_fmt.py, which fits its rows to it: fzf
		-- tells its commands FZF_COLUMNS, but as 0 for the first run (before
		-- its window is sized), so the list of an empty query came out uncut.
		-- (the docs layout: the picker's share of the editor, the list half of
		-- it beside the preview)
		pcall(function()
			if #vim.api.nvim_list_uis() == 0 then
				return -- (headless: rows as stored, as the harnesses read them)
			end
			local w = require("fzf-lua.config").globals.winopts.width
			w = type(w) == "number" and w or 0.8
			local total = w <= 1 and math.floor(vim.o.columns * w) or w
			vim.env.DOCS_ROW_COLUMNS = tostring(math.floor((total - 2) / 2) - 1)
		end)
		local p = opts.prompt
		if type(p) == "string" and vim.fn.strdisplaywidth(p) > 40 then
			local body = vim.fn.strcharpart((p:gsub(">%s*$", "")), 0, 31)
			body = body:match("^(.*%S)%s+%S*$") or body
			body = body:gsub("[%s,;:(+/-]+$", "")
			opts.prompt = body .. "\u{2026}> "
		end
		opts.fzf_opts = opts.fzf_opts or {}
		if opts.fzf_opts["--info"] == nil then
			opts.fzf_opts["--info"] = "inline-right"
		end
		if opts.fzf_opts["--no-hscroll"] == nil and opts.fzf_opts["--with-nth"] then
			opts.fzf_opts["--no-hscroll"] = true
		end
		return opts
	end
	-- Is `path` a translation (a page :DocsGrep / :DocsSymbol keep after the
	-- main docs, hidden unless ctrl-t)? The same rule as docs_grep_fmt.py's
	-- TRANSLATION_RE: a language-suffixed file (tutorial_one_liners_chinese.md,
	-- index.ja.rst), a language directory (/zh/, /ja-JP/, /zh_CN/), or a
	-- translations / locale / i18n tree.
	local TRANS_RE = vim.regex(
		"\\v[._-](zh|ja|ko|ru|fr|de|es|pt|it|cn|chinese|japanese|korean|russian|french|german|spanish|portuguese)([-_][A-Za-z]{2,4})?\\.(md|rst|txt|markdown)$"
		.. "|/(zh|ja|ko|ru)([-_][A-Za-z]{2,4})?/"
		.. "|/(translations|locale|i18n)/|/(zh_CN|zh_TW|ja_JP|ko_KR|it_IT|sp_SP|pt_BR|es_ES|fr_FR|de_DE|ru_RU)/"
		.. "|//[^/]+/(zh|ja|ko|fr|de|es|pt|ru|it)([-_][a-zA-Z]+)?/")
	M._is_translation = function(path)
		return type(path) == "string" and TRANS_RE:match_str(path) ~= nil
	end
	-- Markdown's backslash escapes removed outside code spans (the rows'
	-- twin of docs_grep_fmt.unescape_md)
	M._unescape_md = function(t)
		if type(t) ~= "string" or not t:find("\\", 1, true) then
			return t
		end
		local out, inside = {}, false
		for part in (t .. "`"):gmatch("(.-)`") do
			out[#out + 1] = inside and part or (part:gsub("\\([\\`%*_{}%[%]()#+%-%.!<>|~%$%^=&])", "%1"))
			inside = not inside
		end
		return table.concat(out, "`")
	end
	M._typo_rows = function(entries, opts)
		if type(entries) ~= "table" then
			return entries
		end
		local back, out, any = {}, {}, false
		for i, e in ipairs(entries) do
			-- (only the shown part of a row with hidden tab fields is normalised
			-- when nothing after the first tab is shown; plain rows wholly)
			local shown = type(e) == "string" and e:match("^[^\t]*")
			if shown and vim.fn.match(shown, TYPO_RX) >= 0 then
				local n = vim.fn.substitute(shown, TYPO_RX, [[\=g:docs_typo_map[submatch(0)] ]], "g") .. e:sub(#shown + 1)
				back[n] = e
				out[i] = n
				any = true
			else
				out[i] = e
			end
		end
		if not any then
			return entries
		end
		M._typo_back = back
		for k, a in pairs(opts.actions or {}) do
			local fn = type(a) == "function" and a or (type(a) == "table" and type(a.fn) == "function" and a.fn) or nil
			if fn then
				local wrapped = function(sel, ...)
					if type(sel) == "table" then
						sel = vim.tbl_map(M._strip_typo, sel)
					end
					return fn(sel, ...)
				end
				if type(a) == "function" then
					opts.actions[k] = wrapped
				else
					a.fn = wrapped
				end
			end
		end
		return out
	end
	vim.g.docs_typo_map = TYPO
	-- The matching options docs_fzf_exec gives a list (exposed for tests: run
	-- `fzf --filter` with them to see what a picker would list first).
	M._list_fzf_opts = function(entries, fzf_opts)
		fzf_opts = vim.deepcopy(fzf_opts or {})
		local opts = { fzf_opts = fzf_opts }
		-- (--exact only for lists past a few hundred rows: in a short one fuzzy
		-- matching finds "Chapter 12: HTTP/2" for `http2` and its scoring already
		-- puts real substrings first; in a long one (a 1,083-row index, 160,000
		-- paths) it matched scattered letters: `dirty pipe` listed 420 rows)
		local big = type(entries) == "string" or (type(entries) == "table" and #entries > 300)
		if opts.fzf_opts["--exact"] == nil and opts.fzf_opts["--disabled"] == nil and big then
			opts.fzf_opts["--exact"] = true
		end
		-- A list of file paths (an unbuilt clone's pages): plain scoring, so
		-- `ringbuf` puts map-type/BPF_MAP_TYPE_RINGBUF.md before the helpers
		-- that merely contain it.
		if opts.fzf_opts["--scheme"] == nil and type(entries) == "table" and #entries > 0 then
			local paths = 0
			for i = 1, math.min(#entries, 40) do
				local e = tostring(entries[i]):match("^[^\t]*")
				if e:find("/", 1, true) and not e:find(" ", 1, true) then
					paths = paths + 1
				end
			end
			if paths * 10 >= math.min(#entries, 40) * 8 then
				opts.fzf_opts["--scheme"] = "default"
			end
		end
		-- (otherwise no --scheme: fzf's own scoring with the chunk tiebreak puts make(1),
		-- ip(8), mmap(2) first in the man lists AND the Docker entry above
		-- "Books / Build Your Own Docker"; --scheme=path broke the first,
		-- an explicit --scheme=default the second)
		if opts.fzf_opts["--tiebreak"] == nil then
			local versions = false
			if type(entries) == "table" and #entries > 0 then
				local n = 0
				for i = 1, math.min(#entries, 50) do
					local e = tostring(entries[i]):match("^[^\t]*")
					if e:match("^%s*[%a%-_]*v?%d+[%.%-_]%d[%w%.%-_+]*") then
						n = n + 1
					end
				end
				versions = n * 10 >= math.min(#entries, 50) * 8
			end
			-- (versions too: `6.1` must put v6.1 above v6.19, the shorter label;
			-- but a book's numbered chapter list keeps book order: the chapter
			-- that introduces a name comes first)
			local numbered = 0
			if type(entries) == "table" then
				for i = 1, math.min(#entries, 40) do
					if tostring(entries[i]):match("^%s*%d%d%d? ") then
						numbered = numbered + 1
					end
				end
			end
			local book = type(entries) == "table" and #entries > 0 and numbered * 10 >= math.min(#entries, 40) * 8
			-- a version list ("v11.1.4 ✓"): no length tiebreak, the mark of a
			-- downloaded version must not push it below an older one
			local versions = 0
			if type(entries) == "table" then
				for i = 1, math.min(#entries, 40) do
					if tostring(entries[i]):match("^%s*[%a%-_]*v?%d+[%.%-_]%d") then
						versions = versions + 1
					end
				end
			end
			local vlist = type(entries) == "table" and #entries > 0 and versions * 10 >= math.min(#entries, 40) * 8
			opts.fzf_opts["--tiebreak"] = book and "begin,index" or vlist and "begin,chunk,index" or "begin,chunk,length,index"
		end
		return opts.fzf_opts
	end

	-- ── grep the docs library only (prose, never source) ────────────────────
	-- Corpus: frozen_root (books, rust mdBooks, flat chapter sets, and the frozen
	-- web articles under .webcache) plus each live provider clone under data_root.
	-- A doc-extension allow-list means source files never match; data_root's
	-- derived/volatile dot-dirs are skipped. .webcache files are content-hashed, so
	-- hits show as "[provider] title" via a sha256(url) -> title map from index.tsv.
	-- Wrapped in a do-block so its helpers do not count toward the chunk's 200-local
	-- cap; only docs_grep/jump_to_match/pending_grep_jump are main-chunk locals.
		-- What the grep must NOT read. This used to be an allow-list of doc
		-- extensions, and it silently hid most of the kernel tree: the 685
		-- extensionless files of Documentation/ABI (every sysfs entry), the
		-- devicetree bindings, QEMU's *.rst.inc option files. A deny-list of things
		-- that are not text, plus ripgrep's own notion of "source code" types,
		-- cannot hide a document it has never heard of.
		local GREP_SKIP_GLOBS = {
			"!**/.git/**", "!**/.stamps/**", "!**/.convcache/**", "!*.anc", "!*.tsv", "!tags.txt", "!.srctags*", "!tags",
			"!source.txt", "!*.inv", "!*.complete",
			-- build staging (ghidra/.../api.new.2650896): never searched or listed
			"!**/*.new/**", "!**/*.new.*/**", "!**/*.tmp/**", "!**/.stage*/**",
			-- data and manifests, not prose (grafana/grammar JSON, Cargo feature lists)
			"!*.json", "!Cargo.toml",
			"!*.{png,jpg,jpeg,gif,svg,ico,bmp,webp,pdf,ps,eps,dia,odg,odt,xcf}",
			"!*.{zip,gz,xz,bz2,zst,tar,tgz,7z,jar,whl}",
			"!*.{woff,woff2,ttf,otf,eot,mp3,mp4,webm,ogg,wav,so,o,a,bin,pyc,db,sqlite,lock}",
		}
		-- Source trees a few sparse clones carry next to their docs (libbpf's
		-- /src, keystone's /include). Their text is code, not documentation, and
		-- a search for an API name would drown in call sites; `ctrl-s` lets them in.
		-- (Not cmake: its type is CMakeLists.txt, a .txt the doc pickers list.)
		-- Sets whose API reference is their C headers (keystone.h, unicorn.h,
		-- capstone.h, libbpf's src/*.h, Mach-O, sqlite.h.in, the edk2 headers).
		local HEADER_DOC_SETS = { keystone = true, unicorn = true, capstone = true, libbpf = true, macho = true, sqlite = true, uefi = true }
		M._header_doc_sets = HEADER_DOC_SETS
		local GREP_SKIP_TYPES = { "c", "cpp", "rust", "py", "go", "java", "js", "ts", "asm", "sh", "perl", "lua", "make" }
		-- Raw files a built site does not publish, searched next to it.
		local SITE_EXTRAS = {
			-- api/: the generated API reference (kernel-doc / header doc
			-- comments as pages, with their own index.tsv and symbols.tsv)
			linux = { "api", "Documentation/devicetree", "Documentation/netlink" },
			qemu = { "api" },
			-- the LLVM clone carries lld's and clang's docs next to llvm/docs
			llvm = { "lld/docs", "clang/docs" },
		}
		-- The extra trees of one version: SITE_EXTRAS, plus api/ wherever a
		-- generated API reference (header doc comments) was built, for any
		-- provider (linux, qemu, libbpf, unicorn, capstone, keystone, uefi, xen...).
		local function extras_of(prov, vdir)
			local out = vim.list_slice(SITE_EXTRAS[prov] or {})
			if not vim.tbl_contains(out, "api") and vim.fn.isdirectory(vdir .. "/api") == 1 then
				table.insert(out, 1, "api")
			end
			return out
		end
		M._extras_of = extras_of
		-- The symbol indexes of one downloaded version: its site's, its api/
		-- reference's, and a document's own (std/<doc>/symbols.tsv).
		local function version_symbol_files(prov, vdir)
			local out = {}
			for _, d in ipairs({ vdir .. "/site", vdir }) do
				if vim.fn.filereadable(d .. "/symbols.tsv") == 1 then
					out[#out + 1] = d .. "/symbols.tsv"
				end
			end
			for _, rel in ipairs(extras_of(prov, vdir)) do
				if vim.fn.filereadable(vdir .. "/" .. rel .. "/symbols.tsv") == 1 then
					out[#out + 1] = vdir .. "/" .. rel .. "/symbols.tsv"
				end
			end
			return out
		end
		M._version_symbol_files = version_symbol_files
		M._extra_scope = function(name)
			for prov, rels in pairs(SITE_EXTRAS) do
				for _, rel in ipairs(rels) do
					if rel:match("^([^/]+)") == name then
						local v = M._newest_version and M._newest_version(prov)
						if v and vim.fn.isdirectory(v .. "/" .. rel) == 1 then
							return v .. "/" .. rel
						end
					end
				end
			end
		end

		local sha_title_map -- sha256(url) -> { provider=, title= }; built once, cached
		local grep_entry_map -- per-grep display line -> hit info
		local grep_scope_shas -- when set, keep only .webcache hits whose sha is in it
		local grep_scope_titles = {} -- sha -> { set, title, url } of the set being searched
		-- A set documented by its source (Mach-O, UEFI, Triton, SQLite: the
		-- headers ARE the reference): its scoped search keeps code files, which
		-- the source-type exclusion would otherwise drop wholesale.
		local grep_code_docs = false
		-- Passing every cached file as an rg argument overflows the argv limit
		-- (E2BIG) for a big web book (rust-std ~2000 pages, angr ~1200). Above this
		-- many pages, grep the .webcache directory instead and filter by sha.
		local GREP_FILE_CAP = 300
		-- Picker state that survives a toggle (ctrl-r / ctrl-a / ctrl-t / ctrl-s
		-- reopen the same query with one switch flipped).
		local grep_state = { regex = false, translations = false, source = false, all = false, versions = false }

		-- Every index a set ships, not only index.tsv: angr / drgn / frida keep
		-- their API pages in api.tsv and rust-std splits into four more files, and
		-- a hit in one of those pages used to show as a bare 64-digit hash.
		local function build_sha_title_map()
			if sha_title_map then
				return sha_title_map
			end
			local map = {}
			for _, idx in ipairs(vim.fn.globpath(frozen_root, "*/*.tsv", false, true)) do
				local provider = vim.fs.basename(vim.fs.dirname(idx))
				local ok, lines = pcall(vim.fn.readfile, idx)
				if ok then
					for _, ln in ipairs(lines) do
						local f = vim.split(ln, "\t", { plain = true })
						local url, title = f[#f], f[#f - 1] -- flat: title,url ; nested: cat,title,url
						if url and title and url:match("^https?://") then
							local sha = vim.fn.sha256(url)
							if not map[sha] or vim.fs.basename(idx) == "index.tsv" then
								map[sha] = { provider = provider, title = vim.trim(title), url = url }
							end
							-- a "#section" row names its page too (cached without it)
							local u = url:match("^([^#]+)#")
							if u then
								local s2 = vim.fn.sha256(u)
								map[s2] = map[s2] or { provider = provider, title = vim.trim(title), url = u }
							end
						end
					end
				end
			end
			-- Pages a provider opens that no index row names (M._set_extras).
			for prov, xs in pairs(M._set_extras or {}) do
				for _, x in ipairs(xs) do
					local sha = vim.fn.sha256(x.url)
					map[sha] = map[sha] or { provider = prov, title = x.title, url = x.url }
				end
			end
			-- Pages only ever reached by following a link (angr's 1,131 API
			-- submodule pages) have no index row; docsbuild.py names them here.
			for _, root in ipairs({ frozen_root, data_root }) do
				local tf = root .. "/.webcache/titles.tsv"
				if vim.fn.filereadable(tf) == 1 then
					for _, ln in ipairs(vim.fn.readfile(tf)) do
						local sha, provider, title = ln:match("^(%x+)\t([^\t]*)\t(.*)$")
						if sha and not map[sha] then
							map[sha] = { provider = provider ~= "" and provider or "web", title = title }
						end
					end
				end
			end
			sha_title_map = map
			return map
		end

		M._reset_titles = function() sha_title_map = nil end
		-- What the index says about a cached page (provider, title, url).
		M._sha_meta = function(sha)
			return sha and build_sha_title_map()[sha]
		end

		-- Natural order for version directory names: v6.12 after v6.9, 3.15 after
		-- 3.9, "master"/"main"/"latest" newest of all.
		local function version_newer(a, b)
			-- A numbered release outranks master/main (one rule for :DocsGrep,
			-- :DocsFile, :DocsSymbol and the set names: the newest release).
			local function key(s)
				if s == "master" or s == "main" or s == "latest" or s == "stable" or s == "devel" then
					return { -1 }
				end
				local t = {}
				for n in s:gmatch("%d+") do
					t[#t + 1] = tonumber(n)
				end
				return t
			end
			local ka, kb = key(a), key(b)
			for i = 1, math.max(#ka, #kb) do
				local x, y = ka[i] or 0, kb[i] or 0
				if x ~= y then
					return x > y
				end
			end
			return a > b
		end

		-- What to search for one downloaded version of a provider: its built site
		-- when there is one (the text the viewer shows, generated reference
		-- included), else the clone itself.
		local function version_paths(prov, vdir)
			local out = {}
			if vim.fn.isdirectory(vdir .. "/site") == 1 then
				out[#out + 1] = vdir .. "/site"
				-- The site's symbol index is searched too (named explicitly, which
				-- ripgrep honours over the *.tsv exclusion). A page shows a method
				-- as `register(subclass)` under its class, exactly like the site,
				-- so the text "ABCMeta.register" occurs nowhere on it; the index
				-- row does carry the qualified name, and docs_grep_fmt.py turns a
				-- hit there into an entry that opens the documenting line.
				for _, rel in ipairs(extras_of(prov, vdir)) do
					if vim.fn.isdirectory(vdir .. "/" .. rel) == 1 then
						out[#out + 1] = vdir .. "/" .. rel
					end
				end
			else
				out[#out + 1] = vdir
			end
			vim.list_extend(out, version_symbol_files(prov, vdir))
			return out
		end

		-- Every (provider, version, dir) downloaded under data_root: the newest
		-- version of each provider, or only `only_prov`/`only_ver` when given.
		local function downloaded_versions(only_prov, only_ver)
			local out = {}
			if vim.fn.isdirectory(data_root) ~= 1 then
				return out
			end
			for name, typ in vim.fs.dir(data_root) do
				if typ == "directory" and name:sub(1, 1) ~= "." and (not only_prov or only_prov == name) then
					local vers = {}
					for v, vt in vim.fs.dir(data_root .. "/" .. name) do
						-- (not a build's staging copy: v1.2.new, v1.2.new.123, x.tmp)
						if vt == "directory" and v:sub(1, 1) ~= "." and not v:match("%.new$") and not v:match("%.new%.")
							and not v:match("%.tmp$") then
							vers[#vers + 1] = v
						end
					end
					-- A version with a built site outranks a raw clone ("master"
					-- of the same project): its text is what the viewer shows.
					local pdir = data_root .. "/" .. name
					table.sort(vers, function(a, b)
						local sa = vim.fn.isdirectory(pdir .. "/" .. a .. "/site") == 1
						local sb = vim.fn.isdirectory(pdir .. "/" .. b .. "/site") == 1
						if sa ~= sb then
							return sa
						end
						return version_newer(a, b)
					end)
					for i, v in ipairs(vers) do
						-- std/<doc> are documents, not versions: every one is a set
						if (only_ver and v == only_ver) or (not only_ver and (i == 1 or grep_state.versions or name == "std" or name == "man")) then
							out[#out + 1] = { prov = name, ver = v, dir = data_root .. "/" .. name .. "/" .. v }
						end
					end
				end
			end
			return out
		end

		-- Sets whose versions the global :DocsFile / :DocsSymbol list side by side.
		local ALL_VERSIONS_LISTED = { python = true }
		M._list_versions = function()
			local saved = grep_state.versions
			grep_state.versions = true
			local all = downloaded_versions()
			grep_state.versions = saved
			local out, seen = {}, {}
			for _, v in ipairs(all) do
				if ALL_VERSIONS_LISTED[v.prov] or v.prov == "std" or v.prov == "man" or not seen[v.prov] then
					out[#out + 1] = v
					seen[v.prov] = true
				end
			end
			return out
		end
		M._newest_version = function(prov)
			local v = downloaded_versions(prov)[1]
			return v and v.dir
		end

		-- Search paths for the grep. With a `scope` (the current viewer's docs_dir)
		-- it narrows to just that project; without one it is the whole library.
		-- Returns (paths, label): label names the project for the prompt, or nil for
		-- the whole-library case.
		local grep_search_paths
		-- An on-the-fly set ("fly:<slug>": pydoc, OCaml, a docs.rs crate,
		-- Multiboot, GNU Make): its index rows and the pages rendered from it.
		local function fly_pages(slug)
			local rows = M._fly_set_rows(slug)
			local set
			for _, r in pairs(rows) do
				set = r.set
				break
			end
			local out = {}
			for _, m in pairs(M._rendered()) do
				if set and m.set == set and vim.uv.fs_stat(m.path) then
					out[#out + 1] = m.path
				end
			end
			return out, set or slug
		end
		M._fly_pages = fly_pages
		local grep_extra_src
		local grep_search_paths1_inner
		local function grep_search_paths1(scope)
			grep_extra_src = nil
			local paths, label = grep_search_paths1_inner(scope)
			if grep_extra_src and paths then
				paths[#paths + 1] = grep_extra_src
			end
			return paths, label
		end
		grep_search_paths1_inner = function(scope)
			grep_scope_shas = nil
			grep_code_docs = false
			grep_scope_titles = {}
			if type(scope) == "string" and scope:match("^rendered:") then
				local set, out = scope:sub(10), {}
				for _, m in pairs(M._rendered()) do
					if m.set == set and vim.uv.fs_stat(m.path) then
						out[#out + 1] = m.path
					end
				end
				return out, set
			end
			if type(scope) == "string" and scope:match("^fly:") then
				local slug = scope:sub(5)
				local pages, set = fly_pages(slug)
				table.insert(pages, 1, M._fly_dir .. "/" .. slug .. ".txt")
				-- (pydoc: the names of every module, rendered or not)
				local nsym = slug == "pydoc" and M._pydoc_names_index and M._pydoc_names_index()
				if nsym then
					table.insert(pages, 2, nsym)
				end
				return pages, set
			end
			if scope then
				-- Web book: its rendered pages live only in .webcache, keyed by the
				-- sha256 of each url in <scope>/*.tsv, so grep those files.
				local tsvs = vim.fn.globpath(scope, "*.tsv", false, true)
				if #tsvs > 0 and vim.fn.filereadable(scope .. "/index.tsv") == 1 and not scope:find("/site$") and not scope:find("/site/") then
					local files, seen, shas = {}, {}, {}
					local prov = vim.fs.basename(scope)
					for _, idx in ipairs(tsvs) do
						for _, ln in ipairs(vim.fn.readfile(idx)) do
							local f = vim.split(ln, "\t", { plain = true })
							local url = f[#f]
							if url and url:match("^https?://") then
								shas[vim.fn.sha256(url)] = true
								local cf = M._web_cf(url) -- a "#section" row: its page
								if cf then
									local csha = cf:match("(%x+)%.txt$")
									shas[csha] = true
									if f[#f - 1] and (not grep_scope_titles[csha] or not url:find("#", 1, true)) then
										grep_scope_titles[csha] = { prov, vim.trim(f[#f - 1]), url }
									end
								end
								if cf and not seen[cf] then
									seen[cf] = true
									files[#files + 1] = cf
								end
							end
						end
					end
					-- Linked pages that belong to this set but have no index row.
					for sha, meta in pairs(build_sha_title_map()) do
						if meta.provider == prov and not shas[sha] then
							shas[sha] = true
							local cf = resolve_docs(".webcache/" .. sha .. ".txt")
							if cf and not seen[cf] then
								seen[cf] = true
								files[#files + 1] = cf
							end
						end
					end
					-- The set's symbol index (qualified names the pages write only
					-- in their short form), named explicitly past the *.tsv rule.
					local symf = scope .. "/symbols.tsv"
					local has_sym = vim.fn.filereadable(symf) == 1
					if #files > 0 and #files <= GREP_FILE_CAP then
						if has_sym then
							files[#files + 1] = symf
						end
						return files, prov
					end
					if #files > GREP_FILE_CAP then
						-- Too many pages to pass as argv: grep the .webcache dir(s)
						-- and drop hits outside this book by sha in docs_grep_fmt.py.
						grep_scope_shas = shas
						local wc = {}
						for _, root in ipairs({ frozen_root, data_root }) do
							if vim.fn.isdirectory(root .. "/.webcache") == 1 then
								wc[#wc + 1] = root .. "/.webcache"
							end
						end
						if #wc > 0 then
							if has_sym then
								wc[#wc + 1] = symf
							end
							return wc, prov
						end
					end
				end
				-- File-backed doc: grep the project root, not just the file's folder.
				-- A book is books/<mkey>/<slug>; a versioned/simple clone is
				-- <provider>/<version> under data_root; otherwise scope as given.
				local root = scope:match("(.*/books/[^/]+/[^/]+)")
					or scope:match("^(" .. vim.pesc(frozen_root) .. "/rust/[^/]+/src)")
				if not root and scope:sub(1, #data_root) == data_root then
					local rest = scope:sub(#data_root + 2)
					local prov, ver = rest:match("^([^/]+)/([^/]+)")
					if prov == "man" then
						-- the rendered man pages: a tree, one section, or one page
						-- (and the pages' own index: names, aliases, tagged terms)
						local out = { scope }
						if vim.fn.filereadable(data_root .. "/man/symbols.tsv") == 1 then
							out[2] = data_root .. "/man/symbols.tsv"
						end
						return out, "man " .. rest:sub(5)
					end
					if prov and ver and grep_state.source and vim.fn.isdirectory(vim.fn.stdpath("data") .. "/src/" .. prov .. "/" .. ver) == 1 then
						-- ctrl-s: the version's Explore-source checkout too
						grep_extra_src = vim.fn.stdpath("data") .. "/src/" .. prov .. "/" .. ver
					end
					if prov and ver then
						grep_code_docs = HEADER_DOC_SETS[prov] and "headers" or (M._code_doc_sets or {})[prov] or false
						local vdir = data_root .. "/" .. prov .. "/" .. ver
						-- (the version itself - qemu/v10.2.4 - is its site and api,
						-- as the provider's newest version is)
						if vim.fn.isdirectory(vdir .. "/site") == 1 and scope:sub(1, #vdir + 5) ~= vdir .. "/site"
							and scope:gsub("/+$", "") ~= vdir then
							-- Reading the raw tree (QEMU's docs/, the kernel's
							-- Documentation/) of a version that also has a built site:
							-- search that tree, not the site, or the page being read
							-- is never found.
							local out = {}
							for name, t in vim.fs.dir(vdir) do
								if t == "directory" and name ~= "site" and name:sub(1, 1) ~= "." then
									out[#out + 1] = vdir .. "/" .. name
								end
							end
							-- (and the version's symbol indexes: a name a page writes
							-- only in its short form is found through its index row)
							vim.list_extend(out, version_symbol_files(prov, vdir))
							return out, prov .. " " .. ver .. " (raw tree)"
						end
						return version_paths(prov, vdir), prov .. " " .. ver
					end
				end
				root = root or scope
				if vim.fn.isdirectory(root) == 1 then
					local out = { root }
					if vim.fn.filereadable(root .. "/symbols.tsv") == 1 then
						out[2] = root .. "/symbols.tsv" -- a book's own spec symbols
					end
					return out, vim.fs.basename(root)
				end
			end
			local paths = {}
			if vim.fn.isdirectory(frozen_root) == 1 then
				paths[#paths + 1] = frozen_root
				for _, symf in ipairs(vim.fn.globpath(frozen_root, "*/symbols.tsv", false, true)) do
					paths[#paths + 1] = symf
				end
				vim.list_extend(paths, vim.fn.glob(frozen_root .. "/books/*/*/symbols.tsv", false, true))
				if vim.fn.filereadable(data_root .. "/man/symbols.tsv") == 1 then
					paths[#paths + 1] = data_root .. "/man/symbols.tsv"
				end
			end
			if vim.fn.isdirectory(data_root) == 1 then
				-- Pages fetched on demand (LWN, the hybrid sets) live here.
				if vim.fn.isdirectory(data_root .. "/.webcache") == 1 then
					paths[#paths + 1] = data_root .. "/.webcache"
				end
				-- The indexes of the pages rendered on the fly (man, pydoc, OCaml,
				-- crates, ...): a page never opened has no text yet, but its name
				-- and one-line description are found, and the hit renders it.
				M._fly_refresh()
				if vim.fn.isdirectory(M._fly_dir) == 1 then
					paths[#paths + 1] = M._fly_dir
				end
				-- One provider: its newest downloaded version (a built site
				-- first), or all of them with ctrl-v. Two versions of the same
				-- page would otherwise double every hit.
				for _, v in ipairs(downloaded_versions()) do
					vim.list_extend(paths, version_paths(v.prov, v.dir))
				end
			end
			return paths, nil
		end
		-- A set known by several directories (binja: the user and the API docs)
		-- searches all of them; the sha filter and code-docs flag are unions.
		grep_search_paths = function(scope)
			if type(scope) ~= "table" then
				return grep_search_paths1(scope)
			end
			local paths, labels, shas, code = {}, {}, nil, false
			for _, sc in ipairs(scope) do
				local p, l = grep_search_paths1(sc)
				vim.list_extend(paths, p)
				labels[#labels + 1] = l or vim.fs.basename(sc)
				-- keep each part's own pages through the union's sha filter: a
				-- small set passes its pages as files (no filter of its own)
				shas = shas or {}
				if grep_scope_shas then
					for k2 in pairs(grep_scope_shas) do
						shas[k2] = true
					end
				end
				for _, f in ipairs(p) do
					local sha = f:match("/%.webcache/(%x+)%.txt$")
					if sha then
						shas[sha] = true
					end
				end
				code = code or grep_code_docs
			end
			-- a filter only when some part needed one (a big web book searched
			-- through the whole .webcache directory)
			local need = false
			for _, f in ipairs(paths) do
				if f:match("/%.webcache$") then
					need = true
				end
			end
			grep_scope_shas, grep_code_docs = need and shas or nil, code
			return paths, table.concat(labels, " + ")
		end

		-- The ripgrep pattern for text typed as a LITERAL. Three things used to
		-- make a correct search return nothing, and each is absorbed here:
		--   * the text is not a regex: `kmalloc(`, `*args`, `list[int]` and
		--     `os.path.join(` are searched as typed;
		--   * a stored page may carry a markdown escape before punctuation
		--     (`\_\_init\_\_`, `char \*`, `\[0\]`), so each such character also
		--     matches with a backslash in front;
		--   * typography: a space matches any run of whitespace including a
		--     no-break space and, in a hard-wrapped source file, a line break; a
		--     straight quote or hyphen also matches its typographic forms, and
		--     `--` matches the en/em dash a site turned it into.
		-- Returns (pattern, multiline).
		-- A link can also open right after an opening bracket and close right
		-- before a closing punctuation mark: "qbdi_terminateVM([VMInstanceRef](#x)
		-- instance)", "see [foo](x).". The text between stays literal.
		-- A file another process may read while this one writes it (the search
		-- context, its scope list and title map: several nvims and the test
		-- harnesses share them): written beside it and renamed into place, so
		-- a reader sees the whole file or none - a half-written scope list
		-- made a search come back empty under load.
		M._write_atomic = function(lines, path)
			local tmp = path .. ".tmp" .. vim.uv.os_getpid() .. "." .. vim.uv.hrtime()
			local ok = pcall(vim.fn.writefile, lines, tmp)
			if ok then
				ok = vim.uv.fs_rename(tmp, path)
			end
			if not ok then
				pcall(vim.uv.fs_unlink, tmp)
			end
			return ok
		end
		M._lp_open = function(c)
			-- (and markup opening right after it: "(`-device nyx,...`)")
			return (c == "(" or c == "[" or c == "{") and "\\[?[*_`]*" or ""
		end
		M._lp_close = function(c)
			-- (and an emphasis / code span: "`arm_max`. See")
			return c:match("^[%),.;:!%?%]}]$") and "[*_`]*(?:\\]\\([^)\\n]*\\))?[*_`]*" or ""
		end
		local function literal_pattern(q)
			local out, multiline = {}, false
			local chars = vim.fn.split(q, "\\zs")
			local i = 1
			while i <= #chars do
				local c = chars[i]
				local function blank(x)
					return x and (x:match("^%s$") or x == "\u{a0}" or x == "\u{202f}" or x == "\u{2007}")
				end
				if blank(c) then -- (a typed no-break space is a space)
					while blank(chars[i + 1]) do
						i = i + 1
					end
					-- Inline markup the reader does not see may close a word before
					-- the space and open the next one after it: `[label](url)`,
					-- **emphasis**, `code`. A query typed as displayed ("the kmalloc
					-- function") must still match "the [kmalloc](...) function".
					-- RST writes a link as "`text <url>`_" and a role as ":ref:`text`":
					-- the target may sit between the words too.
					local ws = "(?:[ \\t\\x{a0}\\x{202f}\\x{2007}]|\\\\?\\r?\\n[ \\t>]*)+"
					-- A DocBook / HTML source closes and opens elements there:
					-- "with <emphasis>x</emphasis> and".
					-- (":ref:`offsets<offset>` will": the target with no space before it.)
					local sp = "(?:<[^>\\n]*>`_{0,2})?(?:</[a-zA-Z][\\w:.-]*>)*[*_`]*(?:\\]\\([^)\\n]*\\))?[*_`]*" .. ws
						.. "(?:<[^>\\n]*>`_{0,2}" .. ws .. ")?(?::[a-z][\\w:+-]*:)?[*_`\\[]*(?:<[a-zA-Z][^>\\n]*>)*"
					-- two plain words also match joined ("work queue" finds
					-- "workqueue", "page cache" "pagecache" or "page-cache")
					out[#out + 1] = q:match("^%a%a+ %a%a+$") and ("(?:" .. sp .. "|[-_]?)") or sp
					multiline = true
				elseif c == "-" and chars[i + 1] == "-" and i == 1 and chars[i + 2] and chars[i + 2]:match("^[%w_]$") then
					-- a long option: QEMU (and others) accept and document both
					-- `--enable-kvm` and `-enable-kvm`
					out[#out + 1] = "(?:(?:\\\\?-){1,2}|[\\x{2013}\\x{2014}])"
					i = i + 1
				elseif c == "-" and chars[i + 1] == "-" then
					out[#out + 1] = "(?:\\\\?-\\\\?-|[\\x{2013}\\x{2014}])"
					i = i + 1
				elseif c == "-" and i > 1 and chars[i - 1]:match("^[%w_]$") and chars[i + 1] and chars[i + 1]:match("^[%w_]$") then
					-- between two word characters a hyphen also matches a space
					-- or a line break: "local-dynamic" finds "local dynamic"
					-- (markup on either side: "Trap-`VM-Exit`")
					out[#out + 1] = "[*_`]*(?:\\\\?[-\\x{2010}-\\x{2015}\\x{2212}]|[ \\t\\x{a0}\\x{202f}\\x{2007}]+|\\r?\\n[ \\t>]*)[*_`]*"
					multiline = true
				elseif c == "-" then
					out[#out + 1] = "\\\\?[-\\x{2010}-\\x{2015}\\x{2212}]"
				elseif c == "'" or c == "\u{2018}" or c == "\u{2019}" then
					-- (and the other way round: a query copied from a page that
					-- smartquotes curled matches the straight quote in its source)
					out[#out + 1] = "\\\\?['\\x{2018}\\x{2019}]"
				elseif c == '"' or c == "\u{201c}" or c == "\u{201d}" then
					out[#out + 1] = '\\\\?["\\x{201c}\\x{201d}]'
				elseif c == "\u{2013}" or c == "\u{2014}" then
					out[#out + 1] = "(?:\\\\?-\\\\?-(?:\\\\?-)?|[\\x{2013}\\x{2014}])"
				elseif c == "\u{2026}" then
					out[#out + 1] = "(?:\\\\?\\.\\\\?\\.\\\\?\\.|\\x{2026})"
				elseif c == "." and chars[i + 1] == "." and chars[i + 2] == "." then
					out[#out + 1] = "(?:\\\\?\\.\\\\?\\.\\\\?\\.|\\x{2026})"
					i = i + 2
				elseif c == "<" or c == ">" then
					-- Not regex syntax, and must NOT be backslashed: `\<` and `\>`
					-- are word-boundary assertions in ripgrep's regex, so an
					-- escaped `vector<int>` could never match.
					out[#out + 1] = "\\\\?" .. c
				elseif c == "." and i > 1 and i < #chars and chars[i - 1]:match("^[%w_]$") and chars[i + 1]:match("^[%w_]$") then
					-- a dotted name also as a path of another language: ELF.got, ELF::got
					out[#out + 1] = "(?:\\\\?\\.|::)"
				elseif c == "(" and i == #chars and i > 1 and chars[i - 1]:match("^[%w_]$") then
					-- "printf(" ends a function's name: also the name alone, as a
					-- reference heads its entry ("### printf")
					out[#out + 1] = "(?:\\\\?\\(\\[?|\\b)"
				elseif c == "_" and chars[i + 1] == "_" and (i == 1 or not chars[i - 1]:match("^[%w_]$")) and chars[i + 2]
					and (chars[i + 2] == "?" or chars[i + 2]:match("^%w$")) then
					-- NASM's __?NASM_VER?__ is also spelled __NASM_VER__ (the manual
					-- says so once): either spelling finds the other
					out[#out + 1] = "\\\\?\\_\\\\?\\_\\??"
					i = i + (chars[i + 2] == "?" and 2 or 1)
				elseif c == "?" and chars[i + 1] == "_" and chars[i + 2] == "_" and i > 1 and chars[i - 1]:match("^[%w_]$")
					and not (chars[i + 3] and chars[i + 3]:match("^[%w_]$")) then
					out[#out + 1] = "\\??\\\\?\\_\\\\?\\_"
					i = i + 2
				elseif c == "_" and chars[i + 1] == "_" and i > 1 and chars[i - 1]:match("^%w$")
					and not (chars[i + 2] and chars[i + 2]:match("^[%w_]$")) then
					out[#out + 1] = "\\??\\\\?\\_\\\\?\\_"
					i = i + 1
				elseif c:match("^[_%*%[%]#|~`!%$%^=%+%.%(%){}&]$") then
					-- Punctuation pandoc may have escaped; all of it is also regex
					-- syntax, so it is escaped for the pattern either way.
					out[#out + 1] = M._lp_close(c) .. "\\\\?\\" .. c .. M._lp_open(c)
				elseif c == "\\" then
					out[#out + 1] = "\\\\\\\\?"
				elseif c:match("^[%?/,:;@%%]$") then
					out[#out + 1] = M._lp_close(c) .. "\\" .. c .. M._lp_open(c)
				else
					out[#out + 1] = c
				end
				i = i + 1
			end
			return table.concat(out), multiline
		end

		-- ripgrep's options apart from the case flag, the pattern and the paths,
		-- as an argv list: shared by grep_cmd (the audit's command line) and the
		-- picker's formatter (docs_grep_fmt.py builds the rest from the query).
		local function rg_base_args(code_docs)
			local args = {
				"--color=never", "--line-number", "--column", "--no-heading", "--with-filename",
				-- (no --text: rg skips binary files, which --text let match: the
				-- ELF test binaries of AFL++ ranked above its docs)
				"--hidden", "--no-ignore",
			}
			for _, g in ipairs(GREP_SKIP_GLOBS) do
				vim.list_extend(args, { "-g", g })
			end
			if code_docs == "headers" and not grep_state.source then
				-- the set's reference IS its headers: search *.h (not *.c),
				-- skip the language bindings that repeat every name
				for _, t in ipairs(GREP_SKIP_TYPES) do
					if t ~= "c" and t ~= "cpp" then -- (rg's cpp type claims *.h too)
						vim.list_extend(args, { "--type-not", t })
					end
				end
				vim.list_extend(args, { "-g", "!*.{c,cc,cpp,cxx,C}", "-g", "!**/bindings/**" })
			elseif not grep_state.source and not code_docs then
				for _, t in ipairs(GREP_SKIP_TYPES) do
					vim.list_extend(args, { "--type-not", t })
				end
			end
			if not grep_state.translations then
				vim.list_extend(args, { "-g", "!**/translations/**" })
			end
			return args
		end
		-- Case follows what was TYPED: any uppercase letter -> case-sensitive,
		-- else insensitive. (--smart-case looked at the built pattern, whose
		-- markup skippers contain [a-zA-Z], so every multi-word lowercase query
		-- became case-sensitive: "lag compensation" missed "Lag Compensation".)
		-- Case matters only for a word whose case means something: capitals
		-- after its first letter (TaskGroup, LLMP) or a capital with _ . : or a
		-- digit (R_X86_64_PC32); "Format strings" stays insensitive. (Same rule
		-- as docs_grep_fmt.py's is_sensitive.)
		local function case_flag(query)
			for w in query:gmatch("%S+") do
				local letters = w:gsub("[^%a]", "")
				if letters:find("%u") and (letters:sub(2):find("%u") or w:find("[_.:%d]")
						or (not letters:find("%l") and #letters < #w)) then
					return "-s" -- (-B, @A: a capital option or symbol)
				end
			end
			return "-i"
		end
		M._case_flag = case_flag

		-- The ripgrep command line for a query (path:lnum:col:text). Exposed
		-- (M._grep_cmd) so the search audit drives the same search as the picker.
		local function grep_cmd(query, paths, code_docs)
			if not query or query:match("^%s*$") then
				return "true" -- a blank query searches nothing (it would match every line)
			end
			local args = { "rg" }
			for _, a in ipairs(rg_base_args(code_docs)) do
				args[#args + 1] = shq(a)
			end
			args[#args + 1] = case_flag(query)
			local pat, multiline = query, false
			if not grep_state.regex then
				pat, multiline = literal_pattern(query)
			end
			if multiline then
				args[#args + 1] = "--multiline"
			end
			-- -e: a query that starts with "-" (`--enable-kvm`, `-device`) is a
			-- pattern, not one of ripgrep's own flags.
			args[#args + 1] = "-e " .. shq(pat)
			args[#args + 1] = "--"
			for _, p in ipairs(paths) do
				args[#args + 1] = shq(p)
			end
			-- stderr is shown, not swallowed: an invalid regex must say so
			-- instead of looking like "no results".
			return table.concat(args, " ") .. " 2>&1"
		end

		local function grep_label(abspath)
			if abspath:sub(1, #data_root + 1) == data_root .. "/" then
				local prov, ver, rest = abspath:sub(#data_root + 2):match("^([^/]+)/([^/]+)/(.*)$")
				if prov then
					rest = rest:gsub("^site/", "")
					return "[" .. prov .. " " .. ver .. "] " .. rest
				end
			elseif abspath:sub(1, #frozen_root + 1) == frozen_root .. "/" then
				local rest = abspath:sub(#frozen_root + 2)
				local book, tail = rest:match("^books/[^/]+/([^/]+)/(.*)$")
				if book then
					return "[" .. book .. "] " .. tail
				end
				book, tail = rest:match("^rust/([^/]+)/src/(.*)$")
				if book then
					return "[" .. book .. "] " .. tail
				end
			end
			return nil
		end

		-- One row of the live search (written by Resources/tools/docs_grep_fmt.py:
		-- display, kind, path, lnum, col, provider, title, text, exact, tab
		-- separated; fzf shows the display only) -> the entry it opens, or nil
		-- for a message row. Everything the open and the preview need travels in
		-- the row itself: no per-line Lua runs while results stream in (fzf-lua
		-- calls a Lua fn_transform inside a libuv callback, where any vim.fn
		-- call raises E5560 and kills the stream: the picker sat at 0/0).
		local function grep_row(line)
			if type(line) ~= "string" then
				return nil
			end
			local f = vim.split(line, "\t", { plain = true })
			if f[3] and f[3]:match("^[fwrmyuz]$") and not (f[2] or ""):match("^[fwrmyuzxn]$") then
				table.remove(f, 2) -- a :DocsSymbol row: name, its shown kind/place, then the fields
			end
			local kind = f[2]
			if #f < 9 or not (kind and kind:match("^[fwrmyuz]$")) then
				return nil
			end
			f[3] = M._long_path(f[3])
			if f[13] then
				f[13] = M._long_path(f[13])
			end
			local info = {
				path = f[3] ~= "" and f[3] or nil, lnum = tonumber(f[4]), col = tonumber(f[5]), text = f[8],
				title = f[7] ~= "" and f[7] or nil, exact = f[9] == "1" or nil,
			}
			-- the file-list rows (file_row) carry more: flags, url, #frag, page dir,
			-- and for a page rendered on the fly its filetype and command
			local flags, url, frag, pdir = f[10] or "", f[11], f[12], f[13]
			info.url = url ~= "" and url or nil
			info.frag = frag ~= "" and frag or nil
			info.pdir = pdir ~= "" and pdir or nil
			if flags:find("l", 1, true) then
				info.listed = true
			end
			if kind == "u" then
				return { missing = true, provider = f[6], url = info.url, title = info.title }
			elseif kind == "z" then
				local cf = M._render_cache(f[8])
				if vim.fn.filereadable(cf) == 1 then
					return { path = cf, webcache = true, title = info.title, lnum = 1, col = 1, text = "", listed = true }
				end
				return { fly = true, title = info.title, key = f[8], ft = f[14] or "", cmd = f[15] or "", set = f[6], fly_set = f[6] }
			end
			if kind == "w" then
				info.webcache = true
				info.provider = f[6] ~= "" and f[6] or nil
			elseif kind == "r" then
				info.webcache = true
			elseif kind == "m" then
				info.man = true
			elseif kind == "y" then
				-- an on-the-fly index row (line N of <set>.txt) never rendered
				local slug = f[3]:match("([^/]+)%.txt$")
				local r = slug and M._fly_set_rows(slug)[info.lnum]
				if not r then
					return nil
				end
				local cf = M._render_cache(r.key)
				if vim.fn.filereadable(cf) == 1 then -- rendered since the search ran
					return { path = cf, webcache = true, title = r.title, lnum = 1, col = 1, text = "", exact = true }
				end
				return { fly = true, title = r.title, key = r.key, ft = r.ft, cmd = r.cmd, set = r.set, fly_set = r.set }
			end
			if info.exact and info.text == "" then
				info.listed = true -- a symbol-index row: its line, not a text search
			end
			return info
		end
		M._grep_row = grep_row

		-- The row for a listed entry (:DocsFile, :DocsSymbol): the same fields as
		-- a search row plus flags, url, frag, pdir, ft, cmd, so the list can be
		-- cached on disk and streamed to fzf, and the open / preview still know
		-- everything about the entry.
		-- A listed row's paths start with "@D/" (data root) or "@F/" (frozen
		-- root): the cached lists are ~600,000 rows, and fzf reads every byte.
		local function short_path(p)
			p = tostring(p or ""):gsub("[\t\n]", " ")
			if p:sub(1, #data_root + 1) == data_root .. "/" then
				return "@D/" .. p:sub(#data_root + 2)
			elseif p:sub(1, #frozen_root + 1) == frozen_root .. "/" then
				return "@F/" .. p:sub(#frozen_root + 2)
			end
			return p
		end
		local function long_path(p)
			if p:sub(1, 3) == "@D/" then
				return data_root .. "/" .. p:sub(4)
			elseif p:sub(1, 3) == "@F/" then
				return frozen_root .. "/" .. p:sub(4)
			end
			return p
		end
		M._long_path = long_path
		local function file_row(disp, info)
			local function c(x)
				return (tostring(x or ""):gsub("[\t\n]", " "))
			end
			local kind = "f"
			if info.missing then
				kind = "u"
			elseif info.fly and not info.path then
				kind = "z"
			elseif info.man then
				kind = "m"
			elseif info.webcache then
				kind = info.provider and "w" or "r"
			end
			-- (typographic quotes shown plain, so they can be typed; the title
			-- field keeps the page's own)
			disp = M._typo_plain(disp)
			-- (no markdown escape is shown: "Command.\_\_init\_\_" reads
			-- Command.__init__; a backslash inside a code span is the author's)
			disp = M._unescape_md(disp)
			-- A title that opens with a quoted name ("'virt' generic virtual
			-- platform"): the name unquoted, so it starts the row the way the
			-- name typed matches best (fzf scores a match at a word start after
			-- a quote below one after a space: "AMD Versal Virt" won "arm virt")
			disp = disp:gsub("^['\"`]([%w_.:-]+)['\"`]", "%1", 1)
			-- A directory's README is named by its directory ("qemu_mode/README.md
			-- High-performance ..."), so typing the directory finds it first;
			-- a file that is no document (QEMUAFL_VERSION, frida.map, LICENSE,
			-- .gitignore, test output) is marked and listed after the pages
			-- whose name starts the same (fzf ranks a match at the row's start
			-- first)
			do
				local p = info.path or ""
				local base = p:match("([^/]+)$") or ""
				local parent = p:match("([^/]+)/[^/]+$")
				local filerow = disp:find("  [", 1, true) ~= nil -- (a :DocsFile row, not a symbol's name)
				if not filerow then
					-- (symbol rows keep their name as it is)
				elseif p:sub(1, #data_root + 1) == data_root .. "/" and p:sub(#data_root + 2):match("^[^/]+/[^/]+/api/")
					and not disp:match("^API: ") then
					-- a generated API page ("API: monitor/hmp.h"): after the guides
					-- whose title starts the same ("QEMU Monitor" for monitor)
					disp = "API: " .. disp
				elseif parent and (base:match("^[Rr][Ee][Aa][Dd][Mm][Ee]") or base:match("^index%.")) and disp:sub(1, #base) == base then
					disp = parent .. "/" .. disp
				elseif kind == "f" and M._non_doc_file(base, p) and disp:sub(1, #base) == base then
					disp = "\u{00b7} " .. disp
				end
			end
			-- A page titled with its file's name in words ("TTY Buffer" for
			-- tty_buffer.md) also shows the name as it is typed in code
			do
				local stem = (info.path or ""):match("([^/]+)%.[%w]+$")
				local t0 = disp:match("^(.-)  %[") or info.title or ""
				if stem and stem:find("[_-]") and t0 ~= "" and not t0:find(stem, 1, true)
					and stem:gsub("[_-]", " "):lower() == vim.trim(t0):lower() then
					local at = disp:find("  [", 1, true)
					-- (after a space, dim: fzf scores a word start after a space
					-- above one after "/", so it is not outranked by the path)
					local tag = "  \27[90m" .. stem .. "\27[0m"
					disp = at and (disp:sub(1, at - 1) .. tag .. disp:sub(at)) or (disp .. tag)
				end
			end
			-- A title of three or more capitalised words also shows its initials
			-- ("Interrupt Descriptor Table  ·IDT"): what people type for it.
			local t = vim.trim((info.title or disp:match("^(.-)  ") or ""):match("([^/]+)$") or "")
			local words, caps = 0, {}
			for w in t:gmatch("%S+") do
				words = words + 1
				if w:match("^%u%l") then
					caps[#caps + 1] = w:sub(1, 1)
				end
			end
			if #caps >= 3 and #caps == words and #caps <= 6 then
				local acr = table.concat(caps)
				if not disp:find(acr, 1, true) then
					-- (before the "[set] path" part, which stays at the row's end)
					local at = disp:find("  [", 1, true)
					disp = at and (disp:sub(1, at - 1) .. "  \u{00b7}" .. acr .. disp:sub(at)) or (disp .. "  \u{00b7}" .. acr)
				end
			end
			return table.concat({
				c(disp), kind, short_path(info.path), tostring(info.lnum or 1), tostring(info.col or 1), c(info.provider or info.set),
				c(info.title), c(kind == "z" and info.key or info.text), (info.exact or info.listed) and "1" or "0",
				info.listed and "l" or "", c(info.url), c(info.frag), short_path(info.pdir), c(info.ft), c(info.cmd),
			}, "\t")
		end

		local function docs_grep_open(selected)
			local sel = selected and selected[1]
			if not sel then
				return
			end
			local info = grep_row(sel) or (grep_entry_map and grep_entry_map[sel])
			if not info then
				return
			end
			if info.fly and not info.path then
				return M._fly_open(info)
			end
			-- The same landing line the preview centred on (M._jump_of).
			local pj = M._jump_of(info)
			E.set_pending_jump(pj)
			-- If the open is refused (binary/image) render_lines never runs; don't let a
			-- stale jump fire on a later unrelated open.
			M._expire_jump(pj)
			if info.webcache or info.man then
				-- M._page renders a cached man / pydoc page with its own filetype
				M._page(info.path, M._entry_dir(info), info.title)
			else
				open_file(info.path)
			end
		end

		-- The previewer for every docs picker. A row is not a file path (a search
		-- row is "[provider] Title:lnum  text" with hidden fields, a :DocsFile row
		-- "[provider] title"), which fzf-lua's stock previewer would try to stat.
		-- This subclass reads a search row's hidden fields (grep_row), else looks
		-- the row up in grep_entry_map (the table :DocsFile / :DocsSymbol fill and
		-- their open action reads), and falls back to the stock parser otherwise.
		-- Like fzf-lua's own help_tags/man_pages previewers: extend() gives the
		-- class and only parse_entry is overridden. It is handed to the picker as a
		-- previewer SPEC (the stock builtin spec with `_ctor` swapped), the form
		-- fzf-lua's Previewer.new instantiates fresh for each picker; passing the
		-- bare class would route through its `new` field with the class table as
		-- `self`, so every run would share and mutate one object.
		local DocsGrepPreviewer
		local function grep_previewer_spec(row_fn)
			if not DocsGrepPreviewer then
				DocsGrepPreviewer = require("fzf-lua.previewer.builtin").buffer_or_file:extend()
				function DocsGrepPreviewer:parse_entry(entry_str, cb)
					entry_str = M._strip_typo(entry_str)
				local info = grep_row(entry_str) or (grep_entry_map and grep_entry_map[entry_str])
					if not info and type(entry_str) == "string" and entry_str:find("\t[xn]\t") then
						return {} -- a message row of the search: nothing to show
					end
					-- A picker whose rows are not in grep_entry_map (pick_files'
					-- relative paths, a web index's "title<TAB>url" rows) says how
					-- to read its row through its own subclass's _docs_row.
					if not info and self._docs_row then
						info = self._docs_row(entry_str)
					end
					if not info then
						return DocsGrepPreviewer.super.parse_entry(self, entry_str)
					end
					-- The preview shows what opening the entry shows: the page's
					-- text as the viewer draws it (links as their text, markdown
					-- rendered, a converted .rst/.xml/.html as its conversion), on
					-- the line the open lands on. It used to show the stored file
					-- raw, so a page read as `[text](https://...)` soup or RST source
					-- in the preview and as prose once opened.
					local function entry_of(lines, ft)
						if not lines then
							return info.path and { path = info.path, line = info.lnum, col = info.col or 1 } or {}
						end
						local line = 1
						local j = M._jump_of(info)
						if info.frag then
							-- the place the open's #fragment jump lands
							line = M._anchor_line(info.path, info.frag, lines) or 1
						elseif j then
							line = M._match_line(lines, j)
						end
						-- A huge page (the kernel API's 18,000 lines) is previewed as
						-- the window around its landing line: highlighting the whole
						-- page made every move through the list stutter.
						local WIN = 1500
						if #lines > 4 * WIN then
							local first = math.max(1, line - WIN)
							lines = vim.list_slice(lines, first, first + 2 * WIN)
							line = line - first + 1
						end
						local buf = vim.api.nvim_create_buf(false, true)
						vim.bo[buf].bufhidden = "wipe"
						pcall(vim.api.nvim_buf_set_lines, buf, 0, -1, false, lines)
						return {
							-- filetype: fzf-lua's syntax pass must not guess "rst" / "xml"
							-- from the path of a page shown converted to markdown
							filetype = (ft and ft ~= "") and ft or nil,
							_scratch_buf = buf, _docs_ft = ft or "", _docs_md = ft == "markdown", path = info.path,
							title = M._preview_title and M._preview_title(info) or nil,
							line = line, col = 1, do_not_cache = true, _docs_needle = info.text,
						}
					end
					if info.missing then
						return entry_of({ "This page has not been downloaded yet.", "", info.url or "", "",
							"Run :DocsUpdate " .. (info.provider or "") .. " to fetch it." }, "")
					end
					if info.fly and not info.path then
						-- listed from its own index, never rendered: say what opening does
						return entry_of(info.lines or M._fly_placeholder(info), "")
					end
					if not info.path then
						return {}
					end
					local lines, ft = M._view_lines(info.path, M._entry_dir(info), cb and function(l, f)
						cb(entry_of(l, f))
					end)
					if ft == "pending" then
						return nil -- populate_preview_buf waits for cb
					end
					if info.man and lines then
						ft = "man"
					end
					return entry_of(lines, ft)
				end
				-- Once the buffer is in the preview window, draw it the way the
				-- viewer does: same filetype, same renderer, wrapped prose, no
				-- line numbers, the landing line in the middle of the pane and the
				-- match on it highlighted.
				function DocsGrepPreviewer:preview_buf_post(entry, min_winopts)
					DocsGrepPreviewer.super.preview_buf_post(self, entry, min_winopts)
					local buf, win = self.preview_bufnr, self.win and self.win.preview_winid
					if not (entry and entry._docs_ft and buf and win and vim.api.nvim_win_is_valid(win)) then
						return
					end
					local ft = entry._docs_ft
					local prose = ft == "" or ft == "markdown" or ft == "rst" or ft == "text"
					for k, v in pairs({ wrap = prose, linebreak = prose, breakindent = prose, number = false, relativenumber = false,
						conceallevel = ft == "markdown" and 2 or 0, concealcursor = "nvic", signcolumn = "no", foldenable = false }) do
						pcall(vim.api.nvim_set_option_value, k, v, { scope = "local", win = win })
					end
					if vim.bo[buf].filetype ~= ft and ft ~= "" then
						vim.b[buf].sleuth_automatic = 0
						pcall(vim.api.nvim_buf_call, buf, function()
							vim.bo[buf].filetype = ft
						end)
					end
					if entry.line and entry.line > 0 then
						local lnum = math.min(entry.line, vim.api.nvim_buf_line_count(buf))
						pcall(vim.api.nvim_win_set_cursor, win, { lnum, 0 })
						pcall(vim.api.nvim_win_call, win, function() vim.cmd("normal! zz") end)
						M._preview_hl(buf, lnum, entry._docs_needle)
					end
				end
			end
			local cls = DocsGrepPreviewer
			if row_fn then
				-- A subclass per picker carrying its row reader, so the class
				-- (not fzf-lua's opts plumbing) answers for the row format.
				cls = DocsGrepPreviewer:extend()
				cls._docs_row = row_fn
			end
			return vim.tbl_extend("force", require("fzf-lua.config").globals.previewers.builtin, {
				_ctor = function()
					return cls
				end,
			})
		end
		M._previewer_spec = grep_previewer_spec

		-- The live search's rows are made by a formatter in the same shell
		-- The live search is ONE shell command fzf runs per keystroke with the
		-- query as {q}: `python3 -I docs_grep_fmt.py run CTX {q}`. No Lua runs per
		-- keystroke (no content function over RPC, no fn_transform: fzf-lua calls
		-- a Lua fn_transform inside a libuv callback, where vim.fn raises E5560
		-- and the stream dies at 0/0). The script builds the literal pattern,
		-- runs ripgrep itself (killed with it when fzf reloads), labels each hit ("[provider] Page title:lnum  text"), ranks the
		-- whole result (API index name, heading, definition, title-matching page,
		-- body text) and collapses a page's body hits into one row with a count.
		-- It reads the page-title map from a file written here once per session.
		local GREP_FMT = tools_src .. "/docs_grep_fmt.py"
		local grep_map_file -- sha -> provider, title, url (build_sha_title_map), as TSV
		local function write_grep_map()
			local map = build_sha_title_map()
			if grep_map_file and grep_map_file.map == map then
				return grep_map_file.path
			end
			local path = vim.fn.stdpath("cache") .. "/docs-grep-titles.tsv"
			local out, n = {}, 0
			local function c(x)
				return (tostring(x or ""):gsub("[\t\n]", " "))
			end
			for sha, m in pairs(map) do
				n = n + 1
				out[n] = sha .. "\t" .. c(m.provider) .. "\t" .. c(m.title) .. "\t" .. c(m.url)
			end
			M._write_atomic(out, path)
			grep_map_file = { map = map, path = path }
			return path
		end

		-- The context file one picker hands its formatter runs: roots, map,
		-- scope filter, toggles and the scope's name (for "nothing found").
		-- Raw RST / DocBook / POD trees: what the viewer shows is the
		-- conversion (substitutions, :ref: titles, includes resolved), cached
		-- per file in .convcache. A scoped search reads the converted copy of
		-- every file that has one; its hits open the source file (found by
		-- the hit's text). -> a TSV "convfile<TAB>source", or nil.
		local conv_memo = {}
		local function conv_map_file(paths, dir)
			local roots = {}
			for _, p in ipairs(paths) do
				if vim.fn.isdirectory(p) == 1 and not p:find("/site$") and not p:find("/%.webcache$")
					and p:sub(1, #frozen_root) ~= frozen_root and p:sub(1, #data_root + 4) ~= data_root .. "/man" then
					roots[#roots + 1] = p
				end
			end
			if #roots == 0 or not M._conv_key or not have("rg") then
				return nil
			end
			local key = table.concat(roots, "\n")
			if conv_memo[key] then
				return conv_memo[key]
			end
			local args = { "rg", "--files", "--hidden", "--no-ignore", "-g", "*.rst", "-g", "*.xml", "-g", "*.pod",
				"-g", "*.mediawiki", "-g", "!**/.git/**", "--" }
			vim.list_extend(args, roots)
			local r = vim.system(args, { text = true, timeout = 20000 }):wait()
			local lines = {}
			for _, src in ipairs(vim.split(r.stdout or "", "\n", { trimempty = true })) do
				local cf = M._conv_from(src) and M._conv_key(src)
				if cf and vim.uv.fs_stat(cf) then
					lines[#lines + 1] = cf .. "\t" .. src
				end
			end
			if #lines == 0 then
				conv_memo[key] = false
				return nil
			end
			local f = dir .. "/conv-" .. vim.fn.sha256(table.concat(lines, "\n")):sub(1, 16) .. ".tsv"
			if vim.fn.filereadable(f) ~= 1 then
				M._write_atomic(lines, f)
			end
			conv_memo[key] = f
			return f
		end

		-- The library's page-title map (seconds to build the first time) is
		-- needed only when a search reaches the web pages; an on-the-fly set
		-- (its index, its rendered pages in .webcache/local: titles from
		-- rendered.tsv) and pydoc's name index never do.
		local function map_for(paths)
			for _, p in ipairs(paths or {}) do
				if not (p:find("/.flyidx/", 1, true) or p:find("/.webcache/local/", 1, true)) then
					return write_grep_map()
				end
			end
			return ""
		end
		local function grep_ctx(label, scoped, paths, code_docs, header)
			-- Named by content under the cache dir (not tempname(): the shell
			-- pipeline may outlive a headless nvim's temp dir), so the same scope
			-- reuses one file instead of piling up new ones.
			local dir = vim.fn.stdpath("cache") .. "/docs-grep"
			vim.fn.mkdir(dir, "p")
			local scope_file
			if grep_scope_shas then
				local keys = vim.tbl_keys(grep_scope_shas)
				table.sort(keys)
				scope_file = dir .. "/scope-" .. vim.fn.sha256(table.concat(keys, "\n")):sub(1, 16) .. ".txt"
				if vim.fn.filereadable(scope_file) ~= 1 then
					M._write_atomic(keys, scope_file)
				end
			end
			local scope_map
			if scoped and next(grep_scope_titles) then
				local lines = {}
				for sha, t in pairs(grep_scope_titles) do
					lines[#lines + 1] = sha .. "\t" .. t[1] .. "\t" .. (t[2]:gsub("\t", " ")) .. "\t" .. t[3]
				end
				table.sort(lines)
				scope_map = dir .. "/titles-" .. vim.fn.sha256(table.concat(lines, "\n")):sub(1, 16) .. ".tsv"
				if vim.fn.filereadable(scope_map) ~= 1 then
					M._write_atomic(lines, scope_map)
				end
			end
			local ctx = {
				scope_map = scope_map,
				frozen_root = frozen_root, data_root = data_root, fly_dir = M._fly_dir,
				map = map_for(paths), scope_shas = scope_file, label = label, scoped = scoped and true or false,
				regex = grep_state.regex, source = grep_state.source, versions = grep_state.versions,
				translations = grep_state.translations,
				paths = paths, rg_args = rg_base_args(code_docs),
			-- (for "no match": does the text occur in the source files?)
			source_rg_args = (not grep_state.source) and rg_base_args(true) or nil,
			conv_map = scoped and conv_map_file(paths, dir) or nil,
			-- the picker reads a header line first (--header-lines=1); the
			-- tests' and audits' plain output has none
			no_header = not header,
			}
			if not scoped and not grep_state.source then
				-- the whole library also searches the header-documented sets'
				-- headers (the main pass skips C files everywhere)
				local extra = {}
				for _, v in ipairs(downloaded_versions()) do
					-- (a set with a built API reference, api/, is searched through it)
					if HEADER_DOC_SETS[v.prov] and vim.fn.isdirectory(v.dir .. "/api") ~= 1 then
						extra[#extra + 1] = v.dir
					end
				end
				if #extra > 0 then
					ctx.extra_paths = extra
					local a = rg_base_args("headers")
					vim.list_extend(a, { "-g", "*.h", "-g", "*.h.in" })
					ctx.extra_rg_args = a
				end
			end
			if scoped then
				-- where else to look when the set has no hit (the "No match" row
				-- names the sets that do)
				local saved_shas, saved_code = grep_scope_shas, grep_code_docs
				ctx.global_paths = grep_search_paths(nil)
				ctx.global_rg_args = rg_base_args(false)
				grep_scope_shas, grep_code_docs = saved_shas, saved_code
			end
			local js = vim.json.encode(ctx)
			local f = dir .. "/ctx-" .. vim.fn.sha256(js):sub(1, 16) .. ".json"
			if vim.fn.filereadable(f) ~= 1 then
				M._write_atomic({ js }, f)
			end
			return f
		end

		-- The live command for a picker (fzf-lua puts the query where <query>
		-- stands; fzf quotes it), and the same command for one query (tests).
		local function grep_live_cmd(ctxfile)
			-- (its own stderr is not shown: a failure prints one message row;
			-- ripgrep's errors reach the rows through the formatter)
			return "python3 -I -W ignore " .. shq(GREP_FMT) .. " run " .. shq(ctxfile) .. " <query> 2>/dev/null"
		end

		-- For the search audit and tests: the command for `query` under `scope`
		-- (a docs_dir, or nil for the whole library), with optional state flags.
		-- _grep_cmd is ripgrep alone (path:lnum:col:text, what the audit parses);
		-- _grep_pipeline is exactly what the picker runs (ranked rows).
		local function with_state(state, fn)
			local saved = vim.deepcopy(grep_state)
			for k, v in pairs(state or {}) do
				grep_state[k] = v
			end
			local ok, a, b, c = pcall(fn)
			grep_state = saved
			if not ok then
				error(a)
			end
			return a, b, c
		end
		M._grep_cmd = function(query, scope, state)
			return with_state(state, function()
				local paths = grep_search_paths(scope)
				return grep_cmd(query, paths, grep_code_docs), paths
			end)
		end
		-- (state.header = true: exactly the picker's command, header line included)
		M._grep_pipeline = function(query, scope, state)
			state = vim.deepcopy(state or {})
			local header = state.header
			state.header = nil
			return with_state(state, function()
				local paths, label = grep_search_paths(scope)
			label = (type(scope) == "table" and M._scope_label[scope]) or label
				local code_docs = grep_code_docs
				local ctxfile = grep_ctx(label or "the whole library", scope ~= nil, paths, code_docs, header)
				return (grep_live_cmd(ctxfile):gsub("<query>", function() return shq(query) end)), paths, ctxfile
			end)
		end
		M._literal_pattern = literal_pattern

		-- docs_grep([opts]): opts.scope overrides the viewer's project (false =
		-- whole library), opts.query seeds the prompt.
		docs_grep = function(o)
			o = o or {}
			M.root_picker = M.root_picker or M.open
			if not o._toggle then
				-- a new search starts literal, this set, newest version, no
				-- source / translations; only a toggle inside the picker keeps them
				for k in pairs(grep_state) do
					grep_state[k] = false
				end
			end
			if not have("rg") then
				return M.notify("Docs grep needs ripgrep (rg)", vim.log.levels.WARN)
			end
			-- Scope to the project the reader is in (its viewer's docs_dir), if any.
			local scope = o.scope
			if scope == nil then
				scope = vim.b.docs_dir
			end
			if grep_state.all or scope == false then
				scope = nil
			end
			local paths, label = grep_search_paths(scope)
			label = (type(scope) == "table" and M._scope_label[scope]) or label
			local code_docs = grep_code_docs -- this picker's, whatever runs meanwhile
			if #paths == 0 then
				return M.notify("Docs: no library to grep (is Resources/docs present?)", vim.log.levels.WARN)
			end
			local ctxfile = grep_ctx(label or "the whole library", scope ~= nil, paths, code_docs, true)
			local flags = {}
			flags[#flags + 1] = grep_state.regex and "regex" or "literal"
			if grep_state.translations then flags[#flags + 1] = "+translations" end
			if grep_state.source then flags[#flags + 1] = "+source" end
			if grep_state.versions then flags[#flags + 1] = "all versions" end
			-- A toggle flips one switch and reopens on the same text.
			local function toggle(key)
				return function(_, fo)
					grep_state[key] = not grep_state[key]
					local q = fo and (fo.last_query or (fo.__resume_data and fo.__resume_data.last_query)) or nil
					if type(q) ~= "string" then
						local ok, last = pcall(function() return fzf().get_last_query() end)
						q = ok and last or ""
					end
					vim.schedule(function()
						docs_grep({ scope = (key == "all" and grep_state.all) and false or o.scope, query = q, origin = o.origin or scope, _toggle = true })
					end)
				end
			end
			fzf().fzf_live(grep_live_cmd(ctxfile), M._fit_prompt({
				prompt = "Docs grep (" .. (label or "all") .. ", " .. table.concat(flags, " ") .. ")> ",
				query = o.query,
				exec_empty_query = false,
				file_icons = false,
				git_icons = false,
				previewer = grep_previewer_spec(),
				winopts = M._docs_winopts,
				fzf_opts = {
					["--no-multi"] = true,
					["--ansi"] = true,
					["--no-sort"] = true,
					["--delimiter"] = "\t",
					["--with-nth"] = "1",
					-- the formatter's first line: empty, or "No match ... found in ..."
					["--header-lines"] = "1",
					["--header"] = "ctrl-r regex | ctrl-a all sets | ctrl-v all versions | ctrl-t translations | ctrl-s source | ctrl-g back",
				},
				actions = M._stack_actions({
					["default"] = function(sel, fo)
						-- ctrl-g in the page reopens this search: its text, its toggles
						local q = fo and (fo.last_query or (fo.__resume_data and fo.__resume_data.last_query)) or nil
						if type(q) ~= "string" then
							local ok, last = pcall(function() return fzf().get_last_query() end)
							q = ok and last or o.query
						end
						local keep = vim.deepcopy(grep_state)
						E.set_last_picker(function()
							for k, v in pairs(keep) do
								grep_state[k] = v
							end
							docs_grep({ scope = o.scope, query = q, origin = o.origin, _toggle = true })
						end)
						return docs_grep_open(sel)
					end,
					["ctrl-r"] = toggle("regex"),
					["ctrl-a"] = toggle("all"),
					["ctrl-v"] = toggle("versions"),
					["ctrl-t"] = toggle("translations"),
					["ctrl-s"] = toggle("source"),
				}),
			}))
		end


		-- :DocsFile / <leader>ff: the file-finder twin of docs_grep (what <leader>ff
		-- is to <leader>fg). Same scope rules, same previewer, same open path, but
		-- the entries are document NAMES rather than matching lines: a web page by
		-- its index title ("[podman] podman run"), a page of a built site by its
		-- title and path ("[python 3.15] abc — Abstract Base Classes  library/abc.md"),
		-- any other file by its path under its project. Inside a set that has a
		-- symbol index, every documented name is listed too, so the finder answers
		-- "where is os.path.join" as well as "where is the os.path page".
		-- Nothing reachable is left out: a page the index names but that was never
		-- downloaded is listed and says so, where it used to be silently absent.
		local FILE_SKIP = {
			".git", ".stamps", ".convcache", ".complete", "*.new", "*.new.*", "*.tmp", ".stage*",
			"*.anc", "*.tsv", "tags.txt", "source.txt", "*.inv",
			"*.png", "*.jpg", "*.jpeg", "*.gif", "*.svg", "*.ico", "*.bmp", "*.webp", "*.pdf", "*.ps", "*.eps",
			"*.zip", "*.gz", "*.xz", "*.bz2", "*.tar", "*.tgz", "*.woff", "*.woff2", "*.ttf", "*.otf",
			"*.so", "*.o", "*.a", "*.bin", "*.pyc", "*.db", "*.lock",
		}
		-- Only the plain names (.git, .stamps, .convcache, tags.txt, ...) are given
		-- to fd/find as exclusions, and fd prunes a DIRECTORY that matches one.
		-- The "*.ext" globs are file types, so they are applied here, to files
		-- only: as fd excludes, `*.a` also pruned herdtools7's model directory
		-- herd/libdir/aarch64/ArmARM-M.a and the 15 cat files under it.
		local function list_files(root)
			local ex, exts = {}, {}
			for _, g in ipairs(FILE_SKIP) do
				local e = g:match("^%*%.([%w]+)$")
				if e then
					exts[e:lower()] = true
				else
					ex[#ex + 1] = "--exclude " .. shq(g)
				end
			end
			local cmd = util.find_cmd(root, "--no-ignore --hidden " .. table.concat(ex, " "))
			if not cmd then
				return {}
			end
			local res = vim.system({ "sh", "-c", cmd }, { text = true, timeout = 60000 }):wait()
			local rels = {}
			for _, rel in ipairs(vim.split(res.stdout or "", "\n", { trimempty = true })) do
				local e = rel:match("%.([%w]+)$")
				if not (e and exts[e:lower()]) then
					rels[#rels + 1] = rel
				end
			end
			table.sort(rels)
			return rels
		end

		-- Shared by docs_file and M.symbols.
		local function open_entry(selected)
			local sel = selected and selected[1]
			local info = sel and (grep_row(sel) or grep_entry_map[sel])
			if not info then return end
			if info.missing then
				return M.notify(
					"Docs: this page has not been downloaded yet. Run :DocsUpdate " .. (info.provider or "") .. " to fetch it.\n" .. (info.url or ""),
					vim.log.levels.WARN
				)
			end
			if info.fly and not info.path then
				return M._fly_open(info)
			end
			local j = M._jump_of(info)
			if j then
				E.set_pending_jump(j)
				M._expire_jump(j)
			end
			M._pending_anchor = info.frag
			if info.webcache or info.man then
				M._page(info.path, M._entry_dir(info), info.title)
			else
				open_file(info.path)
			end
		end

		local function scope_prov_ver(scope)
			if scope and scope:sub(1, #data_root + 1) == data_root .. "/" then
				return scope:sub(#data_root + 2):match("^([^/]+)/([^/]+)")
			end
		end

		-- Source files are hidden from the file list by default, like the search
		-- (GREP_SKIP_TYPES); ctrl-s shows them. A set documented by its source
		-- (M._code_doc_sets) always lists them.
		local SOURCE_EXT = {}
		for _, e in ipairs({ "c", "h", "cc", "cpp", "cxx", "hpp", "hh", "hxx", "inl", "rs", "py", "pyi", "go", "java", "js", "mjs",
			"ts", "s", "asm", "sh", "bash", "pl", "pm", "lua", "mk", "cmake", "toml", "json", "yml.in", "patch", "diff" }) do
			SOURCE_EXT[e] = true
		end
		local SOURCE_NAME = { Makefile = true, Kbuild = true, Kconfig = true, ["CMakeLists.txt"] = true, ["Cargo.lock"] = true }
		local function is_source(rel)
			local base = rel:match("([^/]+)$") or rel
			if SOURCE_NAME[base] or base:match("^Makefile%.") or base:match("^Kconfig%.") then
				return true
			end
			local e = base:match("%.([%w]+)$")
			return e ~= nil and (SOURCE_EXT[e] or SOURCE_EXT[e:lower()]) or false
		end
		local file_state = { source = false }
		-- The title a Markdown file gives itself: front matter `title:`, else its
		-- first heading (nil when it has neither in its first 30 lines).
		M._md_title = function(path)
			local fh = io.open(path)
			if not fh then
				return nil
			end
			local t, fm = nil, false
			local prev, first_line
			for i = 1, 30 do
				local l = fh:read("*l")
				if not l then
					break
				end
				if i == 1 and l == "---" then
					fm = true
				elseif fm and l == "---" then
					fm = false
				elseif fm then
					local v = l:match("^title:%s*(.-)%s*$")
					if v and v ~= "" then
						t = v:gsub("^[\"']", ""):gsub("[\"']$", "")
						break
					end
				else
					local h = l:match("^#+%s+(.-)%s*$")
					if h and h ~= "" then
						t = h:gsub("`", "")
						break
					end
					-- a setext heading ("Unicorn Engine" over "=====")
					if prev and prev:match("%S") and not prev:match("^%s*[%[!<|>*-]") and l:match("^%s*[=-][=-][=-]+%s*$") then
						t = vim.trim(prev):gsub("`", "")
						break
					end
					if not first_line and l:match("%a") and not l:match("^%s*[%[!<|>`]") and #vim.trim(l) <= 80 then
						first_line = vim.trim(l):gsub("[.:]$", "")
					end
					prev = l
				end
			end
			fh:close()
			-- (no heading: its first line of prose - docs/README.md's
			-- "Documention of Unicorn engine")
			t = t or first_line
			return t and t:gsub("[\t\n]", " ") or nil
		end

		-- Every entry for `scope` (a docs_dir, a list of them, or nil for the whole
		-- library) as file rows, best kinds first: the documents themselves, then
		-- pages rendered on demand, then pages not downloaded / not rendered yet,
		-- then (with ctrl-s) source files. fzf breaks score ties by this order.
		local function file_rows(scope, with_source)
			local paths, label = grep_search_paths(scope)
			label = (type(scope) == "table" and M._scope_label[scope]) or label
			local tiers = { {}, {}, {}, {} }
			local seen, by_path = {}, {}
			local code_ok = with_source
			local function add(disp, info, tier)
				-- translated pages are left out, as :DocsGrep leaves them out
				-- (kobject.md listed zh_CN's copy first: a shorter title)
				if info.path and info.path:find("/translations/", 1, true) then
					return
				end
				-- Two pages of one set may share a title (LIEF's "Python" / "C++"
				-- per format, 49 of 126 pages): keep both, telling them apart by
				-- where they come from, instead of dropping every later one.
				local key = info.path or info.url or info.key or disp
				-- one page file once, though two sets of the scope list it (the
				-- GDB manual and its Python API share the Python nodes' pages)
				-- (but a man alias - FD_SET(3) -> select(2), clone3(2) -> clone(2) -
				-- is a row of its own that opens the page it shares)
				if info.path and by_path[info.path] and not info.man then
					return
				end
				if seen[disp] then
					if seen[disp] == key then return end
					disp = disp .. "  (" .. ((info.url or info.path or ""):gsub("^https?://[^/]+", ""):gsub("^.*/docs/", "")) .. ")"
					if seen[disp] then return end
				end
				seen[disp] = key
				if info.path then
					by_path[info.path] = true
				end
				info.listed = true -- opens at its line, not at a search hit (M._jump_of)
				local t = tiers[tier or (info.missing and 3 or (info.fly and not info.path) and 3 or 1)]
				t[#t + 1] = file_row(disp, info)
			end
			-- One web page: its cached text under the provider's dir (the frozen copy
			-- or, for the on-demand sets, the data_root one).
			local function add_page(provider, title, url)
				local cf, frag = M._web_cf(url)
				local pdir = resolve_docs(provider) or (frozen_root .. "/" .. provider)
				if not cf then
					add(string.format("%s  [%s]  (not downloaded)", title, provider), { missing = true, provider = provider, url = url, title = title })
					return
				end
				add(string.format("%s  [%s]", title, provider),
					{ path = cf, webcache = true, provider = provider, title = title, lnum = 1, col = 1, text = "", pdir = pdir, url = url, frag = frag })
			end
			local function add_set(dir)
				local provider = vim.fs.basename(dir)
				local tsvs = vim.fn.globpath(dir, "*.tsv", false, true)
				-- index.tsv first: its title wins when a page is in two files.
				table.sort(tsvs, function(a, b)
					local ia, ib = vim.fs.basename(a) == "index.tsv", vim.fs.basename(b) == "index.tsv"
					if ia ~= ib then return ia end
					return a < b
				end)
				for _, idx in ipairs(tsvs) do
					if vim.fs.basename(idx) ~= "symbols.tsv" then
						for _, ln in ipairs(vim.fn.readfile(idx)) do
							local f = vim.split(ln, "\t", { plain = true })
							if #f >= 2 and f[#f]:match("^https?://") then
								add_page(provider, vim.trim(f[#f - 1]), f[#f])
							end
						end
					end
				end
				for _, x in ipairs((M._set_extras or {})[provider] or {}) do
					add_page(provider, x.title, x.url)
				end
				for sha, meta in pairs(build_sha_title_map()) do
					if meta.provider == provider then
						local cf = resolve_docs(".webcache/" .. sha .. ".txt")
						if cf then
							add(string.format("%s  [%s]", meta.title, provider),
								{ path = cf, webcache = true, provider = provider, title = meta.title, lnum = 1, col = 1, text = "", pdir = dir })
						end
					end
				end
			end
			-- One file-backed tree: every file under `root`, labelled `name`;
			-- the file name first (what a reader types), then where it lives.
			local function add_dir(root, name, code_docs)
				-- one page published twice (OpenGL's gl4/X.xml and gl4/html/X.xhtml):
				-- the source copy only
				local files, xml = list_files(root), {}
				for _, rel in ipairs(files) do
					local stem = rel:match("([^/]+)%.xml$")
					if stem then
						xml[stem] = true
					end
				end
				for _, rel in ipairs(files) do
					local xstem = rel:match("([^/]+)%.xhtml$")
					if xstem and xml[xstem] then
						goto next_file
					end
					local src = not code_docs and is_source(rel)
					if not src or code_ok then
						local base = rel:match("([^/]+)$")
						-- a Markdown page by its title (front matter `title:` or its
						-- first heading): `fentry` finds docs/program-type/fentry.md
						-- titled "Program type BPF_PROG_TYPE_TRACING"... and its name
						-- (an extensionless README / NEWS written in Markdown too:
						-- custom_mutators/autotokens/README is "# Autotokens")
						local title = (rel:match("%.md$") or (base and base:match("^[%u][%u_]+$")))
							and M._md_title(root .. "/" .. rel)
						-- an mdBook page: its SUMMARY.md title and the book's name
						local mbook, mtitle = nil, nil
						if M._mdbook_label then
							mbook, mtitle = M._mdbook_label(root, rel)
						end
						title = mtitle or title
						if not title and rel:match("%.txt$") then
							-- a text file with no heading (an ASCII-art logo): named by
							-- its path, "unicorn1 logo", never by the bare file name alone
							title = base:gsub("%.txt$", ""):gsub("[-_]+", " ")
						end
						-- the file name first (`frida` -> frida.md, before the example
						-- READMEs whose titles merely contain Frida), then the title
						local lead = title and (base .. "  " .. title) or base
						add(string.format("%s  [%s] %s", lead, mbook or name, rel), { path = root .. "/" .. rel, webcache = false, lnum = 1, col = 1, text = "" },
							src and 4 or 1)
					end
					::next_file::
				end
			end
			-- One downloaded version of a provider. A built site is listed by page
			-- title (and, when it is the set being read, by symbol).
			local function add_version(v, with_symbols)
				local name = v.prov .. " " .. v.ver
				local site = v.dir .. "/site"
				local code_docs = (M._code_doc_sets or {})[v.prov] or false
				if vim.fn.filereadable(site .. "/index.tsv") == 1 then
					local idx, count = {}, {}
					for _, ln in ipairs(vim.fn.readfile(site .. "/index.tsv")) do
						local _, title, rel = ln:match("^([^\t]*)\t([^\t]*)\t(.+)$")
						if rel then
							idx[#idx + 1] = { title, rel }
							count[title] = (count[title] or 0) + 1
						end
					end
					for _, it in ipairs(idx) do
						local title, rel = it[1], it[2]
						if count[title] > 3 then
							-- one title on many pages (the kernel index's 3,950 "The
							-- Linux Kernel" rows): the page's own first heading
							local fh = io.open(site .. "/" .. rel)
							local first = fh and fh:read("*l")
							if fh then fh:close() end
							first = first and vim.trim((first:gsub("^#+%s*", ""):gsub("`", "")))
							if first and first ~= "" then
								title = first
							end
						end
						do
							add(string.format("%s  [%s] %s", title, name, rel),
								{ path = site .. "/" .. rel, webcache = false, lnum = 1, col = 1, text = "" })
						end
					end
					-- (no symbol rows: :DocsSymbol lists the names; here they pushed
					-- "QEMU Monitor" to row 14 for `monitor`, QOM's page below QOM* names)
					if with_symbols and M._file_symbol_rows and vim.fn.filereadable(site .. "/symbols.tsv") == 1 then
						for _, ln in ipairs(vim.fn.readfile(site .. "/symbols.tsv")) do
							local sym, kind, rel, lnum = ln:match("^([^\t]+)\t([^\t]*)\t([^\t]+)\t(%d+)$")
							if sym and kind ~= "std:label" and kind ~= "c:functionParam" then
								add(string.format("%s  (%s)  [%s] %s", sym, kind, name, rel),
									{ path = site .. "/" .. rel, webcache = false, lnum = tonumber(lnum), col = 1, text = sym }, 2)
							end
						end
					end
					for _, rel in ipairs(extras_of(v.prov, v.dir)) do
						local xdir = v.dir .. "/" .. rel
						if vim.fn.filereadable(xdir .. "/index.tsv") == 1 then
							-- a generated reference (api/): its pages by title, and
							-- its symbols when it is the set being read
							for _, ln in ipairs(vim.fn.readfile(xdir .. "/index.tsv")) do
								local _, title, xrel = ln:match("^([^\t]*)\t([^\t]*)\t(.+)$")
								if xrel then
									title = title:gsub("  %(.*$", "")
									add(string.format("%s  [%s] %s/%s", title, name, rel, xrel),
										{ path = xdir .. "/" .. xrel, webcache = false, lnum = 1, col = 1, text = "" })
								end
							end
						elseif vim.fn.isdirectory(xdir) == 1 then
							for _, f in ipairs(list_files(v.dir .. "/" .. rel)) do
								add(string.format("%s  [%s] %s/%s", f:match("([^/]+)$"), name, rel, f),
									{ path = v.dir .. "/" .. rel .. "/" .. f, webcache = false, lnum = 1, col = 1, text = "" })
							end
						end
					end
				else
					add_dir(v.dir, name, code_docs)
				end
			end
			-- The pre-rendered man pages (data/man/index.tsv), under `under`
			-- (a tree, a section, a page) or all: "name(section) — NAME line".
			local function add_man(under)
				local idx = data_root .. "/man/index.tsv"
				if vim.fn.filereadable(idx) ~= 1 then
					return false
				end
				-- One row per page: alias pages (epoll_pwait.2 repeats epoll_wait.2:
				-- same tree, section and NAME line) are listed once, under the name
				-- the NAME line gives first, with the other names after it.
				local rows, canon, aliases = {}, {}, {}
				local function in_under(p)
					return not under or p:sub(1, #under) == under
				end
				for _, ln in ipairs(M._man_index_lines(idx)) do
					-- tree, section, name, NAME line, path [, "page" | "alias"]
					local tree, sec, name, nameline, rel, what = ln:match("^([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]+)\t?(.*)$")
					-- (an alias by its own section, not by where its page lives:
					-- FD_SET(3) is select.2's; sigset_t(3type) system_data_types.7's)
					if rel and what == "alias" and (in_under(data_root .. "/man/" .. rel)
							or in_under(data_root .. "/man/" .. tree .. "/man" .. sec:sub(1, 1) .. "/")
								and not (under and under:match("%.txt$"))) then
						-- an alias (clone3 is documented on clone(2)): its own row,
						-- opening the real page
						local rname, rsec = rel:match("([^/]+)%.(%d%w*)%.txt$")
						aliases[#aliases + 1] = { tree = tree, sec = sec, name = name, path = data_root .. "/man/" .. rel,
							real = (rname or "?") .. "(" .. (rsec or sec) .. ")" }
					end
					local path = rel and what ~= "alias" and (data_root .. "/man/" .. rel)
					if path and (not under or path:sub(1, #under) == under) then
						-- named by its own file (dlopen.3.txt -> dlopen(3)), not by
						-- the first name of its NAME line
						local fname, fsec = rel:match("([^/]+)%.(%d%w*)%.txt$")
						name, sec = fname or name, fsec or sec
						local r = { tree = tree, sec = sec, name = name, nameline = nameline, path = path }
						rows[#rows + 1] = r
						-- (folded into a sibling only when its NAME line lists it:
						-- epoll_pwait.2 repeats epoll_wait.2; clang-23.1, whose NAME
						-- line says "clang", is a page of its own)
						local listed = false
						for n in ((nameline:match("^(.-)%s+[%-\u{2014}]%s") or nameline)):gmatch("[^,%s]+") do
							listed = listed or n == name
						end
						if nameline ~= "" and listed then
							local key = tree .. "\t" .. sec .. "\t" .. nameline
							local first = nameline:match("^([^,%s]+)")
							if not canon[key] or name == first then
								canon[key] = r
							end
						end
						r.listed = listed
					end
				end
				for _, r in ipairs(rows) do
					local key = r.tree .. "\t" .. r.sec .. "\t" .. r.nameline
					if r.nameline == "" or not r.listed or canon[key] == r then
						local title = r.name .. "(" .. r.sec .. ")"
						local names, desc = r.nameline:match("^(.-)%s+%-%s+(.*)$")
						if not names then
							names, desc = r.nameline:match("^(.-)%s+\u{2014}%s+(.*)$")
						end
						local others = {}
						for n in (names or ""):gmatch("[^,%s]+") do
							if n ~= r.name then
								others[#others + 1] = n
							end
						end
						add(string.format("%s%s%s  [man %s] %s.%s", title,
							(desc and desc ~= "") and (" \u{2014} " .. desc) or "",
							#others > 0 and ("  (also " .. table.concat(others, ", ") .. ")") or "", r.tree, r.name, r.sec),
							{ path = r.path, man = true, title = title, lnum = 1, col = 1, text = "" })
					end
				end
				for _, a in ipairs(aliases) do
					local title = a.name .. "(" .. a.sec .. ")"
					if title ~= a.real then
						add(string.format("%s \u{2192} %s  [man %s] %s.%s", title, a.real, a.tree, a.name, a.sec),
							{ path = a.path, man = true, title = a.real, lnum = 1, col = 1, text = "" }, 2)
					end
				end
				return true
			end
			local function add_scope(sc, sc_paths)
				if sc:match("^rendered:") then
					for _, m in pairs(M._rendered()) do
						if m.set == sc:sub(10) and vim.uv.fs_stat(m.path) then
							add(string.format("%s  [%s]", m.title, m.set), { path = m.path, webcache = true, title = m.title, lnum = 1, col = 1, text = "" })
						end
					end
					return
				end
				if sc:match("^fly:") then
					-- an on-the-fly set: every row of its index, rendered or not
					for _, r in pairs(M._fly_set_rows(sc:sub(5))) do
						local cf = M._render_cache(r.key)
						local lab = string.format("%s  [%s]", r.label, r.set)
						if vim.fn.filereadable(cf) == 1 then
							add(lab, { path = cf, webcache = true, title = r.title, lnum = 1, col = 1, text = "", man = r.ft == "man" or nil })
						else
							add(lab .. "  (not rendered yet)", { fly = true, title = r.title, key = r.key, ft = r.ft, cmd = r.cmd, set = r.set, fly_set = r.set }, 3)
						end
					end
					return
				end
				local sprov, sver = scope_prov_ver(sc)
				if sprov == "man" then
					return add_man(sc)
				end
				local vdir = sprov and (data_root .. "/" .. sprov .. "/" .. sver)
				if sc and vim.fn.filereadable(sc .. "/index.tsv") == 1 and not sc:find("/site$") and not sc:find("/site/") then
					add_set(sc) -- a web book: its own pages, in index order (ns-3's API sets live under data_root too)
				elseif sprov == "std" then
					add_dir(vdir, "std " .. sver)
				elseif vdir and vim.fn.isdirectory(vdir .. "/site") == 1 and sc:sub(1, #vdir + 5) ~= vdir .. "/site" then
					-- the raw tree of a version that also has a built site
					for name, t in vim.fs.dir(vdir) do
						if t == "directory" and name ~= "site" and name:sub(1, 1) ~= "." then
							add_dir(vdir .. "/" .. name, sprov .. " " .. sver .. " " .. name, (M._code_doc_sets or {})[sprov])
						end
					end
				elseif sprov then
					for _, v in ipairs(downloaded_versions(sprov, sver)) do
						add_version(v, true)
					end
				else
					-- A chapter book: grep_search_paths already resolved its root.
					add_dir(sc_paths[1], vim.fs.basename(sc_paths[1]))
				end
			end
			if type(scope) == "table" then
				for _, sc in ipairs(scope) do
					add_scope(sc, (grep_search_paths(sc)))
				end
			elseif scope then
				add_scope(scope, paths)
			else
				-- Whole library: every frozen web page by title, every chapter book and
				-- mdBook, and every provider downloaded into the volatile cache.
				for _, idxfile in ipairs(vim.fn.globpath(frozen_root, "*/index.tsv", false, true)) do
					add_set(vim.fs.dirname(idxfile))
				end
				for _, d in ipairs(vim.fn.glob(frozen_root .. "/books/*/*", false, true)) do
					if vim.fn.isdirectory(d) == 1 then add_dir(d, vim.fs.basename(d)) end
				end
				for _, d in ipairs(vim.fn.glob(frozen_root .. "/rust/*/src", false, true)) do
					add_dir(d, vim.fs.basename(vim.fs.dirname(d)))
				end
				-- the newest version of each provider; every version of the sets
				-- whose versions are read side by side (python 3.13 struct),
				-- labelled by version (all kernel versions would add 450,000 rows)
				for _, v in ipairs(M._list_versions()) do
					-- (the rendered man pages are listed by name below: add_man)
					if v.prov ~= "man" then
						add_version(v, false)
					end
				end
				-- Pages rendered on the fly (man, pydoc, OCaml, crates, ...): every
				-- row of each provider's own index, the rendered ones by their cache
				-- file, then any rendered page no index names (Hoogle results,
				-- crate overview sections, a man page reached by gd). One page
				-- reached under several keys is listed once.
				M._fly_refresh()
				local rendered = M._rendered()
				-- pre-rendered man pages replace the man / binutils index rows
				-- (one row per page, not one per cache key)
				local have_man = add_man(nil)
				for _, r in ipairs(M._fly_all()) do
					local cf = M._render_cache(r.key)
					local lab = string.format("%s  [%s]", r.label, r.set)
					if have_man and (r.set:match("^man %d") or r.set == "binutils") then
						by_path[cf] = true
					elseif vim.fn.filereadable(cf) == 1 then
						if not by_path[cf] then
							add(lab, { path = cf, webcache = true, title = r.title, lnum = 1, col = 1, text = "", man = r.ft == "man" or nil }, 2)
						end
					else
						add(lab .. "  (not rendered yet)", { fly = true, title = r.title, key = r.key, ft = r.ft, cmd = r.cmd, set = r.set, fly_set = r.set }, 3)
					end
				end
				for _, m in pairs(rendered) do
					if not by_path[m.path] and not (have_man and m.ft == "man") and vim.fn.filereadable(m.path) == 1 then
						add(string.format("%s  [%s]", m.title, m.set ~= "" and m.set or "rendered"),
							{ path = m.path, webcache = true, title = m.title, lnum = 1, col = 1, text = "", man = m.ft == "man" or nil }, 2)
					end
				end
			end
			local rows = {}
			for _, t in ipairs(tiers) do
				vim.list_extend(rows, t)
			end
			return rows, label
		end

		-- The whole-library list is ~160,000 rows and takes seconds to walk, so
		-- it is cached on disk (one file with source rows, one without) and
		-- streamed to fzf with `cat`; the cache is keyed by the mtimes of what it
		-- lists, and a stale cache is shown at once while a headless nvim
		-- rebuilds it in the background.
		local FILE_CACHE_DIR = vim.fn.stdpath("cache") .. "/docs-files"
		-- :DocsSymbol <set> and :DocsFile: the list is a file of rows, and every
		-- keystroke ranks it in docs_grep_fmt.py (list mode: rank_list, the one
		-- rule the tests call too): a name equal to what was typed first, then
		-- its short form (the last component, bash for bash(1), docker exec for
		-- docker container exec), then names that start with it, then the rest,
		-- the list's own order (shortest name first) breaking ties. fzf alone
		-- could not: it ranks without knowing which row IS the name typed.
		-- The rows a list picker shows for `query`, ranked as the picker ranks
		-- them: kind "sym" (:DocsSymbol <set>, set nil = all) or "file"
		-- (:DocsFile <set>). The one entry point for the tests and for
		-- docs_verify_all.py; returns a list of rows (tab-separated fields).
		-- rows already in hand (a harness's captured list) -> the list
		-- pickers' ranking for `query`; nil when they are not symbol / file
		-- rows (menus: fzf ranks those)
		M._rank_rows = function(rows, query)
			local tmp = vim.fn.tempname()
			vim.fn.writefile(rows, tmp)
			local res = vim.system({ "python3", "-I", "-W", "ignore", "-c",
				"import sys; sys.path.insert(0, sys.argv[1]); import docs_grep_fmt as f; "
				.. "rows = open(sys.argv[2], encoding='utf-8', errors='replace').read().split('\\n'); "
				.. "rows = [r for r in rows if r]; r = f.rank_rows_auto(rows, sys.argv[3]); "
				.. "sys.stdout.write('NOTLIST' if r is None else ''.join(x + '\\n' for x in r))",
				vim.fs.dirname(GREP_FMT), tmp, query }, { text = true }):wait()
			os.remove(tmp)
			if (res.stdout or "") == "NOTLIST" then
				return nil
			end
			return vim.split(res.stdout or "", "\n", { trimempty = true })
		end
		M._ranked_rows = function(kind, set, query)
			local got
			M._list_capture = function(file, k) got = { file = file, kind = k } end
			local ok = pcall(function()
				if kind == "sym" then
					M.symbols(set)
				else
					docs_file(set and M._set_scope_arg(set) or nil, set == nil)
				end
			end)
			M._list_capture = nil
			if not (ok and got) then
				return {}
			end
			local res = vim.system({ "python3", "-I", "-W", "ignore", GREP_FMT, "list", got.file, got.kind, query or "" },
				{ text = true }):wait()
			return vim.split(res.stdout or "", "\n", { trimempty = true })
		end
		M._list_live = function(entries, kind, opts)
			local file = type(entries) == "string" and entries:match("^cat '(.*)'$")
			if not file then
				local rows = type(entries) == "table" and entries or {}
				local key = vim.fn.sha256(#rows .. ";" .. table.concat(rows, "\n", 1, math.min(#rows, 50))
					.. ";" .. table.concat(rows, "\n", math.max(1, #rows - 50), #rows))
				file = FILE_CACHE_DIR .. "/list-" .. key:sub(1, 20) .. ".tsv"
				if not vim.uv.fs_stat(file) then
					vim.fn.mkdir(FILE_CACHE_DIR, "p")
					pcall(vim.fn.writefile, rows, file .. ".tmp" .. vim.uv.os_getpid())
					vim.uv.fs_rename(file .. ".tmp" .. vim.uv.os_getpid(), file) -- (a writer's own temp file: two nvims may build it at once)
				end
			end
			if M._list_capture then
				return M._list_capture(file, kind, opts)
			end
			M._last_list = { file = file, kind = kind }
			if #vim.api.nvim_list_uis() == 0 then
				-- (headless, as the task harnesses run it: the plain list; they
				-- rank it with docs_grep_fmt.rank_list themselves)
				return docs_fzf_exec("cat " .. shq(file), opts)
			end
			local fo = opts.fzf_opts or {}
			return fzf().fzf_live("python3 -I -W ignore " .. shq(GREP_FMT) .. " list " .. shq(file) .. " " .. kind
				.. " <query> 2>/dev/null", M._fit_prompt({
				prompt = opts.prompt,
				query = opts.query,
				-- (an empty query lists everything - a set's pages to browse -
				-- except the whole library's 260,000 rows: those wait for a key)
				exec_empty_query = (vim.uv.fs_stat(file) or { size = 0 }).size < 8 * 1024 * 1024,
				file_icons = false,
				git_icons = false,
				previewer = opts.previewer,
				winopts = vim.tbl_deep_extend("keep", opts.winopts or {}, M._docs_winopts),
				fzf_opts = {
					["--no-multi"] = true, ["--ansi"] = true, ["--no-sort"] = true, ["--delimiter"] = "\t",
					["--with-nth"] = kind == "sym" and "1,2" or (fo["--with-nth"] or "1"), ["--tabstop"] = "1",
					["--header"] = fo["--header"] or "ctrl-g: back",
				},
				actions = M._stack_actions(opts.actions or {}),
			}))
		end
		local function file_cache_stamp()
			local parts = {}
			local function st(p)
				local s = vim.uv.fs_stat(p)
				parts[#parts + 1] = s and (s.mtime.sec .. "." .. s.size) or "-"
			end
			for _, f in ipairs(vim.fn.globpath(frozen_root, "*/*.tsv", false, true)) do
				st(f)
			end
			for _, d in ipairs(vim.fn.glob(frozen_root .. "/books/*/*", false, true)) do
				st(d)
			end
			st(frozen_root .. "/rust")
			for n, t in vim.fs.dir(data_root) do
				if t == "directory" then
					st(data_root .. "/" .. n)
					if n:sub(1, 1) ~= "." then
						for v, vt in vim.fs.dir(data_root .. "/" .. n) do
							if vt == "directory" then
								st(data_root .. "/" .. n .. "/" .. v)
								st(data_root .. "/" .. n .. "/" .. v .. "/site/index.tsv")
							end
						end
					end
				end
			end
			if vim.fn.isdirectory(M._fly_dir) == 1 then
				for n in vim.fs.dir(M._fly_dir) do
					st(M._fly_dir .. "/" .. n)
				end
			end
			st(data_root .. "/.webcache/rendered.tsv")
			st(data_root .. "/.webcache/local/rendered.tsv")
			return vim.fn.sha256("rows-v31;" .. table.concat(parts, ";"))
		end
		local function file_cache_paths()
			return FILE_CACHE_DIR .. "/all-docs.tsv", FILE_CACHE_DIR .. "/all-source.tsv", FILE_CACHE_DIR .. "/stamp"
		end
		M._file_cache_build = function()
			vim.fn.mkdir(FILE_CACHE_DIR, "p")
			local docs_f, src_f, stamp_f = file_cache_paths()
			local stamp = file_cache_stamp()
			local saved = file_state.source
			local rows = file_rows(nil, true)
			file_state.source = saved
			local docs_rows = {}
			for _, r in ipairs(rows) do
				-- a source row is a file row (kind f) of a source file
				local path = r:match("^[^\t]*\tf\t([^\t]*)")
				if not (path and is_source(path)) then
					docs_rows[#docs_rows + 1] = r
				end
			end
			vim.fn.writefile(docs_rows, docs_f .. ".tmp")
			vim.fn.writefile(rows, src_f .. ".tmp")
			vim.uv.fs_rename(docs_f .. ".tmp", docs_f)
			vim.uv.fs_rename(src_f .. ".tmp", src_f)
			vim.fn.writefile({ stamp }, stamp_f)
			-- the per-set lists of the big built sites, so :DocsFile <set> opens at once
			for _, v in ipairs(M._list_versions()) do
				if vim.fn.isdirectory(v.dir .. "/site") == 1 then
					pcall(M._scope_file_cache, v.dir .. "/site", false, true)
				end
			end
			return #docs_rows, #rows
		end
		local file_cache_job
		local function file_cache_refresh_bg()
			if file_cache_job then
				return
			end
			local script = tools_src .. "/docs_file_cache.lua"
			file_cache_job = vim.system({ vim.v.progpath, "--headless", "-l", script }, { text = true }, function()
				file_cache_job = nil
			end)
		end
		-- The cache file to stream, building it now if there is none.
		local function file_cache(with_source)
			local docs_f, src_f, stamp_f = file_cache_paths()
			local f = with_source and src_f or docs_f
			if vim.fn.filereadable(f) ~= 1 then
				M.notify("Docs: indexing the library for :DocsFile (once; later opens are instant)...", vim.log.levels.INFO)
				M._file_cache_build()
			else
				local ok, old = pcall(vim.fn.readfile, stamp_f)
				if not (ok and old[1] == file_cache_stamp()) then
					file_cache_refresh_bg() -- shown as it is; the next open has the new list
				end
			end
			return f
		end

		-- fzf options for a list of names: whole-substring matching (no
		-- scattered-letter fuzzy matches across long paths), the earliest match
		-- (the title / file name, which come first) and the shorter row first,
		-- then list order (documents before pages not downloaded, before source).
		local LIST_FZF = { ["--tiebreak"] = "begin,chunk,length,index", ["--no-multi"] = true }
		-- :DocsSymbol: match the name only; ties go to list order (shortest name first)
		local SYMBOL_FZF = {
			-- (a row is "name<TAB>  (kind)  [set] page<TAB>hidden fields": field
			-- 1 is the name (matched), 1-2 what is shown)
			["--exact"] = true, ["--no-multi"] = true, ["--delimiter"] = "\t", ["--with-nth"] = "1,2",
			-- (ties: list order alone, shortest name first. "begin" put the
			-- shallower path where the text merely starts earlier first:
			-- libafl::inputs::BytesInputConverter's 70 members above
			-- libafl::inputs::bytes::BytesInput)
			["--nth"] = "1,2", ["--tiebreak"] = "index", ["--tabstop"] = "1",
		}
		M._SYMBOL_FZF = SYMBOL_FZF

		docs_file = function(scope_arg, all, keep)
			M.root_picker = M.root_picker or M.open
			if type(scope_arg) == "string" and not scope_arg:find("[/:]") then
				-- a set's name ("linux", "nasm"), as :DocsFile takes it, not a directory
				local sc = M._set_scope_arg(scope_arg)
				if not sc then
					return M._unknown_set(scope_arg)
				end
				scope_arg = sc
			end
			if not keep then
				file_state.source = false -- each new :DocsFile starts without source files
			end
			local scope = scope_arg
			if scope == nil and not all then
				scope = vim.b.docs_dir
			end
			local function toggle_source()
				file_state.source = not file_state.source
				vim.schedule(function() docs_file(scope_arg, all, true) end)
			end
			local opts = {
				previewer = grep_previewer_spec(),
				fzf_opts = vim.tbl_extend("force", LIST_FZF, {
					["--delimiter"] = "\t", ["--with-nth"] = "1",
					["--header"] = "ctrl-s " .. (file_state.source and "hide" or "show") .. " source files | ctrl-g back",
				}),
				actions = { ["default"] = open_entry, ["ctrl-s"] = toggle_source },
			}
			E.set_last_picker(function() docs_file(scope_arg, all) end)
			if not scope then
				if vim.fn.isdirectory(frozen_root) ~= 1 and vim.fn.isdirectory(data_root) ~= 1 then
					return M.notify("Docs: nothing to search (is Resources/docs present?)", vim.log.levels.WARN)
				end
				opts.prompt = "Docs files (all" .. (file_state.source and ", +source" or "") .. ")> "
				return M._list_live("cat " .. shq(file_cache(file_state.source)), "file", opts)
			end
			local scopes = type(scope) == "table" and scope or { scope }
			local lab = vim.fs.basename(scopes[1]:gsub("/site$", ""))
			local glab = type(scope) == "table" and M._scope_label[scope]
			opts.prompt = "Docs files (" .. (glab or (#scopes > 1 and table.concat(vim.tbl_map(vim.fs.basename, scopes), " + ") or lab))
				.. (file_state.source and ", +source" or "") .. ")> "
			local cachef, rows, label = M._scope_file_cache(scope, file_state.source)
			if cachef then
				return M._list_live("cat " .. shq(cachef), "file", opts)
			end
			if #rows == 0 then
				return M.notify("Docs: nothing to list here", vim.log.levels.WARN)
			end
			opts.prompt = "Docs files (" .. (glab or label or "all") .. (file_state.source and ", +source" or "") .. ")> "
			M._list_live(rows, "file", opts)
		end
		-- A big set (the kernel: 26,000 rows, 0.7 s to build) is cached on disk
		-- per scope, keyed by the mtimes of what it lists (and prebuilt for the
		-- newest version of every built site by docs_file_cache.lua).
		-- -> (cache file) when cached, else (nil, rows, label)
		M._scope_file_cache = function(scope, source, build_only)
			local scopes = type(scope) == "table" and scope or { scope }
			local parts = { "scope-v25", tostring(source) }
			for _, sc in ipairs(scopes) do
				parts[#parts + 1] = sc
				if sc:match("^fly:") then
					-- an on-the-fly set: its index and the pages rendered from it
					for _, f in ipairs({ M._fly_dir .. "/" .. sc:sub(5) .. ".tsv", data_root .. "/.webcache/rendered.tsv",
						data_root .. "/.webcache/local/rendered.tsv" }) do
						local st = vim.uv.fs_stat(f)
						parts[#parts + 1] = st and (st.mtime.sec .. "." .. st.mtime.nsec .. "." .. st.size) or "-"
					end
				end
				local vdir = sc:gsub("/site$", "")
				for _, f in ipairs({ sc, sc .. "/index.tsv", sc .. "/symbols.tsv", vdir, vdir .. "/api/index.tsv", vdir .. "/api/symbols.tsv" }) do
					local st = vim.uv.fs_stat(f)
					parts[#parts + 1] = st and (st.mtime.sec .. "." .. st.size) or "-"
				end
			end
			local key = vim.fn.sha256(table.concat(parts, ";")):sub(1, 20)
			local cachef = FILE_CACHE_DIR .. "/scope-" .. key .. ".tsv"
			if vim.uv.fs_stat(cachef) then
				return cachef
			end
			local rows, label = file_rows(scope, source)
			-- (every scope: a 1,000-row list - qemu's, gdb-python's - can take
			-- 2 s to build from its pages' titles)
			if #rows > 0 then
				vim.fn.mkdir(FILE_CACHE_DIR, "p")
				pcall(vim.fn.writefile, rows, cachef .. ".tmp" .. vim.uv.os_getpid())
				vim.uv.fs_rename(cachef .. ".tmp" .. vim.uv.os_getpid(), cachef) -- (a writer's own temp file: two nvims may build it at once)
				if build_only then
					return cachef
				end
			end
			return nil, rows, label
		end
		M._file_rows = file_rows
		M._file_entries = function(scope)
			-- For the search audit and tests: the entries docs_file would list for
			-- `scope` (display text) and what each opens.
			local rows = file_rows(scope, file_state.source)
			local entries, map = {}, {}
			for i, r in ipairs(rows) do
				local disp = r:match("^[^\t]*")
				entries[i] = disp
				map[disp] = grep_row(r)
			end
			return entries, map
		end

		-- :DocsSymbol [set]: every documented name (function, class, macro,
		-- command-line option, ...) of the built sites, straight from each
		-- site's own symbol inventory, opening at the line that documents it.
		-- The list is exactly what the project's own index page lists, so "is
		-- this API in the docs at all" has a definite answer.
		-- The global symbol list (~190,000 rows, 5 s to read and hash) is cached
		-- on disk like the file list, keyed by the symbol indexes' mtimes.
		local function symbol_cache_stamp()
			local parts = {}
			local files = vim.fn.globpath(frozen_root, "*/symbols.tsv", false, true)
			vim.list_extend(files, vim.fn.globpath(data_root, "*/*/site/symbols.tsv", false, true))
			for _, d in ipairs({ frozen_root .. "/.webcache", data_root .. "/.webcache", data_root .. "/.webcache/local/symbols.tsv" }) do
				files[#files + 1] = d
			end
			for n, t in vim.fs.dir(data_root) do
				if t == "directory" and n:sub(1, 1) ~= "." then
					files[#files + 1] = data_root .. "/" .. n
				end
			end
			for _, f in ipairs(files) do
				local st = vim.uv.fs_stat(f)
				parts[#parts + 1] = f .. (st and (st.mtime.sec .. "." .. st.size) or "-")
			end
			return vim.fn.sha256("rows-v31;" .. table.concat(parts, ";"))
		end
		M._symbol_cache_build = function()
			vim.fn.mkdir(FILE_CACHE_DIR, "p")
			local stamp = symbol_cache_stamp()
			local rows = M._symbol_rows("")
			local f = FILE_CACHE_DIR .. "/symbols.tsv"
			vim.fn.writefile(rows, f .. ".tmp")
			vim.uv.fs_rename(f .. ".tmp", f)
			vim.fn.writefile({ stamp }, FILE_CACHE_DIR .. "/symbols.stamp")
			return #rows
		end

		M.symbols = function(set, _build)
			M.root_picker = M.root_picker or M.open
			-- Which indexes: the set named (any name :DocsGrep accepts: angr ->
			-- angr-docs, binja -> both binja sets), else the set being read, else all.
			local want_site, want_frozen = nil, nil -- nil = every one
			local label = "all"
			local scopes = (set and set ~= "") and M._set_scopes(set) or nil
			local page_label
			if not scopes and not (set and set ~= "") and vim.b.docs_dir then
				scopes = { vim.b.docs_dir }
				-- a page of a versioned provider (bcc/v0.37.0, libafl/0.16.1/src):
				-- that provider's set at the page's version, with its companions
				-- (libafl-api), named "<prov> <ver>" - not by the directory
				local p, v = scope_prov_ver(vim.b.docs_dir)
				local all = p and M._set_scopes(p)
				if all then
					scopes = {}
					for _, sc in ipairs(all) do
						local sp = scope_prov_ver(sc)
						scopes[#scopes + 1] = (sp == p) and (data_root .. "/" .. p .. "/" .. v) or sc
					end
					page_label = p .. " " .. v
				elseif p then
					scopes = { data_root .. "/" .. p .. "/" .. v }
					page_label = p .. " " .. v
				end
			end
			local want_books
			if scopes then
				want_site, want_frozen, want_books = {}, {}, {}
				for _, sc in ipairs(scopes) do
					if sc:find("/books/", 1, true) then
						want_books[#want_books + 1] = sc
					end
					local p, v = scope_prov_ver(sc)
					if p then
						want_site[#want_site + 1] = { p, v, sc }
					end
					local fset = sc:match("^" .. vim.pesc(frozen_root) .. "/([^/]+)$")
					if fset then
						want_frozen[fset] = true
					end
				end
				label = set and set ~= "" and set or page_label or (vim.fs.basename(scopes[1]))
			end
			-- a set whose names are a live search of its own index files
			-- (pydoc: half a million names of every installed package)
			local live_paths = scopes and not _build and M._fly_symbol_paths and M._fly_symbol_paths(scopes)
			if live_paths then
				return M._symbols_live(nil, live_paths, label, function() M.symbols(set) end)
			end
			if want_site == nil and not _build and not M._symbols_fzf_all then
				-- every index of the library (600,000 names): a live search of the
				-- index files, ranked by the formatter (exact name, then names
				-- starting with it, shortest first) - fzf over all the rows took
				-- over a second per keystroke
				return M._symbols_live()
			end
			if want_site == nil and not _build then
				local f = FILE_CACHE_DIR .. "/symbols.tsv"
				if vim.fn.filereadable(f) ~= 1 then
					M.notify("Docs: indexing every symbol for :DocsSymbol (once; later opens are instant)...", vim.log.levels.INFO)
					M._symbol_cache_build()
				else
					local ok, old = pcall(vim.fn.readfile, FILE_CACHE_DIR .. "/symbols.stamp")
					if not (ok and old[1] == symbol_cache_stamp()) then
						file_cache_refresh_bg()
					end
				end
				E.set_last_picker(function() M.symbols(set) end)
				return M._list_live("cat " .. shq(f), "sym", {
					prompt = "Docs symbols (all)> ",
					previewer = grep_previewer_spec(),
					fzf_opts = SYMBOL_FZF,
					actions = { ["default"] = open_entry },
				})
			end
			-- a big set's list (qemu 3,800 rows, linux 200,000) is cached on
			-- disk, keyed by the mtimes of the indexes it reads
			local symcache
			if scopes and not _build then
				local parts = { "sym-v13", label, tostring(grep_state.translations) }
				for _, sc in ipairs(scopes) do
					if sc:match("^fly:") then
						-- an on-the-fly set changes as its pages are rendered
						for _, f in ipairs({ M._fly_symbol_index and M._fly_symbol_index(sc:sub(5)) or "-",
							M._fly_dir .. "/" .. sc:sub(5) .. ".tsv" }) do
							local st = vim.uv.fs_stat(f)
							parts[#parts + 1] = f .. (st and (st.mtime.sec .. "." .. st.mtime.nsec .. "." .. st.size) or "-")
						end
					end
					local vdir = sc:gsub("/site$", "")
					for _, f in ipairs({ sc, sc .. "/symbols.tsv", vdir .. "/symbols.tsv", vdir .. "/api/symbols.tsv",
						vdir .. "/site/symbols.tsv", data_root .. "/man/index.tsv" }) do
						local st = vim.uv.fs_stat(f)
						parts[#parts + 1] = f .. (st and (st.mtime.sec .. "." .. st.size) or "-")
					end
				end
				symcache = FILE_CACHE_DIR .. "/sym-" .. vim.fn.sha256(table.concat(parts, ";")):sub(1, 20) .. ".tsv"
				if vim.uv.fs_stat(symcache) then
					E.set_last_picker(function() M.symbols(set) end)
					return M._list_live("cat " .. shq(symcache), "sym", {
						prompt = "Docs symbols (" .. label .. ")> ",
						previewer = grep_previewer_spec(),
						fzf_opts = SYMBOL_FZF,
						actions = { ["default"] = open_entry },
					})
				end
			end
			local rows, n, seen = {}, 0, {}
			local keyed = {}
			-- A row: "name  (kind)  [set] page"; fzf matches the name only
			-- (SYMBOL_FZF --nth=1); rows are listed shortest name first, so `device_add` comes before
			-- `device_add_disk` and `slice` before every `slice::` method.
			local function add(disp, info)
				-- (one entity listed once: QAPI commands came twice, as qapi:command
				-- and as a code heading, at the same page and line)
				local name0 = disp:match("^(.-)  %(") or disp
				local ekey = (info.path or "") .. ":" .. tostring(info.lnum) .. ":" .. name0
				if not seen[ekey] then
					-- (one row per name, page and line: a second definition of a
					-- name on the same page - an overload, gdb.Value.__init__ (val,
					-- type) - is kept, its line shown so the two rows differ)
					if seen[disp] then
						disp = disp .. ":" .. tostring(info.lnum)
					end
					seen[disp] = true
					seen[ekey] = true
					info.listed = true
					-- "name<TAB>  (kind)  [set] page<TAB>kind<TAB>path...": fzf
					-- matches field 1 (the name) with a plain tab delimiter (a
					-- regex delimiter made a 500,000-row list 6x slower)
					local name, rest = disp:match("^(.-)(  %(.*)$")
					name = name or disp
					n = n + 1
					local r = file_row(name, info)
					-- (one name, two rows: the definition before a bare typedef of
					-- it, "typedef struct MachineClass MachineClass;" in typedefs.h)
					-- (and a CMake variable before the environment variable of that name)
					local kr = ((rest or ""):match("^  %(c:type%)") or (rest or ""):match("^  %([%w]+:envvar%)")) and 1 or 0
					keyed[n] = { #name, name, (r:gsub("^[^\t]*", function(f1) return f1 .. "\t" .. (rest or ""):gsub("\t", " ") end, 1)), kr, n,
						info.path, info.lnum }
				end
			end
			local function translation(rel)
				return not grep_state.translations and (("/" .. rel):find("/translations/") ~= nil)
			end
			-- one symbols.tsv whose rows name pages relative to its directory
			local function add_index(symf, name, relpfx)
				local dir = vim.fs.dirname(symf)
				for _, ln in ipairs(vim.fn.readfile(symf)) do
					local sym, kind, rel, lnum = ln:match("^([^\t]+)\t([^\t]*)\t([^\t]+)\t(%d+)$")
					if sym and kind ~= "c:functionParam" and not translation(rel) and not rel:match("^https?://") then
						-- (a page rendered on the fly, beside its index: pydoc's)
						local meta = rel:match("^%x+%.txt$") and dir:match("/%.webcache/local$") and M._rendered()[rel:sub(1, -5)]
						add(string.format("%s  (%s)  [%s] %s%s", sym, kind, name, relpfx or "", meta and meta.title or rel),
							{ path = dir .. "/" .. rel, webcache = meta and true or false, title = meta and meta.title or nil,
								lnum = tonumber(lnum), col = 1, text = sym })
					end
				end
			end
			-- the pre-rendered man pages' names: "epoll_wait  (man 2)  [man system]"
			local function add_man_names(under)
				local idx = data_root .. "/man/index.tsv"
				if vim.fn.filereadable(idx) ~= 1 then
					return
				end
				for _, ln in ipairs(vim.fn.readfile(idx)) do
					local tree, sec, name, _, rel = ln:match("^([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]+)")
					local path = rel and (data_root .. "/man/" .. rel)
					if path and (not under or path:sub(1, #under) == under) then
						add(string.format("%s  (man %s)  [man %s]", name, sec, tree),
							{ path = path, man = true, title = name .. "(" .. sec .. ")", lnum = 1, col = 1, text = name })
					end
				end
			end
			-- a version: its site's index, its api/ reference's, a std document's own
			local function add_site(v)
				for _, symf in ipairs(version_symbol_files(v.prov, v.dir)) do
					add_index(symf, v.prov .. " " .. v.ver, symf:match("/api/symbols%.tsv$") and "api/" or "")
				end
			end
			if want_site == nil then
				-- (newest of each provider, every version of python: M._list_versions)
				for _, v in ipairs(M._list_versions()) do
					add_site(v)
				end
				for _, symf in ipairs(vim.fn.glob(frozen_root .. "/books/*/*/symbols.tsv", false, true)) do
					add_index(symf, vim.fs.basename(vim.fs.dirname(symf)))
				end
				add_man_names(nil)
				-- the names on pages rendered on the fly (pydoc's modules)
				local fsym = M._fly_symbol_index and M._fly_symbol_index(nil)
				if fsym then
					add_index(fsym, "pydoc")
				end
			else
				for _, sc in ipairs(scopes or {}) do
					if sc:match("^fly:") then
						-- an on-the-fly set: the names on its rendered pages
						-- (pydoc: every class, function, method ...), then its
						-- index rows' names
						local fsym = M._fly_symbol_index and M._fly_symbol_index(sc:sub(5))
						if fsym then
							add_index(fsym, sc:sub(5))
						end
						for _, r in pairs(M._fly_set_rows(sc:sub(5))) do
							local nm = (r.label or r.title):match("^(%S+)") or r.title
							local cf = M._render_cache(r.key)
							if vim.fn.filereadable(cf) == 1 then
								add(string.format("%s  (%s)  [%s]", nm, r.ft ~= "" and r.ft or "page", r.set),
									{ path = cf, webcache = true, title = r.title, lnum = 1, col = 1, text = nm, man = r.ft == "man" or nil })
							else
								add(string.format("%s  (%s)  [%s]  (not rendered yet)", nm, r.ft ~= "" and r.ft or "page", r.set),
									{ fly = true, title = r.title, key = r.key, ft = r.ft, cmd = r.cmd, set = r.set, fly_set = r.set })
							end
						end
					end
				end
				for _, b in ipairs(want_books or {}) do
					if vim.fn.filereadable(b .. "/symbols.tsv") == 1 then
						add_index(b .. "/symbols.tsv", vim.fs.basename(b))
					end
				end
				for _, pv in ipairs(want_site) do
					if pv[1] == "man" then
						-- (the scope itself: :DocsSymbol man2 lists section 2 only, not
						-- every section of man/system)
						add_man_names(pv[3] and pv[3]:find("/man/", 1, true) and pv[3] or (data_root .. "/man/" .. pv[2]))
					else
						for _, v in ipairs(downloaded_versions(pv[1], pv[2])) do
							add_site(v)
						end
					end
				end
			end
			-- Frozen sets with an API (rust-std, pwntools, angr, cppreference ...).
			-- Which pages are cached: one directory listing, not a stat per symbol.
			local cached = {}
			for _, root in ipairs({ frozen_root, data_root }) do
				if vim.fn.isdirectory(root .. "/.webcache") == 1 then
					for f in vim.fs.dir(root .. "/.webcache") do
						local sha = f:match("^(%x+)%.txt$")
						if sha and not cached[sha] then
							cached[sha] = root .. "/.webcache/" .. f
						end
					end
				end
			end
			local function web_cf(url)
				local cf = cached[vim.fn.sha256(url)]
				if cf then
					return cf, nil
				end
				local u, frag = url:match("^([^#]+)#(.+)$")
				cf = u and cached[vim.fn.sha256(u)]
				if cf then
					return cf, frag
				end
			end
			for _, symf in ipairs(vim.fn.globpath(frozen_root, "*/symbols.tsv", false, true)) do
				local fset = vim.fs.basename(vim.fs.dirname(symf))
				if want_frozen == nil or want_frozen[fset] then
					local ddir = frozen_root .. "/" .. fset
					for _, ln in ipairs(vim.fn.readfile(symf)) do
						local sym, kind, url, lnum = ln:match("^([^\t]+)\t([^\t]*)\t(%S+)\t(%d+)$")
						if sym then
							local cf, frag = web_cf(url)
							if cf then
								-- the page it is on (operator== is documented on 40 pages)
								local meta = M._sha_meta(cf:match("(%x+)%.txt$"))
								local ptitle = meta and meta.title or ""
								-- a C++ name is also written without an inline namespace or
								-- with an alias (std::views::filter for std::ranges::views::filter):
								-- the forms with one middle component left out are matched too
								local also = {}
								local parts = vim.split(sym, "::", { plain = true })
								if #parts >= 3 then
									for k = 2, #parts - 1 do
										local p2 = vim.list_slice(parts, 1, k - 1)
										vim.list_extend(p2, vim.list_slice(parts, k + 1))
										also[#also + 1] = table.concat(p2, "::")
									end
								end
								-- NASM's __?NASM_VER?__ is also __NASM_VER__ (never written so)
								local inner = sym:match("^__%?([%w_]-)%?__$")
								if inner then
									also[#also + 1] = "__" .. inner .. "__"
								end
								add(string.format("%s  (%s)  [%s] %s%s", sym, kind, fset, ptitle ~= sym and ptitle or "",
									#also > 0 and ("  (also " .. table.concat(also, ", ") .. ")") or ""), {
									path = cf, webcache = true, provider = fset, title = sym, frag = frag,
									lnum = tonumber(lnum), col = 1, text = sym, pdir = ddir,
								})
							end
						end
					end
				end
			end
			if n == 0 then
				return M.notify("Docs: no symbol index for " .. label, vim.log.levels.WARN)
			end
			-- shortest name first; names equal but for case: lowercase first,
			-- so `-b` (typed lowercase, matched case-insensitively) is not
			-- listed after `-B`; a query with the capital matches only `-B`
			-- One name in several headers of a generated API reference: where
			-- it is documented or defined (devres.c's kernel-doc, fs.h's struct
			-- body) before a bare prototype or a forward declaration
			-- ("struct file_operations;" in cdev.h and 40 more)
			do
				local count = {}
				for _, k in ipairs(keyed) do
					count[k[2]] = (count[k[2]] or 0) + 1
				end
				for _, k in ipairs(keyed) do
					if count[k[2]] > 1 and k[6] and k[6]:find("/api/", 1, true) then
						k[4] = k[4] + M._api_entry_rank(k[6], k[7])
					end
				end
			end
			table.sort(keyed, function(a, b)
				if a[1] ~= b[1] then
					return a[1] < b[1]
				end
				local la, lb = a[2]:lower(), b[2]:lower()
				if la ~= lb then
					return la < lb
				end
				if a[2] ~= b[2] then
					return a[2] > b[2]
				end
				if a[4] ~= b[4] then
					return a[4] < b[4]
				end
				return a[5] < b[5]
			end)
			for i, k in ipairs(keyed) do
				rows[i] = k[3]
			end
			if _build then
				return rows
			end
			if symcache and #rows > 0 then -- (every set: gdb-python's 1,500 rows took 2 s)
				vim.fn.mkdir(FILE_CACHE_DIR, "p")
				pcall(vim.fn.writefile, rows, symcache .. ".tmp" .. vim.uv.os_getpid())
				vim.uv.fs_rename(symcache .. ".tmp" .. vim.uv.os_getpid(), symcache) -- (a writer's own temp file: two nvims may build it at once)
			end
			E.set_last_picker(function() M.symbols(set) end)
			M._list_live(rows, "sym", {
				prompt = "Docs symbols (" .. label .. ")> ",
				previewer = grep_previewer_spec(),
				fzf_opts = SYMBOL_FZF,
				actions = { ["default"] = open_entry },
			})
		end
		-- The index files :DocsSymbol (all) searches: every site's, api/'s and
		-- clone's symbols.tsv (newest version; every python), every frozen
		-- set's and book's, and the man pages' index.
		M._symbol_index_files = function()
			local files = vim.fn.globpath(frozen_root, "*/symbols.tsv", false, true)
			vim.list_extend(files, vim.fn.glob(frozen_root .. "/books/*/*/symbols.tsv", false, true))
			for _, v in ipairs(M._list_versions()) do
				vim.list_extend(files, version_symbol_files(v.prov, v.dir))
			end
			if vim.fn.filereadable(data_root .. "/man/symbols.tsv") == 1 then
				files[#files + 1] = data_root .. "/man/symbols.tsv" -- (names, aliases, tagged terms)
			elseif vim.fn.filereadable(data_root .. "/man/index.tsv") == 1 then
				files[#files + 1] = data_root .. "/man/index.tsv"
			end
			-- (pydoc's rendered pages' names, and every installed package's)
			local fsym = M._fly_symbol_index and M._fly_symbol_index(nil)
			if fsym then
				files[#files + 1] = fsym
			end
			local nsym = M._pydoc_names_index and M._pydoc_names_index()
			if nsym then
				files[#files + 1] = nsym
			end
			return files
		end
		-- (`paths`, `label`: a set's own symbol files instead of every index:
		-- pydoc's name index, M._fly_symbol_paths)
		M._symbols_ctx = function(paths, label)
			local dir = vim.fn.stdpath("cache") .. "/docs-grep"
			vim.fn.mkdir(dir, "p")
			local ctx = {
				frozen_root = frozen_root, data_root = data_root, fly_dir = M._fly_dir,
				map = paths and map_for(paths) or write_grep_map(),
				label = label or "every symbol index", scoped = paths ~= nil, paths = paths or M._symbol_index_files(),
				rg_args = { "--line-number", "--column", "--no-heading", "--with-filename", "--hidden", "--no-ignore" },
			}
			local js = vim.json.encode(ctx)
			local ctxfile = dir .. "/sym-" .. vim.fn.sha256(js):sub(1, 16) .. ".json"
			if vim.fn.filereadable(ctxfile) ~= 1 then
				M._write_atomic({ js }, ctxfile)
			end
			return ctxfile
		end
		-- (the live command, with fzf-lua's <query> placeholder)
		M._symbols_live_cmd = function(paths, label)
			return "python3 -I -W ignore " .. shq(GREP_FMT) .. " symbols " .. shq(M._symbols_ctx(paths, label)) .. " <query> 2>/dev/null"
		end
		M._symbols_live = function(query, paths, label, reopen)
			E.set_last_picker(reopen or function() M.symbols() end)
			fzf().fzf_live(M._symbols_live_cmd(paths, label), {
				prompt = "Docs symbols (" .. (label or "all") .. ")> ",
				query = query,
				exec_empty_query = false,
				file_icons = false,
				git_icons = false,
				previewer = grep_previewer_spec(),
				winopts = M._docs_winopts,
				fzf_opts = {
					["--no-multi"] = true, ["--ansi"] = true, ["--no-sort"] = true,
					["--delimiter"] = "\t", ["--with-nth"] = "1", ["--header-lines"] = "1",
					["--header"] = "exact name first, then names that start with it | ctrl-g back",
				},
				actions = M._stack_actions({ ["default"] = open_entry }),
			})
		end
		-- A man section picker (man 1 .. man 8, "posix") over the pre-rendered
		-- pages: a section lists its own pages and its suffixed ones (3pm,
		-- 2const, 7ssl, shown with their suffix), never the POSIX pages
		-- (3posix, 1posix...), which have a picker of their own. nil when the
		-- pages are not built (pick_man falls back to apropos).
		M._pick_man_rendered = function(section)
			local idx = data_root .. "/man/index.tsv"
			if vim.fn.filereadable(idx) ~= 1 then
				return nil
			end
			section = tostring(section)
			local rows = {}
			for _, ln in ipairs(vim.fn.readfile(idx)) do
				local tree, sec, name, nameline, rel, what = ln:match("^([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]+)\t?(.*)$")
				if tree == "system" then
					local posix = sec:match("posix$") or sec:match("^%dp$")
					local want = (section == "posix" and posix) or (not posix and sec:sub(1, 1) == section)
					if want then
						local fname, fsec = rel:match("([^/]+)%.(%d%w*)%.txt$")
						local desc = nameline:match("^.-%s+%-%s+(.*)$") or nameline:match("^.-%s+\u{2014}%s+(.*)$") or ""
						local title = (fname or name) .. "(" .. (fsec or sec) .. ")"
						if what == "alias" then
							-- clone3(2) -> clone(2): the alias, opening the real page
							desc = "\u{2192} " .. title
							title = name .. "(" .. sec .. ")"
						end
						rows[#rows + 1] = file_row(string.format("%-28s %s", title, desc),
							{ path = data_root .. "/man/" .. rel, man = true, title = title, lnum = 1, col = 1, text = "", listed = true })
					end
				end
			end
			table.sort(rows)
			E.set_last_picker(function() M._pick_man_rendered(section) end)
			docs_fzf_exec(rows, {
				prompt = "man " .. section .. "> ",
				previewer = grep_previewer_spec(),
				fzf_opts = { ["--no-multi"] = true, ["--delimiter"] = "\t", ["--with-nth"] = "1" },
				actions = { ["default"] = open_entry },
			})
			return true
		end
		-- The opener of a listed row (:DocsSymbol / :DocsFile): the page at its
		-- line. Exposed for docs_ls.
		M._open_entry = open_entry
		-- The whole library's symbol rows as a file (16 tab fields: name, kind
		-- and place, then the row fields with @D/ @F/ paths, M._long_path
		-- expands them), kept by the cache build: what docs_ls indexes.
		M._all_symbol_rows_file = function()
			return FILE_CACHE_DIR .. "/symbols.tsv"
		end
		-- (the rows M.symbols would list for `set`, without opening a picker)
		M._symbol_rows = function(set)
			return M.symbols(set, true) or {}
		end

	M._docs_grep = function(...) return docs_grep(...) end
	M._docs_file = function(...) return docs_file(...) end

	-- A set named on the command line -> the directory that scopes a search to it:
	-- a frozen set, a chapter book, or the newest downloaded version of a provider.
	-- A tree holds documents (not only the tags.txt / .stamps a provider
	-- leaves behind before anything is downloaded).
	M._SCOPE_COMPANIONS = {
		rust = { "rust-books" }, ansible = { "ansible-modules" }, sqlite = { "sqlite-docs" },
		["programming-z3"] = { "z3py-api" }, z3 = { "z3py-api", "programming-z3" }, uefi = { "uefi-specs" },
		qemu = { "qemu-qmp" }, glibc = { "glibc-malloc" }, sfml = { "sfml-docs" }, heap = { "how2heap", "glibc-malloc" },
		serde = { "serde-guide" }, dioxus = { "dioxus-guide" },
	}
	M._SCOPE_DATA_COMPANIONS = { nyx = { "nyx-packer", "libnyx" } }
	-- checkouts whose READMEs document the entry (nyx: the packer's and
	-- libnyx's): their newest version on disk joins the scope (its source
	-- files stay behind ctrl-s, as everywhere)
	M._add_data_companions = function(name, add)
		for _, x in ipairs((M._SCOPE_DATA_COMPANIONS[name] or {})) do
			local vers = {}
			if vim.fn.isdirectory(data_root .. "/" .. x) == 1 then
				for n, t in vim.fs.dir(data_root .. "/" .. x) do
					if t == "directory" and n:sub(1, 1) ~= "." then
						vers[#vers + 1] = n
					end
				end
			end
			table.sort(vers)
			if vers[#vers] then
				add(data_root .. "/" .. x .. "/" .. vers[#vers])
			end
		end
	end
	M._tree_has_docs = function(dir)
		for n, t in vim.fs.dir(dir) do
			if n:sub(1, 1) ~= "." and n ~= "tags.txt" and (t == "directory" or t == "file") then
				return true
			end
		end
		return false
	end

	-- The frozen sets / std documents a menu entry opens, read from the entry
	-- itself: the string upvalues of its run function (frozen_web_provider's
	-- set name, register_versioned's spec.docs_fn, ...) that name a frozen set,
	-- plus the sets named after its key (angr -> angr-docs, binja ->
	-- binja-user-docs + binja-dev-docs, rizin -> rizin-book).
	M._SCOPE_ALIAS = {
		kernel = { "linux" }, linux = { "linux" },
		dwarf = { "std/dwarf5" }, dwarf5 = { "std/dwarf5" }, abi = { "std/x86-64-abi" }, ["x86-64-abi"] = { "std/x86-64-abi" },
		psabi = { "std/x86-64-abi" }, tls = { "std/tls" }, gdb = { "gdb-manual", "gdb-python", "gdb-commands" }, ["gdb-manual"] = { "gdb-manual" },
		cstd = { "std/c-draft" }, ["c-draft"] = { "std/c-draft" }, cppstd = { "std/cpp-draft" }, ["cpp-draft"] = { "std/cpp-draft" },
		spdm = { "std/spdm" }, ["elf-tis"] = { "books/books-compilers/elf-specification" },
		libafl = { "libafl", "libafl-api" }, ["u-boot"] = { "uboot" },
		-- the rendered man pages (data/man/<tree>/man<N>/<page>.txt)
		man = { "man/system", "man/netbsd" }, netbsd = { "netbsd", "man/netbsd" },
		man1 = { "man/system/man1", "man/netbsd/man1" }, man2 = { "man/system/man2", "man/netbsd/man2" },
		man3 = { "man/system/man3", "man/netbsd/man3" }, man4 = { "man/system/man4", "man/netbsd/man4" },
		man5 = { "man/system/man5", "man/netbsd/man5" }, man6 = { "man/system/man6", "man/netbsd/man6" },
		man7 = { "man/system/man7", "man/netbsd/man7" }, man8 = { "man/system/man8", "man/netbsd/man8" },
		man9 = { "man/netbsd/man9" },
		nbsd4 = { "man/netbsd/man4" }, nbsd9 = { "man/netbsd/man9" },
		bash = { "man/system/man1/bash.1.txt" }, make = { "man/system/man1/make.1.txt", "makefile-tutorial" }, edk2 = { "uefi", "uefi-wiki" }, uefi = { "uefi", "uefi-wiki" }, bionic = { "android" },
	}
	M._entry_sets = function(entry)
		local found, seen = {}, {}
		local function note(s)
			if type(s) == "string" and #s < 64 and s:match("^[%w][%w%-%._]*$") and not seen[s] then
				seen[s] = true
				if vim.fn.filereadable(frozen_root .. "/" .. s .. "/index.tsv") == 1 then
					found[#found + 1] = frozen_root .. "/" .. s
				end
			end
		end
		-- Only what the entry was DEFINED with: the run function's own string
		-- upvalues and its spec tables (register_versioned's spec, with docs_fn
		-- and that function's string upvalues). A function upvalue of `run`
		-- itself is never followed: that is module state (last_picker,
		-- root_picker), and following it made the last set browsed join every
		-- other set's scope.
		local visited = {}
		local function walk(v, depth, via_table)
			if depth > 3 or visited[v] then
				return
			end
			if type(v) == "function" then
				visited[v] = true
				for k = 1, 60 do
					local n, uv = debug.getupvalue(v, k)
					if not n then
						break
					end
					if type(uv) == "string" then
						note(uv)
					elseif type(uv) == "table" and uv ~= M and uv ~= _G and n ~= "providers" and n ~= "WEB_BOOKS" then
						walk(uv, depth + 1)
					elseif type(uv) == "function" and via_table and n ~= "last_picker" then
						walk(uv, depth + 1, false)
					end
				end
			elseif type(v) == "table" then
				visited[v] = true
				local n = 0
				for _, x in pairs(v) do
					n = n + 1
					if n > 40 then
						break
					end
					if type(x) == "string" then
						note(x)
					elseif type(x) == "function" then
						walk(x, depth + 1, true)
					end
				end
			end
		end
		walk(entry.run, 0, false)
		local own = #found
		for _, d in ipairs(vim.fn.glob(frozen_root .. "/" .. entry.key .. "-*", false, true)) do
			note(vim.fs.basename(d))
		end
		-- found[1..own]: named by the entry itself; the rest: by key prefix only
		return found, own
	end

	-- One set name -> the directory to scope a search / file list to (nil when
	-- nothing by that name holds documents).
	M._scope_dir = function(name)
		for _, d in ipairs({ frozen_root .. "/" .. name, data_root .. "/" .. name }) do
			if vim.fn.filereadable(d .. "/index.tsv") == 1 then
				return d
			end
		end
		-- a family of frozen sets, one per release (gdb-python ->
		-- gdb-python-18.1, gdb-python-17.1): the newest release
		do
			local best, bkey
			for _, f in ipairs(vim.fn.glob(frozen_root .. "/" .. name .. "-[0-9]*/index.tsv", false, true)) do
				local v = vim.fs.basename(vim.fs.dirname(f)):sub(#name + 2)
				if v:match("^%d+[%d.]*$") then
					local k = {}
					for n in v:gmatch("%d+") do
						k[#k + 1] = tonumber(n)
					end
					local better = bkey == nil
					for i = 1, math.max(#k, bkey and #bkey or 0) do
						if better or not bkey then
							break
						end
						if (k[i] or 0) ~= (bkey[i] or 0) then
							better = (k[i] or 0) > (bkey[i] or 0)
							break
						end
					end
					if better then
						best, bkey = vim.fs.dirname(f), k
					end
				end
			end
			if best then
				return best
			end
		end
		if name:find("/") then
			for _, d in ipairs({ data_root .. "/" .. name, frozen_root .. "/" .. name }) do
				if (vim.fn.isdirectory(d) == 1 and M._tree_has_docs(d)) or vim.fn.filereadable(d) == 1 then
					return d
				end
			end
		end
		local book = vim.fn.glob(frozen_root .. "/books/*/" .. name, false, true)[1]
		if book then
			return book
		end
		if vim.fn.isdirectory(frozen_root .. "/rust/" .. name .. "/src") == 1 then
			return frozen_root .. "/rust/" .. name .. "/src" -- rust-by-example, too-many-lists
		end
		if vim.fn.isdirectory(data_root .. "/std/" .. name) == 1 then
			return data_root .. "/std/" .. name -- each std document is its own set
		end
		local pdir = data_root .. "/" .. name
		if vim.fn.isdirectory(pdir) == 1 and name ~= "std" and M._newest_version then
			-- the same version every search picker uses (built site, newest release)
			local v = M._newest_version(name)
			if v and M._tree_has_docs(v) then
				return vim.fn.isdirectory(v .. "/site") == 1 and (v .. "/site") or v
			end
		end
		if vim.fn.isdirectory(pdir) == 1 and name ~= "std" then
			-- A version with a built site first, then the newest by number.
			local best, best_key
			for v, vt in vim.fs.dir(pdir) do
				if vt == "directory" and v:sub(1, 1) ~= "." and M._tree_has_docs(pdir .. "/" .. v) then
					local key = { vim.fn.isdirectory(pdir .. "/" .. v .. "/site") }
					for n in v:gmatch("%d+") do
						key[#key + 1] = tonumber(n)
					end
					local newer = best_key == nil
					if not newer then
						for i = 1, math.max(#key, #best_key) do
							local x, y = key[i] or 0, best_key[i] or 0
							if x ~= y then
								newer = x > y
								break
							end
						end
					end
					if newer then
						best, best_key = v, key
					end
				end
			end
			if best and best_key[1] == 1 then
				return pdir .. "/" .. best .. "/site"
			end
			return best and (pdir .. "/" .. best) or nil
		end
		return nil
	end

	-- :DocsGrep / :DocsFile / :DocsSymbol <set>: every name a set is known by
	-- (its directory, its menu key, a std document, an alias) -> the list of
	-- directories it covers, or nil. A menu key whose docs are frozen sets
	-- (angr, pwntools, binja, rizin, ...) resolves to those sets, never to the
	-- provider's own (source-only) directory.
	-- data/man/index.tsv read once per change (add_man runs once per scope
	-- path: manposix is 1,100 pages)
	M._man_index_lines = function(idx)
		local st = vim.uv.fs_stat(idx)
		local key = st and (st.mtime.sec .. ":" .. st.size) or ""
		if not (M._man_idx_cache and M._man_idx_cache.key == key) then
			M._man_idx_cache = { key = key, lines = st and vim.fn.readfile(idx) or {} }
		end
		return M._man_idx_cache.lines
	end
	-- the POSIX pages (sections 0p/1p/3p/7p, "posix" in the system tree):
	-- files, wherever their section directory is
	M._posix_man_pages = function()
		local out = {}
		for _, ln in ipairs(M._man_index_lines(data_root .. "/man/index.tsv")) do
			local sec, rel, what = ln:match("^[^\t]*\t([^\t]*)\t[^\t]*\t[^\t]*\t([^\t]+)\t?(.*)$")
			if rel and what ~= "alias" and (sec:match("p$") or sec:find("posix", 1, true)) then
				out[#out + 1] = data_root .. "/man/" .. rel
			end
		end
		return out
	end
	M._scope_label = setmetatable({}, { __mode = "k" }) -- scope list -> the group name it came from
	M._set_scopes = function(name)
		if not name or name == "" then
			return nil
		end
		-- a root menu group (manpages, aflpp-repos): the scopes of its members
		-- that have pages (it said "not downloaded yet" right after :Docs <group>)
		for _, g in ipairs(M._root_groups or {}) do
			if g.key == name then
				local out = {}
				for _, k in ipairs(g.members) do
					for _, d in ipairs(M._set_scopes(k) or {}) do
						if not vim.tbl_contains(out, d) then
							out[#out + 1] = d
						end
					end
				end
				if #out > 0 then
					M._scope_label[out] = name -- (the pickers' prompt names the group)
				end
				return #out > 0 and out or nil
			end
		end
		if name == "manposix" then
			local pages = M._posix_man_pages()
			return #pages > 0 and pages or nil
		end
		local out = {}
		local function add(d)
			if d and not vim.tbl_contains(out, d) then
				out[#out + 1] = d
			end
		end
		for _, a in ipairs(M._SCOPE_ALIAS[name] or {}) do
			add(M._scope_dir(a))
		end
		if #out > 0 then
			for _, x in ipairs((M._SCOPE_COMPANIONS[name] or {})) do
				if vim.fn.filereadable(frozen_root .. "/" .. x .. "/index.tsv") == 1 then
					add(frozen_root .. "/" .. x)
				end
			end
			M._add_data_companions(name, add)
			return out
		end
		-- A provider with downloaded docs of its own (qemu, aflpp, libafl) is
		-- those docs plus any frozen set its menu entry opens; a provider whose
		-- docs are only frozen sets (angr, pwntools, binja, rizin) is those sets,
		-- including the ones named after its key.
		add(M._scope_dir(name))
		local have_own = #out > 0
		for _, list in ipairs({ E.providers() }) do
			for _, e in ipairs(list) do
				if e.key == name then
					local sets, own = M._entry_sets(e)
					for i, d in ipairs(sets) do
						if i <= own or not have_own then
							add(d)
						end
					end
				end
			end
		end
		if M._fly_dir and vim.fn.isdirectory(M._fly_dir) == 1 then
			-- an on-the-fly set by its name (pydoc, ocaml, multiboot, serde ->
			-- crate-serde, crate-docs / crates -> every crate, aya-api)
			local lname = name:lower()
			for f in vim.fs.dir(M._fly_dir) do
				local slug = f:match("^(.+)%.txt$")
				if slug then
					local ls = slug:lower()
					if ls == lname or ls == "crate-" .. lname or (lname == "gnu-make" and ls == "gnu-make")
						or ((lname == "crate-docs" or lname == "crates") and ls:match("^crate%-")) then
						add("fly:" .. slug)
					end
				end
			end
			-- a set rendered on demand with no index of its own (Hoogle: haskell)
			local rset = ({ haskell = "Hoogle", hoogle = "Hoogle" })[lname]
			if rset then
				add("rendered:" .. rset)
			end
		end
		-- the frozen sets that belong to an entry: listed ones (the content
		-- agent's companions) and any named <key>-docs / <key>-api
		for _, x in ipairs((M._SCOPE_COMPANIONS[name] or {})) do
			if vim.fn.filereadable(frozen_root .. "/" .. x .. "/index.tsv") == 1 then
				add(frozen_root .. "/" .. x)
			end
		end
		if #out > 0 then
			M._add_data_companions(name, add)
		end
		for _, suf in ipairs({ "-docs", "-api" }) do
			if #out > 0 and vim.fn.filereadable(frozen_root .. "/" .. name .. suf .. "/index.tsv") == 1 then
				add(frozen_root .. "/" .. name .. suf)
			end
		end
		if #out == 0 and M._extra_scope then
			-- a project documented inside another's clone (lld, clang: llvm's
			-- lld/docs, clang/docs in its newest version)
			add(M._extra_scope(name))
		end
		if #out == 0 then
			-- a natural name for frozen sets named after it (sel4 -> sel4-docs + sel4-manual)
			for _, d in ipairs(vim.fn.glob(frozen_root .. "/" .. name .. "-*/index.tsv", false, true)) do
				add(vim.fs.dirname(d))
			end
		end
		if #out == 0 and #name >= 3 then
			-- a unique prefix of a set name (heap-exploitation, nightmare,
			-- ir0nstone: the start of a book's directory name)
			local cands = vim.tbl_filter(function(n)
				return vim.startswith(n:lower(), name:lower()) and n ~= name
			end, M._set_names())
			if #cands == 1 then
				return M._set_scopes(cands[1])
			end
			M._last_ambiguous = #cands > 1 and cands or nil
		end
		return #out > 0 and out or nil
	end
	-- (the first directory, for callers that take one)
	-- The scope the commands use: one directory, or a list when a name covers
	-- several (glibc + glibc-malloc).
	M._set_scope_arg = function(name)
		local l = M._set_scopes(name)
		return l and (#l == 1 and l[1] or l) or nil
	end
	M._set_scope = M._set_scope_arg -- (one directory, or the list of them)
	-- Every name :DocsGrep <set> accepts (completion).
	M._set_names = function()
		local names = vim.tbl_keys(M._SCOPE_ALIAS)
		for _, list in ipairs({ E.providers() }) do
			for _, e in ipairs(list) do
				names[#names + 1] = e.key
			end
		end
		for _, d in ipairs(vim.fn.glob(frozen_root .. "/*/index.tsv", false, true)) do
			names[#names + 1] = vim.fs.basename(vim.fs.dirname(d))
		end
		for _, d in ipairs(vim.fn.glob(frozen_root .. "/books/*/*", false, true)) do
			names[#names + 1] = vim.fs.basename(d)
		end
		for n, t in vim.fs.dir(data_root) do
			if t == "directory" and n:sub(1, 1) ~= "." then
				names[#names + 1] = n
			end
		end
		for n, t in vim.fs.dir(data_root .. "/std") do
			if t == "directory" then
				names[#names + 1] = n
			end
		end
		table.sort(names)
		return vim.fn.uniq(names)
	end
	M._unknown_set = function(name)
		for _, g in ipairs(M._root_groups or {}) do
			if g.key == name then
				M._last_ambiguous = nil
				return M.notify("Docs: none of " .. name .. " (" .. table.concat(g.members, ", ")
					.. ") has pages to search yet: open one with :Docs " .. name, vim.log.levels.WARN)
			end
		end
		for _, list in ipairs({ E.providers() }) do
			for _, e in ipairs(list or {}) do
				if e.key == name then
					M._last_ambiguous = nil
					if vim.fn.isdirectory(data_root .. "/" .. name) == 1 then
						-- on disk with no pages to search (qemuafl, libnyx: a source
						-- checkout): where its text is
						return M.notify("Docs: " .. name .. " is source only (no pages to search): use :Docs " .. name
							.. " > Explore source, or ctrl-s (include source files) in :DocsGrep", vim.log.levels.WARN)
					end
					return M.notify("Docs: " .. name .. " is not downloaded yet: open it once with :Docs " .. name
						.. " (it is fetched then), and :DocsGrep " .. name .. " searches it", vim.log.levels.WARN)
				end
			end
		end
		local close = M._last_ambiguous or vim.tbl_filter(function(n)
			return n:find(name:sub(1, 3), 1, true) ~= nil
		end, M._set_names())
		M._last_ambiguous = nil
		M.notify("Docs: no doc set called '" .. name .. "'"
			.. (#close > 0 and (" (did you mean: " .. table.concat(vim.list_slice(close, 1, 8), ", ") .. "?)") or "")
			.. "; Tab completes the names, :DocsGrep! <text> searches everything", vim.log.levels.WARN)
	end

	-- :DocsGrep            search the set being read (or everything, outside a doc)
	-- :DocsGrep!           search everything
	-- :DocsGrep! <text>    search everything for <text>
	-- :DocsGrep <set> [text]  search one set (its directory name, menu key, std
	--                      document or alias: pwntools, angr, python, linux, dwarf5)
	-- An unknown set name is an error, never a silent whole-library search.
	M._complete_sets = function(lead)
		return vim.tbl_filter(function(k) return vim.startswith(k, lead) end, M._set_names())
	end
	vim.api.nvim_create_user_command("DocsGrep", function(o)
		if o.bang then
			return docs_grep({ scope = false, query = o.args ~= "" and o.args or nil })
		end
		if not o.fargs[1] then
			return docs_grep({})
		end
		local scope = M._set_scope_arg(o.fargs[1])
		if not scope then
			return M._unknown_set(o.fargs[1])
		end
		docs_grep({ scope = scope, query = #o.fargs > 1 and table.concat(o.fargs, " ", 2) or nil })
	end, { nargs = "*", bang = true, complete = M._complete_sets, desc = "Search the :Docs library (literal text; ctrl-r for regex)" })
	vim.api.nvim_create_user_command("DocsFile", function(o)
		if not o.fargs[1] then
			return docs_file(nil, o.bang)
		end
		local scope = M._set_scope_arg(o.fargs[1])
		if not scope then
			return M._unknown_set(o.fargs[1])
		end
		docs_file(scope)
	end, { nargs = "?", bang = true, complete = M._complete_sets, desc = "Find a :Docs document by name (the file-finder twin of :DocsGrep)" })
	vim.api.nvim_create_user_command("DocsSymbol", function(o)
		if o.fargs[1] and not M._set_scopes(o.fargs[1]) then
			return M._unknown_set(o.fargs[1])
		end
		M.symbols(o.fargs[1])
	end, { nargs = "?", complete = M._complete_sets, desc = "Find a documented API by name, from each built site's own index" })

	-- The first picker of a session paid for cold caches (1.7 s for the first
	-- :DocsSymbol / :DocsGrep, 7-300 ms after): once Neovim is idle after
	-- startup, read the cached lists into the OS page cache and run the
	-- formatter once over the symbol indexes, all in the background (no UI
	-- work; nothing is built that is not already on disk).
	M._warm = function()
		if M._warmed then
			return
		end
		M._warmed = true
		local dir = vim.fn.stdpath("cache") .. "/docs-files"
		local files = vim.fn.glob(dir .. "/*.tsv", false, true)
		if #files > 0 then
			pcall(vim.system, { "sh", "-c", "cat -- \"$@\" > /dev/null", "warm", unpack(files) }, { detach = false })
		end
		local ok, cmd = pcall(M._symbols_live_cmd)
		if ok and type(cmd) == "string" then
			pcall(vim.system, { "sh", "-c", (cmd:gsub("<query>", "zzwarmzz")) .. " > /dev/null" }, { detach = false })
		end
	end
	if vim.v.vim_did_enter == 1 then
		vim.defer_fn(function() pcall(M._warm) end, 1500)
	else
		vim.api.nvim_create_autocmd("VimEnter", { once = true, callback = function()
			vim.defer_fn(function() pcall(M._warm) end, 1500)
		end })
	end
end

return S
