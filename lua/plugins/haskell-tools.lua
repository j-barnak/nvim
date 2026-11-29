-- Haskell (haskell-tools.nvim): owns the haskell-language-server client for
-- Haskell and cabal files, so `hls` is deliberately absent from the enable
-- list in lua/config/lsp.lua.
--
-- No setup() call; it reads vim.g.haskell_tools, set in `init` so it exists
-- before the plugin loads. HLS comes from ghcup (`ghcup install hls`), built
-- for the GHC in use. Formatting: fourmolu is compiled into HLS, cabal-gild
-- has to be on PATH (`cabal install cabal-gild`). Haskell-only keys are in
-- after/ftplugin/haskell.lua.
return {
	"mrcjkb/haskell-tools.nvim",
	version = "^11", -- 11.x needs Neovim 0.12
	-- It lazy-loads itself on the haskell / cabal filetypes.
	lazy = false,
	init = function()
		vim.g.haskell_tools = {
			hls = {
				settings = {
					haskell = {
						formattingProvider = "fourmolu",
						cabalFormattingProvider = "cabal-gild",
					},
				},
			},
		}
	end,
}
