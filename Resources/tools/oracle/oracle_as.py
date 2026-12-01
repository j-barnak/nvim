"""GNU as oracle (binutils-2_47): from the source at the tag
  * directives   gas/read.c potable[], gas/config/obj-elf.c elf_pseudo_table[],
                 gas/config/tc-i386.c md_pseudo_table[] (written `.name`)
  * options      gas/as.c std_longopts[] and the x86 md_longopts[]
documented  = an @item/@itemx/@cindex/@kindex line of gas/doc/*.texi names
              it (need=def), or the texinfo names it at all (need=mention)
source-only = the rest
Checked against `:DocsGrep gnu-as` (the frozen sourceware as manual).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402

PROJECT = "as"
SCOPE = "gnu-as"


def version():
    return "2.47"


def tree():
    return B.tree()


def extract(tree):
    rows, seen = [], set()
    for f, table in (("gas/read.c", "potable"), ("gas/config/obj-elf.c", "elf_pseudo_table"),
                     ("gas/config/tc-i386.c", "md_pseudo_table")):
        txt = open(os.path.join(tree, f), errors="replace").read()
        m = re.search(r"\b%s\s*\[\]\s*=\s*\{(.*?)\n\};" % table, txt, re.S)
        for d in re.findall(r'\{\s*"([\w.]+)"\s*,', m.group(1)):
            nm = "." + d
            if nm not in seen:
                seen.add(nm)
                rows.append({"name": nm, "kind": "directive", "where": "%s %s" % (f, table)})
    asc = open(os.path.join(tree, "gas", "as.c"), errors="replace").read()
    for o in sorted(set(B.long_options(asc, "std_longopts"))):
        rows.append({"name": "--" + o, "kind": "option", "where": "gas/as.c std_longopts"})
    tc = open(os.path.join(tree, "gas", "config", "tc-i386.c"), errors="replace").read()
    for o in sorted(set(B.long_options(tc, "md_longopts"))):
        rows.append({"name": "-" + o if len(o) > 1 and o[0] == "m" else "--" + o, "kind": "x86-option",
                     "where": "gas/config/tc-i386.c md_longopts"})
    return rows


def classify(rows, docs):
    texis = glob.glob(os.path.join(docs.tree, "gas", "doc", "*.texi"))
    items, words = B.texi_items(texis)
    for r in rows:
        nm = r["name"]
        alt = nm.lstrip("-")
        if r["kind"] != "directive" and nm not in items and nm not in words:
            # (gas parses with getopt_long_only: the manual spells -al, -K, -nocpp)
            for cand in ("-" + alt, "--" + alt):
                if cand in items or cand in words:
                    r["name"] = nm = cand
                    break
        if nm in items or ("-" + alt) in items or ("--" + alt) in items or \
                (r["kind"] == "directive" and nm[1:] in items):
            r.update({"cls": "documented", "need": "def", "evidence": "gas/doc/*.texi @item"})
        elif nm in words or alt in words and r["kind"] != "directive":
            r.update({"cls": "documented", "need": "mention", "evidence": "gas/doc/*.texi"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
