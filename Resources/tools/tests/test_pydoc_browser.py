"""The :Docs Python package browser (:DocsPython, the root "pydoc" entry):
lua/config/docs/pydoc.lua over Resources/tools/pydoc_browse.py.

What it guards:
  * the inventory of each interpreter is exactly what importlib.metadata
    lists there (name and version, every copy), with the standard library;
  * listing distributions and modules imports none of them;
  * module pages render with full signatures as headings (one code span,
    ruling 12), field lists, doctests fenced as pycon, links to other
    modules (pydoc://), anchors and symbols: pwntools (pwnlib), LIEF,
    Capstone, Unicorn, angr (when installed in the interpreter given by
    PYDOC_TEST_PYTHON, default the round-3 scratch venv) and the stdlib;
  * the viewer: :DocsPython opens a page, gd follows a pydoc:// link to
    the other module at its anchor, the package menu has its actions and
    modules, the root entry lists the interpreters;
  * search: :DocsGrep pydoc and :DocsSymbol pydoc find the rendered names,
    the live :DocsSymbol (all) lists them as [pydoc] rows, the docs language
    server resolves a Python name to its page;
  * Browse source: the package's site-packages files, src-ty attached with
    the package's environment, ctags, gd through the server, ctrl-g bound.

Isolated: NVIM_DOCS_DATA, NVIM_DOCS_FROZEN and XDG_CACHE_HOME point into a
scratch directory, so the owner's library and caches are not touched.

Run:  python3 -m unittest Resources/tools/tests/test_pydoc_browser.py -v
"""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
TOOL = os.path.join(TOOLS, "pydoc_browse.py")
sys.path.insert(0, TOOLS)
import _oomguard  # noqa: E402,F401  (kill-first under OOM; temp dirs on disk, not the RAM-backed /tmp)
tempfile.tempdir = None  # (re-read TMPDIR as _oomguard set it)
CONFIG = os.path.dirname(os.path.dirname(TOOLS))

SCRATCH = os.environ.get("PYDOC_TEST_SCRATCH")
if not SCRATCH:
    SCRATCH = tempfile.mkdtemp(prefix="pydoc-browser-test-")
    atexit.register(shutil.rmtree, SCRATCH, True)
os.makedirs(SCRATCH, exist_ok=True)
DATA = os.path.join(SCRATCH, "data")
FROZEN = os.path.join(SCRATCH, "frozen")
CACHE = os.path.join(SCRATCH, "cache")
OUT = os.path.join(DATA, ".webcache", "local")
for _d in (DATA, FROZEN, CACHE, OUT):
    os.makedirs(_d, exist_ok=True)

SYSPY = shutil.which("python3")
# (a fixture venv on disk, never /tmp: pwntools, unicorn, angr ...)
_DEFAULT_VENV = os.path.expanduser("~/Scratch/docs/re2/venv/bin/python")
VENV = os.environ.get("PYDOC_TEST_PYTHON") or (_DEFAULT_VENV if os.path.exists(_DEFAULT_VENV) else None)

ENV = dict(os.environ, NVIM_DOCS_DATA=DATA, NVIM_DOCS_FROZEN=FROZEN, XDG_CACHE_HOME=CACHE)


def seed_cache(py="/usr/bin/python3"):
    """The scratch cache starts with the owner's index and name scan of the
    system python when they are there (the same machine, so their stamps
    hold): scanning its 24,000 modules again is minutes on a loaded box,
    and that path is exercised with the venvs anyway."""
    import hashlib
    import shutil as _sh
    real = os.path.join(os.path.expanduser("~"), ".cache", "nvim", "docs-pydoc")
    dst = os.path.join(CACHE, "nvim", "docs-pydoc")
    h = hashlib.sha256(py.encode()).hexdigest()[:16]
    os.makedirs(dst, exist_ok=True)
    for f in ("index-%s.json" % h, "names-%s.tsv" % h, "names-%s.tsv.stamp" % h):
        if os.path.exists(os.path.join(real, f)) and not os.path.exists(os.path.join(dst, f)):
            _sh.copy(os.path.join(real, f), os.path.join(dst, f))


def interpreters():
    """The system python3, the test venv, and any listed in
    PYDOC_TEST_PYTHONS (os.pathsep-separated): the runner checks the owner's
    venvs / conda environments this way."""
    out = [SYSPY]
    if VENV:
        out.append(VENV)
    for p in (os.environ.get("PYDOC_TEST_PYTHONS") or "").split(os.pathsep):
        if p and os.path.isfile(p) and p not in out:
            out.append(p)
    return out


def has_module(py, mod):
    r = subprocess.run([py, "-c", "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec(%r) else 1)" % mod],
                       capture_output=True, cwd="/")
    return r.returncode == 0


def index_of(py):
    r = subprocess.run([py, TOOL, "index"], capture_output=True, text=True, cwd="/", timeout=180)
    return json.loads(r.stdout)


_INDEX = {}


def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def index_file(py):
    if py not in _INDEX:
        f = os.path.join(SCRATCH, "index-%d.json" % len(_INDEX))
        with open(f, "w") as fh:
            json.dump(index_of(py), fh)
        _INDEX[py] = f
    return _INDEX[py]


_PAGES = {}


def render(py, mod):
    """-> (markdown, anchors {id: line}, symbol rows) of `mod`'s page."""
    if (py, mod) not in _PAGES:
        r = subprocess.run([sys.executable, TOOL, "render", "--python", py, "--index", index_file(py),
                            "--outdir", OUT, mod], capture_output=True, text=True, timeout=300)
        cf = r.stderr.strip().splitlines()[-1].split("\t")[0] if r.stderr.strip() else ""
        if not cf.endswith(".txt") or not os.path.exists(cf):
            raise AssertionError("render %s failed:\n%s" % (mod, r.stderr[-3000:]))
        with open(cf, encoding="utf-8") as fh:
            md = fh.read()
        anc = {}
        with open(cf[:-4] + ".anc", encoding="utf-8") as fh:
            for ln in fh:
                i, n = ln.rstrip("\n").rsplit("\t", 1)
                anc[i] = int(n)
        with open(cf[:-4] + ".sym", encoding="utf-8") as fh:
            syms = [ln.rstrip("\n").split("\t") for ln in fh if not ln.startswith("#") and ln.strip()]
        _PAGES[(py, mod)] = (md, anc, syms, cf)
    return _PAGES[(py, mod)]


# ── the inventory ──────────────────────────────────────────────────────────

class Inventory(unittest.TestCase):
    def test_inventory_equals_importlib_metadata(self):
        code = ("import importlib.metadata as m, json\n"
                "print(json.dumps(sorted([d.metadata['Name'], d.metadata['Version'] or d.version] "
                "for d in m.distributions() if d.metadata['Name'])))")
        for py in interpreters():
            with self.subTest(python=py):
                want = json.loads(subprocess.run([py, "-c", code], capture_output=True, text=True, cwd="/").stdout)
                idx = index_of(py)
                got = sorted([d["name"], d["version"]] for d in idx["dists"])
                self.assertEqual(got, want)
                self.assertTrue(idx["stdlib"], "no standard library modules")
                std = {m[0] for m in idx["stdlib"]}
                for m in ("os", "json", "asyncio", "asyncio.tasks", "collections", "email.mime.text"):
                    self.assertIn(m, std)
                self.assertFalse([m for m in std if ".test." in m or m.startswith("test.")], "test packages listed")

    def test_modules_of_a_distribution(self):
        if not (VENV and has_module(VENV, "pwnlib")):
            self.skipTest("pwntools not installed in the test interpreter")
        idx = load_json(index_file(VENV))
        pw = next(d for d in idx["dists"] if d["name"] == "pwntools")
        mods = {m[0] for m in pw["modules"]}
        for m in ("pwn", "pwnlib", "pwnlib.tubes", "pwnlib.tubes.tube", "pwnlib.elf.elf"):
            self.assertIn(m, mods)
        lief = next((d for d in idx["dists"] if d["name"] == "lief"), None)
        if lief:
            # modules that exist only inside the extension, from its stubs
            self.assertIn("lief.ELF", {m[0] for m in lief["modules"]})

    def test_listing_imports_nothing(self):
        # the index run inside the interpreter, with sys.modules compared
        # before and after: no distribution's module may have been imported
        code = r"""
import importlib.util, io, json, sys, contextlib
spec = importlib.util.spec_from_file_location("pydoc_browse_t", %r)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
before = set(sys.modules)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    mod.cmd_index()
idx = json.loads(buf.getvalue())
new = set(sys.modules) - before
tops = set()
for d in idx["dists"]:
    for m in d["modules"]:
        tops.add(m[0].split(".")[0])
std = set(getattr(sys, "stdlib_module_names", ()))
print(json.dumps({"new": sorted(new), "third_party": sorted(m for m in new if m.split(".")[0] in tops - std)}))
""" % TOOL
        for py in interpreters():
            with self.subTest(python=py):
                r = subprocess.run([py, "-c", code], capture_output=True, text=True, cwd="/", timeout=180)
                res = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual(res["third_party"], [], "listing imported: %s" % res["third_party"])
                for m in ("pwnlib", "angr", "lief", "capstone", "unicorn", "numpy"):
                    self.assertNotIn(m, res["new"])


