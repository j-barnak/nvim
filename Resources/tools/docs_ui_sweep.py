"""The error sweep (docs_ui_smoke.py --entries a,b,... [--venv [DIR]]): every
user-reachable action of an entry in a REAL nvim (the owner's config, a
private tmux server, one entry at a time), and after every action the
messages (:messages), v:errmsg, vim.notify at ERROR level and the screen are
read: an E-number, "Error", a traceback, "nil value" or a "Press ENTER"
prompt is a failure of that action.

Per entry:
  menu    :Docs <key>, then every row of every level (menus: every row;
          version pickers: the two newest releases whose docs are on disk;
          long page lists: the first rows and the last), Enter on each with
          the preview read first; a page: text, ctrl-g back to its picker,
          :q (nvim must stay up); a picker: ctrl-g back up, then its rows
  source  every Explore source row reached at those versions whose tree is
          on disk (a tree not on disk is reported, never cloned unless
          --allow-clone): the files picker, a file, gd, gr, hover,
          :SrcSubmodules, ctrl-g back to the menu, Explore source again and
          :q in the source window; for Linux :KernelCompileDb cancel
  search  :DocsGrep / :DocsFile / :DocsSymbol, scoped (<set>) and global
          (!), a few queries each: rows, preview, Enter, ctrl-g back
  python  :DocsPython and :DocsPython <pkg> (pydoc entry)
  lsp     a scratch file of the entry's language: :DocsLsp on, <leader>dk
          and <leader>dd on a known name, :DocsLsp off
--venv DIR runs nvim with DIR/bin first on PATH and VIRTUAL_ENV=DIR (default
<scratch>/plainvenv: a venv without bs4).

Result: <out>/<slug>.json (column "UI": a failure per failing action, the
action list in detail.actions), <out>/venv/<slug>.json for --venv, and a
pass/fail table on stdout.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

import docs_check_common as K

import docs_ui_smoke as UI
import docs_src_invariants as SI
import test_navigation as tn

ALIAS = {"linux": "kernel"}
SET_OF = {"kernel": "linux"}
MAX_DEPTH = 4
MAX_MENU = 14
LIST_ROWS = 3
SCRATCH_SRC = {
    "qemu": ("c", '#include "exec/memory.h"\nvoid f(MemoryRegion *mr) {\n    memory_region_init_io(mr, 0, 0, 0, "x", 4);\n}\n',
             "memory_region_init_io"),
    "kernel": ("c", "#include <linux/slab.h>\nvoid *f(void) {\n    return kmalloc(16, GFP_KERNEL);\n}\n", "kmalloc"),
    "gdb": ("py", "import gdb\n\ngdb.execute(\"info registers\")\n", "execute"),
    "pydoc": ("py", "import os\n\nos.path.join(\"a\", \"b\")\n", "join"),
    "libafl": ("rs", "use libafl::fuzzer::StdFuzzer;\nfn main() { let _f: Option<StdFuzzer<(), (), (), ()>> = None; }\n",
               "StdFuzzer"),
    "aflpp": ("c", "#include \"afl-fuzz.h\"\nvoid f(afl_state_t *afl) {\n    afl_state_init(afl, 0);\n}\n", "afl_state_init"),
    "nyx": ("c", "#include \"nyx.h\"\nvoid f(void) {\n    kAFL_hypercall(0, 0);\n}\n", "kAFL_hypercall"),
}
PY_PKGS = ["angr", "json"]  # (pwntools is not installed for the system python)
SWEEP_HELPER = r'''
_SWEEP = _SWEEP or { notes = {} }
if not _SWEEP.wrapped then
  _SWEEP.wrapped = true
  local orig = vim.notify
  vim.notify = function(m, l, o)
    table.insert(_SWEEP.notes, { msg = tostring(m), level = l or vim.log.levels.INFO })
    if #_SWEEP.notes > 300 then table.remove(_SWEEP.notes, 1) end
    return orig(m, l, o)
  end
end
if not _SWEEP.uiopen then
  _SWEEP.uiopen = true
  _SWEEP.opened = {}
  vim.ui.open = function(p) table.insert(_SWEEP.opened, tostring(p)); return { wait = function() return { code = 0 } end }, nil end
end
function _SWEEP.take()
  local ok, m = pcall(vim.api.nvim_exec2, "messages", { output = true })
  local out = { messages = ok and m.output or "", errmsg = vim.v.errmsg, notes = _SWEEP.notes }
  _SWEEP.notes = {}
  vim.v.errmsg = ""
  pcall(vim.cmd, "messages clear")
  return vim.json.encode(out)
end
return "ok"
'''
SKIP_ACTION = re.compile(r"^\W*(Render every|Update|Rebuild|Refresh|Build |Download|Fetch )", re.I)
BAD = re.compile(r"\bE\d{2,4}:|\bError\b|stack traceback|nil value|Press ENTER|traceback", re.I)


def settle(p, before, timeout=90, inputs=True):
    """After Enter in picker `before`: a new picker (another prompt, row set
    or terminal buffer: fzf-lua may reuse its buffer and a level may keep its
    prompt) or a page; None when nothing changed in time."""
    sig0 = (before.get("prompt"), before.get("total"), tuple((before.get("rows") or [])[:3]), before.get("buf"))
    t0 = time.monotonic()
    time.sleep(0.5)
    while time.monotonic() - t0 < timeout:
        st = p.state()
        if inputs and st.get("mode", "").startswith("c") and st.get("ft") != "fzf":
            return ("input", {"screen": p.evidence(3)[-1:]})
        if st.get("ft") == "fzf":
            pk = p.picker()
            if pk and pk["count"] is not None:
                sig = (pk["prompt"], pk["total"], tuple(pk["rows"][:3]), st.get("buf"))
                if sig != sig0 and not (sig[0] == sig0[0] and sig[3] == sig0[3] and pk.get("query")):
                    time.sleep(0.4)
                    pk2 = p.picker() or pk
                    pk2["buf"] = st.get("buf")
                    return ("picker", pk2)
        elif (st.get("name", "").startswith("docs://") or st.get("dir") or st.get("name")) and (
                st.get("n", 0) > 1 or st.get("first")):
            # (not the moment between two pickers: still no picker a beat later)
            time.sleep(1.2)
            st2 = p.state()
            if st2.get("ft") != "fzf" and st2.get("buf") == st.get("buf"):
                return ("page", st2)
            continue
        time.sleep(0.3)
    return None


def _norm(r):
    return re.sub(r"\s+", " ", (r or "").replace("✓", "")).strip()


def goto(p, pk, label):
    """tn.goto_row, tolerant of the marks and spacing a row gains between
    visits (a version row's ✓ once its docs are on disk)."""
    if tn.goto_row(p, pk, label):
        return True
    want = _norm(label)
    cur = p.picker() or pk
    for i, r in enumerate(cur["rows"]):
        if _norm(r) == want or (want.split()[:1] == _norm(r).split()[:1] and tn.is_version_picker(cur)):
            return bool(tn.goto_row(p, cur, r))
    p.keys("C-u")
    time.sleep(0.3)
    q = want.split()[0] if want else ""
    if q:
        p.type(q)
        cur = p.wait_rows(q, 10) or p.picker() or cur
        for i, r in enumerate(cur["rows"]):
            if _norm(r) == want or (want.split()[:1] == _norm(r).split()[:1] and tn.is_version_picker(cur)):
                return bool(tn.goto_row(p, cur, r))
    return False


class Sweep(object):
    def __init__(self, key, col, p, deadline, tmp, allow_clone, venv):
        self.key, self.col, self.p, self.deadline, self.tmp = key, col, p, deadline, tmp
        self.allow_clone, self.venv = allow_clone, venv
        self.actions = []
        self.helper = os.path.join(tmp, "sweep_helper.lua")
        with open(self.helper, "w") as fh:
            fh.write(SWEEP_HELPER)
        self.load_helper()

    def load_helper(self):
        for _ in range(5):
            if self.p.expr("luaeval('dofile(\"%s\")')" % self.helper) == "ok":
                return
            time.sleep(1)

    def left(self):
        return self.deadline - time.time()

    # ── errors after an action ──
    def take(self):
        e = self.p.lua("_SWEEP.take()") or {}
        scr = self.p.screen()
        bad = []
        for ln in (e.get("messages") or "").splitlines():
            if BAD.search(ln):
                bad.append("message: " + ln.strip()[:300])
        if e.get("errmsg"):
            bad.append("v:errmsg: " + e["errmsg"][:300])
        for n in e.get("notes") or []:
            if (n.get("level") or 0) >= 4 or re.search(r"stack traceback|nil value|E5108", n.get("msg") or ""):
                bad.append("notify(%s): %s" % (n.get("level"), (n.get("msg") or "")[:400]))
        lines = scr.splitlines()
        for i, ln in enumerate(lines):
            tail = i >= len(lines) - 4
            # (the message area: the last lines, starting at column 0, not a
            # page's text in a split or under a picker)
            msg_line = tail and "│" not in ln and re.match(r"^(E\d{2,4}:|Error\b|\S.*\bE\d{2,4}: )", ln)
            if re.search(r"Press ENTER|stack traceback|E5108|nil value|Error executing", ln) or msg_line:
                ctx = ""
                if "Press ENTER" in ln:
                    # the message that caused the prompt: the lines above it
                    ctx = " <= " + " / ".join(x.strip()[:160] for x in lines[max(0, i - 4):i] if x.strip() and x.strip() != "~")
                bad.append("screen: " + ln.strip()[:200] + ctx)
        if re.search(r"Press ENTER|-- More --", scr):
            self.p.keys("Enter")
            time.sleep(0.4)
            self.p.lua("_SWEEP.take()")
        seen, out = set(), []
        for b in bad:
            if b not in seen:
                seen.add(b)
                out.append(b)
        return out

    def record(self, aid, ok=True, why="", errors=None, owner="viewer"):
        errors = self.take() if errors is None else errors
        good = ok and not errors
        self.actions.append({"action": aid, "ok": good, "why": why, "errors": errors[:8], "owner": owner})
        tn_mark = "PASS" if good else "FAIL"
        UI.DV.log("sweep %s%s %s %s %s" % (self.key, " (venv)" if self.venv else "", tn_mark, aid[:110],
                                           ("" if good else "| " + (why or "") + " " + " | ".join(errors[:2]))[:300]))
        return good

    # ── state ──
    def ensure_alive(self):
        if self.p.alive():
            return True
        self.record("nvim-restart", False, "nvim had exited; restarted")
        self.p.close()
        self.p = UI.PrivPane(self.key, self.tmp, env=self.venv_env())
        self.load_helper()
        return self.p.alive()

    def venv_env(self):
        if not self.venv:
            return None
        return {"VIRTUAL_ENV": self.venv, "PATH": os.path.join(self.venv, "bin") + ":" + os.environ.get("PATH", "")}

    def reset(self):
        p = self.p
        self.ensure_alive()
        for _ in range(3):
            if p.state().get("ft") == "fzf":
                p.keys("Escape")
                time.sleep(0.3)
        p.keys("Escape")
        p.cmd("silent! only | enew")
        time.sleep(0.3)
        self.p.lua("_SWEEP.take()")
        self.p.lua("vim.json.encode((function() _SWEEP.opened = {} return 1 end)())")

    def nav(self, route, start=None):
        """Fresh: :Docs <key> (or `start`), then Enter each row of `route`.
        Returns ('picker', pk) / ('page', st) / (None, why)."""
        p = self.p
        self.reset()
        p.cmd(start or ("Docs " + self.key))
        r = p.wait_settle(90)
        for i, label in enumerate(route):
            if not r or r[0] != "picker":
                return None, "route broke before %r: %s" % (label, r and r[0])
            pk = r[1]
            if not goto(p, pk, label):
                return None, "row %r not in %r" % (label, pk["prompt"])
            pk = dict(p.picker() or pk, buf=p.state().get("buf"))
            p.keys("Enter")
            r = settle(p, pk)
            if r and r[0] == "input":
                return None, "an input prompt on the route at %r" % label
        if not r:
            st = p.state()
            if st.get("ft") != "fzf" and st.get("name"):
                return "page", st
            return None, "nothing opened: %s" % p.evidence(4)
        return r

    # ── menus ──
    def choose(self, pk, has_preview=False):
        rows = [r for r in pk["rows"] if r]
        if tn.is_version_picker(pk):
            # the newest release and one older, preferring ones whose docs
            # (✓) or source tree are on disk
            disk = tn._disk_versions()
            srcv = {v for _n, v, _d in SI.trees_for(self.key) if v}
            def first(r):
                return (r.split() or [""])[0]
            pick = [r for r in rows if "✓" in r]
            pick += [r for r in rows if r not in pick and (tn.version_on_disk(r, disk) or first(r) in srcv)]
            pick += [r for r in rows if r not in pick]
            return pick[:2]
        if has_preview or (pk.get("total") or len(rows)) > 30:
            # a list of pages (it previews them), not a menu: a sample
            return rows[:LIST_ROWS] + rows[-1:]
        return rows[:MAX_MENU]

    def walk(self, route, depth=0):
        if self.left() < 120:
            self.col.notes.append("time budget reached at %s" % "/".join(route))
            return
        r = self.nav(route)
        if not r or r[0] != "picker":
            if route:
                self.record("/".join(route) + " [reopen]", False, "could not reach the level again: %s" % (r and r[1]))
            return
        pk = r[1]
        time.sleep(0.8)
        rows = self.choose(pk, "┬" in self.p.screen())
        for label in rows:
            if self.left() < 120:
                return
            aid = "/".join([re.split(r"\s{2,}", x)[0][:40] for x in route + [label]])
            if SKIP_ACTION.match(label):
                self.actions.append({"action": aid, "ok": None, "why": "batch action, not run (renders/builds/updates "
                                     "everything in the background)", "errors": []})
                self.col.count("batch_rows_skipped")
                continue
            self._descend = False
            self.with_retry(aid, lambda: self.row(route, label, pk, depth, aid))
            if self._descend:
                self.walk(route + [label], depth + 1)

    def with_retry(self, aid, fn):
        """Run one row's actions; when one fails without a Lua error (a set
        swapped mid-check by a parallel build, a slow redraw), run it once
        more and keep the second result. A Lua error is never retried away."""
        n0 = len(self.actions)
        fn()
        failed = [x for x in self.actions[n0:] if x["ok"] is False]
        if failed and not any(x["errors"] for x in failed) and self.left() > 150:
            first = self.actions[n0:]
            del self.actions[n0:]
            UI.DV.log("sweep %s: retrying %s once" % (self.key, aid[:100]))
            fn()
            for x in self.actions[n0:]:
                x["retried"] = True
            if any(x["ok"] is False for x in self.actions[n0:]):
                self.col.notes.append("%s failed twice (retried once)" % aid[:120])

    def row(self, route, label, pk, depth, aid):
        if label.startswith(("Explore source", "Browse source")):
            # a source tree: its own flow (ctrl-g in a source file goes
            # back to THIS menu, by design)
            return self.explore(route, label, pk["prompt"], aid)
        r0 = self.nav(route) if route or True else None
        if not r0 or r0[0] != "picker":
            self.record(aid, False, "level not reachable: %s" % (r0 and r0[1]))
            return
        pk0 = r0[1]
        if not goto(self.p, pk0, label):
            self.record(aid, False, "row not found in %r" % pk0["prompt"], owner="test")
            return
        time.sleep(0.6)
        pv = UI.preview_text(self.p.screen())
        before = dict(self.p.picker() or pk0, buf=self.p.state().get("buf"))
        self.p.keys("Enter")
        r = settle(self.p, before)
        if r and r[0] == "input":
            scr = self.p.screen()
            self.p.keys("Escape")
            time.sleep(0.3)
            self.p.keys("Enter")
            self.record(aid, True, "input / build prompt declined: %s" % [l for l in scr.splitlines() if l.strip()][-3:])
            return
        if not r:
            st = self.p.state()
            if st.get("ft") != "fzf" and st.get("name"):
                r = ("page", st)
        if not r:
            opened = self.p.lua("vim.json.encode((function() local o = _SWEEP.opened or {}; _SWEEP.opened = {}; "
                                "return o end)())") or []
            if opened:
                # an external page (a web site): vim.ui.open, stubbed here, by design
                self.record(aid + " [vim.ui.open]", True, "opened externally: %s" % opened[-1][:200])
                return
            self.record(aid, False, "Enter opened nothing within 90 s: %s; notes %s" % (self.p.evidence(4), self.p.notes(2)))
            return
        kind, x = r
        if kind == "page":
            txt = "\n".join(self.p.evidence(20))
            ok = ((x.get("n", 0) >= 2 or (x.get("first") or "").strip() != "") and re.search(r"[A-Za-z]{3}", txt) is not None)
            self.record(aid + " [open page]", ok, "" if ok else "empty page: %s" % self.p.evidence(4))
            # ctrl-g back
            self.p.keys("C-g")
            b = self.p.wait_picker(45)
            ok = bool(b) and b["prompt"] == pk0["prompt"]
            self.record(aid + " [ctrl-g]", ok, "" if ok else "ctrl-g: %s, want %r" % (b and b["prompt"], pk0["prompt"]))
            # :q from the page
            if b:
                self.p.keys("Escape")
                time.sleep(0.4)
                tn.back_to_page(self.p, 5)
            self.p.cmd("q")
            time.sleep(1.5)
            alive = self.p.alive()
            self.record(aid + " [:q]", alive, "" if alive else ":q on the page quit nvim")
            if pv == "" and "┬" in "":
                pass
        else:
            self.record(aid + " [open picker]", True)
            self.p.keys("C-g")
            b = self.p.wait_picker(45)
            ok = bool(b) and b["prompt"] == pk0["prompt"]
            self.record(aid + " [ctrl-g]", ok, "" if ok else "ctrl-g: %s, want %r" % (b and b["prompt"], pk0["prompt"]))
            self._descend = depth + 1 < MAX_DEPTH

    # ── Explore source ──
    def explore(self, route, label, menu_prompt, aid):
        with K.ls_lock():
            try:
                self._explore(route, label, menu_prompt, aid)
            finally:
                # stop the tree's server before the lock goes (one at a time)
                self.p.lua("vim.json.encode((function() for _, c in ipairs(require('config.src_lsp').clients()) do "
                           "c:stop(true) end return 1 end)())")
                time.sleep(1)

    def _explore(self, route, label, menu_prompt, aid):
        ver = None
        for r in route:
            t = (r.split() or [""])[0]
            if re.match(r"^(v?\d|llvmorg|gdb-|release)", t) or t in ("master", "main"):
                ver = t
        trees = SI.trees_for(self.key) + (SI.trees_for("qemu") if False else [])
        tree = None
        for srcname, v, d in trees:
            if v and ver and v in (ver, ver.lstrip("v"), "v" + ver.lstrip("v")):
                tree = d
        if not tree and len(trees) == 1 and trees[0][1] is None:
            tree = trees[0][2]
        browse = label.startswith("Browse source")  # an installed package (site-packages), not a clone
        if not tree and not browse and not self.allow_clone:
            self.actions.append({"action": aid, "ok": None, "why": "not on disk (version %s): not cloned" % ver,
                                 "errors": []})
            self.col.count("explore_not_on_disk")
            return
        r = self.nav(route)
        if not r or r[0] != "picker" or not goto(self.p, r[1], label):
            self.record(aid, False, "menu not reachable")
            return
        self.p.keys("Enter")
        pk = self.p.wait_picker(120, not_prompt=menu_prompt)
        if not self.record(aid + " [files picker]", bool(pk), "" if pk else "no files picker: %s" % self.p.evidence(5)):
            return
        if not tree and browse:
            # the files picker's cwd is the package; open its first file
            tree = os.path.normpath(self.p.lua("vim.json.encode(vim.fn.getcwd())") or "/")
            pk2 = self.p.picker() or {}
            first = next((r for r in pk2.get("rows", []) if re.search(r"\.py$", r)), None)
            if not first:
                self.p.type("__init__.py")
                pk2 = self.p.wait_rows("__init__.py", 15) or self.p.picker() or {}
                first = next((r for r in pk2.get("rows", []) if re.search(r"\.py$", r)), None)
                self.p.keys("C-u")
                time.sleep(0.4)
            if not first:
                self.record(aid + " [open file]", False, "no .py row in the files picker: %s" % pk2.get("rows", [])[:5])
                return
            rel = first.split()[-1]
        elif not tree:
            return
        else:
            rel = tn.pick_source_file(tree)
        self.p.type(rel)
        self.p.wait(lambda: (lambda x: x if x and any(y.endswith(rel) for y in x["rows"]) else None)(self.p.picker()), 20)
        time.sleep(0.5)
        self.p.keys("Enter")
        want = os.path.join(tree, rel)
        st = self.p.wait(lambda: (lambda s: s if s.get("name") == want or (browse and s.get("name", "").endswith("/" + rel))
                                  else None)(self.p.state()), 30)
        if st and browse:
            want = st.get("name")
        if not self.record(aid + " [open file]", bool(st), "" if st else "%s did not open" % rel):
            return
        time.sleep(3)
        cs = tn.call_site(want)
        if cs:
            dline, cline, ccol, name = cs
            self.p.lua("_NAV.setcur(%d, %d)" % (cline, ccol))
        for keys, what in ((("g", "d"), "gd"), (("g", "r"), "gr"), (("Space", "k"), "hover")):
            if cs:
                self.p.lua("_NAV.setcur(%d, %d)" % (cline, ccol))
            self.p.keys(*keys)
            time.sleep(6)
            self.record(aid + " [%s]" % what, True)
            for _ in range(2):
                if self.p.state().get("ft") == "fzf":
                    self.p.keys("Escape")
                    time.sleep(0.4)
            self.p.keys("Escape")
            if self.p.state().get("name") != want:
                self.p.cmd("buffer " + want.replace(" ", "\\ "))
                time.sleep(0.5)
        self.p.cmd("SrcSubmodules")
        time.sleep(3)
        self.record(aid + " [:SrcSubmodules]", True)
        for _ in range(2):
            if self.p.state().get("ft") == "fzf":
                self.p.keys("Escape")
                time.sleep(0.4)
        if self.key == "kernel":
            self.p.cmd("buffer " + want.replace(" ", "\\ "))
            self.p.cmd("KernelCompileDb cancel")
            time.sleep(2)
            self.record(aid + " [:KernelCompileDb cancel]", True)
        self.p.cmd("buffer " + want.replace(" ", "\\ "))
        time.sleep(0.5)
        self.p.keys("C-g")
        b = self.p.wait_picker(45)
        ok = bool(b) and b["prompt"] == menu_prompt
        self.record(aid + " [ctrl-g]", ok, "" if ok else "ctrl-g from the source: %s, want %r" % (b and b["prompt"], menu_prompt))
        # Explore source again, a file, :q in the source window
        reached = False
        if b and goto(self.p, b, label):
            self.p.keys("Enter")
            if self.p.wait_picker(60, not_prompt=menu_prompt):
                self.p.type(rel)
                time.sleep(2)
                self.p.keys("Enter")
                if self.p.wait(lambda: self.p.state().get("name") == want, 20):
                    reached = True
                    self.p.cmd("q")
                    time.sleep(2)
                    alive = self.p.alive()
                    s = self.p.wait(lambda: (lambda x: x if x.get("ft") == "fzf" else None)(self.p.state()), 15) if alive else None
                    self.record(aid + " [:q]", alive and bool(s), "" if (alive and s) else
                                (":q quit nvim" if not alive else ":q left %r, not the menu" % self.p.state().get("name")))
        if not reached:
            self.record(aid + " [:q]", False, "could not open Explore source + the file again for the :q check: %s"
                        % self.p.evidence(4), owner="test")

    # ── search ──
    def search(self, queries):
        sset = SET_OF.get(self.key, self.key)
        for cmd in ("DocsGrep %s" % sset, "DocsGrep!", "DocsFile %s" % sset, "DocsFile!", "DocsSymbol %s" % sset,
                    "DocsSymbol"):
            for q in queries[:2]:
                if self.left() < 90:
                    return
                aid = "search/:%s %s" % (cmd, q)
                self.reset()
                self.p.cmd(cmd)
                pk = self.p.wait_picker(40)
                if not pk:
                    self.record(aid, False, "no picker: %s; notes %s" % (self.p.evidence(3), self.p.notes(2)))
                    break
                self.p.type(q)
                pk2 = self.p.wait_rows(q, 30)
                if not pk2:
                    self.record(aid, True, "no rows (not an error by itself)")
                    self.col.count("search_no_rows")
                    continue
                time.sleep(0.8)
                pv = UI.preview_text(self.p.screen())
                old = self.p.state().get("buf")
                self.p.keys("Enter")
                r = self.p.wait_settle(45, old_picker_buf=old, old_prompt=pk2["prompt"])
                ok = bool(r) and r[0] == "page"
                self.record(aid, ok, "" if ok else "Enter on %r opened %s" % (pk2.get("cursor_text"), r and r[0]))
                if ok:
                    self.p.keys("C-g")
                    b = self.p.wait_picker(45)
                    ok = bool(b) and b["query"] == q
                    self.record(aid + " [ctrl-g]", ok, "" if ok else "ctrl-g: %s" % (b and (b["prompt"], b["query"])))
                if "Grep" in cmd and not pv.strip():
                    self.record(aid + " [preview]", False, "the preview pane is empty")

    # ── :DocsPython ──
    def python(self):
        r = self.nav([], start="DocsPython")
        ok = bool(r) and r[0] in ("picker", "page")
        self.record("python/:DocsPython", ok, "" if ok else str(r and r[1])[:200])
        for pkg in PY_PKGS:
            r = self.nav([], start="DocsPython " + pkg)
            ok = bool(r) and r[0] in ("picker", "page")
            self.record("python/:DocsPython %s" % pkg, ok, "" if ok else str(r and r[1])[:200])
            if ok and r[0] == "picker":
                rows = r[1]["rows"]
                if rows:
                    self.p.keys("Enter")
                    r2 = self.p.wait_settle(60, old_picker_buf=self.p.state().get("buf"), old_prompt=r[1]["prompt"])
                    self.record("python/:DocsPython %s/%s" % (pkg, re.split(r"\s{2,}", rows[0])[0][:40]), bool(r2))
                    if r2 and r2[0] == "page":
                        for k, what in ((("Space", "d", "k"), "<leader>dk"), (("Space", "d", "d"), "<leader>dd")):
                            self.p.keys(*k)
                            time.sleep(4)
                            self.record("python/:DocsPython %s %s" % (pkg, what), True)
                            self.p.keys("Escape")

    # ── :DocsLsp ──
    def lsp(self, spec_key=None):
        with K.ls_lock():
            self._lsp(spec_key)
            self.p.lua("vim.json.encode((function() for _, c in ipairs(vim.lsp.get_clients()) do c:stop(true) end "
                       "return 1 end)())")

    def _lsp(self, spec_key=None):
        spec = SCRATCH_SRC.get(spec_key or self.key)
        if not spec:
            return
        ext, text, word = spec
        d = os.path.join(self.tmp, "proj")
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, "scratch." + ext)
        with open(f, "w") as fh:
            fh.write(text)
        if ext == "rs":
            # a lone .rs file: nothing may prompt (rust-analyzer attaches only
            # inside a Cargo project); the server side runs in a tiny project
            self.reset()
            self.p.cmd("edit " + f)
            time.sleep(4)
            self.p.cmd("DocsLsp on")
            time.sleep(5)
            self.record("lsp/rs lone file :DocsLsp on (no prompt)", True)
            self.p.cmd("DocsLsp off")
            time.sleep(1)
            self.record("lsp/rs lone file :DocsLsp off", True)
            d = os.path.join(self.tmp, "cargoproj")
            os.makedirs(os.path.join(d, "src"), exist_ok=True)
            with open(os.path.join(d, "Cargo.toml"), "w") as fh:
                fh.write('[package]\nname = "scratch"\nversion = "0.1.0"\nedition = "2021"\n\n[dependencies]\n')
            f = os.path.join(d, "src", "main.rs")
            with open(f, "w") as fh:
                fh.write(text)
        self.reset()
        self.p.cmd("edit " + f)
        time.sleep(2)
        self.p.cmd("DocsLsp on")
        time.sleep(5)
        self.record("lsp/%s :DocsLsp on" % ext, True)
        self.p.cmd("DocsLsp status")
        time.sleep(2)
        self.record("lsp/%s :DocsLsp status" % ext, True)
        self.p.keys("Escape")
        ln = next(i for i, l in enumerate(text.splitlines(), 1) if word in l)
        col = text.splitlines()[ln - 1].index(word)
        for k, what in ((("Space", "d", "k"), "<leader>dk"), (("Space", "d", "d"), "<leader>dd")):
            self.p.cmd("buffer " + f)
            self.p.lua("_NAV.setcur(%d, %d)" % (ln, col))
            time.sleep(0.5)
            self.p.keys(*k)
            time.sleep(6)
            st = self.p.state()
            self.record("lsp/%s %s on %s" % (ext, what, word), True, "" if what != "<leader>dd" else "landed %s" % st.get("name"))
            self.p.keys("Escape")
            if what == "<leader>dd" and st.get("name", "").startswith("docs://"):
                self.p.keys("C-g")
                time.sleep(2)
                self.record("lsp/%s <leader>dd ctrl-g" % ext, True)
        self.p.cmd("buffer " + f)
        self.p.cmd("DocsLsp off")
        time.sleep(1)
        self.record("lsp/%s :DocsLsp off" % ext, True)


