require("config.remap")
require("config.options")

-- :Docs loads its 2,600-line module on first use instead of at startup. The
-- module replaces this stub with the real command (and its completer) when
-- it loads, so after the first call both go straight to it.
vim.api.nvim_create_user_command("Docs", function(o)
	require("config.docs")
	vim.cmd.Docs({ args = o.fargs })
end, {
	nargs = "?",
	desc = "Browse documentation",
	complete = function(arg_lead)
		require("config.docs")
		return vim.fn.getcompletion("Docs " .. arg_lead, "cmdline")
	end,
})
-- The same stub for the module's other commands, so :DocsGrep / :DocsFile /
-- :DocsRust work in a fresh session before :Docs has ever been run (the module
-- defines the real commands over these when it loads).
for _, name in ipairs({ "DocsGrep", "DocsFile", "DocsSymbol", "DocsUpdate", "DocsCheck", "DocsReport", "DocsRust", "DocsRoot", "DocsPython" }) do
	vim.api.nvim_create_user_command(name, function(o)
		require("config.docs")
		vim.cmd({ cmd = name, args = o.fargs, bang = o.bang })
	end, { nargs = "*", bang = true, desc = "Browse documentation (" .. name .. ")" })
end
-- :KernelCompileDb [arches|cancel|status]: an every-file compile_commands.json for
-- the current buffer's kernel tree (Resources/tools/kernel_cdb.py, run in the
-- background); lua/config/src_lsp.lua has the rules for an existing database.
vim.api.nvim_create_user_command("KernelCompileDb", function(o)
	require("config.src_lsp").kernel_cdb_cmd(o.fargs)
end, {
	nargs = "*",
	desc = "Kernel tree: compile_commands.json covering every file (all arches)",
	complete = function()
		return { "status", "cancel", "x86_64", "arm64", "riscv", "arm", "powerpc", "s390", "loongarch", "mips" }
	end,
})
-- :DocsLsp on|off|status: the in-process docs language server for your own
-- code (lua/config/docs_ls.lua). Off on every start; the module loads only
-- when this runs.
vim.api.nvim_create_user_command("DocsLsp", function(o)
	require("config.docs_ls").command(o.fargs)
end, {
	nargs = "?",
	desc = "Docs language server: on | off | status",
	complete = function()
		return { "on", "off", "status", "rebuild" }
	end,
})
