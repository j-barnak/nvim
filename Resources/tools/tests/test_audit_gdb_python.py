"""Independent audit of the GDB Python API sets (gdb-python-<version>).

Ground truth (fixtures/audit_gdb_python/gt-<ver>.json) was built by the
auditor, not from the builder's code: python.texi at the gdb-<ver>-release
tag (git blob verified), rendered with makeinfo 7.2; for 18.1 the text and
every example were also checked against the published HTML on
sourceware.org. It holds: the node inventory in manual order, every
definition (@defun/@defvar/@deftp ... signature and name), every example
block, every node's heading, and the @findex/@vindex names.

Defect tests are named test_d<N>_...; see the auditor's report
(scratchpad/audits/gdb-python.md). Offline; skips a version that is not on
disk.
"""
import hashlib
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "audit_gdb_python")
DOCS = os.path.abspath(os.path.join(HERE, "..", "..", "docs"))
CACHE = os.path.join(DOCS, ".webcache")
VERSIONS = ("17.1", "18.1")
FENCE = re.compile(r"^(```+|~~~+)\s*(.*)$")


def gt(ver):
    with open(os.path.join(FIX, "gt-%s.json" % ver), encoding="utf-8") as fh:
        return json.load(fh)


def setdir(ver):
    return os.path.join(DOCS, "gdb-python-" + ver)


def rows(ver):
    with open(os.path.join(setdir(ver), "index.tsv"), encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip() and not l.startswith("#")]


def page_path(url):
    return os.path.join(CACHE, hashlib.sha256(url.split("#")[0].encode()).hexdigest() + ".txt")


def page(url):
    with open(page_path(url), encoding="utf-8") as fh:
        return fh.read()


def split_md(md):
    """-> (prose lines, [(lang, code)], [(level, text, lineno)]); fences may sit
    inside list items (indented)."""
    lines = md.split("\n")
    prose, code, heads = [], [], []
    i = 0
    while i < len(lines):
        l = lines[i]
        stripped = l.lstrip(" ")
        m = FENCE.match(stripped)
        if m:
            ind = len(l) - len(stripped)
            fence, lang, buf = m.group(1), m.group(2).strip(), []
            i += 1
            while i < len(lines):
                body = lines[i][ind:] if lines[i][:ind].strip() == "" else lines[i].lstrip(" ")
                if body.strip() == fence:
                    break
                buf.append(body)
                i += 1
            code.append((lang, "\n".join(buf) + "\n"))
            i += 1
            continue
        hm = re.match(r"^ {0,4}(#{1,6}) (.*)$", l)
        if hm:
            heads.append((len(hm.group(1)), hm.group(2), i + 1))
        prose.append(l)
        i += 1
    return prose, code, heads


def norm(h):
    return re.sub(r"\s+", " ", h.replace("`", "").replace("\\", "")).strip()


