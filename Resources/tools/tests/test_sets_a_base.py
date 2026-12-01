"""Shared machinery for the sets_a selector tests (no tests of its own).

Every fixture is fixtures/sets_a/<set>__<case>.{html,json,md[,anc]}. Beyond
the harness fields (url, mode, selector, copts, clopts, source, notes) the
json may hold:

    "article"  CSS of the element whose words must all survive (default: the
               recipe selector; needed for mediawiki mode, whose selector is "")
    "drop"     {css: reason}  chrome INSIDE the article that the recipe must
               remove; cut from the article before the word check
    "allow"    {word: reason} words of the article the markdown may lack
    "absent"   [str]  chrome strings that must not occur in the markdown
    "present"  [str]  strings that must occur in the markdown
    "post_re"  [[pattern, replacement]]  re.sub applied last (the sed stage of
               a *_build.sh)

make_tests(cls, set_names) generates, per fixture of those sets:
    test_selector_*  test_words_*  test_chrome_*  test_universal_*
    test_golden_*    and, when a .anc golden exists, test_anchors_*

test_anchors does not only compare with the golden .anc: it re-derives, from
the fixture HTML, what every recorded id belongs to and checks the line it
points at (see anchor_problems).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402

AREA = "sets_a"


def set_cases(set_names):
    return [c for c in util.cases(AREA) if c.split("__")[0] in set_names]


_memo = {}


def run(case):
    """(meta, html, markdown, golden, anchors, golden-anchors), memoised."""
    if case in _memo:
        return _memo[case]
    meta, html, golden, anc = util.load(AREA, case)
    md, rows = util.convert(html, meta.get("mode", "content"),
                            meta.get("selector", ""), meta.get("url", ""),
                            meta.get("copts", ""), meta.get("clopts", ""),
                            anchors=anc is not None)
    for pat, rep in meta.get("post_re", []):
        md = re.sub(pat, rep, md)
    md = md.rstrip("\n") + "\n"
    _memo[case] = (meta, html, md, golden, [list(r) for r in rows], anc)
    return _memo[case]


def article_el(meta, html):
    """(soup, element) the recipe selects: like webextract, the FIRST match of
    the first alternative that matches anything."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    sel = meta.get("article") or meta.get("selector", "")
    if not sel and meta.get("mode") == "mediawiki":
        sel = ".mw-parser-output || #mw-content-text"
    for alt in sel.split(" || "):
        hit = soup.select_one(alt)
        if hit is not None:
            return soup, hit
    return soup, None


def article(meta, html):
    """Outer HTML of the selected element with the declared chrome ("drop")
    cut out; None when the selector matches nothing."""
    _soup, el = article_el(meta, html)
    if el is None:
        return None
    for css in meta.get("drop", {}):
        for bad in el.select(css):
            bad.decompose()
    # util.visible_words joins text nodes with a space, which splits a token
    # that a syntax highlighter cut across two spans ("0f" lexed as number +
    # name reads "0 f"). Inside <pre> the text is taken as written instead.
    # A <div> or <br> inside the <pre> still ends a line (div-per-line
    # highlighters have no newline characters at all).
    for pre in el.find_all("pre"):
        for brk in pre.find_all(["div", "br"]):
            brk.insert_after("\n")
        pre.string = pre.get_text()
    return str(el)


def _words(s):
    return re.findall(r"[^\W_]+", s, re.UNICODE)


def _heading_text(h):
    from copy import copy
    h = copy(h)
    for a in h.select("a.headerlink, a.anchor, a.hash-link"):
        a.decompose()
    return h.get_text(" ")


