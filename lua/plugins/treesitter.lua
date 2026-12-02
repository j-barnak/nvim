local ensure = {
	"bash",
	"c",
	"cpp",
	"css",
	"diff",
	"html",
	"javascript",
	"json",
	"lua",
	"luadoc",
	"markdown",
	"markdown_inline",
	"python",
	"query",
	"rust",
	"systemverilog",
	"toml",
	"vim",
	"vimdoc",
}

return {
	"nvim-treesitter/nvim-treesitter",
	branch = "main",
	lazy = false,
	build = ":TSUpdate",
	config = function()
		local nt = require("nvim-treesitter")
		-- install() is a no-op when nothing is missing but still loads the
		-- parser table (~2 ms per launch), so filter against what is installed
		-- and run it off the start path; build = ":TSUpdate" keeps them current.
		vim.schedule(function()
			local installed = nt.get_installed()
			local missing = vim.tbl_filter(function(l)
				return not vim.tbl_contains(installed, l)
			end, ensure)
			if #missing > 0 then
				nt.install(missing)
			end
		end)

		-- NASM source and ```nasm fences (the :Docs NASM manual) use the asm
		-- parser: there is no separate nasm grammar.
		vim.treesitter.language.register("asm", "nasm")

		-- Start treesitter highlighting for any buffer whose parser is available.
		-- If a supported parser isn't installed yet (first run / new language),
		-- install it on demand and start once it finishes.
		vim.api.nvim_create_autocmd("FileType", {
			-- Own augroup (cleared on re-source) so reloading the config never
			-- stacks duplicate handlers.
			group = vim.api.nvim_create_augroup("TreesitterStart", { clear = true }),
			callback = function(args)
				local buf = args.buf
				-- Big-file guard: treesitter highlight + injections get slow on very
				-- large buffers (e.g. the sqlite3.h API header, the GCC manual, big
				-- source files). Skip it past a size threshold; regex syntax stays.
				local nlines = vim.api.nvim_buf_line_count(buf)
				if nlines > 5000 or vim.api.nvim_buf_get_offset(buf, nlines) > 512 * 1024 then
					vim.b[buf].ts_disabled_bigfile = true
					-- The runtime ftplugin (markdown.lua etc.) may already have called
					-- vim.treesitter.start() for this buffer before this autocmd ran, so
					-- returning early left the highlighter active (a 13k-line chapter
					-- spent ~0.5 s parsing and scrolled 5-10x slower). Stop it.
					-- stop() re-runs the syntaxset autocmd when g:syntax_on is set,
					-- sourcing syntax/markdown.vim (with its html/css includes) a
					-- second time in the same FileType chain: 7 ms per open on
					-- these files. The regular handler still runs afterwards.
					local syntax_on = vim.g.syntax_on
					vim.g.syntax_on = nil
					pcall(vim.treesitter.stop, buf)
					vim.g.syntax_on = syntax_on
					return
				end
				local lang = vim.treesitter.language.get_lang(vim.bo[buf].filetype)
				if not lang then
					return
				end
				-- language.add returns (true) / (nil, err); pcall guards a hard error.
				local ok, added = pcall(vim.treesitter.language.add, lang)
				if ok and added then
					pcall(vim.treesitter.start, buf, lang) -- start() raises on a broken query file
				elseif vim.tbl_contains(nt.get_available(), lang) then
					nt.install({ lang }):await(function(err)
						if err then
							return
						end
						vim.schedule(function()
							if vim.api.nvim_buf_is_valid(buf) then
								pcall(vim.treesitter.start, buf, lang)
							end
						end)
					end)
				end
			end,
		})
	end,
}
