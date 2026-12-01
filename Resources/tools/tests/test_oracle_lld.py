"""The lld source oracle (Resources/tools/oracle/oracle_lld.py): lld (ELF) oracle (llvmorg-23.1.6): every option of lld/ELF/Options.td -

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_lld.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "lld"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('option', 245, 159),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
