#!/usr/bin/env python3
"""Pre-process a HeVeA page (LaTeX -> HTML; the diy7/herd7 manual) before the
webextract/pandoc pipeline. Run by docsbuild.convert for the `hevea` opt:
stdin HTML -> stdout HTML, argv[1] = page URL, argv[2] = opt value (unused).

HeVeA writes LaTeX's typography as numbered classes whose meaning lives only
in the page's stylesheet (diy.css: `.c005{font-family:monospace}`,
`.c007{font-family:monospace;font-weight:bold}`, `.c011{font-style:italic}`),
and lays most things out with tables. pandoc sees neither, so every inline
code span and every emphasised variable came out as plain text, and formulas,
grammars and figures came out as broken tables. What this pass does:

  typography   every <span class=cNNN> / <span style=...> is resolved through
               the stylesheet (inline <style> and linked .css, fetched through
               docsbuild's cache) to <code>, <strong>, <em> or nothing
               (colour, size, sans-serif, small-caps carry no meaning in text)
  chrome       the Previous/Up/Next arrow images and the rule touching them,
               top and bottom; the part's own table of contents
  h1.part      lifted out of its one-cell centring table, its <br> a space
  figures      blockquote.figure is a float, not a quotation: unwrapped, its
               hr.floatrule dropped, the caption (a one-cell table) a paragraph
  formulas     table.display is one paragraph: tall delimiters drawn with
               three stacked glyphs become the plain delimiter, a big operator
               with limits stacked in a nested table becomes op<sup>/<sub>
  grammars     a table of `name ::= rhs` rows is one production per line
  tables       td.hrule rule rows and all-empty spacer columns are removed; a
               first row closed by a rule is the header; a table that only
               places listings side by side is unwrapped to its blocks
  footnotes    dl.thefootnotes becomes an ordered list whose items carry the
               note ids, the shape webextract's footnotes() turns into
               [^n] / [^n]: text with the page's own numbers
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup, NavigableString

HERE = os.path.dirname(os.path.abspath(__file__))

# diy.css as published, typographic classes only: used when neither an inline
# <style> nor the linked stylesheet can be read (offline, nothing cached).
FALLBACK_CSS = """
.c005{font-family:monospace}
.c006{font-family:monospace;color:blue}
.c007{font-family:monospace;font-weight:bold}
.c009{font-family:sans-serif;font-weight:bold}
.c011{font-style:italic}
.c012{font-style:italic;color:maroon}
.c014{font-weight:bold}
"""

BLOCKS = ("pre", "table", "ul", "ol", "dl", "p", "div", "blockquote")
WS = re.compile(r"[ \t\r\n\f]+")   # layout whitespace (collapsible)
RUN = re.compile(r"[\s\u00a0]{2,}")
BLANK = re.compile(r"[\s\u00a0]+")  # any spacing, incl. NBSP and U+2003/4
# three stacked box-drawing glyphs -> the delimiter they draw
TALL = {"⎧⎨⎩": "{", "⎫⎬⎭": "}", "⎛⎜⎝": "(", "⎞⎟⎠": ")", "⎡⎢⎣": "[", "⎤⎥⎦": "]",
        "⎛⎝": "(", "⎞⎠": ")", "⎡⎣": "[", "⎤⎦": "]", "⎧⎩": "{", "⎫⎭": "}"}


def style_props(decl):
    """A CSS declaration block -> (mono, bold, italic)."""
    d = decl.lower()
    fam = re.search(r"font-family\s*:\s*([^;]+)", d)
    wt = re.search(r"font-weight\s*:\s*([^;]+)", d)
    st = re.search(r"font-style\s*:\s*([^;]+)", d)
    mono = bool(fam and re.search(r"monospace|courier|typewriter", fam.group(1)))
    bold = bool(wt and re.search(r"bold|[6-9]00", wt.group(1)))
    ital = bool(st and re.search(r"italic|oblique", st.group(1)))
    return mono, bold, ital


def parse_css(text, into):
    for m in re.finditer(r"(?:^|[},\s])\.([\w-]+)\s*\{([^}]*)\}", text):
        props = style_props(m.group(2))
        if any(props):
            old = into.get(m.group(1), (False, False, False))
            into[m.group(1)] = tuple(a or b for a, b in zip(old, props))


def stylesheet(soup, page_url):
    classes, read = {}, False
    for st in soup.find_all("style"):
        parse_css(st.get_text(), classes)
        read = True
    for link in soup.find_all("link", href=True):
        rel = " ".join(link.get("rel") or []).lower()
        if "stylesheet" not in rel or not page_url:
            continue
        try:
            sys.path.insert(0, HERE)
            import docsbuild
            data, _ = docsbuild.fetch(urljoin(page_url, link["href"]), delay=0.5)
            parse_css(docsbuild.decode(data), classes)
            read = True
        except Exception:
            pass
    if not read:
        parse_css(FALLBACK_CSS, classes)
    return classes


def props_of(tag, classes):
    mono = bold = ital = False
    for c in tag.get("class") or []:
        p = classes.get(c)
        if p:
            mono, bold, ital = mono or p[0], bold or p[1], ital or p[2]
    if tag.get("style"):
        p = style_props(tag["style"])
        mono, bold, ital = mono or p[0], bold or p[1], ital or p[2]
    return mono, bold, ital


def typography(root, soup, classes):
    """Outermost first, so a monospace span holding an italic variable
    (`-o <name>`) is one code span and not three pieces."""
    for sp in root.find_all("span"):
        if sp.parent is None or sp.find_parent("pre") is not None:
            continue
        mono, bold, ital = props_of(sp, classes)
        if not sp.get_text() and not sp.find("img"):
            sp.unwrap() if sp.contents else (sp.decompose() if not sp.get("id") else None)
            continue
        if not (mono or bold or ital):
            continue
        if mono and not sp.find(["img", "a", "br"]):
            inner = soup.new_tag("code")
            inner.string = sp.get_text()
        elif mono:
            inner = soup.new_tag("code")
            for k in list(sp.children):
                inner.append(k.extract())
        else:
            inner = None
        node = inner
        for on, name in ((ital, "em"), (bold, "strong")):
            if not on:
                continue
            wrap = soup.new_tag(name)
            if node is None:
                for k in list(sp.children):
                    wrap.append(k.extract())
            else:
                wrap.append(node)
            node = wrap
        if sp.get("id"):
            node["id"] = sp["id"]
        sp.replace_with(node)
    # what is left carries colour, size or a sans-serif face only
    for sp in root.find_all("span"):
        if sp.find_parent("pre") is not None or not sp.get("id"):
            sp.unwrap()
    for pre in root.find_all("pre"):
        for sp in pre.find_all("span"):
            sp.unwrap()


def squeeze(node):
    """Collapse source line breaks and runs of spacing to one space. A single
    typographic space of the page's own (NBSP, U+2003, U+2004 between the
    tokens of a formula) is text and stays; HeVeA's padding is always a run."""
    for t in list(node.find_all(string=True)):
        if t.find_parent(["pre", "code"]) is not None:
            continue
        new = WS.sub(" ", RUN.sub(" ", str(t)))
        if new != str(t):
            t.replace_with(NavigableString(new))


