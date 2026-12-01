"""The docs language server (lua/config/docs_ls.lua, :DocsLsp on|off|status).

Headless, with the owner's real config. What it guards:
  * off by default: no client in a C buffer, the module not even loaded;
  * on: hover in a scratch C file shows the kernel's kmalloc entry, the docs
    definition key opens the :Docs page at the kmalloc line; Python
    asyncio.TaskGroup, C++ std::vector, Rust Vec::push; a workspace symbol
    query; hover under 50 ms once warm;
  * it never changes the owner's real servers: with clangd (when installed)
    and ty attached, gd and <leader>k give identical results with docs on and
    off, vim.lsp.buf.* never sees the docs client, the owner's LSP keys are
    not bound for it;
  * it publishes no diagnostics and advertises only hover / definition /
    workspace symbols;
  * it never attaches to a :Docs page or a :Src source tree;
  * startup does not load it; :DocsLsp off leaves nothing behind.

Run:  python3 -m unittest Resources/tools/tests/test_docs_ls.py -v
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

import atexit

SCRATCH = os.environ.get("DOCS_LS_SCRATCH")
if not SCRATCH:
    SCRATCH = tempfile.mkdtemp(prefix="docs-ls-test-")
    atexit.register(shutil.rmtree, SCRATCH, True)
os.makedirs(SCRATCH, exist_ok=True)

FILES = {
    "k.c": "#include <linux/module.h>\n#include <linux/slab.h>\n"
           "static int __init m_init(void) { void *p = kmalloc(64, GFP_KERNEL); kfree(p); return 0; }\n",
    "u.c": "static int helper(int x) { return x + 1; }\n"
           "int main(void) {\n    return helper(41);\n}\n",
    "a.py": "import asyncio\n\n\ndef helper(x: int) -> int:\n    return x + 1\n\n\n"
            "async def main() -> None:\n    async with asyncio.TaskGroup() as tg:\n"
            "        tg.create_task(asyncio.sleep(helper(1)))\n",
    "v.cpp": "#include <vector>\nint main() { std::vector<int> v; v.push_back(1); return (int)v.size(); }\n",
    "s.sh": "#!/bin/sh\nprintf '%s\\n' hello\n",
    "r.rs": "fn main() { let mut v = Vec::new(); Vec::push(&mut v, 1); v.push(2); }\n",
}
for _n, _t in FILES.items():
    with open(os.path.join(SCRATCH, _n), "w") as _f:
        _f.write(_t)

PRELUDE = r"""
local OUT = {}
local function done()
  io.stdout:write("\nJSON:" .. vim.json.encode(OUT) .. "\n")
  vim.cmd("qa!")
end
local function at(pat)
  local ln = vim.fn.search("\\V" .. pat, "w")
  local col = vim.fn.getline(ln):find(pat, 1, true)
  vim.api.nvim_win_set_cursor(0, { ln, col - 1 })
end
local function docs_client(buf)
  return vim.lsp.get_clients({ name = "docs", bufnr = buf or 0 })[1]
end
local function wait_index()
  local L = require("config.docs_ls")
  vim.wait(300000, function()
    return vim.uv.fs_stat(vim.fn.stdpath("cache") .. "/docs-ls/keys.tsv") ~= nil and not L._building()
  end, 100)
end
local function hover_text(buf)
  local c = docs_client(buf)
  if not c then return nil end
  local r = c:request_sync("textDocument/hover", vim.lsp.util.make_position_params(0, c.offset_encoding), 5000, buf)
  return r and r.result and r.result.contents and r.result.contents.value or ""
end
"""


def run_lua(body, timeout=300):
    script = os.path.join(SCRATCH, "driver_%d.lua" % abs(hash(body)))
    with open(script, "w") as f:
        f.write(PRELUDE + "\nlocal ok, err = xpcall(function()\n" + body +
                "\nend, debug.traceback)\nif not ok then OUT.error = err end\ndone()\n")
    p = subprocess.run(["nvim", "--headless", "-c", "luafile " + script],
                       capture_output=True, text=True, timeout=timeout, cwd=SCRATCH)
    out = p.stdout + p.stderr
    i = out.rfind("JSON:")
    if i < 0:
        raise AssertionError("no result from nvim:\n" + out[-3000:])
    data = json.loads(out[i + 5:].splitlines()[0])
    if data.get("error"):
        raise AssertionError(data["error"])
    return data


def f(name):
    return os.path.join(SCRATCH, name)


class DocsLsOff(unittest.TestCase):
    def test_off_by_default(self):
        d = run_lua(r"""
