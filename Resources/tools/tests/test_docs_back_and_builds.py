"""The back key and site builds of the :Docs viewer (lua/config/docs.lua,
lua/config/docs/search.lua).

Headless (always run):
  * a version with no built site: "Search this version" searches what is on
    disk (a grep picker opens) and starts no `docsbuild.py site`; "Browse
    documentation" with no UI starts none either (it asks first, and a
    headless run answers no);
  * a site / Source API section row matches its pages' titles: `log` in the
    QEMU Source API menu lists "Overview" (it holds "-d log items");
  * the version menu marks a version ✓ only when it opens without a build
    (QEMU v10.2.4, Source API only, is ◌), and the mark is not matched;
  * the doc buffer maps ctrl-g (back), not D.

tmux (DOCS_TMUX_TESTS=1):
  * ctrl-g on a page returns to the picker it came from with the query;
  * ctrl-g in a picker walks up one level at a time to the :Docs root, and
    closes the root.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

CFG = os.path.expanduser("~/.config/nvim")
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
QDIR = os.path.join(DATA, "qemu")


def nvim_lua(code, timeout=180):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write("vim.opt.rtp:prepend(%s)\n" % json.dumps(CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=CFG, capture_output=True, text=True, timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


HARNESS = r"""
local started = {}
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("docsbuild.py site", 1, true) or s:find("clone", 1, true) then
    started[#started + 1] = s
    local res = { code = 1, signal = 0, stdout = "", stderr = "blocked by test" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
local notes = {}
vim.notify = function(m) notes[#notes + 1] = tostring(m) end
local fz = require("fzf-lua")
local caps = {}
fz.fzf_exec = function(e, o) caps[#caps + 1] = { kind = "exec", e = e, o = o or {} } end
fz.fzf_live = function(_, o) caps[#caps + 1] = { kind = "live", e = {}, o = o or {} } end
local d = require("config.docs")
local function last() return caps[#caps] end
local function rows(c)
  if type(c.e) == "table" then return c.e end
  return vim.split(vim.fn.system(c.e), "\n", { trimempty = true })
end
local function pick(c, row)
  local n = #caps
  c.o.actions.default({ row }, c.o)
  vim.wait(5000, function() return #caps > n end, 20)
  return #caps > n and last() or nil
end
"""


def need_qemu(tc, ver):
    if not os.path.isdir(os.path.join(QDIR, ver)):
        tc.skipTest("no QEMU %s on disk" % ver)


class Headless(unittest.TestCase):
    def _menu(self, ver):
        """Lua that opens :Docs qemu and the menu of `ver` (as caps[#caps])."""
        return HARNESS + r"""
pcall(vim.cmd, "Docs qemu")
vim.wait(10000, function() return #caps > 0 end, 20)
local vp = last()
local vrow
for _, r in ipairs(rows(vp)) do if r:match("^[^\t]+") == %s then vrow = r end end
local menu = vrow and pick(vp, vrow)
""" % json.dumps(ver)

    def test_search_with_no_built_site_searches_disk_and_builds_nothing(self):
        need_qemu(self, "v10.2.4")
        if os.path.isfile(os.path.join(QDIR, "v10.2.4", "site", "index.tsv")):
            self.skipTest("v10.2.4 has a built site now")
        out = nvim_lua(self._menu("v10.2.4") + r"""
local res = { menu = menu and menu.o.prompt }
if menu then
  local c = pick(menu, "Search this version")
  res.search = c and c.kind
  res.search_prompt = c and c.o.prompt
  local n = #caps
  pick(menu, "Browse documentation")
  res.browse_opened = #caps > n
end
res.started = started
res.notes = notes
io.stdout:write(vim.json.encode(res))
""")
        r = json.loads(out)
        self.assertIsNotNone(r.get("menu"), r)
        self.assertEqual("live", r.get("search"), "Search this version opened no grep picker: %s" % r)
        self.assertEqual([], r["started"], "a site build / clone was started: %s" % r["started"])
        self.assertFalse(r.get("browse_opened"), r)
        self.assertTrue(any("not built yet" in n for n in r["notes"]), r["notes"])

    def test_source_api_section_rows_match_page_titles(self):
        need_qemu(self, "v10.2.4")
        if not os.path.isfile(os.path.join(QDIR, "v10.2.4", "api", "index.tsv")):
            self.skipTest("no v10.2.4 Source API")
        out = nvim_lua(HARNESS + r"""
d._source_api("qemu", "v10.2.4")
local c = last()
local args = { "fzf", "--filter", "log" }
for k, v in pairs(c.o.fzf_opts or {}) do
  if v == true then args[#args + 1] = k elseif v and k ~= "--header" then args[#args + 1] = k .. "=" .. tostring(v) end
end
local r = vim.system(args, { stdin = table.concat(rows(c), "\n"), text = true }):wait()
io.stdout:write(vim.json.encode({ prompt = c.o.prompt, hits = vim.split(r.stdout, "\n", { trimempty = true }) }))
""")
        r = json.loads(out)
        self.assertTrue(r["hits"], "typing `log` in %r lists nothing" % r["prompt"])
        self.assertTrue(r["hits"][0].startswith("Overview\t"), r["hits"][:3])

    def test_version_marks(self):
        need_qemu(self, "v10.2.4")
        out = nvim_lua(HARNESS + r"""
pcall(vim.cmd, "Docs qemu")
vim.wait(10000, function() return #caps > 0 end, 20)
local c = last()
local args = { "fzf", "--filter", "11.1" }
for k, v in pairs(c.o.fzf_opts or {}) do
  if v == true then args[#args + 1] = k elseif v and k ~= "--header" then args[#args + 1] = k .. "=" .. tostring(v) end
end
local r = vim.system(args, { stdin = table.concat(rows(c), "\n"), text = true }):wait()
io.stdout:write(vim.json.encode({ rows = rows(c), hits = vim.split(r.stdout, "\n", { trimempty = true }) }))
""")
        r = json.loads(out)
        marks = {x.split("\t")[0]: (x.split("\t") + [""])[1] for x in r["rows"]}
        built = lambda v: os.path.isfile(os.path.join(QDIR, v, "site", "index.tsv"))
        for v in os.listdir(QDIR):
            if os.path.isdir(os.path.join(QDIR, v)) and v in marks:
                self.assertEqual("✓" if built(v) else "◌", marks[v], v)
        self.assertIn("master", marks)
        if "v11.1.4" in marks and "v11.1.3" in marks:
            self.assertTrue(r["hits"][0].startswith("v11.1.4\t"), r["hits"][:3])

    def test_page_maps_ctrl_g_not_d(self):
        out = nvim_lua(r"""
local d = require("config.docs")
local f = vim.fn.stdpath("config") .. "/Resources/docs/rust/too-many-lists/src/first.md"
d._open(f)
vim.wait(5000, function() return vim.bo.filetype == "markdown" end, 20)
local m = {}
for _, k in ipairs(vim.api.nvim_buf_get_keymap(0, "n")) do m[k.lhs] = true end
io.stdout:write(vim.json.encode({ cg = m["<C-G>"] or false, D = m["D"] or false }))
""")
        r = json.loads(out)
        self.assertTrue(r["cg"], "no buffer-local ctrl-g on a page")
        self.assertFalse(r["D"], "D is still mapped on a page")


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 (needs tmux)")
class LiveBack(unittest.TestCase):
    def setUp(self):
        self.S = "docs_back_%d_%d" % (os.getpid(), int(time.time() * 1000) % 100000)
        subprocess.run(["tmux", "new-session", "-d", "-s", self.S, "-x", "200", "-y", "50", "nvim"], check=True)
        time.sleep(3)

    def tearDown(self):
        subprocess.run(["tmux", "kill-session", "-t", self.S])

    def k(self, *keys, lit=False):
        subprocess.run(["tmux", "send-keys", "-t", self.S] + (["-l", "--"] if lit else []) + list(keys))

    def prompt(self):
        pane = subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout
        m = re.search(r"│([^│]*?>[^│]*?)\s+\d+/\d+", pane)
        return m.group(1).strip() if m else None

    def wait_prompt(self, pred, t=10):
        t0 = time.time()
        while time.time() - t0 < t:
            p = self.prompt()
            if pred(p):
                return p
            time.sleep(0.1)
        return self.prompt()

    def test_page_ctrl_g_keeps_the_query(self):
        self.k(":Docs bochs", "Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs>"))
        self.k("Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs docs>"))
        self.k("introduction", lit=True)
        time.sleep(1)
        self.k("Enter")
        time.sleep(2)
        self.k("Escape")
        self.k("C-g")
        p = self.wait_prompt(lambda p: p and "introduction" in p)
        self.assertTrue(p and p.startswith("Bochs docs>") and "introduction" in p, p)

    def test_picker_ctrl_g_walks_up_to_the_root(self):
        self.k(":Docs", "Enter")
        self.wait_prompt(lambda p: p and p.startswith("Docs>"))
        self.k("bochs", lit=True)
        time.sleep(1)
        self.k("Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs>"))
        self.k("Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs docs>"))
        chain = []
        for _ in range(3):
            prev = self.prompt()
            self.k("C-g")
            chain.append(self.wait_prompt(lambda p: p != prev, 5))
        self.assertTrue(chain[0] and chain[0].startswith("Bochs>"), chain)
        self.assertTrue(chain[1] and chain[1].startswith("Docs>") and "bochs" in chain[1], chain)
        self.assertIsNone(chain[2], "ctrl-g at the root should close it: %s" % chain)


if __name__ == "__main__":
    unittest.main()
