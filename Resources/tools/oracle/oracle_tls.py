"""TLS oracle: the thread-local-storage names of glibc-2.42's elf/elf.h -
STT_TLS, PT_TLS, SHF_TLS, DF_STATIC_TLS and every TLS relocation of the
architectures Drepper's "ELF Handling For Thread-Local Storage" covers
(x86-64 R_X86_64_*, IA-32 R_386_*, plus IA-64, SPARC, SH, S/390; Alpha
is not in it)
- checked against that document (`:DocsGrep tls`).

documented  = the generic TLS names and the TLS relocations of the covered
              architectures (need=def: the document's relocation tables /
              definitions); a TLSDESC ("GNU2" dialect) relocation is not in
              this document (it has its own RFC): source-only with a note
source-only = TLSDESC relocations, *_NUM bookkeeping
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_glibc as G  # noqa: E402

PROJECT = "tls"
SCOPE = "tls"
ARCH = ("R_X86_64_", "R_386_", "R_IA64_", "R_SPARC_", "R_SH_", "R_390_")
# elf.h TLS names the document does not have (checked against its text):
# later additions and descriptors; listed in NOT_UPSTREAM.md
LATER = {"R_386_TLS_GOTDESC": "TLS descriptors (GNU2 dialect, separate RFC)",
         "R_390_TLS_GOTIE20": "added for z/Architecture long displacement after the document",
         "R_IA64_IPLTLSB": "not a TLS relocation (IPLT, matched by name)",
         "DF_STATIC_TLS": "a DT_FLAGS bit from the gABI, not defined by this document"}
TLS = re.compile(r"TLS|TPOFF|DTPMOD|DTPOFF|TPREL|DTPREL|GOTTP|TLSGD|TLSLD|TLSDESC")


def version():
    return "Drepper TLS (elf.h from glibc-2.42)"


def tree():
    return G.tree()


def extract(tree):
    txt = open(os.path.join(tree, "elf", "elf.h"), errors="replace").read()
    rows, seen = [], set()
    for m in re.finditer(r"^#define\s+([A-Z][A-Z0-9_]+)\s", txt, re.M):
        nm = m.group(1)
        if nm in seen:
            continue
        if nm in ("STT_TLS", "PT_TLS", "SHF_TLS", "DF_STATIC_TLS") or (nm.startswith(ARCH) and TLS.search(nm)):
            seen.add(nm)
            rows.append({"name": nm, "kind": "generic" if not nm.startswith("R_") else nm.split("_")[1],
                         "where": "elf/elf.h:%d" % (txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    for r in rows:
        nm = r["name"]
        if nm in LATER:
            r.update({"cls": "source-only", "note": LATER[nm]})
        elif "TLSDESC" in nm or "TLS_DESC" in nm or nm.endswith("_NUM"):
            r.update({"cls": "source-only", "note": "TLS descriptors (GNU2 dialect): not in Drepper's document"})
        else:
            r.update({"cls": "documented", "need": "def", "evidence": "Drepper TLS relocation tables"})
    return rows


def expected_page(row):
    return r"std/tls/"
