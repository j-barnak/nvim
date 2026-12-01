"""GNU binutils programs oracle (binutils-2_47): every long option of
objdump, readelf, nm, objcopy, strip, ar, size, strings, addr2line,
c++filt, elfedit, dlltool, windres, windmc (their `struct option` tables),
plus the program names themselves (:DocsFile must list their pages).
documented  = binutils/doc/binutils.texi names the option on an
              @item/@itemx line (need=def) or anywhere (need=mention)
source-only = the rest
Checked against `:DocsGrep gnu-binutils`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402

PROJECT = "binutils"
SCOPE = "gnu-binutils"
PROGS = (("objdump", "objdump.c", "long_options"), ("readelf", "readelf.c", "options"),
         ("nm", "nm.c", "long_options"), ("objcopy", "objcopy.c", "copy_options"),
         ("strip", "objcopy.c", "strip_options"), ("ar", "ar.c", "long_options"),
         ("size", "size.c", "long_options"), ("strings", "strings.c", "long_options"),
         ("addr2line", "addr2line.c", "long_options"), ("c++filt", "cxxfilt.c", "long_options"),
         ("elfedit", "elfedit.c", "options"), ("dlltool", "dlltool.c", "long_options"),
         ("windres", "windres.c", "long_options"), ("windmc", "windmc.c", "long_options"))


def version():
    return "2.47"


def tree():
    return B.tree()


def extract(tree):
    rows, seen = [], set()
    for prog, f, table in PROGS:
        rows.append({"name": prog, "kind": "program", "where": "binutils/" + f, "file": prog})
        txt = open(os.path.join(tree, "binutils", f), errors="replace").read()
        for o in B.long_options(txt, table):
            nm = "--" + o
            key = (prog, nm)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"name": nm, "kind": "option", "prog": prog, "where": "binutils/%s %s" % (f, table)})
    return rows


def classify(rows, docs):
    items, words = B.texi_items([os.path.join(docs.tree, "binutils", "doc", "binutils.texi")])
    for r in rows:
        nm = r["name"]
        if nm in items:
            r.update({"cls": "documented", "need": "def", "evidence": "binutils.texi @item"})
        elif nm in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "binutils.texi"})
        else:
            r["cls"] = "source-only"
        if r["kind"] == "program":
            r["need"] = "mention"
    return rows


def expected_page(row):
    return None
