#!/usr/bin/env python3
"""Repair GNU Texinfo (makeinfo --html) pages before webextract/pandoc.

Runs for the `texinfo` content opt (docsbuild.convert: stdin HTML -> stdout
HTML, argv[1] = page URL, argv[2] = the opt's value). webextract's own
`texinfo` opt still runs afterwards and removes the Next/Previous/Up panel;
this pass rewrites what pandoc cannot read as the reader sees it:

  definitions   <dl class="def-block"><dt class="def-line"> (Texinfo 7.1+),
                <dl class="first-deffn"><dt class="deffn"> (7.0),
                <dl class="def"><dt id> (6.8), a class-less <dl> whose <dt>
                opens with "Category: " (5.x/6.0), <div class="defun"> (4.x)
                -> a heading one level below the section the definition sits
                in: "Category: " plus the whole definition as ONE code span.
                The heading takes the <dt>'s id; every @deftypefnx line is a
                further heading; the body follows at the left margin.
  code spans    <code>/<samp>/<kbd> holding <var>, <i>, <b>, <em> (a
                metasyntactic variable inside literal text) -> one code span
  @table        <dl class="table|ftable|vtable">, <dl compact> and any other
                <dl> -> a list: the term(s) in bold, the description below
  index ids     a <dd> (or the tail of one) that holds nothing but empty
                <span id>/<a id> index anchors (6.8 writes an entry's anchors
                BEFORE its <dt>) gives those ids to the <dt> they index
  indices       the "Jump to:" letter strip -> one paragraph; the entries
                table -> a heading per letter (carrying the letter's id) and a
                list "entry: section" (rows of two long URLs do not fit a
                table, and an id on a table row cannot be recorded on its row)
  menus         <table class="menu"> (6.8 and older) -> a list
  permalinks    a.copiable-link (7.x), a.copiable-anchor (6.8) removed
  anchors       an empty index anchor at the END of a paragraph moves to its
                start (it left a trailing space); an id on a table row or cell
                becomes an anchor inside the cell, so it is recorded on that
                row and not on the table's first line; a <span id> written
                just before a heading (6.8) goes onto the heading
  <cite>        emphasised
  footnotes     the notes block (<div class="footnotes-segment">, 6.8:
                <div class="footnote">) sits AFTER the node's extent element,
                so the recipe's selector left every note out. It moves into
                the extent as a plain notes list and each "(1)" reference
                becomes a marked footnote reference, which webextract turns
                into GFM footnotes ([^1] / [^1]: text)

Nothing of the page's text is dropped except the permalink glyphs and the
index table's two column captions ("Index Entry", "Section").
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re
import sys

from bs4 import BeautifulSoup, NavigableString, Tag

HEAD = re.compile(r"^h[1-6]$")
# What a definition line's category looks like when no element marks it
# (Texinfo 5 and older): "Function: ", "Data Type: ", "Special Form: " ...
CATEGORY = re.compile(r"^\s*(?:—\s*)?([A-Z][A-Za-z]*(?: [A-Za-z]+){0,3}):\s")


def norm(text):
    return " ".join(text.replace(" ", " ").split())


def is_blank(node):
    return isinstance(node, NavigableString) and not str(node).strip()


def is_id_anchor(node):
    """An element that exists only to carry an id: <a id>, <span id>,
    <a name>, with no text."""
    return (isinstance(node, Tag) and node.name in ("a", "span")
            and (node.get("id") or (node.name == "a" and node.get("name")))
            and not node.get("href")
            and not node.get_text(strip=True) and node.find("img") is None)


def only_id_anchors(node):
    """True when `node` has at least one id anchor and nothing else."""
    kids = [c for c in node.children if not is_blank(c)]
    return bool(kids) and all(is_id_anchor(c) for c in kids)


def new_anchor(soup, ident):
    a = soup.new_tag("a")
    a["id"] = ident
    return a


def take_ids(node):
    """Remove and return the ids `node` and its id-only descendants carry."""
    ids = []
    if node.get("id"):
        ids.append(node["id"])
        del node["id"]
    for a in node.find_all(is_id_anchor):
        ids.append(a.get("id") or a.get("name"))
        a.decompose()
    return ids


# ── permalinks, code spans, cite ────────────────────────────────────────────

def drop_permalinks(soup):
    for a in soup.select("a.copiable-link, a.copiable-anchor"):
        a.decompose()


_PLAIN_INLINE = {"var", "i", "b", "em", "strong", "span", "code", "samp",
                 "kbd", "tt", "u", "small", "big", "sub", "sup"}


def join_code(soup):
    """<code>-C <var>dir</var></code> is one literal with a placeholder in
    it; pandoc closes the span at every inner element. Flatten it."""
    for c in soup.find_all(["code", "samp", "kbd", "tt"]):
        if c.parent is None or c.find_parent("pre") is not None:
            continue
        kids = c.find_all(True)
        if not kids or any(k.name not in _PLAIN_INLINE or k.get("id")
                           for k in kids):
            continue
        text = c.get_text()
        c.clear()
        c.append(NavigableString(text))


_CODE_LIKE = ("code", "samp", "kbd", "tt", "var")


def adjacent_code(soup):
    """<code>*</code><var>punsignedp</var> (makeinfo 4/5): a literal and a
    metavariable written edge to edge are one token; pandoc writes the two
    code spans touching ("`*``punsignedp`"), which markdown reads as one
    broken span. They become one code span, like a <var> inside <code>."""
    def flat(t):
        return isinstance(t, Tag) and t.name in _CODE_LIKE and t.find(True) is None

    for c in soup.find_all(_CODE_LIKE):
        if c.parent is None or not flat(c) or flat(c.previous_sibling) or \
                c.find_parent(["pre"] + list(_CODE_LIKE)) is not None:
            continue
        run, nxt = [c], c.next_sibling
        while flat(nxt):
            run.append(nxt)
            nxt = nxt.next_sibling
        # two <var>s alone are two words in italics on the site, not code
        if len(run) < 2 or all(r.name == "var" for r in run):
            continue
        text = "".join(r.get_text() for r in run)
        for r in run[1:]:
            r.decompose()
        c.name = "code"
        c.attrs = {}
        c.string = text


def cites(soup):
    for c in soup.find_all("cite"):
        c.name = "em"


# webextract's literal-markdown wrapper (raw_md there): the clean pass removes
# these two characters together with the code span around them.
RAW_OPEN, RAW_CLOSE = "\ue004", "\ue005"


def maths(soup):
    """@math{} is <em class="math">. Mostly a number ("-1") and left as the
    italic the site shows; a formula with markdown's own characters in it
    (sin (z) = 1/(2*i) * ...) is not emphasis but maths, and as emphasis it
    needs an escape before every '*': it becomes $tex$ (ruling 8)."""
    for em in soup.select("em.math"):
        if em.find(True) is not None and any(
                k.name not in ("var", "code", "i") for k in em.find_all(True)):
            continue
        text = norm(em.get_text())
        if not re.search(r"[*_\\`]", text) or "$" in text:
            continue
        code = soup.new_tag("code")
        code.string = RAW_OPEN + "$" + text + "$" + RAW_CLOSE
        em.replace_with(code)


# ── anchors ─────────────────────────────────────────────────────────────────

def heading_ids(soup):
    """Texinfo 6.8: <span id="X"></span><h3>..</h3>. The id names the
    heading."""
    for h in soup.find_all(HEAD):
        prev = h.previous_sibling
        while prev is not None and is_blank(prev):
            prev = prev.previous_sibling
        extra = []
        while prev is not None and is_id_anchor(prev):
            extra.append(prev)
            prev = prev.previous_sibling
            while prev is not None and is_blank(prev):
                prev = prev.previous_sibling
        for a in extra:
            ident = a.get("id") or a.get("name")
            a.extract()
            if not h.get("id"):
                h["id"] = ident
            else:
                h.insert(0, new_anchor(soup, ident))


def tail_anchors(soup):
    """<p>text <a class="index-entry-id" id=..></a>\n</p>, or the same at the
    end of the loose text that opens an <li>: the anchor is invisible but the
    space before it is not. Move such anchors to the start of their run of
    inline content (the same line of output) and trim the run's tail."""
    for a in soup.find_all(is_id_anchor):
        if a.parent is None or a.find_parent(["pre", "table"]) is not None \
                or HEAD.match(a.parent.name or ""):
            continue
        nxt = a.next_sibling
        while nxt is not None and (is_blank(nxt) or is_id_anchor(nxt)):
            nxt = nxt.next_sibling
        if nxt is not None and not (isinstance(nxt, Tag) and nxt.name in _BLOCK):
            continue   # text follows on the same line
        first, node, content = a, a.previous_sibling, False
        while node is not None and not (isinstance(node, Tag) and node.name in _BLOCK):
            if not is_blank(node) and not is_id_anchor(node):
                content = True
            first, node = node, node.previous_sibling
        if not content:
            continue
        last = a.previous_sibling
        a.extract()
        first.insert_before(a)
        while last is not None and is_blank(last):
            prev = last.previous_sibling
            last.extract()
            last = prev
        if isinstance(last, NavigableString) and last is not a and \
                str(last) != str(last).rstrip():
            last.replace_with(NavigableString(str(last).rstrip()))


