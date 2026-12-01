"""The kafl source oracle (Resources/tools/oracle/oracle_kafl.py): kAFL oracle (kafl.fuzzer master, the fuzzer frontend the kAFL docs

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_kafl.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "kafl"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('config', 18, 18),
    ('option', 37, 34),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
