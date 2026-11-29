-- clangd's own protocol extensions as commands: :ClangdAST (the AST of the
-- selection), :ClangdTypeHierarchy, :ClangdMemoryUsage. Switch source/header
-- and symbol info come with the stock clangd config already. Keys are
-- under EXTRA.clangd in lua/config/lsp.lua; server flags in
-- after/lsp/clangd.lua.
return {
	"p00f/clangd_extensions.nvim",
	ft = { "c", "cpp", "objc", "objcpp", "cuda" },
	opts = {},
}
