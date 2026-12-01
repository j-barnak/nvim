#!/usr/bin/env python3
"""Prefilter for the `jekyllnote` opt (frida.re; selector `article`): the
Jekyll documentation theme whose note boxes are

    <div class="note [info|warning|unreleased]"><h5>Title</h5><p>..</p></div>

Without it the title prints as a fifth-level heading in the page outline
and the body as ordinary text nothing ties to it. Each box becomes a
callout titled by its <h5>; the kind is the box's second class (a plain
div.note is a NOTE, "info" a NOTE, "warning" a WARNING, "unreleased" an
IMPORTANT).

A draw.io diagram (div.mxgraph, a base64 blob drawn by script) leaves
"*Diagram:* [draw.io diagram](page)" (ruling 6).

Also the theme's in-article chrome: the "Improve this page" edit link
(div.improve) and the Back / Next strip (div.section-nav).

Use it with `rouge` (the listings are Rouge's): `rouge,jekyllnote,abs`.

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import prefilter_common as P

s = P.read()

P.drop(s, "div.improve, div.section-nav")



def fill_br(q, nodes):
    """Move a box's content into the callout. The site's authors write
    these boxes as raw HTML with "<br><br>" for a paragraph break and a
    <div> for an indented line, inside a <p> the parser has already closed:
    a run of two or more <br> ends the paragraph, and a <br> at either end
    of one is dropped (it would print as a line of spaces)."""
    groups, run, brs = [], [], 0

    def flush():
        while run and (getattr(run[-1], "name", None) == "br" or (
                getattr(run[-1], "name", None) is None and not str(run[-1]).strip())):
            run.pop().extract()
        while run and (getattr(run[0], "name", None) == "br" or (
                getattr(run[0], "name", None) is None and not str(run[0]).strip())):
            run.pop(0).extract()
        if run:
            groups.append(list(run))
        del run[:]

    for k in nodes:
        nm = getattr(k, "name", None)
        if nm in ("p", "div", "ul", "ol", "pre", "table", "blockquote", "dl",
                  "h1", "h2", "h3", "h4", "h5", "h6", "figure", "hr"):
            flush()
            brs = 0
            if nm == "p":
                kids = list(k.children)
                k.extract()
                fill_br_inline(kids, groups)
            else:
                groups.append(k)
            continue
        if nm == "br":
            brs += 1
            if brs >= 2:
                flush()
                k.extract()
                continue
        elif nm is not None or str(k).strip():
            brs = 0
        run.append(k)
    flush()
    for g in groups:
        if isinstance(g, list):
            p = s.new_tag("p")
            for k in g:
                p.append(k.extract())
            q.append(p)
        else:
            q.append(g.extract())


def fill_br_inline(kids, groups):
    run, brs = [], 0

    def flush():
        while run and (getattr(run[-1], "name", None) == "br" or (
                getattr(run[-1], "name", None) is None and not str(run[-1]).strip())):
            run.pop()
        while run and (getattr(run[0], "name", None) == "br" or (
                getattr(run[0], "name", None) is None and not str(run[0]).strip())):
            run.pop(0)
        if run:
            groups.append(list(run))
        del run[:]

    for k in kids:
        nm = getattr(k, "name", None)
        if nm == "br":
            brs += 1
            if brs >= 2:
                flush()
                continue
        elif nm is not None or str(k).strip():
            brs = 0
        run.append(k)
    flush()


_KIND = {"info": "NOTE", "warning": "WARNING", "unreleased": "IMPORTANT",
         "tip": "TIP", "danger": "CAUTION"}
for box in reversed(s.select("div.note")):
    kind = next((_KIND[c] for c in P.cls(box) if c in _KIND), "NOTE")
    h = box.find(["h5", "h4", "h6"], recursive=False)
    title = P.text_of(h) if h is not None else ""
    if h is not None:
        h.decompose()
    q = P.callout(s, kind, title, box.get("id"))
    fill_br(q, list(box.children))
    box.replace_with(q)

# A draw.io diagram (div.mxgraph) is a compressed XML blob that embed.js
# draws in the browser; as text it is a line of base64. It leaves a trace
# like any embedded medium (ruling 6), linking to the page that draws it.
for d in s.select("div.mxgraph"):
    holder = d.parent if d.parent is not None and d.parent.name == "div" \
        and len(d.parent.find_all(True, recursive=False)) == 1 else d
    holder.replace_with(P.media(s, "Diagram", "draw.io diagram", P.url() or "#"))

P.iframes(s)
P.write(s)
