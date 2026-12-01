"""The dwarf source oracle (Resources/tools/oracle/oracle_dwarf.py): DWARF oracle: every DW_TAG_ / DW_AT_ / DW_FORM_ / DW_OP_ / DW_ATE_ / DW_LANG_ /

Asserts (see oracle_project_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, and minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_dwarf.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle_project_tests import make_tests  # noqa: E402

PROJECT = "dwarf"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ('CC', 9, 4),
    ('DS', 4, 4),
    ('DW_AT', 194, 55),
    ('DW_ATE', 32, 9),
    ('DW_CFA', 29, 7),
    ('DW_FORM', 41, 19),
    ('DW_IDX', 9, 0),
    ('DW_OP', 169, 17),
    ('DW_TAG', 83, 59),
    ('DW_UT', 6, 0),
    ('END', 4, 2),
    ('LANG', 68, 21),
    ('LLE', 12, 8),
    ('LNAME', 42, 0),
    ('LNCT', 6, 4),
    ('LNE', 18, 3),
    ('LNS', 11, 10),
    ('MACINFO', 4, 0),
    ('MACRO', 23, 10),
    ('RLE', 7, 7),
    ('SECT', 16, 0),
]

Extraction, Documented, SourceOnly = make_tests(PROJECT, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
