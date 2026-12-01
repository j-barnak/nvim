"""The Linux kernel source oracle (Resources/tools/oracle/oracle_linux.py):
every name a kernel / driver developer touches, extracted from the kernel
tree at the version :Docs shows, checked through the real :DocsGrep /
:DocsSymbol / :DocsFile code paths (see oracle_common.py for what "found"
means).

  * every documented-upstream name (kernel-doc comment anywhere in the
    tree, a Documentation/ABI entry, a DT binding, or a name Documentation/
    mentions) is found: a page that documents it within the first 5 ranked
    :DocsGrep rows (ops-struct fields: at any rank), for a kernel-doc'd API
    symbol the exact :DocsSymbol row first, and for a compatible with its
    own binding file that page first in :DocsFile. Each failure is its own
    subtest, with the cause and owner the oracle assigned;
  * every source-only name that :DocsGrep cannot find gets a "No match"
    header that points to Source API / Explore source;
  * the extraction itself has not collapsed (minimum counts per kind).

Reads the oracle's TSV ($ORACLE_SCRATCH/oracle/linux.tsv) when it is newer
than the oracle code and the kernel docs; otherwise runs the oracle first
(ORACLE_TEST_SAMPLE=N limits that run to N names).
Run:  python3 -m unittest Resources/tools/tests/test_oracle_linux.py -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE = os.path.join(os.path.dirname(HERE), "oracle")
sys.path.insert(0, ORACLE)

import oracle_common as C  # noqa: E402

PROJECT = "linux"
MODULE = "oracle_linux.py"
# (kind prefix, at least this many names extracted, at least this many documented)
MIN_COUNTS = [
    ("export", 25000, 5000), ("kdoc:function", 8000, 8000), ("kdoc:struct", 2000, 2000), ("kdoc:define", 0, 0),
    ("field:file_operations", 25, 0), ("field:platform_driver", 5, 0), ("field:net_device_ops", 60, 0),
    ("field:clk_ops", 20, 20), ("macro:driver", 40, 0), ("abi", 3000, 3000), ("kconfig", 600, 600),
    ("dt:compatible", 10000, 8000),
    # round 4: syscalls, tracepoints, boot/module parameters, ioctl numbers,
    # every uapi and include/ declaration (Universal Ctags)
    ("syscall", 500, 100), ("tracepoint", 3500, 250), ("bootparam", 1100, 1000), ("module_param", 3700, 1300),
    ("ioctl", 2000, 600), ("uapi:macro", 30000, 5000), ("uapi:struct", 4500, 600), ("uapi:enumerator", 20000, 2000),
    ("uapi:", 60000, 8000), ("decl:function", 20000, 2500), ("decl:struct", 11000, 700),
    ("decl:macro", 120000, 1800), ("decl:dt-binding", 65000, 4000), ("decl:", 270000, 10000),
]


def _stale(tsv):
    if not os.path.exists(tsv):
        return True
    t = os.path.getmtime(tsv)
    deps = [os.path.join(ORACLE, f) for f in ("oracle_common.py", "oracle_run.py", MODULE)]
    d = os.path.join(C.DATA, PROJECT)
    if os.path.isdir(d):
        for v in os.listdir(d):
            deps.append(os.path.join(d, v, "site", "symbols.tsv"))
    return any(os.path.exists(p) and os.path.getmtime(p) > t for p in deps)


_ROWS = None


def rows():
    global _ROWS
    if _ROWS is None:
        tsv = os.path.join(C.OUT, PROJECT + ".tsv")
        if _stale(tsv) or os.environ.get("ORACLE_TEST_RUN"):
            import subprocess
            cmd = [sys.executable, os.path.join(ORACLE, "oracle_run.py"), "--project", PROJECT, "--no-report"]
            if os.environ.get("ORACLE_TEST_SAMPLE"):
                cmd += ["--sample", os.environ["ORACLE_TEST_SAMPLE"]]
            subprocess.run(cmd, capture_output=True, timeout=6 * 3600)
        _ROWS = C.read_tsv(tsv) if os.path.exists(tsv) else []
    return _ROWS


def have_docs():
    d = os.path.join(C.DATA, PROJECT)
    return os.path.isdir(d) and any(os.path.isfile(os.path.join(d, v, "site", "symbols.tsv")) for v in os.listdir(d))


def kind_of(r):
    return r["kind"].split(":")[0] if r["kind"].startswith("field:") else r["kind"]


class Extraction(unittest.TestCase):
    def setUp(self):
        if not have_docs():
            self.skipTest("Linux docs not downloaded")
        if not rows():
            self.fail("the oracle wrote no rows")

    def test_minimum_counts(self):
        if os.environ.get("ORACLE_TEST_SAMPLE"):
            self.skipTest("sampled run")
        for kind, n_all, n_doc in MIN_COUNTS:
            with self.subTest(kind=kind):
                rs = [r for r in rows() if r["kind"].startswith(kind)]
                self.assertGreaterEqual(len(rs), n_all, "%s: %d names extracted" % (kind, len(rs)))
                d = sum(r["class"] == "documented" for r in rs)
                self.assertGreaterEqual(d, n_doc, "%s: %d documented" % (kind, d))

    def test_every_row_classified(self):
        bad = [r["name"] for r in rows() if r["class"] not in ("documented", "source-only")]
        self.assertEqual([], bad[:20])


def _make_kind_test(kind):
    def t(self):
        if not have_docs():
            self.skipTest("Linux docs not downloaded")
        bad = [r for r in rows() if (kind_of(r) == kind or (kind.endswith(":") and r["kind"].startswith(kind)))
               and r["class"] == "documented" and r["found"] != "yes"]
        for r in bad:
            with self.subTest(name=r["name"]):
                self.fail("%s %r (%s): rank %s, sym %s, file %s; %s [owner: %s]; top row: %s"
                          % (r["kind"], r["name"], r["where"], r["rank"] or "-", r["sym_rank"] or "-",
                             r["file_rank"] or "-", r["cause"], r["owner"], r["top"][:100]))
    return t


class Documented(unittest.TestCase):
    """100% of documented-upstream names found (one test per kind, one
    subtest per missing name)."""


for _k in sorted({k for k, _a, _d in MIN_COUNTS if not (k.startswith(("uapi:", "decl:")) and not k.endswith(":"))}
                 | {"kdoc:enum", "kdoc:union", "kdoc:typedef", "field"}):
    _kk = "field" if _k.startswith("field") else _k
    setattr(Documented, "test_%s" % _kk.rstrip(":").replace(":", "_").replace("-", "_"), _make_kind_test(_kk))


class SourceOnly(unittest.TestCase):
    def setUp(self):
        if not have_docs():
            self.skipTest("Linux docs not downloaded")

    def test_no_match_header_points_to_source(self):
        """A source-only name :DocsGrep cannot find: the "No match" header
        must say where it lives (Source API / Explore source)."""
        bad = [r for r in rows() if r["class"] == "source-only" and "header does not point" in r["cause"]]
        for r in bad[:200]:
            with self.subTest(name=r["name"]):
                self.fail("%s %r: %s" % (r["kind"], r["name"], r["top"][:140]))
        self.assertLessEqual(len(bad), 200, "%d source-only names without the pointer (first 200 listed)" % len(bad))

    def test_report_not_in_source_api(self):
        """Reported, not asserted: source-only names outside the Source API set."""
        n = sum(r["class"] == "source-only" and r["found"] == "no" for r in rows())
        sys.stderr.write("\n[oracle %s] %d source-only names are in neither the docs nor the Source API set\n" % (PROJECT, n))


if __name__ == "__main__":
    unittest.main()