def node_panel(soup):
    """makeinfo 4.x: <div class="node"><a name="Node"></a><p>Next: ..,
    Previous: .., Up: ..<hr></div> before the heading (webextract's texinfo
    opt knows div.header and div.nav-panel only). The links are the page's
    navigation; the node's anchor goes onto the heading that follows."""
    for box in soup.select("div.node"):
        if not re.search(r"\b(Next|Previous|Up):", box.get_text()):
            continue
        ids = [a.get("id") or a.get("name") for a in box.find_all(is_id_anchor)]
        h = box.find_next(HEAD)
        if h is not None:
            for i in reversed(ids):
                if h.get("id") != i and h.find(id=i) is None:
                    h.insert(0, new_anchor(soup, i))
        box.decompose()


def lead_anchors(soup):
    """<li><a id="index-x"></a>\n<a id="index-y"></a>\n<code>MT-Safe</code>,
    <p><a name="index-x"></a>\nNote that ..: the source line breaks around the
    leading index anchors would open the item or paragraph with spaces."""
    seen = set()
    for a in soup.find_all(is_id_anchor):
        box = a.parent
        if box is None or id(box) in seen or a.find_parent(["pre", "table"]) is not None:
            continue
        seen.add(id(box))
        run, nxt = [], None
        for k in box.children:
            if is_blank(k) or is_id_anchor(k):
                run.append(k)
                continue
            nxt = k
            break
        if nxt is None or not any(is_id_anchor(k) for k in run) or \
                (isinstance(nxt, Tag) and nxt.name in _BLOCK):
            continue
        for k in run:
            if is_blank(k):
                k.extract()
        if isinstance(nxt, NavigableString) and str(nxt) != str(nxt).lstrip():
            nxt.replace_with(NavigableString(str(nxt).lstrip()))


