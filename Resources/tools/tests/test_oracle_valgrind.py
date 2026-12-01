"""The valgrind source oracle (Resources/tools/oracle/oracle_valgrind.py): Valgrind oracle (VALGRIND_3_26_0: the current release, which the frozen

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_valgrind.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "valgrind"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('client-request', 93, 54),
    ('option', 208, 173),
    ('tool', 9, 9),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
