#!/usr/bin/env python3
"""Real-terminal smoke checks per :Docs entry, in tmux (the UI column).

    docs_ui_smoke.py --entry KEY [--entry KEY ...] [--seed N] [--jobs N]
                     [--timeout S] --out DIR

Each entry gets a fresh nvim (the owner's real config) in a PRIVATE tmux
server (`tmux -L docsui-<pid>-<n>`; never the owner's own server or its
"main" session), at most --jobs (default 3) servers at once, every server
killed (`kill-server`) when its entry ends, on exit and on SIGINT/SIGTERM.
Screen assertions read `tmux capture-pane`; state checks ask the nvim over
its --listen socket (test_navigation.Pane's helper). Every wait is bounded.

  ui.open         :Docs <key> (a book: :Docs books, its title, Enter) shows
                  the entry's picker (or its page)
  ui.up           ctrl-g in that first picker goes up to the menu it came from
                  (Docs> / Books>)
  ui.type         typing part of a row's label filters the picker to it
  ui.descend      Enter on the typed row, level after level, opens a page
                  (a version picker takes a release already on disk; a
                  "build / download?" question is declined, never answered)
  ui.page         the page shows text (buffer lines and on screen)
  ui.preview      a picker with a preview pane shows text in it (the leaf
                  list when it has one; :DocsGrep always)
  ui.back         ctrl-g on the page reopens the leaf picker with the query
                  that was typed in it
  ui.grep         :DocsGrep from the page, a known name (the entry's oracle
                  names that the docs document, else a word of the page):
                  rows, the preview shows the hit, Enter opens a page, ctrl-g
                  returns to the search with its query
  ui.file         :DocsFile from the page, a word of the page's title: rows,
                  Enter opens a page
  ui.symbol       :DocsSymbol from the page, a known name: rows, Enter opens
  ui.src          where the entry has a source tree on disk: its version menu's
                  Explore source opens the tree's files picker, a file opens,
                  gd lands on the definition (test_navigation.explore_source),
                  ctrl-g goes back to the menu, :q in the source window does not
                  quit
  ui.quit         :qa! exits nvim
  ui.errors       no Lua error (E5108 / "Error executing" / traceback) on screen
                  at any step

Result: <out>/<slug>.json, column "UI" (docs_check_common.py).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
import docs_check_common as K  # noqa: E402
import test_navigation as tn  # noqa: E402  (Pane, pick_row, explore_source, helpers)
import docs_src_invariants as SI  # noqa: E402  (trees_for, listed_versions, oracle_projects)
DV = K.DV

TOOL = "docs_ui_smoke"
ERR_RX = re.compile(r"E5108|Error executing|stack traceback|E\d{2,4}: .*(nil value|attempt to)")
_N = [0]
_NLOCK = threading.Lock()
SERVERS = set()
_SLOCK = threading.Lock()


def UI_TMP():
    """Short-lived files of a run (sockets, stubs, scratch files): on disk, not
    in RAM-backed /tmp (DOCS_UI_TMP, default ~/Scratch/docs/sweep/t)."""
    d = os.environ.get("DOCS_UI_TMP") or os.path.expanduser("~/Scratch/docs/sweep/t")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return d


def p_is_dir(d):
    return os.path.isdir(d)


def server_socket(name):
    return os.path.join(os.environ.get("TMUX_TMPDIR") or "/tmp", "tmux-%d" % os.getuid(), name)


def kill_server(name):
    try:
        subprocess.run(["tmux", "-L", name, "kill-server"], capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.unlink(server_socket(name))  # tmux leaves its socket file behind
    except OSError:
        pass


def kill_servers():
    with _SLOCK:
        names = list(SERVERS)
    for s in names:
        kill_server(s)
    # any server of this process (one being started while we stop included)
    d = os.path.dirname(server_socket("x"))
    try:
        for x in os.listdir(d):
            if x.startswith("docsui-%d-" % os.getpid()):
                kill_server(x)
    except OSError:
        pass


K.CLEANUPS.append(kill_servers)


class PrivPane(tn.Pane):
    """test_navigation.Pane on a private tmux server (`tmux -L`)."""

    def __init__(self, tag, tmp, width=220, height=55, env=None):
        with _NLOCK:
            _N[0] += 1
            n = _N[0]
        self.server = "docsui-%d-%d" % (os.getpid(), n)
        self.name = "ui"
        self.sock = os.path.join(tmp, "%s.sock" % self.server)
        self.helper = os.path.join(tmp, "nav_helper.lua")
        if not os.path.exists(self.helper):
            with open(self.helper, "w") as fh:
                fh.write(tn.HELPER)
        with _SLOCK:
            SERVERS.add(self.server)
        # nothing may open on the owner's desktop: no DISPLAY, a BROWSER that
        # does nothing, xdg-open & co. stubbed first on PATH, vim.ui.open stubbed
        stub = os.path.join(tmp, "stubbin")
        os.makedirs(stub, exist_ok=True)
        self.opened_log = os.path.join(tmp, "opened.log")
        for exe in ("xdg-open", "gio", "open", "sensible-browser", "x-www-browser", "firefox", "evince", "zathura",
                    "okular", "eog", "display", "feh", "wslview"):
            f = os.path.join(stub, exe)
            with open(f, "w") as fh:
                fh.write("#!/bin/sh\necho \"%s $*\" >> %s\nexit 0\n" % (exe, shlex.quote(self.opened_log)))
            os.chmod(f, 0o755)
        e = dict(env or {})
        e["PATH"] = stub + ":" + e.get("PATH", os.environ.get("PATH", ""))
        envs = " ".join("%s=%s" % (k, shlex.quote(v)) for k, v in sorted(e.items()))
        uiopen = ("lua vim.ui.open = function(p) local f = io.open(%s, 'a'); if f then f:write('vim.ui.open ' .. "
                  "tostring(p) .. '\\n'); f:close() end; return { wait = function() return { code = 0 } end }, nil end"
                  % json.dumps(self.opened_log))
        cmd = ("env -u DISPLAY -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS BROWSER=true %s %s nvim --cmd %s --listen %s; "
               "echo NVIM-EXITED; sleep 600" % (envs, " ".join(K.LAUNCH), shlex.quote(uiopen), self.sock))
        K.wait_mem(3072, "nvim in tmux")
        subprocess.run(["tmux", "-L", self.server, "-f", "/dev/null", "new-session", "-d", "-s", self.name,
                        "-x", str(width), "-y", str(height), "-c", os.path.expanduser("~"), cmd], check=True)
        t0 = time.monotonic()
        while not os.path.exists(self.sock) and time.monotonic() - t0 < 60:
            if "NVIM-EXITED" in self.screen():
                break
            time.sleep(0.1)
        time.sleep(1.0)
        for _ in range(10):
            if self.expr("luaeval('dofile(\"%s\")')" % self.helper) == "ok":
                break
            time.sleep(1.0)

    def _t(self):
        return ["tmux", "-L", self.server]

    def close(self):
        kill_server(self.server)
        with _SLOCK:
            SERVERS.discard(self.server)
        try:
            os.unlink(self.sock)
        except OSError:
            pass

    def alive(self):
        return subprocess.run(self._t() + ["has-session", "-t", self.name], capture_output=True).returncode == 0 \
            and os.path.exists(self.sock) and "NVIM-EXITED" not in self.screen()

    def keys(self, *k, literal=False):
        args = self._t() + ["send-keys", "-t", self.name]
        if literal:
            args.append("-l")
        subprocess.run(args + ["--"] + list(k), capture_output=True)

    def screen(self, esc=False):
        a = self._t() + ["capture-pane", "-p", "-t", self.name]
        if esc:
            a.insert(4, "-e")
        return blank_left_of_box(subprocess.run(a, capture_output=True, text=True).stdout)


_ESC = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def blank_left_of_box(text):
    """Blank what the window under a floating picker shows left of the box
    (a source file's indent guides "│" broke the picker parser): every
    visible cell before the box's left border becomes a space."""
    lines = text.split("\n")
    col = None
    for ln in lines:
        plain = _ESC.sub("", ln)
        if "╭" in plain:
            col = plain.index("╭")
            break
    if not col:
        return text
    out = []
    for ln in lines:
        res, vis, i = [], 0, 0
        while i < len(ln):
            m = _ESC.match(ln, i)
            if m:
                res.append(m.group(0))
                i = m.end()
                continue
            res.append(" " if vis < col else ln[i])
            vis += 1
            i += 1
        out.append("".join(res))
    return "\n".join(out)


def preview_text(screen):
    """The preview column's text of an fzf-lua box ('' when the box has none)."""
    lines = screen.splitlines()
    top = next((i for i, l in enumerate(lines) if "╭" in l), None)
    if top is None or "┬" not in lines[top]:
        return ""
    out = []
    for l in lines[top + 1:]:
        if "╰" in l:
            break
        parts = l.split("│")
        if len(parts) >= 3:
            out.append(parts[2].strip())
    return "\n".join(x for x in out if x)


def known_names(key, rnd, n=6):
    """Names the entry's docs document (oracle rows found = yes), seeded."""
    _stems, tsvs = SI.oracle_projects(key)
    names = []
    for p in tsvs:
        f = os.path.join(SI.ORACLE_TSV, p + ".tsv")
        with open(f, encoding="utf-8", errors="replace") as fh:
            hdr = fh.readline().rstrip("\n").split("\t")
            i_n = hdr.index("name") if "name" in hdr else 0
            i_f = hdr.index("found") if "found" in hdr else None
            for ln in fh:
                x = ln.rstrip("\n").split("\t")
                if len(x) <= i_n:
                    continue
                if i_f is not None and (len(x) <= i_f or x[i_f] != "yes"):
                    continue
                nm = x[i_n]
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]{3,40}$", nm):
                    names.append(nm)
    names = sorted(set(names))
    rnd.shuffle(names)
    return names[:n]


