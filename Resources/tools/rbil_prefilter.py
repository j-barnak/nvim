#!/usr/bin/env python3
"""Pre-process a page of Ralf Brown's Interrupt List as published on
ctyme.com (https://www.ctyme.com/intr/) before webextract/pandoc.

    rbil_prefilter.py <page-url> [value]  < page.htm  > page.html

Run by docsbuild.convert for the `rbil` content opt. The pages are 1990s HTML
with no article element (the recipe's selector is `body`) and no end tags:

  chrome    a navigation table (Prev / Next / Interrups / Categories /
            Contents) above and below the text, a ruler image (rbline.gif)
            after each, and - after the comment "Bottom Link Start" - the
            host's link bar, a PayPal form and three advertisements. All of it
            goes; nothing before that comment other than the two tables and
            the rulers is removed.
  listings  <PRE> holds the register lists and the tables, with markup a <pre>
            cannot hold in markdown: <p> for a paragraph break, <br>, <b> on
            the "Return:" labels, links to tables ("(see #00234)") and the
            tables' own <a name=tableN> anchors. Each <PRE> becomes fenced
            code: <p> is a blank line, <br> a line break, the bold is dropped
            (a fence has none). A table that carries an anchor starts a fence
            of its own, so the anchor is recorded on that table and not on
            the first line of a listing holding fourteen of them. The links a
            fence cannot carry are repeated in a line under it.
  repairs   an end tag cut short ("</" and a line break) inside a link is
            the link's </a>; a link start tag cut off before its ">" keeps
            its entry address with the page name as text, or goes when the
            address itself is cut ("http:/"); a link left open into a
            following block (its text cut short) ends before that block
  anchors   written <a name=table2930>, linked as "#Table2930" (the pages
            have no doctype, and a browser in quirks mode matches the name
            without regard to case); the id is written the way the links
            spell it.
  links     entry links are written http://www.ctyme.com/intr/rb-NNNN.htm,
            category and interrupt links are relative; the set is indexed
            under https://www.ctyme.com/intr/. Every link into /intr/ is
            written with that one address, so that a link reaches the stored
            page whichever way the page spelled it.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import html
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup

SITE = "https://www.ctyme.com/intr/"
_SAME = re.compile(r"^https?://(?:www\.)?ctyme\.com/intr/", re.I)


def canonical(href, page_url):
    href = href.strip()
    if not href or href.startswith(("#", "mailto:", "javascript:")):
        return href
    full = urljoin(page_url or SITE, href)
    return _SAME.sub(SITE, full)


def table_id(name):
    m = re.fullmatch(r"table(\d+)", name, re.I)
    return "Table" + m.group(1) if m else name


# A tag starts with a letter, "/" or "!"; the listings also hold bare "<"
# ("code <255" ... "code >= 255"), which a browser shows as text.
_TAG = re.compile(r"</?[A-Za-z!][^>]*>")
_A = re.compile(r"<a\b([^>]*)>(.*?)</a\s*>", re.I | re.S)
_ATTR = re.compile(r"""\b(href|name|id)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)


def attrs(text):
    out = {}
    for m in _ATTR.finditer(text):
        out[m.group(1).lower()] = m.group(2) or m.group(3) or m.group(4) or ""
    return out


