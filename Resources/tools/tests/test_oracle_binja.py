"""The binja source oracle (Resources/tools/oracle/oracle_binja.py): Binja oracle (stable/6.0.10905: the newest stable release; the docs :Docs froze are the current binary.ninja sites): the public Python API of `binaryninja` from the source at

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_binja.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "binja"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('class', 793, 217),
    ('function', 160, 139),
    ('method', 4020, 2250),
    ('module', 71, 3),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
