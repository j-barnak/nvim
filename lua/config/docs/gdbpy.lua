-- GDB's documentation, one frozen set per GDB release and family:
--   gdb-manual-<version>  the whole user manual ("Debugging with GDB"), one
--                         page per node (Resources/tools/gdbman_set_idx.py)
--   gdb-python-<version>  its Python API part (gdbpy_set_idx.py)
-- (the same pages: the Python nodes are shared). The Python API, as before:
-- Resources/docs/gdb-python-<version> (Resources/tools/gdbpy_set_idx.py,
-- docsbuild.py; the newest release from its own HTML, older ones rendered
-- from their Texinfo with makeinfo).
--
--   :Docs gdb  -> "Python API (gdb module)" -> version (newest first; the
--   installed gdb's marked) -> Browse nodes (chapter -> node) / API index
--   (every documented name, :DocsSymbol) / Search this version (:DocsGrep)
--
-- :Docs gdb-python opens the version picker directly; :DocsGrep / :DocsFile
-- / :DocsSymbol gdb-python search the newest version (search.lua's
-- versioned-family rule), gdb-python-<version> one version, and :DocsGrep
-- gdb takes in the newest version beside the user manual.
local G = {}

function G.setup(M, E)
	local frozen_root = E.frozen_root

	local function vkey(v)
		local k = {}
		for n in v:gmatch("%d+") do
			k[#k + 1] = tonumber(n)
		end
		return k
	end
	local function newer(a, b)
		local x, y = vkey(a), vkey(b)
		for i = 1, math.max(#x, #y) do
			if (x[i] or 0) ~= (y[i] or 0) then
				return (x[i] or 0) > (y[i] or 0)
			end
		end
		return false
	end

	-- One family of frozen sets kept per release (gdb-python-<v>, gdb-manual-<v>):
	-- versions newest first, a version's menu, the version picker.
	local function family(prefix, label, browse_row)
		local F = {}
		F.versions = function()
			local out = {}
			for _, f in ipairs(vim.fn.glob(frozen_root .. "/" .. prefix .. "-*/index.tsv", false, true)) do
				local v = vim.fs.basename(vim.fs.dirname(f)):sub(#prefix + 2)
				if v:match("^%d[%d.]*$") then
					out[#out + 1] = v
				end
			end
			table.sort(out, newer)
			return out
		end
		F.installed = function()
			return M._gdb_installed()
		end
		F.MENU = { browse_row, "API index (every documented name)", "Search this version" }
		F.menu = function(ver)
			local set = prefix .. "-" .. ver
			local rows = vim.deepcopy(F.MENU)
			-- the manual's version: the commands its source registers that it
			-- does not document (gdb-commands-<v>, Resources/tools/gdbcmds_build.py)
			local extra = prefix == "gdb-manual" and ("gdb-commands-" .. ver) or nil
			if extra and vim.fn.filereadable(frozen_root .. "/" .. extra .. "/index.tsv") == 1 then
				rows[#rows + 1] = "Commands not in the manual (from the source)"
			end
			local function run()
				E.set_last_picker(run)
				E.docs_fzf_exec(rows, {
					prompt = "GDB " .. ver .. " " .. label .. "> ",
					fzf_opts = { ["--no-multi"] = true },
					actions = {
						["default"] = function(sel)
							local s = sel and sel[1]
							if not s then
								return
							end
							if s:match("^Commands not in the manual") then
								return E.frozen_web(extra, "GDB " .. ver .. " commands not in the manual> ")()
							end
							if s:match("^Browse") then
								return E.frozen_nested(set, "GDB " .. ver .. " " .. label .. "> ")()
							elseif s:match("^API index") then
								return M.symbols(set)
							end
							return M._docs_grep({ scope = frozen_root .. "/" .. set })
						end,
					},
				})
			end
			run()
		end
		F.pick = function()
			local vers = F.versions()
			if #vers == 0 then
				return require("config.docs.msg").notify("GDB " .. label .. ": no " .. prefix .. "-<version> set in " .. frozen_root, vim.log.levels.WARN)
			end
			local inst = F.installed()
			local rows = {}
			for i, v in ipairs(vers) do
				rows[i] = v .. (i == 1 and "  (newest release)" or "") .. (v == inst and "  (installed gdb)" or "")
			end
			local function run()
				E.set_last_picker(run)
				E.docs_fzf_exec(rows, {
					prompt = "GDB " .. label .. " version> ",
					fzf_opts = { ["--no-multi"] = true },
					actions = {
						["default"] = function(sel)
							local v = sel and sel[1] and sel[1]:match("^(%S+)")
							if v then
								F.menu(v)
							end
						end,
					},
				})
			end
			run()
		end
		return F
	end
	-- The installed gdb's version ("17.1"), once.
	M._gdb_installed = function()
		if M._gdb_inst == nil then
			M._gdb_inst = false
			if vim.fn.executable("gdb") == 1 then
				local out = vim.fn.system({ "gdb", "--version" })
				M._gdb_inst = (out or ""):match("^GNU gdb[^\n]-(%d+%.%d+)") or false
			end
		end
		return M._gdb_inst or nil
	end
	M._gdbpy = family("gdb-python", "Python API", "Browse nodes (chapter -> node)")
	M._gdbman = family("gdb-manual", "manual", "Browse the manual (chapter -> node)")
end

return G
