"""Capstone oracle (5.0.9, the version :Docs shows): every declaration of the
public headers include/capstone/*.h at the tag - functions, macros, structs, enums,
typedefs and every enumerator (instruction / register / mode / error ids).
documented  = a comment documents the declaration in the header (the
              reference :Docs builds, capstone/5.0.9/api, is generated from these
              headers): need=def, and the :DocsSymbol row must be first;
              or the project's docs/ / README name it (need=mention)
source-only = declared, never documented
Checked against `:DocsGrep capstone`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "capstone"
SCOPE = "capstone"
TAG = "5.0.9"


def version():
    return TAG


def tree():
    return U.src_tree("capstone", "https://github.com/capstone-engine/capstone", TAG, ["/include/", "/docs/", "/README.md", "/bindings/python/"])


def py_rows(tree):
    """The Python binding's public API (classes, functions, methods; the
    *_const modules repeat the C enumerators and are skipped), looked up by
    the short name the binding docs use."""
    rows, seen = [], set()
    root = os.path.join(tree, "bindings/python/capstone")
    for it in U.py_items(root, "capstone"):
        if it["kind"] == "module" or it["name"].split(".")[1:2] and it["name"].split(".")[1].endswith(("_const", "_py2")):
            continue
        short = it["name"].split(".", 1)[1] if it["kind"] != "method" else ".".join(it["name"].split(".")[-2:])
        nm = it["name"].rsplit(".", 1)[1]
        if (nm, it["kind"]) in seen:
            continue
        seen.add((nm, it["kind"]))
        rows.append({"name": nm, "kind": "py-" + it["kind"], "where": "%s:%d [%s]" % (os.path.relpath(it["file"], tree), it["line"], it["name"]),
                     "py": True})
    return rows


def extract(tree):
    hdr = U.header_rows(tree, ["include/capstone/*.h"], ('CAPSTONE_EXPORT', 'CAPSTONE_API', 'CAPSTONE_DEPRECATED',))
    # an include guard (CAPSTONE_ARM_H, CAPSTONE_ENGINE_H) is not API
    hdr = [r for r in hdr if not (r.get("kind") == "macro" and re.match(r"^CAPSTONE_\w+_H$", r["name"]))]
    cnames = {r["name"] for r in hdr}
    # a binding method that wraps a C function (CsInsn.reg_read -> cs_reg_read)
    # is the C function's name: the C row covers it
    py = [r for r in py_rows(tree) if "cs_" + r["name"] not in cnames]
    return py + hdr


def classify(rows, docs):
    py = [r for r in rows if r.get("py")]
    c = U.classify_header_rows([r for r in rows if not r.get("py")],
                               [os.path.join(docs.tree, "docs"), os.path.join(docs.tree, "README.md")])
    # the binding is documented by the project's docs / its Python tutorial page
    words = U.doc_words([p for p in (os.path.join(docs.tree, "docs"), os.path.join(docs.tree, "README.md"),
                                     os.path.join(docs.tree, "bindings", "python")) if os.path.exists(p)],
                        (".md", ".rst", ".txt", ".html")) | web_words()
    for r in py:
        if r["name"] in words and len(r["name"]) > 2:
            r.update({"cls": "documented", "need": "mention", "evidence": "capstone docs (Python binding)"})
        else:
            r["cls"] = "source-only"
    return py + c


def web_words():
    """Words of the frozen capstone web pages :Docs pairs with the entry (the
    official site's Python tutorial)."""
    import hashlib
    fz = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")
    idx = os.path.join(fz, "capstone-docs", "index.tsv")
    words = set()
    if os.path.exists(idx):
        for ln in open(idx, errors="replace"):
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[1].startswith("http"):
                cf = os.path.join(fz, ".webcache", hashlib.sha256(p[1].encode()).hexdigest() + ".txt")
                if os.path.exists(cf):
                    words |= U.words_in(open(cf, errors="replace").read())
    return words


def expected_page(row):
    return r"capstone/"
