"""The :Docs Python package browser (:DocsPython, the root "pydoc" entry):
lua/config/docs/pydoc.lua over Resources/tools/pydoc_browse.py.

What it guards:
  * the inventory of each interpreter is exactly what importlib.metadata
    lists there (name and version, every copy), with the standard library;
  * listing distributions and modules imports none of them;
  * module pages render with full signatures as headings (one code span,
    ruling 12), field lists, doctests fenced as pycon, links to other
    modules (pydoc://), anchors and symbols: pwntools (pwnlib), LIEF,
    Capstone, Unicorn, angr (when installed in the interpreter given by
    PYDOC_TEST_PYTHON, default the round-3 scratch venv) and the stdlib;
  * the viewer: :DocsPython opens a page, gd follows a pydoc:// link to
    the other module at its anchor, the package menu has its actions and
    modules, the root entry lists the interpreters;
  * search: :DocsGrep pydoc and :DocsSymbol pydoc find the rendered names,
    the live :DocsSymbol (all) lists them as [pydoc] rows, the docs language
    server resolves a Python name to its page;
  * Browse source: the package's site-packages files, src-ty attached with
    the package's environment, ctags, gd through the server, ctrl-g bound.

Isolated: NVIM_DOCS_DATA, NVIM_DOCS_FROZEN and XDG_CACHE_HOME point into a
scratch directory, so the owner's library and caches are not touched.

Run:  python3 -m unittest Resources/tools/tests/test_pydoc_browser.py -v
"""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
TOOL = os.path.join(TOOLS, "pydoc_browse.py")
CONFIG = os.path.dirname(os.path.dirname(TOOLS))

SCRATCH = os.environ.get("PYDOC_TEST_SCRATCH")
if not SCRATCH:
    SCRATCH = tempfile.mkdtemp(prefix="pydoc-browser-test-")
    atexit.register(shutil.rmtree, SCRATCH, True)
os.makedirs(SCRATCH, exist_ok=True)
DATA = os.path.join(SCRATCH, "data")
FROZEN = os.path.join(SCRATCH, "frozen")
CACHE = os.path.join(SCRATCH, "cache")
OUT = os.path.join(DATA, ".webcache", "local")
for _d in (DATA, FROZEN, CACHE, OUT):
    os.makedirs(_d, exist_ok=True)

SYSPY = shutil.which("python3")
_DEFAULT_VENV = "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad/re2/venv/bin/python"
VENV = os.environ.get("PYDOC_TEST_PYTHON") or (_DEFAULT_VENV if os.path.exists(_DEFAULT_VENV) else None)

ENV = dict(os.environ, NVIM_DOCS_DATA=DATA, NVIM_DOCS_FROZEN=FROZEN, XDG_CACHE_HOME=CACHE)


def interpreters():
    out = [SYSPY]
    if VENV:
        out.append(VENV)
    return out


def has_module(py, mod):
    r = subprocess.run([py, "-c", "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec(%r) else 1)" % mod],
                       capture_output=True, cwd="/")
    return r.returncode == 0


def index_of(py):
    r = subprocess.run([py, TOOL, "index"], capture_output=True, text=True, cwd="/", timeout=180)
    return json.loads(r.stdout)


_INDEX = {}


def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def index_file(py):
    if py not in _INDEX:
        f = os.path.join(SCRATCH, "index-%d.json" % len(_INDEX))
        with open(f, "w") as fh:
            json.dump(index_of(py), fh)
        _INDEX[py] = f
    return _INDEX[py]


_PAGES = {}


def render(py, mod):
    """-> (markdown, anchors {id: line}, symbol rows) of `mod`'s page."""
    if (py, mod) not in _PAGES:
        r = subprocess.run([sys.executable, TOOL, "render", "--python", py, "--index", index_file(py),
                            "--outdir", OUT, mod], capture_output=True, text=True, timeout=300)
        cf = r.stderr.strip().splitlines()[-1].split("\t")[0] if r.stderr.strip() else ""
        if not cf.endswith(".txt") or not os.path.exists(cf):
            raise AssertionError("render %s failed:\n%s" % (mod, r.stderr[-3000:]))
        with open(cf, encoding="utf-8") as fh:
            md = fh.read()
        anc = {}
        with open(cf[:-4] + ".anc", encoding="utf-8") as fh:
            for ln in fh:
                i, n = ln.rstrip("\n").rsplit("\t", 1)
                anc[i] = int(n)
        with open(cf[:-4] + ".sym", encoding="utf-8") as fh:
            syms = [ln.rstrip("\n").split("\t") for ln in fh if not ln.startswith("#") and ln.strip()]
        _PAGES[(py, mod)] = (md, anc, syms, cf)
    return _PAGES[(py, mod)]


