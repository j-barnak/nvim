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
    md, anchors = hard_breaks(md, anchors, rel)
    return md.rstrip("\n") + "\n", anchors


# A line that is a call in a code span and ends in a hard break reads, to the
# reader and to docs_lint, as a signature left as a paragraph. On the live
# site two things make such lines: a symbol index lists names it has no page
# for yet as plain `name()` (since C++26) lines between <br>s, and a table
# cell breaks one expression over lines (`a.get_allocator()` / `==` / ...).
_CALL_BREAK = re.compile(r"[ \t>]*`[A-Za-z_][^`]*\(.*\)[^`]*`.*  ")


def hard_breaks(md, anchors, rel):
    """A symbol index's run of <br>-separated entries that holds a name the
    site has no page for becomes a list (one entry per item, nothing moves);
    elsewhere a call-in-code-span line that
    ends in a hard break is joined to the line after it (anchors below move
    up)."""
    # a list item whose content starts on the next line (a member whose type
    # differs by revision) keeps no trailing space after its marker
    md = re.sub(r"(?m)^([ \t>]*(?:[-*+]|\d+[.)])) +$", r"\1", md)
    lines = md.split("\n")
    if "/symbol_index" in "/" + rel or rel.endswith("symbol_index"):
        i = 0
        while i < len(lines):
            j = i
            while j < len(lines) and lines[j].endswith("  ") and lines[j].strip() and \
                    not lines[j].startswith((" ", "-", "#", "|", ">", "*")):
                j += 1
            if j > i and j < len(lines) and lines[j].strip() and not lines[j].startswith((" ", "#", "|", ">")):
                j += 1          # the run's last entry has no break
            # only a run holding a name with no page (no link: the line would
            # read as a signature); the others keep the site's <br> layout
            if j - i >= 2 and any(_CALL_BREAK.fullmatch(lines[k] + ("" if lines[k].endswith("  ") else "  "))
                                  for k in range(i, j)):
                for k in range(i, j):
                    lines[k] = "- " + lines[k].rstrip()
                i = j
            else:
                i += 1
        return "\n".join(lines), anchors
    out, gone = [], []
    for n, line in enumerate(lines, 1):
        if out and gone and gone[-1] == -n:
            # this line was joined onto the previous one
            gone[-1] = n
            prev = out.pop()
            joined = prev[:-2].rstrip() + " " + line.strip()
            out.append(joined)
            if _CALL_BREAK.fullmatch(joined) and n < len(lines) and lines[n].strip():
                gone.append(-(n + 1))
            continue
        out.append(line)
        if _CALL_BREAK.fullmatch(line) and n < len(lines) and lines[n].strip() and \
                (len(lines[n]) - len(lines[n].lstrip(" "))) == (len(line) - len(line.lstrip(" "))):
            gone.append(-(n + 1))
    gone = [g for g in gone if g > 0]
    if gone:
        import bisect
        anchors = [[i, str(int(n) - bisect.bisect_left(gone, int(n)))] for i, n in anchors]
    return "\n".join(out), anchors


def read_source(src, rel):
    """A page's HTML: the live site's copy when `fetch` has cached it (put
    into the archive's form by from_live), else the archive's."""
    lp = live_body(rel)
    if lp:
        with open(lp, "rb") as fh:
            return from_live(docsbuild.decode(fh.read()))
    with open(os.path.join(src, "en", rel + ".html"), encoding="utf-8") as fh:
        return fh.read()


def source_path(src, rel):
    return live_body(rel) or os.path.join(src, "en", rel + ".html")


