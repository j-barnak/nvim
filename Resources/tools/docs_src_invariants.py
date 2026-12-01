#!/usr/bin/env python3
"""The ":Docs src" invariants (Explore source / :Src), per :Docs entry, from
ground truth: the git tag, the compile database / prepare record, the ctags
index, the source oracle's names, the language server.

    docs_src_invariants.py --entry KEY [--entry KEY ...] [--seed N] [--jobs N]
                           [--names N] [--lsp-wait S] [--timeout S] --out DIR

For every source tree on disk that the entry's Explore source opens
(~/.local/share/nvim/src/<name>/<version>, or <name> itself for an
unversioned tree; nothing is ever cloned, built, fetched or prepared: a
tree not on disk is "n/a: not on disk"):

  tag        the checkout is at the tag (or branch) its directory names:
             `git tag --points-at HEAD` / the branch; and that version is a
             row of the entry's version list (docs/<name>/tags.txt + the
             versions on disk), else counted as "unlisted"
  tags       .srctags present, made by the current ctags language list
             (src.tags_stale() false: else opening the tree re-indexes it)
  prepare    .src_prepare.json status ok / degraded, and a compile database
             for a tree with C/C++ files
  open       src.open() (the code path the version menu's "Explore source"
             row calls) on the tree: the files picker is rooted at the tree,
             no clone / fetch / prepare / index is started
  back       <C-g> in a source buffer reopens the menu Explore source came
             from, with its query; :q in the (only) source window does too
             and does not quit Neovim
  gd         for a seeded sample of oracle names (<scratch>/oracle/<project>.tsv
             of the entry's oracle projects; the oracle module's extract()
             on the tree when no TSV; the tree's own tags when neither):
             a use of the name (ripgrep, whole word, not a definition line)
             is opened in headless Neovim with the real config, the cursor
             put on it and the buffer's own `gd` pressed: it must land on a
             line that shows the name, at a location the language server's
             textDocument/definition or the tag file names as a definition
  gr         the buffer's own references (src_lsp.references) list the use
             we started from
  isolation  source buffers carry only src-* clients (no owner LSP leaks
             in), read-only; after the tree's clients stop, a file outside
             the tree gets no src-* client and no src: keys

Language servers are slow to index big trees: every wait is bounded
(--lsp-wait for the first answer), tags are the fallback truth, and at
most 2 language-server sessions run at once (a semaphore across --jobs).
Result: <out>/<slug>.json, column "Src" (docs_check_common.py).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
sys.path.insert(0, os.path.join(HERE, "oracle"))
import docs_check_common as K  # noqa: E402
DV = K.DV

TOOL = "docs_src_invariants"
CONFIG = DV.CONFIG
NVDATA = os.path.expanduser("~/.local/share/nvim")
SRC = os.path.join(NVDATA, "src")
DOCS = os.path.join(NVDATA, "docs")
ORACLE_TSV = os.path.join(DV.ORACLE_SHARED, "oracle")
LSP_SEM = threading.Semaphore(2)

# entry key -> the names its Explore source rows open (src.open("<name>/<ver>")),
# from docs.lua's call sites; anything else opens "<key>/<ver>" (make_versioned)
# or "<key>" (a simple provider's gs).
SRC_NAMES = {
    "kernel": ["linux"],
    "kafl": ["kafl", "kafl-fuzzer", "kafl-targets", "kafl-qemu", "kafl-libxdc", "kafl-linux"],
    "android-kernel": ["android-kernel"],
}
# entries whose source is not a git tree under src/ (reason)
NO_TREE = {
    "pydoc": "source is the installed package in site-packages (:DocsPython Browse source), not a src/ tree",
}
# kinds a tag must have to count as a definition (universal-ctags letters/names);
# prototypes, externs, locals, parameters, includes are not
NON_DEF_KINDS = {"p", "x", "l", "z", "h", "prototype", "externvar", "local", "parameter", "header", "D", "macroparam",
                 "L", "label", "i", "import", "I", "namespace", "Y", "unknown"}
SERVER_EXT = {".c": "c", ".h": "c", ".cc": "c", ".cpp": "c", ".cxx": "c", ".hpp": "c", ".hh": "c",
              ".rs": "rust", ".py": "python"}
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{2,}$")
SKIP_DIRS = ["build", ".build", ".cdb", ".cache", "target", ".git", "node_modules", "subprojects"]


# ── trees ───────────────────────────────────────────────────────────────────

def ver_ref(d):
    return d.replace("~", "/")


def listed_versions(name):
    """The rows of `name`'s version picker: tags.txt + docs dirs on disk."""
    vs = []
    p = os.path.join(DOCS, name, "tags.txt")
    if os.path.isfile(p):
        with open(p, errors="replace") as fh:
            vs = [l.strip() for l in fh if l.strip()]
    for d in glob.glob(os.path.join(DOCS, name, "*")):
        if os.path.isdir(d):
            vs.append(ver_ref(os.path.basename(d)))
    return vs


def trees_for(key):
    """[(srcname, version or None, dir)] on disk for the entry."""
    out = []
    for n in SRC_NAMES.get(key, [key]):
        base = os.path.join(SRC, n)
        if os.path.exists(os.path.join(base, ".git")):
            out.append((n, None, base))
            continue
        if not os.path.isdir(base):
            continue
        for x in sorted(os.listdir(base)):
            d = os.path.join(base, x)
            if x.endswith(".tmp") or ".new" in x or not os.path.exists(os.path.join(d, ".git")):
                continue
            out.append(("%s/%s" % (n, x), ver_ref(x), d))
    return out


