"""Independent audit of the Ghidra :Docs entry (key `ghidra`), ground truth from upstream.

Fixtures (fixtures/audit_ghidra/), all taken from upstream, not from our output:
  ghidradocs_trees.json  GitHub tree of GhidraDocs/ at every release tag on disk (path -> git blob sha)
  docs_code_blocks.json  <pre> blocks of GhidraDocs HTML pages, byte-exact (first newline dropped as HTML does)
  docs_headings.json     h1-h6 tree of key GhidraDocs HTML pages
  packages.txt, types.txt.gz, members.tsv.gz
                         Ghidra 12.2 javadoc (docs/GhidraAPI_javadoc.zip of the release):
                         package-search-index, type-search-index, member-search-index
                         (pkg, class, member name -> overload count)
  api_classes.json       32 key classes: detail-section count, member signatures, <pre> examples
Audit report: scratchpad/audits/ghidra.md (defect numbers D1.. used in test names).
"""
import gzip
import hashlib
import json
import os
import re
import subprocess
import tempfile
import unittest
import collections

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "audit_ghidra")
DATA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nvim", "docs", "ghidra")
TAG = "Ghidra_12.2_build"
DOCS = os.path.join(DATA, TAG, "GhidraDocs")
API = os.path.join(DATA, TAG, "api")


def fx(name):
    with open(os.path.join(FX, name), encoding="utf-8") as fh:
        return json.load(fh)


def git_blob_sha(path):
    with open(path, "rb") as fh:
        data = fh.read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def fences(lines):
    """[(lang, text)] of the fenced blocks of a markdown page."""
    out, cur, fence, lang = [], None, None, None
    for ln in lines:
        m = re.match(r"^(```+|~~~+)\s*(.*)$", ln)
        if fence is None and m:
            fence, lang, cur = m.group(1), m.group(2).strip(), []
            continue
        if fence is not None:
            if ln.strip() == fence:
                out.append((lang, "\n".join(cur)))
                fence = None
            else:
                cur.append(ln)
    return out


_SHOWN = {}


def shown(rel):
    """What the viewer shows for GhidraDocs/<rel> (runs the real docs.lua paths once for all pages)."""
    if not _SHOWN:
        pages = sorted({v["page"] for v in fx("docs_code_blocks.json").values()} | set(fx("docs_headings.json"))
                       | {"CheatSheet.html", "languages/html/pcodedescription.html", "languages/html/additionalpcode.html",
                          "languages/html/sleigh_ref.html", "languages/html/reference.html",
                          "GhidraClass/Intermediate/Scripting_withNotes.html", "GhidraClass/Debugger/A1-GettingStarted.md"})
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["nvim", "--headless", "-l", os.path.join(FX, "shown.lua"), td]
                           + [os.path.join(DOCS, p) for p in pages], check=True, timeout=900,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for i, p in enumerate(pages, 1):
                with open(os.path.join(td, "%d.md" % i), encoding="utf-8") as fh:
                    _SHOWN[p] = fh.read().split("\n")
    return _SHOWN[rel]


@unittest.skipUnless(os.path.isdir(DATA), "ghidra docs not on disk")
class GhidraDocsTree(unittest.TestCase):
    def test_every_version_matches_upstream_tree(self):
        trees = fx("ghidradocs_trees.json")
        for tag, up in trees.items():
            root = os.path.join(DATA, tag, "GhidraDocs")
            if not os.path.isdir(root):
                continue
            with self.subTest(tag=tag):
                local = {}
                for dp, _dn, fn in os.walk(root):
                    for f in fn:
                        local[os.path.relpath(os.path.join(dp, f), root)] = None
                self.assertEqual(sorted(set(up) - set(local)), [], "missing files")
                self.assertEqual(sorted(set(local) - set(up)), [], "extra files")
                # .sln/.vcproj are checked out with CRLF by .gitattributes: compare the rest by blob sha
                diff = [p for p in up if not p.endswith((".sln", ".vcproj")) and git_blob_sha(os.path.join(root, p)) != up[p]]
                self.assertEqual(diff, [])


