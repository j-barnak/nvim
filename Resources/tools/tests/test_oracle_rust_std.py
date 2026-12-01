"""The rust_std source oracle (Resources/tools/oracle/oracle_rust_std.py), every version /
variant it lists (rust-std: std + core/alloc/proc_macro/test from rustdoc JSON checked against the 1.100.1 source; rust-std-arch: the std::arch intrinsics, sampled; see oracle_rest_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_rust_std.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
from oracle_rest_tests import make_tests  # noqa: E402
import oracle_rest_run  # noqa: E402

MODULE = "rust_std"
PROJECTS = [v.PROJECT for v in oracle_rest_run.variants(MODULE)]
# (kind prefix, at least this many names per project, at least this many documented)
# (rust-std-arch is a sampled run of 2000 intrinsics: the counts hold for both)
MIN_COUNTS = [('rust:function', 400, 400), ('rust:', 1900, 1900)]

Extraction, Documented, SourceOnly = make_tests(MODULE, PROJECTS, MIN_COUNTS)

if __name__ == "__main__":
    import unittest
    unittest.main()
