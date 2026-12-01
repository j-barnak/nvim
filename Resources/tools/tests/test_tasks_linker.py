"""Task-simulation regression tests: linkers, object formats, the toolchain.

These are the lookups a developer makes while writing a bare-metal linker
script, reading relocations, symbol versioning, dynamic linking, DWARF,
binutils and GCC/Clang flags (report: scratchpad/reports/tasksim_linker.md).
Every lookup goes through the REAL code paths of lua/config/docs.lua:

  * :DocsGrep  -> require("config.docs")._grep_cmd(query, scope[, state]),
                  run exactly as the picker runs it (rg output order);
  * scope      -> require("config.docs")._set_scope("<set>") or, for a search
                  started inside an opened page (<leader>fg), that page's
                  docs_dir (std/dwarf5, llvm/<ver>/lld/docs, ...);
  * :DocsFile  -> require("config.docs")._file_entries(nil);
  * :DocsSymbol-> require("config.docs").symbols(nil) with the fzf call stubbed.

One headless nvim evaluates everything once (setUpClass); each test reads the
result. A test whose doc set is not downloaded is skipped.

Three kinds of test:
  test_ok_*      should work today and must keep working;
  test_gap_*     expectedFailure: content or scoping the library lacks today
                 (turns green when that content or fix lands, see the report);
  test_rank_*    expectedFailure: the right page is found but buried; turns
                 green when ranking puts it in the top N.

Run:  cd ~/.config/nvim && python3 -m unittest Resources/tools/tests/test_tasks_linker.py -v
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
DATA = os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources/docs")
LLVM_VER = None
if os.path.isdir(os.path.join(DATA, "llvm")):
    _v = sorted((d for d in os.listdir(os.path.join(DATA, "llvm"))
                 if os.path.isdir(os.path.join(DATA, "llvm", d, "lld", "docs"))),
                key=lambda s: [int(x) for x in s.replace("llvmorg-", "").split(".") if x.isdigit()])
    LLVM_VER = _v[-1] if _v else None
LLVM = os.path.join(DATA, "llvm", LLVM_VER) if LLVM_VER else None
STD = os.path.join(DATA, "std")


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def url_sha(url):
    return sha(url)[:16]


# page ids (sha prefixes of the cached page file, or path fragments)
OSDEV_LS = url_sha("https://wiki.osdev.org/Linker_Scripts")


def maskray(title):
    """sha prefix of a maskray-linker page by its index title."""
    p = os.path.join(FROZEN, "maskray-linker/index.tsv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        for ln in fh:
            f = ln.rstrip("\n").split("\t")
            if f[0] == title:
                return url_sha(f[-1])
    return None


def glibc(title_tail):
    p = os.path.join(FROZEN, "glibc/index.tsv")
    with open(p, encoding="utf-8") as fh:
        for ln in fh:
            f = ln.rstrip("\n").split("\t")
            if f[0].endswith(title_tail):
                return url_sha(f[-1])
    return None


MAN_LD = sha("man:1:ld")[:16]
MAN_DLOPEN = sha("man:3:dlopen")[:16]
MAN_OBJDUMP = (sha("man:1:objdump")[:16], sha("man::objdump")[:16])

# id, scope, query, regex, expected path fragments (any), needs (paths that must exist)
LOOKUPS = []


def L(i, scope, query, expect, needs=(), regex=False):
    LOOKUPS.append({"id": i, "scope": scope or "", "query": query, "regex": regex,
                    "expect": [e for e in expect if e], "needs": list(needs)})


_ABI = os.path.join(STD, "x86-64-abi")
_DW = os.path.join(STD, "dwarf5")
_TLS = os.path.join(STD, "tls")
_GDB = os.path.join(STD, "gdb-manual")
_MRL = os.path.join(FROZEN, "maskray-linker")
_GLIBC = os.path.join(FROZEN, "glibc")
_TIS = os.path.join(FROZEN, "books/books-compilers/elf-specification")

# T1 linker script
L("T1.07", "", "KEEP(", [OSDEV_LS], [os.path.join(FROZEN, "osdev")])
L("T1.14", "", "--orphan-handling", [maskray("Understanding orphan sections")], [_MRL])
L("T1.16", "maskray-linker", "linker script",
  [maskray("Understanding orphan sections"), maskray("Exploring the section layout in linker output"),
   maskray("LLD and GNU linker incompatibilities")], [_MRL])
L("T1.01", "", "linker script", [OSDEV_LS], [os.path.join(FROZEN, "osdev")])
L("T1.12", "", "LOADADDR", ["ld/Scripts", "LOADADDR", "binutils-ld"])
L("T1.04", "", "AT>", ["ld/Scripts", "Output-Section-LMA", "binutils-ld", "linker_script"])
L("T1.17", "lld", "linker script", ["linker_script"])
L("T1.18", "llvm", "INSERT AFTER", ["linker_script"], [LLVM or "/nonexistent"])
if LLVM:
    L("T1.22", os.path.join(LLVM, "lld/docs"), "INSERT AFTER", ["linker_script"], [LLVM])
    L("T1.23", os.path.join(LLVM, "lld/docs"), "OVERWRITE_SECTIONS", ["linker_script"], [LLVM])
    L("T7.14", os.path.join(LLVM, "clang/docs"), "-fvisibility", ["clang/docs"], [LLVM])
# T2 relocations
L("T2.01", "", "R_X86_64_PC32", ["x86-64-abi"], [_ABI])
L("T2.03", "", "R_X86_64_PLT32", ["x86-64-abi"], [_ABI])
L("T2.05", "", "R_X86_64_COPY", ["x86-64-abi"], [_ABI])
L("T2.10", "", "R_X86_64_RELATIVE", ["x86-64-abi"], [_ABI])
L("T2.14", _ABI, "R_X86_64_TPOFF32", ["x86-64-abi"], [_ABI])
L("T2.04", "", "copy relocation",
  [maskray("Copy relocations, canonical PLT entries and protected visibility")], [_MRL])
L("T2.18", _TLS, "local dynamic", ["std/tls/"], [_TLS])
L("T2.19", _TLS, "local-dynamic", ["std/tls/"], [_TLS])
# T3 visibility / versioning / gc
L("T3.03", "", ".symver", [maskray("All about symbol versioning")], [_MRL])
L("T3.06", "", "STV_PROTECTED",
  [maskray("Copy relocations, canonical PLT entries and protected visibility")], [_MRL])
L("T3.07", "", "STB_WEAK", ["elf-specification", maskray("Weak symbol")], [_TIS])
L("T3.11", "", "SHF_GNU_RETAIN", [maskray("Linker garbage collection")], [_MRL])
L("T3.04", "", "GLIBC_2.2.5", [maskray("All about symbol versioning")], [_MRL])
# T4 dynamic linking
L("T4.09", "", "STT_GNU_IFUNC", ["x86-64-abi", maskray("GNU indirect function")], [_ABI])
L("T4.15", "glibc", "dynamic linker", [glibc("37 Dynamic Linker") if os.path.isdir(_GLIBC) else None], [_GLIBC])
L("T4.08", "", "dlopen", [MAN_DLOPEN, glibc("Dynamic Linker Introspection") if os.path.isdir(_GLIBC) else None], [_GLIBC])
L("T4.14", "", "LD_AUDIT", ["rtld", sha("man:8:ld.so")[:16], sha("man:7:rtld-audit")[:16]])
# T5 DWARF
L("T5.10", _DW, "DW_FORM_strx", ["std/dwarf5"], [_DW])
L("T5.14", _DW, "DW_TAG_subprogram", ["std/dwarf5"], [_DW])
L("T5.15", _DW, "DW_CFA_def_cfa", ["std/dwarf5"], [_DW])
L("T5.16", _DW, "DW_LNS_copy", ["std/dwarf5"], [_DW])
L("T5.18", _DW, ".debug_frame", ["std/dwarf5"], [_DW])
L("T5.01", "", "DW_TAG_subprogram", ["std/dwarf5"], [_DW])
L("T5.03", "", "DW_CFA_def_cfa", ["std/dwarf5"], [_DW])
# T6 binutils (man pages: only searchable once rendered)
L("T6.05", "", "--only-keep-debug", [sha("man:1:objcopy")[:16], sha("man:1:strip")[:16], "binutils/objcopy"])
L("T6.12", "", "objdump", list(MAN_OBJDUMP) + [".flyidx/binutils.txt", ".flyidx/man-1.txt"])
# T7 GCC / Clang
L("T7.06", "", "Extended Asm", ["gcc/Extended-Asm", "gcc:gcc.texi", sha("gcc:gcc.texi")[:16]])
L("T7.11", "", "Machine Constraints", ["gcc/Machine-Constraints", sha("gcc:gcc.texi")[:16]])
# T8 lld
L("T8.01", "", "Why isn't ld.lld faster", [maskray("Why isn't ld.lld faster?")], [_MRL])
L("T8.05", "", "--why-extract", [sha("man:1:ld.lld")[:16], "lld/docs", "ld.lld"])
# T9 GNU as
L("T9.03", "", "@progbits", ["as/Section", "binutils-as", "as.texi"])
# T10 ELF
L("T10.03", "", "SHT_NOBITS", ["elf-specification"], [_TIS])
L("T10.05", "", "e_phoff", ["elf-specification"], [_TIS])
L("T10.08", "elf-specification", "Program Header", ["elf-specification"], [_TIS])
# T11 GDB
L("T11.06", _GDB, "catch load", ["std/gdb-manual"], [_GDB])
L("T11.07", _GDB, "set debug-file-directory", ["std/gdb-manual"], [_GDB])
L("T11.02", "", "set debug-file-directory", ["std/gdb-manual"], [_GDB])
# noise: binary ELF samples grepped as text
L("N.01", "", "__bss_start", [], [])

# NEGATIVE cases (each asserts an exact behaviour, see TestNegative)
_LONG = ("R_X86_64_GOTPCRELX relaxation " * 12)[:300]
L("NEG.none", "", "R_X86_64_FROBNICATE42", [])
L("NEG.none_scoped", "maskray-linker", "R_X86_64_FROBNICATE42", [], [_MRL])
L("NEG.scope_mr", "maskray-linker", "DW_TAG_subprogram", [], [_MRL])
L("NEG.scope_es", "elf-series", "DW_TAG_subprogram", [], [os.path.join(FROZEN, "elf-series")])
L("NEG.scope_all", "", "DW_TAG_subprogram", [], [])
L("NEG.scope_dw", _DW, "R_X86_64_PC32", [], [_DW])
L("NEG.meta", "", "R_X86_64_(PC32|PLT32)", [])
L("NEG.meta_dot", "", "R_X86_64_PC.2", [])
L("NEG.meta_star", "", "KEEP(*(.text.ivt))", [OSDEV_LS], [os.path.join(FROZEN, "osdev")])
L("NEG.dash", "", "-fno-plt", [maskray("All about Procedure Linkage Table")], [_MRL])
L("NEG.dashdash", "", "--gc-sections", [maskray("Linker garbage collection")], [_MRL])
L("NEG.quotes", "maskray-linker", '__attribute__((visibility("hidden")))', [], [_MRL])
L("NEG.squote", "maskray-linker", "can't", [], [_MRL])
L("NEG.backslash", "", "\\.symver", [])
L("NEG.unicode", "", "ld.so — ünïcödé ✓", [])
L("NEG.long", "", _LONG, [])
L("NEG.space", "", "   ", [])
L("NEG.badregex", "", "R_X86_64_(PC32", [], regex=True)
L("NEG.regex_ok", _ABI, "R_X86_64_(PC32|PLT32)", ["x86-64-abi"], [_ABI], regex=True)
L("NEG.lower_multi", "glibc", "dynamic linker invocation",
  [glibc("37.1 Dynamic Linker Invocation") if os.path.isdir(_GLIBC) else None], [_GLIBC])
L("NEG.upper", "glibc", "DYNAMIC LINKER INVOCATION", [], [_GLIBC])

LUA = r"""
local config = vim.fn.stdpath("config")
vim.opt.rtp:prepend(config)
vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")
local D = require("config.docs")
local inp = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local out = { lookups = {}, scopes = {}, files = {}, symbols = {} }
for _, lk in ipairs(inp.lookups) do
  local scope
  if lk.scope:sub(1, 1) == "/" then scope = lk.scope elseif lk.scope ~= "" then scope = D._set_scope(lk.scope) end
  local cmd = D._grep_cmd(lk.query, scope, { regex = lk.regex })
  -- capped like the picker's own display: a whitespace-only query matches the
  -- whole library; pipefail keeps rg's exit code (141 = truncated by head)
  local r = vim.system({ "bash", "-o", "pipefail", "-c", cmd .. " | head -n 50000" }, { text = true, timeout = 120000 }):wait()
  local files, seen = {}, {}
  for l in (r.stdout or ""):gmatch("[^\n]+") do
    local p = l:match("^(.-):%d+:%d+:")
    if p and not seen[p] then seen[p] = true; files[#files + 1] = p end
  end
  local first = {}
  for l in (r.stdout or ""):gmatch("[^\n]+") do
    if #first < 5 then first[#first + 1] = l end
  end
  out.lookups[lk.id] = { files = files, scope = scope or vim.NIL, raw = (r.stdout or ""):sub(1, 400),
    code = r.code, first = first }
end
for _, s in ipairs(inp.scopes) do out.scopes[s] = D._set_scope(s) or vim.NIL end
local ok, fe = pcall(D._file_entries, nil)
if ok and type(fe) == "string" then fe = vim.split(vim.system({ "sh", "-c", fe }, { text = true }):wait().stdout or "", "\n", { trimempty = true }) end
out.files = ok and fe or {}
local fzf = require("fzf-lua")
local cap = {}
-- the picker gets either a list of rows or a shell command producing them
fzf.fzf_exec = function(lines)
  if type(lines) == "string" then
    local r = vim.system({ "sh", "-c", lines }, { text = true, timeout = 120000 }):wait()
    lines = vim.split(r.stdout or "", "\n", { trimempty = true })
  elseif type(lines) == "function" then
    local acc = {}
    pcall(lines, function(x) if x then acc[#acc + 1] = x end end)
    lines = acc
  end
  cap = lines
end
-- (the whole-library :DocsSymbol is a live search now; its full list is
-- still what the fzf list form shows: M._symbols_fzf_all)
D._symbols_fzf_all = true
pcall(D.symbols, nil)
D._symbols_fzf_all = nil
out.symbols = cap
cap = {}
pcall(D.symbols, "llvm")
out.symbols_llvm = cap
local okm, fm = pcall(D._file_entries, D._set_scope("maskray-linker"))
if okm and type(fm) == "string" then fm = vim.split(vim.system({ "sh", "-c", fm }, { text = true }):wait().stdout or "", "\n", { trimempty = true }) end
out.files_maskray = okm and fm or {}
local fh = io.open(arg[2], "w"); fh:write(vim.json.encode(out)); fh:close()
"""

R = None


def setUpModule():
    global R
    if not shutil.which("nvim") or not shutil.which("rg"):
        raise unittest.SkipTest("nvim and rg needed")
    d = tempfile.mkdtemp(prefix="tasks-linker-")
    lua, inp, outp = (os.path.join(d, n) for n in ("t.lua", "in.json", "out.json"))
    with open(lua, "w") as fh:
        fh.write(LUA)
    with open(inp, "w") as fh:
        json.dump({"lookups": LOOKUPS, "scopes": [
            "maskray-linker", "elf-series", "glibc", "elf-specification", "llvm", "lld",
            "dwarf5", "tls", "x86-64-abi", "gdb-manual", "elf-tis", "binutils", "ld", "gcc", "std"]}, fh)
    p = subprocess.run(["nvim", "--headless", "-l", lua, inp, outp], cwd=CONFIG,
                       capture_output=True, timeout=900)
    if not os.path.exists(outp):
        raise RuntimeError("headless nvim failed: %s" % (p.stderr or p.stdout)[-2000:])
    with open(outp, "rb") as fh:
        R = json.loads(fh.read().decode("utf-8", "replace"))
    shutil.rmtree(d, ignore_errors=True)
    R["files"] = [_norm_entry(x) for x in R["files"]]
    R["files_maskray"] = [_norm_entry(x) for x in R.get("files_maskray", [])]
    # :DocsSymbol rows: keep what the picker shows ("[set] sym (kind) rel" or
    # "sym  (kind)  [set] rel", then tab-separated entry data; since 2026-11-30
    # "sym<TAB>  (kind)  [set] rel<TAB>data", shown as fields 1,2)
    R["symbols"] = [_sym_display(x) for x in R["symbols"]]
    R["symbols_llvm"] = [_sym_display(x) for x in R.get("symbols_llvm", [])]


def _sym_display(x):
    f = x.split("\t")
    if len(f) > 1 and f[1].startswith("  ("):
        return f[0] + f[1]
    return f[0]


def _norm_entry(x):
    """A :DocsFile row as "[set] title", whichever layout the picker uses:
    "[set] title  (note)" (before 2026-11-29 23:40) or "title  [set]  (note)" (after)."""
    import re as _re
    x = x.split("\t")[0]
    if x.startswith("["):
        return _re.sub(r"\s+\(not (rendered|downloaded)[^)]*\)$", "", x)
    m = _re.match(r"^(.*?)  \[([^\]]+)\](.*)$", x)
    if not m:
        return x
    return "[%s] %s" % (m.group(2), m.group(1))


def _lk(i):
    return next(x for x in LOOKUPS if x["id"] == i)


class Base(unittest.TestCase):
    def pos(self, i):
        lk = _lk(i)
        for n in lk["needs"]:
            if not os.path.exists(n):
                self.skipTest("not downloaded: " + n)
        files = R["lookups"][i]["files"]
        for k, p in enumerate(files, 1):
            if any(e in p for e in lk["expect"]):
                return k, files
        return None, files

    def found(self, i, top=None):
        k, files = self.pos(i)
        lk = _lk(i)
        self.assertIsNotNone(k, "%s %r (scope %r): expected page %s not among %d hits; first: %s"
                             % (i, lk["query"], lk["scope"], lk["expect"], len(files), files[:5]))
        if top:
            self.assertLessEqual(k, top, "%s %r: expected page at %d, want top %d (needs ranking); ahead: %s"
                                 % (i, lk["query"], k, top, files[:k - 1][:5]))


def _mk_ok(i):
    return lambda self: self.found(i)


class TestOk(Base):
    """Lookups that work today (must keep working)."""


for _i in ["T1.07", "T1.14", "T1.16", "T1.22", "T1.23", "T7.14", "T2.01", "T2.03", "T2.05", "T2.10",
           "T2.14", "T2.04", "T2.18", "T3.03", "T3.06", "T3.07", "T3.11", "T3.04", "T4.09", "T4.15",
           "T4.08", "T5.10", "T5.14", "T5.15", "T5.16", "T5.18", "T8.01", "T10.03", "T10.05",
           "T10.08", "T11.06", "T11.07", "T1.01", "T6.12",
           "T2.19",   # hyphen matches a space since the search agent's 2026-11-29 change
           "T1.04", "T1.17", "T1.18", "T8.05"]:  # lld/docs searched + lld scope fixed, 2026-11-29 23:40
    if any(x["id"] == _i for x in LOOKUPS):
        setattr(TestOk, "test_ok_" + _i.replace(".", "_"), _mk_ok(_i))


# Gaps that opening a man page once hides (its render becomes searchable):
# skipped, not reported as an unexpected success, when that render exists.
RENDER_MASKED = {
    "T6.05": ["man:1:objcopy", "man:1:strip"],
    "T4.14": ["man:8:ld.so", "man:7:rtld-audit"],
}


def _rendered(key):
    return os.path.exists(os.path.join(DATA, ".webcache/local", sha(key) + ".txt"))


def _mk_gap(i, why):
    masked = [k for k in RENDER_MASKED.get(i, []) if _rendered(k)]

    @unittest.expectedFailure
    def t(self):
        self.found(i)
    if masked:
        t = unittest.skip("gap masked: %s already rendered by an earlier open" % ", ".join(masked))(t)
    t.__doc__ = why
    return t


GAPS = {
    # (2026-11-30: T5.01, T5.03, T11.02 pass: every std/* document is searched now)
    "T1.12": "GNU ld manual 'Linker Scripts' chapter not in the library (LOADADDR, AT>, OVERLAY ...)",
    "T6.05": "binutils man pages are searchable only after being opened once (objcopy/strip not rendered); no binutils manual set",
    "T7.06": "GCC manual not built (pick_gcc clone never made); Extended Asm is not in the library",
    "T7.11": "GCC manual 'Machine Constraints' not in the library",
    "T9.03": "GNU as manual not in the library (as(1) covers only command-line options)",
    "T4.14": "ld.so(8) / rtld-audit(7) are searchable only after being opened once",
}
for _i, _why in GAPS.items():
    if any(x["id"] == _i for x in LOOKUPS):
        setattr(TestOk, "test_gap_" + _i.replace(".", "_"), _mk_gap(_i, _why))


def _mk_rank(i, top):
    @unittest.expectedFailure
    def t(self):
        self.found(i, top)
    return t


RANKS = {"T1.01": 5, "T4.08": 5, "T4.15": 3, "T3.04": 5}
for _i, _n in RANKS.items():
    setattr(TestOk, "test_rank_%s_top%d" % (_i.replace(".", "_"), _n), _mk_rank(_i, _n))


class TestScopes(unittest.TestCase):
    def test_ok_frozen_sets_scope(self):
        for s in ("maskray-linker", "elf-series", "glibc"):
            if os.path.isdir(os.path.join(FROZEN, s)):
                self.assertTrue(R["scopes"][s], s)

    def test_ok_std_documents_scope_by_name(self):
        """:DocsGrep dwarf5 / tls / gdb-manual scope to that spec (fixed 2026-11-29 23:40;
        before, the name was searched as text across everything)."""
        for s in ("dwarf5", "tls", "gdb-manual", "x86-64-abi"):
            if os.path.isdir(os.path.join(STD, s)):
                self.assertTrue(R["scopes"][s] and R["scopes"][s].endswith("/std/" + s), (s, R["scopes"][s]))

    @unittest.expectedFailure
    def test_gap_root_keys_scope(self):
        """The :Docs root keys elf-tis / binutils / ld / gcc should work as :DocsGrep set names."""
        for s in ("elf-tis", "binutils", "ld"):
            self.assertTrue(R["scopes"][s], s)

    def test_gap_lld_scope_not_empty(self):
        sc = R["scopes"]["lld"]
        self.assertTrue(sc and os.path.isdir(sc) and os.listdir(sc), "lld scope %r is empty" % sc)


class TestFileList(unittest.TestCase):
    def test_ok_docsfile_lists_abi_and_tis(self):
        f = R["files"]
        if os.path.isdir(_ABI):
            self.assertTrue(any(x.startswith("[std x86-64-abi] 005 Object Files") for x in f))
        if os.path.isdir(_TIS):
            # (the row layout around the chapter file name changes with the
            # picker: "[set] 002 Book I: ...", "[set] Book I: ...  002 Book I: ...md")
            self.assertTrue(any(x.startswith("[elf-specification] ")
                                and "002 Book I: Object Files" in x for x in f))
        if os.path.isdir(os.path.join(FROZEN, "osdev")):
            self.assertIn("[osdev] Other / Linker Scripts", f)

    def test_gap_docsfile_lists_every_std_document(self):
        f = R["files"]
        for s, ch in (("dwarf5", "007 3 Program Scope Entries"), ("tls", "004 4 TLS Access Models"),
                      ("gdb-manual", "020 gdb Files")):
            if os.path.isdir(os.path.join(STD, s)):
                self.assertTrue(any(ch in x for x in f), (s, ch))

    def test_gap_docsfile_no_marker_files(self):
        """'.complete' build markers are listed as pages ([std x86-64-abi] .complete)."""
        self.assertFalse([x for x in R["files"] if x.rstrip().endswith("] .complete")])

    def test_gap_docsfile_one_row_per_man_page(self):
        """objdump is listed three times ([man] objdump, [man 1] objdump(1), [binutils] objdump(1))."""
        rows = [x for x in R["files"] if x.startswith(("[man] objdump", "[man 1] objdump(1)", "[binutils] objdump(1)"))]
        self.assertLessEqual(len(rows), 1, rows)


class TestNoise(unittest.TestCase):
    def test_ok_binary_files_not_grepped(self):
        """ELF binaries (aflpp unicorn_mode samples) were hits #1-#6 for __bss_start while
        rg ran with --text; fixed 2026-11-29, keep it so."""
        files = R["lookups"]["N.01"]["files"]
        bins = [p for p in files if "/unicorn_mode/samples/" in p and not p.endswith((".md", ".txt", ".py", ".c"))]
        self.assertFalse(bins, bins[:3])

    def test_ok_no_orphan_renders(self):
        """Every cached man render in .webcache/local has a rendered.tsv row. On 2026-11-29
        stale LD(1)/AS(1)/BASH(1) renders under old keys were searched, shown as bare
        hashes and doubled every ld(1) hit; the cache was then cleared. Keep it clean."""
        d = os.path.join(DATA, ".webcache/local")
        if not os.path.isdir(d):
            self.skipTest("no local render cache")
        rows = set()
        rt = os.path.join(d, "rendered.tsv")
        if os.path.exists(rt):
            with open(rt, encoding="utf-8", errors="replace") as fh:
                rows = {ln.split("\t", 1)[0] for ln in fh}
        orphans = [f for f in os.listdir(d) if f.endswith(".txt") and f[:-4] not in rows]
        self.assertFalse(orphans, orphans[:5])


class TestSymbols(unittest.TestCase):
    def test_ok_llvm_tool_options_indexed(self):
        if not LLVM:
            self.skipTest("LLVM not downloaded")
        s = R["symbols"]
        self.assertTrue(any("llvm-objcopy.--strip-debug" in x for x in s))
        self.assertTrue(any("llvm-readelf" in x for x in s))

    def test_spec_names_indexed(self):
        """DW_TAG_* / DW_AT_* / R_X86_64_* / STT_* / DT_* are :DocsSymbol names
        (from the DWARF 5 spec, the psABI and the ELF spec; indexed 2026-11-30)."""
        s = R["symbols"]
        for name in ("DW_TAG_subprogram", "R_X86_64_PC32", "STT_GNU_IFUNC", "DT_RUNPATH"):
            self.assertTrue(any(name in x for x in s), name)

    @unittest.expectedFailure
    def test_gap_linker_options_indexed(self):
        """GNU ld / ld.lld options (--gc-sections, --version-script) should be :DocsSymbol names."""
        s = R["symbols"]
        for name in ("--gc-sections", "--version-script"):
            self.assertTrue(any(name in x for x in s), name)


def _set_shas(setname):
    p = os.path.join(FROZEN, setname, "index.tsv")
    out = set()
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for ln in fh:
                u = ln.rstrip("\n").split("\t")[-1]
                if u.startswith("http"):
                    out.add(sha(u.split("#")[0]))
                    out.add(sha(u))
    return out


def _needs(test, i):
    for n in _lk(i)["needs"]:
        if not os.path.exists(n):
            test.skipTest("not downloaded: " + n)
    return R["lookups"][i]


RG_ERR = ("regex parse error", "error:", "rg:")


class TestNegative(unittest.TestCase):
    """Exact behaviour for queries that must NOT match, odd input, scope leaks."""

    def assertClean(self, r, what):
        # no rg error text, no shell error, exit 0 (match) or 1 (no match)
        self.assertIn(r["code"], (0, 1, 141), "%s: rg exit %s: %s" % (what, r["code"], r["raw"][:200]))
        for e in RG_ERR + ("sh:", "No such file"):
            self.assertNotIn(e, r["raw"][:400], what)

    def test_made_up_identifier_returns_nothing(self):
        for i in ("NEG.none", "NEG.none_scoped"):
            r = _needs(self, i)
            self.assertEqual(r["files"], [], i)
            self.assertEqual(r["raw"], "", "%s: output must be empty, got %r" % (i, r["raw"][:200]))
            self.assertEqual(r["code"], 1, i)

    def test_scope_respected_frozen_set(self):
        r = _needs(self, "NEG.scope_mr")
        shas = _set_shas("maskray-linker")
        leak = [p for p in r["files"] if not (p.endswith("symbols.tsv") or
                os.path.basename(p)[:-4] in shas)]
        self.assertTrue(r["files"], "maskray 'DWARF in reproducible builds' mentions DW_TAG_subprogram")
        self.assertEqual(leak, [], "hits outside maskray-linker: %s" % leak[:3])

    def test_scope_respected_set_without_term(self):
        r = _needs(self, "NEG.scope_es")
        self.assertEqual(r["files"], [], "elf-series never says DW_TAG_subprogram: %s" % r["files"][:3])
        allr = R["lookups"]["NEG.scope_all"]
        self.assertTrue(allr["files"], ":DocsGrep! must find DW_TAG_subprogram somewhere (llvm, maskray)")

    def test_scope_respected_spec_dir(self):
        r = _needs(self, "NEG.scope_dw")
        leak = [p for p in r["files"] if "/std/dwarf5/" not in p]
        self.assertEqual(leak, [], leak[:3])

    def test_metacharacters_are_literal(self):
        for i in ("NEG.meta", "NEG.meta_dot"):
            r = _needs(self, i)
            self.assertClean(r, i)
            self.assertEqual(r["files"], [], "%s: %r is literal text that occurs nowhere; got %s"
                             % (i, _lk(i)["query"], r["files"][:3]))

    def test_glob_like_literal_finds_linker_script_text(self):
        r = _needs(self, "NEG.meta_star")
        self.assertClean(r, "NEG.meta_star")
        exp = _lk("NEG.meta_star")["expect"]
        self.assertTrue(any(e in p for p in r["files"] for e in exp), r["files"][:5])

    def test_leading_dash_is_a_pattern(self):
        for i in ("NEG.dash", "NEG.dashdash"):
            r = _needs(self, i)
            self.assertClean(r, i)
            exp = _lk(i)["expect"]
            self.assertTrue(any(e in p for p in r["files"] for e in exp), (i, r["files"][:5]))

    def test_quotes_backslash_unicode_long_space_are_safe(self):
        for i in ("NEG.quotes", "NEG.squote", "NEG.backslash", "NEG.unicode", "NEG.long", "NEG.space"):
            r = _needs(self, i)
            self.assertClean(r, i)
        self.assertEqual(R["lookups"]["NEG.unicode"]["files"], [])
        self.assertEqual(R["lookups"]["NEG.long"]["files"], [])
        self.assertTrue(R["lookups"]["NEG.squote"]["files"], "maskray writes can't")

    def test_whitespace_only_query_returns_nothing(self):
        """A query of only spaces matches every whitespace run in the library (huge, slow);
        it should be treated as empty (no search)."""
        r = R["lookups"]["NEG.space"]
        self.assertEqual(r["files"], [], "%d files for '   '" % len(r["files"]))

    def test_invalid_regex_shows_rg_error(self):
        r = R["lookups"]["NEG.badregex"]
        self.assertEqual(r["files"], [])
        self.assertIn("regex parse error", r["raw"], "invalid regex must surface rg's message: %r" % r["raw"][:200])
        self.assertEqual(r["code"], 2)

    def test_valid_regex_mode(self):
        r = _needs(self, "NEG.regex_ok")
        self.assertTrue(any("x86-64-abi" in p for p in r["files"]))

    def test_lowercase_multiword_finds_capitalised_heading(self):
        r = _needs(self, "NEG.lower_multi")
        exp = _lk("NEG.lower_multi")["expect"]
        self.assertTrue(any(e in p for p in r["files"] for e in exp),
                        "'dynamic linker invocation' must find '37.1 Dynamic Linker Invocation': %s" % r["files"][:5])

    def test_uppercase_query_is_case_sensitive(self):
        r = _needs(self, "NEG.upper")
        page = glibc("37.1 Dynamic Linker Invocation")
        self.assertFalse(any(page in p for p in r["files"]), "smart-case: upper-case text must not match 'Dynamic Linker Invocation'")

    def test_docsfile_nonmatching_and_scoped(self):
        self.assertFalse([x for x in R["files"] if "frobnicate42" in x.lower()])
        fm = R["files_maskray"]
        if not os.path.isdir(_MRL):
            self.skipTest("maskray-linker missing")
        self.assertTrue(fm, "scoped :DocsFile lists maskray-linker pages")
        self.assertFalse([x for x in fm if x.startswith("[osdev]") or x.startswith("[glibc]")], fm[:3])

    def test_docsymbol_scoped_has_no_other_sets(self):
        s = R["symbols_llvm"]
        if not LLVM:
            self.skipTest("LLVM missing")
        self.assertTrue(s)
        other = [x for x in s if "[llvm " not in x]
        self.assertFalse(other, other[:3])
        self.assertFalse([x for x in R["symbols"] if "FROBNICATE42" in x])

    def test_hit_line_is_the_line_that_matches(self):
        """Opening a hit (and its preview) uses path:lnum from the rg line; that line must
        contain the query, so the page opens and previews at the right place."""
        for i in ("T2.01", "T5.14", "T1.16", "T3.06", "T11.07", "T10.08"):
            if not any(x["id"] == i for x in LOOKUPS):
                continue
            r = R["lookups"][i]
            if not r["first"]:
                continue
            q = _lk(i)["query"].lower()
            for ln in r["first"][:3]:
                path, lnum = ln.split(":")[0], None
                import re as _re
                m = _re.match(r"^(.*?):(\d+):(\d+):", ln)
                if not m:
                    continue
                path, lnum = m.group(1), int(m.group(2))
                if path.endswith(".tsv"):
                    continue
                with open(path, encoding="utf-8", errors="replace") as fh:
                    lines = fh.read().split("\n")
                text = lines[lnum - 1].lower().replace("\\", "")
                first_word = q.split()[0]
                self.assertIn(first_word, text, "%s: %s:%d does not contain %r: %r" % (i, path, lnum, q, text[:120]))


# ── SPEED: real pickers in tmux (opt-in: DOCS_TMUX_TESTS=1; slow, needs a terminal) ──
def _tmux_latency(cmd, query, timeout=10.0):
    import time
    name = "lktest%d" % os.getpid()
    subprocess.run(["tmux", "new-session", "-d", "-s", name, "-x", "200", "-y", "50", "-c", os.path.expanduser("~"), "nvim"])
    try:
        time.sleep(3)
        subprocess.run(["tmux", "send-keys", "-t", name, cmd, "Enter"])
        time.sleep(2)
        subprocess.run(["tmux", "send-keys", "-t", name, "-l", query])
        t0 = time.time()
        while time.time() - t0 < timeout:
            pane = subprocess.run(["tmux", "capture-pane", "-t", name, "-p"], capture_output=True, text=True).stdout
            if "▌" in pane:  # first result row drawn
                return time.time() - t0, pane
            time.sleep(0.05)
        return None, pane
    finally:
        subprocess.run(["tmux", "kill-session", "-t", name])


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 to run the real-picker timing")
class TestSpeed(unittest.TestCase):
    def test_scoped_grep_under_300ms(self):
        if not os.path.isdir(_MRL):
            self.skipTest("maskray-linker missing")
        t, pane = _tmux_latency(":DocsGrep maskray-linker", "linker script")
        self.assertIsNotNone(t, "no result row: " + pane[:400])
        self.assertLessEqual(t, 0.3, "scoped grep took %.2fs" % t)

    @unittest.expectedFailure  # live :DocsGrep! hangs at 0/0 (known; search agent redesigning the picker)
    def test_whole_library_grep_under_1s(self):
        t, pane = _tmux_latency(":DocsGrep!", "R_X86_64_PC32")
        self.assertIsNotNone(t, "no result row (0/0 hang?)")
        self.assertLessEqual(t, 1.0, "whole-library grep took %.2fs" % t)

    def test_docsfile_under_1s(self):
        t, pane = _tmux_latency(":enew | DocsFile", "linker scripts")
        self.assertIsNotNone(t, pane[:400])
        self.assertLessEqual(t, 1.0, "DocsFile took %.2fs" % t)



# ════════════════════════════════════════════════════════════════════════════
# ROUND 2 (2026-11-30, ROUND2_PLAN.md §2b toolchain row): the linker-side
# projects built through the REAL pickers (report: scratchpad/reports/
# tasksim_toolchains.md, per-lookup table from tmux).
#   EL an ELF loader (headers, sections, segments, dynamic tags, RELA, versions)
#   DW a DWARF 5 line-table + CFI reader     TL the four TLS models
#   LS a linker script using every command (GNU ld + lld, --why-extract, LTO)
#   SV a versioned shared library with visibility   AS inline asm + gas directives
# The lookup machinery (ranked :DocsGrep rows, :DocsSymbol/:DocsFile through
# fzf --filter with the pickers' own options) is test_tasks_toolchains.py's.
# Everything above this line is round 1 and unchanged.
# ════════════════════════════════════════════════════════════════════════════
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_tasks_toolchains as _tc  # noqa: E402


class R2Artefacts(unittest.TestCase):
    """The artefacts the round-2 linker projects built, rebuilt from scratch in a
    temp dir and inspected (each step's :Docs page:line is in the report):
      * a linker script using MEMORY, REGION_ALIAS, PHDRS (FILEHDR/PHDRS/FLAGS),
        SECTIONS with KEEP, SORT_BY_NAME, ALIGN, AT>, fill, BYTE..QUAD, NOLOAD,
        OVERLAY/NOCROSSREFS, PROVIDE/PROVIDE_HIDDEN/HIDDEN, LOADADDR, /DISCARD/,
        ASSERT; linked with GNU ld and (lld variant) ld.lld --no-check-sections;
      * INSERT AFTER .rodata augmenting the default script, with both linkers,
        and lld --why-extract on an archive;
      * a versioned shared library (version script, .symver old + default,
        -fvisibility=hidden, protected data) and the VERSION command in a script;
      * TLS: the four -ftls-model relocation sets."""

    START_S = r'''
    .section .text.boot,"ax",@progbits
    .globl _start
_start:
    lea  msg(%rip), %rsi
    mov  $1, %edi
    mov  $msglen, %edx
    mov  $1, %eax
    syscall
    lea  counter(%rip), %rax
    mov  (%rax), %edi
    mov  $60, %eax
    syscall
    .section .rodata.msg,"a"
msg: .ascii "hello from a custom linker script\n"
    .set msglen, . - msg
    .data
    .globl counter
counter: .long 42
    .section .ov1,"ax",@progbits
    ret
    .section .ov2,"ax",@progbits
    ret; ret
    .section .unused_fn,"ax",@progbits
    ret
    .section .note.GNU-stack,"",@progbits
'''
    LDS = r'''OUTPUT_FORMAT("elf64-x86-64")
OUTPUT_ARCH(i386:x86-64)
ENTRY(_start)
MEMORY
{
  @MEM@
}
REGION_ALIAS("REGION_TEXT", ROM);
PHDRS
{
  headers PT_PHDR PHDRS;
  text    PT_LOAD FILEHDR PHDRS FLAGS(5);
  data    PT_LOAD FLAGS(6);
  stack   PT_GNU_STACK FLAGS(6);
}
SECTIONS
{
  . = ORIGIN(ROM) + SIZEOF_HEADERS;
  .text : { KEEP(*(.text.boot)) *(SORT_BY_NAME(.text.*)) *(.text) } >REGION_TEXT :text
  .rodata : ALIGN(16) {
    *(.rodata .rodata.*)
    BYTE(0x11) SHORT(0x2222) LONG(0x33333333) QUAD(0x4444444444444444)
    . = ALIGN(8);
  } >ROM :text =0x90
  .data : ALIGN(8) { _sdata = .; *(.data .data.*) _edata = .; } >RAM AT>ROM :data
  _sidata = LOADADDR(.data);
  @OVERLAY@
  .bss (NOLOAD) : { __bss_start = .; *(.bss .bss.*) *(COMMON) __bss_end = .; } >RAM :data
  PROVIDE(__stack_top = ORIGIN(RAM) + LENGTH(RAM));
  PROVIDE_HIDDEN(__text_size = SIZEOF(.text));
  HIDDEN(__data_vma = ADDR(.data));
  /DISCARD/ : { *(.comment) *(.note.GNU-stack) *(.unused_fn) }
  ASSERT(SIZEOF(.text) < 0x10000, "text too big")
}
'''
    ROM_RAM = "ROM (rx)  : ORIGIN = 0x400000, LENGTH = 1M\n  RAM (rwx) : ORIGIN = 0x600000, LENGTH = 1M"
    RAM_ROM = "RAM (rwx) : ORIGIN = 0x600000, LENGTH = 1M\n  ROM (rx)  : ORIGIN = 0x400000, LENGTH = 1M"
    OVL_BFD = "OVERLAY : NOCROSSREFS\n  {\n    .ov1 { *(.ov1) }\n    .ov2 { *(.ov2) }\n  } >RAM AT>ROM :data"
    # lld: no region/phdr after OVERLAY (parse error "malformed number: >"),
    # an explicit address + AT(); and --no-check-sections (same-VMA sections)
    OVL_LLD = "OVERLAY 0x600100 : NOCROSSREFS AT (0x400200)\n  {\n    .ov1 { *(.ov1) }\n    .ov2 { *(.ov2) }\n  }"

    @classmethod
    def setUpClass(cls):
        for t in ("as", "ld", "gcc", "readelf", "nm"):
            if not shutil.which(t):
                raise unittest.SkipTest(t + " missing")
        cls.d = tempfile.mkdtemp(prefix="tasks-linker-r2-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def sh(self, cmd):
        return subprocess.run(["bash", "-c", cmd], cwd=self.d, capture_output=True, text=True, timeout=600)

    def w(self, name, text):
        with open(os.path.join(self.d, name), "w") as fh:
            fh.write(text)

    def _script(self, mem, ovl):
        return self.LDS.replace("@MEM@", mem).replace("@OVERLAY@", ovl)

    def test_linker_script_every_command_gnu_ld(self):
        self.w("start.S", self.START_S)
        self.w("boot.lds", self._script(self.ROM_RAM, self.OVL_BFD))
        r = self.sh("as -o start.o start.S && ld -T boot.lds -o boot start.o && ./boot")
        self.assertEqual(r.returncode, 42, r.stderr)
        self.assertIn("hello from a custom linker script", r.stdout)
        s = self.sh("readelf -SW boot; readelf -lW boot; nm boot").stdout
        self.assertRegex(s, r"\.ov1\s+PROGBITS\s+0+600004")
        self.assertRegex(s, r"\.ov2\s+PROGBITS\s+0+600004")          # same VMA: an overlay
        self.assertRegex(s, r"LOAD\s+\S+\s+0x0+600000\s+0x0+400068")   # .data VMA in RAM, LMA in ROM (AT>)
        self.assertRegex(s, r"0+400068 A _sidata")                     # LOADADDR(.data)
        self.assertNotIn("__stack_top", s)                              # PROVIDE: only if referenced
        self.assertNotIn(".comment", s)                                 # /DISCARD/

    def test_linker_script_lld_variant(self):
        if not shutil.which("ld.lld"):
            self.skipTest("ld.lld missing")
        self.w("start.S", self.START_S)
        self.w("boot-bfd-only.lds", self._script(self.ROM_RAM, self.OVL_BFD))
        r0 = self.sh("as -o start.o start.S && ld.lld -T boot-bfd-only.lds -o b0 start.o")
        # the GNU ld form of OVERLAY ... >RAM AT>ROM :data is rejected by lld
        self.assertNotEqual(r0.returncode, 0)
        self.assertIn("malformed number: >", r0.stderr)
        self.w("boot-lld.lds", self._script(self.RAM_ROM, self.OVL_LLD))
        r = self.sh("ld.lld -T boot-lld.lds -o boot.lld start.o --no-check-sections --threads=2 && ./boot.lld")
        self.assertEqual(r.returncode, 42, r.stderr)
        s = self.sh("readelf -SW boot.lld").stdout
        self.assertRegex(s, r"\.ov1\s+PROGBITS\s+0+600100")
        self.assertRegex(s, r"\.ov2\s+PROGBITS\s+0+600100")

    def test_insert_after_and_why_extract(self):
        self.w("tab.c", '#include <stdio.h>\nstruct ent { const char *name; int v; };\n'
               '#define E(n, v) static const struct ent e_##n __attribute__((used, section(".mytab"))) = {#n, v}\n'
               'E(alpha, 1); E(beta, 2);\nextern const struct ent __start_mytab_custom[], __stop_mytab_custom[];\n'
               'int lib_fn(void);\nint main(void) { int n = 0; for (const struct ent *e = __start_mytab_custom; '
               'e < __stop_mytab_custom; e++) n += e->v; return n + lib_fn(); }\n')
        self.w("insert.lds", "SECTIONS\n{\n  .mytab : {\n    PROVIDE(__start_mytab_custom = .);\n"
               "    KEEP(*(.mytab))\n    PROVIDE(__stop_mytab_custom = .);\n  }\n}\nINSERT AFTER .rodata;\n")
        self.w("libfn.c", "int lib_fn(void){return 0;}\n")
        self.w("unused.c", "int unused_fn(void){return 1;}\n")
        r = self.sh("gcc -O2 -c libfn.c unused.c && ar rcs libpick.a libfn.o unused.o && "
                    "gcc -O2 -o tab tab.c -Wl,-T,insert.lds -L. -lpick && ./tab")
        self.assertEqual(r.returncode, 3, r.stderr)
        sec = re.findall(r"\] (\.\S+)", self.sh("readelf -SW tab").stdout)
        self.assertEqual(sec[sec.index(".rodata") + 1], ".mytab", sec)
        if shutil.which("ld.lld"):
            r = self.sh("gcc -O2 -fuse-ld=lld -o tab.lld tab.c -Wl,-T,insert.lds -L. -lpick "
                        "-Wl,--why-extract=why.txt && ./tab.lld; cat why.txt")
            self.assertIn("libpick.a(libfn.o)\tlib_fn", r.stdout)
            self.assertNotIn("unused.o", r.stdout)

    def test_versioned_shared_library(self):
        self.w("libv.c", '#define API __attribute__((visibility("default")))\n'
               'API int area_v1(int w) { return w * w; }\n__asm__(".symver area_v1, area@VERS_1.0");\n'
               'API int area_v2(int w, int h) { return w * h; }\n__asm__(".symver area_v2, area@@VERS_2.0");\n'
               'int helper(int x) { return x + 1; }\n'
               '__attribute__((visibility("protected"))) int counter = 0;\n'
               'API int bump(void) { return helper(++counter); }\n')
        # area must be listed in VERS_1.0 too: with only "local: *" there the
        # non-default area@VERS_1.0 is localized (dropped from .dynsym)
        self.w("libv.map", "VERS_1.0 {\n  global: area; bump; counter;\n  local: *;\n};\n"
               "VERS_2.0 {\n  global: area;\n} VERS_1.0;\n")
        self.w("use.c", "int area(int, int); int bump(void);\nint main(void) { return area(3, 4) + bump(); }\n")
        r = self.sh("gcc -fPIC -fvisibility=hidden -O2 -shared -Wl,--version-script=libv.map "
                    "-Wl,-soname,libv.so.1 -o libv.so.1 libv.c && ln -sf libv.so.1 libv.so && "
                    "gcc -o use use.c -L. -lv -Wl,-rpath,'$ORIGIN' && ./use")
        self.assertEqual(r.returncode, 14, r.stderr)
        nm = self.sh("nm -D --defined-only libv.so.1").stdout
        for want in ("T area@@VERS_2.0", "T area@VERS_1.0", "T bump@@VERS_1.0", "B counter@@VERS_1.0"):
            self.assertIn(want, nm)
        self.assertNotIn("helper", nm)
        self.assertIn(".protected counter", self.sh("objdump -T libv.so.1").stdout)
        self.assertIn("VERS_2.0", self.sh("readelf -V use").stdout)

    def test_version_command_in_implicit_script(self):
        self.w("libfn.c", "int lib_fn(void){return 0;}\nint other(void){return 1;}\n")
        self.w("ver.lds", "VERSION {\n  LIBX_1.0 { global: lib_fn; local: *; };\n}\n")
        # as an input file (implicit script), not -T: -T replaces the default
        # script and gives an RWX LOAD segment
        r = self.sh("gcc -shared -fPIC -o libx.so libfn.c ver.lds && nm -D --defined-only libx.so")
        self.assertIn("T lib_fn@@LIBX_1.0", r.stdout, r.stderr)
        self.assertNotIn("other", r.stdout)

    def test_tls_models_relocations(self):
        self.w("tls.c", "extern __thread int ext_tls;\nstatic __thread int loc_tls = 5;\n"
               "int get_ext(void) { return ext_tls; }\nint get_loc(void) { return loc_tls; }\n")
        want = {"global-dynamic": "R_X86_64_TLSGD", "local-dynamic": "R_X86_64_TLSLD",
                "initial-exec": "R_X86_64_GOTTPOFF", "local-exec": "R_X86_64_TPOFF32"}
        for model, rel in want.items():
            r = self.sh("gcc -O2 -fPIC -ftls-model=%s -c tls.c -o t.o && readelf -rW t.o" % model)
            self.assertIn(rel, r.stdout, model)
        self.assertIn("R_X86_64_DTPOFF32", self.sh("gcc -O2 -fPIC -ftls-model=local-dynamic -c tls.c -o t.o && readelf -rW t.o").stdout)


# Round-2 lookups (live rank = bound; grep >= 2). Truncated live rows (long
# breadcrumb titles, e.g. "Linker Scripts / SECTIONS Command / Input Section
# Description / I..") are matched on the full title here; the truncation itself
# is reported (viewer) in the report.
R2 = [
    ('EL01', 'g', 'elf-tis', 'e_shstrndx', ['elf-specification', 'Object Files'], 2, None),  # section name string table index
    ('EL02', 'g', 'elf-tis', 'SHT_NOBITS', ['Object Files'], 2, None),  # section type
    ('EL03', 'g', 'elf-tis', 'PT_INTERP', ['Program Loading'], 2, None),  # segment type
    ('EL04', 'g', 'elf-tis', 'DT_NEEDED', ['Dynamic Linking', 'Program Loading'], 2, None),  # dynamic tag
    ('EL05', 'g', 'abi', 'R_X86_64_GLOB_DAT', ['x86-64-abi'], 2, None),  # relocation type
    ('EL06', 'g', 'abi', 'R_X86_64_JUMP_SLOT', ['x86-64-abi'], 2, None),  # relocation type
    ('EL07', 'g', 'abi', 'R_X86_64_IRELATIVE', ['x86-64-abi'], 2, None),  # relocation type
    ('EL08', 'g', '!', 'SHT_GNU_verdef', ['elf(5)', 'elf.5', 'symbol versioning'], 5, None),  # version definitions section
    ('EL09', 'g', '!', 'vd_ndx', ['elf(5)', 'elf.5', 'symbol versioning'], 2, None),  # Verdef field
    ('EL10', 'g', '!', 'DT_RUNPATH', ['ld.so', 'elf(5)', 'elf.5'], 2, None),  # rpath vs runpath
    ('EL11', 's', 'elf-tis', 'SHT_DYNSYM', ['SHT_DYNSYM '], 1, None),  # symbol entry
    ('EL12', 's', 'abi', 'R_X86_64_RELATIVE', ['R_X86_64_RELATIVE '], 1, None),  # symbol entry
    ('EL13', 'g', '!', 'PT_GNU_STACK', ['elf(5)', 'elf.5', 'x86-64-abi', 'MaskRay'], 2, None),  # GNU segment
    ('EL14', 'g', '!', 'DT_GNU_HASH', ['elf(5)', 'elf.5', 'hash'], 3, None),  # GNU hash table tag
    ('EL15', 'f', 'elf-series', 'dynamic', ['elf-series'], 1, None),  # ELF series chapter
    ('EL16', 'f', 'man5', 'elf', ['elf'], 1, None),  # man 5 elf
    ('EL17', 'g', 'maskray-linker', 'VERSYM_HIDDEN', ['symbol versioning'], 2, None),  # hidden bit 0x8000
    ('EL18', 'g', '!', 'DT_RELR', ['RELR'], 3, None),  # packed relative relocs
    ('DW01', 's', 'dwarf', 'DW_LNS_advance_pc', ['DW_LNS_advance_pc '], 1, None),  # standard opcode
    ('DW02', 's', 'dwarf', 'DW_LNE_set_address', ['DW_LNE_set_address '], 1, None),  # extended opcode
    ('DW03', 's', 'dwarf', 'DW_LNCT_path', ['DW_LNCT_path '], 1, None),  # v5 entry format
    ('DW04', 'g', 'dwarf', 'line_range', ['6 Other Debugging'], 2, None),  # header field
    ('DW05', 'g', 'dwarf', 'special opcode', ['6 Other Debugging'], 3, None),  # special opcode formula
    ('DW06', 'g', 'dwarf', 'opcode_base', ['6 Other Debugging'], 2, None),  # header field
    ('DW07', 's', 'dwarf', 'DW_CFA_advance_loc', ['DW_CFA_advance_loc '], 1, None),  # CFA op
    ('DW08', 's', 'dwarf', 'DW_CFA_def_cfa_expression', ['DW_CFA_def_cfa_expression '], 1, None),  # CFA op
    ('DW09', 'g', 'dwarf', 'code_alignment_factor', ['6 Other Debugging'], 2, None),  # CIE field
    ('DW10', 'g', 'dwarf', 'augmentation', ['6 Other Debugging'], 2, None),  # CIE augmentation string
    ('DW11', 's', 'dwarf', 'DW_FORM_line_strp', ['DW_FORM_line_strp '], 1, None),  # form
    ('DW12', 's', 'dwarf', 'DW_OP_breg', ['DW_OP_breg'], 1, None),  # expression op
    ('DW13', 'g', 'abi', 'DW_EH_PE', ['x86-64-abi'], 5, ('content', 'DW_EH_PE_* encodings are defined by the LSB Core spec (Exception Frames), not the psABI; LSB is not in the library', 'content')),  # .eh_frame pointer encoding
    ('DW14', 'g', 'abi', 'DWARF Register Number Mapping', ['x86-64-abi'], 2, None),  # regno -> rsp/rip
    ('DW15', 'f', 'dwarf', 'other debugging', ['6 Other Debugging'], 1, None),  # chapter by name
    ('DW16', 's', 'dwarf', 'DW_TAG_subprogram', ['DW_TAG_subprogram '], 1, None),  # tag
    ('DW17', 's', 'dwarf', 'DW_AT_high_pc', ['DW_AT_high_pc '], 1, None),  # attribute
    ('TL01', 'g', 'tls', 'R_X86_64_TLSGD', ['std tls'], 2, None),  # GD reloc
    ('TL02', 'g', 'tls', 'R_X86_64_TLSLD', ['std tls'], 2, None),  # LD reloc
    ('TL03', 'g', 'tls', 'R_X86_64_DTPOFF32', ['std tls'], 2, None),  # LD offset
    ('TL04', 'g', 'tls', 'R_X86_64_GOTTPOFF', ['std tls'], 2, None),  # IE reloc
    ('TL05', 'g', 'tls', 'R_X86_64_TPOFF32', ['std tls'], 2, None),  # LE reloc
    ('TL06', 'g', 'tls', '__tls_get_addr', ['std tls'], 2, None),  # GD/LD call
    ('TL07', 'g', 'tls', 'initial exec', ['TLS Access Models'], 2, None),  # IE model section (lower case)
    ('TL08', 'g', 'tls', 'PT_TLS', ['std tls'], 2, None),  # TLS segment
    ('TL09', 'g', 'gcc-manual', '-ftls-model', ['Code Gen'], 2, None),  # gcc option
    ('TL10', 'g', 'gcc-manual', 'tls_model', ['Variable Attributes', 'Common Attributes'], 3, None),  # attribute
    ('TL11', 'g', 'maskray-linker', 'TLSDESC', ['thread-local storage'], 2, None),  # TLS descriptors
    ('TL12', 'f', 'tls', 'access models', ['TLS Access Models'], 1, None),  # chapter by name
    ('TL13', 's', 'abi', 'R_X86_64_TLSGD', ['R_X86_64_TLSGD '], 1, None),  # symbol entry
    ('TL14', 'g', 'tls', 'local exec', ['TLS Access Models', 'Linker Optimizations'], 2, None),  # LE model (lower case)
    ('LS01', 'f', 'gnu-ld', 'memory command', ['MEMORY Command'], 1, None),  # MEMORY
    ('LS02', 'g', 'gnu-ld', 'PHDRS', ['PHDRS Command'], 2, None),  # PHDRS
    ('LS03', 'g', 'gnu-ld', 'FILEHDR', ['PHDRS Command'], 2, None),  # PHDRS keyword
    ('LS04', 'g', 'gnu-ld', 'KEEP(', ['Input Section and Garbage Collection'], 2, None),  # KEEP
    ('LS05', 'g', 'gnu-ld', 'AT>', ['Output Section LMA'], 2, None),  # load region
    ('LS06', 'g', 'gnu-ld', 'PROVIDE_HIDDEN', ['PROVIDE_HIDDEN'], 2, None),  # PROVIDE_HIDDEN
    ('LS07', 'g', 'gnu-ld', 'INSERT AFTER', ['Other Linker Script Commands'], 2, None),  # INSERT
    ('LS08', 'g', 'gnu-ld', 'NOCROSSREFS', ['Overlay Description', 'Other Linker Script Commands'], 2, None),  # OVERLAY
    ('LS09', 'g', 'gnu-ld', 'SIZEOF_HEADERS', ['Builtin Functions'], 3, None),  # builtin
    ('LS10', 'g', 'gnu-ld', 'REGION_ALIAS', ['memory regions', 'REGION_ALIAS'], 2, None),  # region alias
    ('LS11', 'g', 'gnu-ld', 'SORT_BY_INIT_PRIORITY', ['Input Section Wildcard Patterns'], 3, None),  # init_array order
    ('LS12', 'g', 'gnu-ld', '/DISCARD/', ['Output Section Discarding'], 2, None),  # discard
    ('LS13', 'g', 'gnu-ld', 'NOLOAD', ['Output Section Type'], 3, None),  # NOLOAD
    ('LS14', 'g', 'lld', 'OVERLAY', ['linker_script'], 2, None),  # lld overlay support
    ('LS15', 'g', 'lld', '--why-extract', ['ld.lld', 'ReleaseNotes', 'lld'], 2, None),  # lld option
    ('LS16', 'f', 'man1', 'ld.lld', ['ld.lld'], 1, None),  # man ld.lld
    ('LS17', 'g', '!', '--no-check-sections', ['ld.lld', 'Options'], 2, None),  # overlap check off
    ('LS18', 'g', '!', '--thinlto-jobs', ['ld.lld', 'ThinLTO'], 2, None),  # ThinLTO parallelism
    ('LS19', 'g', 'ld', 'INSERT AFTER', ['Other Linker Script Commands'], 5, ('defect', 'search', ":DocsGrep ld says 'ld is not downloaded yet' - the root keys ld/as do not resolve to gnu-ld/gnu-as (M._set_scopes)")),  # :DocsGrep with the root key
    ('LS20', 's', 'gnu-ld', '--gc-sections', ['--gc-sections '], 1, None),  # option symbol
    ('LS22', 'g', '!', '--lto-O', ['ld.lld', 'LTO'], 2, None),  # lld LTO opt level
    ('SV01', 'g', 'gnu-ld', 'VERSION Command', ['VERSION Command'], 2, None),  # version node syntax
    ('SV02', 'g', 'gnu-ld', '--version-script', ['Command-line Options', 'VERSION Command'], 2, None),  # option
    ('SV03', 's', 'gnu-as', '.symver', ['.symver '], 1, None),  # .symver directive
    ('SV04', 'g', 'maskray-linker', 'local: *', ['symbol versioning'], 2, None),  # local catch-all
    ('SV05', 'g', 'gcc-manual', 'visibility ("hidden")', ['Attributes'], 2, None),  # visibility attribute
    ('SV06', 's', 'gcc-manual', '-fvisibility', ['-fvisibility'], 1, None),  # option
    ('SV07', 'g', 'gnu-binutils', '--dynamic', ['nm'], 2, None),  # nm -D
    ('SV08', 'g', 'gnu-binutils', '--version-info', ['readelf'], 2, None),  # readelf -V
    ('SV09', 'g', '!', 'STV_PROTECTED', ['protected visibility', 'elf(5)', 'elf.5'], 2, None),  # protected visibility
    ('SV10', 'g', '!', '-soname', ['ld.bfd(1)'], 3, None),  # soname
    ('SV11', 's', 'gnu-ld', '--version-script', ['--version-script'], 1, ('defect', 'build', "gnu-ld symbols.tsv drops 45 of 52 '--opt=ARG' LD Index entries (--version-script, --defsym, --entry, --dynamic-list, --build-id...)")),  # option symbol
    ('SV12', 'f', 'man1', 'nm', ['nm'], 1, None),  # man nm
    ('SV13', 'g', 'maskray-linker', 'non-default version', ['symbol versioning'], 2, None),  # foo@v1 vs foo@@v2
    ('AS01', 'g', 'gnu-as', '.cfi_rel_offset', ['CFI directives'], 2, None),  # CFI
    ('AS02', 'g', 'gnu-as', '.cfi_adjust_cfa_offset', ['CFI directives'], 2, None),  # CFI
    ('AS03', 's', 'gnu-as', '.macro', ['.macro '], 1, None),  # macro directive
    ('AS04', 'g', 'gnu-as', 'vararg', ['.macro'], 2, None),  # macro varargs
    ('AS05', 's', 'gnu-as', '.rept', ['.rept '], 1, None),  # rept
    ('AS06', 's', 'gnu-as', '.irp', ['.irp '], 1, None),  # irp
    ('AS07', 'g', 'gnu-as', '.loc fileno', ['.loc'], 2, None),  # line info
    ('AS08', 'g', 'gnu-as', '@progbits', ['.section'], 2, None),  # section type
    ('AS09', 'g', 'gcc-manual', 'asm goto', ['Extended Asm', 'Goto Labels'], 3, None),  # asm goto
    ('AS10', 'f', 'gcc-manual', 'machine constraints', ['Constraints for Particular Machines'], 1, None),  # x86 constraint letters
    ('AS11', 'g', 'gcc-manual', 'Clobbers and Scratch Registers', ['Clobbers and Scratch Registers'], 2, None),  # clobbers
    ('AS12', 'g', 'gcc-manual', '%l', ['Goto Labels', 'Extended Asm'], 2, None),  # label operand
    ('AS13', 'f', 'gnu-as', 'i386 syntax', ['i386'], 1, None),  # AT&T syntax page
    ('AS14', 's', 'gnu-as', '.p2align', ['.p2align'], 1, None),  # alignment

]
R2_COL = _tc.Collector(R2)
R2_PROJECTS = [
    ("EL", "ELF loader: ehdr/shdr/phdr, every SHT_/PT_/DT_/R_X86_64_ name, Verdef/Verneed/versym (built, run, == readelf)"),
    ("DW", "DWARF 5 .debug_line state machine + .eh_frame CIE/FDE DW_CFA decoder (built, run, == llvm-dwarfdump)"),
    ("TL", "TLS models: GD/LD/IE/LE relocations, __tls_get_addr, -ftls-model, tls_model"),
    ("LS", "linker script with every command, GNU ld + ld.lld (OVERLAY, INSERT, --why-extract, --threads, ThinLTO)"),
    ("SV", "versioned shared library: version script, .symver, visibility, VERSION command"),
    ("AS", "inline asm (constraints, clobbers, asm goto) + gas (.cfi_*, .macro/.irp, .rept, .loc, .section)"),
]
for _p, _doc in R2_PROJECTS:
    _cls = type("R2Lookups" + _p, (unittest.TestCase,), {"__doc__": _doc})
    _tc.install(_cls, R2_COL, [r for r in R2 if r[0].startswith(_p)])
    globals()["R2Lookups" + _p] = _cls
del _cls


if __name__ == "__main__":
    unittest.main()
