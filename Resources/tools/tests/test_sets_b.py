"""Selector / recipe tests for the doc sets of area `sets_b`.

Data driven: every fixtures/sets_b/<case>.json gets five tests.

    selector    the recipe's CSS selector matches the saved page
    words       no visible word of the article element is lost (order kept,
                case ignored); `allow` lists the words that may legitimately
                go (each with its reason), `absent` lists chrome strings that
                must NOT be in the markdown, `present` strings that must
    universal   util.universal_problems(md) == []
    escapes     no backslash escape shows outside code (\\_ \\[ \\* \\# \\< \\|)
    golden      the hand-checked <case>.md (and <case>.anc when present)
    anchors     (cases with .anc) the line of every id holds that id's text

Extra json keys used here, beyond the harness' url/mode/selector/copts/clopts:
    set             the doc set (Resources/docs/<set>) the page belongs to
    check_selector  element to take the reference words from when it differs
                    from `selector` (mediawiki mode, "A || B" selectors)
    allow           {word: reason}  words of the article the markdown may lack
    absent          [str]  chrome that must be removed
    present         [str]  text that must survive
    anchor_skip     [id]   ids that carry no text of their own

Run:  python3 -m unittest discover -s Resources/tools/tests -p 'test_sets_b*.py'
"""
import difflib
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402

AREA = "sets_b"
_ESC = re.compile(r"\\[_\[\]*#<>|]")
_cache = {}


def run(case):
    if case not in _cache:
        _cache[case] = util.run_case(AREA, case)
    return _cache[case]


def article(meta, html):
    """The element the recipe's selector picks (first alternative that
    matches), or None."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    sels = meta.get("check_selector") or meta.get("selector") or ""
    for sel in sels.split(" || "):
        if not sel:
            continue
        hit = soup.select(sel)
        if hit:
            return hit[0]
    return None


def missing_words_ci(html_fragment, md, allow=()):
    """util.missing_words, ignoring case: `> [!NOTE]` stands for an
    admonition titled "Note", and that is not a lost word."""
    a = [w.lower() for w in util.visible_words(html_fragment)]
    b = [w.lower() for w in util.markdown_words(md)]
    allow = {w.lower() for w in allow}
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    lost = []
    bj = " " + " ".join(b) + " "
    for tag, i1, i2, _j1, _j2 in sm.get_opcodes():
        if tag in ("delete", "replace"):
            run_ = a[i1:i2]
            while run_ and run_[0] in allow:
                run_ = run_[1:]  # (the note's own marks: "1 1" before its text)
            while run_ and run_[-1] in allow:
                run_ = run_[:-1]
            if len(run_) >= 5 and (" " + " ".join(run_) + " ") in bj:
                # moved, not lost: an inline note written as a footnote
                # definition at the end of the page (ruling 1)
                continue
            lost.extend((i, a[i]) for i in range(i1, i2) if a[i] not in allow)
    return lost


def visible_escapes(md):
    """[(lineno, line)] for prose lines showing a markdown backslash escape."""
    return [(n, l) for n, l in util.prose_lines(md)
            if _ESC.search(util.strip_code_spans(l))]


def anchor_text(el):
    """The words an id 'belongs to': a section's heading, a signature's name,
    else the first text at or after the element."""
    if el.name in ("section", "div") and el.find(re.compile(r"^h[1-6]$")):
        first = el.find(re.compile(r"^h[1-6]$"))
        t = first.get_text(" ")
    elif el.name == "dt" and el.select_one(".sig-name, .descname"):
        t = el.select_one(".sig-name, .descname").get_text(" ")
    else:
        t = el.get_text(" ")
        if not re.search(r"\w", t):
            nxt = el.find_next(string=re.compile(r"\w"))
            t = nxt if nxt else ""
    return [w.lower() for w in re.findall(r"[^\W_]+", t)][:3]


class SetsB(util.GoldenCase):
    AREA = AREA


def _add(case):
    safe = re.sub(r"\W", "_", case)

    def selector(self):
        meta, html, _g, _a = util.load(AREA, case)
        if meta.get("mode", "content") != "content" and not meta.get("check_selector"):
            self.skipTest("no selector in %s mode" % meta.get("mode"))
        self.assertIsNotNone(article(meta, html), meta.get("selector"))

    def words(self):
        meta, html, _g, _a = util.load(AREA, case)
        _m, md, _gold, _r, _anc = run(case)
        el = article(meta, html)
        if el is not None:
            lost = missing_words_ci(str(el), md, allow=meta.get("allow", {}))
            self.assertEqual([], lost[:40], "words of the article lost")
        prose = re.sub(r"(?ms)^(`{3,}|~{3,})[^\n]*\n.*?^\1[ \t]*$", "", md)
        for s in meta.get("absent", []):
            # (outside fenced code: ruling 7 keeps code byte-exact - the NBSPs
            # of kAFL's workdir tree listing are the site's own; and an empty
            # link "[](" is not the image "![](" of a picture without alt text)
            self.assertIsNone(re.search(("(?<!!)" if s.startswith("[") else "") + re.escape(s), prose),
                              "chrome that must be removed: %r" % s)
        for s in meta.get("present", []):
            self.assertIn(s, md, "text that must survive")

    def escapes(self):
        _m, md, _gold, _r, _anc = run(case)
        self.assertEqual([], visible_escapes(md)[:20])

    def anchors(self):
        meta, html, _g, anc = util.load(AREA, case)
        if anc is None:
            self.skipTest("no .anc")
        _m, md, _gold, rows, _anc = run(case)
        el = article(meta, html)
        lines = md.split("\n")
        bad = []
        self.assertTrue(rows, "anc opt recorded no anchors")
        for row in rows:
            aid, ln = row[0], int(row[1])
            if aid in meta.get("anchor_skip", []):
                continue
            tgt = el.find(id=aid) if el is not None else None
            if tgt is None:
                continue
            want = anchor_text(tgt)
            line = lines[ln - 1] if 0 < ln <= len(lines) else ""
            if re.match(r"^>\s*\[!\w+\]", line) and ln < len(lines):
                # (ruling 3: a callout's body starts on the line after its marker)
                line += " " + lines[ln]
            got = [w.lower() for w in re.findall(r"[^\W_]+", line)] if line else []
            if want and " ".join(want) not in " ".join(got):
                bad.append((aid, ln, " ".join(want), lines[ln - 1][:80] if got else ""))
        self.assertEqual([], bad[:20])

    for kind, fn in (("selector", selector), ("words", words), ("escapes", escapes), ("anchors", anchors)):
        setattr(SetsB, "test_%s_%s" % (kind, safe), util.xfail(AREA, case, kind, fn))


SetsB.generate()
for _case in util.cases(AREA):
    _add(_case)

if __name__ == "__main__":
    unittest.main()
