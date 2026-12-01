"""The libafl source oracle (Resources/tools/oracle/oracle_libafl.py): LibAFL oracle (0.16.1, the release :Docs shows; the clone carries the real

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_libafl.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "libafl"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('enum', 86, 45),
    ('fn', 425, 338),
    ('macro', 18, 13),
    ('struct', 543, 400),
    ('trait', 142, 126),
    ('type', 76, 57),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
