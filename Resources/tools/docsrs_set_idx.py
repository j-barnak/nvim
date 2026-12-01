#!/usr/bin/env python3
"""Write the index of a frozen docs.rs API set: Resources/docs/<set>/index.tsv,
rows crate<TAB>title<TAB>url (the shape frozen_nested_provider reads: the
crate is the category), enumerated from each crate's all.html at one version.

    docsrs_set_idx.py SET VERSION CRATE [CRATE ...]
    e.g. docsrs_set_idx.py libafl-api 0.16.1 libafl libafl_bolts ... libafl_nyx=local

CRATE=variant:TAG: the items and modules only a local variant build of the
crate documents (a feature set or target docs.rs does not build: libafl_qemu
systemmode, libafl_frida for aarch64 ...), keyed <docs.rs URL>?variant=TAG;
recipes.tsv needs the row https://docs.rs/CRATE/VERSION/*?variant=TAG with
rustdoclocal=<spec> (rustdoc_local.py), which also writes a note on each
such page naming the build. Several variants of one crate may be listed.

CRATE=lib:NAME: the crate's library has another name, the docs.rs path
segment (libafl_asan_libc=lib:afl_asan_libc).

CRATE=local: the crate's rustdoc is built on this machine (rustdoc_local.py)
because docs.rs shows none of its items (libafl_nyx: built for macOS there);
its rows keep docs.rs URLs, and the set's recipe needs a row for that crate's
prefix with `rustdoclocal=CRATE@VERSION` so the pages are read from the build.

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


def rows_for(crate, version, refresh=False, local=False, setname=None, lib=None):
    lib = lib or crate
    base = "https://docs.rs/%s/%s/%s/" % (crate, version, lib)
    if local:
        # rustdoc built here (rustdoc_local.py; the recipe's rustdoclocal= opt
        # reads the pages the same way): docs.rs compiled this crate's items
        # out, or has no such crate (a ~git workspace crate). The spec is the
        # recipe row's; the URL names the crate's library (its docs dir)
        spec = "%s@%s" % (crate, version)
        for r in d.load_recipes().get(setname, []):
            if r["prefix"] == "https://docs.rs/%s/%s/" % (crate, version):
                spec = d.split_opts(r["copts"])[0].get("rustdoclocal", spec)
        if d.HERE not in sys.path:
            sys.path.insert(0, d.HERE)
        import rustdoc_local
        lib = rustdoc_local.lib_name(spec)
        base = "https://docs.rs/%s/%s/%s/" % (crate, version, lib)
        f = d.fetch_ex("rdoc+%s!all.html" % spec, refresh=refresh)
        if f.data is None:
            raise RuntimeError("local rustdoc of %s %s: %s" % (crate, version, f.error))
        html = d.decode(f.data)
    else:
        html = d.decode(d.fetch(base + "all.html", refresh=refresh, delay=1.0)[0])
    hrefs = sorted(set(re.findall(
        r'href="((?:[a-z0-9_]+/)*(?:%s)\.[A-Za-z0-9_]+\.html)"' % "|".join(KIND), html)))
    mods, items = set(), []
    for h in hrefs:
        parts = h.split("/")
        for i in range(1, len(parts)):
            mods.add("/".join(parts[:i]))
        k, _, n = parts[-1][:-5].partition(".")
        path = "::".join([lib] + parts[:-1] + [n])
        items.append(("%s %s%s" % (KIND[k], path, "!" if k == "macro" else ""), base + h))
    rows = [(crate, "Crate %s" % lib, base + "index.html"),
            (crate, "List of all items in %s" % lib, base + "all.html")]
    for m in sorted(mods):
        rows.append((crate, "Module %s" % "::".join([lib] + m.split("/")), base + m + "/index.html"))
    items.sort(key=lambda t: (t[0].split(" ")[-1].lower(), t[0]))
    return rows + [(crate,) + t for t in items]


def variant_rows(setname, crate, version, tag, have_urls):
    """The pages only a local variant build documents (recipes.tsv row
    `https://docs.rs/<crate>/<version>/*?variant=<tag>` with rustdoclocal=
    <spec>): rows for its items and modules whose docs.rs URL the set does
    not have, keyed `<docs.rs URL>?variant=<tag>`."""
    rec = [r for r in d.load_recipes().get(setname, [])
           if r["prefix"].startswith("https://docs.rs/%s/" % crate) and r["prefix"].endswith("?variant=" + tag)]
    if not rec:
        raise RuntimeError("recipes.tsv: no %s row for https://docs.rs/%s/...*?variant=%s" % (setname, crate, tag))
    spec = d.split_opts(rec[0]["copts"])[0].get("rustdoclocal", "")
    spec = crate + spec[1:] if spec.startswith("*") else spec
    f = d.fetch_ex("rdoc+%s!all.html" % spec)
    if f.data is None:
        raise RuntimeError("local rustdoc %s: %s" % (spec, f.error))
    html = d.decode(f.data)
    base = "https://docs.rs/%s/%s/%s/" % (crate, version, crate)
    hrefs = sorted(set(re.findall(
        r'href="((?:[a-z0-9_]+/)*(?:%s)\.[A-Za-z0-9_]+\.html)"' % "|".join(KIND), html)))
    have_pages = {u.split("?", 1)[0] for u in have_urls}   # an earlier variant counts too
    rows, mods = [], set()
    for h in hrefs:
        if base + h in have_pages:
            continue
        parts = h.split("/")
        for i in range(1, len(parts)):
            if base + "/".join(parts[:i]) + "/index.html" not in have_pages:
                mods.add("/".join(parts[:i]))
        k, _, n = parts[-1][:-5].partition(".")
        path = "::".join([crate] + parts[:-1] + [n])
        rows.append((crate, "%s %s%s" % (KIND[k], path, "!" if k == "macro" else ""),
                     base + h + "?variant=" + tag))
    mrows = [(crate, "Module %s" % "::".join([crate] + m.split("/")), base + m + "/index.html?variant=" + tag)
             for m in sorted(mods)]
    rows.sort(key=lambda t: (t[1].split(" ")[-1].lower(), t[1]))
    return mrows + rows


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    name, version, crates = argv[0], argv[1], argv[2:]
    rows = []
    for c in crates:
        name_, _, how = c.partition("=")
        if how.startswith("variant:"):
            continue
        rows += rows_for(name_, version, local=(how == "local"), setname=name,
                         lib=how[4:] if how.startswith("lib:") else None)
    have = {r[2] for r in rows}
    for c in crates:
        name_, _, how = c.partition("=")
        if how.startswith("variant:"):
            vr = variant_rows(name, name_, version, how[8:], have)
            have |= {r[2] for r in vr}
            rows += vr
    out = os.path.join(d.DOCS, name)
    os.makedirs(out, exist_ok=True)
    d.write_atomic(os.path.join(out, "index.tsv"), "".join("\t".join(r) + "\n" for r in rows))
    print("%s: %d rows (%s)" % (name, len(rows), ", ".join(crates)))


if __name__ == "__main__":
    main(sys.argv[1:])
