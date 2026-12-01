"""The bcc source oracle (Resources/tools/oracle/oracle_bcc.py): BCC oracle (v0.37.0): from the source at the tag

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_bcc.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "bcc"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('class', 49, 3),
    ('function', 17, 0),
    ('macro', 114, 30),
    ('method', 123, 45),
    ('tool', 94, 94),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