class NamesAst(unittest.TestCase):
    """The name index's source scan: every __all__ name is a row, also one
    bound at run time (globals().update) or imported from elsewhere."""

    def test_all_names(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("pydoc_browse_n", TOOL)
        pb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pb)
        d = tempfile.mkdtemp(prefix="pydoc-names-")
        self.addCleanup(shutil.rmtree, d, True)
        f = os.path.join(d, "mod.py")
        with open(f, "w") as fh:
            fh.write("from other.lexers import Lexer3\nfrom typing import List\n"
                     "__all__ = ['JANUARY', 'Lexer3', 'f']\n"
                     "globals().update({'JANUARY': 1})\ndef f(): pass\n")
        rows = {r[0]: r for r in pb._ast_names(("mod", f))}
        self.assertEqual(rows["mod.JANUARY"][1], "py:data")
        self.assertEqual(rows["mod.Lexer3"][1:], ("py:alias!", "other.lexers.Lexer3"))
        self.assertEqual(rows["mod.List"][1], "py:alias")  # (not listed: kept only within its distribution)
        self.assertEqual(rows["mod.f"][1], "py:function")


class PageNames(unittest.TestCase):
    """Every name the name index lists is on its page: a public name __all__
    leaves out, and a name bound by assignment to another module's function."""

    def test_unlisted_and_assigned(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("pydoc_browse_p", TOOL)
        pb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pb)
        d = tempfile.mkdtemp(prefix="pydoc-page-")
        self.addCleanup(shutil.rmtree, d, True)
        f = os.path.join(d, "pgmod.py")
        with open(f, "w") as fh:
            fh.write("import json\n__all__ = ['f']\ndef f(): pass\nendpats = {}\n"
                     "handler = json.JSONDecoder.decode\nfrom json import dumps\n")
        sp = importlib.util.spec_from_file_location("pgmod", f)
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        r = pb._introspect(m, "pgmod", ("json",))
        data = {v["name"]: v for v in r["data"]}
        self.assertIn("endpats", data)
        self.assertIn("Alias of", data["handler"]["doc"])
        self.assertNotIn("dumps", data)  # (an import stays an imported name)
        self.assertEqual([x["name"] for x in r["functions"]], ["f"])


class PlainBullets(unittest.TestCase):
    """A plain docstring's "* item" lines are a list, not escaped stars."""

    def test_bullets(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("pydoc_browse_b", TOOL)
        pb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pb)
        rst = pb.prepare_doc("Convert it.\n\nOn Unix:\n* If A(s) is true, return B(s).\n"
                             "* Otherwise, raise a ValueError\n  when it fails.\n\nDone.")
        self.assertIn("On Unix:\n\n- If A(s) is true, return B(s).\n- Otherwise, raise a ValueError when it fails.", rst)
        self.assertNotIn("\\*", rst)


class EscapeTidy(unittest.TestCase):
    """Prose shows no Markdown escapes: placeholders as code, brackets plain,
    a stray backtick dropped, a star banner a rule, an address's "$" as is,
    dunder names and small formulas not escaped."""

    def test_tidy(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("pydoc_browse_e", TOOL)
        pb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pb)
        t = pb._tidy_escapes
        self.assertEqual(t(r"(typ, \[data, …\]) = \<instance\>.lsub(x)"), "(typ, [data, …]) = `<instance>`.lsub(x)")
        self.assertEqual(t(r"\[1\]: https://x.org/a"), "`[1]`: https://x.org/a")
        self.assertEqual(t(r"([`d.d`](pydoc://d#d.d)\`) – end"), "([`d.d`](pydoc://d#d.d)) – end")
        self.assertEqual(t(r"from `.a` or \`.Figure\`: ok"), "from `.a` or `.Figure`: ok")
        self.assertEqual(t(r"\*\*\*\*\*\*"), "---")
        self.assertEqual(t(r"see http://x.com/msgReader\$1208"), "see http://x.com/msgReader$1208")
        self.assertEqual(t(r"| a \| b |"), r"| a \| b |")
        self.assertIn("``__name__``", pb.prepare_doc("used for setting __name__; otherwise not."))
        self.assertIn(":math:`O(|E|)`", pb.prepare_doc("Runtime is $O(|E|)$."))
        self.assertNotIn(":math:", pb.prepare_doc("It costs $5 (approx) or $10."))
        self.assertEqual(t(r"from https://d.org/x.html#object.\_\_hash\_\_ ok"), "from https://d.org/x.html#object.__hash__ ok")
        self.assertEqual(t(r'underscore ("\_") and a less-than ("\<"), a \<b\>'), 'underscore (`"_"`) and a less-than ("<"), a `<b>`')
        p = pb.prepare_doc
        self.assertIn(":math:`P`", p("given a period $P$, in $(-P/2, P/2]$"))
        self.assertIn(":math:`(-P/2, P/2]`", p("given a period $P$, in $(-P/2, P/2]$"))
        self.assertIn(".. deprecated:: 0.3.2", p(".. version-deprecated:: 0.3.2\n   Use :meth:`x`."))
        self.assertIn("`Google Cloud <https://c.g.com/x>`__", p("From [Google Cloud](https://c.g.com/x), :class:`dict`."))
        self.assertIn("`Google Cloud Platform <https://c.g.com/x>`__", p("With [Google Cloud\nPlatform](https://c.g.com/x), :class:`dict`."))
        self.assertIn(r":math:`a = \right|_{x}`", p(":math:`a =\n\\right|_{x}` and :class:`x`."))
        self.assertIn("* Key: Value as derived,\n  translated.", p("For :func:`x`.\n\n* Key: Value as derived,\ntranslated.\n\n* Value."))
        r = p("Do it.\n\nOther Parameters\n----------------\n**kwargs : :class:`Rectangle` properties\n\nProperties:\n    alpha: float\n    animated: bool\n    zorder: float\n")
        self.assertNotIn(":param Properties", r)
        r2 = p("Dot.\n\nParameters\n----------\naxes : int or (2,) array_like\n    * integer_like\n      If an int N.\n"
              "    * (2,) array_like\n      Or, a list of `a`.\n")
        self.assertIn(":param axes: \n    * integer_like", r2)
        self.assertIn("``animated``", r)


class PageInventory(unittest.TestCase):
    """Only the inventory's pages: a page of a place no interpreter lists (a
    test venv since removed) goes with its registry row; a row whose page is
    gone goes; identical installs share one page key (content id)."""

    def _pb(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("pydoc_browse_i", TOOL)
        pb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pb)
        return pb

    def test_prune_foreign_and_registry(self):
        pb = self._pb()
        d = tempfile.mkdtemp(prefix="pydoc-inv-")
        self.addCleanup(shutil.rmtree, d, True)
        rows = []
        for sha, key in (("a" * 64, "pydoc:greenlet@greenlet==3.5.6@eba9e95235@r3"),
                         ("b" * 64, "pydoc:json@Python==3.14.4@31f2aee4e7@r3"),
                         ("c" * 64, "pydoc:gone@x==1@31f2aee4e7@r3")):
            if sha[0] != "c":
                for ext in (".txt", ".anc", ".sym"):
                    open(os.path.join(d, sha + ext), "w").close()
            rows.append("%s\tmarkdown\tt\t%s\tpydoc\n" % (sha, key))
        rows.append("%s\tman\tls(1)\tman:1:ls\tman\n" % ("d" * 64))
        with open(os.path.join(d, "rendered.tsv"), "w") as fh:
            fh.writelines(rows)
        self.assertEqual(pb._prune_foreign(d, {"31f2aee4e7"}), 1)
        self.assertFalse(os.path.exists(os.path.join(d, "a" * 64 + ".txt")))
        with open(os.path.join(d, "rendered.tsv")) as fh:
            left = fh.read()
        self.assertIn("pydoc:json@", left)
        self.assertNotIn("greenlet", left)
        self.assertNotIn("pydoc:gone@", left)  # (its page was not on disk)
        self.assertIn("man:1:ls", left)  # (other sets untouched)

    def test_content_id(self):
        pb = self._pb()

        class D(object):
            def __init__(self, rec):
                self.rec = rec

            def read_text(self, name):
                return self.rec if name == "RECORD" else None
        a, b = pb._content_id(D("x.py,sha256=1,2\n")), pb._content_id(D("x.py,sha256=1,2\n"))
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("r") and len(a) == 10)
        self.assertNotEqual(a, pb._content_id(D("x.py,sha256=9,2\n")))
        self.assertIsNone(pb._content_id(D(None)))


