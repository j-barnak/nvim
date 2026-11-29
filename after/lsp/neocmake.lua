-- CMake (neocmakelsp; `cargo install neocmakelsp`). Formatting and linting
-- are both opt-in on the server side.

---@type vim.lsp.Config
return {
	init_options = {
		format = { enable = true },
		lint = { enable = true },
	},
}
