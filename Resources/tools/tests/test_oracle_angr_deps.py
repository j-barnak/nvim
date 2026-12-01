"""The angr-deps source oracle (Resources/tools/oracle/oracle_angr_deps.py): the public
API of cle / archinfo / pyvex at v10.0.7 (the versions angr v10.0.7 pins)
and of the claripy angr bundles; the names the angr docs write must be
found in :Docs angr, the rest is source-only (their references are separate
docs.angr.io projects :Docs does not carry).

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_angr_deps.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "angr-deps"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('class', 360, 10),
    ('function', 200, 40),
    ('method', 850, 0),
    ('module', 140, 3),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
