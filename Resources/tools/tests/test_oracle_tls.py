"""The tls source oracle (Resources/tools/oracle/oracle_tls.py): TLS oracle: the thread-local-storage names of glibc-2.42's elf/elf.h -

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_tls.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "tls"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('386', 20, 18),
    ('390', 18, 18),
    ('ALPHA', 12, 12),
    ('IA64', 16, 16),
    ('SH', 7, 7),
    ('SPARC', 21, 21),
    ('X86', 9, 7),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