# ── the inventory ──────────────────────────────────────────────────────────

class Inventory(unittest.TestCase):
    def test_inventory_equals_importlib_metadata(self):
        code = ("import importlib.metadata as m, json\n"
                "print(json.dumps(sorted([d.metadata['Name'], d.metadata['Version'] or d.version] "
                "for d in m.distributions() if d.metadata['Name'])))")
        for py in interpreters():
            with self.subTest(python=py):
                want = json.loads(subprocess.run([py, "-c", code], capture_output=True, text=True, cwd="/").stdout)
                idx = index_of(py)
                got = sorted([d["name"], d["version"]] for d in idx["dists"])
                self.assertEqual(got, want)
                self.assertTrue(idx["stdlib"], "no standard library modules")
                std = {m[0] for m in idx["stdlib"]}
                for m in ("os", "json", "asyncio", "asyncio.tasks", "collections", "email.mime.text"):
                    self.assertIn(m, std)
                self.assertFalse([m for m in std if ".test." in m or m.startswith("test.")], "test packages listed")

    def test_modules_of_a_distribution(self):
        if not (VENV and has_module(VENV, "pwnlib")):
            self.skipTest("pwntools not installed in the test interpreter")
        idx = load_json(index_file(VENV))
        pw = next(d for d in idx["dists"] if d["name"] == "pwntools")
        mods = {m[0] for m in pw["modules"]}
        for m in ("pwn", "pwnlib", "pwnlib.tubes", "pwnlib.tubes.tube", "pwnlib.elf.elf"):
            self.assertIn(m, mods)
        lief = next((d for d in idx["dists"] if d["name"] == "lief"), None)
        if lief:
            # modules that exist only inside the extension, from its stubs
            self.assertIn("lief.ELF", {m[0] for m in lief["modules"]})

    def test_listing_imports_nothing(self):
        # the index run inside the interpreter, with sys.modules compared
        # before and after: no distribution's module may have been imported
        code = r"""
import importlib.util, io, json, sys, contextlib
spec = importlib.util.spec_from_file_location("pydoc_browse_t", %r)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
before = set(sys.modules)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    mod.cmd_index()
idx = json.loads(buf.getvalue())
new = set(sys.modules) - before
tops = set()
for d in idx["dists"]:
    for m in d["modules"]:
        tops.add(m[0].split(".")[0])
std = set(getattr(sys, "stdlib_module_names", ()))
print(json.dumps({"new": sorted(new), "third_party": sorted(m for m in new if m.split(".")[0] in tops - std)}))
""" % TOOL
        for py in interpreters():
            with self.subTest(python=py):
                r = subprocess.run([py, "-c", code], capture_output=True, text=True, cwd="/", timeout=180)
                res = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual(res["third_party"], [], "listing imported: %s" % res["third_party"])
                for m in ("pwnlib", "angr", "lief", "capstone", "unicorn", "numpy"):
                    self.assertNotIn(m, res["new"])


# ── pages ──────────────────────────────────────────────────────────────────

# what the page build leaves when it goes wrong (a docstring's own stray
# ":param" in running text is the author's, shown as Sphinx shows it)
LEFTOVERS = ("PYDOCRAW", "PYDOCLNK", "sx-obj", ".. py:", "\ue000", "\ue001", "\ue002", "\ue003")


