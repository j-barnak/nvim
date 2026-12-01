"""The dynamorio source oracle (Resources/tools/oracle/oracle_dynamorio.py): DynamoRIO oracle (release_11.3.0, the release :Docs lists): every public

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_dynamorio.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "dynamorio"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('function', 939, 863),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