def book_title(key):
    for f in (os.path.join(DV.ROOT_OUT, "enum.json"),):
        try:
            en = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for b in en.get("books", []):
            if b.get("key") == key:
                return b["title"]
        if key in {h["key"] for h in en.get("hidden", [])} or key in {r.get("key") for r in en.get("root", [])}:
            return None
        for g in (en.get("groups") or {}).values():
            if key in g.get("members", []):
                return None
    return None


class Ctx(object):
    def __init__(self, key, col, p, deadline):
        self.key, self.col, self.p, self.deadline = key, col, p, deadline
        self.ev = {}
        self.stop = None
        self.is_book = False

    def left(self):
        return self.deadline - time.time()

    def errors(self, where):
        s = self.p.screen()
        m = ERR_RX.search(s)
        if m:
            ls = s.splitlines()
            i = next((k for k, l in enumerate(ls) if ERR_RX.search(l)), 0)
            lines = [l.strip() for l in ls[max(0, i - 2):i + 4] if l.strip() and l.strip() != "~"]
            self.col.fail("ui.errors.%s" % where, "Lua error on screen after %s: %s" % (where, " | ".join(lines)[:700]),
                          "viewer")
        if m or "Press ENTER" in s:
            self.p.keys("Enter")
            time.sleep(0.5)
            return bool(m)
        return False


