#!/usr/bin/env python3
"""Repair a cppreference.com page (the offline "html-book" archive, MediaWiki
1.21 output) BEFORE the webextract/pandoc pipeline, HTML to HTML.

    cppref_prefilter.py <page> [--root DIR] < page.html > repaired.html

<page> is the page's path under en/ without ".html" (cpp/container/vector),
or its URL (which is what docsbuild.convert passes when the content opts
name `cppref`; cppreference_build.py calls prefilter() itself and therefore
does NOT put `cppref` in the opts, so the pass never runs twice);
--root is the archive's en/ directory, used to tell a link to a page the
archive holds from a dead one (without it every wiki link is kept). The output
is a single <div id="mw-content-text" class="mw-parser-output"> that both
`webextract.py mediawiki` and `webextract.py content 'div#mw-content-text'`
select. cppreference_build.py imports prefilter() instead of piping.

Why a prefilter. Nearly everything on a cppreference page is a TABLE that is
not a table: the navigation bars, the declaration box, the parameter list, the
member lists, the "since C++11 / until C++11" revision boxes and the grammar
boxes are all layout tables built by wiki templates. Left to the pipeline each
becomes a pipe table (a three-column table holding one declaration and "(1)"),
or is flattened to a run of words with its code spans lost. Each template is
rewritten here into the structure it draws:

    div.t-navbar            dropped (the picker and the links replace it)
    table.t-dcl-begin       "Defined in header <x>" + ONE fenced block per
                            header group, each declaration as written, its
                            number and version notes a trailing comment on the
                            declaration's last line:
                                void push_back( T&& value );  // (2) (since C++11)
    table.t-par-begin       a list:  - **value** – the value to append
    table.t-dsc-begin       a list:  - [`push_back`](url) – adds ... (public
                            member function); header rows become bold lines
    table.t-rev-begin       one blockquote per box, each alternative a
                            paragraph labelled **(since C++11)**
    table.t-sdsc-begin      a list, one grammar alternative per item:
                            - **(1)** `[` *captures* `]` ... (until C++23)
    div.t-li1/2/3           a (nested) list whose items keep their own label:
                            - **1)** ...
    span.t-mark*            plain "(since C++20)" with a space in front
    inline code             span.t-c / span.mw-geshi / code / tt / span.t-lc
                            and any run of them that touch become ONE <code>
    div.t-example           the "Run this code" button dropped; the source
                            fenced with its language, the output fenced bare
    data tables             (wikitable, dsctable, feature-test macros) kept as
                            tables with colspan/rowspan expanded; a table with
                            block content in a cell becomes a list of records

Footer chrome, edit links, the table of contents, maintenance boxes ("This
section is incomplete") and images are dropped. Links are resolved against the
page's own URL, https://en.cppreference.com/w/<page>.html, so the viewer can
hash them; a link to a page the archive lacks keeps its text and loses the
link.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

BASE = "https://en.cppreference.com/w/"
TABLE_TOKEN = "CPPREFTABLE%05dQ"
TABLE_TOKEN_RE = re.compile(r"CPPREFTABLE(\d{5})Q")
PIPE = "\ue0f1"          # stands for "|" inside a table cell
LIST_BREAK = "CPPREFLISTBREAKQ"
DASH = "–"

BLOCK = {"p", "div", "ul", "ol", "dl", "table", "pre", "blockquote", "h1", "h2",
         "h3", "h4", "h5", "h6", "hr", "li", "dd", "dt", "tr", "td", "th",
         "tbody", "thead", "center"}
BLOCK_CONTENT = {"p", "div", "ul", "ol", "dl", "table", "pre", "blockquote",
                 "h1", "h2", "h3", "h4", "h5", "h6", "hr", "center"}

_HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]

_SUP = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
_SUB = str.maketrans("0123456789+-=()aeoxhklmnpstijruv",
                     "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼᵣᵤᵥ")
_SUP_OK = set("0123456789+-=()ni")
_SUB_OK = set("0123456789+-=()aeoxhklmnpstijruv")
# A name that markdown would mangle or escape (`vector<bool>`, `va_arg`,
# `operator[]`) or that is plainly an identifier (`std::sort`): written as
# code wherever it stands as plain text in a title or a heading, so that no
# backslash escape is ever shown for it and a literal search finds it.
_NEEDS_CODE = re.compile(r"[<>_*\[\]`\\]|::|^operator\b|^~")


def code_title(soup, tag, text):
    """Fill a heading with `text`, its names as code. "a, b, c" where every
    part is a single name becomes one code span per name; otherwise each
    blank-separated word that needs it is code and the rest is prose
    ("Standard library header `<vector>`")."""
    tag.clear()
    if not _NEEDS_CODE.search(text) and not any(_NEEDS_CODE.search(w) for w in text.split()):
        tag.append(NavigableString(text))
        return
    parts = text.split(", ")
    single = re.compile(r"(?:operator ?)?\S+(?: (?:new|delete)(?:\[\])?)?")
    if all(single.fullmatch(p) for p in parts) and (len(parts) > 1 or " " not in text
                                                     or text.startswith("operator")):
        for i, p in enumerate(parts):
            if i:
                tag.append(NavigableString(", "))
            tag.append(new(soup, "code", p))
        return
    words = text.split(" ")
    i = 0
    while i < len(words):
        w = words[i]
        if i:
            tag.append(NavigableString(" "))
        if _NEEDS_CODE.search(w):
            # trailing punctuation stays outside the span
            m = re.fullmatch(r"(.*?)([,.;:]?)", w)
            tag.append(new(soup, "code", m.group(1)))
            if m.group(2):
                tag.append(NavigableString(m.group(2)))
        else:
            tag.append(NavigableString(w))
        i += 1


def page_url(rel):
    return BASE + rel + ".html"


def norm(text):
    return " ".join(text.replace("\u00a0", " ").split())


def classes(node):
    return node.get("class") or [] if isinstance(node, Tag) else []


def has_class(node, *names):
    cl = classes(node)
    return any(n in cl for n in names)


def is_blank(node):
    return isinstance(node, NavigableString) and not str(node).strip()


def own_rows(table):
    """<tr> elements that belong to this table, not to one nested in it."""
    return [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]


def own_cells(tr):
    return [c for c in tr.find_all(["td", "th"]) if c.find_parent("tr") is tr]


def new(soup, name, *children, **attrs):
    tag = soup.new_tag(name)
    for k, v in attrs.items():
        tag[k.rstrip("_").replace("data_", "data-")] = v
    for ch in children:
        if ch is None:
            continue
        tag.append(NavigableString(ch) if isinstance(ch, str)
                   and not isinstance(ch, NavigableString) else ch)
    return tag


def move_children(src, dst):
    for ch in list(src.children):
        dst.append(ch.extract())


def strip_edges(node):
    """Drop leading and trailing whitespace-only strings and <br>s."""
    while node.contents and (is_blank(node.contents[0]) or
                             getattr(node.contents[0], "name", None) == "br"):
        node.contents[0].extract()
    while node.contents and (is_blank(node.contents[-1]) or
                             getattr(node.contents[-1], "name", None) == "br"):
        node.contents[-1].extract()
    if node.contents and isinstance(node.contents[0], NavigableString):
        node.contents[0].replace_with(NavigableString(str(node.contents[0]).lstrip()))
    if node.contents and isinstance(node.contents[-1], NavigableString):
        node.contents[-1].replace_with(NavigableString(str(node.contents[-1]).rstrip()))


def has_block(node):
    return node.find(list(BLOCK_CONTENT)) is not None


def lead_and_blocks(soup, cell, lead=()):
    """The children of `cell` as [<p>lead + leading inline run</p>, block...]:
    a label that has to start the first line of text (a parameter name, a
    revision mark) joins the cell's first paragraph instead of standing on a
    line of its own above it."""
    strip_edges(cell)
    out, p = [], new(soup, "p")
    for x in lead:
        p.append(x)
    kids = list(cell.children)
    i = 0
    # a first <p> is the same line as the label
    while i < len(kids) and is_blank(kids[i]):
        i += 1
    if i < len(kids) and getattr(kids[i], "name", None) == "p":
        first = kids[i].extract()
        strip_edges(first)
        if first.contents and p.contents:
            p.append(NavigableString(" "))
        move_children(first, p)
        i += 1
    else:
        started = False
        while i < len(kids):
            k = kids[i]
            if isinstance(k, Tag) and k.name in BLOCK_CONTENT:
                break
            if not started and not is_blank(k):
                if p.contents:
                    p.append(NavigableString(" "))
                if isinstance(k, NavigableString):
                    k.extract()
                    k = NavigableString(str(k).lstrip())
            if not is_blank(k) or started:
                started = True
                p.append(k.extract() if k.parent is not None else k)
            i += 1
    strip_edges(p) if not lead else None
    if p.contents:
        out.append(p)
    run = None
    for k in kids[i:]:
        if isinstance(k, Tag) and k.name in BLOCK_CONTENT:
            run = None
            out.append(k.extract())
        elif is_blank(k):
            if run is not None:
                run.append(k.extract())
        else:
            if run is None:
                run = new(soup, "p")
                out.append(run)
            run.append(k.extract())
    return out


def fill_li(li, nodes):
    """An item that is one paragraph is written without the <p>, so a list of
    such items is a tight list (no blank line between members)."""
    if len(nodes) == 1 and nodes[0].name == "p":
        move_children(nodes[0], li)
    else:
        for n in nodes:
            li.append(n)
    return li


def marks_text(node):
    """The version marks of a cell: "(since C++11) (constexpr since C++20)"."""
    marks = [norm(m.get_text()) for m in node.select(".t-mark-rev, .t-mark, .t-cmark")
             if m.find_parent(class_=["t-mark-rev", "t-mark", "t-cmark"]) is None]
    marks = [m for m in marks if m]
    return " ".join(marks) if marks else norm(node.get_text())


# ── code ────────────────────────────────────────────────────────────────────

def geshi_lang(node):
    for c in classes(node):
        if c.startswith("source-"):
            return c[len("source-"):]
    return ""


def verbatim(node):
    """The text of a highlighted listing: <br> is a line end, U+00A0 a space,
    trailing blanks dropped."""
    for br in node.find_all("br"):
        br.replace_with("\n")
    text = node.get_text().replace("\u00a0", " ")
    return "\n".join(l.rstrip() for l in text.split("\n"))


def code_block(soup, text, lang):
    """<pre><code class="language-X">: the shape pandoc fences. data-code is
    an attribute pandoc cannot write in gfm, so a block with no language is
    fenced bare instead of being indented (same trick as webextract)."""
    pre, code = soup.new_tag("pre"), soup.new_tag("code")
    if lang and lang not in ("text", "none"):
        code["class"] = "language-" + lang
    else:
        code["data-code"] = "1"
    code.string = text.strip("\n") + "\n"
    pre.append(code)
    return pre


def block_code(soup, root):
    for box in root.select("div.mw-geshi"):
        pre = box.find("pre")
        if pre is None:
            continue
        inner = pre.find_parent("div")
        lang = geshi_lang(inner) or geshi_lang(box)
        box.replace_with(code_block(soup, verbatim(pre), lang))
    # A bare <pre> (wiki text indented by one space): verbatim, no language.
    for pre in root.find_all("pre"):
        if pre.find("code") is None:
            pre.replace_with(code_block(soup, verbatim(pre), ""))


def decl_text(cell):
    """One declaration exactly as the page shows it. Inside the highlighted
    span every source line ends in <br/> and the wiki wraps the indented lines
    in a <p>, so the line structure is the <br>s and the paragraph edges; blank
    lines are an artifact of that wrapping, never part of a declaration."""
    for br in cell.find_all("br"):
        br.replace_with("\n")
    for p in cell.find_all("p"):
        p.insert_before(NavigableString("\n"))
        p.insert_after(NavigableString("\n"))
    text = cell.get_text().replace("\u00a0", " ").replace("\ufeff", "")
    lines = [l.rstrip() for l in text.split("\n")]
    lines = [l for l in lines if l.strip()]
    if not lines:
        return []
    # a one-line declaration carries the cell's own padding space
    cut = min(len(l) - len(l.lstrip(" ")) for l in lines)
    if len(lines) == 1:
        cut = len(lines[0]) - len(lines[0].lstrip(" "))
    elif cut and lines[0][:1] == " " and all(l[:1] != " " for l in lines[1:]):
        cut = 0
    if len(lines) > 1 and lines[0][:1] == " " and not all(l[:1] == " " for l in lines):
        lines[0] = lines[0].lstrip(" ")
        cut = 0
    return [l[cut:] for l in lines]


# ── table.t-dcl-begin ───────────────────────────────────────────────────────

def dcl_table(soup, table, lang):
    out = []            # replacement nodes
    decls = []          # [(lines, comment)] of the open block
    anchors = []

    def flush():
        if not decls:
            return
        text = []
        for i, (lines, comment) in enumerate(decls):
            if i and (len(lines) > 1 or len(decls[i - 1][0]) > 1):
                text.append("")
            lines = list(lines)
            if comment:
                lines[-1] += "  // " + comment
            text.extend(lines)
        for a in anchors:
            out.append(new(soup, "span", id=a))
        del anchors[:]
        out.append(code_block(soup, "\n".join(text), lang))
        del decls[:]

    # A declaration box in the name cell of a member list (the data members
    # of a struct): one-line declarations there are the item's name, as code.
    holder = table.find_parent("td")
    in_list = holder is not None and has_class(holder.find_parent("tr"), "t-dsc") \
        and holder.find_parent("table") is not None \
        and has_class(holder.find_parent("table"), "t-dsc-begin")
    rows = own_rows(table)
    if in_list and all(has_class(tr, "t-dcl", "t-dcl-sep") for tr in rows):
        parts = []
        for tr in rows:
            cells = own_cells(tr)
            if not has_class(tr, "t-dcl") or not cells:
                continue
            notes = " ".join(x for x in (norm(cells[1].get_text()) if len(cells) > 1 else "",
                                         marks_text(cells[2]) if len(cells) > 2 else "") if x)
            lines = decl_text(cells[0])
            if len(lines) != 1:
                parts = None
                break
            parts.append((lines[0], notes))
        if parts:
            for i, (line, notes) in enumerate(parts):
                if i:
                    out.append(soup.new_tag("br"))
                out.append(new(soup, "code", line))
                if notes:
                    out.append(NavigableString(" " + notes))
            return out
    group_num, group_notes, group_body = "", "", None
    for tr in own_rows(table):
        cells = own_cells(tr)
        body = tr.find_parent("tbody")
        if body is not group_body:
            group_num, group_notes, group_body = "", "", body
        if has_class(tr, "t-dcl-rev-aux"):
            group_num = norm(cells[1].get_text()) if len(cells) > 1 else ""
            group_notes = marks_text(cells[2]) if len(cells) > 2 else ""
            continue
        if has_class(tr, "t-dcl-sep"):
            continue
        if has_class(tr, "t-dsc-header", "t-dcl-header"):
            flush()
            if cells and norm(cells[0].get_text()):
                inner = cells[0].find("div") or cells[0]
                p = new(soup, "p")
                strip_edges(inner)
                move_children(inner, p)
                extra = " ".join(marks_text(c) for c in cells[1:] if norm(c.get_text()))
                if extra:
                    p.append(NavigableString(" " + extra))
                out.append(p)
            continue
        if has_class(tr, "t-dcl-h"):
            flush()
            if cells and norm(cells[0].get_text()):
                strong = new(soup, "strong")
                for c in cells:
                    for br in c.find_all("br"):
                        br.replace_with(NavigableString(" "))
                    for d in c.find_all("div"):
                        d.insert_after(NavigableString(" "))
                        d.unwrap()
                    strip_edges(c)
                    if strong.contents and c.contents:
                        strong.append(NavigableString(" "))
                    move_children(c, strong)
                strip_edges(strong)
                out.append(new(soup, "p", strong))
            continue
        if has_class(tr, "t-dcl") and cells:
            for sp in cells[0].find_all(id=True):
                anchors.append(sp["id"])
            lines = decl_text(cells[0])
            num = norm(cells[1].get_text()) if len(cells) > 1 else ""
            notes = marks_text(cells[2]) if len(cells) > 2 else ""
            comment = " ".join(x for x in (num or group_num, notes, group_notes) if x)
            if lines:
                decls.append((lines, comment))
            continue
        # anything else a template put in the box: keep its words
        if norm(tr.get_text()):
            flush()
            for c in cells:
                if norm(c.get_text()):
                    d = new(soup, "div")
                    move_children(c, d)
                    out.append(d)
    flush()
    return out


# ── table.t-par-begin ───────────────────────────────────────────────────────

def par_table(soup, table):
    out, ul = [], None

    def item(nodes):
        nonlocal ul
        if ul is None:
            ul = new(soup, "ul")
            out.append(ul)
        ul.append(fill_li(new(soup, "li"), nodes))

    for tr in own_rows(table):
        cells = own_cells(tr)
        if not cells or not norm(tr.get_text()):
            continue
        if has_class(tr, "t-par-hitem"):
            ul = None
            out.append(new(soup, "p", new(soup, "strong", norm(tr.get_text()))))
        elif has_class(tr, "t-par-req"):
            cell = cells[0]
            for sp in cell.select("div.spacer"):
                sp.decompose()
            strip_edges(cell)
            if cell.contents and isinstance(cell.contents[0], NavigableString):
                cell.contents[0].replace_with(
                    NavigableString(re.sub(r"^\s*-\s*", "", str(cell.contents[0]))))
            item(lead_and_blocks(soup, cell))
        elif len(cells) >= 3:
            name = new(soup, "strong")
            strip_edges(cells[0])
            move_children(cells[0], name)
            item(lead_and_blocks(soup, cells[2], [name, NavigableString(" " + DASH)]))
        else:
            item(lead_and_blocks(soup, cells[0]))
    return out


# ── table.t-dsc-begin ───────────────────────────────────────────────────────

def dsc_name(soup, cell):
    """The left cell of a member/see-also row. The template stacks the names
    of one entry as lines (operator==, operator!=, ...) with a parallel stack
    of version marks; here they read "`a`, `b` (C++11), `c`"."""
    box = cell.select_one("div.t-dsc-member-div, div.t-dsc-named-req-div")
    if box is None:
        strip_edges(cell)
        return list(cell.contents)
    named_req = has_class(box, "t-dsc-named-req-div")
    cols = [d for d in box.find_all("div", recursive=False)]
    if not cols:
        return list(cell.contents)
    link = cols[0].find("a", href=True)
    href = link.get("href") if link else None
    lines = cols[0].select_one("span.t-lines")
    if lines is not None:
        names = [n.get_text() for n in lines.find_all("span", recursive=False)]
    else:
        names = [cols[0].get_text()]
    names = [norm(n) for n in names]
    marks = []
    for col in cols[1:]:
        ml = col.select_one("span.t-lines")
        rows = ml.find_all("span", recursive=False) if ml is not None else [col]
        for i, r in enumerate(rows):
            while len(marks) <= i:
                marks.append([])
            t = marks_text(r)
            if t:
                marks[i].append(t)
    # one entry per name; a mark beside an empty line of the name stack is a
    # second mark of the name above it ("(C++11)" / "(removed in C++20)")
    entries = []
    for i in range(max(len(names), len(marks))):
        n = names[i] if i < len(names) else ""
        m = marks[i] if i < len(marks) else []
        if n or not entries:
            entries.append([n, list(m)])
        else:
            entries[-1][1].extend(m)
    entries = [e for e in entries if e[0] or e[1]]
    if len([m for m in marks if m]) == 1 and len([e for e in entries if e[0]]) > 1 \
            and len(marks) == 1:
        # one mark beside a stack of names is centred on all of them
        only = marks[0]
        for e in entries:
            e[1] = []
        entries[-1][1] = list(only)
    out = []
    for k, (n, m) in enumerate(entries):
        if k:
            out.append(NavigableString(", "))
        if n:
            if named_req or re.fullmatch(r"\(.*\)", n):
                label = NavigableString(n)
            else:
                label = new(soup, "code", n)
            if href:
                label = new(soup, "a", label, href=href)
            out.append(label)
        if m:
            out.append(NavigableString((" " if n else "") + " ".join(m)))
    return out


def dsc_table(soup, table):
    out, ul = [], None

    def item(nodes):
        nonlocal ul
        if ul is None:
            ul = new(soup, "ul")
            out.append(ul)
        ul.append(fill_li(new(soup, "li"), nodes))

    for tr in own_rows(table):
        cells = own_cells(tr)
        if not cells or not norm(tr.get_text()):
            continue
        for c in cells:
            for br in c.find_all("br"):
                if br.find_parent(["pre", "code"]) is None:
                    br.replace_with(NavigableString(" "))
        if has_class(tr, "t-dsc-header"):
            ul = None
            strong = new(soup, "strong")
            inner = cells[0].find("div") or cells[0]
            strip_edges(inner)
            move_children(inner, strong)
            out.append(new(soup, "p", strong))
        elif has_class(tr, "t-dsc-hitem"):
            ul = None
            p = new(soup, "p")
            for c in cells:
                if not norm(c.get_text()):
                    continue
                if p.contents:
                    p.append(NavigableString(" " + DASH + " "))
                strong = new(soup, "strong")
                strip_edges(c)
                move_children(c, strong)
                p.append(strong)
            out.append(p)
        elif len(cells) >= 2 and cells[0].find(["pre", "ul", "ol", "blockquote"]) is not None:
            # a declaration (already a listing) in the name cell: the item is
            # the listing, then what it is
            nodes = lead_and_blocks(soup, cells[0])
            for extra in cells[1:]:
                nodes += lead_and_blocks(soup, extra)
            item(nodes)
        elif len(cells) >= 2:
            name = dsc_name(soup, cells[0])
            lead = [n.extract() if isinstance(n, Tag) or n.parent is not None else n
                    for n in name]
            if lead:
                lead.append(NavigableString(" " + DASH))
            rest = cells[1]
            for extra in cells[2:]:
                if norm(extra.get_text()):
                    rest.append(NavigableString(" "))
                    move_children(extra, rest)
            item(lead_and_blocks(soup, rest, lead))
        elif cells[0].find(_HEADINGS) is not None:
            ul = None
            out.extend(lead_and_blocks(soup, cells[0]))
        else:
            see = cells[0].select_one("div.t-dsc-see")
            item(lead_and_blocks(soup, see or cells[0]))
    return out


# ── table.t-rev-begin ───────────────────────────────────────────────────────

def rev_table(soup, table):
    out = []
    bq = new(soup, "blockquote")
    for tr in own_rows(table):
        cells = own_cells(tr)
        if not cells or not norm(cells[0].get_text()):
            continue
        label = marks_text(cells[1]) if len(cells) > 1 else ""
        # A box around a whole section ("Deduction guides (since C++17)"): a
        # heading cannot live in a quote (it would leave the outline), so the
        # mark joins the heading and the section follows it unquoted.
        head = next((k for k in cells[0].children
                     if isinstance(k, Tag) and k.name in _HEADINGS), None)
        tail = []
        if head is not None:
            tail = [head] + list(head.next_siblings)
            for k in tail:
                k.extract()
            hl = head.find("span", class_="mw-headline") or head
            if label:
                hl.append(NavigableString(" " + label))
        if norm(cells[0].get_text()):
            lead = [new(soup, "strong", label)] if label else []
            for n in lead_and_blocks(soup, cells[0], lead):
                bq.append(n)
        if tail:
            if bq.contents:
                out.append(bq)
                bq = new(soup, "blockquote")
            out.extend(tail)
    if bq.contents:
        out.append(bq)
    return out


# ── table.t-sdsc-begin ──────────────────────────────────────────────────────

def sdsc_table(soup, table):
    ul = new(soup, "ul", data_kind="sdsc")
    for tr in own_rows(table):
        cells = own_cells(tr)
        if not cells or not norm(cells[0].get_text()):
            continue
        for br in cells[0].find_all("br"):
            br.replace_with(NavigableString(" "))
        num = norm(cells[1].get_text()) if len(cells) > 1 else ""
        notes = marks_text(cells[2]) if len(cells) > 2 and norm(cells[2].get_text()) else ""
        lead = [new(soup, "strong", num)] if num else []
        nodes = lead_and_blocks(soup, cells[0], lead)
        if notes:
            # after the last line of the rule (one alternative may be
            # written on two lines)
            tgt = nodes[-1] if nodes and nodes[-1].name == "p" else None
            if tgt is None:
                tgt = new(soup, "p")
                nodes.append(tgt)
            tgt.append(NavigableString(" " + notes))
        ul.append(fill_li(new(soup, "li"), nodes))
    return [ul] if ul.contents else []


def unwrap_layout(soup, table):
    """A table used only to place things (the "Possible implementation" box,
    the main page's columns, a collapsible wrapper): header cells become bold
    lines, the other cells their own content."""
    out = []
    cap = table.find("caption")
    if cap is not None and cap.find_parent("table") is table and norm(cap.get_text()):
        out.append(new(soup, "p", new(soup, "strong", norm(cap.get_text()))))
    for tr in own_rows(table):
        for c in own_cells(tr):
            if not norm(c.get_text()):
                continue
            if c.name == "th" and not has_block(c):
                strong = new(soup, "strong")
                strip_edges(c)
                move_children(c, strong)
                out.append(new(soup, "p", strong))
            else:
                d = new(soup, "div")
                move_children(c, d)
                out.append(d)
    return out


# ── inline code ─────────────────────────────────────────────────────────────

_CODE_SEL = "span.t-c, span.t-cc, span.t-lc, span.mw-geshi, code, tt, span.t-dsc-see-tt"


def inline_code(soup, root):
    """Every inline code element becomes one flat <code>; a link that covers
    the whole of it moves outside (pandoc cannot link part of a code span, and
    would otherwise break the span at each link)."""
    for el in root.select(_CODE_SEL):
        if el.parent is None or el.find_parent("pre") is not None:
            continue
        if el.find_parent(lambda t: t is not el and t.name in ("code", "tt") or
                          has_class(t, "t-c", "t-cc", "t-lc", "mw-geshi", "t-dsc-see-tt")):
            continue
        many = el.find_all("a", href=True)
        if len(many) > 1 and norm(el.get_text()) == " ".join(norm(a.get_text()) for a in many):
            # nothing but links (the A B C ... strip of an index page): the
            # links are the point, the typewriter face is not
            el.unwrap()
            continue
        if el.find("br") is not None and el.find("a") is None:
            # lines of code stacked with <br> (a column of operators): one
            # code span per line, the breaks kept
            for br in el.find_all("br"):
                br.replace_with("\n")
            parts = [" ".join(x.split()) for x in el.get_text().split("\n")]
            parts = [x for x in parts if x]
            if len(parts) > 1:
                for i, x in enumerate(parts):
                    if i:
                        el.insert_before(soup.new_tag("br"))
                    el.insert_before(new(soup, "code", x))
                el.decompose()
                continue
        for br in el.find_all("br"):
            br.replace_with(" ")
        raw = el.get_text().replace("\u00a0", " ").replace("\ufeff", "")
        text = " ".join(raw.split())
        if not text:
            if raw:
                el.replace_with(NavigableString(" "))
            else:
                el.decompose()
            continue
        links = el.find_all("a", href=True)
        outer = el.parent if el.parent.name == "a" and norm(el.parent.get_text()) == text else None
        code = new(soup, "code", text)
        repl = code
        if outer is None and len(links) == 1 and norm(links[0].get_text()) == text:
            repl = new(soup, "a", code, href=links[0]["href"])
        lead = " " if raw[:1].isspace() else ""
        trail = " " if raw[-1:].isspace() else ""
        el.replace_with(repl)
        if lead:
            repl.insert_before(NavigableString(lead))
        if trail:
            repl.insert_after(NavigableString(trail))
    merge_code_runs(soup, root)
    merge_ranges(soup, root)


def _code_of(node):
    """The <code> a node amounts to: itself, or the only child of a link."""
    if not isinstance(node, Tag):
        return None
    if node.name == "code":
        return node
    if node.name in ("a", "b", "strong", "i", "em") and len(node.contents) == 1:
        return _code_of(node.contents[0])
    return None


def merge_ranges(soup, root):
    """The range template writes "[first, last)" as two code elements with a
    space between them so a browser may break the line there."""
    for a in root.find_all("code"):
        if a.parent is None or a.find_parent("pre") is not None:
            continue
        sp = a.next_sibling
        b = sp.next_sibling if isinstance(sp, NavigableString) and str(sp).strip() == "" \
            and str(sp) != "" else None
        if not (isinstance(b, Tag) and b.name == "code"):
            continue
        x, y = a.get_text(), b.get_text()
        opened = sum(x.count(c) for c in "[(<{") - sum(x.count(c) for c in "])>}")
        if re.match(r"^[\[(]", x) and x.endswith(",") and re.search(r"[\])]$", y) \
                and x.count("[") + x.count("(") > x.count("]") + x.count(")"):
            a.string = x + " " + y
        elif opened > 0 and re.fullmatch(r"[>\])}]+[;,]?", y):
            # "atomic<Integral" ">": the template closes what the first opened
            a.string = x + y
        else:
            continue
        sp.extract()
        b.extract()


def trailing_breaks(root):
    """A <br> that ends its block breaks nothing; pandoc would write it as a
    hard line break (two trailing spaces, or a backslash)."""
    for br in root.find_all("br"):
        if br.parent is None or br.find_parent("pre") is not None:
            continue
        n = br.next_sibling
        while n is not None and is_blank(n):
            n = n.next_sibling
        p = br.previous_sibling
        while p is not None and is_blank(p):
            p = p.previous_sibling
        if n is None or p is None or (isinstance(n, Tag) and n.name in BLOCK_CONTENT) \
                or (isinstance(p, Tag) and p.name in BLOCK_CONTENT):
            br.extract()


def merge_code_runs(soup, root):
    """`reserve` `(` `size` `() + 1))` written as four touching code elements
    (two of them links) is one expression: one code span, not four."""
    for first in root.find_all(["code", "a", "b", "strong"]):
        if first.parent is None or _code_of(first) is None:
            continue
        if first.find_parent("pre") is not None or first.find_parent("code") is not None:
            continue
        prev = first.previous_sibling
        if _code_of(prev) is not None:
            continue
        run = [first]
        nxt = first.next_sibling
        while _code_of(nxt) is not None:
            run.append(nxt)
            nxt = nxt.next_sibling
        if len(run) < 2:
            continue
        # "double" "long double" set side by side are two names, not the
        # word "doublelong": where a word ends one element and another
        # starts the next they stay apart, each run of the rest is merged
        groups = [[run[0]]]
        for n in run[1:]:
            a, b = _code_of(groups[-1][-1]).get_text(), _code_of(n).get_text()
            if re.search(r"\w$", a) and re.match(r"\w", b):
                groups.append([n])
            else:
                groups[-1].append(n)
        anchor = NavigableString("")
        first.insert_before(anchor)
        for n in run:
            n.extract()
        for gi, g in enumerate(groups):
            if gi:
                anchor.insert_before(NavigableString(" "))
            anchor.insert_before(g[0] if len(g) == 1 else new(
                soup, "code", "".join(_code_of(n).get_text() for n in g)))
        anchor.extract()


# ── the rest ────────────────────────────────────────────────────────────────

# asterisks that are not emphasis: *variant-like* written out, 0x1.8*2
_STAR_TOKEN = re.compile(r"(?<![\w`*])(\*[\w-]+\*|[\w.]+\*[\w.+\-\u2070-\u209f\u00b2\u00b3\u00b9]+)(?![\w*])")
_OP_TOKEN = re.compile(r"(?<![\w`])((?:[\w:()~.]|->)*\boperator\s?(?:\[\]|\(\)|<<=?|>>=?|<=>|"
                       r"[<>]=?|[*&|^~!=+\-/%]{1,3}|->\*?|\"\")(?:\([^()]{0,40}\))?)")


# a template-id written as plain text: unique_ptr<T>, atomic<shared_ptr<T>>
_TPL_TOKEN = re.compile(r"(?<![\w`<])((?:[A-Za-z_]\w*::)*[A-Za-z_]\w*<(?:[\w:,*&\[\] ]|<[\w:,*& ]*>)*>"
                        r"(?:::[~\w]+)*)")


def prose_fixes(soup, root):
    """Two things in running text that markdown would otherwise need a
    backslash for: an operator name written without code markup
    ("(a).operator[](b...)" reads as a link), and a line that fakes a bullet
    with a literal "* " (written in the wiki inside an indented block)."""
    for t in list(root.find_all(string=True)):
        if type(t) is not NavigableString or t.parent is None:
            continue
        if t.find_parent(["code", "pre", "tt", "a", "h1", "h2", "h3", "h4", "h5", "h6"]) \
                is not None:
            continue
        # a run of no-break spaces pads a table column on the page
        text = re.sub(r"[ \u00a0]*\u00a0[ \u00a0]+|[ \u00a0]+\u00a0[ \u00a0]*", " ", str(t))
        if text.strip() == "*" and t.parent.name not in ("li", "td", "th", "p", "div") \
                and t.find_parent("table") is None:
            # a lone star set in its own element (a footnote mark being
            # explained): code, or it reads as emphasis and gets escaped
            t.replace_with(new(soup, "code", "*"))
            continue
        if text.lstrip().startswith("* "):
            prev = t.previous_sibling
            while prev is not None and (is_blank(prev) or (
                    isinstance(prev, Tag) and prev.name not in BLOCK_CONTENT
                    and prev.name != "br" and not prev.get_text(strip=True))):
                prev = prev.previous_sibling
            if prev is None or getattr(prev, "name", None) in BLOCK_CONTENT or \
                    getattr(prev, "name", None) == "br":
                text = text.replace("* ", "\u2022 ", 1)
        if "operator" not in text and not _TPL_TOKEN.search(text) and not (
                "*" in text and _STAR_TOKEN.search(text)):
            if text != str(t):
                t.replace_with(NavigableString(text))
            continue
        pieces, last = [], 0
        for m in sorted(list(_OP_TOKEN.finditer(text)) + list(_TPL_TOKEN.finditer(text))
                        + list(_STAR_TOKEN.finditer(text)), key=lambda m: m.start(1)):
            if m.start(1) < last:
                continue
            pieces.append(NavigableString(text[last:m.start(1)]))
            pieces.append(new(soup, "code", m.group(1)))
            last = m.end(1)
        if not pieces:
            if text != str(t):
                t.replace_with(NavigableString(text))
            continue
        pieces.append(NavigableString(text[last:]))
        for x in pieces:
            t.insert_before(x)
        t.extract()


def spaced_marks(soup, root):
    """A version mark is set off from the text by CSS only. As text it needs
    a space in front ("vector(since C++11)" otherwise)."""
    for m in root.select("span.t-mark-rev, span.t-mark, span.t-cmark, span.t-mark-expos"):
        if m.parent is None or m.find_parent("pre") is not None:
            continue
        if m.find_parent(class_=["t-mark-rev", "t-mark"]) is not None:
            continue
        text = norm(m.get_text())
        if not text:
            m.decompose()
            continue
        node = m
        while node.previous_sibling is None and node.parent is not None \
                and node.parent.name not in BLOCK:
            node = node.parent
        prev = node.previous_sibling
        while prev is not None and is_blank(prev) and isinstance(prev.previous_sibling, Tag) \
                and prev.previous_sibling.name == "br":
            prev = prev.previous_sibling
        if isinstance(prev, Tag) and prev.name == "br" and prev.previous_sibling is not None:
            # "name<br>(since C++17)": the mark is a label, not a second line
            sp = NavigableString(" ")
            prev.replace_with(sp)
            prev = sp
        while prev is not None and isinstance(prev, NavigableString) and str(prev) == "":
            prev = prev.previous_sibling
        need = False
        if isinstance(prev, NavigableString):
            need = not str(prev)[-1:].isspace() and str(prev)[-1:] not in "(["
        elif isinstance(prev, Tag) and prev.name not in BLOCK and prev.name != "br":
            need = True
        node2 = m
        while node2.next_sibling is None and node2.parent is not None \
                and node2.parent.name not in BLOCK:
            node2 = node2.parent
        nxt = node2.next_sibling
        after = False
        if isinstance(nxt, NavigableString):
            after = bool(re.match(r"[\w(\[`\"']", str(nxt)))
        elif isinstance(nxt, Tag) and nxt.name not in BLOCK and nxt.name != "br":
            after = True
        m.replace_with(NavigableString((" " if need else "") + text + (" " if after else "")))


def group_li(soup, root):
    """div.t-li1 / t-li2 / t-li3 ("1) ...", "a) ...") are siblings on the page;
    as a list the nested levels have to sit inside the item above them."""
    def level(n):
        for c in classes(n):
            m = re.fullmatch(r"t-li(\d)", c)
            if m and n.name == "div":
                return int(m.group(1))
        return 0

    for first in root.find_all("div", class_=re.compile(r"^t-li\d$")):
        if first.parent is None or first.name != "div" or not level(first):
            continue
        run, n = [], first
        while n is not None:
            if is_blank(n):
                n = n.next_sibling
                continue
            if isinstance(n, Tag) and level(n):
                run.append(n)
                n = n.next_sibling
                continue
            # an indented block (":" in the wiki) between two items is the
            # rest of the item above it
            if isinstance(n, Tag) and n.name == "dl" and n.find("dt") is None:
                run.append(n)
                n = n.next_sibling
                continue
            break
        while run and run[-1].name == "dl":
            run.pop()
        top = new(soup, "ul", data_kind="li")
        first.insert_before(top)
        stack = [(level(run[0]), top)]
        last_li = None
        for d in run:
            if d.name == "dl":
                d.extract()
                if last_li is not None:
                    if last_li.contents and not any(
                            isinstance(k, Tag) and k.name in BLOCK_CONTENT
                            for k in last_li.contents):
                        p = new(soup, "p")
                        move_children(last_li, p)
                        last_li.append(p)
                    for dd in d.find_all("dd", recursive=False):
                        for x in lead_and_blocks(soup, dd):
                            last_li.append(x)
                continue
            lv = level(d)
            d.extract()
            label = d.find("span", class_="t-li", recursive=False)
            lead = []
            if label is not None:
                t = norm(label.get_text())
                label.extract()
                if t:
                    lead = [new(soup, "strong", t)]
            if not lead:
                # no label: the text continues the item above it
                while len(stack) > 1 and lv < stack[-1][0]:
                    stack.pop()
                last = stack[-1][1].find_all("li", recursive=False)
                if last:
                    tgt = last[-1]
                    if tgt.contents and not any(isinstance(k, Tag) and k.name in BLOCK_CONTENT
                                                for k in tgt.contents):
                        p = new(soup, "p")
                        move_children(tgt, p)
                        tgt.append(p)
                    for x in lead_and_blocks(soup, d):
                        tgt.append(x)
                    last_li = tgt
                    continue
            li = fill_li(new(soup, "li"), lead_and_blocks(soup, d, lead))
            last_li = li
            while len(stack) > 1 and lv < stack[-1][0]:
                stack.pop()
            if lv > stack[-1][0]:
                parent_li = stack[-1][1].find_all("li", recursive=False)
                if parent_li:
                    sub = new(soup, "ul")
                    parent_li[-1].append(sub)
                    stack.append((lv, sub))
            stack[-1][1].append(li)


def definition_lists(soup, root):
    """MediaWiki writes ";term" as <dl><dt> and ":indented" as <dl><dd>; gfm
    has neither. A term is a bold line. An indented block that follows a list
    is that list's continuation (the references sections are written so);
    otherwise it is plain paragraphs."""
    for dl in root.find_all("dl"):
        if dl.parent is None:
            continue
        prev = dl.previous_sibling
        while prev is not None and is_blank(prev):
            prev = prev.previous_sibling
        kids = [k for k in dl.children if isinstance(k, Tag)]
        only_dd = kids and all(k.name == "dd" for k in kids)
        if only_dd and isinstance(prev, Tag) and prev.name in ("ul", "ol"):
            lis = prev.find_all("li", recursive=False)
            if lis:
                for dd in kids:
                    for n in lead_and_blocks(soup, dd):
                        lis[-1].append(n)
                dl.decompose()
                continue
        out = []
        for k in kids:
            if not norm(k.get_text()):
                continue
            if k.name == "dt":
                strong = new(soup, "strong")
                strip_edges(k)
                move_children(k, strong)
                out.append(new(soup, "p", strong))
            else:
                out.extend(lead_and_blocks(soup, k))
        for n in out:
            dl.insert_before(n)
        dl.decompose()


def merge_adjacent_lists(root):
    """`:* x` lines each make their own <ul>; one list reads as one list."""
    for ul in root.find_all(["ul", "ol"]):
        if ul.parent is None:
            continue
        while True:
            nxt = ul.next_sibling
            while nxt is not None and is_blank(nxt):
                nxt = nxt.next_sibling
            if isinstance(nxt, Tag) and nxt.name == ul.name and not nxt.get("class") \
                    and not ul.get("class") and not nxt.get("data-kind") \
                    and not ul.get("data-kind"):
                move_children(nxt, ul)
                nxt.decompose()
            else:
                break


def scripts(soup, root):
    """Stacked and raised text as characters: x<sup>2</sup> is x², a fraction
    drawn as a two-row table is (a)/(b), a radical is √(...), a tall
    parenthesis drawn from three glyphs is "(". Innermost first (an element's
    descendants follow it in the document, so: backwards), so that a power
    inside a fraction and a fraction inside a power both survive."""
    for el in reversed(root.select("span.t-su, sup, sub, span.t-mfrac, span.t-mrad, "
                                   "span.t-mparen")):
        if el.parent is None or el.find_parent("pre") is not None:
            continue
        if has_class(el, "t-su"):
            parts = []
            for ch in el.children:
                if getattr(ch, "name", None) == "br":
                    parts.append("\n")
                else:
                    parts.append(ch.get_text() if isinstance(ch, Tag) else str(ch))
            lines = [norm(x) for x in "".join(parts).split("\n")]
            up, down = (lines + ["", ""])[:2]
            if has_class(el, "t-su-b") and len(lines) == 1:
                up, down = "", up           # one line, set low: a subscript
            el.replace_with(NavigableString(_closed(_script(up, True) + _script(down, False),
                                                     el.next_sibling)))
        elif el.name in ("sup", "sub"):
            if has_class(el, "reference"):
                continue
            if el.find("a") is not None or el.find("code") is not None:
                el.insert_before(NavigableString("^" if el.name == "sup" else "_"))
                el.unwrap()
                continue
            el.replace_with(NavigableString(_closed(
                _script(norm(el.get_text()), el.name == "sup"), el.next_sibling)))
        elif has_class(el, "t-mrad"):
            kids = el.find_all("span", recursive=False)
            if len(kids) == 2:
                el.replace_with(NavigableString("\u221a(" + norm(kids[1].get_text()) + ")"))
        elif has_class(el, "t-mparen"):
            kids = el.find_all("span", recursive=False)
            if len(kids) == 3:
                opening = norm(kids[0].get_text())[:1]
                pair = {"\u239b": "()", "\u23a1": "[]", "\u23a7": "{}", "(": "()", "[": "[]"}
                o, c = pair.get(opening, "()")
                # the lines stacked inside: a binomial's two numbers, the
                # cases of a piecewise definition
                for br in kids[1].find_all("br"):
                    br.replace_with(NavigableString("; " if o == "{" else " "))
                el.replace_with(NavigableString(o + norm(kids[1].get_text()) + c))
        elif has_class(el, "t-mfrac"):
            tab = el.find("table")
            cells = [norm(c.get_text()) for c in el.find_all("td")]
            if len(cells) == 2 and tab is not None:
                a, b = [c if re.fullmatch(r"[\w.]+", c) else "(" + c + ")" for c in cells]
                # the factor written in front of the fraction (p_i) is inside
                # the same element as the fraction's table
                head = norm("".join(x.get_text() if isinstance(x, Tag) else str(x)
                                    for x in reversed(list(tab.previous_siblings))))
                tail = norm("".join(x.get_text() if isinstance(x, Tag) else str(x)
                                    for x in tab.next_siblings))
                if head:
                    a = head + ("" if a.startswith("(") else " ") + a
                if tail:
                    b = b + ("" if b.endswith(")") else " ") + tail
                prev, nxt = el.previous_sibling, el.next_sibling
                lead = " " if isinstance(prev, NavigableString) and re.search(r"\w$", str(prev)) \
                    else ""
                trail = " " if isinstance(nxt, NavigableString) and re.match(r"\w", str(nxt)) \
                    else ""
                el.replace_with(NavigableString(lead + a + "/" + b + trail))


def _closed(script, nxt):
    """"e^x" directly followed by a letter ("e^xy") no longer says where the
    exponent ends: then it is written e^(x)."""
    m = re.fullmatch(r"([\^_])(\w+)", script)
    if m and isinstance(nxt, NavigableString) and re.match(r"\w", str(nxt)):
        return m.group(1) + "(" + m.group(2) + ")"
    return script


def _script(text, up):
    if not text:
        return ""
    if all(c in (_SUP_OK if up else _SUB_OK) for c in text) \
            and sum(c.isalpha() for c in text) <= 1:
        return text.translate(_SUP if up else _SUB)
    mark = "^" if up else "_"
    return mark + (text if re.fullmatch(r"\w+", text) else "(" + text + ")")


def headings(soup, root):
    hs = [h for h in root.find_all(re.compile(r"^h[1-6]$"))]
    if not hs:
        return
    rank = {lv: n + 2 for n, lv in enumerate(sorted(set(int(h.name[1]) for h in hs)))}
    for h in hs:
        hl = h.find("span", class_="mw-headline")
        hid = hl.get("id") if hl is not None else h.get("id")
        if hl is not None:
            hl.unwrap()
        # "== <blockquote>A B C ...</blockquote> ==": a heading holds no block
        for b in h.find_all(["blockquote", "p", "div"]):
            b.unwrap()
        strip_edges(h)
        text = norm(h.get_text())
        if not text:
            h.decompose()
            continue
        plain = h.find(True) is None
        h.attrs = {}
        if hid:
            h["id"] = hid
        if plain:
            code_title(soup, h, text)
        else:
            # a heading with a link or emphasis in it: its bare names still
            # must not need escaping ("Inherited from std::ctype<char>")
            for t in list(h.find_all(string=True)):
                if t.find_parent("code") is not None or not _NEEDS_CODE.search(str(t)):
                    continue
                words = str(t).split(" ")
                for i, w in enumerate(words):
                    if i:
                        t.insert_before(NavigableString(" "))
                    if w and _NEEDS_CODE.search(w) and re.search(r"[<>*\[\]`\\_]", w):
                        t.insert_before(new(soup, "code", w))
                    else:
                        t.insert_before(NavigableString(w))
                t.extract()
        h.name = "h%d" % min(6, rank[int(h.name[1])])


# ── data tables ─────────────────────────────────────────────────────────────

def cell_is_inline(c):
    return c.find(["pre", "ul", "ol", "table", "blockquote", "dl", "h1", "h2",
                   "h3", "h4", "h5", "h6", "hr"]) is None


def flatten_cell(soup, c):
    """A cell as one line: paragraphs and <br>s are spaces, divs unwrap. A
    break after a hyphen was the page breaking a word to fit the column
    ("ill-<br>formed"): there it is nothing."""
    for br in c.find_all("br"):
        prev = br.previous_sibling
        hyphen = isinstance(prev, NavigableString) and re.search(r"\w-\s*$", str(prev))
        if hyphen:
            prev.replace_with(NavigableString(str(prev).rstrip()))
        br.replace_with(NavigableString("" if hyphen else " "))
    for t in c.find_all(["p", "div", "center"]):
        t.insert_before(NavigableString(" "))
        t.insert_after(NavigableString(" "))
        t.unwrap()
    strip_edges(c)


def grid_of(table):
    """The table as rows of (cell, kind), colspan/rowspan expanded. kind is
    "own" where a cell starts, "row" where a rowspan repeats it on a later
    row (each row is then complete on its own line, which is what a search
    wants) and "pad" for the further columns a colspan covers."""
    rows, carry = [], {}

    def take(col, row):
        left, cell, kind = carry[col]
        row.append((cell, kind))
        if left > 1:
            carry[col] = (left - 1, cell, kind)
        else:
            del carry[col]

    for tr in own_rows(table):
        row, col = [], 0
        cells = own_cells(tr)
        if not cells:
            # an empty <tr>: it uses up a row of every rowspan above it and
            # shows nothing
            for k in list(carry):
                take(k, [])
            continue
        i = 0
        while True:
            if col in carry:
                take(col, row)
                col += 1
                continue
            if i >= len(cells):
                break
            c = cells[i]
            i += 1

            def span(name):
                try:
                    return max(1, min(int(re.sub(r"\D", "", c.get(name, "1")) or 1), 200))
                except ValueError:
                    return 1
            cs, rs = span("colspan"), span("rowspan")
            for k in range(cs):
                row.append((c, "own" if k == 0 else "pad"))
                if rs > 1:
                    carry[col] = (rs - 1, c, "row" if k == 0 else "pad")
                col += 1
        while carry and col <= max(carry):
            if col in carry:
                take(col, row)
            else:
                row.append((None, "pad"))
            col += 1
        rows.append((tr, row))
    return rows


WIDE = 200      # a pipe-table row longer than this (as shown) wraps
# A grid of six or more columns stays a table even when it is wider than
# WIDE, as long as it IS a grid: at most one column of text (the feature a
# compiler-support row is about), no cell longer than GRID_CELL.
GRID_COL = 60
GRID_CELL = 220


def shown_width(c):
    """About how wide a cell is once written as markdown and shown (link
    destinations are not shown; code and emphasis marks are)."""
    if c is None:
        return 0
    return (len(norm(c.get_text())) + 2 * len(c.find_all("code"))
            + 4 * len(c.find_all(["b", "strong"])) + 2 * len(c.find_all(["i", "em"])))


def hover_notes(soup, table):
    """title= on a cell's text is a pop-up note ("16.0.0*" -> "Xcode 16.0
    (16A242d), ..."); the compiler-support tables put what a version means
    there. A text viewer has no hover: the notes are listed under the table,
    each under the text that carries the star, or, for a bare "*" (the
    feature-test macro beside a feature's name), under the row's first cell."""
    notes = {}
    for t in table.find_all(["span", "abbr"], title=True):
        text, title = norm(t.get_text()), norm(t["title"])
        del t["title"]
        if not (text.endswith("*") and title):
            continue
        # "19.33*" "(partial)*" set side by side: apart, or the two stars
        # read as emphasis around "(partial)"
        nxt = t.next_sibling
        if nxt is not None and not (isinstance(nxt, NavigableString) and str(nxt)[:1].isspace()):
            t.insert_after(NavigableString(" "))
        mark = True
        if text == "*":
            tr = t.find_parent("tr")
            first = tr.find(["td", "th"]) if tr is not None else None
            text = norm(first.get_text()) if first is not None else text
            text = re.sub(r"\s*\(\s*FTM\s*\)\s*\*", "", text).strip() or "*"
            mark = text == "*"
        notes.setdefault((text, mark), [])
        if title not in notes[(text, mark)]:
            notes[(text, mark)].append(title)
    if not notes:
        return []
    ul = new(soup, "ul", data_kind="notes")
    for (text, mark), titles in notes.items():
        for title in titles:
            if mark:
                ul.append(new(soup, "li", new(soup, "code", text), " " + DASH + " " + title))
            else:
                ul.append(new(soup, "li", text + " " + DASH + " " + title))
    return [ul]


def label_nodes(soup, text):
    """A header cell's text as a bold record label; a word that markdown
    would escape (numeric_limits<T>) is code inside it."""
    strong = new(soup, "strong")
    words = text.split(" ")
    for i, w in enumerate(words):
        if i:
            strong.append(NavigableString(" "))
        m = re.fullmatch(r"(.*?)([,.;:]?)", w)
        if re.search(r"[<>*\[\]`_\\]", m.group(1)):
            strong.append(new(soup, "code", m.group(1)))
            strong.append(NavigableString(m.group(2)))
        else:
            strong.append(NavigableString(w))
    return strong


def _copy(c):
    return BeautifulSoup(str(c), "lxml").find(c.name)


def columns_box(soup, table):
    """The "Common operators" box at the foot of every operator page is read
    DOWN its columns: a row of seven headings (assignment, arithmetic, ...)
    over a row of seven stacks of expressions, the last column split in
    three. Written across, a heading and its expressions end up a table row
    apart; here each column is one list item, "heading: expressions"."""
    out, ul = [], None
    rows = grid_of(table)
    ncol = max(len(r) for _tr, r in rows)
    heads = None

    def flush():
        nonlocal ul
        if ul is not None and ul.contents:
            out.append(ul)
        ul = None

    cols = None
    for _tr, r in rows + [(None, None)]:
        own = [c for c, k in r if c is not None and k == "own"] if r is not None else []
        wide = r is not None and len(own) == 1 and all(c is own[0] for c, _k in r)
        if cols is not None and (r is None or wide):
            ul = new(soup, "ul")
            for head, cells in zip(heads, cols):
                li = new(soup, "li")
                flatten_cell(soup, head)
                move_children(head, li)
                li.append(NavigableString(":"))
                for n, c in enumerate(cells):
                    flatten_cell(soup, c)
                    li.append(NavigableString(";" if n else ""))
                    li.append(NavigableString(" "))
                    move_children(c, li)
                ul.append(li)
            flush()
            heads = cols = None
        if r is None:
            break
        if wide:
            c = own[0]
            if c.name == "th":
                strong = new(soup, "strong")
                strip_edges(c)
                move_children(c, strong)
                out.append(new(soup, "p", strong))
            else:
                # lines separated by <br>: one item each
                ul = new(soup, "ul")
                li = new(soup, "li")
                for p in c.find_all("p"):
                    p.unwrap()
                for k in list(c.children):
                    if getattr(k, "name", None) == "br":
                        if norm(li.get_text()):
                            ul.append(li)
                        li = new(soup, "li")
                    else:
                        li.append(k.extract())
                if norm(li.get_text()):
                    ul.append(li)
                flush()
        elif heads is None:
            heads = [c for c, _k in r]
            cols = [[] for _ in heads]
        else:
            for k, (c, kind) in enumerate(r):
                if c is not None and kind == "own" and k < len(cols) and norm(c.get_text()):
                    cols[k].append(c)
    return out, []


def data_table(soup, table, keep_wide=False):
    """A real table. Returns (replacement nodes, [(id, row index)]).

    It stays a table (cells flattened to one line each) when every cell is
    inline and its rows fit in WIDE columns as shown, or when it is a grid of
    six or more columns with at most one column of text (compiler support),
    which no other form can show. Otherwise each row becomes a record: a list item led by
    its first cell, the other cells under it as "header: content"."""
    first = table.find(["th", "td"])
    if first is not None and first.name == "th" and norm(first.get_text()) == "Common operators":
        return columns_box(soup, table)
    rows = [(tr, r) for tr, r in grid_of(table)
            if any(c is not None and norm(c.get_text()) for c, _k in r)]
    if not rows:
        return [], []
    ncol = max(len(r) for _tr, r in rows)
    rows = [(tr, r + [(None, "pad")] * (ncol - len(r))) for tr, r in rows]
    # a column nothing is written in (a sort handle, a spacer)
    live = [k for k in range(ncol)
            if any(r[k][0] is not None and r[k][1] != "pad" and norm(r[k][0].get_text())
                   for _tr, r in rows)]
    if len(live) < ncol:
        rows = [(tr, [r[k] for k in live]) for tr, r in rows]
        ncol = len(live)
    if not ncol:
        return [], []

    def texts(r):
        return [norm(c.get_text()) if c is not None and k != "pad" else "" for c, k in r]

    def full_width(r):
        own = [c for c, k in r if c is not None and k != "pad" and norm(c.get_text())]
        return len(own) == 1 and all(c is own[0] or c is None for c, _k in r) and ncol > 1

    def is_head(r):
        return all(c.name == "th" for c, _k in r if c is not None)
    # the header repeated as the last row of a long table
    if len(rows) > 2 and is_head(rows[-1][1]) and texts(rows[-1][1]) == texts(rows[0][1]):
        rows = rows[:-1]
    notes = hover_notes(soup, table)
    cap = table.find("caption")
    pre = []
    if cap is not None and cap.find_parent("table") is table and norm(cap.get_text()):
        strong = new(soup, "strong")
        strip_edges(cap)
        move_children(cap, strong)
        pre.append(new(soup, "p", strong))

    if ncol == 1:
        out = list(pre)
        for _tr, r in rows:
            c = r[0][0]
            if c is None:
                continue
            if c.name == "th" and not has_block(c):
                strong = new(soup, "strong")
                strip_edges(c)
                move_children(c, strong)
                out.append(new(soup, "p", strong))
            else:
                d = new(soup, "div")
                move_children(c, d)
                out.append(d)
        return out + notes, []

    # a first row that is one header cell across the whole table is its title
    while len(rows) > 1 and full_width(rows[0][1]) and is_head(rows[0][1]):
        c = next(c for c, k in rows[0][1] if c is not None and k == "own")
        strong = new(soup, "strong")
        strip_edges(c)
        move_children(c, strong)
        pre.append(new(soup, "p", strong))
        rows = rows[1:]
    if len(rows) == 1 and not is_head(rows[0][1]):
        # one row and no header: columns set side by side to save space (the
        # keyword lists), not a table. Each cell is a paragraph.
        out = list(pre)
        for c, kind in rows[0][1]:
            if c is None or kind == "pad" or not norm(c.get_text()):
                continue
            if cell_is_inline(c):
                flatten_cell(soup, c)
                p = new(soup, "p")
                move_children(c, p)
                out.append(p)
            else:
                d = new(soup, "div")
                move_children(c, d)
                out.append(d)
        return out + notes, []
    nh = 0
    while nh < len(rows) - 1 and is_head(rows[nh][1]):
        nh += 1
    # column labels: the header cells above each column, top down. A lower
    # header cell that spans columns labelled from above is a stub naming the
    # row ("Length Modifier ->"): its text leads the label after it.
    labels = [[] for _ in range(ncol)]
    for n in range(nh):
        r = rows[n][1]
        k = 0
        while k < ncol:
            c, kind = r[k]
            if c is None:
                k += 1
                continue
            end = k + 1
            while end < ncol and r[end][0] is c and r[end][1] == "pad":
                end += 1
            above = set(id(rows[n - 1][1][j][0]) for j in range(k, end)) if n else set()
            if n > 0 and kind == "own" and len(above) >= 2 and end < ncol and norm(c.get_text()):
                nxt = r[end][0]
                if nxt is not None and r[end][1] == "own":
                    nxt.insert(0, NavigableString(norm(c.get_text(" ")) + " "))
            else:
                for j in range(k, end):
                    if not any(x is c for x in labels[j]):
                        labels[j].append(c)
            k = end
    for c in set(c for ls in labels for c in ls):
        for br in c.find_all("br"):
            br.replace_with(NavigableString(" "))
    label = [" ".join(t for t in (norm(c.get_text()) for c in ls) if t) for ls in labels]
    body = rows[nh:]

    inline = all(cell_is_inline(c) for _tr, r in rows for c, _k in r if c is not None)
    widest = max(sum(shown_width(c) for c, k in r if k != "pad") + 3 * ncol + 1
                 for _tr, r in rows)
    longest = max([shown_width(c) for _tr, r in body for c, k in r if k != "pad"] or [0])
    long_cols = sum(1 for j in range(ncol)
                    if max([shown_width(r[j][0]) for _tr, r in body if r[j][1] != "pad"] or [0])
                    > GRID_COL)
    if nh > 1:
        # a header of several rows is written as one row of joined labels
        widest = max(widest, sum(len(x) for x in label) + 3 * ncol + 1)
    as_table = inline and (widest <= WIDE - 20 or keep_wide or (
        ncol >= 6 and long_cols <= 1 and longest <= GRID_CELL
        and (nh <= 1 or sum(len(x) for x in label) + 3 * ncol + 1 <= WIDE)))

    def row_ids(tr, r):
        rid = [tr.get("id")] if tr.get("id") else []
        for c, k in r:
            if c is not None and k == "own":
                if c.get("id"):
                    rid.append(c["id"])
                rid += [x["id"] for x in c.find_all(id=True)]
        return list(dict.fromkeys(rid))

    if as_table:
        nt = new(soup, "table")
        ids = []
        if nh:
            ntr = new(soup, "tr")
            for k in range(ncol):
                nc = new(soup, "th")
                if nh == 1:
                    c, kind = rows[0][1][k]
                    if c is not None and kind != "pad":
                        src = _copy(c)
                        flatten_cell(soup, src)
                        move_children(src, nc)
                else:
                    nc.string = label[k]
                ntr.append(nc)
            nt.append(ntr)
            for n in range(nh):
                ids += [(i, 0) for i in row_ids(*rows[n])]
        for n, (tr, r) in enumerate(body):
            ntr = new(soup, "tr")
            ids += [(i, n + (1 if nh else 0)) for i in row_ids(tr, r)]
            for k in range(ncol):
                c, kind = r[k]
                nc = new(soup, "td")
                if c is not None and kind != "pad":
                    src = _copy(c)
                    flatten_cell(soup, src)
                    if c.name == "th" and norm(src.get_text()):
                        strong = new(soup, "strong")
                        move_children(src, strong)
                        nc.append(strong)
                    else:
                        move_children(src, nc)
                ntr.append(nc)
            nt.append(ntr)
        for x in nt.find_all(id=True):
            del x["id"]
        # pandoc does not escape a "|" inside a code span in a pipe table (it
        # then splits the cell); the caller writes PIPE back as "\|"
        for t in nt.find_all(string=re.compile(r"\|")):
            t.replace_with(NavigableString(str(t).replace("|", PIPE)))
        return pre + [nt] + notes, ids

    # records
    out = list(pre)
    ul = new(soup, "ul", data_kind="records")
    for tr, r in body:
        li = new(soup, "li")
        for i in row_ids(tr, r):
            li.append(new(soup, "span", id=i))
        if full_width(r):
            # a row that is one cell across the table: a sub-heading, or a
            # note under the rows above. Either way it is not a record.
            c = next(c for c, k in r if c is not None and k != "pad" and norm(c.get_text()))
            head = c.name == "th"
            c = _copy(c)
            if ul.contents:
                out.append(ul)
                ul = new(soup, "ul", data_kind="records")
            out.extend(li.contents)
            if has_block(c) or not head:
                out.extend(lead_and_blocks(soup, c))
            else:
                strong = new(soup, "strong")
                flatten_cell(soup, c)
                move_children(c, strong)
                out.append(new(soup, "p", strong))
            continue
        # the row's cells with the columns each covers
        cells = []
        k = 0
        while k < ncol:
            c, kind = r[k]
            end = k + 1
            while end < ncol and r[end][0] is c and r[end][1] == "pad" and c is not None:
                end += 1
            if c is not None and kind != "pad":
                cells.append((k, end, c))
            k = end
        items = []          # (label, [nodes]) in column order
        n = 0
        while n < len(cells):
            k, end, c = cells[n]
            top = labels[k][0] if len(labels[k]) > 1 else None
            run = [cells[n]]
            if top is not None:
                m = n + 1
                while m < len(cells) and len(labels[cells[m][0]]) > 1 \
                        and labels[cells[m][0]][0] is top:
                    run.append(cells[m])
                    m += 1
            group = [j for j in range(ncol) if len(labels[j]) > 1 and labels[j][0] is top] \
                if top is not None else []
            short = all(cell_is_inline(x) and shown_width(x) <= 60 for _a, _b, x in run)
            if top is not None and len(group) >= 3 and short:
                # a block of short cells under one spanning header: one line
                nodes = []
                for a, b, x in run:
                    if not norm(x.get_text()):
                        continue
                    sub = [" ".join(norm(h.get_text(" ")) for h in labels[j][1:])
                           for j in (a, b - 1)]
                    name = sub[0] if a == b - 1 else sub[0] + " " + DASH + " " + sub[1]
                    if nodes:
                        nodes.append(NavigableString("; "))
                    if not (a == group[0] and b - 1 == group[-1]) and name:
                        nodes.append(NavigableString(name + ": "))
                    src = _copy(x)
                    flatten_cell(soup, src)
                    nodes.extend(list(src.contents))
                p = new(soup, "p")
                for x in nodes:
                    p.append(x)
                if nodes:
                    items.append((norm(top.get_text(" ")), [p], None))
                n += len(run)
                continue
            if norm(c.get_text()):
                name = label[k] if end - k == 1 or not label[end - 1] or label[end - 1] == label[k] \
                    else label[k] + " " + DASH + " " + label[end - 1]
                src = _copy(c)
                if cell_is_inline(src) and (src.find("p") is None or c.name == "th"
                                            or shown_width(src) <= 40):
                    flatten_cell(soup, src)
                prev = items[-1] if items else None
                if prev is not None and name and prev[0] == name and prev[2] is not None \
                        and not has_block(prev[2]):
                    # two cells under one header ("Semantics": Precondition |
                    # text): the first names the second
                    prev[2].append(NavigableString(":" if norm(src.get_text()) else ""))
                    prev[2].append(NavigableString(" "))
                    move_children(src, prev[2])
                else:
                    items.append((name, None, src))
            n += 1
        sub = new(soup, "ul")
        for n, it in enumerate(items):
            name = it[0]
            lead = [label_nodes(soup, name + ":")] if name else []
            if it[1] is not None:
                p = it[1][0]
                if lead:
                    p.insert(0, NavigableString(" "))
                    p.insert(0, lead[0])
                nodes = [p]
            else:
                nodes = lead_and_blocks(soup, it[2], lead)
            if n == 0:
                # the row's anchors (empty <span id>) go INTO the first
                # paragraph: as the item's only inline content they left a
                # blank bullet with the record below it (feature_test's 317
                # macros, acronyms, transform_view's per-version members)
                marks = [x for x in li.contents if isinstance(x, Tag) and x.name == "span"
                         and x.get("id") and not x.get_text(strip=True)]
                if marks and len(marks) == len(li.contents):
                    for x in marks:
                        x.extract()
                    fill_li(li, nodes)
                    first = li.contents[0] if li.contents else None
                    target = first if isinstance(first, Tag) and first.name == "p" else li
                    for x in reversed(marks):
                        target.insert(0, x)
                elif not li.contents:
                    fill_li(li, nodes)
                else:
                    for x in nodes:
                        li.append(x)
            elif len(body) == 1 and all(len(x.find_all("br")) >= 3 for _a, _b, x in cells):
                # a single row of stacked lists: its cells are parallel
                # columns (the keywords A-C, D-P, ...), not attributes of the
                # first one
                if li.get_text(strip=True):
                    ul.append(li)
                li = fill_li(new(soup, "li"), nodes)
            else:
                sub.append(fill_li(new(soup, "li"), nodes))
        if sub.contents:
            if li.contents and not any(isinstance(x, Tag) and x.name in BLOCK_CONTENT
                                       for x in li.contents):
                pass
            li.append(sub)
        if li.get_text(strip=True):
            ul.append(li)
    return out + ([ul] if ul.contents else []) + notes, []


# ── links ───────────────────────────────────────────────────────────────────

def lift_strays(root):
    """A wiki table left open (a second "{|" before the first is closed)
    swallows the rest of the page: the parser hangs every following element
    directly on the <table>, outside any row. Whatever is in a table but not
    in one of its cells is moved out behind it, in order, so that no rule
    that rebuilds a table from its rows can drop it. What stands before the
    table's first row goes in front of it instead, where a browser puts it
    (cpp/locale/time_get_byname: "<table><h3>Nested types</h3><tr>...")."""
    for table in root.find_all("table"):
        first = next((tr for tr in table.find_all("tr") if tr.find_parent("table") is table),
                     None)
        lead = []
        for holder in [table] + [c for c in table.find_all(["tbody", "thead", "tfoot"],
                                                           recursive=False)]:
            for ch in list(holder.children):
                if getattr(ch, "name", None) in ("tbody", "thead", "tfoot", "tr", "caption",
                                                 "colgroup", "col") or not str(ch).strip():
                    continue
                if first is not None and ch.find_next("tr") is first:
                    lead.append(ch)
        for ch in lead:
            table.insert_before(ch.extract())
        strays = []
        for holder in [table] + [c for c in table.find_all(["tbody", "thead", "tfoot"],
                                                           recursive=False)]:
            for ch in list(holder.children):
                name = getattr(ch, "name", None)
                if name in ("tbody", "thead", "tfoot", "tr", "caption", "colgroup", "col"):
                    continue
                if name is None and not str(ch).strip():
                    continue
                strays.append(ch)
        for tr in table.find_all("tr"):
            if tr.find_parent("table") is not table:
                continue
            for ch in list(tr.children):
                name = getattr(ch, "name", None)
                if name in ("td", "th") or (name is None and not str(ch).strip()):
                    continue
                strays.append(ch)
        at = table
        for ch in strays:
            ch.extract()
            at.insert_after(ch)
            at = ch


def resolve_links(root, rel, known):
    here = page_url(rel)
    for a in root.find_all("a"):
        href = a.get("href")
        if a.get("title") is not None:
            del a["title"]
        if not href:
            if a.get("id") or a.get("name"):
                continue
            a.unwrap()
            continue
        if has_class(a, "new") or "redlink=1" in href:
            a.unwrap()
            continue
        full = urljoin(here, href)
        parts = urlsplit(full)
        if parts.scheme not in ("http", "https"):
            if parts.scheme != "mailto":
                a.unwrap()
            continue
        if parts.netloc != "en.cppreference.com":
            a["href"] = full
            continue
        if not full.startswith(BASE):
            a.unwrap()
            continue
        path = unquote(parts.path[len("/w/"):])
        if path.endswith(".html"):
            path = path[:-5]
        frag = "#" + parts.fragment if parts.fragment else ""
        if known is not None and path not in known:
            a.unwrap()
            continue
        a["href"] = BASE + path + ".html" + frag


def load_known(root_dir):
    known = set()
    for d, _dirs, files in os.walk(root_dir):
        for f in files:
            if f.endswith(".html"):
                known.add(os.path.relpath(os.path.join(d, f), root_dir)[:-5].replace(os.sep, "/"))
    return known


# ── driver ──────────────────────────────────────────────────────────────────

CHROME = ("div.t-navbar, script, style, .editsection, .mw-editsection, #toc, .toc, "
          ".printfooter, #catlinks, .noprint, div.t-template-editlink, "
          "div.t-example-live-link, div.t-page-template, "
          "span.mjax, .mw-cite-backlink, map, div.t-inheritance-diagram, "
          "div.t-image, div.t-plot, #siteSub, #contentSub, .mw-jump")


def page_title(soup):
    h1 = soup.select_one("h1#firstHeading")
    return norm(h1.get_text()) if h1 is not None else ""


def prefilter(html, rel, known=None, placeholders=False):
    """Returns (html fragment, title, tables). With placeholders=True every
    data table is cut out and replaced by a paragraph holding a token
    (TABLE_TOKEN); `tables` is then [(table html, [(id, row index)])], for a
    caller that renders tables itself. Otherwise the tables stay in place."""
    soup = BeautifulSoup(html, "lxml")
    title = page_title(soup)
    root = soup.select_one("div#mw-content-text")
    if root is None:
        raise ValueError("no div#mw-content-text")
    for c in root.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for t in root.select(CHROME):
        if t.parent is not None:
            t.decompose()
    # zero-width characters; the wiki's "hair space + BOM" before a suffix
    # ("arg-id" + "s") is a kerning trick, not a space
    for t in root.find_all(string=re.compile("[\ufeff\u200b\u200c\u200d\u2060\u00ad]")):
        if t.parent is not None and type(t) is NavigableString:
            t.replace_with(NavigableString(re.sub(
                "\u200a?[\ufeff\u200b\u200c\u200d\u2060\u00ad]", "", str(t))))
    for img in root.find_all("img"):
        img.decompose()
    for a in root.select("a.image"):
        a.unwrap()
    resolve_links(root, rel, known)
    lift_strays(root)
    lang = "c" if rel.split("/")[0] == "c" else "cpp"

    block_code(soup, root)
    for sup in root.select("sup.reference"):
        a = sup.find("a", href=True)
        label = norm(sup.get_text()).strip("[]")
        if a is not None and label:
            # [1] is a raised 1; a named group ("[note 1]") keeps its words
            a.string = label.translate(_SUP) if label.isdigit() else "(" + label + ")"
            sup.replace_with(a)

    # layout tables, innermost first
    for table in reversed(root.find_all("table")):
        if table.parent is None:
            continue
        if has_class(table, "t-dcl-begin"):
            repl = dcl_table(soup, table, lang)
        elif has_class(table, "t-par-begin"):
            repl = par_table(soup, table)
        elif has_class(table, "t-dsc-begin"):
            repl = dsc_table(soup, table)
        elif has_class(table, "t-rev-begin", "t-rev-begin-noborder"):
            repl = rev_table(soup, table)
        elif has_class(table, "t-sdsc-begin"):
            repl = sdsc_table(soup, table)
        elif table.find_parent("span", class_="t-mfrac") is not None:
            continue
        elif has_class(table, "ambox", "fmbox", "metadata"):
            # an editor's note to the reader ("This section is incomplete.
            # Reason: ..."), boxed on the page: a quote here
            bq = new(soup, "blockquote")
            for c in table.select("td.mbox-text") or table.find_all("td"):
                if norm(c.get_text()):
                    for n in lead_and_blocks(soup, c):
                        bq.append(n)
            repl = [bq] if bq.contents else []
        elif has_class(table, "eq-fun-cpp-table", "mainpagetable") or (
                not classes(table) and table.find("div", class_="mainpagediv") is not None):
            # the language pages (cpp/language, c/language) place their link
            # columns with a classless table around div.mainpagediv, as the
            # main page does with table.mainpagetable: a layout, not data
            repl = unwrap_layout(soup, table)
        else:
            continue
        for n in repl:
            table.insert_before(n)
        table.decompose()

    for el in root.select("span.t-spar"):
        el.name = "em"
        el.attrs = {}
    for el in root.select("div.t-noexcept-box"):
        el.name = "span"
    for el in root.select("div.t-vertical"):
        el.unwrap()
    scripts(soup, root)
    prose_fixes(soup, root)
    inline_code(soup, root)
    for el in root.select("span.t-rev-inl"):
        # the page draws a box around the versioned words; without the box
        # "implementation-defined" + "and equal ..." need the space
        prev = el.previous_sibling
        if isinstance(prev, NavigableString) and re.search(r"\w$", str(prev)) \
                and re.match(r"\w", el.get_text()):
            el.insert_before(NavigableString(" "))
        el.unwrap()
    spaced_marks(soup, root)
    group_li(soup, root)
    definition_lists(soup, root)
    merge_adjacent_lists(root)
    headings(soup, root)

    tables = []
    for table in reversed(root.find_all("table")):
        if table.parent is None:
            continue
        repl, ids = data_table(soup, table)
        real = [n for n in repl if n.name == "table"]
        if placeholders and real and table.find_parent("table") is None:
            idx = len(tables)
            tables.append((str(real[0]), ids))
            repl = [new(soup, "p", TABLE_TOKEN % idx) if n is real[0] else n for n in repl]
        elif ids and real:
            # no caller to place row anchors: they land on the table
            for i, _row in ids:
                table.insert_before(new(soup, "span", id=i))
        for n in repl:
            table.insert_before(n)
        table.decompose()

    for t in root.find_all(title=True):
        del t["title"]
    # ids: only the ones a link can target stay (webextract's anc opt records
    # every id it finds)
    for t in root.find_all(id=True):
        if re.fullmatch(r"h[1-6]", t.name) or t.name in ("li", "span", "a", "p", "dt"):
            if not t["id"].startswith("cite_ref"):
                continue
        del t["id"]
    for t in root.find_all(["span", "a"], id=True):
        if not t.get_text(strip=True) and t.find_parent(re.compile(r"^h[1-6]$")) is None:
            t.name = "span"
            t.attrs = {"id": t["id"]}
            # an anchor that opens a paragraph: the space after it is not
            # the paragraph's first character
            nxt = t.next_sibling
            if isinstance(nxt, NavigableString) and t.previous_sibling is None:
                nxt.replace_with(NavigableString(str(nxt).lstrip()))

    for t in root.find_all(["div", "span", "center", "font", "small", "big"]):
        if t.name != "span" or not t.get("id"):
            if t.name in ("div", "center"):
                t.attrs = {}
            else:
                t.unwrap()
    # two lists that touch (the grammar, then its numbered explanation) would
    # be written as one; the caller turns the token into the blank line
    for lst in root.find_all(["ul", "ol"]):
        nxt = lst.next_sibling
        while nxt is not None and is_blank(nxt):
            nxt = nxt.next_sibling
        if isinstance(nxt, Tag) and nxt.name in ("ul", "ol"):
            lst.insert_after(new(soup, "p", LIST_BREAK))
    for li in root.find_all("li"):
        strip_edges(li)
    trailing_breaks(root)
    for p in root.find_all("p"):
        if not p.get_text(strip=True) and p.find(["span"], id=True) is None:
            p.decompose()

    out = soup.new_tag("div", id="mw-content-text")
    out["class"] = "mw-parser-output"
    h1 = soup.new_tag("h1")
    code_title(soup, h1, title)
    out.append(h1)
    move_children(root, out)
    return "<html><body>" + str(out) + "</body></html>", title, tables


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    rel = argv[1]
    # docsbuild.convert runs "<opt>_prefilter.py <page URL> <opt value>"
    if rel.startswith(BASE):
        rel = unquote(rel[len(BASE):])
    if rel.endswith(".html"):
        rel = rel[:-5]
    known = None
    if "--root" in argv:
        known = load_known(argv[argv.index("--root") + 1])
    html, _title, _tables = prefilter(sys.stdin.read(), rel, known)
    sys.stdout.write(html)


if __name__ == "__main__":
    main(sys.argv)