@unittest.skipUnless(os.path.isdir(DOCS), "Ghidra 12.2 docs not on disk")
class GhidraDocsViewer(unittest.TestCase):
    def test_d2_code_blocks_fenced_byte_exact(self):
        bad = []
        for key, v in fx("docs_code_blocks.json").items():
            # byte-exact, except that whitespace-only lines at the very start/end of a <pre> may go
            tail = lambda t: re.sub(r"\A([ \t]*\n)+", "", re.sub(r"(\n[ \t]*)+\Z", "", t))
            blocks = [tail(t) for _l, t in fences(shown(v["page"]))]
            if tail(v["code"]) not in blocks:
                bad.append(key)
        self.assertEqual(bad, [], "upstream <pre> not shown as a byte-exact fenced block")

    def test_d3_fence_language_not_css_class(self):
        bad = collections.Counter()
        for p in ["languages/html/sleigh_constructors.html", "languages/html/sleigh_definitions.html",
                  "GhidraClass/Debugger/B2-Emulation.html"]:
            for lang, _t in fences(shown(p)):
                if lang in ("programlisting", "sourceCode", "screen", "literallayout"):
                    bad[(p, lang)] += 1
        self.assertEqual(dict(bad), {})

    def test_d1_no_table_placeholders(self):
        bad = {p: sum(l.count("[TABLE]") for l in shown(p)) for p in
               ["CheatSheet.html", "languages/html/pcodedescription.html", "languages/html/additionalpcode.html",
                "languages/html/sleigh_ref.html", "languages/html/reference.html"]}
        self.assertEqual({k: v for k, v in bad.items() if v}, {})

    def test_headings_of_key_pages(self):
        for page, heads in fx("docs_headings.json").items():
            got = []
            for ln in shown(page):
                m = re.match(r"^(#{1,6})\s+(.*?)\s*$", ln)
                if m:
                    t = re.sub(r"\\(.)", r"\1", m.group(2)).replace("`", "")
                    t = re.sub(r"^\*+(.*?)\*+$", r"\1", t)  # an emphasised heading (<h3><i>..</i>)
                    got.append([len(m.group(1)), " ".join(t.split())])
            with self.subTest(page=page):
                missing = [h for h in heads if h not in got]
                self.assertEqual(missing, [])

    def test_d5_no_raw_entities_in_markdown_pages(self):
        txt = "\n".join(l for l in shown("GhidraClass/Debugger/A1-GettingStarted.md") if not l.startswith("    "))
        self.assertEqual(re.findall(r"&(?:rarr|blacktriangledown|larr|nbsp);", txt), [])

    def test_d4_withnotes_wrappers_are_not_junk(self):
        txt = " ".join(shown("GhidraClass/Intermediate/Scripting_withNotes.html"))
        self.assertNotRegex(txt, r"^\s*Ghidra Scripting\s*(\?\s*)+Pop-up\s*00:00:00\s*$")


