"""The lldb source oracle (Resources/tools/oracle/oracle_lldb.py): lldb oracle (llvmorg-23.1.6 source; :Docs shows the lldb site built from

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_lldb.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "lldb"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('command', 246, 117),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
