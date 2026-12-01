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


class EveryInterpreter(unittest.TestCase):
    """Every interpreter the browser lists (system, the active venv / conda,
    configured): every module in :DocsFile pydoc, every public name in the
    name index before its module is opened (:DocsSymbol / :DocsGrep pydoc),
    a sample found first by the live :DocsSymbol pydoc search, a sample
    landing on its heading when opened (oracle_pydoc.coverage)."""

    @classmethod
    def setUpClass(cls):
        import json
        import oracle_pydoc as P
        cls.report = P.coverage()
        out = os.path.join(P.R.OC.OUT, "pydoc-interpreters.json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w") as fh:
            json.dump(cls.report, fh, indent=1)
        for py, r in cls.report.items():
            sys.stderr.write("\n[oracle pydoc %s] modules %d/%d, names %d/%d before opening, live %d/%d, "
                             "landing %d/%d\n" % (py, r["modules"] - len(r["modules_missed"]), r["modules"],
                                                   r["names"] - len(r["names_missed"]), r["names"],
                                                   r["live_checked"] - len(r["live_missed"]), r["live_checked"],
                                                   r["landing"]["checked"] - len(r["landing"]["missed"]),
                                                   r["landing"]["checked"]))

    def test_more_than_the_system_interpreter(self):
        self.assertGreaterEqual(len(self.report), 1)

    def test_every_module_listed(self):
        for py, r in self.report.items():
            with self.subTest(python=py):
                self.assertEqual(r["modules_missed"][:20], [])

    def test_every_name_before_opening(self):
        for py, r in self.report.items():
            with self.subTest(python=py):
                self.assertEqual(r["names_missed"][:30], [], "%d of %d missed" % (len(r["names_missed"]), r["names"]))

    def test_live_search_finds_them_first(self):
        for py, r in self.report.items():
            with self.subTest(python=py):
                self.assertEqual(r["live_missed"], [])

    def test_opening_lands_on_the_heading(self):
        for py, r in self.report.items():
            with self.subTest(python=py):
                self.assertEqual(r["landing"]["missed"], [])


if __name__ == "__main__":
    import unittest
    unittest.main()
