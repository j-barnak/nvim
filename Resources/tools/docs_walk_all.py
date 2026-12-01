#!/usr/bin/env python3
"""Exhaustive walk of the :Docs viewer: every row of every picker of every entry.

    docs_walk_all.py run    [--jobs N] [--entry KEY ...] [--redo KEY ...] [--no-search]
    docs_walk_all.py report                       (rebuild WALK.md from walk/*.json)
    docs_walk_all.py analyse KEY ...              (re-analyse finished walks)
    docs_walk_all.py status

Where Resources/tools/docs_entries_audit.py SAMPLES (first / middle / last /
largest row per level), this selects EVERY row: every menu entry, every
version on disk (versions not on disk are listed, their clone refused), every
section, every page / file / chapter / man page / symbol row. The walking is
done in nvim by Resources/tools/docs_walk_all.lua (loaded by docs_dump.lua,
which owns the headless harness); see its header for the per-page checks.
This script runs it, at most N (default 4) nvim processes at a time, one
entry per process, most-used entries first; and analyses the results:

  per picker   time to show; labels unique, non-empty, meaningful (no bare
               hashes; no bare paths where the page has a title); order
               (versions newest first, numbered rows in numeric order, symbol
               lists sorted); fzf matching: typing a row's own label puts that
               row first, typing its first 3-4 characters puts a row that
               STARTS with them first (`fzf --filter` with the picker's own
               fzf options, on the rows that can match);
  per row      opens without error within the bound (time recorded), landing
               line holds the target (symbol rows), the picker's preview equals
               the page around the landing line;
  per page     filetype, non-empty and not an error message, docs_lint
               categories (MUST_BE_ZERO and the visible ones) on the displayed
               text, raw markup leftovers (docs_entries_audit.analyse_page),
               every link resolved (external links counted separately),
               <leader>fs lists every heading;
  search       title + an identifier + a phrase from the page find the page via
               _grep_cmd, the title via the ranked pipeline (_grep_pipeline,
               capped per scope) and via :DocsFile (fzf rank).

Resumable: progress is in walk/state.json, and each entry's nvim run appends
to <work>/<slug>/records.jsonl, so a killed run continues where it stopped.
Results: walk/<slug>.json per entry, reports/WALK.md for all.
"""
import argparse
import bisect
import collections
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
import docs_lint  # noqa: E402
import docs_entries_audit as dea  # noqa: E402

DUMP = os.path.join(HERE, "docs_dump.lua")
SCRATCH = "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
OUT = os.environ.get("DOCS_WALK_OUT") or os.path.join(SCRATCH, "walk")
REPORT = os.environ.get("DOCS_WALK_REPORT") or os.path.join(SCRATCH, "reports", "WALK.md")
WORK = os.environ.get("DOCS_WALK_WORK") or os.path.expanduser("~/.cache/docs-walk-work")
STATE = os.path.join(OUT, "state.json")

PRIORITY = ["kernel", "qemu", "python", "libafl", "aflpp", "aflpp-repos", "bcc", "libbpf", "bpftrace", "ebpf", "cilium",
             "aya", "ld", "as", "binutils", "gcc", "llvm", "clang", "lld", "cppreference", "rust", "manpages", "books"]
SLOW_MS = 3000
LOCK = threading.Lock()


def slug(s):
    return re.sub(r"[^\w\-.]+", "_", s)[:80]


def load_state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def save_state(st):
    with LOCK:
        tmp = STATE + ".tmp"
        json.dump(st, open(tmp, "w"), indent=1)
        os.replace(tmp, STATE)


def nvim(args, timeout, log):
    with open(log, "a") as lf:
        lf.write("\n=== %s %s\n" % (time.strftime("%F %T"), " ".join(args)))
        lf.flush()
        try:
            p = subprocess.run(["nvim", "--headless", "-l", DUMP] + args, cwd=CONFIG, stdout=lf, stderr=lf, timeout=timeout)
            return p.returncode
        except subprocess.TimeoutExpired:
            return 124


def entries():
    """[(key, name)] for every row of the :Docs root menu, most-used first.
    The key is the row's key column (`kernel`, `manpages`, `books`); the
    walker selects the row by it (`walkall =KEY`)."""
    rd = os.path.join(WORK, "_root")
    rf = os.path.join(rd, "records.jsonl")
    if not os.path.exists(rf) or time.time() - os.path.getmtime(rf) > 6 * 3600:
        shutil.rmtree(rd, ignore_errors=True)
        os.makedirs(rd, exist_ok=True)
        subprocess.run(["nvim", "--headless", "-l", DUMP, "walkall", "@0", rd], cwd=CONFIG, capture_output=True, timeout=600)
    out = []
    for r in records(rd):
        if r.get("t") == "picker":
            for row in json.load(open(r["rows_file"], encoding="utf-8", errors="replace"))["rows"]:
                t = ANSI.sub("", str(row))
                m = re.match(r"^(.*?)\s{2,}(\S+)", t)
                if m:
                    out.append((m.group(2), m.group(1).strip()))
    keys = [k for k, _ in out]
    pri = [k for k in PRIORITY if k in keys]
    rest = [k for k in keys if k not in pri]
    names = dict(out)
    return [(k, names[k]) for k in pri + rest]


