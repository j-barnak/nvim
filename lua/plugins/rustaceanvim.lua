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
				-- rustaceanvim's own test, plus: never in the :Docs source
				-- trees, which run their own offline rust-analyzer
				-- (lua/config/src_lsp.lua).
				auto_attach = function(bufnr)
					if vim.bo[bufnr].buftype ~= "" then
						return false
					end
					local path = vim.api.nvim_buf_get_name(bufnr)
					if path == "" or path:match("^%a[%w+.-]*://") then
						return false
					end
					if require("config.src_lsp").is_src_path(path) then
						return false
					end
					-- Only inside a Cargo project (or a rust-project.json one).
					-- On a stable toolchain rust-analyzer cannot load a lone .rs
					-- file (it asks cargo for `-Zscript`, nightly-only), and its
					-- multi-line "Failed to load workspaces" notice then raised a
					-- Press-ENTER prompt (cmdheight=0).
					if not vim.fs.root(bufnr, { "Cargo.toml", "rust-project.json" }) then
						return false
					end
					return vim.fn.executable("rust-analyzer") == 1
				end,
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
