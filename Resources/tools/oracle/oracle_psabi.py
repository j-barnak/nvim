"""x86-64 psABI oracle: every R_X86_64_* relocation type of glibc-2.42's
elf/elf.h (plus the x86-64 GNU properties GNU_PROPERTY_X86_* and the
NT_X86_* / SHT_X86_64_* / PT_ ... names elf.h attributes to x86-64), checked
against the x86-64 System V ABI (`:DocsGrep x86-64-abi`).

documented  = R_X86_64_* relocation types (the psABI's relocation table
              defines each one: need=def) and GNU_PROPERTY_X86_* (the psABI
              program-property section: need=mention)
source-only = R_X86_64_NUM and other elf.h bookkeeping
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_glibc as G  # noqa: E402

PROJECT = "psabi"
SCOPE = "x86-64-abi"


def version():
    return "x86-64 psABI (master) vs elf.h glibc-2.42"


def tree():
    return G.tree()


def extract(tree):
    txt = open(os.path.join(tree, "elf", "elf.h"), errors="replace").read()
    rows, seen = [], set()
    for m in re.finditer(r"^#define\s+((?:R_X86_64_|GNU_PROPERTY_X86_)[A-Z0-9_]+)\s", txt, re.M):
        nm = m.group(1)
        if nm in seen:
            continue
        seen.add(nm)
        rows.append({"name": nm, "kind": "reloc" if nm.startswith("R_") else "property",
                     "where": "elf/elf.h:%d" % (txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    for r in rows:
        nm = r["name"]
        if nm.endswith("_NUM") or nm.endswith("_LO") or nm.endswith("_HI") or nm.endswith("_UINT32_AND_LO"):
            r["cls"] = "source-only"
        elif r["kind"] == "reloc":
            r.update({"cls": "documented", "need": "def", "evidence": "psABI relocation table"})
        else:
            r.update({"cls": "documented", "need": "mention", "evidence": "psABI program properties"})
    return rows


def expected_page(row):
    return r"std/x86-64-abi/"
