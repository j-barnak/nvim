-- Rust (rustaceanvim): owns the rust-analyzer client, so `rust_analyzer` is
-- deliberately absent from the enable list in lua/config/lsp.lua.
--
-- No setup() call: the plugin is a filetype plugin that reads
-- vim.g.rustaceanvim, which has to exist before it loads (hence `init`, and
-- hence not after/ftplugin/rust.lua, which is where the Rust-only keymaps
-- are). rust-analyzer itself is the rustup component
-- (`rustup component add rust-analyzer`), so it always matches the toolchain.
return {
	"mrcjkb/rustaceanvim",
	version = "^9", -- 9.x needs Neovim 0.12
	-- It lazy-loads itself on the rust filetype.
	lazy = false,
	init = function()
		vim.g.rustaceanvim = {
			server = {
				default_settings = {
					["rust-analyzer"] = {
						-- Analyse code behind every feature flag, not just the
						-- default set.
						cargo = { features = "all" },
						-- Clippy's lints as the on-save diagnostics.
						check = { command = "clippy" },
						files = { exclude = { ".direnv", ".git", "target", "node_modules" } },
						inlayHints = {
							closureReturnTypeHints = { enable = "with_block" },
							lifetimeElisionHints = { enable = "skip_trivial", useParameterNames = true },
							closingBraceHints = { minLines = 20 },
						},
					},
				},
			},
		}
	end,
}
