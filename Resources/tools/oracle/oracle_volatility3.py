"""Volatility3 oracle (v2.28.2): the public Python API of `volatility3.plugins` from the source at
the tag - every public module, class, function and method (volatility3/framework/plugins),
private names and tests skipped, __all__ honoured.
documented  = named by a Sphinx directive/role in the project's docs, or
              carrying a docstring in a module the docs cover (automodule) -
              need=def: the docs page's heading or API-index row
source-only = public but undocumented
Checked against `:DocsGrep volatility`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "volatility3"
SCOPE = "volatility"
TAG = "v2.28.2"


def version():
    return TAG


def tree():
    return U.src_tree("volatility3", "https://github.com/volatilityfoundation/volatility3", TAG, ['/volatility3/framework/plugins/', '/doc/', '/volatility3/framework/interfaces/', '/volatility3/framework/contexts/'])


def extract(tree):
    rows = []
    for it in U.py_items(os.path.join(tree, "volatility3/framework/plugins"), "volatility3.plugins"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"], "doc": it["doc"],
                     "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    return U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['doc']], True)


def expected_page(row):
    return None
