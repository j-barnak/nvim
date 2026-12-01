#!/usr/bin/env python3
"""Verify EVERY man page of the :Docs viewer (no sampling, except the 20%
seeded phrase probe the brief asks for).

    man_verify.py run [--only CHECK ...] [--jobs 6] [--nvims 2] [--fresh]
    man_verify.py report            (re-write the report from the results)
    man_verify.py status            (what has run, what is stale)

CHECKS (each writes <out>/<check>.json; the slow ones keep a resumable
<out>/<check>.jsonl, so an interrupted run picks up where it stopped):

  inventory  every installed page source (each manpath tree, man0..man9,
             .gz/.bz2/.xz/.Z, every suffix, symlinks, `.so` stubs; the NetBSD
             clone incl. its man4.<arch>/ subdirectories) against index.tsv
             and the rendered files: one page row or one alias row each, no
             orphan / duplicate text, whatis (`man -k .`) names covered
  render     every source page rendered again with the build's exact command
             (docsbuild.py MAN_RENDER: MANWIDTH=90 man --nh --nj -l FILE |
             col -bx, same env) and compared byte for byte with the stored
             text; stderr kept (render warnings / errors)
  content    every stored page: non-empty, header line, NAME section, no
             overstrike / SGR / raw roff / render error text, no filled line
             past 90 columns, hyphenation splits, tbl leftovers and ragged
             box tables
  index      index.tsv and symbols.tsv against the pages themselves
  search     the real code paths: :DocsFile man (fzf --filter with the
             picker's own options), :DocsSymbol man, :DocsGrep man <name>
             (require("config.docs")._grep_pipeline), a seeded 20% phrase
             probe, and :DocsGrep! for section 2/3 C identifiers unique to man
  viewer     every page opened the way the man N / NetBSD pickers open it
             (M._fly_open(M._man_row(section, name)) / M._nbsd_row) in a
             headless nvim whose data dir is the real one except a fresh
             render cache; displayed text == stored text; :DocsFile preview
             == page; every name(N) reference followed with the viewer's own
             gd callback (M._fly_open recorded, not rendered) and resolved
  pickers    :Docs man1..man8 rows (captured at fzf_exec): every page once,
             label "name (sec) - description" right, typing the name puts it
             first (fzf --filter with the picker's options); the POSIX
             sections' picker

Runs niced (nice 10 for itself, its man and nvim children); at most --jobs
(<= 6) worker processes and --nvims (<= 2) nvim processes.
Output: <out>/result.json (totals and every defect, grouped by owner) and
the report <scratch>/reports/MAN_VERIFY.md.
"""
import argparse
import collections
import concurrent.futures as cf
import datetime
import gzip
import bz2
import hashlib
import json
import lzma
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
NVIM_CFG = os.path.dirname(os.path.dirname(HERE))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(NVIM_CFG, "Resources", "docs")
MANDIR = os.path.join(DATA, "man")
NBSD_ROOT = os.path.join(DATA, "netbsd", "share", "man")
SCRATCH = os.environ.get("MAN_VERIFY_SCRATCH") or os.environ.get("ORACLE_SCRATCH") or \
    "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
OUT = os.environ.get("MAN_VERIFY_OUT") or os.path.join(SCRATCH, "man_verify")
REPORT = os.path.join(SCRATCH, "reports", "MAN_VERIFY.md")
FZF = shutil.which("fzf") or "fzf"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CHECKS = ["inventory", "render", "content", "index", "search", "viewer", "pickers"]
PHRASE_SEED = 20261130
WIDTH = 90
LOCK = threading.Lock()


def log(s):
    sys.stderr.write("[man_verify %s] %s\n" % (time.strftime("%H:%M:%S"), s))
    sys.stderr.flush()


def sha(b):
    if isinstance(b, str):
        b = b.encode("utf-8", "surrogateescape")
    return hashlib.sha256(b).hexdigest()


def file_sha(p):
    try:
        with open(p, "rb") as fh:
            return sha(fh.read())
    except OSError:
        return None


def read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def write_json(name, obj):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, p)


