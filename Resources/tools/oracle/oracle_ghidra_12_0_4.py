"""Ghidra 12.0.4 Java API oracle: see oracle_ghidra_common.py (public types of
the javadoc'd modules at tag Ghidra_12.0.4_build, plus the FlatProgramAPI / GhidraScript
scripting methods), checked against `:DocsGrep ghidra/Ghidra_12.0.4_build` (the converted
API javadoc of that release).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_ghidra_common as G  # noqa: E402

PROJECT = "ghidra_12_0_4"
SCOPE = "ghidra/Ghidra_12.0.4_build"
TAG = "Ghidra_12.0.4_build"


def version():
    return "12.0.4"


def tree():
    return G.tree(TAG)


def extract(tree):
    return G.extract(tree)


def classify(rows, docs):
    return G.classify(rows, docs)


def expected_page(row):
    return r"ghidra/Ghidra_12.0.4_build/api/"