def query_for(row):
    """A typed query that keeps `row`: the first word of its label (≤ 8 chars)."""
    lab = re.split(r"\s{2,}", re.sub(r"^\[[^\]]*\]\s*", "", row))[0]
    w = re.findall(r"[A-Za-z0-9][A-Za-z0-9_.+-]{1,}", lab)
    return (w[0][:8] if w else lab[:6]).strip()


def move_cursor(p, cur, j):
    d = j - (cur or 0)
    for _ in range(abs(d)):
        p.keys("Down" if d > 0 else "Up")
    if d:
        time.sleep(0.3)


def type_and_keep(p, pk, idx):
    """Type a query matching row idx and put the cursor on that row; returns
    (picker, index, query), or (None, idx, query) when typing loses the row
    (the query is cleared again)."""
    want = pk["rows"][idx]
    q = query_for(want)
    if not q:
        return None, idx, ""
    p.type(q)
    pk2 = p.wait_rows(q, 20)
    if pk2:
        j = next((i for i, r in enumerate(pk2["rows"]) if r == want), None)
        if j is not None:
            move_cursor(p, pk2["cursor"], j)
            pk3 = p.picker() or pk2
            pk3["buf"] = pk.get("buf")
            return pk3, j, q
    p.keys("C-u")
    time.sleep(0.4)
    return None, idx, q


