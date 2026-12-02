-- Proves the search finds every documented name.
--
--   nvim --headless -l Resources/tools/docs_grep_audit.lua [set | set@version ...]
--
-- For each built site on disk (or the ones named), every row of its symbol
-- index (the project's own objects.inv: every function, class, method, macro,
-- struct, command-line option, ...) is searched for through the SAME command
-- line :DocsGrep builds (require("config.docs")._grep_cmd), and two things
-- are required of each:
--   found    the name, typed as the site lists it, returns at least one hit;
--   lands    one of those hits opens the page that documents it.
-- It also runs the fixed queries that used to return nothing. Exit status is
-- non-zero if anything is missed, and the misses are listed.
--
-- Searching 76,000 kernel names one process each would take an hour, so the
-- names go to ripgrep in batches as a pattern file (-f) with --only-matching;
-- every pattern is the literal-mode pattern the picker would build.
vim.opt.rtp:prepend(vim.fn.stdpath("config"))
local docs = require("config.docs")
-- NVIM_DOCS_DATA / NVIM_DOCS_FROZEN override the library (staged copies, tests).
local data_root = (vim.env.NVIM_DOCS_DATA and vim.env.NVIM_DOCS_DATA ~= "") and vim.fs.normalize(vim.env.NVIM_DOCS_DATA)
	or (vim.fn.stdpath("data") .. "/docs")
-- a set name audits every version on disk; "linux@v7.2" one version only
local want, want_ver = {}, {}
for _, a in ipairs(arg or {}) do
	local p, v = a:match("^([^@]+)@(.+)$")
	if p then
		want[p] = true
		want_ver[p] = want_ver[p] or {}
		want_ver[p][v] = true
	else
		want[a] = true
	end
end

local function sh(cmd)
	return vim.fn.system({ "sh", "-c", cmd })
end

-- Run a command and iterate its output lines from a file: rg over a big set
-- (cppreference, the whole library) prints more than one Lua string holds
-- ("string length overflow"), so the output is never held in memory at once.
local function sh_lines(cmd)
	local out = vim.fn.tempname()
	os.execute(cmd .. " > " .. vim.fn.shellescape(out))
	local f = io.open(out, "r")
	-- Unlink at once: the open handle stays readable, and a caller that stops
	-- iterating early (break on the first hit) no longer leaves the file behind
	-- (800 such queries filled /tmp, a RAM-backed tmpfs, with 7.2 GB).
	os.remove(out)
	if not f then
		return function() return nil end
	end
	return function()
		local line = f:read("*l")
		if line == nil then
			f:close()
		end
		return line
	end
end

local failures = 0
local function report(fmt, ...)
	io.stdout:write(string.format(fmt, ...) .. "\n")
end

-- ── fixed regression queries ────────────────────────────────────────────
local fixed = {
	{ "--enable-kvm", "qemu" }, { "-device", "qemu" }, { "*args", "python" }, { "**kwargs", "python" },
	{ "kmalloc(", "linux" }, { "list[int]", "python" }, { "__init__", "python" }, { "os.path.join(", "python" },
	{ "page cache", "linux" }, { "keyword argument", "python" }, { "ABCMeta.register", "python" },
	{ "copy_from_user", "linux" }, { "char *", nil }, { "array[0]", nil }, { "__attribute__", nil },
}
-- The fixed queries are about the real, whole library: on a named subset or
-- an isolated library (NVIM_DOCS_FROZEN / NVIM_DOCS_DATA set: a staged copy,
-- a test) the "(all)" ones are skipped, and so is any whose set is not named.
local isolated = (vim.env.NVIM_DOCS_FROZEN or "") ~= "" or (vim.env.NVIM_DOCS_DATA or "") ~= ""
for _, q in ipairs(fixed) do
	local scope = q[2] and docs._set_scope(q[2]) or nil
	if (q[2] == nil and (isolated or next(want) ~= nil)) or (q[2] and next(want) ~= nil and not want[q[2]]) then
		report("%-6s %-22s %-8s not in this audit", "skip", q[1], q[2] or "(all)")
	elseif q[2] == nil or scope then
		local cmd = docs._grep_cmd(q[1], scope)
		local n = tonumber(vim.trim(sh(cmd .. " | grep -c ':[0-9][0-9]*:'"))) or 0
		if n == 0 then
			failures = failures + 1
		end
		report("%-6s %-22s %-8s %d hits", n > 0 and "ok" or "MISS", q[1], q[2] or "(all)", n)
	else
		report("%-6s %-22s %-8s not downloaded", "skip", q[1], q[2])
	end
