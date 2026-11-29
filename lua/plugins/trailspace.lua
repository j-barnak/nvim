-- Highlight only. Nothing trims on save; <leader>fk trims (conform's
-- trim_whitespace, or the filetype's formatter), see conform.lua.
return {
	"nvim-mini/mini.trailspace",
	event = { "BufReadPost", "BufNewFile" },
	opts = {},
}