vim.cmd.edit(%r)
vim.wait(1500)
OUT.loaded = package.loaded["config.docs_ls"] ~= nil
OUT.clients = #vim.lsp.get_clients({ name = "docs" })
OUT.cmd = vim.fn.exists(":DocsLsp") == 2
OUT.map = vim.fn.maparg("<leader>dk", "n") ~= "" or vim.fn.maparg("<leader>dd", "n") ~= ""
""" % f("k.c"))
        self.assertFalse(d["loaded"], "docs_ls must not load at startup")
        self.assertEqual(d["clients"], 0)
        self.assertTrue(d["cmd"], ":DocsLsp stub missing")
        self.assertFalse(d["map"])

    def test_startup_does_not_load_it(self):
        log = os.path.join(SCRATCH, "startup.log")
        subprocess.run(["nvim", "--headless", "--startuptime", log, f("k.c"), "+qa!"],
                       capture_output=True, timeout=60)
        with open(log) as fh:
            text = fh.read()
        self.assertNotIn("docs_ls", text)


class DocsLsOn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = run_lua(r"""
local L = require("config.docs_ls")
vim.cmd("DocsLsp on")
wait_index()
-- C: the kernel's kmalloc
vim.cmd.edit(%(kc)r)
local cbuf = vim.api.nvim_get_current_buf()
vim.wait(3000, function() return docs_client(cbuf) ~= nil end)
local c = docs_client(cbuf)
OUT.attached = c ~= nil
OUT.advertised = c and c._docs_advertised
OUT.masked = c and {
  hover = c:supports_method("textDocument/hover"), def = c:supports_method("textDocument/definition"),
  ws = c:supports_method("workspace/symbol"),
}
OUT.via_buf = {}
for _, m in ipairs({ "textDocument/hover", "textDocument/definition", "workspace/symbol" }) do
  for _, cl in ipairs(vim.lsp.get_clients({ bufnr = cbuf, method = m })) do OUT.via_buf[#OUT.via_buf + 1] = cl.name end
end
OUT.keys = { dk = vim.fn.maparg("<leader>dk", "n", false, true).desc, dd = vim.fn.maparg("<leader>dd", "n", false, true).desc }
-- a buffer only the docs server attaches to (no sh server here): the owner's
-- LSP keys are not bound on its behalf
vim.cmd.edit(%(sh)r)
local sbuf = vim.api.nvim_get_current_buf()
vim.wait(3000, function() return docs_client(sbuf) ~= nil end)
OUT.sh_clients = {}
for _, cl in ipairs(vim.lsp.get_clients({ bufnr = sbuf })) do OUT.sh_clients[#OUT.sh_clients + 1] = cl.name end
OUT.sh_tagfunc = vim.bo[sbuf].tagfunc
OUT.sh_k = vim.fn.maparg("K", "n", false, true).desc or ""
OUT.sh_lsp_maps = {}
for _, mm in ipairs(vim.api.nvim_buf_get_keymap(sbuf, "n")) do
  if (mm.desc or ""):match("^LSP:") then OUT.sh_lsp_maps[#OUT.sh_lsp_maps + 1] = mm.lhs end
end
OUT.sh_printf = (function() at("printf"); return hover_text(sbuf) end)()
vim.cmd.buffer(cbuf)
at("kmalloc")
OUT.kmalloc = hover_text(cbuf)
local times = {}
for i = 1, 5 do
  local t0 = vim.uv.hrtime(); hover_text(cbuf); times[i] = (vim.uv.hrtime() - t0) / 1e6
end
table.sort(times)
OUT.hover_ms = times[3]
io.stderr:write("hover median ms: " .. times[3] .. "\n")
-- <leader>dk: the float
vim.fn.maparg("<leader>dk", "n", false, true).callback()
OUT.float = ""
vim.wait(3000, function()
  for _, w in ipairs(vim.api.nvim_list_wins()) do
    if vim.api.nvim_win_get_config(w).relative ~= "" then
      local fb = vim.api.nvim_win_get_buf(w)
      OUT.float = vim.bo[fb].filetype .. "|" .. table.concat(vim.api.nvim_buf_get_lines(fb, 0, -1, false), "\n")
      pcall(vim.api.nvim_win_close, w, true)
      return true
    end
  end
end, 20)
OUT.diags = #vim.diagnostic.get(cbuf, { namespace = vim.lsp.diagnostic.get_namespace(c.id) })
local ws = c:request_sync("workspace/symbol", { query = "kmalloc" }, 5000, cbuf)
OUT.ws = {}
for _, s in ipairs(ws and ws.result or {}) do OUT.ws[#OUT.ws + 1] = s.name .. " " .. (s.containerName or "") end
-- <leader>dd: the :Docs page at the kmalloc line
local m = vim.fn.maparg("<leader>dd", "n", false, true)
m.callback()
vim.wait(30000, function() return vim.api.nvim_buf_get_name(0):match("^docs://") ~= nil end, 50)
vim.wait(1500)
OUT.page = vim.api.nvim_buf_get_name(0)
OUT.page_line = vim.api.nvim_get_current_line()
OUT.page_docs_client = #vim.lsp.get_clients({ name = "docs", bufnr = 0 })
-- Python
vim.cmd.edit(%(py)r)
local pbuf = vim.api.nvim_get_current_buf()
vim.wait(3000, function() return docs_client(pbuf) ~= nil end)
at("TaskGroup")
OUT.taskgroup = hover_text(pbuf)
-- C++
vim.cmd.edit(%(cpp)r)
local xbuf = vim.api.nvim_get_current_buf()
vim.wait(3000, function() return docs_client(xbuf) ~= nil end)
at("vector")
OUT.vector = hover_text(xbuf)
at("push_back")
OUT.push_back = hover_text(xbuf)
-- Rust
vim.cmd.edit(%(rs)r)
local rbuf = vim.api.nvim_get_current_buf()
vim.wait(3000, function() return docs_client(rbuf) ~= nil end)
at("push(&")
OUT.vec_push = hover_text(rbuf)
at("push(2")
OUT.dot_push = hover_text(rbuf)
-- a :Src tree is never attached
local src = vim.fn.glob(vim.fn.stdpath("data") .. "/src/*/**/*.c", false, true)[1]
if src then
  vim.cmd.edit(vim.fn.fnameescape(src))
  vim.wait(1000)
  OUT.src_clients = #vim.lsp.get_clients({ name = "docs", bufnr = 0 })
  OUT.src_refuse = L.refuse(0)
end
-- off: nothing left behind
vim.cmd("DocsLsp off")
vim.wait(3000, function() return #vim.lsp.get_clients({ name = "docs" }) == 0 end)
OUT.after_clients = #vim.lsp.get_clients({ name = "docs" })
OUT.after_group = pcall(vim.api.nvim_get_autocmds, { group = "jb.docs_ls" })
local left = {}
for _, b in ipairs({ cbuf, pbuf, xbuf, rbuf }) do
  if vim.api.nvim_buf_is_valid(b) then
    for _, mm in ipairs(vim.api.nvim_buf_get_keymap(b, "n")) do
      if (mm.desc or ""):match("^DocsLsp") then left[#left + 1] = mm.lhs end
    end
  end
end
OUT.after_maps = left
OUT.after_job = L._building()
-- and a C buffer opened after off gets nothing
vim.cmd.edit(%(uc)r)
vim.wait(1000)
OUT.after_new = #vim.lsp.get_clients({ name = "docs", bufnr = 0 })
""" % {"kc": f("k.c"), "py": f("a.py"), "cpp": f("v.cpp"), "rs": f("r.rs"), "uc": f("u.c"), "sh": f("s.sh")})

    def test_attaches_with_only_three_capabilities(self):
        d = self.d
        self.assertTrue(d["attached"])
        adv = d["advertised"]
        self.assertEqual(adv.get("hoverProvider"), True)
        self.assertEqual(adv.get("definitionProvider"), True)
        self.assertEqual(adv.get("workspaceSymbolProvider"), True)
        for cap in ("diagnosticProvider", "documentFormattingProvider", "documentRangeFormattingProvider",
                    "completionProvider", "codeActionProvider", "renameProvider", "semanticTokensProvider",
                    "inlayHintProvider", "referencesProvider", "signatureHelpProvider", "codeLensProvider",
                    "documentSymbolProvider", "documentHighlightProvider"):
            self.assertFalse(adv.get(cap), cap)
        # invisible to vim.lsp.buf.* and every "who supports X" query
        self.assertEqual(d["masked"], {"hover": False, "def": False, "ws": False})
        self.assertNotIn("docs", d["via_buf"])

    def test_keys(self):
        k = self.d["keys"]
        self.assertTrue(k["dk"].startswith("DocsLsp"))
        self.assertTrue(k["dd"].startswith("DocsLsp"))
        # the owner's LSP keys are not bound on the docs client's behalf
        self.assertEqual(self.d["sh_clients"], ["docs"])
        self.assertEqual(self.d["sh_lsp_maps"], [])
        # nor does Neovim's default LSP tagfunc / K land on it
        self.assertNotIn("lsp", self.d["sh_tagfunc"])
        self.assertNotIn("vim.lsp", self.d["sh_k"])

    def test_sh_man_page(self):
        self.assertIn("printf", self.d["sh_printf"])
        self.assertIn("man", self.d["sh_printf"])

    def test_kmalloc_hover(self):
        h = self.d["kmalloc"]
        self.assertIn("**kmalloc**", h)
        self.assertIn("linux v", h)
        self.assertIn("allocate kernel memory", h)
        self.assertIn("void *kmalloc(size_t size, gfp_t flags)", h)

    def test_docs_hover_key_float(self):
        self.assertTrue(self.d["float"].startswith("markdown|"), self.d["float"][:80])
        self.assertIn("allocate kernel memory", self.d["float"])

    def test_hover_fast(self):
        self.assertLess(self.d["hover_ms"], 50)

    def test_definition_opens_docs_page_at_kmalloc(self):
        self.assertTrue(self.d["page"].startswith("docs://"), self.d["page"])
        self.assertIn("kmalloc", self.d["page_line"])
        self.assertEqual(self.d["page_docs_client"], 0)

    def test_python_taskgroup(self):
        h = self.d["taskgroup"]
        self.assertIn("**asyncio.TaskGroup**", h)
        self.assertIn("python 3.", h)
        self.assertIn("asynchronous context manager", h)

    def test_cpp_vector(self):
        self.assertIn("**std::vector**", self.d["vector"])
        self.assertIn("cppreference", self.d["vector"])
        self.assertIn("push_back", self.d["push_back"])
        self.assertIn("cppreference", self.d["push_back"])

    def test_rust_vec_push(self):
        for h in (self.d["vec_push"], self.d["dot_push"]):
            self.assertIn("**std::vec::Vec::push**", h)
            self.assertIn("rust-std", h)
            self.assertIn("pub fn push(&mut self, value: T)", h)

    def test_workspace_symbol(self):
        self.assertTrue(any(s.startswith("kmalloc linux") for s in self.d["ws"]), self.d["ws"][:5])

    def test_no_diagnostics(self):
        self.assertEqual(self.d["diags"], 0)

    def test_never_in_src_tree(self):
        if "src_clients" not in self.d:
            self.skipTest("no :Src tree on this machine")
        self.assertEqual(self.d["src_clients"], 0)
        self.assertTrue(self.d["src_refuse"])

    def test_off_leaves_nothing(self):
        d = self.d
        self.assertEqual(d["after_clients"], 0)
        self.assertFalse(d["after_group"], "augroup jb.docs_ls still exists")
        self.assertEqual(d["after_maps"], [])
        self.assertFalse(d["after_job"])
        self.assertEqual(d["after_new"], 0)


# The owner's real servers: gd / <leader>k with docs off, then on, same result.
REAL = r"""
local file, server, pat, target = %(file)r, %(server)r, %(pat)r, %(target)r
vim.cmd.edit(file)
local buf = vim.api.nvim_get_current_buf()
vim.wait(30000, function() return #vim.lsp.get_clients({ name = server, bufnr = buf }) > 0 end, 50)
OUT.attached = #vim.lsp.get_clients({ name = server, bufnr = buf }) > 0
if not OUT.attached then return end
local function hover_float()
  for _, w in ipairs(vim.api.nvim_list_wins()) do
    if vim.api.nvim_win_get_config(w).relative ~= "" then pcall(vim.api.nvim_win_close, w, true) end
  end
  at(pat)
  local before = {}
  for _, w in ipairs(vim.api.nvim_list_wins()) do before[w] = true end
  vim.fn.maparg("<leader>k", "n", false, true).callback()
  local lines
  vim.wait(15000, function()
    for _, w in ipairs(vim.api.nvim_list_wins()) do
      if not before[w] and vim.api.nvim_win_get_config(w).relative ~= "" then
        lines = vim.api.nvim_buf_get_lines(vim.api.nvim_win_get_buf(w), 0, -1, false)
        return true
      end
    end
  end, 20)
  for _, w in ipairs(vim.api.nvim_list_wins()) do
    if vim.api.nvim_win_get_config(w).relative ~= "" then pcall(vim.api.nvim_win_close, w, true) end
  end
  return lines and table.concat(lines, "\n") or ""
end
local function definition()
  at(pat)
  local res
  vim.lsp.buf.definition({ on_list = function(t) res = t end })
  vim.wait(15000, function() return res ~= nil end, 20)
  local out = {}
  for _, it in ipairs(res and res.items or {}) do out[#out + 1] = it.filename .. ":" .. it.lnum .. ":" .. it.col end
  return out
end
local function gd_jump()
  at(pat)
  vim.fn.maparg("gd", "n", false, true).callback()
  vim.wait(15000, function() return vim.api.nvim_win_get_cursor(0)[1] == target end, 20)
  return vim.api.nvim_buf_get_name(0) .. ":" .. vim.api.nvim_win_get_cursor(0)[1]
end
-- warm the server: hover until it answers
vim.wait(60000, function()
  at(pat)
  local r = vim.lsp.buf_request_sync(buf, "textDocument/hover", vim.lsp.util.make_position_params(0, "utf-16"), 3000)
  for _, x in pairs(r or {}) do if x.result then return true end end
end, 500)
local function snap()
  return {
    hover = hover_float(), def = definition(), gd = gd_jump(),
    gd_desc = vim.fn.maparg("gd", "n", false, true).desc, k_desc = vim.fn.maparg("<leader>k", "n", false, true).desc,
    clients = #vim.lsp.get_clients({ bufnr = buf, method = "textDocument/hover" }),
  }
end
OUT.off = snap()
vim.cmd("DocsLsp on")
vim.wait(3000, function() return docs_client(buf) ~= nil end)
OUT.docs = docs_client(buf) ~= nil
OUT.on = snap()
OUT.diag_sources = {}
for _, dg in ipairs(vim.diagnostic.get(buf)) do OUT.diag_sources[#OUT.diag_sources + 1] = dg.source or "?" end
vim.cmd("DocsLsp off")
"""


class RealServersUnaffected(unittest.TestCase):
    def check(self, file, server, pat, target):
        d = run_lua(REAL % {"file": file, "server": server, "pat": pat, "target": target})
        if not d.get("attached"):
            self.skipTest(server + " did not attach")
        self.assertTrue(d["docs"], "docs client did not attach")
        self.assertTrue(d["off"]["hover"], "real hover empty")
        self.assertEqual(d["off"], d["on"])
        self.assertTrue(d["off"]["gd"].endswith(":%d" % target), d["off"]["gd"])
        self.assertNotIn("docs", d["diag_sources"])

    def test_clangd(self):
        if not (shutil.which("clangd") or any(shutil.which("clangd-%d" % v) for v in range(14, 41))):
            self.skipTest("clangd not installed")
        self.check(f("u.c"), "clangd", "helper(41)", 1)

    def test_ty(self):
        if not shutil.which("ty"):
            self.skipTest("ty not installed")
        self.check(f("a.py"), "ty", "helper(1)", 4)


if __name__ == "__main__":
    unittest.main()
