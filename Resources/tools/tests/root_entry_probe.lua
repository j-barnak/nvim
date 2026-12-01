-- Per-entry acceptance probe for test_root_entries.py (one :Docs entry per run).
--
--   nvim --headless -l Resources/tools/tests/root_entry_probe.lua enum  <out.json>
--   nvim --headless -l Resources/tools/tests/root_entry_probe.lua probe <spec> <outdir> [--seed N]
--
-- It runs INSIDE the docs_dump.lua harness (fzf-lua's launchers replaced by a
-- recorder, clones / site builds / updates refused, vim.notify recorded,
-- config.src.open recorded instead of run): this file sets `arg`, routes
-- docs_dump's `walkall` hook (its dofile of docs_walk_all.lua) here, and runs
-- docs_dump.lua. Nothing of the harness is duplicated.
--
-- spec: root:<key> (a row of the :Docs menu, chosen through the menu's own
-- action), member:<group>:<key> (a row of a grouped menu: man pages, AFL++
-- repos), hidden:<key> (a key the menu does not list; opened by :Docs <key>),
-- book:<title> (a row of the Books menu).
--
-- probe: every picker level reached is recorded (rows dumped with the fzf
-- options the picker really got); at each level the first, the last and two
-- random rows are opened through the picker's own default action (a version
-- picker: only versions on disk, the rest are listed-only); one picker child
-- per level is descended. Each page: its displayed lines (.md) and the
-- markdown the viewer rendered (.src.md), filetype, title, landing line, the
-- picker previewer's text around the landing line, and D pressed on it (the
-- picker it reopens). Then :DocsGrep / :DocsFile / :DocsSymbol <key> with the
-- real commands (captured pickers, their default actions), the No-match
-- header, a typo'd :Docs <key>, ctrl-g from the first picker, Explore source.
-- Python (test_root_entries.py) judges; this file only observes.
local config = vim.fn.stdpath("config")
local real_dofile = dofile
local MODE, A1, A2 = arg[1], arg[2], arg[3]
local EXTRA = {}
for i = 4, #arg do EXTRA[#EXTRA + 1] = arg[i] end

