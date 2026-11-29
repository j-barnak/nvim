-- Racket (racket-langserver; `raco pkg install racket-langserver`). The
-- stock config also claims the scheme filetype; this one is for Racket only.

---@type vim.lsp.Config
return {
	filetypes = { "racket" },
	settings = {
		["racket-langserver"] = {
			-- Server-side formatting through the same `fmt` package conform's
			-- racketfmt uses (the server's own default is a simpler indenter).
			formatting = { documentFormatter = "fmt", indentationFormatter = "fixw" },
		},
	},
}
