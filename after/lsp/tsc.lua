-- TypeScript 7+ (`tsc --lsp`, the native compiler's own server). Only the
-- project gate differs from the stock config: it attaches where the project
-- is on TypeScript 7 or newer and stays quiet elsewhere (the stock root_dir
-- warns on every buffer of an older project). vtsls takes the others; see
-- ts_native in lua/config/util.lua.
local lsp = require("config.util")

---@type vim.lsp.Config
return {
	cmd = function(dispatchers, config)
		local bin = lsp.ts_native(config.root_dir or vim.fn.getcwd()) or "tsc"
		return vim.lsp.rpc.start({ bin, "--lsp", "--stdio" }, dispatchers)
	end,
	root_dir = function(bufnr, on_dir)
		local root = lsp.ts_root(bufnr)
		if root and lsp.ts_native(root) then
			on_dir(root)
		end
	end,
}
