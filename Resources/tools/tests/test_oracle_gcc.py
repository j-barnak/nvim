"""The gcc source oracle (Resources/tools/oracle/oracle_gcc.py): GCC oracle (GCC 16.2.0: the manual :Docs froze is gcc.gnu.org/onlinedocs/gcc-16.2.0):

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_gcc.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "gcc"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('attribute', 129, 121),
    ('builtin', 967, 222),
    ('option', 1522, 1343),
    ('param', 269, 266),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
