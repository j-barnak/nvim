#!/usr/bin/env python3
"""Prefilter for the `sqlite` opt (selector `body`): a page of sqlite.org's
documentation, written by its own Tcl generator as flat <body> content.

  chrome     the masthead (the div.nosearch holding the logo, the menus and
             the search form) and the scripts; the "Table Of Contents"
             <details> of the fancy pages (ruling 5); the hide/show buttons
             of the syntax diagrams and the diagrams themselves (inline
             Pikchr SVG: pictures of the grammar whose bold label, linking
             the syntax page, stays); c3ref's "SQLite C Interface" link back
             to the API index above every page's title.
  title      div.fancy_title (the SQL-language and long-form pages) and the
             first <h2> of a c3ref page become the page's <h1>; on a fancy
             page the article's own numbered <h1>s then sit under it at h2,
             and so on down.
  listings   sqlite.org puts every listing in <blockquote><pre>: the quote
             goes (a listing is not a quotation) and the <pre> is fenced, as
             C on a C-interface page (c3ref/*, the prototype groups) and as
             sql when it opens with an SQL statement keyword; otherwise bare.

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import re

import prefilter_common as P

s = P.read()
url = P.url()
body = s.body or s

for t in s.find_all(["script", "style", "noscript"]):
    t.decompose()
for d in s.select("div.nosearch"):
    if d.select_one("img.logo, div.mainmenu, form"):
        d.decompose()
P.drop(s, "details.fancy_toc, div.imgcontainer, button")

title = s.select_one("div.fancy_title")
if title is not None:
    # the article's own h1..h5 move one level down under the page title
    for h in reversed(body.find_all(["h1", "h2", "h3", "h4", "h5"])):
        h.name = "h%d" % (int(h.name[1]) + 1)
    h1 = s.new_tag("h1")
    h1.string = " ".join(title.get_text().split())
    title.replace_with(h1)
elif "/c3ref/" in url:
    for a in body.find_all("a", href=True):
        h = a.find("h2")
        if h is not None and h.get_text(strip=True) == "SQLite C Interface":
            a.decompose()
            break
    first = body.find("h2")
    if first is not None and body.find("h1") is None:
        first.name = "h1"

# The SQL function reference pages (lang_corefunc, lang_aggfunc,
# lang_mathfunc, lang_datefunc, ...) list each function as a <dt><p><b>
# substr(X,Y,Z)<br>substr(X,Y)</b></p></dt> after an <a name> anchor: those
# are signatures (ruling 12), so each form becomes a heading holding it as
# one code span, one level below the section it is in, the anchor's id on
# the first; the <dd> body follows. The few hint boxes that are a bare
# <blockquote> of calls separated by <br> are listings (sql).
if re.search(r"/lang_\w*func\.html", url):
    for dl in body.find_all("dl"):
        dts = dl.find_all("dt", recursive=False)
        if not dts or not all(dt.find("b") is not None and "(" in dt.get_text() for dt in dts):
            continue
        prev = dl.find_previous(["h1", "h2", "h3", "h4", "h5"])
        level = min(6, int(prev.name[1]) + 1) if prev is not None else 3
        out = []
        pending_ids = []
        for k in list(dl.children):
            nm = getattr(k, "name", None)
            if nm == "a" and k.get("name"):
                pending_ids.append(k["name"])
            elif nm == "dt":
                parts, cur = [], ""
                for t in k.find("b").descendants:
                    if getattr(t, "name", None) == "br":
                        parts.append(cur); cur = ""
                    elif isinstance(t, str):
                        cur += str(t)
                parts.append(cur)
                for j, p in enumerate(x for x in (" ".join(q.split()) for q in parts) if x):
                    h = s.new_tag("h%d" % level)
                    c = s.new_tag("code"); c.string = p
                    h.append(c)
                    if j == 0 and pending_ids:
                        h["id"] = pending_ids[0]
                        for extra in pending_ids[1:]:
                            out.append(s.new_tag("span", id=extra))
                    out.append(h)
                pending_ids = []
            elif nm == "dd":
                out.extend(list(k.children))
        for n in out:
            dl.insert_before(n.extract() if getattr(n, "parent", None) is not None else n)
        dl.decompose()
    for q in body.find_all("blockquote"):
        if q.find(["p", "pre", "div", "table", "ul", "ol"]) is None and q.find("br") is not None:
            lines = [" ".join(x.split()) for x in q.get_text("\n").split("\n")]
            q.replace_with(P.code(s, "\n".join(l for l in lines if l), "sql"))

SQL = re.compile(r"\s*(SELECT|CREATE|INSERT|UPDATE|DELETE|WITH|PRAGMA|ALTER|DROP|BEGIN|"
                 r"COMMIT|ROLLBACK|EXPLAIN|REPLACE|ATTACH|DETACH|VACUUM|ANALYZE|REINDEX|"
                 r"SAVEPOINT|RELEASE|VALUES)\b", re.I)
for pre in body.find_all("pre"):
    if pre.find_parent("pre") is not None or pre.select_one("code[class^=language-]") is not None:
        continue
    text = pre.get_text()
    lang = "c" if "/c3ref/" in url else ("sql" if SQL.match(text) else "")
    new = P.code(s, text, lang, ident=pre.get("id"))
    q = pre.parent
    pre.replace_with(new)
    if q is not None and q.name == "blockquote" and \
            all(getattr(k, "name", None) is None and not str(k).strip() or k is new for k in q.contents):
        q.unwrap()

P.write(s)
