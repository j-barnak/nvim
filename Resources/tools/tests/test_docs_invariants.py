"""docs_invariants.py (the ground-truth invariant checker) itself.

  EndToEnd      one tiny entry (the c10k book: one page) through the CLI:
                the JSON contract the runner depends on (keys, checks,
                passed / failures / counts, owners, slug file name).
  PlantedFailure the File judge on a synthetic set whose :DocsFile rows lack
                a page, list one twice and title one with a hash: each is a
                failure with a stable id and an owner.
  Seeds         the default seed is the date (rotates daily) and two seeds
                sample differently.
  Regressions   a failure goes to the regression file once (deduplicated)
                and its query is replayed by a later run.
  Sigint        SIGINT to the driver kills the whole process group of every
                child (a fake nvim with a grandchild that would outlive it).
"""
import datetime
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
import docs_invariants as DI  # noqa: E402

TOOL = os.path.join(TOOLS, "docs_invariants.py")


def have(cmd):
    return shutil.which(cmd) is not None


class Synthetic(object):
    """A frozen tree set of three pages and a collect.json for it."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="inv_test_")
        self.set = os.path.join(self.tmp, "frozen", "toyset")
        os.makedirs(self.set)
        self.pages = []
        for name, title in (("alpha.md", "Alpha guide"), ("beta.md", "Beta reference"), ("gamma.md", "Gamma notes")):
            p = os.path.join(self.set, name)
            with open(p, "w") as fh:
                fh.write("# %s\n\nSome text about %s.\n" % (title, title.lower()))
            self.pages.append((p, title))
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def judge(self, rows, regressions=None, seed=1):
        rf = os.path.join(self.work, "file.rows")
        with open(rf, "w") as fh:
            fh.write("\n".join(rows) + "\n")
        collect = {"key": "toy", "sname": "toy", "scopes": [self.set], "frozen_root": os.path.join(self.tmp, "frozen"),
                   "data_root": os.path.join(self.tmp, "data"),
                   "file": {"rows_file": rf, "fzf_opts": {"--delimiter": "\t", "--with-nth": "1", "--tiebreak": "begin,chunk,length,index"}}}
        with open(os.path.join(self.work, "collect.json"), "w") as fh:
            json.dump(collect, fh)
        j = DI.Judge(self.work, {"key": "toy", "tier": "fast", "seed": seed, "regressions": regressions or []})
        units, roots = DI.ground_truth([self.set], j.frozen, j.data)
        j.file_checks(units, roots, j.in_scope_fn(units, roots))
        return j

    @staticmethod
    def row(title, path):
        return "%s  [toyset] %s\tf\t%s\t1\t1\t\t\t\t1\tl\t\t\t\t\t" % (title, os.path.basename(path), path)


@unittest.skipUnless(have("fzf"), "fzf needed")
class PlantedFailure(Synthetic, unittest.TestCase):
    def test_clean_set_passes(self):
        j = self.judge([self.row(t, p) for p, t in self.pages])
        c = j.checks["File"]
        self.assertEqual(dict(c.counts), {}, c.failures)
        self.assertGreater(c.passed, 6)

    def test_missing_duplicate_hash_title(self):
        (a, ta), (b, tb), (g, tg) = self.pages
        rows = [self.row(ta, a), self.row(ta + " again", a), self.row("0123456789abcdef0123456789abcdef01234567", b)]
        j = self.judge(rows)
        c = j.checks["File"]
        ids = [f["id"] for f in c.failures]
        rel = lambda p: "Resources/docs/toyset/" + os.path.basename(p)  # (ids are stable: relative to the library)
        self.assertIn("file:missing " + rel(g), ids)
        self.assertIn("file:duplicate " + rel(a), ids)
        self.assertIn("file:title " + rel(b), ids)
        self.assertEqual(c.counts["file:missing"], 1)
        for f in c.failures:
            self.assertIn(f["owner"], DI.OWNERS)
        out = c.to_json()
        self.assertEqual(sorted(out), ["counts", "failures", "info", "passed"])

    def test_foreign_row(self):
        other = os.path.join(self.tmp, "frozen", "otherset", "x.md")
        os.makedirs(os.path.dirname(other))
        open(other, "w").write("# X\n")
        rows = [self.row(t, p) for p, t in self.pages] + [self.row("Intruder", other)]
        c = self.judge(rows).checks["File"]
        self.assertEqual(c.counts["file:foreign"], 1)


class Seeds(Synthetic, unittest.TestCase):
    def test_default_seed_is_the_date(self):
        self.assertEqual(DI.default_seed(datetime.date(2026, 11, 30)), 20261130)
        self.assertNotEqual(DI.default_seed(datetime.date(2026, 11, 30)), DI.default_seed(datetime.date(2026, 12, 1)))

    def test_seeds_sample_differently(self):
        self.judge([self.row(t, p) for p, t in self.pages])
        a = DI.Judge(self.work, {"key": "toy", "tier": "fast", "seed": 1}).sample(range(1000), 20)
        b = DI.Judge(self.work, {"key": "toy", "tier": "fast", "seed": 2}).sample(range(1000), 20)
        a2 = DI.Judge(self.work, {"key": "toy", "tier": "fast", "seed": 1}).sample(range(1000), 20)
        self.assertEqual(a, a2)
        self.assertNotEqual(a, b)


@unittest.skipUnless(have("fzf"), "fzf needed")
class Regressions(Synthetic, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.saved = DI.REGRESSIONS
        DI.REGRESSIONS = os.path.join(self.tmp, "reg.jsonl")

    def tearDown(self):
        DI.REGRESSIONS = self.saved
        super().tearDown()

    def test_recorded_once_and_replayed(self):
        (a, ta), (b, tb), (g, tg) = self.pages
        # a planted ranking failure: a rows list where typing "Gamma" cannot find gamma.md first
        rows = [self.row(t, p) for p, t in self.pages]
        j = self.judge(rows)
        c = j.checks["File"]
        c.fail("file:rank-title", "file:rank-title %s 'zz'" % g, "planted", "search",
               replay={"t": "file-rank", "q": "Gamma notes zz", "target": g})
        n1 = DI.append_regressions("toy", "fast", 1, {"File": c})
        n2 = DI.append_regressions("toy", "fast", 1, {"File": c})
        self.assertEqual(n1, 1)
        self.assertEqual(n2, 0)  # deduplicated
        regs = DI.load_regressions("toy")
        self.assertEqual(len(regs), 1)
        self.assertEqual(DI.load_regressions("other"), [])
        # a later run replays the query (and it still fails: "zz" is in no row)
        j2 = self.judge(rows, regressions=regs, seed=7)
        ids = [f["id"] for f in j2.checks["File"].failures]
        self.assertTrue(any("Gamma notes zz" in i for i in ids), ids)


class Sigint(unittest.TestCase):
    def test_children_killed(self):
        tmp = tempfile.mkdtemp(prefix="inv_sig_")
        try:
            pidf = os.path.join(tmp, "grandchild.pid")
            fake = os.path.join(tmp, "nvim")
            with open(fake, "w") as fh:
                fh.write("#!/bin/sh\nsleep 300 &\necho $! > %s\nwait\n" % pidf)
            os.chmod(fake, 0o755)
            env = dict(os.environ, DOCS_INV_NVIM=fake, DOCS_INV_REGRESSIONS=os.path.join(tmp, "reg.jsonl"))
            p = subprocess.Popen([sys.executable, TOOL, "--entry", "x", "--out", os.path.join(tmp, "out"),
                                  "--work", os.path.join(tmp, "work"), "--no-regressions"], env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            for _ in range(200):
                if os.path.exists(pidf) and os.path.getsize(pidf):
                    break
                time.sleep(0.1)
            with open(pidf) as fh:
                gpid = int(fh.read().strip())
            os.kill(gpid, 0)  # alive
            p.send_signal(signal.SIGINT)
            p.wait(30)
            dead = False
            for _ in range(50):
                try:
                    os.kill(gpid, 0)
                    with open("/proc/%d/stat" % gpid) as fh:
                        if fh.read().split()[2] == "Z":
                            dead = True
                            break
                except OSError:
                    dead = True
                    break
                time.sleep(0.1)
            self.assertTrue(dead, "grandchild %d survived SIGINT" % gpid)
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except Exception:
                pass
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(have("nvim") and have("fzf") and have("rg"), "nvim, fzf and rg needed")
class EndToEnd(unittest.TestCase):
    def test_tiny_entry(self):
        tmp = tempfile.mkdtemp(prefix="inv_e2e_")
        try:
            out = os.path.join(tmp, "out")
            env = dict(os.environ, DOCS_INV_REGRESSIONS=os.path.join(tmp, "reg.jsonl"))
            r = subprocess.run([sys.executable, TOOL, "--entry", "c10k", "--out", out, "--work", os.path.join(tmp, "w"),
                                "--seed", "5", "--jobs", "1"], env=env, capture_output=True, text=True, timeout=1500)
            f = os.path.join(out, "c10k.json")
            self.assertTrue(os.path.exists(f), r.stderr[-2000:])
            with open(f) as fh:
                d = json.load(fh)
            self.assertEqual(set(d), {"key", "tool", "tier", "seed", "generated", "complete", "secs", "checks"})
            self.assertEqual((d["key"], d["tool"], d["tier"], d["seed"]), ("c10k", "docs_invariants.py", "fast", 5))
            self.assertEqual(set(d["checks"]), {"File", "Grep", "Symbol", "Menus"})
            self.assertTrue(d["complete"], d)
            for name, c in d["checks"].items():
                if "na" in c:
                    self.assertIsInstance(c["na"], str)
                    continue
                self.assertIsInstance(c["passed"], int)
                self.assertGreater(c["passed"], 0, name)
                for fl in c["failures"]:
                    self.assertEqual(set(fl), {"id", "msg", "owner"})
                    self.assertIn(fl["owner"], DI.OWNERS)
            self.assertGreaterEqual(d["checks"]["File"]["info"]["pages"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
