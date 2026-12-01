"""Grammar-Mutator oracle (master): the README-level topics of the companion repository
:Docs lists under AFL++ / Nyx - every heading of its upstream README / doc
files at the ref :Docs shows (the docs clone grammar-mutator/master is upstream's tree at
that ref).
documented  = a README/doc heading (need=def: the heading row must rank)
Checked against `:DocsGrep grammar-mutator`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "grammar_mutator"
SCOPE = "grammar-mutator"


def version():
    return "master"


def tree():
    return os.path.join(U.DOCS_DATA, "grammar-mutator/master")


def extract(tree):
    return U.readme_headings(tree)


def classify(rows, docs):
    for r in rows:
        r.update({"cls": "documented", "need": "def", "evidence": "upstream README/doc heading"})
    return rows


def expected_page(row):
    return None