def trim(node):
    """Drop leading/trailing whitespace of a block's inline content."""
    while node.contents and isinstance(node.contents[0], NavigableString):
        s = str(node.contents[0]).lstrip()
        if s:
            node.contents[0].replace_with(NavigableString(s))
            break
        node.contents[0].extract()
    while node.contents and isinstance(node.contents[-1], NavigableString):
        s = str(node.contents[-1]).rstrip()
        if s:
            node.contents[-1].replace_with(NavigableString(s))
            break
        node.contents[-1].extract()


def is_empty(cell):
    return not BLANK.sub("", cell.get_text()) and cell.find(["img", "pre", "table"]) is None


def own_rows(table):
    rows = []
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is table:
            rows.append(tr)
    return rows


def cells_of(tr):
    return tr.find_all(["td", "th"], recursive=False)


def move(src, dst):
    for k in list(src.children):
        dst.append(k.extract())


# ── chrome ──────────────────────────────────────────────────────────────────

def drop_nav(body):
    for a in body.find_all("a", href=True):
        img = a.find("img")
        if img is None or a.get_text(strip=True):
            continue
        if not (re.search(r"_motif\.(svg|gif|png)$", img.get("src", ""))
                or img.get("alt") in ("Previous", "Up", "Next")):
            continue
        for sib in (a.find_previous_sibling(), a.find_next_sibling()):
            if sib is not None and sib.name == "hr" and not sib.get("class"):
                sib.decompose()
        a.decompose()


