"""The llvm source oracle (Resources/tools/oracle/oracle_llvm.py): LLVM oracle (llvmorg-23.1.6): every new-pass-manager pass name of

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_llvm.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "llvm"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('cgscc_pass', 7, 2),
    ('function_alias_analysis', 4, 2),
    ('function_analysis', 29, 12),
    ('function_pass', 133, 50),
    ('loop_pass', 17, 5),
    ('module_analysis', 20, 3),
    ('module_pass', 115, 35),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