def git(tree, *a):
    r = subprocess.run(["git", "-C", tree] + list(a), capture_output=True, text=True, timeout=60)
    return r.stdout.strip()


def check_tag(srcname, ver, tree, col, plant=None):
    name = srcname.split("/")[0]
    if plant == "tag" and ver:
        ver = ver + "-planted"  # a test: the check must turn red
    if ver is None:
        br = git(tree, "rev-parse", "--abbrev-ref", "HEAD")
        col.ok()
        col.count("unversioned_trees")
        col.notes.append("%s: unversioned tree on branch %s at %s" % (srcname, br, git(tree, "rev-parse", "--short", "HEAD")))
        return
    pts = git(tree, "tag", "--points-at", "HEAD").split()
    br = git(tree, "rev-parse", "--abbrev-ref", "HEAD")
    ok = ver in pts or (br != "HEAD" and br == ver)
    if not ok:
        # a shallow single-branch clone may carry the tag only as its refspec
        spec = git(tree, "config", "--get-all", "remote.origin.fetch")
        tagsha = git(tree, "rev-parse", "-q", "--verify", "refs/tags/%s^{commit}" % ver)
        ok = bool(tagsha) and tagsha == git(tree, "rev-parse", "HEAD") or ("refs/tags/%s:" % ver) in spec
    if ok:
        col.ok()
    else:
        col.fail("src.tag.%s" % srcname, "%s is not checked out at %r: HEAD %s, tags at HEAD %s, branch %s, describe %s" % (
            tree, ver, git(tree, "rev-parse", "--short", "HEAD"), pts, br, git(tree, "describe", "--tags")), "build")
    if ver not in listed_versions(name) and ("v" + ver) not in listed_versions(name):
        col.count("unlisted_trees")
        col.notes.append("%s: version %r is not a row of %s's version list (tags.txt / docs on disk)" % (srcname, ver, name))


def check_prepare(srcname, tree, col):
    p = os.path.join(tree, ".src_prepare.json")
    try:
        rec = json.load(open(p))
    except (OSError, ValueError):
        col.fail("src.prepare.%s" % srcname, "%s: no readable .src_prepare.json (the tree was never prepared: "
                 "the language servers have no database; Explore source would start src_prepare.py)" % tree, "build")
        return None
    st = rec.get("status")
    if st in ("ok", "degraded"):
        col.ok()
        if st == "degraded":
            col.count("prepare_degraded")
            col.notes.append("%s: prepare degraded: %s" % (srcname, json.dumps({k: v.get("status") for k, v in
                                                                                 (rec.get("results") or {}).items()
                                                                                 if isinstance(v, dict)})[:300]))
    else:
        col.fail("src.prepare.%s" % srcname, "%s: .src_prepare.json status %r" % (tree, st), "build")
    kinds = rec.get("kinds") or []
    return rec


# ── the tag file: a binary search over the sorted .srctags ──────────────────

class Tags(object):
    def __init__(self, path):
        self.path = path
        self.fh = open(path, "rb")
        self.fh.seek(0, 2)
        self.size = self.fh.tell()

    def close(self):
        self.fh.close()

    def _line_at(self, off):
        self.fh.seek(off)
        if off:
            self.fh.readline()
        pos = self.fh.tell()
        return pos, self.fh.readline()

    def lookup(self, name):
        """Every tag row for `name`: [(file, line, kind)]."""
        key = name.encode()
        lo, hi = 0, self.size
        while lo < hi:
            mid = (lo + hi) // 2
            pos, ln = self._line_at(mid)
            if not ln:
                hi = mid
                continue
            tag = ln.split(b"\t", 1)[0]
            if ln.startswith(b"!_") or tag < key:
                lo = mid + 1
            else:
                hi = mid
        if lo == 0:
            self.fh.seek(0)
            ln = self.fh.readline()
        else:
            pos, ln = self._line_at(lo - 1)
        out = []
        guard = 0
        while ln and guard < 20000:
            guard += 1
            parts = ln.decode("utf-8", "replace").rstrip("\n").split("\t")
            if parts[0] != name:
                if parts[0].startswith("!_") or parts[0] < name:
                    ln = self.fh.readline()
                    continue
                break
            if len(parts) >= 3:
                kind, line = None, None
                for f in parts[3:]:
                    if f.startswith("line:"):
                        line = int(f[5:]) if f[5:].isdigit() else None
                    elif f.startswith("kind:"):
                        kind = f[5:]
                    elif len(f) == 1 or (":" not in f and kind is None):
                        kind = f
                out.append((os.path.normpath(parts[1]), line, kind))
            ln = self.fh.readline()
        return out

    def sample_names(self, rnd, n):
        out = set()
        for _ in range(n * 30):
            pos, ln = self._line_at(rnd.randrange(0, max(1, self.size)))
            t = ln.split(b"\t", 1)[0].decode("utf-8", "replace")
            if IDENT.match(t) and not t.startswith("_") and len(t) > 4:
                out.add(t)
            if len(out) >= n * 4:
                break
        return sorted(out)


