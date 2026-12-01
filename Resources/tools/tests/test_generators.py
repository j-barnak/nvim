"""Documentation generators and themes other than python-docs and the kernel /
QEMU sites: Sphinx by theme and age, Sphinx domains and extensions, Doxygen,
rustdoc, mdBook, MkDocs-material, Docusaurus, GitBook, MediaWiki, GNU Texinfo,
man7, AsciiDoctor.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_generators*.py' -v

One fixture = fixtures/generators/<case>.{html,json,md[,anc]}. Besides the
harness keys the json may carry

    "chrome"  CSS selectors INSIDE the selected article whose text the
              converter is REQUIRED to drop (copy buttons, breadcrumbs, source
              links, ...); they are removed before the lost-words comparison
    "allow"   words that may legitimately be absent (each justified in "notes")
    "needs"   the opt that does not exist yet and that this golden specifies;
              such a case is expected to fail until the opt is written
    "source"  the generator / theme, used to group the report

Per case: golden equality, anchors (when a .anc exists), universal_problems,
no word of the article lost (in order), and - for Sphinx cases with anchors -
every section and object id resolves to a heading line.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402
import docsbuild  # noqa: E402

AREA = "generators"
# Words no page is required to keep: the default title of an admonition, which
# the `sphinx` opt replaces by the callout marker ("> [!NOTE]"). missing_words
# matches in order, so this excuses only a title that really was dropped.
# Every other exception is per case, in its json.
ALLOW = {"Note", "Tip", "Hint", "Important", "Warning", "Attention", "Caution",
         "Danger", "Error"}

_memo = {}


def run(case):
    if case not in _memo:
        _memo[case] = util.run_case(AREA, case)
    return _memo[case]


def article(html, meta):
    """The element the recipe's selector picks, parsed the way the tool does."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    sel = meta.get("selector", "")
    if meta.get("mode") == "mediawiki":
        return soup.select_one(sel or ".mw-parser-output") or \
            soup.select_one("#mw-content-text")
    for one in (sel.split(" || ") if sel else docsbuild.SPHINX_SELECTORS):
        el = soup.select_one(one)
        if el is not None:
            return el
    return soup.find("article")


def article_fragment(html, meta):
    el = article(html, meta)
    for sel in meta.get("chrome", []):
        for t in el.select(sel):
            t.decompose()
    return str(el)


class Generators(util.GoldenCase):
    AREA = AREA


Generators.generate()


def _add(case):
    safe = re.sub(r"\W", "_", case)

    def words(self):
        meta, md, _g, _a, _b = run(case)
        _m, html, _g2, _anc = util.load(AREA, case)
        lost = util.missing_words(article_fragment(html, meta), md,
                                  allow=ALLOW | set(meta.get("allow", [])))
        self.assertEqual([], lost[:40], "%d words lost" % len(lost))

    def anchors(self):
        meta, md, _g, rows, anc = run(case)
        if anc is None:
            self.skipTest("no .anc")
        _m, html, _g2, _anc = util.load(AREA, case)
        el = article(html, meta)
        got = {r[0]: int(r[1]) for r in rows}
        lines = md.split("\n")
        bad = []
        want = el.select("section[id], div.section[id], dt.sig[id], "
                         "h1[id], h2[id], h3[id], h4[id]")
        for t in want:
            i = t["id"]
            if i not in got:
                bad.append((i, "id not recorded"))
            elif not lines[got[i] - 1].lstrip("> ").startswith("#"):
                bad.append((i, "not on a heading: %r" % lines[got[i] - 1][:60]))
        self.assertEqual([], bad[:20], "%d of %d ids" % (len(bad), len(want)))

    setattr(Generators, "test_words_" + safe, words)
    setattr(Generators, "test_anchor_ids_" + safe, anchors)


for _case in util.cases(AREA):
    _add(_case)

if __name__ == "__main__":
    unittest.main()
