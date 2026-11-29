-- nvim-lspconfig is data only now: a directory of lsp/<name>.lua server
-- definitions that Neovim's native client reads off the runtimepath. Nothing
-- calls require("lspconfig") (deprecated); lua/config/lsp.lua enables the
-- servers and after/lsp/<name>.lua holds this config's overrides.
return {
	"neovim/nvim-lspconfig",
	-- On the runtimepath from the start: a file named on the command line
	-- resolves its server config before any lazy trigger could fire.
	lazy = false,
	config = function()
		-- Diagnostics, the LspAttach keymaps and the enable list. Here so it
		-- runs once the stock definitions above are on the runtimepath.
		require("config.lsp")
	end,
}
