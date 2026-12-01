"""Shared test body for the "rest of the root" source oracles
(Resources/tools/oracle/oracle_<module>.py, run by oracle_rest_run.py,
which runs the module's default version plus every VARIANT through
oracle_run.run_project: Python 3.11..3.15, man1..man8, every book, ...).

make_tests(MODULE, PROJECTS, MIN_COUNTS) returns TestCase classes:
  Extraction  per project: at least N names per kind (M documented), every
              row classified;
  Documented  per project: 100% of documented-upstream names found (one
              subtest per miss, with the cause and owner the runner gave);
  SourceOnly  a source-only name with no match gets a "No match" header
              pointing to Source API / Explore source.
Rows come from $ORACLE_SCRATCH/oracle/<project>.tsv when it is newer than
the oracle code; otherwise oracle_rest_run.py <module> runs first
(ORACLE_TEST_RUN=1 forces it, ORACLE_TEST_SAMPLE=N samples). A project
whose set does not resolve still yields rows (all misses, cause "set ...
resolves to no :Docs scope"): that is a failure, not a skip.
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE = os.path.join(os.path.dirname(HERE), "oracle")
sys.path.insert(0, ORACLE)

import oracle_common as C  # noqa: E402

# Round 3 (scratchpad/ROUND3_PLAN.md) checks only the focus entries; the
# other modules' tests run when ORACLE_REST_ALL=1.
FOCUS = {"python", "pydoc", "rust_std", "rust_reference", "rust_books", "cppstd", "cstd", "cppreference",
         "man", "osdev", "docker", "cmake", "qemu_qmp", "qemu_internals", "tame_qemu", "cilium",
         "gdb_python", "cppreference_std"}

DEPS = ("oracle_common.py", "oracle_run.py", "oracle_rest_run.py", "oracle_rest_common.py")


def make_tests(module, projects, min_counts=()):
    cache = {}
    gate = module not in FOCUS and not os.environ.get("ORACLE_REST_ALL")

    def stale(tsv):
        if not os.path.exists(tsv):
            return True
        t = os.path.getmtime(tsv)
        deps = [os.path.join(ORACLE, f) for f in DEPS + ("oracle_%s.py" % module,)]
        return any(os.path.isfile(p) and os.path.getmtime(p) > t for p in deps)

    def rows(project):
        if project not in cache:
            tsv = os.path.join(C.OUT, project + ".tsv")
            if stale(tsv) or os.environ.get("ORACLE_TEST_RUN"):
                cmd = [sys.executable, os.path.join(ORACLE, "oracle_rest_run.py"), module, "--only", project,
                       "--no-report", "--jobs", "3"]
                if os.environ.get("ORACLE_TEST_SAMPLE"):
                    cmd += ["--sample", os.environ["ORACLE_TEST_SAMPLE"]]
                subprocess.run(cmd, capture_output=True, timeout=10 * 3600)
            cache[project] = C.read_tsv(tsv) if os.path.exists(tsv) else []
        return cache[project]

    @unittest.skipIf(gate, "%s: not a round-3 focus entry (ORACLE_REST_ALL=1 runs it)" % module)
    class Extraction(unittest.TestCase):
        def test_minimum_counts(self):
            if os.environ.get("ORACLE_TEST_SAMPLE"):
                self.skipTest("sampled run")
            for project in projects:
                rs_all = rows(project)
                with self.subTest(project=project):
                    self.assertTrue(rs_all, "the %s oracle wrote no rows" % project)
                for kind, n_all, n_doc in min_counts:
                    with self.subTest(project=project, kind=kind):
                        rs = [r for r in rs_all if r["kind"].startswith(kind)]
                        self.assertGreaterEqual(len(rs), n_all, "%s: %d names extracted" % (kind, len(rs)))
                        d = sum(r["class"] == "documented" for r in rs)
                        self.assertGreaterEqual(d, n_doc, "%s: %d documented" % (kind, d))

        def test_every_row_classified(self):
            for project in projects:
                with self.subTest(project=project):
                    bad = [r["name"] for r in rows(project) if r["class"] not in ("documented", "source-only")]
                    self.assertEqual([], bad[:20])

    @unittest.skipIf(gate, "%s: not a round-3 focus entry (ORACLE_REST_ALL=1 runs it)" % module)
    class Documented(unittest.TestCase):
        """100% of documented-upstream names found (one subtest per miss)."""

        def test_all_documented_names_found(self):
            for project in projects:
                docd = [r for r in rows(project) if r["class"] == "documented"]
                bad = [r for r in docd if r["found"] != "yes"]
                for r in bad:
                    with self.subTest(project=project, name=r["name"], kind=r["kind"]):
                        self.fail("%s %r (%s): rank %s, sym %s, file %s; %s [owner: %s]; top row: %s"
                                  % (r["kind"], r["name"], r["where"], r.get("rank") or "-", r.get("sym_rank") or "-",
                                     r.get("file_rank") or "-", r.get("cause"), r.get("owner"), (r.get("top") or "")[:100]))
                sys.stderr.write("\n[oracle %s] %d/%d documented names found\n" % (project, len(docd) - len(bad), len(docd)))

    @unittest.skipIf(gate, "%s: not a round-3 focus entry (ORACLE_REST_ALL=1 runs it)" % module)
    class SourceOnly(unittest.TestCase):
        def test_no_match_header_points_to_source(self):
            for project in projects:
                bad = [r for r in rows(project) if r["class"] == "source-only" and "header does not point" in (r.get("cause") or "")]
                for r in bad[:200]:
                    with self.subTest(project=project, name=r["name"]):
                        self.fail("%s %r (%s): %s" % (r["kind"], r["name"], r["where"], (r.get("top") or "")[:140]))

    for cls, n in ((Extraction, "Extraction_"), (Documented, "Documented_"), (SourceOnly, "SourceOnly_")):
        cls.__name__ = n + module
    return Extraction, Documented, SourceOnly
