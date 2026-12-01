"""Shared test body for the toolchain / BPF / fuzzing / RE source oracles
(Resources/tools/oracle/oracle_<project>.py, run by oracle_run.py).

make_tests(PROJECT, MIN_COUNTS) returns the TestCase classes a
test_oracle_<project>.py exposes:

  Extraction  the extraction has not collapsed (at least N names per kind,
              at least M of them documented) and every row is classified;
  Documented  100% of documented-upstream names are found: a documenting
              row within the first 5 ranked :DocsGrep rows (need=def), a row
              showing the name (need=mention), the exact :DocsSymbol row
              first for a doc-comment API symbol, :DocsFile listing a named
              page first - one subtest per miss, with the cause and owner the
              runner assigned;
  SourceOnly  a source-only name :DocsGrep cannot find gets a "No match"
              header that points to Source API / Explore source.

The rows come from the runner's TSV ($ORACLE_SCRATCH/oracle/<project>.tsv); a test never
starts an oracle run on its own (they take minutes to hours): without a TSV
it skips and says how to run it; ORACLE_TEST_RUN=1 runs the oracle first
(ORACLE_TEST_SAMPLE=N limits that run to N names). A project whose docs are not downloaded is skipped, and says so.
"""
import importlib
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE = os.path.join(os.path.dirname(HERE), "oracle")
sys.path.insert(0, ORACLE)

import oracle_common as C  # noqa: E402

DEPS = ("oracle_common.py", "oracle_run.py")

# The owner's current scope (LibAFL, AFL++, Nyx, Unicorn, Capstone, angr); the other projects'
# oracle tests run with ORACLE_ALL=1.
FOCUS = {
    # LibAFL, AFL++ (with its companion repos), Nyx, Unicorn, Capstone, angr: the owner's scope
    "libafl", "aflpp", "qemuafl", "qemu_nyx", "unicornafl", "qemu_libafl_bridge", "coresight_trace",
    "grammar_mutator", "nyx", "libnyx", "libnyx_readme", "nyx_packer", "kvm_nyx",
    "unicorn", "capstone", "angr", "nyx_api", "angr-deps",
}


def _module(project):
    for f in os.listdir(ORACLE):
        if f.startswith("oracle_") and f.endswith(".py") and not f.endswith("_common.py") and \
                f not in ("oracle_run.py", "oracle_cutil.py"):
            name = f[:-3]
            try:
                m = importlib.import_module(name)
            except Exception:
                continue
            if getattr(m, "PROJECT", None) == project:
                return m, f
    raise unittest.SkipTest("no oracle module for %s" % project)


def make_tests(project, min_counts=()):
    cache = {}

    def mod():
        if "m" not in cache:
            cache["m"], cache["f"] = _module(project)
        return cache["m"]

    def have_docs():
        m = mod()
        try:
            out = subprocess.run(["nvim", "--headless", "-l", "-"], input=(
                'vim.opt.rtp:prepend(%r)\nlocal s = require("config.docs")._set_scopes(%r)\n'
                'io.stdout:write(s and "yes" or "no")\n' % (C.NVIM_CFG, m.SCOPE)),
                capture_output=True, text=True, cwd=C.NVIM_CFG, timeout=120).stdout
        except Exception:
            return False
        return out.strip().endswith("yes")

    def stale(tsv):
        if not os.path.exists(tsv):
            return True
        t = os.path.getmtime(tsv)
        deps = [os.path.join(ORACLE, f) for f in DEPS + (cache.get("f") or "",)]
        return any(os.path.isfile(p) and os.path.getmtime(p) > t for p in deps)

    def rows():
        if "rows" not in cache:
            mod()
            tsv = os.path.join(C.OUT, project + ".tsv")
            # (an oracle run takes minutes to hours: a test never starts one
            # on its own; ORACLE_TEST_RUN=1 asks for a fresh run, a stale
            # TSV is used and reported)
            if stale(tsv) and os.path.exists(tsv):
                sys.stderr.write("\n[oracle %s] TSV older than the oracle code; ORACLE_TEST_RUN=1 re-runs it\n" % project)
            if os.environ.get("ORACLE_TEST_RUN"):
                cmd = [sys.executable, os.path.join(ORACLE, "oracle_run.py"), "--project", project, "--no-report",
                       "--jobs", "3"]
                if os.environ.get("ORACLE_TEST_SAMPLE"):
                    cmd += ["--sample", os.environ["ORACLE_TEST_SAMPLE"]]
                subprocess.run(cmd, capture_output=True, timeout=8 * 3600)
            cache["rows"] = C.read_tsv(tsv) if os.path.exists(tsv) else []
        return cache["rows"]

    def guard(self):
        if project not in FOCUS and not os.environ.get("ORACLE_ALL"):
            self.skipTest("%s: not a round-3 focus entry (ORACLE_ALL=1 runs it)" % project)
        if "docs" not in cache:
            cache["docs"] = have_docs()
        if not cache["docs"]:
            self.skipTest("%s: :Docs set %r is not downloaded" % (project, mod().SCOPE))
        if not rows():
            self.skipTest("the %s oracle has not been run (python3 Resources/tools/oracle/oracle_run.py "
                          "--project %s, or ORACLE_TEST_RUN=1)" % (project, project))

    class Extraction(unittest.TestCase):
        def setUp(self):
            guard(self)

        def test_minimum_counts(self):
            if os.environ.get("ORACLE_TEST_SAMPLE"):
                self.skipTest("sampled run")
            for kind, n_all, n_doc in min_counts:
                with self.subTest(kind=kind):
                    rs = [r for r in rows() if r["kind"].startswith(kind)]
                    self.assertGreaterEqual(len(rs), n_all, "%s: %d names extracted" % (kind, len(rs)))
                    d = sum(r["class"] == "documented" for r in rs)
                    self.assertGreaterEqual(d, n_doc, "%s: %d documented" % (kind, d))

        def test_every_row_classified(self):
            bad = [r["name"] for r in rows() if r["class"] not in ("documented", "source-only")]
            self.assertEqual([], bad[:20])

    class Documented(unittest.TestCase):
        """100% of documented-upstream names found (one subtest per miss)."""

        def setUp(self):
            guard(self)

        def test_all_documented_names_found(self):
            docd = [r for r in rows() if r["class"] == "documented"]
            bad = [r for r in docd if r["found"] != "yes"]
            for r in bad:
                with self.subTest(name=r["name"], kind=r["kind"]):
                    self.fail("%s %r (%s): rank %s, sym %s, file %s; %s [owner: %s]; top row: %s"
                              % (r["kind"], r["name"], r["where"], r["rank"] or "-", r["sym_rank"] or "-",
                                 r["file_rank"] or "-", r["cause"], r["owner"], r["top"][:100]))
            sys.stderr.write("\n[oracle %s] %d/%d documented names found\n" % (project, len(docd) - len(bad), len(docd)))

    class SourceOnly(unittest.TestCase):
        def setUp(self):
            guard(self)

        def test_no_match_header_points_to_source(self):
            bad = [r for r in rows() if r["class"] == "source-only" and "header does not point" in (r["cause"] or "")]
            for r in bad[:200]:
                with self.subTest(name=r["name"]):
                    self.fail("%s %r (%s): %s" % (r["kind"], r["name"], r["where"], r["top"][:140]))
            self.assertLessEqual(len(bad), 200, "%d source-only names without the pointer (first 200 listed)" % len(bad))

    Extraction.__name__ = "Extraction_" + project
    Documented.__name__ = "Documented_" + project
    SourceOnly.__name__ = "SourceOnly_" + project
    return Extraction, Documented, SourceOnly
