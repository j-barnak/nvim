-- The nvim side of docs_invariants.py: the :DocsFile / :DocsGrep / :DocsSymbol
-- pickers and the menus of ONE :Docs entry, through the real code paths of
-- lua/config/docs.lua, for checks generated from ground truth.
--
--   nvim --headless -l Resources/tools/docs_invariants.lua collect <key> <spec|-> <workdir>
--   nvim --headless -l Resources/tools/docs_invariants.lua act     <key> <spec|-> <workdir>
--
-- It runs INSIDE the docs_dump.lua harness the way tests/root_entry_probe.lua
-- does: this file sets `arg`, routes docs_dump's `walkall` hook (its dofile
-- of docs_walk_all.lua) here and runs docs_dump.lua, so fzf-lua's
-- fzf_exec / fzf_live are the harness's recorders (every picker is captured
-- with the options docs_fzf_exec really gave it), vim.notify is recorded,
-- config.src.open is recorded, and nothing is built, cloned or downloaded.
--
-- collect: resolves the key to its menu spec (root:/member:/book:/hidden:),
--   the set name and scopes (M._set_scopes / M._set_scope_arg), then runs
--   :DocsFile <set>, :DocsSymbol <set> and :DocsGrep <set> and writes their
--   rows (rows files, as fzf reads them) and fzf options, the live :DocsGrep
--   command (checked equal to M._grep_pipeline), the regex-mode and global
--   pipeline templates and the live :DocsSymbol command -> <workdir>/collect.json.
-- act: reads <workdir>/acts.json (rows chosen by docs_invariants.py) and
--   presses Enter on them through each picker's own default action:
--   :DocsFile rows (the page opened, its file, the picker's preview of the
--   row vs the page), :DocsSymbol rows (landing line), :DocsGrep rows (from the
--   real pipeline's output: landing line, preview vs page); then walks the
--   entry's menus (every row of a level up to a bound, else a seeded sample;
--   one level per distinct picker) -> <workdir>/act.json.
local config = vim.fn.stdpath("config")
local real_dofile = dofile
local PHASE, KEY, SPEC, WORK = arg[1], arg[2], arg[3], arg[4]