def extent_id(soup):
    """The node's own id sits on the wrapper element, which is the element
    the recipe selects, so nothing records it; "#Node-Name" links mean the
    page's heading."""
    for box in soup.select("[class*=-level-extent][id], body > div[id]"):
        h = box.find(HEAD)
        if h is not None and h.get("id") != box["id"] and \
                h.find(id=box["id"]) is None:
            h.insert(0, new_anchor(soup, box["id"]))


def broken_hrefs(soup):
    """@url{<https://x>} comes out as href="<https://x>", which a browser
    resolves against the page. The address is the part between the angle
    brackets; the link text is that address."""
    for a in soup.find_all("a", href=re.compile(r"^(<|&lt;|%3c)https?://", re.I)):
        href = re.sub(r"^(<|&lt;|%3c)|(>|&gt;|%3e)$", "", a["href"], flags=re.I)
        a["href"] = href
        if norm(a.get_text()).strip("<>") == href:
            a.string = href


def var_tokens(soup):
    """_nss_<var>service</var>_<var>function</var> in running text is one
    identifier with placeholders in it. As prose it needs an escape before
    every underscore and breaks into pieces; it is one code span."""
    for v in soup.find_all("var"):
        if v.parent is None or v.find_parent(["code", "samp", "kbd", "pre", "a"]) \
                or HEAD.match(v.parent.name or ""):
            continue
        left, right, nodes = "", "", [v]
        node = v.previous_sibling
        if isinstance(node, NavigableString):
            m = re.search(r"[^\s(\[{,;\"'\u2018\u201c]+$", str(node))
            left = m.group(0) if m else ""
        cur = v
        while True:
            node = cur.next_sibling
            if isinstance(node, NavigableString):
                m = re.match(r"[\w*&\[\]-]+", str(node))
                if not m or "_" not in m.group(0) and m.end() != len(str(node)):
                    part = m.group(0) if m and "_" in m.group(0) else ""
                    right_piece = part
                    nxt = None
                else:
                    right_piece = m.group(0)
                    nxt = node.next_sibling if m.end() == len(str(node)) else None
                if right_piece and isinstance(nxt, Tag) and nxt.name == "var":
                    nodes += [node, nxt]
                    cur = nxt
                    continue
                right = right_piece if "_" in right_piece else ""
                break
            break
        literal = left + "".join(str(n) for n in nodes
                                 if isinstance(n, NavigableString)) + right
        if "_" not in literal:
            continue
        text = left + "".join(n.get_text() if isinstance(n, Tag) else str(n)
                              for n in nodes) + right
        code = soup.new_tag("code")
        code.string = text
        if left:
            prev = v.previous_sibling
            prev.replace_with(NavigableString(str(prev)[:-len(left)]))
        if right:
            after = nodes[-1].next_sibling
            after.replace_with(NavigableString(str(after)[len(right):]))
        v.insert_before(code)
        for n in nodes:
            n.extract()


