#!/usr/bin/env python3
"""Prefilter for the `sam4k` content opt (sam4k.com posts, see sam4k_build.py).

    python3 sam4k_prefilter.py <page-url> <value>  < page.html  > page.html

docsbuild.convert runs it before `webextract.py content` whenever the content
opts name `sam4k`.  It rewrites the site's markup into plain HTML that
webextract + pandoc already convert correctly, and keeps the element the
recipe's selector matches (`section.post-content` for the Ghost theme the
posts were written in, `div.single-header` for the current Hugo theme).

The posts are read from their Ghost-era HTML (Wayback Machine `id_` capture)
because the site's move to Hugo flattened the markup: every `<sup>` was lost
("2<sup>64</sup> bytes" now reads "264 bytes" on the live site), every
`<figcaption>` became a bare paragraph and every listing's language class went
to chroma's guess.  The live page is only used for the series index, which was
a wall of bookmark cards under Ghost and is a plain list under Hugo.

What it does:
  title        the post's <h1> sits outside the selected element: it is moved
               to the top of it.
  chrome       (ruling 14) breadcrumbs, date, tag links, the feature banner,
               share bar; (ruling 5) the post's own "Contents" list.
  sup          a footnote marker "[1]" (or a bare digit after a word) is
               written the way the site prints it, "[1]", keeping its link; any
               other superscript is an exponent or a suffix and becomes "^x"
               ("2^64", "2^order").
  code > a     a link inside a code span would print as literal markdown:
               the link is hoisted outside (<a><code>x</code></a>).
  figures      an image card becomes the image plus its caption in italics on
               the next paragraph; a code card becomes the listing followed by
               its caption in italics.
  callouts     kg-callout-card -> blockquote in the NOTE callout convention.
  languages    a listing without a language class gets one from its text
               (mdrepo_build._sniff_lang: C, gdb, console, or none for a
               hand-drawn diagram); language-C -> language-c.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys

from bs4 import BeautifulSoup, NavigableString

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mdrepo_build import _sniff_lang  # noqa: E402

FN = re.compile(r"^(?:\[\d+\])+$")
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def prev_char(node):
    p = node.previous_sibling
    while p is not None:
        t = p if isinstance(p, NavigableString) else p.get_text()
        if t:
            return str(t)[-1]
        p = p.previous_sibling
    return ""


def sups(soup, root):
    for s in root.find_all("sup"):
        t = s.get_text().strip()
        if FN.match(t):
            s.unwrap()
        elif t.isdigit() and not prev_char(s).isdigit():
            # a bare footnote number after a word ("address<sup>1</sup>")
            s.string = "[" + t + "]"
            s.unwrap()
        else:
            s.insert(0, NavigableString("^"))
            s.unwrap()


def code_links(soup, root):
    for a in root.select("code > a"):
        code = a.parent
        if code.name != "code" or code.find_parent("pre"):
            continue
        kids = [k for k in code.contents if not (isinstance(k, NavigableString) and not k.strip())]
        if len(kids) != 1:
            # mixed content: every text run gets its own code span
            new = []
            for k in list(code.contents):
                k.extract()
                if isinstance(k, NavigableString):
                    if k.strip():
                        c = soup.new_tag("code")
                        c.string = str(k)
                        new.append(c)
                elif k.name == "a":
                    c = soup.new_tag("code")
                    c.string = k.get_text()
                    k.clear()
                    k.append(c)
                    new.append(k)
                else:
                    new.append(k)
            for n in reversed(new):
                code.insert_after(n)
            code.decompose()
            continue
        a.extract()
        code.clear()
        code.string = a.get_text()
        a.clear()
        code.replace_with(a)
        a.append(code)


def caption_p(soup, cap):
    p = soup.new_tag("p")
    em = soup.new_tag("em")
    for k in list(cap.contents):
        em.append(k.extract())
    p.append(em)
    return p


def figures(soup, root):
    for fig in root.find_all("figure"):
        cap = fig.find("figcaption")
        capp = None
        if cap is not None:
            if cap.get_text(strip=True):
                capp = caption_p(soup, cap)
            cap.decompose()
        out = []
        pre = fig.find("pre")
        if pre is not None:
            out.append(pre.extract())
        else:
            for img in fig.find_all("img"):
                p = soup.new_tag("p")
                for a in ("srcset", "sizes", "loading", "width", "height", "class"):
                    if img.has_attr(a):
                        del img[a]
                p.append(img.extract())
                out.append(p)
        if capp is not None:
            out.append(capp)
        if not out:
            continue
        for n in reversed(out):
            fig.insert_after(n)
        fig.decompose()


def callouts(soup, root):
    for c in root.select("div.kg-callout-card"):
        for e in c.select("div.kg-callout-emoji"):
            e.decompose()
        bq = soup.new_tag("blockquote")
        head = soup.new_tag("p")
        head.string = "NOTE"
        bq.append(head)
        for t in c.select("div.kg-callout-text"):
            p = soup.new_tag("p")
            for k in list(t.contents):
                p.append(k.extract())
            bq.append(p)
        c.replace_with(bq)


def languages(soup, root):
    for pre in root.find_all("pre"):
        code = pre.find("code")
        if code is None:
            code = soup.new_tag("code")
            for k in list(pre.contents):
                code.append(k.extract())
            pre.append(code)
        lang = ""
        for cls in code.get("class", []):
            if cls.startswith("language-"):
                lang = cls[9:].lower()
        text = code.get_text()
        if lang in ("", "fallback", "gdscript3"):
            lang = _sniff_lang("", text)
        elif lang in ("sh", "bash", "shell", "console"):
            lang = "console" if re.match(r"\s*(\$|>|\[[^\]]+\]\$|\w+@\S+[#$])\s", text) else "sh"
        # a unified-diff excerpt ("+#ifdef ..." lines): the + column is the point
        body = [ln for ln in text.split("\n") if ln.strip()]
        if lang == "c" and body and sum(1 for ln in body if ln[0] in "+-") >= 2 \
                and all(ln[0] in "+- \t" for ln in body):
            lang = "diff"
        if lang:
            code["class"] = ["language-" + lang]
        elif code.has_attr("class"):
            del code["class"]
        if pre.has_attr("class"):
            del pre["class"]


def main():
    html = CTRL.sub("", sys.stdin.read())
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one("section.post-content")
    if root is not None:                        # Ghost
        h1 = soup.select_one("h1.post-title") or soup.find("h1")
        if h1 is not None:
            new = soup.new_tag("h1")
            new.string = h1.get_text(" ", strip=True)
            root.insert(0, new)
    else:                                       # Hugo
        root = soup.select_one("div.single-header")
        if root is None:
            sys.stdout.write(html)
            return
        # the header div closes before the body: pull the body in
        body = root.find_next_sibling("section")
        if body is not None:
            root.append(body.extract())
        for sel in ("ol.breadcrumbs", "time", "div.term-container", "img.feature-banner"):
            for e in root.select(sel):
                e.decompose()
    # ruling 5: the post's own table of contents
    for h in root.find_all(["h2", "h3"]):
        if h.get("id") == "contents" or h.get_text(strip=True).lower() == "contents":
            nxt = h.find_next_sibling()
            if nxt is not None and nxt.name in ("ul", "ol"):
                nxt.decompose()
                h.decompose()
    sups(soup, root)
    code_links(soup, root)
    figures(soup, root)
    callouts(soup, root)
    languages(soup, root)
    for p in root.find_all(["p", "h2", "h3", "h4", "h5", "h6"]):
        if not p.get_text(strip=True) and not p.find(["img", "iframe", "video"]):
            p.decompose()
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