# ── oracle names ────────────────────────────────────────────────────────────

def oracle_projects(key):
    stems = DV.ORACLE_MAP.get(key) or [key.replace("-", "_")]
    out = []
    for s in stems:
        for cand in (s, s.replace("_", "-")):
            if os.path.isfile(os.path.join(ORACLE_TSV, cand + ".tsv")) and cand not in out:
                out.append(cand)
                break
    return stems, out


def oracle_names(key, tree, cache_dir, col, timeout):
    """[(name, where)] from the TSVs; else the oracle module's extract(tree)."""
    stems, tsvs = oracle_projects(key)
    rows = []
    for p in tsvs:
        with open(os.path.join(ORACLE_TSV, p + ".tsv"), encoding="utf-8", errors="replace") as fh:
            hdr = fh.readline().rstrip("\n").split("\t")
            iname = hdr.index("name") if "name" in hdr else 0
            iwhere = hdr.index("where") if "where" in hdr else None
            for ln in fh:
                f = ln.rstrip("\n").split("\t")
                if len(f) > iname:
                    rows.append((f[iname], f[iwhere] if iwhere is not None and len(f) > iwhere else ""))
    if rows:
        return rows, "oracle TSV " + ",".join(tsvs)
    for s in stems:
        mod = os.path.join(HERE, "oracle", "oracle_%s.py" % s)
        if not os.path.isfile(mod):
            continue
        cf = os.path.join(cache_dir, "names-%s-%s.json" % (s, K.slug(os.path.relpath(tree, SRC))))
        if not os.path.isfile(cf):
            code = ("import json,sys; sys.path.insert(0,%r); import oracle_%s as O; "
                    "r=O.extract(%r); json.dump([(x.get('name'), x.get('where','')) for x in r], open(%r,'w'))"
                    % (os.path.join(HERE, "oracle"), s, tree, cf))
            rc, tail = DV.run([sys.executable, "-c", code], "extract-%s" % s, timeout,
                              os.path.join(cache_dir, "extract-%s.log" % s))
            if rc != 0:
                col.notes.append("oracle_%s.extract(tree) failed (rc %s): %s" % (s, rc, tail[-300:]))
                continue
        try:
            return [tuple(x) for x in json.load(open(cf))], "oracle_%s.extract(tree)" % s
        except (OSError, ValueError):
            pass
    return [], None


def leaf_ident(n):
    n = (n or "").strip()
    for sep in ("::", ".", "->"):
        if sep in n:
            n = n.split(sep)[-1]
    n = re.sub(r"\(.*$", "", n)
    return n if IDENT.match(n) else None


def use_sites(tree, name, defs, rnd, lang=None, limit=400):
    """[(file, line, col0)] whole-word uses of `name` in files of the
    definition's language, not on a definition line; None when the word is
    too common to be a symbol (≥ limit hits)."""
    argv = ["rg", "--no-heading", "-n", "--column", "-w", "-F", "-m", "3", "--max-filesize", "2M"]
    for e, l in SERVER_EXT.items():
        if lang is None or l == lang:
            argv += ["-g", "*" + e]
    for d in SKIP_DIRS:
        argv += ["-g", "!%s/" % d]
    argv += ["--", name, tree]
    out = []
    try:
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace",
                             start_new_session=True)
        for ln in p.stdout:
            m = re.match(r"^(.*?):(\d+):(\d+):(.*)$", ln.rstrip("\n"))
            if not m:
                continue
            f, l, c, txt = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
            rel = os.path.relpath(f, tree)
            if (rel, l) in defs:
                continue
            s = txt.lstrip()
            if s.startswith(("//", "/*", "*", "#", "///")) and not s.startswith(("#include", "#if")):
                continue  # comments and docstrings-ish: a server has no definition for those
            if re.match(r"^\s*#\s*define\s+" + re.escape(name) + r"\b", txt):
                continue
            out.append((rel, l, c - 1))
            if len(out) >= limit:
                p.kill()
                p.wait()
                return None
        p.kill()
        p.wait()
    except OSError:
        return []
    if not out:
        return []
    rnd.shuffle(out)
    return out


