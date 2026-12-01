"""Ghidra in :Docs: the version list, the versions on disk, the per-version
menu, and the Java API reference (the release javadoc converted by
Resources/tools/ghidra_api_build.py into <data>/ghidra/<tag>/api).

Everything goes through the real code paths of lua/config/docs.lua in one
headless nvim (fzf-lua's fzf_exec replaced by a recorder): the :Docs root
menu, the Ghidra version picker (M._ghidra / pick_ghidra), its version menu,
the API index the menu opens (M.symbols with the version's api/ as the
scope), :DocsSymbol ghidra, and :DocsGrep ghidra (M._grep_pipeline, the
ranked rows the live picker lists).

    python3 -m unittest Resources/tools/tests/test_ghidra_docs.py
"""
import json
import os
import re
import subprocess
import tempfile
import textwrap
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
GH = os.path.join(DATA, "ghidra")
NEWEST = "Ghidra_12.2_build"
WINDOW = ["Ghidra_12.2_build", "Ghidra_12.1.4_build", "Ghidra_12.0.4_build",
          "Ghidra_11.4.3_build", "Ghidra_11.3.2_build"]
API = os.path.join(GH, NEWEST, "api")
MENU = ["Browse documentation", "API reference (Java, javadoc)", "API index (every documented name)",
        "Search this version", "Explore source"]
ROOT_NAME = "Ghidra (docs + Java API, versioned)"

# name -> page it must open (relative to api/), and what the line must hold
SYMBOLS = {
    "FlatProgramAPI.getFunctionAt": ("ghidra/program/flatapi/FlatProgramAPI.md", "getFunctionAt(Address entryPoint)"),
    "FlatProgramAPI": ("ghidra/program/flatapi/FlatProgramAPI.md", "class FlatProgramAPI"),
    "Program": ("ghidra/program/model/listing/Program.md", "interface Program"),
    "Program.getListing": ("ghidra/program/model/listing/Program.md", "getListing()"),
    "Listing.getInstructionAt": ("ghidra/program/model/listing/Listing.md", "getInstructionAt("),
    "Function.getEntryPoint": ("ghidra/program/model/listing/Function.md", "getEntryPoint()"),
    "DecompInterface.decompileFunction": ("ghidra/app/decompiler/DecompInterface.md", "decompileFunction("),
    "DecompInterface.openProgram": ("ghidra/app/decompiler/DecompInterface.md", "openProgram("),
    "GhidraScript.askFile": ("ghidra/app/script/GhidraScript.md", "askFile("),
    "GhidraScript.run": ("ghidra/app/script/GhidraScript.md", "run()"),
    "ghidra.app.script.GhidraScript": ("ghidra/app/script/GhidraScript.md", "class GhidraScript"),
    "ghidra.program.model.listing": ("ghidra/program/model/listing/package-summary.md", "package ghidra.program.model.listing"),
    "FlatProgramAPI.MAX_REFERENCES_TO": ("ghidra/program/flatapi/FlatProgramAPI.md", "MAX_REFERENCES_TO"),
    "Function.FunctionUpdateType.CUSTOM_STORAGE": ("ghidra/program/model/listing/Function.FunctionUpdateType.md", "CUSTOM_STORAGE"),
    "FlatProgramAPI.FlatProgramAPI": ("ghidra/program/flatapi/FlatProgramAPI.md", "FlatProgramAPI("),
}
# :DocsGrep ghidra: query -> a page (suffix) that must be among the first 5 rows
GREPS = {
    "getFunctionAt": "flatapi/FlatProgramAPI.md",
    "decompileFunction": "decompiler/DecompInterface.md",
    "askFile": "script/GhidraScript.md",
    "FlatProgramAPI": "flatapi/FlatProgramAPI.md",
}

LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local captured, cap_opts
fz.fzf_exec = function(entries, opts) captured, cap_opts = entries, opts end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local out = {}
local function rows(e)
  if type(e) == "string" then return vim.fn.systemlist({ "sh", "-c", e }) end
  return e or {}
