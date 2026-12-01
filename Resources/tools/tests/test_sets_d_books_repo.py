"""Defect-class checks for the markdown-repo chapter books.

Covers every markdown chapter book: the ones built by mdrepo_build.py from a
documentation repo (the three CodeCrafters courses, linux-insides,
heap-exploitation, ir0nstone, nightmare), linternals-sam4k (sam4k_build.py)
and the two mdBook trees under Resources/docs/rust (mdbook_src_build.py).
The PDF books are covered by test_sets_d_books_pdf.py.  Every
check runs over EVERY chapter of a book, one test method per book per check, so
a failure names the book and the defect class and lists up to 20 offenders as
file:line.

The check functions take a book directory (or a chapter's text) and know no
book, so other modules can reuse them:

    from test_sets_d_books_repo import CHECKS, make_tests
    make_tests(SomeCase, [book_dir, ...])                    # all checks
    make_tests(SomeCase, [book_dir], only=("mustache", ...)) # a subset

Checks (all outside fenced code; inline code spans are ignored too):
    mustache       {{#x}} / {{/x}} / {{^x}} tags, "reader_is_bot"
    liquid         {% tag %} lines (GitBook hint/file/tabs/code, mdBook includes)
    raw_html       any HTML tag or comment: details, summary, figure, table,
                   img, span, div, br, sup, sub, pre, ... (an autolink
                   <https://...> or <me@example.org> is not a tag)
    entities       &#x20; &lt; &amp; ... character references
    escapes        a visible backslash escape in a heading or a table row
    own_site       a link to the book's own published site / repo for something
                   that is a chapter of the book (and any SUMMARY.md link)
    anchors        a "#fragment" on a local chapter link that matches no heading
                   of the target chapter; a bare "#fragment" that matches no
                   heading of its own chapter
    one_h1         exactly one h1, and it is the first heading; no level skip
    fence_lang     a fence info string that is not one lower-case language name
                   from the allow-list
    fence_shape    a closing fence that is not the same run as its opener; a
                   fence still open at the end of the file
    fence_gap      a top-level fence glued to the prose line above or below it
    blank_runs     two or more blank lines in a row
    hard_breaks    a trailing-space hard break (pseudo-lists, or a break that
                   breaks nothing)
    trailing_ws    trailing whitespace on a prose line
    setext         an underlined (setext) heading
    callouts       a "> [!KIND]" marker with a blank ">" line before its body,
                   or an unknown KIND (ruling 3)
plus the four structural checks of test_sets_d_books (universal, targets,
fences, headings), repeated here so this module is a complete gate for its
books.
"""
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
from test_sets_d_books import (DOCS, chapters, read, unbalanced_fence,  # noqa: E402
                               dead_targets, heading_problems)

SHOW = 20

REPO_BOOKS = [
    "books/books-container/build-your-own-docker",
    "books/books-db/build-your-own-sqlite",
    "books/books-vcs/build-your-own-git",
    "books/books-linux/linux-insides",
    "books/books-security/heap-exploitation-dhaval-kapil",
    "books/books-security/ir0nstone-binary-exploitation",
    "books/books-security/nightmare-binary-exploitation",
    "books/books-security/linternals-sam4k",
    "rust/rust-by-example",
    "rust/too-many-lists",
]

# the book's own published copies: a link there for a page that is a chapter
# of the book should be a link to the chapter file
OWN_SITE = {
    "linux-insides": re.compile(
        r"https?://(?:0xax\.gitbooks?\.io/linux-insides/(?:summary|content)\b"
        r"|github\.com/0xAX/linux-insides/(?:blob|tree)/master/(?!CONTRIBUTING|CODE_OF_CONDUCT|LICENSE|contributors|Scripts|\.github)[^)\s]*)"),
    "heap-exploitation-dhaval-kapil": re.compile(
        r"https?://(?:heap-exploitation\.dhavalkapil\.com/[a-z_]+/|github\.com/DhavalKapil/heap-exploitation/blob/master/(?!CONTRIBUTING)[^)\s]*\.md)"),
    "ir0nstone-binary-exploitation": re.compile(
        r"https?://(?:ir0nstone\.gitbook\.io/notes/(?:binexp|types)/|github\.com/ir0nstone/cybersec-notes/blob/master/(?:binexp|types)/[^)\s]*\.md)"),
}

LANGS = {
    "", "asm", "bash", "bibtex", "c", "cmake", "console", "cpp", "csharp", "css",
    "diff", "dockerfile", "gdb", "go", "haskell", "html", "ini", "java",
    "javascript", "json", "ld", "llvm", "lua", "make", "markdown", "nasm",
    "nim", "ocaml", "perl", "php", "powershell", "pycon", "python", "ruby", "rust", "sh",
    "sql", "swift", "text", "toml", "typescript", "xml", "yaml", "zig",
}

