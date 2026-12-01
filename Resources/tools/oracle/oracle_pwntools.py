"""Pwntools oracle (4.15.0): the public Python API of `pwnlib` from the source at
the tag - every public module, class, function and method (pwnlib),
private names and tests skipped, __all__ honoured.
documented  = named by a Sphinx directive/role in the project's docs, or
              carrying a docstring in a module the docs cover (automodule) -
              need=def: the docs page's heading or API-index row
source-only = public but undocumented
Checked against `:DocsGrep pwntools` (the frozen docs.pwntools.com stable set).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "pwntools"
SCOPE = "pwntools"
TAG = "4.15.0"


def version():
    return TAG


def tree():
    return U.src_tree("pwntools", "https://github.com/Gallopsled/pwntools", TAG, ['/pwnlib/', '/pwn/', '/docs/'])


def extract(tree):
    rows = []
    for it in U.py_items(os.path.join(tree, "pwnlib"), "pwnlib"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"], "doc": it["doc"],
                     "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    return U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['docs']], True)


def expected_page(row):
    return None