def known_queries(key, rnd):
    names = UI.known_names(key, rnd, 3)
    defaults = {"kernel": ["kmalloc", "spinlock"], "qemu": ["qdev", "memory_region"], "gdb": ["breakpoint", "gdb.Value"],
                "pydoc": ["json", "ELF"], "libafl": ["StdFuzzer", "Observer"], "aflpp": ["AFL_MAP_SIZE", "persistent"],
                "nyx": ["snapshot", "hypercall"]}
    return (names[:1] + defaults.get(key, ["the"]))[:3]


def sweep_entry(key, args, col, deadline):
    import random
    key = ALIAS.get(key, key)
    rnd = random.Random("%s:%s" % (args.seed, key))
    tmp = tempfile.mkdtemp(prefix="dsw", dir=UI.UI_TMP() if UI.p_is_dir(UI.UI_TMP()) else None)
    venv = args.venv or None
    p = UI.PrivPane(key, tmp, env=({"VIRTUAL_ENV": venv, "PATH": os.path.join(venv, "bin") + ":" + os.environ.get("PATH", "")}
                                   if venv else None))
    s = Sweep(key, col, p, deadline, tmp, args.allow_clone, venv)
    try:
        if key == "docslsp":
            # :DocsLsp in the owner's own code: a C, a Python and a Rust file
            for k in ("kernel", "pydoc", "libafl"):
                s.lsp(k)
            s.reset()
            s.p.cmd("qa!")
            s.record("quit", bool(s.p.wait(lambda: "NVIM-EXITED" in s.p.screen(), 20)))
            return True, {"actions": s.actions, "venv": venv}
        s.walk([])
        s.search(known_queries(key, rnd))
        if key == "pydoc":
            s.python()
        s.lsp()
        s.reset()
        s.p.cmd("qa!")
        s.record("quit", bool(s.p.wait(lambda: "NVIM-EXITED" in s.p.screen(), 20)))
        return s.left() > 0, {"actions": s.actions, "venv": venv}
    finally:
        # the column, from the actions (a retried action counts once)
        for x in s.actions:
            if x["ok"] is True:
                col.ok()
            elif x["ok"] is False:
                col.fail("sweep.%s" % x["action"][:150], "; ".join(([x["why"]] if x["why"] else []) + x["errors"][:6])
                         or "failed", x.get("owner") or "viewer")
            else:
                col.count("skipped")
        s.p.close()
        shutil.rmtree(tmp, ignore_errors=True)


def table(out_dir, keys, venv):
    lines = []
    for k in keys:
        f = os.path.join(out_dir, re.sub(r"[^\w\-.]+", "_", k)[:80] + ".json")
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        acts = (d.get("detail") or {}).get("actions") or []
        bad = [a for a in acts if a["ok"] is False]
        skipped = [a for a in acts if a["ok"] is None]
        lines.append("%s%s: %d actions, %d pass, %d FAIL, %d skipped, %.0fs" % (
            k, " (venv)" if venv else "", len(acts), sum(1 for a in acts if a["ok"]), len(bad), len(skipped), d["secs"]))
        for a in bad:
            lines.append("   FAIL %s: %s %s" % (a["action"], a["why"], " | ".join(a["errors"][:3]))[:600])
        for a in skipped:
            lines.append("   skip %s: %s" % (a["action"], a["why"]))
    return "\n".join(lines)
