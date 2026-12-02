"""Language servers and tags inside the :Docs source trees (lua/config/src_lsp.lua,
lua/config/src.lua, Resources/tools/src_prepare.py, kernel_cdb.py).

Headless Neovim with the real config drives each check; the tmux class
drives the real keys (gd, gr) in a terminal. Trees live under
~/.local/share/nvim/src/<project>/<version>; a check whose tree is not on
disk clones it through the same code Explore source uses (src._ensure_clone
+ src._index), except in the per-entry matrix, where only the trees already
on disk plus linux/qemu/libafl/pwntools are covered unless SRC_ALL=1 (which
clones every versioned entry at the version :Docs shows: tens of GB).

  python3 -m unittest Resources/tools/tests/test_src_lsp.py -v
  SRC_ALL=1 python3 -m unittest test_src_lsp.EveryEntry -v
  SRC_TMUX=1 python3 -m unittest test_src_lsp.Tmux -v

Env: SRC_REFS_WAIT (seconds, default 600) bounds how long the reference
tests wait for clangd's background index to reach a few callers.
"""
import glob
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.path.expanduser("~/.local/share/nvim")
SRC = os.path.join(DATA, "src")
DOCS = os.path.join(DATA, "docs")
def _kernel_tree():
    """The newest kernel version :Docs lists whose tree is on disk with a
    database (SRC_KERNEL overrides)."""
    if os.environ.get("SRC_KERNEL"):
        return os.environ["SRC_KERNEL"]
    try:
        with open(os.path.join(DOCS, "linux", "tags.txt")) as fh:
            for v in (l.strip() for l in fh):
                t = os.path.join(SRC, "linux", v)
                if v and os.path.isfile(os.path.join(t, "compile_commands.json")) and \
                        os.path.isfile(os.path.join(t, ".cdb", "report.json")):
                    return t
    except OSError:
        pass
    return os.path.join(SRC, "linux", "v7.2")


KERNEL = _kernel_tree()
QEMUS = [os.path.join(SRC, "qemu", v) for v in ("master", "v11.1.4")]
LIBAFL = os.path.join(SRC, "libafl", "0.16.1")
PWN = os.path.join(SRC, "pwntools", "4.15.0")
REFS_WAIT = int(os.environ.get("SRC_REFS_WAIT", "600"))


def clangd():
    for n in ["clangd"] + ["clangd-%d" % v for v in range(40, 13, -1)]:
        if shutil.which(n):
            return n
    return None


