"""Per-entry acceptance of :Docs: one generated test class per root row.

Every row of the :Docs root menu gets a class, enumerated LIVE from the menu
M.open builds (root_entry_probe.lua enum): grouped rows expand to each member
(man1..man8, the AFL++/Nyx companion repos), Books expands to every book of
the Books menu, and keys the menu hides (M._root_hidden; still reachable as
:Docs <key>) get classes too. A new entry therefore gets these tests without
anyone writing them, and TestEntryCoverage fails if an entry exists that has
none (a provider that is neither a row, a group member nor hidden; a book of
WEB_BOOKS missing from the Books menu; an enumerated entry without a class).

Each entry is probed ONCE per run, headless, through the real code paths
(Resources/tools/tests/root_entry_probe.lua inside the docs_dump.lua harness:
fzf-lua's launchers recorded, clones / site builds / page fetches refused) and
the generated tests judge the record:

  opens        the entry opens without error (from its menu row; :Docs <key>
               opens the same first picker);
  levels       every picker level reached is non-empty, its labels unique and
               meaningful: no bare hashes, no bare paths where the page has a
               title, no "(other)", no raw directory names, no tab / escape /
               markdown-escape garbage, no row wider than the picker window
               (DOCS_ROOT_WIDTH, default 176 = fzf-lua's 80% of 220 columns)
               unless it ends in an ellipsis;
  rows         at each level the first, the last and two random rows (seeded:
               DOCS_ROOT_SEED) open; a version picker opens only versions on
               disk, the rest are listed-only; nothing is downloaded;
  pages        each opened page is non-empty, not an error text, the right
               filetype, docs_lint MUST_BE_ZERO = 0 on the markdown displayed,
               and a row that names a target lands on a line showing it;
  preview      the picker's previewer shows the same text as the opened page
               around the landing line;
  label_first  typing a row's own label (and its first 4 characters) in that
               picker puts it first: `fzf --filter` with the picker's real
               options (what M._list_fzf_opts gave it); every row of a list of
               up to 80, else 40 (first, last, the opened rows, random ones);
               the entry's root row comes first for its label and its key;
  grep         :DocsGrep <key> resolves (M._set_scopes), and finds an opened
               page's title and a distinctive phrase from it (M._grep_pipeline:
               the page in the top 10, Enter through the real picker lands on
               the phrase, preview == page there); scoped results never come
               from outside the scope's files; the entry's own pages are inside
               its scope;
  file         :DocsFile <key> lists that page by its title, and typing the
               title puts it first;
  symbol       :DocsSymbol <key> is non-empty when the entry has a symbol
               index, its first 3 rows open on a line showing the name, and a
               scoped list holds no other set's rows;
  nav          ctrl-g (the back key) on a page reopens the picker it came
               from; ctrl-g in a picker goes up one level (from the entry's
               first picker: the root menu) (headless: the recorded
               action; the real terminal: the Tmux_* classes);
  source       every Explore source row opens the tree at the tag when it is
               on disk (git describe / refspec; nothing is cloned);
  negative     :DocsGrep <key> zzqqxx gives the No-match header and no rows;
               :Docs <key> with a typo gives one clear message and no picker;
  no_builds    the probe started no build, clone or download: its session's
               processes are watched, and in nvim every job start refuses
               builders, site/set builds, clones and fetches (such rows are
               listed-only, recorded like versions not on disk).

Gates and knobs:
  DOCS_TMUX_TESTS=1    the Tmux_* classes (real terminal: ctrl-g back from a page and up to the root)
  DOCS_ROOT_ONLY=k1,k2 limit to these keys / book titles (substring)
  DOCS_ROOT_JOBS       nvim workers (default 4, at most 4)
  DOCS_ROOT_TIMEOUT    seconds per entry probe (default 900)
  DOCS_ROOT_SEED       the random rows' seed (default: today's date)
  DOCS_ROOT_OUT        results directory (default <scratchpad>/reports/root_entries);
                       docs_checklist.py reads it.
  DOCS_ROOT_REANALYSE=1  judge the last run's probe records again without
                       probing (after a change to the checks only)

Run:  python3 -m unittest Resources/tools/tests/test_root_entries.py
"""
import collections
import concurrent.futures
import datetime
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
CONFIG = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import docs_lint  # noqa: E402
import docs_walk_all as dwa  # noqa: E402  (Matcher, display_texts, expected_ft, HASHY, PATHY)
import docs_entries_audit as dea  # noqa: E402  (ERROR_RX)

PROBE = os.path.join(HERE, "root_entry_probe.lua")
SCRATCH = "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
OUT = os.environ.get("DOCS_ROOT_OUT") or os.path.join(SCRATCH, "reports", "root_entries")
WORK = os.path.join(OUT, "work")
DATA = os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources", "docs")
SRC = os.path.expanduser("~/.local/share/nvim/src")
JOBS = max(1, min(4, int(os.environ.get("DOCS_ROOT_JOBS", "4"))))
TIMEOUT = int(os.environ.get("DOCS_ROOT_TIMEOUT", "900"))
SEED = int(os.environ.get("DOCS_ROOT_SEED") or datetime.date.today().strftime("%Y%m%d"))
WIDTH = int(os.environ.get("DOCS_ROOT_WIDTH", "176"))
REANALYSE = os.environ.get("DOCS_ROOT_REANALYSE") == "1"
ONLY = [x for x in os.environ.get("DOCS_ROOT_ONLY", "").split(",") if x]
MUST = set(docs_lint.MUST_BE_ZERO)
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# owners (ROUND2_PLAN.md §5)
SEARCH = "search (search.lua / docs_grep_fmt.py)"
VIEWER = "viewer (docs.lua)"
CONVERTER = "converter (webextract / mdnorm / prefilters)"
BUILD = "build (docsbuild / index / symbols / sites)"
CONTENT = "content"
SOURCE = "viewer (src.lua)"


def slug(s):
    return re.sub(r"[^\w\-.]+", "_", s)[:80]


# Processes a probe must never start (builders, site / set builds, clones,
# downloads); every probe's session is watched for them.
FORBIDDEN = re.compile(r"_build\.py|docsbuild\.py.*\b(site|set|update|page)\b|src_prepare\.py|\bgit\b.*\b(clone|fetch|pull)\b"
                       r"|(^|[\s/])(curl|wget)(\s|$)")


def _session_procs(sid):
    out = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % d) as fh:
                st = fh.read()
            fields = st[st.rindex(")") + 2:].split()
            if int(fields[3]) != sid:  # field 6 of stat: the session id
                continue
            with open("/proc/%s/cmdline" % d, "rb") as fh:
                cmd = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            out.append((int(d), cmd))
        except (OSError, ValueError, IndexError):
            pass
    return out