def part_title(body, soup, page_url):
    for h in body.select("h1.part, h1.titlemain"):
        for br in h.find_all("br"):
            br.replace_with(" ")
        squeeze(h)
        box = h.find_parent("table")
        if box is not None and len(box.find_all(["td", "th"])) == 1:
            box.replace_with(h.extract())
        # The part's table of contents: the list right after the title whose
        # every entry links into this very page.
        nxt = h.find_next_sibling()
        if nxt is not None and nxt.name == "ul":
            page = (page_url or "").split("#")[0].rsplit("/", 1)[-1]
            links = nxt.find_all("a", href=True)
            items = nxt.find_all("li")
            if links and len(links) == len(items) and all(
                    l["href"].startswith("#") or (page and l["href"].split("#")[0] == page
                                                  and "#" in l["href"])
                    for l in links):
                nxt.decompose()


# ── figures ─────────────────────────────────────────────────────────────────

def figures(body, soup):
    for hr in body.select("hr.floatrule"):
        box = hr.parent
        hr.decompose()
        if box is not None and box.name == "div" and not box.get_text(strip=True) \
                and box.find(True) is None:
            box.decompose()
    for cap in body.select("div.caption"):
        p = soup.new_tag("p")
        cells = cap.find_all(["td", "th"])
        if cap.find("table") is not None and len(cells) == 1:
            move(cells[0], p)
        else:
            move(cap, p)
        trim(p)
        cap.replace_with(p)
    for bq in body.select("blockquote.figure, blockquote.table"):
        bq.name = "div"


# ── display formulas ────────────────────────────────────────────────────────

def is_grammar(table):
    for tr in own_rows(table):
        c = cells_of(tr)
        if len(c) >= 2 and c[1].get_text(strip=True) == "::=":
            return True
    return False


def display_inline(table, soup):
    """The inline rendering of one table.display, as a list of nodes."""
    rows = own_rows(table)
    out = soup.new_tag("span")
    if len(rows) > 1 and all(len(cells_of(r)) == 1 for r in rows):
        # stacked: [upper limit] operator [lower limit]
        parts = [cells_of(r)[0] for r in rows]
        filled = [i for i, c in enumerate(parts) if not is_empty(c)]
        if not filled:
            return out
        big = [i for i in filled if parts[i].find(style=re.compile("large"))]
        op = big[0] if big else filled[0]
        cell_into(parts[op], out, soup)
        for i in filled:
            if i == op:
                continue
            lim = soup.new_tag("sup" if i < op else "sub")
            cell_into(parts[i], lim, soup)
            out.append(lim)
        return out
    first = True
    for r in rows:
        for c in cells_of(r):
            if is_empty(c):
                continue
            if not first:
                out.append(NavigableString(" "))
            first = False
            cell_into(c, out, soup)
    return out


def cell_into(cell, out, soup):
    glyphs = BLANK.sub("", cell.get_text())
    if glyphs in TALL and cell.find(["table", "img"]) is None:
        out.append(NavigableString(TALL[glyphs]))
        return
    box = soup.new_tag("span")
    for k in list(cell.children):
        if getattr(k, "name", None) == "table":
            inner = display_inline(k, soup)
            k.extract()
            move(inner, box)
        else:
            box.append(k.extract())
    trim(box)
    move(box, out)


def displays(body, soup):
    for t in body.select("table.display"):
        if t.parent is None or t.find_parent("table", class_="display") is not None:
            continue
        inner = [x for x in t.find_all("table") if "display" not in (x.get("class") or [])]
        if inner:
            # a centring wrapper around a real table (a grammar): unwrap it
            box = soup.new_tag("div")
            for r in own_rows(t):
                for c in cells_of(r):
                    move(c, box)
            t.replace_with(box)
            continue
        p = soup.new_tag("p")
        squeeze(t)
        move(display_inline(t, soup), p)
        trim(p)
        t.replace_with(p)


# ── tables ──────────────────────────────────────────────────────────────────

def grammar(table, soup):
    p = soup.new_tag("p")
    first = True
    squeeze(table)
    for tr in own_rows(table):
        cells = [c for c in cells_of(tr) if not is_empty(c)]
        if not cells:
            continue
        if not first:
            p.append(soup.new_tag("br"))
        first = False
        for i, c in enumerate(cells):
            if i:
                p.append(NavigableString(" "))
            trim(c)
            move(c, p)
    table.replace_with(p)


