"""Whole-build invariants for the offline cppreference set, checked over EVERY
page of a finished build (cppreference_build.py), plus the search test.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_cppreference_build.py' -v

Environment:
    CPPREF_DOCS   docs root holding .webcache/ and cppreference/index.tsv
                  (default Resources/docs)
    CPPREF_SRC    the unpacked archive (default ~/.cache/nvim/docs-html/
                  cppreference/reference)
    CPPREF_FULL   1 = run the in-order lost-text check (util.missing_words) on
                  every page instead of a sample (minutes, not seconds)
    CPPREF_JOBS   worker processes (default: all cores but two)

The checks that read the archive HTML run once, in a process pool, and every
test then asserts on one aspect of that one pass; each failure message gives
the count of pages affected and the worst offenders with line numbers. The
tests are skipped when there is no build or no archive to check.
"""
import collections
import concurrent.futures
import hashlib
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import cppref_prefilter as pf  # noqa: E402
import cppreference_build as cb  # noqa: E402

DOCS = os.environ.get("CPPREF_DOCS") or cb.DOCS
SRC = os.environ.get("CPPREF_SRC") or cb.SRC
CACHE = os.path.join(DOCS, ".webcache")
INDEX = os.path.join(DOCS, "cppreference", "index.tsv")
FULL = os.environ.get("CPPREF_FULL") == "1"
JOBS = int(os.environ.get("CPPREF_JOBS") or max(1, (os.cpu_count() or 2) - 2))
SAMPLE = 400            # pages given the in-order check without CPPREF_FULL
SAMPLE_WORDS = 6000     # ... and only pages up to this many words (it is O(n*m))

# Pages whose tables are genuinely wider than WIDE columns as shown and are
# kept as tables on purpose: a grid of compilers against features, or of
# operators, where the columns are the point and a list of records would be
# far worse. Every other page must fit. (Paths under en/.)
WIDE_TABLE_PAGES = {
    # compiler support: one row per feature, one column per compiler (the
    # per-standard pages exist twice in the archive, as cpp/NN and as
    # cpp/compiler_support/NN); the C++17 and C++26 ones fit and are not listed
    "cpp/compiler_support", "cpp/compiler_support/11", "cpp/compiler_support/14",
    "cpp/compiler_support/20", "cpp/compiler_support/23",
    "cpp/11", "cpp/14", "cpp/20", "cpp/23",
    # the member-function table of the containers library: one row per
    # function, one column per container (25 columns)
    "cpp/container",
}

# Chrome the conversion removes on purpose. Each selector is removed from the
# archive's content element before its words are compared with the page, and
# test_chrome_is_chrome proves that what they hold is navigation, buttons and
# maintenance notes and nothing else.
CHROME = pf.CHROME


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def page_path(rel):
    return os.path.join(CACHE, sha(cb.url_of(rel)) + ".txt")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def fences(md):
    """(balanced, [text of each fenced block])."""
    blocks, cur, fence, quoted = [], None, "", False
    for line in md.split("\n"):
        m = util._FENCE.match(line)
        if m and not fence:
            fence, cur, quoted = m.group(2), [], ">" in m.group(1)
            continue
        if m and fence and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) \
                and not line[m.end():].strip():
            blocks.append("\n".join(cur))
            fence, cur = "", None
            continue
        if fence:
            # a "> " that starts a line of code is code ("> class vector;")
            # unless the block itself sits in a quote
            cur.append(re.sub(r"^[ \t]*(?:>[ \t]?)*", "", line) if quoted else line)
    return not fence, blocks


_SUP_CHARS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ"
_SUB_CHARS = "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼᵣᵤᵥ"
_SUP_MAP = {ord(a): b for a, b in zip(_SUP_CHARS + _SUB_CHARS,
                                      "0123456789+-=()ni0123456789+-=()aeoxhklmnpstijruv")}
_SUP_RUN = re.compile("[%s]+|[%s]+" % (_SUP_CHARS, _SUB_CHARS))


def plain_scripts(text):
    """A run of superscript (or of subscript) characters as a separate plain
    word: "10³⁰" reads "10 30", the two words the page had in <sup>."""
    return _SUP_RUN.sub(lambda m: " " + m.group(0).translate(_SUP_MAP) + " ", text)


