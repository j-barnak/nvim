"""The capstone source oracle (Resources/tools/oracle/oracle_capstone.py): Capstone oracle (5.0.9, the version :Docs shows): every declaration of the

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_capstone.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "capstone"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('enum', 108, 93),
    ('enumerator', 13217, 760),
    ('function', 18, 18),
    ('macro', 165, 17),  # include guards (CAPSTONE_*_H) are not API since 2026-12-01: 168 extracted
    ('struct', 58, 49),
    ('typedef', 9, 2),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