def nvim_probe(args, timeout, watch=None):
    """Run the probe in its own session; every process of that session is
    checked against FORBIDDEN while it runs (`watch`, a list, collects the
    offenders), and the whole session is killed at the end (no orphans)."""
    env = dict(os.environ)
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    env["BROWSER"] = "true"
    import signal
    import tempfile
    logf = tempfile.TemporaryFile()
    p = subprocess.Popen(["nice", "-n", "5", "nvim", "--headless", "-l", PROBE] + args, cwd=CONFIG, stdout=logf,
                         stderr=subprocess.STDOUT, env=env, start_new_session=True)
    t0 = time.monotonic()
    rc = None
    seen = set()
    while True:
        rc = p.poll()
        for pid, cmd in _session_procs(p.pid):
            if pid not in seen and FORBIDDEN.search(cmd):
                seen.add(pid)
                if watch is not None:
                    watch.append(cmd[:300])
        if rc is not None:
            break
        if time.monotonic() - t0 > timeout:
            rc = 124
            break
        time.sleep(0.25)
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        pass
    logf.seek(0)
    log = logf.read().decode("utf-8", "replace")
    if rc == 124:
        log = "timeout after %ss: %s" % (timeout, log[-500:])
    return rc, log


# ── the entries (enumerated once per run) ─────────────────────────────────

_ENUM = None


def enumeration():
    global _ENUM
    if _ENUM is None:
        os.makedirs(OUT, exist_ok=True)
        f = os.path.join(OUT, "enum.json")
        rc, log = nvim_probe(["enum", f], 600)
        try:
            with open(f, encoding="utf-8") as fh:
                _ENUM = json.load(fh)
        except (OSError, ValueError):
            _ENUM = {"error": "enumeration failed (rc %s): %s" % (rc, log[-800:]), "root": [], "books": [],
                     "groups": {}, "hidden": [], "providers": [], "web_books": []}
    return _ENUM


def entry_specs(en):
    """[(spec, kind, key, label)] in menu order: root rows, group members,
    hidden keys, books."""
    out = []
    for r in en.get("root", []):
        out.append(("root:%s" % r["key"], "root", r["key"], r["label"]))
    for gk, g in sorted((en.get("groups") or {}).items()):
        for m in g["members"]:
            out.append(("member:%s:%s" % (gk, m), "member", m, m))
    for h in en.get("hidden", []):
        out.append(("hidden:%s" % h["key"], "hidden", h["key"], h["name"]))
    for b in en.get("books", []):
        out.append(("book:%s" % b["title"], "book", b.get("key"), b["title"]))
    if ONLY:
        out = [e for e in out if any(o == (e[2] or "") or o.lower() in e[3].lower() for o in ONLY)]
    return out


def class_name(spec):
    kind, _, rest = spec.partition(":")
    return {"root": "Root", "member": "Member", "hidden": "Hidden", "book": "Book"}[kind] + "_" + re.sub(r"\W+", "_", rest).strip("_")[:70]


# ── probing (parallel, once per entry) ────────────────────────────────────

_POOL = None
_FUT = {}
_LOCK = threading.Lock()


