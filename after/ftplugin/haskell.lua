-- Haskell-only keys, on top of the general LSP maps (lua/config/lsp.lua).
-- Server settings are in lua/plugins/haskell-tools.lua.
local ok, ht = pcall(require, "haskell-tools")
if not ok then
	return
end
local buf = vim.api.nvim_get_current_buf()
local lhs = {}
local function map(key, fn, desc)
	lhs[#lhs + 1] = key
	vim.keymap.set("n", key, fn, { buffer = buf, silent = true, desc = "Haskell: " .. desc })
end

map("<leader>lh", ht.hoogle.hoogle_signature, "Hoogle the type under the cursor")
map("<leader>le", ht.lsp.buf_eval_all, "evaluate every `-- >>>` snippet")
map("<leader>lr", ht.repl.toggle, "toggle a GHCi repl for the package")
map("<leader>lf", function()
	ht.repl.toggle(vim.api.nvim_buf_get_name(0))
end, "toggle a GHCi repl for this file")
map("<leader>lq", ht.repl.quit, "quit the repl")

vim.b.undo_ftplugin = (vim.b.undo_ftplugin and vim.b.undo_ftplugin .. " | " or "")
	.. "silent! execute 'nunmap <buffer> " .. table.concat(lhs, "' | silent! execute 'nunmap <buffer> ") .. "'"