def records(work):
    f = os.path.join(work, "records.jsonl")
    out = []
    if os.path.exists(f):
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def walk_done(work):
    f = os.path.join(work, "records.jsonl")
    if not os.path.exists(f):
        return False
    with open(f, "rb") as fh:
        fh.seek(max(0, os.path.getsize(f) - 4000))
        return b'"t":"end"' in fh.read()


# ── fzf matching ─────────────────────────────────────────────────────────────
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def field_spec(spec, fields):
    out = []
    for part in str(spec).split(","):
        m = re.match(r"^(-?\d*)(\.\.)?(-?\d*)$", part.strip())
        if not m:
            return fields
        a, dots, b = m.groups()
        n = len(fields)

        def idx(x, default):
            if x == "":
                return default
            x = int(x)
            return x - 1 if x > 0 else n + x
        if dots:
            lo, hi = idx(a, 0), idx(b, n - 1)
            out += fields[lo:hi + 1]
        else:
            i = idx(a, 0)
            if 0 <= i < n:
                out.append(fields[i])
    return out


def fzf_args(fo):
    args = ["fzf"]
    for k, v in (fo or {}).items():
        if k in ("--header", "--preview", "--preview-window", "--bind", "--prompt", "--multi", "--no-multi", "--info",
                 "--height", "--layout", "--border", "--expect", "--print-query", "--query", "--marker", "--pointer",
                 "--color", "--header-lines", "--cycle", "--keep-right", "--scrollbar", "--wrap"):
            continue
        if v is True:
            args.append(k)
        elif v is False or v is None:
            continue
        else:
            if k == "--delimiter":
                v = v.replace("\\t", "\t")
            args.append("%s=%s" % (k, v))
    return args


def display_texts(rows, fo):
    delim = (fo or {}).get("--delimiter")
    if delim:
        delim = delim.replace("\\t", "\t")
    wn = (fo or {}).get("--with-nth")
    out = []
    for r in rows:
        s = ANSI.sub("", str(r))
        if wn and delim:
            # fzf keeps the delimiter at the end of each field; for matching
            # purposes the joined fields are enough
            s = delim.join(field_spec(wn, s.split(delim)))
        out.append(s)
    return out


