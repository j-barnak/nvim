#!/usr/bin/env python3
"""Pre-process a Madoko page ("Programming Z3") before webextract/pandoc.

    madoko_prefilter.py <page-url> [value]  < page.html  > page.html
    madoko_prefilter.py --post              < page.md    > page.md

Run by docsbuild.convert for the `madoko` content opt. Madoko writes one long
HTML page whose markup pandoc cannot read as it stands:

  maths       every formula is an inline <svg> of glyph <use>s (pandoc turned
              each into a base64 image blob, or nothing). The LaTeX source is
              the svg's <desc>: "$a = b$" inline, "\\[ .. \\]" display, a
              Madoko `mathpre` block (\\mathid{a}~=~\\mathid{b} ..), or a whole
              LaTeX picture (tikzpicture / picture). They become `$tex$`,
              a `$$` block, a `$$` block of plain TeX, and a ```latex fence.
  code        <pre class="... language-python ..."><code> with a colour <span>
              per token, and the same inside inline <code>, which split every
              inline code span ("`(_ ``BitVec`` n)`").
  contents    <nav class="toc"> (the page's own table of contents)
  URLs        link text with U+200B after every "/" and "."
  figures     <figure> + <hr class="figureline"> + <fig-caption>, images
              embedded as data: URIs (their real path is in data-path)
  tables      rule rows of empty cells above and below the header
  references  <div class="bibitem"> whose number is only in data-cite-label
  chrome      "Created with Madoko.net", the per-reference search link

The page is one document shown as one index row per section. docsbuild slices
the section out BEFORE this filter runs, so the input is either the whole page
(article = div.madoko) or `<div class="docs-slice">` holding one section. A
slice needs nothing from the rest of the page (the glyph definitions in the
trailing <svg> are not used, the stylesheet carries no content), with two
exceptions handled here: its first heading becomes the page's h1 (the other
headings keep their distance from it), and a link to an id that is not in the
slice is made absolute. A citation's target, the reference list, is in another
slice too; the full reference is in the citation link's own title attribute,
so the cited entries are listed at the end of the slice, each under its id
(value "nocite" switches that off).

Display maths is written as webextract's raw block (a listing of literal
markdown that the clean pass unwraps), so the `$$` lines carry no hard-break
spaces and the recipe needs no clean opt. The --post mode (which removed those
spaces when display maths was a <br>-separated paragraph) is kept for old
recipes: `post=madoko_prefilter.py --post` is now a no-op.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup, NavigableString

# webextract's literal-markdown wrapper (see raw_md there): the clean pass
# removes these two characters together with the code span around them.
RAW_OPEN, RAW_CLOSE = "\ue004", "\ue005"
ZW = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")
HEADING = re.compile(r"^h[1-6]$")


def raw(soup, text):
    code = soup.new_tag("code")
    code.string = RAW_OPEN + text + RAW_CLOSE
    return code


def raw_block(soup, text):
    """Literal markdown of several lines (webextract's raw_block): a listing
    whose text is wrapped in the raw markers; the clean pass drops the fence
    around it and keeps the lines as they are, with no hard-break spaces."""
    pre, code = soup.new_tag("pre"), soup.new_tag("code")
    code["data-code"] = "1"
    code.string = RAW_OPEN + text + RAW_CLOSE + "\n"
    pre.append(code)
    return pre


def squeeze(text):
    return " ".join(text.split())


# ── TeX ─────────────────────────────────────────────────────────────────────

def strip_comment(line):
    """A TeX comment: an unescaped % to the end of the line."""
    return re.sub(r"(?<!\\)%.*$", "", line)


def join_control_space(lines):
    """`\\` + newline is a control space; the line break after it is layout."""
    out = []
    for line in lines:
        if out and re.search(r"(?<!\\)\\$", out[-1]):
            out[-1] = out[-1] + " " + line
        else:
            out.append(line)
    return out


def display_lines(desc):
    """The lines of a display formula's TeX, without the \\[ \\] around it."""
    tex = desc.strip()
    tex = re.sub(r"^\\\[", "", tex)
    tex = re.sub(r"\\\]$", "", tex)
    lines = [squeeze(strip_comment(l)) for l in tex.split("\n")]
    return join_control_space([l for l in lines if l])


def mathpre_lines(desc):
    """A Madoko `mathpre` block as plain TeX. Madoko wraps every identifier in
    \\mathid{}, writes every space as ~, and indents with \\mdmathindent{n};
    a block with & columns is an alignment and gets an array around it."""
    tex = desc.strip()
    tex = re.sub(r"^\\\[", "", tex)
    tex = re.sub(r"\\\]$", "", tex)
    lines = []
    for line in tex.split("\n"):
        line = strip_comment(line)
        line = re.sub(r"\\(begin|end)\{mdmathpre\}", "", line)
        line = re.sub(r"\\mdmathindent\{\d+\}", "", line)
        prev = None
        while prev != line:
            prev = line
            line = re.sub(r"\\mathid\{([^{}]*)\}", r"\1", line)
        line = re.sub(r"(?<!\\)~", " ", line)
        line = squeeze(line)
        if line:
            lines.append(line)
    while lines and lines[0] == "\\\\":       # an empty first row
        lines.pop(0)
    cols = max([len(re.findall(r"(?<!\\)&", l)) for l in lines] or [0])
    if cols:
        lines = ["\\begin{array}{" + "l" * (cols + 1) + "}"] + lines + ["\\end{array}"]
    return lines


def inline_tex(desc):
    tex = squeeze(desc)
    if not (tex.startswith("$") and tex.endswith("$") and len(tex) >= 2):
        tex = "$" + tex + "$"
    return tex


def restore_maths(soup, root):
    # In a listing or an inline code span the formula is part of the code:
    # its source goes in as text and the code rule below flattens it.
    for svg in root.select("svg.math-render-svg, svg.math"):
        desc = svg.find("desc")
        if desc is None:
            continue
        src = desc.get_text()
        cls = svg.get("class") or []
        if svg.find_parent(["pre", "code"]) is not None:
            svg.replace_with(NavigableString(inline_tex(src) if "math-inline" in cls
                                             else squeeze(src)))
            continue
        if "math-inline" in cls:
            tex = inline_tex(src)
            if svg.find_parent(["td", "th"]) is not None:
                tex = re.sub(r"(?<!\\)\|", r"\\vert ", tex)   # a pipe ends a cell
            svg.replace_with(raw(soup, tex))
            continue
        # A display formula: replace the wrapper div(s) that hold only it.
        box = svg
        while box.parent is not None and box.parent.name == "div" and \
                box.parent is not root and \
                not [c for c in box.parent.children if c is not box and
                     (getattr(c, "name", None) or str(c).strip())]:
            box = box.parent
        if "snippet" in cls or not src.lstrip().startswith("\\["):
            # A LaTeX picture (tikz, picture): the drawing cannot be shown,
            # its source can.
            pre = soup.new_tag("pre")
            code = soup.new_tag("code")
            code["class"] = "language-latex"
            code.string = src.strip("\n") + "\n"
            pre.append(code)
            box.replace_with(pre)
            continue
        lines = mathpre_lines(src) if "mathpre" in cls else display_lines(src)
        box.replace_with(raw_block(soup, "\n".join(["$$"] + lines + ["$$"])))
    for svg in root.find_all("svg"):
        svg.decompose()


# ── code ────────────────────────────────────────────────────────────────────

def language(el):
    cls = el.get("class") or []
    for c in (cls.split() if isinstance(cls, str) else cls):
        if c.startswith("language-"):
            return c[len("language-"):]
    return ""


def flatten_code(soup, root):
    for pre in root.find_all("pre"):
        inner = pre.find("code")
        lang = language(pre) or (language(inner) if inner is not None else "")
        code = soup.new_tag("code")
        if lang:
            code["class"] = "language-" + lang
        code.string = pre.get_text()
        new = soup.new_tag("pre")
        new.append(code)
        pre.replace_with(new)
    for code in root.find_all("code"):
        if code.find_parent("pre") is not None or RAW_OPEN in code.get_text():
            continue
        text = code.get_text()
        code.clear()
        code.attrs = {}
        code.string = text


# ── blocks ──────────────────────────────────────────────────────────────────

def title_block(soup, root):
    for tb in root.select("div.titleblock"):
        new = []
        t = tb.select_one("div.title")
        if t is not None:
            h = soup.new_tag("h1")
            h.string = squeeze(t.get_text())
            new.append(h)
        for part in tb.select("div.authorname, div.authoraddress, div.authoremail, "
                              "div.subtitle, div.titlenote"):
            p = soup.new_tag("p")
            for c in list(part.contents):
                p.append(c.extract())
            new.append(p)
        for n in new:
            tb.insert_before(n)
        tb.decompose()


def figures(soup, root, page_url):
    for hr in root.select("hr.figureline"):
        hr.decompose()
    for cap in root.find_all("fig-caption"):
        cap.name = "p"
        cap.attrs = {}
        if cap.parent is not None and cap.parent.name == "div" and \
                not [c for c in cap.parent.children if c is not cap and
                     (getattr(c, "name", None) or str(c).strip())]:
            cap.parent.unwrap()
    for fig in root.find_all("figure"):
        fig.name = "div"
        fig.attrs = {k: v for k, v in fig.attrs.items() if k == "id"}
    for img in root.find_all("img"):
        if img.get("title") is not None:
            del img["title"]
        if (img.get("src") or "").startswith("data:"):
            if img.get("data-path"):
                img["src"] = urljoin(page_url, img["data-path"])
            else:
                # no address to point at: keep the trace, not the blob
                em = soup.new_tag("em")
                em.string = "Image: " + (img.get("alt") or "embedded")
                img.replace_with(em)


def tables(root):
    """Madoko draws a table's rules as rows of empty cells."""
    for table in root.select("table.madoko"):
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if cells and not any(c.get_text(strip=True) or c.find(["img", "code"])
                                 for c in cells):
                tr.decompose()
        for sec in table.find_all(["thead", "tbody"]):
            if not sec.find("tr"):
                sec.decompose()
        # A table left without a header row gets its first row as one only
        # when Madoko marked it bold (its header convention); otherwise
        # pandoc writes the empty header ruling 2 asks for.
        table.attrs = {k: v for k, v in table.attrs.items() if k == "id"}


def bibliography(soup, root):
    for a in root.select("a.bibsearch"):
        a.decompose()                     # "search for this paper" helper link
    for item in root.select("div.bibitem"):
        label = item.get("data-cite-label")
        before = item.select_one("span.bibitem-before")
        if before is not None:
            shown = before.get_text(strip=True)
            before.decompose()
        else:
            shown = ""
        if label and not shown:
            # The number a citation shows ("[59]") is only an attribute here.
            item.insert(0, NavigableString("[" + label + "] "))
        if not item.find(["p", "div", "ul", "ol", "pre", "table"]):
            item.name = "p"
        item.attrs = {k: v for k, v in item.attrs.items() if k == "id"}


def tidy(root):
    for t in root.select("nav.toc, div.logomadoko, div.mathdefs"):
        t.decompose()
    for t in root.find_all(string=ZW):
        if t.find_parent("pre") is None:
            t.replace_with(NavigableString(ZW.sub("", str(t))))
    # "Definition&nbsp;1.", "Figure&nbsp;3": Madoko ties a label to its number
    # with a no-break space, which no search for "Figure 3" would match.
    for t in root.find_all(string=re.compile("\u00a0")):
        if t.find_parent(["pre", "code"]) is None:
            t.replace_with(NavigableString(str(t).replace("\u00a0", " ")))
    # Madoko's source-line markers: empty <span data-line>, thousands of them,
    # sitting between a word and its punctuation.
    for sp in root.find_all("span"):
        if not sp.contents and not sp.get("id"):
            sp.decompose()
    for el in root.find_all(True):
        for attr in ("data-line", "data-line-first", "style", "data-col", "data-row"):
            if el.get(attr) is not None:
                del el[attr]
    for div in root.select("div.center"):
        div.unwrap()
    # "<strong>Exercise 6a: </strong><br>": the space before a line break
    # would sit after the hard break's two spaces (trailing whitespace).
    for br in root.find_all("br"):
        if br.find_parent("pre") is not None:
            continue
        prev = br.find_previous(string=True)
        if prev is not None and prev.find_parent(["pre", "code"]) is None and \
                str(prev) != str(prev).rstrip(" \t\n") and str(prev).strip():
            prev.replace_with(NavigableString(str(prev).rstrip(" \t\n")))


# ── a slice ─────────────────────────────────────────────────────────────────

def slice_page(soup, box, page_url, cite):
    # The section's own heading is the page's title.
    heads = [h for h in box.find_all(HEADING)]
    if heads:
        shift = int(heads[0].name[1]) - 1
        if shift > 0:
            for h in heads:
                h.name = "h%d" % max(1, int(h.name[1]) - shift)
    ids = {e.get("id") for e in box.find_all(id=True)}
    # References cited here but listed in another slice: the citation link's
    # title attribute is the whole entry.
    cited, order = {}, []
    for a in box.select("a.bibref[href^='#']"):
        key = a["href"][1:]
        if key in ids or key in cited or not a.get("title"):
            continue
        num = a.get_text(strip=True)
        cited[key] = (num, squeeze(ZW.sub("", a["title"])))
        order.append(key)
    if cite and order:
        def rank(k):
            n = cited[k][0]
            return (0, int(n), "") if n.isdigit() else (1, 0, n)
        head = soup.new_tag("p")
        strong = soup.new_tag("strong")
        strong.string = "References"
        head.append(strong)
        box.append(head)
        for key in sorted(order, key=rank):
            p = soup.new_tag("p")
            p["id"] = key
            p.string = "[" + cited[key][0] + "] " + cited[key][1]
            box.append(p)
            ids.add(key)
    for a in box.select("a[href^='#']"):
        key = a["href"][1:]
        if key and key not in ids and page_url:
            a["href"] = page_url.split("#")[0] + "#" + key


# ── the markdown side ───────────────────────────────────────────────────────

def post(md):
    """Drop the hard-break spaces pandoc leaves inside a `$$` block."""
    out, inside = [], False
    for line in md.split("\n"):
        body = line.rstrip(" ")
        mark = body.lstrip(" >\t") == "$$"
        if mark or inside:
            if line.endswith("  "):
                line = body
            if mark:
                inside = not inside
        out.append(line)
    return "\n".join(out)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--post":
        sys.stdout.write(post(sys.stdin.read()))
        return
    page_url = sys.argv[1] if len(sys.argv) > 1 else ""
    value = sys.argv[2] if len(sys.argv) > 2 else ""
    soup = BeautifulSoup(sys.stdin.read(), "lxml")
    root = soup.body or soup
    box = soup.select_one("div.docs-slice")
    if box is not None:
        # webextract removes <nav> anyway; in a slice that IS the contents
        # section nothing else would be left, so the check is made here.
        slice_page(soup, box, page_url, cite=value != "nocite")
    restore_maths(soup, root)
    flatten_code(soup, root)
    title_block(soup, root)
    figures(soup, root, page_url)
    tables(root)
    bibliography(soup, root)
    tidy(root)
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
