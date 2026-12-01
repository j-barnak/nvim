-- Small helpers shared by the docs browser, the source explorer, the health
-- check and the language-server setup, so the quoting function in particular
-- exists exactly once.
local M = {}

function M.have(bin)
	return vim.fn.executable(bin) == 1
end

function M.fzf()
	return require("fzf-lua")
end

-- POSIX single-quote escaping. Every command string built in this config
-- runs under `sh` (vim.system {"sh","-c",...}, and fzf-lua forces SHELL=sh
-- for its streamed commands), whereas vim.fn.shellescape() quotes for the
-- user's 'shell': with fish it doubles backslashes, which turned python's
-- '\n' into '\\n'.
function M.shq(s)
	return "'" .. tostring(s):gsub("'", "'\\''") .. "'"
end

-- The command a raw fzf-lua source runs to list the files under `dir`, one
-- path per line relative to `dir`. fd when it is installed (Debian/Ubuntu
-- ship it as fdfind); otherwise find, translating the only argument shapes
-- this config passes: `-e EXT` / `--extension EXT` and `--exclude NAME`.
-- Like fd, the find form skips dot-entries (.git, .complete, .webcache).
-- Returns nil when no tool can run the request (a shape only fd knows, or a
-- machine with neither), so the caller can say so instead of showing nothing:
-- with fd missing every chapter book in Books silently opened no picker.
function M.find_cmd(dir, args)
	local fd = M.have("fd") and "fd" or (M.have("fdfind") and "fdfind")
	if fd then
		return fd .. " --base-directory " .. M.shq(dir) .. " --type f " .. args
	end
	if not M.have("find") then
		return nil
	end
	local names, prunes = {}, {}
	local toks = vim.split(args or "", "%s+", { trimempty = true })
	local i = 1
	while i <= #toks do
		local t, v = toks[i], toks[i + 1]
		if t == "--no-ignore" or t == "--hidden" then
			-- fd-only switches; find already ignores no ignore-files, and its
			-- dot-entry pruning is kept (docs trees keep nothing in dot-dirs).
			i = i - 1
		elseif (t == "-e" or t == "--extension") and v then
			names[#names + 1] = "-name " .. M.shq("*." .. v)
		elseif t == "--exclude" and v then
			prunes[#prunes + 1] = "-name " .. M.shq(v) .. " -prune"
		else
			return nil
		end
		i = i + 2
	end
	local cmd = "find . -name '.?*' -prune"
	for _, pr in ipairs(prunes) do
		cmd = cmd .. " -o " .. pr
	end
	cmd = cmd .. " -o -type f"
	if #names > 0 then
		cmd = cmd .. " \\( " .. table.concat(names, " -o ") .. " \\)"
	end
	return "cd " .. M.shq(dir) .. " && " .. cmd .. " -print | sed 's|^\\./||'"
end

-- apt.llvm.org's llvm.sh installs clangd as `clangd-<major>` with no plain
-- `clangd`, so take the unversioned name when there is one and the newest
-- versioned one otherwise.
function M.clangd_bin()
	if M.have("clangd") then
		return "clangd"
	end
	for v = 40, 14, -1 do
		if M.have("clangd-" .. v) then
			return "clangd-" .. v
		end
	end
end

-- TypeScript has two servers and a project gets exactly one of them:
--   tsc    the native compiler's own server (`tsc --lsp`), TypeScript 7+
--   vtsls  the tsserver wrapper, for projects still on TypeScript 6 or older
--          (and Vue / Svelte / tsserver-plugin setups, which 7.0 cannot do)
-- after/lsp/tsc.lua and after/lsp/vtsls.lua both ask the two functions below,
-- so the choice is made in one place (the server list is lua/config/lsp.lua).

-- The project root both servers start from: the nearest package-manager
-- lockfile, else .git, else the cwd. Deno projects return nil (neither
-- server is right for them). Same rule as the stock tsc / vtsls configs.
function M.ts_root(bufnr)
	local project = vim.fs.root(bufnr, { { "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock" }, { ".git" } })
	local deno = vim.fs.root(bufnr, { "deno.json", "deno.jsonc" })
	local deno_lock = vim.fs.root(bufnr, { "deno.lock" })
	if deno_lock and (not project or #deno_lock > #project) then
		return nil
	end
	if deno and (not project or #deno >= #project) then
		return nil
	end
	return project or vim.fn.getcwd()
end

local function is_ts7(bin)
	if not M.have(bin) then
		return false
	end
	local out = vim.system({ bin, "--version" }, { text = true }):wait()
	local major = out.code == 0 and (out.stdout or ""):match("(%d+)%.%d+")
	return major ~= nil and tonumber(major) >= 7
end

-- The `tsc --lsp` capable binary for the project at `root`, or nil when the
-- project should use vtsls. A TypeScript installed in the project decides:
-- 7+ means its own tsc, older means vtsls even if a newer tsc is on PATH
-- (the project pinned that version for a reason). With none installed, a
-- global tsc 7+ is used. Asked once per root; the answer costs a process.
local ts_native = {}
function M.ts_native(root)
	if ts_native[root] == nil then
		local bin = false
		local l_tsc, l_tsgo = root .. "/node_modules/.bin/tsc", root .. "/node_modules/.bin/tsgo"
		if M.have(l_tsc) or M.have(l_tsgo) then
			bin = (is_ts7(l_tsc) and l_tsc) or (is_ts7(l_tsgo) and l_tsgo) or false
		else
			bin = (is_ts7("tsc") and "tsc") or (is_ts7("tsgo") and "tsgo") or false
		end
		ts_native[root] = bin
	end
	return ts_native[root] or nil
end

return M
