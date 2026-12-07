-- Trailing whitespace: highlighted, and trimmed on every save (trailing spaces
-- and tabs on each line, plus blank lines at the end of the file).
-- <leader>fk still trims too (conform's trim_whitespace, or the filetype's
-- formatter), see conform.lua.
--
-- Not trimmed: diffs and patches, where a context line that is blank in the
-- source is a single space and trimming it breaks the patch; and buffers that
-- are not plain files or cannot be changed (:Docs pages, the read-only :Docs
-- source trees, terminals, plugin windows).
--
-- In Markdown this also removes the two-space hard line break; end the line
-- with a backslash instead.
local SKIP_FT = { diff = true, patch = true, gitsendemail = true }

return {
	"nvim-mini/mini.trailspace",
	event = { "BufReadPost", "BufNewFile" },
	opts = {},
	config = function(_, opts)
		local trailspace = require("mini.trailspace")
		trailspace.setup(opts)
		vim.api.nvim_create_autocmd("BufWritePre", {
			group = vim.api.nvim_create_augroup("jb.trim_on_save", { clear = true }),
			callback = function(ev)
				local bo = vim.bo[ev.buf]
				if bo.buftype ~= "" or not bo.modifiable or bo.readonly or bo.binary or SKIP_FT[bo.filetype] then
					return
				end
				-- Keep the cursor and scroll position where they were.
				local view = vim.fn.winsaveview()
				trailspace.trim()
				trailspace.trim_last_lines()
				vim.fn.winrestview(view)
			end,
		})
	end,
}
