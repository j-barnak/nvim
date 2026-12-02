"""GDB's Python API manual in :Docs: the "Extending GDB using Python" node of
the GDB manual and every node under it, one frozen set per release
(gdb-python-<version>: the newest release from its own HTML on sourceware,
the installed gdb's release rendered from its Texinfo with makeinfo;
Resources/tools/gdbpy_set_idx.py, gdbpy_prefilter.py, texi_html.py).

What is checked, for every version on disk:
  inventory   index.tsv is the release's node tree: every @node of
              gdb/doc/python.texi at the gdb-<ver>-release tag, in the
              manual's order (and the crawl of the upstream menus agrees);
              chapters are the Python node and its four children
  rendering   per node, >= 99% of the upstream words (in order); every
              upstream heading and definition line is a heading with the
              same text, a definition's signature one code span; every
              upstream example is a fence, byte-exact, in order, with the
              language its text calls for; every #fragment link resolves;
              docs_lint MUST_BE_ZERO = 0
  symbols     every definition heading, constant, event registry and helper
              is a row landing on the line that documents it; the names the
              brief lists are there
  oracle      against GDB's own source at the same tag: every public name
              the manual documents is in symbols.tsv (the names the manual
              leaves out are reported by `gdbpy_set_idx.py coverage`, not
              failed); the source oracle equals the installed gdb's own
              introspection (dir() of every API module) for its version
  prefilter   example classification, group merging, class definitions,
              makeinfo 5 footnotes, C++, links out of a rendered set
and through the real code paths of lua/config/docs.lua in one headless nvim
(fzf-lua's fzf_exec replaced by a recorder): the GDB menu row, the version
picker (newest first, the installed one marked), a version's menu, the
chapter picker and its node rows, :Docs gdb-python, the scopes of
:DocsGrep gdb / gdb-python, :DocsSymbol gdb-python and the grep pipeline.

    python3 -m unittest Resources/tools/tests/test_gdb_python_docs.py
Nothing is fetched when docsbuild's HTML cache and the source checkouts
(<htmlcache>/repos/gdb-src-<ver>) are there.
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
import gdbpy_set_idx as GI  # noqa: E402
import gdbpy_prefilter as GP  # noqa: E402
import util  # noqa: E402

DOCS = DB.DOCS


def sha(u):
    return hashlib.sha256(u.encode()).hexdigest()


def versions():
    out = []
    for n in sorted(os.listdir(DOCS)):
        m = re.fullmatch(r"gdb-python-(\d+(?:\.\d+)*)", n)
        if m and os.path.exists(os.path.join(DOCS, n, "index.tsv")):
            out.append(m.group(1))
    return sorted(out, key=lambda v: [int(x) for x in v.split(".")], reverse=True)


VERSIONS = versions()


def index(ver):
    with open(os.path.join(DOCS, "gdb-python-" + ver, "index.tsv"), encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip()]


def page(url):
    return DB.read_text(os.path.join(DB.WEBCACHE, sha(url) + ".txt"))


def anchors(url):
    return DB._anc(url)


def symbols(ver):
    with open(os.path.join(DOCS, "gdb-python-" + ver, "symbols.tsv"), encoding="utf-8") as fh:
        return [(c[0], c[1], c[2], int(c[3])) for c in (l.rstrip("\n").split("\t") for l in fh) if len(c) == 4]


def upstream_soup(ver, url):
    from bs4 import BeautifulSoup
    return BeautifulSoup(GI.page_html(ver, url), "lxml")


def article(soup):
    """The node's own content as upstream shows it (no navigation)."""
    box = soup.select_one("[class*=-level-extent]") or soup.body
    for nav in box.select("div.header, div.nav-panel, div.footnote > hr"):
        nav.decompose()
    for a in box.select("a.copiable-link, a.copiable-anchor"):
        a.decompose()
    return box


