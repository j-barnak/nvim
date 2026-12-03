-- Ergonomic, no-LSP source exploration for the projects :Docs already knows.
-- Shallow-clones a project's full source (separate from the tiny docs clone),
-- builds a ctags index once, scopes &tags per-buffer so <C-]>/<C-t> work, and
-- opens fzf-lua rooted there (files, and ctrl-g grep / ctrl-t symbol tags).
local M = {}
-- one row, never "Press ENTER" (lua/config/docs/msg.lua)
local notify = require("config.docs.msg").notify

local data_root = vim.fn.stdpath("data") .. "/src"
local util = require("config.util")
local fzf, have, shq = util.fzf, util.have, util.shq -- shq: POSIX quoting, the clone script runs under `sh -c`

local _universal -- cached: ctags flavour is fixed for the session
local function is_universal()
	if _universal == nil then
		_universal = (vim.fn.system({ "ctags", "--version" })):match("Universal Ctags") ~= nil
	end
	return _universal
end

local EXCLUDE = {
	".git", "node_modules", "target", "build", "dist", "out", "bin", "obj",
	"vendor", "third_party", "testdata", "corpus", ".venv", "venv", "__pycache__",
	-- what src_prepare.py adds to a tree (kernel O= dir, clangd's index, the
	-- databases), and JSON that is data rather than declarations
	".build", ".cdb", ".cache", "compile_commands.json", "rust-project.json", ".src_prepare.json",
	"package-lock.json", "*.min.js",
	-- test programs, not the project's API (Styx: 285k tags)
	"test-binaries",
}
-- Universal Ctags languages. Make/Kconfig/Asm/DTS cover the kernel's and
-- QEMU's build files, entry code and device trees. *.json goes to QAPI, a
-- one-regex language for QEMU's schema definitions ({ 'command': 'name' ...);
-- ctags' own JSON parser would index every key of every data file (AFL++'s
-- grammar automata alone came to 900k tags) and finds no QAPI names anyway.
-- Bump TAGS_VERSION when this changes: a tree indexed otherwise is
-- re-indexed on its next open.
local LANGS = "C,C++,C#,Python,Go,Rust,Java,JavaScript,TypeScript,Lua,Ruby,Sh,Make,Kconfig,Asm,DTS,Yaml,QAPI"
local QAPI = {
	"--langdef=QAPI", "--map-QAPI=+.json",
	"--regex-QAPI=/^\\{ *'(struct|union|enum|command|event|alternate)': *'([A-Za-z0-9_-]+)'/\\2/d,definition/",
}
local TAGS_VERSION = "4 " .. LANGS

