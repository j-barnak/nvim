"""DynamoRIO oracle (release_11.3.0, the release :Docs lists): every public
function the source exports - the declarations marked DR_API in core/ (the
dr_*.h client API is generated from them) and DR_EXPORT in the extension
headers ext/*/ (drmgr, drwrap, drreg, drutil, drx, drsyms, drcontainers,
drcovlib, droption, drbbdup, drcallstack, drstatecmp, drpttracer).
documented  = a doxygen comment (/** ... */) documents the declaration -
              dynamorio.org's API reference is generated from it (need=def:
              the API page's heading / member row)
source-only = exported without a doc comment
Checked against `:DocsGrep dynamorio` (the frozen dynamorio.org set).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "dynamorio"
SCOPE = "dynamorio"
TAG = "release_11.3.0"


def version():
    return TAG


def tree():
    return U.src_tree("dynamorio", "https://github.com/DynamoRIO/dynamorio", TAG,
                      ["/core/lib/", "/core/ir/", "/api/docs/", "/ext/", "/core/optionsx.h"])


def extract(tree):
    rows, seen = [], set()
    files = []
    for pat in ("core/**/*.h", "core/**/*.c", "ext/*/*.h"):
        files += glob.glob(os.path.join(tree, pat), recursive=True)
    for f in sorted(files):
        lines = open(f, errors="replace").read().split("\n")
        rel = os.path.relpath(f, tree)
        for i, ln in enumerate(lines):
            s = ln.strip()
            if not (s == "DR_API" or s.startswith("DR_EXPORT") or s.startswith("DR_API ")):
                continue
            doc = i > 0 and lines[i - 1].strip().endswith("*/") and "/**" in "\n".join(lines[max(0, i - 40):i])
            buf, j = (s[len("DR_EXPORT"):] if s.startswith("DR_EXPORT") else s[len("DR_API"):]), i + 1
            incomment = False
            while j < len(lines) and "(" not in buf and j < i + 40:
                t = lines[j].strip()
                if t.startswith("/**") or t.startswith("/*"):
                    incomment = True
                    doc = doc or t.startswith("/**")
                if incomment:
                    if "*/" in t:
                        incomment = False
                    j += 1
                    continue
                buf += " " + t
                j += 1
            m = re.search(r"([A-Za-z_]\w*)\s*\(", buf)
            if not m:
                continue
            nm = m.group(1)
            if nm in seen or nm.startswith("_") or nm in ("defined", "IF_X64", "INLINE_ONCE"):
                continue
            seen.add(nm)
            rows.append({"name": nm, "kind": "function", "where": "%s:%d" % (rel, i + 1), "hdoc": doc})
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
