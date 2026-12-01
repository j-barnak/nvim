#!/usr/bin/env python3
"""Prefilter for the `gitbooksite` opt (selector `main`): a modern GitBook
space served as HTML (*.gitbook.io, docs sites on GitBook's Next.js front
end), as opposed to the legacy GitBook 2/3 static build (`gitbook2`).

  streamed   React streams part of the page after the shell: a listing (or
             any slow block) is a <template id="B:n"> placeholder in the
             article and its real markup a <div hidden id="S:n"> at the end
             of the document, swapped in by a script. Every placeholder is
             replaced by its content first; without this the code blocks of
             a page are simply absent.
  chrome     the header's button bar ("Copy", "On this page"), the
             breadcrumb, heading hash-links, every button, the page outline
             and the "Last updated ... / Was this helpful?" footer.
  code       div.group/codeblock: one fence from its <pre> (span.highlight-
             line per line); the copy overlay goes; a file-name bar becomes
             a bold line above. GitBook publishes no language in the markup.
  hints      div.hint[role=note] becomes a callout; the kind is its
             aria-label (Information, Success, Warning, Danger).
  lists      <li><div>bullet</div><div><p>text</p>...</div></li> becomes a
             plain <li>; an item that is one paragraph is tight, as on the
             site. A task item's checkbox becomes "[ ]" / "[x]".
  tabs       [role=tablist] + [role=tabpanel]: every panel shown under its
             bold label.
  details    expandable blocks are unwrapped under a bold summary.
  media      an <iframe> player leaves "*Video:* [title](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re

import prefilter_common as P
from bs4 import NavigableString

s = P.read()

# ── streamed boundaries ───────────────────────────────────────────────────
for _ in range(8):
    todo = s.select('template[id^="B:"]')
    if not todo:
        break
    done = 0
    for t in todo:
        src = s.find(id="S:" + t["id"][2:])
        if src is None:
            t.decompose()
            continue
        for k in list(src.children):
            t.insert_before(k.extract())
        t.decompose()
        src.decompose()
        done += 1
    if not done:
        break

main = s.find("main") or s

# ── chrome ────────────────────────────────────────────────────────────────
P.drop(main, "nav[aria-label=Breadcrumb], a.hash-link, "
             "a[aria-label='Direct link to heading'], [data-gb-page-outline], "
             "span.sr-only, [role=status]")
for h in main.find_all("header"):
    for d in h.find_all("div", recursive=False):
        if d.find("button") is not None and d.find(["h1", "p"]) is None:
            d.decompose()
for p in main.find_all("p"):
    t = P.text_of(p)
    if (t.startswith("Last updated") and p.find("time") is not None) or t == "Was this helpful?":
        box = p
        # the footer block is a direct child of <main>; never the article
        while box.parent is not None and box.parent is not main:
            box = box.parent
        if box.parent is main and box.find(["h1", "h2", "pre"]) is None \
                and box.find(attrs={"data-content-ref-root": True}) is None:
            box.decompose()
        else:
            p.decompose()

# ── listings ──────────────────────────────────────────────────────────────
for box in main.find_all("div", class_=re.compile(r"(^|\s)group/codeblock")) + \
        main.find_all("div", class_="group/codeblock"):
    if box.parent is None:
        continue
    pre = box.find("pre")
    if pre is None:
        continue
    title = ""
    for d in box.find_all("div"):
        if d.find("pre") is None and d.find("button") is None and d.find_parent("pre") is None:
            t = P.text_of(d)
            if t:
                title = t
                break
    lines = pre.select("span.highlight-line")
    if lines and not any("\n" in l.get_text() for l in lines):
        text = "\n".join(l.get_text() for l in lines)
    else:
        text = pre.get_text()
    lang = P.lang_of(pre, pre.find("code"), box, prefixes=("language-", "lang-"))
    if title:
        box.insert_before(P.label(s, title))
    box.replace_with(P.code(s, text, lang, None))

# ── hints ─────────────────────────────────────────────────────────────────
_HINT = {"information": "NOTE", "info": "NOTE", "success": "TIP",
         "warning": "WARNING", "danger": "CAUTION"}
for box in main.select("div.hint"):
    kind = _HINT.get((box.get("aria-label") or "").strip().lower(), "NOTE")
    q = P.callout(s, kind)
    for d in box.find_all("div", recursive=False):
        if not d.get_text(strip=True) and d.find(["img", "pre"]) is None:
            continue    # the icon column
        P.fill(q, list(d.children), s)
    box.replace_with(q)

# ── tabs ──────────────────────────────────────────────────────────────────
for tl in reversed(main.find_all(attrs={"role": "tablist"})):
    box = tl.parent
    while box is not None and box is not main and not box.find_all(attrs={"role": "tabpanel"}):
        box = box.parent
    if box is None or box is main:
        continue
    names = [P.text_of(b) for b in tl.find_all(attrs={"role": "tab"})]
    panels = box.find_all(attrs={"role": "tabpanel"})
    out = s.new_tag("div")
    for i, p in enumerate(panels):
        if i < len(names) and names[i]:
            out.append(P.label(s, names[i]))
        w = s.new_tag("div")
        P.fill(w, list(p.children), s)
        out.append(w)
    box.replace_with(out)

# ── lists ─────────────────────────────────────────────────────────────────
for li in main.find_all("li"):
    kids = [k for k in li.children if getattr(k, "name", None)]
    if len(kids) != 2 or any(k.name != "div" for k in kids):
        continue
    marker, body = kids
    if marker.find(["p", "pre", "ul", "ol"]) is not None:
        continue
    box = marker.find(attrs={"role": "checkbox"}) or marker.find("input", type="checkbox")
    on = box is not None and (box.get("aria-checked") == "true" or box.has_attr("checked"))
    marker.decompose()
    blocks = [k for k in body.children if getattr(k, "name", None)]
    first = blocks[0] if blocks else None
    if first is not None and first.name == "p" and all(
            b.name in ("ul", "ol") for b in blocks[1:]):
        first.unwrap()      # a one-paragraph item is tight
    body.unwrap()
    if box is not None:
        inp = s.new_tag("input", type="checkbox")
        if on:
            inp["checked"] = ""
        li.insert(0, inp)

P.drop(main, "button")
P.unwrap_details(s, main)
P.iframes(s, main)
P.write(s)
