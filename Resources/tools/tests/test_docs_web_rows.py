"""Rows of the frozen web-doc menus (angr, Frida, drgn): every row opens its
page. A row naming a place in a page ("developing.html#reporting-bugs") was
looked up by its whole URL, the page is cached without the #fragment, and the
row opened nothing (the sweep, 2026-12-01: angr "[Getting Started] Reporting
Bugs")."""
import json
import os
import subprocess
import tempfile
import unittest

CFG = os.path.expanduser("~/.config/nvim")
DOCS = os.path.join(CFG, "Resources", "docs")


def nvim_lua(code, timeout=300):
    with tempfile.TemporaryDirectory(dir=os.path.expanduser("~/Scratch/tmp") if os.path.isdir(
            os.path.expanduser("~/Scratch/tmp")) else None) as td:
        f = os.path.join(td, "t.lua")
        out = os.path.join(td, "out.json")
        with open(f, "w") as fh:
            fh.write("local OUT = %s\n" % json.dumps(out))
            fh.write("vim.ui.open = function() return nil, nil end\n")
            fh.write(code)
            fh.write("\nvim.cmd('qa!')\n")
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        subprocess.run(["nice", "nvim", "--headless", "-c", "luafile " + f], capture_output=True, text=True,
                       timeout=timeout, env=env, cwd=os.path.expanduser("~"))
        with open(out) as fh:
            return json.load(fh)


class WebRows(unittest.TestCase):
    def test_every_row_resolves_to_its_page(self):
        r = nvim_lua(r"""
local M = require("config.docs")
local res = {}
for _, set in ipairs({ "angr-docs", "frida-docs", "drgn-docs" }) do
  local n, bad = 0, {}
  for _, f in ipairs({ "index.tsv", "api.tsv" }) do
    local p = vim.fn.expand("~/.config/nvim/Resources/docs/" .. set .. "/" .. f)
    if vim.fn.filereadable(p) == 1 then
      for _, row in ipairs(vim.fn.readfile(p)) do
        local t, u = row:match("^([^\t]+)\t(%a[%w+.-]*://%S+)")
        if u then
          n = n + 1
          if not M._web_cf(u) then bad[#bad + 1] = t end
        end
      end
    end
  end
  res[set] = { n = n, bad = bad }
end
vim.fn.writefile({ vim.json.encode(res) }, OUT)
""")
        for s, v in r.items():
            if v["n"]:
                self.assertEqual([], v["bad"], "%s rows with no cached page" % s)

    def test_angr_reporting_bugs_opens_at_its_place(self):
        if not os.path.isfile(os.path.join(DOCS, "angr-docs", "index.tsv")):
            self.skipTest("angr-docs")
        r = nvim_lua(r"""
local M = require("config.docs")
local cap
require("fzf-lua").fzf_exec = function(entries, opts) cap = { entries = entries, opts = opts } end
local run
for _, p in ipairs(M._search_providers()) do if p.key == "angr" then run = p.run end end
local spec, i = nil, 1
while true do
  local n, v = debug.getupvalue(run, i)
  if not n then break end
  if type(v) == "table" and v.docs_fn then spec = v end
  i = i + 1
end
spec.docs_fn()
local row
for _, x in ipairs(cap.entries) do if x:find("Reporting Bugs", 1, true) then row = x end end
cap.opts.actions.default({ row })
vim.wait(5000, function() return (vim.b.docs_src or "") ~= "" end, 50)
vim.wait(300)
vim.fn.writefile({ vim.json.encode({ row = row, src = vim.b.docs_src or "", line = vim.api.nvim_get_current_line() }) }, OUT)
""")
        self.assertTrue(r["src"], "the row opened nothing: %s" % r)
        self.assertIn("Reporting Bugs", r["line"], r)