def nvim_lua(lua, timeout=900, env=None, cwd=CFG):
    """Run `lua` in a headless nvim with the real config. The script calls
    emit(tbl) to return a value; returns the decoded table."""
    pre = r'''
local function emit(t)
  local f = io.open(vim.env.SRC_TEST_OUT, "w"); f:write(vim.json.encode(t)); f:close()
end
_G.emit = emit
local ok, err = xpcall(function()
'''
    post = r'''
end, debug.traceback)
if not ok then emit({ error = tostring(err) }) end
vim.cmd("qa!")
'''
    with tempfile.TemporaryDirectory() as td:
        script = os.path.join(td, "t.lua")
        out = os.path.join(td, "out.json")
        with open(script, "w") as fh:
            fh.write(pre + lua + post)
        e = dict(os.environ, SRC_TEST_OUT=out, **(env or {}))
        p = subprocess.run(["nvim", "--headless", "-c", "luafile " + script], cwd=cwd, env=e,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        if not os.path.isfile(out):
            raise AssertionError("nvim produced no result:\n" + p.stdout[-2000:])
        with open(out) as fh:
            r = json.load(fh)
    if "error" in r:
        raise AssertionError(r["error"])
    return r


# Lua: open file F, cursor on word W at line L (or the first line matching
# pattern P), wait for a ready src client.
OPEN = r'''
local sl = require("config.src_lsp")
local F, W = vim.env.F, vim.env.W
vim.cmd.edit(vim.fn.fnameescape(F))
local buf = vim.api.nvim_get_current_buf()
local lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false)
local L = tonumber(vim.env.L or "")
if not L then
  for i, l in ipairs(lines) do if l:find(vim.env.P, 1, true) then L = i break end end
end
assert(L, "pattern not found: " .. tostring(vim.env.P))
local col = lines[L]:find(W, 1, true)
assert(col, "word not on line: " .. W)
vim.api.nvim_win_set_cursor(0, { L, col - 1 })
local t0 = vim.uv.now()
vim.wait(tonumber(vim.env.WAIT or "120000"), function() return sl.ready_client(buf, "textDocument/definition") ~= nil end, 100)
local client = sl.ready_client(buf, "textDocument/definition")
'''

GD = OPEN + r'''
assert(client, "no ready src client after " .. (vim.uv.now() - t0) .. " ms")
-- warm the file up (clangd builds its preamble on first open; on LLVM or
-- the kernel that can outlast gd's own timeout, after which gd would use
-- tags and the test would measure the fallback instead)
client:request_sync("textDocument/documentSymbol", { textDocument = { uri = vim.uri_from_bufnr(buf) } }, 300000, buf)
-- if gd falls back to :tjump with several matches, answer its prompt
vim.api.nvim_feedkeys("1\r", "t", false)
sl.goto_definition()
vim.wait(30000, function() return vim.api.nvim_get_current_buf() ~= buf or vim.b[buf].src_gd_via ~= nil end, 50)
vim.wait(200)
emit({ via = vim.b.src_gd_via or vim.b[buf].src_gd_via, file = vim.api.nvim_buf_get_name(0),
       line = vim.api.nvim_get_current_line(), client = client.name,
       stack = #vim.fn.gettagstack().items })
'''

REFS = OPEN + r'''
assert(client, "no ready src client")
local p = vim.lsp.util.make_position_params(0, client.offset_encoding)
p.context = { includeDeclaration = false }
local deadline = vim.uv.now() + tonumber(vim.env.REFS_WAIT) * 1000
local res = {}
repeat
  local r = client:request_sync("textDocument/references", p, 60000, buf)
  res = (r and r.result) or {}
  local files = {}
  for _, x in ipairs(res) do files[vim.uri_to_fname(x.uri)] = true end
  if vim.tbl_count(files) >= tonumber(vim.env.MIN) then break end
  vim.wait(15000)
until vim.uv.now() > deadline
local files = {}
for _, x in ipairs(res) do files[vim.uri_to_fname(x.uri)] = true end
emit({ n = #res, files = vim.tbl_keys(files) })
'''

HOVER = OPEN + r'''
assert(client, "no ready src client")
local r = client:request_sync("textDocument/hover", vim.lsp.util.make_position_params(0, client.offset_encoding), 60000, buf)
local v = r and r.result and r.result.contents
emit({ text = type(v) == "table" and (v.value or vim.inspect(v)) or tostring(v) })
'''

CLIENTS = r'''
local sl = require("config.src_lsp")
local bufs = {}
for f in vim.env.FILES:gmatch("[^\n]+") do vim.cmd.edit(vim.fn.fnameescape(f)); bufs[#bufs+1] = vim.api.nvim_get_current_buf() end
vim.wait(tonumber(vim.env.WAIT or "15000"), function()
  for _, b in ipairs(bufs) do if #vim.lsp.get_clients({ bufnr = b }) == 0 then return false end end
  return true
end, 100)
vim.wait(tonumber(vim.env.SETTLE or "3000"))
local out = {}
for i, b in ipairs(bufs) do
  local names = {}
  for _, c in ipairs(vim.lsp.get_clients({ bufnr = b })) do names[#names+1] = c.name end
  table.sort(names)
  out[i] = { file = vim.api.nvim_buf_get_name(b), clients = names, diags = #vim.diagnostic.get(b),
             diag_enabled = vim.diagnostic.is_enabled({ bufnr = b }), ro = vim.bo[b].readonly,
             mod = vim.bo[b].modifiable,
             gd = vim.api.nvim_buf_call(b, function() return (vim.fn.maparg("gd", "n", false, true) or {}).desc end) }
end
local pids = {}
for _, c in ipairs(vim.lsp.get_clients()) do
  if c.name:sub(1, 4) == "src-" then pids[#pids+1] = c.rpc and c.rpc.pid or nil end
end
-- wiping every buffer of the tree stops its clients
if vim.env.WIPE == "1" then
  for _, b in ipairs(bufs) do if sl.in_tree(b) then vim.cmd("bwipeout! " .. b) end end
  vim.wait(8000, function() return #sl.clients() == 0 end, 100)
end
emit({ bufs = out, src_left = #sl.clients(), pids = pids })
'''


def lua_env(**kw):
    return {k: str(v) for k, v in kw.items()}


def ensure_tree(name, url, ref=None, sub=False, sparse=None, excl=None, timeout=3600):
    """Clone (if needed) and index a tree through src.lua's own path; returns
    the tree dir and the tag file."""
    lua = r'''
local src = require("config.src")
local done, dir, tagfile
src._ensure_clone(vim.env.N, vim.env.U, function(d)
  dir = d
  src._index(vim.env.N, d, (vim.env.EXCL or "") ~= "" and vim.split(vim.env.EXCL, ",") or nil, function(t) tagfile = t; done = true end)
end, (vim.env.R or "") ~= "" and vim.env.R or nil, vim.env.S == "1", (vim.env.SP or "") ~= "" and vim.env.SP or nil)
vim.wait(tonumber(vim.env.TMO) * 1000, function() return done end, 500)
-- let src_prepare (started by _index) finish too
local sl = require("config.src_lsp")
vim.wait(tonumber(vim.env.TMO) * 1000, function() return dir and not sl._jobs[dir] end, 500)
emit({ dir = dir, tagfile = tagfile })
'''
    return nvim_lua(lua, timeout=timeout + 60, env=lua_env(
        N=name, U=url, R=ref or "", S="1" if sub else "0", SP=sparse or "", EXCL=",".join(excl or []),
        TMO=timeout))


def git_head(d):
    return subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


def remote_ref(url, ref):
    out = subprocess.run(["git", "ls-remote", url, "refs/tags/%s^{}" % ref, "refs/tags/%s" % ref,
                          "refs/heads/%s" % ref], capture_output=True, text=True, timeout=120).stdout
    shas = {}
    for line in out.splitlines():
        sha, r = line.split("\t")
        shas[r] = sha
    for k in ("refs/tags/%s^{}" % ref, "refs/tags/%s" % ref, "refs/heads/%s" % ref):
        if k in shas:
            return shas[k]
    return None


# ── isolation ───────────────────────────────────────────────────────────────

class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="src-lsp-proj-")
        with open(os.path.join(cls.tmp, "a.py"), "w") as fh:
            fh.write("import os\n\n\ndef foo():\n    return os.getcwd()\n\n\nfoo()\n")
        open(os.path.join(cls.tmp, "pyproject.toml"), "w").close()
        with open(os.path.join(cls.tmp, "main.c"), "w") as fh:
            fh.write("#include <stdio.h>\nint unused_var;\nint main(void) { int x; return y; }\n")
        with open(os.path.join(cls.tmp, "compile_flags.txt"), "w") as fh:
            fh.write("-Wall\n")
        subprocess.run(["git", "init", "-q", cls.tmp])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_python_normal_vs_src(self):
        if not os.path.isdir(PWN):
            self.skipTest("pwntools tree not on disk")
        r = nvim_lua(CLIENTS, env=lua_env(FILES=os.path.join(self.tmp, "a.py") + "\n" +
                                          os.path.join(PWN, "pwnlib/elf/elf.py")))
        normal, src = r["bufs"]
        self.assertFalse([c for c in normal["clients"] if c.startswith("src-")], normal)
        self.assertIn("ty", normal["clients"])
        self.assertEqual(src["clients"], ["src-ty"])
        self.assertEqual(src["diags"], 0)
        self.assertFalse(src["diag_enabled"])
        self.assertTrue(src["ro"])
        self.assertFalse(src["mod"])
        self.assertTrue(src["gd"].startswith("src:"), src["gd"])
        self.assertTrue(normal["gd"].startswith("LSP:"), normal["gd"])

    def test_c_normal_vs_src(self):
        if not clangd():
            self.skipTest("clangd not installed")
        if not os.path.isdir(KERNEL):
            self.skipTest("kernel tree not on disk")
        r = nvim_lua(CLIENTS, env=lua_env(FILES=os.path.join(self.tmp, "main.c") + "\n" +
                                          os.path.join(KERNEL, "kernel/params.c"), SETTLE=8000))
        normal, src = r["bufs"]
        self.assertEqual(normal["clients"], ["clangd"])
        # the owner's clangd keeps its diagnostics in a normal project
        self.assertGreater(normal["diags"], 0)
        self.assertEqual(src["clients"], ["src-clangd"])
        self.assertEqual(src["diags"], 0)
        self.assertTrue(src["ro"])

    def test_wipe_stops_clients(self):
        if not os.path.isdir(PWN):
            self.skipTest("pwntools tree not on disk")
        r = nvim_lua(CLIENTS, env=lua_env(FILES=os.path.join(PWN, "pwnlib/elf/elf.py") + "\n" +
                                          os.path.join(PWN, "pwnlib/tubes/process.py"), WIPE=1))
        self.assertEqual(r["src_left"], 0)
        time.sleep(2)
        for pid in r["pids"]:
            self.assertFalse(os.path.exists("/proc/%d" % pid) and
                             "zombie" not in open("/proc/%d/status" % pid).read().lower(),
                             "server %d still running after nvim quit" % pid)

    def test_guard_unit(self):
        # the tree that holds the file, whichever kernel version that is
        r = nvim_lua(r'''
local sl = require("config.src_lsp")
local root = sl.root
local f = vim.env.K .. "/mm/slub.c"
emit({
  in1 = sl.is_src_path(f),
  in2 = sl.is_src_path(vim.fn.stdpath("config") .. "/lua/config/lsp.lua"),
  tree = sl.tree_of(f),
  tmp = sl.tree_of(root .. "/linux/v9.9.tmp/x.c"),
})''', env=lua_env(K=KERNEL))
        self.assertTrue(r["in1"])
        self.assertFalse(r["in2"])
        if os.path.isdir(KERNEL):
            self.assertEqual(r["tree"], KERNEL)
        self.assertIsNone(r.get("tmp"))

    def test_startup_time(self):
        """src_lsp is required at startup by config/lsp.lua: its load must stay
        well under a millisecond-scale budget, and a normal file must get no
        src autocmd work beyond a path check."""
        times = []
        with tempfile.TemporaryDirectory() as td:
            for i in range(9):
                log = os.path.join(td, "%d.log" % i)
                subprocess.run(["nvim", "--headless", "--startuptime", log, os.path.join(self.tmp, "a.py"),
                                "-c", "qa!"], cwd=CFG, capture_output=True, timeout=60)
                txt = open(log).read()
                m = re.search(r"([\d.]+)\s+([\d.]+)\s+([\d.]+): require\('config\.src_lsp'\)", txt)
                if m:
                    times.append(float(m.group(2)))
        self.assertTrue(times, "config.src_lsp not in --startuptime")
        print("\n  require('config.src_lsp') self+sourced ms, median of 9: %.3f" % statistics.median(times))
        self.assertLess(statistics.median(times), 3.0)


