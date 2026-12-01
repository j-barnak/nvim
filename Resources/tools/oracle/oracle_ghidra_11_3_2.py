"""Ghidra 11.3.2 Java API oracle: see oracle_ghidra_common.py (public types of
the javadoc'd modules at tag Ghidra_11.3.2_build, plus the FlatProgramAPI / GhidraScript
scripting methods), checked against `:DocsGrep ghidra/Ghidra_11.3.2_build` (the converted
API javadoc of that release).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_ghidra_common as G  # noqa: E402

PROJECT = "ghidra_11_3_2"
SCOPE = "ghidra/Ghidra_11.3.2_build"
TAG = "Ghidra_11.3.2_build"


def version():
    return "11.3.2"


def tree():
    return G.tree(TAG)


def extract(tree):
    return G.extract(tree)


def classify(rows, docs):
    return G.classify(rows, docs)


def expected_page(row):
    return r"ghidra/Ghidra_11.3.2_build/api/"
