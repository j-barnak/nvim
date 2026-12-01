"""The ghidra_12_0_4 source oracle (Resources/tools/oracle/oracle_ghidra_12_0_4.py): Ghidra 12.0.4 Java API oracle: see oracle_ghidra_common.py (public types of

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_ghidra_12_0_4.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "ghidra_12_0_4"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('class', 8546, 5972),
    ('enum', 341, 243),
    ('interface', 1212, 1109),
    ('method', 205, 197),
    ('record', 117, 108),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
