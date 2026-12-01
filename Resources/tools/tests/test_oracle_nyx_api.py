"""The nyx_api source oracle (Resources/tools/oracle/oracle_nyx_api.py): Nyx API oracle: everything a Nyx target / harness developer touches, from

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_nyx_api.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "nyx_api"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('config-key', 24, 8),
    ('define', 48, 24),
    ('field', 26, 25),
    ('function', 5, 2),
    ('packer-option', 30, 4),
    ('struct', 5, 5),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