def open_entry(c, title):
    p = c.p
    if title:
        p.cmd("Docs books")
        pk = p.wait_picker(45, prompt_has="Books>")
        if not pk:
            return None, "Books menu did not open: %s" % p.evidence(5)
        p.type(title)
        pk = p.wait_rows(title, 20)
        if not pk:
            return None, "book %r not listed: %s" % (title, p.evidence(5))
        old = pk["buf"] if "buf" in pk else p.state().get("buf")
        p.keys("Enter")
        r = p.wait_settle(90, old_picker_buf=old, old_prompt="Books>")
    else:
        p.cmd("Docs " + c.key)
        r = p.wait_settle(90)
    if not r:
        st = p.state()
        if st.get("ft") != "fzf" and st.get("name"):
            r = ("page", st)
    if not r:
        return None, "nothing opened: screen %s; notes %s" % (p.evidence(6), p.notes(3))
    return r, None


def descend(c, first, disk, skip=()):
    """From the entry's first picker: type + Enter to a page. Returns
    (page_state, levels) ; levels = [{prompt, query, row}]"""
    p = c.p
    levels = []
    kind, x = first
    typed_once = False
    for depth in range(8):
        if kind == "page":
            return x, levels
        pk = x
        if not pk.get("rows"):
            c.col.fail("ui.descend.empty", "empty picker %r at depth %d" % (pk.get("prompt"), depth), "viewer")
            return None, levels
        ctx = " ".join([c.key] + [l["row"] or "" for l in levels])
        idx, why = tn.pick_row(pk, disk, ctx, skip)
        if idx is None:
            c.col.count("source_only")
            c.col.notes.append("source-only level %r: %s (not entered: it would clone)" % (pk.get("prompt"), why))
            c.stop = "source-only"
            return None, levels
        pk2, j, q = type_and_keep(p, pk, idx)
        if pk2 is not None:
            if not typed_once:
                c.col.ok()  # ui.type
                typed_once = True
            pk, idx = pk2, j
        else:
            if q:
                c.col.fail("ui.type", "typing %r in %r loses the row %r: %s" % (q, pk["prompt"], pk["rows"][idx],
                                                                              p.evidence(6)), "search")
            q = ""
            move_cursor(p, pk.get("cursor"), idx)
        row = pk["rows"][idx] if idx < len(pk["rows"]) else None
        pv = preview_text(p.screen())
        levels.append({"prompt": pk["prompt"], "query": q, "row": row, "why": why, "buf": pk.get("buf"),
                       "preview": bool(pv), "preview_text": pv[:400]})
        old = p.state().get("buf")
        p.keys("Enter")
        r = p.wait_settle(90, old_picker_buf=old, old_prompt=pk["prompt"], inputs=True)
        if r and r[0] == "input" and re.search(r"Not now|Build them|network|download", p.screen(), re.I):
            p.keys("Escape")
            p.keys("Enter")
            c.col.count("build_prompt_declined")
            c.col.notes.append("the row %r asks to build / download (declined): %s" % (row, why))
            c.stop = "build-prompt"
            return None, levels
        if r and r[0] == "input":
            p.type("map")
            p.keys("Enter")
            r = p.wait_settle(60)
        if not r:
            st = p.state()
            if st.get("ft") != "fzf" and st.get("name"):
                r = ("page", st)
        if c.errors("descend-%d" % depth):
            pass
        if not r:
            c.col.fail("ui.descend.nothing", "Enter on %r in %r opened nothing within 90 s: %s; notes %s" % (
                row, pk["prompt"], p.evidence(6), p.notes(3)), "viewer")
            return None, levels
        kind, x = r
    c.col.fail("ui.descend.depth", "no page within 8 levels: %s" % [(l["prompt"], l["row"]) for l in levels], "viewer")
    return None, levels


def to_page(p):
    return tn.back_to_page(p, 5)


