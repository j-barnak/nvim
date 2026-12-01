-- Exhaustive walk of one :Docs entry: EVERY row of EVERY picker level.
--
--   nvim --headless -l Resources/tools/docs_dump.lua walkall <entry> <workdir> [opts]
--   nvim --headless -l Resources/tools/docs_dump.lua searchall <entry> <workdir> [opts]
--
-- Driven by Resources/tools/docs_walk_all.py (parallel, resumable, the
-- report). Loaded by docs_dump.lua, which owns the harness (fzf-lua's
-- launchers replaced by a recorder, network jobs refused, vim.notify
-- recorded); this file only walks.
--
-- walkall: every row of every picker is chosen through the picker's own
-- default action (versions not on disk are listed, their clone refused;
-- pages that would be fetched over the network are listed as not cached).
-- Each opened page: open time, filetype, landing line (rows that name a
-- target), the picker's previewer vs the page around the landing line, and
-- once per distinct page: its text (for docs_lint, in the Python driver),
-- every link resolved through the viewer's own follow_link with the final
-- open intercepted (target file, #fragment through the .anc / heading
-- slugs, cached external page), <leader>fs vs the page's headings.
-- Output: <workdir>/records.jsonl (one JSON object per line, appended and
-- flushed as it goes: resumable), <workdir>/rows/<n>.json (each picker's
-- rows and fzf options), <workdir>/pages/<n>.md|.src.md.
--
-- searchall: for every page recorded by walkall, its title and two
-- distinctive phrases/identifiers from its text must find the page through
-- require("config.docs")._grep_cmd (run on that page's file alone, after
-- checking the file is in the search's file set: ripgrep matches file by
-- file, so this is the same answer), the title also through the ranked
-- pipeline (_grep_pipeline, capped per scope), and :DocsFile's entries are
-- dumped for the driver's fzf ranking check.
return function(H, A)
	local docs, R = H.docs, H.R
	local mode, entry, work = A[1], A[2], A[3]
	local OPT = { open_timeout = 60000, pipeline_cap = 200, max_rows = 0 }
	for i = 4, #A do
		if A[i] == "--pipeline-cap" then OPT.pipeline_cap = tonumber(A[i + 1]) or OPT.pipeline_cap end
		if A[i] == "--max-rows" then OPT.max_rows = tonumber(A[i + 1]) or 0 end
		-- --branch K: walk only row K of the entry's first picker (0: record
		-- that picker and stop), so the driver runs an entry's versions /
		-- sections as separate jobs
		if A[i] == "--branch" then OPT.branch = tonumber(A[i + 1]) end
	end
	vim.fn.mkdir(work .. "/rows", "p")
	vim.fn.mkdir(work .. "/pages", "p")
	local hr = vim.uv.hrtime
	local function ms_since(t) return math.floor((hr() - t) / 1e6) end

	-- ── network: nothing is fetched (a row whose page is not cached would
	-- curl / docsbuild-page it): refused and recorded like a clone ───────
	local sys0 = vim.system
	vim.system = function(cmd, opts, on_exit)
		if type(opts) == "function" then on_exit, opts = opts, nil end
		local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
		if s:find("curl ", 1, true) or s:find("wget ", 1, true) or (s:find("docsbuild.py", 1, true) and s:find(" page ", 1, true)) then
			R.blocked[#R.blocked + 1] = { why = "network fetch (page not cached)", cmd = s:sub(1, 300) }
			local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED by docs_walk_all: network" }
			if on_exit then vim.schedule(function() on_exit(res) end) end
			return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
		end
		return sys0(cmd, opts, on_exit)
	end
	local fsys0 = vim.fn.system
	vim.fn.system = function(cmd, ...)
		local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
		if s:find("curl ", 1, true) or s:find("wget ", 1, true) then
			R.blocked[#R.blocked + 1] = { why = "network fetch (page not cached)", cmd = s:sub(1, 300) }
			return ""
		end
		return fsys0(cmd, ...)
	end

	-- ── output ────────────────────────────────────────────────────────────
	local recf = work .. "/records.jsonl"
	local done_rows, done_pickers, seen_page, n_rows_file, n_page = {}, {}, {}, 0, 0
	if vim.fn.filereadable(recf) == 1 then
		for _, l in ipairs(vim.fn.readfile(recf)) do
			local ok, r = pcall(vim.json.decode, l)
			if ok and type(r) == "table" then
				if r.t == "row" and r.key then done_rows[r.key] = true end
				if r.t == "picker_done" then done_pickers[r.key] = true end
				if r.t == "page" then
					seen_page[r.key] = r.pid
					n_page = math.max(n_page, r.pid or 0)
				end
				if r.t == "picker" and r.rows_file then
					n_rows_file = math.max(n_rows_file, tonumber(r.rows_file:match("(%d+)%.json$")) or 0)
				end
			end
		end
	end
	local fh = io.open(recf, "a")
	local function emit(r)
		local ok, s = pcall(vim.json.encode, H.json_safe(r))
		if not ok then s = vim.json.encode({ t = "error", err = "json: " .. tostring(s) }) end
		fh:write(s, "\n")
		fh:flush()
	end
	local function plain(s)
		s = (s or ""):gsub("\\(%p)", "%1"):gsub("`", ""):gsub("%*%*", ""):gsub("__", "")
		return s
	end

	-- ── act: run fn, return as soon as a picker / page / note / block shows
	local function act(fn, timeout)
		local nc, nn, nb, ns = #R.captures, #R.notes, #R.blocked, #R.src_opens
		local _, _, seq = H.viewer()
		local ready = H.page_ready(seq)
		local t0 = hr()
		local ok, err = pcall(fn)
		-- a provider that declines to build / fetch says so in an INFO note
		local function declined()
			for i = nn + 1, #R.notes do
				local m = R.notes[i].msg
				if m:find("not built yet", 1, true) or m:find("without asking", 1, true) or m:find("not downloaded", 1, true) then
					return m
				end
			end
		end
		local function changed()
			return #R.captures > nc or ready() or #R.blocked > nb or #R.src_opens > ns
				or (#R.notes > nn and R.notes[#R.notes].level >= vim.log.levels.WARN) or declined() ~= nil
		end
		local timed_out = false
		if ok and not changed() then
			-- a long job announced itself (a conversion, an index read)
			if not vim.wait(timeout or OPT.open_timeout, changed, 5) then timed_out = true end
		end
		local ms = ms_since(t0)
		vim.wait(8, function() return false end, 2) -- scheduled jumps (grep/anchor) land
		local out = { err = (not ok) and tostring(err) or nil, notes = {}, ms = ms, timed_out = timed_out }
		for i = nn + 1, #R.notes do out.notes[#out.notes + 1] = R.notes[i].msg end
		if #R.blocked > nb then out.blocked = R.blocked[#R.blocked].why end
		if not out.blocked and declined() then out.blocked = "declined: " .. declined():sub(1, 120) end
		if #R.src_opens > ns then out.src = R.src_opens[#R.src_opens] end
		if ready() then out.page = true end
		if #R.captures > nc then out.capture = R.captures[#R.captures] end
		return out
	end

	-- buffers of pages no longer shown are wiped (100k pages in one nvim)
	local function gc_buffers()
		local shown = {}
		for _, w in ipairs(vim.api.nvim_list_wins()) do shown[vim.api.nvim_win_get_buf(w)] = true end
		for _, b in ipairs(vim.api.nvim_list_bufs()) do
			if not shown[b] and vim.api.nvim_buf_get_name(b):match("^docs://") then
				pcall(vim.api.nvim_buf_delete, b, { force = true })
				docs._links[b] = nil
			end
		end
		if #R.captures > 50 then
			-- the recorder keeps every capture: keep the counters meaningful
			-- (act compares lengths) but drop the old ones' rows
			-- (a new table: the walker still holds the old one of the picker
			-- it is walking)
			for i = 1, #R.captures - 50 do
				if R.captures[i].entries ~= nil then R.captures[i] = { kind = R.captures[i].kind, opts = {} } end
			end
		end
		if #R.notes > 500 then
			local keep = {}
			for i = #R.notes - 99, #R.notes do keep[#keep + 1] = R.notes[i] end
			-- act() indexes from the old length; only trim between acts
			R.notes = keep
		end
	end

	-- ── link resolution through follow_link, with the final open caught ──
	local follow_link, ol_idx, open_file0
	local function find_follow()
		if follow_link then return true end
		local b = H.viewer()
		local m = b and H.bmap(b, "gd")
		if not (m and m.callback) then return false end
		for i = 1, 30 do
			local n, v = debug.getupvalue(m.callback, i)
			if not n then break end
			if n == "follow_link" then follow_link = v end
		end
		if not follow_link then return false end
		for i = 1, 60 do
			local n, v = debug.getupvalue(follow_link, i)
			if not n then break end
			if n == "open_file" then ol_idx, open_file0 = i, v end
		end
		return ol_idx ~= nil
	end

	local target_cache = {}
	local function target_lines(kind, path, dir)
		local k = kind .. "|" .. path .. "|" .. tostring(dir)
		if target_cache[k] ~= nil then return target_cache[k] end
		local lines = false
		pcall(function()
			if kind == "cached" then
				lines = (docs._page_shown(path, dir))
			elseif docs._conv_from(path) then
				local cf = docs._conv_key(path)
				if vim.fn.filereadable(cf) == 1 then lines = docs._shown(path, vim.fn.readfile(cf), "markdown") end
			else
				lines = (docs._shown(path, nil, nil))
			end
		end)
		target_cache[k] = lines
		return lines
	end
	local function has_anc(src)
		local anc = src and src:gsub("%.[%w]+$", ".anc")
		if anc and vim.fn.filereadable(anc) == 1 then return true end
		if src and docs._conv_from(src) then
			local ca = docs._conv_anc(src)
			return ca and vim.fn.filereadable(ca) == 1
		end
		return false
	end

	local link_cache = {}
	local function check_links(snap)
		local res = { n = 0, ok = 0, external = 0, external_cached = 0, bad = {}, classes = {}, ext = {} }
		if not snap.links or not next(snap.links) then return res end
		if not find_follow() then
			res.bad[#res.bad + 1] = { result = "NO_GD" }
			return res
		end
		local page_url = snap.src and docs._page_url(snap.src) or ""
		local base = tostring(snap.dir) .. "|" .. tostring(page_url ~= "" and page_url or (snap.src and vim.fs.dirname(snap.src))) .. "|"
		local win = snap.win
		local lnums = vim.tbl_keys(snap.links)
		table.sort(lnums)
		local page0 = docs._page
		local caught
		local function stub_open(path) caught = { kind = "file", path = path, anchor = docs._pending_anchor } docs._pending_anchor = nil end
		debug.setupvalue(follow_link, ol_idx, stub_open)
		docs._page = function(cf, dir) caught = { kind = "cached", path = cf, dir = dir, anchor = docs._pending_anchor } docs._pending_anchor = nil end
		local ok_all, err_all = pcall(function()
			for _, lnum in ipairs(lnums) do
				for _, sp in ipairs(snap.links[lnum]) do
					local dest = sp[3]
					res.n = res.n + 1
					local r
					local frag_only = dest:sub(1, 1) == "#"
					local ck = (not frag_only) and (base .. dest) or nil
					if ck and link_cache[ck] then
						r = link_cache[ck]
					else
						caught = nil
						pcall(vim.api.nvim_set_current_win, win)
						pcall(vim.api.nvim_win_set_cursor, win, { lnum, sp[1] - 1 })
						local nn = #R.notes
						local ok, err = pcall(vim.api.nvim_win_call, win, follow_link)
						local notes = {}
						for i = nn + 1, #R.notes do notes[#notes + 1] = R.notes[i].msg end
						local msg = table.concat(notes, " | ")
						r = {}
						if not ok then
							r.result = "ERROR"
							r.detail = tostring(err):sub(1, 200)
						elseif caught then
							r.kind, r.target = caught.kind, caught.path
							if vim.fn.filereadable(caught.path) ~= 1 then
								r.result = "TARGET_MISSING"
							elseif caught.kind == "file" and ({ png = 1, jpg = 1, jpeg = 1, gif = 1, svg = 1, webp = 1 })[(caught.path:match("%.(%w+)$") or ""):lower()] then
								r.result = "IMAGE"
							elseif caught.kind == "file" and docs._is_binary(caught.path) then
								r.result = "BINARY_TARGET"
							elseif caught.anchor then
								local lines = (not has_anc(caught.path)) and target_lines(caught.kind, caught.path, caught.dir) or nil
								if lines == false then
									r.result = "ANCHOR_UNVERIFIED" -- an unconverted target without anchors
								else
									local al = docs._anchor_line(caught.path, caught.anchor, lines or {})
									r.result = al and "OK" or "ANCHOR_NOT_FOUND"
									r.anchor = caught.anchor
								end
							else
								r.result = "OK"
							end
							if r.result == "OK" and caught.kind == "cached" and dest:match("^%a[%w+.-]*://") then
								r.cls = "external_cached"
							end
						elseif frag_only then
							if msg:find("No such place", 1, true) then
								r.result = "ANCHOR_NOT_FOUND"
							else
								local cur = vim.api.nvim_win_get_cursor(win)[1]
								local t = vim.api.nvim_buf_get_lines(snap.buf, cur - 1, cur, false)[1] or ""
								r.result = vim.trim(t) == "" and "LANDED_BLANK" or "OK"
							end
						elseif msg:find("External link", 1, true) then
							r.result = "EXTERNAL"
						elseif msg:find("Link target not found", 1, true) then
							r.result = "NOT_FOUND"
						elseif msg:find("escapes", 1, true) then
							r.result = "ESCAPES"
						elseif msg:find("no target", 1, true) then
							r.result = "EMPTY_TARGET"
						elseif msg:find("no local copy", 1, true) then
							r.result = "NO_LOCAL_COPY"
						elseif msg:find("No link on this line", 1, true) then
							r.result = "NO_LINK_UNDER_CURSOR"
						else
							r.result = "NOTHING"
							r.detail = msg:sub(1, 200)
						end
						if ck then link_cache[ck] = r end
					end
					local cls = r.cls or (r.result == "OK" and "ok") or (r.result == "EXTERNAL" and "external") or r.result
					res.classes[cls] = (res.classes[cls] or 0) + 1
					if cls == "ok" or cls == "IMAGE" then
						res.ok = res.ok + 1
					elseif cls == "external_cached" then
						res.external_cached = res.external_cached + 1
					elseif cls == "external" then
						res.external = res.external + 1
						if #res.ext < 5 then res.ext[#res.ext + 1] = dest end
					elseif #res.bad < 40 then
						res.bad[#res.bad + 1] = { line = lnum, text = (snap.lines[lnum] or ""):sub(sp[1], sp[2]):sub(1, 80), dest = dest:sub(1, 200),
							result = r.result, target = r.target, detail = r.detail }
					end
				end
			end
		end)
		debug.setupvalue(follow_link, ol_idx, open_file0)
		docs._page = page0
		if not ok_all then res.bad[#res.bad + 1] = { result = "WALKER_ERROR", detail = tostring(err_all):sub(1, 300) } end
		return res
	end

	-- ── <leader>fs vs the page's headings ─────────────────────────────────
	local function toc_check(snap)
		local m = H.bmap(snap.buf, nil, "table of contents")
		if not m then return { result = "NO_MAP" } end
		pcall(vim.api.nvim_set_current_win, snap.win)
		local o = act(function() vim.api.nvim_win_call(snap.win, function() m.callback() end) end, 5000)
		if o.err then return { result = "ERROR", err = o.err:sub(1, 200) } end
		local headings = {}
		if snap.ft == "markdown" then
			local fence
			for i, l in ipairs(snap.lines) do
				local fm = l:match("^[ \t>]*([`~][`~][`~]+)")
				if fm then
					if not fence then fence = fm elseif fm:sub(1, 1) == fence:sub(1, 1) and #fm >= #fence then fence = nil end
				elseif not fence and l:match("^#+%s+%S") then
					headings[#headings + 1] = i
				end
			end
		end
		if not o.capture then
			if #headings > 0 then
				return { result = "NONE_WITH_HEADINGS", headings = #headings, notes = table.concat(o.notes, " | "):sub(1, 200) }
			end
			return { result = "NONE", notes = table.concat(o.notes, " | "):sub(1, 120) }
		end
		if o.capture.kind == "treesitter" then return { result = "TREESITTER" } end
		local rows = H.capture_rows(o.capture)
		local listed = {}
		for _, rw in ipairs(rows) do
			local n = tonumber(tostring(rw):match("^(%d+)"))
			if n then listed[n] = true end
		end
		local r = { result = "OK", n = #rows, headings = #headings, missed = 0 }
		for _, i in ipairs(headings) do
			if not listed[i] then
				r.missed = r.missed + 1
				if not r.missed_ex then r.missed_ex = { line = i, text = snap.lines[i]:sub(1, 100) } end
			end
		end
		-- a listed line that is code (inside a fence) or blank
		local fence, fake = nil, 0
		for i, l in ipairs(snap.lines) do
			local fm = snap.ft == "markdown" and l:match("^[ \t>]*([`~][`~][`~]+)")
			if fm then
				if not fence then fence = fm elseif fm:sub(1, 1) == fence:sub(1, 1) and #fm >= #fence then fence = nil end
			elseif fence and listed[i] then
				fake = fake + 1
				if not r.fake_ex then r.fake_ex = { line = i, text = l:sub(1, 100) } end
			end
		end
		r.fake_in_code = fake
		if #rows > 0 then
			local row = rows[math.max(1, math.floor((#rows + 1) / 2))]
			local lnum = tonumber(tostring(row):match("^(%d+)"))
			pcall(o.capture.opts.actions.default, { row })
			local cur = vim.api.nvim_win_get_cursor(snap.win)[1]
			if lnum and cur ~= lnum then
				r.result = "JUMP_WRONG"
				r.jump = { row = row, line = cur }
			end
		end
		if r.missed > 0 then r.result = "MISSED_HEADINGS" end
		if fake > 0 then r.result = "CODE_AS_HEADING" end
		return r
	end

	-- ── what a row targets: a name (symbol rows) or nothing ──────────────
	local function row_target(row, prompt)
		local lab = tostring(row):gsub("\27%[[%d;]*m", ""):gsub("\t.*", "")
		-- "[linux v7.2] ARRAY_END  (c:macro)  driver-api/basics.md"
		local name = lab:match("^%[[^%]]+%]%s+(.-)%s%s+%(") or lab:match("^%[[^%]]+%]%s+(.-)%s%s")
		if not name and (prompt or ""):lower():find("symbol") then
			name = lab:match("^(.-)%s%s") or lab
		end
		if name then
			name = vim.trim(name)
			local short = name:match("([^.:%s/]+)%(?%)?$") or name
			short = short:gsub("%(.*$", "")
			return name, short
		end
	end

	-- ── one page row ──────────────────────────────────────────────────────
	local function page_text_ids(snap)
		n_page = n_page + 1
		local id = tostring(n_page)
		vim.fn.writefile(snap.lines, work .. "/pages/" .. id .. ".md")
		vim.fn.writefile(H.relink(snap.lines, snap.links), work .. "/pages/" .. id .. ".src.md")
		return n_page
	end

	local function handle_page(c, row, route, o, key)
		local snap = H.snapshot()
		if not snap then return { outcome = "page?" } end
		local rec = { t = "row", key = key, route = route, outcome = "page", ms = o.ms, title = snap.title, ft = snap.ft,
			src = snap.src, dir = snap.dir, cursor = snap.cursor, nlines = snap.nlines }
		if o.ms > 3000 then rec.slow = true end
		-- landing line for a row that names a target
		local name, short = row_target(row, c.opts.prompt)
		if name then
			rec.target = name
			local function alnum(s) return plain(s or ""):lower():gsub("[^%w_]", "") end
			local want = alnum(short)
			local cur = snap.lines[snap.cursor] or ""
			if want ~= "" and not alnum(cur):find(want, 1, true) and not alnum(snap.lines[snap.cursor + 1]):find(want, 1, true) then
				-- a label / document / keyword / term row lands on the heading of
				-- the section that documents it (json.tool -> "Command-line
				-- interface"): an alias, not a miss, when it is a heading
				local kind = tostring(row):gsub("\27%[[%d;]*m", ""):match("%(([%w:._-]+)%)") or ""
				if kind:find("label") or kind:find("doc") or kind:find("keyword") or kind:find("term") or kind:find("opcode") then
					if cur:match("^#+%s") then rec.landing_alias = true else rec.landing_bad = true end
				else
					rec.landing_bad = true
				end
				if rec.landing_bad or rec.landing_alias then rec.landing_text = cur:sub(1, 140) end
			end
		end
		-- the picker's own preview of this row vs the page, around the landing line
		local pk = H.previewer_kind(c)
		rec.pv_kind = pk
		if pk == "docs" then
			local cls = H.docs_previewer_class(c.opts.previewer)
			local pv, perr = nil, nil
			if cls then pv, perr = H.preview_for(cls, row) end
			if not pv then
				rec.pv = "NO_PREVIEW"
				rec.pv_err = perr
			else
				rec.pv_kind = pv.kind
				local pl, cl = pv.line or 1, snap.cursor
				local a, b = {}, {}
				for k = -3, 3 do a[#a + 1] = pv.lines[pl + k] or "" b[#b + 1] = snap.lines[cl + k] or "" end
				if pv.kind == "raw-file" then
					local d = H.compare(pv.lines, snap.lines)
					rec.pv = d and "RAW_DIFFERS" or "SAME"
					if d then rec.pv_diff = { line = d.line, preview = (d.preview or ""):sub(1, 100), page = (d.page or ""):sub(1, 100) } end
				elseif not vim.deep_equal(a, b) then
					rec.pv = "DIFFERS"
					rec.pv_diff = { pline = pl, cursor = cl, preview = a[4]:sub(1, 100), page = b[4]:sub(1, 100) }
				elseif #pv.lines ~= #snap.lines then
					rec.pv = "LENGTH_DIFFERS"
					rec.pv_diff = { npreview = #pv.lines, npage = #snap.lines }
				else
					rec.pv = "SAME"
				end
			end
		elseif pk == "raw-file" and c.opts.cwd then
			local ok, l = pcall(vim.fn.readfile, c.opts.cwd .. "/" .. row)
			if ok then
				local d = H.compare(l, snap.lines)
				rec.pv = d and "RAW_DIFFERS" or "SAME"
				if d then rec.pv_diff = { line = d.line, preview = (d.preview or ""):sub(1, 100), page = (d.page or ""):sub(1, 100) } end
			end
		else
			rec.pv = "NONE"
		end
		-- once per distinct page: text, links, TOC
		local pkey = (snap.src or ("title:" .. snap.title)) .. "|" .. snap.ft
		rec.pkey = pkey
		if not seen_page[pkey] then
			local pid = page_text_ids(snap)
			seen_page[pkey] = pid
			local pg = { t = "page", key = pkey, pid = pid, title = snap.title, ft = snap.ft, src = snap.src, dir = snap.dir,
				conceallevel = snap.conceallevel, nlines = snap.nlines, nlinks = snap.nlinks, route = route, row = row }
			local t1 = hr()
			pg.links = check_links(snap)
			pg.links_ms = ms_since(t1)
			-- the link checks moved the cursor / may have replaced the page
			local s2 = H.snapshot()
			if s2 and s2.buf == snap.buf then
				t1 = hr()
				pg.toc = toc_check(s2)
				pg.toc_ms = ms_since(t1)
			else
				pg.toc = { result = "PAGE_LOST" }
			end
			emit(pg)
		end
		rec.pid = seen_page[pkey]
		return rec
	end

	local SKIP_ROW = { "^Explore source", "^Search this version", "^Update all", "Explore source %(", "^kAFL source" }
	local seen_sig = {}

	local function emit_picker(c, route, rows, ms)
		n_rows_file = n_rows_file + 1
		local rf = work .. "/rows/" .. n_rows_file .. ".json"
		local fo = {}
		for k, v in pairs(c.opts.fzf_opts or {}) do fo[k] = v end
		local ok, s = pcall(vim.json.encode, { rows = rows, fzf_opts = fo })
		if ok then vim.fn.writefile({ s }, rf) end
		emit({ t = "picker", key = table.concat(route, " > "), route = route, prompt = c.opts.prompt, kind = c.kind, n = #rows,
			previewer = H.previewer_kind(c), version = H.is_version_picker(c) and true or false, ms = ms, rows_file = rf,
			cwd = c.opts.cwd })
	end

	local walk
	walk = function(c, route, depth, ms)
		local rows = H.capture_rows(c)
		local rkey = table.concat(route, " > ")
		local sig = (c.opts.prompt or "") .. "|" .. #rows .. "|" .. tostring(rows[1]) .. "|" .. tostring(rows[#rows])
		if done_pickers[rkey] then return end
		local is_new = not done_rows["P|" .. rkey]
		if depth == 1 and OPT.branch and OPT.branch > 0 then is_new = false end
		if is_new then
			emit_picker(c, route, rows, ms)
			emit({ t = "row", key = "P|" .. rkey })
			done_rows["P|" .. rkey] = true
		end
		if c.kind ~= "exec" then return end
		if depth == 1 and OPT.branch == 0 then return end
		if seen_sig[sig] then
			if is_new then emit({ t = "repeat", key = rkey, of = seen_sig[sig] }) end
			return
		end
		seen_sig[sig] = rkey
		if depth > 9 then return end
		local default = c.opts.actions and (c.opts.actions.default or c.opts.actions["enter"])
		if type(default) == "table" then default = default.fn or default[1] end
		if type(default) ~= "function" then
			emit({ t = "row", key = rkey .. " | <no default action>", route = route, outcome = "NO_DEFAULT_ACTION" })
			return
		end
		local versions = H.is_version_picker(c)
		for i, row in ipairs(rows) do
			if OPT.max_rows > 0 and i > OPT.max_rows then break end
			if depth == 1 and OPT.branch and OPT.branch ~= i then goto continue end
			local label = tostring(row):gsub("\t.*", "")
			local key = rkey .. " | " .. i .. ":" .. label
			if not done_rows[key] then
				local r2 = vim.list_extend(vim.deepcopy(route), { label })
				local skip = false
				for _, pat in ipairs(SKIP_ROW) do if tostring(row):find(pat) then skip = true end end
				local rec
				if skip then
					rec = { t = "row", key = key, route = r2, outcome = "skipped (source explorer / live search / update)" }
				else
					local o = act(function() default({ row }, c.opts) end, OPT.open_timeout)
					if o.err then
						rec = { t = "row", key = key, route = r2, outcome = "ERROR", err = o.err:sub(1, 400), ms = o.ms }
					elseif o.page then
						rec = handle_page(c, row, r2, o, key)
						rec.route = r2
					elseif o.capture then
						rec = { t = "row", key = key, route = r2, outcome = "picker", ms = o.ms }
					elseif o.blocked then
						rec = { t = "row", key = key, route = r2, outcome = "NOT_ON_DISK", why = o.blocked, version = versions or nil, ms = o.ms }
					elseif o.src then
						rec = { t = "row", key = key, route = r2, outcome = "source explorer", ms = o.ms }
					elseif o.timed_out then
						rec = { t = "row", key = key, route = r2, outcome = "TIMEOUT", ms = o.ms, notes = o.notes }
					else
						rec = { t = "row", key = key, route = r2, outcome = "NOTHING", notes = o.notes, ms = o.ms }
					end
					rec.notes = rec.notes or (#o.notes > 0 and o.notes or nil)
					if o.capture and not o.page then
						walk(o.capture, r2, depth + 1, o.ms)
					end
				end
				emit(rec)
				done_rows[key] = true
				pcall(vim.cmd, "silent! only")
				gc_buffers()
			end
			::continue::
		end
		emit({ t = "picker_done", key = rkey })
		done_pickers[rkey] = true
	end

	-- ── modes ─────────────────────────────────────────────────────────────
	local t0 = hr()
	if mode == "walkall" then
		local start, name
		if entry:match("^@%d+$") or entry:match("^=") then
			-- @N: row N of the :Docs root menu itself (@0: list the menu)
			local nc = #R.captures
			local t1 = hr()
			docs.open()
			local rc = R.captures[nc + 1]
			local rrows = rc and H.capture_rows(rc) or {}
			-- =KEY: the row whose key column (the first word after the name) is KEY
			local n = tonumber(entry:match("^@(%d+)$"))
			if not n then
				for i, rw in ipairs(rrows) do
					local plainrow = tostring(rw):gsub("\27%[[%d;]*m", "")
					if plainrow:match("%s%s+(%S+)") == entry:sub(2) then n = i end
				end
			end
			if n == 0 then
				emit({ t = "start", entry = entry, name = ":Docs", at = os.time() })
				if rc then emit_picker(rc, { ":Docs" }, rrows, ms_since(t1)) end
				emit({ t = "end", seconds = (hr() - t0) / 1e9, blocked = #R.blocked })
				fh:close()
				return
			end
			if n and rrows[n] then
				name = tostring(rrows[n]):gsub("\27%[[%d;]*m", ""):gsub("\t.*", ""):gsub("%s%s+.*$", "")
				start = function() rc.opts.actions.default({ rrows[n] }, rc.opts) end
			end
		elseif entry:sub(1, 6) == "books/" then
			local title = entry:sub(7)
			local bc = H.books()
			start = function() bc.opts.actions.default({ title }) end
			name = title
		else
			local names, keys, rc = H.roots()
			for i, k in ipairs(keys) do
				if k == entry then
					name = names[i]
					start = function() rc.opts.actions.default({ names[i] }) end
				end
			end
		end
		emit({ t = "start", entry = entry, name = name, at = os.time() })
		if not start then
			emit({ t = "error", err = "no such entry" })
		elseif entry == "update" or entry == "list" or entry == "=update" or entry == "=list" then
			emit({ t = "skipped", why = entry:find("update") and "action: would pull every repo and rebuild every set" or "list" })
			if entry:find("list") then
				local o = act(start, 60000)
				if o.capture then emit_picker(o.capture, { name }, H.capture_rows(o.capture), o.ms) end
			end
		else
			local o = act(start, 120000)
			if o.err then emit({ t = "error", route = { name }, err = o.err }) end
			if o.page and (OPT.branch or 0) > 0 then
				emit({ t = "row", key = name .. " | <direct-dup>" })
			elseif o.page then
				local rec = handle_page({ opts = {} }, name, { name }, o, name .. " | <direct>")
				emit(rec)
			elseif o.capture then
				walk(o.capture, { name }, 1, o.ms)
			else
				emit({ t = "row", key = name .. " | <open>", route = { name }, outcome = o.blocked and "NOT_ON_DISK" or "NOTHING", why = o.blocked, notes = o.notes })
			end
		end
		emit({ t = "end", seconds = (hr() - t0) / 1e9, blocked = #R.blocked })
		fh:close()
		return
	end

	if mode == "searchall" then
		-- pages recorded by walkall
		local pages = {}
		for _, l in ipairs(vim.fn.readfile(recf)) do
			local ok, r = pcall(vim.json.decode, l)
			if ok and type(r) == "table" and r.t == "page" then pages[#pages + 1] = r end
		end
		local outf = io.open(work .. "/search.jsonl", "w")
		local function out(r) outf:write(vim.json.encode(H.json_safe(r)), "\n") outf:flush() end
		local function shq(s) return "'" .. tostring(s):gsub("'", "'\\''") .. "'" end
		local scope_files, scope_tpl, fe_by_scope, pipe_n = {}, {}, {}, {}
		local function in_universe(scope, path)
			local k = tostring(scope)
			if not scope_files[k] then
				local set = {}
				local tpl, paths = docs._grep_cmd("PLACEHOLDERQ", scope ~= vim.NIL and scope or nil)
				scope_tpl[k] = { paths = paths }
				local fc = tpl:gsub("%-e 'PLACEHOLDERQ'", "--files"):gsub(" %-%-multiline", ""):gsub(" 2>&1$", "")
				for _, f in ipairs(H.shell_lines(fc .. " 2>/dev/null")) do set[vim.fs.normalize(f)] = true end
				scope_files[k] = set
			end
			return scope_files[k][vim.fs.normalize(path)]
		end
		local function single(q, scope, path)
			local cmd, paths = docs._grep_cmd(q, scope)
			local suffix = { " --" }
			for _, p in ipairs(paths) do suffix[#suffix + 1] = " " .. shq(p) end
			local sfx = table.concat(suffix) .. " 2>&1"
			if cmd:sub(-#sfx) ~= sfx then return nil, "cannot rewrite" end
			return cmd:sub(1, -(#sfx + 1)) .. " -- " .. shq(path) .. " 2>&1"
		end
		local function pick_queries(lines, title)
			local qs = {}
			local t = plain(title or ""):gsub("^%s+", ""):gsub("%s+$", "")
			if #t >= 3 then qs[#qs + 1] = { kind = "title", q = t:sub(1, 70) } end
			-- prose lines (outside fences, not headings, not tables)
			local fence, prose = false, {}
			for i, l in ipairs(lines) do
				if l:match("^%s*```") or l:match("^%s*~~~") then fence = not fence
				elseif not fence and not l:match("^%s*#") and not l:find("|", 1, true) and #l > 40 then prose[#prose + 1] = i end
			end
			-- an identifier (snake_case / CamelCase / dotted, 6+) from prose or code
			local id
			for _, i in ipairs(prose) do
				local l = plain(lines[i])
				id = l:match("%f[%w_]([%a_][%w]*_[%w_]+)%f[^%w_]") or l:match("%f[%w]([a-z]+[A-Z][%w]+)%f[%W]")
				if id and #id >= 6 then qs[#qs + 1] = { kind = "identifier", q = id, line = i } break end
				id = nil
			end
			-- a distinctive phrase: 5 words from the middle of a long prose line, no link labels
			local mid = math.floor(#prose / 2)
			for k = 0, #prose - 1 do
				local i = prose[((mid + k) % math.max(1, #prose)) + 1]
				if i then
					local l = lines[i]
					local seg = plain(l):match("%f[%a](%a%a+ %a+ %a+ %a+ %a%a+)")
					if seg and #seg >= 18 then qs[#qs + 1] = { kind = "phrase", q = seg, line = i } break end
				end
			end
			if #qs < 3 then
				-- a second phrase / any word run if no identifier
				for _, i in ipairs(prose) do
					local seg = plain(lines[i]):match("%f[%a](%a%a%a+ %a%a+ %a%a%a+)")
					if seg and not (qs[#qs] and qs[#qs].q == seg) then qs[#qs + 1] = { kind = "phrase2", q = seg, line = i } break end
				end
			end
			return qs
		end
		for _, pg in ipairs(pages) do
			local scope = pg.dir
			if scope == vim.NIL then scope = nil end
			local rec = { pid = pg.pid, key = pg.key, title = pg.title, src = pg.src, scope = scope }
			local path = pg.src ~= vim.NIL and pg.src or nil
			if not path then
				rec.result = "NO_FILE"
			else
				local okl, lines = pcall(vim.fn.readfile, work .. "/pages/" .. pg.pid .. ".md")
				if not okl then lines = {} end
				rec.in_universe = in_universe(scope, path) and true or false
				rec.q = {}
				-- the page's own title: its first heading, else the viewer's title
				local qtitle = pg.title
				for i = 1, math.min(#lines, 15) do
					local h = lines[i]:match("^#%s+(.+)$")
					if h then qtitle = h break end
				end
				rec.qtitle = qtitle
				for _, q in ipairs(pick_queries(lines, qtitle)) do
					local cmd, err = single(q.q, scope, path)
					local hits = 0
					if cmd then
						for _, l in ipairs(H.shell_lines(cmd)) do
							if l:match(":%d+:%d+:") then hits = hits + 1 end
						end
					end
					q.hits = hits
					q.err = err
					q.found = rec.in_universe and hits > 0
					rec.q[#rec.q + 1] = q
				end
				-- the ranked pipeline, title query, capped per scope
				local k = tostring(scope)
				pipe_n[k] = (pipe_n[k] or 0) + 1
				if rec.q[1] and rec.q[1].kind == "title" and pipe_n[k] <= OPT.pipeline_cap and docs._grep_pipeline then
					local pcmd = docs._grep_pipeline(rec.q[1].q, scope)
					local rank, nrows = nil, 0
					for _, l in ipairs(H.shell_lines(pcmd)) do
						local f = vim.split(l, "\t", { plain = true })
						if f[3] and f[2] ~= "x" and f[2] ~= "n" then
							nrows = nrows + 1
							if not rank and vim.fs.normalize(f[3]) == vim.fs.normalize(path) then rank = nrows end
						end
					end
					rec.pipeline = { rank = rank, rows = nrows }
				end
				-- :DocsFile: the entry that leads to this page (the driver ranks it with fzf)
				if not fe_by_scope[k] then
					local ok, fe = pcall(H.file_entries, scope)
					fe_by_scope[k] = ok and fe or { entries = {}, bypath = {} }
					local fn = work .. "/docsfile_" .. (vim.fn.sha256(k):sub(1, 12)) .. ".json"
					pcall(vim.fn.writefile, { vim.json.encode({ scope = scope, entries = fe_by_scope[k].entries }) }, fn)
					out({ t = "docsfile", scope = scope, file = fn, n = #fe_by_scope[k].entries })
				end
				rec.docsfile_entry = fe_by_scope[k].bypath[vim.fs.normalize(path)]
			end
			out(rec)
		end
		outf:close()
		return
	end
end
