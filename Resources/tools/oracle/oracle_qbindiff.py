"""Qbindiff oracle (v1.2.3): the public Python API of `qbindiff` from the source at
the tag - every public module, class, function and method (src/qbindiff),
private names and tests skipped, __all__ honoured.
documented  = named by a Sphinx directive/role in the project's docs, or
              carrying a docstring in a module the docs cover (automodule) -
              need=def: the docs page's heading or API-index row
source-only = public but undocumented
Checked against `:DocsGrep qbindiff` (the frozen qbindiff-docs set).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "qbindiff"
SCOPE = "qbindiff"
TAG = "v1.2.3"


def version():
    return TAG


def tree():
    return U.src_tree("qbindiff", "https://github.com/quarkslab/qbindiff", TAG, ['/src/', '/doc/'])


def extract(tree):
    rows = []
    for it in U.py_items(os.path.join(tree, "src/qbindiff"), "qbindiff"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"], "doc": it["doc"],
                     "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    return U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['doc']], True)


def expected_page(row):
    return None
