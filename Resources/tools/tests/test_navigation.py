"""Navigation in the :Docs viewer, driven through real terminals (tmux + nvim).

For EVERY root entry of :Docs (enumerated by `docs_dump.lua roots`, the menu
M.open lists), in a fresh nvim per entry:

  descend     open the entry from :Docs and Enter the first row at each level
              until a page opens (a version picker takes the newest version
              whose docs are on disk, so browsing never fetches a release);
  page        the page is a docs viewer buffer with text, and no error;
  anchor      gd on an in-page #anchor link lands on the heading it names,
              <C-o> returns to the link;
  xlink       gd on a cross-page link opens the other page; <C-o> walks back
              to the first page, <C-i> forward again; ctrl-g from the linked page
              reopens the picker the first page came from;
  back        ctrl-g (BACK) on the page reopens the picker that produced it;
              with a query typed and the cursor moved there first, it brings
              back the same query and cursor row (back-resume);
  back-up-walk ctrl-g inside that picker walks up one level at a time, all
              the way to the root (:Docs) menu;
  root        <leader>R on a page opens the root menu;
  D-unmapped  D is no longer a docs key: no buffer-local D on pages or in
              source buffers;
  grep/file/symbol
              :DocsGrep / :DocsFile / :DocsSymbol from the page: Enter opens the
              hit, D returns to the search picker with the query intact.

For every versioned entry whose version menu has "Explore source", the newest
version whose source tree is ALREADY on disk is explored (a tree not on disk is
never cloned: the entry is listed as not-tested-not-on-disk):

  src-tag     the checkout is at that tag (git describe / tag --points-at /
              the clone's single-branch refspec);
  src-files   the source picker lists the tree;
  src-open    a file opens from it;
  src-gd      gd on a call of a function defined in that file resolves (LSP,
              ctags or the ripgrep picker, whichever is active);
  src-back    ctrl-g in the source buffer returns to the doc / picker it came from;
  src-q       :q in the source window restores the doc;
  and the same from a doc page with gs (the doc's own source button).

Soak (DOCS_SOAK=1): 300 search -> Enter -> navigate -> D cycles in ONE nvim,
sampling buffers, channels (jobs), active timers, uv handles and autocmds every
25 cycles; growth must stay within a small bound and Enter must still open a
page at the end.

Gates: DOCS_TMUX_TESTS=1 for the navigation class, DOCS_SOAK=1 for the soak.
DOCS_NAV_ONLY=key1,key2 limits the entries; DOCS_NAV_JOBS (default 3) is the
number of nvim instances at once. The full per-entry record (status and the
captured pane lines for every check) is written as JSON to DOCS_NAV_REPORT
(default: <tmp>/docs_navigation_report.json).

Run:  DOCS_TMUX_TESTS=1 python3 -m unittest Resources/tools/tests/test_navigation.py -v
"""
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import threading
import time
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
DATA = os.path.expanduser("~/.local/share/nvim/docs")
SRC = os.path.expanduser("~/.local/share/nvim/src")
REPORT = os.environ.get("DOCS_NAV_REPORT") or os.path.join(tempfile.gettempdir(), "docs_navigation_report.json")
JOBS = max(1, min(3, int(os.environ.get("DOCS_NAV_JOBS", "3"))))
# The back key (the owner's choice: ctrl-g everywhere; D is no longer a docs key)
BACK = os.environ.get("DOCS_NAV_BACK", "C-g")
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# root rows that are actions, not documentation: never run by the walk
NOT_RUN = {
    "update": "Update all cached docs refetches every set (network); not run",
}
# rows below a root that are not the documentation path; the first OTHER row is taken
SKIP_ROW = re.compile(r"^(Explore source|Search this version|Search |Update|List all|Raw |Source API|Devicetree)")

HELPER = textwrap.dedent(r'''
_NAV = _NAV or { log = {} }
local J = vim.json.encode
if not _NAV.wrapped then
  _NAV.wrapped = true
  local orig = vim.notify
  vim.notify = function(m, l, o)
    table.insert(_NAV.log, tostring(m))
    if #_NAV.log > 200 then table.remove(_NAV.log, 1) end
    return orig(m, l, o)
  end
end
function _NAV.state()
  local b = vim.api.nvim_get_current_buf()
  local w = vim.api.nvim_get_current_win()
  local c = vim.api.nvim_win_get_cursor(w)
  return J({ ft = vim.bo[b].filetype, buf = b, win = w, name = vim.api.nvim_buf_get_name(b),
    src = vim.b[b].docs_src or "", dir = vim.b[b].docs_dir or "", line = c[1], col = c[2],
    mode = vim.api.nvim_get_mode().mode, n = vim.api.nvim_buf_line_count(b),
    first = vim.api.nvim_buf_get_lines(b, 0, 1, false)[1] or "",
    cur = vim.api.nvim_get_current_line(), wins = #vim.api.nvim_tabpage_list_wins(0),
    cwd = vim.fn.getcwd(), modified = vim.bo[b].modified })
end
function _NAV.links()
  local d = require("config.docs")
  local b = vim.api.nvim_get_current_buf()
  local out = {}
  for l, spans in pairs(d._links[b] or {}) do
    for _, s in ipairs(spans) do out[#out + 1] = { l, s[1], s[2], s[3] } end
  end
  table.sort(out, function(a, x) return a[1] < x[1] or (a[1] == x[1] and a[2] < x[2]) end)
  return J(out)
end
function _NAV.anchor_line(frag)
  local d = require("config.docs")
  local b = vim.api.nvim_get_current_buf()
  local ok, l = pcall(d._anchor_line, vim.b[b].docs_src, frag, vim.api.nvim_buf_get_lines(b, 0, -1, false))
  return J(ok and l or vim.NIL)
end
function _NAV.setcur(l, c)
  pcall(vim.api.nvim_win_set_cursor, 0, { l, c })
  return "1"
end
function _NAV.getline(l)
  return J(vim.api.nvim_buf_get_lines(0, l - 1, l, false)[1] or "")
end
function _NAV.res()
  local timers, handles, procs = 0, 0, 0
  vim.uv.walk(function(h)
    handles = handles + 1
    local t = h:get_type()
    if t == "timer" and h:is_active() then timers = timers + 1 end
    if t == "process" then procs = procs + 1 end
  end)
  local listed = 0
  for _, b in ipairs(vim.api.nvim_list_bufs()) do
    if vim.api.nvim_buf_is_loaded(b) then listed = listed + 1 end
  end
  return J({ bufs = #vim.api.nvim_list_bufs(), loaded = listed, chans = #vim.api.nvim_list_chans(),
    timers = timers, handles = handles, procs = procs, autocmds = #vim.api.nvim_get_autocmds({}),
    wins = #vim.api.nvim_list_wins(), links = vim.tbl_count(require("config.docs")._links),
    augroups = #vim.split(vim.fn.execute("augroup"), "%s+", { trimempty = true }),
    mem_kb = math.floor(collectgarbage("count")) })
end
function _NAV.maparg(k)
  local m = vim.fn.maparg(k, "n", false, true)
  return J({ buffer = m.buffer or 0, desc = m.desc or "", rhs = m.rhs or "" })
end
function _NAV.notes(n)
  local out = {}
  for i = math.max(1, #_NAV.log - (n or 5) + 1), #_NAV.log do out[#out + 1] = _NAV.log[i] end
  return J(out)
end
function _NAV.wins()
  local out = {}
  for _, w in ipairs(vim.api.nvim_list_wins()) do
    local b = vim.api.nvim_win_get_buf(w)
    out[#out + 1] = { w, vim.api.nvim_buf_get_name(b), vim.bo[b].filetype, vim.w[w].docs_viewer or false }
  end
  return J({ cur = vim.api.nvim_get_current_win(), wins = out })
end
function _NAV.clients()
  local out = {}
  for _, c in ipairs(vim.lsp.get_clients({ bufnr = 0 })) do out[#out + 1] = c.name end
  return J(out)
end
return "ok"
''')


def strip(s):
    return ANSI.sub("", s)


