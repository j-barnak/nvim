"""Online parity of :Docs, from the latest docs_parity.py results.

    python3 Resources/tools/docs_parity.py --all          # refresh the results
    python3 -m unittest discover -s Resources/tools/tests -p 'test_parity.py' -v

For every target docs_parity.py has checked (<results>/<target>.json; results
= $DOCS_PARITY_DIR/parity, default the session scratchpad's parity/), one test
class asserts:

  inventory   the upstream inventory could be read (no inventory error)
  missing     zero pages the upstream site publishes are missing from :Docs
  coverage    every compared page holds >= 99% of the upstream article's
              words, in order
  code        no upstream code block is missing, changed or left unfenced
  pages       no page failed to compare (upstream unavailable, our file gone)

Exceptions are explicit, one by one, with the reason, in ALLOW below: pages
that are not documents (redirect stubs, search, genindex, a README image
folder), or text upstream that is not article text and that the comparison
cannot tell from it. Nothing is fetched here; a target without results is not
tested (run docs_parity.py first).
"""
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRATCH = os.environ.get("DOCS_PARITY_DIR") or \
    "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
RESULTS = os.path.join(SCRATCH, "parity")
THRESH = 0.99

# target -> {"missing": {url: reason}, "coverage": {url: reason},
#            "code": {url: reason}, "pages": {url: reason}}
ALLOW = {
    "qiling-docs": {
        "missing": {
            "https://docs.qiling.io/en/latest/img/readme/":
                "an image folder's README the MkDocs search index lists; not a page of the docs",
        },
    },
    "frida-docs": {
        "missing": {
            "https://frida.re/docs/": "a 'Redirecting...' stub to /docs/home/, which the set has",
        },
    },
}

# tree targets whose checkout may lag its branch (reason)
ALLOW_STALE_REF = {}


def _load():
    out = {}
    if not os.path.isdir(RESULTS):
        return out
    for fn in sorted(os.listdir(RESULTS)):
        if fn.endswith(".json"):
            try:
                with open(os.path.join(RESULTS, fn), encoding="utf-8") as fh:
                    d = json.load(fh)
                out[d["target"]] = d
            except Exception:
                pass
    return out


RESULTS_BY_TARGET = _load()


def _allow(target, kind):
    return ALLOW.get(target, {}).get(kind, {})


class _Parity(object):
    target = None

    @property
    def r(self):
        return RESULTS_BY_TARGET[self.target]

    def test_inventory(self):
        self.assertFalse(self.r.get("inventory_error"),
                         "%s: upstream inventory unreadable: %s" % (self.target, self.r.get("inventory_error")))

    def test_no_missing_pages(self):
        allow = _allow(self.target, "missing")
        miss = [m["url"] for m in self.r["missing"] if m["url"] not in allow]
        self.assertEqual(miss, [], "%s: %d upstream pages missing from :Docs:\n  %s" % (
            self.target, len(miss), "\n  ".join(miss[:60])))

    def test_word_coverage(self):
        allow = _allow(self.target, "coverage")
        low = ["%s %.4f (%d words)" % (p["url"], p["coverage"], p.get("words", 0))
               for p in self.r["pages"]
               if "coverage" in p and p["coverage"] < THRESH and p["url"] not in allow]
        self.assertEqual(low, [], "%s: %d pages below %.0f%% word coverage:\n  %s" % (
            self.target, len(low), THRESH * 100, "\n  ".join(low[:60])))

    def test_code_blocks(self):
        allow = _allow(self.target, "code")
        bad = []
        for p in self.r["pages"]:
            c = p.get("code") or {}
            n = c.get("missing", 0) + c.get("changed", 0) + c.get("unfenced", 0)
            if n and p["url"] not in allow:
                bad.append("%s: %s" % (p["url"], ", ".join("%s %d" % kv for kv in sorted(c.items()))))
        self.assertEqual(bad, [], "%s: %d pages with code blocks missing/changed/unfenced:\n  %s" % (
            self.target, len(bad), "\n  ".join(bad[:60])))

    def test_checkout_current(self):
        """A git checkout (tree:...) sits at the commit its tag/branch has upstream."""
        if self.r.get("kind") != "tree":
            return
        self.assertFalse(self.r.get("stale_ref") and self.target not in ALLOW_STALE_REF,
                         "%s: %s" % (self.target, self.r.get("stale_ref")))

    def test_pages_compared(self):
        allow = _allow(self.target, "pages")
        err = ["%s: %s" % (p["url"], p["error"]) for p in self.r["pages"]
               if p.get("error") and p["url"] not in allow]
        self.assertEqual(err, [], "%s: %d pages could not be compared:\n  %s" % (
            self.target, len(err), "\n  ".join(err[:60])))


for _t in RESULTS_BY_TARGET:
    _name = "Parity_" + "".join(c if c.isalnum() else "_" for c in _t)
    globals()[_name] = type(_name, (_Parity, unittest.TestCase), {"target": _t})


class ParityResultsPresent(unittest.TestCase):
    def test_results_exist(self):
        if not RESULTS_BY_TARGET:
            self.skipTest("no docs_parity.py results in %s" % RESULTS)
        self.assertIn("pwntools-docs", RESULTS_BY_TARGET)


if __name__ == "__main__":
    unittest.main()
