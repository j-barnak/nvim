"""The GDB user manual in :Docs ("Debugging with GDB", the `gdb` entry): one
frozen set per release, gdb-manual-<version> (18.1 from the release's own
HTML, 17.1 - the installed gdb - rendered from its Texinfo with makeinfo;
Resources/tools/gdbman_set_idx.py, gdbpy_prefilter.py, texi_html.py).

Ground truth, per version on disk:
  texinfo   gdb/doc/gdb.texinfo and every file it @includes at the
            gdb-<ver>-release tag (<htmlcache>/repos/gdb-src-<ver>): the
            node list (@ignore'd and @ifset BashFeatures nodes left out)
  upstream  the node's HTML (the release's for 18.1, makeinfo's for 17.1:
            what docsbuild fetched)
  oracle    oracle_gdb.py's fresh TSVs (every CLI command, setting, alias,
            MI command, convenience variable / function, packet, option and
            environment variable the source registers; documented = the
            texinfo indexes or names it)

Checked:
  inventory    index.tsv = the texinfo nodes, in the manual's order, titled
               by node name; chapters = Top's menu; every page built
  rendering    per node >= 99% of the upstream words in order; every
               upstream heading is a heading; every upstream example (one
               fence per <pre> with text) byte-exact with its language;
               the sample nodes' tables, @group examples and @table items;
               no "\\-" bullet residue, escapes only of markdown's own
               characters (ruling 13); every #fragment link resolves;
               docs_lint MUST_BE_ZERO = 0
  symbols      every index entry that is a name written on its page is a
               row landing on a line that shows it; no rows on the Python
               API nodes (gdb-python owns them)
  oracle       0 documented names missed (found by :DocsGrep top 3 on a
               line that shows it, exact-first in :DocsSymbol)
  viewer       (one headless nvim) the GDB menu, the version picker, the
               chapter picker; :DocsFile gdb lists every node by its title;
               scopes gdb / gdb-manual; a sample of headings found by
               :DocsGrep at their own line

    python3 -m unittest Resources/tools/tests/test_audit_gdb.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
TOOLS = os.path.join(CONFIG, "Resources", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import docsbuild as DB  # noqa: E402
import gdbman_set_idx as GM  # noqa: E402
import gdbpy_prefilter as GP  # noqa: E402
import util  # noqa: E402

DOCS = DB.DOCS


def versions():
    out = [n[len("gdb-manual-"):] for n in os.listdir(DOCS)
           if n.startswith("gdb-manual-") and os.path.exists(os.path.join(DOCS, n, "index.tsv"))]
    return sorted(out, key=lambda v: [int(x) for x in v.split(".")], reverse=True)


VERSIONS = versions()


def sha(u):
    return hashlib.sha256(u.encode()).hexdigest()


def index(ver):
    with open(os.path.join(DOCS, "gdb-manual-" + ver, "index.tsv"), encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip()]


def page(url):
    return DB.read_text(os.path.join(DB.WEBCACHE, sha(url) + ".txt"))


def symbols(ver):
    with open(os.path.join(DOCS, "gdb-manual-" + ver, "symbols.tsv"), encoding="utf-8") as fh:
        return [(c[0], c[1], c[2], int(c[3])) for c in (l.rstrip("\n").split("\t") for l in fh) if len(c) == 4]


def texi_nodes(ver):
    """@node names of the manual at the tag, in order, without the nodes
    makeinfo does not output (@ignore, @ifset of a flag GDB never sets)."""
    tree = os.path.join(DB.REPOS, "gdb-src-" + ver)
    dirs = [os.path.join(tree, "gdb", "doc"), os.path.join(tree, "readline", "readline", "doc")]
    if not os.path.exists(os.path.join(dirs[0], "gdb.texinfo")):
        raise unittest.SkipTest("no source checkout of gdb-%s-release" % ver)
    out = []

    def read(name):
        for d in dirs:
            p = os.path.join(d, name)
            if os.path.exists(p):
                with open(p, encoding="utf-8", errors="replace") as fh:
                    return fh.read()
        return None

    def walk(name):
        skip = []
        for ln in read(name).split("\n"):
            m = re.match(r"@(ignore|ifset|ifclear|iftex|ifnothtml|ifnotinfo)\b\s*(\S*)", ln)
            if m:
                k, flag = m.groups()
                skip.append(k in ("ignore", "iftex", "ifnothtml") or (k == "ifset" and flag == "BashFeatures"))
                continue
            m = re.match(r"@end (ignore|ifset|ifclear|iftex|ifnothtml|ifnotinfo)\b", ln)
            if m and skip:
                skip.pop()
                continue
            if any(skip):
                continue
            m = re.match(r"@include\s+(\S+)", ln)
            if m and not m.group(1).startswith(("gdb-cfg", "GDBvn")) and read(m.group(1)) is not None:
                walk(m.group(1))
                continue
            if ln.startswith("@node "):
                out.append(ln[6:].split(",")[0].strip())
    walk("gdb.texinfo")
    return out


def upstream_box(ver, url):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(GM.page_html(ver, url), "lxml")
    box = soup.body
    for nav in box.select("div.header, div.nav-panel, div.contents, div.region-contents, div.shortcontents, "
                          "h2.contents-heading, h2.shortcontents-heading"):
        nav.decompose()
    for a in box.select("a.copiable-link, a.copiable-anchor"):
        a.decompose()
    return box


def norm(t):
    t = t.replace("\u00a0", " ").replace("\\", "")
    t = re.sub(r"[`*]", "", t)
    return re.sub(r"\s+", "", t)


def fences(md):
    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        m = re.match(r"^(\s*)```\s*(\S*)\s*$", lines[i])
        if m:
            ind, lang, body = len(m.group(1)), m.group(2), []
            i += 1
            while i < len(lines) and not re.match(r"^\s*```\s*$", lines[i]):
                body.append(lines[i][ind:] if lines[i][:ind].strip() == "" else lines[i])
                i += 1
            out.append((lang, "\n".join(body)))
        i += 1
    return out


def have():
    if not VERSIONS:
        raise unittest.SkipTest("no gdb-manual-<version> set built")


class Inventory(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        have()

    def test_versions(self):
        self.assertIn("18.1", VERSIONS)
        out = subprocess.run(["gdb", "--version"], stdout=subprocess.PIPE, text=True).stdout
        self.assertIn(re.search(r"(\d+\.\d+)", out.split("\n")[0]).group(1), VERSIONS)

    def test_nodes_are_the_texinfo_nodes(self):
        for ver in VERSIONS:
            nodes = texi_nodes(ver)
            rows = index(ver)
            self.assertEqual(rows[0][1], "Top: Debugging with GDB")
            self.assertEqual([r[1] for r in rows[1:]], nodes[1:], ver)

    def test_chapters_are_top_menu(self):
        for ver in VERSIONS:
            rows = index(ver)
            chapters = []
            for r in rows[1:]:
                if r[0] not in chapters:
                    chapters.append(r[0])
            self.assertEqual(chapters[0], "Summary")
            for c in ("Breakpoints", "Stack", "Data", "GDB/MI", "Remote Protocol", "Python", "Concept Index"):
                self.assertTrue(c in chapters or any(r[1] == c for r in rows), (ver, c))
            self.assertIn("Command and Variable Index", chapters)

    def test_every_page_built(self):
        for ver in VERSIONS:
            self.assertEqual([r[2] for r in index(ver) if not page(r[2])], [], ver)


class Rendering(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        have()
        cls.pages = []
        for ver in VERSIONS:
            for r in index(ver):
                cls.pages.append((ver, r[2], page(r[2]) or "", upstream_box(ver, r[2])))

    def test_words(self):
        worst = []
        inline = ("small", "var", "code", "samp", "kbd", "em", "strong", "b", "i", "a", "span", "tt", "sup", "sub",
                  "abbr", "acronym", "cite", "dfn", "u", "q")
        for ver, url, md, box in self.pages:
            # (inline elements joined as a reader reads them: "GDB</small>s",
            # "F<var>call-id</var>", "<kbd>TAB</kbd><kbd>TAB</kbd>")
            import copy
            b2 = copy.copy(box)
            for t in b2.find_all(inline):
                t.unwrap()
            html = str(b2)
            words = util.visible_words(html)
            # (a code span glued to a word, "`0`th", reads as one word too)
            lost = util.missing_words(html, md.replace("`", ""))
            cov = 1 - len(lost) / max(1, len(words))
            if cov < 0.99:
                worst.append((round(cov, 4), ver, url.rsplit("/", 1)[1], [w for _i, w in lost[:12]]))
        self.assertEqual(worst, [])

    def test_headings(self):
        bad = []
        for ver, url, md, box in self.pages:
            heads = {norm(l.strip().lstrip("#")) for l in md.split("\n") if re.match(r"^\s*#{1,6} ", l)}
            for h in box.find_all(re.compile(r"^h[1-6]$")):
                if h.find_parent("div", class_=["footnote", "footnotes-segment"]) or \
                        "footnotes-heading" in (h.get("class") or []):
                    continue
                t = norm(h.get_text(" "))
                if t and t not in heads:
                    bad.append((ver, url.rsplit("/", 1)[1], h.get_text(" ")[:60]))
        self.assertEqual(bad, [])

    def test_examples_byte_exact(self):
        bad = []
        for ver, url, md, box in self.pages:
            up = [GP._shown(p) for p in box.find_all("pre") if GP._shown(p).strip()]
            got = fences(md)
            if len(up) != len(got):
                bad.append((ver, url.rsplit("/", 1)[1], "count", len(up), len(got)))
                continue
            for text, (lang, body) in zip(up, got):
                # (a fence cannot open with a blank line: pandoc drops the
                # leading / trailing blank lines of a <pre>; the text between
                # is byte-exact)
                if text.strip("\n") != body.strip("\n"):
                    bad.append((ver, url.rsplit("/", 1)[1], "text", text[:50], body[:50]))
                elif lang != GP.classify(text):
                    bad.append((ver, url.rsplit("/", 1)[1], "lang", lang, text[:40]))
        self.assertEqual(bad, [])

    def test_every_fence_has_a_language(self):
        bad = [(ver, url.rsplit("/", 1)[1]) for ver, url, md, _b in self.pages for lang, _t in fences(md) if not lang]
        self.assertEqual(bad, [])

    def test_no_visible_escapes(self):
        """Ruling 13: only escapes markdown needs (\\[ \\] \\$ \\( \\) \\* \\_
        \\# \\` \\| \\< \\> \\~ \\.), never a typed bullet ("- \\- x0")."""
        bad = []
        for ver, url, md, _b in self.pages:
            fence = False
            for i, ln in enumerate(md.split("\n"), 1):
                if ln.lstrip().startswith("```"):
                    fence = not fence
                    continue
                if fence:
                    continue
                prose = re.sub(r"`[^`]*`", "", ln)
                if re.match(r"^\s*[-*+]\s+\\-", ln):
                    bad.append((ver, url.rsplit("/", 1)[1], i, ln[:60]))
                for m in re.finditer(r"\\([!-/:-@\[-`{-~])", prose):
                    # (a backslash before a letter or digit is the author's
                    # own: "\\0", "\\e"; "\\\\" is a literal backslash)
                    if m.group(1) not in "[]$()*_#`|<>~.!{}+-\\":
                        bad.append((ver, url.rsplit("/", 1)[1], i, m.group(0)))
        self.assertEqual(bad, [])

    def test_samples(self):
        """Nodes with tables, @group examples and @table items."""
        for ver, url, md, _b in self.pages:
            node = url.rsplit("/", 1)[1]
            if node == "General-Query-Packets.html":
                self.assertIn("| Feature Name", md)
                self.assertIn("qXfer:features:read", md)
                self.assertRegex(md, r"(?m)^- \*\*‘`qSupported")
            elif node == "Sample-Session.html":
                self.assertGreater(sum(1 for l, _t in fences(md) if l == "console"), 10)
            elif node == "Print-Settings.html":
                self.assertRegex(md, r"(?m)^- \*\*`set print pretty on`\*\*")
            elif node == "AArch64-Features.html":
                self.assertNotIn("\\-", md)
            elif node == "Non_002ddebug-DLL-Symbols.html":
                self.assertIn("DLL Name Prefixes", md)
                self.assertIn("Working with Minimal Symbols", md)
            elif node == "index.html":
                self.assertNotIn("Table of Contents", md)

    def test_anchor_links(self):
        bad = []
        for ver in VERSIONS:
            urls = {r[2] for r in index(ver)}
            for r in index(ver):
                md = page(r[2]) or ""
                for m in re.finditer(r"\]\(([^)\s]+)\)", md):
                    h = m.group(1)
                    tgt, _, fr = (r[2] + h).partition("#") if h.startswith("#") else h.partition("#")
                    if tgt in urls and fr and fr not in DB._anc(tgt):
                        bad.append((ver, r[2].rsplit("/", 1)[1], h))
        self.assertEqual(bad, [])

    def test_lint_must_be_zero(self):
        for ver in VERSIONS:
            with tempfile.TemporaryDirectory() as tmp:
                js = os.path.join(tmp, "l.json")
                subprocess.run([sys.executable, os.path.join(TOOLS, "docs_lint.py"), "--set", "gdb-manual-" + ver,
                                "--no-sites", "--json", js], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=900)
                with open(js) as fh:
                    data = json.load(fh)
                must = data.get("must_be_zero") or data.get("MUST_BE_ZERO")
                if isinstance(must, dict):
                    self.assertEqual({k: v for k, v in must.items() if v}, {}, ver)


class Symbols(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        have()

    def test_rows_land_on_a_line_showing_them(self):
        bad = []
        for ver in VERSIONS:
            # (an alias lands on its command's entry, wherever that is)
            cmd_at = {(u, l) for n, k, u, l in symbols(ver) if k.endswith(":command")}
            for name, kind, url, line in symbols(ver):
                if kind.endswith(":alias") and (url, line) in cmd_at:
                    continue
                lines = (page(url) or "").split("\n")
                if not (1 <= line <= len(lines)) or not lines[line - 1].strip():
                    bad.append((ver, name, line, "blank"))
                    continue
                ln = re.sub(r"\\(\W)", r"\1", lines[line - 1]).lower()
                words = name.lower().split() if kind.endswith((":command", ":alias")) else [name.lower()]
                term = re.match(r"^\s*(?:#{1,6} |[-*+] \*\*|\*\*)", lines[line - 1]) is not None
                # (an alias the page never writes lands on the entry it
                # indexes: "rec pt" on "record method", like the site audit's
                # aliases landing on another name's heading)
                if line > 1 and not all(w in ln for w in words[-1:]) and not (kind.endswith((":command", ":alias")) and term):
                    bad.append((ver, name, kind, line, lines[line - 1][:70]))
        self.assertEqual(bad[:40], [])

    def test_known_names(self):
        want = {"break", "set print object", "info registers", "-break-insert", "-data-evaluate-expression",
                "$_exitcode", "$_streq", "qSupported", "vFile", "catch syscall", "record full",
                "reverse-step", "tbreak", "x", "set logging enabled", "info frame", "-batch", "GDBHISTFILE",
                "maint info sections", "^done", "C-x a", "<gdb:value>", "value-cast"}
        for ver in VERSIONS:
            names = {r[0] for r in symbols(ver)}
            self.assertEqual(sorted(w for w in want if w not in names), [], ver)

    def test_aliases_and_spellings(self):
        """Every alias the source registers whose command has a row is a
        row on its command's line (br, tp, pi, info s ...); "maint X" and
        "maintenance X" are both rows."""
        for ver in VERSIONS:
            syms = symbols(ver)
            at = {}
            for n, k, u, l in syms:
                at.setdefault(n, (u, l))
            src = [l.rstrip("\n").split("\t") for l in open(os.path.join(DOCS, "gdb-manual-" + ver,
                                                                          "source-commands.txt"), encoding="utf-8")]
            bad = []
            for name, kind, tgt, _w in src:
                if kind == "alias" and tgt in at and name not in at:
                    bad.append((name, tgt))
            self.assertEqual(bad, [], ver)
            for a in ("br", "bre", "brea", "tp", "tr", "pi", "py", "inf", "rev", "info s"):
                self.assertIn(a, at, (ver, a))
            maint = [n for n in at if n.startswith("maint ")]
            self.assertGreater(len(maint), 50)
            self.assertEqual([n for n in maint if "maintenance " + n[6:] not in at], [], ver)

    def test_commands_not_in_the_manual(self):
        """The source's CLI names without a manual row are on the generated
        page gdb-commands-<ver>, each a symbol row there."""
        for ver in VERSIONS:
            man = {r[0] for r in symbols(ver)}
            path = os.path.join(DOCS, "gdb-commands-" + ver, "symbols.tsv")
            self.assertTrue(os.path.exists(path), ver)
            gen = {l.split("\t")[0] for l in open(path, encoding="utf-8")}
            src = [l.rstrip("\n").split("\t") for l in open(os.path.join(DOCS, "gdb-manual-" + ver,
                                                                          "source-commands.txt"), encoding="utf-8")]
            cli = [n for n, k, _t, _w in src if k in ("command", "set", "show", "info", "alias", "class", "mi")]
            self.assertEqual([n for n in cli if n not in man and n not in gen], [], ver)

    def test_no_api_rows_on_python_nodes(self):
        """The Python nodes' API names are gdb-python's rows (its CLI
        commands - python, pi - are this set's)."""
        for ver in VERSIONS:
            py = {l.split("\t")[-1].strip() for l in open(os.path.join(DOCS, "gdb-python-" + ver, "index.tsv"),
                                                          encoding="utf-8")}
            self.assertEqual([r for r in symbols(ver) if r[2] in py and "." in r[0] and r[0][:1] not in "-$"][:5], [])


class Oracle(unittest.TestCase):
    """The oracle's own run (oracle_rest_run.py gdb): reads its TSVs."""

    def test_no_documented_miss(self):
        import csv
        sys.path.insert(0, os.path.join(TOOLS, "oracle"))
        import oracle_common as C
        found_any = False
        for proj in ["gdb"] + ["gdb-" + v for v in VERSIONS[1:]]:
            tsv = os.path.join(C.OUT, proj + ".tsv")
            if not os.path.exists(tsv):
                continue
            found_any = True
            with open(tsv, encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh, delimiter="\t"))
            miss = [(r["name"], r["cause"][:60]) for r in rows if r["class"] == "documented" and r["found"] != "yes"]
            self.assertEqual(miss[:30], [], proj)
            sym = [r["name"] for r in rows if r["class"] == "documented" and r.get("sym_rank") not in ("", "1")]
            self.assertEqual(sym[:30], [], proj)
        if not found_any:
            self.skipTest("run oracle_rest_run.py gdb first")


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
captured = nil
vim.cmd("Docs gdb")
out.gdb_menu = vim.tbl_map(plain, rows(captured))
local act = cap_opts.actions["default"]
captured = nil
act({ out.gdb_menu[1] })
out.versions = vim.tbl_map(plain, rows(captured))
local vact = cap_opts.actions["default"]
captured = nil
vact({ out.versions[1] })
out.vmenu = vim.tbl_map(plain, rows(captured))
local mact = cap_opts.actions["default"]
captured = nil
mact({ out.vmenu[1] })
out.chapters = vim.tbl_map(plain, rows(captured))
out.scope_gdb = d._set_scopes("gdb")
out.scope_man = d._set_scopes("gdb-manual")
captured = nil
pcall(d._docs_file, d._set_scope_arg("gdb-manual"))
out.files = vim.tbl_map(plain, rows(captured))
captured = nil
pcall(d._docs_file, d._set_scope_arg("gdb"))
out.files_gdb = vim.tbl_map(plain, rows(captured))
out.heads = {}
for _, q in ipairs(req.heads) do
  local sc = d._set_scope("gdb-manual")
  local c = d._grep_pipeline(q[1], sc)
  local top = {}
  for i, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 60 " .. c })) do
    if i > 3 then break end
    top[#top + 1] = plain(r)
  end
  out.heads[#out.heads + 1] = { q = q[1], want = q[2], top = top }
end
vim.fn.writefile({ vim.json.encode(out) }, arg[2])
''')


class Viewer(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        have()
        ver = VERSIONS[0]
        # a sample of headings, every 25th: each must be found by :DocsGrep
        # (top 3) on its own page and line
        heads = []
        for r in index(ver)[1::25]:
            for i, ln in enumerate((page(r[2]) or "").split("\n"), 1):
                if re.match(r"^#{2,6} ", ln) and len(ln) < 90:
                    heads.append([re.sub(r"^#+ |[`*]|\\", "", ln).strip(), "%s:%d" % (r[1], i)])
                    break
        cls.heads = heads
        with tempfile.TemporaryDirectory() as tmp:
            script, req, res = (os.path.join(tmp, n) for n in ("t.lua", "req.json", "res.json"))
            with open(script, "w") as fh:
                fh.write(LUA)
            with open(req, "w") as fh:
                json.dump({"heads": heads}, fh)
            p = subprocess.run(["nvim", "--headless", "-l", script, req, res], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=1500)
            if not os.path.exists(res):
                raise AssertionError("nvim run failed: %s %s" % (p.stdout[-800:], p.stderr[-800:]))
            with open(res) as fh:
                cls.r = json.load(fh)

    def test_menus(self):
        self.assertEqual(self.r["gdb_menu"][0], "User Manual (Debugging with GDB)")
        self.assertEqual([re.match(r"\S+", v).group(0) for v in self.r["versions"]], VERSIONS)
        self.assertEqual(self.r["vmenu"][0], "Browse the manual (chapter -> node)")
        self.assertIn("Stopping", self.r["chapters"])
        self.assertEqual(self.r["chapters"][0], "Summary of GDB (Top)")

    def test_scopes(self):
        newest = os.path.join(DOCS, "gdb-manual-" + VERSIONS[0])
        self.assertEqual(self.r["scope_man"], [newest])
        self.assertIn(newest, self.r["scope_gdb"])
        self.assertFalse(any("std/gdb-manual" in s for s in self.r["scope_gdb"]))

    def test_docsfile_lists_each_page_once(self):
        """The gdb scope holds the manual and its Python API: their shared
        pages are listed once."""
        files = self.r["files_gdb"]
        py = [f for f in files if "Python API" in f.split("\t")[0]]
        self.assertLessEqual(len(py), 1, py)

    def test_docsfile_lists_every_node_by_title(self):
        files = "\n".join(self.r["files"])
        missing = [r[1] for r in index(VERSIONS[0])[1:] if r[1] not in files]
        self.assertEqual(missing, [])

    def test_headings_found_at_their_line(self):
        bad = []
        for h in self.r["heads"]:
            title, line = h["want"].rsplit(":", 1)
            if not any(title in t and (":%s " % line in t or ":%s\t" % line in t or ("%s:%s" % (title, line)) in t)
                       for t in h["top"]):
                bad.append((h["q"], h["want"], h["top"][:1]))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