def search(c, cmd, queries, label, need_preview):
    p = c.p
    st = p.wait_page(5) or p.state()
    if st.get("ft") == "fzf":
        to_page(p)
        st = p.state()
    p.cmd(cmd)
    pk = p.wait_picker(40)
    if c.errors(label + "-open"):
        return
    if not pk:
        notes = p.notes(3) or []
        m = next((re.search(r"no symbol index for (\S+)", n) for n in notes if "no symbol index" in n), None)
        if m and (m.group(1) == c.key or c.is_book):
            c.col.count("%s_no_index" % label)
            c.col.notes.append(":%s: %s" % (cmd, m.group(0)))
        elif m:
            c.col.fail("ui.%s.scope" % label, ":%s from a page of %s looks for the set %r: %s" % (
                cmd, c.key, m.group(1), m.group(0)), "search")
        else:
            c.col.fail("ui.%s.open" % label, ":%s from the page opened no picker: %s; notes %s" % (
                cmd, p.evidence(5), notes), "viewer")
        to_page(p)
        return
    pk2, q = None, None
    for q in [x for x in queries if x][:4]:
        p.type(q)
        pk2 = p.wait_rows(q, 30)
        if pk2 and (pk2.get("count") or 0) > 0:
            break
        p.keys("C-u")
        time.sleep(0.4)
        pk2 = None
    if not pk2:
        c.col.fail("ui.%s.rows" % label, ":%s: no rows for any of %s: %s" % (cmd, queries[:4], p.evidence(8)), "search")
        to_page(p)
        return
    c.col.ok()
    if need_preview:
        time.sleep(1.0)
        pv = preview_text(p.screen())
        if not pv.strip():
            c.col.fail("ui.%s.preview" % label, ":%s %r: the preview pane is empty or missing: %s" % (
                cmd, q, p.evidence(8)), "viewer")
        elif q.lower() not in pv.lower():
            c.col.count("%s_preview_without_query" % label)
            c.col.ok()
        else:
            c.col.ok()
    if label == "symbol" and q and q.lower() not in (pk2.get("cursor_text") or "").lower():
        c.col.fail("ui.symbol.first", ":%s %r: the first row %r does not show the name" % (cmd, q, pk2.get("cursor_text")),
                   "search")
    if label in ("symbol", "file") and q:
        # the headless ranking (search.lua _ranked_rows) of the entry's set: its
        # first row should be the one on screen (informational: the picker
        # opened from a page is scoped to that page's set)
        kind = "sym" if label == "symbol" else "file"
        truth = p.lua("vim.json.encode((function() local d = require('config.docs'); "
                      "if not (d._ranked_rows and d._set_scopes(%s)) then return vim.NIL end; "
                      "return (d._ranked_rows(%s, %s, %s) or {})[1] or vim.NIL end)())" % (
                          json.dumps(c.key), json.dumps(kind), json.dumps(c.key), json.dumps(q)))
        if isinstance(truth, str):
            vis = re.sub(r"\x1b\[[0-9;]*m", "", truth).split("\t")[0].strip()[:30]
            shown = (pk2.get("cursor_text") or "")
            if vis and vis[:20] in shown:
                c.col.count("%s_first_row_matches_ranked_rows" % label)
            else:
                c.col.count("%s_first_row_differs_from_ranked_rows" % label)
                c.col.notes.append(":%s %r: on screen %r, _ranked_rows(%s) first %r" % (cmd, q, shown[:80], c.key, vis))
    sel = {"prompt": pk2["prompt"], "query": pk2["query"], "row": pk2.get("cursor_text")}
    p.keys("Enter")
    r = p.wait_settle(45, old_picker_buf=pk.get("buf"), old_page_buf=st.get("buf"), old_prompt=pk["prompt"])
    c.errors(label + "-enter")
    if not r or r[0] != "page":
        c.col.fail("ui.%s.enter" % label, ":%s %r: Enter on %r did not open a page: %s" % (cmd, q, sel["row"], p.evidence(5)),
                   "viewer")
        to_page(p)
        return
    c.col.ok()
    if label == "grep":
        p.keys("C-g")
        pk3 = p.wait_picker(20)
        if pk3 and pk3["prompt"] == sel["prompt"] and pk3["query"] == sel["query"]:
            c.col.ok()
        else:
            c.col.fail("ui.grep.back", "ctrl-g from the hit's page: %s, want the search %r with %r" % (
                pk3 and (pk3["prompt"], pk3["query"]), sel["prompt"], sel["query"]), "viewer")
    to_page(p)


