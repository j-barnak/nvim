#!/usr/bin/env python3
"""Prefilter for the `mkdocs` opt: MkDocs / mkdocs-material / zensical /
sphinx-immaterial pages (kernel-internals, binja, perf-wiki, decompilation
wiki, styx). Runs before `webextract.py content`; webextract's own `mkdocs`
opt (site nav, sidebars, buttons) and its generic rules (div.admonition
callouts, python-markdown footnotes, pre.mermaid, headerlinks, svg) still run
afterwards, so this only normalises what they do not understand:

  code      <div class="language-X highlight"> (pymdownx.highlight) carries
            the language on the WRAPPER and the listing in <pre><code> with
            no class: rebuilt as <pre><code class="language-X">. The
            line-number gutter (table.highlighttable td.linenos), the
            per-line anchors (a[id^=__codelineno]) and the copy button go;
            a title (span.filename / th.filename) becomes a bold line above.
  annotate  a listing's code annotations (the <ol> inside div.annotate,
            shown on the site as pop-ups on the "(1)" markers) are moved
            after the listing instead of being dropped with its box.
  tabs      div.tabbed-set (pymdownx.tabbed, both layouts): every panel is
            shown, each under its own bold label.
  details   <details class="KIND"><summary> (pymdownx.details) becomes the
            div.admonition box webextract converts; a class-less <details>
            is unwrapped under its bold summary.
  maths     pymdownx.arithmatex, both the MathJax-2 script form and the
            generic \\( \\) form, becomes pandoc's span.math (ruling 8).
  tasks     li.task-list-item: the checkbox inside its label and the text
            in its own paragraph become "- [x] text".
  juxtapose an image-comparison slider's images get their data-label as
            alt text ("Before Simplification").
  emoji     img.twemoji / emojione / gemoji become their alt text.
  toc       python-markdown's [TOC] (div.toc) is the page's own table of
            contents (ruling 5).
  chrome    tags, "last update" lines, annotation markers, the comments
            mount (ruling 14).
  media     an <iframe> player leaves "*Video:* [title](url)" (ruling 6).

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import re

import prefilter_common as P

s = P.read()

# ── chrome ────────────────────────────────────────────────────────────────
P.drop(s, "nav.md-tags, .md-annotation, div.md-source-file, "
          "aside.md-source-file, .md-clipboard, button.md-clipboard, "
          "a.md-content__button, div#__comments, script")
# The page's own contents list: the toc extension's box, and the hand-made
# kind (a "Table of contents" / "Contents" heading over a list of #links).
for t in s.select("div.toc"):
    if t.find("pre") is None:
        t.decompose()

# ── maths (pymdownx.arithmatex) ───────────────────────────────────────────
# MathJax 2 form: <span class="arithmatex"><span class="MathJax_Preview">TeX
# </span><script type="math/tex">TeX</script></span> (div and "; mode=
# display" for display maths); the generic form: <span class="arithmatex">
# \(TeX\)</span> / <div class="arithmatex">\[TeX\]</div>. Both become
# pandoc's own math spans, which webextract and pandoc write as $TeX$ and a
# $$ block (ruling 8); left alone, the first lost its TeX entirely (script
# dropped, preview hidden) and the second printed doubled backslashes.
_DELIMS = ((r"\(", r"\)"), (r"\[", r"\]"), ("$$", "$$"), ("$", "$"))
for m in s.select("span.arithmatex, div.arithmatex"):
    if m.parent is None:
        continue
    sc = m.find("script", type=re.compile(r"math/tex"))
    if sc is not None:
        tex = sc.get_text()
        display = "mode=display" in (sc.get("type") or "") or m.name == "div"
    else:
        tex = m.get_text().strip()
        display = m.name == "div" or tex.startswith((r"\[", "$$"))
        for a, b in _DELIMS:
            if tex.startswith(a) and tex.endswith(b) and len(tex) >= len(a) + len(b):
                tex = tex[len(a):len(tex) - len(b)]
                break
    tex = tex.strip()
    sp = s.new_tag("span")
    sp["class"] = ["math", "display" if display else "inline"]
    sp.string = (r"\[" + tex + r"\]") if display else (r"\(" + tex + r"\)")
    if m.name == "div":
        p = s.new_tag("p")
        p.append(sp)
        m.replace_with(p)
    else:
        m.replace_with(sp)

# ── image comparison sliders (juxtapose.js: binja) ────────────────────────
# the two images carry their captions as data-label, shown on the slider,
# and no alt text
for img in s.select("div.juxtapose img[data-label]"):
    if not (img.get("alt") or "").strip():
        img["alt"] = img["data-label"]

# ── emoji images ──────────────────────────────────────────────────────────
for img in s.select("img.twemoji, img.emojione, img.gemoji"):
    img.replace_with(P.NavigableString(img.get("alt") or ""))

# ── code annotations ──────────────────────────────────────────────────────
# An annotated listing (div.annotate) carries its annotations as an <ol>
# INSIDE the listing's box, after the <pre> (sphinx-immaterial: styx). The
# site shows them as numbered pop-ups on the "(1)" markers in the code; they
# are text, and a rule that replaces the box by its <pre> (here, or the
# sphinx opt's highlight-LANG rule) would drop them. They go after the box.
for ann in s.select("div.annotate"):
    pre = ann.find("pre")
    if pre is None:
        continue
    # the chain of listing wrappers, innermost first: div.annotate, then any
    # div.highlight-LANG / language-X around it
    chain = [ann]
    while chain[-1].parent is not None and chain[-1].parent.name == "div" and any(
            c.startswith(("highlight", "language-")) for c in P.cls(chain[-1].parent)):
        chain.append(chain[-1].parent)
    outer = chain[-1]
    moved = []
    for level in chain:
        for k in list(level.children):
            if getattr(k, "name", None) not in ("ol", "ul", "p", "div", "dl", "blockquote"):
                continue
            if k is pre or k in chain or pre in k.descendants:
                continue
            moved.append(k.extract())
    after = outer
    for k in moved:
        after.insert_after(k)
        after = k

# ── listings ──────────────────────────────────────────────────────────────
for box in s.select("div.highlight, div.codehilite, table.highlighttable"):
    if box.parent is None:
        continue
    if box.name == "table" and box.find_parent(["div"], class_=["highlight", "codehilite"]):
        continue
    # Sphinx (sphinx-immaterial: styx) nests the same div.highlight in a
    # div.highlight-LANG that the sphinx opt reads; leave those to it.
    par = box.parent
    if any(c.startswith("highlight-") for c in P.cls(par)):
        continue
    pre = box.select_one("td.code pre") or next(
        (p for p in box.find_all("pre") if p.find_parent(class_="linenos") is None
         and p.find_parent(class_="linenodiv") is None), None)
    if pre is None:
        continue
    title = box.select_one("span.filename, th.filename")
    title = P.text_of(title) if title is not None else ""
    lang = P.lang_of(box, pre, pre.find("code"), prefixes=("language-", "lang-"))
    if lang in ("text", "plaintext", "none") and False:
        lang = ""
    for a in pre.select("a[id^=__codelineno], span.linenos, span.lineno"):
        a.decompose()
    new = P.code(s, pre.get_text(), lang, node=pre.find("code") or pre)
    if title:
        box.insert_before(P.label(s, title))
    box.replace_with(new)

# ── content tabs ──────────────────────────────────────────────────────────
for box in reversed(s.select("div.tabbed-set")):
    labels = box.find("div", class_="tabbed-labels", recursive=False)
    content = box.find("div", class_="tabbed-content", recursive=False)
    pairs = []
    if labels is not None and content is not None:
        names = [P.text_of(l) for l in labels.find_all("label")]
        panels = content.find_all("div", class_="tabbed-block", recursive=False)
        for i, panel in enumerate(panels):
            pairs.append((names[i] if i < len(names) else "", panel))
    else:   # older pymdownx: input, label, div.tabbed-content, repeated
        name = ""
        for k in box.find_all(["label", "div"], recursive=False):
            if k.name == "label":
                name = P.text_of(k)
            elif "tabbed-content" in P.cls(k):
                pairs.append((name, k))
                name = ""
    if pairs:
        P.tabs(s, pairs, box)

# ── collapsible admonitions ───────────────────────────────────────────────
for d in reversed(s.find_all("details")):
    kinds = [c for c in P.cls(d) if c not in ("admonition", "annotate", "inline", "end")]
    if not kinds:
        continue
    sm = d.find("summary", recursive=False)
    title = P.text_of(sm) if sm is not None else ""
    if sm is not None:
        sm.decompose()
    d.name = "div"
    keep = {"id": d["id"]} if d.get("id") else {}
    d.attrs = dict(keep, **{"class": ["admonition"] + kinds})
    if title:
        p = s.new_tag("p")
        p["class"] = "admonition-title"
        p.string = title
        d.insert(0, p)
P.unwrap_details(s)

# ── task lists (pymdownx.tasklist, sphinx-immaterial) ─────────────────────
# <li class="task-list-item"><label class="task-list-control"><input
# type="checkbox" checked><span class="task-list-indicator"></span></label>
# <p>text</p></li>: the box is inside a label and the text in a paragraph
# of its own, so pandoc printed a lone "☒" line above the text. Rebuilt as
# <li><input type=checkbox>text, which pandoc writes as "- [x] text".
for li in s.select("li.task-list-item"):
    box = li.find("input", type="checkbox")
    if box is None:
        continue
    on = box.has_attr("checked")
    (box.find_parent("label", class_="task-list-control") or box).decompose()
    first = next((k for k in li.children if getattr(k, "name", None)
                  or str(k).strip()), None)
    if getattr(first, "name", None) == "p" and len(
            [k for k in li.children if getattr(k, "name", None) in ("p", "pre", "blockquote", "div")]) == 1:
        first.unwrap()
    while li.contents and getattr(li.contents[0], "name", None) is None \
            and not str(li.contents[0]).strip():
        li.contents[0].extract()
    if li.contents and getattr(li.contents[0], "name", None) is None:
        li.contents[0].replace_with(P.NavigableString(str(li.contents[0]).lstrip()))
    inp = s.new_tag("input", type="checkbox")
    if on:
        inp["checked"] = ""
    li.insert(0, inp)

# ── embedded players ──────────────────────────────────────────────────────
P.iframes(s)

P.write(s)
