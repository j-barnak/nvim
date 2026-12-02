-- :DocsPython / the :Docs "pydoc" entry: a browser over every installed
-- Python distribution, its modules and their rendered pages.
--
--   interpreter (when more than one) -> distribution -> package menu -> page
--
-- Interpreters: the system / user python3, the venv or conda environment
-- Neovim was started in ($VIRTUAL_ENV, $CONDA_PREFIX), the list in
-- vim.g.docs_python_interpreters, and any added with :DocsPython
-- --python=PATH. Each one's inventory (importlib.metadata: every
-- distribution with its modules, and the standard library) comes from
-- Resources/tools/pydoc_browse.py `index`, run BY that interpreter and
-- without importing anything; it is cached (stdpath("cache")/docs-pydoc)
-- until a directory on its sys.path changes (an install or upgrade).
--
-- A package's menu: its modules, "Browse source" (its files in
-- site-packages in the source explorer: src-ty with the package's own
-- environment, ctags, gd / gr, ctrl-g back), "Online documentation" when
-- its metadata points at a Sphinx site with an objects.inv (built through
-- M._sites at the installed version, the nearest published one otherwise)
-- and "Render every module" (so the whole package is searchable).
--
-- A page is rendered when it is opened, by `pydoc_browse.py render` (the
-- module imported in a subprocess of its own interpreter, the page written
-- as Sphinx reST and converted by the RST path: signatures as headings,
-- field lists, callouts, doctests fenced as pycon). It is cached in
-- .webcache/local under the key pydoc:<module>@<dist>==<version>@<pyid>,
-- registered in rendered.tsv with the set "pydoc" (:DocsGrep pydoc), and
-- its names go into .webcache/local/symbols.tsv (:DocsSymbol pydoc, the
-- docs language server). Links between modules are pydoc://module#id.
local P = {}

