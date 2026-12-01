"""The binutils source oracle (Resources/tools/oracle/oracle_binutils.py): GNU binutils programs oracle (binutils-2_47): every long option of

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_binutils.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "binutils"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('option', 280, 270),
    ('program', 12, 12),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