# ── per-project navigation ──────────────────────────────────────────────────

class Kernel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not clangd():
            raise unittest.SkipTest("clangd not installed")
        if not os.path.isfile(os.path.join(KERNEL, "compile_commands.json")):
            raise unittest.SkipTest("kernel tree not prepared")

    def test_gd_kmalloc(self):
        r = nvim_lua(GD, env=lua_env(F=os.path.join(KERNEL, "kernel/params.c"), P="= kmalloc(", W="kmalloc"))
        self.assertEqual(r["via"], "lsp")
        self.assertTrue(r["file"].endswith("include/linux/slab.h"), r)
        self.assertIn("kmalloc", r["line"])
        self.assertGreaterEqual(r["stack"], 1)  # <C-t> comes back

    def test_hover_file_operations(self):
        r = nvim_lua(HOVER, env=lua_env(F=os.path.join(KERNEL, "fs/read_write.c"),
                                        P="const struct file_operations generic_ro_fops", W="file_operations"))
        self.assertIn("struct file_operations", r["text"])

    def test_references_platform_driver_register(self):
        r = nvim_lua(REFS, timeout=REFS_WAIT + 300, env=lua_env(
            F=os.path.join(KERNEL, "drivers/acpi/ac.c"), P="platform_driver_register(&", W="platform_driver_register",
            MIN=3, REFS_WAIT=REFS_WAIT))
        self.assertGreaterEqual(len(r["files"]), 3, r)

    def test_no_entry_points_at_missing_file(self):
        with open(os.path.join(KERNEL, "compile_commands.json")) as fh:
            d = json.load(fh)
        bad = [e["file"] for e in d if not os.path.isfile(
            e["file"] if os.path.isabs(e["file"]) else os.path.join(e["directory"], e["file"]))]
        self.assertEqual(bad[:10], [])


class Qemu(unittest.TestCase):
    CASES = [
        # (file, line pattern, word, expected file suffix)
        # (boards.h moved to include/hw/core/ in 11.x; the plugin API header
        # is include/plugins/ or include/qemu/ depending on the version)
        ("hw/i386/pc.c", "MachineClass *mc = MACHINE_CLASS(oc);", "MachineClass", "/boards.h"),
        ("monitor/hmp-cmds.c", "qmp_query_status(", "qmp_query_status", "/runstate.c"),
        ("contrib/plugins/hotblocks.c", "qemu_plugin_register_vcpu_insn_exec_cb", None, ("/qemu-plugin.h", "plugins/api.c")),
    ]

    @classmethod
    def setUpClass(cls):
        if not clangd():
            raise unittest.SkipTest("clangd not installed")

    def _trees(self):
        trees = [t for t in QEMUS if os.path.isfile(os.path.join(t, "compile_commands.json"))]
        if not trees:
            self.skipTest("no prepared QEMU tree")
        return trees

    def test_gd(self):
        for t in self._trees():
            for f, pat, w, want in self.CASES:
                path = os.path.join(t, f)
                w = w or pat
                if not os.path.isfile(path) or pat not in open(path, errors="replace").read():
                    # find any file that uses it
                    hit = subprocess.run(["rg", "-l", "-F", pat, t, "-g", "*.c", "-g", "!build"],
                                         capture_output=True, text=True).stdout.split()
                    self.assertTrue(hit, "%s: no use of %s" % (t, pat))
                    path = hit[0]
                with self.subTest(tree=t, word=w):
                    r = nvim_lua(GD, env=lua_env(F=path, P=pat, W=w))
                    self.assertIn(r["via"], ("lsp", "lsp+tags"), r)
                    self.assertTrue(r["file"].endswith(want if isinstance(want, tuple) else (want,)), r)
                    if w == "MachineClass":
                        # S2: past the forward typedef in include/qemu/typedefs.h
                        self.assertIn("struct MachineClass", r["line"])

    def test_references_sys_bus_device(self):
        for t in self._trees():
            with self.subTest(tree=t):
                f = os.path.join(t, "hw/core/sysbus.c")
                r = nvim_lua(REFS, timeout=REFS_WAIT + 300, env=lua_env(
                    F=f, P="TYPE_SYS_BUS_DEVICE", W="TYPE_SYS_BUS_DEVICE", MIN=3, REFS_WAIT=REFS_WAIT))
                self.assertGreaterEqual(len(r["files"]), 3, r)


LLVM = os.path.join(SRC, "llvm", "llvmorg-23.1.6")


class Llvm(unittest.TestCase):
    """llvm-project: cmake (clang, lld, lldb, mlir, ...) + tablegen outputs."""

    def test_gd(self):
        if not clangd() or not os.path.isfile(os.path.join(LLVM, "compile_commands.json")):
            self.skipTest("clangd / prepared LLVM tree")
        cases = [
            ("llvm/lib/Support/StringRef.cpp", "StringRef::find(", "StringRef", "llvm/ADT/StringRef.h"),
            # a tablegen'd enum: needs the generated .inc
            # (not inside an assert(): Release builds compile those out)
            ("llvm/lib/IR/Verifier.cpp", "case Intrinsic::memcpy:", "memcpy", "build/include/llvm/IR/IntrinsicEnums.inc"),
        ]
        for f, pat, w, want in cases:
            path = os.path.join(LLVM, f)
            if pat not in open(path, errors="replace").read():
                continue
            with self.subTest(file=f):
                r = nvim_lua(GD, env=lua_env(F=path, P=pat, W=w, WAIT=300000))
                self.assertEqual(r["via"], "lsp", r)
                self.assertTrue(r["file"].endswith(want), r)

    def test_prepared_ok(self):
        if not os.path.isfile(os.path.join(LLVM, ".src_prepare.json")):
            self.skipTest("LLVM tree not prepared")
        rec = json.load(open(os.path.join(LLVM, ".src_prepare.json")))
        self.assertEqual(rec["results"]["llvm"]["status"], "ok", rec["results"]["llvm"])


AFLPP = os.path.join(SRC, "aflpp", "v5.03c")