def tables(body, soup):
    for table in body.find_all("table"):
        if table.parent is None or table.find_parent("pre") is not None \
                or table.get("data-hevea"):
            continue
        if table.find("table") is not None:
            continue  # innermost first; the outer one is seen on a later pass
        if is_grammar(table):
            grammar(table, soup)
            continue
        rows = own_rows(table)
        kept, rule_after_first = [], False
        for tr in rows:
            cells = cells_of(tr)
            if cells and all("hrule" in (c.get("class") or []) for c in cells):
                if len(kept) == 1:
                    rule_after_first = True
                continue
            if cells and all(is_empty(c) for c in cells):
                continue
            kept.append(tr)
        if not kept:
            table.decompose()
            continue
        if any(c.find(BLOCKS) is not None for tr in kept for c in cells_of(tr)):
            # a layout table (listings side by side under their captions)
            box = soup.new_tag("div")
            for tr in kept:
                cells = [c for c in cells_of(tr) if not is_empty(c)]
                if all(c.find(BLOCKS) is None for c in cells):
                    p = soup.new_tag("p")
                    for i, c in enumerate(cells):
                        if i:
                            p.append(NavigableString(" "))
                        trim(c)
                        move(c, p)
                    box.append(p)
                    continue
                for c in cells:
                    run = None
                    for k in list(c.children):
                        if getattr(k, "name", None) in BLOCKS:
                            run = None
                            box.append(k.extract())
                        elif isinstance(k, NavigableString) and not BLANK.sub("", str(k)):
                            k.extract()
                        else:
                            if run is None:
                                run = soup.new_tag("p")
                                box.append(run)
                            run.append(k.extract())
            table.replace_with(box)
            continue
        # a rectangular grid: colspans expanded, short rows padded
        grid = []
        for tr in kept:
            line = []
            for c in cells_of(tr):
                line.append(c)
                try:
                    span = int(c.get("colspan", 1) or 1)
                except ValueError:
                    span = 1
                line.extend([None] * (span - 1))
            grid.append(line)
        width = max(len(g) for g in grid)
        for g in grid:
            g.extend([None] * (width - len(g)))
        keep = [i for i in range(width)
                if any(g[i] is not None and not is_empty(g[i]) for g in grid)]
        if not keep:
            table.decompose()
            continue
        if len(keep) == 1 and len(grid) == 1:
            p = soup.new_tag("p")
            trim(grid[0][keep[0]])
            move(grid[0][keep[0]], p)
            table.replace_with(p)
            continue
        new = soup.new_tag("table")
        new["data-hevea"] = "1"
        if table.get("id"):
            new["id"] = table["id"]
        # A first row closed by a rule is the header (LaTeX's \\hline under
        # the column titles); so is a first row set entirely in bold.
        first = [g for g in grid[0] if g is not None and not is_empty(g)]
        all_bold = bool(first) and all(
            c.find("strong") is not None and not BLANK.sub(
                "", "".join(t for t in c.find_all(string=True)
                            if t.find_parent("strong") is None))
            for c in first)
        head = (rule_after_first or all_bold) and len(grid) > 1
        body_tag = soup.new_tag("tbody")
        for n, g in enumerate(grid):
            tr = soup.new_tag("tr")
            for i in keep:
                cell = soup.new_tag("th" if head and n == 0 else "td")
                if g[i] is not None:
                    squeeze(g[i])
                    trim(g[i])
                    last = g[i].contents[-1] if g[i].contents else None
                    if getattr(last, "name", None) == "code" and last.string:
                        last.string = str(last.string).rstrip()
                    if g[i].get("id"):
                        cell["id"] = g[i]["id"]
                    move(g[i], cell)
                tr.append(cell)
            if head and n == 0:
                thead = soup.new_tag("thead")
                thead.append(tr)
                new.append(thead)
            else:
                body_tag.append(tr)
        new.append(body_tag)
        table.replace_with(new)


# ── nested description lists ───────────────────────────────────────────────

