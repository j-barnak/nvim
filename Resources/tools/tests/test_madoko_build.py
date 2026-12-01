"""Whole-set invariants for programming-z3 (Madoko, madoko_prefilter.py) built
as docsbuild builds it: the one page sliced into its 68 #fragment rows by the
`slice` opt BEFORE convert runs the prefilter on each slice.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_madoko_build.py' -v

Recommended recipe row (anc added so ids that are not index rows - figures,
tables, references - resolve):

    programming-z3  set  content  div.madoko  madoko,slice,anc,abs  -  https://theory.stanford.edu/~nikolaj/programmingz3.html

A slice holds no stylesheet and not the trailing <svg> of glyph definitions;
the prefilter needs neither (the TeX of a formula is the <desc> of its own
<svg>). These tests prove it on every slice. Nothing is fetched (skipped when
the page is not in the HTML cache); the library is never written.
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

PAGE = "https://theory.stanford.edu/~nikolaj/programmingz3.html"
ROW = dict(name="programming-z3", kind="set", mode="content", selector="div.madoko",
           copts="madoko,slice,anc,abs", clopts="", source=PAGE, prefix=PAGE)
# fence_nolang is checked separately: the page's only listings without a
# label webextract accepts are <pre class="language-smt"> (SMT-LIB 2), a name
# missing from webextract's _LANGS allow-list.
LINT_ZERO = [k for k in docs_lint.KEYS if k not in (
    "bang_code", "small_file", "empty_file", "no_cached_page", "missing_image",
    "non_utf8", "fence_nolang")]
# Words of a slice the markdown may lack: Madoko's mathpre wrapper macros
# (reduced to plain TeX), "Created with Madoko.net", and the accents Madoko
# writes as a combining sequence of spans ("Bj<span>ø</span>rner").
MACROS = {"mathid", "mdmathpre", "mdk", "mdmathindent", "begin", "end", "array",
          "created", "with", "madoko", "net"}


def cached(url):
    key = docsbuild.sha(url.split("#")[0])
    return os.path.exists(os.path.join(docsbuild.HTMLCACHE, key[:2], key))


class MadokoBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.urls = [u for _t, u in docsbuild.set_urls("programming-z3")]
        if not cls.urls or not cached(PAGE):
            raise unittest.SkipTest("programmingz3.html is not in the HTML cache")
        cls.out = tempfile.mkdtemp(prefix="madoko-build-")
        args = argparse.Namespace(out=cls.out, refresh=False, delay=0.5,
                                  dry_run=False, jobs=4)
        cls.ok = docsbuild.build_set("programming-z3", dict(ROW), args)
        from bs4 import BeautifulSoup
        html = docsbuild.decode(docsbuild.fetch(PAGE)[0])
        frags = [u.split("#")[1] for u in cls.urls]
        cls.pages = {}
        for u in cls.urls:
            path = os.path.join(cls.out, docsbuild.sha(u) + ".txt")
            md = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
            anc = []
            if os.path.exists(path[:-4] + ".anc"):
                with open(path[:-4] + ".anc", encoding="utf-8") as fh:
                    anc = [l.rstrip("\n").split("\t") for l in fh if "\t" in l]
            sl = docsbuild.slice_html(html, u.split("#")[1], "deep", frags)
            cls.pages[u] = (md, anc, BeautifulSoup(sl, "lxml").select_one("div.docs-slice"))
        cls.ids = set()
        for _u, (_m, anc, _s) in cls.pages.items():
            cls.ids |= {i for i, _n in anc}

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "out", None):
            shutil.rmtree(cls.out, ignore_errors=True)

    def test_built(self):
        self.assertTrue(self.ok)
        self.assertEqual(68, len(self.urls))
        for u, (md, _a, sl) in self.pages.items():
            self.assertIsNotNone(sl, u)
            self.assertRegex(md, r"\A# \S", u)   # the slice's heading is the h1

    def test_universal_and_lint(self):
        for u, (md, _a, _s) in self.pages.items():
            self.assertEqual([], util.universal_problems(md)[:10], u)
            counts = docs_lint.lint_text(md, u)[0]
            self.assertEqual({}, {k: counts[k] for k in LINT_ZERO if counts.get(k)}, u)
            for s in ("data:image", "base64", "<svg", "​", "Created with Madoko"):
                self.assertNotIn(s, md, u)

    def test_maths(self):
        """Every formula of a slice is restored from its <desc>: inline
        $tex$, display $$ blocks, LaTeX pictures as latex fences."""
        for u, (md, _a, sl) in self.pages.items():
            inline = display = pictures = 0
            for svg in sl.find_all("svg"):
                desc = svg.find("desc")
                if desc is None:
                    continue
                cls = svg.get("class") or []
                if svg.find_parent(["pre", "code"]) is not None:
                    continue
                if "math-inline" in cls:
                    inline += 1
                elif "snippet" in cls or not desc.get_text().lstrip().startswith("\\["):
                    pictures += 1
                else:
                    display += 1
            text = re.sub(r"(?ms)^``` ?latex\n.*?^```\n", "", md)
            self.assertEqual(pictures, len(re.findall(r"(?m)^``` ?latex$", md)), u)
            self.assertEqual(display, len(re.findall(r"(?m)^ *\$\$$", text)) // 2, u)
            got = len(re.findall(r"(?<![$\\])\$(?!\$)[^$\n]+?(?<!\\)\$(?!\$)", text))
            self.assertGreaterEqual(got, inline, u)

    def test_code(self):
        for u, (md, _a, sl) in self.pages.items():
            n = len(sl.select("pre.language-python"))
            self.assertEqual(n, len(re.findall(r"(?m)^ *``` ?python$", md)), u)
            pres = sl.find_all("pre")
            labelled = [p for p in pres if any(c.startswith("language-") and c != "language-smt"
                                               for c in p.get("class") or [])]
            fences = re.findall(r"(?m)^ *```( ?\S*)$", md)
            opening = fences[0::2]
            self.assertEqual(len(labelled), len([f for f in opening if f.strip()
                                                 and f.strip() != "latex"]), u)
            joined = "\n".join(util.strip_code_spans(l) for _n, l in util.prose_lines(md))
            self.assertNotRegex(joined, r"`[^`\s]+`{2}[^`\s]", u)   # split inline code
        # the page's own table of contents (nav.toc, before the first
        # section) is in no slice, and no slice opens with a list of links
        for u, (md, _a, sl) in self.pages.items():
            self.assertIsNone(sl.select_one("nav.toc"), u)
            self.assertNotRegex(md.split("\n\n", 2)[1] if md.count("\n\n") > 1 else "",
                                r"^- \[[\d.]+", u)

    def test_no_text_lost(self):
        for u, (md, _a, sl) in self.pages.items():
            for n in sl.select("nav.toc, div.logomadoko"):
                n.decompose()
            a = [w.lower() for w in util.visible_words(str(sl))]
            # in a listing "[else -> -10](x)" is code, not a link destination
            plain = re.sub(r"(?ms)^```.*?^```$", lambda m: m.group(0).replace("](", "] ("), md)
            b = [w.lower() for w in util.markdown_words(plain)]
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            bad = []
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag not in ("delete", "replace"):
                    continue
                src = a[i1:i2]
                out = " ".join(b[j1:j2])
                rest = [w for w in src if w not in MACROS and not w.isdigit()]
                if not rest or "".join(src) in out.replace(" ", "") or \
                        all(w in out for w in rest):
                    continue
                # a two-row table header merged by pandoc moves "description"
                if rest == ["description"]:
                    continue
                bad.append((" ".join(src), out))
            self.assertEqual([], bad[:10], u)

    def test_anchors(self):
        """Every link to an id of the page resolves, in the slice itself or
        (made absolute by the prefilter) in another slice."""
        for u, (md, anc, sl) in self.pages.items():
            lines = md.split("\n")
            for i, n in anc:
                self.assertTrue(1 <= int(n) <= len(lines), (u, i, n))
            for m in re.finditer(r"\]\((?:" + re.escape(PAGE) + r")?#([^)\s]+)\)", md):
                self.assertIn(unquote(m.group(1)), self.ids, (u, m.group(0)))


if __name__ == "__main__":
    unittest.main()
