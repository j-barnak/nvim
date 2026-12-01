"""The aflpp source oracle (Resources/tools/oracle/oracle_aflpp.py): AFL++ oracle (v5.03c, the release :Docs shows): from the source at the tag

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_aflpp.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "aflpp"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('custom-mutator-api', 16, 14),
    ('env', 293, 252),
    ('option', 150, 125),
    ('tool:afl-cc', 12, 4),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
