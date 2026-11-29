-- clangd. Background indexing, clang-tidy, all-scopes completion and reading
-- a project's .clangd are clangd's defaults already; the flags below are the
-- ones that change something. Per-project behaviour (which tidy checks,
-- where compile_commands.json lives, inlay hint kinds) belongs in the
-- project's .clangd, or ~/.config/clangd/config.yaml for every project.
--
-- clangd needs to know how a file is compiled: compile_commands.json at the
-- root or in build/ (`cmake -DCMAKE_EXPORT_COMPILE_COMMANDS=ON`, or
-- `bear -- make`), or a compile_flags.txt for a small project.
local bin = require("config.util").clangd_bin() or "clangd"

---@type vim.lsp.Config
return {
	cmd = {
		bin,
		-- Index in the background without competing with the build.
		"--background-index-priority=low",
		-- Insert the #include a completed symbol needs.
		"--header-insertion=iwyu",
		-- One completion item per overload, with full signatures.
		"--completion-style=detailed",
		-- Completing a call fills in argument placeholders to tab through.
		"--function-arg-placeholders=1",
		-- Style for files with no .clang-format above them.
		"--fallback-style=llvm",
		-- Keep precompiled preambles in RAM: faster, at some memory cost.
		"--pch-storage=memory",
		"--log=error",
	},
	-- "idle" / "parsing" / "building index" progress, for the statusline.
	init_options = { clangdFileStatus = true },
}
