#!/usr/bin/env python3
"""Prefilter for the `asciidoctor` opt (selector `article.doc` on an Antora
site, `div#content` on a stand-alone Asciidoctor page): Asciidoctor's HTML5
converter.

  callouts   div.admonitionblock.KIND is a one-row layout TABLE (td.icon +
             td.content); it becomes a callout titled by its div.title.
  code       div.listingblock / div.literalblock: the block's div.title
             becomes a bold line above; the language is code[data-lang];
             a callout marker (<i class="conum"></i><b>(1)</b>) stays in the
             listing as "(1)", as the site prints it; a line-number gutter
             (table.linenotable / td.linenos, span.linenos) goes.
  colist     div.colist, a two-column table of marker + text, becomes the
             numbered list it is.
  blocks     div.sidebarblock becomes a quote under its bold title;
             div.exampleblock / quoteblock / openblock keep their content,
             with the title in bold; every div.title that captions a block
             (table, image, list) is a bold line.
  lists      div.ulist / div.olist items are <li><p>: tight when every item
             is one paragraph, as on the site. div.dlist becomes a bullet
             per term, the term in bold.
  toc        div#toc / div.toc / aside.toc (the page's own contents list).
  chrome     heading anchors (a.anchor), Antora's pagination, edit link and
             source toolbox.
  footnotes  sup.footnote / sup.footnoteref and div#footnotes are put in
             the shape webextract's footnotes() reads.
  media      div.videoblock <iframe>/<video> leaves "*Video:* [..](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re

import prefilter_common as P
from bs4 import NavigableString

s = P.read()

P.drop(s, "a.anchor, nav.pagination, div.source-toolbox, div#toc, div.toc, "
          "aside.toc, div.edit-this-page, div.page-versions, "
          "nav.breadcrumbs, div.toolbar")


def title_of(box):
    t = box.find("div", class_="title", recursive=False)
    if t is None:
        return None
    return t


# ── listings ──────────────────────────────────────────────────────────────
for box in s.select("div.listingblock, div.literalblock"):
    pre = box.select_one("td.code pre") or next(
        (p for p in box.find_all("pre") if p.find_parent("td", class_="linenos") is None), None)
    if pre is None:
        continue
    t = title_of(box)
    for c in pre.select("i.conum, span.linenos, span.linenum"):
        c.decompose()
    lang = P.lang_of(pre.find("code"), pre, prefixes=("language-",))
    if not lang and "highlight" not in P.cls(pre):
        lang = ""
    new = P.code(s, pre.get_text(), lang, box.get("id"), node=pre.find("code") or pre)
    if t is not None:
        box.insert_before(P.label(s, P.text_of(t)))
    box.replace_with(new)

# ── callout lists ─────────────────────────────────────────────────────────
for box in s.select("div.colist"):
    table = box.find("table")
    if table is None:
        continue
    ol = s.new_tag("ol")
    for tr in table.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 2:
            continue
        li = s.new_tag("li")
        for k in list(tds[-1].children):
            li.append(k.extract())
        ol.append(li)
    table.replace_with(ol)

# ── admonitions ───────────────────────────────────────────────────────────
for box in reversed(s.select("div.admonitionblock")):
    body = box.select_one("td.content")
    if body is None:
        continue
    t = body.find("div", class_="title", recursive=False)
    title = P.text_of(t) if t is not None else ""
    if t is not None:
        t.decompose()
    q = P.callout(s, P.kind_of(P.cls(box)), title, box.get("id"))
    P.fill(q, list(body.children), s)
    box.replace_with(q)

# ── sidebars, examples, captions ──────────────────────────────────────────
for box in reversed(s.select("div.sidebarblock")):
    inner = box.find("div", class_="content", recursive=False) or box
    q = s.new_tag("blockquote")
    if box.get("id"):
        q["id"] = box["id"]
    t = inner.find("div", class_="title", recursive=False)
    if t is not None:
        q.append(P.label(s, P.text_of(t)))
        t.decompose()
    P.fill(q, list(inner.children), s)
    box.replace_with(q)

for t in s.select("div.title"):
    par = t.parent
    if par is None or par.name != "div":
        continue
    lab = P.label(s, P.text_of(t))
    # a figure's caption is printed under it; everything else above
    t.replace_with(lab)

for q in s.select("div.quoteblock, div.verseblock"):
    bq = q.find("blockquote")
    att = q.find("div", class_="attribution")
    if att is not None:
        for br in att.find_all("br"):
            br.replace_with(", ")
        p = s.new_tag("p")
        p.string = P.text_of(att)
        att.replace_with(p)
        if bq is not None:
            bq.append(p.extract())

# ── lists ─────────────────────────────────────────────────────────────────
for dl in reversed(s.select("div.dlist > dl")):
    P.dl_to_list(s, dl)
for table in s.select("div.hdlist > table"):
    ul = s.new_tag("ul")
    for tr in table.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) != 2:
            continue
        li = s.new_tag("li")
        p = s.new_tag("p")
        b = s.new_tag("strong")
        b.string = P.text_of(tds[0])
        p.append(b)
        li.append(p)
        P.fill(li, list(tds[1].children), s)
        ul.append(li)
    table.replace_with(ul)
for li in s.select("div.ulist.checklist li"):
    i = li.find("i", class_=re.compile("fa-(check-)?square"))
    inp0 = li.find("input", type="checkbox")
    if i is None and inp0 is None:
        continue
    on = (i is not None and "fa-check-square-o" in P.cls(i)) or (
        inp0 is not None and inp0.has_attr("checked"))
    (i or inp0).decompose()
    for p in li.find_all("p", recursive=False)[:1]:
        p.unwrap()
    first = li.contents[0] if li.contents else None
    if isinstance(first, NavigableString):
        first.replace_with(NavigableString(str(first).lstrip()))
    inp = s.new_tag("input", type="checkbox")
    if on:
        inp["checked"] = ""
    li.insert(0, inp)
P.tighten(s)

# ── footnotes ─────────────────────────────────────────────────────────────
notes = s.find("div", id="footnotes")
if notes is not None:
    ol = s.new_tag("ol")
    for d in notes.find_all("div", class_="footnote"):
        li = s.new_tag("li", id=d.get("id") or "")
        a = d.find("a")
        if a is not None and a.get("href", "").startswith("#_footnoteref"):
            a.decompose()
        txt = d.contents[0] if d.contents else None
        if isinstance(txt, NavigableString):
            txt.replace_with(NavigableString(re.sub(r"^\s*\.\s*", "", str(txt))))
        p = s.new_tag("p")
        for k in list(d.children):
            p.append(k.extract())
        li.append(p)
        ol.append(li)
    for hr in notes.find_all("hr"):
        hr.decompose()
    notes.clear()
    notes["class"] = ["footnotes"]
    notes.append(ol)
    for sup in s.select("sup.footnote, sup.footnoteref"):
        a = sup.find("a")
        if a is None:
            continue
        a["class"] = ["footnote-ref"]
        n = a.get_text(strip=True)
        sup.clear()
        a.string = n
        sup.append(a)

# ── media ─────────────────────────────────────────────────────────────────
P.iframes(s)
P.unwrap_details(s)
for d in s.select("div.paragraph, div.sectionbody, div.ulist, div.olist, "
                  "div.dlist, div.colist, div.exampleblock > div.content, "
                  "div.openblock > div.content"):
    d.unwrap()

P.write(s)
