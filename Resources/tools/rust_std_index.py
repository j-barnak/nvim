#!/usr/bin/env python3
"""The complete :Docs rust-std index, from the rust-docs component of the
toolchain the frozen pages carry (rustup toolchain install 1.100.1
--component rust-docs: the same rustdoc output doc.rust-lang.org serves).

Every page of the std, alloc, core, proc_macro and test crates: each module
(index.html), item (struct, enum, trait, fn, macro, constant, static, type,
union, derive, attribute macro, trait alias, extern type), primitive,
keyword and attribute page; core::arch per architecture (std::arch
re-exports those modules, its own directory has no item pages). Redirect
stubs (macro.assert_eq!.html, re-export redirects) are not pages.

Titles are rustdoc's: the h1's kind word(s) and the item's full path
("Struct std::vec::Vec", "Module std::collections::btree_map",
"Function core::arch::x86_64::_mm_add_ps"); a primitive, keyword or
attribute is bare ("Primitive Type u8", "Keyword as", "Attribute allow").
Rows already in the index keep their title and place; new ones follow, std
first, core::arch last.

Usage: rust_std_index.py [--html DIR] [--dry-run]   (writes
Resources/docs/rust-std/index.tsv; a set's rows are keyed by the
https://doc.rust-lang.org/ URLs, read through the recipe's localhtml=)
"""
import argparse
import glob
import html as htmlmod
import os
import re
import sys

BASE = "https://doc.rust-lang.org/"
VERSION = "1.100.1"
CRATES = ["std", "alloc", "core", "proc_macro", "test"]
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "docs", "rust-std", "index.tsv")
ITEM = re.compile(r"^(struct|enum|trait|fn|macro|primitive|type|constant|static|union|derive|attr|"
                  r"keyword|attribute|traitalias|foreigntype)\.([A-Za-z0-9_]+)\.html$")
BARE = {"primitive", "keyword", "attribute"}
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)


def default_html():
    g = glob.glob(os.path.expanduser("~/.rustup/toolchains/%s-*/share/doc/rust/html" % VERSION))
    return g[0] if g else None


def heading_kind(path):
    """The h1's leading kind words ("Struct", "Primitive Type", "Attribute
    Macro"), or None for a redirect stub / a page without one."""
    with open(path, "rb") as fh:
        data = fh.read().decode("utf-8", "replace")
    if 'http-equiv="refresh"' in data[:600]:
        return None
    m = H1.search(data)
    if not m:
        return None
    text = htmlmod.unescape(re.sub(r"<[^>]+>", " ", m.group(1).split("<span", 1)[0]
                                   .split("<a ", 1)[0]))
    return " ".join(text.split()) or None


def crate_rows(root, crate):
    rows = []
    top = os.path.join(root, crate)
    for d, dirs, files in os.walk(top):
        dirs.sort()
        rel = os.path.relpath(d, root).replace(os.sep, "/")
        mod = rel.replace("/", "::")
        for f in sorted(files):
            p = os.path.join(d, f)
            if f == "index.html":
                k = heading_kind(p)
                if k in ("Module", "Crate"):
                    rows.append(("%s %s" % (k, mod), BASE + rel + "/index.html"))
                continue
            m = ITEM.match(f)
            if not m:
                continue
            k = heading_kind(p)
            if not k:
                continue
            name = m.group(2) if m.group(1) in BARE else mod + "::" + m.group(2)
            rows.append(("%s %s" % (k, name), BASE + rel + "/" + f))
    return rows


def qualify(title, url):
    """A primitive, keyword or attribute page outside std has std's bare
    title ("Keyword as"): it names its crate ("Keyword as (core)"), as the
    page's heading does (rustdoc_prefilter.rewrite_title)."""
    m = re.match(re.escape(BASE) + r"(alloc|core|proc_macro|test)/(?:primitive|keyword|attribute)\.", url)
    if m and not title.endswith(")"):
        return "%s (%s)" % (title, m.group(1))
    return title


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=default_html())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not a.html or not os.path.isdir(a.html):
        sys.exit("no rust-docs HTML for %s: rustup toolchain install %s --profile minimal "
                 "--component rust-docs" % (VERSION, VERSION))
    old = []
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            t, _, u = line.rstrip("\n").partition("\t")
            if u:
                old.append((t, u))
    have = {u for _t, u in old}
    new, arch = [], []
    for c in CRATES:
        for t, u in crate_rows(a.html, c):
            if u in have:
                continue
            have.add(u)
            (arch if u.startswith(BASE + "core/arch/") else new).append((t, u))
    # rows whose page is gone from the toolchain's docs are dropped
    gone = [(t, u) for t, u in old if u.startswith(BASE) and not os.path.exists(
        os.path.join(a.html, u[len(BASE):].split("#")[0]))]
    keep = [r for r in old if r not in gone]
    rows = [(qualify(t, u), u) for t, u in keep + new + arch]
    kinds = {}
    for t, _u in rows:
        k = t.rsplit(" ", 1)[0]
        kinds[k] = kinds.get(k, 0) + 1
    print("index: %d rows (kept %d, new %d, core::arch %d, gone %d)" % (
        len(rows), len(keep), len(new), len(arch), len(gone)))
    for t, u in gone:
        print("  gone: %s %s" % (t, u))
    for k in sorted(kinds):
        print("  %6d %s" % (kinds[k], k))
    if not a.dry_run:
        tmp = OUT + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.writelines("%s\t%s\n" % r for r in rows)
        os.replace(tmp, OUT)


if __name__ == "__main__":
    main()
