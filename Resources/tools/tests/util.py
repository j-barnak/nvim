"""Shared helpers for the :Docs converter tests.

Run everything with:   python3 -m unittest discover -s Resources/tools/tests -v

Layout, one directory per area under fixtures/:

    fixtures/<area>/<case>.html     input: a saved page, or a hand-cut fragment
    fixtures/<area>/<case>.json     {"url", "mode", "selector", "copts",
                                     "clopts", "source", "notes"}
    fixtures/<area>/<case>.md       golden: what the viewer must show, checked
                                    line by line against the online page by a
                                    person (or agent) - NOT a snapshot of
                                    whatever the tool printed
    fixtures/<area>/<case>.anc      optional golden anchors (id<TAB>line)

A golden is the specification. When the tool disagrees with a correct golden
the test fails and stays failing until the tool is fixed; never edit a golden
to match the tool unless the golden itself was wrong.
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
FIXTURES = os.path.join(HERE, "fixtures")
sys.path.insert(0, TOOLS)
import docsbuild  # noqa: E402


def convert(html, mode="content", selector="", url="", copts="", clopts="",
            anchors=False):
    """HTML -> (markdown, anchors) through the real pipeline (webextract
    content | pandoc | webextract clean | mdnorm), exactly as a build does."""
    sel = selector.split(" || ") if selector else docsbuild.SPHINX_SELECTORS
    anc = os.path.join("/tmp", "docs-test-%d.anc" % os.getpid()) if anchors else None
    md, anc_rows = docsbuild.convert(html, mode, sel, url, copts, clopts, anc)
    return md, anc_rows


def cases(area):
    d = os.path.join(FIXTURES, area)
    if not os.path.isdir(d):
        return []
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json"))


def xfail(area, case, kind, fn):
    """`fn` marked expected-failure when the fixture's json lists `kind` under
    "expected_failure" (kind -> reason: a page of a set outside the owner's
    scope whose check fails for reasons not worth the time)."""
    try:
        with open(os.path.join(FIXTURES, area, case + ".json"), encoding="utf-8") as fh:
            why = (json.load(fh).get("expected_failure") or {}).get(kind)
    except (OSError, ValueError):
        why = None
    if why:
        fn.__doc__ = ((fn.__doc__ or "") + " [expected failure: %s]" % why).strip()
        return unittest.expectedFailure(fn)
    return fn


def load(area, case):
    d = os.path.join(FIXTURES, area)
    with open(os.path.join(d, case + ".json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    with open(os.path.join(d, case + ".html"), encoding="utf-8") as fh:
        html = fh.read()
    golden = None
    gp = os.path.join(d, case + ".md")
    if os.path.exists(gp):
        with open(gp, encoding="utf-8") as fh:
            golden = fh.read()
    anc = None
    ap = os.path.join(d, case + ".anc")
    if os.path.exists(ap):
        with open(ap, encoding="utf-8") as fh:
            anc = [l.rstrip("\n").split("\t") for l in fh if "\t" in l]
    return meta, html, golden, anc


def run_case(area, case):
    meta, html, golden, anc = load(area, case)
    md, anc_rows = convert(html, meta.get("mode", "content"),
                           meta.get("selector", ""), meta.get("url", ""),
                           meta.get("copts", ""), meta.get("clopts", ""),
                           anchors=anc is not None)
    md, anc_rows = with_title(md, anc_rows, meta.get("title"))
    return meta, md, golden, anc_rows, anc


def with_title(md, anchors, title):
    """What docsbuild.build_set does with a page whose <h1> sits outside the
    article element: the index row's title becomes the page's first line. A
    fixture states that title as json "title"; a page that has its own h1 is
    left alone."""
    if title and not docsbuild.opens_with_heading(md):
        md = "# " + title + "\n\n" + md
        anchors = [[i, str(int(n) + 2)] for i, n in anchors]
    return md, anchors


# ── checks every page must pass, golden or not ─────────────────────────────

_FENCE = re.compile(r"^([ \t]*(?:>[ \t]*)*)(`{3,}|~{3,})")


def prose_lines(md):
    """(lineno, line) for every line outside a fenced code block."""
    fence = ""
    for n, line in enumerate(md.split("\n"), 1):
        m = _FENCE.match(line)
        if m and not fence:
            fence = m.group(2)
            continue
        if m and fence and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence):
            fence = ""
            continue
        if not fence:
            yield n, line


def strip_code_spans(line):
    return re.sub(r"(`+)(?:(?!\1).)+\1", "", line)


UNIVERSAL = [
    ("link title", re.compile(r'\]\([^)\s]+\s+"[^"]*"\)')),
    ("escaped [source]", re.compile(r"\[\\\[\w+\\\]\]\(")),
    ("lone &nbsp;", re.compile(r"^[ \t>]*&nbsp;[ \t]*$")),
    ("permalink glyph", re.compile(r"\[[¶#§]\]\(#")),
    ("private-use char (leaked anchor/callout token)", re.compile("[-]")),
    ("zero-width char", re.compile("[​‌‍⁠﻿­]")),
    ("sphinx signature left as prose",
     re.compile(r"^\*(class|static|classmethod|property|exception|async|abstract) \*")),
    ("rst role leftover", re.compile(r":(ref|func|class|meth|mod|attr|data|c:func|doc|term):`")),
    ("raw html", re.compile(r"</?(div|span|table|tbody|tr|td|dl|dt|dd)\b")),
    ("pandoc attribute block", re.compile(r"\{[.#][\w-]+[^}]*\}")),
]


def universal_problems(md):
    """[(lineno, what, line)] for defects no page may contain."""
    out = []
    for n, line in prose_lines(md):
        bare = strip_code_spans(line)
        for what, rx in UNIVERSAL:
            if rx.search(bare):
                out.append((n, what, line))
    return out


def visible_words(html_fragment):
    """The words a browser would show for an HTML fragment, in order (script,
    style and hidden elements dropped). Used to prove a conversion lost no
    text: every one of these must occur in the markdown, in the same order."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_fragment, "lxml")
    for bad in soup(["script", "style", "noscript", "template"]):
        bad.decompose()
    return re.findall(r"[^\W_]+", soup.get_text(" "), re.UNICODE)