def comparable_md(md):
    """The page as util.markdown_words should read it:
    - a super/subscript is the plain character again ("x²" was "x" "2");
    - "](" inside code is not a link: markdown_words drops what looks like a
      link destination wherever it stands, and `operator[](size_type)` lost
      its parameter that way."""
    out, fence = [], ""
    for line in md.split("\n"):
        m = util._FENCE.match(line)
        if m and not fence:
            fence = m.group(2)
        elif m and fence and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence):
            fence = ""
        elif fence:
            line = line.replace("](", "] (")
        else:
            line = re.sub(r"(`+)((?:(?!\1).)+)\1",
                          lambda c: c.group(1) + c.group(2).replace("](", "] (") + c.group(1), line)
        out.append(line)
    return plain_scripts("\n".join(out))


def reference_html(html, ordered=False):
    """The archive page's content element with the intended removals made and
    the intended REORDERINGS applied, as an HTML string whose visible words
    are what the converted page must hold, in order:
      - a revision box prints its mark before the text, the page after it;
      - a grammar row prints its number first, the page after the rule;
      - a declaration group's shared number is printed with each declaration;
      - a member row's names and their marks are printed pairwise, the page
        stacks all names and then all marks.
    Nothing is added or dropped here except CHROME."""
    from bs4 import BeautifulSoup, Comment, NavigableString
    soup = BeautifulSoup(html, "lxml")
    root = soup.select_one("div#mw-content-text")
    title = pf.page_title(soup)
    for c in root.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for t in root.select(CHROME):
        if t.parent is not None:
            t.decompose()
    for t in root.find_all(["script", "style"]):
        t.decompose()
    for table in root.select("table.t-rev-begin, table.t-rev-begin-noborder"):
        for tr in pf.own_rows(table):
            cells = pf.own_cells(tr)
            if cells and not pf.norm(cells[0].get_text()):
                # an alternative that held only a picture (an inheritance
                # diagram) goes with the picture, and its mark with it
                tr.decompose()
                continue
            if len(cells) > 1:
                head = next((k for k in cells[0].children
                             if getattr(k, "name", None) in pf._HEADINGS), None)
                if head is None:
                    # cpp/io/ios_base: the heading is the header row of a
                    # member table inside the box, the first thing it shows
                    h = cells[0].find(pf._HEADINGS)
                    if h is not None and pf.norm(h.get_text()) and pf.norm(
                            cells[0].get_text()).startswith(pf.norm(h.get_text())):
                        head = h
                mark = cells[1].extract()
                if head is not None:
                    # the mark joins a section heading (see rev_table)
                    head.append(NavigableString(" "))
                    head.append(mark)
                    if any(pf.norm(getattr(k, "get_text", lambda: str(k))())
                           for k in head.previous_siblings):
                        dup = BeautifulSoup(str(mark), "lxml").find(mark.name)
                        cells[0].insert_before(dup)
                else:
                    cells[0].insert_before(mark)
    for table in root.select("table.t-sdsc-begin"):
        for tr in pf.own_rows(table):
            cells = pf.own_cells(tr)
            if len(cells) > 1:
                cells[0].insert_before(cells[1].extract())
    for table in root.select("table.t-dcl-begin"):
        for body in table.find_all("tbody"):
            aux = body.find("tr", class_="t-dcl-rev-aux")
            if aux is None:
                continue
            cells = pf.own_cells(aux)
            tail = [str(c) for c in cells[1:]]
            aux.decompose()
            for tr in body.find_all("tr", class_="t-dcl"):
                own = pf.own_cells(tr)
                if own:
                    # number, the row's own notes, then the group's
                    num = BeautifulSoup(tail[0], "lxml").find("td") if tail else None
                    if num is not None and len(own) > 1:
                        own[1].replace_with(num)
                    for extra in tail[1:]:
                        tr.append(BeautifulSoup(extra, "lxml").find("td"))
    for box in root.select("div.t-dsc-member-div, div.t-dsc-named-req-div"):
        cols = box.find_all("div", recursive=False)
        if len(cols) < 2:
            continue
        lines = cols[0].select_one("span.t-lines")
        names = lines.find_all("span", recursive=False) if lines is not None else []
        if not names:
            continue
        marks = []
        for col in cols[1:]:
            ml = col.select_one("span.t-lines")
            rows = ml.find_all("span", recursive=False) if ml is not None else [col]
            for i, r in enumerate(rows):
                while len(marks) <= i:
                    marks.append([])
                marks[i].append(r)
        shown = [n for n in names if pf.norm(n.get_text())]
        if len([m for m in marks if any(pf.norm(x.get_text()) for x in m)]) == 1 \
                and len(marks) == 1 and len(shown) > 1:
            marks = [[] for _ in names[:-1]] + [marks[0]]
        for i, n in enumerate(names):
            if i < len(marks):
                for m in marks[i]:
                    n.append(NavigableString(" "))
                    n.append(m.extract())
    if ordered:
        # Only for the in-order comparison. A table written as records
        # prints its header beside every cell instead of once above the
        # rows, and the "Common operators" box is read down its columns, so
        # neither can be matched in the page's order; the count check, which
        # does not care about order, still requires every one of their words.
        for table in root.find_all("table"):
            if table.parent is None:
                continue
            first = table.find(["th", "td"])
            if first is not None and first.name == "th" \
                    and pf.norm(first.get_text()) == "Common operators":
                table.decompose()
                continue
            for tr in pf.own_rows(table):
                cells = pf.own_cells(tr)
                if cells and all(c.name == "th" for c in cells) and len(pf.own_rows(table)) > 1:
                    tr.decompose()
            # a cell that spans rows is printed on each of them
            if any(c.get("rowspan") not in (None, "1") for tr in pf.own_rows(table)
                   for c in pf.own_cells(tr)) and not table.get("class", [""])[0].startswith("t-"):
                grid = pf.grid_of(table)
                fresh = BeautifulSoup("<table></table>", "lxml").table
                for _tr, row in grid:
                    ntr = soup.new_tag("tr")
                    for cell, kind in row:
                        if cell is not None and kind in ("own", "row"):
                            copy = BeautifulSoup(str(cell), "lxml").find(cell.name)
                            copy.attrs = {}
                            ntr.append(copy)
                    fresh.append(ntr)
                table.replace_with(fresh)
    # The header of a column that no row fills: printed when the table stays
    # a table, not when it is written as records (a record names only the
    # cells it has). Either way it heads nothing, so it is not required.
    for table in root.find_all("table"):
        if table.parent is None or (table.get("class") or [""])[0].startswith("t-"):
            continue
        grid = pf.grid_of(table)
        if len(grid) < 2:
            continue
        ncol = max(len(r) for _tr, r in grid)
        for k in range(ncol):
            col = [r[k] for _tr, r in grid if k < len(r)]
            body = [c for c, kind in col if c is not None and c.name == "td" and kind != "pad"]
            head = [c for c, kind in col if c is not None and c.name == "th" and kind == "own"]
            if head and body and not any(pf.norm(c.get_text()) for c in body) \
                    and all(c.get("colspan") in (None, "1") for c in head):
                for c in head:
                    c.clear()
    # the header row repeated as the last row of a long table is dropped
    for table in root.find_all("table"):
        rows = pf.own_rows(table)
        if len(rows) > 2:
            first, last = pf.own_cells(rows[0]), pf.own_cells(rows[-1])
            if last and all(c.name == "th" for c in last) and \
                    [pf.norm(c.get_text()) for c in last] == \
                    [pf.norm(c.get_text()) for c in first][:len(last)]:
                rows[-1].decompose()
    # A listing is coloured token by token; util.visible_words puts a space at
    # every element edge, which would cut "\\n2" into "n" and "2" where the
    # page (rightly) has "\\n2". Code is compared as the text it is.
    for el in root.select("pre, span.mw-geshi, code, tt, span.t-lc, span.t-c"):
        if el.parent is not None and el.find(True) is not None:
            for br in el.find_all("br"):
                br.replace_with("\n")
            for x in el.find_all(["sub", "sup"]) + el.select("span.t-su"):
                x.insert_before(NavigableString(" "))
            el.string = el.get_text()
    # util.visible_words puts a space at every element edge. Where the page
    # writes markup at that edge (emphasis, a link, code) the markdown has a
    # delimiter there too and the two agree; an element that only sets a font
    # leaves nothing in the markdown, so "<span style=...>Iterator</span>s"
    # must be read as the one word the page shows.
    for el in root.find_all(["u", "small", "big", "font"]):
        el.unwrap()
    for el in root.find_all("span"):
        if (el.get("style") and not el.get("class") and not el.get("id")) \
                or "texhtml" in (el.get("class") or []):
            el.unwrap()
    root.smooth()
    out = "<h1>%s</h1>%s" % (title.replace("&", "&amp;").replace("<", "&lt;"), str(root))
    # soft hyphens and zero-width characters are not text
    return re.sub("\u200a?[\u00ad\u200b\u200c\u200d\u2060\ufeff]", "", plain_scripts(out))