local function body(H)
	local docs, R = H.docs, H.R
	local hr = vim.uv.hrtime
	local function ms_since(t) return math.floor((hr() - t) / 1e6) end
	local function strip_ansi(s) return (tostring(s):gsub("\27%[[%d;]*m", "")) end
	local function rjson(f)
		local ok, l = pcall(vim.fn.readfile, f)
		if not ok then return nil end
		local ok2, v = pcall(vim.json.decode, table.concat(l, "\n"))
		return ok2 and v or nil
	end
	local function wjson(f, obj)
		local ok, s = pcall(vim.json.encode, H.json_safe(obj))
		if not ok then s = vim.json.encode({ error = "json: " .. tostring(s) }) end
		vim.fn.writefile({ s }, f)
	end

	-- nothing is built, cloned or downloaded (on top of docs_dump's own refusals)
	local DENY = {
		"_build%.py", "docsbuild%.py", "src_prepare%.py", "git[^\n]* clone", "git[^\n]* fetch", "git[^\n]* pull",
		"%f[%w]curl%f[%W]", "%f[%w]wget%f[%W]",
	}
	local function denied(cmd)
		local s = type(cmd) == "table" and table.concat(vim.tbl_map(tostring, cmd), " ") or tostring(cmd)
		for _, d in ipairs(DENY) do
			if s:find(d) then
				R.blocked[#R.blocked + 1] = { why = "refused: " .. d, cmd = s:sub(1, 300) }
				return true
			end
		end
	end
	local sys0 = vim.system
	vim.system = function(cmd, opts, on_exit)
		if type(opts) == "function" then on_exit, opts = opts, nil end
		if denied(cmd) then
			local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED by docs_invariants" }
			if on_exit then vim.schedule(function() on_exit(res) end) end
			return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end, write = function() end }
		end
		return sys0(cmd, opts, on_exit)
	end
	for _, f in ipairs({ "jobstart", "termopen" }) do
		local f0 = vim.fn[f]
		vim.fn[f] = function(cmd, o, ...)
			if denied(cmd) then
				if type(o) == "table" and type(o.on_exit) == "function" then vim.schedule(function() pcall(o.on_exit, -1, 1, "exit") end) end
				return -1
			end
			return f0(cmd, o, ...)
		end
	end
	vim.ui.select = function(items, _, cb)
		R.notes[#R.notes + 1] = { msg = "ui.select refused: " .. table.concat(vim.tbl_map(tostring, items or {}), " / "):sub(1, 200), level = 2 }
		vim.schedule(function() cb(nil, nil) end)
	end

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
			if not vim.wait(timeout or 30000, changed, 5) then timed_out = true end
		end
		vim.wait(20, function() return false end, 5) -- scheduled jumps land
		local out = { err = (not ok) and tostring(err) or nil, notes = {}, ms = ms_since(t0), timed_out = timed_out }
		for i = nn + 1, #R.notes do out.notes[#out.notes + 1] = R.notes[i].msg:sub(1, 300) end
		if #R.blocked > nb then out.blocked = R.blocked[#R.blocked].why end
		if #R.src_opens > ns then out.src = R.src_opens[#R.src_opens] end
		if ready() then out.page = true end
		if #R.captures > nc then out.capture = R.captures[#R.captures] end
		return out
	end
	local function default_action(c)
		local d = c and c.opts.actions and (c.opts.actions.default or c.opts.actions["enter"])
		if type(d) == "table" then d = d.fn or d[1] end
		return type(d) == "function" and d or nil
	end
	local function gc()
		pcall(vim.cmd, "silent! only")
		local shown = {}
		for _, w in ipairs(vim.api.nvim_list_wins()) do shown[vim.api.nvim_win_get_buf(w)] = true end
		for _, b in ipairs(vim.api.nvim_list_bufs()) do
			if not shown[b] and vim.api.nvim_buf_get_name(b):match("^docs://") then
				pcall(vim.api.nvim_buf_delete, b, { force = true })
				docs._links[b] = nil
			end
		end
		if #R.captures > 40 then
			for i = 1, #R.captures - 40 do
				if R.captures[i].entries ~= nil then R.captures[i] = { kind = R.captures[i].kind, opts = {} } end
			end
		end
	end

	-- ── the entry: spec, set name, scopes ───────────────────────────────
	local function root_capture()
		local nc = #R.captures
		docs.open()
		return R.captures[nc + 1]
	end
	local function row_key(row)
		local k = tostring(row):match("\27%[90m(%S+)")
		if k then return (k:gsub("\27%[[%d;]*m", "")) end
		return strip_ansi(row):match("%s%s+(%S+)")
	end
	local rc = root_capture()
	local rrows = rc and H.capture_rows(rc) or {}
	local function root_row(key)
		for _, r in ipairs(rrows) do if row_key(r) == key then return r end end
	end
	local spec = (SPEC and SPEC ~= "-" and SPEC ~= "") and SPEC or nil
	if not spec then
		if root_row(KEY) then
			spec = "root:" .. KEY
		end
		for _, g in ipairs(docs._root_groups or {}) do
			if not spec and vim.tbl_contains(g.members or {}, KEY) then spec = "member:" .. g.key .. ":" .. KEY end
		end
		for _, b in ipairs(docs._book_rows and docs._book_rows() or {}) do
			if not spec and b.key == KEY then spec = "book:" .. b.title end
		end
		spec = spec or ("hidden:" .. KEY)
	end
	local kind, a, b = spec:match("^(%w+):([^:]*):?(.*)$")
	local sname = KEY
	local book_title
	if kind == "book" then
		book_title = spec:sub(6)
		for _, x in ipairs(docs._book_rows and docs._book_rows() or {}) do
			if x.title == book_title and x.key then sname = x.key end
		end
	elseif kind == "member" then
		sname = b
	elseif kind == "root" or kind == "hidden" then
		sname = a
	end
	-- the function that opens the entry from the menu (its first picker / page)
	local function start_fn()
		if kind == "root" then
			local r = root_row(a)
			if r then return function() rc.opts.actions.default({ r }, rc.opts) end end
		elseif kind == "member" then
			local r = root_row(a)
			if r then
				return function()
					local o = act(function() rc.opts.actions.default({ r }, rc.opts) end, 30000)
					if not o.capture then error("group menu " .. a .. " did not open") end
					local want
					for _, p in ipairs((docs._search_providers())) do
						if p.key == b then want = (p.name:gsub("^AFL%+%+: ", ""):gsub("^Nyx: ", "")) end
					end
					local grows = H.capture_rows(o.capture)
					if not want or not vim.tbl_contains(grows, want) then error("no row for " .. b .. " in the " .. a .. " menu") end
					o.capture.opts.actions.default({ want }, o.capture.opts)
				end
			end
		elseif kind == "hidden" then
			return function() vim.cmd("Docs " .. a) end
		elseif kind == "book" then
			return function()
				local br = root_row("books")
				local o = act(function() rc.opts.actions.default({ br }, rc.opts) end, 30000)
				if not o.capture then error("Books menu did not open") end
				o.capture.opts.actions.default({ book_title }, o.capture.opts)
			end
		end
	end

	local okS, scopes = pcall(docs._set_scopes, sname)
	scopes = (okS and type(scopes) == "table") and scopes or nil
	local scope_arg = scopes and docs._set_scope_arg(sname) or nil

	-- run a command in a scratch buffer, return the picker it opened
	local function command_capture(cmd, timeout)
		local o
		local bb = vim.api.nvim_create_buf(false, true)
		vim.api.nvim_buf_call(bb, function() o = act(function() vim.cmd(cmd) end, timeout or 120000) end)
		pcall(vim.api.nvim_buf_delete, bb, { force = true })
		return o
	end
	local function rows_out(c, name)
		-- the rows exactly as fzf reads them: a "cat '<file>'" command is that file
		local f
		if type(c.entries) == "string" then
			-- a list read by fzf ("cat '<file>'") or ranked per keystroke by
			-- docs_grep_fmt.py list '<file>' <kind> <query>: that file
			f = c.entries:match("^cat '([^']+)'$") or c.entries:match("docs_grep_fmt%.py' list '([^']+)'")
		end
		if not f then
			f = WORK .. "/" .. name .. ".rows"
			vim.fn.writefile(H.capture_rows(c), f)
		end
		local fo = {}
		for k, v in pairs(c.opts.fzf_opts or {}) do fo[k] = v end
		return { rows_file = f, fzf_opts = fo, prompt = c.opts.prompt, kind = c.kind,
			previewer = H.previewer_kind(c), has_default = default_action(c) ~= nil }
	end
	local function note_msgs(o)
		local t = {}
		for _, m in ipairs(o.notes or {}) do t[#t + 1] = m end
		return table.concat(t, " | ")
	end
	local Q = "QQINVQQ"
	local function template(cmd)
		local s, n = cmd:gsub(vim.pesc("'" .. Q .. "'"), "<query>")
		return n == 1 and s or nil
	end
	local caps = {}
	local function open_pickers(want)
		if not scopes then return end
		if want.file then caps.file = command_capture("DocsFile " .. sname) end
		if want.symbol then caps.symbol = command_capture("DocsSymbol " .. sname) end
		if want.grep then caps.grep = command_capture("DocsGrep " .. sname) end
	end

	if PHASE == "collect" then
		local OUT = { key = KEY, spec = spec, sname = sname, scopes = scopes, scope_arg = scope_arg,
			-- (the overlays canaries use: NVIM_DOCS_FROZEN / NVIM_DOCS_DATA, as docs_dump.lua reads them)
			frozen_root = os.getenv("NVIM_DOCS_FROZEN") or (vim.fn.stdpath("config") .. "/Resources/docs"),
			data_root = os.getenv("NVIM_DOCS_DATA") or (vim.fn.stdpath("data") .. "/docs"),
			roots_n = #rrows, errors = {} }
		if not scopes then
			local o = command_capture("DocsGrep " .. sname, 10000)
			OUT.unresolved = note_msgs(o)
			OUT.unresolved_picker = o.capture ~= nil
		else
			local t0 = hr()
			open_pickers({ file = true, symbol = true, grep = true })
			local o = caps.file
			if o.capture and (o.capture.kind == "exec" or (type(o.capture.entries) == "string" and o.capture.entries:find("docs_grep_fmt%.py' list '"))) then
				OUT.file = rows_out(o.capture, "file")
			else
				OUT.file = { err = o.err or ("no picker: " .. note_msgs(o)) }
			end
			OUT.file.ms = o.ms
			o = caps.symbol
			if o.capture then
				if o.capture.kind == "exec" or (type(o.capture.entries) == "string" and o.capture.entries:find("docs_grep_fmt%.py' list '")) then
					OUT.symbol = rows_out(o.capture, "symbol")
				else
					OUT.symbol = { kind = o.capture.kind, live = type(o.capture.entries) == "string" and o.capture.entries or nil }
				end
			else
				OUT.symbol = { err = o.err, notes = note_msgs(o) }
			end
			OUT.symbol.ms = o.ms
			o = caps.grep
			OUT.grep = { ms = o.ms }
			if o.capture and o.capture.kind == "live" and type(o.capture.entries) == "string" then
				local live = o.capture.entries
				local pipe, _, ctxfile = docs._grep_pipeline(Q, scope_arg, { header = true })
				OUT.grep.live = live
				OUT.grep.pipeline_same = (live:gsub("<query>", function() return "'" .. Q .. "'" end)) == pipe
				OUT.grep.pipeline = template(pipe)
				OUT.grep.ctx = ctxfile
				OUT.grep.fzf_opts = o.capture.opts.fzf_opts
				OUT.grep.prompt = o.capture.opts.prompt
				OUT.grep.previewer = H.previewer_kind(o.capture)
				local rx = docs._grep_pipeline(Q, scope_arg, { header = true, regex = true })
				OUT.grep.regex = template(rx)
				local gl, _, gctx = docs._grep_pipeline(Q, nil, { header = true })
				OUT.grep.global = template(gl)
				OUT.grep.global_ctx = gctx
			else
				OUT.grep.err = o.err or ("no live picker: " .. note_msgs(o))
			end
			if docs._symbols_live_cmd then
				local ok, s = pcall(docs._symbols_live_cmd)
				OUT.symlive = ok and s or nil
			end
			OUT.collect_ms = ms_since(t0)
		end
		OUT.blocked = R.blocked
		wjson(WORK .. "/collect.json", OUT)
		return
	end

	-- ── act ───────────────────────────────────────────────────────────────
	local A = rjson(WORK .. "/acts.json") or {}
	local OUT = { key = KEY, spec = spec, file = {}, symbol = {}, grep = {}, menus = { levels = {}, rows = {} } }
	local T0 = hr()
	local function over(budget) return (hr() - T0) / 1e9 > budget end
	open_pickers({ file = A.file and #A.file > 0, symbol = A.symbol and #A.symbol > 0, grep = A.grep and #A.grep > 0 })

	local function snap_lines()
		local s = H.snapshot()
		return s
	end
	-- the picker's preview of `row` vs the page: whole page (`full`), or the
	-- seven lines around the preview's line and the cursor
	local function preview_vs(c, row, snap, full)
		local pk = H.previewer_kind(c)
		if pk ~= "docs" then return { result = "NONE", kind = pk } end
		local cls = H.docs_previewer_class(c.opts.previewer)
		local pv, perr
		if cls then pv, perr = H.preview_for(cls, row) end
		if not pv then return { result = "NO_PREVIEW", err = perr } end
		if full or pv.kind == "raw-file" then
			local d = H.compare(pv.lines, snap.lines)
			if not d then return { result = "SAME", kind = pv.kind } end
			if #pv.lines < #snap.lines and pv.kind ~= "raw-file" then
				-- a long page is previewed as a window (around its line): that
				-- window, line for line, against the page around the cursor
				local off = snap.cursor - (pv.line or 1)
				local bad
				for i = 1, #pv.lines do
					if pv.lines[i] ~= snap.lines[i + off] then bad = i break end
				end
				if not bad then return { result = "SAME", kind = pv.kind, window = #pv.lines } end
				return { result = "DIFFERS", kind = pv.kind, line = bad + off, preview = (pv.lines[bad] or ""):sub(1, 160),
					page = (snap.lines[bad + off] or ""):sub(1, 160), npreview = #pv.lines, npage = #snap.lines, window = true }
			end
			return { result = "DIFFERS", kind = pv.kind, line = d.line, preview = (d.preview or ""):sub(1, 160),
				page = (d.page or ""):sub(1, 160), npreview = d.npreview, npage = d.npage }
		end
		local pl, cl = pv.line or 1, snap.cursor
		local x, y = {}, {}
		for k = -3, 3 do x[#x + 1] = pv.lines[pl + k] or "" y[#y + 1] = snap.lines[cl + k] or "" end
		if vim.deep_equal(x, y) then return { result = "SAME", kind = pv.kind, pline = pl } end
		return { result = "DIFFERS", kind = pv.kind, pline = pl, cursor = cl, preview = x[4]:sub(1, 160), page = y[4]:sub(1, 160) }
	end
	local function open_row(c, row, budget)
		local d = default_action(c)
		if not d then return { err = "no default action" } end
		local o = act(function() d({ row }, c.opts) end, budget or 30000)
		local r = { ms = o.ms, err = o.err, blocked = o.blocked, timed_out = o.timed_out or nil }
		if #o.notes > 0 then r.notes = table.concat(o.notes, " | "):sub(1, 300) end
		if o.page then
			local s = snap_lines()
			if s then
				r.page = true
				r.src = s.src
				r.title = s.title
				r.ft = s.ft
				r.cursor = s.cursor
				r.nlines = s.nlines
				r.text = (s.lines[s.cursor] or ""):sub(1, 300)
				r.next = (s.lines[s.cursor + 1] or ""):sub(1, 300)
				r.top = table.concat(vim.list_slice(s.lines, 1, 40), "\n"):sub(1, 4000)
				r._snap = s
			end
		elseif o.capture then
			r.picker = o.capture.opts.prompt or "?"
		elseif o.src then
			r.source = true
		end
		return r
	end

	-- :DocsFile rows
	local cf = caps.file and caps.file.capture
	for i, row in ipairs(A.file or {}) do
		if over(A.budget or 300) then OUT.cut = "time budget (file opens)" break end
		local r = cf and open_row(cf, row) or { err = "no :DocsFile picker" }
		r.i = i
		if r._snap then
			r.preview = preview_vs(cf, row, r._snap, A.file_full_preview ~= false)
			r._snap = nil
		end
		OUT.file[#OUT.file + 1] = r
		gc()
	end
	-- :DocsSymbol rows
	local cs = caps.symbol and caps.symbol.capture
	for i, row in ipairs(A.symbol or {}) do
		if over(A.budget or 300) then OUT.cut = "time budget (symbol opens)" break end
		local r = cs and open_row(cs, row) or { err = "no :DocsSymbol list picker" }
		r.i = i
		if r._snap then
			r.preview = preview_vs(cs, row, r._snap, false)
			r._snap = nil
		end
		r.top = nil
		OUT.symbol[#OUT.symbol + 1] = r
		gc()
	end
	-- :DocsGrep rows (lines of the real pipeline's output)
	local cg = caps.grep and caps.grep.capture
	for i, g in ipairs(A.grep or {}) do
		if over(A.budget or 300) then OUT.cut = "time budget (grep opens)" break end
		local r = cg and open_row(cg, g.row) or { err = "no :DocsGrep picker" }
		r.i, r.q = i, g.q
		if r._snap then
			r.preview = preview_vs(cg, g.row, r._snap, false)
			r._snap = nil
		end
		r.top = nil
		OUT.grep[#OUT.grep + 1] = r
		gc()
	end

	-- ── menus: every level of the entry ──────────────────────────────────
	local M_ = A.menus
	if M_ and M_.run then
		local seed = tonumber(M_.seed) or 1
		local st = seed
		for ch in spec:gmatch(".") do st = (st * 31 + ch:byte()) % 2147483647 end
		local function rnd(n)
			st = (st * 1103515245 + 12345) % 2147483648
			return (st % n) + 1
		end
		local ALL, SAMPLE, MAXD, BUDGET = M_.all or 40, M_.sample or 8, M_.depth or 6, (M_.budget or 120)
		local T1 = hr()
		local function mover() return (hr() - T1) / 1e9 > BUDGET end
		local nlevel = 0
		local seen_sig = {}
		-- (and the "Yes" of a confirmation that starts a long background job,
		-- pydoc's "Render all N modules …?  Yes"; its "No" is still walked)
		local SKIP = { "^Update all", "^Update ", "^Render all %d+ modules .*Yes$", "^Stop rendering" }
		local visit
		visit = function(c, route, depth)
			local rows = H.capture_rows(c)
			nlevel = nlevel + 1
			local rf = WORK .. "/menu_" .. nlevel .. ".rows"
			vim.fn.writefile(vim.tbl_map(tostring, rows), rf)
			local fo = {}
			for k, v in pairs(c.opts.fzf_opts or {}) do fo[k] = v end
			local level = { id = nlevel, route = route, prompt = c.opts.prompt, kind = c.kind, n = #rows, rows_file = rf,
				fzf_opts = fo, previewer = H.previewer_kind(c), version = H.is_version_picker(c) and true or false,
				depth = depth, opened = {}, has_ctrl_g = (c.opts.actions or {})["ctrl-g"] ~= nil }
			OUT.menus.levels[#OUT.menus.levels + 1] = level
			if c.kind ~= "exec" or #rows == 0 then return level end
			local sig = (c.opts.prompt or "") .. "|" .. #rows .. "|" .. tostring(rows[1]) .. "|" .. tostring(rows[#rows])
			if seen_sig[sig] then level.repeat_of = seen_sig[sig] return level end
			seen_sig[sig] = nlevel
			local default = default_action(c)
			if not default then level.no_default = true return level end
			local pick, seen = {}, {}
			local function add(i) if i and i >= 1 and i <= #rows and not seen[i] then seen[i] = true pick[#pick + 1] = i end end
			if #rows <= ALL then
				for i = 1, #rows do add(i) end
			else
				add(1) add(#rows)
				local tries = 0
				while #pick < SAMPLE + 2 and tries < 200 do add(rnd(#rows)) tries = tries + 1 end
				level.sampled = #pick
			end
			table.sort(pick)
			local descended = 0
			for _, i in ipairs(pick) do
				if mover() then level.cut = "time budget" OUT.menus.cut = true break end
				local row = rows[i]
				local label = strip_ansi(row):gsub("\t.*", "")
				local rec = { level = level.id, i = i, label = label:sub(1, 200) }
				local skip = false
				for _, p in ipairs(SKIP) do if label:find(p) then skip = true end end
				if skip then
					rec.outcome = "skipped (action)"
				else
					local o = act(function() default({ row }, c.opts) end, 60000)
					rec.ms = o.ms
					local warn = {}
					for _, m in ipairs(o.notes) do warn[#warn + 1] = m end
					rec.notes = #warn > 0 and table.concat(warn, " | "):sub(1, 300) or nil
					if o.err then
						rec.outcome = "ERROR"
						rec.err = o.err:sub(1, 400)
					elseif o.page then
						rec.outcome = "page"
						local s = H.snapshot()
						if s then
							rec.src, rec.title, rec.nlines = s.src, s.title, s.nlines
							rec.preview = preview_vs(c, row, s, false)
							rec.empty = (s.nlines <= 1 and vim.trim(s.lines[1] or "") == "") or nil
						end
					elseif o.src then
						rec.outcome = "source"
					elseif o.capture then
						rec.outcome = "picker"
						if depth < MAXD and descended < (M_.descend or 3) then
							descended = descended + 1
							local child = visit(o.capture, vim.list_extend(vim.deepcopy(route), { label }), depth + 1)
							rec.child = child.id
						else
							local crow = H.capture_rows(o.capture)
							rec.child_n = #crow
							rec.child_prompt = o.capture.opts.prompt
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
				OUT.menus.rows[#OUT.menus.rows + 1] = rec
				gc()
			end
			return level
		end
		local start = start_fn()
		if not start then
			OUT.menus.err = "no such entry: " .. spec
		elseif sname == "update" then
			OUT.menus.skipped = "action"
		else
			local o = act(start, 120000)
			OUT.menus.first = { ms = o.ms, err = o.err, page = o.page, picker = o.capture ~= nil, blocked = o.blocked,
				notes = #o.notes > 0 and table.concat(o.notes, " | "):sub(1, 300) or nil, timed_out = o.timed_out }
			if o.page then
				local s = H.snapshot()
				OUT.menus.first.src = s and s.src
				OUT.menus.first.nlines = s and s.nlines
			elseif o.capture then
				visit(o.capture, { spec }, 1)
			end
		end
		OUT.menus.secs = (hr() - T1) / 1e9
	end
	OUT.blocked = R.blocked
	OUT.secs = (hr() - T0) / 1e9
	wjson(WORK .. "/act.json", OUT)
end

_G.dofile = function(p)
	if type(p) == "string" and p:match("docs_walk_all%.lua$") then
		return function(H)
			local ok, err = xpcall(body, debug.traceback, H)
			if not ok then
				vim.fn.writefile({ vim.json.encode({ error = tostring(err) }) }, WORK .. "/" .. PHASE .. ".error.json")
			end
		end
	end
	return real_dofile(p)
end
_G.arg = { "walkall", "-", "-" }
real_dofile(config .. "/Resources/tools/docs_dump.lua")