def route_to_source(c, tree, version):
    """:Docs <key> -> the version row of `tree` -> Explore source. True when the
    source picker is up; returns the menu prompt."""
    p = c.p
    p.keys("Escape")
    time.sleep(0.3)
    p.cmd("Docs " + c.key)
    r = p.wait_settle(90)
    prompts = []
    for depth in range(5):
        if not r or r[0] != "picker":
            return None
        pk = r[1]
        rows = pk["rows"]
        prompts.append(pk["prompt"])
        j = next((i for i, x in enumerate(rows) if x.startswith("Explore source")), None)
        if j is None and version:
            v = version
            j = next((i for i, x in enumerate(rows) if (x.split() or [""])[0] in (v, v.lstrip("v"), "v" + v.lstrip("v"))), None)
            if j is None:
                p.type(v)
                pk = p.wait_rows(v, 15) or pk
                rows = pk["rows"]
                j = next((i for i, x in enumerate(rows) if (x.split() or [""])[0] in (v, v.lstrip("v"), "v" + v.lstrip("v"))), None)
        if j is None:
            j = next((i for i, x in enumerate(rows) if re.match(r"^(Source|Explore)", x)), None)
        if j is None:
            return None
        p.select_index(j - (pk.get("cursor") or 0))
        is_src = rows[j].startswith("Explore source")
        old = p.state().get("buf")
        p.keys("Enter")
        if is_src:
            return pk["prompt"]
        r = p.wait_settle(60, old_picker_buf=old, old_prompt=pk["prompt"])
    return None


def src_checks(c, tmp):
    trees = SI.trees_for(c.key)
    if not trees:
        c.col.count("src_not_on_disk")
        return
    def order(t):
        lv = SI.listed_versions(t[0].split("/")[0])
        return (0 if t[1] in lv else 1, lv.index(t[1]) if t[1] in lv else 0)
    srcname, ver, tree = sorted(trees, key=order)[0]
    p = c.p
    menu = route_to_source(c, tree, ver)
    c.errors("explore-source")
    if not menu:
        c.col.fail("ui.src.route", "no route from :Docs %s to the Explore source row of %s: %s" % (
            c.key, ver or srcname, p.evidence(6)), "viewer")
        return
    rec = tn.Rec({"key": c.key, "label": c.key})
    f = tn.explore_source(p, rec, tree, "menu", menu_prompt=menu)
    c.errors("src-gd")
    for k, v in rec.d["checks"].items():
        if v["status"] == "pass":
            c.col.ok()
        elif v["status"] == "fail":
            c.col.fail("ui.%s" % k, "%s: %s" % (srcname, json.dumps(v["evidence"], ensure_ascii=False)[:900]), "viewer")
        else:
            c.col.count("%s_na" % k)
    if not f:
        return
    p.wait(lambda: p.state().get("name") == f, 5)
    p.keys("C-g")
    r = p.wait_settle(15)
    if r and r[0] == "picker" and r[1]["prompt"] == menu:
        c.col.ok()
    else:
        c.col.fail("ui.src.back", "ctrl-g in the source buffer: %s, want the menu %r" % (
            r and (r[0], r[1].get("prompt") if r[0] == "picker" else r[1].get("name")), menu), "viewer")
    # :q in the source window goes back too (does not quit). ctrl-g disarmed
    # the :q hook of that visit (by design), so Explore source again first.
    if not (r and r[0] == "picker" and r[1]["prompt"] == menu):
        c.col.count("src_q_not_run")
        return
    pk = r[1]
    if not tn.goto_row(p, pk, next((x for x in pk["rows"] if x.startswith("Explore source")), "Explore source")):
        c.col.count("src_q_not_run")
        return
    p.keys("Enter")
    if not p.wait_picker(40, not_prompt=menu):
        c.col.count("src_q_not_run")
        return
    rel = os.path.relpath(f, tree)
    p.type(rel)
    p.wait(lambda: (lambda x: x if x and any(y.endswith(rel) for y in x["rows"]) else None)(p.picker()), 15)
    time.sleep(0.5)
    p.keys("Enter")
    if not p.wait(lambda: p.state().get("name") == f, 15):
        c.col.count("src_q_not_run")
        return
    c.errors("src-reopen")
    p.cmd("q")
    time.sleep(2.0)
    if not p.alive():
        c.col.fail("ui.src.q", ":q in the source window quit nvim", "viewer")
        return
    c.errors("src-q")
    s = p.wait(lambda: (lambda x: x if x.get("ft") == "fzf" or x.get("name", "").startswith("docs://") else None)(
        p.state()), 20) or p.state()
    if s.get("ft") == "fzf" or s.get("name", "").startswith("docs://"):
        c.col.ok()
    else:
        c.col.fail("ui.src.q", ":q in the source window left %r (%s): %s" % (s.get("name"), s.get("ft"), p.evidence(5)),
                   "viewer")