class Pane:
    """A fresh nvim in a tmux pane, with a server socket for state checks."""
    _n = 0
    _lock = threading.Lock()

    def __init__(self, tag, tmp):
        with Pane._lock:
            Pane._n += 1
            n = Pane._n
        self.name = "navtest-%d-%d-%s" % (os.getpid(), n, re.sub(r"\W", "", tag)[:16])
        self.sock = os.path.join(tmp, self.name + ".sock")
        self.helper = os.path.join(tmp, "nav_helper.lua")
        if not os.path.exists(self.helper):
            with open(self.helper, "w") as fh:
                fh.write(HELPER)
        if os.path.exists(self.sock):
            os.unlink(self.sock)
        # no DISPLAY / browser: a PDF or web row must not pop a window on the desktop
        cmd = "env -u DISPLAY -u WAYLAND_DISPLAY BROWSER=true nvim --listen %s" % self.sock
        subprocess.run(["tmux", "new-session", "-d", "-s", self.name, "-x", "220", "-y", "55",
                        "-c", os.path.expanduser("~"), cmd], check=True)
        t0 = time.monotonic()
        while not os.path.exists(self.sock) and time.monotonic() - t0 < 15:
            time.sleep(0.05)
        time.sleep(0.8)
        r = self.expr("luaeval('dofile(\"%s\")')" % self.helper)
        if r != "ok":
            time.sleep(1.5)
            self.expr("luaeval('dofile(\"%s\")')" % self.helper)

    def close(self):
        subprocess.run(["tmux", "kill-session", "-t", self.name], capture_output=True)
        try:
            os.unlink(self.sock)
        except OSError:
            pass

    def alive(self):
        return subprocess.run(["tmux", "has-session", "-t", self.name], capture_output=True).returncode == 0 \
            and os.path.exists(self.sock)

    # ── input ──
    def keys(self, *k, literal=False):
        args = ["tmux", "send-keys", "-t", self.name]
        if literal:
            args.append("-l")
        subprocess.run(args + ["--"] + list(k), capture_output=True)

    def type(self, text):
        self.keys(text, literal=True)

    def cmd(self, c):
        self.keys("Escape")
        time.sleep(0.1)
        self.type(":" + c)
        self.keys("Enter")

    # ── output ──
    def screen(self, esc=False):
        a = ["tmux", "capture-pane", "-p", "-t", self.name]
        if esc:
            a.insert(2, "-e")
        return subprocess.run(a, capture_output=True, text=True).stdout

    def expr(self, e, timeout=10):
        try:
            r = subprocess.run(["nvim", "--server", self.sock, "--remote-expr", e],
                               capture_output=True, text=True, timeout=timeout)
            return r.stdout.strip()
        except subprocess.TimeoutExpired:
            return ""

    def lua(self, call):
        out = self.expr("luaeval('%s')" % call.replace("'", "''"))
        try:
            return json.loads(out)
        except ValueError:
            return None

    def state(self):
        return self.lua("_NAV.state()") or {}

    def notes(self, n=5):
        return self.lua("_NAV.notes(%d)" % n) or []

    # ── the picker on screen ──
    def picker(self):
        """{prompt, query, count, total, rows, cursor(index), cursor_text} or None."""
        raw = self.screen(esc=True)
        prompt = query = None
        count = total = None
        rows, cur = [], None
        for ln in raw.splitlines():
            s = strip(ln)
            parts = s.split("│")
            if len(parts) < 3:
                continue
            seg = parts[1]
            if prompt is None:
                m = re.match(r"^(.*?>)\s?(.*?)\s*(?:[⠀-⣿]\s+)?(\d+)/(\d+)(?:\s*\((\d+)\))?\s*$", seg)
                if m:
                    prompt, query = m.group(1).strip(), m.group(2).strip()
                    count, total = int(m.group(3)), int(m.group(4))
                    continue
                # a prompt without ">" (fzf-lua files shows its cwd): prompt+query as one
                m = re.match(r"^(\S+?)\s+(?:[⠀-⣿]\s+)?(\d+)/(\d+)(?:\s*\((\d+)\))?\s*$", seg)
                if m and "▌" not in seg:
                    prompt, query = m.group(1), None
                    count, total = int(m.group(2)), int(m.group(3))
                    continue
                m = re.match(r"^(\S.*?>)\s?(.*?)\s*$", seg)
                if m and "▌" not in seg:
                    prompt, query = m.group(1).strip(), m.group(2).strip()
                    continue
            if prompt is not None and seg.startswith("▌"):
                text = seg[1:].strip().rstrip("·").strip()
                i = ln.find("▌")
                pre = ln[ln.rfind("│", 0, i):i]
                if "48;5;" in pre or "48;2;" in pre:
                    cur = len(rows)
                rows.append(text)
        if prompt is None:
            return None
        return {"prompt": prompt, "query": query, "count": count, "total": total, "rows": rows,
                "cursor": cur, "cursor_text": rows[cur] if cur is not None and cur < len(rows) else None}

    # ── waiting ──
    def wait(self, pred, timeout, step=0.1):
        t0 = time.monotonic()
        last = None
        while time.monotonic() - t0 < timeout:
            last = pred()
            if last:
                return last
            time.sleep(step)
        return None

    def wait_picker(self, timeout=15, not_buf=None, prompt_has=None, settle=0.35, not_prompt=None):
        def p():
            st = self.state()
            if st.get("ft") != "fzf" or (not_buf is not None and st.get("buf") == not_buf):
                return None
            pk = self.picker()
            if not pk or pk["count"] is None:
                return None
            if prompt_has and prompt_has not in pk["prompt"]:
                return None
            if not_prompt and pk["prompt"] == not_prompt:
                return None
            pk["buf"] = st.get("buf")
            return pk
        r = self.wait(p, timeout)
        if r and settle:
            time.sleep(settle)
            r2 = p()
            if r2:
                r = r2
        return r

    def wait_page(self, timeout=30, not_buf=None, not_src=None):
        def p():
            st = self.state()
            if st.get("ft") == "fzf":
                return None
            if not (st.get("name", "").startswith("docs://") or st.get("dir")):
                return None
            if not_buf is not None and st.get("buf") == not_buf and (not_src is None or st.get("src") == not_src):
                return None
            if st.get("n", 0) < 2 and not st.get("first"):
                return None
            return st
        return self.wait(p, timeout)

    def wait_settle(self, timeout, old_picker_buf=None, old_page_buf=None, old_prompt=None, inputs=False):
        """After an Enter: a NEW picker or a NEW page, whichever comes first.
        A picker is new when its terminal buffer or its prompt differs (fzf-lua
        may reuse its buffer for a picker opened from an action)."""
        def p():
            st = self.state()
            if inputs and st.get("mode", "").startswith("c") and st.get("ft") != "fzf":
                return ("input", {"screen": self.evidence(3)[-1:]})
            if st.get("ft") == "fzf":
                pk = self.picker()
                if st.get("buf") == old_picker_buf and (old_prompt is None or not pk or pk["prompt"] == old_prompt
                                                        or pk["query"]):
                    return None
                if pk and pk["count"] is not None:
                    pk["buf"] = st.get("buf")
                    return ("picker", pk)
                return None
            if (st.get("name", "").startswith("docs://") or st.get("dir")) and st.get("buf") != old_page_buf \
                    and (st.get("n", 0) > 1 or st.get("first")):
                return ("page", st)
            return None
        r = self.wait(p, timeout)
        if r and r[0] == "picker":
            time.sleep(0.35)
            r2 = p()
            if r2:
                r = r2
        return r

    def wait_rows(self, q, timeout=20, need_rows=True):
        """After typing `q`: the picker once its rows have settled (two equal reads)."""
        t0 = time.monotonic()
        prev = None
        time.sleep(0.4)
        while time.monotonic() - t0 < timeout:
            pk = self.picker()
            if pk and pk["query"] == q and (not need_rows or ((pk["count"] or 0) > 0 and pk["cursor_text"])):
                key = (pk["count"], pk["cursor_text"], tuple(pk["rows"][:5]))
                if key == prev:
                    return pk
                prev = key
            else:
                prev = None
            time.sleep(0.3)
        return None

    def select_index(self, i):
        for _ in range(i):
            self.keys("Down")
        if i:
            time.sleep(0.25)

    def evidence(self, n=12):
        """The pane's non-empty lines (picker box or page top), trimmed."""
        out = []
        for ln in self.screen().splitlines():
            t = ln.rstrip()
            if t and t.strip("~ ") and not re.match(r"^~\s*$", t):
                out.append(t[:200])
            if len(out) >= n:
                break
        return out


# ── the root entries ──────────────────────────────────────────────────────

def root_entries(tmp):
    out = os.path.join(tmp, "roots.json")
    subprocess.run(["nvim", "--headless", "-l", os.path.join(CONFIG, "Resources/tools/docs_dump.lua"), "roots", out],
                   cwd=CONFIG, capture_output=True, timeout=600)
    with open(out) as fh:
        d = json.load(fh)
    res = []
    for r in d["roots"]:
        n = r["name"]
        m = re.match(r"^(.*?)\s+\x1b\[90m(\S+?)(?:\x1b\[0m)?(?:\s|$)", n)
        if m:
            res.append({"label": m.group(1).strip(), "key": m.group(2).replace("\x1b[0m", ""),
                        "dump_key": r.get("key")})
        else:
            res.append({"label": strip(n).strip(), "key": strip(n).strip(), "dump_key": r.get("key")})
    return res


