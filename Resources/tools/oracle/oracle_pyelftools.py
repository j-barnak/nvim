"""Pyelftools oracle (v0.33): the public Python API of `elftools` from the source at
the tag - every public module, class, function and method (elftools),
private names and tests skipped, __all__ honoured.
documented  = named by a Sphinx directive/role in the project's docs, or
              carrying a docstring in a module the docs cover (automodule) -
              need=def: the docs page's heading or API-index row
source-only = public but undocumented
Checked against `:DocsGrep pyelftools`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "pyelftools"
SCOPE = "pyelftools"
TAG = "v0.33"


def version():
    return TAG


def tree():
    return U.src_tree("pyelftools", "https://github.com/eliben/pyelftools", TAG, ['/elftools/', '/doc/'])


def extract(tree):
    rows = []
    for it in U.py_items(os.path.join(tree, "elftools"), "elftools"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"], "doc": it["doc"],
                     "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    return U.classify_py(rows, [os.path.join(docs.tree, d) for d in ['doc']], False)


def expected_page(row):
    return None
