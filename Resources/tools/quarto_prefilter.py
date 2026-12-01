#!/usr/bin/env python3
"""Prefilter for the `quarto` opt (selector `main#quarto-document-content`):
a Quarto book or website (book.rizin.re), i.e. pandoc's HTML writer inside
Quarto's Bootstrap chrome.

  code       pandoc highlights a listing as div.sourceCode > pre.sourceCode.
             LANG > code.sourceCode.LANG, one <span id="cbN-M"> per line
             with an empty line-anchor <a> in front, inside Quarto's
             div.code-copy-outer-scaffold with a copy <button>. Rebuilt as
             <pre><code class="language-LANG">, text byte for byte, the
             button gone. A listing pandoc could not highlight keeps its
             language as a bare class (<pre class="shell"><code>): read
             too. A file name (div.code-with-filename-file) becomes a bold
             line above.
  callouts   div.callout.callout-KIND (note, tip, warning, caution,
             important): the title in div.callout-title-container (minus
             the "Tip" span.screen-reader-only) and the body in
             div.callout-body-container become a callout.
  chrome     the title block's breadcrumb (nav.quarto-page-breadcrumbs),
             heading anchors (a.anchorjs-link), the in-page TOC (nav#TOC)
             and the prev/next strip (nav.page-navigation) should a wider
             selector reach them (rulings 5, 14); an empty
             div.quarto-title-meta.
  figures    div.quarto-figure > figure: the image, then the caption
             (webextract and pandoc already write figure/figcaption; the
             wrapper only goes).
  details    unwrapped under a bold summary.
  media      an <iframe> player leaves "*Video:* [title](url)".

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import prefilter_common as P

s = P.read()
root = s.select_one("main#quarto-document-content") or s.find("main") or s

P.drop(root, "nav.quarto-page-breadcrumbs, a.anchorjs-link, nav#TOC, "
             "nav.page-navigation, button.code-copy-button")
for d in root.select("div.quarto-title-meta"):
    if not d.get_text(strip=True):
        d.decompose()

# ── listings ──────────────────────────────────────────────────────────────
# pandoc's own classes on a listing: none of them is a language
_NOT_LANG = {"sourceCode", "code-with-copy", "numberSource", "number-lines",
             "cell-code", "code-annotation-code", "hidden"}


def lang_of(pre):
    for t in (pre, pre.find("code")):
        if t is None:
            continue
        for c in P.cls(t):
            if c not in _NOT_LANG and not c.startswith("code-"):
                for pre_ in ("language-", "lang-"):
                    if c.startswith(pre_):
                        c = c[len(pre_):]
                return c.lower()
    return ""


for box in root.select("div.code-with-filename"):
    f = box.select_one("div.code-with-filename-file")
    if f is not None:
        box.insert_before(P.label(s, P.text_of(f)))
        f.decompose()
    box.unwrap()

for pre in root.find_all("pre"):
    if pre.parent is None or pre.find_parent("pre") is not None:
        continue
    lang = lang_of(pre)
    code = pre.find("code")
    if not lang and code is None:
        continue        # a plain <pre>: webextract fences it
    box = pre
    while box.parent is not None and box.parent is not root and box.parent.name == "div" \
            and set(P.cls(box.parent)) & {"sourceCode", "code-copy-outer-scaffold"} \
            and len(box.parent.find_all(True, recursive=False)) == 1:
        box = box.parent
    # the per-line anchors are empty; the text is the listing as written
    new = P.code(s, pre.get_text(), lang, node=pre.find("code") or pre)
    box.replace_with(new)

for d in root.select("div.code-copy-outer-scaffold"):
    d.unwrap()

# ── callouts ──────────────────────────────────────────────────────────────
for box in reversed(root.select("div.callout")):
    kinds = [c[len("callout-"):] for c in P.cls(box) if c.startswith("callout-")
             and c not in ("callout-style-default", "callout-style-simple",
                           "callout-titled")]
    t = box.select_one("div.callout-title-container")
    title = ""
    if t is not None:
        for sr in t.select("span.screen-reader-only"):
            sr.decompose()
        title = P.text_of(t)
    body = box.select_one("div.callout-body-container") or box.select_one("div.callout-body")
    q = P.callout(s, P.kind_of(kinds), title, box.get("id"))
    if body is not None:
        P.fill(q, list(body.children), s)
    box.replace_with(q)

# ── figures ───────────────────────────────────────────────────────────────
for d in root.select("div.quarto-figure"):
    d.unwrap()

P.unwrap_details(s, root)
P.iframes(s, root)
P.write(s)
