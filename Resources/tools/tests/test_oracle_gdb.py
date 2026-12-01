"""The gdb source oracle (Resources/tools/oracle/oracle_gdb.py): GDB oracle (gdb-18.1-release: "Debugging with gdb", Tenth Edition, for gdb

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_gdb.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "gdb"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('alias', 104, 89),
    ('command', 453, 334),
    ('info', 72, 62),
    ('set', 312, 259),
    ('show', 342, 263),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