def anchor_problems(meta, html, md, rows):
    """[(id, line, why)] for every recorded anchor whose line does not hold
    the thing the id names:
      - an object description (dt.sig, or any dt with an id): the line is a
        heading and contains the object's short name (its span.sig-name text,
        else the id's last dotted component);
      - a section (section/div.section with an id, or an h1-h6 with an id, or
        a Sphinx label span sitting directly before a heading): the line is
        that section's heading, word for word;
      - anything else with text of its own: the line shares its first word.
    Ids on elements with no text (empty targets) only need a valid line."""
    _soup, el = article_el(meta, html)
    lines = md.split("\n")
    out = []
    for i, n in rows:
        n = int(n)
        if not 1 <= n <= len(lines):
            out.append((i, n, "line out of range"))
            continue
        line = lines[n - 1]
        node = el.find(id=i) if el is not None else None
        if node is None:
            continue
        if node.name == "dt":
            # The object's short name: what the page prints as the name
            # (span.sig-name / .descname: "hook", "-e", "--kernel"), else the
            # id's last dotted component.
            nm = node.select_one(".sig-name, .descname")
            short = " ".join(nm.get_text(" ").split()) if nm is not None else ""
            short = short or re.split(r"[.:]+", i)[-1]
            if not line.startswith("#"):
                out.append((i, n, "signature is not a heading: %r" % line[:80]))
            elif short not in line:
                out.append((i, n, "heading lacks %r: %r" % (short, line[:80])))
            continue
        head = None
        if re.fullmatch(r"h[1-6]", node.name or ""):
            head = node
        elif node.name in ("section", "div") and (
                node.name == "section" or "section" in (node.get("class") or [])):
            head = node.find(re.compile(r"^h[1-6]$"))
        elif node.name in ("span", "a") and not node.get_text(strip=True):
            sib = node.find_next_sibling()
            while sib is not None and sib.name in ("span", "a") \
                    and not sib.get_text(strip=True):
                sib = sib.find_next_sibling()
            if sib is not None and re.fullmatch(r"h[1-6]", sib.name or ""):
                head = sib
        if head is not None:
            want = _words(_heading_text(head))
            if not line.startswith("#"):
                out.append((i, n, "section id not on a heading: %r" % line[:80]))
            elif _words(util.strip_code_spans(line).replace("`", "")) != want \
                    and _words(line) != want:
                out.append((i, n, "heading %r != %r" % (line[:80], " ".join(want)[:80])))
            continue
        own = _words(node.get_text(" "))
        if own and own[0] not in _words(line):
            out.append((i, n, "line lacks %r: %r" % (own[0], line[:80])))
    return out


def make_tests(cls, set_names):
    for case in set_cases(set_names):
        safe = re.sub(r"\W", "_", case)

        def selector(self, case=case):
            meta, html, _md, _g, _r, _a = run(case)
            self.assertIsNotNone(article_el(meta, html)[1],
                                 "selector matches nothing: %r" % meta.get("selector"))

        def words(self, case=case):
            meta, html, md, _g, _r, _a = run(case)
            art = article(meta, html)
            self.assertIsNotNone(art)
            lost = util.missing_words(art, md, allow=set(meta.get("allow", {})))
            self.assertEqual([], lost[:40], "%d words lost" % len(lost))

        def chrome(self, case=case):
            meta, _html, md, _g, _r, _a = run(case)
            self.assertEqual([], [s for s in meta.get("absent", []) if s in md])
            self.assertEqual([], [s for s in meta.get("present", []) if s not in md])

        def universal(self, case=case):
            _meta, _html, md, _g, _r, _a = run(case)
            self.assertEqual([], util.universal_problems(md)[:20])

        def golden(self, case=case):
            _meta, _html, md, gold, _r, _a = run(case)
            self.assertIsNotNone(gold, "no golden .md")
            self.assertEqual(md, gold)

        def anchors(self, case=case):
            meta, html, md, _g, rows, anc = run(case)
            self.assertTrue(rows, "no anchors recorded")
            self.assertEqual([], anchor_problems(meta, html, md, rows)[:20])
            self.assertEqual(rows, anc)

        setattr(cls, "test_selector_" + safe, selector)
        setattr(cls, "test_words_" + safe, words)
        setattr(cls, "test_chrome_" + safe, chrome)
        setattr(cls, "test_universal_" + safe, universal)
        setattr(cls, "test_golden_" + safe, golden)
        if os.path.exists(os.path.join(util.FIXTURES, AREA, case + ".anc")):
            setattr(cls, "test_anchors_" + safe, anchors)