def pick_cases(key, tree, tags, n, rnd, cache_dir, col, extract_timeout, rows=None):
    if rows is None:
        rows, origin = oracle_names(key, tree, cache_dir, col, extract_timeout)
    else:
        origin = None
    names = []
    seen = set()
    for nm, where in rows:
        leaf = leaf_ident(nm)
        if leaf and leaf not in seen:
            seen.add(leaf)
            names.append((leaf, where, nm))
    if not names:
        origin = "tag sample (no oracle names for %s)" % key
        names = [(t, "", t) for t in tags.sample_names(rnd, n)]
    rnd.shuffle(names)
    cases = []
    tried = 0
    for leaf, where, full in names:
        if len(cases) >= n or tried > n * 25:
            break
        tried += 1
        rowsT = tags.lookup(leaf)
        defs = [(f, l, k) for f, l, k in rowsT if l and (k or "") not in NON_DEF_KINDS
                and not (f.endswith(".rs") and k in ("c", "implementation"))]
        if not defs:
            col.count("names_without_tag_definition")
            continue
        if len(rowsT) > 40:
            col.count("names_overloaded_skipped")
            continue
        defset = {(f, l) for f, l, _ in rowsT}
        langs = [SERVER_EXT.get(os.path.splitext(f)[1]) for f, _, _ in defs]
        lang = next((x for x in langs if x), None)
        if not lang:
            col.count("names_defined_outside_server_languages")
            continue
        sites = use_sites(tree, leaf, defset, rnd, lang)
        if sites is None:
            col.count("names_too_common_skipped")
            continue
        if not sites:
            col.count("names_without_use_site")
            continue
        f, l, c = sites[0]
        cases.append({"name": leaf, "oracle_name": full, "oracle_where": where, "file": os.path.join(tree, f),
                      "rel": f, "line": l, "col": c, "lang": SERVER_EXT.get(os.path.splitext(f)[1]),
                      "tag_defs": [[a, b] for a, b, _ in defs], "tag_all": [[a, b] for a, b, _ in rowsT if b]})
    if not cases and rows:
        # the oracle's names are not code symbols here (environment variables,
        # options, QMP commands): sample the tree's own tags instead
        col.notes.append("%s: no oracle name of %s is a tagged definition with a use; tag sample used" % (tree, origin))
        c2, _o = pick_cases(key, tree, tags, n, rnd, cache_dir, col, extract_timeout, rows=[])
        return c2, "%s -> tag sample (no oracle name is a code symbol here)" % origin
    return cases, origin


# ── the headless session ────────────────────────────────────────────────────

