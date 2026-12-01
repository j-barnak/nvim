"""docs_src_invariants.py (the :Docs src invariants): its unit pieces, one
entry end to end, a planted failure reported, and every child killed on
SIGINT.

  python3 -m unittest Resources/tools/tests/test_docs_src_invariants.py -v

The end-to-end and SIGINT tests use the pwntools tree (small, Python / ty)
when it is on disk; they never clone or build anything.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
import docs_check_common as K  # noqa: E402
import docs_src_invariants as SI  # noqa: E402

TOOL = os.path.join(TOOLS, "docs_src_invariants.py")
PWN = [t for t in SI.trees_for("pwntools")]


def token_procs(fragment):
    """PIDs whose DOCS_VERIFY_TOKEN contains `fragment`."""
    out = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            env = open("/proc/%s/environ" % d, "rb").read()
        except OSError:
            continue
        for item in env.split(b"\0"):
            if item.startswith(b"DOCS_VERIFY_TOKEN=") and fragment.encode() in item:
                try:
                    st = open("/proc/%s/stat" % d).read()
                    if st[st.rindex(")") + 2] == "Z":
                        break
                except OSError:
                    break
                out.append(int(d))
                break
    return out


class Units(unittest.TestCase):
    def test_tags_lookup(self):
        with tempfile.TemporaryDirectory() as td:
            f = os.path.join(td, ".srctags")
            with open(f, "w") as fh:
                fh.write("!_TAG_FILE_SORTED\t1\t/0=unsorted, 1=sorted, 2=foldcase/\n")
                for name, file, line, kind in sorted([("alpha", "a.c", 3, "f"), ("beta", "b.h", 9, "p"),
                                                      ("beta", "b.c", 12, "f"), ("gamma", "g.c", 1, "d")]):
                    fh.write('%s\t%s\t/^x$/;"\t%s\tline:%d\n' % (name, file, kind, line))
            t = SI.Tags(f)
            try:
                self.assertEqual(t.lookup("alpha"), [("a.c", 3, "f")])
                self.assertEqual(sorted(t.lookup("beta")), [("b.c", 12, "f"), ("b.h", 9, "p")])
                self.assertEqual(t.lookup("gamma"), [("g.c", 1, "d")])
                self.assertEqual(t.lookup("delta"), [])
                self.assertEqual(t.lookup("aaa"), [])
            finally:
                t.close()

    def test_leaf_ident(self):
        self.assertEqual(SI.leaf_ident("pwnlib.elf.ELF"), "ELF")
        self.assertEqual(SI.leaf_ident("std::vec::Vec"), "Vec")
        self.assertIsNone(SI.leaf_ident("query-status"))

    def test_planted_gd_failure_is_reported(self):
        """A session record whose gd landed away from every definition the
        server and the tags name: judge() reports src.gd (viewer)."""
        tree = "/t/proj/v1"
        case = {"name": "foo", "file": tree + "/a.c", "rel": "a.c", "line": 10, "col": 4, "lang": "c",
                "tag_defs": [["b.c", 20]], "tag_all": [["b.c", 20]], "oracle_where": ""}
        rec = {"cases": [{"cword": "foo", "gd_map": "src: definition", "ro": True, "mod": False, "via": "tags",
                          "client": False, "lsp_defs": [], "land_file": tree + "/c.c", "land_line": 5,
                          "land_text": "int foo;", "tagstack": 1, "gr_via": "ripgrep", "refs_has_use": True,
                          "refs_n": 3, "clients": []}], "owner_clients_in_tree": [], "outside": {
            "clients": [], "gd": None, "modifiable": True, "in_tree": False}}
        col = K.Column()
        SI.judge("proj/v1", tree, rec, [case], col, False)
        ids = [f["id"] for f in col.failures]
        self.assertIn("src.gd.proj/v1:foo", ids)
        self.assertEqual({f["owner"] for f in col.failures}, {"viewer"})
        # the same landing on the tag's definition passes
        rec["cases"][0].update(land_file=tree + "/b.c", land_line=20, land_text="int foo(void)")
        col = K.Column()
        SI.judge("proj/v1", tree, rec, [case], col, False)
        self.assertEqual(col.failures, [])
        self.assertGreaterEqual(col.passed, 3)

    def test_planted_leak_is_reported(self):
        rec = {"cases": [], "owner_clients_in_tree": ["clangd on /t/x.c"],
               "outside": {"clients": ["src-clangd"], "gd": "src: definition", "modifiable": False, "in_tree": True}}
        col = K.Column()
        SI.judge("proj/v1", "/t/proj/v1", rec, [], col, False)
        self.assertEqual(sorted(f["id"] for f in col.failures), ["src.isolation.proj/v1", "src.leak.proj/v1"])

    def test_not_on_disk(self):
        with tempfile.TemporaryDirectory() as out:
            rc = subprocess.run([sys.executable, TOOL, "--entry", "no-such-entry-xyz", "--out", out],
                                capture_output=True, text=True, timeout=120).returncode
            d = json.load(open(os.path.join(out, "no-such-entry-xyz.json")))
        self.assertEqual(rc, 0)
        self.assertTrue(d["checks"]["Src"]["na"].startswith("not on disk"))
        for k in ("key", "tool", "seed", "generated", "complete", "secs", "checks"):
            self.assertIn(k, d)


@unittest.skipUnless(PWN, "pwntools source tree not on disk")
class EndToEnd(unittest.TestCase):
    def test_pwntools(self):
        with tempfile.TemporaryDirectory() as out:
            p = subprocess.run([sys.executable, TOOL, "--entry", "pwntools", "--names", "2", "--max-trees", "1",
                                "--lsp-wait", "120", "--timeout", "900", "--seed", "7", "--out", out],
                               capture_output=True, text=True, timeout=1200)
            d = json.load(open(os.path.join(out, "pwntools.json")))
        c = d["checks"]["Src"]
        self.assertEqual(d["key"], "pwntools")
        self.assertEqual(d["seed"], 7)
        self.assertGreater(c["passed"], 5, c)
        for f in c["failures"]:
            self.assertIn(f["owner"], K.OWNERS)
            self.assertTrue(f["id"].startswith("src."), f)
        trees = d["detail"]["trees"]
        self.assertTrue(trees[0].get("cases"), trees[0])
        self.assertTrue(trees[0].get("results"), trees[0])
        self.assertEqual(token_procs("srcinv"), [], "children left running")

    def test_planted_tag_failure(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, TOOL, "--entry", "pwntools", "--names", "0", "--plant", "tag", "--out", out],
                           capture_output=True, text=True, timeout=300)
            d = json.load(open(os.path.join(out, "pwntools.json")))
        ids = [f["id"] for f in d["checks"]["Src"]["failures"]]
        self.assertTrue(any(i.startswith("src.tag.pwntools/") for i in ids), ids)

    def test_sigint_kills_children(self):
        with tempfile.TemporaryDirectory() as out:
            p = subprocess.Popen([sys.executable, TOOL, "--entry", "pwntools", "--names", "2", "--max-trees", "1",
                                  "--out", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            frag = "srcinv%d." % p.pid
            t0 = time.time()
            kids = []
            while time.time() - t0 < 240 and p.poll() is None:
                kids = [k for k in token_procs(frag) if k != p.pid]
                if any("nvim" in open("/proc/%d/cmdline" % k, "rb").read().decode("utf-8", "replace")
                       for k in kids if os.path.exists("/proc/%d" % k)):
                    break
                time.sleep(0.5)
            self.assertIsNone(p.poll(), "the tool finished before a child was seen")
            self.assertTrue(kids, "no child process carried the run token")
            os.kill(p.pid, signal.SIGINT)
            rc = p.wait(60)
            self.assertEqual(rc, 130)
            time.sleep(1.0)
            self.assertEqual(token_procs(frag), [], "children survived SIGINT")


if __name__ == "__main__":
    unittest.main()
