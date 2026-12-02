-- Language servers, on Neovim's native client (vim.lsp.config / vim.lsp.enable).
--
-- nvim-lspconfig (lua/plugins/lspconfig.lua) only supplies the stock
-- lsp/<name>.lua definitions; this config's own settings for a server live
-- in after/lsp/<name>.lua, which Neovim merges over them. Nothing here
-- downloads a server: each one comes from its language's own toolchain
-- (Install.sh records how), and a server whose binary is not on PATH is
-- simply never enabled, so opening a file for a language that is not set up
-- on this machine stays silent.
--
-- Loaded from the nvim-lspconfig spec, not from config/init.lua:
-- vim.lsp.enable() reads each server's definition as it is called, so the
-- stock definitions have to be on the runtimepath first.
--
-- Three languages are NOT in the list below because a plugin owns the
-- client and enabling the stock config as well would start a second one:
-- Rust (rustaceanvim), Haskell (haskell-tools.nvim), Rocq (vsrocq.nvim).
--
-- Keys. Neovim's own gr* defaults (grn gra grr gri grt grx gO) are left as
-- they are; the maps below are the ones this config is built around, all
-- buffer-local to a buffer a server attached to:
--   gd / gD        definition / declaration
--   <leader>rn     rename            <leader>rr  references
--   <leader>ri     implementations   <leader>rt  type definition
--   <leader>k      hover (K is `gg` here, so Neovim's default K never lands)
--   <leader>a      code action (n/x; <leader>ca is the comment operator)
--   <leader>e      diagnostics for this line, in a float
--   <leader>th     toggle inlay hints (off until asked for)
--   <leader>fs     document symbols   <leader>fS  workspace symbols
--   <leader>fd     workspace diagnostics
-- The "docs" client (lua/config/docs_ls.lua, :DocsLsp on; off by default) is
-- skipped here: none of these keys are bound for it and it is invisible to
-- vim.lsp.buf.*, so gd / <leader>k stay with the real servers. It has its
-- own buffer-local keys, free everywhere else in this config:
--   <leader>dk     docs hover (the :Docs entry for the symbol, in a float)
--   <leader>dd     open the :Docs page at the symbol
-- Language-specific extras sit under <leader>l: the EXTRA table below for
-- servers enabled here, after/ftplugin/<ft>.lua for the plugin-owned ones.
local util = require("config.util")

vim.diagnostic.config({
	severity_sort = true,
	-- Off by default since 0.11; the source is named only when two servers
	-- report on the same buffer (ty + ruff, tsc + eslint).
	virtual_text = { source = "if_many" },
	float = { border = "rounded", source = true },
})

-- The :Docs source trees (stdpath("data")/src) have their own servers and
-- keys (lua/config/src_lsp.lua). It is set up before vim.lsp.enable below:
-- its FileType autocmd has to run before Neovim's, so that the servers
-- enabled here are kept out of those trees (and its clients out of
-- everything else).
local src_lsp = require("config.src_lsp")

-- Run one "source" code action (organize imports and the like) without the
-- picker.
local function source_action(kind)
	return function()
		vim.lsp.buf.code_action({ apply = true, context = { only = { kind }, diagnostics = {} } })
	end
end

local function ts_extra(map)
	map("n", "<leader>lo", source_action("source.organizeImports"), "organize imports")
	map("n", "<leader>lu", source_action("source.removeUnusedImports"), "remove unused imports")
end

-- Per-server keys under <leader>l, keyed by client name.
local EXTRA = {
	tsc = ts_extra,
	vtsls = function(map)
		ts_extra(map)
		-- A vtsls-only action; the native tsc server has no equivalent yet.
		map("n", "<leader>li", source_action("source.addMissingImports.ts"), "add missing imports")
	end,
	-- tarides/ocaml.nvim's commands (lua/plugins/ocaml.lua says why they are
	-- mapped here and not by the plugin).
	ocamllsp = function(map)
		map("n", "<leader>lt", "<cmd>OCamlTypeEnclosing<cr>", "type of the enclosing expression")
		map("n", "<leader>lc", "<cmd>OCamlConstruct<cr>", "construct a value for the typed hole")
		map("n", "<leader>lj", "<cmd>OCamlJump<cr>", "jump to the enclosing fun / let / match")
		map("n", "<leader>ln", "<cmd>OCamlJumpNextHole<cr>", "next typed hole")
		map("n", "<leader>lp", "<cmd>OCamlJumpPrevHole<cr>", "previous typed hole")
		map("n", "<leader>l]", "<cmd>OCamlPhraseNext<cr>", "next phrase")
		map("n", "<leader>l[", "<cmd>OCamlPhrasePrev<cr>", "previous phrase")
		map("n", "<leader>li", "<cmd>OCamlInferIntf<cr>", "infer the interface")
		map("n", "<leader>ls", "<cmd>OCamlSwitchIntfImpl<cr>", "switch .ml / .mli")
	end,
	clangd = function(map)
		map("n", "<leader>ls", "<cmd>LspClangdSwitchSourceHeader<cr>", "switch source / header")
		map("n", "<leader>li", "<cmd>LspClangdShowSymbolInfo<cr>", "symbol info")
		-- These three are clangd_extensions.nvim.
		map("n", "<leader>la", "<cmd>ClangdAST<cr>", "AST of the node under the cursor")
		map("x", "<leader>la", ":ClangdAST<cr>", "AST of the selection")
		map("n", "<leader>lt", "<cmd>ClangdTypeHierarchy<cr>", "type hierarchy")
		map("n", "<leader>lm", "<cmd>ClangdMemoryUsage<cr>", "clangd memory usage")
	end,
	-- rustaceanvim's client. Its grouped code actions and hover-with-actions
	-- replace the plain ones; the rest of the Rust keys are in
	-- after/ftplugin/rust.lua.
	["rust-analyzer"] = function(map)
		map("n", "<leader>a", function()
			vim.cmd.RustLsp("codeAction")
		end, "code action (grouped)")
		map("n", "<leader>k", function()
			vim.cmd.RustLsp({ "hover", "actions" })
		end, "hover, with actions")
	end,
	jdtls = function(map)
		local function jdtls(fn, ...)
			local args = { ... }
			return function()
				require("jdtls")[fn](unpack(args))
			end
		end
		map("n", "<leader>lo", jdtls("organize_imports"), "organize imports")
		map("n", "<leader>lv", jdtls("extract_variable"), "extract variable")
		map("x", "<leader>lv", "<esc><cmd>lua require('jdtls').extract_variable(true)<cr>", "extract variable")
		map("n", "<leader>lc", jdtls("extract_constant"), "extract constant")
		map("x", "<leader>lc", "<esc><cmd>lua require('jdtls').extract_constant(true)<cr>", "extract constant")
		map("x", "<leader>lm", "<esc><cmd>lua require('jdtls').extract_method(true)<cr>", "extract method")
	end,
}

