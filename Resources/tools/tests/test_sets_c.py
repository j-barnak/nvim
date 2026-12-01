"""Selector + golden tests for the `sets_c` doc sets (linux-kernel-security
... rust-std). Entirely data-driven: every fixtures/sets_c/<case>.json is one
page (or hand-cut fragment) of one set, and gets these tests:

    selector    the recipe's selector matches the saved page
    words       util.missing_words(article_html, md) is empty apart from the
                case's explicit allow-list ("allow": [...], justified in
                "allow_why"); the article_html is the selected element, or
                "words_selector" when the article is a sub-element
    absent      every string in "absent" (site chrome) is NOT in the markdown
    present     every string in "present" IS in the markdown (exact line or
                substring: the constructs the page was chosen to exercise)
    universal   util.universal_problems(md) is empty
    golden      md == <case>.md, the hand-checked specification
    anchors     (when <case>.anc exists) the anchors equal the golden, and each
                id's line contains the text that id belongs to in the HTML

Case names are "<set>__<page>" so one set can be run with -k <set>.

Extra json keys this file understands beyond the harness's:
    set, allow, allow_why, absent, present, words_selector, words_drop,
    anc_skip
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402

AREA = "sets_c"


def article_html(meta, html):
    """The element the recipe selects (first alternative that matches), as
    HTML, or None. mediawiki mode's default is .mw-parser-output."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    sel = meta.get("words_selector") or meta.get("selector") or ""
    if not sel and meta.get("mode") == "mediawiki":
        sel = ".mw-parser-output || #mw-content-text"
    for s in [x.strip() for x in sel.split(" || ") if x.strip()]:
        el = soup.select_one(s)
        if el is not None:
            # "words_drop": CSS selectors of chrome INSIDE the article that the
            # recipe must remove (comment threads, nag boxes, share bars); the
            # case's "absent" strings assert that it really is gone.
            for drop in meta.get("words_drop", []):
                for bad in el.select(drop):
                    bad.decompose()
            return str(el)
    return None


def anchor_text(html, ident):
    """Words that must appear on the markdown line an id is recorded at: the
    heading / signature text the id sits on (a section's id belongs to its
    first heading; a dt's id to the dt)."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    el = soup.find(id=ident)
    if el is None:
        return None
    if el.name in ("section", "div") and not el.get("class", [""])[0].startswith("sig"):
        h = el.find(re.compile(r"^h[1-6]$"))
        if h is not None and (el.name == "section" or "section" in el.get("class", [])):
            el = h
        else:
            return []
    if el.name in ("span", "a") and not el.get_text(strip=True):
        # an empty target: belongs to whatever follows; not checkable by text
        return []
    for bad in el.select("a.headerlink, a.reference.internal > span.viewcode-link, "
                         "span.viewcode-link, a.reference.external > span.viewcode-link"):
        bad.decompose()
    return re.findall(r"[^\W_]+", el.get_text(" "), re.UNICODE)


class SetsC(unittest.TestCase):
    maxDiff = None


def _make(case):
    safe = re.sub(r"\W", "_", case)

    def selector(self):
        meta, html, _g, _a = util.load(AREA, case)
        self.assertIsNotNone(article_html(meta, html),
                             "selector %r matches nothing" % meta.get("selector"))

    def words(self):
        meta, md, _g, _ar, _a = util.run_case(AREA, case)
        _m, html, _g2, _a2 = util.load(AREA, case)
        art = article_html(meta, html)
        self.assertIsNotNone(art)
        lost = util.missing_words(art, md, allow=set(meta.get("allow", [])))
        self.assertEqual([], lost[:40])

    def absent(self):
        meta, md, _g, _ar, _a = util.run_case(AREA, case)
        found = [s for s in meta.get("absent", []) if s in md]
        self.assertEqual([], found)

    def present(self):
        meta, md, _g, _ar, _a = util.run_case(AREA, case)
        lost = [s for s in meta.get("present", []) if s not in md]
        self.assertEqual([], lost)

    def universal(self):
        _meta, md, _g, _ar, _a = util.run_case(AREA, case)
        self.assertEqual([], util.universal_problems(md)[:20])

    def golden(self):
        _meta, md, gold, _ar, _a = util.run_case(AREA, case)
        self.assertIsNotNone(gold, "no golden .md for " + case)
        self.assertEqual(md, gold)

    def anchors(self):
        meta, md, _g, rows, anc = util.run_case(AREA, case)
        if anc is None:
            self.skipTest("no .anc golden")
        _m, html, _g2, _a2 = util.load(AREA, case)
        lines = md.split("\n")
        skip = set(meta.get("anc_skip", []))
        bad = []
        for ident, ln in rows:
            if ident in skip:
                continue
            want = anchor_text(html, ident)
            if not want:
                continue
            line = lines[int(ln) - 1] if 0 < int(ln) <= len(lines) else ""
            have = set(util.markdown_words(line))
            lost = [w for w in want if w not in have]
            if lost:
                bad.append((ident, ln, line[:100], lost[:6]))
        self.assertEqual([], bad[:20])
        self.assertEqual([list(r) for r in rows], anc)

    for name, fn in (("selector", selector), ("words", words), ("absent", absent),
                     ("present", present), ("universal", universal),
                     ("golden", golden), ("anchors", anchors)):
        setattr(SetsC, "test_%s_%s" % (safe, name), fn)


for _case in util.cases(AREA):
    _make(_case)

if __name__ == "__main__":
    unittest.main()
