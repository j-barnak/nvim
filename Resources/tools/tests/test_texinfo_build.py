"""Whole-set invariants for the GNU Texinfo pages of glibc (texinfo_prefilter.py).

    python3 -m unittest discover -s Resources/tools/tests -p 'test_texinfo_build.py' -v

Builds all 775 pages of the set into a temporary directory from the HTML
cache, with the recipe row

    glibc  set  content  [class*=-level-extent]  texinfo,anc,abs  nbsp  https://sourceware.org/glibc/manual/latest/html_node/

and re-checks on every page what was verified by hand when the prefilter was
written. Nothing is fetched: the test is skipped when the cache does not hold
every page. The library (Resources/docs) is never written. Takes about a
minute (24 cores: 40 s).
"""
import argparse
import difflib
import os
import re
import shutil
import sys
import tempfile
import unittest
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402
import docsbuild  # noqa: E402
import docs_lint  # noqa: E402

BASE = "https://sourceware.org/glibc/manual/latest/html_node/"
ROW = dict(name="glibc", kind="set", mode="content",
           selector="[class*=-level-extent]", copts="texinfo,anc,abs",
           clopts="nbsp", source=BASE, prefix=BASE)
# docs_lint categories that must be zero on every page. fence_nolang is not
# among them: @example / @smallexample name no language.
LINT_ZERO = [k for k in docs_lint.KEYS if k not in (
    "fence_nolang", "bang_code", "small_file", "empty_file", "no_cached_page",
    "missing_image", "non_utf8", "long_table_row")]
# Genuine data tables (@multitable) with a cell over 200 characters.
LONG_ROWS_OK = {"NSS-Modules-Interface.html"}
CATEGORY = re.compile(r"^(?:—\s*)?[A-Z][A-Za-z]*(?: [A-Za-z]+){0,3}:\s")


def cached(url):
    key = docsbuild.sha(url.split("#")[0])
    return os.path.exists(os.path.join(docsbuild.HTMLCACHE, key[:2], key))


class TexinfoBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.urls = [u for _t, u in docsbuild.set_urls("glibc")]
        if not cls.urls or not all(cached(u) for u in cls.urls):
            raise unittest.SkipTest("glibc pages are not in the HTML cache")
        cls.out = tempfile.mkdtemp(prefix="texinfo-build-")
        args = argparse.Namespace(out=cls.out, refresh=False, delay=0.5,
                                  dry_run=False, jobs=max(2, (os.cpu_count() or 4) // 2))
        cls.ok = docsbuild.build_set("glibc", dict(ROW), args)
        from bs4 import BeautifulSoup
        cls.pages = {}
        for u in cls.urls:
            path = os.path.join(cls.out, docsbuild.sha(u) + ".txt")
            md = ""
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    md = fh.read()
            anc = []
            if os.path.exists(path[:-4] + ".anc"):
                with open(path[:-4] + ".anc", encoding="utf-8") as fh:
                    anc = [l.rstrip("\n").split("\t") for l in fh if "\t" in l]
            html = docsbuild.decode(docsbuild.fetch(u)[0])
            el = BeautifulSoup(html, "lxml").select_one("[class*=-level-extent]")
            cls.pages[u] = (md, anc, el)
        cls.ids = {u: {i for i, _n in a} for u, (_m, a, _e) in cls.pages.items()}

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "out", None):
            shutil.rmtree(cls.out, ignore_errors=True)

    def test_built(self):
        self.assertTrue(self.ok)
        self.assertEqual(775, len(self.urls))
        for u, (md, _a, el) in self.pages.items():
            self.assertIsNotNone(el, u)
            self.assertRegex(md, r"\A#{1,6} \S", u)

    def test_universal(self):
        for u, (md, _a, _e) in self.pages.items():
            self.assertEqual([], util.universal_problems(md)[:10], u)

    def test_lint(self):
        for u, (md, _a, _e) in self.pages.items():
            counts = docs_lint.lint_text(md, u)[0]
            bad = {k: counts[k] for k in LINT_ZERO if counts.get(k)}
            self.assertEqual({}, bad, u)

    def test_long_rows(self):
        for u, (md, _a, _e) in self.pages.items():
            if u.rsplit("/", 1)[1] in LONG_ROWS_OK:
                continue
            rows = [n for n, l in enumerate(md.split("\n"), 1)
                    if l.startswith("|") and len(l) > 200]
            self.assertEqual([], rows, u)

    def test_definitions(self):
        """Every dt.def-line is a heading holding 'Category: ' and the whole
        definition as one code span, with the dt's id recorded on it."""
        total = 0
        for u, (md, anc, el) in self.pages.items():
            lines = md.split("\n")
            heads = {l.lstrip(" >") for l in lines if l.lstrip(" >").startswith("#")}
            at = {i: int(n) for i, n in anc}
            for dt in el.select("dt.def-line"):
                total += 1
                for c in dt.select("a.copiable-link"):
                    c.decompose()
                cat = dt.select_one(".category-def")
                label = " ".join(cat.get_text().split()) if cat is not None else ""
                text = dt.get_text()
                if cat is not None:
                    text = text.replace(cat.get_text(), "", 1)
                text = " ".join(text.replace("\xa0", " ").split())
                want = [h for h in heads if h.endswith(" " + label + " `" + text + "`")
                        or h.endswith(" " + label + " `` " + text + " ``")]
                self.assertTrue(want, (u, label, text))
                if dt.get("id"):
                    n = at.get(dt["id"])
                    self.assertIsNotNone(n, (u, dt["id"]))
                    self.assertIn("`", lines[n - 1], (u, dt["id"]))
                    self.assertTrue(lines[n - 1].lstrip(" >").startswith("#"), (u, dt["id"]))
        self.assertGreater(total, 2600)

    def test_no_text_lost(self):
        """Only the nav panel, the permalink glyphs and the index tables'
        column captions go; joined code ("_Float<var>N</var>" ->
        `_FloatN`) is not a loss."""
        for u, (md, _a, el) in self.pages.items():
            for n in el.select("div.nav-panel, a.copiable-link"):
                n.decompose()
            a = [w.lower() for w in util.visible_words(str(el))]
            b = [w.lower() for w in util.markdown_words(md)]
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            bad = []
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag not in ("delete", "replace"):
                    continue
                src, out = " ".join(a[i1:i2]), " ".join(b[j1:j2])
                if src.replace(" ", "") in out.replace(" ", "") or src == "index entry section" \
                        or (out and out.replace(" ", "") in src.replace(" ", "")):
                    # joined code; the matcher pairs a run of _Float<var>N</var>x
                    # spans against a neighbouring one
                    continue
                bad.append((src, out))
            self.assertEqual([], bad[:10], u)

    def test_anchors(self):
        """Every in-page link resolves; every link to another page of the set
        that names a fragment names an id recorded there. Footnote links are
        GFM footnotes."""
        for u, (md, anc, el) in self.pages.items():
            lines = md.split("\n")
            for i, n in anc:
                self.assertTrue(1 <= int(n) <= len(lines), (u, i, n))
            for x in el.find_all("a", href=True):
                h = x["href"]
                if h.startswith("#") and len(h) > 1 and \
                        not re.fullmatch(r"#(FOOT|DOCF)\d+", h):
                    self.assertIn(unquote(h[1:]), self.ids[u], (u, h))
            for m in re.finditer(r"\]\((" + re.escape(BASE) + r"[^)\s#]+)#([^)\s]+)\)", md):
                if m.group(1) in self.ids:
                    self.assertIn(unquote(m.group(2)), self.ids[m.group(1)],
                                  (u, m.group(0)))

    def test_shapes(self):
        """The constructs of the spec, page-wide."""
        for u, (md, _a, _e) in self.pages.items():
            prose = [l for _n, l in util.prose_lines(md)]
            joined = "\n".join(util.strip_code_spans(l) for l in prose)
            self.assertNotIn("¶", md, u)
            self.assertNotRegex(joined, r"`[^`\s]`{2}[^`\s]", u)   # `a``b` glued spans
            self.assertNotRegex(md, r"(?m)^(\s*)- {2,}\S", u)        # "-  text"
            # Preliminary: | MT-Safe ... stays one paragraph (some notes open
            # with "| MT-Safe" and no label: still a paragraph, no table rule)
            lines = md.split("\n")
            for n, l in enumerate(lines[:-1]):
                if "MT-" in l and "| " in l:
                    self.assertNotRegex(lines[n + 1], r"^\|[-: |]+\|?$", (u, l[:80]))
                    self.assertFalse(lines[n + 1].startswith("|"), (u, l[:80]))

if __name__ == "__main__":
    unittest.main()