def nested_descriptions(body, soup):
    """A description list inside a description (the `ssh` / `adb` / `qemu`
    arguments of litmus7's -crossrun) has no markdown form of its own: pandoc
    prints its terms flush left, as if they were further options. It becomes
    a bullet list, each item the term, a line break, and the description."""
    for dl in reversed(body.select("dd dl.description")):
        ul = soup.new_tag("ul")
        for dt in dl.find_all("dt", recursive=False):
            dd = dt.find_next_sibling()
            li = soup.new_tag("li")
            head = soup.new_tag("p")
            trim(dt)
            move(dt, head)
            rest = []
            if dd is not None and dd.name == "dd":
                trim(dd)
                lead = True
                for k in list(dd.children):
                    if lead and getattr(k, "name", None) not in BLOCKS:
                        if len(head.contents) and not head.find("br", recursive=False):
                            head.append(soup.new_tag("br"))
                        head.append(k.extract())
                    else:
                        lead = False
                        rest.append(k.extract())
            trim(head)
            rest = [k for k in rest if getattr(k, "name", None)
                    or BLANK.sub("", str(k))]
            if rest:
                li.append(head)
                for k in rest:
                    li.append(k)
            else:
                move(head, li)
            ul.append(li)
        dl.replace_with(ul)


# ── footnotes ───────────────────────────────────────────────────────────────

def footnotes(body, soup):
    for dl in body.select("dl.thefootnotes"):
        box = soup.new_tag("div")
        lst, last = None, None
        for dt in dl.find_all("dt", recursive=False):
            dd = dt.find_next_sibling("dd")
            a = dt.find("a")
            label = dt.get_text(strip=True)
            num = int(label) if label.isdigit() else None
            if lst is None or num is None or last is None or num != last + 1:
                lst = soup.new_tag("ol")
                if num is not None:
                    lst["start"] = str(num)
                box.append(lst)
            last = num
            li = soup.new_tag("li")
            if a is not None and a.get("id"):
                li["id"] = a["id"]
            if dd is not None:
                for d in dd.select("div.footnotetext"):
                    d.unwrap()
                trim(dd)
                move(dd, li)
            lst.append(li)
        dl.replace_with(box)


# Unicode superscript forms. pandoc writes a <sup> it cannot spell in them
# as "^(...)", which no rendering shows as a superscript and ruling 1 says
# never appears; it already does this itself for digits.
SUPERSCRIPT = dict(zip(
    "0123456789+-−=()abcdefghijklmnoprstuvwxyzABDEGHIJKLMNOPRTUVW",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ"))


def superscripts(body):
    """L<sup>A</sup>T<sub>E</sub>X is HeVeA's \\LaTeX logo: "LaTeX". A
    superscript without a link (a footnote mark has one) whose every character
    has a superscript form (→<sup>po</sup>, ∪<sup>i=n</sup>) is written in
    those characters."""
    for sup in body.find_all("sup"):
        if sup.find_parent("pre") is not None or sup.find("a") is not None:
            continue
        prev, nxt = sup.previous_sibling, sup.next_sibling
        if sup.get_text() == "A" and isinstance(prev, NavigableString) and \
                str(prev).endswith("L") and isinstance(nxt, NavigableString) and \
                str(nxt) == "T" and getattr(nxt.next_sibling, "name", None) == "sub" \
                and nxt.next_sibling.get_text() == "E" and \
                isinstance(nxt.next_sibling.next_sibling, NavigableString) and \
                str(nxt.next_sibling.next_sibling).startswith("X"):
            sub, tail = nxt.next_sibling, nxt.next_sibling.next_sibling
            prev.replace_with(NavigableString(str(prev) + "aTeX" + str(tail)[1:]))
            for n in (sup, nxt, sub, tail):
                n.extract()
            continue
        text = "".join(sup.get_text().split())
        if text and all(c in SUPERSCRIPT for c in text):
            sup.replace_with(NavigableString("".join(SUPERSCRIPT[c] for c in text)))


def main():
    page_url = sys.argv[1] if len(sys.argv) > 1 else ""
    soup = BeautifulSoup(sys.stdin.read(), "lxml")
    body = soup.body
    if body is None:
        sys.stdout.write(str(soup))
        return
    classes = stylesheet(soup, page_url)
    drop_nav(body)
    typography(body, soup, classes)
    part_title(body, soup, page_url)
    figures(body, soup)
    displays(body, soup)
    for _ in range(4):  # nested tables, innermost first
        tables(body, soup)
    for t in body.find_all("table"):
        del t["data-hevea"]
    nested_descriptions(body, soup)
    footnotes(body, soup)
    superscripts(body)
    for div in body.select("div.center"):
        if div.find(BLOCKS) is None:
            squeeze(div)
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