local function body(H)
	local docs, R = H.docs, H.R
	local hr = vim.uv.hrtime
	local function ms_since(t) return math.floor((hr() - t) / 1e6) end
	local function strip_ansi(s) return (tostring(s):gsub("\27%[[%d;]*m", "")) end

	-- Nothing is built or downloaded by a probe: every way a job starts
	-- (vim.system, vim.fn.system/systemlist, jobstart, termopen, io.popen,
	-- uv.spawn) refuses builders (*_build.py: ghidra_api_build, source_api_build,
	-- cppreference_build, ...; docsbuild.py site/set/update/page; src_prepare),
	-- git clone/fetch/pull and curl/wget. A refused job is recorded and its row
	-- is listed-only ("would build"), like a version not on disk.
	local DENY = {
		{ "_build%.py", "would build (a builder script)" },
		{ "docsbuild%.py[^\n]* site", "would build a site" },
		{ "docsbuild%.py[^\n]* set", "would build a set" },
		{ "docsbuild%.py[^\n]* update", "would update sets" },
		{ "docsbuild%.py[^\n]* page", "would fetch a page" },
		{ "src_prepare%.py", "would prepare a source tree" },
		{ "git[^\n]* clone", "would clone" },
		{ "git[^\n]* fetch", "would fetch" },
		{ "git[^\n]* pull", "would pull" },
		{ "%f[%w]curl%f[%W]", "would download (curl)" },
		{ "%f[%w]wget%f[%W]", "would download (wget)" },
	}
	local function denied(cmd)
		local s = type(cmd) == "table" and table.concat(vim.tbl_map(tostring, cmd), " ") or tostring(cmd)
		for _, d in ipairs(DENY) do
			if s:find(d[1]) then
				R.blocked[#R.blocked + 1] = { why = d[2], cmd = s:sub(1, 300) }
				return d[2]
			end
		end
	end
	local function fake(on_exit, why)
		local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED by root_entry_probe: " .. why }
		if on_exit then vim.schedule(function() on_exit(res) end) end
		return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end,
			write = function() end }
	end
	local sys0 = vim.system
	vim.system = function(cmd, opts, on_exit)
		if type(opts) == "function" then on_exit, opts = opts, nil end
		local why = denied(cmd)
		if why then return fake(on_exit, why) end
		return sys0(cmd, opts, on_exit)
	end
	for _, f in ipairs({ "system", "systemlist" }) do
		local f0 = vim.fn[f]
		vim.fn[f] = function(cmd, ...)
			if denied(cmd) then return f == "system" and "" or {} end
			return f0(cmd, ...)
		end
	end
	for _, f in ipairs({ "jobstart", "termopen" }) do
		local f0 = vim.fn[f]
		vim.fn[f] = function(cmd, o, ...)
			local why = denied(cmd)
			if why then
				if type(o) == "table" and type(o.on_exit) == "function" then
					vim.schedule(function() pcall(o.on_exit, -1, 1, "exit") end)
				end
				return -1
			end
			return f0(cmd, o, ...)
		end
	end
	local popen0 = io.popen
	io.popen = function(cmd, ...)
		if denied(cmd) then return popen0("true", ...) end
		return popen0(cmd, ...)
	end
	local spawn0 = vim.uv.spawn
	vim.uv.spawn = function(path, o, cb)
		local argv = { path }
		for _, x in ipairs((o and o.args) or {}) do argv[#argv + 1] = x end
		if denied(argv) then return nil, "BLOCKED by root_entry_probe", "EPERM" end
		return spawn0(path, o, cb)
	end
	vim.loop.spawn = vim.uv.spawn

	-- fzf-lua's resume data, as a real fzf run keeps it: the picker an action
	-- is invoked from is the current one (ctrl-g, the back key, resumes the
	-- parent picker from the snapshot its action took), and a resume
	-- (core.fzf_wrap with that snapshot) is recorded like any other picker
	local fzfmod = require("fzf-lua")
	local fcfg = require("fzf-lua.config")
	local function make_current(entries, o)
		for k, a in pairs(o.actions or {}) do
			local fn = type(a) == "function" and a or (type(a) == "table" and type(a.fn) == "function" and a.fn) or nil
			if fn and not (type(a) == "table" and a._probe) then
				local w = function(...)
					fcfg.__resume_data = { opts = o, contents = entries, last_query = o.query }
					return fn(...)
				end
				if type(a) == "function" then o.actions[k] = w else a.fn = w a._probe = true end
			end
		end
		fcfg.__resume_data = { opts = o, contents = entries, last_query = o.query }
	end
	for _, fname in ipairs({ "fzf_exec", "fzf_live" }) do
		local orig = fzfmod[fname]
		fzfmod[fname] = function(entries, o)
			o = o or {}
			make_current(entries, o)
			return orig(entries, o)
		end
	end
	local okc, core = pcall(require, "fzf-lua.core")
	if okc and core then
		core.fzf_wrap = function(contents, o)
			o = o or {}
			R.captures[#R.captures + 1] = { kind = type(contents) == "function" and "live" or "exec", entries = contents, opts = o, resumed = true }
			make_current(contents, o)
		end
	end

	local function finish(file, obj)
		local ok, s = pcall(vim.json.encode, H.json_safe(obj))
		if not ok then s = vim.json.encode({ error = "json: " .. tostring(s) }) end
		vim.fn.writefile({ s }, file)
	end

	-- act: run fn; return once a picker / page / warning / blocked job / source open shows
	local function act(fn, timeout)
		local nc, nn, nb, ns = #R.captures, #R.notes, #R.blocked, #R.src_opens
		local _, _, seq = H.viewer()
		local ready = H.page_ready(seq)
		local t0 = hr()
		local ok, err = pcall(fn)
		local function changed()
			return #R.captures > nc or ready() or #R.blocked > nb or #R.src_opens > ns
				or (#R.notes > nn and R.notes[#R.notes].level >= vim.log.levels.WARN)
		end
		local timed_out = false
		if ok and not changed() then
			if not vim.wait(timeout or 60000, changed, 5) then timed_out = true end
		end
		local ms = ms_since(t0)
		vim.wait(30, function() return false end, 5) -- scheduled jumps land
		local out = { err = (not ok) and tostring(err) or nil, notes = {}, ms = ms, timed_out = timed_out }
		for i = nn + 1, #R.notes do out.notes[#out.notes + 1] = { msg = R.notes[i].msg, level = R.notes[i].level } end
		if #R.blocked > nb then out.blocked = R.blocked[#R.blocked].why end
		if #R.src_opens > ns then out.src = R.src_opens[#R.src_opens] end
		if ready() then out.page = true end
		if #R.captures > nc then out.capture = R.captures[#R.captures] end
		return out
	end

	local function default_action(c)
		local d = c.opts.actions and (c.opts.actions.default or c.opts.actions["enter"])
		if type(d) == "table" then d = d.fn or d[1] end
		return type(d) == "function" and d or nil
	end

	-- ── the menu: root rows, groups, hidden keys, books ──────────────────
	local function root_capture()
		local nc = #R.captures
		docs.open()
		return R.captures[nc + 1]
	end
	local function row_key(row)
		-- "Name<pad>\27[90mkey  words\27[0m"
		local k = tostring(row):match("\27%[90m(%S+)")
		if k then return (k:gsub("\27%[[%d;]*m", "")) end
		return strip_ansi(row):match("%s%s+(%S+)")
	end
	local function enumerate()
		local rc = root_capture()
		local rows = rc and H.capture_rows(rc) or {}
		local out = { root = {}, groups = {}, hidden = {}, providers = {}, web_books = {}, books = {}, book_keys = {},
			root_fzf_opts = rc and rc.opts.fzf_opts or {}, columns = vim.o.columns }
		for i, r in ipairs(rows) do
			local plain = strip_ansi(r)
			out.root[i] = { i = i, key = row_key(r), label = vim.trim((plain:gsub("%s%s+%S.*$", ""))), row = plain }
		end
		local provs, web = docs._search_providers()
		local in_root = {}
		for _, r in ipairs(out.root) do in_root[r.key or ""] = true end
		for _, p in ipairs(provs) do
			out.providers[#out.providers + 1] = { key = p.key, name = p.name }
		end
		for _, g in ipairs(docs._root_groups or {}) do
			out.groups[g.key] = { name = g.name, members = g.members }
		end
		for _, p in ipairs(provs) do
			if p.key and not in_root[p.key] and not (docs._root_grouped or {})[p.key] then
				out.hidden[#out.hidden + 1] = { key = p.key, name = p.name, flagged = (docs._root_hidden or {})[p.key] or false }
			end
		end
		for _, w in ipairs(web or {}) do out.web_books[#out.web_books + 1] = { title = w.title, key = w.key } end
		for _, b in ipairs(docs._book_rows and docs._book_rows() or {}) do out.book_keys[b.title] = b.key end
		-- the Books menu itself
		for i, r in ipairs(out.root) do
			if r.key == "books" then
				local o = act(function() rc.opts.actions.default({ rows[i] }, rc.opts) end, 30000)
				if o.capture then
					for _, t in ipairs(H.capture_rows(o.capture)) do
						out.books[#out.books + 1] = { title = t, key = out.book_keys[t] }
					end
				end
			end
		end
		return out
	end

	if MODE == "enum" then
		finish(A1, enumerate())
		return
	end

	-- ── probe one entry ──────────────────────────────────────────────────
	local spec, outdir = A1, A2
	local seed = 1
	for i, a in ipairs(EXTRA) do
		if a == "--seed" then seed = tonumber(EXTRA[i + 1]) or 1 end
	end
	local MAX_PAGES = tonumber(os.getenv("DOCS_ROOT_MAX_PAGES") or "") or 16
	local BUDGET = tonumber(os.getenv("DOCS_ROOT_BUDGET") or "") or 240
	local T0 = hr()
	local function over_budget() return (hr() - T0) / 1e9 > BUDGET end
	-- deterministic per entry and seed (two "random" rows per level)
	local rng_state = seed
	for c in spec:gmatch(".") do rng_state = (rng_state * 31 + c:byte()) % 2147483647 end
	local function rnd(n)
		rng_state = (rng_state * 1103515245 + 12345) % 2147483648
		return (rng_state % n) + 1
	end

	vim.fn.mkdir(outdir .. "/rows", "p")
	vim.fn.mkdir(outdir .. "/pages", "p")
	local OUT = { spec = spec, seed = seed, levels = {}, pages = {}, opens = {}, errors = {}, src = {}, search = {} }
	local nlevel, npage = 0, 0

	local function dump_rows(c, rows)
		nlevel = nlevel + 1
		local f = outdir .. "/rows/" .. nlevel .. ".json"
		local fo = {}
		for k, v in pairs(c.opts.fzf_opts or {}) do fo[k] = v end
		pcall(vim.fn.writefile, { vim.json.encode({ rows = rows, fzf_opts = fo }) }, f)
		return nlevel, f
	end

	-- What a row targets (a symbol row names one): its name and short name.
	local function row_target(row, prompt)
		local lab = strip_ansi(row):gsub("\t.*", "")
		local name = lab:match("^%[[^%]]+%]%s+(.-)%s%s+%(") or lab:match("^%[[^%]]+%]%s+(.-)%s%s")
		if not name and (prompt or ""):lower():find("symbol") then
			name = strip_ansi(row):match("^([^\t]+)\t") or lab:match("^(.-)%s%s") or lab
		end
		if name then
			name = vim.trim(name)
			local short = name:match("([^.:%s/]+)%(?%)?$") or name
			short = short:gsub("%(.*$", "")
			return name, short
		end
	end

	-- the picker's own previewer on `row`, around its line, vs the page around the cursor
	local function preview_check(c, row, snap)
		local pk = H.previewer_kind(c)
		if pk == "docs" then
			local cls = H.docs_previewer_class(c.opts.previewer)
			local pv, perr
			if cls then pv, perr = H.preview_for(cls, row) end
			if not pv then return { result = "NO_PREVIEW", err = perr, kind = pk } end
			local pl, cl = pv.line or 1, snap.cursor
			local a, b = {}, {}
			for k = -3, 3 do a[#a + 1] = pv.lines[pl + k] or "" b[#b + 1] = snap.lines[cl + k] or "" end
			if pv.kind == "raw-file" then
				local d = H.compare(pv.lines, snap.lines)
				return { result = d and "DIFFERS" or "SAME", kind = "raw-file", diff = d and { line = d.line, preview = (d.preview or ""):sub(1, 120), page = (d.page or ""):sub(1, 120) } or nil }
			end
			if not vim.deep_equal(a, b) then
				return { result = "DIFFERS", kind = pv.kind, diff = { pline = pl, cursor = cl, preview = a, page = b } }
			end
			return { result = "SAME", kind = pv.kind }
		elseif pk == "raw-file" and c.opts.cwd then
			local ok, l = pcall(vim.fn.readfile, c.opts.cwd .. "/" .. row)
			if ok then
				local d = H.compare(l, snap.lines)
				return { result = d and "DIFFERS" or "SAME", kind = "raw-file", diff = d and { line = d.line, preview = (d.preview or ""):sub(1, 120), page = (d.page or ""):sub(1, 120) } or nil }
			end
			return { result = "NO_PREVIEW", kind = pk }
		end
		return { result = "NONE", kind = pk }
	end

	-- ctrl-g (back) on the page: the picker it reopens
	local function d_check(level_prompt, level_n, level_first)
		local b = H.viewer()
		local m = b and H.bmap(b, "<C-G>")
		if not (m and m.callback) then return { result = "NO_MAP" } end
		local _, w = H.viewer()
		local o = act(function() vim.api.nvim_win_call(w, function() m.callback() end) end, 15000)
		if o.err then return { result = "ERROR", err = o.err:sub(1, 300) } end
		if not o.capture then
			local msgs = {}
			for _, n in ipairs(o.notes) do msgs[#msgs + 1] = n.msg end
			return { result = "NO_PICKER", notes = table.concat(msgs, " | "):sub(1, 300), page = o.page }
		end
		local rows = H.capture_rows(o.capture)
		local same = (o.capture.opts.prompt == level_prompt) and (#rows == level_n)
		return { result = same and "SAME" or "OTHER", same_first = rows[1] == level_first, prompt = o.capture.opts.prompt, n = #rows, want_prompt = level_prompt, want_n = level_n,
			first = rows[1] and strip_ansi(rows[1]):sub(1, 120), want_first = level_first and strip_ansi(level_first):sub(1, 120) }
	end

	local function record_page(c, row, route, o, level)
		local snap = H.snapshot()
		if not snap then return nil end
		npage = npage + 1
		local id = tostring(npage)
		vim.fn.writefile(snap.lines, outdir .. "/pages/" .. id .. ".md")
		vim.fn.writefile(H.relink(snap.lines, snap.links), outdir .. "/pages/" .. id .. ".src.md")
		local pg = { id = id, route = route, title = snap.title, ft = snap.ft, src = snap.src, dir = snap.dir,
			cursor = snap.cursor, nlines = snap.nlines, nlinks = snap.nlinks, conceallevel = snap.conceallevel, ms = o.ms,
			level = level and level.n or nil, row = row and strip_ansi(row):sub(1, 300) or nil }
		if c and row then
			local name, short = row_target(row, c.opts.prompt)
			if name then
				pg.target, pg.target_short = name, short
				local function alnum(s) return (s or ""):gsub("\\(%p)", "%1"):gsub("[`*]", ""):lower():gsub("[^%w_]", "") end
				local want = alnum(short)
				local cur = snap.lines[snap.cursor] or ""
				pg.landing_text = cur:sub(1, 200)
				pg.landing_ok = want == "" or alnum(cur):find(want, 1, true) ~= nil or alnum(snap.lines[snap.cursor + 1]):find(want, 1, true) ~= nil
			end
			pg.preview = preview_check(c, row, snap)
		end
		if level then
			pg.D = d_check(level.prompt, level.n, level.first)
		end
		OUT.pages[#OUT.pages + 1] = pg
		pcall(vim.cmd, "silent! only")
		return pg
	end

	local SKIP_ROW = { "^Update all", "^Update " }
	-- a version row is on disk when it says so ("v11.1.4 ✓") or, in a version
	-- picker that marks nothing, when a per-version docs directory of that name exists
	local disk_versions
	local function is_on_disk_version(row, marks)
		local t = strip_ansi(row):gsub("\t.*", "")
		if marks then return t:find(" ✓$") ~= nil end
		if not disk_versions then
			-- the entry's own provider directories (from its search scopes:
			-- docs/linux/v7.2/site -> docs/linux), else every provider's
			disk_versions = {}
			local droot = vim.fn.stdpath("data") .. "/docs"
			local globs = {}
			local ok, sc = pcall(docs._set_scopes, OUT.key or "")
			for _, d in ipairs(ok and sc or {}) do
				local prov = tostring(d):sub(#droot + 2):match("^([^/]+)/")
				if tostring(d):sub(1, #droot + 1) == droot .. "/" and prov and prov ~= "man" and prov ~= "std" then
					globs[#globs + 1] = droot .. "/" .. prov .. "/*"
				end
			end
			if #globs == 0 then globs = { droot .. "/*/*" } end
			for _, g in ipairs(globs) do
				for _, d in ipairs(vim.fn.glob(g, false, true)) do
					if vim.fn.isdirectory(d) == 1 then disk_versions[vim.fs.basename(d)] = true end
				end
			end
		end
		local first = (t:match("^%s*(%S+)") or ""):gsub(" ✓$", "")
		return disk_versions[first] or disk_versions[first:gsub("^v", "")] or disk_versions["v" .. first] or false
	end

	local visit
	visit = function(c, route, depth)
		local rows = H.capture_rows(c)
		local n, rf = dump_rows(c, rows)
		local level = { n = #rows, id = n, rows_file = rf, route = route, prompt = c.opts.prompt, kind = c.kind,
			previewer = H.previewer_kind(c), version = H.is_version_picker(c) and true or false, depth = depth,
			first = rows[1], opened = {}, has_ctrl_g = (c.opts.actions or {})["ctrl-g"] ~= nil, cwd = c.opts.cwd,
			header = (c.opts.fzf_opts or {})["--header"] }
		OUT.levels[#OUT.levels + 1] = level
		if c.kind ~= "exec" or #rows == 0 then return level end
		local default = default_action(c)
		if not default then
			level.no_default = true
			return level
		end
		-- the rows to open
		local cand = {}
		if level.version then
			local disk, listed = {}, 0
			local marks = false
			for _, r in ipairs(rows) do if strip_ansi(r):find(" ✓$") then marks = true break end end
			level.marks = marks
			for i, r in ipairs(rows) do
				if is_on_disk_version(r, marks) then disk[#disk + 1] = i else listed = listed + 1 end
			end
			level.listed_only = listed
			level.on_disk = #disk
			cand = disk
		else
			for i = 1, #rows do cand[#cand + 1] = i end
		end
		local pick, seen = {}, {}
		local function add(i) if i and not seen[i] then seen[i] = true pick[#pick + 1] = i end end
		if #cand > 0 then
			add(cand[1])
			add(cand[#cand])
			if #cand > 2 then
				local tries = 0
				while #pick < math.min(4, #cand) and tries < 20 do
					add(cand[rnd(#cand)])
					tries = tries + 1
				end
			end
		end
		-- every Explore source / Source API row of a version menu is opened too
		for i, r in ipairs(rows) do
			local t = strip_ansi(r)
			if t:find("^Explore source") then add(i) end
		end
		-- ctrl-g in this picker: up one level (the entry's first picker: the root menu)
		do
			local cg = (c.opts.actions or {})["ctrl-g"]
			if type(cg) == "table" then cg = cg.fn or cg[1] end
			if type(cg) == "function" and not level.sibling then
				local o = act(function() cg({}, c.opts) end, 15000)
				local cr = o.capture and H.capture_rows(o.capture) or nil
				level.up = { prompt = o.capture and o.capture.opts.prompt or nil, n = cr and #cr or nil, err = o.err, page = o.page }
				pcall(vim.cmd, "silent! only")
			elseif type(cg) ~= "function" then
				level.up = { missing = true }
			end
		end
		local descended = false
		for _, i in ipairs(pick) do
			if over_budget() then level.cut = "time budget" break end
			local row = rows[i]
			local label = strip_ansi(row):gsub("\t.*", "")
			local skip = false
			for _, pat in ipairs(SKIP_ROW) do if label:find(pat) then skip = true end end
			local rec = { i = i, label = label:sub(1, 200) }
			if skip then
				rec.outcome = "skipped (action)"
			elseif #OUT.pages >= MAX_PAGES and not label:find("^Explore source") then
				rec.outcome = "not opened (page budget)"
			else
				local o = act(function() default({ row }, c.opts) end, 90000)
				rec.ms = o.ms
				local msgs = {}
				for _, x in ipairs(o.notes) do if x.level >= vim.log.levels.WARN then msgs[#msgs + 1] = x.msg end end
				rec.notes = #msgs > 0 and table.concat(msgs, " | "):sub(1, 400) or nil
				if o.err then
					rec.outcome = "ERROR"
					rec.err = o.err:sub(1, 400)
				elseif o.src then
					rec.outcome = "source"
					OUT.src[#OUT.src + 1] = { name = o.src.name, url = o.src.url, ref = o.src.ref, route = vim.list_extend(vim.deepcopy(route), { label }) }
				elseif o.page then
					rec.outcome = "page"
					local pg = record_page(c, row, vim.list_extend(vim.deepcopy(route), { label }), o, level)
					rec.page = pg and pg.id
				elseif o.capture then
					rec.outcome = "picker"
					local r2 = vim.list_extend(vim.deepcopy(route), { label })
					if not descended and depth < 7 then
						descended = true
						local child = visit(o.capture, r2, depth + 1)
						rec.child = child.id
					else
						-- a sibling picker: its rows are checked, not opened
						local crow = H.capture_rows(o.capture)
						local cn, crf = dump_rows(o.capture, crow)
						OUT.levels[#OUT.levels + 1] = { n = #crow, id = cn, rows_file = crf, route = r2, prompt = o.capture.opts.prompt,
							kind = o.capture.kind, previewer = H.previewer_kind(o.capture), version = H.is_version_picker(o.capture) and true or false,
							depth = depth + 1, first = crow[1], opened = {}, sibling = true }
						rec.child = cn
					end
				elseif o.blocked then
					rec.outcome = "NOT_ON_DISK"
					rec.why = o.blocked
				elseif o.timed_out then
					rec.outcome = "TIMEOUT"
				else
					rec.outcome = "NOTHING"
				end
			end
			level.opened[#level.opened + 1] = rec
			pcall(vim.cmd, "silent! only")
		end
		return level
	end

	-- ── open the entry ──
	local kind, a, b = spec:match("^(%w+):([^:]*):?(.*)$")
	local start
	local rc = root_capture()
	local rrows = rc and H.capture_rows(rc) or {}
	OUT.root_n = #rrows
	local function root_row(key)
		for _, r in ipairs(rrows) do if row_key(r) == key then return r end end
	end
	OUT.kind = kind
	if kind == "root" then
		OUT.key = a
		local r = root_row(a)
		if r then start = function() rc.opts.actions.default({ r }, rc.opts) end end
		OUT.command_key = a
	elseif kind == "member" then
		OUT.key, OUT.group = b, a
		local r = root_row(a)
		if r then
			start = function()
				local o = act(function() rc.opts.actions.default({ r }, rc.opts) end, 30000)
				if not o.capture then error("group menu " .. a .. " did not open") end
				local grows = H.capture_rows(o.capture)
				local members = {}
				for _, g in ipairs(docs._root_groups or {}) do if g.key == a then members = g.members end end
				local idx = vim.fn.index(members, b) + 1
				OUT.group_rows = grows
				OUT.group_prompt = o.capture.opts.prompt
				-- the group menu lists its members in order (rows for absent providers are skipped)
				local want
				local provs = docs._search_providers()
				for _, p in ipairs(provs) do
					if p.key == b then want = (p.name:gsub("^AFL%+%+: ", ""):gsub("^Nyx: ", "")) end
				end
				OUT.group_row = want
				if not want or not vim.tbl_contains(grows, want) then error("no row for " .. b .. " in the " .. a .. " menu (idx " .. idx .. ")") end
				o.capture.opts.actions.default({ want }, o.capture.opts)
			end
		end
		OUT.command_key = b
	elseif kind == "hidden" then
		OUT.key = a
		start = function() vim.cmd("Docs " .. a) end
		OUT.command_key = a
	elseif kind == "book" then
		OUT.title = spec:sub(6)
		OUT.key = docs._book_rows and (function()
			for _, x in ipairs(docs._book_rows()) do if x.title == OUT.title then return x.key end end
		end)() or nil
		start = function()
			local br = root_row("books")
			local o = act(function() rc.opts.actions.default({ br }, rc.opts) end, 30000)
			if not o.capture then error("Books menu did not open") end
			o.capture.opts.actions.default({ OUT.title }, o.capture.opts)
		end
		OUT.command_key = OUT.key
	end

	local first_capture
	if not start then
		OUT.errors[#OUT.errors + 1] = { where = "open", err = "no such entry: " .. spec }
	elseif OUT.key == "update" then
		OUT.skipped = "action: Update all cached docs refetches every set over the network; not run"
	else
		local o = act(start, 120000)
		OUT.first = { ms = o.ms, err = o.err, blocked = o.blocked, page = o.page, picker = o.capture ~= nil, timed_out = o.timed_out }
		local msgs = {}
		for _, x in ipairs(o.notes) do msgs[#msgs + 1] = { msg = x.msg:sub(1, 300), level = x.level } end
		OUT.first.notes = msgs
		if o.err then OUT.errors[#OUT.errors + 1] = { where = "open", err = o.err } end
		if o.page then
			record_page(nil, nil, { spec }, o, nil)
		elseif o.capture then
			first_capture = o.capture
			local lv = visit(o.capture, { spec }, 1)
			OUT.first.level = lv.id
		end
	end

	-- :Docs <key> opens the same first picker as the menu row
	if OUT.command_key and OUT.key ~= "update" and kind ~= "hidden" then
		local isbook = kind == "book"
		local web = false
		for _, w in ipairs(select(2, docs._search_providers()) or {}) do if w.key == OUT.command_key then web = true end end
		if not isbook or web then
			local o = act(function() vim.cmd("Docs " .. OUT.command_key) end, 60000)
			OUT.command = { err = o.err, page = o.page, prompt = o.capture and o.capture.opts.prompt or nil,
				n = o.capture and #H.capture_rows(o.capture) or nil, want_prompt = first_capture and first_capture.opts.prompt or nil,
				want_n = OUT.levels[1] and OUT.levels[1].n or nil }
			pcall(vim.cmd, "silent! only")
		else
			OUT.command = { na = "a chapter book has no :Docs key of its own (opened from the Books menu)" }
		end
	end

	-- ctrl-g from the entry's first picker: the root menu
	if first_capture then
		local cg = (first_capture.opts.actions or {})["ctrl-g"]
		if type(cg) == "table" then cg = cg.fn or cg[1] end
		if type(cg) == "function" then
			local o = act(function() cg({}, first_capture.opts) end, 15000)
			OUT.ctrl_g = { prompt = o.capture and o.capture.opts.prompt or nil, n = o.capture and #H.capture_rows(o.capture) or nil, err = o.err }
		else
			OUT.ctrl_g = { missing = true }
		end
	end

	-- ── search: :DocsGrep / :DocsFile / :DocsSymbol <key> ──
	local sname = OUT.key
	if kind == "book" and not sname then
		-- a chapter book without a key of its own: its directory's name (books/<module>/<slug>)
		for _, pg in ipairs(OUT.pages) do
			local d = pg.dir ~= vim.NIL and pg.dir or pg.src
			if d and d ~= vim.NIL then
				sname = tostring(d):match("/books/[^/]+/([^/]+)") or vim.fs.basename(d)
				OUT.search_name_from = "page dir"
				break
			end
		end
	end
	if sname and OUT.key ~= "update" and OUT.key ~= "list" then
		local S = OUT.search
		S.name = sname
		local okS, scopes = pcall(docs._set_scopes, sname)
		S.scopes = okS and scopes or nil
		S.scopes_err = (not okS) and tostring(scopes) or nil
		local scope_arg = S.scopes and docs._set_scope_arg(sname) or nil
		local function plain(s) return ((s or ""):gsub("\\(%p)", "%1"):gsub("`", ""):gsub("%*%*", ""):gsub("__", "")) end
		-- the file universe of the scope (what rg searches)
		local universe
		local function in_universe(path)
			if not universe then
				universe = {}
				local ok, tpl = pcall(docs._grep_cmd, "PLACEHOLDERQ", scope_arg)
				if ok then
					local fc = tpl:gsub("%-e 'PLACEHOLDERQ'", "--files"):gsub(" %-%-multiline", ""):gsub(" 2>&1$", "")
					for _, f in ipairs(H.shell_lines(fc .. " 2>/dev/null")) do universe[vim.fs.normalize(f)] = true end
				end
			end
			return universe[vim.fs.normalize(path)] == true
		end
		local function pipeline_rows(q)
			local cmd = docs._grep_pipeline(q, scope_arg, { header = true })
			local out = H.shell_lines(cmd)
			local rows, header = {}, nil
			for i, l in ipairs(out) do
				local f = vim.split(l, "\t", { plain = true })
				if i == 1 and (f[2] == nil or f[2] == "" or f[2] == "n" or f[2] == "x") and not f[3] then
					header = strip_ansi(f[1])
				elseif f[2] == "n" or f[2] == "x" or (f[3] or "") == "" then
					if i == 1 then header = strip_ansi(f[1]) else rows[#rows + 1] = { msg = strip_ansi(f[1]), kind = f[2] } end
				else
					rows[#rows + 1] = { line = l, disp = strip_ansi(f[1]):sub(1, 200), kind = f[2], path = f[3], lnum = tonumber(f[4]), title = f[7] }
				end
			end
			return rows, header, out[1]
		end
		if S.scopes then
			-- :DocsFile <key>: the real picker's rows and options
			local fcap
			do
				local o = act(function() vim.cmd("DocsFile " .. sname) end, 60000)
				if o.capture then
					fcap = o.capture
					local frows = H.capture_rows(o.capture)
					local _, ff = dump_rows(o.capture, frows)
					S.file = { rows_file = ff, n = #frows, prompt = o.capture.opts.prompt, rows = frows }
				else
					local msgs = {}
					for _, x in ipairs(o.notes) do msgs[#msgs + 1] = x.msg end
					S.file = { err = o.err or ("no picker: " .. table.concat(msgs, " | ")) }
				end
			end
			-- the page to look for: the first browsed page whose file is in the scope
			local target
			local browsed_in_scope = false
			for _, pg in ipairs(OUT.pages) do
				if pg.src and pg.src ~= vim.NIL and vim.fn.filereadable(pg.src) == 1 and in_universe(pg.src) then
					target = pg
					browsed_in_scope = true
					break
				end
			end
			S.browsed_in_scope = browsed_in_scope
			if not target then
				-- a rendered page (man: no file of its own in the scope)
				for _, pg in ipairs(OUT.pages) do
					if pg.src == nil or pg.src == vim.NIL or tostring(pg.src):find("/.webcache/local/", 1, true) then target = pg break end
				end
			end
			if not target and fcap and S.file.rows and #S.file.rows > 0 then
				-- none of the browsed pages is in the scope (a versioned entry
				-- searches its newest version): a page opened from :DocsFile <key>
				local frows = S.file.rows
				local row = frows[math.max(1, math.floor((#frows + 1) / 2))]
				local d = default_action(fcap)
				if d then
					local o = act(function() d({ row }, fcap.opts) end, 60000)
					if o.page then
						target = record_page(fcap, row, { ":DocsFile " .. sname, strip_ansi(row):gsub("\t.*", "") }, o, nil)
						S.target_from = "DocsFile"
					end
				end
			end
			if S.file then S.file.rows = nil end
			if target then
				if S.file and target.src and target.src ~= vim.NIL then
					local okE, entries, map = pcall(docs._file_entries, scope_arg)
					if okE then
						for _, dd in ipairs(entries) do
							local info = map[dd]
							if info and info.path and vim.fs.normalize(info.path) == vim.fs.normalize(target.src) then
								S.file.entry = strip_ansi(dd)
								break
							end
						end
					end
				end
				local lines = vim.fn.readfile(outdir .. "/pages/" .. target.id .. ".md")
				S.page = target.id
				S.page_src = target.src
				S.page_in_scope = target.src and target.src ~= vim.NIL and in_universe(target.src) or false
				-- title: the first heading, else the viewer's title
				local title = target.title
				for i = 1, math.min(#lines, 20) do
					local h = lines[i]:match("^#%s+(.+)$")
					if h then title = h break end
				end
				if title == target.title then
					for i = 1, math.min(#lines, 20) do
						local h = lines[i]:match("^##+%s+(.+)$")
						if h then title = h break end
					end
				end
				title = vim.trim(plain(title):gsub("%s*%[source%]$", ""))
				-- a distinctive phrase: five words from a prose line in the middle
				local fence, prose = false, {}
				for i, l in ipairs(lines) do
					if l:match("^%s*```") or l:match("^%s*~~~") then fence = not fence
					elseif not fence and not l:match("^%s*#") and not l:find("|", 1, true) and #l > 40 then prose[#prose + 1] = i end
				end
				local phrase, pline
				local mid = math.floor(#prose / 2)
				for k = 0, #prose - 1 do
					local i = prose[((mid + k) % math.max(1, #prose)) + 1]
					local seg = i and plain(lines[i]):match("%f[%a](%a%a+ %a+ %a+ %a+ %a%a+)")
					if seg and #seg >= 18 then phrase, pline = seg, i break end
				end
				S.title, S.phrase, S.phrase_line = title, phrase, pline
				-- what the live picker runs, its rows, the page's rank; Enter on the page's hit
				local function run_query(q, want_line)
					local r = { q = q }
					local t0 = hr()
					local ok, rows, header = pcall(pipeline_rows, q)
					r.ms = ms_since(t0)
					if not ok then r.err = tostring(rows) return r end
					r.header = header
					r.n = 0
					local foreign = {}
					local own
					for _, row in ipairs(rows) do
						if row.path then
							r.n = r.n + 1
							if not in_universe(row.path) and #foreign < 5 then foreign[#foreign + 1] = row.path end
							local hit = false
							local rendered = not (target.src and target.src ~= vim.NIL) or target.src:find("/.webcache/local/", 1, true)
							if target.src and target.src ~= vim.NIL and vim.fs.normalize(row.path) == vim.fs.normalize(target.src) then
								hit = true
							elseif rendered and row.title and row.title ~= "" and row.title == target.title then
								-- a page rendered from its source (man): the hit is that source
								hit = true
							elseif rendered then
								local okf, fl = pcall(vim.fn.readfile, row.path, "", 6)
								fl = okf and docs._delink(fl) or {}
								hit = #fl > 0 and vim.deep_equal(vim.list_slice(fl, 1, 4), vim.list_slice(lines, 1, 4))
							end
							if hit and not own then own = row r.rank = r.n end
						end
					end
					r.foreign = foreign
					r.rows_top = {}
					for i = 1, math.min(5, #rows) do r.rows_top[i] = rows[i].disp or rows[i].msg end
					if own then
						r.hit = { disp = own.disp, lnum = own.lnum, path = own.path }
						-- Enter on that hit, through the real :DocsGrep picker's action
						local nc = #R.captures
						local bb = vim.api.nvim_create_buf(false, true)
						vim.api.nvim_buf_call(bb, function() pcall(vim.cmd, "DocsGrep " .. sname) end)
						pcall(vim.api.nvim_buf_delete, bb, { force = true })
						local c = #R.captures > nc and R.captures[#R.captures] or nil
						if c and c.kind == "live" then
							local pv
							local cls = H.docs_previewer_class(c.opts.previewer)
							if cls then pv = H.preview_for(cls, own.line) end
							local o = act(function() c.opts.actions.default({ own.line }, c.opts) end, 30000)
							local vb, vw = H.viewer()
							if o.page and vb then
								local cur = vim.api.nvim_win_get_cursor(vw)[1]
								local pl = vim.api.nvim_buf_get_lines(vb, 0, -1, false)
								r.open_line = cur
								r.open_text = (pl[cur] or ""):sub(1, 200)
								local qk = q:lower():gsub("%s+", " ")
								local near = false
								for k = math.max(1, cur - 2), math.min(#pl, cur + 2) do
									local t = plain(pl[k] or ""):lower():gsub("%s+", " ")
									if t:find(qk:sub(1, 14), 1, true) then near = true end
								end
								r.landed_near = near
								if pv then
									local l = pv.line or 1
									local pa, pb = {}, {}
									for k = -2, 2 do pa[#pa + 1] = pv.lines[l + k] or "" pb[#pb + 1] = pl[cur + k] or "" end
									r.preview_same = vim.deep_equal(pa, pb)
									if not r.preview_same then r.preview_ctx, r.page_ctx = pa, pb end
								end
							else
								local msgs = {}
								for _, x in ipairs(o.notes) do msgs[#msgs + 1] = x.msg end
								r.open_err = o.err or ("did not open: " .. table.concat(msgs, " | "))
							end
							pcall(vim.cmd, "silent! only")
						else
							r.open_err = "no live :DocsGrep picker"
						end
					end
					return r
				end
				if #title >= 3 then S.grep_title = run_query(title:sub(1, 70)) end
				if phrase then S.grep_phrase = run_query(phrase) end
			end
			-- :DocsSymbol <key>
			local has_index = false
			for _, sc in ipairs(S.scopes) do
				local vdir = sc:gsub("/site$", "")
				for _, f in ipairs({ sc .. "/symbols.tsv", vdir .. "/symbols.tsv", vdir .. "/api/symbols.tsv", vdir .. "/site/symbols.tsv", sc .. "/api-index.tsv" }) do
					if vim.fn.filereadable(f) == 1 then has_index = true end
				end
			end
			S.symbol = { has_index = has_index }
			local o = act(function() vim.cmd("DocsSymbol " .. sname) end, 120000)
			if o.capture then
				local srows = H.capture_rows(o.capture)
				local sn, sf = dump_rows(o.capture, srows)
				S.symbol.n = #srows
				S.symbol.kind = o.capture.kind
				S.symbol.rows_file = sf
				S.symbol.opened = {}
				local default = default_action(o.capture)
				for i = 1, math.min(3, #srows) do
					if default and not over_budget() then
						local row = srows[i]
						local oo = act(function() default({ row }, o.capture.opts) end, 30000)
						local rec = { row = strip_ansi(row):gsub("\t.*", ""):sub(1, 200) }
						local name, short = row_target(row, "symbol")
						rec.name = short
						local vb, vw = H.viewer()
						if oo.page and vb then
							local cur = vim.api.nvim_win_get_cursor(vw)[1]
							local pl = vim.api.nvim_buf_get_lines(vb, 0, -1, false)
							local function alnum(s) return (s or ""):gsub("\\(%p)", "%1"):gsub("[`*]", ""):lower():gsub("[^%w_]", "") end
							local want = alnum(short)
							rec.line = cur
							rec.text = (pl[cur] or ""):sub(1, 200)
							local rkind = strip_ansi(row):match("%(([%w:._ -]+)%)") or ""
							rec.kind = rkind
							if rkind:find("label") or rkind:find("doc") or rkind:find("term") or rkind:find("keyword") or rkind:find("opcode") then
								-- a label / document / term row names a section: it lands on that section's heading
								rec.ok = (pl[cur] or ""):match("^#+%s") ~= nil
								rec.alias = true
							elseif rkind:match("^man ") and cur == 1 then
								-- a man page row opens the page at its top; the name is in its NAME / SYNOPSIS
								local top = table.concat(vim.list_slice(pl, 1, 40), "\n")
								rec.ok = top:find(short, 1, true) ~= nil
								rec.alias = true
							elseif want == "" then
								-- a name of punctuation only (`[`, `::`): the raw text
								rec.ok = (pl[cur] or ""):find(short, 1, true) ~= nil or (pl[cur + 1] or ""):find(short, 1, true) ~= nil
							else
								rec.ok = alnum(pl[cur]):find(want, 1, true) ~= nil or alnum(pl[cur + 1]):find(want, 1, true) ~= nil
							end
						else
							local msgs = {}
							for _, x in ipairs(oo.notes) do msgs[#msgs + 1] = x.msg end
							rec.err = oo.err or ("did not open: " .. table.concat(msgs, " | "):sub(1, 300))
						end
						S.symbol.opened[#S.symbol.opened + 1] = rec
						pcall(vim.cmd, "silent! only")
					end
				end
			else
				local msgs = {}
				for _, x in ipairs(o.notes) do msgs[#msgs + 1] = x.msg end
				S.symbol.err = o.err or ("no picker: " .. table.concat(msgs, " | "):sub(1, 300))
			end
			-- negative: a made-up word shows the No-match header
			local okN, nrows, nheader, first = pcall(pipeline_rows, "zzqqxx")
			S.nomatch = okN and { header = nheader, first = first and strip_ansi(first):sub(1, 300), n = #vim.tbl_filter(function(x) return x.path ~= nil end, nrows) } or { err = tostring(nrows) }
		else
			-- :DocsGrep <key> with an unknown set: what the command says
			local nn = #R.notes
			pcall(vim.cmd, "DocsGrep " .. sname)
			local msgs = {}
			for i = nn + 1, #R.notes do msgs[#msgs + 1] = R.notes[i].msg end
			S.unresolved_msg = table.concat(msgs, " | "):sub(1, 400)
		end
	end

	-- negative: :Docs <key> with a typo -> one clear message, no picker
	if OUT.command_key then
		local typo = OUT.command_key .. "zq"
		local nn, nc = #R.notes, #R.captures
		local ok, err = pcall(vim.cmd, "Docs " .. typo)
		vim.wait(200, function() return false end, 20)
		local msgs = {}
		for i = nn + 1, #R.notes do msgs[#msgs + 1] = { msg = R.notes[i].msg:sub(1, 300), level = R.notes[i].level } end
		OUT.typo = { typed = typo, notes = msgs, pickers = #R.captures - nc, err = (not ok) and tostring(err) or nil }
	end

	OUT.blocked = R.blocked
	OUT.seconds = (hr() - T0) / 1e9
	OUT.budget_hit = over_budget()
	finish(outdir .. "/result.json", OUT)
end

-- route docs_dump's walkall hook here, then run the harness
_G.dofile = function(p)
	if type(p) == "string" and p:match("docs_walk_all%.lua$") then
		return function(H) body(H) end
	end
	return real_dofile(p)
end
_G.arg = { "walkall", "-", "-" }
real_dofile(config .. "/Resources/tools/docs_dump.lua")
