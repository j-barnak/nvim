#!/usr/bin/env python3
"""A GhidraDocs page (the docs tree of a Ghidra release, as the :Docs viewer
browses it) as the markdown the viewer shows.

    ghidra_docs_convert.py FILE [ANC]     markdown on stdout, anchors to ANC

The viewer's generic HTML path (pandoc alone) loses every complex table of
these pages to a bare "[TABLE]" line (the p-code reference, the SLEIGH
manual, the CheatSheet) and leaves <pre> inside list items as indented text.
So a GhidraDocs .html page goes through docsbuild's normal pipeline
(webextract content -> pandoc -> webextract clean -> mdnorm: tables become
pipe tables, every <pre> a fence) after a repair pass of the markup:

  * the DocBook navigation header/footer (the Prev/Next table) is chrome;
  * <pre class="programlisting"> (DocBook) and pandoc's
    <pre class="sourceCode LANG"> fence as bare / LANG, never as the CSS
    class name;
  * a "*_withNotes.html" slide wrapper (an empty presenter frame) becomes a
    pointer to its deck.

A GhidraDocs .md page (the Debugger tutorials) only has its HTML entities
(&rarr; &blacktriangledown; ...) decoded outside code.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

LANGS = {"java", "python", "c", "cpp", "bash", "sh", "shell", "xml", "json", "console", "text"}


def repair(text, path):
    import bs4
    soup = bs4.BeautifulSoup(text, "lxml")
    for el in soup.select("div.navheader, div.navfooter"):
        el.decompose()
    for c in soup.find_all(string=lambda t: isinstance(t, bs4.Comment)):
        c.extract()
    # A <pre> inside a list item would come out indented under the item (not
    # byte-exact, and not a fence at the margin): the list is split around
    # it, so the code is a block of its own in the same reading order.
    for pre in list(soup.find_all("pre")):
        while True:
            lst = pre.find_parent(["ul", "ol"])
            if lst is None:
                break
            holder = pre
            while holder.parent is not lst:
                holder = holder.parent
            after = soup.new_tag(lst.name)
            if pre.parent is holder and holder.name == "li":
                rest = soup.new_tag("li")
                for x in list(pre.next_siblings):
                    rest.append(x.extract())
                if rest.get_text(strip=True):
                    after.append(rest)
            for x in list(holder.next_siblings):
                after.append(x.extract())
            moved = pre.extract()
            lst.insert_after(moved)
            if after.contents:
                moved.insert_after(after)
    for pre in soup.find_all("pre"):
        cls = pre.get("class") or []
        code = pre.find("code")
        ccls = (code.get("class") or []) if code is not None else []
        lang = ""
        for c in cls[1:] + ccls[1:] + ccls[:1]:
            if c.lower() in LANGS:
                lang = c.lower()
                break
        if code is None:
            code = soup.new_tag("code")
            code.extend(list(pre.contents))
            pre.clear()
            pre.append(code)
        else:
            # pandoc's numbered-line spans (<span id="cb1-1">) keep their text
            for sp in code.find_all("span"):
                sp.unwrap()
        pre.attrs = {}
        code.attrs = {"class": "language-" + lang} if lang else {}
    # The slide decks (GhidraClass/*.html) have no <body>: lxml leaves their
    # <section> slides in <head>. The page is every element that is not head
    # matter; a slide's <header> is its heading.
    keep = []
    for part in (soup.head, soup.body):
        if part is None:
            continue
        for ch in list(part.children):
            if getattr(ch, "name", None) in ("title", "meta", "style", "script", "link", "base"):
                continue
            keep.append(ch)
    for h in soup.find_all("header"):
        h.name = "h2"
        h.attrs = {}
    title = soup.title.get_text().strip() if soup.title else ""
    first = next((k for k in keep if getattr(k, "name", None)), None)
    has_h1 = soup.find("h1") is not None
    body = "".join(str(k) for k in keep)
    if title and not has_h1 and soup.find("section") is not None and first is not None:
        body = "<h1>%s</h1>%s" % (html.escape(title), body)   # a deck: its title
    return "<html><body>%s</body></html>" % body


def withnotes(path):
    deck = os.path.basename(path).replace("_withNotes.html", ".html")
    title = os.path.basename(path)[:-len("_withNotes.html")]
    with open(path, encoding="utf-8", errors="replace") as fh:
        m = re.search(r"<title>(.*?)</title>", fh.read(), re.S)
    if m:
        title = html.unescape(m.group(1)).strip()
    return ("# %s (speaker notes)\n\nThis file is the slide deck's presenter view (the deck in a frame, "
            "with a timer and the speaker notes); it has no text of its own. The slides and their notes "
            "are in [%s](%s).\n" % (title, deck, deck))


_ENT = re.compile(r"&(#\d+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")


def md_entities(text):
    """Decode HTML entities outside fenced code and code spans."""
    out, fence = [], None
    for ln in text.split("\n"):
        m = re.match(r"^\s*(```+|~~~+)", ln)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append(ln)
            continue
        if m:
            fence = m.group(1)
            out.append(ln)
            continue
        if ln.startswith("    ") or ln.startswith("\t"):
            out.append(ln)
            continue
        parts = re.split(r"(`+[^`]*`+)", ln)
        out.append("".join(p if p.startswith("`") else _ENT.sub(lambda e: html.unescape(e.group(0)), p)
                           for p in parts))
    return "\n".join(out)


def main():
    path = sys.argv[1]
    anc = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else None
    if path.lower().endswith(".md"):
        with open(path, encoding="utf-8", errors="replace") as fh:
            sys.stdout.write(md_entities(fh.read()))
        return
    if path.endswith("_withNotes.html"):
        sys.stdout.write(withnotes(path))
        return
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    md, anchors = d.convert(repair(text, path), "content", "body", "", "anc", "",
                            anc_path=anc or os.devnull)
    if anc:
        d.write_atomic(anc, d.anc_text(anchors) if anchors else "")
    sys.stdout.write(md)


if __name__ == "__main__":
    main()
