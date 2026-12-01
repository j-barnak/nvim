#!/usr/bin/env python3
"""Prefilter for the `docusaurus` opt (selector `div.theme-doc-markdown ||
article`): Docusaurus 2, 3 and 4, classic theme.

  code       div.theme-code-block: prism-react-renderer writes one element
             per line (span/div.token-line, each ending in <br>, NO newline
             text), so <pre>.get_text() is the whole listing on one line.
             Rebuilt as <pre><code class="language-X">, one line per
             token-line; the language is the pre's language-X class (the
             site's own label, `text` included); the title bar
             (div[class*=codeBlockTitle]) becomes a bold line above; the
             copy / wrap buttons and the line-number spans go.
  tabs       .tabs-container: ul.tabs[role=tablist] + div[role=tabpanel]
             (the inactive ones carry `hidden`): every panel shown, each
             under its own bold label.
  callouts   v3/v4 div.theme-admonition-KIND is webextract's; the v2 shape
             (div.admonition.admonition-KIND > div.admonition-heading > h5)
             is renamed into the python-markdown box it also converts.
  demos      docusaurus.io's BrowserWindow frame loses its header (dots and
             a fake address bar); a live playground keeps its "Live Editor"
             label as a bold line and loses the "Result" pane, which in the
             served HTML is a "Loading..." placeholder for a component the
             browser renders.
  details    <details> unwrapped under a bold summary.
  chrome     heading hash-links (they hold a zero-width space), breadcrumbs,
             version badge / banner, tags and "edit this page" footer,
             pagination, the mobile table of contents (rulings 5, 14).
  media      an <iframe> player leaves "*Video:* [title](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import prefilter_common as P

s = P.read()

P.drop(s, "a.hash-link, nav.theme-doc-breadcrumbs, .theme-doc-version-badge, "
          ".theme-doc-version-banner, footer.theme-doc-footer, "
          ".theme-doc-footer, nav.pagination-nav, .theme-doc-toc-mobile, "
          ".theme-doc-toc-desktop, div[class*=tocCollapsible], "
          "div[class*=buttonGroup], button[class*=copyButton], "
          "span[class*=codeLineNumber], .theme-edit-this-page, "
          ".theme-last-updated, div[class*=docItemFooter]")

# ── demo frames (docusaurus.io's own BrowserWindow / live playground) ─────
# The mock browser frame around a "renders as" example: its header is three
# coloured dots and a fake "http://localhost:3000" address bar.
P.drop(s, "div[class*=browserWindowHeader]")
# A live code block (@docusaurus/theme-live-codeblock): "Live Editor" over
# the editable listing, then "Result" over the component rendered in the
# browser, which in the served HTML is only a "Loading..." placeholder.
for pv in s.select("div[class*=playgroundPreview]"):
    head = pv.find_previous_sibling("div")
    if head is not None and any("playgroundHeader" in c for c in P.cls(head)):
        head.decompose()
    pv.decompose()
for h in s.select("div[class*=playgroundHeader]"):
    c = h.select_one("div[class*=playgroundHeaderContent]")
    if c is not None and P.text_of(c):
        h.replace_with(P.label(s, P.text_of(c)))
    else:
        h.decompose()

# ── listings ──────────────────────────────────────────────────────────────
for box in s.select("div.theme-code-block, div[class*=codeBlockContainer]"):
    if box.parent is None:
        continue
    pre = box.find("pre")
    if pre is None:
        continue
    title = box.select_one("div[class*=codeBlockTitle]")
    title = P.text_of(title) if title is not None else ""
    lines = pre.select(".token-line")
    if lines:
        text = "\n".join(l.get_text().rstrip("\n") for l in lines)
    else:
        for br in pre.find_all("br"):
            br.replace_with("\n")
        text = pre.get_text()
    lang = P.lang_of(pre, box, pre.find("code"), prefixes=("language-",))
    if title:
        box.insert_before(P.label(s, title))
    box.replace_with(P.code(s, text, lang))

# a prism listing outside a theme-code-block (the live playground's editor,
# pre.prism-code.language-tsx): pandoc would take "prism-code" for the
# language
for pre in s.select("pre.prism-code"):
    if pre.parent is None:
        continue
    lines = pre.select(".token-line")
    if lines and not any("\n" in l.get_text() for l in lines[:-1]):
        text = "\n".join(l.get_text() for l in lines)
    else:
        for br in pre.find_all("br"):
            br.replace_with("\n")
        text = pre.get_text()
    pre.replace_with(P.code(s, text, P.lang_of(pre, pre.find("code"), prefixes=("language-",))))

# ── tabs ──────────────────────────────────────────────────────────────────
for box in reversed(s.select("div.tabs-container, div.theme-tabs-container")):
    ul = box.find("ul", attrs={"role": "tablist"})
    if ul is None:
        continue
    names = [P.text_of(li) for li in ul.find_all("li", recursive=False)]
    panels = [p for p in box.find_all(attrs={"role": "tabpanel"})
              if p.find_parent(class_=["tabs-container", "theme-tabs-container"]) is box]
    if not panels:
        continue
    pairs = []
    for i, p in enumerate(panels):
        if p.has_attr("hidden"):
            del p["hidden"]
        # loose text straight inside a panel is a paragraph
        wrap = s.new_tag("div")
        P.fill(wrap, list(p.children), s)
        pairs.append((names[i] if i < len(names) else "", wrap))
        p.decompose()
    out = s.new_tag("div")
    for name, panel in pairs:
        if name:
            out.append(P.label(s, name))
        out.append(panel)
    box.replace_with(out)

# ── Docusaurus 2 admonitions ──────────────────────────────────────────────
for box in s.select("div.admonition"):
    head = box.find("div", class_="admonition-heading", recursive=False)
    if head is None:
        continue
    kinds = [c[len("admonition-"):] for c in P.cls(box) if c.startswith("admonition-")]
    for ic in head.select("span.admonition-icon"):
        ic.decompose()
    p = s.new_tag("p")
    p["class"] = "admonition-title"
    p.string = P.text_of(head)
    head.replace_with(p)
    box["class"] = ["admonition"] + kinds
    body = box.find("div", class_="admonition-content", recursive=False)
    if body is not None:
        body.unwrap()

P.unwrap_details(s)
P.iframes(s)
P.write(s)
