#!/usr/bin/env python3
"""Prefilter for the `gitbook2` opt (selector `section.markdown-section`):
the legacy GitBook 2/3 static build (serde.rs).

  code       <pre><code class="lang-X"> is already read by webextract; the
             Rust playground link the theme hangs inside the <pre>
             (a.playground-link) goes, and a listing's file name
             (p.code-filename) becomes a bold line above it.
  task list  <li><label><div class="checkbox"><input type=checkbox></div>
             text</label></li> becomes <li><input type=checkbox>text</li>,
             the shape pandoc writes as "- [ ] text", tight.
  chrome     heading anchors (a.plugin-anchor), the page navigation arrows
             and "Published with GitBook" strip, should a wider selector
             reach them.
  details    unwrapped under a bold summary.
  media      an <iframe> player leaves "*Video:* [title](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import prefilter_common as P

s = P.read()

P.drop(s, "a.plugin-anchor, a.playground-link, a.navigation, "
          "a.gitbook-link, div.book-summary, div.search-results > "
          "div.search-results-title, ul.buttons")

for p in s.select("p.code-filename"):
    box = p.parent
    lab = P.label(s, P.text_of(p))
    if box is not None and box.name == "div" and len(box.find_all(True, recursive=False)) == 1:
        box.replace_with(lab)
    else:
        p.replace_with(lab)

for li in s.select("ul.checklist > li, li.task-list-item"):
    box = li.find("input", type="checkbox")
    if box is None:
        continue
    on = box.has_attr("checked")
    holder = box.find_parent("div", class_="checkbox") or box
    holder.decompose()
    for lab in li.find_all("label"):
        lab.unwrap()
    for p in li.find_all("p", recursive=False)[:1]:
        if len(li.find_all(["p", "pre", "blockquote"], recursive=False)) == 1:
            p.unwrap()
    # leading whitespace would sit between the box and the text
    first = li.contents[0] if li.contents else None
    while first is not None and getattr(first, "name", None) is None and not str(first).strip():
        first.extract()
        first = li.contents[0] if li.contents else None
    if first is not None and getattr(first, "name", None) is None:
        first.replace_with(P.NavigableString(str(first).lstrip()))
    inp = s.new_tag("input", type="checkbox")
    if on:
        inp["checked"] = ""
    li.insert(0, inp)

P.unwrap_details(s)
P.iframes(s)
P.write(s)