def decl_texts(html):
    """Every declaration of every table.t-dcl-begin, all whitespace removed."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    root = soup.select_one("div#mw-content-text")
    out = []
    for tr in root.select("table.t-dcl-begin tr.t-dcl"):
        td = tr.find("td")
        if td is None:
            continue
        text = re.sub(r"\s+", "", td.get_text().replace("\u00a0", " ").replace("\ufeff", ""))
        if text:
            out.append(text)
    return out


_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_TABLE_ROW = re.compile(r"^[ \t>]*\|.*\|[ \t]*$")
_CHROME_TEXT = re.compile(r"\[edit\]|Run this code|Retrieved from|CPPREF[A-Z]+|\[TABLE\]")
_ESCAPE = re.compile(r"\\[<>\[\]_*#`~|]")


def check_page(rel):
    """Everything that needs one page's markdown and its archive HTML."""
    res = {"rel": rel}
    path = page_path(rel)
    if not os.path.exists(path):
        res["absent"] = True
        return res
    md = read(path)
    html = cb.read_source(SRC, rel)   # the live copy when fetched, else the archive
    lines = md.split("\n")
    res["universal"] = [(n, what, line[:160]) for n, what, line in util.universal_problems(md)][:5]
    ok, blocks = fences(md)
    res["unbalanced"] = not ok
    wide, padded, chrome, escapes = [], [], [], []
    for n, line in util.prose_lines(md):
        if _TABLE_ROW.match(line):
            w = cb.pf_width(cb.shown(line))
            if w > cb.WIDE:
                wide.append((n, w))
            runs = re.findall(r" {%d,}" % (cb.PAD_MAX + 3), line)
            if runs:
                padded.append((n, len(max(runs, key=len))))
        bare = util.strip_code_spans(line)
        if _CHROME_TEXT.search(bare):
            chrome.append((n, line[:120]))
        if _ESCAPE.search(re.sub(r"\]\((?:[^()\s]|\([^()]*\))*\)", "]", bare)):
            escapes.append((n, line[:160]))
    res["wide"], res["padded"] = wide[:5], padded[:5]
    res["wide_count"] = len(wide)
    res["chrome"], res["escapes"] = chrome[:5], escapes[:5]
    res["escape_count"] = len(escapes)
    # declarations: in a fenced block, or (a data member declared inside a
    # member list) the code span that names the item
    spans = [m.group(2) for line in lines if line.lstrip().startswith("- `")
             for m in re.finditer(r"(`+)((?:(?!\1).)+)\1", line)]
    code = re.sub(r"\s+", "", "\n".join(blocks + spans))
    lost = [d for d in decl_texts(html) if d not in code]
    res["decl_total"] = len(decl_texts(html))
    res["decl_lost"] = lost[:3]
    res["decl_lost_count"] = len(lost)
    # words: every word of the content, as many times as the page shows it
    ref = reference_html(html)
    want = collections.Counter(util.visible_words(ref))
    have = collections.Counter(util.markdown_words(comparable_md(md)))
    short = {w: (c, have.get(w, 0)) for w, c in want.items() if have.get(w, 0) < c}
    res["words"] = sum(want.values())
    res["short"] = dict(list(short.items())[:12])
    res["short_count"] = sum(c - h for c, h in short.values())
    # links
    dead = []
    for m in re.finditer(r"\]\((https://en\.cppreference\.com/w/(?:[^()\s]|\([^()]*\))*)\)", md):
        url = m.group(1).split("#")[0]
        if not os.path.exists(os.path.join(CACHE, sha(url) + ".txt")):
            dead.append(m.group(1))
    res["dead"] = dead[:5]
    res["dead_count"] = len(dead)
    res["first"] = lines[0][:200] if lines else ""
    return res