class Matcher:
    """Which rows can match a query (--exact: every space-separated term is a
    substring, smart case), then fzf itself ranks those."""

    def __init__(self, rows, fo):
        self.rows = [str(r) for r in rows]
        self.fo = fo or {}
        self.texts = display_texts(self.rows, fo)
        self.lc = [t.lower() for t in self.texts]
        self.big_lc = "\n".join(self.lc)
        self.big = "\n".join(self.texts)
        self.starts = []
        pos = 0
        for t in self.texts:
            self.starts.append(pos)
            pos += len(t) + 1
        self.exact = bool(self.fo.get("--exact"))
        self.args = fzf_args(self.fo)

    def candidates(self, query):
        terms = query.split()
        if not terms:
            return list(range(len(self.rows)))
        if any(t[0] in "'^!" or t.endswith("$") or t == "|" for t in terms) or not self.exact:
            return None  # fzf's own syntax or fuzzy mode: let fzf see everything
        first = max(terms, key=len)
        cs = first != first.lower()
        big = self.big if cs else self.big_lc
        f = first if cs else first.lower()
        found = set()
        i = big.find(f)
        while i >= 0:
            found.add(bisect.bisect_right(self.starts, i) - 1)
            i = big.find(f, i + 1)
        out = []
        for j in sorted(found):
            ok = True
            for t in terms:
                if t == first:
                    continue
                if t != t.lower():
                    if t not in self.texts[j]:
                        ok = False
                        break
                elif t.lower() not in self.lc[j]:
                    ok = False
                    break
            if ok:
                out.append(j)
        return out

    def top(self, query):
        """-> (index of the first row fzf shows, number of matches)"""
        cand = self.candidates(query)
        if cand is not None and len(cand) <= 1:
            return (cand[0] if cand else None), len(cand)
        idxs = cand if cand is not None else list(range(len(self.rows)))
        inp = "\n".join(self.rows[j] for j in idxs) + "\n"
        try:
            p = subprocess.run(self.args + ["--filter", query], input=inp, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return None, -1
        lines = p.stdout.split("\n")
        if not lines or lines[0] == "":
            return None, 0
        first = lines[0]
        n = len([l for l in lines if l])
        for j in idxs:
            if self.rows[j] == first:
                return j, n
        return None, n


HASHY = re.compile(r"^[0-9a-f]{12,}$|(?<![0-9a-f])[0-9a-f]{40,64}(?![0-9a-f])")
PATHY = re.compile(r"^[\w.+@-]*(/[\w.+@,-]+)+/?$|^[\w.+@,-]+\.(md|rst|txt|html?|adoc|xml|yaml|org|texi|pod)$", re.I)
SYMROW = re.compile(r"^\[[^\]]+\]\s+(.+?)\s{2,}")
NUM = re.compile(r"^\s*(?:Chapter\s+|Part\s+|Section\s+)?(\d+(?:\.\d+)*)[.)]?\s+\S", re.I)


def vkey(s):
    s = re.sub(r"\s.*$", "", s.strip())
    parts = re.findall(r"\d+|[a-z]+", s.lower())
    key = []
    for p in parts:
        key.append((1, int(p)) if p.isdigit() else ((-1, p) if p in ("rc", "alpha", "beta", "pre", "dev") else (0, p)))
    return key


def analyse_picker(p, work, pages_by_route):
    """-> list of (class, example) problems for one picker."""
    probs = []
    try:
        d = json.load(open(p["rows_file"], encoding="utf-8", errors="replace"))
    except (OSError, ValueError, KeyError):
        return [("picker: rows not dumped", p.get("key", ""))], 0
    rows, fo = d.get("rows") or [], d.get("fzf_opts") or {}
    if isinstance(fo, list):
        fo = {}
    route = " > ".join(x.split("\t")[0] for x in p["route"])
    texts = display_texts(rows, fo)
    labels = [t.strip() for t in texts]
    # duplicates / empty / hashy
    cnt = collections.Counter(labels)
    dups = [l for l, n in cnt.items() if n > 1]
    if dups:
        probs.append(("label: duplicate", "%s: %d labels shown more than once, e.g. %s" % (route, len(dups), "; ".join(repr(x[:60]) for x in dups[:3]))))
    empt = sum(1 for l in labels if not l)
    if empt:
        probs.append(("label: empty", "%s: %d empty labels" % (route, empt)))
    hashy = [l for l in labels if HASHY.search(l)]
    if hashy:
        probs.append(("label: bare hash", "%s: %d labels, e.g. %r" % (route, len(hashy), hashy[0][:80])))
    pathy = [i for i, l in enumerate(labels) if PATHY.match(l)]
    if pathy:
        # a path where the opened page has a title (its first heading)
        titled = []
        for i in pathy:
            pg = pages_by_route.get(route + " > " + labels[i])
            if pg and pg.get("h1") and pg["h1"].strip("# ").strip() and not PATHY.match(pg["h1"].strip("# ").strip()):
                titled.append((labels[i], pg["h1"]))
        if titled:
            probs.append(("label: path where the page has a title", "%s: %d of %d rows, e.g. %r -> %r" % (route, len(titled), len(rows), titled[0][0][:60], titled[0][1][:60])))
    # order
    if p.get("version"):
        keys = [vkey(l) for l in labels]
        inv = [(labels[i], labels[i + 1]) for i in range(len(keys) - 1) if keys[i] and keys[i + 1] and keys[i] < keys[i + 1]
               and re.match(r"^\D*\d", labels[i]) and re.match(r"^\D*\d", labels[i + 1])]
        if inv:
            probs.append(("order: versions not newest first", "%s: %d inversions, e.g. %r before %r" % (route, len(inv), inv[0][0][:40], inv[0][1][:40])))
    else:
        nums = [(i, tuple(int(x) for x in m.group(1).split("."))) for i, l in enumerate(labels) for m in [NUM.match(l)] if m]
        if len(nums) >= 3:
            inv = [(labels[a[0]], labels[b[0]]) for a, b in zip(nums, nums[1:]) if b[1] < a[1] and len(a[1]) == len(b[1])]
            if inv:
                probs.append(("order: numbered rows out of order", "%s: %d inversions, e.g. %r before %r" % (route, len(inv), inv[0][0][:50], inv[0][1][:50])))
        if "symbol" in (p.get("prompt") or "").lower() and len(labels) > 2:
            names = [re.sub(r"^\[[^\]]*\]\s*", "", l).lower() for l in labels]
            unsorted = sum(1 for a, b in zip(names, names[1:]) if b < a)
            if unsorted > len(names) * 0.01:
                probs.append(("order: symbol list unsorted", "%s: %d of %d adjacent pairs out of order" % (route, unsorted, len(names))))
    # fzf matching, every row
    nmatch = 0
    if rows and not fo.get("--disabled") and p.get("kind") == "exec":
        m = Matcher(rows, fo)
        bad_full, bad_pre, ties = [], [], 0
        pre_seen = {}
        # what a reader types for a row: its label; for a symbol row
        # ("[linux v7.2] ARRAY_END  (c:macro)  driver-api/basics.md") the name
        def typed(lab):
            mm = SYMROW.match(lab)
            # a "title<TAB>path" row: the reader types the title
            return mm.group(1).strip() if mm else lab.split("\t")[0].strip()
        names = [typed(l) for l in labels]
        for i, lab in enumerate(labels):
            q = names[i]
            if not q:
                continue
            nmatch += 1
            top, n = m.top(q)
            if top != i:
                if top is not None and (labels[top] == lab or names[top] == q):
                    ties += 1
                else:
                    bad_full.append((q, labels[top] if top is not None else None, n))
            w0 = q.split()[0]
            pre = w0[:4] if len(w0) >= 3 else None
            if pre and pre not in pre_seen:
                t2, n2 = m.top(pre)
                ok = t2 is not None and names[t2].lower().startswith(pre.lower())
                pre_seen[pre] = ok
                if not ok:
                    bad_pre.append((pre, labels[t2] if t2 is not None else None, q))
        if bad_full:
            probs.append(("match: own label does not put the row first", "%s: %d of %d rows, e.g. typing %r shows %r first (%s matches)" % (
                route, len(bad_full), len(labels), bad_full[0][0][:60], (bad_full[0][1] or "nothing")[:60], bad_full[0][2])))
        if bad_pre:
            probs.append(("match: prefix puts a non-prefix row first", "%s: %d of %d prefixes, e.g. typing %r shows %r first (wanted %r)" % (
                route, len(bad_pre), len(pre_seen), bad_pre[0][0], (bad_pre[0][1] or "nothing")[:60], bad_pre[0][2][:50])))
    if (p.get("ms") or 0) > 1500:
        probs.append(("picker: slow to show", "%s: %d ms (%d rows)" % (route, p["ms"], len(rows))))
    return probs, nmatch


# ── per-entry analysis ───────────────────────────────────────────────────────
MUST = set(docs_lint.MUST_BE_ZERO)


def expected_ft(src, ft):
    if not src:
        return None
    s = src.lower()
    if s.endswith((".md", ".markdown")) and ft != "markdown":
        return "markdown file shown as %r" % ft
    if s.endswith(".rst") and ft == "rst":
        return "RST shown raw (not converted)"
    if "/.webcache/" in s and ft not in ("markdown", "man", "text", "help"):
        return "cached page shown as %r" % ft
    if ft == "":
        return "no filetype"
    return None


def work_dirs(key):
    """The entry's walk directories: <work>/<slug>/b<K> (one per first-level
    row, b0 = the first picker itself), or <work>/<slug> for an unsplit walk."""
    base = os.path.join(WORK, slug(key))
    if os.path.exists(os.path.join(base, "records.jsonl")):
        return [base]
    ds = [d for d in os.listdir(base) if re.match(r"^b\d+$", d)] if os.path.isdir(base) else []
    return [os.path.join(base, d) for d in sorted(ds, key=lambda d: int(d[1:]))]


def analyse(key, name):
    sl = slug(key)
    wds = work_dirs(key)
    res = {"key": key, "name": name, "walk_complete": bool(wds) and all(walk_done(w) for w in wds), "rows": 0, "pages": 0, "page_rows": 0,
           "pickers": 0, "not_on_disk": [], "failures": collections.defaultdict(list), "counts": collections.Counter(),
           "slowest": [], "lint": collections.Counter(), "ft": collections.Counter(), "links": collections.Counter(),
           "search": collections.Counter(), "seconds": None, "matched_labels": 0}
    F = res["failures"]

    def fail(cls, ex):
        res["counts"][cls] += 1
        if len(F[cls]) < 8:
            F[cls].append(ex)

    pages, rows, pickers = {}, [], []
    res["seconds"] = 0
    for wd in wds:
        for r in records(wd):
            t = r.get("t")
            r["_wd"] = wd
            if t == "page":
                pages[(wd, r["pid"])] = r
            elif t == "row" and r.get("outcome"):
                rows.append(r)
            elif t == "picker":
                pickers.append(r)
            elif t == "end":
                res["seconds"] += r.get("seconds") or 0
            elif t == "error":
                fail("walk error", str(r.get("err"))[:200])
    res["rows"], res["pages"], res["pickers"] = len(rows), len(pages), len(pickers)

    # pages: text checks
    for (work, pid), pg in pages.items():
        md = os.path.join(work, "pages", "%s.md" % pid)
        try:
            with open(md, encoding="utf-8", errors="replace") as fh:
                shown = fh.read()
        except OSError:
            shown = ""
        h1 = next((l for l in shown.split("\n")[:15] if l.startswith("# ")), None)
        pg["h1"] = h1
        nm = (pg.get("title") or str(pid))[:60]
        res["ft"][(os.path.splitext(pg.get("src") or "")[1] or "-") + " -> " + (pg.get("ft") or "''")] += 1
        e = expected_ft(pg.get("src"), pg.get("ft") or "")
        if e:
            fail("page: wrong filetype", "%s: %s" % (nm, e))
        apg = {"id": str(pid), "title": pg.get("title"), "ft": pg.get("ft"), "src": pg.get("src"), "conceallevel": pg.get("conceallevel")}
        try:
            d = dea.analyse_page(apg, work)
        except Exception as ex:  # noqa: BLE001
            d = {"formatting": ["%s:0 analyse_page failed: %s" % (nm, ex)]}
        seen_cat, seen_cls = set(), set()
        for ex in d.get("formatting", []):
            m = re.search(r":(\d+) (lint (\w+)|universal: [^:]+|empty/near-empty page|error message instead of content|rst [\w ~!/-]+|pdf text: [^:]+|markup not concealed|overstrike[^:]*|man page concealed)", ex)
            if m:
                cat = m.group(3)
                if cat:
                    cls = ("lint MUST_BE_ZERO: " if cat in MUST else "lint: ") + cat
                else:
                    cls = "page: " + re.sub(r"\s*\(x\d+\)", "", m.group(2))
            else:
                cls = "page: formatting"
            mx = re.search(r"lint (\w+) \(x(\d+)\)", ex)
            if mx and mx.group(1) not in seen_cat:
                seen_cat.add(mx.group(1))
                res["lint"][mx.group(1)] += int(mx.group(2))
            if cls in seen_cls:
                continue  # page classes count pages, not lines
            seen_cls.add(cls)
            if cls == "page: empty/near-empty page" and len(re.sub(r"(?m)^#.*$", "", shown).strip()) >= 40:
                res["counts"]["info: short page (one paragraph)"] += 1
                continue
            fail(cls, ex)
        # links
        L = pg.get("links") or {}
        for c, n in (L.get("classes") or {}).items():
            res["links"][c] += n
        for b in L.get("bad") or []:
            if b.get("result") in ("IMAGE",):
                continue
            fail("link: " + str(b.get("result")), "%s:%s %r -> %s%s" % (nm, b.get("line", 0), b.get("text", ""), b.get("dest", ""),
                                                                          (" (" + b["detail"] + ")") if b.get("detail") else ""))
        # toc
        toc = pg.get("toc") or {}
        tr = toc.get("result")
        if tr in ("ERROR", "NO_MAP", "NONE_WITH_HEADINGS", "JUMP_WRONG", "MISSED_HEADINGS", "CODE_AS_HEADING", "PAGE_LOST"):
            ex = toc.get("missed_ex") or toc.get("fake_ex") or toc.get("jump") or {}
            fail("toc: " + tr.lower().replace("_", " "), "%s:%s %s%s" % (nm, ex.get("line", 0), (ex.get("text") or toc.get("err") or toc.get("notes") or "")[:100],
                                                                     " (missed %s of %s headings)" % (toc.get("missed"), toc.get("headings")) if tr == "MISSED_HEADINGS" else ""))

    # a row's own text, from its picker's dumped rows (key "<picker> | <i>:<label>")
    prows = {}

    def label_row(r):
        pk, _, rest = (r.get("key") or "").rpartition(" | ")
        m = re.match(r"^(\d+):", rest)
        if not m:
            return False
        if (r["_wd"], pk) not in prows:
            f = pfile.get((r["_wd"], pk))
            try:
                prows[(r["_wd"], pk)] = json.load(open(f, encoding="utf-8", errors="replace")).get("rows") or [] if f else []
            except (OSError, ValueError):
                prows[(r["_wd"], pk)] = []
        rs = prows[(r["_wd"], pk)]
        i = int(m.group(1)) - 1
        row = ANSI.sub("", str(rs[i])) if 0 <= i < len(rs) else ""
        kind = (re.search(r"\(([\w:.-]+)\)", row) or [None, ""])[1]
        return bool(re.search(r"label|doc|term|keyword|opcode", kind)) and bool((r.get("landing_text") or "").strip())
    pfile = {(p["_wd"], p.get("key")): p.get("rows_file") for p in pickers}

    pages_by_route = {}
    for r in rows:
        rt = " > ".join(x.split("\t")[0] for x in (r.get("route") or []))
        if (r["_wd"], r.get("pid")) in pages:
            pages_by_route[rt] = pages[(r["_wd"], r["pid"])]
        if r["outcome"] == "page":
            res["page_rows"] += 1
            nm = (r.get("title") or "")[:60]
            res["slowest"].append((r.get("ms") or 0, rt[-140:]))
            if (r.get("ms") or 0) > SLOW_MS:
                fail("row: slow open (> %d ms)" % SLOW_MS, "%s: %d ms" % (rt[-120:], r["ms"]))
            if r.get("landing_bad") and label_row(r):
                res["counts"]["info: label/term row lands on the labelled element"] += 1
            elif r.get("landing_bad"):
                fail("row: landing line lacks the target", "%s:%s target %r, line %r" % (nm, r.get("cursor"), r.get("target"), (r.get("landing_text") or "")[:90]))
            pv = r.get("pv")
            if pv == "LENGTH_DIFFERS" and ((r.get("pv_diff") or {}).get("npreview") or 0) >= 3000:
                res["counts"]["info: preview capped at 3000 lines (same around the landing line)"] += 1
                pv = "SAME"
            if pv in ("DIFFERS", "LENGTH_DIFFERS", "RAW_DIFFERS", "NO_PREVIEW"):
                d = r.get("pv_diff") or {}
                fail("preview: " + pv.lower().replace("_", " "), "%s:%s preview=%r page=%r%s" % (
                    nm, d.get("cursor", d.get("line", 0)), (d.get("preview") or "")[:70], (d.get("page") or "")[:70],
                    (" (%s)" % r.get("pv_err")) if r.get("pv_err") else (" (%s vs %s lines)" % (d.get("npreview"), d.get("npage")) if pv == "LENGTH_DIFFERS" else "")))
            elif pv == "NONE":
                res["counts"]["info: page row without a preview"] += 1
        elif r["outcome"] == "NOT_ON_DISK":
            res["not_on_disk"].append("%s (%s)" % (rt[-100:], r.get("why")))
        elif r["outcome"] == "TIMEOUT" and any("not built yet" in n or "without asking" in n for n in (r.get("notes") or [])):
            res["not_on_disk"].append("%s (declined: not built yet)" % rt[-100:])
        elif r["outcome"] in ("ERROR", "TIMEOUT", "NOTHING", "NO_DEFAULT_ACTION"):
            fail("row: " + r["outcome"].lower(), "%s: %s" % (rt[-120:], (r.get("err") or " | ".join(r.get("notes") or []))[:200]))
        elif r["outcome"] in ("picker", "source explorer") or r["outcome"].startswith("skipped"):
            pass
    res["slowest"] = sorted(res["slowest"], reverse=True)[:8]
    # pickers
    for p in pickers:
        probs, nm = analyse_picker(p, p["_wd"], pages_by_route)
        res["matched_labels"] += nm
        for cls, ex in probs:
            fail(cls, ex)
    # search
    dfiles, srecs = {}, []
    for wd in wds:
        sf = os.path.join(wd, "search.jsonl")
        if not os.path.exists(sf):
            continue
        for line in open(sf, encoding="utf-8", errors="replace"):
            try:
                s = json.loads(line)
            except ValueError:
                continue
            if s.get("t") == "docsfile":
                dfiles[str(s.get("scope"))] = s.get("file")
            else:
                srecs.append(s)
    if srecs:
        matchers = {}
        for s in srecs:
            nm = (s.get("title") or "")[:60]
            if s.get("result") == "NO_FILE":
                res["search"]["no file (rendered on the fly)"] += 1
                continue
            res["search"]["pages"] += 1
            if not s.get("in_universe"):
                fail("search: page not in the search's file set", "%s: %s" % (nm, s.get("src")))
            for q in s.get("q") or []:
                res["search"]["queries"] += 1
                if not q.get("found"):
                    fail("search: _grep_cmd misses the page (%s)" % q.get("kind"), "%s:%s %r (%s hits in page%s)" % (
                        nm, q.get("line") or 0, q.get("q"), q.get("hits"), "; " + q["err"] if q.get("err") else ""))
            pl = s.get("pipeline")
            if pl is not None:
                res["search"]["pipeline checked"] += 1
                if not pl.get("rank"):
                    fail("search: ranked pipeline misses the page (title)", "%s: %r (%s rows)" % (nm, (s.get("q") or [{}])[0].get("q"), pl.get("rows")))
                elif pl["rank"] > 10:
                    fail("search: ranked pipeline buries the page (title rank > 10)", "%s: rank %s of %s" % (nm, pl["rank"], pl.get("rows")))
            de = s.get("docsfile_entry")
            if not de:
                fail("search: :DocsFile does not list the page", "%s: %s" % (nm, s.get("src")))
            else:
                k = str(s.get("scope"))
                if k not in matchers and dfiles.get(k):
                    try:
                        ents = json.load(open(dfiles[k])).get("entries") or []
                    except (OSError, ValueError):
                        ents = []
                    matchers[k] = (Matcher(ents, {"--exact": True, "--tiebreak": "begin,length,index", "--delimiter": "\t", "--with-nth": "1"}), ents)
                if k in matchers:
                    mt, ents = matchers[k]
                    title = re.sub(r"[`*\\]", "", s.get("title") or "").strip()
                    if title:
                        top, n = mt.top(title)
                        if top is None or ents[top] != de:
                            same = top is not None and display_texts([ents[top]], mt.fo)[0].strip() == display_texts([de], mt.fo)[0].strip()
                            if same:
                                res["search"][":DocsFile title tie (same label)"] += 1
                            else:
                                fail("search: :DocsFile title does not put the page first", "%s: typing %r shows %r first (%s matches); its entry %r" % (
                                    nm, title[:50], (display_texts([ents[top]], mt.fo)[0] if top is not None else "nothing")[:60], n, display_texts([de], mt.fo)[0][:60]))
    res["failures"] = dict(F)
    res["counts"] = dict(res["counts"])
    for k in ("lint", "ft", "links", "search"):
        res[k] = dict(res[k])
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, sl + ".json.tmp")
    json.dump(res, open(tmp, "w"), indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(OUT, sl + ".json"))
    return res


