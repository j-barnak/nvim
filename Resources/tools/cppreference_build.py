#!/usr/bin/env python3
"""Build the offline C and C++ reference (cppreference.com) for the :Docs
viewer, in the two-level frozen layout read by frozen_nested_provider:

    Resources/docs/cppreference/index.tsv        category<TAB>title<TAB>url
    Resources/docs/.webcache/<sha256(url)>.txt   the page, as markdown
    Resources/docs/.webcache/<sha256(url)>.anc   its anchors, id<TAB>line

    cppreference_build.py [--jobs N] [--force] [--only PREFIX] [--src DIR]
    cppreference_build.py page <path>            one page to stdout (cpp/container/vector)

The source is the "html-book" archive of github.com/PeterFeicht/cppreference-doc
(release v20250209), unpacked at ~/.cache/nvim/docs-html/cppreference/reference
(en/cpp/**.html, en/c/**.html); it is downloaded there when missing. A page's
URL is https://en.cppreference.com/w/<path>.html with <path> exactly as in the
archive under en/, and every link between pages is rewritten to that form, so
the viewer follows a link by hashing it. A link to a page the archive does not
hold is left as plain text.

Each page goes through

    cppref_prefilter.prefilter        the wiki's layout tables -> real structure
      | docsbuild.convert             webextract content 'div#mw-content-text'
      |                               (opt anc) | pandoc | webextract clean | mdnorm
      | tables                        the data tables, cut out by the prefilter,
                                      are converted by pandoc on their own,
                                      re-aligned and put back

Tables do not go through webextract because its flatten_tables rebuilds every
cell from bare text runs: inline code is lost (so `operator<<` in a cell is
escaped instead of being code) and a space is inserted between every run
("end() )."). They are aligned on what the viewer SHOWS (it takes link
destinations out of the line) with each column capped at MAX_COL, so one long
cell cannot pad every other row to its width.

The build is idempotent and resumable: a page is rebuilt only when its source
is newer than its output, or the tools' content changed since it was built
(tools_stamp) (or with --force), every file is
written through a temporary and renamed, and index.tsv is rewritten whole at
the end from the pages that exist.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cppref_prefilter as pf  # noqa: E402
import docsbuild  # noqa: E402

try:
    import mdnorm  # noqa: E402
except ImportError:  # pragma: no cover
    mdnorm = None

CFG = os.path.dirname(os.path.dirname(HERE))
DOCS = os.path.join(CFG, "Resources", "docs")
CACHE = os.path.join(DOCS, ".webcache")
OUT = os.path.join(DOCS, "cppreference")
SRC = os.path.expanduser("~/.cache/nvim/docs-html/cppreference/reference")
ARCHIVE = ("https://github.com/PeterFeicht/cppreference-doc/releases/download/"
           "v20250209/html-book-20250209.tar.xz")
BASE = pf.BASE
SELECTOR = "div#mw-content-text"
MAX_COL = 40        # a column is padded to at least this when cells are that long
PAD_MAX = 64        # ... and never to more than this
WIDE = pf.WIDE
# The files a page's output depends on. docsbuild.py is represented by its
# CONVERT_VERSION (bumped when convert() changes output), not by its bytes:
# the update pipeline in it changes often and must not force 6,640 rebuilds.
TOOLS = [os.path.join(HERE, f) for f in ("cppreference_build.py", "cppref_prefilter.py",
                                         "webextract.py", "mdnorm.py")]
TOOLS_RECORD = os.path.expanduser("~/.cache/nvim/docs-html/cppreference/tools.json")


def tools_stamp():
    """The time the current tool set was first seen: a page built before it
    is stale. Tools are compared by content (sha256), so touching a file or
    an unrelated edit elsewhere does not force a rebuild."""
    h = hashlib.sha256(("convert=%s\n" % getattr(docsbuild, "CONVERT_VERSION", 0)).encode())
    for t in TOOLS:
        if os.path.exists(t):
            with open(t, "rb") as fh:
                h.update(os.path.basename(t).encode() + b"\0" + hashlib.sha256(fh.read()).digest())
    digest = h.hexdigest()
    try:
        with open(TOOLS_RECORD, encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        rec = {}
    if rec.get("hash") != digest:
        rec = {"hash": digest, "since": time.time()}
        docsbuild.write_atomic(TOOLS_RECORD, json.dumps(rec))
    return rec["since"]


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def url_of(rel):
    return BASE + rel + ".html"


def cache_path(rel, cache=None):
    return os.path.join(cache or CACHE, sha(url_of(rel)) + ".txt")


# ── tables ──────────────────────────────────────────────────────────────────

_SEP = "CPPREFTABLESEPQ"
_LINK = re.compile(r"\[((?:[^\]\\]|\\.)*)\]\((?:[^()\s]|\([^()]*\))*\)")


def shown(cell):
    """A cell as the viewer shows it: link destinations are taken out of the
    line (docs.lua M._delink), everything else is as written."""
    return _LINK.sub(r"\1", cell)


def split_row(line):
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|") and len(s) > 1):
        return None
    cells, cur, i, tick = [], [], 1, 0
    body = s[1:-1] if not s.endswith("\\|") else s[1:]
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            cur.append(body[i:i + 2])
            i += 2
            continue
        if ch == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def align_table(lines, limit=None):
    """Re-pad a pipe table so its columns line up as far as that is useful.
    A column is as wide as its widest SHOWN cell, unless a few long cells
    would then pad all the others out: it is never wider than the cell at
    its third quartile (at least MAX_COL, at most PAD_MAX), a longer cell
    overflowing its own row only. The last column is not padded at all.
    While padding (not text) makes a row longer than `limit` (WIDE less the
    indentation the table will be written at), the column that pads that row
    most gives the excess back."""
    limit = limit or WIDE
    rows = [split_row(l) for l in lines]
    if any(r is None for r in rows) or len(rows) < 2:
        return lines
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    is_sep = [all(re.fullmatch(r":?-+:?", c) for c in r) for r in rows]
    text = [[pf_width(shown(c)) for c in r] for r in rows]
    width = []
    for k in range(ncol):
        ws = sorted(t[k] for t, sep in zip(text, is_sep) if not sep)
        q3 = ws[(3 * (len(ws) - 1)) // 4] if ws else 0
        width.append(max(3, min(ws[-1] if ws else 0, max(MAX_COL, q3), PAD_MAX)))

    head = text[0] if len(is_sep) > 1 and is_sep[1] else [0] * ncol

    def row_width(t):
        return sum(max(t[k], width[k]) if k < ncol - 1 else t[k] for k in range(ncol)) \
            + 3 * ncol + 1
    for _ in range(80 * ncol):
        worst = max((t for t, sep in zip(text, is_sep) if not sep), key=row_width, default=None)
        if worst is None or row_width(worst) <= limit:
            break
        # a column is not made narrower than its header while another
        # column still has padding to give
        for keep_head in (True, False):
            floor = [max(3, head[k] if keep_head else 0, worst[k]) for k in range(ncol)]
            pads = [(width[k] - floor[k], k) for k in range(ncol - 1) if width[k] > floor[k]]
            if pads:
                break
        if not pads:
            break                       # the text itself is that long
        pad, k = max(pads)
        width[k] = max(floor[k], width[k] - (row_width(worst) - limit))
    out = []
    for r, t, sep in zip(rows, text, is_sep):
        if sep:
            out.append("| " + " | ".join("-" * width[k] for k in range(ncol)) + " |")
            continue
        cells = [c + " " * max(0, width[k] - t[k]) if k < ncol - 1 else c
                 for k, c in enumerate(r)]
        out.append(("| " + " | ".join(cells)).rstrip() + " |")
    return out


def pf_width(s):
    if mdnorm is not None:
        return mdnorm.dwidth(s)
    return len(s)


def render_tables(tables):
    """[(html, ids)] -> [markdown lines] for each, through pandoc (which
    writes inline code, links and emphasis in a cell correctly) and mdnorm
    (backslash escapes); splice_tables aligns them for the place they go."""
    if not tables:
        return []
    html = ("<p>%s</p>" % _SEP).join(t for t, _ids in tables)
    md = docsbuild._run(["pandoc", "-f", "html", "-t", "gfm-raw_html", "--wrap=none",
                         "--preserve-tabs"], html)
    if mdnorm is not None:
        md, _ = mdnorm.normalise(md)
    md = md.replace("\\" + pf.PIPE, "\\|").replace(pf.PIPE, "\\|")
    parts = re.split(r"\n*" + _SEP + r"\n*", md)
    if len(parts) != len(tables):
        raise docsbuild.ConvertError("tables: %d in, %d out" % (len(tables), len(parts)))
    out = []
    for part in parts:
        lines = [l for l in part.strip("\n").split("\n")]
        if not lines or not all(l.lstrip().startswith("|") for l in lines):
            raise docsbuild.ConvertError("table did not convert to a pipe table: %r"
                                         % part[:200])
        out.append(lines)
    return out


def splice_tables(md, anchors, tables):
    """Put each rendered table where its token stands, with the token line's
    own prefix (list indentation, "> ") on every row, and move the anchors."""
    if not tables:
        return md, anchors
    rendered = render_tables(tables)
    lines = md.split("\n")
    out, shift = [], []        # shift: (old line number, lines added so far)
    extra = []
    added = 0
    seen = set()
    for n, line in enumerate(lines, 1):
        m = pf.TABLE_TOKEN_RE.search(line)
        if not m:
            out.append(line)
            continue
        idx = int(m.group(1))
        prefix = line[:m.start()]
        if line[m.end():].strip() or idx in seen or idx >= len(rendered):
            raise docsbuild.ConvertError("table token not alone on its line: %r" % line)
        seen.add(idx)
        # the first row sits where the token did (after a list marker, say);
        # the others are indented to the same column
        cont = re.sub(r"[^\s>]", " ", prefix)
        start = len(out) + 1
        rendered[idx] = align_table(rendered[idx], WIDE - len(prefix))
        for k, row in enumerate(rendered[idx]):
            out.append((prefix if k == 0 else cont) + row)
        ids = tables[idx][1]
        has_head = len(rendered[idx]) > 1 and re.fullmatch(r"[|\s:-]+", rendered[idx][1]) is not None
        for i, row in ids:
            # row 0 is the header line; the separator follows it
            extra.append((i, start + (row if row == 0 or not has_head else row + 1)))
        added += len(rendered[idx]) - 1
        shift.append((n, added))
    if len(seen) != len(tables):
        raise docsbuild.ConvertError("%d of %d tables lost their token"
                                     % (len(tables) - len(seen), len(tables)))

    def moved(n):
        d = 0
        for at, a in shift:
            if n > at:
                d = a
            else:
                break
        return n + d
    anchors = [[i, str(moved(int(n)))] for i, n in anchors]
    known = set(i for i, _n in anchors)
    anchors += [[i, str(n)] for i, n in extra if i not in known]
    anchors.sort(key=lambda a: int(a[1]))
    return "\n".join(out), anchors


# ── one page ────────────────────────────────────────────────────────────────

def tidy(md, anchors):
    """Last pass: the list-break token (see the prefilter) and the blank line
    after it go, leaving one blank line between two lists; anchors below move
    up with the text."""
    out, gone, skip = [], [], False
    for n, line in enumerate(md.split("\n"), 1):
        if skip and not line.strip(" >"):
            skip = False
            gone.append(n)
            continue
        skip = False
        if line.strip(" >") == pf.LIST_BREAK:
            gone.append(n)
            skip = True
            continue
        out.append(line)
    if gone:
        import bisect
        anchors = [[i, str(int(n) - bisect.bisect_left(gone, int(n)))] for i, n in anchors]
    return "\n".join(out), anchors


def convert_page(html, rel, known=None):
    """Archive HTML of page `rel` -> (markdown, anchors [[id, line], ...])."""
    frag, _title, tables = pf.prefilter(html, rel, known, placeholders=True)
    md, anchors = docsbuild.convert(frag, "content", SELECTOR, "", "anc", "", "anc")
    md, anchors = splice_tables(md, anchors, tables)
    md, anchors = tidy(md, anchors)
    return md.rstrip("\n") + "\n", anchors


def read_source(src, rel):
    with open(os.path.join(src, "en", rel + ".html"), encoding="utf-8") as fh:
        return fh.read()


_KNOWN = None


def _worker_init(src):
    global _KNOWN
    _KNOWN = pf.load_known(os.path.join(src, "en"))


def build_one(args):
    src, rel, force, stamp, cache = args
    dest = cache_path(rel, cache)
    try:
        spath = os.path.join(src, "en", rel + ".html")
        if not force and os.path.exists(dest) and \
                os.path.getmtime(dest) >= max(os.path.getmtime(spath), stamp):
            return rel, "kept", None
        html = read_source(src, rel)
        for attempt in range(4):
            try:
                md, anchors = convert_page(html, rel, _KNOWN)
                if len(md.strip()) < 20:
                    raise docsbuild.ConvertError("empty page")
                break
            except docsbuild.ConvertError:
                # a tool that was being saved while it ran (the pipeline
                # starts webextract.py afresh for every page): try again
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))
        if len(md.strip()) < 20:
            return rel, "failed", "empty page"
        docsbuild.write_page(dest, md, anchors, dest[:-4] + ".anc")
        return rel, "built", None
    except Exception as e:  # one bad page must not stop 6,639 others
        return rel, "failed", "%s: %s" % (type(e).__name__, str(e)[:300])


# ── the archive ─────────────────────────────────────────────────────────────

def ensure_source(src):
    en = os.path.join(src, "en")
    if os.path.isdir(os.path.join(en, "cpp")) and os.path.isdir(os.path.join(en, "c")):
        return
    os.makedirs(src, exist_ok=True)
    tar = os.path.join(src, os.path.basename(ARCHIVE))
    if not os.path.exists(tar):
        docsbuild.log("fetching " + ARCHIVE)
        req = urllib.request.Request(ARCHIVE, headers={"User-Agent": "docs-archive/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r, open(tar + ".part", "wb") as fh:
            while True:
                buf = r.read(1 << 20)
                if not buf:
                    break
                fh.write(buf)
        os.replace(tar + ".part", tar)
    docsbuild.log("unpacking " + tar)
    with tarfile.open(tar) as tf:
        base = os.path.realpath(src)
        for m in tf.getmembers():
            p = os.path.realpath(os.path.join(src, m.name))
            if not (p == base or p.startswith(base + os.sep)) or m.issym() or m.islnk():
                continue
            tf.extract(m, src)
    # the release unpacks as reference/en/...: lift it when it nested itself
    nested = os.path.join(src, "reference", "en")
    if not os.path.isdir(en) and os.path.isdir(nested):
        for name in os.listdir(os.path.join(src, "reference")):
            os.replace(os.path.join(src, "reference", name), os.path.join(src, name))


def all_pages(src):
    return sorted(pf.load_known(os.path.join(src, "en")))


# ── the index ───────────────────────────────────────────────────────────────

# A page's category is its library area (the first directory under cpp/ or
# c/, which is also how the site's own navigation is cut), named the way a
# programmer asks for it. The order is the order of the site's main pages.
CPP_AREAS = [
    ("language", "C++ language"),
    ("keyword", "C++ keywords"),
    ("preprocessor", "Preprocessor"),
    ("header", "Standard library headers"),
    ("named_req", "Named requirements"),
    ("concepts", "Concepts"),
    ("error", "Error handling / diagnostics"),
    ("memory", "Memory management"),
    ("types", "Type support / metaprogramming"),
    ("utility", "Utilities"),
    ("container", "Containers"),
    ("iterator", "Iterators"),
    ("ranges", "Ranges"),
    ("algorithm", "Algorithms"),
    ("string", "Strings"),
    ("text", "Text processing"),
    ("regex", "Regular expressions (regex)"),
    ("locale", "Localization (locale)"),
    ("numeric", "Numerics"),
    ("chrono", "Date and time (chrono)"),
    ("io", "Input/output"),
    ("filesystem", "Filesystem"),
    ("thread", "Concurrency (thread, atomic)"),
    ("execution", "Execution control (std::execution)"),
    ("coroutine", "Coroutines"),
    ("experimental", "Experimental / TS"),
    ("compiler_support", "Compiler support / versions"),
    ("symbol_index", "Symbol index"),
]
C_AREAS = [
    ("language", "C language"),
    ("keyword", "C keywords"),
    ("preprocessor", "C preprocessor"),
    ("header", "C standard library: headers"),
    ("types", "C standard library: type support"),
    ("program", "C standard library: program utilities"),
    ("variadic", "C standard library: variadic functions"),
    ("error", "C standard library: error handling"),
    ("memory", "C standard library: dynamic memory"),
    ("string", "C standard library: strings"),
    ("algorithm", "C standard library: algorithms (qsort, bsearch)"),
    ("numeric", "C standard library: numerics"),
    ("chrono", "C standard library: date and time"),
    ("io", "C standard library: input/output"),
    ("locale", "C standard library: localization"),
    ("thread", "C standard library: concurrency (threads, atomics)"),
    ("experimental", "C: experimental / TS"),
    ("compiler_support", "C: compiler support / versions"),
    ("symbol_index", "C: symbol index"),
]
OVERVIEW = "Overview"
# pages that live beside the area directories but belong to one of them
ALIAS = {
    "cpp": {"keywords": "keyword", "identifier_with_special_meaning": "keyword",
            "comment": "language", "comments": "language", "atomic": "thread",
            "meta": "types", "headers": "header", "feature_test": "compiler_support",
            "freestanding": "compiler_support", "current_status": "compiler_support",
            "11": "compiler_support", "14": "compiler_support", "17": "compiler_support",
            "20": "compiler_support", "23": "compiler_support", "26": "compiler_support"},
    "c": {"comment": "language", "atomic": "thread", "current_status": "compiler_support",
          "95": "compiler_support", "99": "compiler_support", "11": "compiler_support",
          "17": "compiler_support", "23": "compiler_support", "utility": "program"},
}
MAX_CAT = 180       # a category larger than this is split by sub-directory
MIN_SPLIT = 15      # ... but only sub-directories of at least this many pages
MIN_DEEP = 40       # ... and, below the first level, of at least this many
# sub-directories that have no page of their own to take a name from
LABELS = {
    "cpp/memory/ranges": "constrained uninitialized-memory algorithms",
    "cpp/utility/compare": "comparison categories",
}

_H1 = re.compile(r'<h1[^>]*id="firstHeading"[^>]*>(.*?)</h1>', re.S)
_HREF = re.compile(r'<a\s[^>]*?href="([^"#]+)(?:#[^"]*)?"')


def source_title(html):
    import html as htmllib
    m = _H1.search(html)
    if not m:
        return ""
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).split())


def source_links(html, rel, known):
    """Pages this page links to, in the order the reader meets them: the body
    first, then the navigation bar (which lists a class's members in the
    site's order even when the page itself has no member table)."""
    from urllib.parse import unquote, urljoin
    i, j = html.find('id="mw-content-text"'), html.find("<!-- /bodycontent -->")
    body = html[i:j if j > 0 else len(html)]
    # the navigation bar is the first thing in the body and ends with the
    # last of its separators
    k = body.rfind('<div class="t-navbar-sep">')
    nav, body = (body[:k], body[k:]) if k > 0 else ("", body)
    here = url_of(rel)
    out, seen = [], set()
    # the member tables first: they are the order the page lists its members
    # in; a link in the introduction (capacity(), reserve()) is not
    members = " ".join(re.findall(r'<div class="t-dsc-member-div[^>]*>\s*<div>\s*(<a\s[^>]*>)',
                                  body))
    for chunk in (members, body, nav):
        for href in _HREF.findall(chunk):
            if "://" in href or href.startswith("mailto:"):
                continue
            full = urljoin(here, href)
            if not full.startswith(BASE):
                continue
            path = unquote(full[len(BASE):])
            path = path[:-5] if path.endswith(".html") else path
            if path in known and path != rel and path not in seen:
                seen.add(path)
                out.append(path)
    return out


def area_of(rel):
    """(language root, area key) of a page, or (None, None) for a start page."""
    parts = rel.split("/")
    if parts[0] not in ("cpp", "c") or len(parts) < 2:
        return None, None
    key = ALIAS[parts[0]].get(parts[1], parts[1])
    names = dict(CPP_AREAS if parts[0] == "cpp" else C_AREAS)
    return (parts[0], key) if key in names else (None, None)


def build_index(src, pages, cache_path):
    """[(category, title, url)] for every built page, and the pages left out
    because they were not built."""
    known = set(pages)
    built = [p for p in pages if os.path.exists(cache_path(p))]
    missing = [p for p in pages if p not in set(built)]
    title, links = {}, {}
    for rel in built:
        html = read_source(src, rel)
        title[rel] = source_title(html) or rel
        links[rel] = source_links(html, rel, known)

    areas = {}
    for rel in built:
        areas.setdefault(area_of(rel), []).append(rel)

    def walk(root, members):
        """root, then what it links to below itself (a class page lists its
        members; a library page lists its classes), depth first; whatever no
        page above it links to follows in path order."""
        todo, placed, out = set(members), set(), []

        def visit(p):
            placed.add(p)
            out.append(p)
            for q in links.get(p, ()):
                if q in todo and q not in placed and q.startswith(p + "/"):
                    # a page reached past its own class page (a member linked
                    # straight from the library page): the class page first
                    parts = q.split("/")
                    for n in range(len(p.split("/")) + 1, len(parts)):
                        up = "/".join(parts[:n])
                        if up in todo and up not in placed:
                            visit(up)
                    if q not in placed:
                        visit(q)
        if root in todo:
            visit(root)
        for p in sorted(todo):
            if p not in placed:
                visit(p)        # path order puts a class page before its members
        return out

    def split(name, root, members, out, floor=MIN_SPLIT):
        """Append (category, [pages]) for a tree of pages, cutting a
        sub-directory out as its own category while the rest is too large."""
        members = list(members)
        subs = {}
        if len(members) > MAX_CAT:
            depth = len(root.split("/"))
            for p in members:
                parts = p.split("/")
                if len(parts) > depth:
                    subs.setdefault("/".join(parts[:depth + 1]), []).append(p)
            subs = {d: ps for d, ps in subs.items() if len(ps) >= floor and d != root}
        cut = set(p for ps in subs.values() for p in ps)
        own = [p for p in members if p not in cut]
        order = walk(root, own)
        slot = len(out)
        out.append((name, order))
        # sub-categories in the order the parent's pages mention them
        rank = {}
        for p in order:
            for q in [p] + links.get(p, []):
                for d in subs:
                    if (q == d or q.startswith(d + "/")) and d not in rank:
                        rank[d] = len(rank)
        for d in sorted(subs, key=lambda d: (rank.get(d, 1 << 30), d)):
            # "std::ranges::views::zip, std::ranges::zip_view": the first name
            label = LABELS.get(d) or (title.get(d) or d.split("/")[-1]).split(", ")[0]
            base = re.sub(r"\s*\(.*\)$", "", name.split(": ")[0])
            split("%s: %s" % (base, label), d, subs[d], out, MIN_DEEP)
        return slot

    cats = []
    start = sorted(areas.get((None, None), []),
                   key=lambda p: (p.count("/"), p not in ("Main_Page", "cpp", "c"), p))
    if start:
        cats.append((OVERVIEW, start))
    for root, table in (("cpp", CPP_AREAS), ("c", C_AREAS)):
        for key, name in table:
            members = areas.get((root, key))
            if not members:
                continue
            # the area's own tree, then the trees filed under it by ALIAS
            # (cpp/atomic under thread), then single pages (cpp/keywords)
            roots = ["%s/%s" % (root, key)] + sorted(
                "%s/%s" % (root, a) for a, k in ALIAS[root].items() if k == key)
            part, taken = [], set()
            for r in roots:
                tree = [p for p in members if p == r or p.startswith(r + "/")]
                taken.update(tree)
                if tree:
                    split(name, r, tree, part)
            merged = {}
            for cat, order in part:
                merged.setdefault(cat, []).extend(order)
            rest = sorted(p for p in members if p not in taken)
            merged.setdefault(name, []).extend(rest)
            cats.extend(merged.items())
    rows = []
    for name, order in cats:
        seen = {}
        for p in order:
            t = title[p].replace("\t", " ")
            if t in seen:
                # two pages of one category with the same heading (a member and
                # the free function of the same name): the path tells them apart
                t = "%s [%s]" % (t, p)
            seen[t] = p
            rows.append((name, t, url_of(p)))
    return rows, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", nargs="?", default="build", choices=["build", "page", "index"])
    ap.add_argument("path", nargs="?")
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="", help="build only pages under this path prefix")
    ap.add_argument("--dest", default=DOCS, help="docs root to write into (default: "
                    "Resources/docs); pages go to <dest>/.webcache, the index to "
                    "<dest>/cppreference")
    args = ap.parse_args()

    ensure_source(args.src)
    pages = all_pages(args.src)
    if args.cmd == "page":
        rel = (args.path or "").replace(".html", "")
        md, anchors = convert_page(read_source(args.src, rel), rel, set(pages))
        sys.stdout.write(md)
        docsbuild.log("%d anchors" % len(anchors))
        return 0

    cache = os.path.join(args.dest, ".webcache")
    out_dir = os.path.join(args.dest, "cppreference")
    failed = {}
    counts = {"built": 0, "kept": 0, "failed": 0}
    if args.cmd == "build":
        todo = [p for p in pages if p.startswith(args.only)]
        stamp = tools_stamp()
        os.makedirs(cache, exist_ok=True)
        t0 = time.time()
        with concurrent.futures.ProcessPoolExecutor(args.jobs, initializer=_worker_init,
                                                    initargs=(args.src,)) as ex:
            jobs = [(args.src, rel, args.force, stamp, cache) for rel in todo]
            for n, (rel, what, why) in enumerate(ex.map(build_one, jobs, chunksize=4), 1):
                counts[what] += 1
                if why:
                    failed[rel] = why
                    docsbuild.log("FAIL %s: %s" % (rel, why))
                if n % 500 == 0:
                    docsbuild.log("  [%d/%d] %.0fs" % (n, len(todo), time.time() - t0))
    rows, missing = build_index(args.src, pages, lambda rel: cache_path(rel, cache))
    os.makedirs(out_dir, exist_ok=True)
    docsbuild.write_atomic(os.path.join(out_dir, "index.tsv"),
                           "".join("%s\t%s\t%s\n" % r for r in rows))
    cats = {}
    for c, _t, _u in rows:
        cats[c] = cats.get(c, 0) + 1
    docsbuild.log("cppreference: %d pages built, %d up to date, %d failed; index: %d rows "
                  "in %d categories (%d pages not built, left out)"
                  % (counts["built"], counts["kept"], counts["failed"], len(rows),
                     len(cats), len(missing)))
    reasons = {}
    for rel, why in failed.items():
        reasons.setdefault(why.split(":")[0], []).append(rel)
    for why, rels in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
        docsbuild.log("  failed, %s: %d (%s%s)" % (why, len(rels), ", ".join(rels[:5]),
                                                  ", ..." if len(rels) > 5 else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