def norm(t):
    t = t.replace(" ", " ").replace("\\", "")
    t = re.sub(r"[`*]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def fences(md):
    """[(language, text)] of the page's fenced blocks, de-indented."""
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


def upstream_examples(box):
    """Every <pre> as a reader sees it (ruling 7: the adjacent <pre>s of an
    @group example are separate blocks)."""
    # (a whitespace-only <pre>, the blank line makeinfo puts between two
    # @group parts, holds no text: the converter writes no empty fence)
    return [(pre, GP._shown(pre)) for pre in box.find_all("pre") if GP._shown(pre).strip()]


def have_set(ver=None):
    if not VERSIONS:
        raise unittest.SkipTest("no gdb-python-<version> set built")


# ── inventory ───────────────────────────────────────────────────────────────

class Inventory(unittest.TestCase):
    def setUp(self):
        have_set()

    def test_versions(self):
        # the newest release and the installed gdb's
        self.assertGreaterEqual(len(VERSIONS), 2, VERSIONS)
        p = subprocess.run(["gdb", "--version"], stdout=subprocess.PIPE, text=True) \
            if os.path.exists("/usr/bin/gdb") else None
        if p:
            inst = re.search(r"(\d+\.\d+)", p.stdout.split("\n")[0]).group(1)
            self.assertIn(inst, VERSIONS)

    def test_nodes_are_python_texi(self):
        for ver in VERSIONS:
            tree = os.path.join(DB.REPOS, "gdb-src-" + ver)
            texi = os.path.join(tree, "gdb", "doc", "python.texi")
            if not os.path.exists(texi):
                self.skipTest("no source checkout of " + ver)
            with open(texi, encoding="utf-8") as fh:
                nodes = [l[6:].strip() for l in fh if l.startswith("@node ")]
            rows = index(ver)
            self.assertEqual(len(rows), len(nodes), ver)
            files = [r[2].rsplit("/", 1)[1] for r in rows]
            want = [re.sub(r"[^A-Za-z0-9]", lambda m: "-" if m.group(0) == " " else "_%04x" % ord(m.group(0)),
                           n) + ".html" for n in nodes]
            self.assertEqual(files, want, ver)
            # the manual's own menu names title the rows
            self.assertEqual([r[1] for r in rows[1:]], nodes[1:], ver)
            self.assertEqual(rows[0][1], "Extending GDB using Python")

    def test_chapters(self):
        for ver in VERSIONS:
            chapters = []
            for r in index(ver):
                if r[0] not in chapters:
                    chapters.append(r[0])
            self.assertEqual(chapters, ["Extending GDB using Python", "Python Commands", "Python API",
                                        "Python Auto-loading", "Python modules"], ver)

    def test_brief_nodes(self):
        want = ["Basic Python", "Threading in GDB", "Exception Handling", "Values From Inferior",
                "Types In Python", "Pretty Printing API", "Selecting Pretty-Printers", "Writing a Pretty-Printer",
                "Type Printing API", "Frame Filter API", "Frame Decorator API", "Writing a Frame Filter",
                "Unwinding Frames in Python", "Xmethods In Python", "Xmethod API", "Writing an Xmethod",
                "Inferiors In Python", "Events In Python", "Threads In Python", "Recordings In Python",
                "CLI Commands In Python", "GDB/MI Commands In Python", "GDB/MI Notifications In Python",
                "Parameters In Python", "Functions In Python", "Progspaces In Python", "Objfiles In Python",
                "Frames In Python", "Blocks In Python", "Symbols In Python", "Symbol Tables In Python",
                "Line Tables In Python", "Breakpoints In Python", "Finish Breakpoints in Python",
                "Lazy Strings In Python", "Colors In Python", "Architectures In Python", "Registers In Python",
                "Connections In Python", "TUI Windows In Python", "Disassembly In Python",
                "Missing Debug Info In Python", "Missing Objfiles In Python", "Python Commands",
                "Python Auto-loading", "Python modules", "gdb.printing", "gdb.types", "gdb.prompt"]
        for ver in VERSIONS:
            titles = {r[1] for r in index(ver)}
            self.assertEqual([w for w in want if w not in titles], [], ver)

    def test_crawl_agrees(self):
        for ver in VERSIONS:
            self.assertEqual([u for _d, _t, u in GI.crawl(ver)], [r[2] for r in index(ver)], ver)

    def test_every_page_built(self):
        for ver in VERSIONS:
            for r in index(ver):
                self.assertTrue(page(r[2]), r[2])


# ── rendering ───────────────────────────────────────────────────────────────

class Rendering(unittest.TestCase):
    maxDiff = None
    @classmethod
    def setUpClass(cls):
        have_set()
        cls.pages = []
        for ver in VERSIONS:
            for r in index(ver):
                cls.pages.append((ver, r[2], page(r[2]) or "", article(upstream_soup(ver, r[2]))))

    def test_words(self):
        worst = []
        for ver, url, md, box in self.pages:
            words = util.visible_words(str(box))
            lost = util.missing_words(str(box), md)
            cov = 1 - len(lost) / max(1, len(words))
            if cov < 0.99:
                worst.append((round(cov, 4), url, [w for _i, w in lost[:20]]))
        self.assertEqual(worst, [])

    def test_headings(self):
        bad = []
        for ver, url, md, box in self.pages:
            heads = {re.sub(r"\s+", "", norm(l.strip().lstrip("#"))) for l in md.split("\n")
                     if re.match(r"^\s*#{1,6} ", l)}
            for h in box.find_all(re.compile(r"^h[1-6]$")):
                if "footnotes-heading" in (h.get("class") or []):
                    continue
                t = re.sub(r"\s+", "", norm(h.get_text(" ")))
                if h.find_parent("div", class_=["footnote", "footnotes-segment"]):
                    continue      # a footnote's "(18)": the GFM footnote's label
                if t and t not in heads:
                    bad.append((url, "heading", t))
            for dt in box.find_all("dt"):
                t = norm(dt.get_text(" "))
                if re.match(r"^[A-Za-z][\w ]*: \S", t) and (dt.find("strong") or dt.find(class_=re.compile("category"))):
                    if re.sub(r"\s+", "", t) not in heads:
                        bad.append((url, "definition", t))
        self.assertEqual(bad, [])

    def test_definition_signature_one_code_span(self):
        for ver, url, md, _box in self.pages:
            for l in md.split("\n"):
                m = re.match(r"^#{2,6} (Function|Variable|class|Method on \S+|Instance Variable of \S+): (.*)$", l)
                if m:
                    self.assertRegex(m.group(2), r"^`[^`]+`$", (url, l))

    def test_brief_signatures(self):
        want = {
            "Types-In-Python.html": "Function: `gdb.lookup_type (name [, block])`",
            "Values-From-Inferior.html": "Function: `Value.cast (type)`",
            "Breakpoints-In-Python.html": "Function: `Breakpoint.__init__ (spec [, type ][, wp_class ][, internal "
                                          "][, temporary ][, qualified ])`",
            "Unwinding-Frames-in-Python.html": "class: `gdb.unwinder.Unwinder`",
        }
        for ver, url, md, _box in self.pages:
            node = url.rsplit("/", 1)[1]
            if node in want:
                heads = [re.sub(r"^#+ ", "", l.strip()) for l in md.split("\n") if l.strip().startswith("#")]
                self.assertIn(want[node].replace("  ", " "), [h.replace("  ", " ") for h in heads], (ver, node))

    def test_examples_byte_exact(self):
        bad = []
        for ver, url, md, box in self.pages:
            up = upstream_examples(box)
            got = fences(md)
            if len(up) != len(got):
                bad.append((url, "count", len(up), len(got)))
                continue
            for (pre, text), (lang, body) in zip(up, got):
                if text.rstrip("\n") != body.rstrip("\n"):
                    bad.append((url, "text", text[:80], body[:80]))
                elif lang != GP.classify(text):
                    bad.append((url, "lang", lang, text[:60]))
        self.assertEqual(bad, [])

    def test_languages(self):
        langs = {}
        for ver, url, md, _box in self.pages:
            for lang, body in fences(md):
                langs.setdefault(lang, 0)
                langs[lang] += 1
        self.assertEqual(set(langs) - {"python", "console", "c", "cpp", "text"}, set())
        self.assertGreater(langs.get("python", 0), 50)
        self.assertGreater(langs.get("console", 0), 20)

    def test_anchor_links(self):
        bad = []
        for ver, url, md, _box in self.pages:
            urls = {r[2] for r in index(ver)}
            # the whole manual of the same release is in the library too (gdbpy_prefilter.set_pages
            # keeps links to its nodes local): a link to one of its pages is in the library
            man = os.path.join(DOCS, "gdb-manual-" + ver, "index.tsv")
            if os.path.exists(man):
                with open(man, encoding="utf-8") as fh:
                    urls |= {l.rstrip("\n").split("\t")[-1] for l in fh if "\t" in l}
            for m in re.finditer(r"\]\(([^)\s]+)\)", md):
                href = m.group(1)
                target, _, frag = (url + href).partition("#") if href.startswith("#") else href.partition("#")
                if target in urls and frag:
                    if frag not in anchors(target):
                        bad.append((url, href))
                elif not GI.base_url(ver).startswith(GP.PUBLISHED) and target.startswith(GI.base_url(ver)) \
                        and target not in urls:
                    # a set rendered from Texinfo has no page online under
                    # its base: a link out of it must go to the published manual
                    bad.append((url, "out of set under the set's base", href))
        self.assertEqual(bad, [])

    def test_no_chrome(self):
        for ver, url, md, _box in self.pages:
            self.assertNotIn("accesskey", md)
            self.assertNotRegex(md, r"(?m)^Next: \[")
            self.assertNotIn("[Contents]", md)

    def test_lint_must_be_zero(self):
        for ver in VERSIONS:
            with tempfile.TemporaryDirectory() as tmp:
                js = os.path.join(tmp, "l.json")
                subprocess.run([sys.executable, os.path.join(TOOLS, "docs_lint.py"), "--set", "gdb-python-" + ver,
                                "--no-sites", "--json", js], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=600)
                with open(js) as fh:
                    data = json.load(fh)
                txt = json.dumps(data)
                self.assertIn("gdb-python-" + ver, txt)
                must = data.get("must_be_zero") or data.get("MUST_BE_ZERO")
                if isinstance(must, dict):
                    self.assertEqual({k: v for k, v in must.items() if v}, {}, ver)


# ── symbols and the source oracle ───────────────────────────────────────────

BRIEF_NAMES = ["gdb.Value", "gdb.Value.cast", "gdb.lookup_type", "gdb.Breakpoint", "gdb.Breakpoint.stop",
               "gdb.Breakpoint.__init__", "gdb.events.stop", "gdb.events.exited", "gdb.printing.register_pretty_printer",
               "gdb.printing.PrettyPrinter", "gdb.types.get_basic_type", "gdb.types.has_field",
               "gdb.prompt.substitute_prompt", "gdb.TYPE_CODE_PTR", "gdb.BP_BREAKPOINT", "gdb.WP_READ",
               "gdb.FRAME_UNWIND_NO_REASON", "gdb.COMMAND_DATA", "gdb.PARAM_BOOLEAN", "gdb.SYMBOL_VAR_DOMAIN",
               "gdb.unwinder.Unwinder", "gdb.unwinder.register_unwinder", "gdb.xmethod.XMethodMatcher",
               "gdb.disassembler.Disassembler", "gdb.Frame", "gdb.Frame.read_var", "gdb.StopEvent",
               "gdb.InferiorThread", "gdb.Inferior.read_memory", "gdb.Objfile.pretty_printers", "gdb.execute",
               "gdb.parse_and_eval", "gdb.string_to_argv", "gdb.frame_filters", "gdb.events",
               "gdb.FinishBreakpoint.return_value", "gdb.LazyString", "gdb.Type.fields", "gdb.Symbol.value"]


class Symbols(unittest.TestCase):
    maxDiff = None
    @classmethod
    def setUpClass(cls):
        have_set()

    def test_brief_names(self):
        for ver in VERSIONS:
            names = {r[0] for r in symbols(ver)}
            self.assertEqual([n for n in BRIEF_NAMES if n not in names], [], ver)
        self.assertIn("gdb.Style", {r[0] for r in symbols(VERSIONS[0])})

    def test_kinds(self):
        for ver in VERSIONS:
            kinds = {r[1] for r in symbols(ver)}
            self.assertLessEqual(kinds, {"py:function", "py:method", "py:class", "py:attribute", "py:data",
                                         "py:module"})
            self.assertGreater(len(symbols(ver)), 600)

    def test_rows_land_on_their_line(self):
        bad = []
        for ver in VERSIONS:
            for name, kind, url, line in symbols(ver):
                lines = (page(url) or "").split("\n")
                if line < 1 or line > len(lines) or not lines[line - 1].strip():
                    bad.append((name, url, line, "blank/out of range"))
                    continue
                short = name.rsplit(".", 1)[-1]
                if line > 1 and short.lower() not in lines[line - 1].replace("\\", "").lower():
                    bad.append((name, line, lines[line - 1][:80]))
        self.assertEqual(bad, [])

    def test_definitions_are_rows(self):
        """Every definition heading of every page is a symbol row on that line."""
        bad = []
        for ver in VERSIONS:
            at = {(r[2], r[3]) for r in symbols(ver)}
            for r in index(ver):
                for i, l in enumerate((page(r[2]) or "").split("\n"), 1):
                    if re.match(r"^\s*#{2,6} (Function|Variable|class|Method on \S+|Instance Variable of \S+): `", l):
                        if (r[2], i) not in at:
                            bad.append((ver, r[2].rsplit("/", 1)[1], i, l.strip()[:80]))
        self.assertEqual(bad, [])

    def test_qualified_names(self):
        for ver in VERSIONS:
            for name, _k, _u, _l in symbols(ver):
                self.assertRegex(name, r"^(gdb(\.[A-Za-z_]\w*)*|(pretty_printer|FrameFilter|type_printer|"
                                       r"type_recognizer)\.\w+)$", name)


def oracle_or_skip(ver):
    tree = os.path.join(DB.REPOS, "gdb-src-" + ver)
    if not os.path.isdir(os.path.join(tree, "gdb", "python")):
        raise unittest.SkipTest("no source checkout of gdb-%s-release" % ver)
    return GI.oracle(ver)


class Oracle(unittest.TestCase):
    maxDiff = None
    def setUp(self):
        have_set()

    def test_documented_names_are_symbols(self):
        """A name of the release's source that the manual writes in a
        definition or a table term (its own spelling: Value.cast,
        events.stop, gdb.TYPE_CODE_PTR) is a row of symbols.tsv."""
        for ver in VERSIONS:
            names = oracle_or_skip(ver)
            syms = {r[0] for r in symbols(ver)}
            heads = set()
            for r in index(ver):
                for l in (page(r[2]) or "").split("\n"):
                    m = re.match(r"^\s*#{2,6} [^`]*`([^`]+)`", l) or re.match(r"^\s*- \*\*`([^`]+)`\*\*\s*$", l)
                    if m:
                        nm = re.match(r"[\w.]+", m.group(1))
                        if nm:
                            heads.add(nm.group(0))
            missing = []
            for n in names:
                if not GI.is_api(n) or n in syms:
                    continue
                parts = n.split(".")
                written = {n, ".".join(parts[1:]), ".".join(parts[-2:])}
                if len(parts) == 3 and parts[1] in ("printing", "types", "prompt", "ptwrite"):
                    written.add(parts[-1])
                if written & heads:
                    missing.append(n)
            self.assertEqual(missing, [], ver)

    def test_coverage_floor(self):
        """Most of the API the source exposes is documented and indexed."""
        for ver in VERSIONS:
            names = oracle_or_skip(ver)
            api = [n for n in names if GI.is_api(n)]
            syms = {r[0] for r in symbols(ver)}
            self.assertGreater(sum(1 for n in api if n in syms) / len(api), 0.80, ver)

    def test_oracle_matches_installed_gdb(self):
        """The source oracle of the installed gdb's release lists what that
        gdb's Python layer really has (dir() of each API module and class)."""
        try:
            out = subprocess.run(["gdb", "--version"], stdout=subprocess.PIPE, text=True).stdout
        except OSError:
            self.skipTest("no gdb")
        inst = re.search(r"(\d+\.\d+)", out.split("\n")[0]).group(1)
        if inst not in VERSIONS:
            self.skipTest("no set for the installed gdb")
        names = oracle_or_skip(inst)
        script = textwrap.dedent('''
            import gdb, importlib, inspect, types
            out = []
            for m in %r:
                try:
                    mod = importlib.import_module(m)
                except Exception:
                    continue
                for n in dir(mod):
                    if n.startswith("_"):
                        continue
                    o = getattr(mod, n)
                    if isinstance(o, types.ModuleType):
                        continue
                    om = getattr(o, "__module__", None) or ""
                    if om not in (m, "_gdb") and not om.startswith("_gdb") and not (inspect.isclass(o) and om == m):
                        if om and om != m:
                            continue
                    out.append(m + "." + n)
                    if inspect.isclass(o):
                        for a in vars(o):
                            if not a.startswith("_") or a in ("__init__", "__call__"):
                                out.append(m + "." + n + "." + a)
            print("\\n".join(out))
        ''') % (list(GI.API_MODULES) + ["gdb.events"],)
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh:
            fh.write(script)
        try:
            p = subprocess.run(["gdb", "-nx", "-batch", "-ex", "python exec(open(%r).read())" % fh.name],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        finally:
            os.remove(fh.name)
        rt = {l.strip() for l in p.stdout.split("\n") if l.strip().startswith("gdb")}
        self.assertGreater(len(rt), 500)
        missing = sorted(n for n in rt if n not in names)
        self.assertEqual(missing, [])


# ── the prefilter ───────────────────────────────────────────────────────────

class Prefilter(unittest.TestCase):
    def run_pf(self, html, url="https://sourceware.org/gdb/download/onlinedocs/gdb.html/X.html", ver=""):
        from bs4 import BeautifulSoup
        p = subprocess.run([sys.executable, os.path.join(TOOLS, "gdbpy_prefilter.py"), url, ver], input=html,
                           stdout=subprocess.PIPE, text=True, check=True)
        return BeautifulSoup(p.stdout, "lxml")

    def test_classify(self):
        c = GP.classify
        self.assertEqual(c("(gdb) python print(23)\n23\n"), "console")
        self.assertEqual(c("bar = some_val + 2\n"), "python")
        self.assertEqual(c("class SomeFrameDecorator()\n...\n"), "python")
        self.assertEqual(c("with gdb.with_parameter('language', 'pascal'):\n  ... language-specific operations\n"),
                         "python")
        self.assertEqual(c("int *foo;\n"), "c")
        self.assertEqual(c("int val = 10;\nint &ref = val;\n"), "cpp")
        self.assertEqual(c("class MyClass\n{\npublic:\n  int a;\n};\n"), "cpp")
        self.assertEqual(c("#0  0x004004e0 in bar () at inline.c:11\n"), "text")
        self.assertEqual(c('"frame: main, args: scalars"\n'), "text")
        self.assertEqual(c("call   0x401136 <foo>\n"), "text")
        self.assertEqual(c("#include <immintrin.h>\n\nvoid\nf (void)\n{\n}\n"), "c")
        self.assertEqual(c('print gdb.string_to_argv ("1 2")\n'), "python")

    def test_group_blocks_stay_separate(self):
        s = self.run_pf('<div class="smallexample"><pre class="smallexample">int a;\n</pre>'
                        '<pre class="smallexample">\n\n</pre><pre class="smallexample">int b;\n</pre></div>')
        pres = s.find_all("pre")
        self.assertEqual([p.get_text() for p in pres], ["int a;\n", "\n", "int b;\n"])
        self.assertEqual(pres[0].find("code")["class"], ["language-c"])

    def test_identifier_link_is_code(self):
        s = self.run_pf('<p>see <a href="#Command_002e_005f_005finit_005f_005f">Command.__init__</a> and '
                        '<a href="#x">Values From Inferior</a></p>')
        a = s.find_all("a")
        self.assertEqual(a[0].find("code").get_text(), "Command.__init__")
        self.assertIsNone(a[1].find("code"))

    def test_class_definition(self):
        s = self.run_pf('<dl><dt><a name="index-gdb_002eThread"></a>class: <strong>gdb.Thread</strong></dt>'
                        '<dd><p>x</p></dd></dl>')
        self.assertEqual(s.find("dl")["class"], ["def"])
        self.assertEqual(s.find("span", class_="category-def").get_text(), "class: ")

    def test_footnotes5(self):
        s = self.run_pf('<p>x<a name="DOCF18" href="#FOOT18"><sup>18</sup></a></p>'
                        '<div class="footnote"><h3><a name="FOOT18" href="#DOCF18">(18)</a></h3><p>n</p></div>')
        a = s.find("a", href="#FOOT18")
        self.assertEqual(a["class"], ["footnote"])
        self.assertEqual(a.get_text(), "(18)")
        self.assertIsNotNone(s.find(id="FOOT18"))

    def test_cplusplus(self):
        s = self.run_pf("<p>a C<tt>++</tt> program</p>")
        self.assertIn("a C++ program", s.get_text())

    def test_links_out_of_a_rendered_set(self):
        if len(VERSIONS) < 2:
            self.skipTest("one version")
        old = VERSIONS[-1]
        base = GI.base_url(old)
        if base.startswith(GP.PUBLISHED):
            self.skipTest("published")
        # a node of neither the Python set nor the release's whole manual (a
        # node the newer manual added) goes to the published manual; a node
        # of the release's manual (Breakpoints) stays a page of the library
        s = self.run_pf('<p><a href="Core-Files-In-Python.html#x">c</a> <a href="Breakpoints.html">b</a> '
                        '<a href="Values-From-Inferior.html">v</a></p>', base + "Basic-Python.html", old)
        hrefs = [a["href"] for a in s.find_all("a")]
        want_b = "Breakpoints.html" if os.path.exists(os.path.join(DOCS, "gdb-manual-" + old, "index.tsv")) \
            else GP.PUBLISHED + "Breakpoints.html"
        self.assertEqual(hrefs, [GP.PUBLISHED + "Core-Files-In-Python.html#x", want_b, "Values-From-Inferior.html"])


# ── the viewer ──────────────────────────────────────────────────────────────

LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local captured, cap_opts
fz.fzf_exec = function(entries, opts) captured, cap_opts = entries, opts end
local d = require("config.docs")
local out = {}
local function rows(e)
  if type(e) == "string" then return vim.fn.systemlist({ "sh", "-c", e }) end
  return e or {}
end
local function plain(r) return (r:gsub("\27%[[%d;]*m", "")) end
captured = nil
d.open()
out.root = vim.tbl_map(plain, rows(captured))
local root_act = cap_opts.actions["default"]
for _, r in ipairs(rows(captured)) do
  if plain(r):match("^GDB %(") then
    captured = nil
    root_act({ r })
    break
  end
end
out.gdb_menu = vim.tbl_map(plain, rows(captured))
local act = cap_opts.actions["default"]
captured = nil
act({ "Python API (gdb module)" })
out.versions = vim.tbl_map(plain, rows(captured))
out.versions_prompt = cap_opts.prompt
local vact = cap_opts.actions["default"]
captured = nil
vact({ out.versions[1] })
out.vmenu = vim.tbl_map(plain, rows(captured))
out.vmenu_prompt = cap_opts.prompt
local mact = cap_opts.actions["default"]
captured = nil
mact({ out.vmenu[1] })
out.chapters = vim.tbl_map(plain, rows(captured))
out.chapters_prompt = cap_opts.prompt
local cact = cap_opts.actions["default"]
captured = nil
cact({ "Python API" })
out.api_nodes = vim.tbl_map(plain, rows(captured))
-- :Docs gdb-python
captured = nil
vim.cmd("Docs gdb-python")
out.docs_key = vim.tbl_map(plain, rows(captured))
out.scope_gdbpy = d._set_scopes("gdb-python")
out.scope_gdb = d._set_scopes("gdb")
out.versions_fn = d._gdbpy.versions()
-- :DocsGrep gdb-python lookup_type
out.grep = {}
for _, q in ipairs({ "lookup_type", "register_pretty_printer", "events.stop", "TYPE_CODE_PTR" }) do
  local list = {}
  for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. d._grep_pipeline(q, d._set_scope("gdb-python")) })) do
    list[#list + 1] = plain(r)
  end
  out.grep[q] = list
end
-- :DocsSymbol gdb-python
captured = nil
pcall(d.symbols, "gdb-python")
out.symbols = vim.tbl_map(plain, rows(captured))
vim.fn.writefile({ vim.json.encode(out) }, arg[1])
''')


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        have_set()
        with tempfile.TemporaryDirectory() as tmp:
            script, res = os.path.join(tmp, "t.lua"), os.path.join(tmp, "res.json")
            with open(script, "w") as fh:
                fh.write(LUA)
            p = subprocess.run(["nvim", "--headless", "-l", script, res], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=900)
            if not os.path.exists(res):
                raise AssertionError("nvim run failed: %s %s" % (p.stdout[-800:], p.stderr[-800:]))
            with open(res) as fh:
                cls.r = json.load(fh)

    def test_gdb_menu_row(self):
        self.assertIn("Python API (gdb module)", self.r["gdb_menu"])
        # the PDF split was replaced by the per-node HTML manual (gdb-manual-<v>), as test_audit_gdb pins
        self.assertEqual(self.r["gdb_menu"][0], "User Manual (Debugging with GDB)")
        # one row per entry: the key is not a second root row
        self.assertFalse(any("GDB Python API" in r for r in self.r["root"]))

    def test_version_picker(self):
        vs = [re.match(r"\S+", r).group(0) for r in self.r["versions"]]
        self.assertEqual(vs, VERSIONS)
        self.assertIn("(newest release)", self.r["versions"][0])
        self.assertTrue(any("(installed gdb)" in r for r in self.r["versions"]))
        self.assertEqual(self.r["versions_fn"], VERSIONS)
        self.assertEqual(self.r["docs_key"], self.r["versions"])

    def test_version_menu(self):
        self.assertEqual(self.r["vmenu"], ["Browse nodes (chapter -> node)", "API index (every documented name)",
                                           "Search this version"])
        self.assertEqual(self.r["vmenu_prompt"], "GDB %s Python API> " % VERSIONS[0])
        self.assertEqual(self.r["chapters"], ["Extending GDB using Python", "Python Commands", "Python API",
                                              "Python Auto-loading", "Python modules"])
        self.assertEqual(self.r["api_nodes"][0], "Python API")
        self.assertIn("Values From Inferior", self.r["api_nodes"])
        self.assertEqual(len(self.r["api_nodes"]), sum(1 for r in index(VERSIONS[0]) if r[0] == "Python API"))

    def test_scopes(self):
        newest = os.path.join(DOCS, "gdb-python-" + VERSIONS[0])
        self.assertEqual(self.r["scope_gdbpy"], [newest])
        self.assertIn(newest, self.r["scope_gdb"])

    def test_grep(self):
        for q, rows in self.r["grep"].items():
            self.assertTrue(rows, q)

    def test_symbols(self):
        rows = self.r["symbols"]
        self.assertGreater(len(rows), 600)
        names = {r.split("\t")[0].strip() for r in rows}
        for n in ("gdb.Value.cast", "gdb.lookup_type", "gdb.Breakpoint.stop", "gdb.events.stop",
                  "gdb.printing.register_pretty_printer"):
            self.assertIn(n, names)


if __name__ == "__main__":
    unittest.main()