_FENCE = re.compile(r"^([ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?)([`~]{3,})(.*)$")
_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*$")
_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>|<!--")
_AUTOLINK = re.compile(r"<(?:[A-Za-z][\w+.-]*:[^<>\s]*|[^<>\s@]+@[^<>\s]+)>")
_ENTITY = re.compile(r"&(?:#x[0-9a-fA-F]+|#\d+|[A-Za-z][A-Za-z0-9]{1,30});")
_ESC = re.compile(r"\\[_*\[\]<>#|$~^=+\-.!(){}&'\"`]")
_LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*(<[^>]*>|(?:[^()\s]|\([^()]*\))*)")
_CALLOUT = re.compile(r"^[ \t]*>[ \t]*\[!(\w+)\]")


def classify(text):
    """[(lineno, line, kind)], kind: 0 prose, 1 opener, 2 code, 3 closer."""
    out, cur = [], None
    for n, ln in enumerate(text.split("\n"), 1):
        m = _FENCE.match(ln)
        if cur is None:
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                cur = m
                out.append((n, ln, 1))
            else:
                out.append((n, ln, 0))
        else:
            s = re.sub(r"^[ \t]*(?:>[ \t]*)*", "", ln).rstrip()
            f = cur.group(2)
            if s and s[0] == f[0] and len(s) >= len(f) and s == s[0] * len(s):
                cur = None
                out.append((n, ln, 3))
            else:
                out.append((n, ln, 2))
    return out


def prose(text):
    """(lineno, line with inline code spans removed) for every prose line."""
    for n, ln, k in classify(text):
        if k == 0:
            yield n, util.strip_code_spans(ln), ln


def slug(heading):
    """GitHub-style anchor for a heading's text."""
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    t = re.sub(r"[`*_\\]", "", t).strip().lower()
    t = re.sub(r"[^\w\- ]", "", t, flags=re.UNICODE)
    return t.replace(" ", "-")


def anchors_of(text):
    out, seen = set(), {}
    for n, bare, ln in prose(text):
        m = _ATX.match(ln)
        if m:
            s = slug(m.group(2))
            k = seen.get(s, 0)
            seen[s] = k + 1
            out.add(s if not k else "%s-%d" % (s, k))
    return out


# ── the checks: fn(path, text, book) -> [(lineno, message)] ─────────────

def chk_mustache(path, text, book):
    return [(n, ln.strip()[:100]) for n, bare, ln in prose(text)
            if re.search(r"\{\{[#^/]?\s*\w+\s*\}\}", bare) or "reader_is_bot" in ln]


def chk_liquid(path, text, book):
    return [(n, ln.strip()[:100]) for n, bare, ln in prose(text)
            if re.search(r"\{%.*?%\}", bare) or re.search(r"\{\{#(?:include|playground|title)\b", bare)]


def chk_raw_html(path, text, book):
    out = []
    for n, bare, ln in prose(text):
        b = _AUTOLINK.sub("", bare)
        b = re.sub(r"\\<", "", b)
        m = _TAG.search(b)
        if m:
            out.append((n, "%s  in: %s" % (m.group(0)[:30], ln.strip()[:90])))
    return out


def chk_entities(path, text, book):
    out = []
    for n, bare, ln in prose(text):
        b = re.sub(r"\]\([^)]*\)", "", bare)        # a URL's own &amp; is the URL
        m = _ENTITY.search(b)
        if m:
            out.append((n, "%s  in: %s" % (m.group(0), ln.strip()[:90])))
    return out


def chk_escapes(path, text, book):
    out = []
    for n, bare, ln in prose(text):
        if _ATX.match(ln) or ln.lstrip().startswith("|"):
            b = re.sub(r"\]\([^)]*\)", "", bare)
            b = b.replace("\\|", "")                 # the one escape a cell needs
            m = _ESC.search(b)
            if m:
                out.append((n, "%s  in: %s" % (m.group(0), ln.strip()[:90])))
    return out


def chk_own_site(path, text, book):
    rx = OWN_SITE.get(os.path.basename(book))
    out = []
    for n, bare, ln in prose(text):
        for m in _LINK.finditer(bare):
            t = m.group(1).strip("<>")
            if re.search(r"(?:^|/)SUMMARY\.md(?:#|$)", t):
                out.append((n, t))
            elif rx and rx.match(t):
                out.append((n, t))
    return out


