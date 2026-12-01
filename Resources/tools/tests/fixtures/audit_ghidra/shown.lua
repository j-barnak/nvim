-- nvim --headless -l shown.lua <outdir> <file>... : the lines the :Docs viewer shows for each
-- file (open_file's path: convcache or M._convert, then M._shown), written to <outdir>/<n>.md
vim.opt.rtp:prepend(vim.fn.stdpath("config"))
local docs = require("config.docs")
local out = arg[1]
for i = 2, #arg do
  local p = arg[i]
  local lines
  if docs._conv_from(p) then
    local cf = docs._conv_key(p)
    lines = vim.fn.filereadable(cf) == 1 and vim.fn.readfile(cf) or docs._convert(p)
  end
  local ok, shown = pcall(docs._shown, p, lines, (lines and #lines > 0) and "markdown" or nil)
  vim.fn.writefile(ok and shown or { "ERROR " .. tostring(shown) }, out .. "/" .. (i - 1) .. ".md")
end
os.exit(0)