# ── the live site ───────────────────────────────────────────────────────────
#
# The archive is a snapshot (2025-02); the site has moved on (C++26
# reflection, <hive>, <contracts>, the C header pages). `fetch` brings every
# page of the archive, every page the live indexes (symbol indexes, header
# lists) link, and every page those link, into the docsbuild HTML cache at
# 1 request/s, and records what it learned in LIVE_RECORD:
#     pages: {rel: {"status": 200|404|..., "to": rel of a redirect target}}
# The build then reads a page from the live copy when there is one. Page
# names stay the archive's (operator""s is operator_q__q_s, a "*" is _star_),
# so URLs in the library do not change; a page the site now redirects to
# another (add_sat -> saturating_add) is replaced by its target.
LIVE_SITE = "https://en.cppreference.com/"
LIVE_DELAY = 1.0
LIVE_RECORD = os.path.expanduser("~/.cache/nvim/docs-html/cppreference/live.json")
LIVE_INDEXES = ["cpp/symbol_index"] + ["cpp/symbol_index/" + s for s in (
    "chrono", "chrono_literals", "complex_literals", "contracts", "execution", "expos",
    "filesystem", "linalg", "literals", "macro", "meta", "numbers", "placeholders", "pmr",
    "ranges", "regex_constants", "rel_ops", "string_literals", "string_view_literals",
    "this_thread", "views", "zombie_names")] + ["c/index", "cpp/header", "c/header", "cpp", "c",
                                               "Main_Page"]
_ESC = (('"', "_q_"), ("*", "_star_"))
_LIVE = None


def live_record():
    global _LIVE
    if _LIVE is None:
        try:
            with open(LIVE_RECORD, encoding="utf-8") as fh:
                _LIVE = json.load(fh)
        except (OSError, ValueError):
            _LIVE = {}
        _LIVE.setdefault("pages", {})
    return _LIVE


def live_url(rel):
    from urllib.parse import quote
    p = rel
    for ch, esc in _ESC:
        p = p.replace(esc, ch)
    if p == "Main_Page":
        return LIVE_SITE
    return LIVE_SITE + quote(p, safe="/()~,!+-._:'")


def rel_of_path(path):
    """A site path ("/cpp/chrono/operator%22%22d", "/w/cpp.html", "/") as an
    archive page name, or None when it is not a reference page."""
    from urllib.parse import unquote
    p = unquote(path).lstrip("/")
    if p.startswith("w/"):
        p = p[2:]
    if p.endswith(".html"):
        p = p[:-5]
    if p in ("", "Main_Page"):
        return "Main_Page"
    if not (p in ("c", "cpp", "index") or p.startswith(("c/", "cpp/"))):
        return None
    for ch, esc in _ESC:
        p = p.replace(ch, esc)
    return p


def live_body(rel):
    """The cached live HTML of a page, when fetch got it (status 200 and not
    a redirect to another page)."""
    rec = live_record()["pages"].get(rel)
    if not rec or rec.get("status") != 200 or rec.get("to"):
        return None
    key = sha(live_url(rel))
    p = os.path.join(docsbuild.HTMLCACHE, key[:2], key)
    return p if os.path.exists(p) else None


def live_redirects():
    return {r: v["to"] for r, v in live_record()["pages"].items() if v.get("to")}


_SITE_HREF = re.compile(r'href="(?:https?://(?:en\.)?cppreference\.com)?(/[^"#?]*)?(#[^"]*)?"')
_HL_DIV = re.compile(r'<div((?:\s+(?!class=)[\w-]+="[^"]*")*)\s+class="mw-highlight mw-highlight-lang-([\w+-]+)[^"]*"')


def from_live(html, redirects=None):
    """A live page (MediaWiki 1.43) in the archive's (html-book, MediaWiki
    1.21) form, which is what the prefilter reads: links to reference pages
    are /w/<page>.html (a redirected page's links go to its target);
    pygments listings are GeSHi boxes (div.mw-geshi > .source-LANG > pre)."""
    redirects = live_redirects() if redirects is None else redirects

    def link(m):
        path, frag = m.group(1), m.group(2) or ""
        if path is None:
            return m.group(0)
        rel = rel_of_path(path)
        if rel is None:
            return m.group(0)
        seen = set()
        while rel in redirects and rel not in seen:
            seen.add(rel)
            rel = redirects[rel]
        return 'href="/w/%s.html%s"' % (rel.replace('"', "&quot;"), frag)
    html = _SITE_HREF.sub(link, html)
    return _HL_DIV.sub(lambda m: '<div%s class="mw-geshi %s source-%s"' % (m.group(1), m.group(2), m.group(2)),
                       html)