def _disk_versions():
    """Basenames of every per-version docs directory on disk (docs/<set>/<ver>)."""
    names = set()
    for root in (DATA,):
        if not os.path.isdir(root):
            continue
        for a in os.listdir(root):
            p = os.path.join(root, a)
            if os.path.isdir(p):
                for b in os.listdir(p):
                    if os.path.isdir(os.path.join(p, b)):
                        names.add(b)
    return names


VERSION_RE = re.compile(r"^\s*[\w\-]*?v?\d+[.\-_]\d[\w.\-+]*")


def is_version_picker(pk):
    rows = [r for r in pk["rows"] if r]
    if not rows:
        return False
    n = sum(1 for r in rows[:30] if VERSION_RE.match(r))
    return n * 10 >= min(len(rows), 30) * 7 or "version" in pk["prompt"].lower()


def version_on_disk(label, disk):
    first = label.split()[0] if label.split() else label
    cands = {first, first.lstrip("v"), "v" + first.lstrip("v")}
    return bool(cands & disk)


def src_tree_for(label, names):
    """An on-disk source tree (a git checkout under SRC/<name>/<x>) for this version label."""
    first = (label.split() or [label])[0]
    for name in names:
        base = os.path.join(SRC, name)
        if not os.path.isdir(base):
            continue
        for x in os.listdir(base):
            if x.endswith(".tmp"):
                continue
            d = os.path.join(base, x)
            if not os.path.isdir(os.path.join(d, ".git")):
                continue
            if x in (first, first.lstrip("v"), "v" + first.lstrip("v")) or x.endswith("-" + first.lstrip("v")):
                return d
    return None


def src_names():
    return sorted(os.listdir(SRC)) if os.path.isdir(SRC) else []


# ── one entry ─────────────────────────────────────────────────────────────

class Rec:
    def __init__(self, entry):
        self.d = {"key": entry["key"], "label": entry["label"], "checks": {}, "levels": [], "notes": []}

    def ok(self, check, evidence, status="pass"):
        self.d["checks"][check] = {"status": status, "evidence": evidence}

    def fail(self, check, evidence):
        self.ok(check, evidence, "fail")

    def na(self, check, why):
        self.ok(check, why, "n/a")


def open_root(p, rec):
    p.cmd("Docs")
    pk = p.wait_picker(20, prompt_has="Docs>")
    return pk


def choose_root_row(p, label):
    p.type(label)
    pk = p.wait(lambda: (lambda x: x if x and x["query"] == label and x["cursor_text"] is not None else None)(p.picker()), 8)
    if not pk:
        return None
    time.sleep(0.3)
    pk = p.picker()
    # the row whose label is exactly this entry, wherever the matcher put it
    for i, r in enumerate(pk["rows"]):
        if re.split(r"\s{2,}", r)[0].strip() == label:
            if pk["cursor"] is not None and i != pk["cursor"]:
                for _ in range(abs(i - pk["cursor"])):
                    p.keys("Down" if i > pk["cursor"] else "Up")
                time.sleep(0.3)
            return p.picker()
    return None


def goto_row(p, pk, want):
    """Put the cursor on the row `want` (typing part of it when it is off screen)."""
    idx = next((i for i, row in enumerate(pk["rows"]) if row == want), None)
    if idx is None:
        q = re.split(r"\s{2,}", want)[0]
        p.type(q)
        pk = p.wait_rows(q, 8) or p.picker() or pk
        idx = next((i for i, row in enumerate(pk["rows"]) if row == want), None)
        if idx is None:
            return None
    p.select_index(idx - (pk["cursor"] or 0))
    return pk


def pick_row(pk, disk, ctx="", skip=()):
    """Index of the row to Enter at this level, and why. `ctx` names the entry
    (key, label, the rows above) so a version is looked up under its own set."""
    rows = pk["rows"]
    if is_version_picker(pk):
        rows = [None if r in skip else r for r in rows]
        # the picker marks a release whose docs are on disk with a check mark
        for i, r in enumerate(rows):
            if r and "✓" in r:
                return i, "newest version on disk (marked ✓)"
        # else: a per-version docs dir of this set (docs/<set>/<version>)
        words = set(re.findall(r"[a-z0-9][a-z0-9+_-]*", (ctx + " " + pk["prompt"]).lower()))
        alias = {"kernel": "linux"}
        sets = [x for x in (os.listdir(DATA) if os.path.isdir(DATA) else [])
                if x.lower() in words or alias.get(x.lower()) in words or x.lower() in [alias.get(w) for w in words]]
        for i, r in enumerate(rows):
            if r is None:
                continue
            v = (r.split() or [""])[0]
            for x in sets:
                for cand in (v, v.lstrip("v"), "v" + v.lstrip("v")):
                    if os.path.isdir(os.path.join(DATA, x, cand)):
                        return i, "newest version on disk (docs/%s/%s)" % (x, cand)
        first = next((i for i, r in enumerate(rows) if r), 0)
        return first, "newest version (none on disk: may fetch its docs)"
    for i, r in enumerate(rows):
        if not SKIP_ROW.match(r):
            return i, "first row"
    # only Explore source / search rows: never Enter them here (a clone)
    return None, "only %r" % rows[:3]


def descend(p, rec, entry, disk, path=None, max_depth=9, skip=()):
    """Root -> page. `path` (a list of row texts) replays a recorded route.
    Returns (page_state, levels) or (None, levels)."""
    pk = open_root(p, rec)
    if not pk:
        return None, [], "root picker did not open"
    pk = choose_root_row(p, entry["label"])
    if not pk:
        return None, [], "row %r not found in the root picker: %s" % (entry["label"], p.evidence(6))
    levels = [{"prompt": pk["prompt"], "row": pk["cursor_text"], "index": pk["cursor"], "why": "root row",
               "query": pk["query"], "buf": None}]
    old_picker = p.state().get("buf")
    p.keys("Enter")
    depth = 0
    while depth < max_depth:
        depth += 1
        r = p.wait_settle(60 if depth > 1 else 45, old_picker_buf=old_picker, old_prompt=levels[-1]["prompt"],
                          inputs=True)
        if r and r[0] == "input" and re.search(r"Not now|Build them|network", p.screen()):
            # a "build / download now?" question: never start a network build here
            p.keys("Escape")
            p.keys("Enter")
            return None, levels, "BUILD-PROMPT: %r needs a build/download (%s)" % (
                levels[-1]["row"], [l for l in p.screen().splitlines() if re.match(r"^\d: ", l)])
        if r and r[0] == "input":
            # an input() prompt (Hoogle search:): answer it with a common name
            levels.append({"prompt": "input: %s" % r[1]["screen"], "row": "map", "index": None, "why": "typed",
                           "query": "map", "buf": None})
            p.type("map")
            p.keys("Enter")
            old_picker = None
            continue
        if not r:
            return None, levels, "nothing opened after Enter on %r: screen %s; notes %s" % (
                levels[-1]["row"], p.evidence(8), p.notes(4))
        kind, x = r
        if kind == "page":
            return x, levels, None
        pk = x
        if not pk["rows"]:
            return None, levels, "empty picker %s" % pk["prompt"]
        if path and depth < len(path):
            want = path[depth]
            levels.append({"prompt": pk["prompt"], "row": want, "index": None, "why": "replay",
                           "rows": pk["rows"][:40], "total": pk["total"], "query": pk["query"], "buf": pk["buf"]})
            if not goto_row(p, pk, want):
                return None, levels, "replay: row %r not found in %s" % (want, pk["prompt"])
        else:
            ctx = " ".join([entry["key"], entry["label"]] + [str(l.get("row") or "") for l in levels])
            idx, why = pick_row(pk, disk, ctx, skip)
            if idx is None:
                levels.append({"prompt": pk["prompt"], "row": None, "index": None, "why": why,
                               "rows": pk["rows"][:40], "total": pk["total"], "query": pk["query"], "buf": pk["buf"]})
                return None, levels, "SOURCE-ONLY: this level offers only %s; not entered (would clone)" % why
            levels.append({"prompt": pk["prompt"], "row": pk["rows"][idx] if idx < len(pk["rows"]) else None,
                           "index": idx, "why": why, "rows": pk["rows"][:40], "total": pk["total"],
                           "query": pk["query"], "buf": pk["buf"]})
            p.select_index(idx)
        old_picker = pk["buf"]
        p.keys("Enter")
    return None, levels, "no page within %d levels" % max_depth


def back_to_page(p, timeout=5):
    """Leave any picker (Escape) and wait for a docs page window."""
    for _ in range(3):
        st = p.state()
        if st.get("ft") != "fzf":
            break
        p.keys("Escape")
        time.sleep(0.4)
    return p.wait_page(timeout)


