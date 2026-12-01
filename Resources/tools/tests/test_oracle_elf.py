"""The elf source oracle (Resources/tools/oracle/oracle_elf.py): ELF oracle: the generic (gABI) constants of glibc-2.42's elf/elf.h - ET_,

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_elf.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "elf"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('DT', 140, 23),
    ('EI', 9, 8),
    ('ELFMA', 4, 3),
    ('ELFOSABI', 14, 0),
    ('EM', 165, 7),
    ('ET', 9, 6),
    ('PF', 16, 3),
    ('PT', 45, 8),
    ('SHF', 28, 3),
    ('SHN', 17, 6),
    ('SHT', 78, 14),
    ('STB', 9, 4),
    ('STT', 17, 6),
    ('VER', 8, 0),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
