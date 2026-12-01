"""The make source oracle (Resources/tools/oracle/oracle_make.py): GNU Make oracle (make 4.4.1, the release :Docs' man page and the system

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_make.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "make"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('directive', 17, 17),
    ('function', 36, 35),
    ('option', 26, 23),
    ('special-target', 21, 20),
    ('variable', 16, 15),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