-- cwd = repo root, so ctags writes "." -relative paths; the tag file lives at
-- the root and Neovim resolves those against it ('tagrelative'). `excl` adds
-- per-repo excludes (e.g. the kernel's non-native arches / Documentation).
local function ctags_argv(tagfile, excl)
	local uni = is_universal()
	local extra = uni and "--extras=+q" or "--extra=+q" -- Exuberant uses the singular flag
	local langs = uni and LANGS or "C,C++,C#,Python,Go,Java,JavaScript,Lua,Ruby,Sh"
	local argv = { "ctags", extra, "--fields=+n" }
	if uni then
		vim.list_extend(argv, QAPI)
	end
	vim.list_extend(argv, { "--languages=" .. langs, "--sort=yes" })
	-- A symlink in a tree points at a file the walk reaches anyway, so
	-- following it only doubles that file's tags (BCC's per-arch
	-- vmlinux.h -> vmlinux_614.h: 1M duplicate rows in <leader>ft).
	if uni then
		argv[#argv + 1] = "--links=no"
	end
	for _, p in ipairs(EXCLUDE) do
		argv[#argv + 1] = "--exclude=" .. p
	end
	for _, p in ipairs(excl or {}) do
		argv[#argv + 1] = "--exclude=" .. p
	end
	vim.list_extend(argv, { "-R", "-f", tagfile, "." })
	return argv
end

-- 'tags' is global-local; set it buffer-local for files under this repo.
-- gd / gr / hover / symbols in these buffers come from config.src_lsp (the
-- tree's language server when it is ready, else this tag file, else
-- ripgrep), which also makes them read-only. `restore_fn` (when source was
-- entered from a doc via gs) also binds ctrl-g in every source buffer, so the
-- reader can jump straight back to the doc they came from without hunting
-- for the docs window or :q-ing out.
local function scope_tags(dir, tagfile, restore_fn)
	vim.api.nvim_create_autocmd({ "BufReadPost", "BufNewFile" }, {
		group = vim.api.nvim_create_augroup("SrcTags:" .. dir, { clear = true }),
		pattern = dir .. "/*",
		callback = function(ev)
			vim.bo[ev.buf].tags = tagfile
			if restore_fn then
				-- (the tree's recorded back target, looked up when pressed)
				vim.keymap.set("n", "<C-g>", function() vim.schedule(M._back[dir] or restore_fn) end,
					{ buffer = ev.buf, silent = true, desc = "src: back to documentation" })
			end
		end,
	})
end

-- When a source file first shows in `win`, arm restore_fn to run when that
-- window later closes (:q), so exploring source in the docs split and then
-- quitting drops you back on the doc. One shared augroup (not per-window), so
-- a cancelled picker (no source file ever opened) leaves no lingering arm: the
-- next gs, or the reset below, clears it. Only one restore can be pending.
local function arm_restore(win, dir, restore_fn)
	local grp = vim.api.nvim_create_augroup("SrcBack", { clear = true })
	vim.api.nvim_create_autocmd("BufWinEnter", {
		group = grp,
		pattern = dir .. "/*", -- only source files, so it doesn't fire session-wide
		callback = function(ev)
			local f = vim.api.nvim_buf_get_name(ev.buf)
			if f:sub(1, #dir) == dir and vim.api.nvim_get_current_win() == win then
				pcall(vim.api.nvim_del_augroup_by_id, grp)
				-- A named group (cleared each arm, and by the restore itself) so
				-- a re-armed restore never leaves a stale handler behind.
				local rgrp = vim.api.nvim_create_augroup("SrcBackRestore", { clear = true })
				vim.api.nvim_create_autocmd("WinClosed", {
					group = rgrp,
					pattern = tostring(win),
					once = true,
					callback = function() vim.schedule(restore_fn) end,
				})
				-- :q in the source window when it is the only one would quit
				-- Neovim: give it a sibling first, so :q closes just the source
				-- window and the restore fills the sibling with the doc/menu.
				vim.api.nvim_create_autocmd("QuitPre", {
					group = rgrp,
					callback = function()
						if vim.api.nvim_get_current_win() ~= win then
							return
						end
						local normal = 0
						for _, w in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
							if vim.api.nvim_win_get_config(w).relative == "" then
								normal = normal + 1
							end
						end
						if normal == 1 and #vim.api.nvim_list_tabpages() == 1 then
							vim.cmd("belowright split")
							vim.api.nvim_set_current_win(win)
						end
					end,
				})
			end
		end,
	})
end

-- The back target of each tree (dir -> restore_fn): the doc or menu that
-- opened it, captured once when Explore source ran. The pickers opened FROM
-- the source (:SrcSubmodules, gr's list, the symbol pickers, gd's ripgrep)
-- are never one: their ctrl-g goes to this same place (M.back_actions), so
-- ctrl-g means "back to where the source was opened from" everywhere in it.
M._back = M._back or {}
-- fzf-lua actions for a picker opened from `dir`'s source: ctrl-g = back.
function M.back_actions(dir, actions)
	actions = actions or {}
	local tree = dir and require("config.src_lsp").tree_of(dir .. "/x") or dir
	local back = tree and M._back[tree] or (dir and M._back[dir])
	if back then
		actions["ctrl-g"] = { fn = function() vim.schedule(back) end, exec_silent = true }
	end
	return actions
end

local function open_picker(win, dir, tagfile, restore_fn)
	if restore_fn then
		M._back[dir] = restore_fn
	end
	if vim.api.nvim_win_is_valid(win) then
		vim.api.nvim_set_current_win(win) -- selections open in the docs split
		-- Window-local cd: Neovim chdir's the process to it while this window is
		-- current, so the user's own cwd-based maps (<leader>ff files, <leader>fg
		-- grep) target the source. <leader>ft reads &tags, which scope_tags points
		-- at this repo's .srctags. So all three existing maps just work here.
		pcall(vim.cmd, "lcd " .. vim.fn.fnameescape(dir))
	end
	scope_tags(dir, tagfile, restore_fn)
	if restore_fn then
		arm_restore(win, dir, restore_fn)
	end
	fzf().files({ cwd = dir, prompt = vim.fs.basename(dir) .. " src> " })
end

-- Write to a temp file then rename in, so a <C-]> mid-build never reads a
-- half-written tag file (the kernel index takes ~30-60s in the background).
local function build_tags(dir, excl, cb)
	local tagfile = dir .. "/.srctags"
	local tmp = tagfile .. ".tmp"
	notify("Indexing " .. vim.fs.basename(dir) .. " with ctags …")
	-- 10 min cap: the kernel index is the slow case (~30-60s), so a wedged ctags
	-- would otherwise never fire the callback and the "Indexing …" notice would
	-- hang forever. A timeout SIGKILLs the child, which surfaces as res.code ~= 0.
	vim.system(ctags_argv(tmp, excl), { cwd = dir, text = true, timeout = 600000 }, function(res)
		vim.schedule(function()
			-- Require a clean exit, not merely a readable temp file: a ctags that
			-- died partway (killed, disk full, timeout) leaves a truncated index,
			-- and promoting it to .srctags would cache a half-built tag file that
			-- <C-]> then searches silently. Drop the partial so the next gs retries.
			if res.code == 0 and vim.fn.filereadable(tmp) == 1 then
				vim.uv.fs_rename(tmp, tagfile)
				pcall(vim.fn.writefile, { TAGS_VERSION }, tagfile .. ".version")
				cb(tagfile)
			else
				pcall(vim.fn.delete, tmp)
				notify("ctags failed:\n" .. (res.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
			end
		end)
	end)
end

-- Clone only (no indexing): cb runs as soon as the source is on disk. Clone
-- into <dir>.tmp then rename, so a clone killed midway never leaves a partial
-- checkout that looks complete. Cache key is <dir>/.git.
-- `ref` (optional) is a tag or branch to check out, and `name` may contain a
-- slash, so a versioned project keeps one tree per version (the kernel: docs
-- are already per-version, and source that disagreed with the docs you are
-- reading is worse than no source at all).
local function ensure_clone(name, url, cb, ref, sub, sparse)
	local dir = data_root .. "/" .. name
	if vim.fn.isdirectory(dir .. "/.git") == 1 then
		return cb(dir)
	end
	-- A versioned name ("linux/v6.12", "unicorn/v2.1.4") whose PARENT is itself an
	-- old flat clone from before this provider was versioned: creating the new tree
	-- inside that working tree would nest one git repo in another and silently
	-- double the disk. A small stale clone (a transitioned provider like unicorn,
	-- tens of MB) is removed automatically so the per-version tree just works; only
	-- a LARGE tree (a multi-GB kernel checkout) still refuses with instructions,
	-- since silently deleting gigabytes is the surprise worth avoiding.
	local parent = vim.fs.dirname(dir)
	if parent ~= data_root and vim.fn.isdirectory(parent .. "/.git") == 1 then
		local mb = tonumber((vim.fn.system({ "du", "-sm", parent }) or ""):match("^(%d+)"))
		if not mb or mb > 1024 then -- unknown size or > 1 GB: too big to delete silently
			return notify(
				("Src: %s is a large old unversioned clone. Remove it to use per-version trees:\n  rm -rf %s")
					:format(parent, parent),
				vim.log.levels.ERROR
			)
		end
		notify(("Src: replacing old unversioned %s clone (%d MB) with per-version trees …")
			:format(vim.fs.basename(parent), mb))
		vim.fn.delete(parent, "rf")
	end
	-- Guarded: vim.fn.mkdir raises, so an unwritable data dir turned gs into
	-- an E739 traceback instead of a message. Make the PARENT, not data_root,
	-- so a "<project>/<version>" name does not fail on the missing middle dir.
	if vim.fn.isdirectory(parent) == 0 and not pcall(vim.fn.mkdir, parent, "p") then
		return notify("Src: cannot create " .. parent, vim.log.levels.ERROR)
	end
	notify("Cloning " .. name .. " source (shallow, first time) …")
	local tmp = dir .. ".tmp"
	local steps
	if sparse and sparse ~= "" then
		-- Scoped source: some projects (LibAFL) have dozens of crates but the
		-- reader only wants the handful the book's Crate List names, plus the
		-- example fuzzers. Blobless + --no-cone sparse-checkout materializes only
		-- those paths, so ctags/gs index just them and the clone stays small.
		local paths = table.concat(vim.tbl_map(shq, vim.split(sparse, " ", { trimempty = true })), " ")
		steps = {
			"rm -rf " .. shq(tmp) .. " " .. shq(dir),
			"git -c core.autocrlf=false clone -n --depth=1 --single-branch --no-tags --filter=blob:none "
				.. (ref and ("--branch " .. shq(ref) .. " ") or "")
				.. shq(url) .. " " .. shq(tmp),
			"git -C " .. shq(tmp) .. " sparse-checkout set --no-cone " .. paths,
			"git -C " .. shq(tmp) .. " checkout",
		}
		-- (submodules are fetched lazily, see M.fetch_submodules)
		steps[#steps + 1] = "mv " .. shq(tmp) .. " " .. shq(dir)
	else
		steps = {
			"rm -rf " .. shq(tmp) .. " " .. shq(dir),
			-- Submodules are NOT cloned here: AFL++'s (qemuafl, QEMU-Nyx,
			-- qemu-libafl-bridge, unicornafl, ...) came to ~4.5 GB, and most have
			-- their own :Docs entries. They are fetched on demand, shallow and
			-- blobless, when a path inside one is opened or by :SrcSubmodules
			-- (M.fetch_submodules).
			"git -c core.autocrlf=false clone --depth=1 --single-branch --no-tags "
				.. (ref and ("--branch " .. shq(ref) .. " ") or "")
				.. shq(url) .. " " .. shq(tmp),
			"mv " .. shq(tmp) .. " " .. shq(dir),
		}
	end
	local script = table.concat(steps, " && ")
	vim.system({ "sh", "-c", script }, { text = true, timeout = 900000 }, function(res)
		vim.schedule(function()
			if res.code ~= 0 or vim.fn.isdirectory(dir .. "/.git") == 0 then
				return notify("Source clone failed:\n" .. (res.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
			end
			cb(dir)
		end)
	end)
end

-- Open in the current (docs) window; restore_fn re-renders the doc on :q.
-- The picker opens IMMEDIATELY (fd files + ripgrep are instant even on the
-- kernel); ctags indexes in the background and <C-]> lights up when ready.
function M.open(name, url, restore_fn, excl, ref, sub, sparse)
	if not (have("git") and have("ctags")) then
		return notify("git and ctags are needed for source exploration", vim.log.levels.WARN)
	end
	local win = M._main_win()
	-- Entered from a menu (the version picker's "Explore source", :Src)
	-- rather than from a page: ctrl-g / :q go back to that menu instead.
	local back = restore_fn or M._back_to_menu(win)
	-- Going back (<C-g> or :q) disarms the :q hook, so a later :q in that
	-- window, now showing the doc/menu again, does not "go back" twice.
	restore_fn = function()
		pcall(vim.api.nvim_del_augroup_by_name, "SrcBackRestore")
		pcall(vim.api.nvim_del_augroup_by_name, "SrcBack")
		back()
	end
	ensure_clone(name, url, function(dir)
		-- (ref is consumed by ensure_clone; the tree on disk is already at it)
		open_picker(win, dir, dir .. "/.srctags", restore_fn)
		M._index(name, dir, excl)
		if vim.uv.fs_stat(dir .. "/.gitmodules") then
			M._watch_submodules(dir) -- defined below this function (a local here would be nil)
			local n = 0
			for _, sm in ipairs(M.submodules(dir)) do
				n = n + (sm.fetched and 0 or 1)
			end
			if n > 0 then
				notify(("Src: %d submodule%s not fetched (opening a path inside one fetches it; :SrcSubmodules lists them)")
					:format(n, n > 1 and "s" or ""))
			end
		end
	end, ref, sub, sparse)
end

-- A restore function for source entered from a picker: put back the buffer
-- the window showed, then reopen the picker that launched Explore source
-- (fzf-lua's resume data, snapshotted now, before the files picker below
-- replaces it), with its query.
-- The window the source opens in: the current one, unless that is a float
-- (a picker reopened by ctrl-g can still be current when its row's action
-- runs): then the tab's last used normal window. With the float's id the
-- :q-goes-back arm (arm_restore) never matched, and :q quit Neovim.
function M._main_win()
	local cur = vim.api.nvim_get_current_win()
	if vim.api.nvim_win_get_config(cur).relative == "" then
		return cur
	end
	local prev = vim.fn.win_getid(vim.fn.winnr("#"))
	if prev ~= 0 and vim.api.nvim_win_get_config(prev).relative == "" then
		return prev
	end
	for _, w in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
		if vim.api.nvim_win_get_config(w).relative == "" then
			return w
		end
	end
	return cur
end

function M._back_to_menu(win)
	local prev = vim.api.nvim_win_is_valid(win) and vim.api.nvim_win_get_buf(win) or nil
	-- A :Docs menu row (Explore source) records the picker it was picked in
	-- (docs M._last_action, made by the row's own action): that, not
	-- fzf-lua's "last picker" data, is the menu to return to. fzf-lua's data
	-- may by now be another picker's (the tree's files picker of an earlier
	-- Explore source), which ctrl-g then reopened.
	local docs = package.loaded["config.docs"]
	local la = docs and docs._last_action
	local dsnap = la and la.snap and (vim.uv.now() - (la.t or 0)) < 60000 and la.snap or nil
	if dsnap then
		-- (a copy: fzf-lua writes into the options of the pickers that run
		-- meanwhile, and the menu came back titled "Files")
		local okc, c = pcall(vim.deepcopy, dsnap)
		dsnap = okc and c or dsnap
	end
	local snap
	local ok, cfg = pcall(require, "fzf-lua.config")
	if ok and type(cfg.__resume_data) == "table" and cfg.__resume_data.contents then
		snap = {}
		for k, v in pairs(cfg.__resume_data) do
			snap[k] = v
		end
		-- (its options copied too: the pickers that run meanwhile, fzf-lua
		-- setting up the files picker, wrote into the shared tables, and the
		-- menu came back titled "Files")
		local okc, o = pcall(vim.deepcopy, snap.opts)
		if okc then
			snap.opts = o
		end
	end
	return function()
		-- (the window is gone after :q; the restore then lands in the current one)
		local target = vim.api.nvim_win_is_valid(win) and win or vim.api.nvim_get_current_win()
		if prev and vim.api.nvim_buf_is_valid(prev) then
			pcall(vim.api.nvim_win_set_buf, target, prev)
		elseif require("config.src_lsp").tree_of(vim.api.nvim_buf_get_name(vim.api.nvim_win_get_buf(target))) then
			-- (the buffer it showed is gone: Neovim reuses an empty [No Name]
			-- for the first file. The source must still leave the window, or
			-- opening that same file again shows nothing new, no BufWinEnter
			-- arms the :q-goes-back, and :q quit Neovim.)
			pcall(vim.api.nvim_win_call, target, function() vim.cmd("enew") end)
		end
		if dsnap and docs._resume and docs._resume(dsnap) then
			return
		end
		if snap then
			-- Not fzf-lua's resume(): that first un-hides the files picker
			-- (hidden, not closed, after its last selection); starting the
			-- menu afresh from its saved contents and options discards it.
			cfg.__resume_data = snap
			pcall(function()
				local o = snap.opts
				local q = o.__call_opts and o.__call_opts.query
				if q and #q > 0 then
					o.query = q
				end
				require("fzf-lua.core").fzf_wrap(snap.contents, o)
			end)
		end
	end
end

-- What follows a clone, picker or not: the ctags index (when missing or
-- built with another language list) and, in the background, the compile
-- database / server setup for the tree's language servers
-- (Resources/tools/src_prepare.py; skipped when this commit was already
-- prepared). cb(tagfile) once the index is in place.
function M._index(name, dir, excl, cb)
	if M.tags_stale(dir) then
		build_tags(dir, excl, function(tagfile)
			notify("ctags index ready: " .. vim.fs.basename(dir))
			if cb then
				cb(tagfile)
			end
		end)
	elseif cb then
		cb(dir .. "/.srctags")
	end
	require("config.src_lsp").prepare(name:match("^[^/]+"), dir)
end

-- ── submodules, on demand ────────────────────────────────────────────────

--- The tree's submodules: { {path=, name=, url=, fetched=bool}, ... }.
local subcache = {} -- dir -> list (git config is read once per tree; fetches refresh .fetched)
function M.submodules(dir)
	if subcache[dir] then
		for _, sm in ipairs(subcache[dir]) do
			sm.fetched = sm.fetched or vim.uv.fs_stat(sm.abs .. "/.git") ~= nil
		end
		return subcache[dir]
	end
	local out = {}
	local res = vim.system({ "git", "-C", dir, "config", "--file", ".gitmodules", "--get-regexp", "^submodule\\..*\\.path$" },
		{ text = true }):wait(10000)
	for line in (res.stdout or ""):gmatch("[^\n]+") do
		local name, path = line:match("^submodule%.(.-)%.path%s+(.+)$")
		if path then
			local abs = dir .. "/" .. path
			out[#out + 1] = {
				name = name, path = path, abs = abs,
				fetched = vim.uv.fs_stat(abs .. "/.git") ~= nil,
			}
		end
	end
	subcache[dir] = out
	return out
end

local fetching = {} -- abs path -> true while its fetch runs
M._fetching = fetching
--- Fetch submodules of `dir` (all unfetched ones when `paths` is nil):
--- depth 1, blobless, and their own submodules only one level at a time
--- (they are fetched lazily too). cb(ok) when done.
function M.fetch_submodules(dir, paths, cb)
	local todo = {}
	for _, s in ipairs(M.submodules(dir)) do
		if not s.fetched and not fetching[s.abs] and (not paths or vim.tbl_contains(paths, s.path)) then
			todo[#todo + 1] = s
			fetching[s.abs] = true
		end
	end
	if #todo == 0 then
		return cb and cb(true)
	end
	local list = vim.tbl_map(function(s) return s.path end, todo)
	notify("Src: fetching submodule" .. (#todo > 1 and "s " or " ") .. table.concat(list, ", ") .. " (shallow) …")
	local argv = { "git", "-C", dir, "-c", "protocol.file.allow=always", "submodule", "update", "--init",
		"--depth", "1", "--filter=blob:none", "--" }
	vim.list_extend(argv, list)
	vim.system(argv, { text = true, timeout = 1800000 }, function(res)
		vim.schedule(function()
			for _, s in ipairs(todo) do
				fetching[s.abs] = nil
			end
			if res.code ~= 0 then
				notify("Src: submodule fetch failed:\n" .. (res.stderr or ""):sub(1, 300), vim.log.levels.ERROR)
			else
				notify("Src: fetched " .. table.concat(list, ", "))
				-- the new files need tags (and the database, for C)
				pcall(vim.fn.delete, dir .. "/.srctags.version")
			end
			if cb then
				cb(res.code == 0)
			end
		end)
	end)
end

-- Opening a path inside a submodule that is not fetched yet fetches it,
-- then reloads the buffer (an empty directory or a "new file" before).
local function watch_submodules(dir)
	vim.api.nvim_create_autocmd({ "BufEnter", "BufNewFile" }, {
		group = vim.api.nvim_create_augroup("SrcSub:" .. dir, { clear = true }),
		-- any buffer: a directory opened in a file explorer is named by it
		-- (oil://..., trailing slash), not by the plain path
		callback = function(ev)
			local f = vim.api.nvim_buf_get_name(ev.buf):gsub("^%a[%w+.-]*://", ""):gsub("/+$", "")
			if f:sub(1, #dir + 1) ~= dir .. "/" then
				return
			end
			for _, s in ipairs(M.submodules(dir)) do
				if not s.fetched and (f == s.abs or f:sub(1, #s.abs + 1) == s.abs .. "/") then
					M.fetch_submodules(dir, { s.path }, function(ok)
						if ok and vim.api.nvim_buf_is_valid(ev.buf) then
							vim.api.nvim_buf_call(ev.buf, function()
								pcall(vim.cmd, "edit!")
							end)
						end
					end)
					return
				end
			end
		end,
	})
end
M._watch_submodules = watch_submodules

vim.api.nvim_create_user_command("SrcSubmodules", function(o)
	local cur = vim.api.nvim_buf_get_name(0)
	local dir = require("config.src_lsp").tree_of(cur ~= "" and cur or (vim.fn.getcwd() .. "/x"))
	if not dir then
		return notify("Not in a source tree", vim.log.levels.WARN)
	end
	if o.args == "all" then
		return M.fetch_submodules(dir)
	end
	local rows = {}
	for _, s in ipairs(M.submodules(dir)) do
		rows[#rows + 1] = (s.fetched and "fetched  " or "-        ") .. s.path
	end
	if #rows == 0 then
		return notify("No submodules in " .. dir)
	end
	fzf().fzf_exec(rows, {
		prompt = "submodules (enter fetches)> ",
		actions = M.back_actions(dir, { default = function(sel)
			local paths = {}
			for _, r in ipairs(sel or {}) do
				paths[#paths + 1] = r:gsub("^%S+%s+", "")
			end
			M.fetch_submodules(dir, paths)
		end }),
	})
end, { nargs = "?", complete = function() return { "all" } end,
	desc = "Source tree: list / fetch git submodules (shallow, on demand)" })

-- True when the tree has no tag file, or one built with another language
-- list (TAGS_VERSION).
function M.tags_stale(dir)
	local tagfile = dir .. "/.srctags"
	if vim.fn.filereadable(tagfile) == 0 then
		return true
	end
	if not is_universal() then
		return false
	end
	local ok, v = pcall(vim.fn.readfile, tagfile .. ".version")
	return not (ok and v[1] == TAGS_VERSION)
end

-- A directory that is not a clone: an installed Python package in
-- site-packages (:DocsPython's "Browse source"). The same picker, keys,
-- ctrl-g back and language server as a cloned tree (src_lsp.register_tree),
-- with two differences: the directory may not be writable, so the tag file
-- lives in `opts.tagfile` (absolute paths in it), and the files listed and
-- indexed are only `opts.paths` (the package's own, relative to `dir`),
-- not everything else installed beside it.
--   opts = { tagfile, paths = { "pwnlib", "pwn" }, title, venv, python, restore,
--            langs = "Python" (ctags --languages), on_tags(tagfile), file (open it, no picker) }
function M.open_dir(dir, opts)
	opts = opts or {}
	dir = vim.fs.normalize(dir):gsub("/$", "")
	local win = M._main_win()
	local restore_fn = opts.restore or M._back_to_menu(win)
	M._back[dir] = restore_fn
	local tagfile = opts.tagfile or (vim.fn.stdpath("cache") .. "/src-tags/" .. vim.fn.sha256(dir):sub(1, 16) .. ".tags")
	local paths = opts.paths and #opts.paths > 0 and opts.paths or { "." }
	-- this package's paths: their tag file and ctrl-g back
	local tagmap, pats = {}, {}
	for _, p in ipairs(paths) do
		local full = p == "." and dir or vim.fs.normalize(dir .. "/" .. p)
		local isdir = vim.fn.isdirectory(full) == 1
		tagmap[#tagmap + 1] = { prefix = isdir and (full .. "/") or full, tags = tagfile }
		pats[#pats + 1] = isdir and (full .. "/*") or full
	end
	require("config.src_lsp").register_tree(dir, {
		tagmap = tagmap, venv = opts.venv, conda = opts.conda, python = opts.python,
	})
	if vim.api.nvim_win_is_valid(win) then
		vim.api.nvim_set_current_win(win)
		pcall(vim.cmd, "lcd " .. vim.fn.fnameescape(dir))
	end
	vim.api.nvim_create_autocmd({ "BufReadPost", "BufNewFile" }, {
		group = vim.api.nvim_create_augroup("SrcTags:" .. tagfile, { clear = true }),
		pattern = pats,
		callback = function(ev)
			vim.bo[ev.buf].tags = tagfile
			vim.keymap.set("n", "<C-g>", function() vim.schedule(restore_fn) end,
				{ buffer = ev.buf, silent = true, desc = "src: back to documentation" })
		end,
	})
	arm_restore(win, dir, restore_fn)
	local quoted = table.concat(vim.tbl_map(shq, paths), " ")
	if opts.file then
		-- straight to one file (gs on a module's page)
		vim.cmd.edit(vim.fn.fnameescape(opts.file))
	else
		fzf().files({
			cwd = dir,
			prompt = opts.title or (vim.fs.basename(dir) .. " src> "),
			cmd = "find " .. quoted .. " -type f ! -name '*.pyc' ! -path '*/__pycache__/*' 2>/dev/null | sed 's#^\\./##'",
		})
	end
	if have("ctags") and vim.fn.filereadable(tagfile) == 0 then
		vim.fn.mkdir(vim.fs.dirname(tagfile), "p")
		local argv = ctags_argv(tagfile .. ".tmp")
		argv[#argv] = nil -- "." -> the package's own paths, absolute
		if opts.langs then
			-- (an installed package: its code, not the data files it ships)
			for i, x in ipairs(argv) do
				if x:match("^%-%-languages=") then
					argv[i] = "--languages=" .. opts.langs
				end
			end
		end
		for _, p in ipairs(paths) do
			argv[#argv + 1] = p == "." and dir or vim.fs.normalize(dir .. "/" .. p)
		end
		vim.system(argv, { cwd = dir, text = true, timeout = 600000 }, function(res)
			vim.schedule(function()
				if res.code == 0 and vim.fn.filereadable(tagfile .. ".tmp") == 1 then
					vim.uv.fs_rename(tagfile .. ".tmp", tagfile)
					if opts.on_tags then
						opts.on_tags(tagfile)
					end
				else
					pcall(vim.fn.delete, tagfile .. ".tmp")
				end
			end)
		end)
	elseif opts.on_tags then
		opts.on_tags(tagfile)
	end
	return tagfile
end

-- For tests and tools: clone a tree exactly as Explore source does, and the
-- ctags builder (cb(tagfile) once the index is in place).
M._ensure_clone = ensure_clone
M._build_tags = build_tags
M.data_root = data_root

return M
