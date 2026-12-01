"""The content sets added from the task simulations (content builder):
presence, page and symbol counts, sample lookups, and the viewer pieces that
came with them.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_content_sets.py' -v

Nothing is fetched or written. A set (or a built tree under the data root)
that is not on this machine is skipped, not failed.

  libafl-api       LibAFL 0.16.1 rustdoc (11 crates, docs.rs): index rows,
                   pages, symbols (HavocScheduledMutator, InProcessExecutor,
                   StdState, InProcessExecutor members), the alias row
                   StdScheduledMutator -> HavocScheduledMutator, cross-crate
                   links without the docs.rs target triple
  gnu-* / gcc-*    the binutils 2.47 and GCC 16.2 Texinfo manuals: pages,
                   index-node symbols (LOADADDR, .pushsection, -flto) landing
                   on the indexed line
  clang site       releases.llvm.org tools/clang/docs: SanitizerCoverage page
                   with trace-pc-guard
  qemu api         <data>/qemu/<tag>/api: MachineState, MachineClass,
                   TYPE_MACHINE, DEFINE_MACHINE, CPUState, VMStateDescription,
                   qemu_plugin_*, the -d log items
  spec symbols     DWARF 5 / psABI / TIS ELF constants -> their defining row
  viewer           include_select (mdBook anchors in any comment form), the
                   LibAFL book tree (SUMMARY order, docs, fuzzers/ examples),
                   docsrs_prefilter
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
CONFIG = os.path.dirname(os.path.dirname(TOOLS))
DOCS = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(CONFIG, "Resources", "docs")
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
WEBCACHE = os.path.join(DOCS, ".webcache")


def sha(u):
    return hashlib.sha256(u.encode()).hexdigest()


def rows(path):
    with open(path, encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip()]


def page(url):
    p = os.path.join(WEBCACHE, sha(url.split("#")[0]) + ".txt")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return fh.read().split("\n")


def need(path):
    if not os.path.exists(path):
        raise unittest.SkipTest(path + " not on this machine")


class SymbolSet:
    SET = None

    @classmethod
    def setUpClass(cls):
        d = os.path.join(DOCS, cls.SET)
        need(os.path.join(d, "symbols.tsv"))
        cls.index = rows(os.path.join(d, "index.tsv"))
        cls.syms = rows(os.path.join(d, "symbols.tsv"))
        cls.by = {}
        for r in cls.syms:
            cls.by.setdefault(r[0], []).append(r)

    def lands(self, name, needle=None, kind=None):
        """`name` is a symbol whose row opens a built page at a line that
        mentions it (or `needle`)."""
        hits = self.by.get(name)
        self.assertTrue(hits, "%s: no symbol %r" % (self.SET, name))
        for r in hits:
            if kind and r[1] != kind:
                continue
            lines = page(r[2])
            if lines is None:
                continue
            ln = int(r[3])
            want = needle or name.split("::")[-1].split("(")[0].strip()
            window = "\n".join(lines[max(0, ln - 3):ln + 3])
            if want in window:
                return r
        self.fail("%s: %r never lands on a line with %r (%s)" % (self.SET, name, needle, hits[:3]))

    def test_every_symbol_has_its_page(self):
        missing = [r for r in self.syms if page(r[2]) is None]
        self.assertLessEqual(len(missing), max(2, len(self.syms) // 100), missing[:5])

    def test_pages_built(self):
        urls = [r[-1] for r in self.index if r[-1].startswith("http")]
        built = [u for u in urls if page(u) is not None]
        self.assertGreaterEqual(len(built), len(urls) * 0.99, "%d of %d built" % (len(built), len(urls)))


class LibaflApi(SymbolSet, unittest.TestCase):
    SET = "libafl-api"

    def test_crates_and_counts(self):
        crates = {r[0] for r in self.index}
        for c in ("libafl", "libafl_bolts", "libafl_core", "libafl_targets", "libafl_qemu",
                  "libafl_cc", "libafl_frida", "libafl_sugar", "libafl_libfuzzer", "libafl_derive",
                  "tuple_list_ex"):
            self.assertIn(c, crates)
        self.assertGreater(len(self.index), 3800)
        self.assertGreater(len(self.syms), 20000)
        self.assertTrue(all(r[2].startswith("https://docs.rs/") and "/0.16.1/" in r[2] for r in self.index))

    def test_items(self):
        self.lands("libafl::mutators::scheduled::HavocScheduledMutator")
        self.lands("libafl::state::StdState")
        self.lands("libafl::executors::inprocess::InProcessExecutor")
        self.lands("libafl_core::Named")

    def test_members(self):
        self.lands("libafl::mutators::scheduled::HavocScheduledMutator::new", "fn new")
        names = [n for n in self.by if n.startswith("libafl::executors::inprocess::") and n.endswith("::new")]
        self.assertTrue(names, "no InProcessExecutor ::new member")

    def test_renamed_alias(self):
        a = [r for r in self.syms if r[1] == "alias" and r[0].endswith("StdScheduledMutator")]
        self.assertTrue(a, "no alias row for StdScheduledMutator")
        self.assertIn("struct.HavocScheduledMutator.html", a[0][2])

    def test_cross_crate_links_have_no_target_triple(self):
        lines = page("https://docs.rs/libafl/0.16.1/libafl/mutators/trait.Mutator.html")
        self.assertIsNotNone(lines)
        text = "\n".join(lines)
        self.assertNotIn("x86_64-unknown-linux-gnu/libafl", text)


class GnuLd(SymbolSet, unittest.TestCase):
    SET = "gnu-ld"

    def test_script_commands(self):
        for name, needle in (("LOADADDR(section)", "LOADADDR"), ("PROVIDE", "PROVIDE"),
                             ("OVERLAY", "OVERLAY"), ("KEEP", "KEEP"), ("INSERT", "INSERT")):
            self.lands(name, needle)
        titles = [r[0] for r in self.index]
        self.assertIn("Linker Scripts / SECTIONS Command / Output Section Attributes / Output Section LMA", titles)
        self.assertEqual(titles[-1], "LD Index")

    def test_at_region_text(self):
        lines = page("https://sourceware.org/binutils/docs/ld/Output-Section-LMA.html")
        self.assertTrue(lines and any("`AT>`" in l for l in lines))


class GnuAs(SymbolSet, unittest.TestCase):
    SET = "gnu-as"

    def test_directives(self):
        self.lands(".pushsection", "pushsection")
        self.lands(".p2align", "p2align")


class GnuBinutils(SymbolSet, unittest.TestCase):
    SET = "gnu-binutils"

    def test_pages(self):
        self.assertTrue(any("readelf" in r[0] for r in self.index))


class GccManual(SymbolSet, unittest.TestCase):
    SET = "gcc-manual"

    def test_options(self):
        self.lands("flto", "-flto") if "flto" in self.by else self.lands("-flto", "flto")
        self.assertTrue(any("Extended Asm" in r[0] for r in self.index))
        self.assertTrue(all("/gcc-16.2.0/" in r[1] for r in self.index))


class GccInternals(SymbolSet, unittest.TestCase):
    SET = "gcc-internals"

    def test_count(self):
        self.assertGreater(len(self.syms), 1000)


class ClangSite(unittest.TestCase):
    def test_sanitizer_coverage(self):
        import glob
        sites = sorted(glob.glob(os.path.join(DATA, "clang", "*", "site", "SanitizerCoverage.md")))
        if not sites:
            raise unittest.SkipTest("no clang site built")
        with open(sites[-1], encoding="utf-8") as fh:
            self.assertIn("trace-pc-guard", fh.read())


class QemuApi(unittest.TestCase):
    def test_versions(self):
        import glob
        apis = glob.glob(os.path.join(DATA, "qemu", "*", "api", "symbols.tsv"))
        if not apis:
            raise unittest.SkipTest("no QEMU source API built")
        for symf in apis:
            api = os.path.dirname(symf)
            by = {}
            for r in rows(symf):
                by.setdefault(r[0], r)
            for name in ("MachineState", "MachineClass", "TYPE_MACHINE", "DEFINE_MACHINE", "CPUState",
                         "CPUClass", "DeviceState", "VMStateDescription",
                         "qemu_plugin_register_vcpu_tb_exec_cb", "in_asm", "-d in_asm"):
                self.assertIn(name, by, "%s: %s" % (api, name))
                r = by[name]
                with open(os.path.join(api, r[2]), encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
                want = name.replace("-d ", "")
                self.assertIn(want, lines[int(r[3]) - 1], "%s %s line %s" % (api, name, r[3]))
            self.assertGreater(len(by), 4000)
            idx = rows(os.path.join(api, "index.tsv"))
            for r in idx:
                self.assertTrue(os.path.exists(os.path.join(api, r[2])), r)


class SpecSymbols(unittest.TestCase):
    CASES = [
        (os.path.join(DATA, "std", "dwarf5"), {"DW_TAG_subprogram": "0x2e", "DW_FORM_strx": "0x1a",
                                               "DW_CFA_def_cfa": "DW_CFA_def_cfa", "DW_OP_fbreg": "0x91"}),
        (os.path.join(DATA, "std", "x86-64-abi"), {"R_X86_64_PC32": "S + A - P", "R_X86_64_GOTPCRELX": "R_X86_64_GOTPCRELX"}),
        (os.path.join(DOCS, "books", "books-compilers", "elf-specification"),
         {"SHT_PROGBITS": "SHT_PROGBITS", "PT_LOAD": "PT_LOAD", "DT_NEEDED": "DT_NEEDED"}),
    ]

    def test_defining_rows(self):
        ran = False
        for d, want in self.CASES:
            symf = os.path.join(d, "symbols.tsv")
            if not os.path.exists(symf):
                continue
            ran = True
            by = {}
            for r in rows(symf):
                if r[1] == "spec:constant":
                    by.setdefault(r[0], r)
            for name, needle in want.items():
                self.assertIn(name, by, "%s: %s has no spec:constant row" % (d, name))
                r = by[name]
                with open(os.path.join(d, r[2]), encoding="utf-8") as fh:
                    line = fh.read().split("\n")[int(r[3]) - 1]
                self.assertIn(name, line)
                self.assertIn(needle, line)
        if not ran:
            raise unittest.SkipTest("no spec symbols built")


class Prefilter(unittest.TestCase):
    def test_docsrs_triple(self):
        import docsrs_prefilter
        h = '<a href="https://docs.rs/libafl_core/0.16.1/x86_64-unknown-linux-gnu/libafl_core/trait.Named.html">'
        self.assertEqual(docsrs_prefilter.rewrite(h),
                         '<a href="https://docs.rs/libafl_core/0.16.1/libafl_core/trait.Named.html">')
        other = '<a href="https://docs.rs/x/1.0.0/aarch64-unknown-linux-gnu/x/index.html">'
        self.assertEqual(docsrs_prefilter.rewrite(other), other)


LUA = r"""
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local M = require("config.docs")
local out = {}
local body = { "fn x() {}", "/* ANCHOR: use */", "use a;", "// ANCHOR: inner", "use b;",
  "// ANCHOR_END: inner", "/* ANCHOR_END: use */", "# ANCHOR: py", "p = 1", "# ANCHOR_END: py",
  "<!-- ANCHOR: html -->", "<p>", "<!-- ANCHOR_END: html -->" }