# ── owners (ROUND2_PLAN §5) ─────────────────────────────────────────────────
def owner(cls):
    if cls.startswith("search:"):
        return "search (lua/config/docs/search.lua, docs_grep_fmt.py)"
    if cls.startswith(("lint", "page: ")) and cls != "page: wrong filetype":
        return "converter (webextract.py, mdnorm.py, prefilters, rst_convert)"
    if cls.startswith("link: ") and cls[6:] in ("ANCHOR_NOT_FOUND", "TARGET_MISSING", "NOT_FOUND", "EMPTY_TARGET", "NO_LOCAL_COPY", "ANCHOR_UNVERIFIED", "BINARY_TARGET"):
        return "build (docsbuild.py: anchors, cached targets, indexes) / converter link rewriting"
    return "viewer (docs.lua: menus, pickers, preview, gd, TOC)"


# ── report ──────────────────────────────────────────────────────────────────
def md_escape(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def report():
    st = load_state()
    res = []
    for fn in sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []:
        if fn.endswith(".json") and fn != "state.json":
            try:
                res.append(json.load(open(os.path.join(OUT, fn))))
            except ValueError:
                pass
    order = {k: i for i, (k, _) in enumerate(entries())} if os.path.exists(os.path.join(WORK, "roots.json")) else {}
    res.sort(key=lambda r: order.get(r["key"], 9999))
    tot = collections.Counter()
    for r in res:
        for c, n in r["counts"].items():
            if not c.startswith("info:"):
                tot[c] += n
    L = ["# :Docs exhaustive walk", "",
         "Generated by Resources/tools/docs_walk_all.py (walker: Resources/tools/docs_walk_all.lua via docs_dump.lua). "
         "Every row of every picker level is selected; see the docstrings for the checks. Updated %s." % time.strftime("%F %T"), "",
         "Entries analysed: %d of %d; rows walked %d, distinct pages opened %d, page rows %d." % (
             len(res), max(len(st), len(res)), sum(r["rows"] for r in res), sum(r["pages"] for r in res), sum(r["page_rows"] for r in res)), "",
         "## Failures by class (all entries)", "",
         "Counts: page classes (page:, lint, toc:) count pages; link classes count links; row:, preview: and search: classes count rows / pages / queries; picker classes (label:, order:, match:) count pickers.", "",
         "| class | count |", "|---|---|"]
    for c, n in tot.most_common():
        L.append("| %s | %d |" % (md_escape(c), n))
    L += ["", "## Failures by owner", ""]
    byown = collections.defaultdict(collections.Counter)
    for c, n in tot.items():
        byown[owner(c)][c] += n
    for o in sorted(byown, key=lambda o: -sum(byown[o].values())):
        L.append("- **%s** (%d): %s" % (o, sum(byown[o].values()), ", ".join("%s %d" % (md_escape(c), n) for c, n in byown[o].most_common())))
    L += ["", "## Per entry", "", "| entry | state | rows | pages | page rows | failures | slowest open (ms) | time (s) |", "|---|---|---|---|---|---|---|---|"]
    for r in res:
        nf = sum(n for c, n in r["counts"].items() if not c.startswith("info:"))
        L.append("| %s (%s) | %s | %d | %d | %d | %d | %s | %s |" % (
            md_escape(r["key"]), md_escape(r["name"]), st.get(r["key"], {}).get("status", "?") + ("" if r.get("walk_complete") else " (partial)"),
            r["rows"], r["pages"], r["page_rows"], nf, r["slowest"][0][0] if r["slowest"] else "-", int(r["seconds"] or 0)))
    for r in res:
        L += ["", "### %s (%s)" % (r["key"], r["name"]), ""]
        L.append("rows %d, pickers %d, distinct pages %d, page rows %d, labels match-tested %d; links: %s; search: %s" % (
            r["rows"], r["pickers"], r["pages"], r["page_rows"], r.get("matched_labels", 0),
            ", ".join("%s %d" % (k, v) for k, v in sorted(r["links"].items(), key=lambda x: -x[1])) or "-",
            ", ".join("%s %d" % (k, v) for k, v in r["search"].items()) or "not run"))
        if r["lint"]:
            L.append("")
            L.append("lint totals on displayed pages: " + ", ".join("%s%s %d" % (k, " (MUST_BE_ZERO)" if k in MUST else "", v) for k, v in sorted(r["lint"].items(), key=lambda x: -x[1])))
        if r["failures"]:
            L.append("")
            for c in sorted(r["failures"], key=lambda c: -r["counts"].get(c, 0)):
                L.append("- **%s** (%d): %s" % (md_escape(c), r["counts"].get(c, 0), " ; ".join(md_escape(x[:220]) for x in r["failures"][c][:4])))
        if r["slowest"]:
            L.append("")
            L.append("slowest opens: " + "; ".join("%d ms %s" % (ms, md_escape(rt[-80:])) for ms, rt in r["slowest"][:5]))
        if r["not_on_disk"]:
            L.append("")
            L.append("listed only (not on disk; its build or download was refused): %d, e.g. %s" % (len(r["not_on_disk"]), "; ".join(md_escape(x) for x in r["not_on_disk"][:4])))
    pend = [k for k, v in st.items() if v.get("status") not in ("done",)]
    if pend:
        L += ["", "## Still running / pending", "", ", ".join("%s (%s)" % (k, st[k].get("status")) for k in pend)]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    tmp = REPORT + ".tmp"
    open(tmp, "w").write("\n".join(L) + "\n")
    os.replace(tmp, REPORT)


# ── run ─────────────────────────────────────────────────────────────────────
# Jobs, from one priority queue served by N worker threads (N nvim at most):
#   root    walkall --branch 0: the entry's first picker (or its one page)
#   branch  walkall --branch K (resumable) then searchall, for each row K of it
#   analyse the entry's results -> walk/<slug>.json, then WALK.md
import queue  # noqa: E402

Q = queue.PriorityQueue()
SEQ = [0]
PENDING = {}


def put(prio, kind, key, name, branch=None):
    with LOCK:
        SEQ[0] += 1
        Q.put((prio, SEQ[0], kind, key, name, branch))


def walk_branch(key, branch, st, search):
    wd = os.path.join(WORK, slug(key), "b%d" % branch)
    os.makedirs(wd, exist_ok=True)
    log = os.path.join(wd, "nvim.log")
    tries = 0
    while not walk_done(wd) and tries < 4:
        tries += 1
        nvim(["walkall", "=" + key.split("@")[0], wd, "--branch", str(branch)], 48 * 3600, log)
    if search and walk_done(wd) and not os.path.exists(os.path.join(wd, "search.done")):
        nvim(["searchall", key, wd], 24 * 3600, log)
        open(os.path.join(wd, "search.done"), "w").write(time.strftime("%F %T"))
    return wd


def root_rows(wd):
    for r in records(wd):
        if r.get("t") == "picker" and len(r.get("route") or []) == 1:
            return r.get("n") or 0, r.get("kind")
    return 0, None


def worker(st, search):
    while True:
        prio, _seq, kind, key, name, branch = Q.get()
        if kind == "stop":
            Q.task_done()
            return
        try:
            s = st.setdefault(key, {})
            if kind == "root":
                s["status"] = "walking"
                s.setdefault("started", time.strftime("%F %T"))
                save_state(st)
                wd = walk_branch(key, 0, st, search)
                n, pk = root_rows(wd)
                # KEY@TEXT (books@Tame The QEMU): only the first-level rows
                # whose label contains TEXT
                bs = list(range(1, n + 1))
                if "@" in key and n:
                    want_txt = key.split("@", 1)[1].lower()
                    rows0 = []
                    for r in records(wd):
                        if r.get("t") == "picker" and len(r.get("route") or []) == 1:
                            rows0 = json.load(open(r["rows_file"], encoding="utf-8", errors="replace"))["rows"]
                    bs = [i + 1 for i, x in enumerate(rows0) if want_txt in ANSI.sub("", str(x)).lower()]
                if bs and pk == "exec":
                    with LOCK:
                        PENDING[key] = len(bs)
                    s["branches"] = len(bs)
                    save_state(st)
                    for b in bs:
                        put(prio, "branch", key, name, b)
                else:
                    put(prio - 0.5, "analyse", key, name)
            elif kind == "branch":
                walk_branch(key, branch, st, search)
                with LOCK:
                    PENDING[key] -= 1
                    left = PENDING[key]
                s["branches_left"] = left
                save_state(st)
                if left == 0:
                    put(prio - 0.5, "analyse", key, name)
            elif kind == "analyse":
                s["status"] = "analysing"
                save_state(st)
                try:
                    r = analyse(key, name)
                    s["status"] = "done" if r.get("walk_complete") else "walk incomplete"
                except Exception as ex:  # noqa: BLE001
                    import traceback
                    s["status"] = "analyse failed: %s" % ex
                    s["trace"] = traceback.format_exc()[-1500:]
                s["finished"] = time.strftime("%F %T")
                save_state(st)
                with LOCK:
                    report()
                print("done", key, s["status"], flush=True)
        except Exception as ex:  # noqa: BLE001
            print("job failed", kind, key, branch, ex, flush=True)
        finally:
            Q.task_done()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report", "analyse", "status"])
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--entry", action="append", default=[])
    ap.add_argument("--redo", action="append", default=[], help="discard this entry's walk and do it again")
    ap.add_argument("--no-search", action="store_true")
    ap.add_argument("--focus", help="file of entry keys (one per line; books@TEXT for single books)")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    st = load_state()
    if a.cmd == "status":
        for k, v in st.items():
            print("%-40s %s %s" % (k, v.get("status"), ("branches left %s/%s" % (v.get("branches_left"), v.get("branches"))) if v.get("branches") else ""))
        return 0
    if a.cmd == "report":
        report()
        return 0
    ents = entries()
    names = dict(ents)
    if a.cmd == "analyse":
        for k in a.keys:
            analyse(k, names.get(k, k))
        report()
        return 0
    for k in a.redo:
        shutil.rmtree(os.path.join(WORK, slug(k)), ignore_errors=True)
        st.pop(k, None)
    if a.focus:
        a.entry += [k.strip() for k in open(a.focus) if k.strip() and not k.startswith("#")]
    want = a.entry or a.redo or [k for k, _ in ents]
    todo = [k for k in want if st.get(k, {}).get("status") != "done"]
    for k in todo:
        st.setdefault(k, {})["status"] = "pending"
    save_state(st)
    for prio, k in enumerate(todo):
        put(prio, "root", k, names.get(k, k))
    threads = [threading.Thread(target=worker, args=(st, not a.no_search), daemon=True) for _ in range(a.jobs)]
    for t in threads:
        t.start()
    Q.join()
    for _ in threads:
        put(1e9, "stop", "", "")
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
