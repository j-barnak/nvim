"""The glibc source oracle (Resources/tools/oracle/oracle_glibc.py): glibc oracle (glibc-2.42: the newest release, which the "latest" manual

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_glibc.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "glibc"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('symbol', 3038, 1447),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
