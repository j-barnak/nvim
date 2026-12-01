"""The libbpf source oracle (Resources/tools/oracle/oracle_libbpf.py): libbpf oracle: every exported symbol (src/libbpf.map, all LIBBPF_x.y

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_libbpf.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "libbpf"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('enum', 13, 6),
    ('enumerator', 58, 34),
    ('export', 333, 116),
    ('function', 25, 5),
    ('macro', 131, 55),
    ('struct', 57, 3),
    ('typedef', 8, 2),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
