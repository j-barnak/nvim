"""docs_ui_smoke.py (the tmux UI smoke per :Docs entry): its screen parsing,
one entry end to end, a planted failure reported, and every child (nvim,
the private tmux server) killed on SIGINT.

  python3 -m unittest Resources/tools/tests/test_docs_ui_smoke.py -v

Uses private tmux servers (tmux -L docsui-<pid>-<n>) only.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import docs_check_common as K  # noqa: E402
import docs_ui_smoke as UI  # noqa: E402
from test_docs_src_invariants import token_procs  # noqa: E402

TOOL = os.path.join(TOOLS, "docs_ui_smoke.py")
SCREEN = """\
~   ╭──────────────────────────────┬──────── Chapter 3 ────────╮
~   │Docs grep (nasm)> resb    9/9 │  dw byte (?,44)            │
~   │───────────────────────────── │                            │
~   │▌ [nasm-docs] Chapter 3  RESB │### 3.2.2. RESB and Friends │
~   ╰──────────────────────────────┴────────────────────────────╯
"""


def servers(pid):
    d = os.path.join(os.environ.get("TMUX_TMPDIR") or "/tmp", "tmux-%d" % os.getuid())
    try:
        return [x for x in os.listdir(d) if x.startswith("docsui-%d-" % pid)]
    except OSError:
        return []


class Units(unittest.TestCase):
    def test_preview_text(self):
        pv = UI.preview_text(SCREEN)
        self.assertIn("RESB and Friends", pv)
        self.assertIn("dw byte", pv)
        self.assertEqual(UI.preview_text(SCREEN.replace("┬", "─")), "")

    def test_query_for(self):
        self.assertEqual(UI.query_for("Chapter 1: Introduction"), "Chapter")
        self.assertEqual(UI.query_for("[nasm-docs] Manual 3.02  (x)"), "Manual")


@unittest.skipUnless(shutil.which("tmux"), "tmux")
class EndToEnd(unittest.TestCase):
    def run_tool(self, *args, timeout=900):
        out = tempfile.mkdtemp(prefix="uitest-")
        self.addCleanup(shutil.rmtree, out, True)
        p = subprocess.run([sys.executable, TOOL, "--jobs", "1", "--seed", "3", "--out", out] + list(args),
                           capture_output=True, text=True, timeout=timeout)
        return p, out

    def test_nasm(self):
        p, out = self.run_tool("--entry", "nasm")
        d = json.load(open(os.path.join(out, "nasm.json")))
        c = d["checks"]["UI"]
        self.assertEqual(d["key"], "nasm")
        self.assertTrue(d["complete"], d)
        self.assertGreaterEqual(c["passed"], 10, c)
        self.assertEqual(c["failures"], [], c)
        self.assertEqual(token_procs("uismoke"), [], "children left running")

    def test_planted_failure(self):
        """An entry :Docs does not have: ui.open is reported red."""
        p, out = self.run_tool("--entry", "no-such-entry-xyz", "--timeout", "200")
        d = json.load(open(os.path.join(out, "no-such-entry-xyz.json")))
        ids = [f["id"] for f in d["checks"]["UI"]["failures"]]
        self.assertIn("ui.open", ids, d)
        self.assertEqual(p.returncode, 1)

    def test_sigint_kills_children(self):
        out = tempfile.mkdtemp(prefix="uitest-")
        self.addCleanup(shutil.rmtree, out, True)
        p = subprocess.Popen([sys.executable, TOOL, "--entry", "nasm", "--jobs", "1", "--out", out],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        t0 = time.time()
        seen = []
        while time.time() - t0 < 120 and p.poll() is None:
            seen = servers(p.pid)
            kids = [k for k in token_procs("uismoke%d." % p.pid) if k != p.pid]
            if seen and kids:
                break
            time.sleep(0.5)
        self.assertIsNone(p.poll(), "the tool finished before its tmux server was seen")
        self.assertTrue(seen, "no private tmux server")
        time.sleep(2)
        os.kill(p.pid, signal.SIGINT)
        self.assertEqual(p.wait(60), 130)
        time.sleep(1.0)
        for s in seen:
            r = subprocess.run(["tmux", "-L", s, "ls"], capture_output=True)
            self.assertNotEqual(r.returncode, 0, "tmux server %s survived SIGINT" % s)
        self.assertEqual(servers(p.pid), [], "tmux socket files left")
        self.assertEqual(token_procs("uismoke%d." % p.pid), [], "children survived SIGINT")


if __name__ == "__main__":
    unittest.main()
