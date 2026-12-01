"""The kvm_nyx source oracle (Resources/tools/oracle/oracle_kvm_nyx.py): KVM-Nyx oracle (nyx-fuzz/KVM-Nyx master, the tree :Docs shows; it is Linux

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_kvm_nyx.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "kvm_nyx"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('exit-reason', 31, 0),
    ('heading', 6, 6),
    ('hypercall', 6, 0),
    ('ioctl', 30, 0),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
