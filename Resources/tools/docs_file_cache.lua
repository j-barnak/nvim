-- Rebuilds the cached whole-library :DocsFile list (stdpath("cache")/docs-files)
-- in the background; docs.lua starts it when the cache is stale.
--   nvim --headless -l Resources/tools/docs_file_cache.lua
vim.opt.rtp:prepend(vim.fn.stdpath("config"))
local ok, docs = pcall(require, "config.docs")
if not ok then
	io.stderr:write(tostring(docs) .. "\n")
	vim.cmd("cquit 1")
end
local n_docs, n_all = docs._file_cache_build()
io.stdout:write(string.format("docs-files: %d rows (%d with source files)\n", n_docs, n_all))
io.stdout:write(string.format("docs-symbols: %d rows\n", docs._symbol_cache_build()))
