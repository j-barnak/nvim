"""The unicornafl source oracle (Resources/tools/oracle/oracle_unicornafl.py): unicornafl oracle (2.1.0): the README-level topics of the companion repository

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_unicornafl.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "unicornafl"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('heading', 8, 8),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
