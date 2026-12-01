"""The cppreference_std source oracle (Resources/tools/oracle/oracle_cppreference_std.py):
the C++ working draft n5054 (C++26) library index and the C23 draft N3220
Annex B names that cppreference-doc's index lacks, checked against :Docs
cppreference: every name with a :Docs page is found, the rest is reported
(NOT_UPSTREAM candidates), minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_cppreference_std.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
from oracle_rest_tests import make_tests  # noqa: E402
import oracle_rest_run  # noqa: E402

MODULE = "cppreference_std"
PROJECTS = [v.PROJECT for v in oracle_rest_run.variants(MODULE)]
# (kind prefix, at least this many names per project, at least this many documented)
MIN_COUNTS = [('c++std:global', 900, 500), ('c++std:member', 800, 300), ('c23:', 700, 180)]

Extraction, Documented, SourceOnly = make_tests(MODULE, PROJECTS, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