def check_links(p, rec, leaf, skip_anchor=False):
    """anchor gd + <C-o>; cross-page gd, <C-o>/<C-i>, ctrl-g from the linked page."""
    st = p.state()
    if st.get("ft") != "markdown":
        rec.na("anchor", "page filetype %r has no markdown links" % st.get("ft"))
        rec.na("xlink", "page filetype %r has no markdown links" % st.get("ft"))
        return
    links = p.lua("_NAV.links()") or []
    anchors = [l for l in links if str(l[3]).startswith("#")]
    rel = [l for l in links if not str(l[3]).startswith("#") and not re.match(r"^[a-zA-Z][\w+.-]*:", str(l[3]))
           and not re.search(r"\.(png|jpe?g|gif|svg|pdf)$", str(l[3]), re.I)]
    web = [l for l in links if re.match(r"^https?://", str(l[3]))]
    # ── in-page anchor ──
    if skip_anchor:
        pass
    elif anchors:
        a = anchors[0]
        want = p.lua("_NAV.anchor_line(%s)" % json.dumps(a[3][1:]).replace('"', "'"))
        p.lua("_NAV.setcur(%d, %d)" % (a[0], a[1] - 1))
        time.sleep(0.2)
        p.keys("g", "d")
        got = p.wait(lambda: (lambda s: s if s.get("line") != a[0] else None)(p.state()), 4)
        st2 = p.state()
        line = st2.get("cur", "")
        ev = {"link": a[3], "from_line": a[0], "expected_line": want, "landed_line": st2.get("line"),
              "landed_text": line[:160], "notes": p.notes(2)}
        if got and (want is None or st2.get("line") == want) and (line.startswith("#") or want == st2.get("line")):
            # <C-o> back to the link
            p.keys("C-o")
            back = p.wait(lambda: (lambda s: s if s.get("line") == a[0] else None)(p.state()), 3)
            ev["ctrl_o_line"] = p.state().get("line")
            rec.ok("anchor", ev)
            if back:
                rec.ok("anchor-C-o", {"returned_to": a[0]})
            else:
                s3 = p.state()
                evc = {"expected_line": a[0], "got_line": s3.get("line"), "got_buffer": s3.get("name"),
                       "page_buffer": st.get("name"),
                       "why": "gd to an in-page anchor does not add a jumplist entry"}
                if s3.get("name") != st.get("name"):
                    evc["why"] = "<C-o> after an in-page anchor jump left the page for %r" % s3.get("name")
                rec.fail("anchor-C-o", evc)
                if s3.get("name") != st.get("name"):
                    p.keys("Tab")
                    if not p.wait(lambda: p.state().get("name") == st.get("name"), 3):
                        rec.d["notes"].append("page lost after anchor <C-o>; route replayed")
                        return "lost-early"
        else:
            if want is None and not got:
                ev["why"] = "anchor does not resolve (no .anc row and no heading slug)"
            rec.fail("anchor", ev)
    else:
        rec.na("anchor", "no in-page #anchor link on %s (%d links)" % (st.get("name"), len(links)))
    # ── cross-page link ──
    before = p.state()
    tried = []
    opened = None
    for l in (rel[:3] + web[:2]):
        p.lua("_NAV.setcur(%d, %d)" % (l[0], l[1] - 1))
        time.sleep(0.15)
        line_a = p.state().get("line")
        p.keys("g", "d")
        r = p.wait_settle(10, old_picker_buf=None, old_page_buf=before.get("buf"))
        tried.append({"link": l[3], "result": r[0] if r else None, "notes": p.notes(1)})
        if r and r[0] == "page":
            opened = (l, line_a, r[1])
            break
        if r and r[0] == "picker":
            p.keys("Escape")
            time.sleep(0.4)
    if not opened:
        if not rel and not web:
            rec.na("xlink", "no cross-page link on %s" % before.get("name"))
        elif not rel:
            rec.na("xlink", {"why": "only external web links (not frozen offline) on this page", "tried": tried})
        else:
            rec.fail("xlink", {"tried": tried, "screen": p.evidence(6)})
        return
    l, line_a, stb = opened
    rec.ok("xlink", {"link": l[3], "from": before.get("src") or before.get("name"),
                     "to": stb.get("src") or stb.get("name"), "first_line": stb.get("first", "")[:120]})
    # anchor on the linked page when the first page had none
    if rec.d["checks"].get("anchor", {}).get("status") == "n/a":
        links_b = p.lua("_NAV.links()") or []
        anc_b = [x for x in links_b if str(x[3]).startswith("#")]
        if anc_b:
            a = anc_b[0]
            want = p.lua("_NAV.anchor_line(%s)" % json.dumps(a[3][1:]).replace('"', "'"))
            p.lua("_NAV.setcur(%d, %d)" % (a[0], a[1] - 1))
            time.sleep(0.2)
            p.keys("g", "d")
            got = p.wait(lambda: (lambda s: s if s.get("line") != a[0] else None)(p.state()), 4)
            s3 = p.state()
            ev = {"page": "linked page", "link": a[3], "from_line": a[0], "expected_line": want,
                  "landed_line": s3.get("line"), "landed_text": s3.get("cur", "")[:160]}
            if got and (want is None or s3.get("line") == want):
                rec.ok("anchor", ev)
            else:
                rec.fail("anchor", ev)
            p.lua("_NAV.setcur(1, 0)")
    # <C-o> / <C-i> across the gd jump
    src_a, name_a = before.get("src"), before.get("name")
    src_b = stb.get("src")
    p.keys("C-o")
    back = p.wait(lambda: (lambda s: s if s.get("ft") != "fzf" and (s.get("src") == src_a and src_a or s.get("name") == name_a) else None)(p.state()), 4)
    sb = p.state()
    if back:
        rec.ok("C-o", {"back_to": sb.get("src") or sb.get("name"), "line": sb.get("line"), "link_line": line_a})
        p.keys("Tab")  # <C-i> == <Tab> in a terminal
        fwd = p.wait(lambda: (lambda s: s if s.get("src") == src_b else None)(p.state()), 4)
        sf = p.state()
        (rec.ok if fwd else rec.fail)("C-i", {"expected": src_b, "got": sf.get("src") or sf.get("name")})
    else:
        rec.fail("C-o", {"expected": src_a or name_a, "got": sb.get("src") or sb.get("name"),
                         "buf_name": sb.get("name"), "screen": p.evidence(4),
                         "why": "each page is a new bufhidden=wipe scratch buffer; the jumplist entry for page A dies with it"})
        p.keys("Tab")
        fwd = p.wait(lambda: (lambda s: s if s.get("src") == src_b else None)(p.state()), 3)
        sf = p.state()
        (rec.ok if fwd else rec.fail)("C-i", {"expected": src_b, "got": sf.get("src") or sf.get("name"),
                                              "after_failed_C-o": True})
        if not fwd:
            rec.d["notes"].append("page lost after <C-o>/<C-i>; route replayed for the remaining checks")
            return "lost"
    check_D_linked(p, rec, leaf, already_on_linked=True)


def check_D_linked(p, rec, leaf, already_on_linked=False):
    """BACK on a page reached by gd reopens the picker the FIRST page came from."""
    if not already_on_linked:
        before = p.state()
        links = p.lua("_NAV.links()") or []
        rel = [l for l in links if not re.match(r"^(#|[a-zA-Z][\w+.-]*:)", str(l[3]))] + \
            [l for l in links if re.match(r"^https?://", str(l[3]))]
        got = None
        for l in rel[:4]:
            p.lua("_NAV.setcur(%d, %d)" % (l[0], l[1] - 1))
            time.sleep(0.15)
            p.keys("g", "d")
            r = p.wait_settle(10, old_picker_buf=None, old_page_buf=before.get("buf"))
            if r and r[0] == "page":
                got = r[1]
                break
        if not got:
            rec.na("back-from-linked", "no followable link on the page")
            return
    cur = p.state()
    if cur.get("ft") == "fzf":
        p.keys("Escape")
        time.sleep(0.3)
    p.keys(BACK)
    pk = p.wait_picker(10)
    if pk and pk["prompt"] == leaf["prompt"]:
        rec.ok("back-from-linked", {"key": BACK, "prompt": pk["prompt"], "cursor_row": pk["cursor_text"]})
    else:
        rec.fail("back-from-linked", {"expected_prompt": leaf["prompt"], "got": pk and pk["prompt"],
                                   "screen": p.evidence(6), "notes": p.notes(2)})
    back_to_page(p)


def check_D_unmapped(p, rec, where, check="D-unmapped"):
    """D is no longer a docs key: nothing buffer-local from the docs/src code."""
    mp = p.lua("_NAV.maparg('D')") or {}
    ev = {"where": where, "map": mp}
    if mp.get("buffer") and re.search(r"doc|picker|finder|src|back", mp.get("desc") or "", re.I):
        rec.fail(check, ev)
    else:
        rec.ok(check, ev)


