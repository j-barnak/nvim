#!/usr/bin/env python3
"""Invariant checks for :Docs entries, generated from ground truth.

    docs_invariants.py --entry KEY [--entry KEY ...] [--spec SPEC] [--tier fast|full]
                       [--seed N] [--jobs N] --out DIR [--work DIR] [--keep-work]
                       [--timeout-scale X] [--no-regressions]

Writes DIR/<slug>.json per entry (slug = re.sub(r"[^\\w\\-.]+", "_", key)[:80]):

    {"key", "tool": "docs_invariants.py", "tier", "seed", "generated", "complete", "secs",
     "checks": {"File": {...}, "Grep": {...}, "Symbol": {...}, "Menus": {...}}}

each check {"passed": int, "failures": [{"id", "msg", "owner"}] (at most 50 per
class), "counts": {class: failures}, "info": {coverage numbers}} or {"na": reason}.
Owners: search | viewer | build | converter | content | test.

Everything goes through the real code paths of lua/config/docs.lua (and
lua/config/docs/search.lua), headless, in Resources/tools/docs_invariants.lua
(run inside the docs_dump.lua harness like tests/root_entry_probe.lua):

  collect (nvim)  the entry's spec, set name, scopes (M._set_scopes), the
                  :DocsFile / :DocsSymbol rows and fzf options as the pickers
                  got them, the live :DocsGrep command (checked equal to
                  M._grep_pipeline), its regex-mode and global templates, the
                  live :DocsSymbol command.
  judge (python, own process)
     File    ground truth = every page on disk of the entry's sets (the scope
             trees; a frozen web set's index.tsv rows whose page is cached; a
             site's api/ beside it): listed exactly once, a real title (no
             hash / raw path), nothing from other sets; typing its title, its
             file name, its path puts it in the top 3 (`fzf --filter` with the
             picker's own options; rows ranked above it with the same title
             count as ties).
     Grep    the docs_grep_fmt.py run pipeline, in process: main() itself on
             the ctx file docs.lua wrote, with ripgrep's lines served from one
             scan of the scope (every heading / fence line, every symbol-index
             row); exhaustive (fast tier: a seeded sample past a cap):
             every heading of every page finds that page at that line in the
             top 3 (rows above with the same heading are ties); every
             API-index name's first row is one of its defining pages. A
             seeded sample of the same queries is run through the REAL live
             command (the string the picker runs) and must agree. Negatives
             (real command): made-up words -> No-match header, 0 rows;
             metacharacters, leading dash, quotes, unicode, very long and
             blank queries are safe; an invalid regex in regex mode shows
             rg's error; no row ever leaves the scope. Full tier: seeded
             sentences / identifiers per page find it in the top 5, headings
             through the global command.
     Symbol  every :DocsSymbol row lands (file, line) on a line that shows
             its name; an exact name is the first row of the scoped list
             (fzf --filter, picker options) and of the global live search.
  act (nvim)      Enter on a seeded sample of :DocsFile / :DocsSymbol /
                  :DocsGrep rows through each picker's default action: the page
                  opens (the row's file), the landing line, the picker's
                  preview == the page; the menus: every row of every level (a
                  seeded sample of a long level) opens, labels unique and
                  meaningful, typing a row's label puts it first, previews
                  present, ctrl-g on every level.

Seeds rotate (default: today's date as YYYYMMDD); every failure is appended
to tests/fixtures/invariants_regressions.jsonl and its query is re-checked on
every later run of that entry. Processes: a bounded pool (--jobs, default 4),
everything nice'd, every child in its own session with PDEATHSIG, killed by
process group on a timeout, on exit and on SIGINT / SIGTERM.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import collections
import concurrent.futures as cf
import ctypes
import datetime
import hashlib
import io
import json
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.normpath(os.path.join(HERE, "..", ".."))
LUA = os.path.join(HERE, "docs_invariants.lua")
FIXTURES = os.path.join(HERE, "tests", "fixtures")
REGRESSIONS = os.environ.get("DOCS_INV_REGRESSIONS") or os.path.join(FIXTURES, "invariants_regressions.jsonl")
SCRATCH = os.environ.get("DOCS_VERIFY_SCRATCH") or \
    "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
NVIM = os.environ.get("DOCS_INV_NVIM") or "nvim"
CHECKS = ["File", "Grep", "Symbol", "Menus"]
OWNERS = ("search", "viewer", "build", "converter", "content", "test")
MAX_LISTED = 50

TIERS = {
    "fast": dict(judge_budget=1200, file_rank=1500, headings=800, api=600, sym_exact=1500, sym_landing=600000, cross=8, whole_scope_mb=40,
                 symlive=3, made_up=1, negatives="one-per-kind", open_file=20, open_symbol=12, open_grep=8, sentences=0, global_q=0,
                 menu_all=30, menu_sample=6, menu_descend=3, menu_budget=90, act_budget=240,
                 t_collect=600, t_judge=2000, t_act=1500),
    "full": dict(judge_budget=3000, file_rank=10 ** 9, headings=40000, api=30000, sym_exact=20000, sym_landing=10 ** 9, cross=40, whole_scope_mb=200,
                 symlive=30, made_up=2, negatives="all", open_file=120, open_symbol=60, open_grep=40, sentences=300, global_q=20,
                 menu_all=80, menu_sample=20, menu_descend=8, menu_budget=600, act_budget=1500,
                 t_collect=900, t_judge=4500, t_act=3000),
}

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
HASHY = re.compile(r"^[0-9a-f]{12,}$|(?<![0-9a-f])[0-9a-f]{40,64}(?![0-9a-f])")
PATHY = re.compile(r"^[\w.+@-]*(/[\w.+@,-]+)+/?$|^[\w.+@,-]+\.(md|rst|txt|html?|adoc|xml|org|texi|pod)$", re.I)
DOC_EXT = {"md", "markdown", "rst", "txt", "adoc", "asciidoc", "html", "htm", "texi", "texinfo", "pod", "org",
           "tex", "man", "mdx", "ipynb"}
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
HEAD_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*$")
SEP = "\x01"
# translated copies (docs_grep_fmt.TRANSLATION_RE's rule): off by default in every picker
TRANSLATION_RE = re.compile(r"/translations/|/(?:zh|ja|ko|ru)(?:[-_][A-Za-z]{2,4})?/|/(?:zh_CN|zh_TW|ja_JP|ko_KR|it_IT|sp_SP|pt_BR|es_ES|fr_FR|de_DE|ru_RU)/")


def slug(s):
    return re.sub(r"[^\w\-.]+", "_", s)[:80]


def jlog(msg):
    """Progress of a judge process (its stderr is the entry's judge.log)."""
    sys.stderr.write("[judge %s] %s\n" % (time.strftime("%H:%M:%S"), msg))
    sys.stderr.flush()


def default_seed(day=None):
    """The seed of a run: the date as YYYYMMDD, so every day samples anew."""
    return int((day or datetime.date.today()).strftime("%Y%m%d"))


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


LOG_LOCK = threading.Lock()
T0 = time.time()


def log(msg):
    with LOG_LOCK:
        sys.stderr.write("[inv %s +%4ds] %s\n" % (time.strftime("%H:%M:%S"), time.time() - T0, msg))
        sys.stderr.flush()


# ── processes: own session, PDEATHSIG, killed by group ───────────────────────

STOP = threading.Event()
_LIVE = {}
_LIVE_LOCK = threading.Lock()
_libc = None


def _child_setup():
    try:
        global _libc
        if _libc is None:
            _libc = ctypes.CDLL("libc.so.6", use_errno=True)
        _libc.prctl(1, signal.SIGKILL, 0, 0, 0)  # PR_SET_PDEATHSIG
    except Exception:
        pass


def killpg(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        pass


def kill_all():
    with _LIVE_LOCK:
        pids = list(_LIVE)
    for p in pids:
        killpg(p)


def run(argv, timeout, input_text=None, cwd=None, env=None, log_file=None):
    """-> (rc, stdout, stderr). rc 124 = timeout, 130 = interrupted. The child
    starts its own session; its whole process group is killed afterwards."""
    if STOP.is_set():
        return 130, "", "interrupted"
    out_fh = open(log_file, "ab") if log_file else None
    try:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=out_fh or subprocess.PIPE, cwd=cwd or CONFIG,
                             env=env, start_new_session=True, preexec_fn=_child_setup)
    except OSError as e:
        if out_fh:
            out_fh.close()
        return 127, "", str(e)
    with _LIVE_LOCK:
        _LIVE[p.pid] = True
    try:
        try:
            o, e = p.communicate(input=input_text.encode("utf-8") if input_text is not None else None, timeout=timeout)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            killpg(p.pid)
            o, e = p.communicate()
            rc = 124
        if STOP.is_set() and rc != 0:
            rc = 130
        return rc, (o or b"").decode("utf-8", "replace"), (e or b"").decode("utf-8", "replace")
    finally:
        killpg(p.pid)  # nothing it started survives it
        with _LIVE_LOCK:
            _LIVE.pop(p.pid, None)
        if out_fh:
            out_fh.close()


def install_signal_handlers():
    def h(signum, _frame):
        STOP.set()
        kill_all()
        log("signal %d: children killed" % signum)
        os._exit(130)
    signal.signal(signal.SIGINT, h)
    signal.signal(signal.SIGTERM, h)
    import atexit
    atexit.register(kill_all)


# ── results ───────────────────────────────────────────────────────────────────

class Check(object):
    def __init__(self, name):
        self.name = name
        self.passed = 0
        self.failures = []
        self.counts = collections.Counter()
        self.info = collections.Counter()
        self.na = None
        self.replay = []  # (id, replay spec) of failures, for the regression file

    def ok(self, n=1):
        self.passed += n

    def fail(self, cls, ident, msg, owner, replay=None):
        assert owner in OWNERS, owner
        self.counts[cls] += 1
        if sum(1 for f in self.failures if f["id"].split(" ", 1)[0] == cls) < MAX_LISTED:
            self.failures.append({"id": ident[:400], "msg": msg[:600], "owner": owner})
        self.replay.append((ident[:400], replay))

    def to_json(self):
        if self.na is not None:
            return {"na": self.na}
        return {"passed": self.passed, "failures": self.failures, "counts": dict(self.counts), "info": dict(self.info)}


def expand(p, frozen, data):
    if p.startswith("@F/"):
        return frozen + p[2:]
    if p.startswith("@D/"):
        return data + p[2:]
    return p


def read_lines(path, cache=None, limit=None):
    if cache is not None and path in cache:
        return cache[path]
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().split("\n")
        if lines and lines[-1] == "":
            lines.pop()
    except OSError:
        lines = None
    if cache is not None:
        if limit and len(cache) > limit:
            cache.clear()
        cache[path] = lines
    return lines


def plain(s):
    """A heading / row as the reader sees it: markup concealed, but a code
    span's contents kept verbatim (`**kwargs` in a signature is text)."""
    s = ANSI.sub("", s)
    parts = re.split(r"(`+)(.+?)\1", s)
    out = []
    # re.split with 2 groups: [text, ticks, code, text, ticks, code, ..., text]
    for i in range(0, len(parts), 3):
        out.append(_plain_text(parts[i]))
        if i + 2 < len(parts):
            out.append(parts[i + 2].strip(" ") if parts[i + 2].strip() else parts[i + 2])
    s = "".join(out)
    s = re.sub(r"\s*\{#[^}]*\}\s*$", "", s)
    s = re.sub(r"\s*\[source\]$", "", s)
    s = re.sub(r"\s+#+\s*$", "", s)
    return " ".join(s.split())


def _plain_text(s):
    """Markup outside code spans: HTML tags, links, escapes, emphasis."""
    # (HTML tags only: <T>, <=> and Vec<u8> are text)
    s = re.sub(r"</?(?:a|span|code|em|strong|b|i|br|sup|sub|div|p|img|kbd|var|small|u|s|del|ins|mark|abbr|wbr)\b[^>\n]*>", "", s)
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s)
    # emphasis markers first (concealed in the viewer), then the escapes: an
    # escaped \*\*kwargs is the text **kwargs, not bold
    s = re.sub(r"(?<!\\)\*\*(?=\S)(.+?)(?<=[^\s\\])\*\*", r"\1", s)
    s = re.sub(r"(?<![\w*\\])\*(?=\S)([^*\n]*?[^\s\\])\*(?![\w*])", r"\1", s)
    s = re.sub(r"(?<=[A-Za-z0-9])\*(?=\S)([^*\n]*?[^\s\\])\*(?![\w*])", r"\1", s)
    s = re.sub(r"\\([^\w\s]|_)", r"\1", s)
    return s