end

-- ── every symbol of every built site ────────────────────────────────────
local function audit_site(prov, ver, site)
	local rows = {}
	for _, ln in ipairs(vim.fn.readfile(site .. "/symbols.tsv")) do
		local sym, kind, rel, line = ln:match("^([^\t]+)\t([^\t]*)\t([^\t]+)\t(%d+)$")
		if sym and kind ~= "c:functionParam" and kind ~= "std:label" and kind ~= "std:doc" then
			rows[#rows + 1] = { sym = sym, kind = kind, rel = rel, line = tonumber(line) }
		end
	end
	local cmd_template, paths = docs._grep_cmd("PLACEHOLDER_QUERY", site)
	-- Swap the single -e pattern for a pattern file, keep every other flag.
	-- --multiline: names of several words ("asynchronous generator") use it,
	-- as the picker does for any query with a space.
	local base = cmd_template:gsub("%-e '[^']*' %-%-", "--multiline --only-matching -f PATFILE --"):gsub(" 2>&1$", "")
	assert(base:find("PATFILE", 1, true), "could not rewrite the grep command")
	local found, lands = {}, {}
	local BATCH = 400
	for i = 1, #rows, BATCH do
		local pats, by_key = {}, {}
		for j = i, math.min(i + BATCH - 1, #rows) do
			local r = rows[j]
			-- The picker's own pattern for the name, between boundaries. The
			-- boundaries only make the batch unambiguous (without them
			-- "os.path" would claim the hit that belongs to "os.path.join");
			-- a name found with them is found without them.
			pats[#pats + 1] = "(?:^|[^\\w.])" .. (docs._literal_pattern(r.sym)) .. "(?:$|[^\\w.]|\\.(?:$|\\W))"
			by_key[r.sym:lower()] = by_key[r.sym:lower()] or {}
			table.insert(by_key[r.sym:lower()], r)
		end
		local pf = vim.fn.tempname()
		vim.fn.writefile(pats, pf)
		local lines = sh_lines(base:gsub("PATFILE", pf) .. " 2>/dev/null")
		os.remove(pf)
		for line in lines do
			local path, _, _, text = line:match("^(.-):(%d+):(%d+):(.*)$")
			if path then
				-- What matched, as typed: escapes out, typographic forms folded.
				local key = text:gsub("\\(.)", "%1"):lower()
				-- Drop the boundary characters the pattern consumed.
				local rs = by_key[key] or by_key[key:sub(2)] or by_key[key:sub(1, -2)] or by_key[key:sub(2, -2)]
					or by_key[key:sub(1, -3)] or by_key[key:sub(2, -3)]
				if rs then
					for _, r in ipairs(rs) do
						found[r] = true
						if path:match("symbols%.tsv$") or path:sub(-#r.rel) == r.rel then
							lands[r] = true
						end
					end
				end
			end
		end
	end
	-- Anything the batches did not credit is searched for on its own, with
	-- exactly the picker's command. In a batch a shorter name can take the
	-- hit of a longer one that starts with it ("--help" / "--help-all"), so
	-- only this individual result is final.
	for _, r in ipairs(rows) do
		if not (found[r] and lands[r]) then
			local lines = sh_lines((docs._grep_cmd(r.sym, site)) .. " 2>/dev/null")
			for line in lines do
				local path = line:match("^(.-):%d+:%d+:")
				if path then
					found[r] = true
					if path:match("symbols%.tsv$") or path:sub(-#r.rel) == r.rel then
						lands[r] = true
						break
					end
				end
			end
		end
	end
	local miss_found, miss_lands, by_kind = {}, {}, {}
	for _, r in ipairs(rows) do
		by_kind[r.kind] = by_kind[r.kind] or { n = 0, miss = 0 }
		by_kind[r.kind].n = by_kind[r.kind].n + 1
		if not found[r] then
			miss_found[#miss_found + 1] = r
			by_kind[r.kind].miss = by_kind[r.kind].miss + 1
		elseif not lands[r] then
			miss_lands[#miss_lands + 1] = r
		end
	end
	report("\n%s %s: %d symbols, %d not found, %d found but not on their own page", prov, ver, #rows, #miss_found, #miss_lands)
	local kinds = vim.tbl_keys(by_kind)
	table.sort(kinds)
	for _, k in ipairs(kinds) do
		report("  %-22s %6d   missed %d", k, by_kind[k].n, by_kind[k].miss)
	end
	for i, r in ipairs(miss_found) do
		if i > 25 then report("  ... %d more", #miss_found - 25) break end
		report("  NOT FOUND  %s  (%s)  %s:%d", r.sym, r.kind, r.rel, r.line)
	end
	for i, r in ipairs(miss_lands) do
		if i > 10 then report("  ... %d more", #miss_lands - 10) break end
		report("  WRONG PAGE %s  (%s)  %s:%d", r.sym, r.kind, r.rel, r.line)
	end
	failures = failures + #miss_found + #miss_lands

	-- The index line itself: the symbol's own name must be on the line the
	-- index points at (that is where :DocsSymbol and an API-index hit land).
	local bad_line, alias, cache = 0, 0, {}
	for _, r in ipairs(rows) do
		local lines = cache[r.rel]
		if not lines then
			local ok, l = pcall(vim.fn.readfile, site .. "/" .. r.rel)
			lines = ok and l or {}
			cache[r.rel] = lines
		end
		local short = r.sym:match("([^.:%s]+)$") or r.sym
		local text = (lines[r.line] or ""):gsub("\\(.)", "%1")
		if r.line > #lines or (r.line > 1 and vim.trim(text) == "") then
			-- Out of range or a blank line: the anchor is wrong.
			bad_line = bad_line + 1
			if bad_line <= 10 then
				report("  BAD LINE   %s  (%s)  %s:%d", r.sym, r.kind, r.rel, r.line)
			end
		elseif r.line > 1 and not text:lower():find(short:lower(), 1, true) then
			-- An alias or a label: the site itself lands on this heading
			-- (json.tool -> "Command-line interface", an old name -> the
			-- function that replaced it). Counted, not a failure.
			alias = alias + 1
		end
	end
	report("  index lines that are blank or out of range: %d   (aliases landing on another name's heading: %d)", bad_line, alias)
	failures = failures + bad_line
end

for prov, pt in vim.fs.dir(data_root) do
	if pt == "directory" and prov:sub(1, 1) ~= "." and (next(want) == nil or want[prov]) then
		for ver, vt in vim.fs.dir(data_root .. "/" .. prov) do
			-- every symbol index of the version: the built site's, the
			-- generated API reference's (api/), a clone's own (wdkddi)
			local vdir = data_root .. "/" .. prov .. "/" .. ver
			if vt == "directory" and (not want_ver[prov] or want_ver[prov][ver]) then
				for _, sub in ipairs({ "site", "api", "" }) do
					local dir = sub == "" and vdir or (vdir .. "/" .. sub)
					if vim.fn.filereadable(dir .. "/symbols.tsv") == 1 then
						audit_site(prov, ver .. (sub ~= "" and sub ~= "site" and (" " .. sub) or ""), dir)
					end
				end
			end
		end
	end
end
-- ── every symbol of every frozen set with an API index ───────────────────
-- Two requirements per name: the picker's search (scoped to the set, the
-- command :DocsGrep <set> runs) returns a hit that opens the documenting
-- page, AND the name's short form occurs in that page's own text, so the
-- page is not reachable only through the index.
local frozen_root = (vim.env.NVIM_DOCS_FROZEN and vim.env.NVIM_DOCS_FROZEN ~= "") and vim.fs.normalize(vim.env.NVIM_DOCS_FROZEN)
	or (vim.fn.stdpath("config") .. "/Resources/docs")
local function audit_frozen(set, symf)
	local rows = {}
	for _, ln in ipairs(vim.fn.readfile(symf)) do
		local sym, kind, url, line = ln:match("^([^\t]+)\t([^\t]*)\t(%S+)\t(%d+)$")
		if sym and not kind:match("label$") and not kind:match("^std:doc") then
			rows[#rows + 1] = { sym = sym, kind = kind, url = url, line = tonumber(line), sha = vim.fn.sha256(url) }
		end
	end
	local scope = frozen_root .. "/" .. set
	local cmd_template = docs._grep_cmd("PLACEHOLDER_QUERY", scope)
	local base = cmd_template:gsub("%-e '[^']*' %-%-", "--multiline --only-matching -f PATFILE --"):gsub(" 2>&1$", "")
	local found, inpage, cache = {}, {}, {}
	local function page(r)
		local lines = cache[r.sha]
		if not lines then
			local ok, l = pcall(vim.fn.readfile, frozen_root .. "/.webcache/" .. r.sha .. ".txt")
			-- As the page reads: escapes out, links as their text.
			lines = ok and table.concat(l, "\n"):gsub("\\(%p)", "%1"):gsub("%[([^%]\n]*)%]%b()", "%1"):lower() or ""
			cache[r.sha] = lines
		end
		return lines
	end
	-- found: one batched pass per 400 names, then each miss individually.
	local BATCH = 400
	for i = 1, #rows, BATCH do
		local pats, by_key = {}, {}
		for j = i, math.min(i + BATCH - 1, #rows) do
			local r = rows[j]
			pats[#pats + 1] = (docs._literal_pattern(r.sym))
			by_key[r.sym:lower()] = by_key[r.sym:lower()] or {}
			table.insert(by_key[r.sym:lower()], r)
		end
		local pf = vim.fn.tempname()
		vim.fn.writefile(pats, pf)
		local lines = sh_lines(base:gsub("PATFILE", pf) .. " 2>/dev/null")
		os.remove(pf)
		for line in lines do
			local path, _, _, text = line:match("^(.-):(%d+):(%d+):(.*)$")
			if path then
				local key = text:gsub("\\(.)", "%1"):lower()
				for _, r in ipairs(by_key[key] or {}) do
					if path:match("symbols%.tsv$") or path:find(r.sha, 1, true) then
						found[r] = true
					end
				end
			end
		end
	end
	for _, r in ipairs(rows) do
		if not found[r] then
			local lines = sh_lines((docs._grep_cmd(r.sym, scope)) .. " 2>/dev/null")
			for line in lines do
				local path = line:match("^(.-):%d+:%d+:")
				if path and (path:match("symbols%.tsv$") or path:find(r.sha, 1, true)) then
					found[r] = true
					break
				end
			end
		end
		-- The short form: the last component of a dotted / :: path, or the
		-- name itself for a title ("printf").
		local short = (r.sym:match("([^.:]+)$") or r.sym):gsub("%(.*$", ""):lower()
		-- A one- or two-character member (MemLeak.b, option -a) is not a
		-- meaningful text search; its anchor landing in the page is the proof.
		if page(r):find(short, 1, true) or (#short <= 2 and r.line > 1) then
			inpage[r] = true
		elseif r.kind:match(":alias$") then
			-- an alias the page never spells out (GDB's "set task exc-port"
			-- of "set task exception-port") lands on its command's entry,
			-- as the site audit's aliases land on another name's heading
			inpage[r] = true
		elseif r.kind:match(":command$") and r.sym:find(" ", 1, true) then
			-- a subcommand documented under its prefix's entry (GDB's
			-- "catch exec" is the item "exec" under "catch event"): every
			-- word of it is on the page
			local all = true
			for w in r.sym:lower():gmatch("%S+") do
				-- (GDB's "maintenance" is written "maint" as often as not)
				if not page(r):find(w, 1, true) and not (w == "maintenance" and page(r):find("maint", 1, true)) then
					all = false
					break
				end
			end
			inpage[r] = all
		end
		-- A name expanded from a pattern the page writes (NASM's JNE from the
		-- `Jcc` family row): its kind names the family, e.g. "nasm:insn-cc(Jcc)",
		-- and the page must contain that family name instead.
		local fam = not inpage[r] and r.kind and r.kind:match("%-cc%((.-)%)$")
		if fam and page(r):find(fam:lower(), 1, true) then
			inpage[r] = true
		end
	end
	local nf, np = {}, {}
	for _, r in ipairs(rows) do
		if not found[r] then nf[#nf + 1] = r elseif not inpage[r] then np[#np + 1] = r end
	end
	report("\n%s (frozen): %d symbols, %d not found by search, %d whose page text lacks the name", set, #rows, #nf, #np)
	for i, r in ipairs(nf) do
		if i > 15 then report("  ... %d more", #nf - 15) break end
		report("  NOT FOUND  %s  (%s)  %s", r.sym, r.kind, r.url)
	end
	for i, r in ipairs(np) do
		if i > 15 then report("  ... %d more", #np - 15) break end
		report("  NOT IN PAGE %s  (%s)  %s", r.sym, r.kind, r.url)
	end
	failures = failures + #nf + #np
end

for _, symf in ipairs(vim.fn.globpath(frozen_root, "*/symbols.tsv", false, true)) do
	local set = vim.fs.basename(vim.fs.dirname(symf))
	if next(want) == nil or want[set] then
		audit_frozen(set, symf)
	end
end

report("\n%s", failures == 0 and "PASS: nothing missed" or ("FAIL: " .. failures .. " problems"))
-- (:cquit, not os.exit: VimLeavePre must run, or the background jobs config.docs
-- started - pydoc's names-scan - outlive this nvim)
vim.cmd("cquit " .. (failures == 0 and 0 or 1))
