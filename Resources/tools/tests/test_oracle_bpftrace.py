"""The bpftrace source oracle (Resources/tools/oracle/oracle_bpftrace.py): bpftrace oracle (v0.27.1, the version :Docs shows): from the source at the tag

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_bpftrace.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "bpftrace"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('builtin', 27, 21),
    ('config', 21, 18),
    ('env', 7, 4),
    ('function', 94, 89),
    ('option', 27, 17),
    ('probe', 18, 18),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
