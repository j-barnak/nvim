"""GNU ld oracle (binutils-2_47): from the source at the tag
  * options          ld/lexsup.c ld_options[] (long and one-letter forms)
  * -z keywords      the `-z KEYWORD` help lines of ld/lexsup.c and the ELF
                     emulation templates (ld/emultempl/elf*.em)
  * script commands  ld/ldlex.l keywords (ENTRY, SECTIONS, KEEP, SORT_BY_NAME ...)
documented  = named by an @item/@itemx/@kindex/@cindex line of ld/ld.texi
              (need=def: the manual's option table / command list defines it),
              or anywhere in ld.texi (need=mention)
source-only = the rest
Checked against `:DocsGrep gnu-ld` (the frozen sourceware ld manual).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402

PROJECT = "ld"
SCOPE = "gnu-ld"


def version():
    return "2.47"


def tree():
    return B.tree()


def extract(tree):
    rows = []
    lx = open(os.path.join(tree, "ld", "lexsup.c"), errors="replace").read()
    m = re.search(r"ld_options\[\]\s*=\s*\{(.*?)\n\};", lx, re.S)
    for e in re.finditer(r'\{\s*\{\s*(NULL|"([\w-]+)")\s*,\s*\w+\s*,\s*NULL\s*,\s*(\'(.)\'|[\w\'\\0]+)\s*\}\s*,\s*'
                         r"('(.)'|[\w'\\0]+)\s*,.*?(ONE_DASH|TWO_DASHES|EXACTLY_TWO_DASHES|NO_HELP)\s*\}",
                         m.group(1), re.S):
        long_, short, dashes = e.group(2), e.group(6), e.group(7)
        if long_:
            nm = ("-" + long_) if dashes == "ONE_DASH" else ("--" + long_)
            rows.append({"name": nm, "kind": "option", "where": "ld/lexsup.c ld_options", "nohelp": dashes == "NO_HELP"})
        if short and short not in ("\\0",) and short.isalnum():
            rows.append({"name": "-" + short, "kind": "short-option", "where": "ld/lexsup.c ld_options"})
    zs = set()
    for f in [os.path.join(tree, "ld", "lexsup.c")] + glob.glob(os.path.join(tree, "ld", "emultempl", "elf*.em")):
        for z in re.findall(r"^\s*-z ([a-z][\w-]*)", open(f, errors="replace").read(), re.M):
            zs.add(z)
    for z in sorted(zs):
        rows.append({"name": z, "kind": "z-keyword", "where": "ld/lexsup.c / emultempl help (-z %s)" % z})
    seen = set()
    for kw in re.findall(r'^<[\w,]+>"([A-Z_][A-Z0-9_]+)"\s', open(os.path.join(tree, "ld", "ldlex.l")).read(), re.M):
        if kw not in seen:
            seen.add(kw)
            rows.append({"name": kw, "kind": "script-command", "where": "ld/ldlex.l"})
    return rows


def classify(rows, docs):
    items, words = B.texi_items([os.path.join(docs.tree, "ld", "ld.texi")])
    for r in rows:
        nm = r["name"]
        if r["kind"] == "short-option":
            r.update({"cls": "documented" if nm in items else "source-only", "need": "mention"})
            if r["cls"] == "documented":
                r["member"] = True  # one letter (-lNAME, -T FILE): found where the option table shows it
            continue
        key = r.get("query") or nm
        if key in items or nm in items or nm.split("=")[0] in items:
            r.update({"cls": "documented", "need": "def", "evidence": "ld.texi @item"})
        elif key in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "ld.texi"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
