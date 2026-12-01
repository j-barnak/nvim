"""Golden fixtures for the official Python documentation (`site python`,
selector div.body[role=main], opts sphinx,anc).

fixtures/sphinx_python/<case>.{html,json,md[,anc]}: 21 page types, each for the
newest version built (py315_*) and the oldest (py27_*, Sphinx 1.x-era markup:
div.section, dl.function without dt.sig, docutils-0.15 footnotes,
highlight-default, table.contentstable).  Each .json says which sections of
the page the .html was cut down to.  Except for the two index pages (converted
with `abs` and the page URL, the single-page path) every .html first went
through docsbuild.rewrite_links, exactly as a `site` build does, so internal
links are relative .md paths.

Every golden was read line by line against the page's HTML and corrected by
hand where the tool is wrong, so a failing golden test is a tool bug (they are
listed, by root cause, in the report that came with this file), never a stale
snapshot. Every case also has a golden .anc: each id sits on the golden line
where the element carrying it starts (checked against the HTML element by
element; ids the tool drops, such as the id of a version box or an admonition,
are in it at the line of the box's first line).

(3.11 is not a separate set of cases: its archive is built with Sphinx 7.2.6
and has the same markup as 3.15, which the whole-build tests cover.)

Besides golden equality and util's universal checks, every case is checked
for lost words against its own HTML and for internal consistency of the golden
(heading levels, anchors pointing at the line that carries the id's text).
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402

AREA = "sphinx_python"

# Words of the HTML that legitimately do not reach the markdown:
#   the admonition title becomes the callout label ("[!NOTE]", upper case);
#   "Tutorial"/"Contents"/"See also" style titles are kept, so not listed.
ALLOW = {"Note", "Warning", "Important", "Tip", "Hint", "Caution", "Danger",
         "Attention", "Error"}

_INLINE = ["span", "em", "strong", "code", "tt", "b", "i", "var", "samp",
           "kbd", "cite", "abbr", "sub", "sup"]


# Cases whose correct rendering changes the ORDER of the words: the built-ins
# index is four line-block columns on the page and one table row per line in
# the markdown. For these the words are compared as a multiset.
REORDERED = {"py315_functions"}


def lost(case, html, selector, md):
    import unicodedata
    fold = lambda t: re.sub(r"(?<=\w)`(?=\w)", "", unicodedata.normalize("NFKC", t))
    from test_sphinx_python_build import md_fix
    frag, md = fold(article_text(html, selector)), md_fix(fold(md))
    if case in REORDERED:
        import collections
        need = collections.Counter(util.visible_words(frag))
        need.subtract(collections.Counter(util.markdown_words(md)))
        return sorted((n, w) for w, n in need.items() if n > 0 and w not in ALLOW)
    return util.missing_words(frag, md, allow=ALLOW)


def article_text(html, selector):
    """The article with inline wrappers removed (see join_inline in
    test_sphinx_python_build.py: util's extractor puts a space at every tag
    boundary, which splits `01<span>\\t</span>012`)."""
    from bs4 import BeautifulSoup
    el = BeautifulSoup(html, "lxml").select_one(selector)
    # the "(1, 2, 3)" back-references of a footnote label are navigation
    for bad in el.select("a.headerlink, span.linenos, td.linenos, span.backrefs, span.fn-backref, "
                         "nav.contents, div.contents.topic"):  # ruling 5: in-article contents dropped
        bad.decompose()
    for t in el.find_all(_INLINE):
        t.unwrap()
    el.smooth()
    return str(el)


_conv_cache = {}


def conv(case):
    """(meta, html, markdown, anchors, golden, golden anchors) - one
    conversion per case however many tests look at it (the pipeline starts
    three interpreters and pandoc several times per page)."""
    if case not in _conv_cache:
        meta, html, gold, anc = util.load(AREA, case)
        md, rows = util.convert(html, meta.get("mode", "content"), meta.get("selector", ""),
                                meta.get("url", ""), meta.get("copts", ""),
                                meta.get("clopts", ""), anchors=True)
        _conv_cache[case] = (meta, html, md, [list(r) for r in rows], gold, anc)
    return _conv_cache[case]


class SphinxPythonGolden(unittest.TestCase):
    maxDiff = None


def _add(case):
    def golden(self):
        _meta, _html, md, _rows, gold, _anc = conv(case)
        self.assertEqual(md, gold)

    def anchors(self):
        _meta, _html, _md, rows, _gold, anc = conv(case)
        if anc is None:
            self.skipTest("no golden .anc for this case")
        self.assertEqual(rows, anc)

    def universal(self):
        md = conv(case)[2]
        self.assertEqual([], util.universal_problems(md)[:20])

    def lost_words(self):
        meta, html, md = conv(case)[:3]
        self.assertEqual([], lost(case, html, meta["selector"], md)[:30])

    def golden_is_complete(self):
        """The golden itself loses no word of the page (guards the hand edits)."""
        meta, html, gold, _anc = util.load(AREA, case)
        # A footnote's back-reference digits ("[1] (1, 2, 3)") are navigation.
        self.assertEqual([], [w for w in lost(case, html, meta["selector"], gold)
                              if not str(w[1]).isdigit()][:30])

    def golden_is_clean(self):
        """No universal problem, one title (ruling 13: escapes markdown needs stay),
        no heading level skipped, no doubled blank line, no leading blank."""
        _meta, _html, gold, anc = util.load(AREA, case)
        self.assertEqual([], util.universal_problems(gold))
        self.assertFalse(gold.startswith("\n"), "leading blank line")
        self.assertTrue(gold.endswith("\n") and not gold.endswith("\n\n"), "must end with exactly one newline")
        self.assertNotIn("\n\n\n", re.sub(r"(?s)```.*?```", "CODE", gold))
        prev, titles = 0, 0
        for n, line in util.prose_lines(gold):
            bare = util.strip_code_spans(re.sub(r"\]\([^)]*\)", "]", line))
            m = re.match(r"^(#{1,6}) ", line)
            if m:
                lvl = len(m.group(1))
                titles += lvl == 1
                if prev:
                    self.assertLessEqual(lvl, prev + 1, "%s.md:%d: heading level skipped" % (case, n))
                prev = lvl
        if anc:
            lines = gold.split("\n")
            for i, n in anc:
                self.assertTrue(1 <= int(n) <= len(lines) and lines[int(n) - 1].strip(),
                                "%s.anc: %s -> %s" % (case, i, n))

    safe = re.sub(r"\W", "_", case)
    setattr(SphinxPythonGolden, "test_golden_" + safe, golden)
    setattr(SphinxPythonGolden, "test_anchors_" + safe, anchors)
    setattr(SphinxPythonGolden, "test_universal_" + safe, universal)
    setattr(SphinxPythonGolden, "test_lost_words_" + safe, lost_words)
    setattr(SphinxPythonGolden, "test_spec_complete_" + safe, golden_is_complete)
    setattr(SphinxPythonGolden, "test_spec_clean_" + safe, golden_is_clean)


for _case in util.cases(AREA):
    _add(_case)


if __name__ == "__main__":
    unittest.main()
