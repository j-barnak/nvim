-- OCaml (tarides/ocaml.nvim): the Merlin-style commands ocamllsp exposes
-- beyond plain LSP: type of the enclosing expression (grow / shrink),
-- construct a value for a typed hole, jump to the enclosing fun / let /
-- match, switch between .ml and .mli. The server is `ocamllsp` in
-- lua/config/lsp.lua, with settings in after/lsp/ocamllsp.lua.
--
-- Its commands are mapped under <leader>l in lua/config/lsp.lua (EXTRA),
-- buffer-local to OCaml buffers, not through the plugin's `keymaps` option:
-- the plugin sets those globally, so after the first .ml file they would be
-- live in every buffer, and its defaults sit on <localleader> (Space here
-- too), where <localleader>t would make the gitsigns <leader>tb / <leader>td
-- toggles ambiguous. Passing `keymaps` at all drops the defaults; the four
-- kept here exist only while the type-enclosing window is open.
return {
	"tarides/ocaml.nvim",
	ft = { "ocaml", "ocamlinterface", "menhir", "ocamllex", "dune" },
	opts = {
		keymaps = {
			type_enclosing_grow = "<Up>",
			type_enclosing_shrink = "<Down>",
			type_enclosing_increase = "<Right>",
			type_enclosing_decrease = "<Left>",
		},
	},
}
