#!/usr/bin/env python3
"""Prefilter for the `dockerdocs` opt (selector `article.prose`): a page of
docs.docker.com (Hugo, the docs theme).

  title   the page's <h1> sits in header.reading-header, outside the article
          element; the article itself may hold <h1>s of its own (a CLI
          page's description markdown: "# Get attestation by referrer
          digest" on docker dhi attestation get; "daemon" on dockerd). So
          docsbuild's "prepend the index title when the page has no h1"
          never fires there, and such a page opened on its usage table. The
          header's h1 is put first in the article, as the site shows it
          (ruling 9; the article's own h1s stay, ruling 18).
  aliases the CLI reference publishes an alias (/reference/cli/docker/run/)
          as a byte copy of its command's page with <link rel=canonical>
          naming that page: the alias page becomes "# docker run" and one
          line saying what it is an alias of, so search finds the text once.
  links   a link to an alias page goes to its command's page; a #fragment
          the target page does not have is dropped (read from the fetch
          cache, no request).

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import hashlib
import os
import re
import urllib.parse

import prefilter_common as P

s = P.read()
art = s.select_one("article.prose")
h = s.select_one("header.reading-header h1") or s.select_one("header h1")
if art is not None and h is not None:
    title = " ".join(h.get_text(" ", strip=True).split())
    first = art.find(["h1", "h2", "h3", "h4", "h5", "h6", "p", "table", "ul", "ol", "pre", "div"])
    if title and not (first is not None and first.name == "h1"
                      and " ".join(first.get_text(" ", strip=True).split()) == title):
        new = s.new_tag("h1")
        new.string = title
        if h.get("id"):
            new["id"] = h["id"]
        art.insert(0, new)

# An alias page: the CLI reference publishes each alias of a command
# (/reference/cli/docker/run/ for `docker container run`) as a byte copy of
# the command's page, with <link rel=canonical> naming that page. Two copies
# made every search hit show twice; the alias keeps a page of its own (its
# index row, its symbol) that says what it is an alias of and links there.
canon = s.find("link", rel="canonical")
here = P.url().split("#")[0]
if art is not None and canon is not None and canon.get("href") and \
        canon["href"].rstrip("/") != here.rstrip("/") and "/reference/cli/" in here:
    target = canon["href"]
    title = " ".join(h.get_text(" ", strip=True).split()) if h is not None else target
    alias = " ".join(here.rstrip("/").split("/reference/cli/", 1)[1].split("/"))
    art.clear()
    h1 = s.new_tag("h1")
    h1.string = alias
    art.append(h1)
    p = s.new_tag("p")
    c = s.new_tag("code")
    c.string = alias
    p.append(c)
    p.append(" is an alias of ")
    a = s.new_tag("a", href=target)
    c2 = s.new_tag("code")
    c2.string = title
    a.append(c2)
    p.append(a)
    p.append(".")
    art.append(p)

# Links into the site, checked against the target's fetched HTML (the
# fetch cache docsbuild keeps; nothing is requested here):
#   - a link to an alias page goes to the page it is an alias of (the alias
#     page holds no text of its own any more, see above);
#   - a #fragment the target page does not have (upstream links to
#     image/build/#build-arg, secrets/#http-authentication-for-add, ids those
#     pages never had) is dropped, so the link opens the page instead of
#     pointing at nothing.
CACHE = os.environ.get("NVIM_DOCS_HTMLCACHE") or os.path.expanduser("~/.cache/nvim/docs-html")
_HTML = {}


def cached(u):
    if u not in _HTML:
        k = hashlib.sha256(u.encode()).hexdigest()
        try:
            with open(os.path.join(CACHE, k[:2], k), "rb") as fh:
                _HTML[u] = fh.read().decode("utf-8", "replace")
        except OSError:
            _HTML[u] = None
    return _HTML[u]


if art is not None:
    for a in art.find_all("a", href=True):
        href = urllib.parse.urljoin(P.url(), a["href"])
        if not href.startswith("https://docs.docker.com/"):
            continue
        page, _, frag = href.partition("#")
        html = cached(page)
        if html is None:
            continue
        m = re.search(r"<link rel=\"?canonical\"? href=\"?([^\"\s>]+)", html)
        if m and m.group(1).rstrip("/") != page.rstrip("/") and "/reference/cli/" in page:
            page = m.group(1)
            html = cached(page) or html
        if frag and not re.search(r"""\b(?:id|name)=["']?%s["'\s>]""" % re.escape(frag), html):
            frag = ""
        new = page + ("#" + frag if frag else "")
        if new != href:
            a["href"] = new
P.write(s)