def _live_links(html):
    """Reference pages a live page's article links (blue links only)."""
    from html import unescape
    i = html.find('id="mw-content-text"')
    j = html.find('id="catlinks"', i)
    body = html[i:j if j > 0 else len(html)] if i >= 0 else ""
    out = []
    for m in re.finditer(r'<a href="([^"]*)"([^>]*)>', body):
        if 'class="new"' in m.group(2) or "redlink=1" in m.group(1):
            continue
        href = unescape(m.group(1))
        mm = re.match(r"(?:https?://(?:en\.)?cppreference\.com)?(/[^#?]*)", href)
        if not mm or "://" in href and "cppreference.com" not in href:
            continue
        rel = rel_of_path(mm.group(1))
        if rel:
            out.append(rel)
    return out


def fetch_live(src, refresh=False, only_new=False, limit=0):
    """Fetch the live site's copy of every page (see LIVE_RECORD), politely,
    resumable: the record is saved every 25 pages."""
    from collections import deque
    from urllib.parse import urlsplit
    rec = live_record()
    pages = rec["pages"]
    archive = set(pf.load_known(os.path.join(src, "en")))
    queue, queued = deque(), set()

    def want(rel, front=False):
        if rel and rel not in queued:
            queued.add(rel)
            (queue.appendleft if front else queue.append)(rel)
    for r in LIVE_INDEXES:
        want(r)
    if not only_new:
        for r in sorted(archive):
            want(r)
    done = n = 0
    t0 = time.time()
    while queue:
        rel = queue.popleft()
        old = pages.get(rel)
        if old and not refresh and (old.get("status") in (404, 410) or old.get("to")
                                    or live_body(rel)):
            if old.get("to"):
                want(old["to"], True)
            elif old.get("status") == 200:
                for q in _live_links(docsbuild.decode(open(live_body(rel), "rb").read())):
                    if q not in archive and q not in pages:
                        want(q, True)
            continue
        url = live_url(rel)
        f = docsbuild.fetch_ex(url, refresh=refresh, delay=LIVE_DELAY)
        n += 1
        entry = {"status": f.status}
        if f.ok:
            entry["status"] = 200
            meta = os.path.join(docsbuild.HTMLCACHE, sha(url)[:2], sha(url) + ".json")
            final = ""
            try:
                with open(meta, encoding="utf-8") as fh:
                    final = json.load(fh).get("final_url") or ""
            except (OSError, ValueError):
                pass
            html = docsbuild.decode(f.data)
            # a MediaWiki redirect answers 200 with the target's page
            # (a JSON string: a page name may hold an escaped quote, operator"")
            m = re.search(r'"wgPageName":"((?:[^"\\]|\\.)*)"', html)
            target = rel_of_path("/" + json.loads('"%s"' % m.group(1))) if m else None
            if target is None and final:
                target = rel_of_path(urlsplit(final).path)
            if target and target != rel:
                entry["to"] = target
                want(target, True)
            else:
                # new pages pull in the pages they link (C++26 sections)
                for q in _live_links(html):
                    if q not in archive and q not in pages:
                        want(q, rel not in archive)
        elif f.network:
            docsbuild.log("network: %s (%s); stopping, run again to resume" % (url, f.error))
            break
        pages[rel] = entry
        done += 1
        if done % 25 == 0:
            rec["fetched"] = time.time()
            docsbuild.write_atomic(LIVE_RECORD, json.dumps(rec))
            docsbuild.log("  [%d/%d] %d requests, %.0fs" % (done, done + len(queue), n,
                                                           time.time() - t0))
        if limit and n >= limit:
            break
    rec["fetched"] = time.time()
    docsbuild.write_atomic(LIVE_RECORD, json.dumps(rec))
    st = {}
    for v in pages.values():
        k = "redirect" if v.get("to") else str(v.get("status"))
        st[k] = st.get(k, 0) + 1
    docsbuild.log("live: %d pages recorded (%s); %d requests this run"
                  % (len(pages), ", ".join("%s %d" % kv for kv in sorted(st.items())), n))
    return 0


