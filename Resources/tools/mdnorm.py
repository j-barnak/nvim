#!/usr/bin/env python3
"""Normalise the frozen markdown of the :Docs library, verified by pandoc.

    mdnorm.py [--check] [--jobs N] [--report FILE] [--paranoid] PATH...

PATH is a file or a directory (walked for *.md, *.markdown and *.txt). Files
are rewritten in place; --check computes everything and writes nothing. As a
library:  from mdnorm import normalise;  new_text, report = normalise(text).

Why this exists. Resources/docs/.webcache is `pandoc -f html -t gfm-raw_html`
output, and the viewer shows that markdown AS TEXT (a markdown buffer, never a
rendered page), with a ripgrep search over the same bytes. pandoc's writer
escapes every character that MIGHT be markup, because it cannot know where its
output will be pasted: `\\_\\_init\\_\\_`, `arr\\[0\\]`, `char \\*p`, `\\#include`,
`-\\>`. In a rendered page those backslashes vanish. Here they are what the
reader sees, and they make a literal search for `__init__` miss. The same goes
for link titles ("(in Python v3.14)" hover text), the `&nbsp;` paragraphs pandoc
writes where it would have written an HTML comment, zero-width characters, and
indented code blocks (which the markdown highlighter shows as prose).

The contract is that nothing is ever lost or altered, and the judge of that is
pandoc itself, not a regex: every change is accepted only if `pandoc -f gfm
-t json` of the result is the same document as before. "Same" is a NORMALISED
AST: adjacent Str/Space merged, link and image titles ignored, heading ids
ignored (they are derived from the text), source positions dropped, and TeX
math read as its dollar-delimited source text (see norm_list); everything
else - block structure, emphasis, links and their destinations, tables, lists,
code - must be identical. When a whole-file attempt is not the same document,
the offending changes are found by delta debugging (the differing AST nodes
carry source lines, so each failing region is bisected independently and one
pandoc call tests one hypothesis per region) and only the maximal safe subset
is kept. A file ends up verified or untouched.

Stages, in order. All of them work only outside fenced code, indented code,
raw HTML blocks, YAML front matter, link reference definitions and inline code
spans; the first four of those are located from pandoc's own source positions
(`-f gfm+sourcepos`), not guessed.

  A  intended removals. Link/image titles; `[\\[source\\]](u)` -> `[source](u)`;
     a paragraph that is only `&nbsp;`; zero-width characters, soft hyphens and
     NULs; rustdoc's "Copy item path" / "Expand description". These DO change
     the document, so both sides are first put through the AST-level equivalent
     of each removal (canon()) and must then be identical. That is stricter
     than comparing the multiset of visible words: it also proves no block or
     inline structure moved. A title may run over several lines (a
     bibliography's hover text); one left open on a heading or table row is
     not a title when read back, and stays. A lone `&nbsp;` whose removal
     would change structure (it is all that keeps an indented code block out
     of the list above it) fails the check on the first pass and goes on the
     second, once stage 8 has fenced that block. Zero-width characters are
     removed from a URL that is merely written out, never from the
     destination of an explicit link.
  U  backslash unescape. A whitespace-delimited token loses its escapes when
     the document parses the same without them. A token that needs them even
     standing alone (`\\_\\_init\\_\\_` would be bold, `vector\\<int\\>` would be an
     HTML tag) and is code-like becomes an inline code span instead, compared
     with Code treated as plain text; never inside emphasis or link text, and
     in an aligned table only when it fits the cell. A Sphinx signature such
     as `\\_\\_init\\_\\_(*project*,` is taken apart at its brackets and commas so
     the name can be. A token that only needs them because of
     its neighbours (`\\*really bad\\*`, a `1\\.` or `\\#` at the start of a line)
     keeps them, and so does every other token on that line with the same
     delimiter character: `*really bad\\*` would be worse than what was there.
     Only pandoc's own escapes are candidates (see ESC_ANY); an author's
     literal backslash (`\\\\;`, `C:\\\\_tmp`) keeps the escape that makes it
     one backslash. A placeholder of several words (`\\<cpu number\\>,...`) is
     one token. Neighbours alike: when a token became a code span, the same
     kind of token on the lines around it in the same block becomes one too
     (a list of `<user>@<host>` URLs reads alike). `\\$x\\$` becomes the formula
     `$x$` (MathJax source), but never when the formula would be a shell
     variable (`$prefix$file`, `$HOME/bin:$`): see NOT_TEX_RE.
  M  (before U) a `\\$...\\$` formula whose TeX has backslashes of its own
     (`\\$\\$ a,\\\\; b \\$\\$`) goes as one unit: dollars and escapes together.
  8  indented code blocks become fenced ones, text byte-identical (checked
     against the CodeBlock text in the AST before the file is even re-parsed),
     labelled only when unambiguous: a `>>> ` doctest is python, a `$ ` prompt
     (or a `# ` root prompt before a known command) is console.

After the last stage the whole result is parsed once more and compared with
the stage-A document end to end; --paranoid adds a comparison of the original
file with the result that shares none of the bookkeeping in between.

Pipe tables stay aligned: a cell that shrinks is padded back, and then every
column of a touched table is narrowed by the slack all its rows share.

Not markdown, so never touched: a page whose source URL is a .pdf/.txt/.ps
(pdftotext output behind a `# title` line - its backslashes and its layout
indentation are content), any file with a form feed, and *.txt outside
.webcache (the PDF-derived chapter books). Also skipped: CRLF files and
anything that is not UTF-8.

A .tsv given explicitly gets only rustdoc's "Copy item path" stripped from its
title columns (never the URL column); directories are not searched for .tsv.

Idempotent: a second run changes nothing.

Cost. Practically all of it is pandoc (Python is a few percent), so the
number of parses is what is kept down: a text already parsed in this run is
not parsed again (the end-to-end check of a result the search accepted whole
is the candidate it last tested), the code-span checks read emphasis from
the plain parse they need anyway, and a second run over a clean file stops at
the regex gate with no pandoc call at all.
"""
import argparse
import collections
import concurrent.futures
import difflib
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata

sys.setrecursionlimit(20000)

PANDOC = "pandoc"

# The characters pandoc's gfm writer backslash-escapes, measured against pandoc
# 3.7 (`-f html -t gfm-raw_html`): the ten of ESC_ANY wherever they stand; `+`
# and `-` only at the start of a block (here: of a whitespace-delimited token);
# `.` and `)` only after the digits of what would be a list number; `(` and
# `)` around a number or roman numeral (`\(1\)`, `\(II\)`: a fancy list marker
# to pandoc); `!` only before a `[`. Those are the ONLY escapes this tool ever
# removes. Any other backslash before punctuation (`\{`, `\;`, `\%`, `\(x\)`,
# a `\.` in mid-sentence) was not written by pandoc: it is the author's own
# backslash (TeX, a regex, a Windows path) or somebody's hand-written
# markdown, and it is never stripped.
#
# A literal backslash arrives as `\\` (webextract protects it; pandoc writes
# it doubled). Before a character that is not ASCII punctuation the second
# backslash is not needed (`C:\\tmp` is `C:\tmp`, `\\n` is `\n`: CommonMark only
# reads a backslash as an escape before punctuation) and goes. Before
# punctuation it IS needed and stays: `48\\%`, `a,\\; b \\{x\\}`, `C:\\_tmp`. The
# viewer conceals the first backslash of an escape, so the reader sees the one
# backslash the author wrote, and the search accepts either form; the stored
# bytes are correct markdown and pandoc reads back exactly the author's text.
ESC_ANY = frozenset("_*[]<>#|$~`")
ESC_SET = frozenset("_*[]<>#|$~`+-.()!")       # every character that can be one (docs_lint.py)
ASCII_PUNCT = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")

ZW_CHARS = "\u200b\u200c\u200d\u2060\ufeff\u00ad\x00"
ZW_RE = re.compile("[" + ZW_CHARS + "]")
ZW_TABLE = {ord(c): None for c in ZW_CHARS}

# CommonMark fences, as in webextract.py's clean mode: a block closes only on a
# fence of the same character, at least as long, with no info string; the
# prefix admits blockquote markers and (on the opening line) a list marker.
FENCE_RE = re.compile(r"^([ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)*)([`~]{3,})(.*)$")
REFDEF_RE = re.compile(r"^ {0,3}\[[^\]]+\]:(\s|$)")
POS_RE = re.compile(r"(\d+):(\d+)-(\d+):(\d+)")
URLISH_RE = re.compile(r"\]\((?:[^()\s]|\([^()\s]*\))*\)")
# `[\[source\]](url)`: Sphinx viewcode / rustdoc chrome brackets, by name. NOT
# `[\[1\]](#id)` or `[\[friis\]](#friis)`: those are docutils footnote and
# citation references, whose brackets are the site's own label (ruling 1).
BRACKET_WORDS = ("source", "src", "docs")
BRACKET_LINK_RE = re.compile(r"(?<!\\)\[\\\[(%s)\\\]\]\((?!#)" % "|".join(BRACKET_WORDS))
BRACKET_TEXT_RE = re.compile(r"\[(?:%s)\]" % "|".join(BRACKET_WORDS))
CHROME_HEAD_RE = re.compile(r"^(#{1,6}[ \t].*?)[ \t\u00a0]*Copy item path[ \t]*$")
PRECHECK_RE = re.compile(
    r"\\[_*\[\]<>#|$~`+\-.)!\\]"                # an escape, or an escaped backslash
    r"|\]\((?:<[^>\n]*>|(?:[^()\s]|\([^()\s]*\))*)[ \t]+[\"'(]"   # a link title
    r"|(?m:^[ \t>]*&nbsp;[ \t]*$)"                # a lone &nbsp;
    r"|[" + ZW_CHARS + "]"
    r"|Copy item path|(?m:^Expand description$)")

# What a MathJax formula never is: a bare identifier of three characters or
# more ($prefix$, $HOME$) or, with no TeX command in it, something holding a
# path's `/` or a `:` ($HOME/bin:$). See norm_list.
NOT_TEX_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{2,}|[^\\]*[/:][^\\]*")

BUDGET = 80          # pandoc calls one delta-debugging search may spend
# Where the code-span rewrite must not put a span. Strong is not here: a code
# span inside bold is legal and reads well (**`__X__` is ...**); inside
# emphasis it is not wanted (a Sphinx parameter, `*\*\*kwargs*`, stays).
BAD_CODE_PARENTS = frozenset(("Emph", "Strikeout", "Link", "Image",
                              "Underline", "Superscript", "Subscript"))


class PandocError(Exception):
    pass


