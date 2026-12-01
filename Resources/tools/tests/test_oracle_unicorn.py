"""The unicorn source oracle (Resources/tools/oracle/oracle_unicorn.py): Unicorn oracle (2.1.4, the version :Docs shows): every declaration of the

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_unicorn.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "unicorn"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('enum', 34, 33),
    ('enumerator', 3193, 239),
    ('function', 41, 40),
    ('macro', 114, 23),
    ('struct', 6, 5),
    ('typedef', 35, 18),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