def table_ids(soup):
    """An id on a row or cell of a real table: webextract records an id on
    table structure at the table's first line. As an anchor inside the cell
    it is recorded on its own row."""
    for cell in soup.select("tr[id], td[id], th[id]"):
        ident = cell["id"]
        del cell["id"]
        tgt = cell if cell.name != "tr" else cell.find(["td", "th"])
        if tgt is not None:
            tgt.insert(0, new_anchor(soup, ident))


# ── definitions ─────────────────────────────────────────────────────────────

# Texinfo 7.0 (gcc 10+ manuals): <dl class="first-deffn ..."> with
# <dt class="deffn ..."> - no def-block / def-line class yet.
DEF_CLASS = re.compile(r"^(first-)?def[a-z]+$")


def is_def_dl(dl):
    cls = dl.get("class") or []
    if "def-block" in cls or "def" in cls:
        return True
    dts = dl.find_all("dt", recursive=False)
    if dts and any(DEF_CLASS.match(c) for c in cls) and all(
            dt.find("span", class_=["category-def", "category"]) is not None
            for dt in dts):
        return True
    if cls or dl.get("compact") is not None:
        return False
    dts = dl.find_all("dt", recursive=False)
    if not dts:
        return False
    for dt in dts:
        if not CATEGORY.match(dt.get_text()) or dt.find("strong") is None:
            return False
    return True


def section_level(node):
    """Level of the section heading `node` sits under: the nearest heading
    before it in the document that this pass did not create."""
    for h in node.find_all_previous(HEAD):
        if not h.get("data-texinfo-def"):
            return int(h.name[1])
    return 1


