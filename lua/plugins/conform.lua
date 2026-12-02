-- Formatting, on demand only (conform.nvim).
--
-- Nothing formats on save: <leader>fk (or ==) formats the buffer or the
-- visual selection, asynchronously, and gq uses the same formatters through
-- 'formatexpr'.
--
-- A filetype with a real formatter gets that formatter. One with none but an
-- attached language server that can format gets the server (lsp_format =
-- "fallback"; "prefer" where the server is the better formatter). Everything
-- else falls through to the "_" entry, conform's built-in trim_whitespace +
-- trim_newlines. Rocq has no usable formatter anywhere, so `coq` gets only
-- that trim.
--
-- Tools (this machine, Ubuntu 26.04): clang-format, ormolu, ocamlformat,
-- racket (+ `raco pkg install fmt`) from apt; ruff is the static release binary and
-- prettier + prettierd come from npm, both in ~/.local/bin; rustfmt from rustup.
-- fourmolu from cabal, mbake from pipx, google-java-format and Verible
-- (verible-verilog-format/-ls) from their GitHub releases; nixfmt needs Nix. Install.sh records all of them.
-- :ConformInfo shows what is found.

-- biome-check only runs where the project has a biome.json (require_cwd
-- below), so a Biome project is formatted by Biome and everything else by
-- prettier.
local web = { "biome-check", "prettierd", "prettier", stop_after_first = true }

return {
	"stevearc/conform.nvim",
	-- Loaded by its command or by a mapping.
	cmd = { "ConformInfo" },
	keys = {
		{
			"<leader>fk",
			function()
				require("conform").format({ async = true })
			end,
			mode = { "n", "x" },
			desc = "Format buffer / selection",
		},
		{
			"==",
			function()
				require("conform").format({ async = true })
			end,
			mode = { "n", "x" },
			desc = "Format buffer / selection",
		},
	},
	init = function()
		-- gq and = use the same formatters (falls back to the built-in behaviour
		-- for filetypes with none).
		vim.o.formatexpr = "v:lua.require'conform'.formatexpr()"
	end,
	opts = {
		notify_no_formatters = false,
		default_format_opts = { lsp_format = "fallback" },
		formatters = {
			["biome-check"] = { require_cwd = true },
		},
		formatters_by_ft = {
			c = { "clang-format" },
			cpp = { "clang-format" },
			cmake = { lsp_format = "prefer" }, -- neocmakelsp
			rust = { "rustfmt" },
			python = { "ruff_organize_imports", "ruff_format" },
			-- fourmolu when it is installed, else the ormolu from apt.
			haskell = { "fourmolu", "ormolu", stop_after_first = true },
			-- conform has no cabal-gild entry; HLS runs it.
			cabal = { lsp_format = "prefer" },
			javascript = web,
			javascriptreact = web,
			typescript = web,
			typescriptreact = web,
			json = web,
			java = { "google-java-format" },
			-- --enable-outside-detected-project is in conform's definition, so a
			-- file with no .ocamlformat nearby still formats.
			ocaml = { "ocamlformat" },
			dune = { "format-dune-file" },
			racket = { "racketfmt" }, -- `raco fmt` (the fmt package)
			sml = { "smlfmt" },
			nix = { "nixfmt" },
			make = { "bake" }, -- mbake; conform's name for it is "bake"
			-- verible-verilog-format; a .rules.verible_format / --flagfile in the
			-- project is honoured. (.v stays Rocq: lua/config/options.lua.)
			systemverilog = { "verible" },
			verilog = { "verible" },
			sh = { "shfmt" },
			bash = { "shfmt" },
			zsh = { "shfmt" }, -- close enough for zsh; shfmt has no zsh dialect
			["_"] = { "trim_whitespace", "trim_newlines" },
		},
	},
}
