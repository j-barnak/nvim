-- Rust-only keys, on top of the general LSP maps (lua/config/lsp.lua). The
-- server settings are in lua/plugins/rustaceanvim.lua; vim.g.rustaceanvim
-- must not be set from here, this file runs too late for it.
local buf = vim.api.nvim_get_current_buf()
local lhs = {}
local function map(key, args, desc)
	lhs[#lhs + 1] = key
	vim.keymap.set("n", key, function()
		vim.cmd.RustLsp(args)
	end, { buffer = buf, silent = true, desc = "Rust: " .. desc })
end

-- (<leader>a and <leader>k become rustaceanvim's grouped code actions and
-- hover-with-actions in lua/config/lsp.lua: they have to be set after the
-- general maps, which land when the server attaches, later than this file.)
map("<leader>le", { "explainError", "current" }, "explain error (rustc --explain)")
map("<leader>ld", { "renderDiagnostic", "current" }, "render diagnostic as cargo prints it")
map("<leader>lD", "relatedDiagnostics", "related diagnostics")
map("<leader>lm", "expandMacro", "expand macro")
map("<leader>lr", "runnables", "runnables")
map("<leader>lt", "testables", "testables")
map("<leader>lo", "openDocs", "open docs.rs for the symbol")
map("<leader>lc", "openCargo", "open Cargo.toml")
map("<leader>lp", "parentModule", "parent module")

vim.b.undo_ftplugin = (vim.b.undo_ftplugin and vim.b.undo_ftplugin .. " | " or "")
	.. "silent! execute 'nunmap <buffer> " .. table.concat(lhs, "' | silent! execute 'nunmap <buffer> ") .. "'"