def def_heading(soup, dt, level):
    ids = take_ids(dt)
    cat = dt.find("span", class_=["category-def", "category"])
    label = ""
    if cat is not None:
        label = norm(cat.get_text())
        cat.decompose()
    elif dt.find("u") is not None and CATEGORY.match(dt.get_text()):
        u = dt.find("u")
        label = norm(u.get_text())
        u.decompose()
    text = norm(dt.get_text())
    if not label:
        m = CATEGORY.match(text + " ")
        if m:
            label, text = m.group(1) + ":", text[m.end():].strip()
    text = text.lstrip("— ").strip()
    h = soup.new_tag("h%d" % level)
    h["data-texinfo-def"] = "1"
    if ids:
        h["id"] = ids[0]
        for extra in ids[1:]:
            h.append(new_anchor(soup, extra))
    if label:
        if not label.endswith(":"):
            label += ":"
        h.append(NavigableString(label + " "))
    code = soup.new_tag("code")
    code.string = text
    h.append(code)
    return h


def definitions(soup):
    dls = [dl for dl in soup.find_all("dl") if is_def_dl(dl)]
    plan = []
    for dl in dls:
        depth = sum(1 for p in dl.parents if any(p is d for d in dls))
        plan.append((dl, min(6, section_level(dl) + 1 + depth)))
    for dl, level in plan:
        out = []
        for ch in list(dl.children):
            if is_blank(ch):
                continue
            if isinstance(ch, Tag) and ch.name == "dt":
                out.append(def_heading(soup, ch, level))
            elif isinstance(ch, Tag) and ch.name == "dd":
                out.extend(block_children(soup, ch))
            else:
                out.append(ch.extract())
        for node in out:
            dl.insert_before(node)
        dl.decompose()
    # Texinfo 4: <div class="defun">&mdash; Function: type <b>name</b> (args)
    # <br><blockquote>body</blockquote></div>
    for div in soup.select("div.defun"):
        level = min(6, section_level(div) + 1)
        line, out = [], []
        for ch in list(div.children):
            if isinstance(ch, Tag) and ch.name == "blockquote":
                if line:
                    out.append(defun_line(soup, line, level))
                    line = []
                out.extend(block_children(soup, ch))
            elif isinstance(ch, Tag) and ch.name == "br":
                if line:
                    out.append(defun_line(soup, line, level))
                    line = []
                ch.extract()
            else:
                line.append(ch.extract())
        if line:
            out.append(defun_line(soup, line, level))
        for node in out:
            if node is not None:
                div.insert_before(node)
        div.decompose()


def defun_line(soup, nodes, level):
    dt = soup.new_tag("dt")
    for n in nodes:
        dt.append(n)
    if not dt.get_text(strip=True):
        ids = take_ids(dt)
        if not ids:
            return None
        p = soup.new_tag("p")
        for i in ids:
            p.append(new_anchor(soup, i))
        return p
    return def_heading(soup, dt, level)


_BLOCK = {"p", "div", "pre", "ul", "ol", "dl", "table", "blockquote", "hr",
          "h1", "h2", "h3", "h4", "h5", "h6", "figure", "address", "center"}


def block_children(soup, box):
    """The children of a <dd>/<blockquote> as a list of blocks: runs of loose
    inline content are wrapped in <p> so that they do not fuse with what is
    put before them."""
    out, run = [], []

    def flush():
        if any(not is_blank(r) for r in run):
            p = soup.new_tag("p")
            for r in run:
                p.append(r)
            out.append(p)
        del run[:]

    for ch in list(box.children):
        ch.extract()
        if isinstance(ch, Tag) and ch.name in _BLOCK:
            flush()
            out.append(ch)
        elif isinstance(ch, Tag) and ch.name == "br" and not run:
            continue
        else:
            run.append(ch)
    flush()
    return out


# ── @table and other definition lists ───────────────────────────────────────

