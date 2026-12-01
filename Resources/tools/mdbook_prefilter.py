#!/usr/bin/env python3
"""Prefilter for the `mdbook` opt (selector `main`): mdBook, with the
mdbook-spec extension of the Rust Reference and mdbook-admonish.

  code       pre.playground / pre > code.language-rust: the lines mdBook
             hides (span.boring: the `fn main() {` scaffolding of a doctest)
             are removed, as the site shows the listing; the play / copy
             buttons go. The language class is left for webextract.
  callouts   div.alert.alert-KIND > blockquote > p.alert-title (mdbook-spec),
             blockquote.blockquote-tag-KIND > p.blockquote-tag-title
             (mdBook 0.5 GitHub alerts) and mdbook-admonish's
             div.admonition.admonish-KIND become callouts.
  footnotes  the old <div class="footnote-definition"><sup class=
             "footnote-definition-label"> shape loses its printed label
             (webextract's footnotes() writes "[^n]:" itself); 0.5's rule
             above ol.footnote-definition goes.
  mdbook-spec  div.rule margin labels ("[items.enum.intro]") are dropped,
             their ids kept on the block they label; the railroad diagrams
             and their toggle go; div.grammar-container becomes a bold
             "Syntax" line and a bare fence holding the productions, laid
             out as the site lays them out (<br> = newline).
  dl         mdBook 0.5 definition lists: the terms' self-links (a.header)
             go and the list takes the house form, a bullet per entry with
             the term in bold.
  images     0.5's zoom-in label holds the image twice (the enlarged copy
             in span.img-wrapper): one is kept.
  details    unwrapped under a bold summary.
  media      an <iframe> player leaves "*Video:* [title](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import prefilter_common as P
from bs4 import NavigableString

s = P.read()
root = s.find("main") or s

# ── chrome ────────────────────────────────────────────────────────────────
P.drop(root, "div.buttons, button.grammar-toggle-railroad, "
             "div.grammar-railroad, nav.nav-wrapper, nav.nav-wide-wrapper, "
             "div.sidetoc, nav.pagetoc, style")
for p in root.find_all("p"):
    if not p.get_text(strip=True) and p.find(["img", "a", "code"]) is None:
        p.decompose()


def carry_id(el, ident):
    """Keep an id whose element is dropped: on the next block when that
    block has none of its own, else as an empty anchor inside it."""
    nxt = el.find_next_sibling()
    if nxt is None:
        sp = s.new_tag("span", id=ident)
        el.insert_before(sp)
        return
    if not nxt.get("id") and nxt.name in ("p", "ul", "ol", "blockquote", "table", "div", "pre"):
        nxt["id"] = ident
        return
    sp = s.new_tag("span", id=ident)
    if nxt.name in ("p", "h1", "h2", "h3", "h4", "h5", "h6"):
        nxt.insert(0, sp)
    else:
        nxt.insert_before(sp)


# ── mdbook-spec ───────────────────────────────────────────────────────────
for r in root.select("div.rule"):
    ident = r.get("id")
    if ident:
        carry_id(r, ident)
    r.decompose()

for g in root.select("div.grammar-container"):
    ids, g2 = [], []
    for p in g.find_all("p", recursive=False):
        for sp in p.select("[id]"):
            ids.append(sp["id"])
        # a newline in the source is HTML whitespace; <br> is the layout
        for t in list(p.find_all(string=True)):
            if "\n" in t:
                t.replace_with(NavigableString(str(t).replace("\n", " ")))
        for br in p.find_all("br"):
            br.replace_with(NavigableString("\n"))
        g2.append("\n".join(l.strip(" ") if not l.strip() else l
                            for l in p.get_text().split("\n")))
    title = ""
    blocks = []
    for text in g2:
        lines = [l.replace("\u00a0", " ").rstrip() for l in text.split("\n")]
        # the one space a source newline leaves after a <br> is not indentation
        lines = [l[1:] if l.startswith(" ") and not l.startswith("  ") else l
                 for l in lines]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        if not lines:
            continue
        if not blocks and not title and lines[0].strip() in ("Syntax", "Lexer"):
            title = lines[0].strip()
            lines = lines[1:]
            while lines and not lines[0].strip():
                lines.pop(0)
            if not lines:
                continue
        blocks.append("\n".join(lines))
    lab = P.label(s, title or "Syntax")
    for i in ids:
        lab.insert(0, s.new_tag("span", id=i))
    g.insert_before(lab)
    g.replace_with(P.code(s, "\n\n".join(blocks), ""))

# ── listings ──────────────────────────────────────────────────────────────
for sp in root.select("pre span.boring"):
    sp.decompose()

# ── callouts ──────────────────────────────────────────────────────────────
for box in root.select("div.alert, blockquote.blockquote-tag, blockquote.markdown-alert, div.markdown-alert"):
    kinds = [c.split("-", 1)[1] for c in P.cls(box)
             if c.startswith(("alert-", "blockquote-tag-", "markdown-alert-"))
             and c.split("-")[-1] != "title"]
    kinds = [k.replace("tag-", "").replace("alert-", "") for k in kinds]
    inner = box.find("blockquote", recursive=False) if box.name == "div" else None
    body = inner or box
    t = body.select_one("p.alert-title, p.blockquote-tag-title, p.markdown-alert-title")
    title = P.text_of(t) if t is not None else ""
    if t is not None:
        t.decompose()
    q = P.callout(s, P.kind_of(kinds), title, box.get("id"))
    P.fill(q, list(body.children), s)
    box.replace_with(q)

for box in root.select("div.admonition"):
    box["class"] = [c[len("admonish-"):] if c.startswith("admonish-") else c
                    for c in P.cls(box)]

# ── footnotes ─────────────────────────────────────────────────────────────
# pre-0.4.4x shape: the printed label goes
for sup in root.select("div.footnote-definition > sup.footnote-definition-label"):
    sup.decompose()
# 0.5: the rule mdBook draws above ol.footnote-definition separates the
# notes from the text; in markdown the definitions are the page's tail and
# the rule would be an orphan line above them
for ol in root.select("ol.footnote-definition"):
    prev = ol.find_previous_sibling()
    if prev is not None and prev.name == "hr":
        prev.decompose()

# ── zoomable images (0.5) ─────────────────────────────────────────────────
# <label class="checkbox-label"><input><img><span class="img-wrapper"><img>
# </span></label>: the second copy is the enlarged view a click shows
for lab in root.select("label.checkbox-label"):
    if lab.find("img") is None:
        continue
    for k in lab.select("input.checkbox-img, span.img-wrapper"):
        k.decompose()
    lab.unwrap()

# ── definition lists (0.5) ────────────────────────────────────────────────
# every term is a self-link like a heading's (a.header); the list takes the
# house form (a bullet per entry, the term in bold, ids kept)
for dl in reversed(root.find_all("dl")):
    for a in dl.select("dt > a.header"):
        a.unwrap()
    P.dl_to_list(s, dl)

P.unwrap_details(s, root)
P.iframes(s, root)
P.write(s)
