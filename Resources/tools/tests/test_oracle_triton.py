"""The triton source oracle (Resources/tools/oracle/oracle_triton.py): Triton oracle (v0.9, the release :Docs lists): the Python API of the

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_triton.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "triton"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('method', 253, 250),
    ('namespace', 15, 15),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
