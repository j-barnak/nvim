"""The aya source oracle (Resources/tools/oracle/oracle_aya.py): Aya oracle (aya-v0.16.0, the newest release :Docs lists): every module-level

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_aya.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "aya"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('enum', 63, 57),
    ('fn', 51, 45),
    ('mod', 72, 0),
    ('struct', 167, 115),
    ('trait', 15, 7),
    ('type', 7, 6),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
