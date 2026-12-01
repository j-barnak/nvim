"""Whole-set invariants for Ralf Brown's Interrupt List on ctyme.com
(rbil_prefilter.py): the 214 per-interrupt index pages of the set plus every
rb-NNNN.htm entry page that is in the HTML cache.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_rbil_build.py' -v

The recipe row is

    rbil  set  content  body  rbil,anc,abs,crawl=https://www.ctyme.com/intr/rb-  -  https://www.ctyme.com/intr/

The test builds with the same opts minus crawl= (the index pages link 7,970
distinct entry pages; nothing is fetched here) and converts the cached entry
pages one by one. Skipped when the index pages are not cached. The library is
never written.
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
sys.path.insert(0, util.TOOLS)
import rbil_prefilter  # noqa: E402

SITE = "https://www.ctyme.com/intr/"
ROW = dict(name="rbil", kind="set", mode="content", selector="body",
           copts="rbil,anc,abs", clopts="", source=SITE, prefix=SITE)
# fence_nolang: the register lists are plain text. escape: an index line
# "APL\*PLUS/PC - USED BY APL/GSS\*CGI" needs its escapes (the lines are one
# paragraph of hard breaks, so two '*' could pair up); checked separately.
LINT_ZERO = [k for k in docs_lint.KEYS if k not in (
    "fence_nolang", "bang_code", "small_file", "empty_file", "no_cached_page",
    "missing_image", "non_utf8", "escape")]
# The navigation table above and below the text, and the host's footer
# (after "Bottom Link Start").
CHROME = {"interrups", "categories", "contents", "shopping", "forum", "email",
          "index", "home", "rate", "my", "photo"}


def cached(url):
    key = docsbuild.sha(url.split("#")[0])
    return os.path.exists(os.path.join(docsbuild.HTMLCACHE, key[:2], key))


class RbilBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = [u for _t, u in docsbuild.set_urls("rbil")]
        if not cls.index or not all(cached(u) for u in cls.index):
            raise unittest.SkipTest("rbil index pages are not in the HTML cache")
        cls.out = tempfile.mkdtemp(prefix="rbil-build-")
        args = argparse.Namespace(out=cls.out, refresh=False, delay=0.5,
                                  dry_run=False, jobs=8)
        cls.ok = docsbuild.build_set("rbil", dict(ROW), args)
        links = set()
        for u in cls.index:
            links |= {m.lower() for m in re.findall(
                r"rb-\d+\w*\.htm", docsbuild.decode(docsbuild.fetch(u)[0]), re.I)}
        cls.links = links
        cls.entries = [SITE + l for l in sorted(links) if cached(SITE + l)]
        from bs4 import BeautifulSoup
        cls.pages = {}
        for u in cls.index + cls.entries:
            html = docsbuild.decode(docsbuild.fetch(u)[0])
            path = os.path.join(cls.out, docsbuild.sha(u) + ".txt")
            if u in cls.entries:
                md, anc = docsbuild.convert(html, "content", ["body"], u,
                                            ROW["copts"], "", path[:-4] + ".anc")
            else:
                with open(path, encoding="utf-8") as fh:
                    md = fh.read()
                anc = []
                if os.path.exists(path[:-4] + ".anc"):
                    with open(path[:-4] + ".anc", encoding="utf-8") as fh:
                        anc = [l.rstrip("\n").split("\t") for l in fh if "\t" in l]
            cls.pages[u] = (md, anc, html, BeautifulSoup(html, "lxml").body)
        cls.ids = {u: {i for i, _n in a} for u, (_m, a, _h, _b) in cls.pages.items()}

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "out", None):
            shutil.rmtree(cls.out, ignore_errors=True)

    def test_built(self):
        self.assertTrue(self.ok)
        self.assertEqual(214, len(self.index))
        self.assertEqual(7970, len(self.links))   # what a crawl would fetch

    def test_universal_and_lint(self):
        for u, (md, _a, _h, _b) in self.pages.items():
            self.assertEqual([], util.universal_problems(md)[:10], u)
            counts = docs_lint.lint_text(md, u)[0]
            self.assertEqual({}, {k: counts[k] for k in LINT_ZERO if counts.get(k)}, u)
            for l in util.prose_lines(md):
                rest = re.sub(r"\\\*", "", util.strip_code_spans(l[1]))
                self.assertNotRegex(rest, r"\\[_\[\]#<>|`]", (u, l))

    def test_chrome(self):
        for u, (md, _a, _h, _b) in self.pages.items():
            for s in ("Rate My Photo", "PayPal", "rbline", "Interrups", "[Prev]",
                      "lup.gif", "Shopping", "Bottom Link"):
                self.assertNotIn(s, md, u)

    def test_no_text_lost(self):
        for u, (md, _a, _h, body) in self.pages.items():
            a = [w.lower() for w in util.visible_words(str(body))]
            b = [w.lower() for w in util.markdown_words(md)]
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            bad = [" ".join(a[i1:i2]) for tag, i1, i2, _j1, _j2 in sm.get_opcodes()
                   if tag in ("delete", "replace") and set(a[i1:i2]) - CHROME]
            self.assertEqual([], bad[:10], u)

    def test_links_and_bold(self):
        """Every link of the text survives (entry links, "(see #01400)"
        table references - repeated under the listing that holds them - the
        See Also and Category links), written with the one site address."""
        for u, (md, _a, html, _b) in self.pages.items():
            cut = re.split(r"<!--\s*Bottom Link Start\s*-->", html, flags=re.I)[0]
            # the source's broken links (rbil__rb_0542, __rb_3571, rb-0874),
            # read as the prefilter reads them
            cut = rbil_prefilter.close_truncated_links(cut)
            texts = set()
            for m in re.finditer(r"<a\s[^>]*href=([^ >]+)[^>]*>(.*?)</a>", cut, re.I | re.S):
                href, text = m.group(1).strip("\"'"), " ".join(re.sub("<[^>]+>", "", m.group(2)).split())
                if not text or re.search(r"/intr/(int|cat|alpha)\.htm$|rbrown\.htm$", href) \
                        or text in ("Interrups", "Categories", "Contents"):
                    continue
                texts.add(text)
            got = {" ".join(re.sub(r"\*\*", "", t).split())
                   for t in re.findall(r"\[([^\]]+)\]\(https://www\.ctyme\.com/intr/", md)}
            self.assertEqual(set(), texts - got, u)
            self.assertNotRegex(md, r"\]\(https?://(?!www\.ctyme\.com/intr/)[^)]*ctyme", u)
            if "<b>" in cut.lower():
                self.assertIn("**", md, u)

    def test_anchors(self):
        for u, (md, anc, _h, _b) in self.pages.items():
            lines = md.split("\n")
            for i, n in anc:
                self.assertTrue(1 <= int(n) <= len(lines), (u, i, n))
            for m in re.finditer(r"\]\((" + re.escape(SITE) + r"[^)\s#]+)#([^)\s]+)\)", md):
                if m.group(1) in self.ids:
                    self.assertIn(unquote(m.group(2)), self.ids[m.group(1)], (u, m.group(0)))


if __name__ == "__main__":
    unittest.main()
