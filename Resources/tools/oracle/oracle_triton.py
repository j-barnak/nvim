"""Triton oracle (v0.9, the release :Docs lists): the Python API of the
bindings at the tag - every method of the Python objects
(src/libtriton/bindings/python/objects/py*.cpp PyMethodDef tables:
TritonContext.getSymbolicRegister, AstContext.bvadd ...), the modules /
namespaces (ARCH, OPCODE, REG, MODE, CALLBACK, AST_NODE ...) of namespaces/.
documented  = the doxygen \\page comment of the same file lists it (the
              python API pages of triton-library.github.io are generated
              from it): need=mention
source-only = bound but not in the page
Checked against `:DocsGrep triton` (the frozen doxygen python pages).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "triton"
SCOPE = "triton"
TAG = "v0.9"


def version():
    return TAG


def tree():
    return U.src_tree("triton", "https://github.com/JonathanSalwan/Triton", TAG,
                      ["/src/libtriton/bindings/python/", "/src/libtriton/includes/triton/", "/doc/", "/src/examples/"])


def extract(tree):
    rows, seen = [], set()
    base = os.path.join(tree, "src", "libtriton", "bindings", "python")
    for f in sorted(glob.glob(os.path.join(base, "objects", "py*.cpp"))):
        obj = os.path.basename(f)[2:-4]
        txt = open(f, errors="replace").read()
        doc = "\n".join(re.findall(r"/\*!.*?\*/", txt, re.S))
        for m in re.finditer(r'PyMethodDef\s+\w+\[\]\s*=\s*\{(.*?)\};', txt, re.S):
            for nm in re.findall(r'\{\s*"(\w+)"', m.group(1)):
                q = "%s.%s" % (obj, nm)
                if q not in seen and not nm.startswith("_"):
                    seen.add(q)
                    rows.append({"name": nm, "kind": "method:" + obj, "where": os.path.relpath(f, tree),
                                 "doc": bool(re.search(r"\b%s\(" % nm, doc))})
    for f in sorted(glob.glob(os.path.join(base, "namespaces", "*.cpp"))):
        txt = open(f, errors="replace").read()
        m = re.search(r"\\page py_(\w+)_page", txt)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            rows.append({"name": m.group(1), "kind": "namespace", "where": os.path.relpath(f, tree), "doc": True})
    return rows


def classify(rows, docs):
    for r in rows:
        if r.get("doc"):
            r.update({"cls": "documented", "need": "mention", "evidence": "doxygen \\page in the binding"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