def ordered_lost(html, md):
    """Words of the archive page that the converted page lacks, in order.
    When the page's words are a subsequence of the converted page's (decided
    exactly, by one pass) nothing is lost and nothing is out of order.
    Otherwise util.missing_words says what is missing: it is a diff, not an
    exact matcher, and on a page that repeats itself ("N/A N/A double
    double" forty times) it can report words that are in fact all there in
    order, which is why the exact test comes first."""
    ref = reference_html(html, ordered=True)
    a, b = util.visible_words(ref), util.markdown_words(comparable_md(md))
    i = 0
    for w in b:
        if i < len(a) and a[i] == w:
            i += 1
    if i == len(a):
        return []
    return util.missing_words(ref, comparable_md(md))


def ordered_check(rel):
    lost = ordered_lost(cb.read_source(SRC, rel), read(page_path(rel)))
    return rel, [w for _i, w in lost][:20], len(lost)


_RESULTS = None
_PAGES = None


def have_build():
    return os.path.isfile(INDEX) and os.path.isdir(os.path.join(SRC, "en", "cpp"))


def pages():
    global _PAGES
    if _PAGES is None:
        _PAGES = cb.all_pages(SRC)
    return _PAGES


def results():
    global _RESULTS
    if _RESULTS is None:
        with concurrent.futures.ProcessPoolExecutor(JOBS) as ex:
            _RESULTS = list(ex.map(check_page, pages(), chunksize=16))
    return _RESULTS