def check_entry(key, args, col, deadline):
    rnd = random.Random("%s:%s" % (args.seed, key))
    # a short directory: the nvim --listen socket path must fit in sun_path (108 bytes)
    tmp = tempfile.mkdtemp(prefix="dui", dir=UI_TMP() if p_is_dir(UI_TMP()) else None)
    title = book_title(key)
    p = PrivPane(key, tmp)
    c = Ctx(key, col, p, deadline)
    c.is_book = bool(title) or key == "qemu-internals"
    disk = tn._disk_versions()
    complete = False
    detail = {"server": p.server}
    try:
        if not p.alive():
            col.fail("ui.start", "nvim did not start in the private tmux server: %s" % p.evidence(5), "test")
            return False, detail
        r, err = open_entry(c, title)
        c.errors("open")
        if not r:
            col.fail("ui.open", ":Docs %s: %s" % (title and "books > " + title or key, err), "viewer")
            return False, detail
        col.ok()
        # up from the first picker
        if r[0] == "picker":
            first_prompt = r[1]["prompt"]
            p.keys("C-g")
            up = "Books>" if title else "Docs>"
            rr = p.wait_picker(20, prompt_has=up)
            if rr:
                col.ok()
            else:
                col.fail("ui.up", "ctrl-g in %r does not go up to %r: %s" % (first_prompt, up, p.evidence(5)), "viewer")
            p.keys("Escape")
            time.sleep(0.3)
            r, err = open_entry(c, title)
            if not r:
                col.fail("ui.open.again", "the entry did not reopen: %s" % err, "viewer")
                return False, detail
        skip = set()
        for _try in range(4):
            c.stop = None
            page, levels = descend(c, r, disk, skip)
            if page is not None or c.stop != "build-prompt":
                break
            # a version whose docs are not built: the next version on disk
            vrow = next((l["row"] for l in levels if "version" in (l.get("why") or "")), None)
            if not vrow or vrow in skip:
                break
            skip.add(vrow)
            c.col.notes.append("version %r needs a build; next version tried" % vrow)
            tn.back_to_page(p, 2)
            p.keys("Escape")
            time.sleep(0.3)
            r, err = open_entry(c, title)
            if not r:
                break
        detail["levels"] = [{k: v for k, v in l.items() if k != "buf"} for l in levels]
        if page is None:
            detail["stopped"] = c.stop
            if c.stop == "source-only" and c.left() > 150:
                src_checks(c, tmp)  # a source-only entry: its tree is what it offers
            return bool(c.stop), detail
        col.ok()  # ui.descend
        st = p.state()
        scr = "\n".join(p.evidence(20))
        if st.get("n", 0) >= 2 and re.search(r"[A-Za-z]{3}", scr):
            col.ok()
        else:
            col.fail("ui.page", "the page shows no text: %s (%s lines)" % (p.evidence(5), st.get("n")), "viewer")
        detail["page"] = {"name": st.get("name"), "src": st.get("src"), "first": (st.get("first") or "")[:120]}
        leaf = levels[-1] if levels else None
        if leaf:
            if leaf["preview"]:
                col.ok()  # ui.preview (leaf)
            else:
                col.count("leaf_without_preview_pane")
            # ui.back: ctrl-g on the page -> the leaf picker, with its query
            p.keys("C-g")
            pk = p.wait_picker(20)
            if pk and pk["prompt"] == leaf["prompt"] and (pk["query"] or "") == (leaf["query"] or ""):
                col.ok()
            else:
                col.fail("ui.back", "ctrl-g on the page: %s, want %r with query %r" % (
                    pk and (pk["prompt"], pk["query"]), leaf["prompt"], leaf["query"]), "viewer")
            if pk:
                p.keys("Escape")
                time.sleep(0.4)
            if not p.wait_page(8):
                to_page(p)
        if c.left() < 120:
            col.notes.append("time budget: searches and source not run")
            return False, detail
        names = known_names(key, rnd)
        word = tn.page_word(st, p)
        detail["names"] = names
        search(c, "DocsGrep", names + [word, "the"], "grep", True)
        # a document's name: the page buffer's name, the leaf row, the title
        base = re.sub(r"\.\w+$", "", os.path.basename(st.get("name") or ""))
        fq = re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", base)[:1]
        fq += [w for w in re.findall(r"[A-Za-z][A-Za-z0-9_]{3,}", (leaf and leaf["row"] or "") + " " +
                                     (st.get("first") or ""))[:3]]
        search(c, "DocsFile", [w[:12] for w in fq] + [word], "file", False)
        search(c, "DocsSymbol", names + [word], "symbol", False)
        if c.left() > 150:
            src_checks(c, tmp)
        else:
            col.notes.append("time budget: source not run")
        # quit
        p.keys("Escape")
        time.sleep(0.3)
        p.cmd("qa!")
        ok = p.wait(lambda: "NVIM-EXITED" in p.screen(), 20)
        if ok:
            col.ok()
        else:
            col.fail("ui.quit", ":qa! did not exit nvim: %s" % p.evidence(5), "viewer")
        complete = True
        return complete, detail
    finally:
        p.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = K.base_args("Real-terminal :Docs smoke checks per entry (tmux)", jobs=3, timeout=1100)
    for a in ap._actions:
        if a.dest == "entry":
            a.required = False
    ap.add_argument("--entries", help="comma list: the error SWEEP (docs_ui_sweep.py) of these entries, one at a time")
    ap.add_argument("--venv", nargs="?", const=os.path.expanduser("~/Scratch/docs/sweep/plainvenv"), default=None,
                    help="sweep with this venv first on PATH and VIRTUAL_ENV set (default ~/Scratch/docs/sweep/plainvenv, "
                         "a venv without bs4: python3 -m venv DIR)")
    ap.add_argument("--allow-clone", action="store_true", help="sweep: Explore source may clone a tree not on disk")
    args = ap.parse_args(argv)
    if args.entries:
        import docs_ui_sweep as SW
        args.entry = [x.strip() for x in args.entries.split(",") if x.strip()]
        if args.timeout == 1100:
            args.timeout = 3600
        args.jobs = 1  # one at a time
        if args.venv:
            args.venv = os.path.abspath(args.venv)
            if not os.access(os.path.join(args.venv, "bin", "python"), os.X_OK):
                ap.error("--venv %s is not a venv (no bin/python): python3 -m venv %s" % (args.venv, args.venv))
            args.out = os.path.join(args.out, "venv")
        if not shutil.which("tmux"):
            return 2
        K.setup_token("uisweep")
        os.makedirs(args.out, exist_ok=True)
        rc = K.run_entries(args, "docs_ui_sweep", "UI", SW.sweep_entry)
        print(SW.table(args.out, args.entry, args.venv))
        return rc
    if not args.entry:
        ap.error("--entry or --entries is required")
    if not shutil.which("tmux"):
        print("tmux not installed", file=sys.stderr)
        return 2
    K.setup_token("uismoke")
    os.makedirs(os.path.join(args.out, ".work"), exist_ok=True)
    return K.run_entries(args, TOOL, "UI", check_entry)


if __name__ == "__main__":
    sys.exit(main())
