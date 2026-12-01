"""The back key and site builds of the :Docs viewer (lua/config/docs.lua,
lua/config/docs/search.lua).

Headless (always run):
  * a version with no built site: "Search this version" searches what is on
    disk (a grep picker opens) and starts no `docsbuild.py site`; "Browse
    documentation" with no UI starts none either (it asks first, and a
    headless run answers no);
  * a site / Source API section row matches its pages' titles: `log` in the
    QEMU Source API menu lists "Overview" (it holds "-d log items");
  * the version menu marks a version ✓ only when it opens without a build
    (QEMU v10.2.4, Source API only, is ◌), and the mark is not matched;
  * the doc buffer maps ctrl-g (back), not D.

tmux (DOCS_TMUX_TESTS=1):
  * ctrl-g on a page returns to the picker it came from with the query;
  * ctrl-g in a picker walks up one level at a time to the :Docs root, and
    closes the root.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

CFG = os.path.expanduser("~/.config/nvim")
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
QDIR = os.path.join(DATA, "qemu")


def nvim_lua(code, timeout=180):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write("vim.opt.rtp:prepend(%s)\n" % json.dumps(CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=CFG, capture_output=True, text=True, timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


HARNESS = r"""
local started = {}
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("docsbuild.py site", 1, true) or s:find("clone", 1, true) then
    started[#started + 1] = s
    local res = { code = 1, signal = 0, stdout = "", stderr = "blocked by test" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
local notes = {}
vim.notify = function(m) notes[#notes + 1] = tostring(m) end
local fz = require("fzf-lua")
local caps = {}
fz.fzf_exec = function(e, o) caps[#caps + 1] = { kind = "exec", e = e, o = o or {} } end
fz.fzf_live = function(_, o) caps[#caps + 1] = { kind = "live", e = {}, o = o or {} } end
local d = require("config.docs")
local function last() return caps[#caps] end
local function rows(c)
  if type(c.e) == "table" then return c.e end
  return vim.split(vim.fn.system(c.e), "\n", { trimempty = true })
end
local function pick(c, row)
  local n = #caps
  c.o.actions.default({ row }, c.o)
  vim.wait(5000, function() return #caps > n end, 20)
  return #caps > n and last() or nil
end
"""


def need_qemu(tc, ver):
    if not os.path.isdir(os.path.join(QDIR, ver)):
        tc.skipTest("no QEMU %s on disk" % ver)


class Headless(unittest.TestCase):
    def _menu(self, ver):
        """Lua that opens :Docs qemu and the menu of `ver` (as caps[#caps])."""
        return HARNESS + r"""
pcall(vim.cmd, "Docs qemu")
vim.wait(10000, function() return #caps > 0 end, 20)
local vp = last()
local vrow
for _, r in ipairs(rows(vp)) do if r:match("^[^\t]+") == %s then vrow = r end end
local menu = vrow and pick(vp, vrow)
""" % json.dumps(ver)

    def test_search_with_no_built_site_searches_disk_and_builds_nothing(self):
        # A throwaway data root holding a QEMU version with no built site
        # (only a raw docs/ file), so the test never depends on what happens
        # to be built in the real library.
        with tempfile.TemporaryDirectory() as root:
            vd = os.path.join(root, "qemu", "v10.9.9", "docs")
            os.makedirs(vd)
            with open(os.path.join(vd, "index.rst"), "w") as fh:
                fh.write("QEMU test page\n==============\n")
            with open(os.path.join(root, "qemu", "tags.txt"), "w") as fh:
                fh.write("v10.9.9\n")
            env_code = "vim.env.NVIM_DOCS_DATA = %s\n" % json.dumps(root)
            out = nvim_lua(env_code + self._menu("v10.9.9") + r"""
local res = { menu = menu and menu.o.prompt }
if menu then
  local c = pick(menu, "Search this version")
  res.search = c and c.kind
  local n = #caps
  pick(menu, "Browse documentation")
  res.browse_opened = #caps > n
end
res.started = started
res.notes = notes
io.stdout:write(vim.json.encode(res))
""")
        r = json.loads(out)
        self.assertIsNotNone(r.get("menu"), r)
        self.assertEqual("live", r.get("search"), "Search this version opened no grep picker: %s" % r)
        self.assertEqual([], r["started"], "a site build / clone was started: %s" % r["started"])
        self.assertFalse(r.get("browse_opened"), r)
        self.assertTrue(any("not built yet" in n for n in r["notes"]), r["notes"])

    def test_source_api_section_rows_match_page_titles(self):
        need_qemu(self, "v10.2.4")
        if not os.path.isfile(os.path.join(QDIR, "v10.2.4", "api", "index.tsv")):
            self.skipTest("no v10.2.4 Source API")
        out = nvim_lua(HARNESS + r"""
d._source_api("qemu", "v10.2.4")
local c = last()
local args = { "fzf", "--filter", "log" }
for k, v in pairs(c.o.fzf_opts or {}) do
  if v == true then args[#args + 1] = k elseif v and k ~= "--header" then args[#args + 1] = k .. "=" .. tostring(v) end
end
local r = vim.system(args, { stdin = table.concat(rows(c), "\n"), text = true }):wait()
io.stdout:write(vim.json.encode({ prompt = c.o.prompt, hits = vim.split(r.stdout, "\n", { trimempty = true }) }))
""")
        r = json.loads(out)
        self.assertTrue(r["hits"], "typing `log` in %r lists nothing" % r["prompt"])
        self.assertTrue(r["hits"][0].startswith("Overview\t"), r["hits"][:3])

    def test_version_marks(self):
        need_qemu(self, "v10.2.4")
        out = nvim_lua(HARNESS + r"""
pcall(vim.cmd, "Docs qemu")
vim.wait(10000, function() return #caps > 0 end, 20)
local c = last()
local args = { "fzf", "--filter", "11.1" }
for k, v in pairs(c.o.fzf_opts or {}) do
  if v == true then args[#args + 1] = k elseif v and k ~= "--header" then args[#args + 1] = k .. "=" .. tostring(v) end
end
local r = vim.system(args, { stdin = table.concat(rows(c), "\n"), text = true }):wait()
io.stdout:write(vim.json.encode({ rows = rows(c), hits = vim.split(r.stdout, "\n", { trimempty = true }) }))
""")
        r = json.loads(out)
        marks = {x.split("\t")[0]: (x.split("\t") + [""])[1] for x in r["rows"]}
        built = lambda v: os.path.isfile(os.path.join(QDIR, v, "site", "index.tsv"))
        for v in os.listdir(QDIR):
            if os.path.isdir(os.path.join(QDIR, v)) and v in marks:
                self.assertEqual("✓" if built(v) else "◌", marks[v], v)
        self.assertIn("master", marks)
        if "v11.1.4" in marks and "v11.1.3" in marks:
            self.assertTrue(r["hits"][0].startswith("v11.1.4\t"), r["hits"][:3])

    def test_page_maps_ctrl_g_not_d(self):
        out = nvim_lua(r"""
local d = require("config.docs")
local f = vim.fn.stdpath("config") .. "/Resources/docs/rust/too-many-lists/src/first.md"
d._open(f)
vim.wait(5000, function() return vim.bo.filetype == "markdown" end, 20)
local m = {}
for _, k in ipairs(vim.api.nvim_buf_get_keymap(0, "n")) do m[k.lhs] = true end
io.stdout:write(vim.json.encode({ cg = m["<C-G>"] or false, D = m["D"] or false }))
""")
        r = json.loads(out)
        self.assertTrue(r["cg"], "no buffer-local ctrl-g on a page")
        self.assertFalse(r["D"], "D is still mapped on a page")

    def test_qemu_version_picker_lists_the_unversioned_sets_first(self):
        out = nvim_lua(HARNESS + r"""
pcall(vim.cmd, "Docs qemu")
vim.wait(10000, function() return #caps > 0 end, 20)
local vp = last()
local r = rows(vp)
local first2 = { r[1], r[2] }
local c = pick(vp, r[1])
io.stdout:write(vim.json.encode({ first2 = first2, opened = c and c.o.prompt }))
""")
        r = json.loads(out)
        # The QMP library is the one unversioned set above the versions; QEMU
        # Internals (the Airbus Seclab series) is a book, listed under Books only.
        self.assertTrue(r["first2"][0].startswith("python-qemu-qmp"), r)
        self.assertNotIn("QEMU Internals", r["first2"][1] or "", r)
        self.assertTrue(r["opened"] and "qmp" in r["opened"].lower(), r)

    def test_qemu_internals_is_a_book_not_a_qemu_menu_row(self):
        with open(os.path.join(CFG, "lua/config/docs.lua"), encoding="utf-8") as fh:
            src = fh.read()
        qemu_spec = src[src.index('{ name = "QEMU", key = "qemu"'):]
        qemu_spec = qemu_spec[:qemu_spec.index("}) },")]
        self.assertNotIn("pick_qemu_internals", qemu_spec)
        self.assertIn('{ title = "QEMU Internals (Airbus Seclab)", key = "qemu-internals"', src)

    def test_qemu_internals_has_one_name(self):
        with open(os.path.join(CFG, "lua/config/docs.lua"), encoding="utf-8") as fh:
            src = fh.read()
        names = set(re.findall(r'"(QEMU Internals \([^)"]*\))[^"]*"', src))
        self.assertEqual({"QEMU Internals (Airbus Seclab)"}, names)

    def test_toc_titles_are_plain_and_ctrl_g_returns_to_the_page(self):
        out = nvim_lua(HARNESS + r"""
local f = vim.fn.tempname() .. ".md"
vim.fn.writefile({ "# Translating PowerPC `stw` into IR", "", "text", "", "## The **bold** [link](x) part", "", "more" }, f)
d._open(f)
vim.wait(5000, function() return vim.b.docs_src == f end, 20)
local page_win = vim.api.nvim_get_current_win()
for _, m in ipairs(vim.api.nvim_buf_get_keymap(0, "n")) do
  if m.desc and m.desc:find("table of contents") then m.callback() end
end
local toc = last()
local labels = {}
for _, r in ipairs(rows(toc)) do labels[#labels + 1] = r:gsub("^%d+\t%s*", "") end
local n = #caps
toc.o.actions["ctrl-g"]()
vim.wait(300)
io.stdout:write(vim.json.encode({ labels = labels, back_win = vim.api.nvim_get_current_win() == page_win,
  new_picker = #caps > n, src = vim.b.docs_src == f }))
""")
        r = json.loads(out)
        self.assertEqual(["Translating PowerPC stw into IR", "The bold link part"], r["labels"])
        self.assertTrue(r["back_win"] and r["src"], r)
        self.assertFalse(r["new_picker"], "ctrl-g in the TOC opened another picker: %s" % r)

    def test_source_api_lists_preview_the_page_they_open(self):
        # every provider's Source API (M._source_api -> M._site_browse): the
        # header list has the docs previewer, and a one-header section's
        # preview is the page Enter opens
        sets = []
        for proj in ("linux", "qemu", "libbpf", "unicorn", "capstone", "keystone", "uefi", "xen"):
            pd = os.path.join(DATA, proj)
            vs = sorted(v for v in (os.listdir(pd) if os.path.isdir(pd) else [])
                        if os.path.isfile(os.path.join(pd, v, "api", "index.tsv")))
            if vs:
                sets.append((proj, vs[-1]))
        if not sets:
            self.skipTest("no Source API built")
        out = nvim_lua(HARNESS + r"""
local res = {}
for _, s in ipairs(vim.json.decode(%s)) do
  local proj, ver = s[1], s[2]
  local n0 = #caps
  d._source_api(proj, ver)
  local c = #caps > n0 and last()
  local r = { proj = proj, ver = ver, previewer = c and type(c.o.previewer) == "table" and c.o.previewer._ctor ~= nil }
  if c and r.previewer then
    local rows_ = rows(c)
    -- a row whose section holds one header (Enter opens it directly)
    local idx = {}
    for _, l in ipairs(vim.fn.readfile(vim.fn.stdpath("data") .. "/docs/" .. proj .. "/" .. ver .. "/api/index.tsv")) do
      local sec = l:match("^([^\t]*)\t")
      if sec then idx[sec] = (idx[sec] or 0) + 1 end
    end
    local row
    for _, x in ipairs(rows_) do
      if idx[x:match("^[^\t]*")] == 1 then row = x break end
    end
    -- a set with one section opens its page list at once: its first page
    if not row and rows_[1] and rows_[1]:find("\t", 1, true) and not idx[rows_[1]:match("^[^\t]*")] then
      row = rows_[1]
    end
    r.row = row and row:match("^[^\t]*")
    if row then
      local cls = c.o.previewer._ctor()
      local obj = setmetatable({}, { __index = cls })
      local e = obj:parse_entry(row)
      local pv = e and e._scratch_buf and vim.api.nvim_buf_get_lines(e._scratch_buf, 0, -1, false)
      c.o.actions.default({ row }, c.o)
      vim.wait(5000, function() return vim.b.docs_src ~= nil end, 20)
      vim.wait(200)
      local page = vim.api.nvim_buf_get_lines(0, 0, -1, false)
      r.same = pv ~= nil and vim.deep_equal(pv, page)
      r.npv, r.npage = pv and #pv or -1, #page
      vim.cmd("enew")
    end
  end
  res[#res + 1] = r
end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps(sets)), timeout=400)
        res = json.loads(out)
        for r in res:
            self.assertTrue(r["previewer"], "%s %s Source API list has no previewer" % (r["proj"], r["ver"]))
            if r.get("row"):
                self.assertTrue(r.get("same"), "%s %s %s: preview != page (%s vs %s lines)" % (
                    r["proj"], r["ver"], r["row"], r.get("npv"), r.get("npage")))

    def test_section_enter_starts_the_page_list_empty_or_opens_the_named_page(self):
        need_qemu(self, "v11.1.4")
        if not os.path.isfile(os.path.join(QDIR, "v11.1.4", "api", "index.tsv")):
            self.skipTest("no v11.1.4 Source API")
        out = nvim_lua(HARNESS + r"""
local res = {}
-- typed the section's name: its page list opens with no query
fz.get_last_query = function() return "accel" end
d._source_api("qemu", "v11.1.4")
local c = last()
local row
for _, r in ipairs(rows(c)) do if r:match("^accel\t") then row = r end end
local n = #caps
c.o.actions.default({ row }, c.o)
vim.wait(2000, function() return #caps > n end, 20)
res.child_prompt = last().o.prompt
res.child_query = last().o.query
-- typed a page's name: that page opens
fz.get_last_query = function() return "log items" end
d._source_api("qemu", "v11.1.4")
c = last()
for _, r in ipairs(rows(c)) do if r:match("^Overview\t") then row = r end end
c.o.actions.default({ row }, c.o)
vim.wait(5000, function() return vim.b.docs_src ~= nil end, 20)
res.opened = vim.b.docs_src
io.stdout:write(vim.json.encode(res))
""")
        r = json.loads(out)
        self.assertEqual("accel> ", r["child_prompt"], r)
        self.assertIsNone(r.get("child_query"), r)
        self.assertTrue((r.get("opened") or "").endswith("/api/log-items.md"), r)

    def test_toc_signatures_keep_asterisks_and_rank_the_exact_name_first(self):
        cf = os.path.expanduser("~/.config/nvim/Resources/docs/.webcache/7ffa51ff46c11f755c0bfe5351ef026f842f8ca63f87e0ad533d2bea37118339.txt")
        if not os.path.isfile(cf):
            self.skipTest("pwntools tubes page not cached")
        out = nvim_lua(HARNESS + r"""
local cf = %s
d._page(cf, nil, "tube")
vim.wait(3000, function() return vim.b.docs_src == cf end, 20)
for _, m in ipairs(vim.api.nvim_buf_get_keymap(0, "n")) do
  if m.desc and m.desc:find("table of contents") then m.callback() end
end
local toc = last()
local args = { "fzf", "--filter", "recvuntil" }
for k, v in pairs(toc.o.fzf_opts or {}) do
  if v == true then args[#args + 1] = k elseif v and k ~= "--header" then args[#args + 1] = k .. "=" .. tostring(v) end
end
local r = vim.system(args, { stdin = table.concat(rows(toc), "\n"), text = true }):wait()
local labels = {}
for _, x in ipairs(rows(toc)) do
  local l = x:gsub("^%%d+\t%%s*", "")
  if l:find("recvuntil", 1, true) then labels[#labels + 1] = l end
end
io.stdout:write(vim.json.encode({ hits = vim.split(r.stdout, "\n", { trimempty = true }), labels = labels }))
""" % json.dumps(cf))
        r = json.loads(out)
        self.assertIn("recvuntilS (*a, **kw)", r["labels"], r["labels"])
        first = r["hits"][0].split("\t", 1)[1].strip()
        self.assertTrue(first.startswith("recvuntil ("), r["hits"][:3])

    def test_fixed_list_version_pickers_mark_what_is_on_disk(self):
        # M._site_versions (CMake, Python): the same marks as make_versioned
        out = nvim_lua(HARNESS + r"""
local res = {}
for _, name in ipairs({ "cmake", "python" }) do
  local n = #caps
  pcall(vim.cmd, "Docs " .. name)
  vim.wait(5000, function() return #caps > n end, 20)
  local c = last()
  res[name] = { prompt = c.o.prompt, rows = rows(c), nth = c.o.fzf_opts and c.o.fzf_opts["--nth"] }
end
io.stdout:write(vim.json.encode(res))
""")
        r = json.loads(out)
        for name in ("cmake", "python"):
            x = r[name]
            if "version>" not in (x["prompt"] or ""):
                continue  # a provider menu in front of the versions
            marks = {row.split("\t")[0]: (row.split("\t") + [""])[1] for row in x["rows"]}
            d = os.path.join(DATA, name)
            for v in (os.listdir(d) if os.path.isdir(d) else []):
                if not os.path.isdir(os.path.join(d, v)) or v not in marks:
                    continue
                built = os.path.isfile(os.path.join(d, v, "site", "index.tsv"))
                self.assertEqual("✓" if built else "◌", marks[v], (name, v))
            self.assertEqual("1", x["nth"], name)


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 (needs tmux)")
class LiveBack(unittest.TestCase):
    def setUp(self):
        self.S = "docs_back_%d_%d" % (os.getpid(), int(time.time() * 1000) % 100000)
        subprocess.run(["tmux", "new-session", "-d", "-s", self.S, "-x", "200", "-y", "50", "nvim"], check=True)
        time.sleep(3)

    def tearDown(self):
        subprocess.run(["tmux", "kill-session", "-t", self.S])

    def k(self, *keys, lit=False):
        subprocess.run(["tmux", "send-keys", "-t", self.S] + (["-l", "--"] if lit else []) + list(keys))

    def prompt(self):
        pane = subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout
        m = re.search(r"│([^│]*?>[^│]*?)\s+\d+/\d+", pane)
        return m.group(1).strip() if m else None

    def wait_prompt(self, pred, t=10):
        t0 = time.time()
        while time.time() - t0 < t:
            p = self.prompt()
            if pred(p):
                return p
            time.sleep(0.1)
        return self.prompt()

    def test_page_ctrl_g_keeps_the_query(self):
        self.k(":Docs bochs", "Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs>"))
        self.k("Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs docs>"))
        self.k("introduction", lit=True)
        time.sleep(1)
        self.k("Enter")
        time.sleep(2)
        self.k("Escape")
        self.k("C-g")
        p = self.wait_prompt(lambda p: p and "introduction" in p)
        self.assertTrue(p and p.startswith("Bochs docs>") and "introduction" in p, p)

    def test_picker_ctrl_g_walks_up_to_the_root(self):
        self.k(":Docs", "Enter")
        self.wait_prompt(lambda p: p and p.startswith("Docs>"))
        self.k("bochs", lit=True)
        time.sleep(1)
        self.k("Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs>"))
        self.k("Enter")
        self.wait_prompt(lambda p: p and p.startswith("Bochs docs>"))
        # (a picker reopening shows no prompt for a moment: wait for the next
        # prompt, not for any change; the last step waits for the root to close)
        chain = []
        for step in range(3):
            prev = self.prompt()
            self.k("C-g")
            if step < 2:
                chain.append(self.wait_prompt(lambda p: p is not None and p != prev, 15))
            else:
                time.sleep(2)
                chain.append(self.prompt())
        self.assertTrue(chain[0] and chain[0].startswith("Bochs>"), chain)
        self.assertTrue(chain[1] and chain[1].startswith("Docs>") and "bochs" in chain[1], chain)
        self.assertIsNone(chain[2], "ctrl-g at the root should close it: %s" % chain)

    def test_bracketed_text_keeps_its_brackets_on_screen(self):
        # ruling 1's citation [[1]](x#ref-1) and plain [User] text: the
        # markdown parser conceals a shortcut link's brackets, so the viewer
        # writes them escaped; on screen they must read "[1]" and "[User]"
        d = tempfile.mkdtemp()
        f = os.path.join(d, "cite.md")
        with open(f, "w") as fh:
            fh.write("# Cite\n\nLike Avatar2[[1]](015%20References.md#ref-1) and [User] DOS and a claim[^2].\n")
        self.k(":lua require('config.docs')._open(%s)" % json.dumps(f).replace('"', "'"), "Enter")
        time.sleep(2.5)
        pane = subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout
        shutil.rmtree(d, ignore_errors=True)
        self.assertIn("Like Avatar2[1] and [User] DOS and a claim[^2].", pane, pane[-1500:])


if __name__ == "__main__":
    unittest.main()
