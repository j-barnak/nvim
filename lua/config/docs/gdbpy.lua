-- GDB's Python API manual (the "Extending GDB using Python" node of the GDB
-- manual and every node under it), one frozen set per GDB release:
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

	M._gdbpy = {}
	-- The versions on disk, newest first.
	M._gdbpy.versions = function()
		local out = {}
		for _, f in ipairs(vim.fn.glob(frozen_root .. "/gdb-python-*/index.tsv", false, true)) do
			local v = vim.fs.basename(vim.fs.dirname(f)):match("^gdb%-python%-(%d[%d.]*)$")
			if v then
				out[#out + 1] = v
			end
		end
		table.sort(out, newer)
		return out
	end
	-- The installed gdb's version ("17.1"), once.
	M._gdbpy.installed = function()
		if M._gdbpy._installed == nil then
			M._gdbpy._installed = false
			if vim.fn.executable("gdb") == 1 then
				local out = vim.fn.system({ "gdb", "--version" })
				M._gdbpy._installed = (out or ""):match("^GNU gdb[^\n]-(%d+%.%d+)") or false
			end
		end
		return M._gdbpy._installed or nil
	end
	M._gdbpy.MENU = { "Browse nodes (chapter -> node)", "API index (every documented name)", "Search this version" }
	M._gdbpy.menu = function(ver)
		local set = "gdb-python-" .. ver
		local function run()
			E.set_last_picker(run)
			E.docs_fzf_exec(M._gdbpy.MENU, {
				prompt = "GDB " .. ver .. " Python API> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						local s = sel and sel[1]
						if not s then
							return
						end
						if s:match("^Browse") then
							return E.frozen_nested(set, "GDB " .. ver .. " Python API> ")()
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
	M._gdbpy.pick = function()
		local vers = M._gdbpy.versions()
		if #vers == 0 then
			return vim.notify("GDB Python API: no gdb-python-<version> set in " .. frozen_root, vim.log.levels.WARN)
		end
		local inst = M._gdbpy.installed()
		local rows = {}
		for i, v in ipairs(vers) do
			rows[i] = v .. (i == 1 and "  (newest release)" or "") .. (v == inst and "  (installed gdb)" or "")
		end
		local function run()
			E.set_last_picker(run)
			E.docs_fzf_exec(rows, {
				prompt = "GDB Python API version> ",
				fzf_opts = { ["--no-multi"] = true },
				actions = {
					["default"] = function(sel)
						local v = sel and sel[1] and sel[1]:match("^(%S+)")
						if v then
							M._gdbpy.menu(v)
						end
					end,
				},
			})
		end
		run()
	end
end

return G
