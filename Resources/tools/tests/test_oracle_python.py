"""The python source oracle (Resources/tools/oracle/oracle_python.py), every version /
variant it lists (see oracle_rest_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_python.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
from oracle_rest_tests import make_tests  # noqa: E402
import oracle_rest_run  # noqa: E402

MODULE = "python"
PROJECTS = [v.PROJECT for v in oracle_rest_run.variants(MODULE)]
# (kind prefix, at least this many names per project, at least this many documented)
MIN_COUNTS = [('py:function', 1500, 1500), ('py:class', 700, 700), ('c:function', 900, 900),
              # the source side: Lib/ public defs + class members, C method/member/getset tables
              ('py:src-', 1300, 40), ('py:c-', 300, 60)]

Extraction, Documented, SourceOnly = make_tests(MODULE, PROJECTS, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
