"""Whole-set invariants for the HeVeA pages of herd7 (hevea_prefilter.py).

    python3 -m unittest discover -s Resources/tools/tests -p 'test_hevea_build.py' -v

Builds the three pages of the set (herd.html, litmus.html, gen.html) into a
temporary directory from the HTML cache, with the recommended recipe row

    herd7  set  content  body  hevea,anc,abs  -  http://diy.inria.fr/doc/

and re-checks on every page what was verified by hand when the prefilter was
written. Nothing is fetched: the test is skipped when the cache does not hold
the pages. The library (Resources/docs) is never written.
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

ROW = dict(name="herd7", kind="set", mode="content", selector="body",
           copts="hevea,anc,abs", clopts="", source="http://diy.inria.fr/doc/",
           prefix="http://diy.inria.fr/doc/")
CSS = "http://diy.inria.fr/doc/diy.css"
# docs_lint categories that must be zero on these pages. fence_nolang is not
# among them: every listing is a <pre class="verbatim"> (litmus tests, shell
# sessions, cat models) and the page names no language for any of them.
LINT_ZERO = docs_lint.MUST_BE_ZERO + [
    "escape", "permalink", "entity", "raw_html", "pandoc_attr", "rst_other",
    "indented_code", "long_table_row"]
# Words of the source that the markdown may lack, per page: (source words,
# markdown words) of a replaced run. Everything else must be the part's table
# of contents (the first run, ruling 5) or a sub/superscript digit.
JOINS = {
    # <span class=c008>herd7</span>standard: no space in the source either
    ("herd7 standard", "herd7standard"),
    # monospace span holding an italic span = one code span
    ("fence an", "fencean"),
    ("tag s", "tags"),
    # HeVeA's \\LaTeX logo, L<sup>A</sup>T<sub>E</sub>X
    ("l a t e x", "latex"),
}
SUBSUP = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
LETTERSUP = str.maketrans("finoprt", "ᶠⁱⁿᵒᵖʳᵗ")


def cached(url):
    key = docsbuild.sha(url.split("#")[0])
    return os.path.exists(os.path.join(docsbuild.HTMLCACHE, key[:2], key))


class HeveaBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.urls = [u for _t, u in docsbuild.set_urls("herd7")]
        if not cls.urls or not all(cached(u) for u in cls.urls):
            raise unittest.SkipTest("herd7 pages are not in the HTML cache")
        cls.out = tempfile.mkdtemp(prefix="hevea-build-")
        args = argparse.Namespace(out=cls.out, refresh=False, delay=0.5,
                                  dry_run=False, jobs=2)
        cls.ok = docsbuild.build_set("herd7", dict(ROW), args)
        cls.pages = {}
        from bs4 import BeautifulSoup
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
            cls.pages[u] = (md, anc, BeautifulSoup(html, "lxml").body)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "out", None):
            shutil.rmtree(cls.out, ignore_errors=True)

    def test_built(self):
        self.assertTrue(self.ok)
        self.assertEqual(3, len(self.urls))
        for u, (md, _a, _b) in self.pages.items():
            self.assertGreater(len(md.split("\n")), 1000, u)
            self.assertRegex(md, r"\A# Part [IVX]+ \S", u)

    def test_universal(self):
        for u, (md, _a, _b) in self.pages.items():
            self.assertEqual([], util.universal_problems(md)[:10], u)

    def test_lint(self):
        for u, (md, _a, _b) in self.pages.items():
            counts = docs_lint.lint_text(md, u)[0]
            bad = {k: counts[k] for k in LINT_ZERO if counts.get(k)}
            self.assertEqual({}, bad, u)

    def test_no_text_lost(self):
        for u, (md, _a, body) in self.pages.items():
            a = [w.lower() for w in util.visible_words(str(body))]
            b = [w.lower() for w in util.markdown_words(md)]
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            runs = [(i1, " ".join(a[i1:i2]), " ".join(b[j1:j2]))
                    for tag, i1, i2, j1, j2 in sm.get_opcodes()
                    if tag in ("delete", "replace")]
            self.assertTrue(runs, u)
            # the part's own table of contents, right after the title
            toc = body.find("h1").find_parent("table").find_next_sibling("ul")
            toc_words = " ".join(w.lower() for w in util.visible_words(str(toc)))
            first = runs.pop(0)
            self.assertLess(first[0], 12, u)
            self.assertEqual(toc_words, first[1], u)
            self.assertEqual("", first[2], u)
            bad = []
            for _i, src, out in runs:
                digits = src.replace(" ", "")
                if (src, out) in JOINS:
                    continue
                if out == src.translate(LETTERSUP):
                    continue   # →<sup>po</sup> written →ᵖᵒ (ruling 1)
                if digits.isdigit() and (out == src.translate(SUBSUP) or (
                        " " in src and out == src.split()[0]
                        + src.split()[1].translate(SUP))):
                    continue
                bad.append((src, out))
            self.assertEqual([], bad, u)

    def test_tables(self):
        for u, (md, _a, _b) in self.pages.items():
            long_rows = [n for n, l in enumerate(md.split("\n"), 1)
                         if l.startswith("|") and len(l) > 200]
            self.assertEqual([], long_rows, u)
            # no rule rows, no spacer columns left behind
            self.assertNotRegex(md, r"(?m)^\|(\s*\|)+\s*\n\|(?!-)", u)
            for glyph in "⎧⎨⎩⎫⎬⎭":
                self.assertNotIn(glyph, md, u)

    def test_chrome_and_notes(self):
        for u, (md, _a, body) in self.pages.items():
            for s in ("_motif", "[Previous]", "![Previous]", "^(", "> ---"):
                self.assertNotIn(s, md, u)
            # every footnote of the page is a [^n] definition, in order
            labels = [dt.get_text(strip=True) for dt in body.select("dl.thefootnotes > dt")]
            self.assertTrue(labels, u)
            self.assertEqual(labels, re.findall(r"(?m)^\[\^(\w+)\]: ", md), u)
            refs = [a.get_text(strip=True) for a in body.select("sup > a[href^='#note']")]
            self.assertEqual(refs, re.findall(r"\[\^(\w+)\](?!:)", md), u)

    def test_typography(self):
        """Every monospace span of the page (class resolved through diy.css)
        is a code span: its text sits inside backticks."""
        sys.path.insert(0, util.TOOLS)
        import hevea_prefilter as hp
        if not cached(CSS):
            self.skipTest("diy.css is not in the HTML cache")
        classes = {}
        hp.parse_css(docsbuild.decode(docsbuild.fetch(CSS)[0]), classes)
        mono = {c for c, p in classes.items() if p[0]}
        self.assertTrue({"c005", "c006", "c007"} <= mono)
        for u, (md, _a, body) in self.pages.items():
            spans = set(re.findall(r"`([^`\n]+)`", md))
            flat = {" ".join(s.split()) for s in spans}
            missing, total = [], 0
            for sp in body.find_all("span"):
                if not set(sp.get("class") or []) & mono or sp.find_parent("pre"):
                    continue
                if sp.find_parent("span", class_=list(mono)):
                    continue
                text = " ".join(sp.get_text().split())
                if not text or "`" in text:
                    continue
                total += 1
                if text not in flat and not any(text in f for f in flat):
                    missing.append(text)
            self.assertGreater(total, 300, u)
            self.assertEqual([], missing[:10], u)

    def test_anchors(self):
        for u, (md, anc, body) in self.pages.items():
            lines = md.split("\n")
            got = {i: int(n) for i, n in anc}
            self.assertTrue(got, u)
            for i, n in got.items():
                self.assertTrue(1 <= n <= len(lines), (u, i, n))
                el = body.find(id=i)
                if el is not None and re.fullmatch(r"h[1-6]", el.name):
                    self.assertTrue(lines[n - 1].startswith("#"), (u, i, lines[n - 1][:60]))
            # every in-page link resolves, footnote links apart (they are [^n])
            want = {unquote(a["href"][1:]) for a in body.find_all("a", href=True)
                    if a["href"].startswith("#")}
            want = {w for w in want if not re.fullmatch(r"(note|text)\d+", w)}
            self.assertEqual([], sorted(want - set(got)), u)


if __name__ == "__main__":
    unittest.main()