class Submodules(unittest.TestCase):
    """AFL++ vendors ~4.5 GB of submodules (qemuafl, QEMU-Nyx, the LibAFL
    QEMU bridge...): Explore source clones the main tree only, shallow, and
    fetches a submodule when a path inside it is opened."""

    @classmethod
    def setUpClass(cls):
        if not os.path.isdir(os.path.join(AFLPP, ".git")):
            ensure_tree("aflpp/v5.03c", "https://github.com/AFLplusplus/AFLplusplus", "v5.03c", sub=True)

    def du_mb(self, p):
        return int(subprocess.run(["du", "-sm", p], capture_output=True, text=True).stdout.split()[0])

    def test_main_tree_small(self):
        st = subprocess.run(["git", "-C", AFLPP, "submodule", "status"], capture_output=True, text=True).stdout
        for heavy in ("qemu_bridge/qemu-libafl-bridge", "qemu_mode/qemuafl", "nyx_mode/QEMU-Nyx"):
            line = next((l for l in st.splitlines() if l.endswith(heavy) or (" " + heavy + " ") in l), "")
            self.assertTrue(line.startswith("-"), "%s was fetched: %r" % (heavy, line))
        self.assertLess(self.du_mb(AFLPP), 1024)

    def test_open_path_fetches_submodule(self):
        sub = os.path.join(AFLPP, "nyx_mode", "packer")
        r = nvim_lua(r'''
local src = require("config.src")
src._watch_submodules(vim.env.T)
vim.cmd.edit(vim.fn.fnameescape(vim.env.P))
vim.wait(600000, function()
  if next(src._fetching) then return false end
  for _, s in ipairs(src.submodules(vim.env.T)) do if s.abs == vim.env.P then return s.fetched end end
end, 500)
local fetched
for _, s in ipairs(src.submodules(vim.env.T)) do if s.abs == vim.env.P then fetched = s.fetched end end
emit({ fetched = fetched })''', timeout=900, env=lua_env(T=AFLPP, P=sub))
        self.assertTrue(r["fetched"], r)
        depth = subprocess.run(["git", "-C", sub, "rev-list", "--count", "HEAD"], capture_output=True, text=True).stdout
        self.assertEqual(depth.strip(), "1")  # shallow
        self.assertLess(self.du_mb(AFLPP), 1024)

    def test_gd_afl_fuzz(self):
        if not clangd():
            self.skipTest("clangd")
        r = nvim_lua(GD, env=lua_env(F=os.path.join(AFLPP, "src/afl-fuzz.c"), P="afl_state_init(afl,", W="afl_state_init"))
        # the server, or its prototype in include/afl-fuzz.h followed to the
        # definition through the tag index while the background index is cold
        self.assertIn(r["via"], ("lsp", "lsp+tags"), r)
        self.assertTrue(r["file"].endswith("src/afl-fuzz-state.c"), r)
        self.assertIn("afl_state_init", r["line"])


class RefsWhileIndexing(unittest.TestCase):
    """gr while the server is still indexing: its answer is merged with
    ripgrep's whole-word matches, with a note."""

    def test_merge(self):
        t = next((q for q in QEMUS if os.path.isfile(os.path.join(q, "compile_commands.json"))), None)
        if not clangd() or not t:
            self.skipTest("clangd / qemu tree")
        r = nvim_lua(OPEN + r'''
assert(client, "no ready client")
local notes = {}
vim.notify = function(m) notes[#notes+1] = tostring(m) end
sl._indexing[client.id] = true          -- as clangd reports during its first index
sl.references({ no_ui = true })
vim.wait(60000, function() return vim.b[buf].src_gr_via ~= nil end, 100)
local qf = vim.fn.getqflist()
local rg = 0
for _, it in ipairs(qf) do if it.text:find("^%[rg%]") then rg = rg + 1 end end
emit({ via = vim.b[buf].src_gr_via, n = #qf, rg = rg, notes = notes })''', env=lua_env(
            F=os.path.join(t, "hw/core/sysbus.c"), P="TYPE_SYS_BUS_DEVICE", W="TYPE_SYS_BUS_DEVICE"))
        self.assertEqual(r["via"], "lsp+ripgrep", r)
        self.assertGreater(r["rg"], 0, r)
        self.assertGreaterEqual(r["n"], 5, r)
        self.assertTrue(any("still indexing" in n for n in r["notes"]), r)


class RefsKeepTheOrigin(unittest.TestCase):
    """gr lists the use it started from, whatever the server answers: from a
    prototype (declarations are references too) and from a file the server
    does not index (its answer lacks the origin: ripgrep is merged in).
    The two cases of the zero-error sweep (2026-12-01)."""

    def run_gr(self, f, L, w):
        return nvim_lua(OPEN + r'''
assert(client, "no ready client")
vim.notify = function() end
sl.references({ no_ui = true })
vim.wait(90000, function() return vim.b[buf].src_gr_via ~= nil end, 100)
local qf, hit = vim.fn.getqflist(), false
for _, it in ipairs(qf) do
  if it.lnum == L and vim.fs.normalize(vim.api.nvim_buf_get_name(it.bufnr)) == vim.fs.normalize(F) then hit = true end
end
emit({ via = vim.b[buf].src_gr_via, n = #qf, origin = hit })''', env=lua_env(F=f, L=str(L), W=w))

    def test_prototype_in_a_header(self):
        t = next((q for q in QEMUS if os.path.isfile(os.path.join(q, "compile_commands.json"))), None)
        f = t and os.path.join(t, "include/system/memory.h")
        if not clangd() or not f or not os.path.isfile(f):
            self.skipTest("clangd / qemu tree")
        L = next(i for i, l in enumerate(open(f, encoding="utf-8", errors="replace"), 1)
                 if l.startswith("bool memory_region_is_protected("))
        r = self.run_gr(f, L, "memory_region_is_protected")
        self.assertTrue(r["origin"], r)
        self.assertGreaterEqual(r["n"], 2, r)

    def test_file_the_server_does_not_index(self):
        trees = sorted(glob.glob(os.path.join(SRC, "unicorn", "*")))
        f = next((os.path.join(t, "bindings/haskell/src/cbits/unicorn_wrapper.c") for t in trees
                  if os.path.isfile(os.path.join(t, "bindings/haskell/src/cbits/unicorn_wrapper.c"))), None)
        if not clangd() or not f:
            self.skipTest("clangd / unicorn tree")
        L = next(i for i, l in enumerate(open(f, encoding="utf-8", errors="replace"), 1)
                 if l.strip().startswith("uc_free(mem)"))
        r = self.run_gr(f, L, "uc_free")
        self.assertTrue(r["origin"], r)
        self.assertIn("ripgrep", r["via"], r)


