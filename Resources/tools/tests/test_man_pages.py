"""Every man page of the :Docs viewer, verified by Resources/tools/man_verify.py
(inventory, render, content, index/symbols, search, viewer, pickers; every
page, no sampling except the brief's seeded 20% phrase probe).

The test reads man_verify's result.json when it is fresh (computed against
the current index.tsv / symbols.tsv / docs.lua / search.lua and complete);
otherwise it runs the fast checks itself (inventory, content, index, pickers)
and fails the slow ones as STALE with the command to re-run:

    python3 Resources/tools/man_verify.py run            # everything (hours on a loaded box)
    python3 Resources/tools/man_verify.py run --only search --only viewer
    python3 -m unittest Resources/tools/tests/test_man_pages.py -v

MAN_VERIFY_RUN=1 makes the test run the whole verifier first.
Zero defects are allowed except the ALLOW list below, each with its reason.
"""
import json
import os
import re
import subprocess
import sys
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
import man_verify as MV  # noqa: E402

# (owner, check, page regex, what regex) -> reason. Only things that are
# not :Docs defects: the installed source itself is broken, or the text is
# the page's own literal content.
ALLOW = [
    (("build", "render|inventory", r"^man\(7\)$", r"renders empty|cannot render"),
     "man.7 is `.so man7/groff_man.7`, and groff_man.7 is not installed (package groff, not groff-base); "
     "plain `man 7 man` fails the same way: 'No manual entry'"),
    (("build", "render|inventory", r"^git-clang-format(-21)?\(1\)$", r"renders empty|cannot render"),
     "clang-format-21 ships git-clang-format-21.1.gz as an empty gzip (20 bytes, 0 bytes of roff); "
     "git-clang-format.1.gz is a symlink to it; plain `man` prints nothing either"),
    (("build", "render|inventory", r".*", r"source cannot render \(dangling-link\)"),
     "a symlink whose target package is not installed (Debian alternatives / split packages): "
     "plain `man` cannot show it either"),
    (("build", "render", r".*", r"render prints errors"),
     "informational only when the stored text equals the fresh render: troff complaints about the "
     "source (see the report's warnings list); a wrong page shows up as a render/content defect"),
    (("upstream", "content", r".*", r".*"),
     "UPSTREAM: the page's own look (a leading blank line, a mixed-case 'Name' heading, a long example "
     "line groff cannot break, a tbl table the source lays out ragged, literal backslash text): allowed "
     "only for pages whose stored text is byte-identical to man's own render (no render defect), "
     "i.e. `man` shows exactly the same; listed in the report for the package owners"),
]


def render_bad_pages():
    p = MV.load_json("render.json") or {}
    return {d["page"] for d in p.get("defects", []) if d["what"].startswith("stored text differs")}


def allowed(d, _bad=[]):
    if not _bad:
        _bad.append(render_bad_pages())
    if d["owner"] == "upstream" and d["page"] in _bad[0]:
        return False
    for (owner, check, page, what), _why in ALLOW:
        if d["owner"] == owner and re.search(check, d["check"]) and re.search(page, d["page"]) \
                and re.search(what, d["what"]):
            return True
    return False


def load(check):
    return MV.load_json(check + ".json")


def fresh(check, part):
    st = MV.state_stamp()
    if not part:
        return False, "%s: never run" % check
    ps = part.get("stamp") or {}
    keys = {"index": ["index", "symbols"], "content": ["index"], "inventory": ["index"], "render": ["index"],
            "search": ["index", "search.lua"], "viewer": ["index", "docs.lua"], "pickers": ["index", "docs.lua"]}[check]
    for k in keys:
        if ps.get(k) != st.get(k):
            return False, "%s: stale (%s changed since the run)" % (check, k)
    if not part.get("complete", True):
        return False, "%s: incomplete (%s)" % (check, {k: v for k, v in part["stats"].items() if "not" in k or "stale" in k})
    return True, ""


class ManPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("MAN_VERIFY_RUN"):
            subprocess.run([sys.executable, os.path.join(TOOLS, "man_verify.py"), "run"], check=False)
        # the fast checks are always recomputed when stale
        for c in ("inventory", "content", "index"):
            ok, _ = fresh(c, load(c))
            if not ok:
                subprocess.run([sys.executable, os.path.join(TOOLS, "man_verify.py"), "run", "--only", c], check=False)

    def _check(self, check):
        part = load(check)
        ok, why = fresh(check, part)
        if not ok:
            self.fail("STALE: %s; re-run: python3 Resources/tools/man_verify.py run --only %s" % (why, check))
        bad = [d for d in part["defects"] if not allowed(d)]
        msg = "\n".join("[%s/%s] %s: %s -- %s" % (d["owner"], d["check"], d["page"], d["what"], d["evidence"][:200])
                        for d in bad[:60])
        self.assertEqual(len(bad), 0, "%d %s defects (report: %s):\n%s" % (len(bad), check, MV.REPORT, msg))

    def test_inventory(self):
        self._check("inventory")

    def test_render(self):
        self._check("render")

    def test_content(self):
        self._check("content")

    def test_index_and_symbols(self):
        self._check("index")

    def test_search(self):
        self._check("search")

    def test_viewer(self):
        self._check("viewer")

    def test_pickers(self):
        self._check("pickers")

    def test_allow_list_is_used(self):
        """Every allow-list entry still matches something (no dead excuses)."""
        allx = []
        for c in MV.CHECKS:
            p = load(c)
            if p:
                allx += p["defects"]
        if not allx:
            self.skipTest("no results yet")
        for (owner, check, page, what), why in ALLOW:
            hit = any(d["owner"] == owner and re.search(check, d["check"]) and re.search(page, d["page"])
                      and re.search(what, d["what"]) for d in allx)
            if not hit and not why.startswith("UPSTREAM"):
                self.fail("allow-list entry matches nothing any more: %s (%s)" % ((owner, check, page, what), why))


if __name__ == "__main__":
    unittest.main()