class TempInterpreters(unittest.TestCase):
    """A test's interpreter (in a temporary directory) never joins the
    owner's inventory."""

    def test_is_temp(self):
        lua = ("local d = require('config.docs'); io.stdout:write(tostring(d._pydoc_is_temp('/tmp/v/bin/python')), ' ', "
               "tostring(d._pydoc_is_temp('/usr/bin/python3')), ' ', "
               "tostring(d._pydoc_is_temp(vim.fs.dirname(vim.fn.tempname()) .. '/v/bin/python')))")
        r = subprocess.run(["nvim", "--headless", "-u", "NONE", "--cmd", "set rtp^=" + CONFIG, "-c", "lua " + lua, "-c", "qa"],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual((r.stdout + r.stderr).strip().split()[-3:], ["true", "false", "true"], r.stderr[-500:])


class Coverage(unittest.TestCase):
    """Per interpreter (interpreters(): system, the test venv,
    PYDOC_TEST_PYTHONS): the name index has a row for every module of every
    distribution and the stdlib, and every public name of a sample of
    modules (ground truth by ast: __all__, else public top-level names, and
    public members of public classes; oracle/oracle_pydoc._truth_names)."""

    def test_every_interpreter(self):
        import random
        sys.path.insert(0, os.path.join(TOOLS, "oracle"))
        import oracle_pydoc as P
        for py in interpreters():
            with self.subTest(python=py):
                idxf = index_file(py)
                idx = load_json(idxf)
                raw = os.path.join(SCRATCH, "cov-%s.tsv" % abs(hash(py)))
                subprocess.run([py, TOOL, "names-scan", raw, "--jobs", "6"], capture_output=True, cwd="/", timeout=1800)
                out = os.path.join(SCRATCH, "cov-%s" % abs(hash(py)))
                os.makedirs(out, exist_ok=True)
                subprocess.run([sys.executable, TOOL, "names-build", "--outdir", out, "--pair", py, idxf, raw],
                               capture_output=True, timeout=1800, check=True)
                nd = os.path.join(out, "pydoc-names")
                with open(os.path.join(nd, "modules.tsv"), encoding="utf-8") as fh:
                    listed = {l.split("\t")[1] for l in fh}
                with open(os.path.join(nd, "symbols.tsv"), encoding="utf-8") as fh:
                    names = {l.split("\t", 1)[0] for l in fh}
                mods = {m[0]: m[1] for d in idx["dists"] for m in d["modules"]}
                mods.update({m[0]: m[1] for m in idx["stdlib"]})
                self.assertEqual(sorted(set(mods) - listed)[:20], [], "modules without a row")
                pub = sorted(m for m, p in mods.items() if p.endswith((".py", ".pyi"))
                             and not any(c.startswith("_") for c in m.split(".")))
                missed, total = [], 0
                for m in random.Random(11).sample(pub, min(300, len(pub))):
                    t = P._truth_names(mods[m], m)
                    for n in (t[0] if t else []):
                        total += 1
                        # (a submodule in __all__ is a module: a row of the module index)
                        if n not in names and not (n in mods and n in listed):
                            missed.append(n)
                sys.stderr.write("\n[pydoc coverage %s] %d modules; %d/%d public names of 300 modules\n"
                                 % (py, len(mods), total - len(missed), total))
                self.assertEqual(missed[:30], [], "%d of %d names not in the name index" % (len(missed), total))


# ── pages ──────────────────────────────────────────────────────────────────

# what the page build leaves when it goes wrong (a docstring's own stray
# ":param" in running text is the author's, shown as Sphinx shows it)
LEFTOVERS = ("PYDOCRAW", "PYDOCLNK", "sx-obj", ".. py:", "\ue000", "\ue001", "\ue002", "\ue003")


class Pages(unittest.TestCase):
    def check_page(self, md, anc, syms, heads):
        for bad in LEFTOVERS:
            at = md.find(bad)
            self.assertEqual(at, -1, "%r left on the page: ...%s..." % (bad, md[max(0, at - 300):at + 200]))
        lines = md.split("\n")
        for h in heads:
            hit = [i for i, l in enumerate(lines) if l.startswith("#") and h in l]
            self.assertTrue(hit, "no heading with %r" % h)
            l = lines[hit[0]]
            # the whole signature is ONE code span (ruling 12)
            self.assertRegex(l, r"^#{2,6} `[^`]+`$", l)
        # every symbol's line is a heading holding its last name
        for name, kind, _rel, ln in syms:
            ln = int(ln)
            self.assertTrue(lines[ln - 1].startswith("#"), (name, ln, lines[ln - 1]))
            self.assertIn(name.split(".")[-1], lines[ln - 1], (name, kind))
            self.assertEqual(anc.get(name, anc.get("module-" + name)), ln, name)

    def need(self, mod):
        py = VENV if VENV and has_module(VENV, mod.split(".")[0]) else (
            SYSPY if has_module(SYSPY, mod.split(".")[0]) else None)
        if not py:
            self.skipTest("%s is not installed" % mod)
        return py

    def test_pwnlib_tube(self):
        py = self.need("pwnlib")
        md, anc, syms, _ = render(py, "pwnlib.tubes.tube")
        self.check_page(md, anc, syms, [
            "### `class pwnlib.tubes.tube.tube(",
            "#### `recvuntil(delims, drop=False, timeout=",
            "#### `property newline`",
            "#### `abstractmethod recv_raw(numb)`",
        ])
        self.assertIn("``` pycon\n>>> t = tube()", md)
        self.assertIn("**Parameters:**\n\n- **delims** (bytes,tuple)", md)
        self.assertIn("**Raises:**", md)
        self.assertIn("**Returns:**", md)
        # bases and inherited members link to their own module's page
        self.assertIn("Bases: [`pwnlib.timeout.Timeout`](pydoc://pwnlib.timeout#pwnlib.timeout.Timeout)", md)
        self.assertRegex(md, r"\*Inherited from\* \[`pwnlib\.log\.Logger`\]\(pydoc://pwnlib\.log#pwnlib\.log\.Logger\): "
                             r"\[`\w+`\]\(pydoc://pwnlib\.log#pwnlib\.log\.Logger\.\w+\)")
        kinds = {s[0]: s[1] for s in syms}
        self.assertEqual(kinds.get("pwnlib.tubes.tube.tube"), "py:class")
        self.assertEqual(kinds.get("pwnlib.tubes.tube.tube.recvuntil"), "py:method")
        self.assertEqual(kinds.get("pwnlib.tubes.tube"), "py:module")

    def test_pwnlib_package_and_reexports(self):
        py = self.need("pwnlib")
        md, anc, syms, _ = render(py, "pwn")
        self.assertIn("## Submodules", md)
        self.assertIn("## Imported names", md)
        self.assertIn("[`pwnlib.tubes.remote.remote`](pydoc://pwnlib.tubes.remote#pwnlib.tubes.remote.remote)", md)

    def test_lief(self):
        py = self.need("lief")
        md, anc, syms, _ = render(py, "lief.ELF")
        self.check_page(md, anc, syms, ["### `class lief.ELF.Binary`", "### `class lief.ELF.Section"])
        # the binding's own module name (lief._lief.ELF) is shown as lief.ELF
        self.assertNotIn("lief._lief.ELF.", md)
        md, anc, syms, _ = render(py, "lief")
        self.assertIn("- [`lief.ELF`](pydoc://lief.ELF)", md)

    def test_capstone(self):
        py = self.need("capstone")
        md, anc, syms, _ = render(py, "capstone")
        self.check_page(md, anc, syms, ["### `class capstone.Cs(arch, mode)`"])
        self.assertIn("\n## Data\n", md)
        self.assertRegex(md, r"### `capstone\.CS_ARCH_X86 = \d+`")

    def test_unicorn(self):
        py = self.need("unicorn")
        mods = [m[0] for d in load_json(index_file(py))["dists"] if d["name"] == "unicorn" for m in d["modules"]]
        mod = "unicorn.unicorn_py3.unicorn" if "unicorn.unicorn_py3.unicorn" in mods else "unicorn.unicorn"
        md, anc, syms, _ = render(py, mod)
        self.check_page(md, anc, syms, ["`class %s.Uc(arch: int, mode: int" % mod,
                                        "#### `emu_start(begin: int, until: int, timeout: int = 0, count: int = 0) -> None`"])
        md, anc, syms, _ = render(py, "unicorn")
        self.assertIn("## Imported names", md)

    def test_angr(self):
        py = self.need("angr")
        md, anc, syms, _ = render(py, "angr.project")
        self.check_page(md, anc, syms, ["### `class angr.project.Project(thing,", "#### `hook(addr, hook=None"])
        self.assertIn("**Variables:**", md)
        self.assertIn("[`cle.Loader`](pydoc://cle#cle.Loader)", md)

    def test_stdlib(self):
        md, anc, syms, _ = render(SYSPY, "json")
        self.check_page(md, anc, syms, ["### `json.dumps(obj, *, skipkeys=False", "### `class json.JSONDecoder("])
        self.assertIn("``` pycon\n>>> import json", md)
        md, anc, syms, _ = render(SYSPY, "os")
        # a plain-text docstring is shown as written
        self.assertIn("```\nThis exports:\n  - all functions from posix or nt, e.g. unlink, stat, etc.", md)
        self.check_page(md, anc, syms, ["### `os.makedirs(name, mode=511, exist_ok=False)`"])
        md, anc, syms, _ = render(SYSPY, "asyncio.tasks")
        self.check_page(md, anc, syms, ["### `class asyncio.tasks.Task(", "### `async asyncio.tasks.sleep(delay, result=None)`"])

    def test_render_all_and_symbols(self):
        py = self.need("pefile")
        r = subprocess.run([sys.executable, TOOL, "render-all", "--python", py, "--index", index_file(py),
                            "--outdir", OUT, "--jobs", "2", "pefile"], capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        with open(os.path.join(OUT, "symbols.tsv")) as fh:
            names = {ln.split("\t")[0] for ln in fh}
        for n in ("pefile", "pefile.PE", "pefile.PE.parse_sections", "peutils"):
            self.assertIn(n, names)
        with open(os.path.join(OUT, "rendered.tsv")) as fh:
            keys = [ln.split("\t")[3] for ln in fh]
        self.assertTrue(any(k.startswith("pydoc:pefile@pefile==") for k in keys))


# ── the viewer, search, source (one nvim) ──────────────────────────────────

DRIVER = r"""
local OUT = {}
local function done()
  io.stdout:write("\nJSON:" .. vim.json.encode(OUT) .. "\n")
  vim.cmd("qa!")
end
local ok, err = xpcall(function()
local V = %(venv)s
vim.g.docs_python_interpreters = V and { V } or nil
local d = require("config.docs")
local PY = V or %(syspy)r
local function wait_open(f)
  d._pydoc_last = nil
  f()
  vim.wait(120000, function() return d._pydoc_last ~= nil end, 100)
  return d._pydoc_last
end
-- 1. :DocsPython <module> renders and opens the page
local last = wait_open(function() vim.cmd("DocsPython " .. (V and "pwnlib.tubes.tube" or "json")) end)
local buf = vim.api.nvim_get_current_buf()
local lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false)
OUT.open = { mod = last and last.mod, name = vim.api.nvim_buf_get_name(buf), ft = vim.bo[buf].filetype, first = lines[1],
  ms = last and last.ms }
-- 2. gd on a pydoc:// link: the other module, at its anchor
if V then
  for i, l in ipairs(lines) do
    if l:match("^Bases:") then vim.api.nvim_win_set_cursor(0, { i, 8 }) break end
  end
  local l2 = wait_open(function() vim.cmd("normal gd") end)
  OUT.gd = { mod = l2 and l2.mod, line = vim.api.nvim_get_current_line() }
  -- and back on the cached page: no render
  local t0 = vim.uv.now()
  local l3 = wait_open(function() vim.cmd("DocsPython pwnlib.tubes.tube") end)
  OUT.reopen_ms = vim.uv.now() - t0
  -- gs: this module's file in the source explorer; ctrl-g back to the page
  vim.wait(500)
  OUT.gs_map = vim.fn.maparg("gs", "n", false, true).desc
  vim.cmd("normal gs")
  OUT.gs_file = vim.api.nvim_buf_get_name(0)
  local cg = vim.fn.maparg("<C-g>", "n", false, true)
  if cg.callback then cg.callback() end
  vim.wait(5000, function() return vim.api.nvim_buf_get_name(0):match("^docs://") ~= nil end, 50)
  OUT.gs_back = vim.api.nvim_buf_get_name(0)
end
-- 3. the package menu and the root entry (pickers captured, not shown)
local captured = {}
local saved = d._docs_fzf_exec
d._docs_fzf_exec = function(rows, opts) captured[#captured + 1] = { rows = rows, opts = opts } end
local idx = d._pydoc_index(PY)
local dist = idx.stdlib_dist
for _, x in ipairs(idx.dists) do if x.name == "pwntools" then dist = x end end
d._pydoc_package(PY, dist)
OUT.package_rows = vim.list_slice(captured[#captured].rows, 1, 400)
-- ("Online documentation" only once a probe found a site: an unknown
-- package is probed in the background; a known one lists it)
OUT.probing = d._pydoc_probing and d._pydoc_probing[dist.name .. "@" .. dist.version] or false
d._pydoc_probed(dist, "https://docs.example.org/")
d._pydoc_package(PY, dist)
OUT.package_rows2 = vim.list_slice(captured[#captured].rows, 1, 400)
d._pydoc_probed(dist, false)
d._pydoc_package(PY, dist)
OUT.package_rows3 = vim.list_slice(captured[#captured].rows, 1, 400)
vim.cmd("Docs pydoc")
OUT.root_rows = captured[#captured].rows
OUT.root_prompt = captured[#captured].opts.prompt
d._docs_fzf_exec = saved
-- 4. search: the on-the-fly index, :DocsSymbol pydoc, :DocsGrep pydoc, live symbols
d._fly_register("pydoc", d._pydoc_index_rows())
OUT.scopes = d._set_scopes("pydoc")
local srows = d._symbol_rows("pydoc")
OUT.sym = {}
for _, r in ipairs(srows) do
  local n = r:match("^[^\t]*")
  if n == "pwnlib.tubes.tube.tube.recvuntil" or n == "json.dumps" or n == "json.loads" then OUT.sym[n] = r end
end
OUT.grep_cmd = d._grep_pipeline(V and "recvuntil" or "skipkeys", d._set_scope("pydoc"), nil)
OUT.live_cmd = d._symbols_live_cmd()
-- 4b. the name index: every module's names before any is rendered
local t0 = vim.uv.now()
d._pydoc_names_refresh()
vim.wait(900000, function() return not d._pydoc_names_busy end, 500)
OUT.names_ms = vim.uv.now() - t0
OUT.names_index = d._pydoc_names_index()
OUT.live_cmd2 = d._symbols_live_cmd()
OUT.scoped_paths = d._fly_symbol_paths({ "fly:pydoc" })
OUT.scoped_cmd = d._symbols_live_cmd(OUT.scoped_paths, "pydoc")
-- the REAL commands (:DocsSymbol pydoc, :DocsGrep pydoc): the live command
-- each hands fzf, run by the test with fzf's quoting of the query
do
  local fzl = require("fzf-lua")
  local saved_live = fzl.fzf_live
  local cap = {}
  fzl.fzf_live = function(cmd) cap[#cap + 1] = type(cmd) == "string" and cmd or false end
  pcall(vim.cmd, "DocsSymbol pydoc")
  OUT.real_sym_cmd = cap[#cap]
  pcall(vim.cmd, "DocsGrep pydoc")
  OUT.real_grep_cmd = cap[#cap]
  fzl.fzf_live = saved_live
end
OUT.grep_names_cmd = d._grep_pipeline(V and "UC_ARCH_X86" or "skipkeys", d._set_scope("pydoc"), nil)
-- the module index: one row per page
local rows = d._fly_set_rows("pydoc")
local keys, asyncio = {}, 0
OUT.fly_dup = 0
for _, r in pairs(rows) do
  if keys[r.key] then OUT.fly_dup = OUT.fly_dup + 1 end
  keys[r.key] = true
  if r.label:match("^asyncio  ") then asyncio = asyncio + 1 end
  if r.label:match("^pwnlib%%.tubes%%.tube  ") then OUT.fly_tube = r.label end
end
OUT.fly_asyncio = asyncio
-- a name row opens its module's page at the name
if V then
  local n
  for _, ln in ipairs(vim.fn.readfile(d._pydoc_names_dir .. "/modules.tsv")) do
    local i, mod = ln:match("^(%%d+)\t([^\t]*)")
    if mod == "unicorn.unicorn_const" then n = i end
  end
  d._pydoc_last = nil
  d._fly_open({ key = "pydoc:@" .. tostring(n) .. "#unicorn.unicorn_const.UC_ARCH_X86", title = "", ft = "", cmd = "" })
  vim.wait(120000, function() return d._pydoc_last ~= nil end, 100)
  vim.wait(300)
  OUT.name_open = { mod = d._pydoc_last and d._pydoc_last.mod, line = vim.api.nvim_get_current_line() }
end
-- the interpreter picker reads summaries, not indexes
local cap = {}
local saved2 = d._docs_fzf_exec
d._docs_fzf_exec = function(r, o) cap[#cap + 1] = r end
OUT.summaries = {}
for _, p in ipairs(d._pydoc_pythons()) do OUT.summaries[p.exe] = d._pydoc_summary(p.exe) ~= nil end
d._pydoc_idx = {}
local t1 = vim.uv.now()
d._pydoc_browser()
OUT.picker_ms = vim.uv.now() - t1
d._docs_fzf_exec = saved2
-- 5. Browse source: the package's files, src-ty, ctags, gd, ctrl-g
if V then
  local fl = require("fzf-lua")
  local got
  local saved_files = fl.files
  fl.files = function(o) got = o end
  local tagfile = d._pydoc_source(idx, dist)
  fl.files = saved_files
  OUT.files = got and { cwd = got.cwd, cmd = got.cmd }
  vim.wait(120000, function() return vim.fn.filereadable(tagfile) == 1 end, 200)
  OUT.tags = vim.fn.getfsize(tagfile)
  local f = got.cwd .. "/pwnlib/tubes/process.py"
  vim.cmd.edit(f)
  local b = vim.api.nvim_get_current_buf()
  vim.wait(60000, function()
    local c = vim.lsp.get_clients({ bufnr = b, name = "src-ty" })[1]
    return c and c.initialized
  end, 200)
  local c = vim.lsp.get_clients({ bufnr = b, name = "src-ty" })[1]
  OUT.ty = c and { root = c.root_dir, env = c.config.cmd_env } or false
  OUT.buf_tags = vim.bo[b].tags
  OUT.readonly = vim.bo[b].readonly
  OUT.ctrl_g = vim.fn.maparg("<C-g>", "n", false, true).desc
  vim.api.nvim_win_set_cursor(0, { vim.fn.search("^class process(tube)", "w"), 15 })
  vim.cmd("normal gd")
  -- (the buffer's own name: a venv reached through a symlink opens under
  -- its resolved path, never equal to `f`)
  local fname = vim.api.nvim_buf_get_name(b)
  vim.wait(15000, function() return vim.api.nvim_buf_get_name(0) ~= fname end, 100)
  OUT.src_gd = { file = vim.api.nvim_buf_get_name(0), line = vim.api.nvim_get_current_line(), via = vim.b.src_gd_via }
  -- gr through the server
  vim.cmd("edit " .. vim.fn.fnameescape(f))
end
-- 6. the docs language server resolves a Python name to its page
local L = require("config.docs_ls")
vim.cmd("DocsLsp on")
vim.wait(5000, function() return L._building() end, 100)
vim.wait(600000, function() return not L._building() end, 200)
local res = L.resolve(V and "pwnlib.tubes.tube.tube.recvuntil" or "json.dumps", "python", 0, 3)
OUT.ls = {}
for i, r in ipairs(res) do OUT.ls[i] = { set = r.e.set, row = r.row:sub(1, 200) } end
vim.cmd("DocsLsp off")
end, debug.traceback)
if not ok then OUT.error = err end
done()
"""


def run_driver():
    seed_cache()
    script = os.path.join(SCRATCH, "driver.lua")
    with open(script, "w") as fh:
        fh.write(DRIVER % {"venv": json.dumps(VENV) if VENV else "nil", "syspy": SYSPY})
    p = subprocess.run(["nvim", "--headless", "-c", "luafile " + script], capture_output=True, text=True,
                       timeout=1500, cwd=SCRATCH, env=ENV)
    out = p.stdout + p.stderr
    i = out.rfind("JSON:")
    if i < 0:
        raise AssertionError("no result from nvim:\n" + out[-3000:])
    data = json.loads(out[i + 5:].splitlines()[0])
    if data.get("error"):
        raise AssertionError(data["error"])
    return data


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = run_driver()

    def test_open_page(self):
        o = self.d["open"]
        mod = "pwnlib.tubes.tube" if VENV else "json"
        self.assertEqual(o["mod"], mod)
        self.assertEqual(o["ft"], "markdown")
        self.assertEqual(o["first"], "# `%s`" % mod)
        self.assertIn("pydoc " + mod, o["name"])

    def test_gd_follows_module_link(self):
        if not VENV:
            self.skipTest("no test interpreter")
        self.assertEqual(self.d["gd"]["mod"], "pwnlib.timeout")
        self.assertTrue(self.d["gd"]["line"].startswith("### `class pwnlib.timeout.Timeout("), self.d["gd"]["line"])
        self.assertLess(self.d["reopen_ms"], 1500, "a cached page must open without rendering")

    def test_gs_opens_module_source(self):
        if not VENV:
            self.skipTest("no test interpreter")
        self.assertEqual(self.d["gs_map"], "Docs: this module's source")
        self.assertTrue(self.d["gs_file"].endswith("site-packages/pwnlib/tubes/tube.py"), self.d["gs_file"])
        self.assertIn("pydoc pwnlib.tubes.tube", self.d["gs_back"])

    def test_package_menu(self):
        rows = [r.split("\t")[0] for r in self.d["package_rows"]]
        self.assertTrue(rows[0].startswith("Browse source"), rows[:4])
        online = lambda rs: any(r.split("\t")[0].startswith("Online documentation") for r in rs)
        self.assertTrue(online(rows) or self.d["probing"], rows[:4])
        self.assertTrue(online(self.d["package_rows2"]), "a found site is listed")
        self.assertFalse(online(self.d["package_rows3"]), "a package with no site has no row")
        self.assertTrue(any(r.startswith("Render every module") for r in rows), rows[:4])
        if VENV:
            self.assertIn("pwnlib.tubes.tube", rows)
            self.assertIn("pwnlib  (package)", rows)

    def test_root_entry_lists_interpreters(self):
        rows = self.d["root_rows"]
        if VENV:
            self.assertEqual(self.d["root_prompt"], "Python interpreter> ")
            self.assertTrue(any(VENV.replace(os.path.expanduser("~"), "~") in r for r in rows), rows)
            self.assertTrue(any("(system," in r for r in rows), rows)
        else:
            self.assertTrue(rows[0].startswith("Python standard library"), rows[:2])

    def test_symbol_search(self):
        self.assertEqual(self.d["scopes"], ["fly:pydoc"])
        sym = self.d["sym"]
        names = ["pwnlib.tubes.tube.tube.recvuntil"] if VENV else ["json.dumps"]
        for n in names:
            self.assertIn(n, sym)
            self.assertIn("(py:", sym[n])
            self.assertIn("[pydoc] pydoc ", sym[n])

    def test_grep(self):
        r = subprocess.run(["sh", "-c", self.d["grep_cmd"]], capture_output=True, text=True, timeout=120, env=ENV)
        rows = [l.split("\t") for l in r.stdout.splitlines()]
        rows = [x for x in rows if len(x) > 1 and x[1] in "fwrmyuz"]
        self.assertTrue(rows, r.stdout[-1000:])
        first = re.sub(r"\x1b\[[0-9;]*m", "", rows[0][0])
        self.assertTrue(first.startswith("[pydoc] pydoc " + ("pwnlib.tubes.tube" if VENV else "json")), first)

    def test_name_index(self):
        self.assertTrue(self.d["names_index"], "no name index")
        self.assertEqual(self.d["fly_dup"], 0)
        self.assertEqual(self.d["fly_asyncio"], 1, "the stdlib shared by a venv and its base is listed once")
        if VENV:
            # (a pip-installed package is keyed by its content: one page for
            # every environment that has the same install, naming none)
            self.assertEqual(self.d["fly_tube"], "pwnlib.tubes.tube  (pwntools 4.15.1)")
        q = "hook_add" if VENV else "dumps"
        for cmd in (self.d["scoped_cmd"], self.d["live_cmd2"]):
            r = subprocess.run(["sh", "-c", cmd.replace("<query>", q)], capture_output=True, text=True,
                               timeout=120, env=ENV)
            hits = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in r.stdout.splitlines() if "[pydoc]" in l]
            self.assertTrue(hits, r.stdout[-800:])
            self.assertTrue(hits[0].split()[0].endswith("." + q), hits[0])
        if VENV:
            r = subprocess.run(["sh", "-c", self.d["grep_names_cmd"]], capture_output=True, text=True, timeout=120, env=ENV)
            rows = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in r.stdout.splitlines() if "UC_ARCH_X86" in l]
            self.assertTrue(rows, r.stdout[-800:])
            self.assertEqual(self.d["name_open"]["mod"], "unicorn.unicorn_const")
            self.assertIn("UC_ARCH_X86", self.d["name_open"]["line"])

    def test_name_index_reexports(self):
        """A package's re-exported names are names of their own, landing on
        the definition: requests.get, and through star-import chains pwn.process."""
        with open(self.d["names_index"], encoding="utf-8") as fh:
            rows = {l.split("\t")[0]: l.rstrip("\n").split("\t") for l in fh}
        self.assertTrue(rows.get("json.dumps"))
        if VENV:
            # (the fifth column: the place it lands on, on its own page)
            self.assertEqual(rows["pwn.process"][4], "pwnlib.tubes.process.process", rows.get("pwn.process"))
            self.assertEqual(rows["unicorn.UC_ARCH_X86"][4], "unicorn.unicorn_const.UC_ARCH_X86")

    def test_interpreter_picker_is_fast(self):
        self.assertLess(self.d["picker_ms"], 300, self.d.get("summaries"))

    def test_real_commands_find_unrendered_names(self):
        """:DocsSymbol pydoc and :DocsGrep pydoc, as the owner runs them, find
        a name of a module no one has opened (the name index), and a query
        of a lone quote or backslash ends in a message, never a traceback."""
        import shlex
        names = ["calendar.monthrange", "json.decoder.JSONDecoder"] + (["unicorn.UC_ARCH_X86"] if VENV else [])
        for which in ("real_sym_cmd", "real_grep_cmd"):
            cmd = self.d.get(which)
            self.assertTrue(cmd, which)
            for n in names:
                r = subprocess.run(["sh", "-c", cmd.replace("<query>", shlex.quote(n))], capture_output=True, text=True,
                                   timeout=120, env=ENV)
                rows = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in r.stdout.splitlines()]
                self.assertTrue(any(n in l and "\tz\t" in l or (n in l and "\tr\t" in l) for l in rows),
                                "%s %s: %s" % (which, n, r.stdout[-600:]))
            for q in ("\\", "'", '"', "a'b", "x\\y"):
                r = subprocess.run(["sh", "-c", cmd.replace("<query>", shlex.quote(q))], capture_output=True, text=True,
                                   timeout=120, env=ENV)
                self.assertNotIn("Traceback", r.stdout + r.stderr, "%s %r" % (which, q))
                self.assertEqual(r.returncode, 0, "%s %r: %s" % (which, q, r.stderr[-400:]))

    def test_live_symbols(self):
        q = "recvuntil" if VENV else "dumps"
        r = subprocess.run(["sh", "-c", self.d["live_cmd"].replace("<query>", q)], capture_output=True, text=True,
                           timeout=120, env=ENV)
        hits = [l for l in r.stdout.splitlines() if "[pydoc]" in l]
        self.assertTrue(hits, r.stdout[-1000:])
        self.assertIn("\tr\t", hits[0])

    def test_browse_source(self):
        if not VENV:
            self.skipTest("no test interpreter")
        f = self.d["files"]
        self.assertTrue(f["cwd"].endswith("site-packages"), f)
        self.assertIn("'pwn' 'pwnlib'", f["cmd"])
        self.assertGreater(self.d["tags"], 0)
        self.assertTrue(self.d["buf_tags"].endswith(".tags"))
        self.assertTrue(self.d["readonly"])
        self.assertEqual(self.d["ctrl_g"], "src: back to documentation")
        ty = self.d["ty"]
        if not shutil.which("ty"):
            self.skipTest("ty not installed")
        self.assertTrue(ty, "src-ty did not attach")
        self.assertEqual(ty["root"], f["cwd"])
        self.assertEqual(ty["env"]["VIRTUAL_ENV"], os.path.dirname(os.path.dirname(VENV)))
        g = self.d["src_gd"]
        self.assertTrue(g["file"].endswith("pwnlib/tubes/tube.py"), g)
        self.assertTrue(g["line"].startswith("class tube("), g)
        self.assertEqual(g["via"], "lsp")

    def test_docs_language_server(self):
        ls = self.d["ls"]
        self.assertTrue(ls, "nothing resolved")
        self.assertEqual(ls[0]["set"], "pydoc", ls)


