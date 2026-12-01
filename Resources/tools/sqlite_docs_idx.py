#!/usr/bin/env python3
"""Index and symbol index of the frozen `sqlite-docs` set: sqlite.org's C
interface reference (c3ref/*), its introduction (cintro.html) and the SQL
language reference (lang_*.html).

    sqlite_docs_idx.py index
        Resources/docs/sqlite-docs/index.tsv, category<TAB>title<TAB>url:
          Introduction        cintro.html, c3ref/intro.html
          C API: objects      the pages c3ref/objlist.html lists
          C API: functions    ... c3ref/funclist.html
          C API: constants    ... c3ref/constlist.html
          SQL language        the lang_*.html pages lang.html lists
        A c3ref page documents several names (open.html: sqlite3_open,
        sqlite3_open16, sqlite3_open_v2): one row, titled "the names — the
        page's heading", under the first list that names it. Then:
        `docsbuild.py --delay 1 set sqlite-docs` (recipe `body  sqlite,anc,abs`).

    sqlite_docs_idx.py symbols
        Resources/docs/sqlite-docs/symbols.tsv: every name the three c3ref
        lists give (sqlite3_open, sqlite3_stmt, SQLITE_OPEN_READONLY; kinds
        sqlite:function, sqlite:object, sqlite:constant) and every SQL
        statement / topic lang.html lists (SELECT, CREATE TABLE, ...; kind
        sql:statement), at the first line of its page that writes the name
        (a prototype or #define in a fence first), else line 1.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "sqlite-docs"
SITE = "https://sqlite.org/"
LISTS = [("C API: objects", "c3ref/objlist.html", "sqlite:object"),
         ("C API: functions", "c3ref/funclist.html", "sqlite:function"),
         ("C API: constants", "c3ref/constlist.html", "sqlite:constant")]


def soup(url):
    from bs4 import BeautifulSoup
    return BeautifulSoup(d.decode(d.fetch(url, delay=1.0)[0]), "lxml")


def list_links(rel):
    """[(name, page url, fragment)] of a c3ref list page's entries."""
    s = soup(SITE + rel)
    out = []
    for a in s.select("div.columns a[href], ul a[href]"):
        href = a["href"]
        full = urllib.parse.urljoin(SITE + rel, href)
        page, _, frag = full.partition("#")
        if not page.startswith(SITE + "c3ref/") or page.endswith("list.html"):
            continue
        out.append((" ".join(a.get_text().split()), page, frag))
    return out


def lang_links():
    s = soup(SITE + "lang.html")
    out = []
    for a in s.find_all("a", href=True):
        full = urllib.parse.urljoin(SITE + "lang.html", a["href"])
        page = full.partition("#")[0]
        if re.match(re.escape(SITE) + r"lang_[a-z_]+\.html$", page):
            out.append((" ".join(a.get_text().split()), page))
    return out


def heading(url):
    s = soup(url)
    t = s.select_one("div.fancy_title")
    if t is not None:
        return " ".join(t.get_text().split())
    for h in s.find_all("h2"):
        txt = " ".join(h.get_text().split())
        if txt and txt != "SQLite C Interface":
            return txt
    return url.rsplit("/", 1)[-1]


def index_cmd():
    rows, seen = [], set()
    for t, rel in (("C-language Interface Specification (introduction)", "cintro.html"),
                   ("C/C++ Interface For SQLite Version 3 (c3ref index)", "c3ref/intro.html")):
        rows.append(("Introduction", t, SITE + rel))
        seen.add(SITE + rel)
    for cat, rel, _k in LISTS:
        names = {}
        order = []
        for name, page, _f in list_links(rel):
            if page in seen:
                continue
            if page not in names:
                names[page] = []
                order.append(page)
            if name not in names[page]:
                names[page].append(name)
        for page in order:
            seen.add(page)
            ns = names[page]
            label = ", ".join(ns[:4]) + (", …" if len(ns) > 4 else "")
            rows.append((cat, "%s — %s" % (label, heading(page)), page))
    lang = []
    for _name, page in lang_links():
        if page not in seen:
            seen.add(page)
            lang.append(("SQL language", heading(page), page))
    rows += sorted(lang, key=lambda r: r[1].lower())
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"),
                   "".join("%s\t%s\t%s\n" % (c, t.replace("\t", " "), u) for c, t, u in rows))
    print("%s: %d pages" % (SET, len(rows)))


def lines_of(url):
    t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
    return None if t is None else re.sub(r"\\(.)", r"\1", t).split("\n")


def where(lines, name):
    pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])")
    fence, first = False, None
    for i, l in enumerate(lines, 1):
        if l.startswith("```"):
            fence = not fence
            continue
        if pat.search(l):
            if fence:
                return i
            if first is None:
                first = i
    return first


def symbols_cmd():
    pages = {u for _t, u in d.set_urls(SET)}
    out, seen = [], set()

    def add(name, kind, page):
        if page not in pages or (name, page) in seen:
            return
        lines = lines_of(page)
        if lines is None:
            return
        n = where(lines, name)
        if n is None:
            return
        seen.add((name, page))
        out.append((name, kind, page, n))

    for _cat, rel, kind in LISTS:
        for name, page, _f in list_links(rel):
            add(name, kind, page)
    for name, page in lang_links():
        add(name, "sql:statement", page)
    path = os.path.join(d.DOCS, SET, "symbols.tsv")
    if out:
        d.write_atomic(path, d.symbols_text(out))
    print("%s: %d symbols" % (SET, len(out)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "index":
        index_cmd()
    elif cmd == "symbols":
        symbols_cmd()
    else:
        sys.exit(__doc__)