@unittest.skipUnless(os.path.isfile(os.path.join(API, "index.tsv")), "Ghidra 12.2 API set not built")
class GhidraApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = [l.split("\t") for l in open(os.path.join(API, "index.tsv"), encoding="utf-8").read().splitlines()]
        cls.symbols = [l.split("\t") for l in open(os.path.join(API, "symbols.tsv"), encoding="utf-8").read().splitlines()]

    def local_types(self):
        out = set()
        for _s, _t, p in self.index:
            if p.endswith("package-summary.md") or p == "overview.md":
                continue
            d, f = os.path.split(p[:-3])
            out.add(d.replace("/", ".") + "." + f)
        return out

    def test_d6_every_javadoc_type_has_a_page(self):
        up = set(gzip.decompress(open(os.path.join(FX, "types.txt.gz"), "rb").read()).decode().split("\n"))
        self.assertEqual(len(up), 8703)
        self.assertEqual(sorted(up - self.local_types()), [])
        self.assertEqual(sorted(self.local_types() - up), [])

    def test_d6_every_package_has_a_page(self):
        up = set(open(os.path.join(FX, "packages.txt"), encoding="utf-8").read().split())
        self.assertEqual(len(up), 604)
        got = {os.path.dirname(p).replace("/", ".") for _s, _t, p in self.index if p.endswith("package-summary.md")}
        self.assertEqual(sorted(up - got), [])

    def test_d6_every_member_in_symbols(self):
        up = {}
        for ln in gzip.decompress(open(os.path.join(FX, "members.tsv.gz"), "rb").read()).decode().split("\n"):
            p, c, n, k = ln.split("\t")
            up[(p, c, n)] = int(k)
        self.assertEqual(sum(up.values()), 93963)
        loc = collections.Counter()
        for n, k, path, _l in self.symbols:
            if k.split(":")[-1] in ("class", "interface", "enum", "annotation", "record", "package"):
                continue
            cls, _, mem = n.rpartition(".")
            loc[(os.path.dirname(path).replace("/", "."), cls, mem)] += 1
        missing = [k for k in up if loc[k] < up[k]]
        self.assertEqual(missing[:20], [], "%d members missing" % len(missing))

    def test_symbols_land_on_their_heading(self):
        cache, bad = {}, []
        for n, k, p, ln in self.symbols:
            if p not in cache:
                cache[p] = open(os.path.join(API, p), encoding="utf-8").read().split("\n")
            line = cache[p][int(ln) - 1] if int(ln) - 1 < len(cache[p]) else ""
            if n.rsplit(".", 1)[-1] not in line or (k in ("java:method", "java:field", "java:constructor") and not line.startswith("#")):
                bad.append((n, p, ln))
        self.assertEqual(bad[:10], [])

    def test_key_classes_members_signatures_examples(self):
        norm = lambda s: re.sub(r"\s+", "", s)
        for fq, v in fx("api_classes.json").items():
            md = open(os.path.join(API, v["page"]), encoding="utf-8").read()
            with self.subTest(cls=fq):
                h = re.findall(r"^#{3,6} `(.*)`\s*$", md, re.M)
                self.assertEqual(len(h), v["details"])
                hs = {norm(x) for x in h}
                self.assertEqual([s for s in v["signatures"] if norm(s) not in hs], [])
                ws = lambda t: re.sub(r"(?m)[ \t]+$", "", t).strip("\n")
                codes = [ws(t) for _l, t in fences(md.split("\n"))]
                self.assertEqual([p[:60] for p in v["pre"] if p.strip() and ws(p) not in codes], [])

    def test_d13_delinked_member_summary_has_no_merged_backticks(self):
        # Member summary rows are [`name`](#anchor)`(params)`; after the viewer drops the
        # link the two code spans touch (`name``(...)`) and markdown shows stray backticks.
        pages = ["ghidra/app/util/headless/AnalyzeHeadless.md", "ghidra/app/script/GhidraScript.md"]
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["nvim", "--headless", "-l", os.path.join(FX, "shown.lua"), td]
                           + [os.path.join(API, p) for p in pages], check=True, timeout=600,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for i, p in enumerate(pages, 1):
                lines = open(os.path.join(td, "%d.md" % i), encoding="utf-8").read().split("\n")
                # the buffer shows each link as its text (the viewer's delink step)
                lines = [re.sub(r"\[((?:`[^`]*`|[^\]])*)\]\([^()\s]*(?:\([^()]*\)[^()\s]*)*\)", r"\1", l) for l in lines]
                bad = [l[:100] for l in lines if re.search(r"[\w>\]]``\(", l)]
                with self.subTest(page=p):
                    self.assertEqual(bad[:5], [])


if __name__ == "__main__":
    unittest.main()