SESSION_LUA = r'''
local P = vim.json.decode(table.concat(vim.fn.readfile(vim.env.SRCINV_IN), "\n"))
local OUT = { cases = {}, blocked = {}, notes = {} }
local function save() vim.fn.writefile({ vim.json.encode(OUT) }, vim.env.SRCINV_OUT) end
local T0 = vim.uv.now()
local function left() return P.budget_ms - (vim.uv.now() - T0) end
local ok_all, err_all = xpcall(function()
  local src = require("config.src")
  local sl = require("config.src_lsp")
  -- never build, clone, fetch, prepare or re-index here
  sl.prepare = function(p, t) table.insert(OUT.blocked, "src_prepare " .. tostring(t)) end
  sl.kernel_cdb = function(t) table.insert(OUT.blocked, "kernel_cdb " .. tostring(t)) end
  src.fetch_submodules = function(dir, paths, cb) table.insert(OUT.blocked, "fetch_submodules " .. table.concat(paths or {}, ",")); if cb then cb(false) end end
  local real_index = src._index
  src._index = function(name, dir, excl, cb)
    if src.tags_stale(dir) then table.insert(OUT.blocked, "ctags re-index " .. dir) end
    if cb then cb(dir .. "/.srctags") end
  end
  local notes = {}
  local orig_notify = vim.notify
  vim.notify = function(m, l) notes[#notes + 1] = tostring(m); if #notes > 200 then table.remove(notes, 1) end end
  -- :tjump asks which match when there are several (headless: no one to
  -- answer): :tag takes the first, the same row tjump lists first
  local real_cmd = vim.cmd
  vim.cmd = setmetatable({}, {
    __index = function(_, k) return real_cmd[k] end,
    __call = function(_, c)
      if type(c) == "string" and c:match("^tjump ") then c = c:gsub("^tjump ", "tag ") end
      return real_cmd(c)
    end,
  })
  local fz = require("config.util").fzf()
  local picks = {}
  for _, k in ipairs({ "files", "grep", "quickfix", "tags", "btags", "lsp_document_symbols", "lsp_live_workspace_symbols" }) do
    fz[k] = function(o) picks[#picks + 1] = { kind = k, cwd = o and o.cwd, prompt = o and o.prompt, search = o and o.search } end
  end
  local wrapped = {}
  local cfg = require("fzf-lua.config")
  require("fzf-lua.core").fzf_wrap = function(contents, o)
    wrapped[#wrapped + 1] = { prompt = o and o.prompt, query = o and o.query, n = type(contents) == "table" and #contents or nil }
  end
  OUT.tags_stale = src.tags_stale(P.tree)
  -- ── open + back (the version menu's Explore source) ──
  if P.do_back and P.back_file then
    local function menu()
      cfg.__resume_data = { contents = { "Browse Documentation", "Explore source" },
        opts = { prompt = P.menu_prompt, __call_opts = { query = "explo" } } }
    end
    menu()
    local n0 = #picks
    local ok_o, e_o = pcall(src.open, P.srcname, "file:///nonexistent/never-cloned", nil, nil, P.ref)
    vim.wait(5000, function() return #picks > n0 end, 50)
    OUT.open = { picker = picks[n0 + 1], blocked = vim.deepcopy(OUT.blocked), err = (not ok_o) and tostring(e_o) or nil }
    real_cmd.edit(vim.fn.fnameescape(P.back_file))
    vim.wait(500)
    local m = vim.fn.maparg("<C-g>", "n", false, true)
    OUT.cg_map = { desc = m.desc, buffer = m.buffer }
    local w0 = #wrapped
    if m.callback then m.callback() end
    vim.wait(4000, function() return #wrapped > w0 end, 50)
    OUT.back_cg = wrapped[w0 + 1] or false
    save()
    -- :q from the only source window
    real_cmd("silent! only")
    menu()
    n0 = #picks
    pcall(src.open, P.srcname, "file:///nonexistent/never-cloned", nil, nil, P.ref)
    vim.wait(5000, function() return #picks > n0 end, 50)
    real_cmd("enew")
    real_cmd.edit(vim.fn.fnameescape(P.back_file))
    vim.wait(300)
    OUT.q_wins_before = #vim.api.nvim_tabpage_list_wins(0)
    w0 = #wrapped
    OUT.back_q = "pending"
    save()
    pcall(real_cmd, "q")
    vim.wait(4000, function() return #wrapped > w0 end, 50)
    OUT.back_q = wrapped[w0 + 1] or false
    OUT.alive_after_q = true
    real_cmd("silent! only")
    save()
  end
  -- ── gd / gr per case ──
  local first = true
  for i, c in ipairs(P.cases) do
    if left() < 20000 then OUT.cut = "budget" break end
    local r = { i = i }
    OUT.cases[i] = r
    real_cmd("silent! only")
    real_cmd.edit(vim.fn.fnameescape(c.file))
    local buf = vim.api.nvim_get_current_buf()
    r.buf_name = vim.api.nvim_buf_get_name(buf)
    local okc = pcall(vim.api.nvim_win_set_cursor, 0, { c.line, c.col })
    r.cword = vim.fn.expand("<cword>")
    local gdm = vim.fn.maparg("gd", "n", false, true)
    local grm = vim.fn.maparg("gr", "n", false, true)
    r.gd_map, r.gr_map = gdm.desc, grm.desc
    r.ro = vim.bo[buf].readonly
    r.mod = vim.bo[buf].modifiable
    local wait = first and P.lsp_wait_ms or P.lsp_next_ms
    vim.wait(math.min(wait, left() - 15000), function() return sl.ready_client(buf, "textDocument/definition") ~= nil end, 200)
    local client = sl.ready_client(buf, "textDocument/definition")
    r.client = client and client.name or false
    local names = {}
    for _, cl in ipairs(vim.lsp.get_clients({ bufnr = buf })) do names[#names + 1] = cl.name end
    r.clients = names
    if client then
      first = false
      -- warm the file (clangd's preamble), bounded
      client:request_sync("textDocument/documentSymbol", { textDocument = { uri = vim.uri_from_bufnr(buf) } },
        math.max(1000, math.min(P.warm_ms, left() - 15000)), buf)
      local pp = vim.lsp.util.make_position_params(0, client.offset_encoding)
      local d = client:request_sync("textDocument/definition", pp, math.max(1000, math.min(30000, left() - 15000)), buf)
      local locs = (d and d.result) or {}
      if locs.uri or locs.targetUri then locs = { locs } end
      r.lsp_defs = {}
      for _, x in ipairs(locs) do
        local uri = x.uri or x.targetUri
        local rg = x.range or x.targetSelectionRange or x.targetRange
        if uri and rg then r.lsp_defs[#r.lsp_defs + 1] = { vim.uri_to_fname(uri), rg.start.line + 1 } end
      end
      r.lsp_err = d and d.err and tostring(d.err.message) or nil
    end
    -- gd: the buffer's own mapping
    vim.b[buf].src_gd_via = nil
    local nb = #notes
    if gdm.callback then
      gdm.callback()
      vim.wait(sl.GD_TIMEOUT + 8000, function()
        return vim.api.nvim_get_current_buf() ~= buf or vim.b[buf].src_gd_via ~= nil or vim.b.src_gd_via ~= nil
      end, 50)
      vim.wait(300)
    end
    r.via = vim.b.src_gd_via or vim.b[buf].src_gd_via
    r.land_file = vim.api.nvim_buf_get_name(0)
    r.land_line = vim.api.nvim_win_get_cursor(0)[1]
    r.land_text = vim.api.nvim_get_current_line():sub(1, 200)
    r.tagstack = #vim.fn.gettagstack().items
    r.gd_notes = { unpack(notes, nb + 1) }
    -- gr: back on the use, the buffer's own mapping without its picker
    real_cmd("silent! only")
    vim.api.nvim_set_current_buf(buf)
    pcall(vim.api.nvim_win_set_cursor, 0, { c.line, c.col })
    vim.b[buf].src_gr_via = nil
    vim.fn.setqflist({}, "r")
    sl.references({ no_ui = true })
    vim.wait(math.max(1000, math.min(P.refs_ms, left() - 10000)), function() return vim.b[buf].src_gr_via ~= nil end, 100)
    r.gr_via = vim.b[buf].src_gr_via
    local qf = vim.fn.getqflist()
    r.refs_n = #qf
    r.refs_has_use = false
    for _, it in ipairs(qf) do
      local fn = it.bufnr > 0 and vim.api.nvim_buf_get_name(it.bufnr) or it.filename
      if fn == c.file and it.lnum == c.line then r.refs_has_use = true break end
    end
    r.ms = vim.uv.now() - T0
    save()
  end
  -- ── isolation: src buffers carry only src-* clients; a file outside does not ──
  local leak = {}
  for _, b in ipairs(vim.api.nvim_list_bufs()) do
    if vim.api.nvim_buf_is_loaded(b) and sl.in_tree(b) then
      for _, cl in ipairs(vim.lsp.get_clients({ bufnr = b })) do
        if cl.name:sub(1, 4) ~= "src-" then leak[#leak + 1] = cl.name .. " on " .. vim.api.nvim_buf_get_name(b) end
      end
    end
  end
  OUT.owner_clients_in_tree = leak
  for _, cl in ipairs(sl.clients()) do cl:stop(true) end
  vim.wait(5000, function() return #sl.clients() == 0 end, 100)
  if P.outside_file then
    real_cmd("silent! only")
    real_cmd.edit(vim.fn.fnameescape(P.outside_file))
    local ob = vim.api.nvim_get_current_buf()
    vim.wait(2500)
    local cs = {}
    for _, cl in ipairs(vim.lsp.get_clients({ bufnr = ob })) do cs[#cs + 1] = cl.name end
    OUT.outside = { clients = cs, gd = (vim.fn.maparg("gd", "n", false, true) or {}).desc,
      modifiable = vim.bo[ob].modifiable, in_tree = sl.in_tree(ob), tags = vim.bo[ob].tags }
  end
  for _, cl in ipairs(vim.lsp.get_clients()) do cl:stop(true) end
  vim.wait(3000, function() return #vim.lsp.get_clients() == 0 end, 100)
  OUT.notes = notes
end, debug.traceback)
if not ok_all then OUT.error = tostring(err_all) end
OUT.done = true
save()
vim.cmd("qa!")
'''


