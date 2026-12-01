"""Selector / recipe tests for the sets_a doc sets (one class per set).

Run:  cd ~/.config/nvim && python3 -m unittest discover -s Resources/tools/tests -p 'test_sets_a*.py' -v
Fixtures: fixtures/sets_a/<set>__<case>.{html,json,md[,anc]}; the machinery
and the json fields are documented in test_sets_a_base.py.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_sets_a_base as base  # noqa: E402

SETS = """abs advanced-frida-8ksec afl-under-the-hood aflpp-articles
algorithmica-hpc android-8ksec angr-docs arm64-exploitation-8ksec astra
bashguide binary-exploitation-dojo binja-dev-docs binja-user-docs bochs-docs
bootloader-articles browser-engineering c10k capstone-docs cgroups-lwn
coding-for-ssds cryptocoding cryptopals decompilation-wiki dioxus-guide docker
drgn-docs dynamorio-docs""".split()

for _name in SETS:
    _cls = type("Set_" + re.sub(r"\W", "_", _name), (unittest.TestCase,),
                {"maxDiff": None})
    base.make_tests(_cls, {_name})
    globals()[_cls.__name__] = _cls
del _cls, _name



# -- clean-only fixtures (no HTML stage) -------------------------------------
# fixtures/sets_a/gitbookmd/<case>.{src.md,json,md}: a GitBook page fetched as
# its own markdown (page URL + ".md"); only "webextract.py clean" runs on it.
import json  # noqa: E402
import subprocess  # noqa: E402
import util  # noqa: E402

_CLEAN_DIR = os.path.join(util.FIXTURES, base.AREA, "gitbookmd")


def _clean_case(case):
    with open(os.path.join(_CLEAN_DIR, case + ".json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    with open(os.path.join(_CLEAN_DIR, case + ".src.md"), encoding="utf-8") as fh:
        src = fh.read()
    with open(os.path.join(_CLEAN_DIR, case + ".md"), encoding="utf-8") as fh:
        gold = fh.read()
    p = subprocess.run([sys.executable, os.path.join(util.TOOLS, "webextract.py"),
                        "clean", "", "", meta.get("clopts", "")],
                       input=src.encode("utf-8"), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[-300:])
    md = p.stdout.decode("utf-8")
    if util.docsbuild.mdnorm is not None:
        md, _ = util.docsbuild.mdnorm.normalise(md)
    return meta, md.rstrip("\n") + "\n", gold


class Set_binary_exploitation_dojo_gitbookmd(unittest.TestCase):
    maxDiff = None


if os.path.isdir(_CLEAN_DIR):
    for _f in sorted(os.listdir(_CLEAN_DIR)):
        if not _f.endswith(".json"):
            continue
        _case = _f[:-5]
        _safe = re.sub(r"\W", "_", _case)

        def _golden(self, case=_case):
            _m, md, gold = _clean_case(case)
            self.assertEqual(md, gold)

        def _universal(self, case=_case):
            _m, md, _g = _clean_case(case)
            self.assertEqual([], util.universal_problems(md)[:20])

        def _chrome(self, case=_case):
            meta, md, _g = _clean_case(case)
            self.assertEqual([], [s for s in meta.get("absent", []) if s in md])
            self.assertEqual([], [s for s in meta.get("present", []) if s not in md])

        setattr(Set_binary_exploitation_dojo_gitbookmd, "test_golden_" + _safe, _golden)
        setattr(Set_binary_exploitation_dojo_gitbookmd, "test_universal_" + _safe, _universal)
        setattr(Set_binary_exploitation_dojo_gitbookmd, "test_chrome_" + _safe, _chrome)

if __name__ == "__main__":
    unittest.main()
