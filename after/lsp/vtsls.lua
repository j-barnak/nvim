-- vtsls (the tsserver wrapper): JavaScript / TypeScript projects that are
-- NOT on TypeScript 7+. Those get the native `tsc` server instead
-- (after/lsp/tsc.lua); ts_native in lua/config/util.lua decides, so the two
-- never attach to the same project.
local lsp = require("config.util")

-- Applied to both languages; the names are the VS Code TypeScript settings.
local lang = {
	updateImportsOnFileMove = { enabled = "always" },
	preferences = { importModuleSpecifier = "shortest", preferTypeOnlyAutoImports = true },
	inlayHints = {
		parameterNames = { enabled = "literals" },
		parameterTypes = { enabled = true },
		variableTypes = { enabled = false },
		propertyDeclarationTypes = { enabled = true },
		functionLikeReturnTypes = { enabled = true },
		enumMemberValues = { enabled = true },
	},
}

---@type vim.lsp.Config
return {
	root_dir = function(bufnr, on_dir)
		local root = lsp.ts_root(bufnr)
		if root and not lsp.ts_native(root) then
			on_dir(root)
		end
	end,
	settings = {
		vtsls = {
			-- The project's own TypeScript when it has one, else the bundled one.
			autoUseWorkspaceTsdk = true,
			enableMoveToFileCodeAction = true,
			experimental = { completion = { enableServerSideFuzzyMatch = true } },
		},
		typescript = lang,
		javascript = lang,
	},
}