def run_session(key, srcname, ver, tree, cases, args, work, do_back, timeout):
    """One headless nvim for the tree; returns the session record."""
    lang = None
    for c in cases:
        lang = lang or c["lang"]
    ext = {"c": ".c", "rust": ".rs", "python": ".py"}.get(lang or "c", ".c")
    outside_dir = os.path.join(work, "outside")
    os.makedirs(outside_dir, exist_ok=True)
    outside = os.path.join(outside_dir, "scratch" + ext)
    with open(outside, "w") as fh:
        fh.write({"c": "int main(void) { return 0; }\n", "rust": "fn main() {}\n", "python": "print(1)\n"}.get(lang or "c"))
    back_file = cases[0]["file"] if cases else None
    if not back_file:
        r = subprocess.run(["git", "-C", tree, "ls-files"], capture_output=True, text=True, timeout=120)
        fs = [f for f in r.stdout.splitlines() if os.path.splitext(f)[1] in SERVER_EXT]
        back_file = os.path.join(tree, sorted(fs, key=lambda f: (f.count("/"), f))[0]) if fs else None
    verlabel = ver or srcname
    P = {"tree": tree, "srcname": srcname, "ref": ver, "cases": cases, "do_back": do_back and bool(back_file),
         "back_file": back_file, "menu_prompt": "%s> " % verlabel,
         "lsp_wait_ms": args.lsp_wait * 1000, "lsp_next_ms": 20000, "warm_ms": args.warm * 1000,
         "refs_ms": 60000, "budget_ms": max(45, timeout - 90) * 1000, "outside_file": outside}
    tag = K.slug(srcname)
    fin, fout, fl = (os.path.join(work, "%s.%s" % (tag, x)) for x in ("in.json", "out.json", "lua"))
    with open(fin, "w") as fh:
        json.dump(P, fh)
    with open(fl, "w") as fh:
        fh.write(SESSION_LUA)
    if os.path.exists(fout):
        os.unlink(fout)
    env = {"SRCINV_IN": fin, "SRCINV_OUT": fout, "NVIM_APPNAME": os.environ.get("NVIM_APPNAME", "nvim")}
    with LSP_SEM, K.ls_lock():
        K.wait_mem(3072, "nvim for " + srcname)
        rc, tail = DV.run(K.LAUNCH + ["nvim", "--headless", "-c", "luafile " + fl], "nv-" + tag, timeout,
                          os.path.join(work, tag + ".log"), env=env, cwd=CONFIG)
    try:
        rec = json.load(open(fout))
    except (OSError, ValueError):
        rec = {"error": "no session output (rc %s): %s" % (rc, tail[-600:])}
    rec["rc"] = rc
    return rec


def same_loc(a_file, a_line, locs, tree, slack=0):
    for f, l in locs:
        f = f if os.path.isabs(f) else os.path.join(tree, f)
        if os.path.normpath(f) == os.path.normpath(a_file) and l is not None and abs(int(l) - int(a_line)) <= slack:
            return True
    return False