def chunk_text(chunk, page_url, links, names):
    """One <p>-delimited piece of a <PRE> as plain text."""
    def anchor(m):
        a = attrs(m.group(1))
        text = html.unescape(_TAG.sub("", m.group(2)))
        if a.get("name") or a.get("id"):
            names.append(table_id(a.get("name") or a.get("id")))
        if a.get("href") and text.strip():
            links.append((" ".join(text.split()), canonical(html.unescape(a["href"]), page_url)))
        return m.group(2)
    chunk = _A.sub(anchor, chunk)
    # <br> ends a line; the newline the source has after it is the same break
    chunk = re.sub(r"<br\s*/?>[ \t]*\n?", "\n", chunk, flags=re.I)
    chunk = _TAG.sub("", chunk)
    text = html.unescape(chunk).replace("\r", "")
    lines = [l.rstrip() for l in text.split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def listing(body, page_url):
    """The HTML that replaces one <PRE>...</PRE>."""
    fences = []          # [text, [names], [links]]
    for chunk in re.split(r"<p\b[^>]*>", body, flags=re.I):
        links, names = [], []
        text = chunk_text(chunk, page_url, links, names)
        if not text and not names:
            continue
        if names or not fences:
            fences.append([text, names, links])
        else:
            cur = fences[-1]
            cur[0] = (cur[0] + "\n\n" + text) if cur[0] else text
            cur[2].extend(links)
    out = []
    for text, names, links in fences:
        for extra in names[1:]:
            out.append('<span id="%s"></span>' % html.escape(extra, quote=True))
        if text:
            out.append("<pre%s><code>%s\n</code></pre>" % (
                ' id="%s"' % html.escape(names[0], quote=True) if names else "",
                html.escape(text, quote=False)))
        elif names:
            out.append('<span id="%s"></span>' % html.escape(names[0], quote=True))
        seen, items = set(), []
        for label, href in links:
            if (label, href) in seen:
                continue
            seen.add((label, href))
            items.append('<a href="%s">%s</a>' % (html.escape(href, quote=True),
                                                  html.escape(label, quote=False)))
        if items:
            out.append("<p>" + " - ".join(items) + "</p>")
    return "\n" + "\n".join(out) + "\n"


def close_truncated_links(src):
    """rb-0542: '<a href=rb-0541.htm>AX=D004h"S3VBE"</' and a line break - an
    end tag cut short. A browser reads "</" + newline as a bogus comment up to
    the next ">" (eating the "<p>") and leaves the link open, so the Category
    trail after it becomes link text. The author meant </a>."""
    def fix(m):
        before = src[:m.start()]
        if before.lower().rfind("<a ") > before.lower().rfind("</a"):
            return "</a>"
        return m.group(0)
    src = re.sub(r"</(?=\s)", fix, src)

    # '- <a href=http://www.ctyme.com/intr/rb-3574.htm' + CRLF + '<p>': a start
    # tag cut off before its ">" and its text (rb-0608, rb-3571, rb-8548). A
    # browser takes the next tag's name as an attribute and the following
    # "See Also:" / "Category:" label as the link text. The label is not the
    # link's; a complete entry address keeps its reference with the page name
    # as the text, a cut address ("http:/") is nothing.
    def cut_tag(m):
        href = attrs(m.group(2)).get("href", "")
        page = re.search(r"/intr/(rb-\d+\w*\.htm)$", href, re.I)
        if page:
            return '%s<a href="%s">%s</a>' % (m.group(1), href, page.group(1))
        return ""
    src = re.sub(r"(\s*-\s*)?<a\b([^<>]*)(?=<)", cut_tag, src, flags=re.I)

    # '<a href=..rb-0934.htm>AH=1' + CRLF + '<PRE>' (rb-0874): the link text is
    # cut short and the link never closed; a browser carries it on into the
    # listing that follows. It ends where its line does, before the block.
    out, pos = [], 0
    for m in re.finditer(r"<a\b[^>]*>", src, re.I):
        if m.start() < pos:
            continue
        close = re.compile(r"</a\s*>|<a\b", re.I).search(src, m.end())
        block = re.compile(r"<(?:pre|p|table|h[1-6]|hr|center|div)\b", re.I).search(src, m.end())
        if block and (close is None or block.start() < close.start()):
            text = src[m.end():block.start()]
            out.append(src[pos:m.end()] + text.rstrip() + "</a>" + text[len(text.rstrip()):])
            pos = block.start()
    out.append(src[pos:])
    return "".join(out)


def main():
    page_url = sys.argv[1] if len(sys.argv) > 1 else ""
    src = sys.stdin.read()
    # Everything from the host's footer on. The comment is on every page; a
    # page without it is left whole (nothing is removed on a guess).
    cut = re.search(r"<!--\s*Bottom Link Start\s*-->", src, re.I)
    if cut:
        tail = "\n</body></html>\n" if re.search(r"<body\b", src[:cut.start()], re.I) else ""
        src = src[:cut.start()] + tail
    src = close_truncated_links(src)
    src = re.sub(r"<pre\b[^>]*>(.*?)</pre\s*>",
                 lambda m: listing(m.group(1), page_url), src, flags=re.I | re.S)
    soup = BeautifulSoup(src, "lxml")
    root = soup.body or soup
    for table in root.find_all("table"):
        hrefs = [a.get("href", "") for a in table.find_all("a")]
        if any(re.search(r"/intr/(alpha|cat|int)\.htm$", h) for h in hrefs) and \
                not table.find("pre"):
            table.decompose()
    for img in root.select('img[src*="rbline"]'):
        img.decompose()
    for a in root.find_all("a", href=True):
        a["href"] = canonical(a["href"], page_url)
    # <h3><font color=...>title</font></h3>
    for font in root.find_all("font"):
        font.unwrap()
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
