-- ty: a project root when there is one (nvim-lspconfig's markers), otherwise
-- the file's own directory. With no marker the workspace used to fall back to
-- the current directory (often $HOME), and with a venv active ty then failed
-- to load $HOME as a project ("LSP[ty] Failed to load project for workspace
-- file:///home/…"), an ERROR on every lone .py file.
---@type vim.lsp.Config
return {
	root_dir = function(bufnr, on_dir)
		local markers = { "ty.toml", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", ".git" }
		local root = vim.fs.root(bufnr, markers)
		local home = vim.uv.os_homedir()
		if not root or root == home then
			local name = vim.api.nvim_buf_get_name(bufnr)
			root = name ~= "" and vim.fs.dirname(name) or nil
		end
		if root then
			on_dir(root)
		end
	end,
}