def pandoc_json(text, sourcepos=False):
    """One pandoc call per parse; the document goes in on stdin."""
    p = subprocess.run([PANDOC, "-f", "gfm+sourcepos" if sourcepos else "gfm", "-t", "json"],
                       input=text.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise PandocError(p.stderr.decode("utf-8", "replace")[:300])
    return json.loads(p.stdout)


# ---------------------------------------------------------------------------
# The normalised AST.
#
# A node is N(t, pos, c): pandoc's tag, the 1-based (first, last) source lines
# it covers when the parse was made with +sourcepos, and a list of children.
# Text is a plain str. With +sourcepos pandoc wraps every Str in a Span and
# every attribute-less block in a Div, both tagged wrapper=1; those are spliced
# out and their position handed to what they wrapped, so a sourcepos parse and
# a plain parse of one document normalise to the same tree (eq() ignores pos).
# ---------------------------------------------------------------------------
class N:
    __slots__ = ("t", "pos", "c")

    def __init__(self, t, pos, c):
        self.t, self.pos, self.c = t, pos, c

    def __repr__(self):
        return "N(%s,%r,%r)" % (self.t, self.pos, self.c)


def parse_pos(s):
    """'file@3:5-5:1;5:5-6:1' -> (first line, last line). An end of L:1 means
    'up to the start of line L', i.e. the node ends on L-1."""
    lo = hi = None
    for a, _b, c, d in POS_RE.findall(s):
        a, c, d = int(a), int(c), int(d)
        if d == 1 and c > a:
            c -= 1
        lo = a if lo is None or a < lo else lo
        hi = c if hi is None or c > hi else hi
    return None if lo is None else (lo, hi)


def union(p, q):
    if p is None:
        return q
    if q is None:
        return p
    return (min(p[0], q[0]), max(p[1], q[1]))


def _is_attr(x):
    return (len(x) == 3 and type(x[0]) is str and type(x[1]) is list and type(x[2]) is list
            and all(type(k) is str for k in x[1])
            and all(type(k) is list and len(k) == 2 and type(k[0]) is str for k in x[2]))


def _attr(a):
    """-> (pos of the LAST data-pos, is_wrapper, cleaned attr). A code block in
    a list item carries two data-pos entries, the item's and then its own."""
    pos, wrapper, kv = None, False, []
    for k, v in a[2]:
        if k == "data-pos":
            pos = parse_pos(v)
        elif k == "wrapper":
            wrapper = True
        else:
            kv.append((k, v))
    return pos, wrapper, (a[0], tuple(a[1]), tuple(kv))


def norm_list(xs, loose, cbattr, acc):
    """Normalise a JSON list. `loose` turns inline Code into plain text (the
    code-span rewrite is then invisible); `cbattr` False drops CodeBlock
    attributes (the indented -> fenced + label rewrite is then invisible).
    acc is a one-element list accumulating the union of positions seen, so a
    node with no position of its own (a table cell's Plain) takes its
    children's."""
    out = []
    text_last = False
    for x in xs:
        tx = type(x)
        if tx is dict:
            t = x.get("t")
            if t is None:
                out.append(N("map", None, [[k, norm_list([x[k]], loose, cbattr, acc)] for k in sorted(x)]))
                text_last = False
                continue
            c = x.get("c")
            if t == "Str" or t == "Space":
                s = c if t == "Str" else " "
                if text_last:
                    out[-1] += s
                else:
                    out.append(s)
                    text_last = True
                continue
            if t == "Math":
                # TeX math reads as its own source text, `$x_i$`. A MathJax
                # page's `$x_i$` arrives here as `\\$x\\_i\\$` (pandoc escaped
                # the dollars of what was plain text to it); without its
                # escapes that is a Math node whose TeX is the very same
                # characters. Nothing else is equated: `$x\\_i$` is the TeX
                # `x\\_i` and compares unequal.
                # A display formula written over several lines (`$$`, the TeX,
                # `$$`: ruling 8) is the same text with the same line breaks.
                d = "$$" if c[0].get("t") == "DisplayMath" else "$"
                if NOT_TEX_RE.fullmatch(c[1]):
                    # `$prefix$file`, `$HOME/bin:$PATH`: a shell variable
                    # that reads as a formula once its escapes go. It is not
                    # the text it came from; it stays a node of its own, so
                    # freeing those dollars fails the comparison.
                    out.append(N("Math", None, [d, c[1]]))
                    text_last = False
                    continue
                for q, piece in enumerate((d + c[1] + d).split("\n")):
                    if q:
                        out.append(N("SoftBreak", None, []))
                        text_last = False
                    if piece:
                        if text_last:
                            out[-1] += piece
                        else:
                            out.append(piece)
                            text_last = True
                continue
            if t == "Code":
                pos, _w, _a = _attr(c[0])
                acc[0] = union(acc[0], pos)
                if loose:
                    if text_last:
                        out[-1] += c[1]
                    else:
                        out.append(c[1])
                        text_last = True
                    continue
                out.append(N("Code", pos, [c[1]]))
                text_last = False
                continue
            if t == "Span" or t == "Div":
                pos, wrapper, a = _attr(c[0])
                sub = [None]
                inner = norm_list(c[1], loose, cbattr, sub)
                pos = pos or sub[0]
                acc[0] = union(acc[0], pos)
                if wrapper:
                    for n in inner:
                        if type(n) is N:
                            if n.pos is None:
                                n.pos = pos
                    # splice, still merging text across the wrapper boundary
                    for n in inner:
                        if type(n) is str and text_last:
                            out[-1] += n
                        else:
                            out.append(n)
                            text_last = type(n) is str
                    continue
                out.append(N(t, pos, [a, inner]))
                text_last = False
                continue
            sub = [None]
            if t == "Link" or t == "Image":
                pos, _w, a = _attr(c[0])
                kids = [a, norm_list(c[1], loose, cbattr, sub), c[2][0]]  # title dropped
            elif t == "Header":
                pos, _w, _a = _attr(c[1])
                kids = [c[0], norm_list(c[2], loose, cbattr, sub)]        # id dropped
            elif t == "CodeBlock":
                pos, _w, a = _attr(c[0])
                kids = [a, c[1]] if cbattr else [c[1]]
            elif c is None:
                pos, kids = None, []
            elif type(c) is list:
                pos = None
                if c and type(c[0]) is list and _is_attr(c[0]):
                    pos, _w, a = _attr(c[0])
                    kids = [a] + norm_list(c[1:], loose, cbattr, sub)
                else:
                    kids = norm_list(c, loose, cbattr, sub)
            else:
                pos, kids = None, [c]
            pos = pos or sub[0]
            acc[0] = union(acc[0], pos)
            out.append(N(t, pos, kids))
            text_last = False
        elif tx is list:
            if _is_attr(x):
                pos, _w, a = _attr(x)
                acc[0] = union(acc[0], pos)
                out.append(a)
            else:
                out.append(norm_list(x, loose, cbattr, acc))
            text_last = False
        else:
            out.append((x,) if tx is str else x)   # a scalar string, kept apart from text
            text_last = False
    return out


def norm_doc(j, loose=False, cbattr=True):
    acc = [None]
    return N("Doc", None, [norm_list([j.get("meta", {})], loose, cbattr, acc),
                           norm_list(j["blocks"], loose, cbattr, acc)])


def annotate(a, b):
    """Copy source positions from b (a +sourcepos parse) onto a (a plain parse
    of the same text), as far down as the two trees have the same shape."""
    ta = type(a)
    if ta is N:
        if type(b) is N and a.t == b.t:
            a.pos = b.pos
            annotate(a.c, b.c)
    elif ta is list and type(b) is list and len(a) == len(b):
        for x, y in zip(a, b):
            annotate(x, y)


def base_tree(plain, sp, loose=False, cbattr=True):
    """The tree every candidate is compared against: the PLAIN parse, carrying
    the positions of the +sourcepos parse. Both are needed. Positions are what
    lets a failure be blamed on lines; but +sourcepos is not quite the same
    parser (a task-list item `- [ ] x` comes back as two Plain blocks, the
    checkbox and the text, where the plain parse has one), and a candidate
    compared against such a tree would fail on lines it never touched. So
    like is only ever compared with like: plain against plain."""
    t = norm_doc(plain, loose, cbattr)
    annotate(t, norm_doc(sp, loose, cbattr))
    return t


def eq(a, b):
    ta = type(a)
    if ta is not type(b):
        return False
    if ta is N:
        return a.t == b.t and eq(a.c, b.c)
    if ta is list:
        if len(a) != len(b):
            return False
        for x, y in zip(a, b):
            if not eq(x, y):
                return False
        return True
    return a == b


def fingerprint(x):
    tx = type(x)
    if tx is N:
        return hash((x.t, fingerprint(x.c)))
    if tx is list:
        return hash(tuple([fingerprint(k) for k in x]))
    return hash(x)


def deep_pos(x):
    if type(x) is N:
        return x.pos
    pos = None
    if type(x) is list:
        for k in x:
            pos = union(pos, deep_pos(k))
    return pos


def diff(a, b, ppos, out):
    """Collect the source-line ranges (of the deepest positioned node) where
    two normalised trees differ; None stands for 'somewhere, position unknown'.
    Block lists of different length are aligned (common prefix and suffix,
    then difflib over fingerprints), so a paragraph that became a heading on
    line 75 and another on line 634 blame those two lines and not the 560
    between them."""
    ta = type(a)
    if ta is not type(b):
        out.append(ppos)
    elif ta is N:
        pos = union(a.pos, b.pos) or ppos
        if a.t != b.t:
            out.append(pos)
        else:
            diff(a.c, b.c, pos, out)
    elif ta is list:
        if len(a) == len(b):
            for x, y in zip(a, b):
                if type(x) is list:
                    # a table row or a list item: no position of its own
                    sub = []
                    diff(x, y, None, sub)
                    if sub:
                        here = None
                        for p in sub:
                            if p is None:
                                if here is None:
                                    here = union(deep_pos(x), deep_pos(y)) or ppos
                                p = here
                            out.append(p)
                else:
                    diff(x, y, ppos, out)
            return
        n = min(len(a), len(b))
        i = 0
        while i < n and eq(a[i], b[i]):
            i += 1
        j = 0
        while j < n - i and eq(a[-1 - j], b[-1 - j]):
            j += 1
        ma, mb = a[i:len(a) - j], b[i:len(b) - j]
        if not any(deep_pos(x) for x in ma) or len(ma) * len(mb) > 4000000:
            out.append(union(deep_pos(ma), deep_pos(mb)) or ppos)
            return
        sm = difflib.SequenceMatcher(None, [fingerprint(x) for x in ma],
                                     [fingerprint(x) for x in mb], autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            xa, xb = ma[i1:i2], mb[j1:j2]
            if len(xa) == len(xb):
                diff(xa, xb, ppos, out)
                continue
            pos = union(deep_pos(xa), deep_pos(xb))
            if pos is None:                 # pure insertion: blame the neighbours
                pos = union(deep_pos(ma[i1 - 1]) if i1 else None,
                            deep_pos(ma[i2]) if i2 < len(ma) else None)
            out.append(pos or ppos)
    elif a != b:
        out.append(ppos)


def merge_ranges(rs):
    rs = sorted(rs)
    out = []
    for lo, hi in rs:
        if out and lo <= out[-1][1]:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return out


def _autolink(k):
    """A link that is just its own URL written out (pandoc's gfm reader gives
    a bare URL no class to tell it by)."""
    if k.t != "Link":
        return False
    inl, url = k.c[1], k.c[2]
    return len(inl) == 1 and type(inl[0]) is str and \
        (inl[0] == url or "mailto:" + inl[0] == url or "http://" + inl[0] == url)


def canon(x):
    """Stage A at the AST level, applied to BOTH trees before they are
    compared: strip zero-width characters from text, `[source]` link text ->
    `source` (the words of BRACKET_WORDS, never a link to a #fragment), drop the heading's trailing "Copy item path", drop a paragraph that
    is only U+00A0 or "Expand description". Dropping the &nbsp; pandoc put
    between two lists lets them re-parse as one list, loose where they were
    tight, so adjacent lists of a kind are joined and Plain reads as Para: the
    only two structural facts this comparison gives up."""
    if type(x) is N:
        kids = x.c
        if x.t == "Plain":
            x.t = "Para"
        if x.t in ("Link", "Image", "Header"):
            canon(kids[1])              # kids[2] of a link is its URL: left alone
        elif x.t not in ("Code", "CodeBlock"):
            canon(kids)
        if x.t == "Link":
            inl = kids[1]
            if len(inl) == 1 and type(inl[0]) is str and BRACKET_TEXT_RE.fullmatch(inl[0]) \
                    and not kids[2].startswith("#"):
                inl[0] = inl[0][1:-1]
        elif x.t == "Header":
            inl = kids[1]
            if inl and type(inl[-1]) is str and inl[-1].rstrip().endswith("Copy item path"):
                inl[-1] = inl[-1].rstrip()[:-len("Copy item path")].rstrip()
                if not inl[-1]:
                    inl.pop()
    elif type(x) is list:
        flat = False
        for i, k in enumerate(x):
            tk = type(k)
            if tk is str:
                x[i] = k.translate(ZW_TABLE)
            elif tk is N or tk is list:
                canon(k)
                if tk is N and _autolink(k):
                    flat = True
        if flat:
            # A bare URL reads as its text. `https://<ZWSP>doi.<ZWSP>org/x` is
            # loose text; with the zero-width characters gone it is an
            # autolink to the whole URL (and, as the text of an explicit link,
            # one link nested in another). Same characters either way, which
            # is all that is compared here.
            out = []
            for k in x:
                for y in (k.c[1] if type(k) is N and _autolink(k) else [k]):
                    if type(y) is str and out and type(out[-1]) is str:
                        out[-1] += y
                    else:
                        out.append(y)
            x[:] = out
        elif any(type(k) is str for k in x):
            out = []
            for k in x:                 # re-join text a dropped character split
                if type(k) is str and out and type(out[-1]) is str:
                    out[-1] += k
                else:
                    out.append(k)
            x[:] = out
        # a zero-width character that stood alone between two spaces, or at
        # the end of a paragraph after one, leaves only the space behind
        for i, k in enumerate(x):
            if type(k) is str and ("  " in k or i == 0 or i == len(x) - 1):
                k = re.sub(r" {2,}", " ", k)
                if i == 0:
                    k = k.lstrip(" ")
                if i == len(x) - 1:
                    k = k.rstrip(" ")
                x[i] = k
        if any(type(k) is str and not k for k in x):
            x[:] = [k for k in x if not (type(k) is str and not k)]
        if any(type(k) is N and k.t == "Para" for k in x) or \
                sum(1 for k in x if type(k) is N and k.t in ("BulletList", "OrderedList")) > 1:
            out = []
            for k in x:
                if type(k) is N and k.t == "Para" and (not k.c or (
                        len(k.c) == 1 and type(k.c[0]) is str
                        and k.c[0].strip(" ") in ("\u00a0", "Expand description", ""))):
                    continue
                if out and type(k) is N and type(out[-1]) is N and k.t == out[-1].t:
                    p = out[-1]
                    if k.t == "BulletList":
                        p.c.extend(k.c)
                        p.pos = union(p.pos, k.pos)
                        continue
                    if k.t == "OrderedList" and eq(p.c[0][1:], k.c[0][1:]):
                        p.c[1].extend(k.c[1])
                        p.pos = union(p.pos, k.pos)
                        continue
                out.append(k)
            x[:] = out
    return x


# ---------------------------------------------------------------------------
# Source positions straight from the JSON: where the code is.
# ---------------------------------------------------------------------------
def collect_blocks(j):
    """-> (code blocks [(l0, c0, l1, classes, text)], raw-HTML line ranges)."""
    codes, raws = [], []
    stack = [j["blocks"]]
    while stack:
        x = stack.pop()
        if type(x) is list:
            stack.extend(x)
        elif type(x) is dict:
            t = x.get("t")
            c = x.get("c")
            if t == "CodeBlock":
                segs = None
                for k, v in c[0][2]:
                    if k == "data-pos":
                        segs = POS_RE.findall(v)
                if segs:
                    l0, c0 = int(segs[0][0]), int(segs[0][1])
                    l1, d = int(segs[-1][2]), int(segs[-1][3])
                    if d == 1 and l1 > l0:
                        l1 -= 1
                    codes.append((l0, c0, l1, c[0][1], c[1]))
            elif t == "Div" and c[1] and type(c[1][0]) is dict and c[1][0].get("t") == "RawBlock":
                for k, v in c[0][2]:
                    if k == "data-pos":
                        p = parse_pos(v)
                        if p:
                            raws.append(p)
            elif c is not None:
                stack.append(c)
    codes.sort()
    return codes, raws


def code_contexts(j):
    """Counter of the text of every inline Code that sits inside emphasis or a
    link: where the code-span rewrite must not put one. By text, not line, so
    the plain parse a candidate is compared with answers it too (a span whose
    text also stands, legitimately, in emphasis elsewhere is refused: the
    cautious side)."""
    found = collections.Counter()

    def walk(x, bad):
        if type(x) is list:
            for y in x:
                walk(y, bad)
        elif type(x) is dict:
            t = x.get("t")
            if t == "Code":
                if bad:
                    found[x["c"][1]] += 1
                return
            c = x.get("c")
            if c is not None:
                walk(c, bad or t in BAD_CODE_PARENTS)
    walk(j["blocks"], False)
    return found


def bad_spots(j):
    """{0-based line: [(start col, end col)]} of the text inside emphasis or a
    link, from the +sourcepos parse: where a token must not become a code
    span. Decided before any candidate is parsed, so one such token cannot
    take a span elsewhere with the same text down with it."""
    found = {}
    stack = [(j["blocks"], False)]
    while stack:
        x, bad = stack.pop()
        if type(x) is list:
            stack.extend((y, bad) for y in x)
        elif type(x) is dict:
            t = x.get("t")
            c = x.get("c")
            if t == "Span" and bad and c[1] and type(c[1][0]) is dict and c[1][0].get("t") == "Str":
                for k, v in c[0][2]:
                    if k == "data-pos":
                        for a, b, cc, d in POS_RE.findall(v):
                            if a == cc:
                                found.setdefault(int(a) - 1, []).append((int(b) - 1, int(d) - 1))
            if c is not None and t != "Code":
                stack.append((c, bad or t in BAD_CODE_PARENTS))
    return found


def collect_math(j):
    """{0-based line: [(start col, end col)]} of every TeX formula, from the
    +sourcepos parse. What is inside one is TeX, not markdown: its backslashes
    are never touched."""
    found = {}
    stack = [j["blocks"]]
    while stack:
        x = stack.pop()
        if type(x) is list:
            stack.extend(x)
        elif type(x) is dict:
            c = x.get("c")
            if x.get("t") == "Span" and c[1] and type(c[1][0]) is dict and c[1][0].get("t") == "Math":
                for k, v in c[0][2]:
                    if k == "data-pos":
                        for a, b, cc, d in POS_RE.findall(v):
                            a, b, cc, d = int(a), int(b), int(cc), int(d)
                            for ln in range(a, cc + 1):
                                found.setdefault(ln - 1, []).append(
                                    (b - 1 if ln == a else 0, d - 1 if ln == cc else 1 << 30))
            elif c is not None:
                stack.append(c)
    return found


def count_nodes(j, tag):
    n = 0
    stack = [j["blocks"]]
    while stack:
        x = stack.pop()
        if type(x) is list:
            stack.extend(x)
        elif type(x) is dict:
            if x.get("t") == tag:
                n += 1
            elif x.get("c") is not None:
                stack.append(x["c"])
    return n


def count_code(j):
    return count_nodes(j, "Code")


# ---------------------------------------------------------------------------
# Line-level scanning.
# ---------------------------------------------------------------------------
LIST_RE = re.compile(r"([-*+]|\d{1,9}[.)])( +|$)")


def classify(lines):
    """One letter per line, without pandoc: 'f' a fence line, 'c' inside a
    fenced block, 'i' an indented code line, 'b' blank, 'p' anything else.

    This is the cheap view (the pre-check that decides whether a file is worth
    a pandoc call, and docs_lint.py); the rewriting stages take the code
    blocks from pandoc's own source positions instead. It still has to know
    about list items, because the same eight spaces are code after a paragraph
    and a nested paragraph inside a list, and about indented code, because a
    Python traceback's `~~~` underline inside an indented block is not a
    fence (taking it for one hid the rest of a 2000-line page from the first
    version of this tool). Blockquote markers are peeled off first."""
    out = []
    ch, width = "", 0
    stack = []                 # content indents of the open list items
    prev = "b"
    for raw in lines:
        line = raw
        while True:            # peel `>` markers
            st = line.lstrip(" ")
            if st.startswith(">") and len(line) - len(st) < 4:
                line = st[1:]
                if line.startswith(" "):
                    line = line[1:]
            else:
                break
        if ch:
            m = FENCE_RE.match(line) if ch * 3 in line else None
            if m and m.group(2)[0] == ch and len(m.group(2)) >= width and not m.group(3).strip() \
                    and not m.group(1).strip():
                ch, width = "", 0
                out.append("f")
            else:
                out.append("c")
            prev = "c"
            continue
        if not line.strip():
            out.append("b")
            if prev != "i":
                prev = "b"
            else:
                prev = "ib"
            continue
        exp = line.expandtabs(4)
        ind = len(exp) - len(exp.lstrip(" "))
        if prev in ("b", "ib"):
            while stack and ind < stack[-1]:
                stack.pop()
        base = stack[-1] if stack else 0
        if ind >= base + 4 and prev in ("b", "i", "ib"):
            out.append("i")
            prev = "i"
            continue
        body = exp[ind:]
        m = LIST_RE.match(body)
        while m and ind < base + 4:
            # a list item (possibly several markers on one line: "- 1. x")
            while stack and ind < stack[-1]:
                stack.pop()
            gap = len(m.group(2))
            stack.append(ind + len(m.group(1)) + (gap if 1 <= gap <= 4 else 1))
            ind = ind + len(m.group(0))
            body = body[len(m.group(0)):]
            base = stack[-1]
            m = LIST_RE.match(body) if gap <= 4 else None
        if body.startswith(("```", "~~~")):
            m = FENCE_RE.match(body)
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                ch, width = m.group(2)[0], len(m.group(2))
                out.append("f")
                prev = "c"
                continue
        out.append("p")
        prev = "p"
    return out


def fence_mask(lines):
    """True for every line classify() takes for code."""
    return [c in "fci" for c in classify(lines)]


def code_spans(line):
    """[(start, end)] of the inline code spans on one line, CommonMark rules: a
    run of n backticks closes on the next run of exactly n; a backslash escapes
    outside a span and is literal inside one."""
    if "`" not in line:
        return ()
    spans = []
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\":
            i += 2
            continue
        if ch != "`":
            i += 1
            continue
        j = i
        while j < n and line[j] == "`":
            j += 1
        width = j - i
        k = j
        close = -1
        while k < n:
            if line[k] == "`":
                e = k
                while e < n and line[e] == "`":
                    e += 1
                if e - k == width:
                    close = e
                    break
                k = e
            else:
                k += 1
        if close < 0:
            i = j
        else:
            spans.append((i, close))
            i = close
    return spans


def in_spans(spans, p):
    for s, e in spans:
        if s <= p < e:
            return True
    return False


def dwidth(s):
    """Display width, the way a monospaced editor (and pandoc, which aligned
    these tables) counts it."""
    if s.isascii():
        return len(s)
    w = 0
    for ch in s:
        if unicodedata.combining(ch):
            continue
        w += 2 if unicodedata.east_asian_width(ch) in "WF" else 1
    return w


def is_blank(line):
    return not line.strip(" \t>")


def is_table_row(line):
    """A pipe-table row, also inside a blockquote or a list item."""
    s = line.strip(" \t").lstrip("> \t")
    return s.startswith("|") and s.endswith("|") and len(s) > 1


DELIM_CELL_RE = re.compile(r" ?:?-+:? ?")


def delim_cells(line):
    """The cells of a delimiter row (`|---|:--|`), or None when it is not one."""
    p = pipes(line)
    if len(p) < 2:
        return None
    cells = [line[p[k] + 1:p[k + 1]] for k in range(len(p) - 1)]
    return cells if all(DELIM_CELL_RE.fullmatch(c) for c in cells) else None


def pipes(line):
    """Offsets of the cell-separating pipes of a table row."""
    out = []
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "|":
            out.append(i)
        i += 1
    return out


def repad(old, new, cols=None):
    """A table row whose cell changed width: give the cell back (or take from)
    its trailing spaces so its closing pipe stays in its column. cols limits
    that to the pipes known to line up with a neighbouring row."""
    po, pn = pipes(old), pipes(new)
    if len(po) != len(pn) or len(po) < 2:
        return new
    out = [new[:pn[0]]]
    for k in range(len(pn) - 1):
        co = old[po[k]:po[k + 1]]
        cn = new[pn[k]:pn[k + 1]]
        d = dwidth(co) - dwidth(cn)
        if cols is not None and (k + 1) not in cols:
            pass
        elif d > 0:
            cn += " " * d
        elif d < 0:
            spare = len(cn) - len(cn.rstrip(" ")) - 1
            if spare > 0:
                cn = cn[:len(cn) - min(spare, -d)]
        out.append(cn)
    out.append(new[pn[-1]:])
    return "".join(out)


def find_tables(lines, skip):
    """-> (tables, padcols). tables {line: (first, last)} are the fully aligned
    pipe tables, every row's pipes in the same display columns: those may have
    their columns narrowed. padcols {line: set of pipe numbers} is the weaker,
    per-cell fact that a pipe lines up with the same pipe of the row above or
    below; it is what decides whether a changed cell is padded back. Tables
    built by compact_tables.py have no such pipes and stay compact; the x86
    tables from align_tables.py are aligned except where one long cell
    overflows the column cap, and keep every column that was aligned."""
    tables, padcols = {}, {}
    i, n = 0, len(lines)
    while i < n:
        if skip[i] or not is_table_row(lines[i]):
            i += 1
            continue
        j = i
        while j < n and not skip[j] and is_table_row(lines[j]):
            j += 1
        if j - i >= 2:
            cols = [[dwidth(lines[k][:p]) for p in pipes(lines[k])] for k in range(i, j)]
            delim = delim_cells(lines[i + 1])
            if delim is not None and all(len(c.strip(" ")) <= 4 for c in delim):
                # A compact table (pandoc's `| a | b |` under `|----|----|`,
                # written when a row is too long to align; compact_tables.py's
                # `|---|---|`): every cell is its text and one space each
                # side. pandoc's aligned tables have at least five dashes
                # (a column is three wide or more). Two neighbouring rows
                # whose pipes happen to line up are not a column; nothing is
                # padded here, ever.
                i = j
                continue
            if len(cols[0]) >= 2 and all(c == cols[0] for c in cols):
                for k in range(i, j):
                    tables[k] = (i, j - 1)
            if delim is not None:
                # the delimiter row is the ruler: a pipe is aligned when it
                # stands where the delimiter row's pipe stands
                ref = cols[1]
                for r, c in enumerate(cols):
                    same = {x for x in range(1, len(c)) if x < len(ref) and ref[x] == c[x]}
                    if same:
                        padcols[i + r] = same
            else:
                for r, c in enumerate(cols):
                    near = [cols[q] for q in (r - 1, r + 1) if 0 <= q < len(cols)]
                    same = {x for x in range(1, len(c)) if any(x < len(o) and o[x] == c[x] for o in near)}
                    if same:
                        padcols[i + r] = same
        i = j
    return tables, padcols


def shrink_table(rows):
    """Narrow every column of an aligned table by the slack ALL its rows have:
    trailing spaces beyond one (then leading ones, for a right-aligned column),
    dashes beyond five on the delimiter row. Whitespace only."""
    ps = [pipes(r) for r in rows]
    ncol = len(ps[0]) - 1
    if any(len(p) - 1 != ncol for p in ps) or ncol < 1:
        return rows
    cells = [[r[p[k] + 1:p[k + 1]] for k in range(ncol)] for r, p in zip(rows, ps)]

    def slack(c):
        if DELIM_CELL_RE.fullmatch(c):
            # never under five characters: pandoc's own minimum for an aligned
            # table (a column is at least three wide, `| +   |` under `|-----|`
            # whatever its text), and what tells one from a compact table on
            # the next run. A column narrows only as far as pandoc would have
            # laid it out for the unescaped text.
            return max(0, min(c.count("-") - 1, len(c) - 5)), "d"
        if not c.strip(" "):
            return max(0, len(c) - 2), "e"
        lead = len(c) - len(c.lstrip(" "))
        trail = len(c) - len(c.rstrip(" "))
        return max(0, trail - 1) + max(0, lead - 1), "c"

    changed = False
    for k in range(ncol):
        cut = min(slack(row[k])[0] for row in cells)
        if cut <= 0:
            continue
        changed = True
        for row in cells:
            c = row[k]
            kind = slack(c)[1]
            if kind == "d":
                i = c.index("-")
                row[k] = c[:i] + c[i + cut:]
            elif kind == "e":
                row[k] = c[cut:]
            else:
                trail = len(c) - len(c.rstrip(" "))
                t = min(cut, max(0, trail - 1))
                c = c[:len(c) - t] if t else c
                row[k] = c[cut - t:]
    if not changed:
        return rows
    return [r[:p[0] + 1] + "|".join(row) + r[p[-1]:] for r, p, row in zip(rows, ps, cells)]


# ---------------------------------------------------------------------------
# The delta-debugging search shared by every stage.
# ---------------------------------------------------------------------------
def dd_search(units, line_of, check, budget=BUDGET, kin=None):
    """Find a maximal subset of `units` that check() accepts.

    check(active) -> (ok, failing line ranges or None, units to reject outright).
    The first call tries everything. After a failure every failing line range
    (widened by a line either side: a paragraph's damage can surface on the
    next one) becomes a group of its own, holding the failing units halved and
    then whatever else is still pending inside that range, so that one region
    only ever has one chunk under test while different regions are tested in
    the same pandoc call. A lone unit in a failing range is rejected, together
    with kin(unit): the units that must share its fate (the other half of a
    delimiter pair). Units under test outside every failing range are accepted.
    -> (accepted, rejected {unit: why}, calls).
    """
    accepted, rejected = set(), {}
    groups = [[list(units)]] if units else []
    calls = 0
    clean = True

    def reject(u, why):
        rejected[u] = why
        if kin is not None:
            for v in kin(u):
                if v not in rejected:
                    rejected[v] = "paired"
                    accepted.discard(v)

    while groups:
        if calls >= budget:
            for g in groups:
                for chunk in g:
                    for u in chunk:
                        rejected.setdefault(u, "budget")
            break
        tested = []
        for g in groups:
            tested.extend(g.pop(0))
        groups = [g for g in groups if g]
        ok, ranges, veto = check(accepted | set(tested))
        calls += 1
        if veto:
            for u, why in veto.items():
                rejected[u] = why
            rest = [u for u in tested if u not in veto]
            if rest:
                groups.append([rest])
            clean = False
            continue
        if ok:
            accepted.update(tested)
            continue
        clean = False
        ranges = None if (ranges is None or None in ranges) else merge_ranges(ranges)
        wide = merge_ranges([(lo - 1, hi + 1) for lo, hi in ranges]) if ranges else []

        def bucket_of(u):
            ln = line_of(u)
            for k, (lo, hi) in enumerate(wide):
                if lo <= ln <= hi:
                    return k
            return -1

        buckets = collections.OrderedDict()
        outside = []
        for u in tested:
            k = bucket_of(u)
            if k < 0:
                outside.append(u)
            else:
                buckets.setdefault(k, []).append(u)
        if buckets:
            accepted.update(outside)
        else:
            # Nothing under test sits where the damage is. Either the blame is
            # misplaced, or a unit accepted earlier (because it was outside
            # that round's failing ranges) is the real culprit; a bad accepted
            # set would condemn every unit tested after it, so settle it now.
            if accepted:
                ok2, r2, _v = check(set(accepted))
                calls += 1
                if not ok2:
                    r2 = None if (r2 is None or None in r2) else merge_ranges(r2)
                    evict = [u for u in accepted if r2 is not None
                             and any(lo - 5 <= line_of(u) <= hi + 5 for lo, hi in r2)] or list(accepted)
                    for u in evict:
                        accepted.discard(u)
                        reject(u, "needed")
                    groups.append([[u for u in tested if u not in rejected]])
                    groups = [[c for c in g if c] for g in groups]
                    groups = [g for g in groups if g]
                    continue
            buckets[-1] = list(tested)
        # pending work inside a failing range joins that range's group
        fresh = {k: [] for k in buckets}
        rest_groups = []
        for g in groups:
            keep = []
            for chunk in g:
                stay = []
                moved = collections.OrderedDict()
                for u in chunk:
                    k = bucket_of(u) if -1 not in buckets else -1
                    if k in buckets:
                        moved.setdefault(k, []).append(u)
                    else:
                        stay.append(u)
                for k, us in moved.items():
                    fresh[k].append(us)
                if stay:
                    keep.append(stay)
            if keep:
                rest_groups.append(keep)
        groups = rest_groups
        for k, s in buckets.items():
            if len(s) == 1:
                reject(s[0], "needed")
                q = fresh[k]
            else:
                h = len(s) // 2
                q = [s[:h], s[h:]] + fresh[k]
            if q:
                groups.append(q)
        if kin is not None:
            groups = [[[u for u in c if u not in rejected] for c in g] for g in groups]
            groups = [[c for c in g if c] for g in groups]
            groups = [g for g in groups if g]
    if not clean and accepted:
        # the accepted set was assembled over several calls; prove it whole
        for _ in range(4):
            ok, ranges, _veto = check(set(accepted))
            calls += 1
            if ok:
                break
            ranges = None if (ranges is None or None in ranges) else merge_ranges(ranges)
            bad = [u for u in accepted
                   if ranges is None or any(lo <= line_of(u) <= hi for lo, hi in ranges)]
            if not bad:
                bad = list(accepted)
            for u in bad:
                accepted.discard(u)
                rejected[u] = "needed"
            if not accepted:
                break
        else:
            for u in accepted:
                rejected[u] = "unverified"
            accepted = set()
    return accepted, rejected, calls


# ---------------------------------------------------------------------------
# Stage A: intended removals, one unit per changed line.
# ---------------------------------------------------------------------------
class AUnit:
    """One changed line. `delete` drops it as a paragraph of its own (with one
    of the blank lines around it); `extra` are the following lines it absorbed
    (the rest of a link title that ran over several lines), dropped alone."""
    __slots__ = ("line", "new", "delete", "stats", "extra")

    def __init__(self, line, new, delete, stats, extra=()):
        self.line, self.new, self.delete, self.stats, self.extra = line, new, delete, stats, extra


def _dest_end(line, p):
    """End of a link destination starting at p, or -1."""
    n = len(line)
    if p < n and line[p] == "<":
        q = p + 1
        while q < n and line[q] not in "<>":
            q += 2 if line[q] == "\\" else 1
        return q + 1 if q < n and line[q] == ">" else -1
    depth, q = 0, p
    while q < n:
        ch = line[q]
        if ch == "\\":
            q += 2
            continue
        if ch in " \t":
            break
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        q += 1
    return q if q > p and depth == 0 else -1


def _opened(line, i, spans):
    """Does the `]` at i close a `[` opened earlier on this line?"""
    depth, k = 0, i - 1
    while k >= 0:
        c = line[k]
        if c in "[]" and not (k > 0 and line[k - 1] == "\\") and not in_spans(spans, k):
            if c == "]":
                depth += 1
            elif depth == 0:
                return True
            else:
                depth -= 1
        k -= 1
    return False


def open_title(line, spans):
    """A link title that starts on this line and does not end on it:
    `[6](#bjornerj15 "Nikolaj Bjørner and Mikolás Janota.` (a bibliography
    hover text whose HTML title attribute had newlines in it).
    -> (end of the destination, closing character) or None."""
    body = line.lstrip(" \t>")
    if body.startswith("|") or re.match(r"#{1,6}[ \t]", body):
        # A heading or a table row is one line by definition. A "title" left
        # open on one is not a title: pandoc wrote the link, but read back it
        # is literal text followed by a new paragraph. Visible text; kept.
        return None
    n = len(line)
    i = line.find("](")
    while i >= 0:
        if not (i > 0 and line[i - 1] == "\\") and not in_spans(spans, i):
            e = _dest_end(line, i + 2)
            if 0 < e < n and line[e] in " \t":
                q = e
                while q < n and line[q] in " \t":
                    q += 1
                close = {'"': '"', "'": "'", "(": ")"}.get(line[q]) if q < n else None
                if close:
                    r = q + 1
                    while r < n and line[r] != close:
                        r += 2 if line[r] == "\\" else 1
                    if r >= n:
                        return (e, close) if _opened(line, i, spans) else None
        i = line.find("](", i + 2)
    return None


def close_title(lines, start, close, skip):
    """Where an open title ends: -> (line index, offset just past its `)`)."""
    for j in range(start, min(start + 16, len(lines))):
        ln = lines[j]
        if skip[j] or is_blank(ln):
            return None
        r = 0
        while r < len(ln) and ln[r] != close:
            r += 2 if ln[r] == "\\" else 1
        if r < len(ln):
            r += 1
            while r < len(ln) and ln[r] in " \t":
                r += 1
            return (j, r + 1) if r < len(ln) and ln[r] == ")" else None
    return None


def strip_titles(line, spans):
    """`[text](dest "title")` -> `[text](dest)`, for every title form
    ("..", '..', (..)), balanced parentheses in dest, <..> dests, and images."""
    out, last, n, count = [], 0, len(line), 0
    i = line.find("](")
    while i >= 0:
        nxt = i + 2
        bs = 0
        while i - bs - 1 >= 0 and line[i - bs - 1] == "\\":
            bs += 1
        if bs % 2 == 0 and not in_spans(spans, i):
            e = _dest_end(line, i + 2)
            if e > 0 and e < n and line[e] in " \t":
                q = e
                while q < n and line[q] in " \t":
                    q += 1
                close = {'"': '"', "'": "'", "(": ")"}.get(line[q]) if q < n else None
                if close:
                    r = q + 1
                    while r < n and line[r] != close:
                        r += 2 if line[r] == "\\" else 1
                    if r < n:
                        r += 1
                        while r < n and line[r] in " \t":
                            r += 1
                        if r < n and line[r] == ")" and _opened(line, i, spans):
                            out.append(line[last:e])
                            last = r
                            count += 1
                            nxt = r
        i = line.find("](", nxt)
    if not count:
        return line, 0
    out.append(line[last:])
    return "".join(out), count


def outside(line, protect, fn):
    """Apply fn to the stretches of line not covered by the protect spans."""
    if not protect:
        return fn(line)
    out, last = [], 0
    for s, e in sorted(protect):
        if s < last:
            continue
        out.append(fn(line[last:s]))
        out.append(line[s:e])
        last = e
    out.append(fn(line[last:]))
    return "".join(out)


def stage_a_units(lines, skip, padcols):
    units = []
    n = len(lines)
    i = -1
    while i + 1 < n:
        i += 1
        line = lines[i]
        if skip[i]:
            continue
        stats = collections.Counter()
        body = line.strip(" \t>")
        if body == "&nbsp;" or line == "Expand description":
            if (i == 0 or is_blank(lines[i - 1])) and (i == n - 1 or is_blank(lines[i + 1])):
                stats["nbsp_para" if body == "&nbsp;" else "chrome"] += 1
                units.append(AUnit(i, line[:len(line) - len(line.lstrip(" \t>"))].rstrip(" \t") if ">" in line else "",
                                   True, stats))
                continue
        new = line
        first, extra = i, []
        if "](" in new:
            # titles that run over several lines: pull the text after the
            # title's `)` up onto this line and drop the lines in between
            while True:
                ot = open_title(new, code_spans(new))
                ct = close_title(lines, i + 1, ot[1], skip) if ot else None
                if not ct:
                    break
                j, off = ct
                new = new[:ot[0]] + ")" + lines[j][off:]
                extra.extend(range(i + 1, j + 1))
                stats["link_title"] += 1
                i = j
        if ZW_RE.search(new):
            # Not inside an explicit link's destination: that would change
            # where the link goes. In a URL that is merely written out
            # (`https://<ZWSP>doi.<ZWSP>org/...`, LaTeXML's line-break hints)
            # they are exactly the damage this rule is for.
            protect = list(code_spans(new)) + [m.span() for m in URLISH_RE.finditer(new)]
            before = len(new)
            new = outside(new, protect, lambda s: s.translate(ZW_TABLE))
            stats["zero_width"] += before - len(new)
        if "](" in new:
            spans = code_spans(new)
            new, c = strip_titles(new, spans)
            stats["link_title"] += c
            if "[\\[" in new:
                spans = code_spans(new)
                cnt = [0]

                def sub(m, spans=spans, cnt=cnt):
                    if in_spans(spans, m.start()):
                        return m.group(0)
                    cnt[0] += 1
                    return "[" + m.group(1) + "]("
                new = BRACKET_LINK_RE.sub(sub, new)
                stats["bracket_link"] += cnt[0]
        if "Copy item path" in new:
            m = CHROME_HEAD_RE.match(new)
            if m:
                new = m.group(1)
                stats["chrome"] += 1
        if new != line or extra:
            if first in padcols and not extra:
                new = repad(line, new, padcols[first])
            units.append(AUnit(first, new, False, +stats, tuple(extra)))
    return units


# ---------------------------------------------------------------------------
# Stage M: `\$tex\$` whose TeX has backslashes of its own, one unit per formula.
# ---------------------------------------------------------------------------
class MUnit:
    r"""A formula pandoc wrote as text: `\$\$ a,\\; b \$\$`. Stage U can free the
    dollars of `\$x\_i\$` token by token, because each step leaves the same
    text; it cannot do this one, where the dollars may only go together with
    every escape between them (read as text the source `a,\\; b` is the TeX
    `a,\; b`; inside a formula nothing is an escape, so the source must then
    say `a,\; b` itself). edits: [(line, start, end, new text)]."""
    __slots__ = ("line", "edits")

    def __init__(self, line, edits):
        self.line, self.edits = line, edits


UNESC_RE = re.compile(r"\\([!-/:-@\[-`{-~])")


def stage_m_units(lines, skip):
    units = []
    opened = None                   # (line, start, end, "$" | "$$")
    for i, line in enumerate(lines):
        if skip[i] or is_blank(line):
            opened = None
            continue
        if "\\$" not in line:
            if opened and (opened[3] == "$" or i - opened[0] > 40):
                opened = None
            continue
        spans = code_spans(line)
        k, n = 0, len(line)
        lit = -1                    # where the last escaped backslash ended
        while k < n:
            if line[k] != "\\":
                k += 1
                continue
            if line[k + 1:k + 2] != "$" or in_spans(spans, k) or k == lit:
                # `\\\$`: the author wrote `\$`, a dollar sign and no delimiter
                if line[k + 1:k + 2] == "\\":
                    lit = k + 2
                k += 2
                continue
            d = (i, k, k + 4, "$$") if line.startswith("\\$", k + 2) else (i, k, k + 2, "$")
            k = d[2]
            if opened is None or opened[3] != d[3]:
                opened = d
                continue
            a, opened = opened, None
            if a[0] == i:
                inner = line[a[2]:d[1]]
                if "\\\\" not in inner or "`" in inner:
                    continue
                edits = [(i, a[1], d[2], a[3] + UNESC_RE.sub(r"\1", inner) + a[3])]
            else:
                body = lines[a[0] + 1:i]
                if not any("\\\\" in x for x in [lines[a[0]][a[2]:], line[:d[1]]] + body) \
                        or any("`" in x for x in body):
                    continue
                edits = [(a[0], a[1], len(lines[a[0]]), a[3] + UNESC_RE.sub(r"\1", lines[a[0]][a[2]:]))]
                for q in range(a[0] + 1, i):
                    edits.append((q, 0, len(lines[q]), UNESC_RE.sub(r"\1", lines[q])))
                edits.append((i, 0, d[2], UNESC_RE.sub(r"\1", line[:d[1]]) + a[3]))
            units.append(MUnit(a[0], edits))
        if opened and opened[3] == "$":
            opened = None           # an inline formula does not cross a line
    return units


def apply_m(lines, units):
    t = list(lines)
    todo = collections.defaultdict(list)
    for u in units:
        for e in u.edits:
            todo[e[0]].append(e)
    for ln, es in todo.items():
        x = t[ln]
        for _l, a, b, new in sorted(es, key=lambda e: -e[1]):
            x = x[:a] + new + x[b:]
        t[ln] = x
    return t


# ---------------------------------------------------------------------------
# Stage U: backslash escapes, one unit per whitespace-delimited token.
# ---------------------------------------------------------------------------
class UUnit:
    __slots__ = ("line", "s", "e", "tok", "plain", "wrapped", "chars", "n", "why", "escs")

    def __init__(self, line, s, e, tok, plain, wrapped, chars, n, escs=()):
        self.line, self.s, self.e, self.tok, self.plain = line, s, e, tok, plain
        self.wrapped, self.chars, self.n, self.why = wrapped, chars, n, None
        self.escs = escs            # [(offset in the line, what it becomes)]


# `*word*` with literal stars is prose (a footnote mark, "*really*" typed in a
# mail); `_word_` and `__word__` are identifiers or placeholders and become code.
PROSE_EMPH_RE = re.compile(r"(\*{1,3})[^\W\d_][\w'’-]*\1")
QUOTES = "\"'“”‘’"


def wrap_form(tok, items, in_table):
    """The token rewritten as an inline code span, or None when it is not
    identifier- or code-like. items is [(char, kind)] with kind 'e' for a
    candidate escape, 'b' for an escaped backslash whose escape can go, 'x'
    for one that must stay (or an escaped pipe in a table), 'k' for a
    backslash pandoc did not write, '' for a bare character; inside a code
    span every one of them is the bare character."""
    i, j = 0, len(items)

    def bare(k, chars):
        return items[k][1] == "" and items[k][0] in chars

    def wraps_whole(i, j):
        # is items[i] a "(" whose partner is items[j-1]? `(Thread.__init__())`
        depth = 0
        for k in range(i, j):
            if items[k][1] == "" and items[k][0] == "(":
                depth += 1
            elif items[k][1] == "" and items[k][0] == ")":
                depth -= 1
                if depth == 0:
                    return k == j - 1
        return False

    while j - i > 1:
        core = items[i:j]
        opens = sum(1 for c, _k in core if c == "(")
        closes = sum(1 for c, _k in core if c == ")")
        if bare(j - 1, ".,;:!?"):
            j -= 1
        elif bare(i, "(") and j - i > 2 and wraps_whole(i, j):
            i += 1
            j -= 1
        elif bare(j - 1, ")") and closes > opens:
            j -= 1
        elif bare(i, "(") and opens > closes:
            i += 1
        elif bare(i, QUOTES):
            i += 1
        elif bare(j - 1, QUOTES):
            j -= 1
        elif bare(i, "*"):
            i += 1               # the delimiters of the bold the token stands in
        elif bare(j - 1, "*"):
            j -= 1
        else:
            break
    core = items[i:j]
    text = "".join(c for c, _k in core)
    if not any(k == "e" for _c, k in core) or len(text) > 120:
        return None
    if any(k == "k" for _c, k in core):
        return None          # somebody's own `\;`: a code span would drop the backslash
    if "`" in text or not any(c.isalnum() for c in text):
        return None
    for idx, (c, k) in enumerate(core):
        if k == "" and (c in "[]*<>$~" or (c == "|" and in_table)
                        or (c == "_" and idx in (0, len(core) - 1))):
            return None      # live markup of its own: a link, emphasis, math
    if "](" in text or re.fullmatch(r"\d+[.)]", text) or PROSE_EMPH_RE.fullmatch(text):
        return None
    if in_table and "|" in text:
        return None          # a pipe splits the cell even inside a code span
    pre = "".join(("\\" + c if k else c) for c, k in items[:i])
    post = "".join(("\\" + c if k else c) for c, k in items[j:])
    return pre + "`" + text + "`" + post


# a line's prefix (blockquote markers, a list marker) and a token of a synopsis
SYNOPSIS_HEAD_RE = re.compile(r"(?:[ \t]*>)*[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?")
SYNOPSIS_TOK_RE = re.compile(r"\\<[^`]*\\>[.,;:]?")
# `\<cpu number\>`, `PodmanPy/\<Code Version\>`: a placeholder of several words
PLACEHOLDER_RE = re.compile(r"\\<[A-Za-z][\w.+-]*(?: [\w.+…-]+){1,3}\\>")


def stage_u_units(lines, skip, kept, math=None):
    units = []
    try:
        from md_unescape import _code_like, _ACPI
    except ImportError:
        _code_like, _ACPI = None, None
    for i, line in enumerate(lines):
        if skip[i] or "\\" not in line:
            continue
        if _code_like is not None and (_code_like(line) or _ACPI.search(line)):
            # a code statement written as prose (an API page's example,
            # 'Aml *sb = aml_scope("\\_SB");'): its backslashes may be the
            # author's own (ruling 13: they survive every pass); an ACPI name
            # ("\\_SB.PCI0") is left for md_unescape, which makes it code
            kept["escape kept: code-like prose line"] += line.count("\\")
            continue
        spans = code_spans(line)
        table = is_table_row(line)
        tex = math.get(i, ()) if math else ()
        taken = []
        if "\\<" in line and not table:
            # The unit is the whole run of text around the placeholder, where
            # a space inside another placeholder does not end it:
            # `\<cpu number\>,...,\<cpu number\>` is one token, not two halves.
            # Nor does a space before a word that closes a bracket it never
            # opened (`\<cpu number\>-cpu number\>:`, the page's own typo).
            phs = [(m.start(), m.end()) for m in PLACEHOLDER_RE.finditer(line)]

            def joined(p):
                if not line[p].isspace() or any(x <= p < y for x, y in phs):
                    return True
                nxt = re.match(r"\S*", line[p + 1:]).group(0)
                c, o = nxt.find("\\>"), nxt.find("\\<")
                return c >= 0 and (o < 0 or c < o)

            def run_at(a, b):
                while a > 0 and joined(a - 1):
                    a -= 1
                while b < len(line) and joined(b):
                    b += 1
                return a, b

            def add(a, b, probe):
                if any(in_spans(spans, q) for q in (a, probe, b - 1)) or \
                        any(x < b and a < y for x, y in list(tex) + taken):
                    return
                u = _unit(line, i, a, b, spans, table, None)
                if u is not None and u.wrapped is not None:
                    units.append(u)
                    taken.append((a, b))

            # A synopsis line: nothing but placeholders separated by spaces
            # (`\<tag\> \<command\> \<arg1 arg2 …\>`) is one span.
            head = SYNOPSIS_HEAD_RE.match(line).end()
            toks, k = [], head
            while k < len(line):
                a, b = run_at(k, k + 1) if not line[k].isspace() else (k, k + 1)
                if not line[k].isspace():
                    toks.append(line[max(a, head):b])
                k = b
            if len(toks) >= 2 and all(SYNOPSIS_TOK_RE.fullmatch(t) for t in toks):
                add(head, len(line.rstrip()), head)
            for m in PLACEHOLDER_RE.finditer(line):
                if any(x <= m.start() < y for x, y in taken):
                    continue
                a, b = run_at(m.start(), m.end())
                add(a, b, m.start())
        for m in re.finditer(r"\S+", line):
            if "\\" not in m.group(0):
                continue
            if (tex or taken) and any(x < m.end() and m.start() < y for x, y in list(tex) + taken):
                continue
            u = _unit(line, i, m.start(), m.end(), spans, table, kept)
            if u is None:
                continue
            if u.wrapped is None and re.search(r"[()\[\],]", u.tok):
                # `\_\_init\_\_(*project*,` or `\_\_weakref\_\_[source](url)`: as a
                # whole it is neither safe to unescape nor code-like, but the
                # name before the bracket is. Take it apart at the unescaped
                # brackets and commas and let each piece stand for itself.
                cuts, k, e = [m.start()], m.start(), m.end()
                while k < e:
                    if line[k] == "\\":
                        k += 2
                        continue
                    if line[k] in "()[]," and not in_spans(spans, k):
                        cuts += [k, k + 1]
                    k += 1
                cuts.append(e)
                parts = []
                for a, b in zip(cuts, cuts[1:]):
                    if b > a and "\\" in line[a:b]:
                        v = _unit(line, i, a, b, spans, table, None)
                        if v is not None:
                            parts.append(v)
                if len(parts) > 1 or (parts and parts[0].wrapped is not None):
                    for v in parts:
                        units.extend(_explode(v, line))
                    continue
            units.extend(_explode(u, line))
    return units


def _explode(u, line):
    """A token that cannot become a code span and holds escapes of more than
    one kind (`%s/\\|x\\|/\\<code\\>/`) is decided escape by escape: the pipes
    go even where the angle brackets must stay. Escapes of one kind still
    stand or fall together, on the whole line (kin() in _normalise)."""
    if u.wrapped is not None or len({POISON.get(c, c) for c in u.chars}) < 2:
        return [u]
    return [UUnit(u.line, p, p + 2, line[p:p + 2], ch, None, frozenset(ch), 1) for p, ch in u.escs]


LISTNUM_RE = re.compile(r"(?:^|[ \t>|])\d{1,9}$")
# A number or a roman numeral of two letters or more between escaped
# parentheses; never one letter, which is what TeX's `\(x\)` looks like.
_PAREN_LABEL = r"(?:\d{1,9}|[ivxlcdm]{2,6}|[IVXLCDM]{2,6})"
PAREN_NUM_RE = re.compile(r"\\\(" + _PAREN_LABEL + r"\\\)")
PAREN_NUM_END_RE = re.compile(r"\\\(" + _PAREN_LABEL + r"$")


def is_pandoc_escape(line, p):
    """Is the backslash at line[p] one pandoc's writer puts there (see ESC_ANY)?
    Everything else before punctuation is somebody's own backslash."""
    nx = line[p + 1] if p + 1 < len(line) else ""
    if nx in ESC_ANY:
        return True
    if nx == "+" or nx == "-":
        return p == 0 or line[p - 1] in " \t"
    if nx == "(":
        # `\(1\)`, `\(II\)`: what pandoc's writer takes for a fancy list marker
        return PAREN_NUM_RE.match(line, p) is not None
    if nx == ")" and PAREN_NUM_END_RE.search(line, max(0, p - 12), p):
        return True
    if nx == "." or nx == ")":
        return LISTNUM_RE.search(line, max(0, p - 10), p) is not None
    if nx == "!":
        return line.startswith(("[", "\\["), p + 2)
    return False


def _unit(line, i, s, e, spans, table, kept):
    tok = line[s:e]
    items, plain, chars, n, k = [], [], set(), 0, 0
    escs = []
    coded = False
    while k < len(tok):
        ch = tok[k]
        if in_spans(spans, s + k):
            coded = True
            items.append((ch, ""))
            plain.append(ch)
            k += 1
            continue
        if ch == "\\" and k + 1 < len(tok):
            nx = tok[k + 1]
            if nx == "\\":
                # An escaped backslash: the author's own. Its escape goes only
                # where what follows is not punctuation (and is not the end of
                # the line: `\` there is a hard break).
                p = s + k + 2
                if p < len(line) and line[p] not in ASCII_PUNCT and not in_spans(spans, p):
                    items.append(("\\", "b"))
                    plain.append("\\")
                    chars.add("\\")
                    escs.append((s + k, "\\"))
                    n += 1
                else:
                    items.append(("\\", "x"))
                    plain.append("\\\\")
                k += 2
                continue
            if is_pandoc_escape(line, s + k):
                if nx == "|" and table:
                    if kept is not None:
                        kept["escape kept: a pipe inside a table cell"] += 1
                    items.append((nx, "x"))
                    plain.append("\\" + nx)
                else:
                    items.append((nx, "e"))
                    plain.append(nx)
                    chars.add(nx)
                    escs.append((s + k, nx))
                    n += 1
                k += 2
                continue
            if nx in ASCII_PUNCT:
                # not pandoc's: kept, and the token is never rewritten around it
                items.append((nx, "k"))
                plain.append("\\" + nx)
                k += 2
                continue
        items.append((ch, ""))
        plain.append(ch)
        k += 1
    if not n:
        return None
    # A token that keeps an escaped backslash (a regex, TeX, `C:\\_tmp`) is
    # never made a code span: its neighbours with nothing but such
    # backslashes cannot be, and a list of them must read alike.
    wrapped = None if coded or ("\\", "x") in items else wrap_form(tok, items, table)
    return UUnit(i, s, e, tok, "".join(plain), wrapped, frozenset(chars), n, escs)


# token -> does it parse the same without its escapes, standing alone?
_ISO = {}


def isolation(units):
    """One pandoc call pair classifies every not-yet-seen token of a file: each
    is put in a paragraph of its own ("x TOKEN x"), escaped and unescaped, and
    the two documents are compared paragraph by paragraph. The answers are
    cached for the life of the worker process; `\\_\\_init\\_\\_` is asked once."""
    todo = []
    seen = set()
    for u in units:
        key = (u.tok, u.plain)
        if key not in _ISO and key not in seen:
            seen.add(key)
            todo.append(key)
    if not todo:
        return
    try:
        a = norm_doc(pandoc_json("\n\n".join("x " + t + " x" for t, _p in todo))).c[1]
        b = norm_doc(pandoc_json("\n\n".join("x " + p + " x" for _t, p in todo))).c[1]
    except PandocError:
        a = b = []
    if len(a) == len(todo) and len(b) == len(todo):
        for key, x, y in zip(todo, a, b):
            _ISO[key] = eq(x, y)
    else:
        # a token broke out of its paragraph; ask one at a time
        for t, p in todo:
            try:
                _ISO[(t, p)] = eq(norm_doc(pandoc_json("x " + t + " x")), norm_doc(pandoc_json("x " + p + " x")))
            except PandocError:
                _ISO[(t, p)] = False


POISON = {"*": "*", "_": "_", "[": "[", "]": "[", "!": "[", "`": "`", "~": "~", "<": "<", ">": "<",
          "$": "$"}


# ---------------------------------------------------------------------------
# Stage 8: indented code blocks -> fenced.
# ---------------------------------------------------------------------------
CONSOLE_CMDS = frozenset("""apt apt-get yum dnf pacman zypper apk echo cat ls cd cp mv rm mkdir rmdir mount
umount modprobe insmod rmmod lsmod dmesg sysctl make perf gdb docker podman systemctl journalctl ip ifconfig
chmod chown sudo su bpftool trace-cmd tee grep dd losetup fdisk mkfs ln tar git curl wget pip pip3 python
python3 gcc clang cargo rustc uname id whoami ps kill top free df du find sed awk head tail sh bash zsh exit
service useradd usermod groupadd passwd reboot shutdown strace ltrace objdump readelf nm file export source
setenforce getenforce iptables nft tc ethtool lspci lsusb lsblk blkid swapon swapoff crontab ssh scp""".split())


def guess_label(text):
    """A language only when the block says so itself."""
    first = ""
    for ln in text.split("\n"):
        if ln.strip():
            first = ln
            break
    if first.startswith(">>> "):
        return "python"
    if re.match(r"\$ \S", first):
        return "console"
    m = re.match(r"# (\.{0,2}/\S+|[a-z][\w.+-]*)( |$)", first)
    if m and (m.group(1) in CONSOLE_CMDS or "/" in m.group(1)) and "\n#include" not in text \
            and not re.search(r"(?m)^(def|class|import|from) ", text):
        return "console"
    return ""


def stage_8_units(lines, codes, why):
    """-> [(first, last, replacement lines, label, l0, has tabs)], 0-based lines.

    The body of the new fence is the block's own bytes with the indentation
    cut off, and it must be what pandoc read: checked here, line by line,
    against the CodeBlock text in the AST. One wrinkle: pandoc expands tabs to
    four-column stops when it READS code (`28138:<TAB>b8` is `28138:  b8` in
    the AST), indented or fenced alike, so a block with tabs is compared in
    its expanded form. The bytes are the truth (webextract runs pandoc with
    --preserve-tabs precisely so the page's own tabs survive) and are what is
    written; the re-parse then has to give the same expanded text, which it
    does unless the block's indentation is not a multiple of four."""
    units = []
    for l0, c0, l1, _classes, text in codes:
        a, b = l0 - 1, l1 - 1
        if a >= len(lines) or b >= len(lines):
            continue
        first = lines[a]
        if first.lstrip(" \t>").startswith(("```", "~~~")) or first[c0 - 1:c0 + 2] in ("```", "~~~"):
            continue                              # already fenced
        want = text.split("\n")
        b = min(b, a + len(want) - 1)
        if b - a + 1 != len(want):
            why["indented block kept: text would not round-trip"] += 1
            continue
        tabbed = c0 == 5 and all(ln.startswith("\t") or not ln.strip() for ln in lines[a:b + 1])
        if tabbed:
            prefix, cut = "", 4                   # a tab-indented top-level block
        else:
            cut = c0 - 1
            prefix = first[:cut - 4] if cut >= 4 else None
            if prefix is None or first[cut - 4:cut] != "    " or prefix.strip(" >") or "\t" in first[:cut]:
                why["indented block kept: unusual indentation"] += 1
                continue
        body, ok = [], True
        for ln, w in zip(lines[a:b + 1], want):
            if not ln.strip(" \t>"):
                # a whitespace-only line inside the block: its own remainder
                # when that is what pandoc read, else pandoc's (a stray tab
                # after the indent reads as spaces)
                piece = (ln[1:] if tabbed else ln[cut:]) if ">" not in ln else ""
                if piece != w and ln.expandtabs(4)[cut:] != w and not w.strip(" "):
                    piece = w
            elif tabbed:
                piece = ln[1:] if ln.startswith("\t") else None
            else:
                piece = ln[cut:] if ln[:cut] == prefix + "    " else None
            if piece is None or (piece != w and ln.expandtabs(4)[cut:] != w):
                ok = False
                break
            body.append(piece)
        if not ok:
            why["indented block kept: text would not round-trip"] += 1
            continue
        mine = "\n".join(body)
        ticks = "`" * max(3, 1 + max((len(r) for r in re.findall(r"`+", text)), default=0))
        label = guess_label(text)
        new = [prefix + ticks + (" " + label if label else "")]
        new += [(prefix + ln) if ln else prefix.rstrip(" ") for ln in body]
        new.append(prefix + ticks)
        units.append((a, b, new, label, l0, mine != text))
    return units


# ---------------------------------------------------------------------------
# One file.
# ---------------------------------------------------------------------------
def squeeze(lines, deleted):
    """Physically drop the lines stage A blanked. 1: a paragraph of its own,
    dropped with one neighbouring blank line (the one before it, as
    webextract's listsep does). 2: a line absorbed into the one above it,
    dropped alone."""
    out = []
    drop_next_blank = False
    for ln, d in zip(lines, deleted):
        if d == 2:
            continue
        if d:
            if out and is_blank(out[-1]):
                out.pop()
            else:
                drop_next_blank = True
            continue
        if drop_next_blank and is_blank(ln):
            drop_next_blank = False
            continue
        drop_next_blank = False
        out.append(ln)
    return out


def new_report():
    return {"changed": False, "verified": True, "skipped": "", "failed": "", "pandoc_calls": 0,
            "rules": collections.Counter(), "kept": collections.Counter(), "samples": []}


def normalise(text, plain_text=False, paranoid=False):
    """-> (new text, report). report: changed, verified, skipped (why nothing
    was attempted), failed (why a stage was abandoned), rules (count per
    rule), kept (escapes and blocks left in place, by reason), pandoc_calls."""
    rep = new_report()
    if plain_text or "\f" in text:
        rep["skipped"] = "plain text, not markdown"
        return text, rep
    if "\r" in text:
        rep["skipped"] = "CR line endings"
        return text, rep
    lines0 = text.split("\n")
    cls = classify(lines0)
    fmask = [c in "fc" for c in cls]
    # the cheap gate: an indented block to fence, or something to rewrite
    # outside the fences; most of a second run stops here with no pandoc call
    if "i" not in cls and not PRECHECK_RE.search("\n".join(ln for ln, f in zip(lines0, fmask) if not f)):
        rep["skipped"] = "nothing to do"
        return text, rep
    calls = [0]
    memo = {}

    def parse(t, sp=False):
        # The same text read twice is the same document: a candidate that
        # was already tested (the end-to-end check of a result the last
        # search round accepted whole) is not handed to pandoc again.
        key = (sp, hashlib.sha1(t.encode("utf-8")).digest())
        j = memo.get(key)
        if j is None:
            calls[0] += 1
            j = memo[key] = pandoc_json(t, sp)
        return j

    try:
        new = _normalise(text, lines0, fmask, rep, parse, paranoid)
        # One more pass when stage A had to leave something behind: a lone
        # &nbsp; that was all that kept an indented block out of the list
        # above it is free to go once that block is fenced. Without this the
        # second RUN would do it, and a second run must change nothing.
        for _ in range(2):
            if new == text or not any(" kept: removal would change" in k for k in rep["kept"]):
                break
            again = new_report()
            lines = new.split("\n")
            newer = _normalise(new, lines, None, again, parse, paranoid)
            if newer == new:
                break
            again["rules"].update(rep["rules"])
            rep["rules"], rep["kept"], rep["samples"] = again["rules"], again["kept"], again["samples"]
            rep["failed"] = rep["failed"] or again["failed"]
            rep["verified"] = rep["verified"] and again["verified"]
            new = newer
    except PandocError as e:
        rep["failed"] = "pandoc: " + str(e).replace("\n", " ")[:120]
        rep["verified"] = False
        new = text
    except RecursionError:
        rep["failed"] = "document nests too deeply"
        rep["verified"] = False
        new = text
    rep["pandoc_calls"] = calls[0]
    rep["changed"] = new != text
    if not rep["changed"]:
        rep["rules"].clear()
    return new, rep


def _skip_mask(lines, fmask, j):
    # fmask (the regex view of the fences) is deliberately not consulted: the
    # code blocks are where pandoc says they are, fence lines included.
    codes, raws = collect_blocks(j)
    n = len(lines)
    skip = [False] * n
    for l0, _c0, l1, _cl, _t in codes:
        for k in range(l0 - 1, min(l1, n)):
            skip[k] = True
    for lo, hi in raws:
        for k in range(lo - 1, min(hi, n)):
            skip[k] = True
    if j.get("meta") and lines and lines[0].rstrip() == "---":
        for k in range(1, n):
            if lines[k].rstrip() in ("---", "..."):
                for q in range(k + 1):
                    skip[q] = True
                break
    for k, ln in enumerate(lines):
        # a link reference definition, but not a footnote definition
        # (`[^6]: text`): that is prose, read by pandoc as the note's text
        if not skip[k] and ln.startswith((" ", "[")) and REFDEF_RE.match(ln) \
                and not ln.lstrip(" ").startswith("[^"):
            skip[k] = True
    return skip, codes


def _normalise(text, lines0, fmask, rep, parse, paranoid):
    j0 = parse(text, True)      # for positions
    p0 = parse(text)            # for comparisons: see base_tree()
    skip, codes = _skip_mask(lines0, fmask, j0)
    tables, padcols = find_tables(lines0, skip)

    # ---- stage A -----------------------------------------------------------
    lines1 = list(lines0)
    deleted = [0] * len(lines0)
    aunits = stage_a_units(lines0, skip, padcols)
    a_done = set()
    if aunits:
        base = canon(base_tree(p0, j0))

        def check_a(active):
            t = list(lines0)
            for u in active:
                t[u.line] = u.new
                for k in u.extra:
                    t[k] = ""
            out = []
            diff(base, canon(norm_doc(parse("\n".join(t)))), None, out)
            return (not out, out, None)

        a_done, a_rej, _n = dd_search(aunits, lambda u: u.line + 1, check_a)
        for u in a_done:
            lines1[u.line] = u.new
            deleted[u.line] = 1 if u.delete else 0
            for k in u.extra:
                lines1[k] = ""
                deleted[k] = 2
            rep["rules"].update(u.stats)
        for u, why in a_rej.items():
            for k, v in u.stats.items():
                rep["kept"]["%s kept: removal would change the document (%s)" % (k, why)] += v
    j1 = parse("\n".join(lines1), True) if a_done else j0
    p1 = parse("\n".join(lines1)) if a_done else p0
    lines_a = lines1
    if a_done:
        skip, codes = _skip_mask(lines1, fmask, j1)
    for i, d in enumerate(deleted):
        if d:
            skip[i] = True

    # ---- stage M -----------------------------------------------------------
    p_pre = p1
    munits = stage_m_units(lines1, skip)
    if munits:
        base_m = base_tree(p1, j1)

        def check_m(active):
            out = []
            diff(base_m, norm_doc(parse("\n".join(apply_m(lines1, active)))), None, out)
            return (not out, out, None)

        m_done, _rej, _n = dd_search(munits, lambda u: u.line + 1, check_m)
        if m_done:
            lines1 = apply_m(lines1, m_done)
            j1 = parse("\n".join(lines1), True)
            p1 = parse("\n".join(lines1))
            rep["rules"]["math_tex"] += len(m_done)
        if len(m_done) < len(munits):
            rep["kept"]["escaped dollars kept: not a formula when read back"] += len(munits) - len(m_done)

    # ---- stage U -----------------------------------------------------------
    uunits = stage_u_units(lines1, skip, rep["kept"], collect_math(j1))
    by_line = collections.defaultdict(list)
    for u in uunits:
        by_line[u.line].append(u)
    mode = {}                       # unit -> 1 (unescape) | 2 (code span)

    def render(active, m):
        t = list(lines1)
        todo = collections.defaultdict(list)
        for u in active:
            todo[u.line].append(u)
        for ln, us in todo.items():
            s = t[ln]
            for u in sorted(us, key=lambda u: -u.s):
                s = s[:u.s] + (u.plain if (mode.get(u) or m) == 1 else u.wrapped) + s[u.e:]
            if ln in padcols:
                s = repad(lines0[ln], s, padcols[ln])
            t[ln] = s
        return t

    base_strict = base_loose = None
    lines2 = lines1
    if uunits:
        isolation(uunits)
        safe = [u for u in uunits if _ISO.get((u.tok, u.plain))]
        base_strict = base_tree(p1, j1)
        if safe:
            def check_1(active):
                out = []
                diff(base_strict, norm_doc(parse("\n".join(render(active, 1)))), None, out)
                return (not out, out, None)

            # A token that needs its escape only because of its neighbours
            # (`\\*really bad\\*`, `\\$x\\$`): keep the escape on every token of
            # that line sharing the delimiter, never half of a pair.
            def kin(u):
                cls = {POISON[c] for c in u.chars if c in POISON}
                if not cls:
                    return ()
                return [v for v in by_line[u.line]
                        if v is not u and v in safe_set and any(POISON.get(c) in cls for c in v.chars)]

            safe_set = set(safe)
            acc, rej, _n = dd_search(safe, lambda u: u.line + 1, check_1, kin=kin)
            for u in acc:
                mode[u] = 1
            for u, why in rej.items():
                u.why = {"needed": "needed next to its neighbours",
                         "paired": "kept with a needed escape on the same line",
                         "budget": "search budget spent"}.get(why, why)
        # A wider cell cannot borrow from a neighbour: in an aligned table a
        # code span is only worth it when it fits in the cell's own padding.
        cand = []
        spots = bad_spots(j1)

        def in_bad(u):
            return any(x < u.e and u.s < y for x, y in spots.get(u.line, ()))

        for u in uunits:
            if u in mode or _ISO.get((u.tok, u.plain)):
                continue
            if u.wrapped is None:
                u.why = "needed, and not code-like"
                continue
            if in_bad(u):
                u.why = "needed, inside emphasis or link text"
                continue
            if u.line in padcols and len(u.wrapped) > len(u.tok):
                u.why = "needed; a code span would break the table's alignment"
                continue
            cand.append(u)
        if cand:
            base_loose = base_tree(p1, j1, loose=True)
            base_ctx = code_contexts(p1)
            accepted_1 = set(mode)

            def check_2(active):
                t = render(active | accepted_1, 2)
                j = parse("\n".join(t))
                ctx = code_contexts(j)
                veto = {}
                for u in active:
                    if u in mode:
                        continue
                    key = u.wrapped[u.wrapped.index("`") + 1:u.wrapped.rindex("`")]
                    if ctx[key] > base_ctx[key]:
                        veto[u] = "needed, inside emphasis or link text"
                if veto:
                    return (False, None, veto)
                out = []
                diff(base_loose, norm_doc(j, loose=True), None, out)
                return (not out, out, None)

            acc, rej, _n = dd_search(cand, lambda u: u.line + 1, check_2)
            for u in acc:
                mode[u] = 2
            for u, why in rej.items():
                u.why = why if why.startswith("needed,") else \
                    "needed; a code span there would change the document"
        # Neighbours alike: when a token became a code span, the same kind of
        # token on the lines next to it (a list of `<user>@<host>` URLs, the
        # rows of one table) is a code span too, even where dropping its
        # escapes alone would have been enough.
        coded = [u for u in uunits if mode.get(u) == 2]
        up = []
        if coded:
            def kinds(u):
                return {POISON[c] for c in u.chars if c in POISON}

            by_coded = collections.defaultdict(list)
            for v in coded:
                by_coded[v.line].append(kinds(v))
            for u in uunits:
                if mode.get(u) != 1 or u.wrapped is None or in_bad(u):
                    continue
                if u.line in padcols and len(u.wrapped) > len(u.tok):
                    continue
                core = u.wrapped[u.wrapped.index("`") + 1:u.wrapped.rindex("`")]
                if any(core.count(a) != core.count(b) for a, b in ("<>", "[]", "()")):
                    continue        # half of `<arg1 arg2>`: a span would split it
                mine = kinds(u)
                for d in (0, -1, 1, -2, 2):
                    ln = u.line + d
                    if not any(mine & k for k in by_coded.get(ln, ())):
                        continue
                    lo, hi = min(ln, u.line), max(ln, u.line)
                    if not any(is_blank(lines1[k]) for k in range(lo, hi + 1)):
                        up.append(u)    # same paragraph, list or table
                        break
        if up:
            if base_loose is None:
                base_loose = base_tree(p1, j1, loose=True)
                base_ctx = code_contexts(p1)

            def check_3(active):
                saved = {u: mode.get(u) for u in active}
                for u in active:
                    mode[u] = 2
                try:
                    t = render(set(mode), 0)
                    j = parse("\n".join(t))
                    ctx = code_contexts(j)
                    veto = {}
                    for u in active:
                        key = u.wrapped[u.wrapped.index("`") + 1:u.wrapped.rindex("`")]
                        if ctx[key] > base_ctx[key]:
                            veto[u] = "inside emphasis or link text"
                    if veto:
                        return (False, None, veto)
                    out = []
                    diff(base_loose, norm_doc(j, loose=True), None, out)
                    return (not out, out, None)
                finally:
                    for u, v in saved.items():
                        if v is None:
                            mode.pop(u, None)
                        else:
                            mode[u] = v

            acc, _rej, _n = dd_search(up, lambda u: u.line + 1, check_3)
            for u in acc:
                mode[u] = 2
            # A span refused only because its line's other dollars or stars
            # were freed may fit now that those are code too (else the next
            # run would take it, and a second run must change nothing).
            retry = [u for u in uunits if u not in mode and u.wrapped is not None
                     and (u.why or "").startswith("needed; a code span there")
                     and any(v.line == u.line for v in acc)]
            if retry:
                acc, _rej, _n = dd_search(retry, lambda u: u.line + 1, check_3)
                for u in acc:
                    mode[u] = 2
        for u in uunits:
            if u in mode:
                rep["rules"]["unescape" if mode[u] == 1 else "code_span"] += u.n if mode[u] == 1 else 1
            else:
                rep["kept"]["escape kept: " + (u.why or "needed")] += u.n
                if len(rep["samples"]) < 8:
                    rep["samples"].append("L%d %s (%s)" % (u.line + 1, u.tok[:60], u.why or "needed"))
        if mode:
            lines2 = render(set(mode), 0)

    # ---- tables: narrow the columns of every table a change touched ---------
    wraps = sum(1 for v in mode.values() if v == 2)
    if tables:
        touched = {tables[i] for i in range(len(lines2)) if i in tables and lines2[i] != lines0[i]}
        if touched:
            trial = list(lines2)
            for a, b in touched:
                trial[a:b + 1] = shrink_table(trial[a:b + 1])
            if trial != lines2:
                if base_loose is None:
                    base_loose = base_tree(p1, j1, loose=True)
                out = []
                diff(base_loose, norm_doc(parse("\n".join(trial)), loose=True), None, out)
                if not out:
                    lines2 = trial
                    rep["rules"]["table_narrowed"] += len(touched)

    # ---- stage 8 and the end-to-end check ------------------------------------
    blocks = stage_8_units(lines2, codes, rep["kept"])
    base_final = None

    def assemble(bs, src=None):
        t = list(src or lines2)
        d = list(deleted)
        for a, b, new, _label, _l0, _subst in sorted(bs, key=lambda u: -u[0]):
            t[a:b + 1] = new
            d[a:b + 1] = [0] * len(new)
        return squeeze(t, d)

    def final_check(t, expect_code):
        nonlocal base_final
        if base_final is None:
            base_final = base_tree(p1, j1, loose=True, cbattr=False)
        j = parse("\n".join(t))
        out = []
        diff(base_final, norm_doc(j, loose=True, cbattr=False), None, out)
        if not out and count_code(j) != expect_code:
            out.append(None)
        if not out:
            # `\\$x\\$` that now reads `$x$`: the one place the result is a
            # different node (Math) with the same text. Counted, so it shows.
            rep["rules"]["math_dollars"] = count_nodes(j, "Math") - count_nodes(p_pre, "Math")
        return out

    n_code = count_code(p1)
    result = None
    if blocks or mode or a_done or lines1 is not lines_a:
        cur = list(blocks)
        for _ in range(4):
            cand_lines = assemble(cur)
            out = final_check(cand_lines, n_code + wraps)
            if not out:
                result = cand_lines
                break
            if not cur:
                break
            if None in out:
                bad = cur
            else:
                rs = merge_ranges(out)
                bad = [b for b in cur if any(lo <= b[1] + 1 and b[0] + 1 <= hi for lo, hi in rs)] or cur
            rep["kept"]["indented block kept: fencing it would change the document"] += len(bad)
            cur = [b for b in cur if b not in bad]
        if result is None:
            # Should not happen: each stage was verified on its own. Fall back
            # to stage A alone, and failing that leave the file as it was.
            rep["failed"] = "end-to-end check failed; unescape and fencing abandoned"
            for k in ("unescape", "code_span", "table_narrowed", "math_dollars", "math_tex"):
                rep["rules"].pop(k, None)
            cand_lines = assemble([], lines_a)
            if a_done and not final_check(cand_lines, n_code):
                result = cand_lines
            else:
                rep["verified"] = False
                rep["rules"].clear()
                return text
        else:
            rep["rules"]["fenced"] += len(cur)
            rep["rules"]["fence_labelled"] += sum(1 for b in cur if b[3])
            rep["rules"]["fenced_with_tabs"] += sum(1 for b in cur if b[5])
    else:
        return text
    new = "\n".join(result)
    if paranoid and new != text:
        # Independent of every bookkeeping step above: plain parse of the
        # original against plain parse of the result, stage A folded in.
        a = canon(norm_doc(parse(text), loose=True, cbattr=False))
        b = canon(norm_doc(parse(new), loose=True, cbattr=False))
        out = []
        diff(a, b, None, out)
        if out:
            rep["failed"] = "paranoid check failed"
            rep["verified"] = False
            rep["rules"].clear()
            return text
    rep["rules"] = +rep["rules"]
    return new


# ---------------------------------------------------------------------------
# CLI.
# ---------------------------------------------------------------------------
def plain_text_hashes(cache_dir):
    """sha256 names of the cache pages whose source is a PDF or a text file:
    pdftotext output, not markdown. Read from the index rows next to the cache
    (the same title<TAB>url rows webcache_orphans.py walks)."""
    plain = set()
    for tsv in glob.glob(os.path.join(os.path.dirname(os.path.abspath(cache_dir)), "*", "*.tsv")):
        try:
            with open(tsv, encoding="utf-8", errors="replace") as fh:
                for row in fh:
                    url = row.rstrip("\n").split("\t")[-1]
                    if not url.startswith("http"):
                        continue
                    p = url.split("#", 1)[0].split("?", 1)[0].lower()
                    if p.endswith((".pdf", ".txt", ".ps")) or "/pdf/" in p:
                        for u in (url, url.split("#", 1)[0]):
                            plain.add(hashlib.sha256(u.encode("utf-8")).hexdigest())
        except OSError:
            pass
    return plain


def do_tsv(path, check):
    """rustdoc's "Copy item path" in the title columns of an index; the URL
    (last) column is never touched."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    out, n = [], 0
    for row in text.split("\n"):
        cols = row.split("\t")
        if len(cols) >= 2:
            for k in range(len(cols) - 1):
                c = re.sub(r"[ \t\u00a0]*Copy item path[ \t]*$", "", cols[k])
                if c != cols[k]:
                    cols[k] = c
                    n += 1
            row = "\t".join(cols)
        out.append(row)
    rep = new_report()
    rep["rules"]["tsv_title_chrome"] = n
    rep["changed"] = n > 0
    if n and not check:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(out))
    return rep


def do_file(args):
    path, plain, check, paranoid = args
    t0 = time.time()
    try:
        if path.endswith(".tsv"):
            rep = do_tsv(path, check)
        else:
            with open(path, "rb") as fh:
                raw = fh.read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                rep = new_report()
                rep["skipped"] = "not UTF-8"
                return path, rep
            new, rep = normalise(text, plain_text=plain, paranoid=paranoid)
            if rep["changed"] and not check:
                # Someone may be rebuilding pages while this runs (a file can
                # take seconds). Never put a normalised copy of the OLD page
                # over a new one.
                with open(path, "rb") as fh:
                    if fh.read() != raw:
                        rep = new_report()
                        rep["skipped"] = "file changed while it was being processed"
                        return path, rep
                tmp = path + ".mdnorm-tmp"
                with open(tmp, "wb") as fh:
                    fh.write(new.encode("utf-8"))
                shutil.copymode(path, tmp)
                os.replace(tmp, path)
    except Exception as e:  # one bad file must not take the run down
        rep = new_report()
        rep["failed"] = "%s: %s" % (type(e).__name__, str(e)[:120])
        rep["verified"] = False
    rep["seconds"] = round(time.time() - t0, 2)
    return path, rep


def collect(paths):
    files = []
    plain_by_dir = {}
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs.sort()
                for name in sorted(names):
                    if name.endswith((".md", ".markdown", ".txt")):
                        files.append(os.path.join(root, name))
        else:
            files.append(p)
    out = []
    for f in files:
        d = os.path.dirname(os.path.abspath(f))
        plain = False
        if f.endswith(".txt"):
            if os.path.basename(d) == ".webcache":
                if d not in plain_by_dir:
                    plain_by_dir[d] = plain_text_hashes(d)
                plain = os.path.basename(f)[:-4] in plain_by_dir[d]
            else:
                plain = True
        out.append((f, plain))
    return out


# Ruling 13 (owner, 2026-12-01): no escape backslash is ever visible. What
# stage U proved removable is gone; md_unescape takes the rest (identifier
# tokens to code spans, link text included; escapes the bare character does
# not need), verified against pandoc the same way.
_normalise_stages = normalise


def normalise(text, plain_text=False, paranoid=False):
    new, rep = _normalise_stages(text, plain_text=plain_text, paranoid=paranoid)
    if plain_text or rep.get("skipped") in ("plain text, not markdown", "CR line endings"):
        return new, rep
    try:
        import md_unescape
        new2, k = md_unescape.unescape(new)
    except Exception as e:          # never lose the page over this pass
        rep["failed"] = ((rep.get("failed") or "") + "; md_unescape: %s" % e).lstrip("; ")
        return new, rep
    if k:
        rep["rules"]["unescape_visible"] = rep["rules"].get("unescape_visible", 0) + k
        rep["changed"] = True
    return new2, rep


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+", metavar="PATH")
    ap.add_argument("--check", action="store_true", help="report what would change; write nothing")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--report", metavar="FILE", help="write a per-file TSV")
    ap.add_argument("--paranoid", action="store_true",
                    help="also compare a plain parse of each original with its result")
    a = ap.parse_args()
    t0 = time.time()
    work = [(f, plain, a.check, a.paranoid) for f, plain in collect(a.paths)]
    # biggest first, so one 700 KB page does not end up alone at the tail
    work.sort(key=lambda w: -os.path.getsize(w[0]) if os.path.exists(w[0]) else 0)
    results = []
    if a.jobs > 1 and len(work) > 1:
        with concurrent.futures.ProcessPoolExecutor(a.jobs) as ex:
            for r in ex.map(do_file, work, chunksize=4):
                results.append(r)
    else:
        results = [do_file(w) for w in work]
    results.sort()
    rules, kept, skipped = collections.Counter(), collections.Counter(), collections.Counter()
    changed = failed = calls = 0
    for _path, rep in results:
        rules.update(rep["rules"])
        kept.update(rep["kept"])
        changed += rep["changed"]
        failed += bool(rep["failed"])
        calls += rep["pandoc_calls"]
        if rep["skipped"]:
            skipped[rep["skipped"]] += 1
    if a.report:
        with open(a.report, "w", encoding="utf-8") as fh:
            fh.write("path\tchanged\tverified\tskipped\tfailed\tpandoc_calls\tseconds\trules\tkept\tkept_samples\n")
            for path, rep in results:
                fh.write("\t".join([
                    path, "yes" if rep["changed"] else "no", "yes" if rep["verified"] else "no",
                    rep["skipped"], rep["failed"], str(rep["pandoc_calls"]), str(rep.get("seconds", "")),
                    "; ".join("%s=%d" % kv for kv in sorted(rep["rules"].items())),
                    "; ".join("%s=%d" % kv for kv in sorted(rep["kept"].items())),
                    " ;; ".join(x.replace("\t", " ") for x in rep["samples"])]) + "\n")
    print("%d files, %d %s, %d with a failed stage, %d pandoc calls, %.1fs"
          % (len(results), changed, "would change" if a.check else "changed", failed, calls, time.time() - t0))
    for k, v in sorted(skipped.items(), key=lambda kv: -kv[1]):
        print("  skipped %6d  %s" % (v, k))
    for k, v in sorted(rules.items(), key=lambda kv: -kv[1]):
        print("  rule    %6d  %s" % (v, k))
    for k, v in sorted(kept.items(), key=lambda kv: -kv[1]):
        print("  kept    %6d  %s" % (v, k))
    for path, rep in results:
        if rep["failed"]:
            print("  FAILED  %s: %s" % (path, rep["failed"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
