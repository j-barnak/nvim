"""QBDI oracle (v0.12.1, the release :Docs lists): every function the public
headers export with QBDI_EXPORT (the C API qbdi_* of VM_C.h, Memory.h,
Logs.h ...; the C++ API: VM:: methods of VM.h, QBDI:: free functions of
Memory.hpp / Range.h ...), plus the enumerators / structs of Callback.h,
InstAnalysis.h, Errors.h, Options and the arch State.h headers.
documented  = a doxygen comment (/*! or /**, ///) documents it: the
              readthedocs reference is generated from those (need=def)
source-only = exported without a doc comment
Checked against `:DocsGrep qbdi` (the frozen qbdi.readthedocs.io set).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "qbdi"
SCOPE = "qbdi"
TAG = "v0.12.1"


def version():
    return TAG


def tree():
    return U.src_tree("qbdi", "https://github.com/QBDI/QBDI", TAG, ["/include/", "/docs/", "/tools/pyqbdi/"])


def extract(tree):
    rows, seen = [], set()
    hdrs = sorted(glob.glob(os.path.join(tree, "include", "QBDI", "*.h")) +
                  glob.glob(os.path.join(tree, "include", "QBDI", "*.hpp")) +
                  glob.glob(os.path.join(tree, "include", "QBDI", "arch", "*", "*.h")))
    for f in hdrs:
        rel = os.path.relpath(f, tree)
        lines = open(f, errors="replace").read().split("\n")
        last_doc = -10
        incomment = False
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s.startswith(("/*!", "/**", "///")) or (incomment and "*/" in s):
                if s.startswith(("/*!", "/**")) and "*/" not in s:
                    incomment = True
                else:
                    incomment = False
                    last_doc = i
                continue
            if incomment:
                if "*/" in s:
                    incomment, last_doc = False, i
                continue
            m = re.match(r"^\s*QBDI_EXPORT\s+(?:[\w:<>*&\s]+?\s)?\*?&?\s*(~?[A-Za-z_]\w*)\s*\(", ln)
            if m:
                nm = m.group(1)
                if nm in ("VM", "~VM", "operator"):
                    continue
                if nm not in seen:
                    seen.add(nm)
                    rows.append({"name": nm, "kind": "function", "where": "%s:%d" % (rel, i + 1),
                                 "hdoc": last_doc >= i - 2})
                continue
            m = re.match(r"^\s*([A-Z][A-Z0-9_]{2,})\s*(?:=[^,]*)?,?\s*(?:///<|//!<|/\*\*<)", ln)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                rows.append({"name": m.group(1), "kind": "enumerator", "where": "%s:%d" % (rel, i + 1), "hdoc": True})
    return rows


def classify(rows, docs):
    for r in rows:
        if r.get("hdoc"):
            r.update({"cls": "documented", "need": "def", "evidence": "doxygen comment"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