def norm(s):
    return plain(s).lower()


def alnum(s):
    s = re.sub(r"\\([^\w\s])", r"\1", s or "")
    return re.sub(r"[^\w]", "", s.replace("`", "").replace("*", "").lower())


# A heading query is the WHOLE heading as displayed (ruling, 2026-12-01: a
# reader types or pastes all of it; a cut query is ambiguous). Only beyond
# what the pipeline can take is it cut, and then the target page counts at any
# heading that starts with the cut text.
HEAD_QMAX = 300


def cut_query(q, n=80):
    if len(q) <= n:
        return q
    q = q[:n]
    return q.rsplit(" ", 1)[0] if " " in q[20:] else q


# ── fzf ranking with the picker's own options ────────────────────────────────

def _walk_mod():
    sys.path.insert(0, HERE)
    sys.path.insert(0, os.path.join(HERE, "tests"))
    import docs_walk_all  # noqa: E402  (Matcher, fzf_args: the walker's own fzf model)
    return docs_walk_all


class Ranker(object):
    """fzf --filter over a picker's rows (the walker's Matcher narrows the
    candidates; fzf ranks them)."""

    def __init__(self, rows, fzf_opts):
        W = _walk_mod()
        self.m = W.Matcher(rows, fzf_opts)
        self.cache = {}
        self.calls = 0

    def prefetch(self, queries, workers=3):
        """Rank several queries at once (each fzf run is mostly process start-up)."""
        todo = [q for q in dict.fromkeys(queries) if q not in self.cache]
        if len(todo) < 8:
            return
        with cf.ThreadPoolExecutor(workers) as ex:
            list(ex.map(self.order, todo))

    def order(self, query):
        if query in self.cache:
            return self.cache[query]
        cand = self.m.candidates(query)
        idxs = cand if cand is not None else list(range(len(self.m.rows)))
        if len(idxs) <= 1:
            res = list(idxs)
        else:
            self.calls += 1
            inp = "\n".join(self.m.rows[j] for j in idxs) + "\n"
            rc, out, _ = run(self.m.args + ["--filter", query], 120, input_text=inp)
            where = collections.defaultdict(list)
            for j in idxs:
                where[self.m.rows[j]].append(j)
            res = []
            for line in out.split("\n"):
                if line in where and where[line]:
                    res.append(where[line].pop(0))
        if len(self.cache) > 20000:
            self.cache.clear()
        self.cache[query] = res
        return res


class FuncRanker(object):
    """A picker's own query-aware ranker, named "module:function" (a module
    in Resources/tools): function(rows, query) -> the rows (or their indexes)
    best first. The adapter :DocsFile / :DocsSymbol use once their ranking
    leaves fzf (--file-ranker / --symbol-ranker, or DOCS_INV_FILE_RANKER /
    DOCS_INV_SYMBOL_RANKER)."""

    def __init__(self, rows, spec, kind=None):
        import importlib
        sys.path.insert(0, HERE)
        mod, fn = spec.split(":", 1)
        f = getattr(importlib.import_module(mod), fn)
        # rank_list(rows, query, kind) takes the picker kind; others (rows, query)
        self.fn = (lambda rs, q: f(rs, q, kind)) if (kind and fn == "rank_list") else f
        self.rows = rows
        self.calls = 0
        self.where = collections.defaultdict(list)
        for i, r in enumerate(rows):
            self.where[r].append(i)
        # the live command's own prefilter (docs_grep_fmt list_main): ripgrep
        # keeps the rows holding the query's longest word, case-insensitively
        low = [r.lower() for r in rows]
        self.starts, pos = [], 0
        for t in low:
            self.starts.append(pos)
            pos += len(t) + 1
        self.big = "\n".join(low)

    def candidates(self, query):
        words = query.split()
        if not words:
            return list(range(len(self.rows)))
        w = max(words, key=len).lower()
        import bisect
        out = set()
        i = self.big.find(w)
        while i >= 0:
            out.add(bisect.bisect_right(self.starts, i) - 1)
            i = self.big.find(w, i + 1)
        return sorted(out)

    def order(self, query):
        self.calls += 1
        idx = self.candidates(query)
        sub = [self.rows[i] for i in idx]
        res = self.fn(sub, query)
        if res is None:
            return []
        local = collections.defaultdict(list)
        for k, i in enumerate(idx):
            local[sub[k]].append(i)
        res = [x if not isinstance(x, int) else sub[x] for x in res]
        res = [local[x].pop(0) if local.get(x) else x for x in res]
        out, used = [], set()
        for x in res or []:
            if isinstance(x, int):
                i = x
            else:
                i = next((j for j in self.where.get(x, []) if j not in used), None)
            if i is not None and i not in used:
                used.add(i)
                out.append(i)
        return out


DEFAULT_LIST_RANKER = "docs_grep_fmt:rank_list"


def list_ranker_spec(spec):
    """The ranker for :DocsFile / :DocsSymbol: the one named, else the
    pickers' own (docs_grep_fmt.rank_list) when it exists, else fzf ("fzf")."""
    if spec:
        return None if spec == "fzf" else spec
    try:
        sys.path.insert(0, HERE)
        import docs_grep_fmt
        return DEFAULT_LIST_RANKER if hasattr(docs_grep_fmt, "rank_list") else None
    except Exception:
        return None


def make_ranker(rows, fzf_opts, spec=None, kind=None):
    """One adapter per picker kind: fzf --filter with the picker's options
    (menus), or a named query-aware ranker (:DocsFile / :DocsSymbol)."""
    return FuncRanker(rows, spec, kind) if spec else Ranker(rows, fzf_opts)


FZF_SYNTAX = re.compile(r"(^|\s)['^!]|\$(\s|$)|(^|\s)\|(\s|$)")


# ── ground truth: the pages of a scope ───────────────────────────────────────

SKIP_FILES = {"index.tsv", "symbols.tsv", "tags.txt", "source.txt", "tags", "api-index.tsv", "CMakeLists.txt",
              "requirements.txt", "LICENSE.txt", "COPYING.txt"}


def is_doc_file(name):
    if name.startswith(".") or name in SKIP_FILES:
        return False
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return name.upper().startswith("README")
    if re.match(r"requirements[-\w]*\.txt$|CMakeLists", name):
        return False
    ext = ext.lower()
    if ext in DOC_EXT:
        return True
    return bool(re.fullmatch(r"\d\w*", ext)) and "." in stem  # a man page: ls.1, epoll.7const


def walk_tree(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and not re.search(r"\.new(\.|$)|\.tmp$|^\.stage", x))
        for f in sorted(files):
            full = os.path.join(d, f)
            # (a symlink to another page of the tree is that page: ripgrep
            # reads the target, the alias is not a page of its own)
            if is_doc_file(f) and not (os.path.islink(full) and os.path.realpath(full).startswith(os.path.realpath(root) + "/")):
                out.append(full)
    return out


def webcache_file(url, frozen, data):
    sha = hashlib.sha256(url.encode("utf-8")).hexdigest()
    for root in (frozen, data):
        for sub in ("", "local/"):
            f = "%s/.webcache/%s%s.txt" % (root, sub, sha)
            if os.path.exists(f):
                return f
    return None


FLY_STALE = []  # rendered pages outside the current inventory (left out of the truth)


