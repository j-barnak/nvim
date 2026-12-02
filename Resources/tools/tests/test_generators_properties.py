"""Cross-cutting invariants, asserted on EVERY fixture of EVERY area.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_generators_properties.py' -v

The fixture tree is walked when the module is imported, so a case added by any
other area's tests is covered without touching this file. Each (area, case)
gets one test per invariant:

    universal       util.universal_problems is empty
    fences          every fence that opens is closed (and none is left open)
    code_exact      every fenced block is, byte for byte once trailing
                    whitespace is normalised, the get_text() of a <pre> of the
                    source article: the converter may not alter code
    pre_kept        every <pre> of the source article is present in the output
                    as a fenced block, or - a one-line <pre> only - as a code
                    span (reports the ones that are missing)
    long_lines      no line outside code is longer than 4,000 characters
    blank_lines     never more than one consecutive blank line outside code
    trailing_ws     no trailing whitespace except a two-space hard break
    headings        every heading has text
    deterministic   two conversions give identical markdown and anchors

A json may list, under "props_skip", invariants a case is exempt from (with the
reason in "notes"); "chrome" selectors (see test_generators.py) are removed
from the source before <pre> elements are collected.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402
import docsbuild  # noqa: E402

_FENCE = re.compile(r"^((?:[ \t]*>)*[ \t]*)(`{3,}|~{3,})(.*)$")
_memo = {}


def _cppref(meta):
    """A cppreference fixture (json "page", no selector/opts) is not a
    docsbuild recipe page: cppreference_build.convert_page converts it
    (cppref_prefilter, then docsbuild.convert with the build's selector and
    opts, then the build's table splice and tidy), exactly as the set build
    and test_cppreference.py do."""
    return "page" in meta and "selector" not in meta and "copts" not in meta


def _convert(area, case):
    meta, html, golden, anc = util.load(area, case)
    if _cppref(meta):
        import cppreference_build as cb
        import test_cppreference as tc
        md, rows = cb.convert_page(html, meta["page"], tc.known())
        return meta, md, golden, [list(r) for r in rows], anc
    return util.run_case(area, case)


def run(area, case):
    k = (area, case)
    if k not in _memo:
        _memo[k] = _convert(area, case)
    return _memo[k]


def fenced_blocks(md):
    """([(opening lineno, info, text)], [lineno of a fence never closed]).
    The text has the container prefix of the opening fence (list indentation,
    blockquote markers) removed from every line."""
    blocks, unclosed = [], []
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        prefix, fence, info = m.group(1), m.group(2), m.group(3).strip()
        body, j, closed = [], i + 1, False
        while j < len(lines):
            c = _FENCE.match(lines[j])
            if c and c.group(2)[0] == fence[0] and len(c.group(2)) >= len(fence) \
                    and not c.group(3).strip():
                closed = True
                break
            body.append(_unprefix(lines[j], prefix))
            j += 1
        if closed:
            blocks.append((i + 1, info, "\n".join(body)))
        else:
            unclosed.append(i + 1)
        i = j + 1
    return blocks, unclosed


def _unprefix(line, prefix):
    if line.startswith(prefix):
        return line[len(prefix):]
    # a blank line inside a quoted / indented block loses trailing spaces
    p, l = prefix.rstrip(), line
    if l.startswith(p):
        return l[len(p):].lstrip(" ") if not l[len(p):].strip() else l[len(p):]
    if not line.strip():
        return ""
    k = 0
    while k < len(prefix) and k < len(line) and line[k] == prefix[k] == " ":
        k += 1
    return line[k:]


def norm_code(text):
    """Trailing-whitespace normalisation: per-line rstrip, no leading or
    trailing blank lines, U+00A0 kept, tabs kept."""
    lines = [l.rstrip() for l in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def same_code(src, block):
    """`block` is the <pre> text `src` without what ruling 14 removes and the
    site's markup put into the text: a line-number gutter printed into each
    line ("1void check_buf(...", " 2    char *last;" - the number, and the one
    space a gutter cell leaves) and U+00A0 that a generator (TeX4ht) writes
    for every space of a listing."""
    s_lines = src.replace("\u00a0", " ").split("\n")
    b_lines = block.replace("\u00a0", " ").split("\n")
    if len(s_lines) != len(b_lines) or len(s_lines) < 2:
        return False
    for i, (sl, bl) in enumerate(zip(s_lines, b_lines), 1):
        m = re.match(r"^\s*%d(?!\d)" % i, sl)
        if not m:
            return False
        rest = sl[m.end():].rstrip()
        if rest != bl and not (rest.startswith(" ") and rest[1:] == bl):
            return False
    return True


def source_pres(html, meta):
    """Normalised text of every <pre> in the article the selector picks
    (for a cppreference page: in the prefilter's output, which is what the
    converter is handed)."""
    from bs4 import BeautifulSoup
    if _cppref(meta):
        import cppref_prefilter as pf
        import cppreference_build as cb
        import test_cppreference as tc
        html = pf.prefilter(html, meta["page"], tc.known())[0]   # tables in place
        meta = dict(meta, selector=cb.SELECTOR)
    soup = BeautifulSoup(html, "lxml")
    sel = meta.get("selector", "")
    el = None
    if meta.get("mode") == "mediawiki":
        el = soup.select_one(sel or ".mw-parser-output") or \
            soup.select_one("#mw-content-text")
    else:
        for one in (sel.split(" || ") if sel else docsbuild.SPHINX_SELECTORS):
            el = soup.select_one(one)
            if el is not None:
                break
        el = el or soup.find("article")
    if el is None:
        return []
    for c in meta.get("chrome", []):
        for t in el.select(c):
            t.decompose()
    # (what the recipe drops - copts "drop=sel|sel", fuzzingbook's div#citation
    # BibTeX - is not article code)
    for o in (meta.get("copts") or "").split(","):
        if o.startswith("drop="):
            for c in o[5:].split("|"):
                for t in el.select(c):
                    t.decompose()
    out = []
    # (LaTeXML: a \lstlisting is no <pre> but a stack of lines plus its exact
    # source as a base64 download link - webextract's latexml opt writes that)
    import base64
    for lst in el.select("div.ltx_listing"):
        a = lst.select_one("div.ltx_listing_data a[href^='data:']")
        payload = a["href"].split("base64,", 1) if a is not None else []
        if len(payload) == 2:
            t = norm_code(base64.b64decode(payload[1]).decode("utf-8", "replace"))
            if t:
                out.append(t)
    for pre in el.find_all("pre"):
        if pre.find_parent("pre") is not None:
            continue
        t = norm_code(pre.get_text())
        if t:
            out.append(t)
    return out


def problems(area, case, prop):
    if prop == "deterministic":
        return _deterministic(area, case)
    meta, md, _gold, rows, _anc = run(area, case)
    lines = md.split("\n")
    if prop == "universal":
        return util.universal_problems(md)
    if prop == "fences":
        return fenced_blocks(md)[1]
    if prop in ("code_exact", "pre_kept"):
        _m, html, _g, _a = util.load(area, case)
        pres = source_pres(html, meta)
        blocks = [(n, norm_code(t)) for n, _i, t in fenced_blocks(md)[0]]
        if prop == "code_exact":
            have = set(pres)
            return [(n, t[:120]) for n, t in blocks
                    if t and t not in have and not any(same_code(p, t) for p in pres)]
        have = set(t for _n, t in blocks)
        # a one-line <pre> inside a table cell can only survive as a code span
        return [t[:120] for t in pres if t not in have
                and not ("\n" not in t and "`" + t + "`" in md)
                and not any(same_code(t, b) for _n, b in blocks)]
    prose = list(util.prose_lines(md))
    if prop == "long_lines":
        return [(n, len(l)) for n, l in prose if len(l) > 4000]
    if prop == "blank_lines":
        # outside code only: blank lines inside a fence are the author's
        blank = [n for n, l in prose if not l.strip()]
        seen = set(blank)
        return [n for n in blank if n - 1 in seen and n < len(lines)]
    if prop == "trailing_ws":
        return [(n, l[-20:]) for n, l in prose
                if l != l.rstrip() and not (l.endswith("  ") and
                                            l[:-2] == l.rstrip() and l.strip())]
    if prop == "headings":
        return [(n, l) for n, l in prose
                if re.match(r"^(?:>[ \t]*)*#{1,6}(?:[ \t]+#*)?[ \t]*$", l)]
    raise ValueError(prop)


def _deterministic(area, case):
    # two fresh conversions back to back (not the memoised one: the tool may
    # have been edited since that was made)
    _m1, md1, _g1, rows1, _a1 = _convert(area, case)
    _m2, md2, _g2, rows2, _a2 = _convert(area, case)
    out = []
    if md2 != md1:
        out.append("markdown differs between two runs")
    if rows2 != rows1:
        out.append("anchors differ between two runs")
    return out


PROPS = ["universal", "fences", "code_exact", "pre_kept", "long_lines",
         "blank_lines", "trailing_ws", "headings", "deterministic"]


class Properties(unittest.TestCase):
    maxDiff = None


def _add(area, case, prop):
    def test(self):
        meta = util.load(area, case)[0]
        if prop in meta.get("props_skip", []):
            self.skipTest("exempt: see notes in the json")
        got = problems(area, case, prop)
        self.assertEqual([], got[:15], "%s/%s %s: %d problem(s)"
                         % (area, case, prop, len(got)))
    name = "test_%s__%s__%s" % (prop, re.sub(r"\W", "_", area),
                                re.sub(r"\W", "_", case))
    setattr(Properties, name, test)


if os.path.isdir(util.FIXTURES):
    for _area in sorted(os.listdir(util.FIXTURES)):
        if not os.path.isdir(os.path.join(util.FIXTURES, _area)):
            continue
        for _case in util.cases(_area):
            if not os.path.exists(os.path.join(util.FIXTURES, _area,
                                               _case + ".html")):
                continue
            for _prop in PROPS:
                _add(_area, _case, _prop)

if __name__ == "__main__":
    unittest.main()
