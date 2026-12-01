"""The ebpf source oracle (Resources/tools/oracle/oracle_ebpf.py): eBPF oracle: the kernel's BPF interface at the version :Docs shows (v7.2):

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_ebpf.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "ebpf"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('attach_type', 55, 51),
    ('cmd', 36, 36),
    ('flag', 79, 50),
    ('helper', 189, 189),
    ('kfunc', 304, 171),
    ('link_type', 14, 0),
    ('map_type', 32, 30),
    ('prog_type', 29, 28),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
