"""The ghidra_11_4_3 source oracle (Resources/tools/oracle/oracle_ghidra_11_4_3.py): Ghidra 11.4.3 Java API oracle: see oracle_ghidra_common.py (public types of

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_ghidra_11_4_3.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "ghidra_11_4_3"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('class', 8363, 5312),
    ('enum', 333, 195),
    ('interface', 1201, 834),
    ('method', 204, 196),
    ('record', 117, 93),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
