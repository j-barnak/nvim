"""Toolchain task simulation, round 2 (ROUND2_PLAN.md §2/§2b, row "Valgrind, GDB,
..., lldb"): a developer building real artefacts using only :Docs.

Report (per-lookup table from the REAL pickers in tmux, build/run logs, defects):
scratchpad/reports/tasksim_toolchains.md. The linker-side projects (ELF loader,
DWARF reader, TLS models, linker script, versioned library, inline asm/gas) are
in test_tasks_linker.py ("ROUND 2" section), which imports the machinery here.

Projects in this file:
  VG  a memcheck/callgrind/helgrind/massif session + a custom Valgrind tool
  GD  a GDB Python extension (pretty-printer, gdb.Command, gdb.Breakpoint
      subclass), a gdbserver remote session, GDB command scripting
  MK  a Makefile using every function family (.ONESHELL, order-only, ...)
  GC  a GCC plugin + GIMPLE pass (gccint), attributes, builtins, -f/-W options
  LV  an LLVM new-PM pass plugin, a Clang libTooling tool + AST matchers
  SN  ASan/UBSan/TSan/MSan builds + SanitizerCoverage callbacks
  LB  an lldb Python script (command, summary provider, bp callback)
  BA  a bash script (expansions, arrays, traps, coproc, nameref)
  MN  man pickers (ld.so(8), dlopen(3), elf(5), objdump(1), ld.lld(1), ...)

Each lookup is (id, picker, set, query, expected row fragments, rank bound, gap):
  picker  g = :DocsGrep <set>   M._grep_pipeline(q, M._set_scope(set)) - the
                                ranked rows the live picker shows ("!" = whole library)
          s = :DocsSymbol <set> rows M.symbols(set) hands fzf-lua, through
                                fzf --filter with the picker's SYMBOL_FZF options
          f = :DocsFile <set>   M._file_entries(M._set_scope(set)) through fzf
                                --filter with M._list_fzf_opts (as docs_fzf_exec)
  gap     None                  must pass;
          ("defect", owner, why) a :Docs defect (search/viewer/build/converter):
                                a PLAIN test that fails until the owner fixes it;
          ("content", where)    genuinely not in the library (the text lives
                                elsewhere upstream): expectedFailure, reason given.

Live-picker classes (DOCS_TMUX_TESTS=1) drive tmux; speed bounds are asserted
only with DOCS_SPEED_TESTS=1 (the simulation ran at load ~200-250).
Heavy artefact builds (Valgrind tool, LLVM pass plugin, libTooling) run with
DOCS_BUILD_TESTS=1.

Run:  cd ~/.config/nvim && python3 -m unittest Resources/tools/tests/test_tasks_toolchains.py -v
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NVIM_CFG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(NVIM_CFG, "Resources", "docs")
FZF = shutil.which("fzf")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
xfail = (lambda f: f) if os.environ.get("TASKS_SHOW_XFAIL") else unittest.expectedFailure

# ── machinery (shared with test_tasks_linker.py ROUND 2) ──────────────────────


def nvim_lua(code, timeout=1800):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


COLLECT_LUA = r"""
vim.notify = function() end
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild", 1, true) or s:find(" pull", 1, true) or s:find("fetch", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "blocked by test" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
local fz = require("fzf-lua")
local caps = {}
fz.fzf_exec = function(e, o) caps[#caps + 1] = { e = e, o = o or {} } end
fz.fzf_live = function(_, o) caps[#caps + 1] = { e = {}, o = o or {} } end
local d = require("config.docs")
local IN = vim.json.decode(INPUT)
local out = { pipe = {}, scopes = {}, ambiguous = {}, symbols = {}, sym_opts = {}, files = {}, file_opts = {} }
local function scope_of(name)
  if name == "!" or name == "" then return nil end
  return d._set_scope(name) or ("/nonexistent/" .. name)
end
for _, name in ipairs(IN.scopes) do
  d._last_ambiguous = nil
  out.scopes[name] = d._set_scopes(name) or vim.NIL
  out.ambiguous[name] = d._last_ambiguous or vim.NIL
end
for i, g in ipairs(IN.grep) do
  out.pipe[i] = (d._grep_pipeline(g[2], scope_of(g[1]), g[3] and { regex = true } or nil))
end
for _, set in ipairs(IN.symsets) do
  caps = {}
  pcall(d.symbols, set)
  local rows = caps[1] and caps[1].e or {}
  if type(rows) == "string" then
    rows = vim.split(vim.system({ "sh", "-c", rows }, { text = true }):wait().stdout or "", "\n", { trimempty = true })
  elseif type(rows) == "function" then
    local acc = {}
    pcall(rows, function(x) if x then acc[#acc + 1] = x end end)
    rows = acc
  end
  out.symbols[set] = rows
  out.sym_opts[set] = caps[1] and caps[1].o.fzf_opts or d._SYMBOL_FZF or vim.empty_dict()
end
local LIST = { ["--tiebreak"] = "begin,chunk,length,index", ["--no-multi"] = true }
for _, set in ipairs(IN.filesets) do
  local ok, fe = pcall(d._file_entries, scope_of(set))
  if ok and type(fe) == "string" then
    fe = vim.split(vim.system({ "sh", "-c", fe }, { text = true }):wait().stdout or "", "\n", { trimempty = true })
  end
  out.files[set] = ok and fe or {}
  out.file_opts[set] = d._list_fzf_opts(out.files[set], LIST)
end
io.stdout:write(vim.json.encode(out))
"""


class Collector:
    """One headless nvim evaluates every lookup of a table (lazily, once)."""

    def __init__(self, table, extra_scopes=()):
        self.table = table
        self.extra_scopes = list(extra_scopes)
        self._d = None
        self._pipe = {}

    def data(self):
        if self._d is None:
            grep = sorted({(x[2], x[3], False) for x in self.table if x[1] == "g"})
            symsets = sorted({x[2] for x in self.table if x[1] == "s"})
            filesets = sorted({x[2] for x in self.table if x[1] == "f"})
            scopes = sorted({x[2] for x in self.table if x[2] != "!"} | set(self.extra_scopes))
            inp = {"grep": [list(x) for x in grep], "symsets": symsets, "filesets": filesets, "scopes": scopes}
            out = nvim_lua(COLLECT_LUA.replace("INPUT", json.dumps(json.dumps(inp))))
            self._d = json.loads(out)
            self._d["grep_index"] = {(x[0], x[1]): i for i, x in enumerate(grep)}
        return self._d

    def rows(self, set_, q):
        """Ranked :DocsGrep rows: [display, kind, path, lnum, col, provider, title, text, exact]."""
        key = (set_, q)
        if key not in self._pipe:
            cmd = self.data()["pipe"][self.data()["grep_index"][key]]
            p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=600)
            self._pipe[key] = [(_ANSI.sub("", l).split("\t") + [""] * 9)[:9] for l in p.stdout.split("\n") if l]
        return self._pipe[key]

    def lookup(self, kind, set_, q):
        """-> [(display text incl. title, path, lnum)] in picker order."""
        if kind == "g":
            return [(r[0] + " " + r[6], r[2], r[3]) for r in self.rows(set_, q) if r[1] != "n"]
        if kind == "s":
            rows = self.data()["symbols"].get(set_) or []
            got = fzf_filter(rows, q, self.data()["sym_opts"].get(set_))
            return [(sym_display(r), "", "") for r in got]
        if kind == "f":
            files = self.data()["files"].get(set_) or []
            got = fzf_filter(files, q, self.data()["file_opts"].get(set_))
            return [(r.split("\t")[0], "", "") for r in got]
        raise ValueError(kind)


_MATCH_OPTS = ("--exact", "--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme",
               "--algo", "--ansi", "-i", "+i", "--literal")


def fzf_args(fo):
    args = []
    for k in _MATCH_OPTS:
        v = (fo or {}).get(k)
        if v is None or v is False:
            continue
        args.append(k if v is True else "%s=%s" % (k, str(v).replace("\\t", "\t")))
    return args


def sym_display(row):
    return "".join(str(row).split("\t")[:2])


def fzf_filter(rows, query, opts=None):
    if not rows:
        return []
    p = subprocess.run([FZF, "--filter", query] + fzf_args(opts), input="\n".join(map(str, rows)),
                       capture_output=True, text=True, timeout=300)
    return p.stdout.splitlines()


def _fold(s):
    return re.sub(r"[‐-―−]", "-", s).replace("’", "'").lower()


def _line_at(path, lnum):
    try:
        with open(path, errors="replace") as fh:
            lines = fh.read().split("\n")
    except OSError:
        return ""
    n = int(lnum or 0)
    return "\n".join(lines[max(0, n - 2):n + 1])


PICKER = {"g": ":DocsGrep", "s": ":DocsSymbol", "f": ":DocsFile"}


def make_lookup_test(col, lid, kind, set_, q, exp, n, gap, needs=()):
    def t(self):
        if FZF is None and kind != "g":
            self.skipTest("fzf not installed")
        for p in needs:
            if not os.path.exists(p):
                self.skipTest("not downloaded: " + p)
        rows = col.lookup(kind, set_, q)
        r = next((k for k, row in enumerate(rows, 1)
                  if any(e.lower() in (row[0] + " " + row[1]).lower() for e in exp)), 0)
        where = ""
        if gap:
            where = " - %s" % " / ".join(gap[1:])
        self.assertTrue(0 < r <= n, "%s %s %s %r: %s at row %d of %d (want <= %d)%s; top: %s"
                        % (lid, PICKER[kind], set_, q, exp, r, len(rows), n, where, [row[0][:90] for row in rows[:3]]))
        if kind == "g":
            row = rows[r - 1]
            if row[1] and row[2]:
                near = _line_at(row[1], row[2])
                word = _fold(q.split()[0]).strip("-$(&:")[:24]
                self.assertIn(word, _fold(near).replace("\\", ""),
                              "%s %r: row %d opens %s:%s, which does not show it" % (lid, q, r, row[1], row[2]))
    t.__doc__ = "%s %s %s %r -> %s (top %d)%s" % (lid, PICKER[kind], set_, q, exp[0], n,
                                                  (" [%s]" % gap[0]) if gap else "")
    if gap and gap[0] == "content":
        return xfail(t)
    return t


def install(cls, col, table, needs=None):
    for row in table:
        lid, kind, set_, q, exp, n, gap = row[:7]
        setattr(cls, "test_%s" % lid, make_lookup_test(col, lid, kind, set_, q, exp, n, gap, (needs or {}).get(lid, ())))


def tmux_ok():
    return bool(os.environ.get("DOCS_TMUX_TESTS")) and shutil.which("tmux") is not None


class LiveTmux:
    """One nvim in tmux, driven like a user (unique session name)."""

    def __init__(self, tag):
        self.s = "tt_toolchains_%s_%d" % (tag, os.getpid())
        subprocess.run(["tmux", "new-session", "-d", "-s", self.s, "-x", "200", "-y", "50", "nvim"], check=True)
        self.wait(lambda p: "~" in p, 120)
        time.sleep(2)

    def close(self):
        subprocess.run(["tmux", "kill-session", "-t", self.s])

    def k(self, *keys):
        subprocess.run(["tmux", "send-keys", "-t", self.s] + list(keys))

    def lit(self, s):
        subprocess.run(["tmux", "send-keys", "-t", self.s, "-l", "--", s])

    def cap(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.s, "-p"], capture_output=True, text=True).stdout

    def wait(self, pred, timeout=60):
        t0 = time.time()
        p = ""
        while time.time() - t0 < timeout:
            p = self.cap()
            if pred(p):
                return p, time.time() - t0
            time.sleep(0.05)
        return p, None

    @staticmethod
    def rows(p):
        return [m.group(1) for m in (re.search(r"│▌ (.*?)\s*(?:│|$)", ln) for ln in p.split("\n")) if m]

    def open(self, cmd, timeout=90):
        self.k("Escape")
        time.sleep(0.3)
        self.k("Escape")
        time.sleep(0.3)
        self.k(":silent! only | enew", "Enter")
        time.sleep(0.5)
        self.k(":" + cmd, "Enter")
        return self.wait(lambda p: re.search(r"│[^│]*> ", p.split("\n")[1] if p.count("\n") > 2 else "") or
                         any(re.search(r"│[^│╭]*> ", ln) for ln in p.split("\n")[:6]), timeout)

    def type_settle(self, q, timeout=90, settle=1.5):
        self.lit(q)
        t0, first, last, last_t = time.time(), None, None, time.time()
        p = ""
        while time.time() - t0 < timeout:
            p = self.cap()
            r = self.rows(p)
            if first is None and (r or "No match" in p):
                first = time.time() - t0
            if r != last:
                last, last_t = r, time.time()
            elif first is not None and time.time() - last_t > settle:
                break
            time.sleep(0.05)
        return p, first, self.rows(p)

    def where(self):
        self.k(":echo 'WHERE ' .. bufname() .. ' @' .. line('.') .. ' :: ' .. getline('.')", "Enter")
        p, _ = self.wait(lambda p: "WHERE " in p, 15)
        self.k("Enter")
        m = re.search(r"WHERE (.*?) @(\d+) :: (.*)", p)
        return (m.group(1), int(m.group(2)), m.group(3)) if m else (None, None, "")


# ════════════════════════════════════════════════════════════════════════════
# The lookups (verified in the live pickers; see the report's per-lookup table)
# ════════════════════════════════════════════════════════════════════════════
V_MAN = os.path.join(FROZEN, "valgrind-manual")
GDB = os.path.join(DATA, "std", "gdb-manual")

TC = []  # filled below per project


class _LiveBase(unittest.TestCase):
    """A sample of each project's lookups typed into the REAL pickers (tmux):
    the right row is shown, Enter lands on a line showing the query, and
    ctrl-g (the back key) returns to the picker with its query. Owner of a
    failure: search (rank), viewer (landing / back)."""
    SAMPLE = ()
    TAG = "x"

    @classmethod
    def setUpClass(cls):
        if not tmux_ok():
            raise unittest.SkipTest("set DOCS_TMUX_TESTS=1 (needs tmux)")
        cls.t = LiveTmux(cls.TAG)

    @classmethod
    def tearDownClass(cls):
        cls.t.close()

    def live(self, cmd, q, exp):
        t = self.t
        _p, opened = t.open(cmd)
        self.assertIsNotNone(opened, "%s did not open a picker: %s" % (cmd, t.cap()[-400:]))
        p, first, rows = t.type_settle(q)
        r = next((k for k, row in enumerate(rows, 1) if any(e.lower() in row.lower() for e in exp)), 0)
        self.assertTrue(r, "%s %r: %s not among %s" % (cmd, q, exp, rows[:5]))
        for _ in range(r - 1):
            t.k("Down")
            time.sleep(0.2)
        t.k("Enter")
        time.sleep(3)
        buf, ln, text = t.where()
        self.assertTrue(buf and buf.startswith("docs://"), (cmd, q, buf))
        if cmd.startswith("DocsGrep"):
            self.assertIn(_fold(q.split()[0])[:20], _fold(text), "%s %r landed on %s:%s %r" % (cmd, q, buf, ln, text))
        t.k("C-g")
        p, back = t.wait(lambda pp: bool(t.rows(pp)), 15)
        self.assertIsNotNone(back, "ctrl-g after %s %r did not reopen a picker" % (cmd, q))
        if cmd.startswith("DocsGrep"):
            self.assertIn(q[:12], p, "ctrl-g reopened the grep without its query %r" % q)


def _mk_live(cmd, q, exp):
    return lambda self: self.live(cmd, q, exp)


class LiveToolchains(_LiveBase):
    TAG = "tc"
    SAMPLE = (
        ("VG", "DocsGrep valgrind", "--track-origins", ["Memcheck"]),
        ("VG", "DocsGrep valgrind", "ms_print", ["Massif"]),
        ("GD", "DocsGrep gdb", "Breakpoint.stop", ["Extending gdb"]),
        ("GD", "DocsGrep gdb", "qSupported", ["Remote Serial Protocol"]),
        ("GC", "DocsGrep gcc-internals", "PLUGIN_PASS_MANAGER_SETUP", ["Plugins"]),
        ("GC", "DocsSymbol gcc-manual", "-fplugin", ["-fplugin"]),
        ("LV", "DocsGrep llvm", "RequiredPassInfoMixin", ["NewPMPass", "Writing an LLVM Pass"]),
        ("SN", "DocsGrep clang", "trace-pc-guard", ["SanitizerCoverage"]),
        ("LB", "DocsGrep lldb", "__lldb_init_module", ["python", "Python"]),
        ("BA", "DocsGrep bash", "BASH_REMATCH", ["bash"]),
        ("MN", "DocsFile man3", "dlopen", ["dlopen"]),
    )


for _i, (_p, _c, _q, _e) in enumerate(LiveToolchains.SAMPLE):
    setattr(LiveToolchains, "test_live_%02d_%s" % (_i, _p), _mk_live(_c, _q, _e))


@unittest.skipUnless(os.environ.get("DOCS_BUILD_TESTS"), "set DOCS_BUILD_TESTS=1 (builds against valgrind/gcc/llvm/clang dev files)")
class Artefacts(unittest.TestCase):
    """The artefacts this simulation built, rebuilt in a temp dir and run."""

    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="tasks-toolchains-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def sh(self, cmd, timeout=900):
        return subprocess.run(["bash", "-c", cmd], cwd=self.d, capture_output=True, text=True, timeout=timeout)

    def w(self, name, text):
        with open(os.path.join(self.d, name), "w") as fh:
            fh.write(text)

    def test_valgrind_custom_tool(self):
        lib = "/usr/lib/x86_64-linux-gnu/valgrind"
        if not (shutil.which("valgrind") and os.path.exists("/usr/include/valgrind/pub_tool_tooliface.h")
                and os.path.exists(lib + "/libcoregrind-amd64-linux.a")):
            self.skipTest("valgrind dev files missing")
        self.w("cnt_main.c", CNT_TOOL)
        self.w("hot.c", "int main(void){volatile long s=0;for(int i=0;i<1000;i++)s+=i;return 0;}\n")
        r = self.sh(
            "gcc -c -O2 -I/usr/include/valgrind -DVGA_amd64=1 -DVGO_linux=1 -DVGP_amd64_linux=1 "
            "-DVGPV_amd64_linux_vanilla=1 -fno-strict-aliasing -fno-builtin -fno-stack-protector -o cnt.o cnt_main.c && "
            "gcc -o cnt-amd64-linux cnt.o -static -nodefaultlibs -nostartfiles -u _start -Wl,--build-id=none "
            "-Wl,-Ttext-segment=0x58000000 {l}/libcoregrind-amd64-linux.a {l}/libvex-amd64-linux.a "
            "{l}/libgcc-sup-amd64-linux.a -lgcc && mkdir vglib && ln -s /usr/libexec/valgrind/* vglib/ && "
            "cp cnt-amd64-linux vglib/ && gcc -O0 -o hot hot.c && VALGRIND_LIB=$PWD/vglib valgrind --tool=cnt ./hot".format(l=lib))
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertRegex(r.stderr, r"cnt: \d+ superblocks, \d+ guest instructions")

    def test_gcc_plugin_pass_and_attribute(self):
        inc = subprocess.run(["gcc", "-print-file-name=plugin"], capture_output=True, text=True).stdout.strip() + "/include"
        if not os.path.exists(inc + "/gcc-plugin.h"):
            self.skipTest("gcc plugin headers missing (gcc-N-plugin-dev)")
        self.w("count_calls.cc", GCC_PLUGIN)
        self.w("t.c", "#include <stdio.h>\n__attribute__((traced)) int f(int x) { printf(\"%d\\n\", x); return puts(\"y\"); }\n"
               "int main(void) { return f(1) > 0 ? 0 : 1; }\n")
        r = self.sh("g++ -fPIC -shared -fno-rtti -O2 -I%s -o cc.so count_calls.cc && gcc -fplugin=./cc.so -O1 -c t.c -o t.o" % inc)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertIn("2 calls [traced]", r.stderr)

    def test_llvm_new_pm_pass_plugin(self):
        if not (shutil.which("llvm-config-23") and shutil.which("opt-23") and shutil.which("clang++-23")):
            self.skipTest("LLVM 23 missing")
        self.w("CountOps.cpp", LLVM_PASS)
        self.w("t.c", "int f(int a,int b){int s=0;for(int i=0;i<a;i++)s+=i*b;return s;}\n")
        r = self.sh("clang++-23 -shared -fPIC -O1 $(llvm-config-23 --cxxflags) -o CountOps.so CountOps.cpp "
                    "$(llvm-config-23 --ldflags) && clang-23 -O1 -S -emit-llvm -o t.ll t.c && "
                    "opt-23 -load-pass-plugin ./CountOps.so -passes=count-ops -disable-output t.ll")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertRegex(r.stderr, r"count-ops: f: .*mul=")

    def test_clang_libtooling_matcher(self):
        if not os.path.exists("/usr/lib/llvm-23/include/clang/Tooling/Tooling.h"):
            self.skipTest("libclang-23-dev missing")
        self.w("find_calls.cpp", CLANG_TOOL)
        self.w("sample.c", "#include <stdlib.h>\nstruct s { char *buf; };\nvoid release(struct s *p) { free(p->buf); free(p); }\n")
        r = self.sh("clang++-23 -O1 $(llvm-config-23 --cxxflags) -o fc find_calls.cpp /usr/lib/llvm-23/lib/libclang-cpp.so.23.1 "
                    "-L/usr/lib/llvm-23/lib -lLLVM -Wl,-rpath,/usr/lib/llvm-23/lib && ./fc sample.c --")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertIn("sample.c:3:29: free(member)", r.stdout)

    def test_sanitizers_and_coverage(self):
        if not shutil.which("clang-23"):
            self.skipTest("clang-23 missing")
        self.w("b.c", "#include <stdlib.h>\n#include <limits.h>\n#include <stdio.h>\nint main(int c, char **v) {\n"
               " if (c == 2) { volatile int *a = malloc(16); a[4] = 1; free((void *)a); }\n"
               " if (c == 3) { int x = INT_MAX; x += c; printf(\"%d\\n\", x); }\n"
               " if (c == 4) { int *a = malloc(4); if (*a) puts(\"x\"); free(a); }\n return 0; }\n")
        self.assertIn("heap-buffer-overflow", self.sh("clang-23 -g -O1 -fsanitize=address -o a b.c && ./a 1").stderr)
        self.assertIn("signed integer overflow", self.sh("clang-23 -g -O1 -fsanitize=undefined -o u b.c && ./u 1 2").stderr)
        self.assertIn("use-of-uninitialized-value",
                      self.sh("clang-23 -g -O0 -fsanitize=memory -fsanitize-memory-track-origins=2 -o m b.c && ./m 1 2 3").stderr)
        self.w("rt.c", "#include <stdint.h>\n#include <stdio.h>\nstatic uint32_t n;\n"
               "void __sanitizer_cov_trace_pc_guard_init(uint32_t *s, uint32_t *e){if(s==e||*s)return;for(uint32_t*x=s;x<e;x++)*x=++n;}\n"
               "void __sanitizer_cov_trace_pc_guard(uint32_t *g){if(!*g)return;fprintf(stderr,\"guard %u\\n\",*g);*g=0;}\n")
        self.w("tg.c", "int f(int x){ if (x > 3) return x * 2; return x; }\nint main(int c, char **v){ (void)v; return f(c) == 7; }\n")
        r = self.sh("clang-23 -fsanitize-coverage=trace-pc-guard -c tg.c && clang-23 -c rt.c && clang-23 tg.o rt.o -o cov && ./cov")
        self.assertRegex(r.stderr, r"guard \d+")

    def test_makefile_function_families(self):
        self.w("Makefile", "NAMES := $(sort b a c)\nX := $(intcmp $(words $(NAMES)),3,lt,eq,gt) $(let f r,$(NAMES),$(r) $(f))\n"
               ".ONESHELL:\nall: | out\n\tcd out\n\techo \"$(X) $$(basename $$PWD)\"\nout:\n\tmkdir -p out\n")
        r = self.sh("make -s")
        self.assertIn("eq b c a out", r.stdout, r.stderr)


CNT_TOOL = r'''
#include "pub_tool_basics.h"
#include "pub_tool_tooliface.h"
#include "pub_tool_libcprint.h"
#include "pub_tool_machine.h"
static ULong n_sbs, n_insns;
static void inc_sbs(void) { n_sbs++; }
static void inc_insns(void) { n_insns++; }
static void post_clo(void) {}
static IRSB *instr(VgCallbackClosure *c, IRSB *in, const VexGuestLayout *l, const VexGuestExtents *e,
                   const VexArchInfo *a, IRType g, IRType h) {
    IRSB *out = deepCopyIRSBExceptStmts(in);
    addStmtToIRSB(out, IRStmt_Dirty(unsafeIRDirty_0_N(0, "inc_sbs", VG_(fnptr_to_fnentry)(&inc_sbs), mkIRExprVec_0())));
    for (Int i = 0; i < in->stmts_used; i++) {
        IRStmt *st = in->stmts[i];
        if (st && st->tag == Ist_IMark)
            addStmtToIRSB(out, IRStmt_Dirty(unsafeIRDirty_0_N(0, "inc_insns", VG_(fnptr_to_fnentry)(&inc_insns), mkIRExprVec_0())));
        addStmtToIRSB(out, st);
    }
    return out;
}
static void fini(Int code) { VG_(umsg)("cnt: %llu superblocks, %llu guest instructions\n", n_sbs, n_insns); }
static void pre_clo_init(void) {
    VG_(details_name)("cnt"); VG_(details_version)(NULL);
    VG_(details_description)("counter"); VG_(details_copyright_author)("x"); VG_(details_bug_reports_to)("x");
    VG_(basic_tool_funcs)(post_clo, instr, fini);
}
VG_DETERMINE_INTERFACE_VERSION(pre_clo_init)
'''

GCC_PLUGIN = r'''
#include "gcc-plugin.h"
#include "plugin-version.h"
#include "tree.h"
#include "tree-pass.h"
#include "context.h"
#include "function.h"
#include "basic-block.h"
#include "gimple.h"
#include "gimple-iterator.h"
#include "stringpool.h"
#include "attribs.h"
#include "diagnostic-core.h"
int plugin_is_GPL_compatible;
static const pass_data count_calls_data = { GIMPLE_PASS, "count_calls", OPTGROUP_NONE, TV_NONE, PROP_gimple_any, 0, 0, 0, 0 };
struct count_calls_pass : gimple_opt_pass {
  count_calls_pass(gcc::context *ctx) : gimple_opt_pass(count_calls_data, ctx) {}
  unsigned int execute(function *fun) override {
    int n = 0; basic_block bb;
    FOR_EACH_BB_FN(bb, fun)
      for (gimple_stmt_iterator gsi = gsi_start_bb(bb); !gsi_end_p(gsi); gsi_next(&gsi))
        if (is_gimple_call(gsi_stmt(gsi))) n++;
    bool traced = lookup_attribute("traced", DECL_ATTRIBUTES(fun->decl)) != NULL_TREE;
    inform(DECL_SOURCE_LOCATION(fun->decl), "%qD: %d calls%s", fun->decl, n, traced ? " [traced]" : "");
    return 0;
  }
};
static tree handle_traced(tree *, tree, tree, int, bool *) { return NULL_TREE; }
static const attribute_spec traced_attr = { "traced", 0, 0, true, false, false, false, handle_traced, NULL };
static void register_attrs(void *, void *) { register_attribute(&traced_attr); }
int plugin_init(struct plugin_name_args *info, struct plugin_gcc_version *ver) {
  if (!plugin_default_version_check(ver, &gcc_version)) return 1;
  struct register_pass_info pi;
  pi.pass = new count_calls_pass(g);
  pi.reference_pass_name = "cfg";
  pi.ref_pass_instance_number = 1;
  pi.pos_op = PASS_POS_INSERT_AFTER;
  register_callback(info->base_name, PLUGIN_PASS_MANAGER_SETUP, NULL, &pi);
  register_callback(info->base_name, PLUGIN_ATTRIBUTES, register_attrs, NULL);
  return 0;
}
'''

# LLVM 23: the plugin header moved to llvm/Plugins/PassPlugin.h (llvm/Passes/
# PassPlugin.h is gone; with /usr/include/llvm -> llvm-21 the old include
# silently picks up the LLVM 21 header and the plugin fails to load with
# "Wrong API version ... Got version 1, supported version is 2").
LLVM_PASS = r'''
#include "llvm/IR/PassManager.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/InstIterator.h"
#include "llvm/Passes/PassBuilder.h"
#include "llvm/Plugins/PassPlugin.h"
#include "llvm/Support/raw_ostream.h"
#include "llvm/ADT/StringMap.h"
using namespace llvm;
namespace {
struct CountOps : RequiredPassInfoMixin<CountOps> {
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    StringMap<unsigned> N;
    for (Instruction &I : instructions(F)) N[I.getOpcodeName()]++;
    errs() << "count-ops: " << F.getName() << ":";
    for (auto &E : N) errs() << " " << E.getKey() << "=" << E.getValue();
    errs() << "\n";
    return PreservedAnalyses::all();
  }
};
}
extern "C" LLVM_ATTRIBUTE_WEAK PassPluginLibraryInfo llvmGetPassPluginInfo() {
  return {LLVM_PLUGIN_API_VERSION, "CountOps", LLVM_VERSION_STRING, [](PassBuilder &PB) {
    PB.registerPipelineParsingCallback([](StringRef Name, FunctionPassManager &FPM, ArrayRef<PassBuilder::PipelineElement>) {
      if (Name == "count-ops") { FPM.addPass(CountOps()); return true; }
      return false;
    });
  }};
}
'''

CLANG_TOOL = r'''
#include "clang/ASTMatchers/ASTMatchFinder.h"
#include "clang/ASTMatchers/ASTMatchers.h"
#include "clang/Tooling/CommonOptionsParser.h"
#include "clang/Tooling/Tooling.h"
#include "llvm/Support/CommandLine.h"
using namespace clang; using namespace clang::ast_matchers; using namespace clang::tooling;
static llvm::cl::OptionCategory Cat("find-calls");
struct CB : MatchFinder::MatchCallback {
  void run(const MatchFinder::MatchResult &R) override {
    if (auto *C = R.Nodes.getNodeAs<CallExpr>("call")) { C->getBeginLoc().print(llvm::outs(), *R.SourceManager); llvm::outs() << ": free(member)\n"; }
  }
};
int main(int argc, const char **argv) {
  auto OP = CommonOptionsParser::create(argc, argv, Cat);
  if (!OP) { llvm::errs() << OP.takeError(); return 1; }
  ClangTool Tool(OP->getCompilations(), OP->getSourcePathList());
  CB cb; MatchFinder F;
  F.addMatcher(callExpr(callee(functionDecl(hasName("free"))), hasArgument(0, ignoringParenImpCasts(memberExpr()))).bind("call"), &cb);
  return Tool.run(newFrontendActionFactory(&F).get());
}
'''