def index_anchor_dds(soup):
    """Texinfo 6.8 writes the index anchors of a @vtable/@ftable entry into
    the PREVIOUS <dd> (or, for the first entry, into a <dd> of their own
    before the first <dt>). Give them to the <dt> that follows."""
    for dl in soup.find_all("dl"):
        pending = []
        for ch in list(dl.children):
            if not isinstance(ch, Tag):
                continue
            if ch.name == "dt":
                for a in pending:
                    ch.insert(0, a)
                pending = []
            elif ch.name == "dd":
                if only_id_anchors(ch):
                    nxt = ch.find_next_sibling(["dt", "dd"])
                    anchors = [c.extract() for c in list(ch.children)
                               if is_id_anchor(c)]
                    if nxt is not None and nxt.name == "dt":
                        pending = anchors[::-1]
                    else:
                        prev = ch.find_previous_sibling("dt")
                        if prev is not None:
                            for a in anchors[::-1]:
                                prev.insert(0, a)
                        else:
                            for a in anchors:
                                dl.insert_before(a)
                    ch.decompose()
                    continue
                nxt = ch.find_next_sibling(["dt", "dd"])
                if nxt is None or nxt.name != "dt":
                    continue
                tail, node = [], (ch.contents[-1] if ch.contents else None)
                while node is not None and (is_blank(node) or is_id_anchor(node)):
                    prev = node.previous_sibling
                    if is_id_anchor(node):
                        tail.append(node)
                    node = prev
                pending = [a.extract() for a in tail]
            elif is_id_anchor(ch):
                pending.insert(0, ch.extract())
        # anchors after the last <dd>: nothing follows to carry them
        for a in pending[::-1]:
            dl.insert_after(a)


def definition_lists(soup):
    """Every remaining <dl> as a list: term(s) in bold, description below."""
    for dl in reversed(soup.find_all("dl")):
        ul = soup.new_tag("ul")
        li = None
        open_terms = False
        if dl.find("dd", recursive=False) is None:
            # @table with @item lines only: a plain list of terms
            for dt in dl.find_all("dt", recursive=False):
                item = soup.new_tag("li")
                for i in take_ids(dt):
                    item.append(new_anchor(soup, i))
                strong = soup.new_tag("strong")
                for c in list(dt.children):
                    strong.append(c.extract())
                trim_edges(strong)
                item.append(strong)
                ul.append(item)
            dl.replace_with(ul)
            continue
        for ch in list(dl.children):
            if is_blank(ch):
                ch.extract()
                continue
            if isinstance(ch, Tag) and ch.name == "dt":
                if li is None or not open_terms:
                    li = soup.new_tag("li")
                    ul.append(li)
                    open_terms = True
                ids = take_ids(ch)
                p = soup.new_tag("p")
                for i in ids:
                    p.append(new_anchor(soup, i))
                strong = soup.new_tag("strong")
                for c in list(ch.children):
                    strong.append(c.extract())
                for sp in strong.find_all("span"):
                    if not sp.get("class") and not sp.get("id"):
                        sp.unwrap()
                trim_edges(strong)
                if strong.get_text(strip=True) or strong.find("img") is not None:
                    p.append(strong)
                if p.contents:
                    li.append(p)
                ch.decompose()
            elif isinstance(ch, Tag) and ch.name == "dd":
                if li is None:
                    li = soup.new_tag("li")
                    ul.append(li)
                open_terms = False
                for b in block_children(soup, ch):
                    li.append(b)
                ch.decompose()
            else:
                # stray content between entries: keep it where it stands
                if li is None:
                    dl.insert_before(ch.extract())
                else:
                    wrap = soup.new_tag("p")
                    wrap.append(ch.extract())
                    li.append(wrap)
        for item in ul.find_all("li", recursive=False):
            if not item.contents:
                item.decompose()
        if ul.contents:
            dl.replace_with(ul)
        else:
            dl.decompose()


def trim_edges(el):
    while el.contents and is_blank(el.contents[0]):
        el.contents[0].extract()
    while el.contents and is_blank(el.contents[-1]):
        el.contents[-1].extract()
    if el.contents:
        first, last = el.contents[0], el.contents[-1]
        if isinstance(first, NavigableString):
            first.replace_with(NavigableString(str(first).lstrip()))
        last = el.contents[-1]
        if isinstance(last, NavigableString):
            last.replace_with(NavigableString(str(last).rstrip()))


