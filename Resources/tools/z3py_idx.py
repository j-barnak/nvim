#!/usr/bin/env python3
"""Index and symbol index of the frozen `z3py-api` set: the Z3 Python API
reference (z3prover.github.io/api/html/, Doxygen over z3py.py): the z3py
namespace page (every module-level function: And, Solver, BitVec, ...) and
every class page it lists (Solver, ExprRef, BitVecRef, ...).

    z3py_idx.py index
        Resources/docs/z3py-api/index.tsv, category<TAB>title<TAB>url:
        "Module" (namespacez3py.html) and "Classes" (one row per class,
        "Solver — Solver API provides methods for implementing the main SMT
        2.0 commands", sorted by name). Then `docsbuild.py --delay 1 set
        z3py-api` (recipe `div.contents  doxygen=python,anc,abs`).

    z3py_idx.py symbols
        Resources/docs/z3py-api/symbols.tsv: every documented member, from
        the built pages' member headings ("### `check(self, *assumptions)`"):
        a module function by its name (And; kind z3py:function), a class by
        its name (Solver; kind z3py:class, line 1) and a method or attribute
        as Class.name (Solver.check; kind z3py:method / z3py:attribute), at
        the heading's line.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "z3py-api"
BASE = "https://z3prover.github.io/api/html/"
NS = BASE + "namespacez3py.html"


def index_cmd():
    from bs4 import BeautifulSoup
    s = BeautifulSoup(d.decode(d.fetch(NS, delay=1.0)[0]), "lxml")
    rows = [("Module", "z3py — module functions", NS)]
    classes, seen = [], set()
    for a in s.select("table.memberdecls td.memItemRight a.el[href]"):
        href = urllib.parse.urljoin(NS, a["href"]).partition("#")[0]
        if not re.search(r"/classz3py_1_1[^/]+\.html$", href) or href in seen:
            continue
        seen.add(href)
        name = " ".join(a.get_text().split())
        tr = a.find_parent("tr")
        desc = ""
        nxt = tr.find_next_sibling("tr") if tr is not None else None
        if nxt is not None and "memdesc" in " ".join(nxt.get("class") or []):
            desc = " ".join(nxt.get_text(" ", strip=True).split())
        classes.append((name, name + (" — " + desc if desc else ""), href))
    rows += [("Classes", t, u) for _n, t, u in sorted(classes, key=lambda c: c[0].lower())]
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"),
                   "".join("%s\t%s\t%s\n" % (c, t.replace("\t", " "), u) for c, t, u in rows))
    print("%s: %d pages" % (SET, len(rows)))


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
        cls = None if cat == "Module" else title.split(" — ")[0].strip()
        if cls:
            out.append((cls, "z3py:class", url, 1))
        for i, line in enumerate(t.split("\n"), 1):
            m = re.match(r"#{2,6} `([A-Za-z_]\w*)(\(.*)?`", line)
            if not m:
                continue
            nm = m.group(1)
            if cls:
                full = cls + "." + nm
                kind = "z3py:method" if m.group(2) else "z3py:attribute"
            else:
                full, kind = nm, ("z3py:function" if m.group(2) else "z3py:variable")
            if (full, url) in seen:
                continue
            seen.add((full, url))
            out.append((full, kind, url, i))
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