def check_back_resume(p, rec, levels):
    """BACK (ctrl-g) on the page reopens the leaf picker with its query and cursor;
    BACK inside a picker walks up one level at a time to the root; <leader>R on a
    page jumps to the root."""
    leaf = levels[-1]
    page = p.state()
    check_D_unmapped(p, rec, page.get("name"))
    p.keys(BACK)
    pk = p.wait_picker(10, not_buf=None)
    if not pk:
        rec.fail("back", {"key": BACK, "expected_prompt": leaf["prompt"], "screen": p.evidence(6), "notes": p.notes(3)})
        back_to_page(p)
        pk = None
    else:
        ev = {"key": BACK, "expected_prompt": leaf["prompt"], "prompt": pk["prompt"], "query": pk["query"],
              "cursor_row": pk["cursor_text"], "expected_row": leaf["row"],
              "note": "cursor row is informational: a list may put its cursor on the page being read"}
        (rec.ok if pk["prompt"] == leaf["prompt"] and pk["query"] == (leaf["query"] or "") else rec.fail)("back", ev)
    # resume: type a query, move the cursor, Enter, BACK: the same query and row?
    resumed, attempts, pk3 = None, [], None
    if pk:
        rows = pk["rows"]
        cands = []
        if len(rows) > 1:
            w = re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", rows[1])
            if w:
                cands.append((w[0][:4], 1))
        w = re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", leaf["row"] or "")
        if w:
            cands.append((w[0][:4], 0))
        for q, down in cands:
            p.type(q)
            pk2 = p.wait_rows(q, 8)
            if not pk2:
                p.keys("C-u")
                continue
            if down and (pk2["count"] or 0) > 1:
                p.keys("Down")
                time.sleep(0.3)
            pk2 = p.picker()
            want = {"query": pk2["query"], "cursor_row": pk2["cursor_text"], "cursor_index": pk2["cursor"]}
            p.keys("Enter")
            r = p.wait_settle(30, old_picker_buf=pk["buf"], old_page_buf=page.get("buf"), old_prompt=pk["prompt"])
            attempts.append({"typed": want, "result": r and r[0], "prompt": r and r[0] == "picker" and r[1]["prompt"]})
            if r and r[0] == "page":
                p.keys(BACK)
                pk3 = p.wait_picker(10)
                if pk3:  # the cursor may be restored a moment after the list draws
                    pk3 = p.wait(lambda: (lambda x: x if x and x["cursor_text"] == want["cursor_row"] else None)(p.picker()), 4) \
                        or p.picker() or pk3
                got = pk3 and {"prompt": pk3["prompt"], "query": pk3["query"], "cursor_row": pk3["cursor_text"],
                               "cursor_index": pk3["cursor"]}
                resumed = (want, got)
                break
            back_to_page(p)
            p.keys(BACK)
            pk = p.wait_picker(10) or pk
    if not resumed:
        rec.na("back-resume", {"why": "no row of %r opened a page with a query typed" % leaf["prompt"],
                               "attempts": attempts})
        pk3 = p.wait_picker(2)
    else:
        want, got = resumed
        ev = {"key": BACK, "typed": want, "after_back": got}
        ok = got and got["prompt"] == leaf["prompt"] and got["query"] == want["query"] and got["cursor_row"] == want["cursor_row"]
        (rec.ok if ok else rec.fail)("back-resume", ev)
    # BACK inside the picker: up one level at a time, to the root
    if not pk3:
        back_to_page(p)
        p.keys(BACK)
        pk3 = p.wait_picker(8)
    if not pk3:
        rec.fail("back-up-walk", {"why": "no picker open to walk up from", "screen": p.evidence(5)})
    else:
        p.keys("C-u")
        time.sleep(0.2)
        # parent, grandparent, ..., Docs> (an input() prompt is not a picker level)
        want_chain = [l["prompt"] for l in reversed(levels[:-1]) if not l["prompt"].startswith("input:")]
        # (a level is a new prompt OR a new row count: two levels may share a
        # prompt, as SQLite> lists 2 rows and its child SQLite> 5)
        got_chain, cur, cur_n = [], pk3["prompt"], pk3.get("count")
        for exp in want_chain:
            p.keys(BACK)
            nxt = p.wait(lambda: (lambda x: x if x and (x["prompt"] != cur or x["count"] != cur_n)
                                  and x["count"] is not None else None)(
                p.picker() if p.state().get("ft") == "fzf" else None), 5)
            if not nxt:
                st = p.state()
                got_chain.append(None if st.get("ft") == "fzf" else "(picker closed: %s)" % st.get("name"))
                break
            time.sleep(0.3)
            nxt = p.picker() or nxt
            got_chain.append(nxt["prompt"])
            cur, cur_n = nxt["prompt"], nxt.get("count")
            if nxt["prompt"] != exp:
                break
        ev = {"key": BACK, "from": pk3["prompt"], "expected_chain": want_chain, "got_chain": got_chain,
              "depth": len(want_chain)}
        (rec.ok if got_chain == want_chain else rec.fail)("back-up-walk", ev)
    back_to_page(p)
    # <leader>R on the page -> the root
    st = p.wait_page(3) or p.state()
    if st.get("ft") == "fzf":
        back_to_page(p)
    p.keys("Space", "R")
    root = p.wait_picker(8, prompt_has="Docs>")
    if root:
        rec.ok("root", {"key": "<leader>R", "got": root["prompt"], "total": root["total"]})
    else:
        rec.fail("root", {"key": "<leader>R", "screen": p.evidence(5), "map": p.lua("_NAV.maparg(' R')")})
    back_to_page(p)
    return leaf


def page_word(st, p):
    """A searchable word of the current page: from its title / first heading."""
    lines = [st.get("first", "")]
    cur = p.state()
    words = re.findall(r"[A-Za-z][A-Za-z0-9_]{4,}", " ".join(lines + [cur.get("cur", "")]))
    stop = {"index", "chapter", "introduction", "documentation", "contents", "table", "about", "overview", "the"}
    for w in words:
        if w.lower() not in stop:
            return w
    return words[0] if words else "the"


def check_search(p, rec, cmdname, label, prompt_has):
    st = p.wait_page(5) or p.state()
    if st.get("ft") == "fzf":
        back_to_page(p)
        st = p.state()
    p.cmd(cmdname)
    pk = p.wait_picker(25, prompt_has=None)
    if not pk:
        rec.na(label, {"why": "%s did not open a picker from this page" % cmdname, "notes": p.notes(2),
                       "screen": p.evidence(4)})
        back_to_page(p)
        return
    cands = []
    if cmdname == "DocsGrep":
        cands = [page_word(st, p), "the"]
    else:
        buf = pk["buf"]
        pk = p.wait(lambda: (lambda x: x if x and x["rows"] and (x["count"] or 0) > 0 else None)(p.picker()), 15) or pk
        pk["buf"] = buf
        for r in pk["rows"][:5]:
            w = re.findall(r"[A-Za-z][A-Za-z0-9_]{3,}", re.sub(r"^\[[^\]]*\]\s*", "", r))
            if w:
                cands.append(w[0][:6])
                break
        cands.append(page_word(st, p))
    pk2, tried = None, []
    for q in cands:
        p.type(q)
        pk2 = p.wait_rows(q, 25)
        tried.append(q)
        if pk2:
            break
        p.keys("C-u")
        time.sleep(0.3)
    if not pk2:
        rec.fail(label, {"why": "no rows for %r" % tried, "prompt": pk["prompt"], "screen": p.evidence(8)})
        back_to_page(p)
        return
    sel = {"prompt": pk2["prompt"], "query": pk2["query"], "cursor_row": pk2["cursor_text"]}
    p.keys("Enter")
    r = p.wait_settle(30, old_picker_buf=pk["buf"], old_page_buf=st.get("buf"), old_prompt=pk["prompt"])
    if not r or r[0] != "page":
        rec.fail(label, {"why": "Enter did not open the hit", "selected": sel, "got": r and r[0],
                         "screen": p.evidence(6), "notes": p.notes(3), "wins": p.lua("_NAV.wins()"),
                         "page_before": [st.get("buf"), st.get("name")], "state_after": p.state()})
        back_to_page(p)
        return
    opened = r[1]
    p.keys(BACK)
    pk3 = p.wait_picker(10)
    if pk3:  # a live grep re-runs its query: wait for the rows and the restored cursor
        pk3 = p.wait(lambda: (lambda x: x if x and x["cursor_text"] == sel["cursor_row"] else None)(p.picker()), 8) \
            or p.picker() or pk3
    got = pk3 and {"prompt": pk3["prompt"], "query": pk3["query"], "cursor_row": pk3["cursor_text"]}
    ev = {"key": BACK, "selected": sel, "opened": opened.get("src") or opened.get("name"), "after_back": got,
          "landed_line": opened.get("line")}
    rec.ok(label + "-open", ev)
    if got and got["prompt"] == sel["prompt"] and got["query"] == sel["query"] and got["cursor_row"] == sel["cursor_row"]:
        rec.ok(label + "-back", ev)
    else:
        rec.fail(label + "-back", ev)
    back_to_page(p)


