"""The drgn source oracle (Resources/tools/oracle/oracle_drgn.py): Drgn oracle (v0.3.0): the public Python API of `drgn` from the source at

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_drgn.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "drgn"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('class', 20, 17),
    ('function', 424, 424),
    ('method', 20, 17),
    ('module', 67, 66),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
