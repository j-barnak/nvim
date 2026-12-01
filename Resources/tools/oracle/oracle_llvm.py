"""LLVM oracle (llvmorg-23.1.6): every new-pass-manager pass name of
llvm/lib/Passes/PassRegistry.def (MODULE_PASS / CGSCC_PASS / FUNCTION_PASS /
LOOP_PASS / MACHINE_FUNCTION_PASS ... and the *_ANALYSIS registrations, with
their parameterised forms' base names) - what `opt -passes=NAME` accepts.
documented  = llvm/docs/*.rst names it (Passes.rst, NewPassManager.rst,
              WritingAnLLVMNewPMPass.rst ...): need=mention
source-only = registered, never named by llvm/docs
Checked against `:DocsGrep llvm` (the llvm site at the tag).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_clang as CL  # noqa: E402
import oracle_cutil as U  # noqa: E402

PROJECT = "llvm"
SCOPE = "llvm"


def version():
    return CL.TAG


def tree():
    return CL.tree()


def extract(tree):
    p = os.path.join(tree, "llvm", "lib", "Passes", "PassRegistry.def")
    txt = open(p, errors="replace").read()
    rows, seen = [], set()
    for m in re.finditer(r"^\s*(\w+?)(?:_WITH_PARAMS)?\(\s*\"([\w<>.,-]+)\"", txt, re.M):
        kind, nm = m.group(1), m.group(2)
        nm = nm.split("<")[0]
        if nm in seen:
            continue
        seen.add(nm)
        rows.append({"name": nm, "kind": kind.lower(), "where": "llvm/lib/Passes/PassRegistry.def:%d" % (txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    text = U.doc_text([os.path.join(docs.tree, "llvm", "docs")], (".rst", ".md"))
    toks = set(re.findall(r"[\w][\w.-]*[\w]", text))
    for r in rows:
        if r["name"] in toks:
            r.update({"cls": "documented", "need": "mention", "evidence": "llvm/docs"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
