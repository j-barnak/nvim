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


def extract(tree):
    return U.header_rows(tree, ["include/capstone/*.h"], ('CAPSTONE_EXPORT', 'CAPSTONE_API', 'CAPSTONE_DEPRECATED',))


def classify(rows, docs):
    return U.classify_header_rows(rows, [os.path.join(docs.tree, "docs"), os.path.join(docs.tree, "README.md")])


def expected_page(row):
    return r"capstone/"