def run_entry(entry, tmp, disk):
    rec = Rec(entry)
    if entry["key"] in NOT_RUN:
        rec.na("descend", NOT_RUN[entry["key"]])
        return rec.d
    p = Pane(entry["key"], tmp)
    t0 = time.monotonic()
    try:
        skip = set()
        for _try in range(4):
            page, levels, err = descend(p, rec, entry, disk, skip=skip)
            if page or not (err or "").startswith("BUILD-PROMPT"):
                break
            vrow = next((l["row"] for l in levels if "version" in (l.get("why") or "")), None)
            rec.d["notes"].append("%s; next version tried" % err)
            if not vrow:
                break
            skip.add(vrow)
            back_to_page(p)
            p.keys("Escape")
        rec.d["levels"] = [{k: v for k, v in l.items() if k != "buf"} for l in levels]
        if not page:
            ev = {"error": err, "levels": [(l["prompt"], l["row"]) for l in levels]}
            if err and err.startswith("SOURCE-ONLY"):
                rec.na("descend", ev)
            else:
                rec.fail("descend", ev)
            return rec.d
        rec.ok("descend", {"route": [(l["prompt"], l["row"], l["why"]) for l in levels]})
        ev = {"buffer": page.get("name"), "src": page.get("src"), "lines": page.get("n"),
              "first": page.get("first", "")[:120], "screen": p.evidence(4)}
        if page.get("n", 0) >= 1 and (page.get("first") or page.get("n", 0) > 2):
            rec.ok("page", ev)
        else:
            rec.fail("page", ev)
        rec.d["page_dir"] = page.get("dir")
        leaf = levels[-1]
        cl = check_links(p, rec, leaf)
        if cl == "lost-early":
            p.keys("Escape")
            page, _lv, err = descend(p, rec, entry, disk, path=[l["row"] for l in levels])
            cl = check_links(p, rec, leaf, skip_anchor=True) if page else "lost"
        if cl == "lost" or not p.wait_page(2):
            p.keys("Escape")
            page, _lv, err = descend(p, rec, entry, disk, path=[l["row"] for l in levels])
            if not page:
                rec.fail("harness", "could not replay the route after losing the page: %s" % err)
                return rec.d
            if "back-from-linked" not in rec.d["checks"]:
                check_D_linked(p, rec, leaf)
                back_to_page(p)
                if not p.wait_page(2):
                    page, _lv, err = descend(p, rec, entry, disk, path=[l["row"] for l in levels])
        check_back_resume(p, rec, levels)
        for cmdname, label in (("DocsGrep", "grep"), ("DocsFile", "file"), ("DocsSymbol", "symbol")):
            if not p.alive():
                break
            check_search(p, rec, cmdname, label, None)
    except Exception as e:  # a harness error is a record, not a crash of the whole run
        rec.fail("harness", repr(e))
    finally:
        rec.d["seconds"] = round(time.monotonic() - t0, 1)
        p.close()
    return rec.d


# ── Explore source ─────────────────────────────────────────────────────────

def git_tag_evidence(tree, version):
    def g(*a):
        r = subprocess.run(["git", "-C", tree] + list(a), capture_output=True, text=True)
        return (r.stdout or r.stderr).strip()
    ev = {"describe": g("describe", "--tags"), "points_at": g("tag", "--points-at", "HEAD"),
          "fetch_refspec": g("config", "--get-all", "remote.origin.fetch"), "head": g("rev-parse", "HEAD")[:12]}
    v = version.split()[0]
    ok = any(v in (ev[k] or "") for k in ("describe", "points_at", "fetch_refspec"))
    return ok, ev


def pick_source_file(tree):
    r = subprocess.run(["git", "-C", tree, "ls-files"], capture_output=True, text=True)
    files = [f for f in r.stdout.splitlines() if re.search(r"\.(c|py|rs|go|cc|cpp)$", f)]
    pref = ["kernel/fork.c", "malloc/malloc.c", "softmmu/vl.c", "system/vl.c"]
    for f in pref:
        if f in files:
            return f
    files.sort(key=lambda f: (f.count("/"), f))
    for f in files:
        try:
            if 4000 < os.path.getsize(os.path.join(tree, f)) < 120000:
                return f
        except OSError:
            pass
    return files[0] if files else None


def call_site(path):
    """(def_line, call_line, call_col, name): a function defined in the file and
    a later call of it in the same file (1-based lines, 0-based col)."""
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    except OSError:
        return None
    defs = {}
    for i, l in enumerate(lines, 1):
        m = re.match(r"^(?:static\s+|inline\s+|extern\s+|const\s+|unsigned\s+|struct\s+\w+\s*\*?\s*|[\w\*]+\s+\**)+(\w{4,})\s*\(", l)
        if m and not l.rstrip().endswith(";"):
            defs.setdefault(m.group(1), i)
        m = re.match(r"^\s*(?:def|fn|func|pub fn)\s+(\w{4,})\s*\(", l)
        if m:
            defs.setdefault(m.group(1), i)
    for i, l in enumerate(lines, 1):
        for m in re.finditer(r"\b(\w{4,})\s*\(", l):
            n = m.group(1)
            if n in defs and defs[n] < i and not re.match(r"^\w", l):
                return defs[n], i, m.start(1), n
    return None


def explore_source(p, rec, tree, via, page_first=None, menu_prompt=None):
    """The source picker is open (via a menu row or gs). Checks src-* (suffix `via`)."""
    sfx = "" if via == "menu" else "-gs"
    pk = p.wait_picker(30, not_prompt=menu_prompt)
    if not pk:
        rec.fail("src-files" + sfx, {"screen": p.evidence(8), "notes": p.notes(3)})
        return False
    rec.ok("src-files" + sfx, {"prompt": pk["prompt"], "total": pk["total"], "rows": pk["rows"][:5]})
    f = pick_source_file(tree)
    if not f:
        rec.fail("src-open" + sfx, "no source file in %s" % tree)
        return False
    p.type(f)
    p.wait(lambda: (lambda x: x if x and x["rows"] and any(r.endswith(f) for r in x["rows"]) and x["count"] < 50 else None)(p.picker()), 15)
    time.sleep(0.5)
    pk2 = p.picker() or {}
    idx = next((i for i, r in enumerate(pk2.get("rows", [])) if r.split()[-1:] == [f] or r.endswith(f)), 0)
    if pk2.get("cursor") is not None and idx > pk2["cursor"]:
        p.select_index(idx - pk2["cursor"])
    p.keys("Enter")
    want = os.path.join(tree, f)
    st = p.wait(lambda: (lambda s: s if s.get("name") == want else None)(p.state()), 15)
    if not st:
        rec.fail("src-open" + sfx, {"wanted": want, "got": p.state().get("name"), "screen": p.evidence(6)})
        return False
    rec.ok("src-open" + sfx, {"file": want, "lines": st.get("n"), "cwd": st.get("cwd")})
    # gd on a call of a function defined in this file
    cs = call_site(want)
    if not cs:
        rec.na("src-gd" + sfx, "no call site of a same-file function in %s" % f)
    else:
        dline, cline, ccol, name = cs
        time.sleep(1.0)
        clients = p.lua("_NAV.clients()") or []
        mp = p.lua("_NAV.maparg('gd')") or {}
        p.lua("_NAV.setcur(%d, %d)" % (cline, ccol))
        time.sleep(0.2)
        b0 = p.state().get("buf")
        p.keys("g", "d")
        def moved():
            s = p.state()
            if s.get("ft") == "fzf":
                pk = p.picker()
                return ("picker", pk) if pk and pk["count"] is not None and pk["rows"] else None
            if s.get("line") != cline or s.get("buf") != b0:
                return ("jump", s)
            return None
        r = p.wait(moved, 12)
        ev = {"ident": name, "call_line": cline, "def_line": dline, "lsp_clients": clients,
              "gd_map": mp.get("desc") or mp.get("rhs")}
        if r and r[0] == "jump":
            s = r[1]
            ev.update({"mechanism": "jump", "landed": "%s:%s" % (s.get("name"), s.get("line")), "text": s.get("cur", "")[:120]})
            (rec.ok if name in s.get("cur", "") else rec.fail)("src-gd" + sfx, ev)
            p.keys("C-o")
            time.sleep(0.4)
        elif r and r[0] == "picker":
            pk = r[1]
            time.sleep(1.0)
            pk = p.picker() or pk
            hit = any(("%s:%d" % (f, dline)) in row or (":%d:" % dline) in row for row in pk["rows"])
            ev.update({"mechanism": "picker", "prompt": pk["prompt"], "rows": pk["rows"][:5], "def_listed": hit})
            p.keys("Enter")
            s = p.wait(lambda: (lambda s: s if s.get("ft") != "fzf" else None)(p.state()), 8) or {}
            ev["landed"] = "%s:%s" % (s.get("name"), s.get("line"))
            ev["text"] = s.get("cur", "")[:120]
            (rec.ok if name in s.get("cur", "") else rec.fail)("src-gd" + sfx, ev)
            if s.get("name") != want:
                p.keys("C-o")
                time.sleep(0.4)
        else:
            ev["screen"] = p.evidence(6)
            rec.fail("src-gd" + sfx, ev)
    return want