end
local function plain(r) return (r:gsub("\27%[[%d;]*m", "")) end
local function fzf_filter(lines, q, opts)
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local args = {}
  for k, v in pairs(opts) do
    if v == true then args[#args + 1] = k elseif v ~= false then args[#args + 1] = k .. "=" .. vim.fn.shellescape(tostring(v)) end
  end
  local r = vim.fn.systemlist({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. " " .. table.concat(args, " ") .. " < " .. tmp })
  os.remove(tmp)
  return r
end
-- the root menu
captured = nil
d.open()
out.root = vim.tbl_map(plain, rows(captured))
-- the version picker (tags from the cached tags.txt: no network)
captured = nil
d._ghidra.pick()
out.versions = vim.tbl_map(plain, rows(captured))
-- its menu at the newest version (the action of the first row)
local act = cap_opts.actions["default"]
captured = nil
act({ out.versions[1] })
out.menu = vim.tbl_map(plain, rows(captured))
out.menu_prompt = cap_opts and cap_opts.prompt
-- the API index row of that menu
local menu_act = cap_opts.actions["default"]
captured = nil
menu_act({ "API index (every documented name)" })
local api_rows = rows(captured)
out.api_index_n = #api_rows
out.api_index = {}
for _, q in ipairs(req.symbols) do
  local r = fzf_filter(api_rows, q, d._list_fzf_opts({ "a" }, d._SYMBOL_FZF))
  local f = vim.split(r[1] or "", "\t", { plain = true })
  out.api_index[q] = { name = f[1], path = f[4] and vim.fn.expand(f[4]), lnum = tonumber(f[5]) }
end
-- the API reference row: the section browser over api/index.tsv
captured = nil
menu_act({ "API reference (Java, javadoc)" })
out.api_ref = vim.tbl_map(plain, rows(captured))
out.api_ref_prompt = cap_opts and cap_opts.prompt
-- :DocsSymbol ghidra
captured = nil
pcall(d.symbols, "ghidra")
local sym_rows = rows(captured)
out.docssymbol = {}
for _, q in ipairs(req.symbols) do
  local r = fzf_filter(sym_rows, q, d._list_fzf_opts({ "a" }, d._SYMBOL_FZF))
  local f = vim.split(r[1] or "", "\t", { plain = true })
  out.docssymbol[q] = { name = f[1], path = f[4] and vim.fn.expand(f[4]), lnum = tonumber(f[5]) }
end
-- :DocsGrep ghidra
local scope = d._set_scope("ghidra")
out.scope = scope
out.grep = {}
for _, q in ipairs(req.greps) do
  local list = {}
  for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. d._grep_pipeline(q, scope) })) do
    local f = vim.split(r, "\t", { plain = true })
    if f[2] and f[2]:match("^[fwrmyuz]$") then
      list[#list + 1] = vim.fn.expand(f[3]) .. ":" .. f[4]
    end
  end
  out.grep[q] = list
end
-- a version that is not on disk: its rows ask before downloading or building
local sys0, started = vim.system, {}
vim.system = function(cmd, o, cb)
  started[#started + 1] = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  return sys0({ "true" }, o, cb)
end
captured = nil
d._ghidra.menu("Ghidra_12.1.3_build")
local m_act = cap_opts.actions["default"]
out.absent = {}
for _, row in ipairs({ "Browse documentation", "API reference (Java, javadoc)", "API index (every documented name)" }) do
  captured = nil
  m_act({ row })
  local rows = vim.tbl_map(plain, rows(captured))
  out.absent[row] = { rows = rows, prompt = cap_opts and cap_opts.prompt }
  -- "No" does nothing
  if cap_opts and cap_opts.actions then cap_opts.actions["default"]({ "No" }) end
end
out.absent_started = started
vim.system = sys0
vim.fn.writefile({ vim.json.encode(out) }, arg[2])
''')


def run_nvim():
    with tempfile.TemporaryDirectory() as tmp:
        script = os.path.join(tmp, "t.lua")
        req = os.path.join(tmp, "req.json")
        res = os.path.join(tmp, "res.json")
        with open(script, "w") as fh:
            fh.write(LUA)
        with open(req, "w") as fh:
            json.dump({"symbols": list(SYMBOLS), "greps": list(GREPS)}, fh)
        p = subprocess.run(["nvim", "--headless", "-l", script, req, res], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=900)
        if not os.path.exists(res):
            raise AssertionError("nvim run failed: %s %s" % (p.stdout[-800:], p.stderr[-800:]))
        with open(res) as fh:
            return json.load(fh)


def vkey(tag):
    return tuple(int(x) for x in re.findall(r"\d+", tag))


class Tags(unittest.TestCase):
    def test_cached_with_command(self):
        self.assertTrue(os.path.exists(os.path.join(GH, "tags.txt")))
        with open(os.path.join(GH, "tags.cmd")) as fh:
            cmd = fh.read()
        self.assertIn("git ls-remote", cmd)
        self.assertIn("^Ghidra_[0-9]+", cmd)
        self.assertNotIn("sort -rV", cmd)
        self.assertNotIn("sort -Vr", cmd)

    def test_sorted_numerically_newest_first(self):
        with open(os.path.join(GH, "tags.txt")) as fh:
            tags = [l.strip() for l in fh if l.strip()]
        self.assertEqual(tags[0], NEWEST)
        self.assertEqual(tags, sorted(tags, key=vkey, reverse=True))
        for t in tags:
            self.assertRegex(t, r"^Ghidra_[0-9]+(\.[0-9]+)*_build$")
        i = tags.index
        self.assertLess(i("Ghidra_12.2_build"), i("Ghidra_12.1.4_build"))
        self.assertLess(i("Ghidra_12.1.4_build"), i("Ghidra_12.1.3_build"))
        self.assertLess(i("Ghidra_12.1.3_build"), i("Ghidra_12.1_build"))
        self.assertLess(i("Ghidra_12.0_build"), i("Ghidra_11.4.3_build"))

    def test_command_output_is_the_list(self):
        """tags.cmd (what :DocsUpdate re-runs) prints the same order."""
        with open(os.path.join(GH, "tags.cmd")) as fh:
            cmd = fh.read().strip()
        p = subprocess.run(["sh", "-c", cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        if p.returncode != 0 or not p.stdout.strip():
            self.skipTest("offline: %s" % p.stderr[-200:])
        got = p.stdout.split()
        self.assertEqual(got, sorted(got, key=vkey, reverse=True))
        self.assertEqual(got[0], NEWEST)


class OnDisk(unittest.TestCase):
    def test_window_versions_downloaded(self):
        for t in WINDOW:
            self.assertTrue(os.path.isdir(os.path.join(GH, t, "GhidraDocs")), t)
        self.assertTrue(os.path.exists(os.path.join(GH, NEWEST, "GhidraDocs", "GhidraClass", "Beginner")))
        self.assertTrue(os.path.isdir(os.path.join(GH, NEWEST, "GhidraDocs", "languages", "html")))

    def test_no_partial_trees(self):
        for n in os.listdir(GH):
            self.assertFalse(n.endswith((".tmp", ".new", ".old")), n)
            if os.path.isdir(os.path.join(GH, n)):
                # a build stages under docs-stage/, never in the live tree
                for m in os.listdir(os.path.join(GH, n)):
                    self.assertNotRegex(m, r"^\.?api\.(new|old|in)", (n, m))

    def test_api_set_complete(self):
        for f in ("index.tsv", "symbols.tsv", "source.txt", "overview.md"):
            self.assertTrue(os.path.exists(os.path.join(API, f)), f)
        for rel, _ in SYMBOLS.values():
            self.assertTrue(os.path.exists(os.path.join(API, rel)), rel)
            self.assertTrue(os.path.exists(os.path.join(API, rel[:-3] + ".anc")), rel)
        with open(os.path.join(API, "index.tsv")) as fh:
            idx = [l.rstrip("\n").split("\t") for l in fh]
        self.assertGreater(len(idx), 8000)
        for sec, title, rel in idx:
            self.assertTrue(os.path.exists(os.path.join(API, rel)), rel)

    def test_symbols_land_on_their_heading(self):
        rows = {}
        with open(os.path.join(API, "symbols.tsv")) as fh:
            for l in fh:
                n, k, rel, line = l.rstrip("\n").split("\t")
                rows.setdefault(n, []).append((k, rel, int(line)))
        self.assertGreater(len(rows), 100000)
        kinds = {k for v in rows.values() for k, _r, _l in v}
        for k in ("java:package", "java:class", "java:interface", "java:enum", "java:method",
                  "java:field", "java:enumconstant", "java:constructor"):
            self.assertIn(k, kinds)
        for name, (rel, text) in SYMBOLS.items():
            self.assertIn(name, rows, name)
            hits = [(r, ln) for _k, r, ln in rows[name] if r == rel]
            self.assertTrue(hits, "%s not on %s: %s" % (name, rel, rows[name][:3]))
            with open(os.path.join(API, rel)) as fh:
                lines = fh.read().split("\n")
            ok = [ln for _r, ln in hits if text in lines[ln - 1].replace("\\", "") and lines[ln - 1].startswith("#")]
            self.assertTrue(ok, "%s: %r" % (name, [lines[ln - 1] for _r, ln in hits][:3]))

    def test_every_window_version_has_its_api(self):
        """Every version of the window opens its API rows without a build."""
        core = ("FlatProgramAPI.getFunctionAt", "Program", "GhidraScript.askFile",
                "DecompInterface.decompileFunction", "Listing.getInstructionAt")
        for t in WINDOW:
            api = os.path.join(GH, t, "api")
            self.assertTrue(os.path.exists(os.path.join(api, "index.tsv")), t)
            rows = {}
            with open(os.path.join(api, "symbols.tsv")) as fh:
                for l in fh:
                    n, _k, rel, line = l.rstrip("\n").split("\t")
                    rows.setdefault(n, []).append((rel, int(line)))
            self.assertGreater(len(rows), 50000, t)
            for name in core:
                rel, text = SYMBOLS[name]
                hits = [ln for r, ln in rows.get(name, []) if r == rel]
                self.assertTrue(hits, (t, name))
                with open(os.path.join(api, rel)) as fh:
                    lines = fh.read().split("\n")
                self.assertTrue(any(text in lines[ln - 1].replace("\\", "") for ln in hits), (t, name))

    def test_signature_headings_and_constants(self):
        with open(os.path.join(API, "ghidra/program/flatapi/FlatProgramAPI.md")) as fh:
            md = fh.read()
        self.assertTrue(md.startswith("# `public class FlatProgramAPI extends Object`\n"))
        self.assertIn("\n### `public final Function getFunctionAt(Address entryPoint)`\n", md)
        self.assertIn("**Value:** `4096`", md)
        self.assertIn("[`GhidraScript`](../../app/script/GhidraScript.md)", md)
        with open(os.path.join(API, "ghidra/program/flatapi/FlatProgramAPI.anc")) as fh:
            anc = dict(l.rstrip("\n").split("\t") for l in fh if "\t" in l)
        line = int(anc["getFunctionAt(ghidra.program.model.address.Address)"])
        self.assertIn("getFunctionAt(Address entryPoint)", md.split("\n")[line - 1])

    def test_lint_must_be_zero(self):
        for t in WINDOW:
            api = os.path.join(GH, t, "api")
            p = subprocess.run(["python3", os.path.join(CONFIG, "Resources/tools/docs_lint.py"), "--site", api],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=1800)
            self.assertEqual(p.returncode, 0, (t, p.stdout[-1500:]))


class Pickers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # the API rows build the set on first use: never start that from a test
        if not os.path.exists(os.path.join(API, "index.tsv")):
            raise unittest.SkipTest("the %s API set is not built" % NEWEST)
        cls.r = run_nvim()

    def test_root_row(self):
        rows = [r for r in self.r["root"] if r.startswith("Ghidra")]
        self.assertTrue(rows, self.r["root"][:5])
        self.assertTrue(rows[0].startswith(ROOT_NAME), rows[0])
        self.assertLessEqual(len(ROOT_NAME), 54)

    def test_version_rows(self):
        v = self.r["versions"]
        self.assertEqual(v[0], NEWEST + " ✓")
        for t in WINDOW:
            self.assertIn(t + " ✓", v)
        tags = [x.replace(" ✓", "") for x in v]
        self.assertEqual(tags, sorted(tags, key=vkey, reverse=True))
        self.assertIn("Ghidra_9.0.1_build", tags)

    def test_version_menu(self):
        self.assertEqual(self.r["menu"], MENU)
        self.assertEqual(self.r["menu_prompt"], "Ghidra %s> " % NEWEST)

    def test_absent_version_asks_first(self):
        for row, r in self.r["absent"].items():
            self.assertEqual(r["prompt"], "Not on disk> ", row)
            self.assertIn("Ghidra_12.1.3_build", r["rows"][0])
            self.assertEqual(len(r["rows"]), 2, row)
            self.assertTrue(r["rows"][0].endswith("?  Yes"), row)
            self.assertEqual(r["rows"][1], "No")
        self.assertEqual(self.r["absent_started"], [])
        self.assertFalse(os.path.exists(os.path.join(GH, "Ghidra_12.1.3_build")))

    def test_api_reference_browser(self):
        secs = [r.split("\t")[0] for r in self.r["api_ref"]]   # (a row: section, then its pages)
        self.assertIn("ghidra.program.flatapi", secs)
        self.assertIn("ghidra.app.script", secs)
        self.assertEqual(secs[0], "Overview")

    def _check(self, got, label):
        for name, (rel, text) in SYMBOLS.items():
            g = dict(got.get(name) or {})
            if (g.get("path") or "").startswith("@D/"):   # short_path's data root
                g["path"] = DATA + g["path"][2:]
            self.assertEqual(g.get("name"), name, "%s: %s first row %r" % (label, name, g))
            self.assertTrue((g.get("path") or "").endswith("/api/" + rel), "%s: %s -> %r" % (label, name, g))
            with open(g["path"]) as fh:
                line = fh.read().split("\n")[g["lnum"] - 1]
            self.assertIn(text, line.replace("\\", ""), "%s: %s line %d" % (label, name, g["lnum"]))

    def test_api_index_rows_open_the_right_line(self):
        self.assertGreater(self.r["api_index_n"], 80000)
        self._check(self.r["api_index"], "API index")

    def test_docssymbol_ghidra(self):
        self._check(self.r["docssymbol"], ":DocsSymbol ghidra")

    def test_docsgrep_ghidra_scope(self):
        sc = self.r["scope"]
        scopes = sc if isinstance(sc, list) else [sc]
        self.assertTrue(scopes and all("/ghidra/" in s for s in scopes), scopes)
        for q, page in GREPS.items():
            top = self.r["grep"][q][:5]
            self.assertTrue(any(page in x for x in top), "%s: %s" % (q, top))
            for x in self.r["grep"][q]:
                self.assertIn("/ghidra/", x)


class Audit(unittest.TestCase):
    def test_search_audit_passes(self):
        p = subprocess.run(["nvim", "--headless", "-l", os.path.join(CONFIG, "Resources/tools/docs_grep_audit.lua"),
                            "ghidra"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=3600,
                           cwd=CONFIG)
        self.assertIn("PASS: nothing missed", p.stdout, p.stdout[-2500:])


if __name__ == "__main__":
    unittest.main()