def chk_anchors(path, text, book):
    out, base = [], os.path.dirname(path)
    own = None
    cache = chk_anchors.cache
    for n, bare, ln in prose(text):
        for m in _LINK.finditer(bare):
            t = m.group(1).strip("<>")
            if "#" not in t or re.match(r"[a-zA-Z][\w+.-]*:", t):
                continue
            p, frag = t.split("#", 1)
            frag = urllib.parse.unquote(frag).lower()
            if not frag:
                continue
            if p:
                full = os.path.join(base, urllib.parse.unquote(p))
                if not full.endswith(".md") or not os.path.isfile(full):
                    continue
                if full not in cache:
                    cache[full] = anchors_of(read(full))
                have = cache[full]
            else:
                if own is None:
                    own = anchors_of(text)
                have = own
            if frag not in have:
                out.append((n, t))
    return out


chk_anchors.cache = {}


def chk_one_h1(path, text, book):
    out, h1, prev, first = [], 0, 0, True
    for n, bare, ln in prose(text):
        m = _ATX.match(ln)
        if not m:
            continue
        lvl = len(m.group(1))
        if first and lvl != 1:
            out.append((n, "first heading is h%d" % lvl))
        if lvl == 1:
            h1 += 1
            if h1 > 1:
                out.append((n, "second h1: %s" % ln.strip()[:80]))
        if prev and lvl > prev + 1:
            out.append((n, "h%d follows h%d" % (lvl, prev)))
        first, prev = False, lvl
    if first:
        out.append((1, "no heading"))
    return out


def chk_fence_lang(path, text, book):
    out = []
    for n, ln, k in classify(text):
        if k == 1:
            info = _FENCE.match(ln).group(3)
            # "``` c" (one space: the library's mdnorm style) reads as "```c"
            if (info[1:] if info.startswith(" ") and info.strip() else info) not in LANGS:
                out.append((n, "info string %r" % info))
    return out


def chk_fence_shape(path, text, book):
    out, opener = [], None
    rows = classify(text)
    for n, ln, k in rows:
        if k == 1:
            opener = (n, _FENCE.match(ln).group(2))
        elif k == 3:
            s = re.sub(r"^[ \t]*(?:>[ \t]*)*", "", ln).rstrip()
            if s != opener[1]:
                out.append((n, "closer %r for opener %r (line %d)" % (s, opener[1], opener[0])))
            opener = None
    if rows and rows[-1][2] in (1, 2):
        out.append((opener[0], "fence never closed"))
    return out


def chk_fence_gap(path, text, book):
    out = []
    rows = classify(text)
    for i, (n, ln, k) in enumerate(rows):
        if k == 1 and not _FENCE.match(ln).group(1) and i and rows[i - 1][1].strip() \
                and rows[i - 1][2] == 0:
            out.append((n, "no blank line above the fence"))
        if k == 3 and not re.match(r"^[ \t>]", ln) and i + 1 < len(rows) and rows[i + 1][1].strip() \
                and rows[i + 1][2] == 0:
            out.append((n, "no blank line below the fence"))
    return out


def chk_blank_runs(path, text, book):
    out, run = [], 0
    rows = classify(text)
    for n, ln, k in rows:
        if k == 0 and not ln.strip():
            run += 1
            if run == 2:
                out.append((n, "run of blank lines"))
        else:
            run = 0
    if text.startswith("\n"):
        out.append((1, "blank first line"))
    if text.endswith("\n\n"):
        out.append((len(rows), "blank last line"))
    if text and not text.endswith("\n"):
        out.append((len(rows), "no final newline"))
    return out


def chk_hard_breaks(path, text, book):
    return [(n, ln.rstrip()[:90]) for n, ln, k in classify(text)
            if k == 0 and ln.endswith("  ") and ln.strip()]


def chk_trailing_ws(path, text, book):
    return [(n, repr(ln[-12:])) for n, ln, k in classify(text)
            if k == 0 and ln != ln.rstrip() and not (ln.endswith("  ") and ln.strip())]


def chk_setext(path, text, book):
    out = []
    rows = [r for r in classify(text)]
    for i, (n, ln, k) in enumerate(rows):
        if (k == 0 and i and re.match(r"^ {0,3}(=+|-{2,})[ \t]*$", ln)
                and rows[i - 1][2] == 0 and rows[i - 1][1].strip()
                and not re.match(r"^\s*([-*+>|#]|\d+[.)]\s)", rows[i - 1][1])
                and (i < 2 or not rows[i - 2][1].strip())):
            out.append((n, "setext underline under: %s" % rows[i - 1][1].strip()[:70]))
    return out


def chk_callouts(path, text, book):
    out = []
    rows = classify(text)
    for i, (n, ln, k) in enumerate(rows):
        m = _CALLOUT.match(ln) if k == 0 else None
        if not m:
            continue
        if m.group(1) not in ("NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"):
            out.append((n, "unknown callout kind %s" % m.group(1)))
        nxt = rows[i + 1][1] if i + 1 < len(rows) else ""
        if not re.match(r"^[ \t]*>[ \t]*\S", nxt):
            out.append((n, "callout marker not followed directly by its body"))
    return out


