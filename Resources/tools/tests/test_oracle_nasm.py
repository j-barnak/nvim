"""The nasm source oracle (Resources/tools/oracle/oracle_nasm.py): NASM oracle (nasm-3.02: the manual :Docs froze is nasm.us/docs/3.02): from

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_nasm.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "nasm"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('directive', 55, 54),
    ('format', 16, 16),
    ('insn', 1674, 1674),
    ('option', 20, 19),
    ('preproc', 107, 52),
    ('stdmac', 218, 80),
    ('warning', 62, 62),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