def run_source(entry, rec_d, tmp, disk):
    """Explore source for one versioned entry, from its version menu and via gs."""
    rec = Rec(entry)
    rec.d = {"key": entry["key"], "label": entry["label"], "checks": {}}
    levels = rec_d["levels"]
    # the menu with "Explore source" and the version picker above it
    mi = next((i for i, l in enumerate(levels) if any(r.startswith("Explore source") for r in l.get("rows", []))), None)
    vi = next((i for i in range(mi - 1 if mi is not None else -1, -1, -1) if levels[i].get("rows") and is_version_picker(levels[i])), None)
    if mi is None:
        return None
    names = src_names()
    dirname = (rec_d.get("page_dir") or "").split("/docs/")[-1].split("/")[0] if rec_d.get("page_dir") else None
    want_names = [n for n in names if n in (entry["key"], dirname, {"kernel": "linux"}.get(entry["key"]))]
    if vi is not None:
        ctx = (levels[vi]["prompt"] + " " + (levels[vi - 1]["row"] or "" if vi > 0 else "")).lower()
        want_names += [n for n in names if n not in want_names and re.search(r"\b%s\b" % re.escape(n.lower()), ctx)]
    version, tree = None, None
    if vi is not None:
        for r in levels[vi]["rows"]:
            t = src_tree_for(r, want_names)
            if t:
                version, tree = r, t
                break
        # the picker shows at most ~40 rows on screen: also check every tree of this name
        if not tree:
            for n in want_names:
                for x in sorted(os.listdir(os.path.join(SRC, n)), reverse=True):
                    if os.path.isdir(os.path.join(SRC, n, x, ".git")):
                        version, tree = x, os.path.join(SRC, n, x)
                        break
    rec.d["version_picker"] = levels[vi]["prompt"] if vi is not None else None
    if not tree:
        rec.d["not_on_disk"] = True
        rec.na("src", "not-tested-not-on-disk: no source checkout under %s for %s (versions %s)" % (
            SRC, entry["key"], (levels[vi]["rows"][:3] if vi is not None else "unversioned")))
        return rec.d
    rec.d["tree"], rec.d["version"] = tree, version
    ok, ev = git_tag_evidence(tree, version)
    (rec.ok if ok else rec.fail)("src-tag", ev)
    # route: replay the descent but take `version` at the version picker and Explore source at the menu
    path = [l["row"] for l in levels[:mi + 1]]
    if vi is not None:
        path[vi] = next((r for r in levels[vi]["rows"] if r.split()[0] == version or r.split()[0].lstrip("v") == version.lstrip("v")
                         or version.endswith("-" + r.split()[0].lstrip("v"))), version)
    path[mi] = next(r for r in levels[mi]["rows"] if r.startswith("Explore source"))
    path_prompts = [l["prompt"] for l in levels]
    p = Pane(entry["key"] + "src", tmp)
    try:
        pk = open_root(p, rec)
        pk = pk and choose_root_row(p, entry["label"])
        old = p.state().get("buf")
        p.keys("Enter")
        okroute = True
        for depth in range(1, mi + 1):
            r = p.wait_settle(30, old_picker_buf=old, old_prompt=path_prompts[depth - 1])
            if not r or r[0] != "picker":
                okroute = False
                break
            pk = r[1]
            path_prompts[depth] = pk["prompt"]  # as shown at THIS version
            if not goto_row(p, pk, path[depth]):
                okroute = False
                break
            old = pk["buf"]
            p.keys("Enter")
        if not okroute:
            rec.fail("src-files", {"why": "could not replay the route %s" % path, "screen": p.evidence(8)})
            return rec.d
        src_file = explore_source(p, rec, tree, "menu", menu_prompt=path_prompts[mi])
        if src_file:
            # BACK from the source buffer -> the version menu it came from
            if p.state().get("name") != src_file:
                p.wait(lambda: p.state().get("name") == src_file, 3)
            check_D_unmapped(p, rec, src_file, "src-D-unmapped")
            mp = p.lua("_NAV.maparg('<C-G>')") or {}
            p.keys(BACK)
            r = p.wait_settle(8, old_picker_buf=None, old_page_buf=None)
            ev = {"key": BACK, "map": mp, "expected_prompt": path_prompts[mi], "got": r and r[0],
                  "prompt": r and r[0] == "picker" and r[1]["prompt"], "screen": p.evidence(5)}
            ok = r and r[0] == "picker" and r[1]["prompt"] == path_prompts[mi]
            (rec.ok if ok else rec.fail)("src-back", ev)
            if r and r[0] == "picker":
                p.keys("Escape")
                time.sleep(0.5)
                p.wait(lambda: p.state().get("name") == src_file, 3)
            # :q restores?
            wins = p.state().get("wins")
            p.cmd("q")
            time.sleep(1.5)
            if not p.alive():
                rec.fail("src-q", {"windows_before": wins, "why": ":q in the source window quit nvim (no doc/picker to restore)"})
            else:
                s = p.state()
                r = s.get("ft") == "fzf" or s.get("name", "").startswith("docs://")
                (rec.ok if r else rec.fail)("src-q", {"windows_before": wins, "after": s.get("name"), "ft": s.get("ft"),
                                                      "screen": p.evidence(4)})
    finally:
        p.close()
    # via gs from a doc page of the same version (when its docs are on disk)
    p = Pane(entry["key"] + "gs", tmp)
    try:
        gs_path = [l["row"] for l in levels]
        if vi is not None:
            gs_path[vi] = path[vi]
        if any(r is None for r in gs_path) or not rec_d.get("page_dir") and rec_d["checks"].get("descend", {}).get("status") != "pass":
            rec.na("src-gs", "no doc page on this route (source-only entry); gs path not run")
            return rec.d
        if vi is not None and "✓" not in (path[vi] or "") and not version_on_disk(path[vi] or "", disk):
            rec.na("src-gs", "docs of %s not on disk; gs path not run" % version)
            return rec.d
        # the route only as far as the version: below it the menus belong to that version
        page, lv, err = descend(p, rec, entry, disk, path=gs_path[:(vi if vi is not None else len(gs_path) - 1) + 1])
        if not page:
            rec.fail("src-gs", {"why": err})
            return rec.d
        first = page.get("first")
        nlinks = len(p.lua("_NAV.links()") or [])
        p.keys("g", "s")
        src_file = explore_source(p, rec, tree, "gs", first)
        if src_file:
            check_D_unmapped(p, rec, src_file, "src-D-unmapped-gs")
            mp = p.lua("_NAV.maparg('<C-G>')") or {}
            p.keys(BACK)
            back = p.wait(lambda: (lambda s: s if s.get("name", "").startswith("docs://") or s.get("ft") == "fzf" else None)(p.state()), 6)
            ev = {"key": BACK, "map": mp, "back": back and back.get("name"), "ft": back and back.get("ft"),
                  "first": back and back.get("first", "")[:100], "expected_first": (first or "")[:100]}
            if back and back.get("first") == first:
                rec.ok("src-back-gs", ev)
                nl2 = len(p.lua("_NAV.links()") or [])
                ev2 = {"links_before": nlinks, "links_after": nl2, "docs_src_after": back.get("src")}
                (rec.ok if (nl2 >= nlinks and back.get("src")) else rec.fail)("src-back-gs-links", ev2)
            else:
                rec.fail("src-back-gs", ev)
                if back and back.get("ft") == "fzf":
                    back_to_page(p)
            # :q restore: gs again, open the file, :q
            st = p.wait_page(3) or p.state()
            if st.get("name", "").startswith("docs://"):
                p.keys("g", "s")
                pk = p.wait_picker(20)
                if pk:
                    f = os.path.relpath(src_file, tree)
                    p.type(f)
                    time.sleep(1.0)
                    p.keys("Enter")
                    p.wait(lambda: p.state().get("name") == src_file, 10)
                    p.cmd("q")
                    back = p.wait(lambda: (lambda s: s if s.get("name", "").startswith("docs://") else None)(p.state()), 6)
                    ev = {"after": back and back.get("name"), "first": back and back.get("first", "")[:100],
                          "alive": p.alive()}
                    (rec.ok if back and back.get("first") == first else rec.fail)("src-q-gs", ev)
                else:
                    rec.fail("src-q-gs", {"why": "gs picker did not reopen", "screen": p.evidence(5)})
    except Exception as e:
        rec.fail("harness", repr(e))
    finally:
        p.close()
    return rec.d


