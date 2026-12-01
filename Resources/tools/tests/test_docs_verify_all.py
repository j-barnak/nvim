"""docs_verify_all.py: the runner, the checklist format, and no detached children.

  Runner      two tiny entries (two small Books-menu books), only the cheap
              in-process / file checks (walker fixture + lint), into a temp
              output dir: CHECKLIST.md has the summary, one row per entry and
              every column; a walker failure is a ✗ linking to the entry's
              failure file, which lists the failing class and its examples;
              checklist.json carries status, cells and an owner per failure.
  Attribution a failure in a file covering several entries goes to the entry
              it names, else to all of them (shared).
  Children    SIGINT to the runner kills its whole tree, including a child
              that left the process group (setsid): nothing with the run's
              token survives.

Run:  python3 -m unittest Resources/tools/tests/test_docs_verify_all.py -v
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
CONFIG = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
import docs_verify_all as V  # noqa: E402

TINY = ["c10k", "cgroups-lwn"]


class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="dv-test-")
        walk = os.path.join(cls.tmp, "walk")
        os.makedirs(walk)
        # the walker result of the second entry has a failure, the first is clean
        with open(os.path.join(walk, V.walk_slug("books@The C10K Problem (Kegel)") + ".json"), "w") as fh:
            json.dump({"key": "x", "walk_complete": True, "failures": {}, "counts": {}}, fh)
        with open(os.path.join(walk, V.walk_slug("books@Control groups (LWN, Neil Brown)") + ".json"), "w") as fh:
            json.dump({"key": "x", "walk_complete": True, "counts": {"search: _grep_cmd misses the page (title)": 3},
                       "failures": {"search: _grep_cmd misses the page (title)": ["Control groups, part 1:12 'xyz'"]}}, fh)
        env = dict(os.environ, DOCS_WALK_OUT=walk)
        cls.out = os.path.join(cls.tmp, "reports")
        cmd = [sys.executable, os.path.join(TOOLS, "docs_verify_all.py"), "--only", "walker,lint", "--jobs", "2",
               "--out", cls.out] + sum((["--entry", k] for k in TINY), [])
        cls.p = subprocess.run(cmd, cwd=CONFIG, env=env, capture_output=True, text=True, timeout=900)
        cls.md = open(os.path.join(cls.out, "CHECKLIST.md"), encoding="utf-8").read() \
            if os.path.exists(os.path.join(cls.out, "CHECKLIST.md")) else ""
        try:
            cls.js = json.load(open(os.path.join(cls.out, "checklist.json"), encoding="utf-8"))
        except (OSError, ValueError):
            cls.js = {}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_ran(self):
        self.assertTrue(self.md, "no CHECKLIST.md; stderr:\n%s" % self.p.stderr[-3000:])
        self.assertEqual(self.p.returncode, 1, "a red entry must make the exit status 1")

    def test_summary_and_header(self):
        self.assertIn("**Selected entries: 1 green / 1 red**", self.md)
        self.assertIn("| Entry | key | " + " | ".join(V.COLS) + " |", self.md)
        self.assertEqual(self.js["summary"]["entries"], 2)
        self.assertEqual(self.js["summary"]["red"], 1)

    def test_one_row_per_entry(self):
        rows = [ln for ln in self.md.splitlines() if ln.startswith("| ") and "`" in ln]
        self.assertEqual(sorted(r.split("`")[1] for r in rows), sorted(TINY))
        for r in rows:
            self.assertEqual(r.count("|"), len(V.COLS) + 3, r)

    def test_fail_cell_links_to_failure_file(self):
        row = next(ln for ln in self.md.splitlines() if "`cgroups-lwn`" in ln)
        self.assertIn("[✗](verify/fail/cgroups-lwn.md#walker)", row)
        f = os.path.join(self.out, "verify", "fail", "cgroups-lwn.md")
        txt = open(f, encoding="utf-8").read()
        self.assertIn("## Walker", txt)
        self.assertIn("search: _grep_cmd misses the page (title) (3)", txt)
        self.assertIn("Control groups, part 1:12", txt)
        ok = next(ln for ln in self.md.splitlines() if "`c10k`" in ln)
        cells = [c.strip() for c in ok.strip("|").split("|")][2:]
        self.assertEqual(cells[V.COLS.index("Walker")], "✓")
        for c in cells:
            self.assertIn(c, ("✓", "n-a", "-"), ok)

    def test_json_cells_and_owner(self):
        c = self.js["entries"]["cgroups-lwn"]["cells"]["Walker"]
        self.assertEqual(c["status"], "✗")
        self.assertEqual(c["failures"][0]["owner"], "search")
        self.assertIn(c["failures"][0]["owner"], V.OWNERS)
        self.assertEqual(self.js["entries"]["c10k"]["status"], "green")
        self.assertEqual(set(self.js["entries"]["c10k"]["cells"]), set(V.COLS))
        self.assertTrue(self.js["entries"]["c10k"]["lint_sets"], "the book's lint set was not derived")


class Attribution(unittest.TestCase):
    def test_named_entry_gets_the_failure(self):
        ents = {k: V.Entry(k, k, "root", ["root:" + k], k) for k in ("frida", "angr", "lief")}
        job = V.TestJob("test_tasks_re.py", "Tests", ["frida", "angr", "lief"])
        job.records = [
            {"id": "test_tasks_re.TasksRE.test_grep_presence (scope='frida')", "cls": "TasksRE", "method": "m",
             "status": "fail", "msg": "AssertionError: rank 9 > 5 in :DocsGrep frida"},
            {"id": "test_tasks_re.TasksRE.test_blank", "cls": "TasksRE", "method": "m", "status": "fail",
             "msg": "AssertionError: blank query listed rows"},
            {"id": "test_tasks_re.TasksRE.test_ok", "cls": "TasksRE", "method": "m", "status": "pass"},
        ]
        res = V.Results()
        V.attribute(job, ents, res)
        self.assertEqual(len(res.cells[("frida", "Tests")]["fail"]), 2)
        self.assertEqual(len(res.cells[("angr", "Tests")]["fail"]), 1)
        self.assertTrue(res.cells[("angr", "Tests")]["fail"][0]["shared"])
        self.assertFalse(res.cells[("frida", "Tests")]["fail"][0]["shared"])
        self.assertEqual(res.cells[("frida", "Tests")]["fail"][0]["owner"], "search")
        self.assertEqual(res.cells[("lief", "Tests")]["pass"], 1)

    def test_key_inside_another_key_is_not_a_mention(self):
        e = V.Entry("qemu", "QEMU", "root", ["root:qemu"], "qemu")
        self.assertIsNone(V.mention_rx(e).search("qemu-nyx: rank 3"))
        self.assertIsNotNone(V.mention_rx(e).search(":DocsGrep qemu -device"))


class CanaryPatches(unittest.TestCase):
    """docs_canaries.py's code mutations still apply to the current code (a
    pattern that no longer matches would make a canary silently stale)."""

    def test_every_code_mutation_applies_once(self):
        import re
        import docs_canaries as C
        for mut, patches in C.CODE_PATCH.items():
            for rel, rx, _rep in patches:
                with self.subTest(mutation=mut):
                    txt = open(os.path.join(CONFIG, "lua", "config", rel), encoding="utf-8").read()
                    self.assertEqual(len(re.findall(rx, txt)), 1, "%s: %s" % (rel, rx))
        src = open(os.path.join(TOOLS, "docs_grep_fmt.py"), encoding="utf-8").read()
        self.assertEqual(len(re.findall(C.FMT_PATCH[0], src)), 1)


class Children(unittest.TestCase):
    def test_sigint_kills_every_descendant(self):
        script = textwrap.dedent("""
            import sys, threading, time, signal
            sys.path.insert(0, %r)
            import docs_verify_all as V
            signal.signal(signal.SIGINT, V._on_signal)
            print(V.RUN_ID, flush=True)
            # a grandchild in the group, and one that leaves it (setsid)
            threading.Thread(target=V.run, args=(["sh", "-c", "sleep 300 & setsid sleep 301 & wait"], "t1", 600),
                             daemon=True).start()
            threading.Thread(target=V.run, args=(["sleep", "302"], "t2", 600), daemon=True).start()
            time.sleep(600)
        """ % TOOLS)
        p = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
        run_id = p.stdout.readline().strip()
        self.assertTrue(run_id.startswith("dv"))
        t = time.time()
        while len(V.procs_with_token(run_id)) < 4 and time.time() - t < 20:
            time.sleep(0.2)
        self.assertGreaterEqual(len(V.procs_with_token(run_id)), 4, "the children did not start")
        p.send_signal(signal.SIGINT)
        rc = p.wait(30)
        p.stdout.close()
        self.assertEqual(rc, 130)
        t = time.time()
        while V.procs_with_token(run_id) and time.time() - t < 10:
            time.sleep(0.2)
        left = V.procs_with_token(run_id)
        for pid in left:
            os.kill(pid, signal.SIGKILL)
        self.assertEqual(left, [], "processes survived SIGINT")


if __name__ == "__main__":
    unittest.main()
