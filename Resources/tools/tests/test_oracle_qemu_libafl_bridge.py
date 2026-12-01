"""The qemu_libafl_bridge source oracle (Resources/tools/oracle/oracle_qemu_libafl_bridge.py): qemu-libafl-bridge oracle (master): the README-level topics of the companion repository

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_qemu_libafl_bridge.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "qemu_libafl_bridge"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