_KNOWN = None


def _worker_init(src):
    global _KNOWN
    _KNOWN = set(all_pages(src))


def build_one(args):
    src, rel, force, stamp, cache = args
    dest = cache_path(rel, cache)
    try:
        spath = source_path(src, rel)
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


# ── links to sections a page does not have ──────────────────────────────────

_MDLINK = re.compile(r"(\[(?:[^\]\\]|\\.)*\])\((<?)([^)\s>#]*)#([^)\s>]+?)(>?)\)")


def prune_fragments(pages, cache):
    """A link to #section of a page (or of its own page) that the target
    does not define - the live site links feature-test macros and index
    letters its pages lack - loses the fragment: it opens the page instead
    of failing (a same-page link becomes its text). The target's anchors are
    its .anc ids and heading slugs, the same test the update's anchors gate
    makes. Returns the number of links changed."""
    from urllib.parse import unquote
    have = {}

    def targets(url):
        if url not in have:
            p = os.path.join(cache, sha(url) + ".txt")
            if not os.path.exists(p):
                have[url] = None
            else:
                ids = set(docsbuild.read_anc(p[:-4] + ".anc"))
                with open(p, encoding="utf-8") as fh:
                    slugs = docsbuild.heading_slugs(fh.read())
                have[url] = (ids, slugs)
        return have[url]
    changed = 0
    for rel in pages:
        p = cache_path(rel, cache)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            md = fh.read()
        here = url_of(rel)
        n = [0]

        def fix(m):
            label, lt, page, frag, gt = m.groups()
            url = page or here
            if not url.startswith(BASE):
                return m.group(0)
            t = targets(url)
            if t is None:
                return m.group(0)
            f = unquote(frag)
            if f in t[0] or f.lower() in t[1]:
                return m.group(0)
            n[0] += 1
            if not page or url == here:
                return label[1:-1]
            return "%s(%s%s%s)" % (label, lt, page, gt)
        new = _MDLINK.sub(fix, md)
        if n[0]:
            docsbuild.write_atomic(p, new)
            changed += n[0]
    return changed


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
    """The archive's pages and the live site's new ones, less the pages the
    site now redirects elsewhere (their target is in the set instead) and
    the live pages whose fetch failed."""
    pages = set(pf.load_known(os.path.join(src, "en")))
    live = live_record()["pages"]
    for rel, v in live.items():
        if not v.get("to") and rel not in pages and live_body(rel):
            pages.add(rel)
    for rel, to in live_redirects().items():
        if to in pages:
            pages.discard(rel)
    return sorted(pages)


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
    ("contract", "Contracts (contract assertions)"),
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
    ap.add_argument("cmd", nargs="?", default="build", choices=["build", "page", "index", "fetch"])
    ap.add_argument("path", nargs="?")
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="fetch: ask the site again for "
                    "pages already fetched (conditional requests)")
    ap.add_argument("--only-new", action="store_true", help="fetch: only the pages the live "
                    "indexes reach that the archive does not have")
    ap.add_argument("--limit", type=int, default=0, help="fetch: stop after this many requests")
    ap.add_argument("--only", default="", help="build only pages under this path prefix")
    ap.add_argument("--dest", default=DOCS, help="docs root to write into (default: "
                    "Resources/docs); pages go to <dest>/.webcache, the index to "
                    "<dest>/cppreference")
    args = ap.parse_args()

    ensure_source(args.src)
    if args.cmd == "fetch":
        return fetch_live(args.src, args.refresh, args.only_new, args.limit)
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
    if args.cmd == "build":
        pruned = prune_fragments(pages, cache)
        docsbuild.log("cppreference: %d #fragment links to sections their page lacks "
                      "now link the page" % pruned)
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