class Pages(unittest.TestCase):
    def check_page(self, md, anc, syms, heads):
        for bad in LEFTOVERS:
            at = md.find(bad)
            self.assertEqual(at, -1, "%r left on the page: ...%s..." % (bad, md[max(0, at - 300):at + 200]))
        lines = md.split("\n")
        for h in heads:
            hit = [i for i, l in enumerate(lines) if l.startswith("#") and h in l]
            self.assertTrue(hit, "no heading with %r" % h)
            l = lines[hit[0]]
            # the whole signature is ONE code span (ruling 12)
            self.assertRegex(l, r"^#{2,6} `[^`]+`$", l)
        # every symbol's line is a heading holding its last name
        for name, kind, _rel, ln in syms:
            ln = int(ln)
            self.assertTrue(lines[ln - 1].startswith("#"), (name, ln, lines[ln - 1]))
            self.assertIn(name.split(".")[-1], lines[ln - 1], (name, kind))
            self.assertEqual(anc.get(name, anc.get("module-" + name)), ln, name)

    def need(self, mod):
        py = VENV if VENV and has_module(VENV, mod.split(".")[0]) else (
            SYSPY if has_module(SYSPY, mod.split(".")[0]) else None)
        if not py:
            self.skipTest("%s is not installed" % mod)
        return py

    def test_pwnlib_tube(self):
        py = self.need("pwnlib")
        md, anc, syms, _ = render(py, "pwnlib.tubes.tube")
        self.check_page(md, anc, syms, [
            "### `class pwnlib.tubes.tube.tube(",
            "#### `recvuntil(delims, drop=False, timeout=",
            "#### `property newline`",
            "#### `abstractmethod recv_raw(numb)`",
        ])
        self.assertIn("``` pycon\n>>> t = tube()", md)
        self.assertIn("**Parameters:**\n\n- **delims** (bytes,tuple)", md)
        self.assertIn("**Raises:**", md)
        self.assertIn("**Returns:**", md)
        # bases and inherited members link to their own module's page
        self.assertIn("Bases: [`pwnlib.timeout.Timeout`](pydoc://pwnlib.timeout#pwnlib.timeout.Timeout)", md)
        self.assertRegex(md, r"\*Inherited from\* \[`pwnlib\.log\.Logger`\]\(pydoc://pwnlib\.log#pwnlib\.log\.Logger\): "
                             r"\[`\w+`\]\(pydoc://pwnlib\.log#pwnlib\.log\.Logger\.\w+\)")
        kinds = {s[0]: s[1] for s in syms}
        self.assertEqual(kinds.get("pwnlib.tubes.tube.tube"), "py:class")
        self.assertEqual(kinds.get("pwnlib.tubes.tube.tube.recvuntil"), "py:method")
        self.assertEqual(kinds.get("pwnlib.tubes.tube"), "py:module")

    def test_pwnlib_package_and_reexports(self):
        py = self.need("pwnlib")
        md, anc, syms, _ = render(py, "pwn")
        self.assertIn("## Submodules", md)
        self.assertIn("## Imported names", md)
        self.assertIn("[`pwnlib.tubes.remote.remote`](pydoc://pwnlib.tubes.remote#pwnlib.tubes.remote.remote)", md)

    def test_lief(self):
        py = self.need("lief")
        md, anc, syms, _ = render(py, "lief.ELF")
        self.check_page(md, anc, syms, ["### `class lief.ELF.Binary`", "### `class lief.ELF.Section"])
        # the binding's own module name (lief._lief.ELF) is shown as lief.ELF
        self.assertNotIn("lief._lief.ELF.", md)
        md, anc, syms, _ = render(py, "lief")
        self.assertIn("- [`lief.ELF`](pydoc://lief.ELF)", md)

    def test_capstone(self):
        py = self.need("capstone")
        md, anc, syms, _ = render(py, "capstone")
        self.check_page(md, anc, syms, ["### `class capstone.Cs(arch, mode)`"])
        self.assertIn("\n## Data\n", md)
        self.assertRegex(md, r"### `capstone\.CS_ARCH_X86 = \d+`")

    def test_unicorn(self):
        py = self.need("unicorn")
        mods = [m[0] for d in load_json(index_file(py))["dists"] if d["name"] == "unicorn" for m in d["modules"]]
        mod = "unicorn.unicorn_py3.unicorn" if "unicorn.unicorn_py3.unicorn" in mods else "unicorn.unicorn"
        md, anc, syms, _ = render(py, mod)
        self.check_page(md, anc, syms, ["`class %s.Uc(arch: int, mode: int" % mod,
                                        "#### `emu_start(begin: int, until: int, timeout: int = 0, count: int = 0) -> None`"])
        md, anc, syms, _ = render(py, "unicorn")
        self.assertIn("## Imported names", md)

    def test_angr(self):
        py = self.need("angr")
        md, anc, syms, _ = render(py, "angr.project")
        self.check_page(md, anc, syms, ["### `class angr.project.Project(thing,", "#### `hook(addr, hook=None"])
        self.assertIn("**Variables:**", md)
        self.assertIn("[`cle.Loader`](pydoc://cle#cle.Loader)", md)

    def test_stdlib(self):
        md, anc, syms, _ = render(SYSPY, "json")
        self.check_page(md, anc, syms, ["### `json.dumps(obj, *, skipkeys=False", "### `class json.JSONDecoder("])
        self.assertIn("``` pycon\n>>> import json", md)
        md, anc, syms, _ = render(SYSPY, "os")
        # a plain-text docstring is shown as written
        self.assertIn("```\nThis exports:\n  - all functions from posix or nt, e.g. unlink, stat, etc.", md)
        self.check_page(md, anc, syms, ["### `os.makedirs(name, mode=511, exist_ok=False)`"])
        md, anc, syms, _ = render(SYSPY, "asyncio.tasks")
        self.check_page(md, anc, syms, ["### `class asyncio.tasks.Task(", "### `async asyncio.tasks.sleep(delay, result=None)`"])

    def test_render_all_and_symbols(self):
        py = self.need("pefile")
        r = subprocess.run([sys.executable, TOOL, "render-all", "--python", py, "--index", index_file(py),
                            "--outdir", OUT, "--jobs", "2", "pefile"], capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        with open(os.path.join(OUT, "symbols.tsv")) as fh:
            names = {ln.split("\t")[0] for ln in fh}
        for n in ("pefile", "pefile.PE", "pefile.PE.parse_sections", "peutils"):
            self.assertIn(n, names)
        with open(os.path.join(OUT, "rendered.tsv")) as fh:
            keys = [ln.split("\t")[3] for ln in fh]
        self.assertTrue(any(k.startswith("pydoc:pefile@pefile==") for k in keys))


# ── the viewer, search, source (one nvim) ──────────────────────────────────

DRIVER = r"""
local OUT = {}
local function done()
  io.stdout:write("\nJSON:" .. vim.json.encode(OUT) .. "\n")
  vim.cmd("qa!")
end
local ok, err = xpcall(function()
local V = %(venv)s
vim.g.docs_python_interpreters = V and { V } or nil
local d = require("config.docs")
local PY = V or %(syspy)r
local function wait_open(f)
  d._pydoc_last = nil
  f()
  vim.wait(120000, function() return d._pydoc_last ~= nil end, 100)
  return d._pydoc_last
end
-- 1. :DocsPython <module> renders and opens the page
local last = wait_open(function() vim.cmd("DocsPython " .. (V and "pwnlib.tubes.tube" or "json")) end)
local buf = vim.api.nvim_get_current_buf()
local lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false)
OUT.open = { mod = last and last.mod, name = vim.api.nvim_buf_get_name(buf), ft = vim.bo[buf].filetype, first = lines[1],
  ms = last and last.ms }
-- 2. gd on a pydoc:// link: the other module, at its anchor
if V then
  for i, l in ipairs(lines) do
    if l:match("^Bases:") then vim.api.nvim_win_set_cursor(0, { i, 8 }) break end
  end
  local l2 = wait_open(function() vim.cmd("normal gd") end)
  OUT.gd = { mod = l2 and l2.mod, line = vim.api.nvim_get_current_line() }
  -- and back on the cached page: no render
  local t0 = vim.uv.now()
  local l3 = wait_open(function() vim.cmd("DocsPython pwnlib.tubes.tube") end)
  OUT.reopen_ms = vim.uv.now() - t0
  -- gs: this module's file in the source explorer; ctrl-g back to the page
  vim.wait(500)
  OUT.gs_map = vim.fn.maparg("gs", "n", false, true).desc
  vim.cmd("normal gs")
  OUT.gs_file = vim.api.nvim_buf_get_name(0)
  local cg = vim.fn.maparg("<C-g>", "n", false, true)
  if cg.callback then cg.callback() end
  vim.wait(5000, function() return vim.api.nvim_buf_get_name(0):match("^docs://") ~= nil end, 50)
  OUT.gs_back = vim.api.nvim_buf_get_name(0)
end
-- 3. the package menu and the root entry (pickers captured, not shown)
local captured = {}
local saved = d._docs_fzf_exec
d._docs_fzf_exec = function(rows, opts) captured[#captured + 1] = { rows = rows, opts = opts } end
local idx = d._pydoc_index(PY)
local dist = idx.stdlib_dist
for _, x in ipairs(idx.dists) do if x.name == "pwntools" then dist = x end end
d._pydoc_package(PY, dist)
OUT.package_rows = vim.list_slice(captured[#captured].rows, 1, 400)
vim.cmd("Docs pydoc")
OUT.root_rows = captured[#captured].rows
OUT.root_prompt = captured[#captured].opts.prompt
d._docs_fzf_exec = saved
-- 4. search: the on-the-fly index, :DocsSymbol pydoc, :DocsGrep pydoc, live symbols
d._fly_register("pydoc", d._pydoc_index_rows())
OUT.scopes = d._set_scopes("pydoc")
local srows = d._symbol_rows("pydoc")
OUT.sym = {}
for _, r in ipairs(srows) do
  local n = r:match("^[^\t]*")
  if n == "pwnlib.tubes.tube.tube.recvuntil" or n == "json.dumps" or n == "json.loads" then OUT.sym[n] = r end
end
OUT.grep_cmd = d._grep_pipeline(V and "recvuntil" or "skipkeys", d._set_scope("pydoc"), nil)
OUT.live_cmd = d._symbols_live_cmd()
-- 4b. the name index: every module's names before any is rendered
local t0 = vim.uv.now()
d._pydoc_names_refresh()
vim.wait(900000, function() return not d._pydoc_names_busy end, 500)
OUT.names_ms = vim.uv.now() - t0
OUT.names_index = d._pydoc_names_index()
OUT.live_cmd2 = d._symbols_live_cmd()
OUT.scoped_paths = d._fly_symbol_paths({ "fly:pydoc" })
OUT.scoped_cmd = d._symbols_live_cmd(OUT.scoped_paths, "pydoc")
OUT.grep_names_cmd = d._grep_pipeline(V and "UC_ARCH_X86" or "skipkeys", d._set_scope("pydoc"), nil)
-- the module index: one row per page
local rows = d._fly_set_rows("pydoc")
local keys, asyncio = {}, 0
OUT.fly_dup = 0
for _, r in pairs(rows) do
  if keys[r.key] then OUT.fly_dup = OUT.fly_dup + 1 end
  keys[r.key] = true
  if r.label:match("^asyncio  ") then asyncio = asyncio + 1 end
  if r.label:match("^pwnlib%%.tubes%%.tube  ") then OUT.fly_tube = r.label end
end
OUT.fly_asyncio = asyncio
-- a name row opens its module's page at the name
if V then
  local n
  for _, ln in ipairs(vim.fn.readfile(d._pydoc_names_dir .. "/modules.tsv")) do
    local i, mod = ln:match("^(%%d+)\t([^\t]*)")
    if mod == "unicorn.unicorn_const" then n = i end
  end
  d._pydoc_last = nil
  d._fly_open({ key = "pydoc:@" .. tostring(n) .. "#unicorn.unicorn_const.UC_ARCH_X86", title = "", ft = "", cmd = "" })
  vim.wait(120000, function() return d._pydoc_last ~= nil end, 100)
  vim.wait(300)
  OUT.name_open = { mod = d._pydoc_last and d._pydoc_last.mod, line = vim.api.nvim_get_current_line() }
end
-- the interpreter picker reads summaries, not indexes
local cap = {}
local saved2 = d._docs_fzf_exec
d._docs_fzf_exec = function(r, o) cap[#cap + 1] = r end
d._pydoc_idx = {}
local t1 = vim.uv.now()
d._pydoc_browser()
OUT.picker_ms = vim.uv.now() - t1
d._docs_fzf_exec = saved2
-- 5. Browse source: the package's files, src-ty, ctags, gd, ctrl-g
if V then
  local fl = require("fzf-lua")
  local got
  local saved_files = fl.files
  fl.files = function(o) got = o end
  local tagfile = d._pydoc_source(idx, dist)
  fl.files = saved_files
  OUT.files = got and { cwd = got.cwd, cmd = got.cmd }
  vim.wait(120000, function() return vim.fn.filereadable(tagfile) == 1 end, 200)
  OUT.tags = vim.fn.getfsize(tagfile)
  local f = got.cwd .. "/pwnlib/tubes/process.py"
  vim.cmd.edit(f)
  local b = vim.api.nvim_get_current_buf()
  vim.wait(60000, function()
    local c = vim.lsp.get_clients({ bufnr = b, name = "src-ty" })[1]
    return c and c.initialized
  end, 200)
  local c = vim.lsp.get_clients({ bufnr = b, name = "src-ty" })[1]
  OUT.ty = c and { root = c.root_dir, env = c.config.cmd_env } or false
  OUT.buf_tags = vim.bo[b].tags
  OUT.readonly = vim.bo[b].readonly
  OUT.ctrl_g = vim.fn.maparg("<C-g>", "n", false, true).desc
  vim.api.nvim_win_set_cursor(0, { vim.fn.search("^class process(tube)", "w"), 15 })
  vim.cmd("normal gd")
  vim.wait(15000, function() return vim.api.nvim_buf_get_name(0) ~= f end, 100)
  OUT.src_gd = { file = vim.api.nvim_buf_get_name(0), line = vim.api.nvim_get_current_line(), via = vim.b.src_gd_via }
  -- gr through the server
  vim.cmd("edit " .. vim.fn.fnameescape(f))
end
-- 6. the docs language server resolves a Python name to its page
local L = require("config.docs_ls")
vim.cmd("DocsLsp on")
vim.wait(5000, function() return L._building() end, 100)
vim.wait(600000, function() return not L._building() end, 200)
local res = L.resolve(V and "pwnlib.tubes.tube.tube.recvuntil" or "json.dumps", "python", 0, 3)
OUT.ls = {}
for i, r in ipairs(res) do OUT.ls[i] = { set = r.e.set, row = r.row:sub(1, 200) } end
vim.cmd("DocsLsp off")
end, debug.traceback)
if not ok then OUT.error = err end
done()
"""


def run_driver():
    script = os.path.join(SCRATCH, "driver.lua")
    with open(script, "w") as fh:
        fh.write(DRIVER % {"venv": json.dumps(VENV) if VENV else "nil", "syspy": SYSPY})
    p = subprocess.run(["nvim", "--headless", "-c", "luafile " + script], capture_output=True, text=True,
                       timeout=1500, cwd=SCRATCH, env=ENV)
    out = p.stdout + p.stderr
    i = out.rfind("JSON:")
    if i < 0:
        raise AssertionError("no result from nvim:\n" + out[-3000:])
    data = json.loads(out[i + 5:].splitlines()[0])
    if data.get("error"):
        raise AssertionError(data["error"])
    return data


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = run_driver()

    def test_open_page(self):
        o = self.d["open"]
        mod = "pwnlib.tubes.tube" if VENV else "json"
        self.assertEqual(o["mod"], mod)
        self.assertEqual(o["ft"], "markdown")
        self.assertEqual(o["first"], "# `%s`" % mod)
        self.assertIn("pydoc " + mod, o["name"])

    def test_gd_follows_module_link(self):
        if not VENV:
            self.skipTest("no test interpreter")
        self.assertEqual(self.d["gd"]["mod"], "pwnlib.timeout")
        self.assertTrue(self.d["gd"]["line"].startswith("### `class pwnlib.timeout.Timeout("), self.d["gd"]["line"])
        self.assertLess(self.d["reopen_ms"], 1500, "a cached page must open without rendering")

    def test_gs_opens_module_source(self):
        if not VENV:
            self.skipTest("no test interpreter")
        self.assertEqual(self.d["gs_map"], "Docs: this module's source")
        self.assertTrue(self.d["gs_file"].endswith("site-packages/pwnlib/tubes/tube.py"), self.d["gs_file"])
        self.assertIn("pydoc pwnlib.tubes.tube", self.d["gs_back"])

    def test_package_menu(self):
        rows = [r.split("\t")[0] for r in self.d["package_rows"]]
        self.assertTrue(rows[0].startswith("Browse source"), rows[:4])
        self.assertTrue(any(r.startswith("Online documentation") for r in rows), rows[:4])
        self.assertTrue(any(r.startswith("Render every module") for r in rows), rows[:4])
        if VENV:
            self.assertIn("pwnlib.tubes.tube", rows)
            self.assertIn("pwnlib  (package)", rows)

    def test_root_entry_lists_interpreters(self):
        rows = self.d["root_rows"]
        if VENV:
            self.assertEqual(self.d["root_prompt"], "Python interpreter> ")
            self.assertTrue(any(VENV.replace(os.path.expanduser("~"), "~") in r for r in rows), rows)
            self.assertTrue(any("(system," in r for r in rows), rows)
        else:
            self.assertTrue(rows[0].startswith("Python standard library"), rows[:2])

    def test_symbol_search(self):
        self.assertEqual(self.d["scopes"], ["fly:pydoc"])
        sym = self.d["sym"]
        names = ["pwnlib.tubes.tube.tube.recvuntil"] if VENV else ["json.dumps"]
        for n in names:
            self.assertIn(n, sym)
            self.assertIn("(py:", sym[n])
            self.assertIn("[pydoc] pydoc ", sym[n])

    def test_grep(self):
        r = subprocess.run(["sh", "-c", self.d["grep_cmd"]], capture_output=True, text=True, timeout=120, env=ENV)
        rows = [l.split("\t") for l in r.stdout.splitlines()]
        rows = [x for x in rows if len(x) > 1 and x[1] in "fwrmyuz"]
        self.assertTrue(rows, r.stdout[-1000:])
        first = re.sub(r"\x1b\[[0-9;]*m", "", rows[0][0])
        self.assertTrue(first.startswith("[pydoc] pydoc " + ("pwnlib.tubes.tube" if VENV else "json")), first)

    def test_name_index(self):
        self.assertTrue(self.d["names_index"], "no name index")
        self.assertEqual(self.d["fly_dup"], 0)
        self.assertEqual(self.d["fly_asyncio"], 1, "the stdlib shared by a venv and its base is listed once")
        if VENV:
            self.assertIn("venv", self.d["fly_tube"])
        q = "hook_add" if VENV else "dumps"
        for cmd in (self.d["scoped_cmd"], self.d["live_cmd2"]):
            r = subprocess.run(["sh", "-c", cmd.replace("<query>", q)], capture_output=True, text=True,
                               timeout=120, env=ENV)
            hits = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in r.stdout.splitlines() if "[pydoc]" in l]
            self.assertTrue(hits, r.stdout[-800:])
            self.assertTrue(hits[0].split()[0].endswith("." + q), hits[0])
        if VENV:
            r = subprocess.run(["sh", "-c", self.d["grep_names_cmd"]], capture_output=True, text=True, timeout=120, env=ENV)
            rows = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in r.stdout.splitlines() if "UC_ARCH_X86" in l]
            self.assertTrue(rows, r.stdout[-800:])
            self.assertEqual(self.d["name_open"]["mod"], "unicorn.unicorn_const")
            self.assertIn("UC_ARCH_X86", self.d["name_open"]["line"])

    def test_interpreter_picker_is_fast(self):
        self.assertLess(self.d["picker_ms"], 300)

    def test_live_symbols(self):
        q = "recvuntil" if VENV else "dumps"
        r = subprocess.run(["sh", "-c", self.d["live_cmd"].replace("<query>", q)], capture_output=True, text=True,
                           timeout=120, env=ENV)
        hits = [l for l in r.stdout.splitlines() if "[pydoc]" in l]
        self.assertTrue(hits, r.stdout[-1000:])
        self.assertIn("\tr\t", hits[0])

    def test_browse_source(self):
        if not VENV:
            self.skipTest("no test interpreter")
        f = self.d["files"]
        self.assertTrue(f["cwd"].endswith("site-packages"), f)
        self.assertIn("'pwn' 'pwnlib'", f["cmd"])
        self.assertGreater(self.d["tags"], 0)
        self.assertTrue(self.d["buf_tags"].endswith(".tags"))
        self.assertTrue(self.d["readonly"])
        self.assertEqual(self.d["ctrl_g"], "src: back to documentation")
        ty = self.d["ty"]
        if not shutil.which("ty"):
            self.skipTest("ty not installed")
        self.assertTrue(ty, "src-ty did not attach")
        self.assertEqual(ty["root"], f["cwd"])
        self.assertEqual(ty["env"]["VIRTUAL_ENV"], os.path.dirname(os.path.dirname(VENV)))
        g = self.d["src_gd"]
        self.assertTrue(g["file"].endswith("pwnlib/tubes/tube.py"), g)
        self.assertTrue(g["line"].startswith("class tube("), g)
        self.assertEqual(g["via"], "lsp")

    def test_docs_language_server(self):
        ls = self.d["ls"]
        self.assertTrue(ls, "nothing resolved")
        self.assertEqual(ls[0]["set"], "pydoc", ls)


if __name__ == "__main__":
    unittest.main()