def worst(rows, key, fmt, n=12):
    rows = sorted(rows, key=key, reverse=True)[:n]
    return "\n".join("  " + fmt(r) for r in rows)


@unittest.skipUnless(have_build(), "no cppreference build / archive to check")
class BuildInvariants(unittest.TestCase):
    maxDiff = None

    def offenders(self, pick, show, what):
        bad = [r for r in results() if not r.get("absent") and pick(r)]
        if bad:
            self.fail("%s on %d of %d pages; first:\n%s" % (
                what, len(bad), len(results()),
                "\n".join("  %s (%s): %s" % (r["rel"], page_path(r["rel"])[-68:-4][:12], show(r))
                          for r in bad[:25])))

    def test_every_page_built(self):
        absent = [r["rel"] for r in results() if r.get("absent")]
        self.assertEqual([], absent[:20], "%d pages have no cache file" % len(absent))

    def test_universal_problems(self):
        self.offenders(lambda r: r["universal"], lambda r: r["universal"][:2],
                       "util.universal_problems")

    def test_fences_balanced(self):
        self.offenders(lambda r: r["unbalanced"], lambda r: "open fence at end of page",
                       "unbalanced fence")

    def test_no_wide_table_rows(self):
        self.offenders(lambda r: r["wide"] and r["rel"] not in WIDE_TABLE_PAGES,
                       lambda r: "%d rows, e.g. line %d is %d columns as shown"
                       % (r["wide_count"], r["wide"][0][0], r["wide"][0][1]),
                       "pipe-table row over %d columns" % cb.WIDE)

    def test_wide_list_is_needed(self):
        by = {r["rel"]: r for r in results()}
        stale = [p for p in WIDE_TABLE_PAGES if p in by and not by[p].get("wide")]
        self.assertEqual([], stale, "listed as wide but every row fits")

    def test_no_padded_table_rows(self):
        self.offenders(lambda r: r["padded"],
                       lambda r: "line %d has a run of %d spaces" % r["padded"][0],
                       "table row padded with more than PAD_MAX (%d) spaces" % cb.PAD_MAX)

    def test_no_chrome(self):
        self.offenders(lambda r: r["chrome"], lambda r: r["chrome"][0],
                       "edit / Run this code / Retrieved from / build token")

    def test_no_backslash_escapes_outside_code(self):
        self.offenders(lambda r: r["escapes"],
                       lambda r: "%d lines, e.g. %d: %s" % (r["escape_count"], r["escapes"][0][0],
                                                            r["escapes"][0][1]),
                       "backslash escape outside code")

    def test_every_declaration_verbatim(self):
        total = sum(r.get("decl_total", 0) for r in results())
        self.assertGreater(total, 10000)
        self.offenders(lambda r: r["decl_lost"],
                       lambda r: "%d of %d, e.g. %s" % (r["decl_lost_count"], r["decl_total"],
                                                        r["decl_lost"][0][:90]),
                       "declaration not found verbatim in a fenced block (%d declarations "
                       "checked)" % total)

    def test_no_text_lost(self):
        """Every word of every content element is on its page, as often."""
        words = sum(r.get("words", 0) for r in results())
        self.assertGreater(words, 2900000)
        self.offenders(lambda r: r["short"],
                       lambda r: "%d of %d words short: %s" % (r["short_count"], r["words"],
                                                               r["short"]),
                       "text lost (%d words checked)" % words)

    def test_text_in_order(self):
        """util.missing_words, in order, on a sample (all pages with
        CPPREF_FULL=1)."""
        todo = [r["rel"] for r in results() if not r.get("absent")
                and (FULL or r["words"] <= SAMPLE_WORDS)]
        if not FULL:
            todo = todo[::max(1, len(todo) // SAMPLE)]
        with concurrent.futures.ProcessPoolExecutor(JOBS) as ex:
            got = list(ex.map(ordered_check, todo, chunksize=4))
        bad = [(rel, words, n) for rel, words, n in got if n]
        if bad:
            self.fail("text out of order or lost on %d of %d pages checked:\n%s" % (
                len(bad), len(todo), "\n".join(
                    "  %s: %d words, %s" % (rel, n, words)
                    for rel, words, n in sorted(bad, key=lambda b: -b[2])[:25])))

    def test_internal_links_resolve(self):
        self.offenders(lambda r: r["dead"],
                       lambda r: "%d, e.g. %s" % (r["dead_count"], r["dead"][0]),
                       "link to a cppreference page that is not in the cache")

    def test_first_line_is_title(self):
        self.offenders(lambda r: not r["first"].startswith("# "), lambda r: r["first"],
                       "page does not start with its title heading")


@unittest.skipUnless(have_build(), "no cppreference build / archive to check")
class IndexInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [l.rstrip("\n").split("\t") for l in read(INDEX).split("\n") if l]

    def test_three_columns(self):
        self.assertEqual([], [r for r in self.rows if len(r) != 3 or not all(r)][:5])

    def test_every_row_has_its_page(self):
        gone = [r for r in self.rows if not os.path.exists(os.path.join(CACHE, sha(r[2]) + ".txt"))]
        self.assertEqual([], gone[:10], "%d index rows without a page" % len(gone))

    def test_every_archive_page_exactly_once(self):
        count = collections.Counter(r[2] for r in self.rows)
        want = set(cb.url_of(p) for p in pages())
        self.assertEqual([], sorted(want - set(count))[:10], "archive pages not in the index")
        self.assertEqual([], sorted(set(count) - want)[:10], "index rows for no archive page")
        self.assertEqual([], [u for u, n in count.items() if n > 1][:10])

    def test_titles_unique_within_category(self):
        seen = collections.Counter((r[0], r[1]) for r in self.rows)
        self.assertEqual([], [k for k, n in seen.items() if n > 1][:10])

    def test_categories_are_browsable(self):
        sizes = collections.Counter(r[0] for r in self.rows)
        self.assertLess(len(sizes), 160)
        big = {c: n for c, n in sizes.items() if n > 300}
        self.assertEqual({}, big, "categories too large to browse")

    def test_categories_are_contiguous(self):
        order = []
        for r in self.rows:
            if not order or order[-1] != r[0]:
                order.append(r[0])
        self.assertEqual(len(order), len(set(order)), "a category appears in two places")

    def test_class_page_before_its_members(self):
        pos = {r[2]: n for n, r in enumerate(self.rows)}
        cat = {r[2]: r[0] for r in self.rows}
        late = []
        for p in pages():
            parent = p.rsplit("/", 1)[0]
            pu, cu = cb.url_of(parent), cb.url_of(p)
            if pu in pos and cu in pos and cat[pu] == cat[cu] and pos[pu] > pos[cu]:
                late.append(p)
        self.assertEqual([], late[:10], "%d members listed before their class page" % len(late))

    def test_titles_are_the_site_titles(self):
        by = {r[2]: r[1] for r in self.rows}
        for rel, want in (
                ("cpp/container/vector/push_back", "std::vector<T,Allocator>::push_back"),
                ("cpp/algorithm/ranges/sort", "std::ranges::sort"),
                ("c/io/fprintf", "printf, fprintf, sprintf, snprintf, printf_s, fprintf_s, "
                                 "sprintf_s, snprintf_s"),
                ("cpp/container/vector", "std::vector"),
                ("cpp/language/lambda", "Lambda expressions (since C++11)")):
            self.assertEqual(want, by[cb.url_of(rel)])

    def test_expected_categories(self):
        cats = set(r[0] for r in self.rows)
        for want in ("C++ language", "C++ keywords", "Preprocessor", "Containers",
                     "Containers: std::vector", "Iterators", "Ranges", "Algorithms", "Strings",
                     "Numerics", "Date and time (chrono)", "Input/output", "Filesystem",
                     "Memory management", "Utilities", "Type support / metaprogramming",
                     "Concepts", "Error handling / diagnostics", "Concurrency (thread, atomic)",
                     "Coroutines", "Named requirements", "Standard library headers",
                     "Compiler support / versions", "Experimental / TS", "C language",
                     "C standard library: input/output", "C standard library: strings"):
            self.assertIn(want, cats)

    def test_vector_category_order(self):
        rows = [r for r in self.rows if r[0] == "Containers: std::vector"]
        titles = [r[1] for r in rows]
        self.assertEqual("std::vector", titles[0])
        # members in the order the class page lists them
        want = ["std::vector<T,Allocator>::vector", "std::vector<T,Allocator>::~vector",
                "std::vector<T,Allocator>::operator=", "std::vector<T,Allocator>::assign"]
        self.assertEqual(want, titles[1:5])
        self.assertLess(titles.index("std::vector<T,Allocator>::at"),
                        titles.index("std::vector<T,Allocator>::push_back"))


# ── search ──────────────────────────────────────────────────────────────────

# name -> a literal `rg -F` over the built pages must find it, and a page
# titled with it must be in the index (the title holds the name as a whole
# token: "printf" matches "printf, fprintf, ...", not "wprintf").
NAMES = """
std::vector push_back emplace_back std::sort std::ranges::sort std::ranges::views::filter
std::unique_ptr std::shared_ptr std::weak_ptr std::make_shared std::make_unique
std::string_view std::basic_string std::string std::optional std::variant std::visit
std::any std::tuple std::pair std::expected std::thread std::jthread std::mutex
std::lock_guard std::unique_lock std::scoped_lock std::shared_mutex std::condition_variable
std::atomic std::atomic_flag std::future std::promise std::async std::packaged_task
std::chrono::steady_clock std::chrono::system_clock std::chrono::duration
std::chrono::time_point std::chrono::duration_cast std::format std::print std::println
std::formatter std::span std::mdspan std::move std::forward std::swap std::exchange
std::array std::deque std::list std::forward_list std::map std::set std::multimap
std::unordered_map std::unordered_set std::stack std::queue std::priority_queue
std::flat_map std::bitset std::function std::bind std::invoke std::reference_wrapper
std::ref std::hash std::less std::plus std::find std::find_if std::for_each std::transform
std::accumulate std::reduce std::copy std::copy_if std::fill std::remove std::remove_if
std::unique std::reverse std::rotate std::partition std::stable_sort std::nth_element
std::lower_bound std::upper_bound std::binary_search std::equal_range std::min std::max
std::minmax std::clamp std::min_element std::max_element std::all_of std::any_of
std::count_if std::iota std::ranges::find std::ranges::for_each std::ranges::transform
std::ranges::copy std::ranges::views::transform std::ranges::views::iota
std::ranges::views::take std::ranges::views::zip std::ranges::to std::ranges::begin
std::ranges::range std::views::filter std::begin std::end std::size std::distance
std::advance std::next std::prev std::back_inserter std::reverse_iterator
std::istream_iterator std::cout std::cin std::cerr std::endl std::getline
std::basic_ostream std::basic_istream std::ifstream std::ofstream std::fstream
std::stringstream std::ostringstream std::setw std::setprecision std::filesystem::path
std::filesystem::directory_iterator std::filesystem::exists std::filesystem::create_directory
std::regex std::regex_match std::regex_search std::regex_replace std::locale
std::to_string std::stoi std::from_chars std::to_chars std::numeric_limits
std::is_same std::enable_if std::decay std::remove_reference std::is_base_of
std::conditional std::void_t std::declval std::integral std::same_as std::convertible_to
std::invocable std::exception std::runtime_error std::logic_error std::out_of_range
std::bad_alloc std::error_code std::terminate std::abort std::exit std::allocator
std::addressof std::launder std::byte std::size_t std::nullptr_t std::initializer_list
std::complex std::valarray std::mt19937 std::uniform_int_distribution std::random_device
std::abs std::sqrt std::pow std::gcd std::midpoint std::numbers::pi std::bit_cast
std::popcount std::source_location std::stacktrace std::generator std::coroutine_handle
std::suspend_always std::strong_ordering std::partial_ordering std::in_place
std::nullopt std::monostate std::get std::tie std::apply std::make_tuple std::make_pair
std::is_constant_evaluated std::unreachable std::to_underlying std::as_const
std::vector<bool> operator<< operator>> operator[] operator== operator<=> operator()
operator= operator new operator delete
constexpr consteval constinit co_await co_yield co_return requires concept static_cast
dynamic_cast const_cast reinterpret_cast decltype noexcept nullptr static_assert
thread_local alignas alignof typename explicit mutable virtual override final
__cpp_lib_ranges __cpp_concepts __cplusplus
printf fprintf snprintf scanf sscanf malloc calloc realloc free memcpy memmove memset
memcmp strlen strcpy strncpy strcat strcmp strncmp strchr strstr strtok strtol strtod
qsort bsearch fopen fclose fread fwrite fgets fputs fseek getchar putchar puts perror
errno assert va_arg va_start setjmp longjmp signal atexit getenv system time clock
strftime difftime isalpha isdigit toupper tolower atoi abs rand srand thrd_create
mtx_lock atomic_load _Generic _Static_assert _Bool restrict offsetof size_t NULL
""".split("\n")
NAMES = [n for line in NAMES for n in re.split(r"\s{1,}", line.strip()) if n]
# multi-word names were split by the whitespace above; join them back
_JOIN = {"operator": ("new", "delete")}
_fixed = []
for n in NAMES:
    if _fixed and _fixed[-1] in _JOIN and n in _JOIN[_fixed[-1]]:
        _fixed.append(_fixed[-1] + " " + n)
        continue
    _fixed.append(n)
NAMES = [n for i, n in enumerate(_fixed)
         if not (n == "operator" and i + 1 < len(_fixed) and _fixed[i + 1].startswith("operator "))]


# A name the library defines but the site has no page titled with (a typedef,
# a constant, a macro): the page that documents it, by its title. The name
# must then be found ON that page.
DOCUMENTED_ON = {
    "std::string": "std::basic_string",
    "std::views::filter": "std::ranges::views::filter",
    "std::ifstream": "std::basic_ifstream",
    "std::ofstream": "std::basic_ofstream",
    "std::fstream": "std::basic_fstream",
    "std::stringstream": "std::basic_stringstream",
    "std::ostringstream": "std::basic_ostringstream",
    "std::regex": "std::basic_regex",
    "std::mt19937": "std::mersenne_twister_engine",
    "std::numbers::pi": "Mathematical constants",
    "std::stacktrace": "std::basic_stacktrace",
    "__cpp_lib_ranges": "Feature testing",
    "__cpp_concepts": "Feature testing",
    "__cplusplus": "Replacing text macros",
}


def title_holds(title, name):
    """`name` is in `title` as a whole token."""
    i = title.find(name)
    while i >= 0:
        before = title[i - 1] if i else " "
        after = title[i + len(name)] if i + len(name) < len(title) else " "
        ident = re.compile(r"[\w]")
        left_ok = not ident.match(before) or not ident.match(name[0])
        right_ok = not ident.match(after) or not ident.match(name[-1])
        if left_ok and right_ok:
            return True
        i = title.find(name, i + 1)
    return False


@unittest.skipUnless(have_build(), "no cppreference build / archive to check")
class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [l.rstrip("\n").split("\t") for l in read(INDEX).split("\n") if l]
        cls.files = [sha(r[2]) + ".txt" for r in cls.rows]

    def rg(self, name):
        """Number of built pages a literal ripgrep finds `name` in."""
        hits = 0
        for i in range(0, len(self.files), 2000):
            p = subprocess.run(["rg", "-F", "-l", "--no-messages", "-e", name, "--"]
                               + self.files[i:i + 2000], cwd=CACHE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            hits += len(p.stdout.split())
        return hits

    def test_at_least_200_names(self):
        self.assertGreaterEqual(len(set(NAMES)), 200)

    def test_ripgrep_finds_every_name(self):
        missing = [n for n in NAMES if self.rg(n) == 0]
        self.assertEqual([], missing)

    def test_every_name_has_a_titled_page(self):
        titles = [r[1] for r in self.rows]
        missing = [n for n in NAMES
                   if not any(title_holds(t, DOCUMENTED_ON.get(n, n)) for t in titles)]
        self.assertEqual([], missing)

    def test_name_is_on_its_own_page(self):
        """The page titled with a name holds the name literally (as rg -F
        would need it), e.g. `operator<<` on the page titled operator<<."""
        bad = []
        for n in NAMES:
            url = next((r[2] for r in self.rows
                        if title_holds(r[1], DOCUMENTED_ON.get(n, n))), None)
            if url is None:
                continue
            # a name documented on another entity's page (std::mt19937 on
            # std::mersenne_twister_engine) is listed there unqualified
            want = n.split("::")[-1] if n in DOCUMENTED_ON else n
            if want not in read(os.path.join(CACHE, sha(url) + ".txt")):
                bad.append((n, url))
        self.assertEqual([], bad)


if __name__ == "__main__":
    unittest.main()
