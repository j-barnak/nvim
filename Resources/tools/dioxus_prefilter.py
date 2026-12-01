#!/usr/bin/env python3
"""Prefilter for the `dioxus` opt (dioxuslabs.com/learn; selector
`article.markdown-body`): the Dioxus docsite, a server-rendered Dioxus app.

  code       <div data-codeblock> = a header bar (the file name in
             div.font-mono, a copy <button>) over div.codeblock > <pre
             data-language="rust">: one fence with its language, the file
             name as a plain line above, the button gone.
  demos      div.dioxus-demo is the listing above it RUNNING in the page (a
             live component: its own <h1>, buttons, inputs). It is not text
             and its heading would join the page outline; dropped.
  tabs       the docsite's tab widget, when a page has one: every panel
             under its bold label.
  hydration  the "node-id" / "placeholder" comments and data-node-hydration
             attributes are the framework's, and go.
  media      <video> is webextract's; an <iframe> player leaves
             "*Video:* [title](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import prefilter_common as P
from bs4 import Comment

s = P.read()
root = s.select_one("article.markdown-body") or s

for c in root.find_all(string=lambda t: isinstance(t, Comment)):
    c.extract()

P.drop(root, "div.dioxus-demo")

for box in root.select("div[data-codeblock]"):
    pre = box.find("pre")
    if pre is None:
        continue
    name = box.select_one("div.font-mono")
    title = P.text_of(name) if name is not None else ""
    lang = P.lang_of(pre, pre.find("code"), prefixes=("language-",))
    if title:
        # the file name sits in the block's header bar as plain monospace
        # text; the set's goldens keep it a plain line above the fence
        p = s.new_tag("p")
        p.string = title
        box.insert_before(p)
    box.replace_with(P.code(s, pre.get_text(), lang, node=pre.find("code") or pre))

for tl in reversed(root.find_all(attrs={"role": "tablist"})):
    box = tl.parent
    while box is not None and box is not root and not box.find_all(attrs={"role": "tabpanel"}):
        box = box.parent
    if box is None or box is root:
        continue
    names = [P.text_of(b) for b in tl.find_all(attrs={"role": "tab"})]
    out = s.new_tag("div")
    for i, p in enumerate(box.find_all(attrs={"role": "tabpanel"})):
        if i < len(names) and names[i]:
            out.append(P.label(s, names[i]))
        w = s.new_tag("div")
        P.fill(w, list(p.children), s)
        out.append(w)
    box.replace_with(out)

P.drop(root, "button")
P.unwrap_details(s, root)
P.iframes(s, root)
P.write(s)
