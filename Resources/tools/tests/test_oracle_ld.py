"""The ld source oracle (Resources/tools/oracle/oracle_ld.py): GNU ld oracle (binutils-2_47): from the source at the tag

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_ld.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "ld"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('option', 177, 165),
    ('script-command', 92, 82),
    ('short-option', 33, 31),
    ('z-keyword', 38, 38),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
