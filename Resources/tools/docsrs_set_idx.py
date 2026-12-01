#!/usr/bin/env python3
"""Write the index of a frozen docs.rs API set: Resources/docs/<set>/index.tsv,
rows crate<TAB>title<TAB>url (the shape frozen_nested_provider reads: the
crate is the category), enumerated from each crate's all.html at one version.

    docsrs_set_idx.py SET VERSION CRATE [CRATE ...]
    e.g. docsrs_set_idx.py libafl-api 0.16.1 libafl libafl_bolts ...

Per crate: the crate root, all.html, every module page (derived from the item
paths; rustdoc's all.html lists no modules), then every item, sorted by path.
A title is what the page's h1 becomes after rustdoc_prefilter.py
("Struct libafl::state::StdState"), so docsbuild's `symbols=rustdoc` source
reads the item and its kind from it. Then build the pages with
`docsbuild.py --delay 0.5 set SET` and `docsbuild.py symbols SET`.
all.html is fetched through docsbuild's HTML cache (one request per crate).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

KIND = dict(struct="Struct", enum="Enum", trait="Trait", fn="Function", macro="Macro",
            type="Type Alias", constant="Constant", union="Union", derive="Derive Macro",
            attr="Attribute Macro", static="Static", traitalias="Trait Alias")


def rows_for(crate, version, refresh=False):
    base = "https://docs.rs/%s/%s/%s/" % (crate, version, crate)
    html = d.decode(d.fetch(base + "all.html", refresh=refresh, delay=1.0)[0])
    hrefs = sorted(set(re.findall(
        r'href="((?:[a-z0-9_]+/)*(?:%s)\.[A-Za-z0-9_]+\.html)"' % "|".join(KIND), html)))
    mods, items = set(), []
    for h in hrefs:
        parts = h.split("/")
        for i in range(1, len(parts)):
            mods.add("/".join(parts[:i]))
        k, _, n = parts[-1][:-5].partition(".")
        path = "::".join([crate] + parts[:-1] + [n])
        items.append(("%s %s%s" % (KIND[k], path, "!" if k == "macro" else ""), base + h))
    rows = [(crate, "Crate %s" % crate, base + "index.html"),
            (crate, "List of all items in %s" % crate, base + "all.html")]
    for m in sorted(mods):
        rows.append((crate, "Module %s" % "::".join([crate] + m.split("/")), base + m + "/index.html"))
    items.sort(key=lambda t: (t[0].split(" ")[-1].lower(), t[0]))
    return rows + [(crate,) + t for t in items]


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    name, version, crates = argv[0], argv[1], argv[2:]
    rows = []
    for c in crates:
        rows += rows_for(c, version)
    out = os.path.join(d.DOCS, name)
    os.makedirs(out, exist_ok=True)
    d.write_atomic(os.path.join(out, "index.tsv"), "".join("\t".join(r) + "\n" for r in rows))
    print("%s: %d rows (%s)" % (name, len(rows), ", ".join(crates)))


if __name__ == "__main__":
    main(sys.argv[1:])