# ── from inside a venv without the doc builders' libraries ────────────────

ENTRYDEMO = '''"""A demo package whose docstrings have line-oriented entries.

Attributes:

    eof_index     - index of EOF, or -1
    timeout_index - index of TIMEOUT, or -1

After a successful match the following attributes are available:

    start - index into the buffer, first byte of match
    end   - index into the buffer, first byte after match
"""


class Demo(object):
    """A searcher.

    Constants
    ---------
    DEVNULL: Special value that indicates that os.devnull should be used
    PIPE:    Special value that indicates a pipe should be created
    """

    def go(self, pattern, timeout=-1):
        """Wait for `pattern`.

        >>> Demo().go("x")
        'x'
        """
        return pattern
'''


ARTIFACTS = r'''"""Docstrings with every structure the sweep found going wrong.

A diagram:

    +------+     +------+
    | a    | =>  | b    |
    +------+     +------+

The module contains the following public classes:

    - Alpha -- The first class. As the
        example above shows, it does things.

    - Beta -- The second class, with a
        wrapped description.

See :class:`entrydemo.Demo`, :func:`nowhere.missing` and the |param| value.

.. note::
   A note.

.. deprecated:: 1.2
   Use something else.

======  =====
Name    Value
======  =====
a       1
b       2
======  =====

More at https://example.com/a_b_c/d_e.html for details.
"""

SENTINEL = object()

#: How many there are.
COUNT = 3


class Thing(object):
    """A thing.

    Attributes:
        size (int): Its size.
        name: Its name.
    """

    def run(self, cb=len, kind=dict, marker=SENTINEL, big=tuple(range(200))):
        """Run it.

        Args:
            cb (callable): The callback.
            kind: The kind, one of:

                - ``dict``
                - ``list``

        Returns:
            int: A number.

        Raises:
            ValueError: When it cannot.

        Example::

            t = Thing()
            t.run(cb=print)
            ...
        """

    @property
    def size(self):
        """The size."""
        return 1


def plain(x):
    """A plain-text docstring, as the C stdlib writes them.

    plain(x) -> str
    plain(x, y) -> str

    Constants
    ---------
    LOW   -- the low mark
    HIGH  -- the high mark

    Doubles a regex like \\d+ and keeps 'a\\nb' as written.
    """


def logs():
    """Doctests the sweep found broken.

    Examples:

        >>> with open("/dev/null") as fh:
        ...     x = 1
        [...] Received 0xb bytes:
            b'hooray_data'
        >>> x
        1

    Insertions::
        >>> t = 1

    The following examples provide common cases::

    >>> # same indent as the "::"
    >>> y = 2
    >>>

    Example (for a screen):
    >>> z = 3
    """


def more(**kwargs):
    """Structures the full sweep found going wrong.

    Keyword arguments:
    progress -- a progress object,
    rootdir  -- an alternative root directory. if that is given the system
    sources.list is not read,
    memonly  -- build the cache in memory only.

    call: more(x, y)         # two coordinates
    --or: more(x)            # keeping y as is

    A list of the child `.Artist`\\s of this `.Artist`.

    Example:
    -------
    ```
    >>> more()
    {}
    ```

    :param \\**kw: cache configuration arguments.

    Parameters
    ----------
    **kwargs : properties
        Define the line properties of the grid, e.g.::

            grid(color='r', linestyle='-')

    >>> more(x=1)  # doctest: +SKIP
    -----------------------------------------------------------------------
    Sub-process traceback:
    -----------------------------------------------------------------------
    TypeError
    """
    return kwargs


def texts():
    r"""Sympy-style text: TeX, literals closed wrongly, reST escapes.

    Return ``(R, self/R)`` where ``R``` is the GCD of ``self```.

    $$A - B = \{x \in A \mid x \notin B\}$$

    Calls x.evalf(n, \*\*options). If :math:`|Z| > p` then $x^2$ is used.
    """


def placeholders():
    """(typ, [data]) = <instance>.list(directory='x')

    Return a string giving the C type, a <ctype> object.

    [1]: https://example.org/tr35#ListPatterns
    """


def typos(end_date=None):
    """Jobs between two dates (mechanism name, :requires-ext:`rfc6680`).

    :param end_date: The end date to show jobs between (optional)
    :type  end_date: :class:`datetime.datetime``
    """


def kwprops(**kwargs):
    """Draw it.

    Parameters
    ----------
    **kwargs
        Other keyword arguments are passed on to the patch:

        Properties:
        agg_filter: a filter function, which takes a (m, n, 3) float array
        alpha: float or None
        antialiased or aa: bool or None
        color: `color`
    """


def roles(a):
    """Use the creation methods, e.g. from `.pyplot` or `.Figure`:
    `~.pyplot.subplots`, `~.pyplot.subplot_mosaic`.

    - A function with one of the following signatures::

        def transform(renderer) -> Bbox

      where *renderer* is a renderer.
    """


def notmarkdown():
    """Lines that look like Markdown and are not (pdb's, turtle.mode's).

    Usage
    =====

    # Print instance variables (usage "pi classInst")
    alias pi for k in %1.__dict__.keys(): print(k)

         Mode      Initial turtle heading
     ------------|-------------------------
      'standard'    to the right (east)
    """


class Original(object):
    """The class under its first name."""


Alias = Original


def sections():
    """A docstring with sections, their text indented under the title.

    Assembly
    --------

        To assemble code, invoke it.

            >>> 1 + 1
            2
    """


def arrows():
    """Call forms, one per line (ctypes.CDLL's).  Examples:

    <obj>.qsort -> callable object
    <obj>['qsort'] -> callable object
    """


def numpy_style(a, b=2):
    """Add two numbers.

    Parameters
    ----------
    a : int
        The first.
    b : int, optional
        The second.

    Returns
    -------
    int
        The sum.

    Examples
    --------
    >>> numpy_style(1)
    3
    """
    return a + b
'''