class PrepareSafety(unittest.TestCase):
    """src_prepare.py never trades a working build / database for a worse
    one, and a script update does not reconfigure a working QEMU build."""

    def setUp(self):
        import importlib, sys
        sys.path.insert(0, os.path.dirname(HERE))
        self.sp = importlib.import_module("src_prepare")
        self.tree = tempfile.mkdtemp(prefix="srcprep-")
        self.build = os.path.join(self.tree, "build")
        os.makedirs(self.build)
        for f in ("build.ninja",):
            open(os.path.join(self.build, f), "w").close()
        with open(os.path.join(self.build, "compile_commands.json"), "w") as fh:
            json.dump([{"directory": self.build, "file": "../a.c", "arguments": ["cc", "-c", "../a.c"]}], fh)
        with open(os.path.join(self.tree, "a.c"), "w") as fh:
            fh.write("int a;\n")
        open(os.path.join(self.tree, "configure"), "w").close()
        open(os.path.join(self.tree, "meson.build"), "w").close()  # a meson-era QEMU
        self.real_cdb = [{"directory": self.tree, "file": "a.c", "arguments": ["cc", "-DREAL", "-c", "a.c"]}]
        with open(os.path.join(self.tree, "compile_commands.json"), "w") as fh:
            json.dump(self.real_cdb, fh)

    def tearDown(self):
        shutil.rmtree(self.tree, ignore_errors=True)

    def test_degrade_keeps_real_database(self):
        self.sp.OLD_REC.clear()
        self.sp.OLD_REC.update({"results": {"qemu": {"mode": "meson", "entries": {"real": 1, "synthesized": 0}}}})
        rec = {}
        st = self.sp.degrade_generic(self.tree, rec, ["a.c"], "configure failed: flex")
        self.assertEqual(st, "degraded")
        self.assertTrue(rec.get("kept_previous"))
        self.assertEqual(json.load(open(os.path.join(self.tree, "compile_commands.json"))), self.real_cdb)

    def test_failed_reconfigure_restores_build(self):
        calls = []
        orig = self.sp.run

        def fake_run(argv, cwd=None, log=None, env=None, timeout=3600):
            if argv and argv[0].endswith("configure"):
                calls.append(argv)
                os.makedirs(os.path.join(cwd, "qapi"), exist_ok=True)  # a half-made build
                return 1, 'ERROR: Program \'flex\' not found'
            if argv[:1] == ["ninja"]:
                return 0, ""
            return orig(argv, cwd, log, env, timeout)
        self.sp.run = fake_run
        try:
            self.sp.OLD_REC.clear()
            rec = {"steps": []}
            self.sp.prep_qemu(self.tree, rec, 2, os.path.join(self.tree, "log"))
        finally:
            self.sp.run = orig
        self.assertTrue(calls, "expected a reconfigure attempt (args changed)")
        self.assertTrue(os.path.isfile(os.path.join(self.build, "build.ninja")), "working build was lost")
        self.assertFalse(os.path.isdir(os.path.join(self.build, "qapi")), "half-made build left in place")

    def test_no_reconfigure_when_args_match(self):
        with open(os.path.join(self.build, "config.status"), "w") as fh:
            fh.write("#!/bin/sh\nexec '%s/configure' %s \"$@\"\n" % (
                self.tree, " ".join("'%s'" % a for a in self.sp.QEMU_ARGS + (
                    [] if (shutil.which("flex") and shutil.which("bison")) else ["--disable-hexagon-idef-parser"]))))
        calls = []
        orig = self.sp.run

        def fake_run(argv, cwd=None, log=None, env=None, timeout=3600):
            if argv and argv[0].endswith("configure"):
                calls.append(argv)
                return 1, ""
            if argv[:1] == ["ninja"]:
                return 0, ""
            return orig(argv, cwd, log, env, timeout)
        self.sp.run = fake_run
        try:
            self.sp.prep_qemu(self.tree, {"steps": []}, 2, os.path.join(self.tree, "log"))
        finally:
            self.sp.run = orig
        self.assertEqual(calls, [])


class RustPython(unittest.TestCase):
    def test_libafl_stdfuzzer(self):
        if not os.path.isdir(LIBAFL) or not shutil.which("rust-analyzer"):
            self.skipTest("LibAFL tree or rust-analyzer missing")
        hit = subprocess.run(["rg", "-l", "-F", "StdFuzzer::new(", os.path.join(LIBAFL, "fuzzers")],
                             capture_output=True, text=True).stdout.split()
        self.assertTrue(hit)
        r = nvim_lua(GD, env=lua_env(F=hit[0], P="StdFuzzer::new(", W="StdFuzzer", WAIT=300000))
        self.assertEqual(r["via"], "lsp", r)
        self.assertTrue(r["file"].endswith("crates/libafl/src/fuzzer/mod.rs"), r)
        self.assertIn("StdFuzzer", r["line"])

    def test_pwntools_elf(self):
        if not os.path.isdir(PWN) or not shutil.which("ty"):
            self.skipTest("pwntools tree or ty missing")
        r = nvim_lua(GD, env=lua_env(F=os.path.join(PWN, "pwnlib/tubes/process.py"), P="binary = ELF(", W="ELF"))
        self.assertEqual(r["via"], "lsp", r)
        self.assertTrue(r["file"].endswith("pwnlib/elf/elf.py"), r)
        self.assertIn("class ELF", r["line"])


class Fallbacks(unittest.TestCase):
    def test_gd_tags_without_server(self):
        """No server for the filetype (a Kconfig / Makefile / asm file): gd
        goes to ctags."""
        if not os.path.isfile(os.path.join(KERNEL, ".srctags")):
            self.skipTest("kernel tags not built")
        r = nvim_lua(r'''
vim.cmd.edit(vim.fn.fnameescape(vim.env.F))
local buf = vim.api.nvim_get_current_buf()
local L
for i, l in ipairs(vim.api.nvim_buf_get_lines(buf, 0, -1, false)) do if l:find("kmalloc(", 1, true) then L = i break end end
-- pretend no server is ready
local sl = require("config.src_lsp")
sl.ready_client = function() return nil end
vim.api.nvim_win_set_cursor(0, { L, vim.api.nvim_buf_get_lines(buf, L-1, L, false)[1]:find("kmalloc", 1, true) - 1 })
-- several tags match: :tjump asks which one; answer the first
vim.api.nvim_feedkeys("1\r", "t", false)
sl.goto_definition()
vim.wait(2000)
emit({ via = vim.b[buf].src_gd_via, file = vim.api.nvim_buf_get_name(0) })''',
            env=lua_env(F=os.path.join(KERNEL, "kernel/params.c")))
        self.assertEqual(r["via"], "tags")
        self.assertTrue(r["file"].endswith(".h") or r["file"].endswith(".c"), r)