out.use = M._include_select(body, "use")
out.inner = M._include_select(body, "inner")
out.py = M._include_select(body, "py")
out.html = M._include_select(body, "html")
out.all = M._include_select(body, "")
out.unknown = M._include_select(body, "nope")
out.range = M._include_select(body, "2:3")
local lib = vim.env.LIBAFL
if lib and vim.fn.isdirectory(lib) == 1 then
  local rows = M._book_tree_rows(lib, { summary = "docs/src/SUMMARY.md", exts = { "md", "rst", "txt", "adoc" }, examples = "fuzzers" })
  out.tree = vim.tbl_map(function(r) return r.disp end, rows)
  local bf = lib .. "/docs/src/baby_fuzzer/baby_fuzzer.md"
  local lines = M._clean_markdown(vim.fn.readfile(bf), vim.fs.dirname(bf))
  out.baby = lines
end
vim.fn.writefile({ vim.json.encode(out) }, vim.env.OUT)
"""


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import glob
        vers = sorted(glob.glob(os.path.join(DATA, "libafl", "*", "docs", "src", "SUMMARY.md")))
        lib = os.path.dirname(os.path.dirname(os.path.dirname(vers[-1]))) if vers else ""
        with tempfile.TemporaryDirectory() as t:
            lua, out = os.path.join(t, "t.lua"), os.path.join(t, "out.json")
            with open(lua, "w") as fh:
                fh.write(LUA)
            env = dict(os.environ, OUT=out, LIBAFL=lib)
            subprocess.run(["nvim", "--headless", "-l", lua], env=env, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(out) as fh:
                cls.r = json.load(fh)

    def test_include_anchor_in_any_comment(self):
        self.assertEqual(self.r["use"], ["use a;", "use b;"])
        self.assertEqual(self.r["inner"], ["use b;"])
        self.assertEqual(self.r["py"], ["p = 1"])
        self.assertEqual(self.r["html"], ["<p>"])

    def test_markers_never_shown(self):
        for k in ("all", "unknown", "range"):
            self.assertFalse([l for l in self.r[k] if "ANCHOR" in l], k)
        self.assertIn("fn x() {}", self.r["all"])

    def test_libafl_book_tree(self):
        if "tree" not in self.r:
            self.skipTest("LibAFL not downloaded")
        t = self.r["tree"]
        self.assertEqual(t[0], "Book: The LibAFL Fuzzing Library")
        self.assertIn("Book: Core Concepts / Executor", t)
        self.assertIn("Book: Message Passing / Spawning Instances", t)
        self.assertLess(t.index("Book: Core Concepts / Executor"), t.index("MIGRATION.md"))
        ex = [x for x in t if x.startswith("Example: fuzzers/")]
        self.assertGreaterEqual(len(ex), 60)
        self.assertLess(t.index("MIGRATION.md"), t.index(ex[0]))

    def test_baby_fuzzer_listings(self):
        if "baby" not in self.r:
            self.skipTest("LibAFL not downloaded")
        b = self.r["baby"]
        self.assertFalse([l for l in b if "ANCHOR" in l])
        self.assertLess(len(b), 600)
        self.assertTrue(any("HavocScheduledMutator::new(havoc_mutations())" in l for l in b))
        self.assertTrue(any("SimpleMonitor" in l for l in b))


if __name__ == "__main__":
    unittest.main()