function P.setup(M, E)
	local shq, have, fzf = E.shq, E.have, E.fzf
	local TOOL = E.tools_src .. "/pydoc_browse.py"
	local CACHE = vim.fn.stdpath("cache") .. "/docs-pydoc"
	-- where render_shell keeps locally generated pages (pydoc: keys)
	-- (M._render_cache's directory for a pydoc: key)
	local LOCAL = E.data_root .. "/.webcache/local"

	local function docs_fzf_exec(...)
		return E.docs_fzf_exec(...)
	end
	local function notify(msg, lvl)
		M.notify("pydoc: " .. msg, lvl or vim.log.levels.INFO)
	end

	-- ── interpreters ─────────────────────────────────────────────────────
	M._pydoc_added = M._pydoc_added or {}
	M._pydoc_pythons = function()
		local out, seen = {}, {}
		local function add(path, label)
			if not path or path == "" then
				return
			end
			path = vim.fs.normalize(vim.fn.fnamemodify(path, ":p"))
			if seen[path] or vim.fn.executable(path) ~= 1 then
				return
			end
			seen[path] = true
			out[#out + 1] = { exe = path, label = label }
		end
		local venv = vim.env.VIRTUAL_ENV ~= "" and vim.env.VIRTUAL_ENV or nil
		local conda = vim.env.CONDA_PREFIX ~= "" and vim.env.CONDA_PREFIX or nil
		-- the system / user python3: the one on PATH, unless that is the
		-- active environment's own
		local sys = vim.fn.exepath("python3")
		local function inside(p, root)
			return root and p:sub(1, #root + 1) == root .. "/"
		end
		if sys == "" or inside(sys, venv) or inside(sys, conda) then
			sys = vim.fn.executable("/usr/bin/python3") == 1 and "/usr/bin/python3" or sys
		end
		-- (the environment Neovim runs in first: :DocsPython requests means
		-- that environment's requests)
		if venv then
			add(venv .. "/bin/python", "venv")
		end
		if conda then
			add(conda .. "/bin/python", "conda")
		end
		add(sys, "system")
		for _, p in ipairs(vim.g.docs_python_interpreters or {}) do
			add(p, "configured")
		end
		for _, p in ipairs(M._pydoc_added) do
			add(p, "added")
		end
		-- interpreters used before (a venv Neovim ran in another day) that
		-- still exist: their packages stay listed and searchable
		-- (never one in a temporary directory: a test's venv is not the
		-- owner's inventory)
		local used = M._pydoc_summary_all and M._pydoc_summary_all() or {}
		local keys = vim.tbl_keys(used)
		table.sort(keys)
		for _, p in ipairs(keys) do
			if not M._pydoc_is_temp(p) then
				add(p, "used")
			end
		end
		return out
	end

	-- ── an interpreter's index ───────────────────────────────────────────
	-- An interpreter in a temporary directory (/tmp, $TMPDIR, the docs
	-- tools' ~/Scratch/tmp): a test's, never kept in the inventory.
	M._pydoc_is_temp = function(py)
		local real = vim.uv.fs_realpath(py) or py
		for _, d in ipairs({ "/tmp", "/var/tmp", vim.env.TMPDIR or "", vim.fs.dirname(vim.fn.tempname()),
			vim.fn.expand("~/Scratch/tmp") }) do
			if d ~= "" and (vim.startswith(py, d .. "/") or vim.startswith(real, d .. "/")) then
				return true
			end
		end
		return false
	end
	M._pydoc_idx = M._pydoc_idx or {}
	-- the index's format: 2 = a distribution's place is its content (RECORD)
	-- where it has one, so identical installs share their pages
	M._PYDOC_INDEX_V = "2"
	local function cache_file(py)
		return CACHE .. "/index-" .. vim.fn.sha256(py):sub(1, 16) .. ".json"
	end
	-- What invalidates an index: the mtimes of the directories on that
	-- interpreter's sys.path (installing, upgrading or removing a
	-- distribution changes its site directory).
	local function stamp_of(paths)
		local parts = {}
		for _, d in ipairs(paths or {}) do
			local st = vim.uv.fs_stat(d)
			parts[#parts + 1] = d .. "=" .. (st and (st.mtime.sec .. "." .. st.mtime.nsec) or "-")
		end
		return table.concat(parts, ";")
	end
	local function prepare(idx)
		-- module -> distribution (first listed wins, as pydoc_browse.find_dist)
		idx.mods = {}
		for _, d in ipairs(idx.dists or {}) do
			d.norm = d.name:lower():gsub("[-_.]+", "-")
			for _, m in ipairs(d.modules or {}) do
				if idx.mods[m[1]] == nil then
					idx.mods[m[1]] = d
				end
			end
		end
		idx.std = {}
		for _, m in ipairs(idx.stdlib or {}) do
			idx.std[m[1]] = true
		end
		idx.stdlib_dist = {
			name = "Python", version = idx.python.version, stdlib = true, modules = idx.stdlib,
			summary = "The Python standard library", location = idx.python.stdlib, urls = {},
			locid = idx.python.stdid or vim.fn.sha256(idx.python.stdlib or ""):sub(1, 10),
		}
		table.sort(idx.dists, function(a, b)
			local x, y = a.name:lower(), b.name:lower()
			if x ~= y then
				return x < y
			end
			return (a.location or "") < (b.location or "")
		end)
		return idx
	end
	-- The index of interpreter `py` (sync; a few hundred ms when it has to be
	-- made, nothing when cached). nil + error when the interpreter fails.
	M._pydoc_index = function(py, force)
		local memo = M._pydoc_idx[py]
		if memo and not force and memo._stamp == stamp_of(memo.python.path) then
			return memo
		end
		local cf = cache_file(py)
		if not force and vim.fn.filereadable(cf) == 1 then
			local ok, idx = pcall(function()
				return vim.json.decode(table.concat(vim.fn.readfile(cf), "\n"))
			end)
			if ok and type(idx) == "table" and idx.python and idx._stamp == stamp_of(idx.python.path)
				and idx._v == M._PYDOC_INDEX_V then
				M._pydoc_idx[py] = prepare(idx)
				-- (the picker's row comes from the summary: one missing is
				-- written now, not the whole index decoded next time)
				if M._pydoc_summary and not M._pydoc_summary(py) then
					pcall(M._pydoc_summary_put, py, idx)
				end
				return M._pydoc_idx[py]
			end
		end
		local r = vim.system({ py, TOOL, "index" }, { text = true, cwd = "/", timeout = 120000 }):wait()
		local ok, idx = pcall(vim.json.decode, r.stdout or "")
		if not ok or type(idx) ~= "table" or not idx.python then
			return nil, vim.trim((r.stderr or ""):sub(-400))
		end
		idx._stamp = stamp_of(idx.python.path)
		idx._v = M._PYDOC_INDEX_V
		vim.fn.mkdir(CACHE, "p")
		local enc = vim.json.encode(idx)
		-- (the stored copy has no derived tables: prepare() makes them)
		pcall(vim.fn.writefile, { enc }, cf .. ".tmp")
		vim.uv.fs_rename(cf .. ".tmp", cf)
		M._pydoc_idx[py] = prepare(idx)
		-- pages of distributions this interpreter no longer has at that
		-- version are dropped (and the old plain-text pydoc pages); the name
		-- index and the module index follow
		M._pydoc_prune(py)
		M._pydoc_summary_put(py, idx)
		vim.schedule(function() M._pydoc_names_refresh() end)
		return M._pydoc_idx[py]
	end
	M._pydoc_index_file = cache_file

	M._pydoc_prune = function(py)
		for _, m in pairs(M._rendered()) do
			if m.set == "pydoc" and not m.key:find("@", 1, true) and vim.uv.fs_stat(m.path) then
				os.remove(m.path) -- a page of the old plain `python3 -m pydoc` text
			end
		end
		if py then
			vim.system({ "python3", TOOL, "prune", "--python", py, "--index", cache_file(py), "--outdir", LOCAL },
				{ text = true, timeout = 60000 })
		end
	end

	-- The distribution that owns `mod` in `idx` (mirrors find_dist in the
	-- tool: an exact module of a distribution, the standard library, the
	-- distribution of its longest package prefix, else the standard library).
	M._pydoc_dist_of = function(idx, mod)
		if idx.mods[mod] then
			return idx.mods[mod]
		end
		local top = mod:match("^[^.]+")
		if idx.std[mod] or idx.std[top] then
			return idx.stdlib_dist
		end
		local p = mod
		while p:find("%.") do
			p = p:gsub("%.[^.]*$", "")
			if idx.mods[p] then
				return idx.mods[p]
			end
		end
		return idx.stdlib_dist
	end
	-- (the same key and title as pydoc_browse.page_key / page_title: a page
	-- is one module of one distribution in one location, so a venv and its
	-- base share their standard library's pages)
	M._PYDOC_PAGE_V = "r3" -- (= pydoc_browse.PAGE_V: a new renderer makes its pages again)
	M._pydoc_key = function(idx, mod)
		local d = M._pydoc_dist_of(idx, mod)
		local locid = d.locid or vim.fn.sha256(d.location or ""):sub(1, 10)
		return ("pydoc:%s@%s==%s@%s@%s"):format(mod, d.name, d.version, locid, M._PYDOC_PAGE_V), d
	end
	M._pydoc_title = function(mod, d, idx)
		local t = ("pydoc %s (%s %s"):format(mod, d.name, d.version)
		local py = idx and idx.python or {}
		-- (a page shared by identical installs, keyed by content, names none)
		if not d.stdlib and (py.venv or py.conda) and not tostring(d.locid or ""):match("^r") then
			t = t .. ", " .. (py.conda and "conda " or "venv ") .. vim.fn.fnamemodify(py.prefix or "", ":~")
		end
		return t .. ")"
	end

	-- ── rendering ────────────────────────────────────────────────────────
	M._pydoc_jobs = M._pydoc_jobs or {}
	local function track(job)
		M._pydoc_jobs[job] = true
		return job
	end
	-- cb(cache file, key, title) once module `mod` of interpreter `py` is
	-- rendered (at once when cached); cb(nil, error) on failure.
	M._pydoc_render = function(py, mod, cb)
		local idx, err = M._pydoc_index(py)
		if not idx then
			return cb(nil, err or ("cannot read " .. py))
		end
		local key, d = M._pydoc_key(idx, mod)
		local title = M._pydoc_title(mod, d, idx)
		local cf = M._render_cache(key)
		if vim.fn.getfsize(cf) > 0 then
			M._rendered_add(cf, "markdown", title, key, "pydoc")
			return cb(cf, key, title)
		end
		local argv = { "python3", TOOL, "render", "--python", py, "--index", cache_file(py), "--outdir", LOCAL, mod }
		if have("setsid") then
			table.insert(argv, 1, "setsid")
		end
		local job
		job = track(vim.system(argv, { text = true, timeout = 300000 }, function(res)
			vim.schedule(function()
				M._pydoc_jobs[job] = nil
				local got = (res.stderr or ""):match("([^\n]+%.txt)\t%d+ symbols")
				if got and got ~= cf then
					-- the tool keyed it otherwise (a module the index places
					-- differently): take its page
					cf = got
				end
				if vim.fn.getfsize(cf) <= 0 then
					return cb(nil, vim.trim((res.stderr or ""):sub(-600)))
				end
				M._rendered_memo = nil
				M._rendered_add(cf, "markdown", title, key, "pydoc")
				M._pydoc_prebuild_files()
				cb(cf, key, title)
			end)
		end))
	end

	-- Open the page of `mod` (at #frag) in the viewer.
	M._pydoc_seq = 0
	M._pydoc_open = function(py, mod, frag)
		M._pydoc_seq = M._pydoc_seq + 1
		local my = M._pydoc_seq
		local t0 = vim.uv.now()
		local shown = false
		local timer = vim.defer_fn(function()
			if not shown and my == M._pydoc_seq then
				notify("rendering " .. mod .. " (importing it in " .. vim.fn.fnamemodify(py, ":~") .. ") …")
			end
		end, 400)
		M._pydoc_render(py, mod, function(cf, key, title)
			shown = true
			pcall(function() timer:stop() end)
			if not cf then
				return notify("could not render " .. mod .. ":\n" .. (key or ""), vim.log.levels.WARN)
			end
			if my ~= M._pydoc_seq then
				return -- another page was asked for meanwhile
			end
			M._pending_anchor = frag
			M._page(cf, nil, title)
			M._pydoc_last = { py = py, mod = mod, ms = vim.uv.now() - t0 }
		end)
	end

	-- Which interpreter rendered the page in buffer `buf`: the page's symbol
	-- header names it; else an interpreter that has the page's distribution
	-- in that location; else the first.
	M._pydoc_page_python = function(buf)
		local src = vim.b[buf or 0].docs_src
		local sha = src and src:match("(%x+)%.txt$")
		local m = sha and M._rendered()[sha]
		if m and m.key then
			local f = io.open((src:gsub("%.txt$", ".sym")), "r")
			local head = f and f:read("*l")
			if f then
				f:close()
			end
			local exe = head and head:match("^#\tpage\t([^\t]+)")
			-- (the interpreters in their order, the active venv first: a page
			-- identical installs share is the active one's)
			local locid = m.key:match("^pydoc:.-@.-@(%w+)")
			for _, p in ipairs(M._pydoc_pythons()) do
				local idx = M._pydoc_index(p.exe)
				if idx and locid then
					if idx.stdlib_dist.locid == locid then
						return p.exe
					end
					for _, d in ipairs(idx.dists) do
						if d.locid == locid then
							return p.exe
						end
					end
				end
			end
			if exe and vim.fn.executable(exe) == 1 then
				return exe
			end
		end
		local pys = M._pydoc_pythons()
		return pys[1] and pys[1].exe
	end

	-- gd on a pydoc://module#id link (follow_link hands it here).
	M._pydoc_link = function(url)
		local mod, frag = url:match("^pydoc://([%w_.]+)#?(.*)$")
		if not mod then
			return false
		end
		local py = M._pydoc_page_python(0)
		if not py then
			return false
		end
		-- a page's own anchor: no render
		M._pydoc_open(py, mod, frag ~= "" and frag or nil)
		return true
	end

	-- gs / :Src on a module's page: that module's file in the source
	-- explorer (ctrl-g comes back to the page).
	M._pydoc_page_source = function(buf)
		local src = vim.b[buf].docs_src
		local sha = src and src:match("(%x+)%.txt$")
		local m = sha and M._rendered()[sha]
		local mod = m and m.key and m.key:match("^pydoc:([^@]+)@")
		local py = mod and M._pydoc_page_python(buf)
		local idx = py and M._pydoc_index(py)
		if not idx then
			return notify("no module source for this page", vim.log.levels.INFO)
		end
		local d = M._pydoc_dist_of(idx, mod)
		local file
		for _, x in ipairs(d.modules or {}) do
			if x[1] == mod then
				file = x[2]
			end
		end
		if not file or file == "" or vim.fn.filereadable(file) ~= 1 or not file:match("%.py$") then
			file = nil -- (an extension or a stub: the package's files instead)
		end
		local title = m.title
		local function back()
			M._page(src, nil, title)
		end
		return M._pydoc_source(idx, d, file, back)
	end
	vim.api.nvim_create_autocmd("BufWinEnter", {
		group = vim.api.nvim_create_augroup("DocsPydocPage", { clear = true }),
		pattern = "docs://*",
		callback = function(ev)
			vim.schedule(function()
				if not vim.api.nvim_buf_is_valid(ev.buf) then
					return
				end
				local src = vim.b[ev.buf].docs_src
				local sha = src and src:match("(%x+)%.txt$")
				local m = sha and M._rendered()[sha]
				if m and m.set == "pydoc" and m.key:find("@", 1, true) then
					vim.keymap.set("n", "gs", function() M._pydoc_page_source(ev.buf) end,
						{ buffer = ev.buf, silent = true, desc = "Docs: this module's source" })
					pcall(vim.api.nvim_buf_create_user_command, ev.buf, "Src", function() M._pydoc_page_source(ev.buf) end,
						{ desc = "This module's source (pydoc page)" })
					-- the docs lookup on a name of the page (the language server
					-- never attaches to a :Docs page)
					vim.keymap.set("n", "<leader>dk", function() require("config.docs_ls").hover_here("python") end,
						{ buffer = ev.buf, silent = true, desc = "Docs: hover the name (docs index)" })
					vim.keymap.set("n", "<leader>dd", function() require("config.docs_ls").definition_here("python") end,
						{ buffer = ev.buf, silent = true, desc = "Docs: open the name's page (docs index)" })
				end
			end)
		end,
	})

	-- The page's symbols for the search (and the docs language server).
	M._fly_symbol_index = function(slug)
		if slug == nil or slug == "pydoc" then
			local f = LOCAL .. "/symbols.tsv"
			if vim.fn.filereadable(f) == 1 then
				return f
			end
		end
	end

	-- ── online documentation (a Sphinx site with objects.inv) ────────────
	local function norm(name)
		return name:lower():gsub("[-_.]+", "-")
	end
	-- The site bases worth probing, best first: the installed version's
	-- build, then the project's stable / latest.
	M._pydoc_doc_candidates = function(d)
		local out, seen = {}, {}
		local v = d.version
		local guess = false
		local function add(u, ver)
			if not u:match("/$") then
				u = u .. "/"
			end
			if not seen[u] then
				seen[u] = true
				out[#out + 1] = { base = u, version = ver, guess = guess or nil }
			end
		end
		-- a Read the Docs style root: the version's build, then stable, latest
		local function rtd(root)
			add(root .. "en/" .. v, v)
			add(root .. "en/v" .. v, v)
			add(root .. "en/stable", "stable")
			add(root .. "en/latest", "latest")
		end
		for _, u in ipairs(d.urls or {}) do
			local label, url = (u[1] or ""):lower(), (u[2] or ""):gsub("[?#].*$", ""):gsub("index%.html$", "")
			local host = url:match("^https?://([^/]+)")
			local root = url:match("^(https?://[^/]+/?)")
			root = root and (root:match("/$") and root or root .. "/")
			if host and not host:match("github%.com$") and not host:match("gitlab%.com$") and not host:match("pypi%.org$") then
				if host:find("readthedocs") or host:find("rtfd%.io") then
					rtd(root)
				elseif label:find("doc") or host:match("^docs?%.") or host:match("^api%.") or url:find("/docs?/") then
					-- the page given, with its "latest" / "stable" read as the
					-- installed version first
					for _, tag in ipairs({ "latest", "stable" }) do
						if url:find("/" .. tag .. "/?$") or url:find("/" .. tag .. "/") then
							add((url:gsub("/" .. tag .. "/?", "/" .. v .. "/", 1)), v)
							add((url:gsub("/" .. tag .. "/?", "/v" .. v .. "/", 1)), v)
						end
					end
					add(url, url:find("/stable/") and "stable" or "latest")
					if url ~= root then
						add(root, "latest")
					end
					rtd(root)
				elseif label:find("home") then
					-- a project site: its docs. / api. host
					local h = host:gsub("^www%.", "")
					add("https://docs." .. h .. "/", "latest")
					rtd("https://docs." .. h .. "/")
					rtd("https://api." .. h .. "/")
				end
			end
		end
		-- the conventional Read the Docs project, last; a guess, so its
		-- inventory must name this project (capstone.readthedocs.io is
		-- "Capstone-Finnegan", not the Capstone engine)
		guess = true
		rtd("https://" .. norm(d.name) .. ".readthedocs.io/")
		-- the installed version's own build first, whichever URL gave it
		local rank = function(c) return c.version == v and 0 or (c.version == "stable" and 1 or 2) end
		local order = {}
		for i, c in ipairs(out) do
			order[c] = i
		end
		table.sort(out, function(a, b)
			if rank(a) ~= rank(b) then
				return rank(a) < rank(b)
			end
			return order[a] < order[b]
		end)
		return out
	end
	-- Probe the candidates in order (objects.inv's first line is
	-- "# Sphinx inventory version 2"); cb(candidate) or cb(nil).
	-- `names`: what a guessed site's "# Project:" must be (normalised).
	M._pydoc_probe = function(cands, cb, i, names)
		i = i or 1
		local c = cands[i]
		if not c or not have("curl") then
			return cb(nil)
		end
		vim.system({ "curl", "-sfL", "--max-time", "15", "-A", "Mozilla/5.0 (docs viewer)", "-r", "0-255", c.base .. "objects.inv" },
			{ text = false, timeout = 20000 }, function(res)
				vim.schedule(function()
					local head = res.stdout or ""
					if res.code == 0 and head:find("^# Sphinx inventory") then
						local project = (head:match("\n# Project: ([^\n]*)") or ""):lower():gsub("[^%w]", "")
						c.project = project
						c.inv_version = head:match("\n# Version: ([^\n]*)")
						if not c.guess or (names and names[project]) then
							return cb(c)
						end
					end
					M._pydoc_probe(cands, cb, i + 1, names)
				end)
			end)
	end
	-- The names a distribution's guessed site may carry: its own and its
	-- top-level modules'.
	M._pydoc_names = function(d)
		local names = { [d.name:lower():gsub("[^%w]", "")] = true }
		for _, m in ipairs(d.modules or {}) do
			names[m[1]:match("^[^.]+"):lower():gsub("[^%w]", "")] = true
		end
		return names
	end
	-- A distribution's site as an M._sites entry, so it is built, browsed,
	-- searched and updated like every other built site.
	M._pydoc_site_name = function(d)
		return "pypi-" .. norm(d.name)
	end
	M._pydoc_register_site = function(name, label, version, base)
		local spec = M._sites[name] or { label = label, versions = {}, bases = {} }
		spec.bases = spec.bases or {}
		spec.bases[version] = base
		if not vim.tbl_contains(spec.versions, version) then
			table.insert(spec.versions, 1, version)
		end
		spec.source = function(v)
			return spec.bases[v] and { { base = spec.bases[v] } } or {}
		end
		M._sites[name] = spec
	end
	-- The sites built in an earlier session: their base is in source.txt.
	M._pydoc_known_sites = function()
		local root = E.data_root
		if vim.fn.isdirectory(root) ~= 1 then
			return
		end
		for name, t in vim.fs.dir(root) do
			if t == "directory" and name:match("^pypi%-") then
				for ver, t2 in vim.fs.dir(root .. "/" .. name) do
					local src = root .. "/" .. name .. "/" .. ver .. "/site/source.txt"
					if t2 == "directory" and vim.fn.filereadable(src) == 1 then
						local base = vim.fn.readfile(src, "", 1)[1]
						if base and base ~= "" then
							M._pydoc_register_site(name, name:sub(6), ver, base)
						end
					end
				end
			end
		end
	end
	pcall(M._pydoc_known_sites)

	-- What a probe found per distribution version ("name@version" -> base,
	-- or false): a package whose metadata leads to no Sphinx site loses
	-- its "Online documentation" row after the first look.
	local PROBES = CACHE .. "/online.json"
	M._pydoc_probed = function(d, val)
		local ok, t = pcall(function() return vim.json.decode(table.concat(vim.fn.readfile(PROBES), "\n")) end)
		t = ok and type(t) == "table" and t or {}
		local k = d.name .. "@" .. d.version
		if val == nil then
			return t[k]
		end
		t[k] = val
		vim.fn.mkdir(CACHE, "p")
		pcall(vim.fn.writefile, { vim.json.encode(t) }, PROBES)
	end

	-- A quiet probe of a package's Sphinx site, once per session: its result
	-- is cached (online.json), so the menu lists "Online documentation" only
	-- for a package that has some.
	M._pydoc_probing = M._pydoc_probing or {}
	M._pydoc_probe_bg = function(d)
		local k = d.name .. "@" .. d.version
		if M._pydoc_probing[k] or not have("curl") then
			return
		end
		M._pydoc_probing[k] = true
		M._pydoc_probe(M._pydoc_doc_candidates(d), function(c)
			M._pydoc_probed(d, c and c.base or false)
			if c then
				M._pydoc_register_site(M._pydoc_site_name(d), d.name, c.version, c.base)
			end
		end, 1, M._pydoc_names(d))
	end

	M._pydoc_online = function(idx, d)
		if d.stdlib then
			local line = d.version:match("^(%d+%.%d+)")
			if M._sites.python and vim.tbl_contains(M._sites.python.versions, line) then
				return M._open_site("python", line)
			end
			return notify("no published Python " .. tostring(line) .. " documentation", vim.log.levels.WARN)
		end
		local name = M._pydoc_site_name(d)
		local spec = M._sites[name]
		if spec and spec.bases then
			for _, v in ipairs({ d.version, "stable", "latest" }) do
				if spec.bases[v] then
					return M._open_site(name, v)
				end
			end
		end
		notify("looking for " .. d.name .. "'s Sphinx documentation (objects.inv) …")
		M._pydoc_probe(M._pydoc_doc_candidates(d), function(c)
			M._pydoc_probed(d, c and c.base or false)
			if not c then
				return notify("no Sphinx documentation (objects.inv) found for " .. d.name .. " from its metadata",
					vim.log.levels.WARN)
			end
			if c.version ~= d.version then
				notify(("%s %s has no build of its own; using the published %s (%s)"):format(d.name, d.version, c.version, c.base))
			end
			M._pydoc_register_site(name, d.name, c.version, c.base)
			M._open_site(name, c.version)
		end, 1, M._pydoc_names(d))
	end

	-- ── browse source ────────────────────────────────────────────────────
	-- The distribution's own top-level files and directories in its
	-- location (pwntools: pwn/, pwnlib/; pefile: pefile.py, peutils.py).
	M._pydoc_source_paths = function(idx, d)
		if d.stdlib then
			return idx.python.stdlib, { "." }
		end
		local loc = (d.location or ""):gsub("/$", "")
		local tops, seen = {}, {}
		for _, m in ipairs(d.modules or {}) do
			local p = m[2] or ""
			if p:sub(1, #loc + 1) == loc .. "/" then
				local first = p:sub(#loc + 2):match("^[^/]+")
				if first and not seen[first] then
					seen[first] = true
					tops[#tops + 1] = first
				end
			end
		end
		table.sort(tops)
		return loc, tops
	end
	M._pydoc_source = function(idx, d, file, restore)
		local loc, tops = M._pydoc_source_paths(idx, d)
		if not loc or loc == "" or #tops == 0 then
			return notify("no source files for " .. d.name, vim.log.levels.WARN)
		end
		local venv = (idx.python.venv or idx.python.conda) and idx.python.prefix or nil
		return require("config.src").open_dir(loc, {
			file = file, restore = restore,
			paths = tops,
			title = d.name .. " " .. d.version .. " src> ",
			tagfile = CACHE .. "/tags/" .. idx.python.pyid .. "-" .. norm(d.name) .. "-" .. d.version .. ".tags",
			venv = venv, conda = idx.python.conda or nil, python = idx.python.exe, langs = "Python",
		})
	end

	-- ── render every module (for the search) ─────────────────────────────
	M._pydoc_render_all = function(py, d, cb)
		local argv = { "python3", TOOL, "render-all", "--python", py, "--index", cache_file(py), "--outdir", LOCAL,
			"--jobs", "4", d.stdlib and "Python" or d.name }
		if have("setsid") then
			table.insert(argv, 1, "setsid")
		end
		local last = 0
		local job
		local rk = d.name .. "@" .. d.version .. "@" .. py
		M._pydoc_render_all_jobs = M._pydoc_render_all_jobs or {}
		notify("rendering every module of " .. d.name .. " " .. d.version .. " in the background …")
		job = track(vim.system(argv, {
			text = true,
			stderr = function(_, data)
				local n, total = (data or ""):match("(%d+) / (%d+)")
				if n then
					M._pydoc_render_all_jobs[rk] = { job = job, n = tonumber(n), total = tonumber(total) }
				end
				if n and vim.uv.now() - last > 4000 then
					last = vim.uv.now()
					vim.schedule(function() notify(("%s: %s / %s modules"):format(d.name, n, total)) end)
				end
			end,
		}, function(res)
			vim.schedule(function()
				M._pydoc_jobs[job] = nil
				M._rendered_memo = nil
				local stopped = M._pydoc_render_all_jobs[rk] and M._pydoc_render_all_jobs[rk].stopped
				M._pydoc_render_all_jobs[rk] = nil
				notify(d.name .. (stopped and ": rendering stopped" or (": every module rendered"
					.. (res.code == 0 and "" or " (with errors)"))))
				if cb then
					cb(res.code == 0)
				end
			end)
		end))
		M._pydoc_render_all_jobs[rk] = { job = job, n = 0, total = #(d.modules or {}) }
		return job
	end
	-- Stop a running "render every module" of `d` (its process group).
	M._pydoc_render_all_stop = function(py, d)
		local r = (M._pydoc_render_all_jobs or {})[d.name .. "@" .. d.version .. "@" .. py]
		if r and r.job and r.job.pid then
			r.stopped = true
			pcall(vim.uv.kill, -r.job.pid, "sigterm")
			pcall(vim.uv.kill, r.job.pid, "sigterm")
		end
	end
	vim.api.nvim_create_autocmd("VimLeavePre", {
		group = vim.api.nvim_create_augroup("DocsPydocJobs", { clear = true }),
		callback = function()
			for job in pairs(M._pydoc_jobs) do
				if job and job.pid then
					pcall(vim.uv.kill, -job.pid, "sigterm")
					pcall(vim.uv.kill, job.pid, "sigterm")
				end
			end
		end,
	})

	-- ── the pickers ──────────────────────────────────────────────────────
	local function module_info(py, idx, mod)
		local key, d = M._pydoc_key(idx, mod)
		local cf = M._render_cache(key)
		if vim.fn.getfsize(cf) > 0 then
			return { path = cf, webcache = true, title = M._pydoc_title(mod, d, idx), lnum = 1, col = 1, listed = true }
		end
		return { fly = true, title = M._pydoc_title(mod, d, idx), key = key, ft = "markdown", set = "pydoc", fly_set = "pydoc" }
	end

	-- A package's menu: its actions, then its modules (flat).
	M._pydoc_package = function(py, d, query)
		local idx = M._pydoc_index(py)
		if not idx then
			return
		end
		local rows, act, about = {}, {}, {}
		local function action(label, fn, lines)
			rows[#rows + 1] = label .. "\t@" .. #act + 1
			act[#act + 1] = fn
			about[#act] = lines
		end
		local loc, tops = M._pydoc_source_paths(idx, d)
		if loc and #tops > 0 then
			local shown = #tops <= 4 and table.concat(tops, ", ") or (#tops .. " paths")
			local lines = { "Browse source: " .. d.name .. " " .. d.version, "",
				"Its files in " .. vim.fn.fnamemodify(loc, ":~") .. " in the source explorer:",
				"src-ty (" .. vim.fn.fnamemodify(idx.python.exe, ":~") .. "), ctags, gd / gr, ctrl-g back.", "" }
			for _, t in ipairs(tops) do
				lines[#lines + 1] = "  " .. t .. (vim.fn.isdirectory(loc .. "/" .. t) == 1 and "/" or "")
			end
			action(("Browse source  (%s: %s; ty + ctags)"):format(vim.fn.fnamemodify(loc, ":~"), shown),
				function()
					-- ctrl-g / :q in its files: this package's menu again, built
					-- afresh through docs_fzf_exec (replaying fzf-lua's resume
					-- data of a 15,000-row menu did not bring it back), over the
					-- buffer the window showed
					local win = vim.api.nvim_get_current_win()
					local prev = vim.api.nvim_win_get_buf(win)
					M._pydoc_source(idx, d, nil, function()
						if vim.api.nvim_win_is_valid(win) and vim.api.nvim_buf_is_valid(prev) then
							pcall(vim.api.nvim_win_set_buf, win, prev)
						end
						M._pydoc_package(py, d)
					end)
				end, lines)
		end
		-- (until a look found nothing for this version)
		-- (listed only once there are docs: a built site, or a probe that found
		-- one; an unknown package is probed now, in the background, and the
		-- row appears from the next time its menu opens)
		local have_docs
		if d.stdlib then
			local line = d.version:match("^(%d+%.%d+)")
			have_docs = M._sites.python ~= nil and vim.tbl_contains(M._sites.python.versions or {}, line)
		else
			local probed = M._pydoc_probed(d)
			have_docs = M._sites[M._pydoc_site_name(d)] ~= nil or type(probed) == "string"
			if probed == nil then
				M._pydoc_probe_bg(d)
			end
		end
		if have_docs then
			action(d.stdlib and ("Online documentation  (docs.python.org " .. d.version:match("^%d+%.%d+") .. ", built site)")
				or ("Online documentation  (Sphinx site, " .. d.name .. " " .. d.version .. ")"),
				function() M._pydoc_online(idx, d) end,
				{ "Online documentation: " .. d.name .. " " .. d.version, "",
					d.stdlib and "The Python documentation of this version, built as a site (docs.python.org)."
						or "The project's Sphinx site (objects.inv), found from its metadata, built at the installed",
					d.stdlib and "" or "version when it has one (else its stable / latest build); asks before building." })
		end
		local running = (M._pydoc_render_all_jobs or {})[d.name .. "@" .. d.version .. "@" .. py]
		if running then
			action(("Stop rendering every module  (%d / %d done)"):format(running.n or 0, running.total or 0),
				function()
					M._pydoc_render_all_stop(py, d)
					vim.schedule(function() M._pydoc_package(py, d) end)
				end,
				{ "Stop rendering the modules of " .. d.name .. " " .. d.version, "",
					"The pages made so far stay; the rest are made when opened." })
		elseif #(d.modules or {}) > 0 then -- (a stubs-only distribution has nothing to render)
			action(("Render every module  (%d; so :DocsGrep pydoc finds the text of all of %s)"):format(#(d.modules or {}), d.name),
				function()
					-- (asked first: thousands of modules take a long while)
					local n = #(d.modules or {})
					docs_fzf_exec({ ("Render all %d modules of %s %s in the background?  Yes"):format(n, d.name, d.version),
						"No (back to " .. d.name .. ")" }, {
						prompt = "Render every module> ",
						fzf_opts = { ["--no-multi"] = true },
						actions = {
							["default"] = function(sel)
								if sel and sel[1] and sel[1]:match("Yes$") then
									M._pydoc_render_all(py, d)
								end
								-- (it runs in the background: back to this package's menu)
								vim.schedule(function() M._pydoc_package(py, d) end)
							end,
							["ctrl-g"] = function() vim.schedule(function() M._pydoc_package(py, d) end) end,
						},
					})
				end,
				{ "Render every module of " .. d.name .. " " .. d.version .. " (" .. #(d.modules or {}) .. " modules)", "",
					"In the background; afterwards :DocsGrep pydoc searches their full text.",
					"(Names are searchable already: :DocsSymbol pydoc lists every module's names.)" })
		end
		local mods = {}
		for _, m in ipairs(d.modules or {}) do
			mods[#mods + 1] = m
		end
		-- public modules first, each package before its modules
		table.sort(mods, function(a, b)
			local pa, pb = a[1]:find("%._") ~= nil or a[1]:sub(1, 1) == "_", b[1]:find("%._") ~= nil or b[1]:sub(1, 1) == "_"
			if pa ~= pb then
				return not pa
			end
			return a[1] < b[1]
		end)
		for _, m in ipairs(mods) do
			rows[#rows + 1] = m[1] .. (m[3] and "  (package)" or "") .. "\tm:" .. m[1]
		end
		local function run(q)
			docs_fzf_exec(rows, {
				prompt = d.name .. " " .. d.version .. "> ",
				query = q,
				fzf_opts = { ["--no-multi"] = true, ["--delimiter"] = "\t", ["--with-nth"] = "1", ["--tiebreak"] = "begin,length,index" },
				previewer = M._previewer_spec and M._previewer_spec(function(row)
					local mod = row:match("\tm:(.+)$")
					if mod then
						return module_info(py, idx, mod)
					end
					local a = row:match("\t@(%d+)$")
					return a and about[tonumber(a)] and { fly = true, lines = about[tonumber(a)], title = row:match("^[^\t]*") } or nil
				end) or nil,
				actions = { ["default"] = function(sel)
					local row = sel and sel[1]
					if not row then
						return
					end
					local a = row:match("\t@(%d+)$")
					if a then
						return act[tonumber(a)]()
					end
					local mod = row:match("\tm:(.+)$")
					if mod then
						M._pydoc_open(py, mod)
					end
				end },
			})
		end
		E.set_last_picker(function() run() end)
		run(query)
	end

	-- An interpreter's distributions (the standard library first).
	M._pydoc_dists = function(py, query)
		local idx, err = M._pydoc_index(py)
		if not idx then
			return notify("cannot read the packages of " .. py .. ": " .. (err or ""), vim.log.levels.WARN)
		end
		local count = {}
		for _, d in ipairs(idx.dists) do
			count[d.name] = (count[d.name] or 0) + 1
		end
		local rows = { ("Python standard library  %s  (%d modules)\t0"):format(idx.python.version, #(idx.stdlib or {})) }
		for i, d in ipairs(idx.dists) do
			local where = count[d.name] > 1 and ("  [" .. vim.fn.fnamemodify(d.location or "", ":~") .. "]") or ""
			local summary = (d.summary or ""):gsub("[\t\n]", " ")
			if #summary > 90 then
				summary = summary:sub(1, 89) .. "…"
			end
			rows[#rows + 1] = ("%s %s%s  %s%s\t%d"):format(d.name, d.version, where,
				#d.modules == 0 and "(no modules) " or "", summary, i)
		end
		-- `gdb` is the module GDB embeds: importable only inside GDB, so no
		-- interpreter here lists it and pydoc cannot render it. Its manual is
		-- the GDB Python API set (lua/config/docs/gdbpy.lua).
		if M._gdbpy and #M._gdbpy.versions() > 0 then
			rows[#rows + 1] = "gdb  (GDB's embedded Python API: only importable inside GDB, so pydoc cannot render it;"
				.. " opens the GDB Python API manual)\tgdb"
		end
		local function run(q)
			docs_fzf_exec(rows, {
				prompt = "Python " .. idx.python.version .. " packages> ",
				query = q,
				fzf_opts = { ["--no-multi"] = true, ["--delimiter"] = "\t", ["--with-nth"] = "1", ["--tiebreak"] = "begin,length,index" },
				actions = { ["default"] = function(sel)
					if sel and sel[1] and sel[1]:match("\tgdb$") then
						return M._gdbpy.pick()
					end
					local i = sel and sel[1] and tonumber(sel[1]:match("\t(%d+)$"))
					if not i then
						return
					end
					M._pydoc_package(py, i == 0 and idx.stdlib_dist or idx.dists[i])
				end },
			})
		end
		E.set_last_picker(function() run() end)
		run(query)
	end

	-- The browser: the interpreters when there is more than one.
	M._pydoc_browser = function()
		if not have("python3") then
			return notify("python3 is needed", vim.log.levels.WARN)
		end
		local pys = M._pydoc_pythons()
		if #pys == 0 then
			return notify("no Python interpreter found", vim.log.levels.WARN)
		end
		if #pys == 1 then
			return M._pydoc_dists(pys[1].exe)
		end
		local rows = {}
		for i, p in ipairs(pys) do
			-- (the summary, not the index: no decoding megabytes to show a row)
			local e = M._pydoc_summary(p.exe)
			if not e then
				local idx = M._pydoc_index(p.exe)
				e = idx and { version = idx.python.version, n = #idx.dists } or {}
			end
			rows[i] = ("Python %s  %s  (%s, %d distributions)\t%d"):format(e.version or "?",
				vim.fn.fnamemodify(p.exe, ":~"), p.label, e.n or 0, i)
		end
		-- the name index and the module index catch up in the background
		vim.defer_fn(function() M._pydoc_names_refresh() end, 200)
		local function run()
			docs_fzf_exec(rows, {
				prompt = "Python interpreter> ",
				fzf_opts = { ["--no-multi"] = true, ["--delimiter"] = "\t", ["--with-nth"] = "1" },
				actions = { ["default"] = function(sel)
					local i = sel and sel[1] and tonumber(sel[1]:match("\t(%d+)$"))
					if i then
						M._pydoc_dists(pys[i].exe)
					end
				end },
			})
		end
		E.set_last_picker(run)
		run()
	end

	-- :DocsPython [--python=PATH] [distribution | module]
	M._pydoc_command = function(args)
		local py
		local rest = {}
		for _, a in ipairs(args or {}) do
			local p = a:match("^%-%-python=(.+)$")
			if p then
				py = vim.fs.normalize(vim.fn.fnamemodify(vim.fn.expand(p), ":p"))
				if vim.fn.executable(py) ~= 1 then
					return notify("not an executable: " .. p, vim.log.levels.WARN)
				end
				if not vim.tbl_contains(M._pydoc_added, py) then
					table.insert(M._pydoc_added, py)
				end
			else
				rest[#rest + 1] = a
			end
		end
		local want = rest[1]
		if not want then
			if py then
				return M._pydoc_dists(py)
			end
			return M._pydoc_browser()
		end
		local pys = py and { { exe = py } } or M._pydoc_pythons()
		-- a distribution by name (pwntools), else a module (pwnlib.tubes)
		for _, p in ipairs(pys) do
			local idx = M._pydoc_index(p.exe)
			if idx then
				if want:lower() == "python" or want == "stdlib" then
					return M._pydoc_package(p.exe, idx.stdlib_dist)
				end
				for _, d in ipairs(idx.dists) do
					if d.norm == norm(want) then
						return M._pydoc_package(p.exe, d)
					end
				end
			end
		end
		for _, p in ipairs(pys) do
			local idx = M._pydoc_index(p.exe)
			if idx and (idx.mods[want] or idx.std[want]) then
				return M._pydoc_open(p.exe, want)
			end
		end
		-- a module only known at run time (lief.ELF, os.path): its owner's
		-- interpreter is the first that has its top-level package
		local top = want:match("^[^.]+")
		for _, p in ipairs(pys) do
			local idx = M._pydoc_index(p.exe)
			if idx and (idx.mods[top] or idx.std[top]) then
				return M._pydoc_open(p.exe, want)
			end
		end
		if (want == "gdb" or want:match("^gdb%.")) and M._gdbpy and #M._gdbpy.versions() > 0 then
			notify(want .. ": GDB's embedded Python module is importable only inside GDB, so pydoc cannot render it;"
				.. " opening the GDB Python API manual (:Docs gdb-python)", vim.log.levels.INFO)
			return M._gdbpy.pick()
		end
		notify("no installed distribution or module named " .. want, vim.log.levels.WARN)
	end
	M._pydoc_complete = function(lead)
		local out, seen = { "--python=" }, {}
		for _, p in ipairs(M._pydoc_pythons()) do
			local idx = M._pydoc_index(p.exe)
			for _, d in ipairs(idx and idx.dists or {}) do
				if not seen[d.name] then
					seen[d.name] = true
					out[#out + 1] = d.name
				end
			end
			for m in pairs(idx and idx.mods or {}) do
				if not seen[m] and not m:find("%.") then
					seen[m] = true
					out[#out + 1] = m
				end
			end
		end
		table.sort(out)
		return vim.tbl_filter(function(x) return x:sub(1, #lead) == lead end, out)
	end
	vim.api.nvim_create_user_command("DocsPython", function(o)
		M._pydoc_command(o.fargs)
	end, {
		nargs = "*",
		desc = "Python packages: browse every installed distribution, its modules and source",
		complete = function(lead) return M._pydoc_complete(lead) end,
	})

	-- ── the on-the-fly index (:DocsGrep pydoc lists modules not rendered) ─
	M._pydoc_fly_row = function(py, idx, mod)
		local key, d = M._pydoc_key(idx, mod)
		return {
			label = ("%s  (%s %s)"):format(mod, d.name, d.version),
			title = M._pydoc_title(mod, d, idx), key = key, ft = "markdown", set = "pydoc",
			cmd = table.concat({ "python3", shq(TOOL), "render", "--python", shq(py), "--index", shq(cache_file(py)),
				"--outdir", shq(LOCAL), "--stdout", shq(mod) }, " ") .. " 2>/dev/null",
		}
	end
	-- An index written by the old plain-text pydoc provider (keys without
	-- a distribution) is dropped, so the next refresh writes this one.
	pcall(function()
		local tf = E.data_root .. "/.flyidx/pydoc.tsv"
		local first = vim.fn.filereadable(tf) == 1 and vim.fn.readfile(tf, "", 1)[1]
		if first and not first:match("^[^\t]*\tpydoc:[^\t]*@") then
			os.remove(tf)
			os.remove(E.data_root .. "/.flyidx/pydoc.txt")
		end
	end)
	-- One row per page (a venv and its base share their stdlib's pages); a
	-- module of a venv's own distribution says which venv.
	M._pydoc_index_rows = function()
		local rows, seen = {}, {}
		for _, p in ipairs(M._pydoc_pythons()) do
			local idx = M._pydoc_index(p.exe)
			if idx then
				local function add(mod)
					local r = M._pydoc_fly_row(p.exe, idx, mod)
					if not seen[r.key] then
						seen[r.key] = true
						r.label = mod .. "  (" .. (r.title:match("%((.*)%)$") or "") .. ")"
						rows[#rows + 1] = r
					end
				end
				for _, m in ipairs(idx.stdlib or {}) do
					add(m[1])
				end
				for _, d in ipairs(idx.dists) do
					for _, m in ipairs(d.modules or {}) do
						if idx.mods[m[1]] == d then
							add(m[1])
						end
					end
				end
			end
		end
		return rows
	end

	-- ── what the pickers need without reading an index ───────────────────
	-- summary.json: per interpreter its version, distribution count and
	-- index stamp, so the interpreter picker opens without decoding the
	-- (megabytes of) indexes.
	local SUMMARY = CACHE .. "/summary.json"
	local function summary()
		local ok, t = pcall(function() return vim.json.decode(table.concat(vim.fn.readfile(SUMMARY), "\n")) end)
		return ok and type(t) == "table" and t or {}
	end
	M._pydoc_summary_all = function()
		return summary()
	end
	M._pydoc_summary_put = function(py, idx)
		local t = summary()
		t[py] = { version = idx.python.version, n = #idx.dists, stamp = idx._stamp, venv = idx.python.venv,
			conda = idx.python.conda, prefix = idx.python.prefix }
		vim.fn.mkdir(CACHE, "p")
		pcall(vim.fn.writefile, { vim.json.encode(t) }, SUMMARY)
	end
	M._pydoc_summary = function(py)
		local e = summary()[py]
		if e and e.stamp then
			-- (still valid when its directories are unchanged: the stamp's
			-- paths are the ones it was made from)
			local paths = {}
			for part in e.stamp:gmatch("[^;]+") do
				paths[#paths + 1] = part:match("^(.*)=[^=]*$")
			end
			if stamp_of(paths) == e.stamp then
				return e
			end
		end
	end

	-- Caches of interpreters that no longer exist (a removed venv): their
	-- index, name scan and tag files go.
	M._pydoc_prune_interpreters = function()
		local t, changed = summary(), false
		-- (this session's own interpreters: its venv, configured, added)
		local session = {}
		for _, p in ipairs(M._pydoc_pythons()) do
			if p.label ~= "used" then
				session[p.exe] = true
			end
		end
		for py, _ in pairs(t) do
			-- gone, or a temporary one (a test's venv) this session is not using
			if vim.fn.executable(py) ~= 1 or (M._pydoc_is_temp(py) and not session[py]) then
				local h = vim.fn.sha256(py):sub(1, 16)
				for _, f in ipairs({ CACHE .. "/index-" .. h .. ".json", CACHE .. "/names-" .. h .. ".tsv",
					CACHE .. "/names-" .. h .. ".tsv.stamp" }) do
					os.remove(f)
				end
				t[py] = nil
				changed = true
			end
		end
		for _, f in ipairs(vim.fn.glob(CACHE .. "/index-*.json", false, true)) do
			local known = false
			for py in pairs(t) do
				known = known or cache_file(py) == f
			end
			if not known and (os.time() - vim.fn.getftime(f)) > 86400 then
				os.remove(f) -- (an index no summary knows: an interpreter long gone)
			end
		end
		if changed then
			pcall(vim.fn.writefile, { vim.json.encode(t) }, SUMMARY)
		end
	end

	-- ── the name index: every name of every module, rendered or not ──────
	-- Each interpreter scans its modules (pydoc_browse.py names-scan: ast of
	-- sources and stubs, extensions imported in a child) into
	-- CACHE/names-<id>.tsv once per index stamp; names-build then writes
	-- .webcache/local/pydoc-names/ (modules.tsv, symbols.tsv for the search,
	-- list.tsv for the docs language server). In the background, niced.
	M._pydoc_names_dir = LOCAL .. "/pydoc-names"
	M._PYDOC_NAMES_V = "7" -- 7: content-keyed pages, foreign pages pruned; 6: __all__ names bound at run time and from other distributions; 5: page keys r3; 2: re-exports (pexpect.spawn, star imports); 3: a row for every module; 4: __all__ names
	local function bg(argv, cb)
		-- (dies with this nvim however it ends: VimLeavePre kills the jobs, but an
		-- nvim that is killed - a docsbuild audit's, by its reaper - runs no
		-- autocommand, and a 15-minute names-scan outlived it)
		if have("setpriv") then
			argv = vim.list_extend({ "setpriv", "--pdeathsig", "TERM" }, argv)
		end
		if have("nice") then
			table.insert(argv, 1, "nice")
		end
		if have("setsid") then
			table.insert(argv, 1, "setsid")
		end
		local job
		job = track(vim.system(argv, { text = true, timeout = 900000, cwd = "/" }, function(res)
			vim.schedule(function()
				M._pydoc_jobs[job] = nil
				if cb then
					cb(res)
				end
			end)
		end))
		return job
	end
	M._pydoc_names_refresh = function(force)
		if M._pydoc_names_busy then
			return
		end
		M._pydoc_prune_interpreters()
		local pairs_, pending = {}, {}
		for _, p in ipairs(M._pydoc_pythons()) do
			local idx = M._pydoc_idx[p.exe] or M._pydoc_index(p.exe)
			if idx then
				local raw = CACHE .. "/names-" .. vim.fn.sha256(p.exe):sub(1, 16) .. ".tsv"
				local st = vim.fn.filereadable(raw .. ".stamp") == 1 and vim.fn.readfile(raw .. ".stamp")[1] or nil
				-- (NAMES_V: what the scan records; a new one rescans)
				local want_st = idx._stamp .. "|" .. M._PYDOC_NAMES_V
				if force or st ~= want_st or vim.fn.filereadable(raw) ~= 1 then
					pending[#pending + 1] = { exe = p.exe, raw = raw, stamp = want_st }
				end
				pairs_[#pairs_ + 1] = { p.exe, cache_file(p.exe), raw, want_st }
			end
		end
		local stampf = CACHE .. "/names-build.stamp"
		local want = {}
		for _, x in ipairs(pairs_) do
			want[#want + 1] = x[1] .. "=" .. x[4]
		end
		want = table.concat(want, ";")
		M._pydoc_fly_refresh(want)
		local have_ = vim.fn.filereadable(stampf) == 1 and vim.fn.readfile(stampf)[1] or nil
		if #pending == 0 and have_ == want and vim.fn.isdirectory(M._pydoc_names_dir) == 1 then
			return
		end
		M._pydoc_names_busy = true
		local function build()
			local argv = { "python3", TOOL, "names-build", "--outdir", LOCAL }
			for _, x in ipairs(pairs_) do
				vim.list_extend(argv, { "--pair", x[1], x[2], x[3] })
			end
			bg(argv, function(res)
				M._pydoc_names_busy = false
				if res.code == 0 then
					vim.fn.mkdir(CACHE, "p")
					pcall(vim.fn.writefile, { want }, stampf)
					M._pydoc_names_memo = nil
				end
				if M._pydoc_names_done then
					M._pydoc_names_done(res.code == 0)
				end
			end)
		end
		local function scan(i)
			local x = pending[i]
			if not x then
				return build()
			end
			bg({ x.exe, TOOL, "names-scan", x.raw, "--jobs", "6" }, function(res)
				if res.code == 0 then
					pcall(vim.fn.writefile, { x.stamp }, x.raw .. ".stamp")
				end
				scan(i + 1)
			end)
		end
		scan(1)
	end
	-- The on-the-fly module index (:DocsGrep / :DocsFile pydoc), written
	-- again when the interpreters or their packages change.
	M._pydoc_fly_refresh = function(want)
		local f = CACHE .. "/fly.stamp"
		local cur = vim.fn.filereadable(f) == 1 and vim.fn.readfile(f)[1] or nil
		if cur == want and vim.fn.filereadable(E.data_root .. "/.flyidx/pydoc.tsv") == 1 then
			return
		end
		local rows = M._pydoc_index_rows()
		if #rows > 0 then
			M._fly_register("pydoc", rows)
			vim.fn.mkdir(CACHE, "p")
			pcall(vim.fn.writefile, { want }, f)
			M._pydoc_prebuild_files()
		end
	end
	-- :DocsFile pydoc's list, made ahead (after the module index or a page
	-- changed), so opening it is a `cat`.
	M._pydoc_prebuild_files = function()
		if M._pydoc_prebuild_timer then
			pcall(function() M._pydoc_prebuild_timer:stop() end)
		end
		M._pydoc_prebuild_timer = vim.defer_fn(function()
			M._pydoc_prebuild_timer = nil
			if M._scope_file_cache then
				pcall(M._scope_file_cache, "fly:pydoc", false, true)
			end
		end, 2000)
	end

	-- :DocsSymbol pydoc is a live search of the name index and the rendered
	-- pages' names (search.lua), not a list of half a million rows.
	M._fly_symbol_paths = function(scopes)
		if not (scopes and #scopes == 1 and scopes[1] == "fly:pydoc") then
			return nil
		end
		vim.defer_fn(function() M._pydoc_names_refresh() end, 100)
		local out = {}
		for _, f in ipairs({ M._pydoc_names_index(), M._fly_symbol_index("pydoc") }) do
			if f then
				out[#out + 1] = f
			end
		end
		return #out > 0 and out or nil
	end
	-- The name index's search file (:DocsGrep pydoc, :DocsSymbol live).
	M._pydoc_names_index = function()
		local f = M._pydoc_names_dir .. "/symbols.tsv"
		return vim.fn.getfsize(f) > 0 and f or nil
	end
	-- A name row ("pydoc:@<n>#<name>"): its module's page, rendered with the
	-- interpreter that listed it, at the name.
	M._pydoc_module_row = function(n)
		local f = M._pydoc_names_dir .. "/modules.tsv"
		local stamp = vim.fn.getftime(f)
		local memo = M._pydoc_names_memo
		if not memo or memo.stamp ~= stamp then
			memo = { stamp = stamp, rows = {}, sha = {} }
			local ok, lines = pcall(vim.fn.readfile, f)
			for _, ln in ipairs(ok and lines or {}) do
				local i, mod, key, title, sha, exe = ln:match("^(%d+)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t([^\t]*)\t(.*)$")
				if i then
					memo.rows[tonumber(i)] = { mod = mod, key = key, title = title, sha = sha, exe = exe }
					if sha ~= "" then
						memo.sha[sha] = memo.sha[sha] or tonumber(i)
					end
				end
			end
			M._pydoc_names_memo = memo
		end
		return memo.rows[tonumber(n)]
	end
	M._pydoc_fly_open = function(row)
		local n, name = (row.key or ""):match("^pydoc:@(%d+)#(.+)$")
		if not n then
			-- the name index's own path form ("pydoc:../<sha>.txt#<name>"),
			-- for a page not rendered yet (or rendered by an older version)
			local sha
			sha, name = (row.key or ""):match("^pydoc:%.%./(%x+)%.txt#(.+)$")
			if sha then
				M._pydoc_module_row(1)
				n = M._pydoc_names_memo and M._pydoc_names_memo.sha[sha]
			end
		end
		local r = n and M._pydoc_module_row(n)
		if not r then
			return false
		end
		local py = vim.fn.executable(r.exe) == 1 and r.exe or (M._pydoc_pythons()[1] or {}).exe
		if not py then
			return false
		end
		M._pydoc_open(py, r.mod, name)
		return true
	end

end

return P
