"""The keystone source oracle (Resources/tools/oracle/oracle_keystone.py): Keystone oracle (0.9.2, the version :Docs shows): every declaration of the

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_keystone.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "keystone"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('enum', 12, 4),
    ('enumerator', 99, 72),
    ('function', 8, 8),
    ('macro', 17, 4),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