def lua_tools():
    """Every Resources/tools script the Lua side starts (as bare python3)."""
    import glob
    names = set()
    for f in glob.glob(os.path.join(CONFIG, "lua", "config", "**", "*.lua"), recursive=True):
        with open(f, encoding="utf-8") as fh:
            names.update(re.findall(r"([A-Za-z_0-9]+\.py)\b", fh.read()))
    return sorted(n for n in names if os.path.exists(os.path.join(TOOLS, n)))


class Venv(unittest.TestCase):
    """Neovim started inside a venv: `python3` on PATH is the venv's, which
    has none of bs4 / lxml / yaml. Every argv pydoc.lua builds must still
    work (the tools re-exec under a python that has them: _toolpy.py)."""

    @classmethod
    def setUpClass(cls):
        seed_cache()
        cls.venv = os.path.join(SCRATCH, "plainvenv")
        if not os.path.exists(os.path.join(cls.venv, "bin", "python3")):
            subprocess.run(["/usr/bin/python3", "-m", "venv", "--without-pip", cls.venv], check=True,
                           capture_output=True, timeout=120)
        cls.py = os.path.join(cls.venv, "bin", "python3")
        site = subprocess.run([cls.py, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                              capture_output=True, text=True, cwd="/").stdout.strip()
        pkg = os.path.join(site, "entrydemo")
        os.makedirs(pkg, exist_ok=True)
        with open(os.path.join(pkg, "__init__.py"), "w") as fh:
            fh.write(ENTRYDEMO)
        with open(os.path.join(pkg, "artifacts.py"), "w") as fh:
            fh.write(ARTIFACTS)
        di = os.path.join(site, "entrydemo-1.0.dist-info")
        os.makedirs(di, exist_ok=True)
        with open(os.path.join(di, "METADATA"), "w") as fh:
            fh.write("Metadata-Version: 2.1\nName: entrydemo\nVersion: 1.0\nSummary: demo\n")
        with open(os.path.join(di, "RECORD"), "w") as fh:
            fh.write("entrydemo/__init__.py,,\nentrydemo/artifacts.py,,\nentrydemo-1.0.dist-info/METADATA,,\n")
        cls.env = dict(ENV, PATH=os.path.join(cls.venv, "bin") + os.pathsep + os.environ.get("PATH", ""),
                       VIRTUAL_ENV=cls.venv)
        cls.env.pop("_DOCS_TOOLPY_REEXEC", None)
        cls.out = os.path.join(SCRATCH, "venv-out")
        os.makedirs(cls.out, exist_ok=True)
        cls.idx = os.path.join(SCRATCH, "venv-index.json")
        with open(cls.idx, "w") as fh:
            fh.write(subprocess.run([cls.py, TOOL, "index"], capture_output=True, text=True, cwd="/",
                                    env=cls.env).stdout)

    def test_venv_lacks_the_libraries(self):
        r = subprocess.run(["python3", "-c", "import sys, bs4; print(sys.prefix)"], capture_output=True, text=True,
                           env=self.env, cwd="/")
        self.assertNotEqual(r.returncode, 0, "the test venv must not have bs4 (it would hide the bug)")

    def run_argv(self, argv, shell=False):
        r = subprocess.run(argv, capture_output=True, text=True, env=self.env, cwd="/", timeout=600, shell=shell)
        self.assertNotIn("ModuleNotFoundError", r.stderr + r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def page_of(self, stderr):
        cf = stderr.strip().splitlines()[-1].split("\t")[0]
        with open(cf, encoding="utf-8") as fh:
            return fh.read()

    def test_render_argv(self):
        # pydoc.lua M._pydoc_render: { "python3", TOOL, "render", ... }
        r = self.run_argv(["python3", TOOL, "render", "--python", self.py, "--index", self.idx,
                           "--outdir", self.out, "entrydemo"])
        md = self.page_of(r.stderr)
        # one entry per line (never joined into one paragraph)
        self.assertIn("**Variables:**\n\n- **eof_index** – index of EOF, or -1\n- **timeout_index** –", md)
        self.assertIn("```\nstart - index into the buffer, first byte of match\nend   - index", md)
        self.assertIn("DEVNULL: Special value that indicates that os.devnull should be used\nPIPE:", md)
        self.assertIn("``` pycon\n>>> Demo().go(\"x\")\n'x'\n```", md)
        # a stdlib module through the venv
        r = self.run_argv(["python3", TOOL, "render", "--python", self.py, "--index", self.idx,
                           "--outdir", self.out, "json"])
        self.assertIn("### `json.dumps(", self.page_of(r.stderr))

    def test_artifact_classes(self):
        """Every artifact class the sweep detects (tests/pydoc_artifacts.py),
        on a module built to contain each docstring structure: none on the
        page, and each structure shown as written."""
        sys.path.insert(0, HERE)
        from pydoc_artifacts import artifacts
        jd = os.path.join(SCRATCH, "venv-json")
        os.makedirs(jd, exist_ok=True)
        env = dict(self.env, PYDOC_KEEP_JSON=jd)
        r = subprocess.run(["python3", TOOL, "render", "--python", self.py, "--index", self.idx, "--outdir", self.out,
                            "entrydemo.artifacts"], capture_output=True, text=True, env=env, cwd="/", timeout=600)
        md = self.page_of(r.stderr)
        with open(os.path.join(jd, "entrydemo.artifacts.json")) as fh:
            data = json.load(fh)
        found = artifacts(md, data, "entrydemo.artifacts")
        self.assertEqual(dict(found), {}, md[:3000])
        for want in (
            "```\n+------+     +------+\n| a    | =>  | b    |\n+------+     +------+\n```",  # a diagram, as drawn
            "- Alpha – The first class. As the example above shows, it does things.",  # wrapped items, not nested
            "[`entrydemo.Demo`](pydoc://entrydemo#entrydemo.Demo)",  # a role to another module: a link
            "`nowhere.missing()`",  # a role to nothing: code, no :func:
            "`param`",  # |param|: code
            "> [!NOTE]\nA note.".replace("\nA", "\n> A"),
            "> **Deprecated since version 1.2:**",
            "| Name | Value |",  # a simple table: a table
            "https://example.com/a_b_c/d_e.html",  # an address as written
            "### `entrydemo.artifacts.COUNT = 3`\n\nHow many there are.",  # #: doc comment
            "#### `run(cb=len, kind=dict, marker=<object object>, big=(0, 1, 2,",  # named defaults, long ones cut
            "**Raises:**\n\n- **ValueError** – When it cannot.",
            "```\nLOW   -- the low mark\nHIGH  -- the high mark\n```",  # plain entries kept
            "Doubles a regex like \\d+",
            "**Parameters:**\n\n- **a** (int) – The first.",  # NumPy
            "``` pycon\n>>> numpy_style(1)\n3\n```",
            "```\n<obj>.qsort -> callable object\n<obj>['qsort'] -> callable object\n```",
            "``` pycon\n>>> with open(\"/dev/null\") as fh:\n...     x = 1\n[...] Received 0xb bytes:\n    b'hooray_data'\n>>> x\n1\n```",
            "``` pycon\n>>> # same indent as the \"::\"\n>>> y = 2\n```",
            "Example (for a screen):\n\n``` pycon\n>>> z = 3\n```",
            "**Assembly**\n\nTo assemble code, invoke it.",  # a section's text under its title
            "Keyword arguments:\n\n```\nprogress -- a progress object,\nrootdir  -- an alternative root directory.",
            "```\ncall: more(x, y)         # two coordinates\n--or: more(x)            # keeping y as is\n```",
            "A list of the child `.Artist`s of this `.Artist`.",  # default role: code
            "``` pycon\n>>> more()\n{}\n```",  # a Markdown fence in a reST docstring
            "e.g.:\n\n  ``` python\n  grid(color='r', linestyle='-')\n  ```",  # a literal block in a field
            "-----------------------------------------------------------------------\nSub-process traceback:\n",
            "### `entrydemo.artifacts.Alias = Original`",  # a second name of a class: an alias line
        ):
            self.assertIn(want, md)
        self.assertNotIn("- - ", md)
        self.assertIn("**Usage**", md)
        self.assertIn("from `.pyplot` or `.Figure`:", md)
        # placeholders and brackets: literal, no backslash
        self.assertRegex(md, r"\(typ, \[data\]\) = `<instance>`?\.list\(directory='x'\)`?")
        self.assertNotIn("\\<", md)
        self.assertIn("a `<ctype>` object", md)
        self.assertIn("`[1]`: https://example.org/tr35#ListPatterns", md)
        # upstream typos: the author's text, readable
        self.assertIn("(mechanism name, `rfc6680`)", md)
        self.assertIn("([`datetime.datetime`](pydoc://datetime#datetime.datetime)) – The end date", md)
        self.assertIn("datetime.datetime", md)
        # "name: text" property lines: a table, one row each
        self.assertRegex(md, r"\|\s*Name\s*\|\s*Value\s*\|")
        self.assertRegex(md, r"\|\s*`agg_filter`\s*\|\s*a filter function")
        self.assertRegex(md, r"\|\s*`antialiased or aa`\s*\|\s*bool or None")
        self.assertIn("Return `(R, self/R)` where `R` is the GCD of `self`.", md)
        self.assertIn("$$\nA - B = \\{x \\in A \\mid x \\notin B\\}\n$$", md)
        self.assertIn("If $|Z| > p$ then $x^2$ is used.", md)
        self.assertIn("Calls x.evalf(n, **options).", md)
        self.assertNotRegex(md, r"(?m)^# Print")  # (a comment line is no heading)
        self.assertNotRegex(md, r"(?m)^## Constants")
        self.assertNotIn("(self", md)

    def test_fly_row_command(self):
        # pydoc.lua M._pydoc_fly_row: the shell command render_shell runs
        cmd = " ".join(["python3", TOOL, "render", "--python", self.py, "--index", self.idx, "--outdir", self.out,
                        "--stdout", "entrydemo"]) + " 2>/dev/null"
        r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, env=self.env, cwd="/", timeout=600)
        self.assertTrue(r.stdout.startswith("# `entrydemo`"), r.stdout[:300])

    def test_render_all_and_names(self):
        self.run_argv(["python3", TOOL, "render-all", "--python", self.py, "--index", self.idx, "--outdir", self.out,
                       "--jobs", "4", "entrydemo"])
        raw = os.path.join(SCRATCH, "venv-names.tsv")
        self.run_argv([self.py, TOOL, "names-scan", raw, "--jobs", "2"])
        self.run_argv(["python3", TOOL, "names-build", "--outdir", self.out, "--pair", self.py, self.idx, raw])
        with open(os.path.join(self.out, "pydoc-names", "symbols.tsv")) as fh:
            self.assertIn("entrydemo.Demo.go\tpy:method", fh.read())
        self.run_argv(["python3", TOOL, "prune", "--python", self.py, "--index", self.idx, "--outdir", self.out])

    def test_lua_started_tools_run_in_the_venv(self):
        """Every tool the Lua side starts as bare python3: it either needs only
        the standard library (and the tools beside it), or imports _toolpy
        first; and its syntax / APIs work on Python 3.8 (a venv may be old)."""
        import ast
        local = {f[:-3] for _d, _s, fs in os.walk(TOOLS) for f in fs if f.endswith(".py")}
        std = set(sys.stdlib_module_names)
        newer = [r"\.removeprefix\(", r"\.removesuffix\(", r"\bzip\([^)]*strict=", r"itertools\.pairwise",
                 r"\.bit_count\(", r"^import tomllib", r"^from tomllib", r"datetime\.UTC\b"]
        bad = []
        for name in lua_tools():
            src = open(os.path.join(TOOLS, name), encoding="utf-8").read()
            try:
                tree = ast.parse(src, feature_version=(3, 8))
            except SyntaxError as e:
                bad.append("%s: not Python 3.8 syntax: %s" % (name, e))
                tree = ast.parse(src)
            toolpy = any(isinstance(n, ast.Import) and any(a.name == "_toolpy" for a in n.names) for n in tree.body)
            for node in ast.walk(tree):
                mods = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                    [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module else [])
                for m in mods:
                    top = m.split(".")[0]
                    if top not in std and top not in local and top not in ("_toolpy",) and not toolpy:
                        bad.append("%s: imports %s without _toolpy" % (name, top))
            for rx in newer:
                if re.search(rx, src, re.M):
                    bad.append("%s: uses %s (newer than 3.8)" % (name, rx))
        self.assertEqual(bad, [])
        # and the re-exec itself, from the venv: webextract's clean pass (bs4)
        r = subprocess.run(["python3", os.path.join(TOOLS, "webextract.py"), "clean", "", ""], input="<p>a <b>b</b></p>",
                           capture_output=True, text=True, env=self.env, cwd="/", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertIn("<b>b</b>", r.stdout)  # (it refuses to run at all without lxml)

    def test_lua_path_headless(self):
        """The viewer itself, started inside the venv: :DocsPython renders a
        venv-only module and the docs language server resolves its name."""
        lua = r'''
local OUT = {}
local ok, err = xpcall(function()
  local d = require("config.docs")
  OUT.pythons = vim.tbl_map(function(p) return p.label .. "=" .. p.exe end, d._pydoc_pythons())
  d._pydoc_last = nil
  -- (the active venv comes first; "entrydemo" is also a distribution's
  -- name, which :DocsPython opens as its package menu)
  d._pydoc_open(d._pydoc_pythons()[1].exe, "entrydemo")
  vim.wait(120000, function() return d._pydoc_last ~= nil end, 100)
  OUT.first = vim.api.nvim_buf_get_lines(0, 0, 1, false)[1]
  OUT.text = table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), "\n")
  d._pydoc_names_refresh()
  vim.wait(900000, function() return not d._pydoc_names_busy end, 500)
  local L = require("config.docs_ls")
  vim.cmd("DocsLsp on")
  vim.wait(5000, function() return L._building() end, 100)
  vim.wait(900000, function() return not L._building() end, 200)
  local res = L.resolve("entrydemo.Demo.go", "python", 0, 3)
  OUT.ls = res[1] and res[1].e.set or false
  vim.cmd("DocsLsp off")
end, debug.traceback)
if not ok then OUT.error = err end
io.stdout:write("\nJSON:" .. vim.json.encode(OUT) .. "\n")
vim.cmd("qa!")
'''
        script = os.path.join(SCRATCH, "venv_driver.lua")
        with open(script, "w") as fh:
            fh.write(lua)
        p = subprocess.run(["nvim", "--headless", "-c", "luafile " + script], capture_output=True, text=True,
                           timeout=2700, cwd=SCRATCH, env=self.env)
        out = p.stdout + p.stderr
        d = json.loads(out[out.rfind("JSON:") + 5:].splitlines()[0])
        self.assertFalse(d.get("error"), d.get("error"))
        self.assertTrue(any(x.startswith("venv=" + self.venv) for x in d["pythons"]), d["pythons"])
        self.assertTrue(any(x.startswith("system=/usr/bin/python3") for x in d["pythons"]), d["pythons"])
        self.assertEqual(d["first"], "# `entrydemo`")
        self.assertIn("- **eof_index** – index of EOF, or -1", d["text"])
        self.assertNotIn("ModuleNotFoundError", d["text"])
        self.assertEqual(d["ls"], "pydoc")


if __name__ == "__main__":
    unittest.main()