def fly_files(slug, data):
    """The files an on-the-fly set "fly:<slug>" is: as M._fly_pages and the
    grep's scope (search.lua) make them."""
    fly = os.path.join(data, ".flyidx")
    out = []
    txt = os.path.join(fly, slug + ".txt")
    if os.path.isfile(txt):
        out.append(txt)
    setname = slug
    inv = set()  # the CURRENT inventory's page keys (column 2)
    try:
        with open(os.path.join(fly, slug + ".tsv"), encoding="utf-8", errors="replace") as fh:
            for i, ln in enumerate(fh):
                f = ln.rstrip("\n").split("\t")
                if i == 0 and len(f) >= 5 and f[4]:
                    setname = f[4]
                if len(f) > 1:
                    inv.add(f[1])
    except OSError:
        pass
    for d in (os.path.join(data, ".webcache"), os.path.join(data, ".webcache", "local")):
        try:
            with open(os.path.join(d, "rendered.tsv"), encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    p = ln.rstrip("\n").split("\t")
                    if len(p) >= 5 and p[4] == setname:
                        f = os.path.join(d, p[0] + ".txt")
                        if inv and p[3] not in inv:
                            # a page rendered for a package / interpreter the
                            # inventory no longer has: stale cache, not truth
                            FLY_STALE.append(f)
                            continue
                        if os.path.isfile(f) and f not in out:
                            out.append(f)
        except OSError:
            pass
    if slug == "pydoc":
        names = os.path.join(data, ".webcache", "local", "pydoc-names", "symbols.tsv")
        if os.path.isfile(names):
            out.append(names)
    return out


def ground_truth(scopes, frozen, data):
    """-> (units, roots): units are dicts kind=file (path, rel, base) or
    kind=web (url, title, path = the cached page or None)."""
    units, roots = [], []
    seen = set()
    for sc in scopes:
        if sc.startswith("fly:"):
            # an on-the-fly set (pydoc, OCaml, a crate): its index, the pages
            # rendered from it (rendered.tsv rows of its set) and, for pydoc,
            # the name index beside them
            for f in fly_files(sc[4:], data):
                roots.append(f)
                if f not in seen and f.endswith(".txt") and "/.webcache/" in f:
                    # (its pages; the index and the name index are searched, not listed)
                    seen.add(f)
                    units.append({"kind": "file", "path": f, "rel": os.path.basename(f), "base": os.path.basename(f)})
            continue
        sc = os.path.normpath(sc)
        if os.path.isfile(sc):
            if sc not in seen:
                seen.add(sc)
                units.append({"kind": "file", "path": sc, "rel": os.path.basename(sc), "base": os.path.basename(sc)})
            roots.append(sc)
            continue
        if not os.path.isdir(sc):
            continue
        idx = os.path.join(sc, "index.tsv")
        top = os.listdir(sc)
        web = os.path.isfile(idx) and not any(n.endswith((".md", ".txt", ".rst")) and n not in SKIP_FILES for n in top)
        roots.append(sc)
        if web:
            with open(idx, encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    p = ln.rstrip("\n").split("\t")
                    if len(p) < 2 or not re.match(r"https?://", p[-1]):
                        continue
                    url, title = p[-1], p[-2]
                    if url in seen:
                        continue
                    seen.add(url)
                    units.append({"kind": "web", "url": url, "title": title, "frag": "#" in url,
                                  "path": webcache_file(url.split("#")[0], frozen, data)})
            continue
        trees = [(sc, "")]
        if os.path.basename(sc) == "site" and os.path.isdir(os.path.join(os.path.dirname(sc), "api")):
            trees.append((os.path.join(os.path.dirname(sc), "api"), "api/"))
            roots.append(os.path.dirname(sc))
        for root, pfx in trees:
            for f in walk_tree(root):
                if f in seen:
                    continue
                if TRANSLATION_RE.search(f):
                    continue  # (translations are listed / searched only with ctrl-t)
                seen.add(f)
                units.append({"kind": "file", "path": f, "rel": pfx + os.path.relpath(f, root), "base": os.path.basename(f)})
    return units, roots


def stem_of(base):
    for ext in (".md", ".txt", ".markdown", ".rst", ".html", ".htm"):
        if base.endswith(ext):
            return base[:-len(ext)]
    return base


# ── picker rows ───────────────────────────────────────────────────────────────

def file_row(row, frozen, data):
    f = row.split("\t")
    disp = ANSI.sub("", f[0])
    return {"row": row, "disp": disp, "title": re.split(r"\s{2}\[", disp)[0].strip(), "kind": f[1] if len(f) > 1 else "",
            "path": os.path.normpath(expand(f[2], frozen, data)) if len(f) > 2 and f[2] else "",
            "lnum": int(f[3]) if len(f) > 3 and f[3].isdigit() else 0,
            "url": f[10] if len(f) > 10 else "", "frag": f[11] if len(f) > 11 else ""}


def symbol_row(row, frozen, data):
    f = row.split("\t")
    name = f[8] if len(f) > 8 and f[8] else ANSI.sub("", f[0])
    m = re.match(r"\s*\(([^)]*)\)", ANSI.sub("", f[1])) if len(f) > 1 else None
    return {"row": row, "shown": ANSI.sub("", f[0]), "name": name, "kind": m.group(1) if m else "",
            "path": os.path.normpath(expand(f[3], frozen, data)) if len(f) > 3 and f[3] else "",
            "lnum": int(f[4]) if len(f) > 4 and f[4].isdigit() else 0}


def grep_rows(out):
    """The live command's output -> (header, rows); rows: dicts with path / lnum / text."""
    lines = out.split("\n")
    header = None
    rows, msgs = [], []
    for i, l in enumerate(lines):
        if not l:
            continue
        f = l.split("\t")
        if i == 0:
            header = ANSI.sub("", f[0])
            continue
        kind = f[1] if len(f) > 1 else ""
        if kind in ("x", "n") or len(f) < 4 or not f[2]:
            msgs.append(ANSI.sub("", f[0]))
            continue
        rows.append({"line": l, "disp": ANSI.sub("", f[0])[:200], "kind": kind, "path": os.path.normpath(f[2]),
                     "lnum": int(f[3]) if f[3].isdigit() else 0, "title": f[6] if len(f) > 6 else "",
                     "text": f[7] if len(f) > 7 else ""})
    return header, rows, msgs


# ── the live pipeline, in process (docs_grep_fmt.main with served rg lines) ──

class Emulator(object):
    """docs_grep_fmt.main(["run", ctx, q]) with ripgrep replaced by the lines
    of one scan of the scope: every heading / fence line of every page and
    every symbol-index row (the only lines that can rank as a name or a
    heading: tiers 0 and 1). Everything else (parse, ranking, passes,
    header) is the module's own code."""

    def __init__(self, fmt, ctxfile, recs):
        self.fmt = fmt
        self.ctxfile = ctxfile
        self.recs = recs  # [(path, lnum, text)]
        lows = [r[2].lower() for r in recs]
        self.starts = []
        pos = 0
        for t in lows:
            self.starts.append(pos)
            pos += len(t) + 1
        self.big = "\n".join(lows)
        self._rx = {}
        self._anc = {}
        lib0 = fmt.Lib
        cache = {}

        def lib(ctx):
            k = json.dumps(ctx, sort_keys=True)
            if k not in cache:
                cache[k] = lib0(ctx)
            return cache[k]
        self.lib = lib

    def _under(self, path, paths):
        a = self._anc.get(path)
        if a is None:
            a = set()
            p = path
            while p and p != "/":
                a.add(p)
                p = os.path.dirname(p)
            self._anc[path] = a
        return not a.isdisjoint(paths)

    def _ids(self, q):
        toks = re.findall(r"[A-Za-z0-9]{2,}", q)
        if not toks:
            return range(len(self.recs))
        t = max(toks, key=len).lower()
        import bisect
        out = set()
        i = self.big.find(t)
        while i >= 0:
            out.add(bisect.bisect_right(self.starts, i) - 1)
            i = self.big.find(t, i + 1)
        return sorted(out)

    def fake_rg(self, argv, coll):
        i = argv.index("-e")
        pat = argv[i + 1]
        j = argv.index("--", i)
        paths = set(os.path.normpath(p) for p in argv[j + 1:])
        flags = re.I if "-i" in argv[:i] else 0
        key = (pat, flags)
        rx = self._rx.get(key)
        if rx is None:
            try:
                rx = re.compile(self.fmt.py_regex(pat), flags)
            except re.error as e:
                coll.msgs.append("regex parse error: %s" % e)
                return
            self._rx[key] = rx
        out = []
        for k in self._cur_ids:
            path, lnum, text = self.recs[k]
            if not self._under(path, paths):
                continue
            m = rx.search(text)
            if m:
                col = len(text[:m.start()].encode("utf-8")) + 1
                out.append(("%s%s%d%s%d%s%s\n" % (path, SEP, lnum, SEP, col, SEP, text)).encode("utf-8"))
        coll.feed(out)

    def run(self, q):
        fmt = self.fmt
        self._cur_ids = self._ids(q)
        saved = (fmt.run_rg, fmt.Lib, sys.stdout, getattr(fmt, "find_elsewhere", None), getattr(fmt, "count_files", None))
        fmt.run_rg, fmt.Lib = self.fake_rg, self.lib
        # (with no hit, the header names the other sets that have one: a
        # whole-library search that only changes the header text)
        if saved[3]:
            fmt.find_elsewhere = lambda *a, **k: ""
        if saved[4]:
            fmt.count_files = lambda *a, **k: 0
        buf = io.StringIO()
        sys.stdout = buf
        t = time.time()
        try:
            fmt.main(["docs_grep_fmt.py", "run", self.ctxfile, q])
        finally:
            fmt.run_rg, fmt.Lib, sys.stdout = saved[:3]
            if saved[3]:
                fmt.find_elsewhere = saved[3]
            if saved[4]:
                fmt.count_files = saved[4]
        dt = time.time() - t
        if dt > 3:
            jlog("slow in-process query %.1fs: %r" % (dt, q[:80]))
        return buf.getvalue()


def heading_scan(ctx, universe, md_files, every_line=False):
    """-> {path: [(lnum, text)]} of every heading / fence line of the markdown
    files (ripgrep over the universe, in line order); every line of every
    file of the universe with every_line."""
    out = collections.defaultdict(list)
    files = list(universe) if every_line else [f for f in universe if f in md_files]
    pat = "" if every_line else r"^\s{0,3}(#{1,6}(\s|$)|`{3,}|~{3,})"
    for k in range(0, len(files), 2000):
        chunk = files[k:k + 2000]
        rc, o, _ = run(["rg", "--no-config", "-n", "--no-heading", "--with-filename", "--field-match-separator", SEP,
                        "--color=never", "-e", pat, "--"] + chunk, 600)
        for ln in o.split("\n"):
            p = ln.split(SEP, 2)
            if len(p) == 3 and p[1].isdigit():
                out[p[0]].append((int(p[1]), p[2]))
    for p in out:
        out[p].sort()
    return out


def headings_of(lines):
    """[(lnum, level, text, fenced)] with CommonMark fences (a closing fence
    is the same character, at least as long, nothing after it)."""
    res = []
    fence = None
    for lnum, t in lines:
        m = FENCE_RE.match(t)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence) and not m.group(2).strip():
                fence = None
            continue
        h = HEAD_RE.match(t)
        if h:
            res.append((lnum, len(h.group(1)), h.group(2), fence is not None))
    return res


def universe_of(ctx):
    """The files the scoped search reads: ctx paths (a directory through rg
    --files with the search's own rg options; .webcache through the scope's shas)."""
    shas = None
    if ctx.get("scope_shas"):
        try:
            with open(ctx["scope_shas"], encoding="utf-8") as fh:
                shas = {ln.strip() for ln in fh if ln.strip()}
        except OSError:
            shas = set()
    args = [a for a in (ctx.get("rg_args") or []) if a not in ("--line-number", "--column", "--no-heading",
                                                                 "--with-filename", "--color=never")]
    files = []
    for p in ctx.get("paths") or []:
        if os.path.isfile(p):
            files.append(os.path.normpath(p))
        elif os.path.isdir(p):
            if p.rstrip("/").endswith("/.webcache") and shas is not None:
                for s in sorted(shas):
                    for sub in ("", "local/"):
                        f = "%s/%s%s.txt" % (p.rstrip("/"), sub, s)
                        if os.path.exists(f):
                            files.append(f)
            else:
                rc, o, _ = run(["rg", "--no-config", "--files"] + args + ["--", p], 600)
                files += [os.path.normpath(x) for x in o.split("\n") if x]
    conv = []
    if ctx.get("conv_map"):
        try:
            with open(ctx["conv_map"], encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    q = ln.rstrip("\n").split("\t")
                    if len(q) == 2:
                        conv.append(os.path.normpath(q[0]))
        except OSError:
            pass
    return list(dict.fromkeys(files + conv))


# ── regression file ───────────────────────────────────────────────────────────

_REG_LOCK = threading.Lock()


def load_regressions(key):
    out = []
    try:
        with open(REGRESSIONS, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("key") == key and r.get("replay"):
                    out.append(r)
    except OSError:
        pass
    return out


def append_regressions(key, tier, seed, checks):
    with _REG_LOCK:
        have = set()
        try:
            with open(REGRESSIONS, encoding="utf-8") as fh:
                for ln in fh:
                    try:
                        r = json.loads(ln)
                        have.add((r.get("key"), r.get("id")))
                    except ValueError:
                        pass
        except OSError:
            pass
        new = []
        for name, c in checks.items():
            for ident, rp in c.replay:
                if ident.startswith("harness:") or not rp:
                    # (a crash of this tool is no case; a failure with no query
                    # to replay - a page missing from a list - is re-found by
                    # every run anyway, exhaustively)
                    continue
                if (key, ident) in have:
                    continue
                have.add((key, ident))
                new.append({"key": key, "check": name, "id": ident, "replay": rp, "tier": tier, "seed": seed,
                            "first_seen": now_iso()})
        if new:
            os.makedirs(os.path.dirname(REGRESSIONS), exist_ok=True)
            with open(REGRESSIONS, "a", encoding="utf-8") as fh:
                for r in new:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return len(new)


# ── judge: everything that needs no nvim (own process) ───────────────────────

NEG_QUERIES = [
    ("meta", "a.b*c(d"), ("meta", "[x"), ("meta", "foo|bar"), ("meta", "(?<"), ("meta", "\\"), ("meta", "$HOME"),
    ("meta", "^"), ("meta", "{1,2}"), ("meta", "a+b?"), ("dash", "-o"), ("dash", "--help"), ("dash", "-e"),
    ("quote", "'"), ("quote", '"'), ("quote", "it's"), ("quote", '"quoted words"'), ("quote", "`code`"),
    ("unicode", "größe"), ("unicode", "日本語"), ("unicode", "→ ←"), ("unicode", "\U0001F600"),
    ("long", "lorem ipsum " * 90), ("blank", ""), ("blank", "   "),
]


class Judge(object):
    def __init__(self, work, params):
        self.work = work
        self.P = params
        self.tier = params["tier"]
        self.T = TIERS[self.tier]
        self.seed = params["seed"]
        self.key = params["key"]
        self.rng = random.Random("%s:%s" % (self.seed, self.key))
        with open(os.path.join(work, "collect.json"), encoding="utf-8", errors="replace") as fh:
            self.C = json.load(fh)
        self.frozen = self.C.get("frozen_root") or os.path.join(CONFIG, "Resources", "docs")
        self.data = self.C.get("data_root") or os.path.expanduser("~/.local/share/nvim/docs")
        self.checks = {n: Check(n) for n in CHECKS}
        self.acts = {"file": [], "symbol": [], "grep": [], "budget": self.T["act_budget"],
                     "menus": {"run": True, "seed": self.seed, "all": self.T["menu_all"], "sample": self.T["menu_sample"],
                               "descend": self.T["menu_descend"], "budget": self.T["menu_budget"]}}
        self.expect = {"file": [], "symbol": [], "grep": []}
        self.regs = params.get("regressions") or []
        self.lines_cache = {}
        self.t0 = time.time()
        self._loop, self._loop_t = None, 0

    SHARE = {"File": 0.25, "Grep": 0.5, "Symbol": 0.25}

    def over(self, C, what):
        """Past the check's share of the judge's time budget (a loaded
        machine): stop sampling, say so in the check's info (the run stays
        complete; coverage shrinks). Every sampling loop gets 60 s anyway."""
        now = time.time()
        if self._loop != what:
            self._loop, self._loop_t = what, now
        if now - self.t0 > self.T["judge_budget"] * self.SHARE[C.name] and now - self._loop_t > 60:
            C.info["budget_cut_" + what] = 1
            return True
        return False

    def sample(self, items, n):
        items = list(items)
        if len(items) <= n:
            return items
        return self.rng.sample(items, n)

    def reg(self, t):
        return [r["replay"] for r in self.regs if (r.get("replay") or {}).get("t") == t]

    def in_scope_fn(self, units, roots):
        shas = set()
        for u in units:
            if u["kind"] == "web" and u.get("path"):
                shas.add(os.path.basename(u["path"])[:-4])
        # a web set's pages are also the ones its symbol index points at
        # (an API set's pages that its index.tsv does not list)
        for r in roots:
            sf = os.path.join(r, "symbols.tsv")
            if os.path.isdir(r) and os.path.isfile(sf):
                with open(sf, encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        x = ln.split("\t")
                        if len(x) > 2 and re.match(r"https?://", x[2]):
                            shas.add(hashlib.sha256(x[2].split("#")[0].encode("utf-8")).hexdigest())
        fly = any(str(sc).startswith("fly:") for sc in (self.C.get("scopes") or []))
        rootset = [os.path.normpath(r) for r in roots]

        files = {os.path.normpath(u["path"]) for u in units if u["kind"] == "file"} | set(rootset)

        def f(path):
            p = os.path.normpath(path)
            if fly and "/.webcache/local/" in p:
                return True  # (pages rendered on the fly: pydoc's modules)
            if "/.webcache/" in p:
                return os.path.basename(p)[:-4] in shas or p in files
            return any(p == r or p.startswith(r + "/") for r in rootset)
        return f

    # ── File ──
    def file_checks(self, units, roots, in_scope):
        C = self.checks["File"]
        F = self.C.get("file") or {}
        if F.get("err") or not F.get("rows_file"):
            C.fail("file:no-picker", "file:no-picker %s" % self.key, ":DocsFile %s opened no list: %s" % (
                self.C.get("sname"), F.get("err")), "viewer")
            return None
        with open(F["rows_file"], encoding="utf-8", errors="replace") as fh:
            rows = [l for l in fh.read().split("\n") if l]
        parsed = [file_row(r, self.frozen, self.data) for r in rows]
        C.info["rows"] = len(rows)
        C.info["pages"] = len(units)
        by_path = collections.defaultdict(list)
        by_url = collections.defaultdict(list)
        for i, r in enumerate(parsed):
            if r["url"]:
                by_url[r["url"]].append(i)
            # (an alias row, "7za(1) → 7z(1)", opens the page it names: not a second listing)
            if not r["frag"] and "\u2192" not in r["disp"]:
                by_path[r["path"]].append(i)
        # nothing from other sets
        foreign = 0
        for r in parsed:
            if r["path"] and not in_scope(r["path"]):
                foreign += 1
                C.fail("file:foreign", "file:foreign %s" % r["path"], "row %r of :DocsFile %s is not a page of the entry's sets"
                       % (r["disp"][:120], self.C.get("sname")), "search")
        C.info["foreign_rows"] = foreign
        if not foreign:
            C.ok()
        targets = []
        not_cached = 0
        for u in units:
            if u["kind"] == "web":
                if not u["path"]:
                    not_cached += 1
                    continue
                hits = by_url.get(u["url"], [])
                ident = u["url"]
            else:
                hits = by_path.get(u["path"], [])
                ident = self.relid(u["path"])
            if not hits:
                C.fail("file:missing", "file:missing %s" % ident, "page on disk not listed by :DocsFile %s" % self.C.get("sname"),
                       "search")
                continue
            if len(hits) > 1:
                C.fail("file:duplicate", "file:duplicate %s" % ident, "listed %d times: %s" % (
                    len(hits), " | ".join(parsed[i]["disp"][:80] for i in hits[:4])), "search")
            else:
                C.ok()
            r = parsed[hits[0]]
            t = r["title"]
            bad = (not t) or HASHY.search(t) or PATHY.match(t) or t == u.get("base")
            if bad and t and u.get("title") and plain(t) == plain(u["title"]) and not HASHY.search(t):
                bad = False  # the upstream title itself ("Input/Output", "GDB/M2"), not a path
            if bad:
                C.fail("file:title", "file:title %s" % ident, "listed as %r (a hash / raw path, not the page's title)" % t,
                       "build" if u["kind"] == "web" else "search")
            else:
                C.ok()
            targets.append((u, hits[0]))
        C.info["not_cached"] = not_cached
        # typing its title / file name / path puts it in the top 3
        spec = list_ranker_spec(self.P.get("file_ranker"))
        rk = make_ranker(rows, F.get("fzf_opts") or {}, spec, "file")
        C.info["ranker"] = spec or "fzf"
        title_n = collections.Counter(parsed[i]["title"].lower() for _, i in targets)
        pick = self.sample(targets, self.T["file_rank"])
        C.info["rank_pages"] = len(pick)
        reg = {(x["q"], x["target"]) for x in self.reg("file-rank")}
        queries = []
        for u, i in pick:
            r = parsed[i]
            tgt = u["url"] if u["kind"] == "web" else u["path"]
            if len(r["title"]) >= 2:
                queries.append(("title", r["title"], i, tgt))
            if u["kind"] == "file":
                st = stem_of(u["base"])
                if st != r["title"] and len(st) >= 2:
                    queries.append(("name", st, i, tgt))
                if "/" in u["rel"]:
                    queries.append(("path", u["rel"], i, tgt))
        for q, tgt in reg:
            for i, r in enumerate(parsed):
                if (r["url"] or r["path"]) == tgt and not r["frag"]:
                    queries.append(("regression", q, i, tgt))
                    break
        t1 = time.time()
        if hasattr(rk, "prefetch"):
            rk.prefetch([q for _, q, _, _ in queries if not FZF_SYNTAX.search(q)])
        for qk, q, i, tgt in queries:
            if self.over(C, "rank"):
                break
            if FZF_SYNTAX.search(q):
                C.info["rank_fzf_syntax_skipped"] += 1
                continue
            order = rk.order(q)
            pos = order.index(i) + 1 if i in order else None
            ok = pos is not None and pos <= 3
            if not ok and pos is not None:
                # ties: every row above it carries the same title (or file name)
                ti = parsed[i]["title"].lower()
                ok = all(parsed[j]["title"].lower() == ti or (qk == "name" and stem_of(os.path.basename(parsed[j]["path"])) == q)
                         for j in order[:pos - 1])
                if ok:
                    C.info["rank_ties"] += 1
            if ok:
                C.ok()
            else:
                top = [parsed[j]["disp"][:70] for j in order[:3]]
                C.fail("file:rank-%s" % ("title" if qk == "regression" else qk), "file:rank-%s %s %r" % (qk, self.relid(tgt), q[:80]),
                       "typing %r: %s (top: %s)" % (q[:80], ("rank %d of %d" % (pos, len(order))) if pos else "not listed",
                                                       " | ".join(top)), "search",
                       replay={"t": "file-rank", "q": q, "target": tgt})
        C.info["rank_queries"] = len(queries)
        C.info["rank_fzf_calls"] = rk.calls
        C.info["rank_secs"] = round(time.time() - t1, 1)
        # Enter + preview, on a sample (done in nvim by the act phase)
        for u, i in self.sample(targets, self.T["open_file"]):
            self.acts["file"].append(rows[i])
            self.expect["file"].append({"path": u["path"], "id": self.relid(u["url"] if u["kind"] == "web" else u["path"]),
                                        "frag": parsed[i]["frag"]})
        return targets

    def relid(self, p):
        if not p:
            return "?"
        for root, tag in ((self.frozen, "Resources/docs"), (self.data, "~docs")):
            if p.startswith(root + "/"):
                return tag + p[len(root):]
        return p

    # ── Grep ──
    def grep_checks(self, units, in_scope):
        C = self.checks["Grep"]
        G = self.C.get("grep") or {}
        if G.get("err") or not G.get("pipeline"):
            C.fail("grep:no-picker", "grep:no-picker %s" % self.key, ":DocsGrep %s: %s" % (self.C.get("sname"), G.get("err")), "viewer")
            return
        if not G.get("pipeline_same"):
            C.fail("grep:pipeline-differs", "grep:pipeline-differs %s" % self.key,
                   "the live picker's command differs from M._grep_pipeline: %s" % G.get("live", "")[:300], "search")
        else:
            C.ok()
        with open(G["ctx"], encoding="utf-8") as fh:
            ctx = json.load(fh)
        sys.path.insert(0, HERE)
        import docs_grep_fmt as fmt  # noqa: E402
        t1 = time.time()
        universe = universe_of(ctx)
        uset = set(universe)
        C.info["universe_files"] = len(universe)
        # every page of the entry is searched
        pages = []
        for u in units:
            p = u.get("path")
            if not p:
                continue
            if p not in uset:
                if u["kind"] == "web" and u.get("frag"):
                    continue
                C.fail("grep:not-searched", "grep:not-searched %s" % self.relid(p), "a page of the set that :DocsGrep %s does not read"
                       % self.C.get("sname"), "search")
            else:
                C.ok()
                pages.append(p)
        pages = list(dict.fromkeys(pages))
        md = set(f for f in universe if fmt.MARKDOWN_RE.search(f))
        # a scope small enough is served whole (the in-process search then
        # sees every line ripgrep would); a big one: its headings and
        # symbol-index rows (the lines that can rank as a heading or a name)
        size = 0
        for f in universe:
            try:
                size += os.path.getsize(f)
            except OSError:
                pass
        whole = size <= self.T["whole_scope_mb"] * 1e6
        C.info["scope_mb"] = round(size / 1e6, 1)
        C.info["served_whole"] = int(whole)
        scan = heading_scan(ctx, universe, md, every_line=whole)
        C.info["scan_secs"] = round(time.time() - t1, 1)
        recs = []
        heads = {}
        sym_rows = []
        for p, lines in scan.items():
            base = os.path.basename(p)
            if whole:
                recs.extend((p, lnum, t) for lnum, t in lines)
            else:
                recs.extend((p, lnum, t) for lnum, t in lines if t.lstrip().startswith("#"))
            if p in md:
                heads[p] = headings_of(lines)
            if base == "symbols.tsv":
                sym_rows.extend((p, lnum, t) for lnum, t in lines)
        if not whole:
            for p in universe:
                if os.path.basename(p) in ("symbols.tsv", "index.tsv") or (ctx.get("fly_dir") and p.startswith(ctx["fly_dir"] + "/")):
                    ls = read_lines(p) or []
                    for k, t in enumerate(ls, 1):
                        recs.append((p, k, t))
                        if os.path.basename(p) == "symbols.tsv":
                            sym_rows.append((p, k, t))
        C.info["served_lines"] = len(recs)
        emu = Emulator(fmt, G["ctx"], recs)

        def judge_rows(rows, page, lnum, qn, k=3, prefix=False):
            pos = None
            for n, r in enumerate(rows, 1):
                if r["path"] == page and (lnum is None or r["lnum"] == lnum):
                    pos = n
                    break
            if pos is None:
                # the same heading again on the same page (a page lists at
                # most a few strong rows): the page at an identical heading
                for n, r in enumerate(rows, 1):
                    hn = norm(re.sub(r"^\s{0,3}#+\s+", "", r["text"]))
                    if r["path"] == page and r["text"].lstrip().startswith("#") and \
                            (hn == qn or (prefix and hn.startswith(qn))):
                        pos = n
                        break
            if pos is None:
                return False, None
            if pos <= k:
                return True, pos
            # ties: every row above is a heading with the same text
            return all(norm(re.sub(r"^\s{0,3}#+\s+", "", r["text"])) == qn and r["text"].lstrip().startswith("#")
                       for r in rows[:pos - 1]), pos

        def leak(rows, q, how):
            bad = [r["path"] for r in rows if not in_scope(r["path"]) and r["path"] not in uset]
            if bad:
                C.fail("grep:leak", "grep:leak %r %s" % (q[:60], self.relid(bad[0])),
                       "%s :DocsGrep %s %r lists %d rows outside the set (%s)" % (how, self.C.get("sname"), q[:60], len(bad),
                                                                             self.relid(bad[0])), "search")
                return True
            return False

        # every heading of every page
        tgt = []
        cut_heads = set()
        hcount = collections.Counter()
        for p in pages:
            for lnum, lvl, text, fenced in heads.get(p, []):
                if fenced:
                    continue
                full = plain(text)
                q = cut_query(full, HEAD_QMAX)
                if len(re.sub(r"\W", "", q)) < 3:
                    continue
                if q != full:
                    cut_heads.add(q)
                tgt.append((p, lnum, q))
                hcount[q.lower()] += 1
        C.info["headings"] = len(tgt)
        # a heading whose text heads (or is part of a heading of) several
        # pages is not specific ("Example", "Output", "network"): it must
        # find its page, not necessarily in the top 3
        hlow = collections.defaultdict(set)
        for p in pages:
            for lnum, lvl, text, fenced in heads.get(p, []):
                if not fenced:
                    hlow[p].add(plain(text).lower())
        hbig = "\n".join("\x00".join(sorted(v)) + "\x02" + p for p, v in hlow.items())

        def n_pages_with(qn):
            n, i = 0, hbig.find(qn)
            seen = set()
            while i >= 0 and n < 6:
                j = hbig.find("\x02", i)
                k = hbig.find("\n", j)
                pg = hbig[j + 1:k if k >= 0 else None]
                if pg not in seen:
                    seen.add(pg)
                    n += 1
                i = hbig.find(qn, (k if k >= 0 else len(hbig)))
            return n
        # the REAL live command (a sample of the same queries must agree; and it
        # confirms every emulated miss before it is reported)
        tpl = G["pipeline"]

        memo = {}

        def real1(q, template, timeout):
            cmd = (template or tpl).replace("<query>", shlex.quote(q))
            t = time.time()
            rc, o, e = run(["sh", "-c", cmd], timeout)
            return rc, o, time.time() - t

        def real(q, template=None, timeout=60):
            k = (q, template)
            if k not in memo:
                memo[k] = real1(q, template, timeout)
            return memo[k]

        pick = self.sample(tgt, self.T["headings"])
        hl = {(p, ln): plain(tx) for p in pages for ln, _lv, tx, fz in heads.get(p, []) if not fz}
        pageset = set(pages)
        for rp in self.reg("grep-heading"):
            if rp["path"] not in pageset:
                # the page is no longer part of the truth (a stale render, a
                # package the inventory dropped): nothing to replay
                C.info["replay_stale"] = C.info.get("replay_stale", 0) + 1
                continue
            # a case recorded under the old 80-character cut: replay it with
            # the whole heading (the ruling), cut only beyond HEAD_QMAX
            q = rp["q"]
            full = hl.get((rp["path"], rp["lnum"]))
            if full:
                # always the heading as it reads NOW (the judge's rule may
                # have changed since the case was recorded)
                q = cut_query(full, HEAD_QMAX)
                if q != full:
                    cut_heads.add(q)
            pick.append((rp["path"], rp["lnum"], q))
        C.info["headings_checked"] = len(pick)
        jlog("grep: headings (%d)" % len(pick))
        t2 = time.time()
        results = {}
        for p, lnum, q in pick:
            if self.over(C, "headings"):
                break
            out = emu.run(q)
            _, rows, msgs = grep_rows(out)
            ok, pos = judge_rows(rows, p, lnum, q.lower(), prefix=q in cut_heads)
            if not ok:
                # an emulated miss is confirmed by the real command (rg flags
                # such as --multiline are not emulated) before it counts
                rc_, o_, _s = real(q)
                _, rrows, rmsgs = grep_rows(o_)
                rok, rpos = judge_rows(rrows, p, lnum, q.lower(), prefix=q in cut_heads)
                if rok:
                    ok, pos = rok, rpos
                    C.info["emulator_false_miss"] = C.info.get("emulator_false_miss", 0) + 1
                else:
                    rows, msgs = rrows, rmsgs
            if not ok and n_pages_with(q.lower()) > 3:
                ok = True
                C.info["heading_generic"] += 1
            results[(p, lnum, q)] = (ok, pos)
            if ok:
                C.ok()
                if pos and pos > 3:
                    C.info["heading_ties"] += 1
            else:
                top = " | ".join(r["disp"][:70] for r in rows[:3]) or (msgs[0][:120] if msgs else "no rows")
                C.fail("grep:heading", "grep:heading %s:%d %r" % (self.relid(p), lnum, q[:80]),
                       "heading %r: %s (top: %s)" % (q, ("rank %d" % pos) if pos else "page/line not in the rows", top),
                       "search", replay={"t": "grep-heading", "q": q, "path": p, "lnum": lnum})
        C.info["headings_secs"] = round(time.time() - t2, 1)
        # every API-index name: its first row is a defining page
        defs = collections.defaultdict(set)
        for p, k, t in sym_rows:
            f = t.split("\t")
            if len(f) < 4 or f[1] == "c:functionParam":
                continue
            dest = f[2]
            if re.match(r"https?://", dest):
                page = webcache_file(dest.split("#")[0], self.frozen, self.data)
            else:
                page = os.path.normpath(os.path.join(os.path.dirname(p), dest))
            if page:
                defs[f[0]].add(page)
        names = sorted(defs)
        C.info["api_names"] = len(names)
        pick = self.sample(names, self.T["api"])
        for rp in self.reg("grep-api"):
            if rp["q"] in defs:
                pick.append(rp["q"])
        C.info["api_checked"] = len(pick)
        jlog("grep: api names (%d)" % len(pick))
        t3 = time.time()
        for name in pick:
            if self.over(C, "api"):
                break
            if len(name) < 2 or not name.strip():
                C.info["api_too_short"] += 1
                continue
            if re.fullmatch(r"[a-z]+", name):
                # (ruling 2026-12-01) a plain English word (state, data, load)
                # is not an identifier: no api-first requirement
                C.info["api_plain_word_skipped"] = C.info.get("api_plain_word_skipped", 0) + 1
                continue

            def api_ok(rows, name=name):
                if not rows:
                    return False
                if rows[0]["path"] in defs[name]:
                    return True
                # (ruling 2026-12-01) a hand-written heading / definition of
                # exactly the name first (## UC_HOOK_BLOCK, #### IJON_INC(x),
                # #define __AFL_FUZZ_TESTCASE_BUF) is right; the API row must
                # then be in the top 3 after it
                t = re.sub(r"^\s{0,3}#{1,6}\s+", "", rows[0].get("text") or "").replace("`", "")
                t = re.sub(r"^#\s*define\s+", "", t.strip()).strip()
                if t == name or re.match(re.escape(name) + r"\s*\(", t) or t.startswith(name + " "):
                    if any(r["path"] in defs[name] for r in rows[1:4]):
                        C.info["api_handwritten_first"] = C.info.get("api_handwritten_first", 0) + 1
                        return True
                return False
            out = emu.run(name)
            _, rows, msgs = grep_rows(out)
            if not api_ok(rows):
                _rc, o_, _s = real(name)
                _, rrows, rmsgs = grep_rows(o_)
                if api_ok(rrows):
                    C.info["emulator_false_miss"] = C.info.get("emulator_false_miss", 0) + 1
                rows, msgs = rrows, rmsgs
            if api_ok(rows):
                C.ok()
            else:
                C.fail("grep:api-first", "grep:api-first %r" % name[:80], "%r: first row %s, want one of %s" % (
                    name[:80], (rows[0]["disp"][:100] if rows else (msgs[0][:100] if msgs else "none")),
                    ", ".join(sorted(self.relid(x) for x in defs[name])[:3])), "search",
                    replay={"t": "grep-api", "q": name})
        C.info["api_secs"] = round(time.time() - t3, 1)

        def prefetch(items):
            # (a few live commands at once: each one is mostly waiting on ripgrep)
            todo = [x for x in dict.fromkeys(items) if (x[0], x[1]) not in memo]
            with cf.ThreadPoolExecutor(3) as ex:
                for x, r in zip(todo, ex.map(lambda x: real1(*x), todo)):
                    memo[(x[0], x[1])] = r

        cross = self.sample(list(results), self.T["cross"])
        jlog("grep: live command (%d sampled)" % self.T["cross"])
        letters = "bcdfghjklmnpqrstvwxz"
        made = ["zq" + "".join(self.rng.choice(letters + "aeiou") for _ in range(9)) for _ in range(self.T["made_up"])]
        if self.T["negatives"] == "all":
            negs = list(NEG_QUERIES)
        else:
            # one of each kind, rotating with the seed
            bykind = collections.OrderedDict()
            for kind, q in NEG_QUERIES:
                bykind.setdefault(kind, []).append(q)
            negs = [(kind, self.rng.choice(qs)) for kind, qs in bykind.items()]
        prefetch([(q, None, 60) for _, _, q in cross] + [(q, None, 60) for q in made] + [(q, None, 90) for _, q in negs]
                 + ([("foo(bar", G["regex"], 60)] if G.get("regex") else []))
        drift = 0
        for p, lnum, q in cross:
            rc, o, secs = real(q)
            _, rows, msgs = grep_rows(o)
            ok, pos = judge_rows(rows, p, lnum, q.lower(), prefix=q in cut_heads)
            if not ok and n_pages_with(q.lower()) > 3:
                ok = True
            leak(rows, q, "heading")
            eok, epos = results[(p, lnum, q)]
            if rc != 0:
                C.fail("grep:real-error", "grep:real-error %r" % q[:60], "live command exit %d" % rc, "search")
            if ok != eok:
                drift += 1
                C.fail("grep:emulation-drift", "grep:emulation-drift %s:%d %r" % (self.relid(p), lnum, q[:60]),
                       "in-process rank %s vs live command %s" % (epos, pos), "test")
                if not ok:
                    C.fail("grep:heading", "grep:heading %s:%d %r" % (self.relid(p), lnum, q[:80]),
                           "live command: heading %r not in the top 3 (rank %s)" % (q[:80], pos), "search",
                           replay={"t": "grep-heading", "q": q, "path": p, "lnum": lnum})
            else:
                C.ok()
            if ok and len(self.acts["grep"]) < self.T["open_grep"]:
                row = next((r for r in rows if r["path"] == p and r["lnum"] == lnum), None)
                if row:
                    self.acts["grep"].append({"q": q, "row": row["line"]})
                    self.expect["grep"].append({"q": q, "path": p, "lnum": lnum})
        C.info["cross_checked"] = len(cross)
        C.info["cross_drift"] = drift

        # negatives: made-up words
        for q in made:
            rc, o, secs = real(q)
            header, rows, msgs = grep_rows(o)
            if rows or not header or "No match" not in header:
                C.fail("grep:no-match", "grep:no-match %r" % q, "made-up word: header %r, %d rows" % ((header or "")[:120], len(rows)),
                       "search")
            else:
                C.ok()
        # metacharacters / dash / quotes / unicode / long / blank: safe
        for kind, q in negs:
            rc, o, secs = real(q, timeout=90)
            header, rows, msgs = grep_rows(o)
            bad = []
            if rc != 0:
                bad.append("exit %d" % rc)
            if "Traceback" in o:
                bad.append("python traceback")
            if any("regex parse error" in m or "error parsing" in m for m in msgs):
                bad.append("literal query reached ripgrep as a regex: %s" % next(m for m in msgs if "error" in m)[:120])
            if kind == "dash" and re.search(r"USAGE:|ripgrep \d|unrecognized flag", o):
                bad.append("the query was read as a ripgrep option")
            if kind == "blank" and rows:
                bad.append("%d rows for a blank query" % len(rows))
            if secs > 60:
                bad.append("took %.0f s" % secs)
            leak(rows, q, kind)
            if bad:
                C.fail("grep:unsafe-%s" % kind, "grep:unsafe-%s %r" % (kind, q[:40]), "; ".join(bad), "search")
            else:
                C.ok()
        # an invalid regex in regex mode: rg's error, shown
        if G.get("regex"):
            rc, o, secs = real("foo(bar", G["regex"])
            header, rows, msgs = grep_rows(o)
            if any("regex parse error" in m or "error" in m.lower() for m in msgs + [header or ""]):
                C.ok()
            else:
                C.fail("grep:regex-error", "grep:regex-error 'foo(bar'", "regex mode, invalid regex: no error row (header %r, %d rows)"
                       % ((header or "")[:100], len(rows)), "search")

        # full tier: sentences / identifiers per page (top 5), headings globally
        if self.T["sentences"]:
            pk = self.sample(pages, self.T["sentences"])
            qs = []
            for p in pk:
                for kind, q in self.page_phrases(p):
                    qs.append((kind, q, p))
            for rp in self.reg("grep-real"):
                qs.append((rp.get("kind", "sentence"), rp["q"], rp["path"]))
            prefetch([(q, None, 60) for _, q, _ in qs])
            for kind, q, p in qs:
                rc, o, secs = real(q)
                _, rows, msgs = grep_rows(o)
                leak(rows, q, kind)
                paths = [r["path"] for r in rows]

                def own_page(r, q=q):
                    # a crate / module / package name's own page or README is
                    # the answer for that name, not a page that mentions it
                    d = r.get("disp") or ""
                    if re.search(r"\b(Crate|Module|Package|Namespace)\s+(\S+::)?%s\b" % re.escape(q), d):
                        return True
                    if re.search(r"\]\s+(pydoc\s+)?%s\s+\(" % re.escape(q), d):
                        return True
                    base = os.path.basename(r.get("path") or "").lower()
                    return base.startswith("readme") and os.path.basename(os.path.dirname(r.get("path") or "")) == q
                if p in paths[:5]:
                    C.ok()
                elif kind == "identifier" and rows and any(own_page(r) for r in rows[:2]):
                    C.info["identifier_own_page"] = C.info.get("identifier_own_page", 0) + 1
                    C.ok()
                elif p in paths and len(set(paths[:paths.index(p)])) >= 5:
                    C.info["sentence_ambiguous"] += 1
                    C.ok()
                else:
                    C.fail("grep:%s" % kind, "grep:%s %s %r" % (kind, self.relid(p), q[:80]),
                           "%r: page %s (top: %s)" % (q[:80], ("rank %d" % (paths.index(p) + 1)) if p in paths else "not found",
                                                      " | ".join(r["disp"][:60] for r in rows[:3])), "search",
                           replay={"t": "grep-real", "kind": kind, "q": q, "path": p})
            C.info["sentences_checked"] = len(qs)
        if self.T["global_q"] and G.get("global"):
            for p, lnum, q in self.sample(list(results), self.T["global_q"]):
                if hcount[q.lower()] > 1:
                    continue
                rc, o, secs = real(q, G["global"], timeout=120)
                _, rows, msgs = grep_rows(o)
                ok, pos = judge_rows(rows, p, lnum, q.lower(), k=3, prefix=q in cut_heads)
                if ok:
                    C.ok()
                else:
                    C.info["global_miss"] += 1
                    C.fail("grep:global-heading", "grep:global-heading %s:%d %r" % (self.relid(p), lnum, q[:80]),
                           "whole library: heading %r %s" % (q[:80], ("rank %d" % pos) if pos else "not found"), "search")

    def page_phrases(self, p):
        lines = read_lines(p) or []
        prose, fence = [], None
        for i, l in enumerate(lines):
            m = FENCE_RE.match(l)
            if m:
                fence = None if fence else m.group(1)
                continue
            if fence or l.lstrip().startswith(("#", "|", ">")) or len(l) < 50:
                continue
            prose.append(plain(l))
        out = []
        if prose:
            l = prose[self.rng.randrange(len(prose))]
            m = re.search(r"(?:\b[A-Za-z][A-Za-z'-]*\s+){5}[A-Za-z][A-Za-z'-]*", l[len(l) // 4:])
            if m:
                out.append(("sentence", m.group(0)))
            ids = re.findall(r"\b([a-z]+_[a-z0-9_]{3,}|[a-z]+[A-Z][A-Za-z0-9]{3,})\b", " ".join(prose))
            if ids:
                out.append(("identifier", self.rng.choice(ids)))
        return out

    # ── Symbol ──
    def symbol_checks(self, in_scope):
        C = self.checks["Symbol"]
        S = self.C.get("symbol") or {}
        if not S.get("rows_file"):
            notes = S.get("notes") or S.get("err") or ""
            if "no symbol index" in notes or "No symbol" in notes:
                C.na = "no symbol index (%s)" % notes[:150]
            else:
                C.na = "no :DocsSymbol list (%s)" % (notes or S.get("kind") or "?")[:150]
            return
        with open(S["rows_file"], encoding="utf-8", errors="replace") as fh:
            rows = [l for l in fh.read().split("\n") if l]
        parsed = [symbol_row(r, self.frozen, self.data) for r in rows]
        C.info["rows"] = len(rows)
        # every row lands on a line that shows its name
        byfile = collections.defaultdict(list)
        for i, r in enumerate(parsed):
            byfile[r["path"]].append(i)
        checked = 0
        foreign = 0
        for path in sorted(byfile):
            if self.over(C, "landing"):
                break
            if path and not in_scope(path):
                foreign += len(byfile[path])
                C.fail("symbol:foreign", "symbol:foreign %s" % self.relid(path), "%d rows of :DocsSymbol %s point outside the set"
                       % (len(byfile[path]), self.C.get("sname")), "search")
            lines = read_lines(path) if path else None
            for i in byfile[path]:
                if checked >= self.T["sym_landing"]:
                    break
                checked += 1
                r = parsed[i]
                if lines is None:
                    C.fail("symbol:no-file", "symbol:no-file %s" % self.relid(path), "row %r: page missing" % r["shown"][:80], "build")
                    continue
                if self.lands(r, lines):
                    C.ok()
                else:
                    cur = lines[r["lnum"] - 1] if 0 < r["lnum"] <= len(lines) else "<past the end>"
                    C.fail("symbol:landing", "symbol:landing %r %s:%d" % (r["name"][:60], self.relid(path), r["lnum"]),
                           "%r (%s) -> line %d %r" % (r["name"][:60], r["kind"], r["lnum"], cur[:100]), "build")
        C.info["landing_checked"] = checked
        C.info["foreign_rows"] = foreign
        # an exact name is the first row (the scoped list)
        spec = list_ranker_spec(self.P.get("symbol_ranker"))
        rk = make_ranker(rows, S.get("fzf_opts") or {}, spec, "sym")
        C.info["ranker"] = spec or "fzf"
        names = sorted(set(r["name"] for r in parsed))
        bare_at = collections.defaultdict(set)
        for r in parsed:
            bare_at[r["name"]].add((r.get("path"), r.get("lnum")))
        pick = self.sample(names, self.T["sym_exact"])
        pick += [rp["q"] for rp in self.reg("symbol-exact")]
        C.info["exact_checked"] = len(pick)
        t1 = time.time()
        if hasattr(rk, "prefetch"):
            rk.prefetch([n for n in pick if n.strip() and not FZF_SYNTAX.search(n) and " " not in n.strip()])
        for name in pick:
            if self.over(C, "exact"):
                break
            if not name.strip() or FZF_SYNTAX.search(name) or " " in name.strip():
                C.info["exact_fzf_syntax_skipped"] += 1
                continue
            order = rk.order(name)
            top = parsed[order[0]] if order else None
            if top is not None and top["name"] != name and \
                    (top["name"].endswith("::" + name) or top["name"].endswith("." + name)) and \
                    (top.get("path"), top.get("lnum")) in bare_at.get(name, ()):
                # the qualified row of the same item the bare-name row
                # points at (Type::member and its bare alias): the same answer
                C.info["exact_qualified_same_item"] = C.info.get("exact_qualified_same_item", 0) + 1
                C.ok()
            elif top is not None and top["name"] == name:
                C.ok()
            else:
                first = parsed[order[0]]["shown"][:80] if order else "no row"
                C.fail("symbol:exact-first", "symbol:exact-first %r" % name[:80], "typing %r in :DocsSymbol %s: first row %r"
                       % (name[:80], self.C.get("sname"), first), "search", replay={"t": "symbol-exact", "q": name})
        C.info["exact_secs"] = round(time.time() - t1, 1)
        C.info["exact_fzf_calls"] = rk.calls
        # the global live search: an exact name first
        if self.C.get("symlive"):
            for name in self.sample(names, self.T["symlive"]) + [rp["q"] for rp in self.reg("symlive")]:
                if not name.strip() or len(name) < 2:
                    continue
                rc, o, _ = run(["sh", "-c", self.C["symlive"].replace("<query>", shlex.quote(name))], 120)
                _, grows, msgs = grep_rows(o)
                first = grows[0]["disp"] if grows else ""
                if first.split("  ")[0].strip() == name:
                    C.ok()
                else:
                    C.fail("symbol:global-first", "symbol:global-first %r" % name[:80], "global :DocsSymbol %r: first row %r" % (
                        name[:80], first[:100] or (msgs[0][:100] if msgs else "none")), "search", replay={"t": "symlive", "q": name})
        # Enter on a sample
        for i in self.sample(range(len(parsed)), self.T["open_symbol"]):
            self.acts["symbol"].append(rows[i])
            self.expect["symbol"].append({"name": parsed[i]["name"], "kind": parsed[i]["kind"], "lnum": parsed[i]["lnum"],
                                          "path": parsed[i]["path"]})

    @staticmethod
    def lands(r, lines, cur=None, nxt=None):
        name, kind = r["name"], r["kind"]
        n = r["lnum"]
        if cur is None:
            cur = lines[n - 1] if 0 < n <= len(lines) else ""
            nxt = lines[n] if 0 < n < len(lines) else ""
        # (rustdoc's disambiguated ids: Error-1 is the second `type Error`)
        name = name.rstrip(".") or name
        want = alnum(re.sub(r"-\d+$", "", re.sub(r"\(.*$", "", name.split("::")[-1].split(".")[-1])) or name)
        if kind.startswith("man"):
            top = "\n".join(lines[:40])
            return alnum(name) in alnum(top) or name in top or alnum(re.sub(r"-[\d.]+$", "", name)) in alnum(top)
        if want == "":
            return name in cur or name in (nxt or "")
        # the name, its last word ("ndisasm -b" on the line of -b, "%use masm"
        # on masm's heading), or the base form its kind names ("JA" (insn-cc(Jcc)))
        wants = {want}
        if " " in name.strip():
            wants.add(alnum(name.split()[-1]))
        base = re.search(r"\(([^()]+)\)?$", kind)
        if base:
            wants.add(alnum(base.group(1)))
        wants.discard("")
        a, b = alnum(cur), alnum(nxt or "")
        if any(w in a or w in b for w in wants):
            return True
        if re.match(r"^\s{0,3}#+\s", cur) and len(want) >= 4 and want[-4:] in a:
            # a heading naming a family of forms ("--[gl]prefix" for --gprefix)
            return True
        if "label" in kind:
            # a cross-reference label (an id, never shown): it lands on the
            # element it labels, any line with text
            return bool(cur.strip())
        if any(k in kind for k in ("doc", "term", "keyword", "opcode", "index")):
            # a document / index row names a section: it lands on its heading
            return bool(re.match(r"^\s{0,3}#+\s", cur))
        return False

    def run_all(self):
        scopes = self.C.get("scopes")
        if not scopes:
            msg = self.C.get("unresolved") or ""
            if "source only" in msg:
                for n in ("File", "Grep", "Symbol"):
                    self.checks[n].na = "source only, no pages to search (%s)" % msg[:160]
            else:
                for n in ("File", "Grep"):
                    self.checks[n].fail("scope:unresolved", "scope:unresolved %s" % self.key,
                                        "no :DocsGrep / :DocsFile set for %s: %s" % (self.C.get("sname"), msg[:200]), "search")
                self.checks["Symbol"].na = "no set (%s)" % msg[:160]
            return
        units, roots = ground_truth(scopes, self.frozen, self.data)
        in_scope = self.in_scope_fn(units, roots)
        jlog("%s: %d pages" % (self.key, len(units)))
        for name, fn in (("File", lambda: self.file_checks(units, roots, in_scope)),
                         ("Grep", lambda: self.grep_checks(units, in_scope)),
                         ("Symbol", lambda: self.symbol_checks(in_scope))):
            jlog("%s ..." % name)
            t = self.t0 = time.time()
            try:
                fn()
            except Exception:
                self.checks[name].fail("harness:error", "harness:error %s" % name, traceback.format_exc()[-500:], "test")
            self.checks[name].info["secs"] = round(time.time() - t, 1)

    def save(self):
        out = {"checks": {n: {"json": c.to_json(), "replay": c.replay} for n, c in self.checks.items()},
               "expect": self.expect}
        with open(os.path.join(self.work, "judge.json"), "w", encoding="utf-8") as fh:
            json.dump(out, fh)
        with open(os.path.join(self.work, "acts.json"), "w", encoding="utf-8") as fh:
            json.dump(self.acts, fh)


def judge_main(work):
    os.nice(0)
    with open(os.path.join(work, "params.json"), encoding="utf-8") as fh:
        params = json.load(fh)
    j = Judge(work, params)
    j.run_all()
    j.save()
    return 0


# ── act results -> File / Symbol / Grep opens, Menus ─────────────────────────

def restore(name, d):
    c = Check(name)
    js = d["json"]
    if "na" in js:
        c.na = js["na"]
        return c
    c.passed = js["passed"]
    c.failures = js["failures"]
    c.counts = collections.Counter(js["counts"])
    c.info = collections.Counter(js.get("info") or {})
    c.replay = [tuple(x) for x in d["replay"]]
    return c


def judge_acts(checks, expect, A, key):
    F, S, G, M = checks["File"], checks["Symbol"], checks["Grep"], checks["Menus"]

    def page_err(r):
        return r.get("err") or r.get("blocked") or ("timeout" if r.get("timed_out") else None) or \
            ("opened a picker (%s)" % r["picker"] if r.get("picker") else None) or ("did not open: %s" % (r.get("notes") or "nothing"))

    for r, e in zip(A.get("file") or [], expect.get("file") or []):
        if not r.get("page"):
            F.fail("file:open", "file:open %s" % e["id"], "Enter: %s" % page_err(r), "viewer")
            continue
        src = os.path.normpath(r.get("src") or "")
        if e["path"] and src != os.path.normpath(e["path"]):
            F.fail("file:open-other", "file:open-other %s" % e["id"], "Enter opened %s" % (r.get("src") or r.get("title")), "viewer")
        else:
            F.ok()
        pv = r.get("preview") or {}
        if pv.get("result") == "SAME":
            F.ok()
        else:
            F.fail("file:preview", "file:preview %s" % e["id"], "preview vs page: %s %s" % (
                pv.get("result"), json.dumps({k: pv.get(k) for k in ("line", "preview", "page", "npreview", "npage", "err")})[:300]),
                "viewer")
    F.info["opened"] = len(A.get("file") or [])
    for r, e in zip(A.get("symbol") or [], expect.get("symbol") or []):
        ident = "%r %s:%d" % (e["name"][:60], os.path.basename(e["path"]), e["lnum"])
        if not r.get("page"):
            S.fail("symbol:open", "symbol:open %s" % ident, "Enter: %s" % page_err(r), "viewer")
            continue
        top = (r.get("top") or "").split("\n")
        rr = {"name": e["name"], "kind": e["kind"], "lnum": r.get("cursor") or 0}
        if Judge.lands(rr, top if e["kind"].startswith("man") else [], cur=r.get("text") or "", nxt=r.get("next") or ""):
            S.ok()
        else:
            S.fail("symbol:open-landing", "symbol:open-landing %s" % ident, "Enter landed on line %s %r (row says line %d)" % (
                r.get("cursor"), (r.get("text") or "")[:100], e["lnum"]), "viewer")
        pv = r.get("preview") or {}
        if pv.get("result") in ("SAME", None, "NONE"):
            S.ok()
        else:
            S.fail("symbol:preview", "symbol:preview %s" % ident, "preview vs page: %s %s" % (pv.get("result"), json.dumps(pv)[:300]),
                   "viewer")
    S.info["opened"] = len(A.get("symbol") or [])
    for r, e in zip(A.get("grep") or [], expect.get("grep") or []):
        ident = "%s:%d %r" % (os.path.basename(e["path"]), e["lnum"], e["q"][:60])
        if not r.get("page"):
            G.fail("grep:open", "grep:open %s" % ident, "Enter: %s" % page_err(r), "viewer")
            continue
        qk = norm(e["q"])[:14]
        if qk and qk in norm(r.get("text") or "") or qk in norm(r.get("next") or ""):
            G.ok()
        else:
            G.fail("grep:open-landing", "grep:open-landing %s" % ident, "Enter landed on line %s %r" % (
                r.get("cursor"), (r.get("text") or "")[:100]), "viewer")
        pv = r.get("preview") or {}
        if pv.get("result") == "SAME":
            G.ok()
        else:
            G.fail("grep:preview", "grep:preview %s" % ident, "preview vs page: %s %s" % (pv.get("result"), json.dumps(pv)[:300]),
                   "viewer")
    G.info["opened"] = len(A.get("grep") or [])
    if A.get("cut"):
        for c in (F, S, G):
            c.info["act_cut"] = 1

    # menus
    Mn = A.get("menus") or {}
    if Mn.get("skipped"):
        M.na = Mn["skipped"]
        return
    if Mn.get("err"):
        M.fail("menus:open", "menus:open %s" % key, Mn["err"], "viewer")
        return
    first = Mn.get("first") or {}
    if first.get("err") or not (first.get("page") or first.get("picker")):
        M.fail("menus:open", "menus:open %s" % key, "the entry did not open: %s" % (
            first.get("err") or first.get("blocked") or first.get("notes") or ("timeout" if first.get("timed_out") else "nothing")),
            "viewer")
        return
    M.ok()
    levels = {lv["id"]: lv for lv in Mn.get("levels") or []}
    for lv in levels.values():
        route = " > ".join(lv.get("route") or [])[:120]
        if not lv.get("has_ctrl_g"):
            M.fail("menus:no-ctrl-g", "menus:no-ctrl-g %s" % route, "picker %r has no ctrl-g (back)" % lv.get("prompt"), "viewer")
        else:
            M.ok()
        try:
            with open(lv["rows_file"], encoding="utf-8", errors="replace") as fh:
                rows = [l for l in fh.read().split("\n") if l]
        except OSError:
            rows = []
        # what a row shows (its --with-nth fields): the label the reader sees and types
        try:
            labels = [t.rstrip() for t in _walk_mod().display_texts(rows, lv.get("fzf_opts") or {})]
        except Exception:
            labels = [ANSI.sub("", r).split("\t")[0].rstrip() for r in rows]
        cnt = collections.Counter(labels)
        for lab, n in cnt.items():
            if n > 1:
                M.fail("menus:duplicate-label", "menus:duplicate-label %s %r" % (route, lab[:60]), "%d rows labelled %r in %r" % (
                    n, lab[:80], lv.get("prompt")), "viewer")
        for lab in cnt:
            t = lab.strip()
            if not t or HASHY.search(t):
                M.fail("menus:label", "menus:label %s %r" % (route, t[:60]), "label %r is empty or a hash" % t[:80], "viewer")
        if lv.get("kind") == "exec" and rows and lv.get("repeat_of") is None:
            rk = make_ranker(rows, lv.get("fzf_opts") or {})
            idxs = list(range(len(rows)))
            if len(idxs) > 300:
                idxs = random.Random(route).sample(idxs, 300)
            # typed: the row's first shown field (its name); a name several
            # rows share (one name, several kinds) is not a test of the list
            names = [l.split("\t")[0].strip() for l in labels]
            ncnt = collections.Counter(names)
            for i in idxs:
                lab = names[i]
                if not lab or FZF_SYNTAX.search(lab) or ncnt[lab] > 1:
                    continue
                order = rk.order(lab)
                if order and names[order[0]] == lab:
                    M.ok()
                else:
                    M.fail("menus:label-first", "menus:label-first %s %r" % (route, lab[:60]), "typing %r in %r: first row %r" % (
                        lab[:80], lv.get("prompt"), names[order[0]][:80] if order else "none"), "search")
    page_levels = set()
    for rec in Mn.get("rows") or []:
        lv = levels.get(rec.get("level")) or {}
        route = " > ".join((lv.get("route") or []) + [rec.get("label", "")])[:160]
        oc = rec.get("outcome")
        notes = rec.get("notes") or ""
        notes = " | ".join(notes) if isinstance(notes, list) else str(notes)
        if oc in ("NOTHING", "TIMEOUT") and "ui.open " in notes and not rec.get("err"):
            # a row that opens a web page through vim.ui.open by design (the
            # GDB Internals wiki): the recorded open is the outcome
            M.ok()
            M.info["opened_in_browser"] = M.info.get("opened_in_browser", 0) + 1
            continue
        if oc in ("ERROR", "NOTHING", "TIMEOUT"):
            M.fail("menus:row", "menus:row %s" % route, "%s: %s" % (oc, (rec.get("err") or rec.get("notes") or "")[:300]), "viewer")
            continue
        if oc == "NOT_ON_DISK":
            M.info["listed_only"] += 1
            continue
        if oc == "page":
            page_levels.add(rec.get("level"))
            if rec.get("empty"):
                M.fail("menus:empty-page", "menus:empty-page %s" % route, "the page is empty", "viewer")
                continue
            pv = rec.get("preview") or {}
            if pv.get("result") == "SAME":
                M.ok()
            elif pv.get("result") == "NONE":
                M.fail("menus:no-preview", "menus:no-preview %s" % route, "no preview for a page row (previewer %s)" % pv.get("kind"),
                       "viewer")
            else:
                M.fail("menus:preview", "menus:preview %s" % route, "preview vs page: %s" % json.dumps(pv)[:300], "viewer")
        else:
            M.ok()
    M.info["levels"] = len(levels)
    M.info["rows_opened"] = len(Mn.get("rows") or [])
    if Mn.get("cut"):
        M.info["budget_cut"] = 1


# ── one entry ─────────────────────────────────────────────────────────────────

def nvim_phase(phase, key, spec, work, timeout):
    lf = os.path.join(work, phase + ".log")
    rc, o, e = run([NVIM, "--headless", "-l", LUA, phase, key, spec or "-", work], timeout, log_file=lf)
    res = os.path.join(work, "%s.json" % ("collect" if phase == "collect" else "act"))
    err = None
    ef = os.path.join(work, phase + ".error.json")
    if os.path.exists(ef):
        try:
            with open(ef, encoding="utf-8") as fh:
                err = json.load(fh).get("error")
        except (OSError, ValueError):
            err = "unreadable error file"
    if rc == 124:
        err = "timeout after %ds" % timeout
    if not os.path.exists(res):
        err = err or "nvim %s exit %s, no output" % (phase, rc)
    return rc, err


def check_entry(key, spec, args, out_dir, work_root):
    t0 = time.time()
    T = TIERS[args.tier]
    scale = args.timeout_scale
    work = os.path.join(work_root, slug(key))
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    complete = True
    notes = []
    checks = {n: Check(n) for n in CHECKS}
    regs = [] if args.no_regressions else load_regressions(key)
    try:
        rc, err = nvim_phase("collect", key, spec, work, int(T["t_collect"] * scale))
        if err:
            complete = False
            for n in CHECKS:
                checks[n].fail("harness:collect", "harness:collect %s" % key, err[:500], "test")
            raise StopIteration
        with open(os.path.join(work, "params.json"), "w", encoding="utf-8") as fh:
            json.dump({"key": key, "tier": args.tier, "seed": args.seed, "regressions": regs,
                       "file_ranker": args.file_ranker, "symbol_ranker": args.symbol_ranker}, fh)
        rc, o, e = run([sys.executable, os.path.abspath(__file__), "--_judge", work], int(T["t_judge"] * scale),
                       log_file=os.path.join(work, "judge.log"))
        jf = os.path.join(work, "judge.json")
        if rc != 0 or not os.path.exists(jf):
            complete = False
            msg = "judge exit %s" % rc + (" (timeout)" if rc == 124 else "")
            try:
                with open(os.path.join(work, "judge.log"), encoding="utf-8", errors="replace") as fh:
                    msg += ": " + fh.read()[-400:]
            except OSError:
                pass
            for n in ("File", "Grep", "Symbol"):
                checks[n].fail("harness:judge", "harness:judge %s" % key, msg, "test")
            acts = {"menus": {"run": True, "seed": args.seed, "all": T["menu_all"], "sample": T["menu_sample"],
                              "descend": T["menu_descend"], "budget": T["menu_budget"]}}
            with open(os.path.join(work, "acts.json"), "w", encoding="utf-8") as fh:
                json.dump(acts, fh)
            expect = {}
        else:
            with open(jf, encoding="utf-8") as fh:
                J = json.load(fh)
            for n in ("File", "Grep", "Symbol"):
                checks[n] = restore(n, J["checks"][n])
            expect = J["expect"]
        rc, err = nvim_phase("act", key, spec, work, int(T["t_act"] * scale))
        if err:
            complete = False
            checks["Menus"].fail("harness:act", "harness:act %s" % key, err[:500], "test")
        else:
            with open(os.path.join(work, "act.json"), encoding="utf-8", errors="replace") as fh:
                A = json.load(fh)
            judge_acts(checks, expect, A, key)
    except StopIteration:
        pass
    except Exception:
        complete = False
        checks["Menus"].fail("harness:error", "harness:error %s" % key, traceback.format_exc()[-500:], "test")
    if STOP.is_set():
        complete = False
    new = 0 if args.no_regressions else append_regressions(key, args.tier, args.seed, checks)
    res = {"key": key, "tool": "docs_invariants.py", "tier": args.tier, "seed": args.seed, "generated": now_iso(),
           "complete": complete, "secs": round(time.time() - t0, 1),
           "checks": {n: checks[n].to_json() for n in CHECKS}}
    if regs:
        for n in CHECKS:
            if "na" not in res["checks"][n]:
                res["checks"][n].setdefault("info", {})["regressions_replayed"] = sum(1 for r in regs if r.get("check") == n)
    with open(os.path.join(out_dir, slug(key) + ".json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False)
    if not args.keep_work and complete:
        shutil.rmtree(work, ignore_errors=True)
    summ = " ".join("%s %s" % (n, ("n/a" if "na" in res["checks"][n] else "%d/%d" % (
        res["checks"][n]["passed"], sum(res["checks"][n]["counts"].values())))) for n in CHECKS)
    log("%s: %s in %.0fs%s%s" % (key, summ, res["secs"], "" if complete else " INCOMPLETE",
                                 (" (%d new regression cases)" % new) if new else ""))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--entry", action="append", default=[])
    ap.add_argument("--spec", action="append", default=[],
                    help="the menu spec of an entry (root:K, member:G:K, hidden:K, book:TITLE); repeated, paired with --entry in order")
    ap.add_argument("--file-ranker", default=os.environ.get("DOCS_INV_FILE_RANKER"),
                    help="module:function ranking :DocsFile rows for a query (default: docs_grep_fmt:rank_list when present; 'fzf' = fzf --filter with the picker's options)")
    ap.add_argument("--symbol-ranker", default=os.environ.get("DOCS_INV_SYMBOL_RANKER"),
                    help="module:function ranking :DocsSymbol rows for a query (default as --file-ranker)")
    ap.add_argument("--tier", choices=sorted(TIERS), default="fast")
    ap.add_argument("--seed", type=int, default=None, help="default: today's date as YYYYMMDD (rotates daily)")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", required=False)
    ap.add_argument("--work", default=None)
    ap.add_argument("--keep-work", action="store_true")
    ap.add_argument("--timeout-scale", type=float, default=1.0)
    ap.add_argument("--no-regressions", action="store_true", help="neither replay nor record regression cases")
    ap.add_argument("--_judge", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args._judge:
        return judge_main(args._judge)
    if not args.entry or not args.out:
        ap.error("--entry and --out are required")
    if args.spec and len(args.spec) != len(args.entry):
        ap.error("--spec is repeated once per --entry (same order)")
    specs = dict(zip(args.entry, args.spec)) if args.spec else {}
    if args.seed is None:
        args.seed = default_seed()
    try:
        os.nice(10)
    except OSError:
        pass
    install_signal_handlers()
    os.makedirs(args.out, exist_ok=True)
    # on disk, never /tmp (RAM-backed, per-user quota)
    wbase = os.path.expanduser("~/Scratch/docs/verify/inv_work")
    os.makedirs(wbase, exist_ok=True)
    work_root = args.work or tempfile.mkdtemp(prefix="docs_inv_", dir=wbase)
    os.makedirs(work_root, exist_ok=True)
    jobs = max(1, min(args.jobs, 8))
    log("%d entries, tier %s, seed %d, %d jobs, work %s" % (len(args.entry), args.tier, args.seed, jobs, work_root))
    results = []
    with cf.ThreadPoolExecutor(jobs) as ex:
        futs = {ex.submit(check_entry, k, specs.get(k), args, args.out, work_root): k for k in args.entry}
        for f in cf.as_completed(futs):
            try:
                results.append(f.result())
            except Exception:
                log("%s: crashed: %s" % (futs[f], traceback.format_exc()[-300:]))
    if not args.work and not args.keep_work:
        shutil.rmtree(work_root, ignore_errors=True)
    bad = sum(1 for r in results if not r["complete"] or any(
        sum((c.get("counts") or {}).values()) for c in r["checks"].values() if "na" not in c))
    log("done: %d entries, %d with failures or incomplete, %.0fs" % (len(results), bad, time.time() - T0))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