def chk_universal(path, text, book):
    return [(n, "%s: %s" % (what, line[:100])) for n, what, line in util.universal_problems(text)]


def chk_targets(path, text, book):
    return [(n, "dead target %s" % t) for n, t in dead_targets(path, text)]


def chk_fences(path, text, book):
    n = unbalanced_fence(text)
    return [(n, "fence never closed")] if n else []


def chk_headings(path, text, book):
    return heading_problems(text)


CHECKS = {
    "mustache": chk_mustache,
    "liquid": chk_liquid,
    "raw_html": chk_raw_html,
    "entities": chk_entities,
    "escapes": chk_escapes,
    "own_site": chk_own_site,
    "anchors": chk_anchors,
    "one_h1": chk_one_h1,
    "fence_lang": chk_fence_lang,
    "fence_shape": chk_fence_shape,
    "fence_gap": chk_fence_gap,
    "blank_runs": chk_blank_runs,
    "hard_breaks": chk_hard_breaks,
    "trailing_ws": chk_trailing_ws,
    "setext": chk_setext,
    "callouts": chk_callouts,
    "universal": chk_universal,
    "targets": chk_targets,
    "fences": chk_fences,
    "headings": chk_headings,
}


def run_check(name, book):
    """["rel/path:line: message"] for one check over every chapter of a book."""
    fn, bad = CHECKS[name], []
    for f in chapters(book):
        if not f.endswith(".md"):
            continue
        for n, msg in fn(f, read(f), book):
            bad.append("%s:%d: %s" % (os.path.relpath(f, DOCS), n, msg))
    return bad


def count_all(book):
    """{check: offender count} for a book directory (handy for before/after)."""
    return {name: len(run_check(name, book)) for name in CHECKS}


def make_tests(case, books, only=None, skip=()):
    for book in books:
        bname = re.sub(r"\W", "_", os.path.basename(book))
        for name in (only or CHECKS):
            if name in skip:
                continue

            def test(self, name=name, book=book):
                self.assertTrue(chapters(book), "no chapter files in %s" % book)
                bad = run_check(name, book)
                self.assertEqual(0, len(bad), "%d offenders:\n%s" % (
                    len(bad), "\n".join(bad[:SHOW])))

            setattr(case, "test_%s__%s" % (bname, name), test)


class RepoBooksCase(unittest.TestCase):
    maxDiff = None


make_tests(RepoBooksCase, [os.path.join(DOCS, b) for b in REPO_BOOKS])


class SelfTest(unittest.TestCase):
    """The checks must catch what they claim to (so a green run means something)."""

    BAD = {
        "mustache": "a\n{{#lang_is_rust}}\nx\n{{/lang_is_rust}}\n",
        "liquid": "a\n{% hint style=\"info\" %}\nx\n{% endhint %}\n",
        "raw_html": "a <span style=\"x\">b</span>\n",
        "entities": "a&#x20;\n",
        "escapes": "| `a` | prev\\_size |\n",
        "one_h1": "# a\n\n### b\n",
        "fence_lang": "```C\nx\n```\n",
        "fence_shape": "```c\nx\n````\n",
        "fence_gap": "text\n```\nx\n```\n",
        "blank_runs": "a\n\n\nb\n",
        "hard_breaks": "a  \nb\n",
        "trailing_ws": "a \nb\n",
        "setext": "Title\n=====\n",
        "callouts": "> [!NOTE]\n>\n> body\n",
        "own_site": "[x](https://github.com/0xAX/linux-insides/blob/master/SUMMARY.md)\n",
        "anchors": "# a\n\n[x](#nope)\n",
    }
    GOOD = ("# T\n\nSee <https://example.org> and `<details>` and `{{x}}`.\n\n"
            "> [!NOTE] Rust\n> body\n\n```c\nint a;  \n{{#x}} <b> &amp; {% y %}\n\n\n```\n\n"
            "## S\n\n| a_b | `c\\_d` |\n|-----|--------|\n\n[s](#s)\n")

    def test_bad_samples_are_caught(self):
        for name, text in self.BAD.items():
            self.assertTrue(CHECKS[name]("/nonexistent/x.md", text, "linux-insides"),
                            "%s did not flag its sample" % name)

    def test_good_sample_is_clean(self):
        for name, fn in CHECKS.items():
            if name in ("targets",):
                continue
            self.assertEqual([], fn("/nonexistent/x.md", self.GOOD, "linux-insides"), name)


if __name__ == "__main__":
    unittest.main()
