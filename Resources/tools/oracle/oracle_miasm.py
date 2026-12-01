"""Miasm oracle (v0.1.5): the public Python API of `miasm` from the source at
the tag - every public module, class, function and method (miasm),
private names and tests skipped, __all__ honoured.
documented  = named by a Sphinx directive/role in the project's docs, or
              carrying a docstring in a module the docs cover (automodule) -
              need=def: the docs page's heading or API-index row
source-only = public but undocumented
Checked against `:DocsGrep miasm`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "miasm"
SCOPE = "miasm"
TAG = "v0.1.5"


def version():
    return TAG


def tree():
    return U.src_tree("miasm", "https://github.com/cea-sec/miasm", TAG, ['/miasm/', '/doc/', '/README.md'])


def extract(tree):
    rows = []
    for it in U.py_items(os.path.join(tree, "miasm"), "miasm"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"], "doc": it["doc"],
                     "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    rows = U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['doc', 'README.md']], True)
    # miasm-docs pages are per module and head each item by its short name
    # ("### class `ContainerELF(Container)`"): look items up by that name
    for r in rows:
        if r["kind"] in ("class", "function", "method") and "." in r["name"]:
            q = r["name"]
            r["name"] = q.rsplit(".", 1)[1]
            r["where"] = "%s [%s]" % (r.get("where", ""), q)
    return rows


def _unused(rows, docs):
    return U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['doc', 'README.md']], True)


def expected_page(row):
    return None
