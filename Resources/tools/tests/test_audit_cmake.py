"""Independent audit of the CMake :Docs entry (key `cmake`, built sites
~/.local/share/nvim/docs/cmake/<X.Y>/site).

Ground truth comes from upstream (https://cmake.org/cmake/help/vX.Y/, the
objects.inv of each version and the published HTML, fetched 2026-11-30), not
from our output. Fixtures in fixtures/audit_cmake/:
  inventory.json       docs: every page (std:doc) of 4.5, other versions as
                       {minus, plus} against 4.5; object_counts per version and
                       role; objects_4.5: every cmake:* / std:cmdoption name
  code_blocks.json     [page, n, text] <pre> blocks of 16 key pages (4.5)
  headings.json        h1-h6 of those pages (4.5) [level, text]
  genex_forms_4.5.json every `$<...>` form upstream documents as its own
                       signature in cmake-generator-expressions(7)
Audit report: scratchpad/audits/cmake.md (defect numbers D1.. in test names).
Versions not on disk are skipped, not failed.
"""
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "audit_cmake")
DATA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nvim", "docs", "cmake")


def fx(name):
    with open(os.path.join(FX, name), encoding="utf-8") as fh:
        return json.load(fh)


INV = fx("inventory.json")
VERSIONS = ["4.5", "4.4", "4.3", "4.2", "4.1"]


def site(v):
    return os.path.join(DATA, v, "site")


def on_disk(v):
    return os.path.exists(os.path.join(site(v), "index.tsv"))


def docs_of(v):
    base = set(INV["docs"]["4.5"])
    if v == "4.5":
        return base
    d = INV["docs"][v]
    return (base - set(d["minus"])) | set(d["plus"])


def rows(v):
    with open(os.path.join(site(v), "index.tsv"), encoding="utf-8") as fh:
        return [ln.rstrip("\n").split("\t") for ln in fh if ln.strip()]


def symbols(v):
    with open(os.path.join(site(v), "symbols.tsv"), encoding="utf-8") as fh:
        return [ln.rstrip("\n").split("\t") for ln in fh if ln.strip()]


def md(v, rel):
    with open(os.path.join(site(v), rel), encoding="utf-8") as fh:
        return fh.read()


def unquote(text):
    out = []
    for ln in text.split("\n"):
        while re.match(r"^\s*>( |$)", ln):
            ln = re.sub(r"^(\s*)> ?", r"\1", ln, count=1)
        out.append(ln)
    return "\n".join(out)


def fences(text):
    """Code blocks of a page (blockquote and list indentation removed)."""
    out, lines, i = [], unquote(text).split("\n"), 0
    while i < len(lines):
        m = re.match(r"^(\s*)(`{3,}|~{3,})(.*)$", lines[i])
        if m:
            ind, f = m.group(1), m.group(2)
            body = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*" + re.escape(f[0]) + "{%d,}\\s*$" % len(f), lines[i]):
                ln = lines[i]
                body.append(ln[len(ind):] if ln.startswith(ind) else ln.lstrip())
                i += 1
            out.append("\n".join(body))
        i += 1
    return out


def headings(text):
    out, fence = [], None
    for ln in unquote(text).split("\n"):
        s = ln.strip()
        m = re.match(r"^(`{3,}|~{3,})", s)
        if m:
            fence = None if fence and s.startswith(fence) else (fence or m.group(1))
            continue
        if fence:
            continue
        h = re.match(r"^(#{1,6})\s+(.*?)\s*$", s)
        if h:
            t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h.group(2))
            t = re.sub(r"(?<!\\)[`*]", "", t).replace("\\", "")
            out.append((len(h.group(1)), re.sub(r"\s+", " ", t).strip()))
    return out


