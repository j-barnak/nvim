-- Make needs a literal tab before every recipe line, so <Tab> inserts one here
-- whatever the file or project says. vim-sleuth would otherwise override this:
-- a Makefile whose continuation lines are indented with spaces got
-- softtabstop=4 (so <Tab> inserted four spaces even with noexpandtab), and a
-- project .editorconfig with indent_style = space turned expandtab back on.
-- Sleuth runs after this ftplugin, so the settings are applied again once it
-- has finished.
local function tabs(buf)
	if not vim.api.nvim_buf_is_valid(buf) or vim.bo[buf].filetype ~= "make" then
		return
	end
	vim.bo[buf].expandtab = false
	vim.bo[buf].softtabstop = 0
	vim.bo[buf].shiftwidth = 0 -- >> and autoindent follow 'tabstop': one tab
end

local buf = vim.api.nvim_get_current_buf()
tabs(buf)
vim.schedule(function()
	tabs(buf)
end)

vim.b.undo_ftplugin = (vim.b.undo_ftplugin and vim.b.undo_ftplugin .. " | " or "")
	.. "setlocal expandtab< softtabstop< shiftwidth<"
