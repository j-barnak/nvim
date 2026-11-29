-- Rocq (formerly Coq). Two plugins, because the tooling is split:
--
-- Coqtail is the base in every case. Neovim ships no syntax, indent or
-- ftplugin for the `coq` filetype and treesitter has no parser; Coqtail
-- supplies all three, plus interactive proof stepping against `coqidetop`
-- (opam: rocqide-server; needs the python3 provider, `pynvim`). It supports
-- Rocq up to 9.3.
--
-- vsrocq.nvim is the language-server route (`vsrocqtop`, opam:
-- vsrocq-language-server) and is used INSTEAD of Coqtail's stepping when
-- that binary is on PATH; Coqtail then only does syntax and indent (its
-- maps and tagfunc are switched off, its :Rocq* commands remain, unused). Its
-- client lags the server by about a year, so if it misbehaves, uninstall
-- vsrocqtop (or drop the second spec) and Coqtail takes over again. It owns
-- its client: `vsrocq` is deliberately absent from lua/config/lsp.lua.
--
-- There is no Rocq formatter. `=` with Coqtail's indent is all there is.
--
-- Keys, both routes, under <leader>l (Coqtail's default <leader>c prefix is
-- the comment operator here): j step forward, k step back, l run to the
-- cursor, G run to the end. Coqtail adds the rest of its set on the same
-- prefix (c start, q stop, T to top, h/a/p/s Check/About/Print/Search ...,
-- :h coqtail-mappings).
local have_vsrocq = vim.fn.executable("vsrocqtop") == 1

return {
	{
		"whonore/Coqtail",
		ft = "coq",
		init = function()
			vim.g.coqtail_map_prefix = "<leader>l"
			-- The insert-mode maps default to the same prefix, which with a
			-- Space leader would fire on " l" while typing a proof.
			vim.g.coqtail_noimap = 1
			if have_vsrocq then
				-- Syntax and indent only; vsrocq.nvim drives the proof and the
				-- language server answers <C-]>. (Not g:loaded_coqtail: with
				-- that set Coqtail's own ftplugin errors on every .v file.)
				vim.g.coqtail_nomap = 1
				vim.g.coqtail_tagfunc = 0
			end
		end,
	},
	{
		"tomtomjhj/vsrocq.nvim",
		cond = have_vsrocq,
		ft = "coq",
		dependencies = { "whonore/Coqtail" },
		opts = {
			vsrocq = { proof = { mode = "Manual" } },
			lsp = {
				on_attach = function(_, buf)
					local function map(lhs, sub, desc)
						vim.keymap.set("n", lhs, "<cmd>VsRocq " .. sub .. "<cr>", { buffer = buf, silent = true, desc = "Rocq: " .. desc })
					end
					map("<leader>lj", "stepForward", "step forward")
					map("<leader>lk", "stepBackward", "step back")
					map("<leader>ll", "interpretToPoint", "run to the cursor")
					map("<leader>lG", "interpretToEnd", "run to the end")
					map("<leader>lp", "panels", "open the goal panels")
				end,
			},
		},
	},
}
