"""Lief oracle (1.0.0): the public Python API of `lief` from the source at
the tag - every public module, class, function and method (api/python/lief),
private names and tests skipped, __all__ honoured.
documented  = named by a Sphinx directive/role in the project's docs, or
              carrying a docstring in a module the docs cover (automodule) -
              need=def: the docs page's heading or API-index row
source-only = public but undocumented
Checked against `:DocsGrep lief` (the frozen lief.re/doc set).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "lief"
SCOPE = "lief"
TAG = "1.0.0"


def version():
    return TAG


def tree():
    return U.src_tree("lief", "https://github.com/lief-project/LIEF", TAG, ['/api/python/lief/', '/api/python/src/', '/doc/'])


def extract(tree):
    rows = []
    for it in U.py_items(os.path.join(tree, "api/python/lief"), "lief"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"], "doc": it["doc"],
                     "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    # (the stubs carry no docstrings: nanobind binds them from the C++ side,
    # so a member of a class the docs autoclass is documented)
    for r in rows:
        r["doc"] = True
    return U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['doc']], False)


def expected_page(row):
    return None
