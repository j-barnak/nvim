-- Coloured TODO / FIX / HACK / WARN / PERF / NOTE / TEST markers in comments
-- (todo-comments.nvim): a bright badge on the keyword, the rest of the
-- comment tinted to match, and a sign in the gutter. Only comments are
-- matched (treesitter), so the word "note" in a string or an identifier
-- stays plain. `TODO(name):` and `TODO:` both count.
--
-- Colours are spelled out. The plugin's defaults borrow from the Diagnostic*
-- groups, which under the `vim` colorscheme are the raw 16-colour
-- reds/blues and read badly as badge backgrounds.
--
--   ]t / [t      next / previous marker in this buffer
--   <leader>fT   every marker in the project, in fzf-lua
return {
	"folke/todo-comments.nvim",
	dependencies = { "nvim-lua/plenary.nvim" },
	event = { "BufReadPost", "BufNewFile" },
	cmd = { "TodoFzfLua", "TodoQuickFix", "TodoLocList" },
	keys = {
		{
			"]t",
			function()
				require("todo-comments").jump_next()
			end,
			desc = "Next TODO marker",
		},
		{
			"[t",
			function()
				require("todo-comments").jump_prev()
			end,
			desc = "Previous TODO marker",
		},
		{ "<leader>fT", "<cmd>TodoFzfLua<cr>", desc = "project TODO markers" },
	},
	opts = {
		signs = true,
		-- Icons are the plugin's own (Nerd Font) defaults; only colours and
		-- aliases are set here.
		keywords = {
			FIX = { color = "fix", alt = { "FIXME", "BUG", "FIXIT", "ISSUE" } },
			TODO = { color = "todo" },
			HACK = { color = "hack", alt = { "XXX" } },
			WARN = { color = "warn", alt = { "WARNING" } },
			PERF = { color = "perf", alt = { "OPTIM", "PERFORMANCE", "OPTIMIZE" } },
			NOTE = { color = "note", alt = { "INFO" } },
			TEST = { color = "test", alt = { "TESTING", "PASSED", "FAILED" } },
		},
		colors = {
			fix = { "#ff5f5f" },
			todo = { "#5fafff" },
			hack = { "#ff8700" },
			warn = { "#ffd75f" },
			perf = { "#af87ff" },
			note = { "#5fd7af" },
			test = { "#ff87d7" },
		},
		highlight = {
			multiline = true, -- a continued comment keeps the tint
			before = "",
			keyword = "wide", -- badge covers the keyword plus a cell either side
			after = "fg",
			-- KEYWORD: or KEYWORD(author):
			pattern = [[.*<((KEYWORDS)%(\(.{-1,}\))?):]],
			comments_only = true,
		},
		search = {
			-- Same two shapes for the project-wide list (ripgrep syntax).
			pattern = [[\b(KEYWORDS)(\(\w*\))*:]],
		},
	},
}