def load_json(name, default=None):
    try:
        with open(os.path.join(OUT, name), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def jsonl_load(name):
    out = {}
    p = os.path.join(OUT, name)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue   # a line cut by an interrupt
                out[r["id"]] = r
    return out


class JsonlWriter:
    def __init__(self, name):
        os.makedirs(OUT, exist_ok=True)
        self.fh = open(os.path.join(OUT, name), "a", encoding="utf-8")

    def put(self, r):
        with LOCK:
            self.fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            self.fh.flush()

    def close(self):
        self.fh.close()


def defect(owner, check, page, what, evidence=""):
    return {"owner": owner, "check": check, "page": page, "what": what, "evidence": str(evidence)[:400]}


def state_stamp():
    """What the verdicts were computed against: index / symbols content and
    the code that serves them."""
    st = {}
    for k, p in (("index", os.path.join(MANDIR, "index.tsv")), ("symbols", os.path.join(MANDIR, "symbols.tsv")),
                 ("docs.lua", os.path.join(NVIM_CFG, "lua/config/docs.lua")),
                 ("search.lua", os.path.join(NVIM_CFG, "lua/config/docs/search.lua")),
                 ("docsbuild.py", os.path.join(HERE, "docsbuild.py"))):
        st[k] = file_sha(p)
        try:
            st[k + "_mtime"] = os.path.getmtime(p)
        except OSError:
            st[k + "_mtime"] = None
    return st


# ── the sources: every installed page ───────────────────────────────────────

COMP = re.compile(r"\.(gz|bz2|xz|Z)$")
PAGE_RE = re.compile(r"^(.+)\.([0-9][A-Za-z0-9]*)$")


def manpath_trees():
    p = subprocess.run(["manpath"], capture_output=True, text=True)
    out = [("system", d) for d in p.stdout.strip().split(":") if d]
    out.append(("netbsd", NBSD_ROOT))
    return out


def open_source(path):
    ext = os.path.splitext(path)[1]
    op = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(ext, open)
    try:
        with op(path, "rb") as fh:
            return fh.read().decode("utf-8", "replace")
    except Exception as e:
        return None


def so_target(path, root, text):
    """`.so man7/groff_man.7` stub -> (target spec, resolved real path or None)."""
    if text is None:
        return None, None
    body = [l for l in text.split("\n") if l.strip() and not re.match(r"^['.]\\\"|^\.\\\\\"", l)]
    if body and len(body) <= 2:
        m = re.match(r"^\.so\s+(\S+)", body[0])
        if m:
            spec = m.group(1)
            for cand in (os.path.join(root, spec), os.path.join(os.path.dirname(path), spec),
                         os.path.join(os.path.dirname(os.path.dirname(path)), spec)):
                for ext in ("", ".gz", ".bz2", ".xz", ".Z"):
                    if os.path.isfile(cand + ext):
                        return spec, os.path.realpath(cand + ext)
            return spec, None
    return None, None


def sources():
    """Every file in a man<N>* dir of every tree (and NetBSD's per-arch
    subdirectories), classified. One dict per (tree, secdir, base): the
    first tree in manpath order wins, later ones are recorded as shadowed
    (or as the same file when two manpath entries are one directory)."""
    out, byk, extra = [], {}, []
    seen_real_dirs = {}
    for label, root in manpath_trees():
        if not os.path.isdir(root):
            continue
        rroot = os.path.realpath(root)
        for secdir in sorted(os.listdir(root)):
            m = re.fullmatch(r"man([0-9])([A-Za-z0-9]*)", secdir)
            d = os.path.join(root, secdir)
            if not m or not os.path.isdir(d):
                continue
            dirs = [(d, secdir, "")]
            for sub in sorted(os.listdir(d)):
                if os.path.isdir(os.path.join(d, sub)):
                    dirs.append((os.path.join(d, sub), secdir, sub))
            for dd, sd, sub in dirs:
                for fn in sorted(os.listdir(dd)):
                    p = os.path.join(dd, fn)
                    if os.path.isdir(p):
                        continue
                    base = COMP.sub("", fn)
                    pm = PAGE_RE.match(base)
                    rec = {"tree": label, "root": root, "secdir": sd, "sub": sub, "fn": fn, "base": base, "path": p}
                    if not pm:
                        rec["kind"] = "not-a-page"
                        extra.append(rec)
                        continue
                    rec["name"], rec["sec"] = pm.group(1), pm.group(2)
                    if rec["sec"][0] != m.group(1):
                        rec["kind"] = "wrong-section-dir"
                        extra.append(rec)
                        continue
                    key = (label, sd, sub, base)
                    if key in byk:
                        first = byk[key]
                        same = os.path.realpath(p) == os.path.realpath(first["path"])
                        first.setdefault("shadows", []).append({"path": p, "same_file": same})
                        continue
                    if os.path.islink(p):
                        t = os.path.realpath(p)
                        rec["kind"] = "link" if os.path.isfile(t) else "dangling-link"
                        rec["target"] = t
                    else:
                        text = open_source(p)
                        spec, t = so_target(p, root, text)
                        if spec:
                            rec["kind"] = "so" if t else "dangling-so"
                            rec["so"] = spec
                            rec["target"] = t
                        elif text is None:
                            rec["kind"] = "unreadable"
                        elif not text.strip():
                            rec["kind"] = "empty-source"
                        else:
                            rec["kind"] = "page"
                    byk[key] = rec
                    out.append(rec)
    return out, extra


def rel_of(src):
    if src.get("sub"):
        return os.path.join(src["tree"], src["secdir"], src["sub"], src["base"] + ".txt")
    return os.path.join(src["tree"], src["secdir"], src["base"] + ".txt")


def load_index():
    rows = []
    p = os.path.join(MANDIR, "index.tsv")
    for i, ln in enumerate((read(p) or "").split("\n"), 1):
        if not ln:
            continue
        f = ln.split("\t")
        rows.append({"tree": f[0], "sec": f[1], "name": f[2], "title": f[3] if len(f) > 3 else "",
                     "path": f[4] if len(f) > 4 else "", "kind": f[5] if len(f) > 5 else "page",
                     "nf": len(f), "line": i})
    return rows


def load_symbols():
    rows = []
    for i, ln in enumerate((read(os.path.join(MANDIR, "symbols.tsv")) or "").split("\n"), 1):
        if not ln:
            continue
        f = ln.split("\t")
        rows.append({"name": f[0], "kind": f[1] if len(f) > 1 else "", "path": f[2] if len(f) > 2 else "",
                     "lnum": f[3] if len(f) > 3 else "", "nf": len(f), "line": i})
    return rows


def page_id(tree, sec, name):
    return "%s:%s(%s)" % (tree, name, sec) if tree != "system" else "%s(%s)" % (name, sec)


# ── render ──────────────────────────────────────────────────────────────────

RENDER_CMD = "nice -n 10 man --nh --nj -l %s 2>%s | col -bx"


def render(path):
    """docsbuild.man_render, with stderr kept in a temp file (stdout is the
    same command's)."""
    env = dict(os.environ, MANWIDTH="90", MAN_KEEP_FORMATTING="", LC_ALL=os.environ.get("LC_ALL", "C.UTF-8"))
    with tempfile.NamedTemporaryFile(prefix="mv-err-", dir=OUT, delete=False) as ef:
        errp = ef.name
    try:
        p = subprocess.run(RENDER_CMD % (shlex.quote(path), shlex.quote(errp)), shell=True,
                           stdout=subprocess.PIPE, env=env, timeout=300)
        err = read(errp) or ""
    finally:
        try:
            os.unlink(errp)
        except OSError:
            pass
    return p.stdout, err, p.returncode


def first_diff(a, b):
    al, bl = a.split("\n"), b.split("\n")
    for i in range(max(len(al), len(bl))):
        x = al[i] if i < len(al) else "<EOF>"
        y = bl[i] if i < len(bl) else "<EOF>"
        if x != y:
            return {"line": i + 1, "stored": x[:160], "fresh": y[:160], "n_stored": len(al), "n_fresh": len(bl)}
    return None


def fresh_path(rel):
    return os.path.join(OUT, "fresh", rel + ".gz")


def fresh_text(rel):
    try:
        with gzip.open(fresh_path(rel), "rb") as fh:
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return None


def check_render(args):
    """Render every source; the verdict (fresh == stored) is taken when the
    results are summarized, against the stored file as it is then, so a
    rebuild of the stored pages needs no re-render (only a changed source
    or render command does)."""
    srcs, _extra = sources()
    todo_src = [s for s in srcs if s["kind"] in ("page", "empty-source")]
    done = {} if args.fresh else jsonl_load("render.jsonl")
    w = JsonlWriter("render.jsonl")
    work = []
    for s in todo_src:
        st = os.stat(s["path"])
        stamp = [int(st.st_mtime), st.st_size]
        rel = rel_of(s)
        r = done.get(s["path"])
        if r and r.get("stamp") == stamp and r.get("cmd") == RENDER_CMD and \
                (os.path.exists(fresh_path(rel)) or r.get("fresh_sha") == file_sha(os.path.join(MANDIR, rel))):
            continue
        work.append((s, stamp, rel))
    log("render: %d sources, %d to render (%d already rendered)" % (len(todo_src), len(work), len(todo_src) - len(work)))
    t0 = time.time()

    def one(t):
        s, stamp, rel = t
        out, err, rc = render(s["path"])
        d = fresh_path(rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with gzip.open(d, "wb", compresslevel=3) as fh:
            fh.write(out)
        return {"id": s["path"], "rel": rel, "stamp": stamp, "cmd": RENDER_CMD, "fresh_sha": sha(out), "rc": rc,
                "stderr": err[-1500:], "empty": not out.decode("utf-8", "replace").strip(), "bytes": len(out)}

    n = 0
    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for r in ex.map(one, work):
            w.put(r)
            n += 1
            if n % 250 == 0:
                el = time.time() - t0
                log("render: %d/%d (%.0f s, ~%.0f min left)" % (n, len(work), el, el / n * (len(work) - n) / 60))
    w.close()
    summarize_render()


def summarize_render():
    """fresh render vs the stored page, for every source page: through the
    index (the row whose page is this source's text), so a renamed layout
    is followed; a source without a page row is the inventory's defect."""
    srcs, _ = sources()
    res = jsonl_load("render.jsonl")
    index = load_index()
    page_paths = {r["path"] for r in index if r["kind"] == "page"}
    defects, stats = [], collections.Counter()
    for s in srcs:
        if s["kind"] not in ("page", "empty-source"):
            continue
        r = res.get(s["path"])
        rel = rel_of(s)
        pid = page_id(s["tree"], s["sec"], s["name"])
        if not r:
            stats["not rendered yet"] += 1
            continue
        stats["rendered"] += 1
        if r["empty"]:
            stats["empty render"] += 1
            defects.append(defect("build", "render", pid, "renders empty with the build's command",
                                  "%s: rc %s; %s" % (s["path"], r["rc"], r["stderr"].strip().replace("\n", " | ")[:300])))
            continue
        errs = [l for l in r["stderr"].split("\n") if re.search(r"error|can't|fatal|failed", l, re.I)]
        warns = [l for l in r["stderr"].split("\n") if l.strip() and l not in errs]
        if errs:
            stats["render errors on stderr"] += 1
            defects.append(defect("build", "render", pid, "render prints errors", " | ".join(errs)[:300]))
        if warns:
            stats["render warnings on stderr (informational)"] += 1
        if rel not in page_paths:
            stats["no page row of its own (alias / missing: see inventory)"] += 1
            continue
        cur = file_sha(os.path.join(MANDIR, rel))
        if cur == r["fresh_sha"]:
            stats["identical"] += 1
            continue
        stats["differs"] += 1
        stored = read(os.path.join(MANDIR, rel))
        fresh = fresh_text(rel)
        ev = first_diff(stored, fresh) if (stored is not None and fresh is not None) else \
            "stored sha %s, fresh sha %s" % ((cur or "missing")[:12], r["fresh_sha"][:12])
        defects.append(defect("build", "render", pid, "stored text differs from a fresh render (stale or wrong)",
                              json.dumps(ev, ensure_ascii=False)))
    out = {"stats": dict(stats), "defects": defects, "stamp": state_stamp(),
           "warnings": {page_id(s["tree"], s["sec"], s["name"]): res[s["path"]]["stderr"].strip()[:300]
                        for s in srcs if s["path"] in res and res[s["path"]]["stderr"].strip()},
           "complete": stats["not rendered yet"] == 0}
    write_json("render.json", out)
    log("render: %s" % dict(stats))
    return out


# ── inventory ───────────────────────────────────────────────────────────────

def chase(path_real, by_real, depth=0):
    """A source's real path -> the source record that holds the text."""
    s = by_real.get(path_real)
    if not s or depth > 8:
        return s
    if s["kind"] in ("link", "so") and s.get("target"):
        return chase(s["target"], by_real, depth + 1)
    return s


def check_inventory(args):
    srcs, extra = sources()
    index = load_index()
    render_res = jsonl_load("render.jsonl")
    defects, stats = [], collections.Counter()
    by_real = {}
    for s in srcs:
        if s["kind"] in ("page", "empty-source", "so", "dangling-so", "unreadable"):
            by_real.setdefault(os.path.realpath(s["path"]), s)
    for s in srcs:
        by_real.setdefault(os.path.realpath(s["path"]), s)
    rows_by_key = collections.defaultdict(list)
    for r in index:
        rows_by_key[(r["tree"], r["sec"], r["name"])].append(r)
    for k, rs in rows_by_key.items():
        if len(rs) > 1:
            defects.append(defect("build", "inventory", page_id(*[k[0], k[1], k[2]]), "index row listed %d times" % len(rs),
                                  "; ".join("line %d: %s" % (r["line"], r["path"]) for r in rs)))
    path_rows = collections.defaultdict(list)
    for r in index:
        if r["kind"] == "page":
            path_rows[r["path"]].append(r)
    for p, rs in path_rows.items():
        if len(rs) > 1:
            defects.append(defect("build", "inventory", p, "one text file is the page of %d rows (rendered twice / named twice)" % len(rs),
                                  ", ".join(page_id(r["tree"], r["sec"], r["name"]) for r in rs)))
    covered_rows = set()
    stats["sources"] = len(srcs)
    for s in srcs:
        stats["source kind " + s["kind"]] += 1
        if s.get("sub"):
            stats["sources in per-arch subdirs"] += 1
        for sh in s.get("shadows", []):
            stats["same file listed twice in manpath" if sh["same_file"] else "shadowed by an earlier tree"] += 1
        pid = page_id(s["tree"], s["sec"], s["name"])
        key = (s["tree"], s["sec"], s["name"])
        rows = rows_by_key.get(key, [])
        rel = rel_of(s)
        if s["kind"] == "page":
            rr = render_res.get(s["path"])
            if rr and rr.get("empty"):
                # nothing to show: must not be a page row pointing at nothing
                if rows:
                    for r in rows:
                        covered_rows.add(r["line"])
                    if any(r["kind"] == "page" and not os.path.exists(os.path.join(MANDIR, r["path"])) for r in rows):
                        defects.append(defect("build", "inventory", pid, "empty-rendering page has an index row whose file is missing", rows))
                stats["sources that render empty"] += 1
                continue
            page_rows = [r for r in rows if r["kind"] == "page"]
            alias_rows = [r for r in rows if r["kind"] == "alias"]
            if page_rows:
                for r in rows:
                    covered_rows.add(r["line"])
                if page_rows[0]["path"] != rel:
                    defects.append(defect("build", "inventory", pid, "page row does not point at its own rendered file",
                                          "row path %s, expected %s" % (page_rows[0]["path"], rel)))
                stats["pages with a page row"] += 1
            elif alias_rows:
                for r in rows:
                    covered_rows.add(r["line"])
                # a page whose text is identical to another's (a copy)
                tgt = alias_rows[0]["path"]
                rr = render_res.get(s["path"])
                tsha = file_sha(os.path.join(MANDIR, tgt))
                if rr is None:
                    stats["copy alias (not verified: no render yet)"] += 1
                elif rr.get("fresh_sha") != tsha:
                    defects.append(defect("build", "inventory", pid, "real page listed as an alias of a page with different text",
                                          "alias of %s; own render sha %s != target %s" % (tgt, rr.get("fresh_sha", "")[:12], (tsha or "missing")[:12])))
                else:
                    stats["copy alias (identical text)"] += 1
                if os.path.exists(os.path.join(MANDIR, rel)):
                    defects.append(defect("build", "inventory", pid, "alias also has its own rendered file", rel))
            else:
                stats["pages missing from index"] += 1
                defects.append(defect("build", "inventory", pid, "installed page has no index row",
                                      "%s%s" % (s["path"], " (per-arch subdir %s)" % s["sub"] if s.get("sub") else "")))
        elif s["kind"] in ("link", "so"):
            t = chase(s["target"], by_real)
            want = rel_of(t) if t else None
            alias_rows = [r for r in rows if r["kind"] == "alias"]
            page_rows = [r for r in rows if r["kind"] == "page"]
            for r in rows:
                covered_rows.add(r["line"])
            if not rows:
                if t and render_res.get(t["path"], {}).get("empty"):
                    stats["alias of an empty-rendering page"] += 1
                    continue
                stats["aliases missing from index"] += 1
                defects.append(defect("build", "inventory", pid, "installed alias (%s) has no index row" % s["kind"],
                                      "%s -> %s" % (s["path"], s.get("so") or s["target"])))
                continue
            if page_rows:
                defects.append(defect("build", "inventory", pid, "alias (%s) rendered as its own page" % s["kind"],
                                      "%s -> %s; row path %s" % (s["path"], s.get("so") or s["target"], page_rows[0]["path"])))
                continue
            got = alias_rows[0]["path"]
            if want and got != want:
                # the target may itself be a copy alias: accept its page
                trow = [r for r in index if r["path"] == got and r["kind"] == "page"]
                tt = rows_by_key.get((t["tree"], t["sec"], t["name"]), []) if t else []
                if not (tt and tt[0]["kind"] == "alias" and tt[0]["path"] == got):
                    defects.append(defect("build", "inventory", pid, "alias points at the wrong page",
                                          "%s -> %s: row says %s, expected %s" % (s["path"], s["target"], got, want)))
                    continue
            if not os.path.exists(os.path.join(MANDIR, got)):
                defects.append(defect("build", "inventory", pid, "alias points at a missing file", got))
                continue
            stats["aliases with a correct alias row"] += 1
        elif s["kind"] in ("dangling-link", "dangling-so", "empty-source", "unreadable"):
            stats["broken sources (%s)" % s["kind"]] += 1
            for r in rows:
                covered_rows.add(r["line"])
                if r["kind"] == "page" and not os.path.exists(os.path.join(MANDIR, r["path"])):
                    defects.append(defect("build", "inventory", pid, "broken source has an index row with no file", r["path"]))
            defects.append(defect("build", "inventory", pid, "source cannot render (%s)" % s["kind"],
                                  "%s -> %s" % (s["path"], s.get("so") or s.get("target") or "")))
    for r in index:
        if r["line"] not in covered_rows:
            defects.append(defect("build", "inventory", page_id(r["tree"], r["sec"], r["name"]),
                                  "index row has no installed source", "line %d: %s %s" % (r["line"], r["kind"], r["path"])))
            stats["index rows without a source"] += 1
    # rendered files: each owned by exactly one page row
    on_disk = set()
    for root, _d, fns in os.walk(MANDIR):
        for fn in fns:
            if fn.endswith(".txt"):
                on_disk.add(os.path.relpath(os.path.join(root, fn), MANDIR))
    stats["rendered files"] = len(on_disk)
    for p in sorted(on_disk - set(path_rows)):
        defects.append(defect("build", "inventory", p, "rendered file owned by no page row (orphan)", p))
    for p in sorted(set(path_rows) - on_disk):
        defects.append(defect("build", "inventory", p, "page row's file does not exist", p))
    # identical texts kept twice
    by_sha = collections.defaultdict(list)
    for p in on_disk:
        h = file_sha(os.path.join(MANDIR, p))
        by_sha[h].append(p)
    for h, ps in by_sha.items():
        if len(ps) > 1:
            defects.append(defect("build", "inventory", ps[0], "same text rendered twice", ", ".join(sorted(ps))))
    for e in extra:
        stats["non-page files in man dirs (%s)" % e["kind"]] += 1
        if e["kind"] == "wrong-section-dir":
            defects.append(defect("build", "inventory", e["path"], "page in another section's directory (not rendered)", e["path"]))
    # NetBSD MLINKS (the Makefiles' alias lists: config_found.9 -> autoconf.9),
    # what NetBSD installs as links: each an alias row of its page
    for dp, _dns, fns in os.walk(NBSD_ROOT):
        if "Makefile" not in fns:
            continue
        mk = read(os.path.join(dp, "Makefile")) or ""
        body = re.sub(r"\\\n", " ", mk)
        for m in re.finditer(r"^MLINKS\s*\+?=(.*)$", body, re.M):
            w = m.group(1).split()
            for i in range(0, len(w) - 1, 2):
                page, alias = w[i], w[i + 1]
                pm, am = PAGE_RE.match(page), PAGE_RE.match(alias)
                if not (pm and am) or not os.path.isfile(os.path.join(dp, page)):
                    continue
                stats["NetBSD MLINKS aliases"] += 1
                rs = rows_by_key.get(("netbsd", am.group(2), am.group(1)), [])
                prel = os.path.relpath(os.path.join(dp, page + ".txt"), os.path.dirname(NBSD_ROOT))
                prel = os.path.join("netbsd", os.path.relpath(os.path.join(dp, page), NBSD_ROOT)) + ".txt"
                if not rs:
                    defects.append(defect("build", "inventory", "netbsd:%s(%s)" % (am.group(1), am.group(2)),
                                          "NetBSD MLINKS alias has no index row", "%s -> %s (%s/Makefile)" % (alias, page, os.path.relpath(dp, NBSD_ROOT))))
                elif not any(r["path"] == prel for r in rs):
                    defects.append(defect("build", "inventory", "netbsd:%s(%s)" % (am.group(1), am.group(2)),
                                          "NetBSD MLINKS alias row points elsewhere", "%s -> %s; rows %s" % (alias, prel, [r["path"] for r in rs])))
                else:
                    stats["NetBSD MLINKS aliases with a row"] += 1
    # whatis: every name the system database knows is a row or a symbol
    wh = subprocess.run(["man", "-k", "."], capture_output=True, text=True).stdout
    syms = load_symbols()
    symkeys = {(r["name"], r["kind"][4:]) for r in syms}
    idxkeys = {(r["name"], r["sec"]) for r in index if r["tree"] == "system"}
    n = 0
    for ln in wh.splitlines():
        m = re.match(r"^(\S+)\s+\(([^)]+)\)\s+-\s+", ln)
        if not m:
            continue
        n += 1
        k = (m.group(1), m.group(2))
        if k not in idxkeys and k not in symkeys:
            stats["whatis names absent from index and symbols"] += 1
            defects.append(defect("build", "inventory", "%s(%s)" % k, "whatis name absent from index.tsv and symbols.tsv", ln[:160]))
    stats["whatis names"] = n
    out = {"stats": dict(stats), "defects": defects, "stamp": state_stamp(),
           "render_complete": (load_json("render.json") or {}).get("complete", False)}
    write_json("inventory.json", out)
    log("inventory: %d defects; %s" % (len(defects), dict(stats)))
    return out


# ── content ─────────────────────────────────────────────────────────────────

SGR = re.compile(r"\x1b\[")
RAW_REQ = re.compile(r"^\s*\.(TH|SH|SS|PP|LP|P|TP|IP|HP|br|sp|nf|fi|so|B|I|BR|BI|IR|IB|RB|RI|RS|RE|EX|EE|UR|UE|MT|ME|"
                     r"Dd|Dt|Os|Nm|Nd|Sh|Ss|Pp|Bl|El|It|Fn|Fa|Ft|Fo|Fc|Xr|Ar|Fl|Op|Bd|Ed|In|Cd|Vt|Dv|Er|Ev|Va|Pa|Sx)(\s|$)")
RAW_ESC = re.compile(r"\\f[BIRP1-4]|\\f\(..|\\f\[[^\]]*\]|\\\(..|\\\[[a-z]{2,}\]|\\-|\\\*\(..|\\\*\[[^\]]*\]|\\s[-+]?\d|\\&|\\e|\\c$")
ERR_LINE = re.compile(r"^\s*(troff|nroff|groff|grotty|man|preconv|tbl|eqn|mandoc|col|zsoelim)\s*:.*"
                      r"(warning|error|can't|cannot|fatal|failed)", re.I)
HDR = re.compile(r"^\S.*\(\s*[0-9][^)]*\)|^\S")
BOX = re.compile(r"^[\s─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬+|=\-]+$")


UPSTREAM_CONTENT = {"does not start with the man header line", "first line is not a man header", "no NAME section",
                    "filled lines past 90 columns", "ragged box table",
                    "tbl text-block markers (T{ / T}) left in the text", "raw roff escapes in the text"}


def roff_plain(s):
    s = re.sub(r"\\f(\[[^\]]*\]|\(..|.)", "", s)
    s = s.replace("\\-", "-").replace("\\e", "\\").replace("\\&", "").replace("\\ ", " ").replace("\\%", "")
    s = re.sub(r"\\\((em|en)", "—", s)
    s = re.sub(r"\\\(..|\\\[[^\]]*\]|\\\*\(..|\\\*\[[^\]]*\]|\\\*.", "", s)
    return s


def literal_in_source(tok, src):
    """Is a roff-looking token in the rendered text a literal the source
    prints on purpose (an escaped backslash: \\e( \\\\( \\(rs( \\[rs]( ...
    followed by the token's next character)?"""
    if not src:
        return False
    head = tok[1:2]
    return any((b + head) in src for b in ("\\e", "\\\\", "\\(rs", "\\[rs]", "\\[u005C]", "\\*(rs"))


def content_of(rel, text, src_text, sec):
    """-> (defects (what, evidence), stats Counter)."""
    d, st = [], collections.Counter()
    if text is None:
        return [("stored file missing", rel)], st
    if not text.strip():
        return [("empty page", "")], st
    lines = text.split("\n")
    if text.endswith("\n"):
        lines = lines[:-1]
    if not lines[0].strip() or not re.match(r"^\S.*\S$", lines[0]):
        d.append(("does not start with the man header line", repr(lines[0][:120])))
    elif not re.search(r"\(\s*[0-9][^)]*\)|\S\s{2,}\S", lines[0]):
        d.append(("first line is not a man header", repr(lines[0][:120])))
    if not any(re.fullmatch(r"NAME\s*", l) for l in lines):
        if any(re.fullmatch(r"name\s*", l, re.I) for l in lines):
            st["NAME heading not upper case (source's own)"] += 1
        else:
                d.append(("no NAME section", "headings: " + ", ".join(l for l in lines if re.fullmatch(r"[A-Z][A-Z /-]+", l))[:200]))
    if "\b" in text:
        d.append(("backspace overstrike left in the text", "%d backspaces" % text.count("\b")))
    if SGR.search(text):
        d.append(("ANSI/SGR escapes in the text", "%d escapes" % len(SGR.findall(text))))
    bad_ctrl = [c for c in set(text) if ord(c) < 32 and c not in "\n\t"]
    if bad_ctrl:
        d.append(("control characters in the text", repr(bad_ctrl)))
    raw = []
    for i, l in enumerate(lines, 1):
        m = RAW_REQ.match(l)
        if m and not literal_in_source(l.strip()[:3], src_text) and not (src_text and ("\\&" + l.strip()[:4]) in src_text):
            raw.append("%d: %s" % (i, l.strip()[:80]))
    if raw:
        d.append(("raw roff requests in the text", "; ".join(raw[:5]) + (" (+%d)" % (len(raw) - 5) if len(raw) > 5 else "")))
    esc = []
    for i, l in enumerate(lines, 1):
        for m in RAW_ESC.finditer(l):
            if not literal_in_source(m.group(0), src_text):
                esc.append("%d: %s" % (i, l.strip()[:80]))
                break
    if esc:
        d.append(("raw roff escapes in the text", "; ".join(esc[:5]) + (" (+%d)" % (len(esc) - 5) if len(esc) > 5 else "")))
    errl = [("%d: %s" % (i, l.strip()[:100])) for i, l in enumerate(lines, 1) if ERR_LINE.match(l)]
    if errl:
        d.append(("render error text in the page", "; ".join(errl[:3])))
    # long lines: a filled line (single spaces between words) past the width
    # whose last word would have fit on a line of its own is a wrong render;
    # verbatim (no-fill) lines and unbreakable tokens are the source's own
    long_fill, long_ok = [], 0
    for i, l in enumerate(lines, 1):
        if len(l) <= WIDTH:
            continue
        ind = len(l) - len(l.lstrip(" "))
        body = l.strip()
        words = body.split(" ")
        if "  " in body or len(words) < 4:
            long_ok += 1
            continue
        last = words[-1]
        # where would groff have broken it: the first word that ends past the width
        col, brk = ind, None
        for wd in words:
            if col + len(wd) > WIDTH and col > ind:
                brk = wd
                break
            col += len(wd) + 1
        if brk is None or len(brk) > WIDTH - ind:
            long_ok += 1
            continue
        if src_text and roff_plain_in_nofill(body, src_text):
            long_ok += 1
            continue
        long_fill.append("%d (%d cols): %s" % (i, len(l), body[:70]))
    st["lines > 90 cols (verbatim / unbreakable)"] += long_ok
    if long_fill:
        st["filled lines > 90 cols"] += len(long_fill)
        d.append(("filled lines past 90 columns", "; ".join(long_fill[:4])))
    # hyphenation splits: "word-" at the end of a line, lowercase next line
    splits = []
    real = 0
    for i in range(len(lines) - 1):
        m = re.search(r"(\b[A-Za-z]+)-$", lines[i])
        if not m:
            continue
        n = re.match(r"^\s*([a-z][a-z]*)", lines[i + 1])
        if not n:
            continue
        a, b = m.group(1), n.group(1)
        if src_text and re.search(re.escape(a) + r"(\\-|-|\\\(hy|\\%-)\s*\n?\s*(\\f.|\\&)?" + re.escape(b), src_text, re.I):
            real += 1
            continue
        if src_text and re.search(re.escape(a) + r"(\\%)?" + re.escape(b), src_text, re.I):
            splits.append("%d: %s-|%s" % (i + 1, a, b))
        else:
            st["line-end hyphen, unresolved against source"] += 1
    st["line-end real hyphenated words"] += real
    if splits:
        st["hyphenation splits"] += len(splits)
        d.append(("hyphenation splits (word broken across lines)", "; ".join(splits[:5])))
    # tables
    if src_text and re.search(r"^\.TS", src_text, re.M):
        st["pages with tbl tables"] += 1
        tl = [("%d: %s" % (i, l.strip()[:60])) for i, l in enumerate(lines, 1) if re.match(r"^\s*T[{}]\s*$", l) or "T{" in l]
        if tl:
            d.append(("tbl text-block markers (T{ / T}) left in the text", "; ".join(tl[:3])))
        # box tables: the rule lines of one table have one width
        i = 0
        while i < len(lines):
            if re.match(r"^\s*[┌╔+]", lines[i]) and BOX.match(lines[i]):
                j, widths = i, set()
                while j < len(lines) and lines[j].strip() and re.match(r"^\s*[┌╔+├╠│║└╚|]", lines[j]):
                    widths.add(len(lines[j].rstrip()))
                    j += 1
                if len(widths) > 1:
                    d.append(("ragged box table", "lines %d-%d widths %s" % (i + 1, j, sorted(widths))))
                i = j
            i += 1
    return d, st


def roff_plain_in_nofill(body, src):
    """The rendered line comes from a no-fill block (.nf / .EX / .Bd
    -literal / tbl) of the source: its words appear on one source line."""
    words = body.split(" ")
    probe = " ".join(words[:4])
    for sl in src.split("\n"):
        if probe[:20] and probe[:20] in roff_plain(sl):
            return True
    return False


def source_for_rel():
    srcs, _ = sources()
    return {rel_of(s): s for s in srcs if s["kind"] == "page"}


def check_content(args):
    index = load_index()
    by_rel = source_for_rel()
    pages = [r for r in index if r["kind"] == "page"]
    defects, stats = [], collections.Counter()
    hy_pages = {}

    def one(r):
        text = read(os.path.join(MANDIR, r["path"]))
        s = by_rel.get(r["path"])
        src = open_source(s["path"]) if s else None
        return r, content_of(r["path"], text, src, r["sec"])

    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for r, (d, st) in ex.map(one, pages):
            stats.update(st)
            stats["pages checked"] += 1
            pid = page_id(r["tree"], r["sec"], r["name"])
            for what, ev in d:
                stats["defect: " + what] += 1
                # the source's own look (man draws it the same; the render
                # check proves the text is man's) vs the pipeline's doing
                owner = "upstream" if what in UPSTREAM_CONTENT else "build"
                defects.append(defect(owner, "content", pid, what, ev))
            if st.get("hyphenation splits"):
                hy_pages[pid] = st["hyphenation splits"]
    out = {"stats": dict(stats), "defects": defects, "hyphenation_pages": hy_pages, "stamp": state_stamp()}
    write_json("content.json", out)
    log("content: %d defects; %s" % (len(defects), dict(stats)))
    return out


# ── index / symbols ─────────────────────────────────────────────────────────

def name_section(text):
    """The page's own NAME section, joined: (text, first line number)."""
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if l.strip().upper() == "NAME" and not l.startswith(" "):
            body, start = [], None
            for j in range(i + 1, len(lines)):
                if not lines[j].strip():
                    if body:
                        break
                    continue
                if not lines[j].startswith((" ", "\t")):
                    break
                if start is None:
                    start = j + 1
                body.append(lines[j].strip())
            return " ".join(" ".join(body).split()), start
    return "", None


def name_line_names(title):
    head = re.split(r"\s+(?:\\?-|—|–)\s+", title, maxsplit=1)[0] if re.search(r"\s(?:\\?-|—|–)\s", title) else ""
    return [n.strip() for n in head.split(",") if n.strip()]


def check_index(args):
    srcs, _ = sources()
    index = load_index()
    syms = load_symbols()
    defects, stats = [], collections.Counter()
    texts = {}

    def text(p):
        if p not in texts:
            texts[p] = read(os.path.join(MANDIR, p))
        return texts[p]
    src_by = {}
    for s in srcs:
        src_by[(s["tree"], s["sec"], s["name"])] = s
    for r in index:
        pid = page_id(r["tree"], r["sec"], r["name"])
        stats["rows " + r["kind"]] += 1
        if r["nf"] != 6:
            defects.append(defect("build", "index", pid, "index row has %d fields (want 6)" % r["nf"], "line %d" % r["line"]))
        if r["kind"] not in ("page", "alias"):
            defects.append(defect("build", "index", pid, "unknown row kind %r" % r["kind"], "line %d" % r["line"]))
        t = text(r["path"])
        if t is None:
            defects.append(defect("build", "index", pid, "row path does not exist", r["path"]))
            continue
        m = re.match(r"^(netbsd|system)/man([0-9][A-Za-z0-9]*)/(?:([^/]+)/)?(.+)\.([0-9][A-Za-z0-9]*)\.txt$", r["path"])
        if r["kind"] == "page":
            if not m:
                defects.append(defect("build", "index", pid, "page path not <tree>/man<N>/<name>.<sec>.txt", r["path"]))
            else:
                if m.group(4) != r["name"]:
                    defects.append(defect("build", "index", pid, "row name is not the file's name",
                                          "name %r, file %s" % (r["name"], r["path"])))
                if m.group(5) != r["sec"]:
                    defects.append(defect("build", "index", pid, "row section is not the file's section",
                                          "section %r, file %s" % (r["sec"], r["path"])))
                if m.group(1) != r["tree"]:
                    defects.append(defect("build", "index", pid, "row tree is not the file's tree", r["path"]))
        own, nline = name_section(t)
        if r["title"] != own:
            what = "NAME column is not the page's NAME section" if r["kind"] == "page" else \
                "alias NAME column is not its target page's NAME section"
            defects.append(defect("build", "index", pid, what, "index %r | page %r" % (r["title"][:150], own[:150])))
        else:
            stats["NAME column right"] += 1
        if r["kind"] == "alias":
            s = src_by.get((r["tree"], r["sec"], r["name"]))
            if not s:
                defects.append(defect("build", "index", pid, "alias row has no installed alias source", r["path"]))
    # symbols
    alias_keys = {(r["name"], r["sec"], r["path"]) for r in index if r["kind"] == "alias"}
    by_path_syms = collections.defaultdict(list)
    for s in syms:
        by_path_syms[s["path"]].append(s)
        if s["nf"] != 4:
            defects.append(defect("build", "symbols", s["name"], "symbols row has %d fields" % s["nf"], "line %d" % s["line"]))
            continue
        t = text(s["path"])
        if t is None:
            defects.append(defect("build", "symbols", s["name"], "symbol points at a missing file",
                                  "line %d: %s" % (s["line"], s["path"])))
            continue
        tl = t.split("\n")
        try:
            ln = int(s["lnum"])
        except ValueError:
            defects.append(defect("build", "symbols", s["name"], "symbol line is not a number", s["lnum"]))
            continue
        if not 1 <= ln <= len(tl) - (1 if t.endswith("\n") else 0):
            defects.append(defect("build", "symbols", s["name"], "symbol line out of range",
                                  "%s:%d (page has %d lines)" % (s["path"], ln, len(tl))))
            continue
        line = tl[ln - 1]
        k = s["kind"]
        stats["symbols " + (k if k in ("man:const", "man:field", "man:option") else "man:<section>")] += 1
        if k in ("man:const", "man:field", "man:option"):
            if not re.search(r"(?<![\w-])" + re.escape(s["name"]) + r"(?![\w])", line):
                defects.append(defect("build", "symbols", s["name"], "tagged term's line does not show the term",
                                      "%s:%d %s %r" % (s["path"], ln, k, line.strip()[:100])))
        else:
            sec = k[4:]
            if not re.match(r"^[0-9]", sec):
                defects.append(defect("build", "symbols", s["name"], "unknown symbol kind", k))
            elif (s["name"], sec, s["path"]) in alias_keys:
                stats["alias symbols at their page's NAME line"] += 1
            elif s["name"].lower() not in line.lower() and ln != 1:
                defects.append(defect("build", "symbols", s["name"], "name symbol's line does not show the name",
                                      "%s:%d %r" % (s["path"], ln, line.strip()[:100])))
    # every NAME-line name of each page -> a symbol at this page
    for r in index:
        if r["kind"] != "page":
            continue
        pid = page_id(r["tree"], r["sec"], r["name"])
        names = [r["name"]] + name_line_names(r["title"])
        have = {(s["name"], s["kind"]) for s in by_path_syms.get(r["path"], [])}
        for nm in dict.fromkeys(names):
            if not re.fullmatch(r"[\w.:+\-\[\]/@]+", nm):
                continue
            if (nm, "man:" + r["sec"]) not in have:
                defects.append(defect("build", "symbols", pid, "NAME-line name missing from symbols.tsv for this page",
                                      "%s (man:%s) -> %s" % (nm, r["sec"], r["path"])))
            else:
                stats["NAME names present"] += 1
    for r in index:
        if r["kind"] == "alias":
            have = {(s["name"], s["kind"]) for s in by_path_syms.get(r["path"], [])}
            if (r["name"], "man:" + r["sec"]) not in have:
                defects.append(defect("build", "symbols", page_id(r["tree"], r["sec"], r["name"]),
                                      "alias name missing from symbols.tsv", "%s -> %s" % (r["name"], r["path"])))
    out = {"stats": dict(stats), "defects": defects, "stamp": state_stamp()}
    write_json("index.json", out)
    log("index: %d defects; %s" % (len(defects), dict(stats)))
    return out


# ── nvim helpers ────────────────────────────────────────────────────────────

LUA_PRELUDE = r"""
vim.opt.rtp:prepend(%(cfg)s)
local lazy = vim.fn.stdpath("data") .. "/lazy"
for _, p in ipairs({ "fzf-lua" }) do
  if vim.fn.isdirectory(lazy .. "/" .. p) == 1 then vim.opt.rtp:append(lazy .. "/" .. p) end
end
vim.o.columns = 300
vim.o.lines = 80
vim.o.swapfile = false
vim.o.shortmess = vim.o.shortmess .. "F"
NOTES = {}
vim.notify = function(msg, level) NOTES[#NOTES + 1] = { msg = tostring(msg), level = level or 2 } end
vim.notify_once = vim.notify
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild", 1, true) or s:find(" pull", 1, true) or s:find(" fetch", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "blocked by man_verify" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
REAL_SYSTEM = real_system
FZF = require("fzf-lua")
GOT = nil
FZF.fzf_exec = function(e, o) GOT = { e, o or {} } end
FZF.fzf_live = function(e, o) GOT = { e, o or {} } end
FZF.get_last_query = function() return "" end
D = require("config.docs")
function ROWS(e, cwd)
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local r = real_system({ "sh", "-c", e }, { text = true, cwd = cwd }):wait()
    return vim.split(r.stdout or "", "\n", { trimempty = true })
  end
  local acc, done = {}, false
  pcall(e, function(x) if x == nil then done = true else acc[#acc + 1] = x end end)
  vim.wait(120000, function() return done end, 20)
  return acc
end
function CAPTURE(fn)
  GOT = nil
  local ok, err = pcall(fn)
  vim.wait(120000, function() return GOT ~= nil end, 20)
  return GOT, err
end
function WRITE(path, lines)
  local fh = assert(io.open(path, "wb"))
  for _, v in ipairs(lines) do fh:write((tostring(v):gsub("\27%%[[%%d;]*m", "")), "\n") end
  fh:close()
end
"""


def nvim_run(code, env=None, timeout=36000, log_path=None):
    os.makedirs(OUT, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False, dir=OUT, prefix="mv-") as fh:
        fh.write(LUA_PRELUDE % {"cfg": json.dumps(NVIM_CFG)})
        fh.write(code)
        path = fh.name
    try:
        errf = open(log_path, "a") if log_path else subprocess.PIPE
        p = subprocess.run(["nice", "-n", "10", "nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           stdout=subprocess.PIPE, stderr=errf, text=True, timeout=timeout,
                           env=dict(os.environ, **(env or {})))
        return p.stdout, (p.stderr if not log_path else "")
    finally:
        os.unlink(path)


def fzf_args(opts):
    keep = ("--exact", "-e", "--delimiter", "--nth", "--with-nth", "--tiebreak", "--scheme", "--no-sort",
            "-i", "+i", "--smart-case", "--ignore-case", "--no-ignore-case", "--algo", "--literal", "--tabstop")
    a = []
    for k, v in sorted((opts or {}).items()):
        if k not in keep or v is False or v is None:
            continue
        if v is True or v == "":
            a.append(k)
        else:
            v = str(v)
            a += [k, "\t" if v == "\\t" else v]
    return a


def fzf_filter(rows_bytes, query, args, limit=60):
    p = subprocess.run(["nice", "-n", "10", FZF, "--filter", query] + args, input=rows_bytes, capture_output=True, timeout=300)
    return [ANSI.sub("", x) for x in p.stdout.decode("utf-8", "replace").splitlines()[:limit]]


# ── search ──────────────────────────────────────────────────────────────────

SEARCH_CAPTURE = r"""
local IN = vim.json.decode(%(inp)s)
local out = {}
out.scopes = D._set_scopes("man")
local sc = D._set_scope("man")
out.grep = D._grep_pipeline("@@MANVERIFY_Q@@", sc, { header = true })
out.gall = D._grep_pipeline("@@MANVERIFY_Q@@", false, { header = true })
local g = CAPTURE(function() vim.cmd("DocsSymbol man") end)
if g then
  local r = ROWS(g[1]); WRITE(IN.sym, r); out.sym = { n = #r, opts = g[2].fzf_opts or {} }
end
g = CAPTURE(function() vim.cmd("DocsFile man") end)
if g then
  local r = ROWS(g[1]); WRITE(IN.file, r); out.file = { n = #r, opts = g[2].fzf_opts or {} }
end
local e, map = D._file_entries(sc)
local fe = {}
for _, d in ipairs(e) do fe[#fe + 1] = d .. "\t" .. tostring(map[d] and map[d].path or "") end
WRITE(IN.fe, fe)
io.stdout:write(vim.json.encode(out))
"""


def search_state(fresh=False):
    st = load_json("search_state.json")
    stamp = state_stamp()
    if st and not fresh and st.get("stamp", {}).get("index") == stamp["index"] \
            and st.get("stamp", {}).get("search.lua") == stamp["search.lua"]:
        return st
    files = {"sym": os.path.join(OUT, "search_sym.rows"), "file": os.path.join(OUT, "search_file.rows"),
             "fe": os.path.join(OUT, "search_fe.rows")}
    out, err = nvim_run(SEARCH_CAPTURE % {"inp": json.dumps(json.dumps(files))})
    try:
        st = json.loads(out[out.index("{"):])
    except Exception:
        raise RuntimeError("search capture failed: %s %s" % (out[:300], err[-1000:]))
    st["files"] = files
    st["stamp"] = stamp
    write_json("search_state.json", st)
    return st


def grep_rows(tmpl, q, timeout=600):
    argv = shlex.split(tmpl.replace("2>/dev/null", ""))
    argv[argv.index("@@MANVERIFY_Q@@")] = q
    try:
        p = subprocess.run(["nice", "-n", "10"] + argv, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    rows, header = [], ""
    for i, l in enumerate(p.stdout.decode("utf-8", "replace").split("\n")):
        if not l:
            continue
        f = (ANSI.sub("", l).split("\t") + [""] * 9)
        if f[1] in ("x", "n"):
            if not header:
                header = f[0]
            continue
        rows.append(f)
    return rows, header


def other_set_names():
    """Names indexed by any set other than man (symbols.tsv / api indexes):
    a man page name that is none of these is unique to man."""
    names = set()
    for root in (DATA, FROZEN):
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if not d.startswith(".") and not (dp == DATA and d in ("man", "netbsd"))]
            for fn in fns:
                if fn in ("symbols.tsv", "api-index.tsv"):
                    p = os.path.join(dp, fn)
                    try:
                        with open(p, encoding="utf-8", errors="replace") as fh:
                            for ln in fh:
                                names.add(ln.split("\t", 1)[0].strip())
                    except OSError:
                        pass
    return names


def description_phrase(text, rng):
    """A 5-word phrase from the DESCRIPTION section (one line) -> (phrase, line)."""
    lines = text.split("\n")
    start = None
    for i, l in enumerate(lines):
        if l.strip() == "DESCRIPTION" and not l.startswith(" "):
            start = i + 1
            break
    if start is None:
        return None, None
    cands = []
    for j in range(start, len(lines)):
        l = lines[j]
        if l and not l.startswith(" "):
            break
        w = l.split()
        if len(w) >= 6 and all(re.fullmatch(r"[A-Za-z][a-z]{2,}", x) for x in w[1:6]):
            cands.append((" ".join(w[1:6]), j + 1))
    if not cands:
        for j in range(start, len(lines)):
            l = lines[j]
            if l and not l.startswith(" "):
                break
            w = l.split()
            if len(w) >= 5:
                cands.append((" ".join(w[:5]), j + 1))
    if not cands:
        return None, None
    return cands[rng.randrange(len(cands))]


def check_search(args):
    st = search_state(args.fresh)
    index = load_index()
    if not st.get("grep") or not st.get("file") or not st.get("sym"):
        raise RuntimeError("search capture incomplete: %s" % {k: bool(st.get(k)) for k in ("grep", "file", "sym")})
    file_rows = open(st["files"]["file"], "rb").read()
    sym_rows = open(st["files"]["sym"], "rb").read()
    fargs = fzf_args(st["file"]["opts"])
    sargs = fzf_args(st["sym"]["opts"])
    pages = {r["path"]: r for r in index if r["kind"] == "page"}
    # how many rows share a name (a name in several sections cannot all be first)
    by_name = collections.defaultdict(set)
    for r in index:
        by_name[r["name"]].add(r["path"])
        for nm in name_line_names(r["title"]):
            by_name[nm].add(r["path"])
    texts = {}
    for p in pages:
        texts[p] = read(os.path.join(MANDIR, p)) or ""
    # the phrase probe: a seeded 20% of the pages
    rng = random.Random(PHRASE_SEED)
    sample = sorted(pages)
    rng.shuffle(sample)
    sample = set(sample[:(len(sample) + 4) // 5])
    allwords = None
    others = other_set_names() if not args.skip_global else set()
    done = {} if args.fresh else jsonl_load("search.jsonl")
    stamp = state_stamp()
    w = JsonlWriter("search.jsonl")
    tasks = []
    for r in index:
        tid = "%s|%s|%s" % (r["tree"], r["sec"], r["name"])
        if tid in done and done[tid].get("index") == stamp["index"] and \
                (done[tid].get("search") == stamp["search.lua"] or args.keep_code):
            continue
        if args.match and not re.search(args.match, tid):
            continue
        tasks.append(r)
    log("search: %d rows, %d to check" % (len(index), len(tasks)))
    grep_memo = {}
    gmemo_lock = threading.Lock()

    def grep_cached(tmpl, q):
        k = (tmpl, q)
        with gmemo_lock:
            if k in grep_memo:
                return grep_memo[k]
        res = grep_rows(tmpl, q)
        with gmemo_lock:
            grep_memo[k] = res
        return res

    def rpath(f):
        p = f.replace("@D/", DATA + "/")
        return os.path.relpath(p, MANDIR) if p.startswith(MANDIR + "/") else p

    def one(r):
        tid = "%s|%s|%s" % (r["tree"], r["sec"], r["name"])
        want = r["path"]
        nm, sec = r["name"], r["sec"]
        res = {"id": tid, "index": stamp["index"], "search": stamp["search.lua"], "path": want}
        group = max(3, len(by_name.get(nm, ())))
        # :DocsFile man
        for key, q in (("file_ns", "%s(%s)" % (nm, sec)), ("file_n", nm)):
            got = fzf_filter(file_rows, q, fargs)
            rank = next((i for i, g in enumerate(got, 1) if rpath(g.split("\t")[2]) == want), 0)
            res[key] = rank
            res[key + "_top"] = got[0].split("\t")[0][:80] if got else ""
        res["file_group"] = group
        # :DocsSymbol man
        got = fzf_filter(sym_rows, nm, sargs)
        res["sym"] = next((i for i, g in enumerate(got, 1) if g.split("\t")[0] == nm and len(g.split("\t")) > 3
                          and rpath(g.split("\t")[3]) == want), 0)
        res["sym_name"] = next((i for i, g in enumerate(got, 1) if g.split("\t")[0] == nm), 0)
        res["sym_top"] = got[0].split("\t")[0][:60] if got else ""
        # :DocsGrep man <name>
        rows, header = grep_cached(st["grep"], nm)
        if rows is None:
            res["grep"] = -1
        else:
            paths = [rpath(x[2]) for x in rows]
            res["grep"] = next((i for i, p in enumerate(paths, 1) if p == want), 0)
            lists = lambda p: p in pages and (pages[p]["name"] == nm or nm in name_line_names(pages[p]["title"]))
            res["grep_first_ok"] = bool(paths) and lists(paths[0])
            res["grep_top"] = rows[0][0][:100] if rows else header[:100]
            res["grep_group"] = len(by_name.get(nm, ())) or 1
        # phrase probe
        if r["kind"] == "page" and want in sample:
            ph, ln = description_phrase(texts[want], random.Random(want))
            if ph:
                occ = sum(t.count(ph) for t in texts.values()) if False else None
                rows, header = grep_rows(st["grep"], ph)
                res["phrase"] = ph
                res["phrase_line"] = ln
                if rows is None:
                    res["phrase_rank"] = -1
                else:
                    res["phrase_rank"] = next((i for i, x in enumerate(rows, 1) if rpath(x[2]) == want and str(x[3]) == str(ln)), 0)
                    res["phrase_page_rank"] = next((i for i, x in enumerate(rows, 1) if rpath(x[2]) == want), 0)
                    res["phrase_top"] = (rows[0][0][:100] + " @" + rows[0][3]) if rows else header[:100]
                    res["phrase_n_pages"] = len({rpath(x[2]) for x in rows})
        # :DocsGrep! for a section 2/3 C identifier only man documents
        if not args.skip_global and r["kind"] == "page" and sec[:1] in "23" and r["tree"] == "system" \
                and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", nm) and nm not in others:
            rows, header = grep_cached(st["gall"], nm)
            res["global_checked"] = True
            if rows is None:
                res["global"] = -1
            else:
                paths = [rpath(x[2]) for x in rows]
                res["global"] = next((i for i, p in enumerate(paths, 1) if p == want), 0)
                res["global_first_man"] = bool(paths) and paths[0] in pages and \
                    (pages[paths[0]]["name"] == nm or nm in name_line_names(pages[paths[0]]["title"]))
                res["global_top"] = rows[0][0][:100] if rows else header[:100]
                res["global_group"] = len(by_name.get(nm, ())) or 1
        return res

    n, t0 = 0, time.time()
    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for res in ex.map(one, tasks):
            w.put(res)
            n += 1
            if n % 200 == 0:
                el = time.time() - t0
                log("search: %d/%d (%.0f s, ~%.0f min left)" % (n, len(tasks), el, el / n * (len(tasks) - n) / 60))
    w.close()
    return summarize_search()


def summarize_search():
    index = load_index()
    res = jsonl_load("search.jsonl")
    stamp = state_stamp()
    defects, stats = [], collections.Counter()
    for r in index:
        tid = "%s|%s|%s" % (r["tree"], r["sec"], r["name"])
        x = res.get(tid)
        pid = page_id(r["tree"], r["sec"], r["name"])
        if not x:
            stats["not checked yet"] += 1
            continue
        if x.get("index") != stamp["index"]:
            stats["stale (index changed since)"] += 1
        if x.get("search") != stamp["search.lua"]:
            stats["stale (search.lua changed since)"] += 1
        stats["rows checked"] += 1
        g = max(3, x.get("file_group", 3))
        if not (0 < x["file_ns"] <= 3):
            defects.append(defect("search", "search", pid, ":DocsFile man '%s(%s)' does not list the page in the top 3" % (r["name"], r["sec"]),
                                  "rank %s; first row %r" % (x["file_ns"] or "absent", x["file_ns_top"])))
        else:
            stats[":DocsFile name(sec) top 3"] += 1
        if not (0 < x["file_n"] <= g):
            defects.append(defect("search", "search", pid, ":DocsFile man '%s' does not list the page in the top %d" % (r["name"], g),
                                  "rank %s; first row %r" % (x["file_n"] or "absent", x["file_n_top"])))
        else:
            stats[":DocsFile name top 3 (or its same-name group)"] += 1
        if not x["sym"]:
            defects.append(defect("search", "search", pid, ":DocsSymbol man '%s' has no row for this page" % r["name"],
                                  "name row at %s; first %r" % (x["sym_name"] or "absent", x["sym_top"])))
        else:
            stats[":DocsSymbol finds it"] += 1
        if x.get("grep", 0) < 0:
            defects.append(defect("search", "search", pid, ":DocsGrep man timed out", r["name"]))
        elif not x.get("grep_first_ok"):
            defects.append(defect("search", "search", pid, ":DocsGrep man '%s': first row is not a page named / listing it" % r["name"],
                                  "page at %s; first %r" % (x.get("grep") or "absent", x.get("grep_top"))))
        elif not (0 < x.get("grep", 0) <= max(1, x.get("grep_group", 1))):
            defects.append(defect("search", "search", pid, ":DocsGrep man '%s': page not within its same-name group (%d)" % (r["name"], x.get("grep_group", 1)),
                                  "page at %s; first %r" % (x.get("grep") or "absent", x.get("grep_top"))))
        else:
            stats[":DocsGrep man name first (or its same-name group)"] += 1
        if "phrase" in x:
            stats["phrase probes"] += 1
            if x["phrase_rank"] == 1 or (x["phrase_rank"] and x.get("phrase_n_pages", 1) > 1 and x["phrase_rank"] <= 3):
                stats["phrase found on the right line"] += 1
            else:
                defects.append(defect("search", "search", pid, ":DocsGrep man <DESCRIPTION phrase> does not find the page on the right line first",
                                      "%r (line %s): line rank %s, page rank %s, first %r" % (x["phrase"], x["phrase_line"], x["phrase_rank"] or "absent",
                                                                                         x.get("phrase_page_rank") or "absent", x.get("phrase_top"))))
        if x.get("global_checked"):
            stats["global probes"] += 1
            if x.get("global", 0) < 0:
                defects.append(defect("search", "search", pid, ":DocsGrep! timed out", r["name"]))
            elif x.get("global_first_man") and 0 < x.get("global", 0) <= max(1, x.get("global_group", 1)):
                stats[":DocsGrep! man page first"] += 1
            else:
                defects.append(defect("search", "search", pid, ":DocsGrep! '%s' does not rank the man page first" % r["name"],
                                      "page at %s; first %r" % (x.get("global") or "absent", x.get("global_top"))))
    out = {"stats": dict(stats), "defects": defects, "stamp": stamp,
           "complete": not (stats["not checked yet"] or stats["stale (index changed since)"] or stats["stale (search.lua changed since)"])}
    write_json("search.json", out)
    log("search: %d defects; %s" % (len(defects), dict(stats)))
    return out


# ── viewer ──────────────────────────────────────────────────────────────────

VIEWER_LUA = r"""
local IN = vim.json.decode(%(inp)s)
local outf = assert(io.open(IN.out, "a"))
local function put(t) outf:write(vim.json.encode(t), "\n"); outf:flush() end
local function viewer()
  local best, bseq, bwin
  for _, w in ipairs(vim.api.nvim_list_wins()) do
    local b = vim.api.nvim_win_get_buf(w)
    local seq = tonumber(vim.api.nvim_buf_get_name(b):match("^docs://(%%d+)/"))
    if seq and (not bseq or seq > bseq) then best, bseq, bwin = b, seq, w end
  end
  return best, bwin, bseq
end
local function bmap(buf, lhs)
  for _, m in ipairs(vim.api.nvim_buf_get_keymap(buf, "n")) do if m.lhs == lhs then return m end end
end
-- the :DocsFile previewer class
local prev_cls
do
  local sc = D._set_scope("man")
  local b = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_call(b, function() vim.b[b].docs_dir = sc; CAPTURE(function() vim.cmd("DocsFile man") end) end)
  local spec = GOT and GOT[2].previewer
  if type(spec) == "table" and spec._ctor then prev_cls = spec._ctor() end
  pcall(vim.api.nvim_buf_delete, b, { force = true })
end
local function preview(disp)
  if not prev_cls or not disp then return nil, "no previewer" end
  local obj = setmetatable({}, { __index = prev_cls })
  local ok, e = pcall(obj.parse_entry, obj, disp)
  if not ok then return nil, "parse_entry error: " .. tostring(e) end
  if e and e._scratch_buf then
    local lines = vim.api.nvim_buf_get_lines(e._scratch_buf, 0, -1, false)
    pcall(vim.api.nvim_buf_delete, e._scratch_buf, { force = true })
    return lines
  end
  if e and e.path then
    local okr, lines = pcall(vim.fn.readfile, e.path)
    return okr and lines or {}
  end
  return nil, "no preview"
end
local function cmp(a, b)
  local n = math.max(#a, #b)
  for i = 1, n do
    if a[i] ~= b[i] then return { line = i, a = a[i] and a[i]:sub(1, 160) or "<EOF>", b = b[i] and b[i]:sub(1, 160) or "<EOF>", na = #a, nb = #b } end
  end
end
local real_fly = D._fly_open
-- gd's outcome depends only on the word under the cursor (it runs
-- `man -w <cword>`): shared by every batch and both nvims through files
local gd_memo = {}
for _, f in ipairs(vim.fn.glob(IN.memo_glob, false, true)) do
  local okm, m = pcall(function() return vim.json.decode(table.concat(vim.fn.readfile(f), "\n")) end)
  if okm and type(m) == "table" then for k, v in pairs(m) do gd_memo[k] = v end end
end
-- The refs of one page: cursor on each, the word under it (what gd reads),
-- then the real gd callback for every word not resolved before, up to GD_PAR
-- in flight at once (each is an async `man -w`; its outcome is recognised
-- by its word: M._fly_open(M._man_row(sec, word)) is recorded, a
-- "No man page for <word>" message is read). Extra splits gd made are closed.
local GD_PAR = IN.gd_par or 4
local function follow_page(buf, win, refs)
  local m = bmap(buf, "gd")
  for _, ref in ipairs(refs) do
    vim.api.nvim_set_current_win(win)
    vim.api.nvim_win_set_cursor(win, { ref.line, ref.col })
    ref.cword = vim.fn.expand("<cword>")
  end
  if not m then
    for _, ref in ipairs(refs) do ref.g = { result = "NO_GD", cword = ref.cword } end
    return
  end
  local todo, queued = {}, {}
  for _, ref in ipairs(refs) do
    if not gd_memo[ref.cword] and not queued[ref.cword] and ref.cword ~= "" then
      queued[ref.cword] = true
      todo[#todo + 1] = ref
    end
  end
  local wins0 = {}
  for _, w in ipairs(vim.api.nvim_list_wins()) do wins0[w] = true end
  local got = {}
  D._fly_open = function(row)
    local word = row.title:match("^(.*)%%([^()]*%%)$") or row.title
    got[word] = { result = "OPENED", title = row.title, cmd = row.cmd }
  end
  local nn = #NOTES
  local function scan_notes()
    for i = nn + 1, #NOTES do
      local w = NOTES[i].msg:match("^No man page for (.*)$")
      if w and not got[w] then got[w] = { result = "MESSAGE", msg = NOTES[i].msg } end
    end
  end
  local i = 1
  while i <= #todo do
    local batch = {}
    for j = i, math.min(i + GD_PAR - 1, #todo) do batch[#batch + 1] = todo[j] end
    for _, ref in ipairs(batch) do
      if vim.api.nvim_win_is_valid(win) then
        vim.api.nvim_set_current_win(win)
        vim.api.nvim_win_set_cursor(win, { ref.line, ref.col })
        pcall(m.callback)
      end
    end
    vim.wait(20000, function()
      scan_notes()
      for _, ref in ipairs(batch) do if not got[ref.cword] then return false end end
      return true
    end, 10)
    -- a "No man page" may be gd's 5 s `man -w` timeout on this loaded box:
    -- ask once more, alone
    for _, ref in ipairs(batch) do
      if got[ref.cword] and got[ref.cword].result == "MESSAGE" and vim.api.nvim_win_is_valid(win) then
        got[ref.cword] = nil
        nn = #NOTES
        vim.api.nvim_set_current_win(win)
        vim.api.nvim_win_set_cursor(win, { ref.line, ref.col })
        pcall(m.callback)
        vim.wait(20000, function() scan_notes(); return got[ref.cword] ~= nil end, 10)
        if got[ref.cword] then got[ref.cword].retried = true end
      end
    end
    for _, ref in ipairs(batch) do
      local g = got[ref.cword] or { result = "NOTHING" }
      g.cword = ref.cword
      gd_memo[ref.cword] = g
    end
    for _, w in ipairs(vim.api.nvim_list_wins()) do
      if not wins0[w] then pcall(vim.api.nvim_win_close, w, true) end
    end
    i = i + GD_PAR
  end
  D._fly_open = real_fly
  if vim.api.nvim_win_is_valid(win) then vim.api.nvim_set_current_win(win) end
  for _, ref in ipairs(refs) do ref.g = gd_memo[ref.cword] or { result = "NOTHING", cword = ref.cword } end
end
local done = 0
local function row_of(t) return t.nbsd and D._nbsd_row(t.sec, t.file) or D._man_row(t.sec, t.name) end
-- Wave k: the next WAVE rows are opened at once through the same
-- M._fly_open (render_shell runs each `man` job and writes its cache file;
-- only the last one is drawn), then each row is opened again below and
-- served from that cache file: exactly the second open of a page, whose
-- text is the first open's output.
local WAVE = IN.wave or 4
local function prefetch(from)
  local waits, nn0 = {}, #NOTES
  for j = from, math.min(from + WAVE - 1, #IN.tasks) do
    local row = row_of(IN.tasks[j])
    local cf = D._render_cache(row.key)
    if vim.fn.getfsize(cf) <= 0 then
      pcall(D._fly_open, row)
      waits[#waits + 1] = cf
    end
  end
  -- each job ends in a cache file or (empty output) a warning
  vim.wait(180000, function()
    local n = 0
    for _, cf in ipairs(waits) do if vim.fn.getfsize(cf) > 0 then n = n + 1 end end
    return n + (#NOTES - nn0) >= #waits
  end, 25)
end
for ti, t in ipairs(IN.tasks) do
  if (ti - 1) %% WAVE == 0 then prefetch(ti) end
  local row = row_of(t)
  local _, _, seq0 = viewer()
  local nn = #NOTES
  local t0 = vim.uv.hrtime()
  local ok, err = pcall(D._fly_open, row)
  local function ready()
    local b, _, seq = viewer()
    return (b and seq and (not seq0 or seq > seq0) and vim.api.nvim_buf_line_count(b) > 1) or #NOTES > nn
  end
  vim.wait(120000, ready, 15)
  vim.wait(30, function() return false end)
  local r = { id = t.id, title = row.title, key = row.key, ms = math.floor((vim.uv.hrtime() - t0) / 1e6),
              seq0 = seq0, nwins = #vim.api.nvim_list_wins(), cache = vim.fn.getfsize(D._render_cache(row.key)) }
  local b, w, seq = viewer()
  if not ok then r.err = tostring(err) end
  if b and seq and (not seq0 or seq > seq0) then
    local lines = vim.api.nvim_buf_get_lines(b, 0, -1, false)
    r.ft = vim.bo[b].filetype
    r.has_back = bmap(b, "<C-G>") ~= nil
    r.has_gd = bmap(b, "gd") ~= nil
    r.bufname = vim.api.nvim_buf_get_name(b):gsub("^docs://%%d+/", "")
    r.nlines = #lines
    local okf, want = pcall(vim.fn.readfile, t.expect)
    if okf then
      local d = cmp(lines, want)
      r.same = d == nil
      if d then r.diff = d end
    else
      r.same = false; r.diff = { err = "stored file unreadable" }
    end
    if t.disp then
      local pv, perr = preview(t.disp)
      if pv then
        local d2
        if okf then d2 = cmp(pv, want) else d2 = { err = "no stored file" } end
        r.preview_same = d2 == nil
        if d2 then r.preview_diff = d2 end
      else
        r.preview_err = perr
      end
    end
    -- every name(N) reference on the page: the viewer's own gd callback
    local refs, seen = {}, {}
    for i, l in ipairs(lines) do
      local pos = 1
      while true do
        local s, e2, nm, sec = l:find("([%%w_][%%w_%%.:+%%-]*)%%(([0-9][%%w]*)%%)", pos)
        if not s then break end
        pos = e2 + 1
        if i > 1 and i < #lines and not (nm:lower() == t.name:lower() and sec:lower() == t.fullsec:lower()) then
          local key = nm .. "(" .. sec .. ")"
          if not seen[key] then
            seen[key] = true
            refs[#refs + 1] = { ref = key, line = i, col = s - 1 }
          end
        end
      end
    end
    follow_page(b, w, refs)
    r.refs = refs
  else
    r.notes = {}
    for i = nn + 1, #NOTES do r.notes[#r.notes + 1] = NOTES[i].msg end
  end
  put(r)
  -- keep the session small: wipe all but the current viewer buffer
  for _, bb in ipairs(vim.api.nvim_list_bufs()) do
    local _, _, sq = viewer()
    if bb ~= (viewer()) and vim.api.nvim_buf_get_name(bb):match("^docs://") then pcall(vim.api.nvim_buf_delete, bb, { force = true }) end
  end
  done = done + 1
end
pcall(vim.fn.writefile, { vim.json.encode(gd_memo) }, IN.memo)
outf:close()
io.stdout:write(vim.json.encode({ done = done }))
"""


def isolated_data_home():
    """XDG_DATA_HOME whose nvim/docs is the real one except an empty render
    cache (.webcache/local), so every open renders through render_shell and
    the owner's cache is neither read nor written."""
    base = os.path.join(OUT, "xdg")
    real = os.path.expanduser("~/.local/share/nvim")
    nv = os.path.join(base, "nvim")
    os.makedirs(nv, exist_ok=True)
    for e in os.listdir(real):
        if e == "docs":
            continue
        lp = os.path.join(nv, e)
        if not os.path.lexists(lp):
            os.symlink(os.path.join(real, e), lp)
    dd = os.path.join(nv, "docs")
    os.makedirs(dd, exist_ok=True)
    for e in os.listdir(os.path.join(real, "docs")):
        if e == ".webcache":
            continue
        lp = os.path.join(dd, e)
        if not os.path.lexists(lp):
            os.symlink(os.path.join(real, "docs", e), lp)
    wc = os.path.join(dd, ".webcache")
    os.makedirs(os.path.join(wc, "local"), exist_ok=True)
    rw = os.path.join(real, "docs", ".webcache")
    if os.path.isdir(rw):
        for e in os.listdir(rw):
            if e == "local":
                continue
            lp = os.path.join(wc, e)
            if not os.path.lexists(lp):
                os.symlink(os.path.join(rw, e), lp)
    return base


def viewer_tasks(index, st):
    """Every index row as the picker opens it."""
    fe = {}
    for ln in open(st["files"]["file"], encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\n")
        f = ln.split("\t")
        if len(f) > 2:
            p = f[2].replace("@D/", DATA + "/")
            if p.startswith(MANDIR + "/"):
                fe.setdefault(os.path.relpath(p, MANDIR), ln)
    tasks = []
    for r in index:
        tid = "%s|%s|%s" % (r["tree"], r["sec"], r["name"])
        t = {"id": tid, "name": r["name"], "fullsec": r["sec"], "expect": os.path.join(MANDIR, r["path"]),
             "disp": fe.get(r["path"])}
        if r["tree"] == "netbsd":
            m = re.match(r"netbsd/man(\d)/(?:([^/]+)/)?(.+)\.txt$", r["path"])
            t.update(nbsd=True, sec=r["sec"][0],
                     file=os.path.join(NBSD_ROOT, "man" + r["sec"][0], *(([m.group(2)] if m and m.group(2) else []) + ["%s.%s" % (r["name"], r["sec"])])))
        else:
            t.update(sec=int(r["sec"][0]))
        tasks.append(t)
    return tasks


def check_viewer(args):
    st = search_state(args.fresh)
    index = load_index()
    stamp = state_stamp()
    done = {} if args.fresh else jsonl_load("viewer.jsonl")
    tasks = [t for t in viewer_tasks(index, st)
             if not (t["id"] in done and done[t["id"]].get("index") == stamp["index"] and
                     (done[t["id"]].get("docs") == stamp["docs.lua"] or args.keep_code))
             and not (args.match and not re.search(args.match, t["id"]))]
    log("viewer: %d rows, %d to open" % (len(index), len(tasks)))
    xdg = isolated_data_home()
    nv = max(1, min(2, args.nvims))
    chunks = [tasks[i::nv] for i in range(nv)]

    def run_chunk(ci, chunk):
        # small batches: one nvim per batch keeps memory flat and makes the
        # run resumable at batch granularity (results are appended per page)
        part = os.path.join(OUT, "viewer.part%d.jsonl" % ci)
        for b in range(0, len(chunk), 200):
            batch = chunk[b:b + 200]
            inp = {"tasks": batch, "out": part, "wave": args.wave, "gd_par": args.wave,
                   "memo": os.path.join(OUT, "gd_memo.%d.json" % ci), "memo_glob": os.path.join(OUT, "gd_memo.*.json")}
            out, err = nvim_run(VIEWER_LUA % {"inp": json.dumps(json.dumps(inp))},
                                env={"XDG_DATA_HOME": xdg}, log_path=os.path.join(OUT, "viewer.nvim%d.log" % ci))
            # fold into viewer.jsonl with the stamp
            got = {}
            if os.path.exists(part):
                for ln in open(part, encoding="utf-8"):
                    try:
                        x = json.loads(ln)
                    except ValueError:
                        continue
                    x["index"], x["docs"] = stamp["index"], stamp["docs.lua"]
                    got[x["id"]] = x
                os.unlink(part)
            w = JsonlWriter("viewer.jsonl")
            for x in got.values():
                w.put(x)
            w.close()
            log("viewer[%d]: %d/%d" % (ci, min(b + 200, len(chunk)), len(chunk)))

    with cf.ThreadPoolExecutor(max_workers=nv) as ex:
        list(ex.map(lambda a: run_chunk(*a), enumerate(chunks)))
    return summarize_viewer()


def man_w(sec, name):
    p = subprocess.run(["man", "-w"] + ([str(sec)] if sec else []) + [name], capture_output=True, text=True)
    return p.stdout.strip().split("\n")[0] if p.returncode == 0 else None


def summarize_viewer():
    index = load_index()
    res = jsonl_load("viewer.jsonl")
    stamp = state_stamp()
    srcs, _ = sources()
    path_of_src = {}
    for s in srcs:
        path_of_src[os.path.realpath(s["path"])] = s
    keys = {(r["name"], r["sec"]): r for r in index if r["tree"] == "system"}
    keys_n = {(r["name"], r["sec"]): r for r in index if r["tree"] == "netbsd"}
    defects, stats = [], collections.Counter()
    unresolved = {}
    mw_memo = {}

    def resolve_cmd(cmd):
        # which installed file `man <sec> <name>` shows
        m = re.match(r"MANWIDTH=90 man --nh --nj (\S+) '(.*)' 2>/dev/null", cmd or "")
        if not m:
            return None
        k = (m.group(1), m.group(2).replace("'\\''", "'"))
        if k not in mw_memo:
            mw_memo[k] = man_w(*k)
        return mw_memo[k]

    for r in index:
        tid = "%s|%s|%s" % (r["tree"], r["sec"], r["name"])
        pid = page_id(r["tree"], r["sec"], r["name"])
        x = res.get(tid)
        if not x:
            stats["not opened yet"] += 1
            continue
        if x.get("index") != stamp["index"]:
            stats["stale (index changed since)"] += 1
        if x.get("docs") != stamp["docs.lua"]:
            stats["stale (docs.lua changed since)"] += 1
        stats["opened"] += 1
        if "same" not in x:
            defects.append(defect("viewer", "viewer", pid, "page did not open in the viewer",
                                  "%s %s" % (x.get("err") or "", " | ".join(x.get("notes") or [])[:200])))
            continue
        if x["same"]:
            stats["displayed == stored"] += 1
        else:
            what = "displayed text differs from the stored page"
            d = x.get("diff") or {}
            if r["sec"] != str(r["sec"])[:1] and r["tree"] == "system":
                what += " (the man %s picker opens `man %s %s`, not the %s page)" % (r["sec"][0], r["sec"][0], r["name"], r["sec"])
            defects.append(defect("viewer", "viewer", pid, what, json.dumps(d, ensure_ascii=False)[:350]))
        if "preview_same" in x:
            if x["preview_same"]:
                stats[":DocsFile preview == page"] += 1
            else:
                defects.append(defect("search", "viewer", pid, ":DocsFile preview differs from the page",
                                      json.dumps(x.get("preview_diff"), ensure_ascii=False)[:300]))
        elif r["kind"] == "page":
            defects.append(defect("search", "viewer", pid, "page has no :DocsFile row to preview", x.get("preview_err") or ""))
        # cross references
        nref, bad = 0, []
        for ref in x.get("refs") or []:
            nref += 1
            m = re.match(r"^(.*)\((.*)\)$", ref["ref"])
            nm, sec = m.group(1), m.group(2)
            pool = keys_n if r["tree"] == "netbsd" and (nm, sec) in keys_n else keys
            installed = (nm, sec) in pool or (nm, sec.lower()) in pool
            g = ref["g"]
            if g["result"] == "OPENED":
                f = resolve_cmd(g.get("cmd"))
                s = path_of_src.get(os.path.realpath(f)) if f else None
                got = (s["name"], s["sec"]) if s else None
                if installed:
                    tgt = pool.get((nm, sec)) or pool.get((nm, sec.lower()))
                    want_paths = {tgt["path"]}
                    okp = False
                    if f:
                        ss = path_of_src.get(os.path.realpath(f))
                        if ss and ((ss["name"], ss["sec"]) == (nm, sec) or
                                   (keys.get((ss["name"], ss["sec"])) or {}).get("path") in want_paths):
                            okp = True
                    if okp and pool is keys:
                        stats["refs: opens the referenced page"] += 1
                    else:
                        bad.append("%s -> opened %s (%s)" % (ref["ref"], g.get("title"), "%s(%s)" % got if got else f))
                else:
                    bad.append("%s (not installed) -> silently opened %s" % (ref["ref"], g.get("title")))
            elif g["result"] == "MESSAGE":
                if installed:
                    cw = g.get("cword") or nm
                    if cw not in mw_memo:
                        mw_memo[cw] = man_w(None, cw)
                    if mw_memo[cw]:
                        stats["refs: gd said 'No man page' though `man -w` finds it (gd's 5 s timeout, twice)"] += 1
                    bad.append("%s (installed) -> message %r" % (ref["ref"], g.get("msg", "")[:60]))
                else:
                    stats["refs: not installed, clear message"] += 1
            else:
                bad.append("%s -> nothing happened (cword %r)" % (ref["ref"], g.get("cword")))
        stats["refs followed"] += nref
        if bad:
            unresolved[pid] = len(bad)
            stats["refs wrong / unresolved"] += len(bad)
            defects.append(defect("viewer", "viewer-xref", pid, "%d of %d cross-references do not open the referenced page" % (len(bad), nref),
                                  "; ".join(bad[:4])))
    out = {"stats": dict(stats), "defects": defects, "unresolved_refs_per_page": unresolved, "stamp": stamp,
           "complete": not (stats["not opened yet"] or stats["stale (index changed since)"] or stats["stale (docs.lua changed since)"])}
    write_json("viewer.json", out)
    log("viewer: %d defects; %s" % (len(defects), dict(stats)))
    return out


# ── pickers ─────────────────────────────────────────────────────────────────

PICKERS_LUA = r"""
local IN = vim.json.decode(%(inp)s)
local out = {}
for _, k in ipairs(IN.keys) do
  local g = CAPTURE(function() vim.cmd("Docs " .. k) end)
  if g then
    local r = ROWS(g[1], g[2].cwd)
    local f = IN.dir .. "/picker-" .. k .. ".rows"
    WRITE(f, r)
    out[k] = { n = #r, opts = g[2].fzf_opts or {}, prompt = g[2].prompt or "", file = f }
  else
    out[k] = { n = 0, missing = true }
  end
end
local keys = {}
for _, e in ipairs(require("config.docs")._root_entries and require("config.docs")._root_entries() or {}) do keys[#keys + 1] = e.key end
out._root_keys = keys
io.stdout:write(vim.json.encode(out))
"""


def check_pickers(args):
    index = load_index()
    keys = ["man%d" % i for i in range(1, 9)] + ["manposix", "posix", "man1posix", "man3posix", "nbsd4", "nbsd9", "netbsd4", "netbsd9"]
    out, err = nvim_run(PICKERS_LUA % {"inp": json.dumps(json.dumps({"keys": keys, "dir": OUT}))})
    pk = json.loads(out[out.index("{"):])
    defects, stats = [], collections.Counter()
    rows_by = {}
    for k in keys:
        c = pk.get(k) or {}
        stats["rows " + k] = c.get("n", 0)
        if c.get("missing") or not c.get("n"):
            continue
        rows_by[k] = open(c["file"], "rb").read()
    for sec in range(1, 9):
        if "man%d" % sec not in rows_by:
            have = [r for r in index if r["tree"] == "system" and r["sec"][0] == str(sec)]
            if have:
                defects.append(defect("viewer", "pickers", "man%d" % sec, ":Docs man%d picker does not exist / lists nothing" % sec,
                                      "%d indexed pages in section %d (e.g. %s)" % (len(have), sec, ", ".join(page_id(r["tree"], r["sec"], r["name"]) for r in have[:5]))))
    posix = [r for r in index if "posix" in r["sec"]]
    if posix and not any(k in rows_by for k in ("manposix", "posix", "man1posix", "man3posix")):
        stats["POSIX section picker"] = 0
        defects.append(defect("viewer", "pickers", "POSIX", "no POSIX section picker (POSIX pages only reachable inside man1/man3/man7, and opened as the Linux page)",
                              "%d POSIX pages: %s" % (len(posix), dict(collections.Counter(r["sec"] for r in posix)))))
    parsed = {}
    for k, data in rows_by.items():
        lst = []
        for ln in data.decode("utf-8", "replace").split("\n"):
            if not ln:
                continue
            d = ln.split("\t")[0]
            m = re.match(r"^(\S+) \(([^)]+)\)\s+-\s+(.*)$", d)
            lst.append((m.group(1), m.group(2), m.group(3)) if m else (d.split(" ")[0], None, None))
        parsed[k] = lst
    for r in index:
        if r["tree"] != "system":
            continue
        k = "man" + r["sec"][0]
        if k not in parsed:
            continue
        pid = page_id(r["tree"], r["sec"], r["name"])
        hits = [x for x in parsed[k] if x[0] == r["name"] and x[1] == r["sec"]]
        if len(hits) == 0:
            if r["kind"] == "page":
                defects.append(defect("viewer", "pickers", pid, "page not listed in the :Docs %s picker" % k, r["path"]))
            else:
                stats["alias rows not in picker (allowed only if their NAME line lacks them)"] += 1
                if r["name"] in name_line_names(r["title"]):
                    defects.append(defect("viewer", "pickers", pid, "alias named on its page's NAME line not listed in the %s picker" % k, r["path"]))
            continue
        if len(hits) > 1:
            defects.append(defect("viewer", "pickers", pid, "listed %d times in the %s picker" % (len(hits), k), ""))
        stats["listed once" if len(hits) == 1 else "listed more than once"] += 1
        desc = re.split(r"\s+(?:\\?-|—|–)\s+", r["title"], maxsplit=1)
        desc = desc[1] if len(desc) > 1 else ""
        if " ".join(hits[0][2].split()) != " ".join(desc.split()):
            defects.append(defect("viewer", "pickers", pid, "picker label's description is not the page's NAME description",
                                  "label %r | page %r" % (hits[0][2][:100], desc[:100])))
        else:
            stats["label right"] += 1
    # typing the name puts it first
    for k, data in rows_by.items():
        if not k.startswith("man") or k not in parsed:
            continue
        fa = fzf_args((pk.get(k) or {}).get("opts"))
        names = sorted({x[0] for x in parsed[k]})
        group = collections.Counter(x[0] for x in parsed[k])

        def one(nm):
            got = fzf_filter(data, nm, fa, limit=max(5, group[nm] + 2))
            first = [g.split(" ")[0] for g in got]
            return nm, first

        with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
            for nm, first in ex.map(one, names):
                g = group[nm]
                if first[:g].count(nm) == g:
                    stats["typing the name puts it first (%s)" % k] += 1
                else:
                    defects.append(defect("search", "pickers", "%s in %s" % (nm, k), "typing the name does not put its row(s) first",
                                          "first rows: %s" % ", ".join(first[:4])))
    o = {"stats": dict(stats), "defects": defects, "stamp": state_stamp()}
    write_json("pickers.json", o)
    log("pickers: %d defects; %s" % (len(defects), dict(stats)))
    return o


# ── report ──────────────────────────────────────────────────────────────────

def write_report():
    parts = {}
    for c in CHECKS:
        parts[c] = load_json(c + ".json")
    stamp = state_stamp()
    allx = []
    for c, p in parts.items():
        if p:
            allx += p.get("defects", [])
    res = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "stamp": stamp,
           "checks": {c: ({"stats": p["stats"], "n_defects": len(p["defects"]), "stamp": p.get("stamp"),
                           "complete": p.get("complete", True)} if p else None) for c, p in parts.items()},
           "defects": allx}
    write_json("result.json", res)
    L = ["# Man pages: every page verified (man_verify.py)", "",
         "Generated %s. index.tsv sha %s (mtime %s), symbols.tsv sha %s." % (
             res["generated"], (stamp["index"] or "")[:12],
             datetime.datetime.fromtimestamp(stamp["index_mtime"]).isoformat(timespec="seconds") if stamp["index_mtime"] else "?",
             (stamp["symbols"] or "")[:12]),
         "Tool: `Resources/tools/man_verify.py`; test: `Resources/tools/tests/test_man_pages.py`; "
         "raw results: `%s/`." % OUT, ""]
    L += ["## Totals per check", "", "| check | ran against current index | complete | defects | numbers |", "|---|---|---|---|---|"]
    for c, p in parts.items():
        if not p:
            L.append("| %s | - | not run | - | - |" % c)
            continue
        cur = (p.get("stamp") or {}).get("index") == stamp["index"]
        L.append("| %s | %s | %s | %d | %s |" % (c, "yes" if cur else "**no (stale)**", "yes" if p.get("complete", True) else "**no**",
                                               len(p["defects"]), "; ".join("%s %s" % kv for kv in sorted(p["stats"].items()))))
    L.append("")
    by_owner = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in allx:
        by_owner[d["owner"]][(d["check"], d["what"] if not re.search(r"\d+ of \d+", d["what"]) else re.sub(r"\d+", "N", d["what"]))].append(d)
    for owner in ("build", "search", "viewer", "upstream"):
        groups = by_owner.get(owner)
        L.append("## Owner: %s (%d defects)" % (owner, sum(len(v) for v in (groups or {}).values())))
        L.append("")
        if not groups:
            L.append("None.")
            L.append("")
            continue
        for (check, what), ds in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            L.append("### [%s] %s: %d" % (check, what, len(ds)))
            L.append("")
            for d in ds:
                L.append("- `%s`: %s" % (d["page"], d["evidence"].replace("\n", " ")))
            L.append("")
    for c in ("content", "viewer"):
        p = parts.get(c)
        if c == "content" and p and p.get("hyphenation_pages"):
            L.append("## Hyphenation splits per page")
            L.append("")
            L.append(", ".join("%s %d" % kv for kv in sorted(p["hyphenation_pages"].items())))
            L.append("")
        if c == "viewer" and p and p.get("unresolved_refs_per_page"):
            L.append("## Unresolved / wrong cross-references per page")
            L.append("")
            L.append(", ".join("%s %d" % kv for kv in sorted(p["unresolved_refs_per_page"].items())))
            L.append("")
    if parts.get("render") and parts["render"].get("warnings"):
        L.append("## Render warnings on stderr (informational)")
        L.append("")
        for k, v in sorted(parts["render"]["warnings"].items()):
            L.append("- `%s`: %s" % (k, v.replace("\n", " | ")[:250]))
        L.append("")
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    log("report: %s (%d defects)" % (REPORT, len(allx)))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "report", "status"])
    ap.add_argument("--only", action="append", default=[], choices=CHECKS)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--nvims", type=int, default=2)
    ap.add_argument("--fresh", action="store_true", help="ignore resumable results")
    ap.add_argument("--skip-global", action="store_true", help="skip the :DocsGrep! probes")
    ap.add_argument("--keep-code", action="store_true",
                    help="resume search/viewer results computed against an older docs.lua / search.lua (index unchanged)")
    ap.add_argument("--wave", type=int, default=3, help="viewer: renders started at once per nvim")
    ap.add_argument("--match", default=None, help="(debugging) only rows whose id matches this regex")
    args = ap.parse_args(argv)
    args.jobs = max(1, min(6, args.jobs))
    args.nvims = max(1, min(2, args.nvims))
    try:
        os.nice(10)
    except OSError:
        pass
    os.makedirs(OUT, exist_ok=True)
    if args.cmd == "status":
        for c in CHECKS:
            p = load_json(c + ".json")
            print(c, "not run" if not p else "%d defects, stamp current: %s, complete %s" % (
                len(p["defects"]), (p.get("stamp") or {}).get("index") == state_stamp()["index"], p.get("complete", True)))
        return 0
    if args.cmd == "run":
        fns = {"inventory": check_inventory, "render": check_render, "content": check_content, "index": check_index,
               "search": check_search, "viewer": check_viewer, "pickers": check_pickers}
        for c in (args.only or CHECKS):
            t0 = time.time()
            log("== %s" % c)
            fns[c](args)
            log("== %s done in %.0f s" % (c, time.time() - t0))
    write_report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