class Base(unittest.TestCase):
    ver = None

    def setUp(self):
        if not os.path.exists(os.path.join(setdir(self.ver), "index.tsv")):
            self.skipTest("gdb-python-%s not on disk" % self.ver)
        self.gt = gt(self.ver)
        self.rows = rows(self.ver)
        self.byfile = {r[2].split("/")[-1]: r for r in self.rows}

    def md(self, f):
        return page(self.byfile[f][2])

    # ── inventory ──────────────────────────────────────────────────────────
    def test_inventory_every_node_once_in_manual_order(self):
        ours = [r[2].split("/")[-1] for r in self.rows]
        self.assertEqual(ours, self.gt["nodes"])

    def test_every_page_on_disk(self):
        missing = [r[2] for r in self.rows if not os.path.exists(page_path(r[2]))]
        self.assertEqual(missing, [])

    # ── headings ───────────────────────────────────────────────────────────
    def test_node_headings_at_upstream_level(self):
        bad = []
        for f, hs in self.gt["headings"].items():
            _, _, heads = split_md(self.md(f))
            ours = {(l, norm(t)) for l, t, _ in heads}
            for lvl, text in hs:
                if (lvl, norm(text)) not in ours:
                    bad.append((f, lvl, text))
        self.assertEqual(bad, [])

    def test_every_definition_is_a_code_span_heading_below_its_node(self):
        bad = []
        for f, defs in self.gt["defs"].items():
            _, _, heads = split_md(self.md(f))
            node_lvl = self.gt["headings"][f][0][0] if self.gt["headings"][f] else 4
            ours = {}
            raw = {}
            for l, t, _ in heads:
                ours.setdefault(norm(t), l)
                raw.setdefault(norm(t), t)
            for sig, _ in defs:
                n = norm(sig)
                if n not in ours:
                    bad.append((f, sig, "missing"))
                elif ours[n] <= node_lvl:
                    bad.append((f, sig, "level %d" % ours[n]))
                elif "`" not in raw[n]:
                    bad.append((f, sig, "no code span"))
        self.assertEqual(bad, [], "%d of %d definitions" % (len(bad), self.gt["defs_total"]))

    def test_definition_counts(self):
        self.assertEqual(sum(len(v) for v in self.gt["defs"].values()), self.gt["defs_total"])

    # ── code ───────────────────────────────────────────────────────────────
    def test_every_example_byte_exact(self):
        """Each upstream <pre> appears verbatim inside a fenced block."""
        bad = []
        for f, pres in self.gt["pre"].items():
            _, code, _ = split_md(self.md(f))
            blob = "\x00".join(c for _, c in code)
            for p in pres:
                if p not in blob:
                    bad.append((f, p[:60]))
        self.assertEqual(bad, [])

    def test_d1_adjacent_group_blocks_are_separate_fences(self):
        """Ruling 7: adjacent <pre> are separate fences. Texinfo @group splits one
        @smallexample into several <pre>; the build joins them into one fence
        (22 per version: Inferiors/Threads/Progspaces/Objfiles In Python,
        gdb.ptwrite, ...)."""
        bad = []
        for f, pres in self.gt["pre"].items():
            _, code, _ = split_md(self.md(f))
            fences = [c for _, c in code]
            for p in pres:
                # Coordinator ruling (2026-12-01): a whitespace-only <pre> (the
                # blank separator makeinfo writes between @group parts) is
                # exempt; an empty fence shows nothing, and ruling 7 is about
                # blocks with content.
                if not p.strip():
                    continue
                if p not in fences and p.rstrip("\n") + "\n" not in fences:
                    bad.append((f, p[:50]))
        self.assertEqual(bad, [])

    def test_fences_have_a_language(self):
        bare = []
        for r in self.rows:
            for lang, c in split_md(page(r[2]))[1]:
                if not lang:
                    bare.append((r[1], c[:40]))
        self.assertEqual(bare, [])

    # ── symbols ────────────────────────────────────────────────────────────
    def syms(self):
        with open(os.path.join(setdir(self.ver), "symbols.tsv"), encoding="utf-8") as fh:
            return [l.rstrip("\n").split("\t") for l in fh if l.strip()]

    def test_every_definition_has_a_symbol_on_its_page(self):
        by = {}
        for n, k, u, ln in self.syms():
            by.setdefault(u.split("/")[-1], []).append(n)
        miss = []
        for f, defs in self.gt["defs"].items():
            for sig, name in defs:
                last = re.split(r"[ (]", name.split(".")[-1])[0] if name else ""
                if not any(n == name or n.endswith("." + last) for n in by.get(f, [])):
                    miss.append((f, sig))
        self.assertEqual(miss, [])

    def test_every_findex_vindex_name_is_a_symbol(self):
        names = [s[0] for s in self.syms()]
        miss = [x for x in self.gt["index_names"] if re.match(r"^[\w.]+$", x)
                and not any(n == x or n.endswith("." + x) for n in names)]
        self.assertEqual(miss, [])

    def test_every_symbol_lands_on_a_line_showing_it(self):
        bad = []
        cache = {}
        for n, k, u, ln in self.syms():
            if k == "py:module":
                continue  # modules land on their page (D3 covers gdb.unwinder)
            if u not in cache:
                cache[u] = page(u).split("\n")
            t = cache[u][int(ln) - 1].lower().replace(" ", "")
            if n.split(".")[-1].lower() not in t:
                bad.append((n, ln))
        self.assertEqual(bad, [])

    def test_symbol_count_floor(self):
        # 17.1: 720 rows, 18.1: 760 rows at audit time (2026-12-01 00:00) (every definition +
        # the manual's table terms)
        self.assertGreaterEqual(len(self.syms()), {"17.1": 720, "18.1": 760}[self.ver])

    def test_d3_module_symbol_lands_on_its_module_heading(self):
        """gdb.unwinder lands on the page's first line ("Unwinding Frames in
        Python"); upstream has a heading "The gdb.unwinder Module"."""
        for n, k, u, ln in self.syms():
            if n == "gdb.unwinder":
                line = page(u).split("\n")[int(ln) - 1]
                self.assertIn("gdb.unwinder", line)

    # ── links ──────────────────────────────────────────────────────────────
    def test_in_page_and_in_set_anchors_resolve(self):
        inset = {r[2] for r in self.rows}
        bad = []
        for r in self.rows:
            for u in re.findall(r"\]\(([^)\s]+)\)", page(r[2])):
                if u.startswith("#"):
                    base, frag = r[2], u[1:]
                elif "#" in u and u.split("#")[0] in inset:
                    base, frag = u.split("#", 1)
                else:
                    continue
                anc = page_path(base)[:-4] + ".anc"
                ids = set()
                if os.path.exists(anc):
                    with open(anc, encoding="utf-8") as fh:
                        ids = {l.split("\t")[0] for l in fh}
                if frag not in ids:
                    bad.append((r[1], u))
        self.assertEqual(bad, [])

    def test_no_residue(self):
        bad = []
        for r in self.rows:
            prose, _, _ = split_md(page(r[2]))
            for l in prose:
                s = re.sub(r"`[^`]*`", "", l)
                if re.search(r"&[a-z]+;|</?(div|span|dl|dt|dd|table|pre|code|a)\b|@[a-z]+\{|�|\[TABLE\]", s):
                    bad.append((r[1], l[:80]))
        self.assertEqual(bad, [])


class V171(Base):
    ver = "17.1"


class V181(Base):
    ver = "18.1"


del Base

if __name__ == "__main__":
    unittest.main()
