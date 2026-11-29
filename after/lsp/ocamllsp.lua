-- OCaml (ocaml-lsp-server; `opam install ocaml-lsp-server`, per switch, so
-- start Neovim from a shell where the switch is active). Everything below is
-- off by default in the server. It only knows what was last built: keep
-- `dune build --watch` running beside the editor.
--
-- Note the settings are top-level, with no "ocamllsp" wrapper key.

---@type vim.lsp.Config
return {
	settings = {
		codelens = { enable = true },
		extendedHover = { enable = true },
		syntaxDocumentation = { enable = true },
		inlayHints = { hintPatternVariables = true, hintLetBindings = true, hintFunctionParams = true },
		merlinJumpCodeActions = { enable = true },
	},
}
