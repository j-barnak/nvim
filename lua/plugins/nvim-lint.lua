-- Linters that are not language servers (nvim-lint). Their findings land in
-- the same diagnostics list the servers use.
--
-- Makefiles are the reason this is here: no Makefile language server is
-- worth running, so checkmake does the linting and mbake (conform's "bake")
-- the formatting. A linter that is not installed is skipped, not reported.
return {
	"mfussenegger/nvim-lint",
	event = { "BufReadPost", "BufNewFile", "BufWritePost" },
	config = function()
		local lint = require("lint")
		lint.linters_by_ft = {
			make = { "checkmake" },
			-- verilator --lint-only: stricter, simulator-grade warnings beside the
			-- verible server's style lint (lua/config/lsp.lua).
			systemverilog = { "verilator" },
			verilog = { "verilator" },
		}
		local function run()
			-- Nothing is linted in the :Docs source trees (lua/config/src_lsp.lua).
			if require("config.src_lsp").is_src_path(vim.api.nvim_buf_get_name(0)) then
				return
			end
			local names = {}
			for _, name in ipairs(lint.linters_by_ft[vim.bo.filetype] or {}) do
				local l = lint.linters[name]
				local cmd = type(l) == "table" and l.cmd or name
				if type(cmd) == "function" then
					cmd = cmd()
				end
				if vim.fn.executable(cmd) == 1 then
					names[#names + 1] = name
				end
			end
			if #names > 0 then
				lint.try_lint(names)
			end
		end
		-- Scheduled: on BufReadPost the filetype may not be set yet (detection
		-- runs on the same event), and it is the filetype that picks the linter.
		vim.api.nvim_create_autocmd({ "BufReadPost", "BufWritePost" }, {
			group = vim.api.nvim_create_augroup("jb.lint", { clear = true }),
			callback = function(ev)
				vim.schedule(function()
					if vim.api.nvim_buf_is_valid(ev.buf) then
						vim.api.nvim_buf_call(ev.buf, run)
					end
				end)
			end,
		})
		-- The event that loaded the plugin has already fired for this buffer.
		vim.schedule(run)
	end,
}