# ── the runs ──────────────────────────────────────────────────────────────

def run_all():
    tmp = tempfile.mkdtemp(prefix="docsnav-")
    entries = root_entries(tmp)
    only = [x for x in os.environ.get("DOCS_NAV_ONLY", "").split(",") if x]
    if only:
        entries = [e for e in entries if e["key"] in only]
    disk = _disk_versions()
    results = {}
    with concurrent.futures.ThreadPoolExecutor(JOBS) as ex:
        futs = {ex.submit(run_entry, e, tmp, disk): e for e in entries}
        for f in concurrent.futures.as_completed(futs):
            e = futs[f]
            results[e["key"]] = f.result()
            _dump(results)
    # Explore source, for the entries whose route showed it
    with concurrent.futures.ThreadPoolExecutor(JOBS) as ex:
        futs = {}
        for e in entries:
            r = results.get(e["key"])
            if r and any(any(x.startswith("Explore source") for x in l.get("rows", [])) for l in r.get("levels", [])):
                futs[ex.submit(run_source, e, r, tmp, disk)] = e
        for f in concurrent.futures.as_completed(futs):
            e = futs[f]
            s = f.result()
            if s:
                results[e["key"]]["source"] = s
            _dump(results)
    shutil.rmtree(tmp, ignore_errors=True)
    return entries, results


def _dump(results):
    try:
        with open(REPORT, "w") as fh:
            json.dump(results, fh, indent=1)
    except OSError:
        pass


@unittest.skipUnless(shutil.which("tmux") and os.environ.get("DOCS_TMUX_TESTS") == "1",
                     "set DOCS_TMUX_TESTS=1 (every root entry in real tmux pickers, ~30-60 min)")
class Navigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries, cls.results = run_all()

    def _check(self, name, sub=None):
        for e in self.entries:
            r = self.results.get(e["key"], {})
            if sub:
                r = r.get(sub) or {}
            c = r.get("checks", {}).get(name)
            if not c:
                continue
            with self.subTest(entry=e["key"], check=name):
                self.assertNotEqual(c["status"], "fail", json.dumps(c["evidence"], ensure_ascii=False)[:1500])

    def test_descend_and_page(self):
        self._check("descend")
        self._check("page")

    def test_anchor(self):
        self._check("anchor")
        self._check("anchor-C-o")

    def test_cross_page_link(self):
        self._check("xlink")

    def test_jumplist(self):
        self._check("C-o")
        self._check("C-i")

    def test_back_from_linked_page(self):
        self._check("back-from-linked")

    def test_back_reopens_picker(self):
        self._check("back")

    def test_back_resume(self):
        self._check("back-resume")

    def test_back_walks_up_to_root(self):
        self._check("back-up-walk")

    def test_leader_R_root(self):
        self._check("root")

    def test_D_not_mapped(self):
        self._check("D-unmapped")
        self._check("src-D-unmapped", sub="source")
        self._check("src-D-unmapped-gs", sub="source")

    def test_search_pickers(self):
        for k in ("grep", "file", "symbol"):
            self._check(k)
            self._check(k + "-open")
            self._check(k + "-back")

    def test_explore_source(self):
        for k in ("src-tag", "src-files", "src-open", "src-gd", "src-back", "src-q",
                  "src-files-gs", "src-open-gs", "src-gd-gs", "src-back-gs", "src-back-gs-links", "src-q-gs", "src-gs"):
            self._check(k, sub="source")

    def test_harness(self):
        self._check("harness")
        for e in self.entries:
            self.assertNotIn("harness", (self.results.get(e["key"], {}).get("source") or {}).get("checks", {}))


# ── soak ──────────────────────────────────────────────────────────────────

SOAK_CYCLES = int(os.environ.get("DOCS_SOAK_CYCLES", "300"))
SOAK_BOUND = {"bufs": 6, "loaded": 4, "chans": 2, "timers": 3, "procs": 1, "autocmds": 25, "wins": 1, "links": 3,
              "handles": 12}


@unittest.skipUnless(shutil.which("tmux") and os.environ.get("DOCS_SOAK") == "1",
                     "set DOCS_SOAK=1 (300 search -> Enter -> navigate -> D cycles in one nvim)")
class Soak(unittest.TestCase):
    def test_soak(self):
        sets = [s for s in ("qemu", "linux", "python") if os.path.isdir(os.path.join(DATA, s))]
        if not sets:
            self.skipTest("no qemu/linux/python docs on disk")
        tmp = tempfile.mkdtemp(prefix="docsnav-soak-")
        p = Pane("soak", tmp)
        samples, failures = [], []
        queries = ["migration", "virtio", "device", "memory", "interrupt", "socket"]
        try:
            for i in range(SOAK_CYCLES):
                q = queries[i % len(queries)]
                s = sets[i % len(sets)]
                st0 = p.state()
                p.cmd("DocsGrep %s" % s)
                pk = p.wait_picker(15, not_buf=st0.get("buf") if st0.get("ft") == "fzf" else None)
                if not pk:
                    failures.append((i, "picker did not open", p.evidence(5)))
                    p.keys("Escape")
                    continue
                p.type(q)
                pk2 = p.wait(lambda: (lambda x: x if x and x["query"] == q and x["rows"] and (x["count"] or 0) > 0 else None)(p.picker()), 20)
                if not pk2:
                    failures.append((i, "no rows for %s" % q, p.evidence(5)))
                    p.keys("Escape")
                    continue
                time.sleep(0.2)
                if i % 3 == 1:
                    p.keys("Down")
                    time.sleep(0.15)
                before = p.state().get("buf")
                p.keys("Enter")
                r = p.wait_settle(20, old_picker_buf=pk["buf"], old_page_buf=None)
                if not r or r[0] != "page":
                    failures.append((i, "Enter did not open a page", p.evidence(5)))
                    p.keys("Escape")
                    continue
                # navigate: a link when there is one, else a scroll
                links = p.lua("_NAV.links()") or []
                rel = [l for l in links if not str(l[3]).startswith(("http", "#", "mailto"))]
                if rel and i % 2 == 0:
                    l = rel[0]
                    p.lua("_NAV.setcur(%d, %d)" % (l[0], l[1] - 1))
                    b = p.state().get("buf")
                    p.keys("g", "d")
                    p.wait_settle(6, old_picker_buf=None, old_page_buf=b)
                else:
                    p.keys("C-d")
                    time.sleep(0.1)
                # back: BACK (ctrl-g) to the picker, then Escape
                p.keys(BACK)
                if p.wait_picker(8):
                    p.keys("Escape")
                    time.sleep(0.25)
                if p.state().get("ft") == "fzf":
                    p.keys("Escape")
                    time.sleep(0.2)
                if (i + 1) % 25 == 0 or i == 0:
                    smp = p.lua("_NAV.res()") or {}
                    smp["cycle"] = i + 1
                    samples.append(smp)
            # Enter still works at the end
            p.cmd("DocsGrep %s" % sets[0])
            pk = p.wait_picker(15)
            p.type("migration")
            p.wait(lambda: (lambda x: x if x and x["rows"] and (x["count"] or 0) > 0 else None)(p.picker()), 20)
            time.sleep(0.3)
            p.keys("Enter")
            final = p.wait_settle(20, old_picker_buf=pk and pk["buf"], old_page_buf=None)
        finally:
            p.close()
            with open(os.environ.get("DOCS_SOAK_REPORT") or os.path.join(tempfile.gettempdir(), "docs_soak_report.json"), "w") as fh:
                json.dump({"samples": samples, "failures": failures}, fh, indent=1)
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertTrue(final and final[0] == "page", "Enter no longer opens a page after %d cycles" % SOAK_CYCLES)
        self.assertLessEqual(len(failures), SOAK_CYCLES // 50, failures[:5])
        base = samples[1] if len(samples) > 2 else samples[0]
        last = samples[-1]
        for k, bound in SOAK_BOUND.items():
            with self.subTest(resource=k):
                self.assertLessEqual(last.get(k, 0) - base.get(k, 0), bound,
                                     "%s grew %s -> %s over %d cycles; samples %s" % (
                                         k, base.get(k), last.get(k), SOAK_CYCLES, [x.get(k) for x in samples]))


if __name__ == "__main__":
    unittest.main()