class NotReady(unittest.TestCase):
    """V8: gd right after opening, before the server answers: tags (then
    ripgrep), with a one-line note saying why."""

    def test_gd_before_server_ready(self):
        if not clangd():
            self.skipTest("clangd not installed")
        t = next((q for q in QEMUS if os.path.isfile(os.path.join(q, ".srctags"))), None)
        if not t:
            self.skipTest("no QEMU tree with tags")
        r = nvim_lua(r'''
local notes = {}
local orig = vim.notify
vim.notify = function(m, l) notes[#notes+1] = tostring(m) end
vim.cmd.edit(vim.fn.fnameescape(vim.env.F))
local buf = vim.api.nvim_get_current_buf()
local L
for i, l in ipairs(vim.api.nvim_buf_get_lines(buf, 0, -1, false)) do if l:find("MachineClass *mc", 1, true) then L = i break end end
vim.api.nvim_win_set_cursor(0, { L, vim.api.nvim_buf_get_lines(buf, L-1, L, false)[1]:find("MachineClass", 1, true) - 1 })
vim.api.nvim_feedkeys("1\r", "t", false)
-- at once: the client was only just started
require("config.src_lsp").goto_definition()
vim.wait(6000, function() return vim.b[buf].src_gd_via ~= nil or vim.api.nvim_get_current_buf() ~= buf end, 50)
vim.wait(300)
emit({ via = vim.b[buf].src_gd_via or vim.b.src_gd_via, file = vim.api.nvim_buf_get_name(0), notes = notes })''',
            env=lua_env(F=os.path.join(t, "hw/i386/pc.c")))
        self.assertIn(r["via"], ("lsp", "tags", "ripgrep"), r)
        if r["via"] != "lsp":
            self.assertTrue(any(n.startswith("src: ") and "used " + r["via"] in n for n in r["notes"]), r)
        self.assertNotEqual(r["file"], os.path.join(t, "hw/i386/pc.c"), r)


# ── every versioned entry's Explore source ──────────────────────────────────

VERSIONED_LUA = r'''
local M = require("config.docs")
local seen, found = {}, nil
local function scan(f, depth)
  if found or seen[f] or depth > 6 then return end
  seen[f] = true
  local i = 1
  while true do
    local n, v = debug.getupvalue(f, i)
    if not n then break end
    if n == "VERSIONED" and type(v) == "table" then found = v return end
    if type(v) == "function" then scan(v, depth + 1) end
    i = i + 1
  end
end
for _, v in pairs(M) do if type(v) == "function" then scan(v, 0) end end
local out = {}
for name, s in pairs(found or {}) do
  out[#out+1] = { name = name, url = s.url, sub = s.submodules or false, sparse = s.src_sparse, excl = s.excl }
end
emit({ entries = out })
'''

EXTRA = [  # providers with their own version pickers (docs.lua)
    {"name": "linux", "url": "https://github.com/torvalds/linux",
     "excl": ["Documentation", "samples", "tools", "scripts"]},
    {"name": "glibc", "url": "https://github.com/bminor/glibc"},
    {"name": "styx", "url": "https://github.com/styx-emulator/styx-emulator"},
    {"name": "ns3", "url": "https://github.com/nsnam/ns-3-dev-git"},
    {"name": "ansible", "url": "https://github.com/ansible/ansible"},
]
CORE = {"linux", "qemu", "libafl", "pwntools"}

TAG_LUA = r'''
vim.cmd.edit(vim.fn.fnameescape(vim.env.F))
local buf = vim.api.nvim_get_current_buf()
local tags = vim.fn.taglist("^" .. vim.env.T .. "$")
local ok = pcall(vim.cmd, "tag " .. vim.env.T)
emit({ tags = vim.bo[buf].tags, n = #tags, ok = ok, file = vim.api.nvim_buf_get_name(0), want = tags[1] and tags[1].filename,
       clients = vim.tbl_map(function(c) return c.name end, vim.lsp.get_clients({ bufnr = buf })) })
'''


def latest_version(name):
    p = os.path.join(DOCS, name, "tags.txt")
    if not os.path.isfile(p):
        return None
    with open(p) as fh:
        for line in fh:
            if line.strip():
                return line.strip()


class EveryEntry(unittest.TestCase):
    def test_explore_source(self):
        entries = nvim_lua(VERSIONED_LUA, timeout=300)["entries"] + EXTRA
        everything = os.environ.get("SRC_ALL") == "1"
        done = 0
        for e in sorted(entries, key=lambda x: x["name"]):
            v = latest_version(e["name"])
            if not v:
                continue
            name = e["name"] + "/" + v.replace("/", "~")
            tree = os.path.join(SRC, name)
            if not (everything or e["name"] in CORE or os.path.isdir(os.path.join(tree, ".git"))):
                continue
            with self.subTest(entry=name):
                r = ensure_tree(name, e["url"], v, e.get("sub"), e.get("sparse"), e.get("excl"))
                self.assertEqual(r["dir"], tree)
                want = remote_ref(e["url"], v)
                if want:
                    self.assertEqual(git_head(tree), want, "%s is not at %s" % (tree, v))
                self.assertTrue(os.path.isfile(os.path.join(tree, ".srctags")))
                # a real tag from the index; <C-]> (:tag) reaches its file
                tag, tfile = None, None
                with open(os.path.join(tree, ".srctags"), errors="replace") as fh:
                    rows = [l for l in fh if not l.startswith("!_") and "\t" in l]
                rnd = random.Random(name)
                for l in rnd.sample(rows, min(50, len(rows))):
                    t, f = l.split("\t")[:2]
                    if re.match(r"^[A-Za-z_]\w{3,}$", t) and not t.startswith("_"):
                        tag, tfile = t, f
                        break
                self.assertTrue(tag, "no usable tag in %s" % tree)
                rec = json.load(open(os.path.join(tree, ".src_prepare.json")))
                self.assertIn(rec["status"], ("ok", "degraded"), rec)
                any_file = os.path.join(tree, tfile)
                t = nvim_lua(TAG_LUA, env=lua_env(F=any_file, T=tag))
                self.assertTrue(t["ok"], t)
                self.assertEqual(t["tags"], os.path.join(tree, ".srctags"))
                self.assertTrue(all(c.startswith("src-") for c in t["clients"]), t)
                done += 1
        self.assertGreater(done, 0)


# ── kernel_cdb.py ───────────────────────────────────────────────────────────

class KernelCdb(unittest.TestCase):
    DIRS = ["drivers", "fs", "net", "kernel", "mm", "arch/x86", "arch/arm64"]

    @classmethod
    def setUpClass(cls):
        cls.rep_path = os.path.join(KERNEL, ".cdb", "report.json")
        if not os.path.isfile(cls.rep_path):
            raise unittest.SkipTest("kernel_cdb.py has not run on " + KERNEL)
        cls.rep = json.load(open(cls.rep_path))
        with open(cls.rep["out"]) as fh:
            cls.cdb = json.load(fh)
        cls.files = {e["file"] for e in cls.cdb}

    def test_coverage(self):
        for d in self.DIRS:
            root = os.path.join(KERNEL, d)
            tot = have = 0
            for r, ds, fs in os.walk(root):
                ds[:] = [x for x in ds if not x.startswith(".")]
                for f in fs:
                    if f.endswith(".c"):
                        tot += 1
                        have += os.path.join(r, f) in self.files
            with self.subTest(dir=d):
                self.assertGreaterEqual(have / tot, 0.99, "%s: %d/%d" % (d, have, tot))

    def test_no_missing_files(self):
        self.assertEqual([f for f in self.files if not os.path.isfile(f)][:10], [])

    def test_report_mentions_exclusive_ifdefs(self):
        self.assertIn("exclusive_ifdefs", self.rep)

    def test_gd_outside_defconfig(self):
        """Files defconfig does not build: an allmodconfig-only driver, an
        arm64-only file, a tools/ file, and a header they include."""
        if not clangd():
            self.skipTest("clangd not installed")
        def first_use(glob_dir, pat):
            hit = subprocess.run(["rg", "-l", "-F", pat, os.path.join(KERNEL, glob_dir), "-g", "*.c"],
                                 capture_output=True, text=True).stdout.split()
            return os.path.relpath(sorted(hit)[0], KERNEL) if hit else None
        cases = [
            # ath9k: allmodconfig only (defconfig leaves it out)
            (first_use("drivers/net/wireless/ath/ath9k", "= kzalloc("), "= kzalloc(", "kzalloc", "include/linux/slab.h"),
            # arm64-only code, from the arm64 record build
            (first_use("arch/arm64/kernel", "= kzalloc("), "= kzalloc(", "kzalloc", "include/linux/slab.h"),
            # a header included from it, arm64-only too
            ("arch/arm64/kernel/cpufeature.c", "struct arm64_cpu_capabilities", "arm64_cpu_capabilities",
             "arch/arm64/include/asm/cpufeature.h"),
            # tools/: user space, synthesised with its own include tree + libc
            ("tools/perf/util/symbol.c", "malloc(", "malloc", "stdlib.h"),
        ]
        for f, pat, w, want in cases:
            self.assertTrue(f, "no candidate file for " + w)
            path = os.path.join(KERNEL, f)
            with self.subTest(file=f):
                r = nvim_lua(GD, env=lua_env(F=path, P=pat, W=w))
                self.assertEqual(r["via"], "lsp", r)
                self.assertTrue(r["file"].endswith(want), r)