def judge(srcname, tree, rec, cases, col, do_back):
    sid = srcname
    if rec.get("error"):
        col.fail("src.session.%s" % sid, "headless session failed: %s" % rec["error"][:1500], "test")
    for b in rec.get("blocked") or []:
        if b.startswith("ctags re-index"):
            col.fail("src.tags-stale.%s" % sid, "%s: the tag file was made by another ctags language list "
                     "(src.tags_stale): Explore source re-indexes the tree on open" % tree, "build")
        else:
            col.fail("src.would-build.%s" % sid, "opening the tree would start: %s" % b, "viewer")
    # open + back
    if do_back:
        op = rec.get("open") or {}
        pk = op.get("picker") or {}
        if op.get("err"):
            col.fail("src.open-error.%s" % sid, "src.open(%r) raised: %s" % (srcname, op["err"][:600]), "viewer")
        if pk.get("kind") == "files" and os.path.normpath(pk.get("cwd") or "") == os.path.normpath(tree):
            col.ok()
        else:
            col.fail("src.open.%s" % sid, "src.open(%r) did not open the files picker at the tree: %s" % (srcname, pk), "viewer")
        cg = rec.get("back_cg")
        want_prompt = "%s> " % (srcname.split("/", 1)[1] if "/" in srcname else srcname)
        desc = (rec.get("cg_map") or {}).get("desc")
        if cg and cg.get("prompt") and cg.get("query") == "explo":
            col.ok()
        elif "back_cg" in rec:
            col.fail("src.back.ctrl-g.%s" % sid, "<C-g> in a source buffer (map: %r) did not reopen the menu with its "
                     "query: %s" % (desc, cg), "viewer")
        bq = rec.get("back_q")
        if bq == "pending":
            col.fail("src.back.q.%s" % sid, ":q in the only source window quit Neovim instead of going back", "viewer")
        elif bq and bq.get("query") == "explo":
            col.ok()
        elif "back_q" in rec:
            col.fail("src.back.q.%s" % sid, ":q in the source window did not reopen the menu: %s" % (bq,), "viewer")
    # gd / gr
    out = rec.get("cases") or []
    for c, r in zip(cases, out):
        if not r:
            continue
        cid = "%s:%s" % (sid, c["name"])
        if r.get("cword") != c["name"]:
            col.fail("src.case.%s" % cid, "cursor at %s:%d:%d is on %r, not %r" % (c["rel"], c["line"], c["col"],
                                                                                 r.get("cword"), c["name"]), "test")
            continue
        if not (r.get("gd_map") or "").startswith("src:"):
            col.fail("src.gd-map.%s" % sid, "gd in %s is %r, not the src: mapping" % (c["rel"], r.get("gd_map")), "viewer")
            continue
        if r.get("ro") is not True or r.get("mod") is not False:
            col.fail("src.readonly.%s" % sid, "%s is not read-only in a source tree (ro=%s modifiable=%s)" % (
                c["rel"], r.get("ro"), r.get("mod")), "viewer")
        via = r.get("via")
        col.count("gd_via_%s" % (via or "none"))
        if r.get("client"):
            col.count("lsp_ready")
        lsp_defs = r.get("lsp_defs") or []
        lf, ll, lt = r.get("land_file"), r.get("land_line"), r.get("land_text") or ""
        shows = re.search(r"\b%s\b" % re.escape(c["name"]), lt) is not None
        moved = not (os.path.normpath(lf or "") == os.path.normpath(c["file"]) and ll == c["line"])
        at_tag = same_loc(lf, ll, c["tag_defs"], tree)
        at_any_tag = same_loc(lf, ll, c["tag_all"], tree)
        at_lsp = same_loc(lf, ll, lsp_defs, tree)
        ev = "gd on %s at %s:%d (via %s, client %s) landed %s:%s %r; tags: %s; server: %s" % (
            c["name"], c["rel"], c["line"], via, r.get("client"), os.path.relpath(lf, tree) if lf and lf.startswith(tree)
            else lf, ll, lt[:120], ["%s:%s" % (a, b) for a, b in c["tag_defs"][:4]],
            ["%s:%s" % (os.path.relpath(a, tree) if a.startswith(tree) else a, b) for a, b in lsp_defs[:4]])
        if via in ("lsp", "lsp+tags", "tags") and moved and (shows or at_tag) and (at_tag or at_lsp):
            col.ok()
            if lsp_defs and not at_lsp:
                col.count("gd_followed_past_server_answer")
            if re.search(r"\)\s*;\s*$", lt) and any(not a.endswith((".h", ".hh", ".hpp")) for a, _ in c["tag_defs"]):
                col.count("gd_landed_on_prototype")
                col.notes.append("gd %s landed on a prototype %s:%s although the tag file has definitions %s" % (
                    c["name"], os.path.relpath(lf, tree) if lf and lf.startswith(tree) else lf, ll, c["tag_defs"][:3]))
            if c.get("oracle_where") and re.match(r"^[^:]+:\d+$", c["oracle_where"]):
                wf, wl = c["oracle_where"].rsplit(":", 1)
                col.count("oracle_where_match" if same_loc(lf, wl, [(wf, int(wl))], tree, slack=3) else "oracle_where_other")
        elif via in ("lsp", "lsp+tags") and moved and shows and not c["tag_all"]:
            col.ok()
        elif via in ("lsp", "lsp+tags") and not moved and same_loc(c["file"], c["line"], lsp_defs, tree):
            # the server says the word under the cursor is declared right there
            # (a local / parameter of the same name as the sampled symbol): a
            # different symbol, not a gd failure
            col.count("use_site_declares_another_symbol")
        elif not via:
            col.fail("src.gd.%s" % cid, "gd did nothing (no via recorded). " + ev + "; notes %s" % r.get("gd_notes"), "viewer")
        elif at_any_tag:
            col.fail("src.gd-not-definition.%s" % cid, "gd landed on a tag that is not a definition (an impl block, a "
                     "prototype, an extern): " + ev, "viewer")
        elif via == "ripgrep":
            col.fail("src.gd.%s" % cid, "gd fell back to the ripgrep picker although the tag file has %d rows for the "
                     "name. %s; notes %s" % (len(c["tag_all"]), ev, r.get("gd_notes")), "viewer")
        else:
            col.fail("src.gd.%s" % cid, "gd landed off every definition the server and the tag file name. " + ev, "viewer")
        if r.get("tagstack", 0) < 1 and moved:
            col.fail("src.gd-tagstack.%s" % cid, "gd left no tag-stack entry (<C-t> cannot return)", "viewer")
        # gr
        if r.get("gr_via") is None:
            col.fail("src.gr.%s" % cid, "gr (src_lsp.references) gave no answer in time", "viewer")
        elif r.get("refs_has_use"):
            col.ok()
            col.count("gr_via_%s" % r["gr_via"])
        else:
            col.fail("src.gr.%s" % cid, "gr on %s (via %s, %d rows) does not list the use it started from (%s:%d)" % (
                c["name"], r["gr_via"], r.get("refs_n", 0), c["rel"], c["line"]), "viewer")
        if r.get("clients") and any(not x.startswith("src-") for x in r["clients"]):
            col.fail("src.leak.%s" % sid, "owner LSP clients attached inside the tree: %s" % r["clients"], "viewer")
    if len(out) < len(cases):
        col.count("cases_not_run_budget", len(cases) - len(out))
    leak = rec.get("owner_clients_in_tree")
    if leak:
        col.fail("src.leak.%s" % sid, "owner LSP clients attached inside the tree: %s" % leak[:5], "viewer")
    elif leak is not None:
        col.ok()
    o = rec.get("outside")
    if o is not None:
        bad = [x for x in o.get("clients") or [] if x.startswith("src-")]
        if bad or o.get("in_tree") or (o.get("gd") or "").startswith("src:") or not o.get("modifiable"):
            col.fail("src.isolation.%s" % sid, "a file outside the docs tree got src behaviour: %s" % o, "viewer")
        else:
            col.ok()
    return len(out) >= len(cases) and not rec.get("cut")


