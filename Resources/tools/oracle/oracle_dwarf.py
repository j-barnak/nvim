"""DWARF oracle: every DW_TAG_ / DW_AT_ / DW_FORM_ / DW_OP_ / DW_ATE_ / DW_LANG_ /
DW_CFA_ / DW_LNS_ / DW_LNE_ / DW_MACRO_ / DW_UT_ / DW_IDX_ / DW_LLE_ / DW_RLE_ /
DW_INL_ / DW_ACCESS_ / DW_VIRTUALITY_ / DW_CC_ / DW_DS_ / DW_END_ / DW_ID_ /
DW_DEFAULTED_ / DW_LNCT_ / DW_SECT_ / DW_CHILDREN_ constant that binutils'
include/dwarf2.def and dwarf2.h (binutils-2_47) define.

documented  = a standard constant (DWARF 2-5 sections of dwarf2.def, or the
              standard part of dwarf2.h's enums): the DWARF 5 standard
              (`:DocsGrep dwarf5`) must define it (need=def: its table row /
              heading).  DWARF 6 additions are standard-to-be: source-only.
source-only = vendor extensions (GNU, SGI/MIPS, HP, PGI, UPC, VMS, GNAT,
              Apple, LLVM, Borland ..., the _lo_user/_hi_user markers)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402

PROJECT = "dwarf"
# binutils/GCC spellings the standard does not use
RENAMED = {"DW_TAG_template_type_param": "DW_TAG_template_type_parameter",
           "DW_TAG_template_value_param": "DW_TAG_template_value_parameter",
           "DW_LNS_extended_op": "(an extended opcode is introduced by a 0 byte, unnamed)"}
SCOPE = "dwarf5"
VENDOR = re.compile(r"_(GNU|MIPS|HP|SGI|PGI|UPC|VMS|GNAT|APPLE|LLVM|BORLAND|SUN|ALTIUM|PGI|INTEL|AT_ALTIUM|"
                    r"hi_user|lo_user|ALT|SUNW|metaware|upc|AARCH64|HP_|OpenCL|RENDERSCRIPT|ARM)", re.I)


def version():
    return "5"


def tree():
    return B.tree()


def extract(tree):
    rows, seen = [], set()
    d = open(os.path.join(tree, "include", "dwarf2.def"), errors="replace").read()
    era = "2"
    for ln in d.split("\n"):
        m = re.match(r"/\*\s*(DWARF \d|SGI|HP|GNU|Extensions|PGI|VMS|GNAT|.*extension)", ln)
        if m:
            era = m.group(1)
        m = re.match(r"DW_(TAG|AT|FORM|OP|CFA|IDX|UT|ATE|DEFAULTED|IDX|LLE|RLE|LNCT|MACRO|SECT)(?:_DUP)?\s*\(\s*(DW_\w+)", ln)
        if m and m.group(2) not in seen:
            seen.add(m.group(2))
            rows.append({"name": m.group(2), "kind": "DW_" + m.group(1), "era": era, "where": "include/dwarf2.def"})
    h = open(os.path.join(tree, "include", "dwarf2.h"), errors="replace").read()
    # dwarf2.h's enums: the comment before an enum or inside it says which
    # edition / vendor the following constants belong to
    era = "h"
    for i, ln in enumerate(h.split("\n"), 1):
        c = re.search(r"/\*\s*(.*?)(?:\*/|$)", ln)
        if c and not re.match(r"^\s*DW_", ln):
            t = c.group(1)
            if re.search(r"DWARF 6|Post DWARF 5|pre-standard|Fission|HP|MIPS|UPC|GNU|Apple|Rust extension|"
                         r"[Ee]xtension|vendor", t):
                era = "x:" + t[:40]
            elif re.search(r"DWARF [2-5]", t):
                era = "h"
        if re.match(r"^\s*enum\s+\w+", ln):
            # a new enum starts at the edition its own heading comment gave
            if era.startswith("x:") and "DWARF 6" not in era and "pre-standard" not in era and "Fission" not in era:
                era = "h"
            if re.match(r"^\s*enum\s+dwarf_macinfo", ln):
                era = "x:DWARF 2-4 only (replaced by .debug_macro in DWARF 5)"
        m = re.match(r"^\s*(DW_[A-Z]+_\w+)\s*=", ln)
        if not m:
            continue
        nm = m.group(1)
        if nm in seen:
            continue
        seen.add(nm)
        rows.append({"name": nm, "kind": nm.split("_")[1], "era": era, "where": "include/dwarf2.h:%d" % i})
    return rows


def classify(rows, docs):
    for r in rows:
        std = r["era"] in ("2", "DWARF 2", "DWARF 3", "DWARF 4", "DWARF 5", "h") and not VENDOR.search(r["name"])
        if r["kind"] == "SECT":
            r["cls"], r["note"] = "source-only", "binutils' .dwp section enums (pre-standard Fission values / _V5 spellings)"
        elif r["name"] in RENAMED:
            r["cls"], r["note"] = "source-only", "DWARF 5 spells it " + RENAMED[r["name"]]
        elif std and not r["name"].endswith(("_lo_user", "_hi_user")):
            r.update({"cls": "documented", "need": "def", "evidence": "standard constant (dwarf2.def era %s)" % r["era"]})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"std/dwarf5/"