vim.api.nvim_create_autocmd("LspAttach", {
	group = vim.api.nvim_create_augroup("jb.lsp", { clear = true }),
	callback = function(ev)
		local buf = ev.buf
		local client = vim.lsp.get_client_by_id(ev.data.client_id)
		-- the docs server binds its own keys (lua/config/docs_ls.lua)
		if not client or client.name == "docs" then
			return
		end
		-- Source-tree buffers and clients get src_lsp's keys, not these.
		if src_lsp.is_src_client(client) or src_lsp.in_tree(buf) then
			return
		end
		local function map(mode, lhs, rhs, desc)
			vim.keymap.set(mode, lhs, rhs, { buffer = buf, silent = true, desc = "LSP: " .. desc })
		end
		local function fzf(name)
			return function()
				util.fzf()[name]()
			end
		end

		map("n", "gd", vim.lsp.buf.definition, "definition")
		map("n", "gD", vim.lsp.buf.declaration, "declaration")
		map("n", "<leader>rn", vim.lsp.buf.rename, "rename")
		map("n", "<leader>rr", fzf("lsp_references"), "references")
		map("n", "<leader>ri", fzf("lsp_implementations"), "implementations")
		map("n", "<leader>rt", fzf("lsp_typedefs"), "type definition")
		map("n", "<leader>k", function()
			vim.lsp.buf.hover({ border = "rounded" })
		end, "hover")
		map({ "n", "x" }, "<leader>a", vim.lsp.buf.code_action, "code action")
		map("n", "<leader>e", vim.diagnostic.open_float, "line diagnostics")
		map("n", "<leader>th", function()
			vim.lsp.inlay_hint.enable(not vim.lsp.inlay_hint.is_enabled({ bufnr = buf }), { bufnr = buf })
		end, "toggle inlay hints")
		-- Shadows the global treesitter <leader>fs only where a server can
		-- answer; the docs viewer keeps its own (no server attaches there).
		if client:supports_method("textDocument/documentSymbol", buf) then
			map("n", "<leader>fs", fzf("lsp_document_symbols"), "document symbols")
		end
		map("n", "<leader>fS", fzf("lsp_live_workspace_symbols"), "workspace symbols")
		map("n", "<leader>fd", fzf("diagnostics_workspace"), "workspace diagnostics")

		-- Lenses (run / debug / N references) as virtual lines; grx runs one.
		if client:supports_method("textDocument/codeLens", buf) then
			vim.lsp.codelens.enable(true, { bufnr = buf })
		end

		if EXTRA[client.name] then
			EXTRA[client.name](map)
		end

		-- ruff runs beside ty and both answer hover; ty's is the useful one.
		if client.name == "ruff" then
			client.server_capabilities.hoverProvider = false
		end
	end,
})

-- server name (an lsp/<name>.lua from nvim-lspconfig) -> the binary that must
-- be on PATH for it to be worth enabling.
local SERVERS = {
	clangd = util.clangd_bin() or "clangd",
	neocmake = "neocmakelsp",
	ty = "ty",
	ruff = "ruff",
	-- Both TypeScript servers are enabled; after/lsp/tsc.lua and
	-- after/lsp/vtsls.lua make sure only one attaches to a project.
	tsc = "node",
	vtsls = "vtsls",
	eslint = "vscode-eslint-language-server",
	biome = "node", -- starts only in a project with a biome.json
	jdtls = "jdtls",
	racket_langserver = "racket",
	millet = util.have("millet") and "millet" or "millet-ls", -- Standard ML
	ocamllsp = "ocamllsp",
	nixd = "nixd",
	-- SystemVerilog (.sv/.svh): lint diagnostics, symbols, go-to-definition.
	verible = "verible-verilog-ls",
}

local enable = {}
for name, bin in pairs(SERVERS) do
	if util.have(bin) then
		enable[#enable + 1] = name
	end
end
table.sort(enable)
src_lsp.setup()
vim.lsp.enable(enable)