# ── one entry ───────────────────────────────────────────────────────────────

def check_entry(key, args, col, deadline):
    if key in NO_TREE:
        col.na(NO_TREE[key])
        return True, None
    trees = trees_for(key)
    if not trees:
        col.na("not on disk: no source tree under %s for %s" % (SRC, ", ".join(SRC_NAMES.get(key, [key]))))
        return True, None
    rnd = random.Random("%s:%s" % (args.seed, key))
    work = os.path.join(args.out, ".work", K.slug(key))
    os.makedirs(work, exist_ok=True)
    detail = {"trees": []}
    complete = True
    # newest listed version first: the one a reader most likely opens
    def order(t):
        name = t[0].split("/")[0]
        lv = listed_versions(name)
        return (0 if t[1] in lv else 1, lv.index(t[1]) if t[1] in lv else 0)
    trees.sort(key=order)
    for i, (srcname, ver, tree) in enumerate(trees):
        tdet = {"tree": tree, "version": ver}
        detail["trees"].append(tdet)
        check_tag(srcname, ver, tree, col, args.plant)
        check_prepare(srcname, tree, col)
        tf = os.path.join(tree, ".srctags")
        if not os.path.isfile(tf) or os.path.getsize(tf) < 100:
            col.fail("src.tags.%s" % srcname, "%s: no tag file (.srctags)" % tree, "build")
            continue
        col.ok()
        if args.names <= 0:
            col.count("trees_tag_checks_only")
            continue
        if i >= args.max_trees:
            col.count("trees_tag_checks_only")
            continue
        remaining = deadline - time.time()
        if remaining < 90:
            complete = False
            col.count("trees_not_run_timeout")
            continue
        tags = Tags(tf)
        try:
            cases, origin = pick_cases(key, tree, tags, args.names, rnd, work, col, min(300, remaining / 3))
        finally:
            tags.close()
        tdet["names_from"] = origin
        tdet["cases"] = [{k: c[k] for k in ("name", "rel", "line", "col")} for c in cases]
        if not cases:
            col.fail("src.names.%s" % srcname, "no usable name (oracle: %s) has both a tag definition and a use in %s; "
                     "counts %s" % (origin, tree, col.counts), "test")
        # the newest listed tree first and with most of the time; the rest share what is left
        n_left = max(1, min(len(trees), args.max_trees) - i)
        per_tree = (deadline - time.time() - 30) * (0.6 if n_left > 1 else 1.0)
        rec = run_session(key, srcname, ver, tree, cases, args, work, True, int(max(90, per_tree)))
        tdet["session"] = {k: rec.get(k) for k in ("rc", "error", "cut", "blocked", "tags_stale", "open", "cg_map",
                                                    "back_cg", "back_q", "outside", "owner_clients_in_tree")}
        tdet["results"] = rec.get("cases")
        if not judge(srcname, tree, rec, cases, col, True):
            complete = False
    return complete, detail


def main(argv=None):
    ap = K.base_args("The :Docs src invariants per entry", jobs=2, timeout=1500)
    ap.add_argument("--names", type=int, default=6, help="oracle names per tree (gd + gr each)")
    ap.add_argument("--max-trees", type=int, default=3, help="trees per entry that get a session (the rest: tag checks)")
    ap.add_argument("--lsp-wait", type=int, default=180, help="seconds to wait for the first server answer")
    ap.add_argument("--warm", type=int, default=60, help="seconds to let the server build a file's preamble")
    ap.add_argument("--plant", choices=["tag"], help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    K.setup_token("srcinv")
    os.makedirs(args.out, exist_ok=True)
    return K.run_entries(args, TOOL, "Src", check_entry)


if __name__ == "__main__":
    sys.exit(main())