def _run(spec):
    wd = os.path.join(WORK, slug(spec))
    t0 = time.monotonic()
    watch = []
    if REANALYSE and os.path.exists(os.path.join(wd, "result.json")):
        rc, log = 0, ""  # judge the last probe's record again (analysis changes only)
    else:
        shutil.rmtree(wd, ignore_errors=True)
        os.makedirs(wd, exist_ok=True)
        rc, log = nvim_probe(["probe", spec, wd, "--seed", str(SEED)], TIMEOUT, watch)
    secs = time.monotonic() - t0
    rf = os.path.join(wd, "result.json")
    try:
        with open(rf, encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        rec = {"spec": spec, "probe_failed": True, "rc": rc, "log": log[-2000:]}
    rec["wall_seconds"] = round(secs, 1)
    if not (REANALYSE and os.path.exists(rf) and not watch):
        rec["forbidden_procs"] = watch
    rec["workdir"] = wd
    try:
        res = analyse(spec, rec)
    except Exception as ex:  # noqa: BLE001
        import traceback
        res = {"spec": spec, "checks": {"opens": {"status": "fail", "owner": "test harness", "details": [
            "analysis crashed: %s" % traceback.format_exc()[-1500:]]}}}
    res["wall_seconds"] = rec["wall_seconds"]
    with open(os.path.join(OUT, slug(spec) + ".json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False)
    return res


def start_all():
    global _POOL
    with _LOCK:
        if _POOL is not None:
            return
        _POOL = concurrent.futures.ThreadPoolExecutor(max_workers=JOBS)
        # the order unittest runs the classes in (by name), so results arrive in time
        specs = sorted(entry_specs(enumeration()), key=lambda e: class_name(e[0]))
        for spec, _k, _key, _l in specs:
            _FUT[spec] = _POOL.submit(_run, spec)


def result(spec):
    start_all()
    return _FUT[spec].result()


# ── analysis ──────────────────────────────────────────────────────────────

class Checks:
    def __init__(self, spec):
        self.spec = spec
        self.d = collections.OrderedDict()

    def add(self, name, ok, owner=None, detail=None, na=None):
        c = self.d.setdefault(name, {"status": "pass", "owner": None, "details": [], "na": None, "passes": 0})
        if na is not None:
            if c["status"] == "pass" and not c["passes"] and not c["details"]:
                c["status"] = "n/a"
                c["na"] = na
            return
        if c["status"] == "n/a":
            c["status"], c["na"] = "pass", None
        if ok:
            c["passes"] += 1
        else:
            c["status"] = "fail"
            if owner and not c["owner"]:
                c["owner"] = owner
            if detail and len(c["details"]) < 25:
                c["details"].append({"owner": owner, "detail": detail})


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def load_rows(f):
    try:
        with open(f, encoding="utf-8", errors="replace") as fh:
            d = json.load(fh)
        fo = d.get("fzf_opts") or {}
        return [str(r) for r in (d.get("rows") or [])], (fo if isinstance(fo, dict) else {})
    except (OSError, ValueError, TypeError):
        return None, {}


def label_texts(rows, fo):
    texts = dwa.display_texts(rows, fo)
    if not fo.get("--ansi"):
        return texts
    return [ANSI.sub("", t) for t in texts]


SYMROW = re.compile(r"^\[[^\]]+\]\s+(.+?)\s{2,}")


def typed(label, fo):
    """What a reader types for a row: a symbol row's name, else the label up
    to a tab or a double space (the root menu's hint column), without a ✓."""
    lab = ANSI.sub("", label)
    if fo.get("--nth") == "1" and fo.get("--delimiter") in ("\t", "\\t"):
        lab = lab.split("\t")[0]
    m = SYMROW.match(lab)
    if m:
        return m.group(1).strip()
    lab = lab.split("\t")[0]
    return re.sub(r"\s*✓$", "", lab).strip()


GARBAGE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]|\\[tn](?![a-z])|&(?:amp|lt|gt|quot|nbsp|#\d+);|\\[_*`\[\]]")


def check_labels(ck, lv, rows, fo, pages_by_row, where, name="levels"):
    texts = label_texts(rows, fo)
    labels = [t.strip() for t in texts]
    cnt = collections.Counter(labels)
    dups = [l for l, n in cnt.items() if n > 1]
    if dups:
        ck.add(name, False, VIEWER, "%s: %d labels shown more than once, e.g. %s" % (where, len(dups), "; ".join(repr(x[:70]) for x in dups[:3])))
    empt = sum(1 for l in labels if not l)
    if empt:
        ck.add(name, False, VIEWER, "%s: %d empty labels" % (where, empt))
    hashy = [l for l in labels if dwa.HASHY.search(l)]
    if hashy:
        ck.add(name, False, BUILD, "%s: %d labels are bare hashes, e.g. %r" % (where, len(hashy), hashy[0][:80]))
    other = [l for l in labels if "(other)" in l]
    if other:
        ck.add(name, False, VIEWER, "%s: %d labels say \"(other)\", e.g. %r" % (where, len(other), other[0][:80]))
    if lv.get("cwd") and os.path.isdir(lv["cwd"]):
        try:
            dirs = {d for d in os.listdir(lv["cwd"]) if os.path.isdir(os.path.join(lv["cwd"], d))}
        except OSError:
            dirs = set()
        raw = [l for l in labels if l.rstrip("/") in dirs]
        if raw:
            ck.add(name, False, VIEWER, "%s: %d labels are raw directory names, e.g. %r" % (where, len(raw), raw[0]))
    raw = [l for l in labels if l.endswith("/") and len(l) > 1]
    if raw:
        ck.add(name, False, VIEWER, "%s: %d labels are directory paths, e.g. %r" % (where, len(raw), raw[0]))
    # tab / escape garbage in what is shown (after the hidden fields are cut)
    garb = []
    for r, t in zip(rows, texts):
        shown = t
        if not (fo.get("--with-nth") or fo.get("--tabstop") or fo.get("--delimiter")) and "\t" in ANSI.sub("", r):
            garb.append((t, "a tab in a shown row"))
            continue
        if not fo.get("--ansi") and "\x1b" in shown:
            garb.append((t, "an escape sequence without --ansi"))
            continue
        m = GARBAGE.search(ANSI.sub("", shown))
        if m:
            garb.append((t, "%r" % m.group(0)))
    if garb:
        ck.add(name, False, VIEWER, "%s: %d labels with garbage, e.g. %r (%s)" % (where, len(garb), garb[0][0][:80], garb[0][1]))
    # paths shown where the opened page has a title
    for i, l in enumerate(labels):
        pg = pages_by_row.get(i + 1)
        if pg is not None and dwa.PATHY.match(l):
            h1 = pg.get("_h1")
            if h1 and not dwa.PATHY.match(h1):
                ck.add(name, False, BUILD, "%s: row %r is a path, its page's title is %r" % (where, l[:70], h1[:70]))
    # width
    from unicodedata import east_asian_width

    def dw(s):
        return sum(2 if east_asian_width(c) in "WF" else 1 for c in s)
    wide = [l for l in labels if dw(l) > WIDTH and not l.endswith(("…", "..."))]
    if wide:
        ck.add(name, False, VIEWER, "%s: %d rows wider than the %d-column picker and not truncated, e.g. %d columns: %r" % (
            where, len(wide), WIDTH, dw(wide[0]), wide[0][:90]))


def check_label_first(ck, rows, fo, where, must=(), owner=SEARCH, name="label_first"):
    if not rows or fo.get("--disabled"):
        return
    texts = label_texts(rows, fo)
    n = len(rows)
    if n <= 80:
        idx = list(range(n))
    else:
        rnd = random.Random("%s|%s" % (SEED, where))
        idx = sorted(set([0, n - 1] + [i for i in must if 0 <= i < n] + rnd.sample(range(n), 36)))
    m = dwa.Matcher(rows, fo)
    names = [typed(t, fo) for t in texts]
    bad_full, bad_pre, done_pre = [], [], {}
    for i in idx:
        q = names[i]
        if not q:
            continue
        top, cnt = m.top(q)
        if top != i and not (top is not None and (texts[top].strip() == texts[i].strip() or names[top] == q)):
            bad_full.append((q, texts[top].strip() if top is not None else None, cnt))
        w0 = q.split()[0] if q.split() else ""
        pre = w0[:4] if len(w0) >= 3 else None
        if pre and pre not in done_pre:
            t2, _n2 = m.top(pre)
            ok = t2 is not None and names[t2].lower().startswith(pre.lower())
            done_pre[pre] = ok
            if not ok:
                bad_pre.append((pre, texts[t2].strip() if t2 is not None else None, q))
    for q, got, cnt in bad_full[:3]:
        ck.add(name, False, owner, "%s: typing %r shows %r first (%s matches)" % (where, q[:60], (got or "nothing")[:70], cnt))
    if len(bad_full) > 3:
        ck.add(name, False, owner, "%s: ... %d of %d typed labels in all do not put their row first" % (where, len(bad_full), len(idx)))
    for pre, got, q in bad_pre[:2]:
        ck.add(name, False, owner, "%s: typing %r (the start of %r) shows %r first" % (where, pre, q[:50], (got or "nothing")[:70]))
    if not bad_full and not bad_pre:
        ck.add(name, True)


def norm_words(s):
    s = ANSI.sub("", s or "")
    s = re.sub(r"[`*\\]", "", s)
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def prov_root(path):
    """docs/<prov> or Resources/docs/<set> for a path (None for the web cache)."""
    if not path:
        return None
    p = os.path.normpath(path)
    for root in (DATA, FROZEN):
        if p.startswith(root + os.sep):
            rest = p[len(root) + 1:].split(os.sep)
            if rest[0] in (".webcache",):
                return None
            if rest[0] in ("man", "std", "books") and len(rest) > 1:
                return os.path.join(root, rest[0], rest[1])
            return os.path.join(root, rest[0])
    return None


def expand_at(p):
    if p.startswith("@D/"):
        return os.path.join(DATA, p[3:])
    if p.startswith("@F/"):
        return os.path.join(FROZEN, p[3:])
    return p


def in_scopes(path, scopes):
    if not path:
        return True  # a row with no file yet ("not rendered yet", "not downloaded"): no set to judge by
    p = os.path.normpath(expand_at(path))
    if "/.webcache/" in p or p.startswith("fly:") or p.startswith("rendered:"):
        return True  # a web-cache page's set is not in its path (checked by the grep universe)
    for s in scopes or []:
        s = str(s)
        if s.startswith(("fly:", "rendered:")):
            continue
        s = os.path.normpath(s)
        vdir = re.sub(r"/site$", "", s)
        if p == s or p.startswith(s + os.sep) or p.startswith(vdir + os.sep):
            return True
    return False


def first_h1(text, within=15):
    """The page's first level-1 heading in its first lines (not a # comment in a code block)."""
    fence = None
    for l in text.split("\n")[:within]:
        m = re.match(r"^\s*(```+|~~~+)", l)
        if m:
            fence = None if fence and m.group(1)[0] == fence[0] else (fence or m.group(1))
            continue
        if not fence and l.startswith("# "):
            return l[2:].strip()
    return None


def up_from_entry(spec, rec):
    """Where ctrl-g in an entry's first picker goes: the menu it was opened
    from (Books, a group menu), else the root."""
    if spec.startswith("book:"):
        return "Books> "
    if spec.startswith("member:"):
        return rec.get("group_prompt") or "man> "
    return "Docs> "


def analyse(spec, rec):
    ck = Checks(spec)
    res = {"spec": spec, "key": rec.get("key"), "title": rec.get("title"), "seed": SEED, "checks": ck.d,
           "seconds": rec.get("seconds"), "workdir": rec.get("workdir"),
           "repro": "nvim --headless -l Resources/tools/tests/root_entry_probe.lua probe %s /tmp/re --seed %s" % (
               json.dumps(spec), SEED)}
    if rec.get("probe_failed"):
        ck.add("opens", False, VIEWER, "the probe did not finish (rc %s): %s" % (rec.get("rc"), (rec.get("log") or "")[-600:]))
        return res
    key = rec.get("key")
    # ── safety: the probe built and downloaded nothing ──
    if rec.get("forbidden_procs"):
        for cmd in rec["forbidden_procs"][:10]:
            ck.add("no_builds", False, "test harness", "the probe started a forbidden process: %s" % cmd)
    else:
        ck.add("no_builds", True)
    listed = []
    for b in rec.get("blocked") or []:
        listed.append("%s: %s" % (b.get("why"), (b.get("cmd") or "")[:160]))
    res["listed_only"] = listed
    if rec.get("skipped"):
        for c in ("opens", "levels", "rows", "pages", "preview", "label_first", "grep", "file", "symbol", "nav", "source", "negative"):
            ck.add(c, True, na=rec["skipped"])
        ck.add("no_builds", True)
        return res
    wd = rec["workdir"]
    # ── opens ──
    first = rec.get("first") or {}
    for e in rec.get("errors") or []:
        ck.add("opens", False, VIEWER, "%s: %s" % (e.get("where"), str(e.get("err"))[:400]))
    if first:
        if first.get("timed_out"):
            ck.add("opens", False, VIEWER, "nothing opened within the timeout; notes: %s" % first.get("notes"))
        elif not (first.get("page") or first.get("picker")):
            ck.add("opens", False, VIEWER, "neither a picker nor a page opened (blocked: %s; notes: %s)" % (first.get("blocked"), first.get("notes")))
        else:
            ck.add("opens", True)
        warns = [n["msg"] for n in first.get("notes") or [] if n.get("level", 0) >= 3]
        if warns:
            ck.add("opens", False, VIEWER, "opening warns: %s" % " | ".join(warns)[:300])
    cmd = rec.get("command") or {}
    if cmd.get("na"):
        pass
    elif cmd:
        if cmd.get("err"):
            ck.add("opens", False, VIEWER, ":Docs %s errors: %s" % (rec.get("command_key"), cmd["err"][:300]))
        elif cmd.get("want_prompt") and (cmd.get("prompt") != cmd.get("want_prompt") or cmd.get("n") != cmd.get("want_n")):
            ck.add("opens", False, VIEWER, ":Docs %s opens %r (%s rows), the menu row opens %r (%s rows)" % (
                rec.get("command_key"), cmd.get("prompt"), cmd.get("n"), cmd.get("want_prompt"), cmd.get("want_n")))
        elif not cmd.get("want_prompt") and not cmd.get("page") and first.get("page"):
            ck.add("opens", False, VIEWER, ":Docs %s does not open the page the menu row opens" % rec.get("command_key"))
        else:
            ck.add("opens", True)
    # pages, indexed by (level id, row index)
    pages = rec.get("pages") or []
    for pg in pages:
        shown = read(os.path.join(wd, "pages", pg["id"] + ".md"))
        pg["_shown"] = shown
        pg["_h1"] = first_h1(shown)
    by_id = {pg["id"]: pg for pg in pages}
    # ── levels / rows / label_first ──
    levels = rec.get("levels") or []
    vroutes = [list(l.get("route") or []) for l in levels if l.get("version")]
    en = enumeration()
    if not levels and not pages:
        ck.add("levels", False, VIEWER, "no picker and no page")
    for lv in levels:
        where = " > ".join(str(x) for x in lv.get("route") or []) + " [" + str(lv.get("prompt")) + "]"
        if lv.get("kind") != "exec":
            continue  # a live search picker (Search this version): rows come from typing
        rows, fo = load_rows(lv["rows_file"])
        if rows is None:
            ck.add("levels", False, "test harness", "%s: rows not dumped" % where)
            continue
        if not rows:
            ck.add("levels", False, VIEWER, "%s: the picker is empty" % where)
            continue
        if lv.get("version") and lv.get("on_disk") == 0:
            ck.add("rows", True, na="%s: no version on disk (%d listed-only)" % (where, lv.get("listed_only") or 0))
        pages_by_row = {}
        for o in lv.get("opened") or []:
            if o.get("page") and o["page"] in by_id:
                pages_by_row[o["i"]] = by_id[o["page"]]
        n0 = len(ck.d.get("levels", {}).get("details", []))
        check_labels(ck, lv, rows, fo, pages_by_row, where)
        if len(ck.d.get("levels", {}).get("details", [])) == n0:
            ck.add("levels", True)
        check_label_first(ck, rows, fo, where, must=[o["i"] - 1 for o in lv.get("opened") or []])
        for o in lv.get("opened") or []:
            oc = o.get("outcome")
            what = "%s row %d %r" % (where, o["i"], o.get("label", "")[:60])
            if oc in ("page", "picker", "source"):
                ck.add("rows", True)
            elif oc == "TIMEOUT":
                ck.add("rows", False, VIEWER, "%s: nothing (no page, picker or message) within 90 s%s" % (what, (": " + o["notes"][:150]) if o.get("notes") else ""))
                continue
            elif oc in ("skipped (action)", "not opened (page budget)"):
                continue
            elif oc == "NOT_ON_DISK":
                # listed-only: opening it would build or download (refused, recorded)
                res.setdefault("listed_only_rows", []).append("%s (%s)" % (what, o.get("why")))
                continue
            else:
                ck.add("rows", False, VIEWER, "%s: %s %s" % (what, oc, (o.get("err") or o.get("notes") or "")[:300]))
            if o.get("notes") and oc in ("page", "picker"):
                ck.add("rows", False, VIEWER, "%s: opens with a warning: %s" % (what, o["notes"][:200]))
        if lv.get("cut"):
            ck.add("rows", False, "test harness", "%s: the probe's time budget ran out before every chosen row opened" % where)
    # the entry's own root row: first for its label and its key
    if spec.startswith("root:"):
        rr = [r["row"] for r in en.get("root", [])]
        fo = en.get("root_fzf_opts") or {}
        me = next((i for i, r in enumerate(en.get("root", [])) if r["key"] == key), None)
        if me is not None:
            m = dwa.Matcher(rr, {k: v for k, v in fo.items() if k != "--ansi"})
            for q in (en["root"][me]["label"], key):
                top, cnt = m.top(q)
                if top != me and not (top is not None and rr[top].split("  ")[0].strip() == rr[me].split("  ")[0].strip()):
                    ck.add("label_first", False, SEARCH, ":Docs menu: typing %r shows %r first (%s matches)" % (
                        q, (rr[top] if top is not None else "nothing").strip()[:80], cnt))
    # ── pages ──
    for pg in pages:
        what = "%s (%s)" % (" > ".join(str(x) for x in pg.get("route") or [])[-120:], pg.get("title"))
        shown = pg["_shown"]
        nonblank = [l for l in shown.split("\n") if l.strip()]
        okp = True
        if len(nonblank) < 3 and len(re.sub(r"(?m)^#.*$", "", shown).strip()) < 40:
            ck.add("pages", False, CONTENT, "%s: empty or near-empty page (%d lines)" % (what, len(nonblank)))
            okp = False
        err = next((l for l in nonblank[:6] if dea.ERROR_RX.match(l.strip())), None)
        if err:
            ck.add("pages", False, CONTENT, "%s: an error text instead of the page: %r" % (what, err[:120]))
            okp = False
        e = dwa.expected_ft(pg.get("src"), pg.get("ft") or "")
        if e:
            ck.add("pages", False, VIEWER, "%s: %s" % (what, e))
            okp = False
        if pg.get("ft") == "markdown":
            src = read(os.path.join(wd, "pages", pg["id"] + ".src.md"))
            counts, _esc, where_l = docs_lint.lint_text(src, os.path.join(wd, "pages", pg["id"] + ".src.md"))
            bad = {k: v for k, v in counts.items() if k in MUST and v}
            if bad:
                lines = src.split("\n")
                ex = []
                for cat in list(bad)[:3]:
                    ln = (where_l.get(cat) or [0])[0]
                    ex.append("%s x%d (line %s: %r)" % (cat, bad[cat], ln, lines[ln - 1][:90] if 0 < ln <= len(lines) else ""))
                ck.add("pages", False, CONVERTER, "%s: docs_lint MUST_BE_ZERO: %s" % (what, "; ".join(ex)))
                okp = False
            if pg.get("conceallevel") not in (2, 3):
                ck.add("pages", False, VIEWER, "%s: markdown shown with conceallevel=%s" % (what, pg.get("conceallevel")))
                okp = False
        if pg.get("landing_ok") is False:
            ck.add("rows", False, SEARCH if "symbol" in str(pg.get("route")).lower() else VIEWER,
                   "%s: the row names %r but the page opens on line %s: %r" % (what, pg.get("target"), pg.get("cursor"), pg.get("landing_text", "")[:100]))
        if okp:
            ck.add("pages", True)
        # preview
        pv = pg.get("preview") or {}
        r = pv.get("result")
        if r == "SAME":
            ck.add("preview", True)
        elif r in ("DIFFERS", "NO_PREVIEW"):
            d = pv.get("diff") or {}
            if isinstance(d.get("preview"), list):
                diff = "preview %r vs page %r (preview line %s, page cursor %s)" % (
                    d["preview"][3][:80] if len(d["preview"]) > 3 else d["preview"], d["page"][3][:80] if len(d["page"]) > 3 else d["page"], d.get("pline"), d.get("cursor"))
            else:
                diff = "preview %r vs page %r at line %s" % ((d.get("preview") or "")[:80], (d.get("page") or "")[:80], d.get("line"))
            ck.add("preview", False, SEARCH, "%s: %s %s" % (what, r, diff if r == "DIFFERS" else pv.get("err")))
        # nav: D
        D = pg.get("D")
        if D:
            same_picker = D.get("prompt") == D.get("want_prompt") and D.get("n") == D.get("want_n") and D.get("result") in ("SAME", "OTHER")
            if same_picker and (D.get("same_first") is False or (D.get("first") and D.get("want_first") and D["first"] != D["want_first"])):
                ck.add("levels", False, VIEWER, "%s: the picker lists its rows in another order when ctrl-g reopens it (first row %r, before %r)" % (
                    D.get("prompt"), (D.get("first") or "")[:70], (D.get("want_first") or "")[:70]))
            if same_picker:
                ck.add("nav", True)
            else:
                ck.add("nav", False, VIEWER, "%s: ctrl-g reopens %r (%s rows), not the picker it came from %r (%s rows)%s" % (
                    what, D.get("prompt"), D.get("n"), D.get("want_prompt"), D.get("want_n"),
                    (" [%s %s]" % (D.get("result"), D.get("notes") or D.get("err") or "")) if D.get("result") not in ("OTHER",) else ""))
    if "preview" not in ck.d:
        ck.add("preview", True, na="no page opened from a picker with a previewer")
    # ── nav: ctrl-g in each picker goes up one level ──
    parent_of = {}
    for lv in levels:
        for o in lv.get("opened") or []:
            if o.get("child") is not None and o.get("outcome") == "picker":
                parent_of[o["child"]] = lv
    for lv in levels:
        up = lv.get("up")
        if not up or lv.get("sibling"):
            continue
        where = " > ".join(str(x) for x in lv.get("route") or []) + " [" + str(lv.get("prompt")) + "]"
        par = parent_of.get(lv.get("id"))
        want = par.get("prompt") if par else up_from_entry(spec, rec)
        if up.get("missing"):
            ck.add("nav", False, VIEWER, "%s: the picker has no ctrl-g action" % where)
        elif up.get("prompt") != want:
            ck.add("nav", False, VIEWER, "%s: ctrl-g goes to %r, not one level up %r%s" % (
                where, up.get("prompt") or ("a page" if up.get("page") else "nothing"), want, (": " + up["err"][:150]) if up.get("err") else ""))
        else:
            ck.add("nav", True)
    # ── nav: ctrl-g from the entry's first picker ──
    cg = rec.get("ctrl_g")
    if cg:
        if cg.get("missing"):
            ck.add("nav", False, VIEWER, "the entry's picker has no ctrl-g action")
        elif cg.get("prompt") != up_from_entry(spec, rec) or up_from_entry(spec, rec) == "Docs> " and cg.get("n") != (rec.get("root_n") or len(en.get("root", []))) and not (
                not rec.get("root_n") and abs((cg.get("n") or 0) - len(en.get("root", []))) <= 2):
            # (root_n: the menu as this probe saw it; the menu may gain a row during a long run)
            ck.add("nav", False, VIEWER, "ctrl-g in the entry's first picker opens %r (%s rows), not the menu it was opened from %r (%d rows in the root)%s" % (
                cg.get("prompt"), cg.get("n"), up_from_entry(spec, rec), len(en.get("root", [])), (": " + cg["err"]) if cg.get("err") else ""))
        else:
            ck.add("nav", True)
    if "nav" not in ck.d:
        ck.add("nav", True, na="the entry opens a page directly (no picker to return to)")
    # ── source ──
    srcs = rec.get("src") or []
    for s in srcs:
        tree = os.path.join(SRC, s.get("name") or "")
        ref = s.get("ref") or ""
        if not os.path.isdir(os.path.join(tree, ".git")):
            ck.add("source", True, na="%s: not on disk (listed only; never cloned by the test)" % s.get("name"))
            continue
        g = lambda *a: subprocess.run(["git", "-C", tree] + list(a), capture_output=True, text=True).stdout.strip()  # noqa: E731
        ev = {"describe": g("describe", "--tags"), "points_at": g("tag", "--points-at", "HEAD"),
              "refspec": g("config", "--get-all", "remote.origin.fetch"), "branch": g("rev-parse", "--abbrev-ref", "HEAD")}
        v = ref.split()[0] if ref else ""
        ok = bool(v) and any(v == x or v.lstrip("v") == x.lstrip("v") or ("/" + v) in x or x.endswith(v) for x in
                             [ev["describe"], ev["points_at"], ev["branch"]] + ev["refspec"].split("\n"))
        if ok:
            ck.add("source", True)
        else:
            ck.add("source", False, SOURCE, "Explore source %s: the tree %s is not at %r (%s)" % (
                " > ".join(s.get("route") or []), tree, ref, ev))
    if "source" not in ck.d:
        ck.add("source", True, na="no Explore source row")
    # ── search ──
    S = rec.get("search") or {}
    group_row = spec.startswith("root:") and (key == "books" or key in (en.get("groups") or {}))
    if group_row:
        for c in ("grep", "file", "symbol"):
            ck.add(c, True, na="a menu of entries (%s): each member is searched under its own key" % key)
        S = {}
    if isinstance(S, list) or not S.get("name"):
        for c in ("grep", "file", "symbol"):
            ck.add(c, True, na="no search name (an action entry)")
    else:
        name = S["name"]
        scopes = S.get("scopes")
        if not scopes:
            ck.add("grep", False, SEARCH, ":DocsGrep %s does not resolve (M._set_scopes is nil): %s" % (name, S.get("unresolved_msg") or S.get("scopes_err") or ""))
            ck.add("file", False, SEARCH, ":DocsFile %s does not resolve" % name)
            ck.add("symbol", False, SEARCH, ":DocsSymbol %s does not resolve" % name)
        else:
            ck.add("grep", True)
            # the entry's pages inside its scope
            browsed = [pg for pg in pages if pg.get("src") and "/.webcache/local/" not in pg["src"] and "DocsFile" not in str(pg.get("route"))]
            if browsed and not S.get("browsed_in_scope"):
                scope_roots = {prov_root(s) for s in scopes if not str(s).startswith(("fly:", "rendered:"))}
                same = [pg for pg in browsed if prov_root(pg.get("dir") or pg.get("src")) in scope_roots and prov_root(pg.get("dir") or pg.get("src"))]
                if not same:
                    ck.add("grep", False, SEARCH, ":DocsGrep %s searches %s, but the entry's pages are elsewhere, e.g. %s (%s)" % (
                        name, scopes, browsed[0].get("src"), browsed[0].get("title")))
            for kq in ("grep_title", "grep_phrase"):
                g = S.get(kq)
                if not g:
                    continue
                q = g.get("q")
                label = "%s %r" % ("title" if kq == "grep_title" else "phrase", q)
                if g.get("err"):
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: error %s" % (name, label, g["err"][:200]))
                    continue
                if g.get("foreign"):
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: rows from outside the scope, e.g. %s" % (name, label, g["foreign"][:2]))
                if kq == "grep_title" and (dwa.PATHY.match(q or "") or len(q or "") < 4):
                    continue
                rank = g.get("rank")
                if not rank:
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: the page (%s) is not in the %s rows (top: %s; header: %s)" % (
                        name, label, S.get("page_src"), g.get("n"), (g.get("rows_top") or [])[:3], (g.get("header") or "")[:160]))
                    continue
                if rank > 10 and not (kq == "grep_title" and len(q.split()) <= 1):
                    # (a one-word title, "Introduction", is many pages' heading: found is enough)
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: the page is row %s of %s" % (name, label, rank, g.get("n")))
                if g.get("open_err"):
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: Enter on the hit: %s" % (name, label, g["open_err"][:200]))
                elif g.get("landed_near") is False:
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: Enter lands on line %s %r, not on the text" % (name, label, g.get("open_line"), (g.get("open_text") or "")[:100]))
                if g.get("preview_same") is False:
                    ck.add("grep", False, SEARCH, ":DocsGrep %s %s: preview %r vs page %r around the hit" % (
                        name, label, (g.get("preview_ctx") or [""] * 3)[2][:80], (g.get("page_ctx") or [""] * 3)[2][:80]))
                if rank and (rank <= 10 or len(q.split()) <= 1) and not g.get("open_err") and g.get("landed_near") is not False and g.get("preview_same") is not False:
                    ck.add("grep", True)
            nm = S.get("nomatch") or {}
            if nm.get("err"):
                ck.add("negative", False, SEARCH, ":DocsGrep %s zzqqxx: error %s" % (name, nm["err"][:200]))
            elif "No match" not in (nm.get("header") or "") or nm.get("n"):
                ck.add("negative", False, SEARCH, ":DocsGrep %s zzqqxx: header %r, %s rows (want the No-match header, no rows)" % (name, (nm.get("header") or "")[:120], nm.get("n")))
            else:
                ck.add("negative", True)
            # file
            F = S.get("file") or {}
            if F.get("err"):
                ck.add("file", False, SEARCH, ":DocsFile %s: %s" % (name, F["err"][:200]))
            elif not F.get("n"):
                ck.add("file", False, SEARCH, ":DocsFile %s lists nothing" % name)
            else:
                frows, ffo = load_rows(F["rows_file"])
                ent = F.get("entry")
                tpg = by_id.get(S.get("page")) or {}
                # the page's title: its h1, else the title the viewer gives it
                titles = [t for t in (tpg.get("_h1"), tpg.get("title"), S.get("title")) if t]
                title = titles[0] if titles else ""
                if S.get("page_src") and "/.webcache/local/" not in (S.get("page_src") or "") and S.get("page_in_scope"):
                    if not ent:
                        ck.add("file", False, SEARCH, ":DocsFile %s does not list the page %s (%s)" % (name, S.get("page_src"), title))
                    else:
                        ew = norm_words(ent)
                        hit = next((t for t in titles if norm_words(t) and norm_words(t) in ew), None)
                        if hit:
                            title = hit
                        if not hit:
                            ck.add("file", False, BUILD, ":DocsFile %s lists the page as %r, not by its title %r" % (name, ent[:90], title[:70]))
                        elif frows:
                            m = dwa.Matcher(frows, ffo)
                            texts = [t.strip() for t in label_texts(frows, ffo)]
                            want = {i for i, t in enumerate(texts) if t == ent.strip()}
                            top, cnt = m.top(re.sub(r"[`*\\]", "", title).strip())
                            if top in want or (top is not None and texts[top] == ent.strip()):
                                ck.add("file", True)
                            else:
                                ck.add("file", False, SEARCH, ":DocsFile %s: typing the title %r shows %r first (%s matches), not %r" % (
                                    name, title[:60], (texts[top] if top is not None else "nothing")[:80], cnt, ent[:80]))
                else:
                    ck.add("file", True, na="the page searched for is rendered on the fly (no file to list)")
                if frows:
                    n0 = len(ck.d.get("levels", {}).get("details", []))
                    check_labels(ck, {}, frows[:5000], ffo, {}, ":DocsFile %s" % name, name="file")
                    foreign = [r for r in frows if len(r.split("\t")) > 2 and not in_scopes(r.split("\t")[2], scopes)]
                    if foreign:
                        ck.add("file", False, SEARCH, ":DocsFile %s lists %d rows from other sets, e.g. %r" % (name, len(foreign), ANSI.sub("", foreign[0]).split("\t")[0][:90]))
                    _ = n0
            # symbol
            Y = S.get("symbol") or {}
            if Y.get("err"):
                if Y.get("has_index"):
                    ck.add("symbol", False, SEARCH, ":DocsSymbol %s: %s although a symbol index exists" % (name, Y["err"][:200]))
                else:
                    ck.add("symbol", True, na=":DocsSymbol %s: no symbol index (%s)" % (name, Y["err"][:120]))
            elif not Y.get("n"):
                if Y.get("has_index"):
                    ck.add("symbol", False, SEARCH, ":DocsSymbol %s is empty although a symbol index exists" % name)
                else:
                    ck.add("symbol", True, na="no symbol index")
            else:
                for o in Y.get("opened") or []:
                    if o.get("err") and "BLOCKED" in o["err"]:
                        res.setdefault("listed_only_rows", []).append(":DocsSymbol %s row %r (its page would be fetched)" % (name, o.get("row")))
                    elif o.get("err"):
                        ck.add("symbol", False, SEARCH, ":DocsSymbol %s row %r: %s" % (name, o.get("row"), o["err"][:200]))
                    elif not o.get("ok"):
                        ck.add("symbol", False, SEARCH, ":DocsSymbol %s row %r opens on line %s %r" % (name, o.get("row"), o.get("line"), (o.get("text") or "")[:100]))
                    else:
                        ck.add("symbol", True)
                    if re.match(r"^\d+$", o.get("name") or ""):
                        ck.add("symbol", False, BUILD, ":DocsSymbol %s lists %r as a name (%r)" % (name, o.get("name"), (o.get("text") or "")[:80]))
                srows, sfo = load_rows(Y["rows_file"])
                if srows:
                    foreign = [r for r in srows if len(r.split("\t")) > 3 and not in_scopes(r.split("\t")[3], scopes)]
                    if foreign:
                        ck.add("symbol", False, SEARCH, ":DocsSymbol %s lists %d of %d rows from other sets, e.g. %r (%s)" % (
                            name, len(foreign), len(srows), ANSI.sub("", foreign[0]).split("\t")[0][:60], expand_at(foreign[0].split("\t")[3])[-80:]))
                    check_label_first(ck, srows, sfo, ":DocsSymbol %s" % name, name="symbol")
    # ── negative: typo ──
    ty = rec.get("typo")
    if ty:
        notes = ty.get("notes") or []
        if ty.get("err"):
            ck.add("negative", False, VIEWER, ":Docs %s raises: %s" % (ty["typed"], ty["err"][:200]))
        elif len(notes) != 1 or notes[0].get("level", 0) < 3 or ty["typed"] not in notes[0].get("msg", "") or ty.get("pickers"):
            ck.add("negative", False, VIEWER, ":Docs %s gives %d messages %s and %s pickers (want one clear message naming it)" % (
                ty["typed"], len(notes), [n.get("msg", "")[:100] for n in notes][:3], ty.get("pickers")))
        else:
            ck.add("negative", True)
    for c in ("opens", "levels", "rows", "pages", "preview", "label_first", "grep", "file", "symbol", "nav", "source", "negative"):
        if c not in ck.d:
            ck.add(c, True, na="nothing to check (no picker level / page reached)")
    return res


# ── generated classes ─────────────────────────────────────────────────────

CHECKS = ["opens", "levels", "rows", "pages", "preview", "label_first", "grep", "file", "symbol", "nav", "source", "negative", "no_builds"]


def fmt(c):
    lines = []
    for d in c["details"]:
        lines.append("  [%s] %s" % (d.get("owner"), d.get("detail")))
    return "\n".join(lines)


class EntryBase(unittest.TestCase):
    spec = None
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.res = result(cls.spec)

    def check(self, name):
        c = (self.res.get("checks") or {}).get(name)
        if c is None:
            self.fail("%s: check %r was not recorded (repro: %s)" % (self.spec, name, self.res.get("repro")))
        if c["status"] == "n/a":
            self.skipTest("n/a: %s" % c.get("na"))
        if c["status"] == "fail":
            self.fail("%s: %s\n%s\nrepro: %s" % (self.spec, name, fmt(c), self.res.get("repro")))


def _make_test(name):
    def t(self):
        self.check(name)
    t.__name__ = "test_%02d_%s" % (CHECKS.index(name) + 1, name)
    return t


def _make_tmux_test():
    def t(self):
        tmux_nav(self, self.spec, self.label)
    t.__name__ = "test_D_and_ctrl_g"
    return t


# ── the real terminal: D back to the picker, ctrl-g to the root ───────────

def tmux_nav(tc, spec, label):
    import tempfile
    import test_navigation as tn
    tmp = tempfile.mkdtemp(prefix="docs-root-tmux-")
    p = tn.Pane("re" + slug(spec)[:12], tmp)
    try:
        kind, _, rest = spec.partition(":")
        if kind == "book":
            p.cmd("Docs books")
            pk = p.wait_picker(30, prompt_has="Books>")
            tc.assertIsNotNone(pk, "Books menu did not open: %s" % p.evidence(6))
            p.type(rest)
            pk = p.wait_rows(rest, 15)
            tc.assertIsNotNone(pk, "book %r not listed: %s" % (rest, p.evidence(6)))
        elif kind == "member":
            p.cmd("Docs " + rest.split(":", 1)[1])
        else:
            p.cmd("Docs " + rest)
        prompts = []
        old = None
        if kind == "book":
            prompts.append("Books>")
            old = pk["buf"] if pk else None
            p.keys("Enter")
        page = None
        last_pk = None
        for depth in range(8):
            r = p.wait_settle(90, old_picker_buf=old, old_prompt=prompts[-1] if prompts else None)
            if not r:
                st = p.state()
                if st.get("ft") != "fzf" and st.get("name"):
                    r = ("page", st)  # a file shown as it is (a raw docs tree row)
            if not r:
                tc.fail("%s: nothing opened at depth %d: %s; notes %s" % (spec, depth, p.evidence(8), p.notes(3)))
            kind2, x = r
            if kind2 == "page":
                page = x
                break
            last_pk = x
            if depth == 0:
                p.keys("C-g")
                # up one level: a book's chapter picker -> the Books menu; an entry opened by :Docs <key> -> the root
                up = "Books>" if kind == "book" else "Docs>"
                root = p.wait_picker(15, prompt_has=up)
                tc.assertIsNotNone(root, "%s: ctrl-g in %r does not go up to %r: %s" % (spec, x["prompt"], up, p.evidence(6)))
                p.keys("Escape")
                time.sleep(0.3)
                p.cmd("Docs books" if kind == "book" else ("Docs " + (rest.split(":", 1)[1] if kind == "member" else rest)))
                if kind == "book":
                    pk = p.wait_picker(30, prompt_has="Books>")
                    p.type(rest)
                    p.wait_rows(rest, 15)
                    p.keys("Enter")
                x = p.wait_picker(60, prompt_has=x["prompt"].rstrip("> ").strip()[:20])
                tc.assertIsNotNone(x, "%s: the entry's picker did not reopen after ctrl-g" % spec)
                last_pk = x
            prompts.append(x["prompt"])
            if not x["rows"]:
                tc.fail("%s: empty picker %r" % (spec, x["prompt"]))
            idx, _why = tn.pick_row(x, tn._disk_versions())
            p.select_index(idx)
            old = x["buf"]
            p.keys("Enter")
        if page is None:
            tc.skipTest("%s: no page within 8 levels (%s)" % (spec, prompts))
        if last_pk is None:
            tc.skipTest("%s: opens a page directly; nothing for ctrl-g to return to" % spec)
        p.keys("C-g")
        back = p.wait_picker(20)
        tc.assertIsNotNone(back, "%s: ctrl-g on the page opened no picker: %s" % (spec, p.evidence(6)))
        tc.assertEqual(back["prompt"], last_pk["prompt"], "%s: ctrl-g returns to %r, not %r" % (spec, back["prompt"], last_pk["prompt"]))
    finally:
        p.close()
        shutil.rmtree(tmp, ignore_errors=True)


def _generate():
    en = enumeration()
    made = {}
    for spec, kind, key, label in entry_specs(en):
        name = class_name(spec)
        if name in made:
            name = name + "_" + str(len(made))
        attrs = {"spec": spec, "key": key, "label": label}
        for c in CHECKS:
            f = _make_test(c)
            attrs[f.__name__] = f
        cls = type(name, (EntryBase,), attrs)
        cls.__doc__ = "%s (%s)" % (label, spec)
        globals()[name] = cls
        made[name] = spec
        tname = "Tmux_" + name
        tcls = unittest.skipUnless(shutil.which("tmux") and os.environ.get("DOCS_TMUX_TESTS") == "1",
                                   "set DOCS_TMUX_TESTS=1 for the real-terminal D / ctrl-g tests")(
            type(tname, (unittest.TestCase,), {"spec": spec, "label": label, "test_D_and_ctrl_g": _make_tmux_test()}))
        globals()[tname] = tcls
    return made


GENERATED = _generate()


class TestEntryCoverage(unittest.TestCase):
    """Every entry of :Docs has a generated class; nothing is left out."""

    def test_enumeration_ok(self):
        en = enumeration()
        self.assertNotIn("error", en, en.get("error"))
        self.assertGreater(len(en.get("root", [])), 50, "the root menu enumerated %d rows" % len(en.get("root", [])))
        self.assertGreater(len(en.get("books", [])), 50, "the Books menu enumerated %d books" % len(en.get("books", [])))
        missing = [r for r in en["root"] if not r.get("key")]
        self.assertEqual(missing, [], "root rows without a key column")

    def test_every_provider_is_reachable_and_tested(self):
        if ONLY:
            self.skipTest("DOCS_ROOT_ONLY limits the entries")
        en = enumeration()
        tested = {spec for spec in GENERATED.values()}
        keys_tested = {s.split(":")[-1] for s in tested if not s.startswith("book:")}
        untested = [p["key"] for p in en.get("providers", []) if p.get("key") and p["key"] not in keys_tested]
        self.assertEqual(untested, [], "providers with no generated class (neither a root row, a group member nor hidden)")

    def test_every_book_is_tested(self):
        if ONLY:
            self.skipTest("DOCS_ROOT_ONLY limits the entries")
        en = enumeration()
        books = {b["title"] for b in en.get("books", [])}
        web_missing = [w["title"] for w in en.get("web_books", []) if w["title"] not in books]
        self.assertEqual(web_missing, [], "WEB_BOOKS not in the Books menu")
        tested = {s[5:] for s in GENERATED.values() if s.startswith("book:")}
        self.assertEqual(sorted(books - tested), [], "books without a generated class")

    def test_probe_starts_no_build_or_download(self):
        """A probe of an entry whose rows WOULD build (Ghidra's API reference:
        ghidra_api_build.py; versions not on disk: clones) starts none of
        those processes: they are refused in nvim and recorded, and no
        forbidden process appears in the probe's session."""
        en = enumeration()
        keys = [r["key"] for r in en.get("root", [])]
        spec = "root:ghidra" if "ghidra" in keys else "root:" + keys[1]
        wd = os.path.join(WORK, "_safety")
        shutil.rmtree(wd, ignore_errors=True)
        os.makedirs(wd, exist_ok=True)
        watch = []
        rc, log = nvim_probe(["probe", spec, wd, "--seed", str(SEED)], TIMEOUT, watch)
        self.assertEqual(watch, [], "%s started forbidden processes" % spec)
        with open(os.path.join(wd, "result.json"), encoding="utf-8") as fh:
            rec = json.load(fh)
        whys = [b.get("cmd", "") for b in rec.get("blocked") or []]
        if spec == "root:ghidra":
            self.assertTrue(any("_build.py" in w or "clone" in w for w in whys),
                            "Ghidra's build / download rows were not refused and recorded: %s" % whys[:5])

    def test_hidden_keys_open_with_docs_key(self):
        en = enumeration()
        for h in en.get("hidden", []):
            self.assertIn(class_name("hidden:%s" % h["key"]), GENERATED, "hidden key %s has no class" % h["key"])


def load_tests(loader, standard_tests, pattern):
    # classes in name order (the order the probes were queued in)
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestEntryCoverage))
    for name in sorted(GENERATED):
        suite.addTests(loader.loadTestsFromTestCase(globals()[name]))
    for name in sorted(GENERATED):
        suite.addTests(loader.loadTestsFromTestCase(globals()["Tmux_" + name]))
    return suite


if __name__ == "__main__":
    unittest.main()