# ── indices ─────────────────────────────────────────────────────────────────

def is_letters_table(t):
    return t.find("a", class_=re.compile(r"^summary-letter")) is not None


def is_entries_table(t):
    cls = " ".join(t.get("class") or [])
    if "entries-printindex" in cls or re.search(r"(^| )index-\w+", cls):
        return True
    return t.find("th", id=re.compile(r"_(letter|symbol)-")) is not None


# An index "letter" that is one of markdown's own characters. As link text
# `[` and `\\` need an escape (which the clean pass then mangles), `#` reads
# as a permalink, and a heading "### #" is an empty heading. Alone it is a
# token, and a token that needs escaping becomes a code span (ruling 13).
_MD_SYMBOL = re.compile(r"^[\\[\]#`<>|*]$")


def symbol_code(soup, el):
    text = norm(el.get_text())
    if _MD_SYMBOL.match(text):
        el.clear()
        code = soup.new_tag("code")
        code.string = text
        el.append(code)


def indices(soup):
    for t in soup.find_all("table"):
        if t.parent is None:
            continue
        if is_letters_table(t) and not is_entries_table(t):
            p = soup.new_tag("p")
            th = t.find("th")
            label = norm(th.get_text()) if th is not None else "Jump to:"
            p.append(NavigableString(label))
            for a in t.find_all("a", href=True):
                for b in a.find_all(["b", "strong"]):
                    b.unwrap()
                symbol_code(soup, a)
                p.append(NavigableString(" "))
                p.append(a.extract())
            t.replace_with(p)
    for t in soup.find_all("table"):
        if t.parent is None or not is_entries_table(t):
            continue
        level = min(6, section_level(t) + 1)
        out, ul = [], None
        for tr in t.find_all("tr"):
            letter = tr.find("th", id=True)
            cells = [c for c in tr.find_all(["td", "th"])
                     if c.get_text(strip=True) or c.find("a") is not None]
            if letter is not None:
                h = soup.new_tag("h%d" % level)
                h["id"] = letter["id"]
                h["data-texinfo-def"] = "1"
                h.string = norm(letter.get_text())
                symbol_code(soup, h)
                out.append(h)
                ul = None
                continue
            if not cells or all(c.name == "th" for c in cells):
                continue   # the <hr> separator rows, the column captions
            if ul is None:
                ul = soup.new_tag("ul")
                out.append(ul)
            li = soup.new_tag("li")
            for n, c in enumerate(cells):
                trim_edges(c)
                if n == 0:
                    last = c.contents[-1] if c.contents else None
                    if isinstance(last, NavigableString) and \
                            str(last).rstrip().endswith(":"):
                        last.replace_with(NavigableString(str(last).rstrip()[:-1]))
                    # a sub-entry is indented by its class on the site
                    lvl = re.search(r"index-entry-level-(\d)",
                                    " ".join(c.get("class") or []))
                    if lvl:
                        li["data-level"] = lvl.group(1)
                else:
                    li.append(NavigableString(": " if n == 1 else ", "))
                for k in list(c.children):
                    li.append(k.extract())
            ul.append(li)
        nest_subentries(soup, out)
        for node in out:
            t.insert_before(node)
        t.decompose()


def nest_subentries(soup, blocks):
    for ul in [b for b in blocks if b.name == "ul"]:
        parent = None
        for li in list(ul.find_all("li", recursive=False)):
            if li.get("data-level") and parent is not None:
                del li["data-level"]
                sub = parent.find("ul", recursive=False)
                if sub is None:
                    sub = soup.new_tag("ul")
                    parent.append(sub)
                sub.append(li.extract())
            else:
                if li.get("data-level"):
                    del li["data-level"]
                parent = li


# ── menus ───────────────────────────────────────────────────────────────────

