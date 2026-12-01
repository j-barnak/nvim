"""The clang source oracle (Resources/tools/oracle/oracle_clang.py): Clang oracle (llvmorg-23.1.6, the release :Docs builds): from the source at the tag

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_clang.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "clang"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('attribute', 485, 390),
    ('builtin', 838, 264),
    ('option', 2617, 2195),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