class CMakeAudit(unittest.TestCase):
    def versions(self):
        vs = [v for v in VERSIONS if on_disk(v)]
        if not vs:
            self.skipTest("no CMake version on disk")
        return vs

    def test_page_inventory_every_version(self):
        for v in self.versions():
            with self.subTest(v=v):
                ours = [r[2][:-3] for r in rows(v)]
                self.assertEqual(len(ours), len(set(ours)), "duplicate rows")
                self.assertEqual(sorted(docs_of(v) - set(ours)), [], "pages missing")
                self.assertEqual(sorted(set(ours) - docs_of(v)), [], "extra pages")
                gone = [p for p in ours if not os.path.exists(os.path.join(site(v), p + ".md"))]
                self.assertEqual(gone, [])

    def test_every_object_is_a_symbol(self):
        """Every command, variable, property, module, policy, generator,
        genex, envvar, manual, cmdoption of objects.inv (4.5) is a symbol
        (case-insensitive aliases and the `cmd(anchor)` sub-signature ids
        are covered by the signature rows; genex by `$<NAME...` rows)."""
        if not on_disk("4.5"):
            self.skipTest("4.5 not on disk")
        syms = symbols("4.5")
        names = {r[0] for r in syms}
        lower = {n.lower() for n in names}
        genex = [r[0] for r in syms if r[1] == "cmake:genex"]
        miss = []
        for role, objs in INV["objects_4.5"].items():
            if role == "cmake:guide":
                continue  # test_guides_and_tutorial_steps_are_symbols covers them
            for name in objs:
                bare = name.split(":", 1)[1] if role.startswith("cmake:") and ":" in name else name
                if role == "cmake:command" and bare.endswith("()"):
                    bare = bare[:-2]
                if role == "cmake:genex":
                    ok = any(re.match(r"\$<" + re.escape(bare) + r"[:>]", g) for g in genex)
                else:
                    ok = bare in names or bare.lower() in lower
                if not ok:
                    miss.append((role, bare))
        self.assertEqual(miss, [])

    def test_symbols_land_on_their_name(self):
        for v in self.versions():
            bad = []
            cache = {}
            for r in symbols(v):
                if r[1] not in ("cmake:command", "cmake:variable", "cmake:module", "cmake:policy", "cmake:genex") and not r[1].startswith("cmake:prop"):
                    continue
                if r[2] not in cache:
                    cache[r[2]] = md(v, r[2]).split("\n")
                lines = cache[r[2]]
                n = int(r[3])
                key = re.split(r"[(:<> ]", r[0].lstrip("$<"))[0]
                if not (1 <= n <= len(lines)) or key.lower() not in lines[n - 1].lower():
                    bad.append((r[0][:60], r[2], n))
            with self.subTest(v=v):
                self.assertEqual(bad[:20], [])

    def test_d1_genex_subforms_are_symbols(self):
        """D1: every `$<...>` form upstream documents as its own signature
        (e.g. $<LIST:GET,...>, $<STRING:FIND,...>, $<PATH:...>,
        $<CXX_COMPILER_ID:...>) is a cmake:genex symbol at its heading."""
        if not on_disk("4.5"):
            self.skipTest("4.5 not on disk")
        genex = {r[0] for r in symbols("4.5") if r[1] == "cmake:genex"}
        forms = fx("genex_forms_4.5.json")
        miss = [f for f in forms if f not in genex]
        self.assertEqual(miss, [])

    def test_d2_no_junk_heading_symbols(self):
        """D2: no fragments like `$`, `,FROM:`, `,SEEK:` as symbols."""
        for v in self.versions():
            junk = [r[0] for r in symbols(v) if r[1] == "heading:code" and not re.match(r"^[A-Za-z_][\w-]*$", r[0])]
            with self.subTest(v=v):
                self.assertEqual(junk, [])

    def test_guides_and_tutorial_steps_are_symbols(self):
        """Each guide / tutorial page of objects.inv (cmake:guide) is a symbol."""
        if not on_disk("4.5"):
            self.skipTest("4.5 not on disk")
        names = {r[0] for r in symbols("4.5")}
        titles = {r[2][:-3]: r[1] for r in rows("4.5")}
        miss = []
        for name in INV["objects_4.5"]["cmake:guide"]:
            bare = name.split(":", 1)[1]
            page = "guide/" + bare if "/" in bare else None
            if bare in names or (page and titles.get(page) in names):
                continue
            miss.append(bare)
        self.assertEqual(miss, [])

    def test_d3_old_tutorial_stubs_not_listed_as_steps(self):
        """D3: the 12 redirect stubs of the pre-4.2 tutorial (:orphan: pages,
        not in any toctree) must not appear as a second 'CMake Tutorial'
        group of 'Step N' rows after the release notes."""
        for v in self.versions():
            cats = [r[0] for r in rows(v)]
            groups = [c for i, c in enumerate(cats) if i == 0 or cats[i - 1] != c]
            with self.subTest(v=v):
                self.assertEqual(len(groups), len(set(groups)), "a category appears in two separate runs")

    def test_code_blocks_byte_exact(self):
        if not on_disk("4.5"):
            self.skipTest("4.5 not on disk")
        bad = []
        for page, n, text in fx("code_blocks.json"):
            m = md("4.5", page + ".md")
            blocks = set(b.strip("\n") for b in fences(m))
            heads = {re.sub(r"\s+", " ", x).strip() for _, t in headings(m) for x in [t]}
            if text.strip("\n") in blocks or re.sub(r"\s+", " ", text).strip() in heads:
                continue
            bad.append((page, n, text[:80]))
        self.assertEqual(bad, [])

    def test_d4_linenos_block_has_no_gutter_indent(self):
        """D4: the :linenos: block of the Importing and Exporting guide is the
        source text (no leading space left by the stripped line numbers)."""
        for v in self.versions():
            blocks = fences(md(v, "guide/importing-exporting/index.md"))
            want = ("include(GNUInstallDirs)\n"
                    "include(${INSTALL_PREFIX}/${CMAKE_INSTALL_LIBDIR}/cmake/MathFunctions/MathFunctionTargets.cmake)\n"
                    "add_executable(myexe src1.c src2.c)\n"
                    "target_link_libraries(myexe PRIVATE MathFunctions::MathFunctions)")
            with self.subTest(v=v):
                self.assertIn(want, [b.strip("\n") for b in blocks])

    def test_heading_trees(self):
        """Every upstream heading of the key pages is in ours, in order, at
        the same level (ours may add signature headings per ruling 12)."""
        if not on_disk("4.5"):
            self.skipTest("4.5 not on disk")
        for page, want in fx("headings.json").items():
            got = headings(md("4.5", page + ".md"))
            it = iter(got)
            missing = [w for w in want if tuple(w) not in it]
            with self.subTest(page=page):
                self.assertEqual(missing, [])

    def test_internal_links_resolve(self):
        link = re.compile(r"\]\(((?:[^()\s]|\([^)]*\))+)\)")
        import urllib.parse
        for v in self.versions():
            bad = []
            anc = {}
            for dp, _, fs in os.walk(site(v)):
                for f in fs:
                    if not f.endswith(".md"):
                        continue
                    p = os.path.relpath(os.path.join(dp, f), site(v))
                    for m in link.finditer(open(os.path.join(dp, f), encoding="utf-8").read()):
                        h = m.group(1)
                        if re.match(r"\w+:", h):
                            continue
                        path, _, frag = h.partition("#")
                        tgt = os.path.normpath(os.path.join(os.path.dirname(p), urllib.parse.unquote(path))) if path else p
                        if not os.path.exists(os.path.join(site(v), tgt)):
                            bad.append((p, h))
                            continue
                        if frag:
                            if tgt not in anc:
                                a = os.path.join(site(v), tgt[:-3] + ".anc")
                                anc[tgt] = {ln.rsplit("\t", 1)[0] for ln in open(a, encoding="utf-8")} if os.path.exists(a) else set()
                            if urllib.parse.unquote(frag) not in anc[tgt]:
                                bad.append((p, h))
            with self.subTest(v=v):
                self.assertEqual(bad[:20], [])


if __name__ == "__main__":
    unittest.main()
