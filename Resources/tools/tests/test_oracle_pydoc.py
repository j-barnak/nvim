"""The pydoc source oracle (Resources/tools/oracle/oracle_pydoc.py), every version /
variant it lists (see oracle_rest_tests.py): 100% of documented-upstream names
found through the real :DocsGrep / :DocsSymbol / :DocsFile code paths, the
"No match" pointer for source-only names, minimum extraction counts.
Run:  python3 -m unittest Resources/tools/tests/test_oracle_pydoc.py -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oracle"))
from oracle_rest_tests import make_tests  # noqa: E402
import oracle_rest_run  # noqa: E402

MODULE = "pydoc"
PROJECTS = [v.PROJECT for v in oracle_rest_run.variants(MODULE)]
# (kind prefix, at least this many names per project, at least this many documented)
MIN_COUNTS = [('module', 50, 50), ('name', 500, 500)]

Extraction, Documented, SourceOnly = make_tests(MODULE, PROJECTS, MIN_COUNTS)



class Inventory(unittest.TestCase):
    """The browser's inventory (M._pydoc_index of the system interpreter)
    lists exactly the distributions importlib.metadata reports for it, at
    the installed versions, and every module of a checked distribution."""

    def test_distributions_match_importlib_metadata(self):
        import json
        import subprocess
        import oracle_common as C
        import oracle_pydoc as P
        truth = json.loads(subprocess.run([P.PY, "-I", "-c", (
            "import importlib.metadata as m, json; print(json.dumps(sorted({(d.metadata['Name'] or '').lower() + "
            "'==' + (d.metadata['Version'] or d.version) for d in m.distributions() if d.metadata['Name']})))")],
            capture_output=True, text=True, timeout=300).stdout)
        out, _err = C.nvim_lua('vim.notify = function() end\nlocal idx = require("config.docs")._pydoc_index(%s)\n'
                               'local r = {}\nfor _, d in ipairs(idx.dists) do r[#r + 1] = d.name:lower() .. "==" .. d.version end\n'
                               'io.stdout:write(vim.json.encode(r))' % json.dumps(P.PY))
        got = set(json.loads(out[out.index("["):]))
        self.assertEqual(sorted(set(truth) - got)[:30], [], "installed but not in the browser")
        self.assertEqual(sorted(got - set(truth))[:30], [], "in the browser but not installed")


if __name__ == "__main__":
    import unittest
    unittest.main()
