"""The syzkaller source oracle (Resources/tools/oracle/oracle_syzkaller.py): syzkaller oracle (master, what :Docs shows): from the source

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_syzkaller.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "syzkaller"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('attribute', 8, 8),
    ('config', 61, 31),
    ('type', 40, 35),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