class GroupKeys(unittest.TestCase):
    """:DocsGrep / :DocsFile / :DocsSymbol <group> (a root menu group:
    manpages, aflpp-repos) search its members' sets; it said "X is not
    downloaded yet" even right after :Docs X (the sweep, 2026-12-01)."""

    def test_group_keys_open_all_three_pickers(self):
        r = nvim_lua(r"""
local M = require("config.docs")
local notes = {}
vim.notify = function(m) notes[#notes + 1] = tostring(m) end
local res = {}
for _, g in ipairs(M._root_groups) do
  local k = g.key
  local cap
  require("fzf-lua").fzf_exec = function(e, o) cap = { o = o } end
  require("fzf-lua").fzf_live = function(e, o) cap = { o = o } end
  local r = { scopes = #(M._set_scopes(k) or {}), complete = vim.tbl_contains(M._set_names(), k) }
  for _, cmd in ipairs({ "DocsFile", "DocsSymbol", "DocsGrep" }) do
    cap, notes = nil, {}
    pcall(vim.cmd, cmd .. " " .. k)
    vim.wait(3000, function() return cap ~= nil end, 50)
    r[cmd] = { prompt = cap and cap.o and cap.o.prompt or "", notes = notes }
  end
  res[k] = r
end
vim.fn.writefile({ vim.json.encode(res) }, OUT)
""")
        self.assertIn("manpages", r)
        for k, v in r.items():
            self.assertGreater(v["scopes"], 0, "%s: no member has pages" % k)
            self.assertTrue(v["complete"], "%s not in completion" % k)
            for cmd in ("DocsFile", "DocsSymbol", "DocsGrep"):
                self.assertIn("(" + k, v[cmd]["prompt"], "%s %s: %s" % (cmd, k, v[cmd]))
                self.assertFalse([n for n in v[cmd]["notes"] if "not downloaded" in n], (cmd, k, v[cmd]))


REF = os.path.join(os.path.expanduser("~/.local/share/nvim/docs"), "rust", "reference", "src")


@unittest.skipUnless(os.path.isfile(os.path.join(REF, "grammar.md")), "Rust Reference clone")
class RustReferenceGenerated(unittest.TestCase):
    """grammar.md held only `{{ grammar-summary }}` (mdbook-spec makes it when
    the site is built): the viewer makes it from the book's ```grammar blocks,
    a heading per page in SUMMARY.md order (lua/config/docs/rustref.lua);
    test-summary.md's `{{summary-table}}` (rustc's test suite) becomes a
    one-line note with the online page."""

    def test_grammar_summary_and_test_summary(self):
        import re
        pages, seen = [], set()
        for l in open(os.path.join(REF, "SUMMARY.md"), encoding="utf-8"):
            for t, rel in re.findall(r"\[([^\]]+)\]\(([^)\s]+\.md)\)", l):
                if rel not in seen:
                    seen.add(rel)
                    pages.append(rel)
        want_pages = [p for p in pages if os.path.isfile(os.path.join(REF, p))
                      and re.search(r"(?m)^\s*```grammar", open(os.path.join(REF, p), encoding="utf-8").read())]
        want_blocks = sum(len(re.findall(r"(?m)^\s*```grammar", open(os.path.join(REF, p), encoding="utf-8").read()))
                          for p in want_pages)
        r = nvim_lua(r"""
local d = require("config.docs")
local f = %s
d._open(f .. "/grammar.md")
vim.wait(5000, function() return (vim.b.docs_src or ""):find("grammar.md", 1, true) ~= nil end, 50)
local page = vim.api.nvim_buf_get_lines(0, 0, -1, false)
-- each "## Title" heading's link (lifted out of the text, M._links)
local links = {}
local spans = d._links[vim.api.nvim_get_current_buf()] or {}
for i, l in ipairs(page) do
  if l:match("^## ") then links[#links + 1] = spans[i] and spans[i][1] and spans[i][1][3] or "" end
end
local ts = d._shown(f .. "/test-summary.md")
vim.fn.writefile({ vim.json.encode({ page = page, links = links, preview = d._view_lines(f .. "/grammar.md"), ts = ts }) }, OUT)
""" % json.dumps(REF))
        page = r["page"]
        heads = r["links"]
        self.assertFalse([l for l in page if "grammar-summary" in l], "the placeholder is still shown")
        self.assertEqual(want_pages, heads, "a heading per page with grammar, in SUMMARY.md order")
        self.assertEqual(want_blocks, sum(1 for l in page if re.match(r"^\s*```grammar", l)))
        self.assertEqual(page, r["preview"], "the preview shows what the page shows")
        self.assertFalse([l for l in r["ts"] if "summary-table" in l])
        self.assertTrue([l for l in r["ts"] if "doc.rust-lang.org/nightly/reference/test-summary.html" in l], r["ts"])


if __name__ == "__main__":
    unittest.main()
