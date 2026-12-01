#!/usr/bin/env python3
"""Index and symbol index of the frozen `sfml-docs` set: the SFML API
reference of the newest release as sfml-dev.org publishes it
(www.sfml-dev.org/documentation/<version>/, Doxygen inside an mkdocs-material
shell; the same pages as the release's SFML-<version>-doc.zip).

    sfml_docs_idx.py index [VERSION]       (default: the newest, 3.1.0)
        Resources/docs/sfml-docs/index.tsv, category<TAB>title<TAB>url:
        "Modules" (topics.html: System, Window, Graphics, Audio, Network),
        then "Classes" (annotated.html: every namespace, class and struct,
        titled by its full name and brief, "sf::Texture — Image living on
        the graphics card ...", in the list's own nested order). Then
        `docsbuild.py --delay 1 set sfml-docs` (recipe
        `div#doc-content > div.contents  doxygen=cpp,anc,abs`).

    sfml_docs_idx.py symbols
        Resources/docs/sfml-docs/symbols.tsv: every class / struct /
        namespace (sf::Texture; kind sfml:class, line 1) and every member
        heading of the built pages ("### `sf::Texture::loadFromFile(...)`"
        -> sf::Texture::loadFromFile; kind sfml:member), at its line.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "sfml-docs"
NEWEST = "3.1.0"


def soup(url):
    from bs4 import BeautifulSoup
    return BeautifulSoup(d.decode(d.fetch(url, delay=1.0)[0]), "lxml")


def directory(url):
    """[(full name, brief, page url)] of a Doxygen directory table, the
    names qualified by their parent rows (row_0_ -> row_0_3_)."""
    s = soup(url)
    names, out = {}, []
    for tr in s.select("table.directory tr[id^=row_]"):
        a = tr.select_one("a.el[href]")
        if a is None:
            continue
        rid = tr["id"].rstrip("_")
        parent = rid.rsplit("_", 1)[0]
        name = " ".join(a.get_text().split())
        full = (names[parent] + "::" + name) if parent in names else name
        names[rid] = full
        desc = tr.select_one("td.desc")
        out.append((full, " ".join(desc.get_text(" ", strip=True).split()) if desc else "",
                    urllib.parse.urljoin(url, a["href"]).partition("#")[0]))
    return out


def index_cmd(version):
    base = "https://www.sfml-dev.org/documentation/%s/" % version
    rows, seen = [], set()
    for name, desc, url in directory(base + "topics.html"):
        if url not in seen:
            seen.add(url)
            rows.append(("Modules", name + (" — " + desc if desc else ""), url))
    for name, desc, url in directory(base + "annotated.html"):
        if url not in seen:
            seen.add(url)
            rows.append(("Classes", name + (" — " + desc if desc else ""), url))
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"),
                   "".join("%s\t%s\t%s\n" % (c, t.replace("\t", " "), u) for c, t, u in rows))
    print("%s %s: %d pages" % (SET, version, len(rows)))


def symbols_cmd():
    out, seen = [], set()
    for l in (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines():
        c = l.split("\t")
        if len(c) != 3:
            continue
        cat, title, url = c
        t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
        if t is None:
            continue
        if cat == "Classes":
            nm = title.split(" — ")[0].strip()
            out.append((nm, "sfml:class", url, 1))
            seen.add((nm, url))
        for i, line in enumerate(t.split("\n"), 1):
            m = re.match(r"#{2,6} `(?:[^`]*?[\s*&])?((?:\w+::)+~?\w+|operator\S+)\s*(?:\(|`| =|\[)", line)
            if not m:
                continue
            nm = m.group(1)
            if (nm, url) in seen:
                continue
            seen.add((nm, url))
            out.append((nm, "sfml:member", url, i))
    path = os.path.join(d.DOCS, SET, "symbols.tsv")
    if out:
        d.write_atomic(path, d.symbols_text(out))
    print("%s: %d symbols" % (SET, len(out)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "index":
        index_cmd(sys.argv[2] if len(sys.argv) > 2 else NEWEST)
    elif cmd == "symbols":
        symbols_cmd()
    else:
        sys.exit(__doc__)
