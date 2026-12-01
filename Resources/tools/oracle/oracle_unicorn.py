"""Unicorn oracle (2.1.4, the version :Docs shows): every declaration of the
public headers include/unicorn/*.h at the tag - functions, macros, structs, enums,
typedefs and every enumerator (instruction / register / mode / error ids).
documented  = a comment documents the declaration in the header (the
              reference :Docs builds, unicorn/2.1.4/api, is generated from these
              headers): need=def, and the :DocsSymbol row must be first;
              or the project's docs/ / README name it (need=mention)
source-only = declared, never documented
Checked against `:DocsGrep unicorn`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "unicorn"
SCOPE = "unicorn"
TAG = "2.1.4"


def version():
    return TAG


def tree():
    return U.src_tree("unicorn", "https://github.com/unicorn-engine/unicorn", TAG, ["/include/", "/docs/", "/README.md", "/bindings/python/"])


def extract(tree):
    return U.header_rows(tree, ["include/unicorn/*.h"], ('UNICORN_EXPORT', 'UNICORN_DEPRECATED',))


def classify(rows, docs):
    return U.classify_header_rows(rows, [os.path.join(docs.tree, "docs"), os.path.join(docs.tree, "README.md")])


def expected_page(row):
    return r"unicorn/"