def markdown_words(md):
    """The same word stream for markdown: link destinations dropped (a URL is
    not page text), everything else kept."""
    md = re.sub(r"\]\((?:[^()\s]|\([^()]*\))*\)", "]", md)
    # A callout marker stands for the label the page shows (ruling 3: a
    # "Note" admonition becomes `> [!NOTE]`), so it counts as that word.
    md = re.sub(r"\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]",
                lambda m: m.group(1).capitalize(), md)
    return re.findall(r"[^\W_]+", md, re.UNICODE)


def missing_words(html_fragment, md, allow=()):
    """Words of the HTML that the markdown lacks, as [(index, word)], matching
    in order so a paragraph dropped from the middle is found even when its
    words occur elsewhere on the page."""
    import difflib
    a, b = visible_words(html_fragment), markdown_words(md)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    lost = []
    for tag, i1, i2, _j1, _j2 in sm.get_opcodes():
        if tag in ("delete", "replace"):
            lost.extend((i, a[i]) for i in range(i1, i2) if a[i] not in allow)
    return lost


class GoldenCase(unittest.TestCase):
    """Base class: subclass with AREA = "<dir>" and tests are generated for
    every case in fixtures/<dir>/ (golden equality, universal checks)."""
    AREA = None
    maxDiff = None

    @classmethod
    def generate(cls):
        for case in cases(cls.AREA):
            def golden(self, case=case):
                _meta, md, gold, anc_rows, anc = run_case(self.AREA, case)
                if gold is not None:
                    self.assertEqual(md, gold)
                if anc is not None:
                    self.assertEqual([list(r) for r in anc_rows], anc)

            def universal(self, case=case):
                _meta, md, _gold, _a, _b = run_case(self.AREA, case)
                probs = universal_problems(md)
                self.assertEqual([], probs[:20])
            safe = re.sub(r"\W", "_", case)
            setattr(cls, "test_golden_" + safe, golden)
            setattr(cls, "test_universal_" + safe, universal)