def menus(soup):
    """<table class="menu">: one row per node, "• <a>Node</a>:" + spacer +
    description; a <th colspan><pre class="menu-comment"> row is a caption
    between groups."""
    for t in soup.select("table.menu"):
        out, ul = [], None
        for tr in t.find_all("tr"):
            comment = tr.find("pre", class_="menu-comment")
            if comment is not None or tr.find("th") is not None:
                text = norm((comment or tr).get_text())
                ul = None
                if text:
                    p = soup.new_tag("p")
                    p.string = text
                    out.append(p)
                continue
            cells = [c for c in tr.find_all("td") if norm(c.get_text())]
            if not cells:
                continue
            if ul is None:
                ul = soup.new_tag("ul")
                out.append(ul)
            li = soup.new_tag("li")
            first = cells[0]
            trim_edges(first)
            head = first.contents[0] if first.contents else None
            if isinstance(head, NavigableString):
                head.replace_with(NavigableString(
                    re.sub(r"^[\s•*]+", "", str(head))))
            tail = first.contents[-1] if first.contents else None
            desc = [c for c in cells[1:]]
            if isinstance(tail, NavigableString):
                s = re.sub(r":+\s*$", "", str(tail))
                tail.replace_with(NavigableString(s))
            for k in list(first.children):
                li.append(k.extract())
            for c in desc:
                trim_edges(c)
                li.append(NavigableString(": "))
                for k in list(c.children):
                    li.append(k.extract())
            ul.append(li)
        for node in out:
            t.insert_before(node)
        t.decompose()


# ── footnotes ───────────────────────────────────────────────────────────────

def footnotes(soup):
    head = soup.find(HEAD, class_="footnotes-heading")
    if head is None:
        return
    box = head.find_parent("div")
    if box is None:
        return
    ol, li = soup.new_tag("ol"), None
    for ch in list(box.children):
        if ch is head or is_blank(ch) or getattr(ch, "name", None) == "hr":
            continue
        mark = ch.find("a", id=re.compile(r"^FOOT")) \
            if isinstance(ch, Tag) and HEAD.match(ch.name or "") else None
        if mark is not None:
            li = soup.new_tag("li")
            li["id"] = mark["id"]
            m = re.search(r"\d+", mark.get_text())
            li["value"] = m.group(0) if m else str(len(ol.contents) + 1)
            ol.append(li)
        elif li is not None:
            li.append(ch.extract())
    if not ol.contents:
        return
    if ol.contents[0].get("value", "1") != "1":
        ol["start"] = ol.contents[0]["value"]
    for a in soup.find_all("a", class_="footnote", href=re.compile(r"^#FOOT")):
        label = re.sub(r"[^\w]", "", a.get_text())
        sup = soup.new_tag("sup")
        ref = soup.new_tag("a", href=a["href"])
        ref["class"] = "footnote-ref"
        ref.string = label
        sup.append(ref)
        a.replace_with(sup)
    wrap = soup.new_tag("div")
    wrap["class"] = "footnotes"
    head.extract()
    for cls in ("footnotes-heading",):
        head["class"] = [c for c in head.get("class", []) if c != cls] or None
        if head.get("class") is None:
            del head["class"]
    wrap.append(head)
    wrap.append(ol)
    extent = soup.select_one("[class*=-level-extent]") or \
        soup.select_one("body > div[id]")
    box.decompose()
    if extent is not None:
        extent.append(wrap)
    elif soup.body is not None:
        soup.body.append(wrap)


def main():
    soup = BeautifulSoup(sys.stdin.read(), "lxml")
    footnotes(soup)
    drop_permalinks(soup)
    broken_hrefs(soup)
    join_code(soup)
    adjacent_code(soup)
    var_tokens(soup)
    cites(soup)
    maths(soup)
    node_panel(soup)
    extent_id(soup)
    heading_ids(soup)
    index_anchor_dds(soup)
    definitions(soup)
    definition_lists(soup)
    indices(soup)
    menus(soup)
    table_ids(soup)
    tail_anchors(soup)
    lead_anchors(soup)
    for h in soup.find_all(attrs={"data-texinfo-def": True}):
        del h["data-texinfo-def"]
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