# ── tmux: the real keys ─────────────────────────────────────────────────────

@unittest.skipUnless(os.environ.get("SRC_TMUX") == "1" and shutil.which("tmux"), "SRC_TMUX=1 and tmux")
class Tmux(unittest.TestCase):
    def setUp(self):
        self.sess = "srclsp%d" % os.getpid()

    def tearDown(self):
        subprocess.run(["tmux", "kill-session", "-t", self.sess], capture_output=True)

    def keys(self, *k):
        subprocess.run(["tmux", "send-keys", "-t", self.sess] + list(k))

    def screen(self):
        return subprocess.run(["tmux", "capture-pane", "-p", "-t", self.sess], capture_output=True,
                              text=True).stdout

    def wait_for(self, pred, t=120):
        end = time.time() + t
        while time.time() < end:
            s = self.screen()
            if pred(s):
                return s
            time.sleep(0.5)
        return self.screen()

    def start(self, f, line):
        subprocess.run(["tmux", "new-session", "-d", "-s", self.sess, "-x", "200", "-y", "50",
                        "nvim +%d %s" % (line, f)], cwd=CFG)

    def test_kernel_gd_and_back(self):
        if not clangd() or not os.path.isdir(KERNEL):
            self.skipTest("clangd / kernel tree")
        f = os.path.join(KERNEL, "kernel/params.c")
        n = next(i for i, l in enumerate(open(f), 1) if "= kmalloc(" in l)
        self.start(f, n)
        time.sleep(3)
        self.keys("/kmalloc", "Enter")
        time.sleep(1)
        # wait for the server, then gd
        self.keys(":lua vim.wait(60000, function() return require('config.src_lsp').ready_client(0, "
                  "'textDocument/definition') end)", "Enter")
        time.sleep(2)
        self.keys("gd")
        s = self.wait_for(lambda s: "slab.h" in s, 60)
        self.assertIn("slab.h", s)
        self.keys("C-t")
        s = self.wait_for(lambda s: "params.c" in s, 20)
        self.assertIn("params.c", s)

    MENU_LUA = '''require("fzf-lua").fzf_exec({ "Explore source", "Something else" }, {
  prompt = "MENU> ",
  actions = { default = function(sel)
    if sel[1] == "Explore source" then
      require("config.src").open("pwntools/4.15.0", "https://github.com/Gallopsled/pwntools", nil, nil, "4.15.0")
    end
  end },
})
'''

    def open_from_menu(self):
        if not os.path.isdir(PWN):
            self.skipTest("pwntools tree")
        lua = os.path.join(tempfile.mkdtemp(), "menu.lua")
        with open(lua, "w") as fh:
            fh.write(self.MENU_LUA)
        subprocess.run(["tmux", "new-session", "-d", "-s", self.sess, "-x", "200", "-y", "50",
                        "nvim -c 'luafile %s'; echo NVIM-EXITED; sleep 30" % lua], cwd=CFG)
        s = self.wait_for(lambda s: "MENU>" in s, 30)
        self.assertIn("MENU>", s)
        self.keys("Enter")
        self.wait_for(lambda s: "src>" in s, 60)
        self.keys("pwnlib/elf/elf.py")
        time.sleep(2)
        self.keys("Enter")
        self.wait_for(lambda s: "class ELF" in s or "Exposes functionality" in s, 30)
        time.sleep(1)

    def test_back_from_menu_explore_source(self):
        """V3: Explore source started from a menu (no page to go back to):
        <C-g> (the back key; D was retired) in a source buffer reopens that
        menu, no E21."""
        self.open_from_menu()
        self.keys("C-g")
        s = self.wait_for(lambda s: "MENU>" in s or "E21" in s, 30)
        self.assertNotIn("E21", s)
        self.assertIn("MENU>", s)

    def test_back_after_helper_pickers(self):
        """The sweep's sequence (QEMU v11.1.4, 2026-12-01): a menu -> Explore
        source -> a file -> :SrcSubmodules -> Escape -> ctrl-g in the source
        reopened the submodules picker, not the menu. The pickers opened from
        the source never become its back target: ctrl-g in the source, and in
        such a picker itself, goes to the menu Explore source was opened from."""
        tree = os.path.join(SRC, "qemu", "v11.1.4")
        if not os.path.isfile(os.path.join(tree, ".gitmodules")):
            self.skipTest("qemu v11.1.4 tree")
        lua = os.path.join(tempfile.mkdtemp(), "menu.lua")
        with open(lua, "w") as fh:
            fh.write(self.MENU_LUA.replace(
                'require("config.src").open("pwntools/4.15.0", "https://github.com/Gallopsled/pwntools", nil, nil, "4.15.0")',
                'require("config.src").open("qemu/v11.1.4", "https://gitlab.com/qemu-project/qemu.git", nil, nil, "v11.1.4")'))
        subprocess.run(["tmux", "new-session", "-d", "-s", self.sess, "-x", "200", "-y", "50",
                        "nvim -c 'luafile %s'; echo NVIM-EXITED; sleep 30" % lua], cwd=CFG)
        self.assertIn("MENU>", self.wait_for(lambda s: "MENU>" in s, 30))
        self.keys("Enter")
        self.wait_for(lambda s: "src>" in s, 90)
        self.keys("hw/core/sysbus.c")
        time.sleep(2)
        self.keys("Enter")
        self.wait_for(lambda s: "sysbus" in s.split("\n")[-2] if s.count("\n") > 2 else False, 30)
        time.sleep(1)
        # :SrcSubmodules, closed with Escape, then ctrl-g in the source
        self.keys(":SrcSubmodules", "Enter")
        self.assertIn("submodules", self.wait_for(lambda s: "submodules (enter fetches)>" in s, 60))
        self.keys("Escape")
        time.sleep(1.5)
        self.keys("C-g")
        s = self.wait_for(lambda s: "MENU>" in s or "submodules (enter" in s, 30)
        self.assertIn("MENU>", s)
        self.assertNotIn("submodules (enter", s)
        # Explore source again; ctrl-g inside :SrcSubmodules goes to the menu too
        self.keys("Enter")
        self.wait_for(lambda s: "src>" in s, 60)
        self.keys("hw/core/sysbus.c")
        time.sleep(2)
        self.keys("Enter")
        time.sleep(3)
        self.keys(":SrcSubmodules", "Enter")
        self.wait_for(lambda s: "submodules (enter fetches)>" in s, 60)
        self.keys("C-g")
        s = self.wait_for(lambda s: "MENU>" in s, 30)
        self.assertIn("MENU>", s)

    def docs_explore(self, tree_ver="v11.1.4", rel="system/vl.c"):
        """Fresh nvim: :Docs qemu -> <ver> -> Explore source -> `rel`, the
        cursor on a call (the sweep's route). Returns the menu's prompt."""
        if not os.path.isfile(os.path.join(SRC, "qemu", tree_ver, rel)):
            self.skipTest("qemu %s tree" % tree_ver)
        subprocess.run(["tmux", "new-session", "-d", "-s", self.sess, "-x", "200", "-y", "50",
                        "nvim; echo NVIM-EXITED; sleep 30"], cwd=CFG)
        time.sleep(4)
        self.keys(":Docs qemu", "Enter")
        self.wait_for(lambda s: "\u258c " + tree_ver in s, 40)
        time.sleep(1)
        self.keys(tree_ver)
        # (Enter only once the filtered list's first row is that version)
        first = lambda s: next((l for l in s.split("\n") if "\u258c " in l), "")
        self.wait_for(lambda s: ("\u258c " + tree_ver) in first(s), 30)
        time.sleep(1)
        self.keys("Enter")
        menu = tree_ver + ">"
        self.assertIn(menu, self.wait_for(lambda s: menu in s, 30))
        self.keys("Explore source")
        time.sleep(2)
        self.keys("Enter")
        self.wait_for(lambda s: "(0)" in s and tree_ver + "/" in s, 90)
        self.keys(rel)
        time.sleep(3)
        self.keys("Enter")
        time.sleep(4)
        self.keys(":call search('qemu_init_subsystems()')", "Enter")
        time.sleep(1)
        return menu

    def back_lands_on(self, menu):
        self.keys("C-g")
        s = self.wait_for(lambda s: menu in s or "src>" in s or "/v11.1.4/" in s.split("\n")[3] or "submodules (" in s, 40)
        time.sleep(1)
        return self.screen()

    def test_back_after_hover(self):
        """<leader>k hover -> Escape -> ctrl-g: the version menu (the sweep
        got the tree's files picker)."""
        menu = self.docs_explore()
        self.keys("Space", "k")
        time.sleep(5)
        self.keys("Escape")
        time.sleep(1)
        s = self.back_lands_on(menu)
        self.assertIn(menu, s)

    def test_back_after_gd_to_another_file(self):
        """gd into another file -> ctrl-g there: the version menu; and gd,
        :buffer back to the first file, ctrl-g: the version menu."""
        menu = self.docs_explore()
        tree = os.path.join(SRC, "qemu", "v11.1.4")
        self.keys(":lua vim.wait(60000, function() return require('config.src_lsp').ready_client(0, "
                  "'textDocument/definition') end)", "Enter")
        time.sleep(1)
        self.keys("g", "d")
        self.wait_for(lambda s: "vl.c" not in s.split("\n")[-2], 40)
        time.sleep(2)
        s = self.back_lands_on(menu)
        self.assertIn(menu, s)
        # again, then back to the first file with :buffer
        self.keys("Escape")
        time.sleep(1)
        self.keys(":edit %s" % os.path.join(tree, "system/vl.c"), "Enter")
        time.sleep(2)
        self.keys(":call search('qemu_init_subsystems()')", "Enter")
        self.keys("g", "d")
        time.sleep(6)
        self.keys(":buffer %s" % os.path.join(tree, "system/vl.c"), "Enter")
        time.sleep(1)
        s = self.back_lands_on(menu)
        self.assertIn(menu, s)

    def test_back_after_srcsubmodules(self):
        """:SrcSubmodules -> Escape -> ctrl-g: the version menu, not the
        submodules picker."""
        menu = self.docs_explore()
        self.keys(":SrcSubmodules", "Enter")
        self.wait_for(lambda s: "submodules (enter fetches)>" in s, 60)
        self.keys("Escape")
        time.sleep(1.5)
        s = self.back_lands_on(menu)
        self.assertIn(menu, s)
        self.assertNotIn("submodules (enter", s)
        # Explore source again from that menu, the same file, :q: the menu
        # again, nvim still up (the first file's buffer stayed in the window,
        # reopening it armed nothing, and :q quit Neovim)
        self.keys("Enter")
        self.wait_for(lambda s: "(0)" in s and "v11.1.4/" in s, 60)
        self.keys("system/vl.c")
        time.sleep(3)
        self.keys("Enter")
        time.sleep(4)
        self.keys(":q", "Enter")
        s = self.wait_for(lambda s: menu in s or "NVIM-EXITED" in s, 30)
        self.assertNotIn("NVIM-EXITED", s)
        self.assertIn(menu, s)

    def test_quit_from_menu_explore_source(self):
        """:q in the (only) source window opened from a menu reopens the
        menu instead of quitting Neovim."""
        self.open_from_menu()
        self.keys(":q", "Enter")
        s = self.wait_for(lambda s: "MENU>" in s or "NVIM-EXITED" in s, 30)
        self.assertNotIn("NVIM-EXITED", s)
        self.assertIn("MENU>", s)
        # and once back, :q behaves normally again (no second "back")
        self.keys("Escape")
        time.sleep(1)
        self.keys(":qa!", "Enter")
        s = self.wait_for(lambda s: "NVIM-EXITED" in s, 20)
        self.assertIn("NVIM-EXITED", s)

    def test_qemu_gr_lists_rows(self):
        t = next((q for q in QEMUS if os.path.isfile(os.path.join(q, "compile_commands.json"))), None)
        if not clangd() or not t:
            self.skipTest("clangd / qemu tree")
        f = os.path.join(t, "hw/core/sysbus.c")
        n = next(i for i, l in enumerate(open(f), 1) if "TYPE_SYS_BUS_DEVICE" in l)
        self.start(f, n)
        time.sleep(3)
        self.keys("/TYPE_SYS_BUS_DEVICE", "Enter")
        self.keys(":lua vim.wait(60000, function() return require('config.src_lsp').ready_client(0, "
                  "'textDocument/references') end)", "Enter")
        time.sleep(2)
        self.keys("gr")
        s = self.wait_for(lambda s: re.search(r"\b\d+/\d+\b", s) and ".c" in s, 90)
        self.assertRegex(s, r"\.c")


if __name__ == "__main__":
    unittest.main()
