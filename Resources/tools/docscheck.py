#!/usr/bin/env python3
"""Verify the :Docs library as it is, without fetching anything (:DocsCheck).

    docscheck.py [fast] [NAME ...] [--skip STEP,...] [--only STEP,...]

Steps, in order (each is a line of the report and of the summary):

  integrity  every index row has its page (or is an explicit skip: a recipe
             "-" row, a PDF, a page the last update recorded as SKIPPED);
             every .webcache page belongs to some index or titles.tsv; every
             .anc line points inside its page; no orphan .anc, temporary or
             leftover staging files; recipes.tsv has a row for every set; no
             index lists a URL twice (x86-insns excepted) or has a title cut
             short (unbalanced brackets); every
             built site's index.tsv and symbols.tsv point at real pages and
             lines; every chapter book has its .complete marker.
  lint       docs_lint.py over every frozen set, book and site version: the
             MUST_BE_ZERO categories must be zero.
  audit      docs_grep_audit.lua over every site and frozen set with a symbol
             index (or the named ones).
  tests      the unit/golden suite in Resources/tools/tests, one process per
             module, several at once; `fast` leaves out the whole-set build
             tests and the update pipeline's own suite (FAST_SKIP) and, of the
             tests generated per fixture, keeps only the golden comparison.
  entries    the per-entry audit, Resources/tools/docs_entries_audit.py, when
             it exists. Interface: `docs_entries_audit.py [--fast] [--json
             FILE] [NAME ...]`, exit 0 when every entry passes; the JSON is
             {"problems": ["<where>: <what>", ...], ...}. Without the file the
             step is reported as "not run (hook)".

NAMEs narrow integrity, lint and audit to those sets / site providers (and
are passed to the entry audit). Every problem is printed on stdout as one line
`PROBLEM <step>: <file>[:<line>]: <what>`; then one line
`DOCSCHECK-SUMMARY <json>`. Progress goes to stderr as `DOCSCHECK-STEP ...`.
Reports: <reports>/check-<timestamp>.md (+ .json), latest-check.md/.json
(docsbuild.py's REPORTS; NVIM_DOCS_STATE moves it). Exit status 0 when every
step that ran passed, 1 otherwise. Environment: as docsbuild.py
(NVIM_DOCS_FROZEN, NVIM_DOCS_DATA, NVIM_DOCS_STATE, NVIM_DOCS_RECIPES,
NVIM_DOCS_NVIM, NVIM_DOCS_TESTS).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as B  # noqa: E402

STEPS = ["integrity", "lint", "audit", "tests", "entries", "verify"]
# Test modules that rebuild whole sets from the HTML cache (minutes each), the
# property tests over every fixture (half an hour), and the pipeline's own
# suite: left out by `fast`.
FAST_SKIP = re.compile(r"^test_(update|.*_build|sets_c_lwn|generators_properties)$")
ENTRIES = os.path.join(HERE, "docs_entries_audit.py")


def step_log(msg):
    sys.stderr.write("DOCSCHECK-STEP %s\n" % msg)
    sys.stderr.flush()


class Step(object):
    def __init__(self, name):
        self.name, self.status, self.detail, self.problems = name, "pass", "", []
        self.t0 = time.time()
        self.seconds = 0

    def problem(self, where, what):
        self.problems.append("%s: %s" % (where, what))

    def done(self, detail=None, status=None):
        self.seconds = round(time.time() - self.t0, 1)
        if detail is not None:
            self.detail = detail
        if status:
            self.status = status
        elif self.problems:
            self.status = "fail"
        return self


def rel(p):
    for root in (B.DOCS, B.DATA):
        if p.startswith(root + os.sep):
            return os.path.relpath(p, os.path.dirname(root))
    return p


# ── integrity ───────────────────────────────────────────────────────────────

def frozen_sets():
    out = []
    try:
        names = sorted(os.listdir(B.DOCS))
    except OSError:
        return out
    for d in names:
        if d.startswith(".") or d in ("books", "rust") or not os.path.isdir(os.path.join(B.DOCS, d)):
            continue
        if B.index_files(d):
            out.append(d)
    return out


# Sets whose index lists a URL once per name on purpose: x86-insns has one row
# per mnemonic of a shared page (each row names all of them).
DUP_URLS_OK = {"x86-insns"}


def index_title_truncated(title):
    """An index title cut short: empty, or brackets left open ("[LPE]
    [exploit"); a closing bracket with no opener ('... itertools")') too.
    Quotes are not counted: titles legitimately mix straight and curly ones."""
    t = title.strip()
    if not t:
        return True
    for a, b in ("[]", "()", "{}"):
        depth = 0
        for ch in t:
            if ch == a:
                depth += 1
            elif ch == b:
                depth -= 1
                if depth < 0:
                    return True
        if depth:
            return True
    return False


def check_integrity(names):
    st = Step("integrity")
    recipes = B.load_recipes()
    titles = B.read_titles()
    pdf_keys = set()
    pp = os.path.join(HERE, "pdf_pages.tsv")
    for line in (B.read_text(pp, "") or "").split("\n"):
        if line and not line.startswith("#"):
            pdf_keys.add(B.sha(line.split("\t")[0]))
    cited = set()
    sets = frozen_sets()
    want = set(names)
    nrows = npages = 0
    for d in sets:
        rows = recipes.get(d, [])
        bi = B.load_buildinfo(os.path.join(B.DOCS, d, ".buildinfo.json"))
        for fn in B.index_files(d):
            path = os.path.join(B.DOCS, d, fn)
            for no, line in enumerate((B.read_text(path, "") or "").split("\n"), 1):
                cols = line.split("\t")
                if len(cols) < 2 or not re.match(r"https?://", cols[-1]):
                    continue
                url = cols[-1]
                k1, k2 = B.sha(url), B.sha(url.split("#", 1)[0])
                cited.update((k1, k2))
                if want and d not in want:
                    continue
                nrows += 1
                if os.path.exists(os.path.join(B.WEBCACHE, k1 + ".txt")) or \
                        os.path.exists(os.path.join(B.WEBCACHE, k2 + ".txt")):
                    continue
                if k1 in bi["skipped"]:
                    continue
                _r, why = B.plan_row(rows, url) if rows else (None, "")
                if why and why.startswith("SKIPPED"):
                    continue
                st.problem("%s:%d" % (rel(path), no), "no page for %s" % url)
        if (not want or d in want) and not rows:
            st.problem(rel(os.path.join(B.DOCS, d)), "recipes.tsv has no row for this set")
    # a crawl= set's pages that no index row names are found only through
    # titles.tsv: each one reached from the set's cached pages needs its row
    for d in sets:
        if want and d not in want:
            continue
        rows = recipes.get(d, [])
        if not any("crawl=" in (r.get("copts") or "") for r in rows):
            continue
        tpath = rel(os.path.join(B.WEBCACHE, "titles.tsv"))
        missing = [u for u in B.crawl_reach(d, rows) if titles.get(B.sha(u), ("",))[0] != d]
        for u in missing[:20]:
            st.problem(tpath, "%s: crawled page %s (%s.txt) has no titles.tsv row" % (d, u, B.sha(u)))
        if len(missing) > 20:
            st.problem(tpath, "%s: ... %d more crawled pages without a titles.tsv row "
                       "(docsbuild.py titles %s)" % (d, len(missing) - 20, d))
    # index rows: one row per URL, and no title cut short (an unclosed
    # "[LPE] [exploit" left by a parser that stopped at a nested bracket)
    for d in sets:
        if want and d not in want:
            continue
        for fn in B.index_files(d):
            path = os.path.join(B.DOCS, d, fn)
            first = {}
            for no, line in enumerate((B.read_text(path, "") or "").split("\n"), 1):
                cols = line.split("\t")
                if len(cols) < 2 or not re.match(r"https?://", cols[-1]):
                    continue
                url, title = cols[-1], cols[-2]
                if d not in DUP_URLS_OK:
                    if url in first:
                        st.problem("%s:%d" % (rel(path), no), "duplicate URL (also row %d): %s "
                                   "(index_dedupe.py keeps one row and names the other sections)"
                                   % (first[url], url))
                    else:
                        first[url] = no
                if index_title_truncated(title):
                    st.problem("%s:%d" % (rel(path), no), "title looks cut short: %r" % title)
    # symbol names cut in the middle of a template or parameter list
    for d in sets:
        if want and d not in want:
            continue
        symp = os.path.join(B.DOCS, d, "symbols.tsv")
        nbad = 0
        for no, line in enumerate((B.read_text(symp, "") or "").split("\n"), 1):
            f = line.split("\t")
            # (a heading row is the heading's prose: "Step 1) ..." is no cut name)
            if len(f) >= 2 and f[1] != "heading" and B.symbol_name_unbalanced(f[0]):
                nbad += 1
                if nbad <= 20:
                    st.problem("%s:%d" % (rel(symp), no), "unbalanced <>/()/[] in symbol name %r" % f[0])
        if nbad > 20:
            st.problem(rel(symp), "... %d more symbol names with unbalanced brackets" % (nbad - 20))
    cited |= set(titles)
    cited |= pdf_keys
    # every page, its anchors, stray files
    try:
        files = os.listdir(B.WEBCACHE)
    except OSError:
        files = []
    pages = {f[:-4] for f in files if f.endswith(".txt")}
    for f in sorted(files):
        p = os.path.join(B.WEBCACHE, f)
        if re.search(r"\.tmp", f):
            st.problem(rel(p), "stray temporary file")
            continue
        if f.endswith(".anc"):
            k = f[:-4]
            if k not in pages:
                st.problem(rel(p), "anchors without a page")
                continue
            if want and k not in _keys_of(want):
                continue
            n = _line_count(os.path.join(B.WEBCACHE, k + ".txt"))
            for no, line in enumerate((B.read_text(p, "") or "").split("\n"), 1):
                i, _, ln = line.rpartition("\t")
                if not i:
                    continue
                try:
                    v = int(ln)
                except ValueError:
                    st.problem("%s:%d" % (rel(p), no), "not a line number: %r" % ln)
                    continue
                if v < 1 or v > n:
                    st.problem("%s:%d" % (rel(p), no), "anchor %s -> line %d, the page has %d" % (i, v, n))
        elif f.endswith(".txt"):
            npages += 1
            if f[:-4] not in cited:
                st.problem(rel(p), "page belongs to no index and no titles.tsv row")
    if True:
        for k, (prov, _t) in titles.items():
            if k not in pages:
                st.problem(rel(os.path.join(B.WEBCACHE, "titles.tsv")), "row %s (%s) has no page" % (k, prov))
    # built sites
    for name, ver, _base, _arch in B.sites_on_disk():
        if want and name not in want:
            continue
        site = os.path.join(B.DATA, name, ver.replace("/", "~"), "site")
        lines_of = {}

        page_cache = {}

        def page_lines(r):
            if r not in page_cache:
                page_cache[r] = (B.read_text(os.path.join(site, r), "") or "").split("\n")
                if len(page_cache) > 64:
                    page_cache.pop(next(iter(page_cache)))
            return page_cache[r]

        def nlines(r):
            if r not in lines_of:
                lines_of[r] = _line_count(os.path.join(site, r)) if os.path.exists(os.path.join(site, r)) else -1
            return lines_of[r]
        idx = os.path.join(site, "index.tsv")
        titled = {}
        for no, line in enumerate((B.read_text(idx, "") or "").split("\n"), 1):
            f = line.split("\t")
            if len(f) == 3 and nlines(f[2]) < 0:
                st.problem("%s:%d" % (rel(idx), no), "no page %s" % f[2])
            if len(f) == 3:
                # a title two pages of one section share cannot be told apart
                # in the picker or found by name (regression: 3,950 kernel rows
                # once all read "The Linux Kernel")
                k = (f[0], f[1])
                if k in titled:
                    st.problem("%s:%d" % (rel(idx), no), "title %r also on line %d of section %r" % (
                        f[1], titled[k], f[0]))
                else:
                    titled[k] = no
        sym = os.path.join(site, "symbols.tsv")
        bad = 0
        for no, line in enumerate((B.read_text(sym, "") or "").split("\n"), 1):
            f = line.split("\t")
            if len(f) == 4:
                n = nlines(f[2])
                if n < 0 or not f[3].isdigit() or int(f[3]) > max(n, 1):
                    bad += 1
                    if bad <= 20:
                        st.problem("%s:%d" % (rel(sym), no), "%s -> %s:%s out of range" % (f[0], f[2], f[3]))
                elif B.symbol_name_unbalanced(f[0]):
                    bad += 1
                    if bad <= 20:
                        st.problem("%s:%d" % (rel(sym), no), "unbalanced <>/()/[] in symbol name %r" % f[0])
                elif int(f[3]) > 1:
                    # the line a row points at must show the name (or be a
                    # heading: a label, an alias landing on another heading)
                    text = page_lines(f[2])[int(f[3]) - 1] if int(f[3]) <= len(page_lines(f[2])) else ""
                    if not B.symbol_line_ok(text, f[0], f[1]):
                        bad += 1
                        if bad <= 20:
                            st.problem("%s:%d" % (rel(sym), no), "%s (%s) -> %s:%s, a line without the name: %r" % (
                                f[0], f[1], f[2], f[3], text[:80]))
        if bad > 20:
            st.problem(rel(sym), "... %d more rows out of range or on a line without their name" % (bad - 20))
        for r, p in B.tree_files(site, (".anc",)).items():
            md = p[:-4] + ".md"
            if not os.path.exists(md):
                st.problem(rel(p), "anchors without a page")
                continue
            n = nlines(r[:-4] + ".md")
            for no, line in enumerate((B.read_text(p, "") or "").split("\n"), 1):
                i, _, ln = line.rpartition("\t")
                if i and ln.isdigit() and not 1 <= int(ln) <= n:
                    st.problem("%s:%d" % (rel(p), no), "anchor %s -> line %s, the page has %d" % (i, ln, n))

    # header API trees (<provider>/<version>/api, source_api_build.py): a
    # row's line must show its name (they are declarations, not aliases)
    import glob as _g2
    for sym in sorted(_g2.glob(os.path.join(B.DATA, "*", "*", "api", "symbols.tsv"))):
        prov = sym[len(B.DATA) + 1:].split(os.sep)[0]
        if want and prov not in want:
            continue
        top = os.path.dirname(sym)
        cache, bad = {}, 0
        for no, line in enumerate((B.read_text(sym, "") or "").split("\n"), 1):
            f = line.split("\t")
            if len(f) != 4 or not f[3].isdigit():
                continue
            if f[2] not in cache:
                if len(cache) > 256:
                    cache.clear()
                cache[f[2]] = (B.read_text(os.path.join(top, f[2]), "") or "").split("\n")
            ls = cache[f[2]]
            n = int(f[3])
            text = ls[n - 1] if 1 <= n <= len(ls) else ""
            if B._short(f[0]).lower() not in B._plain(text):
                bad += 1
                if bad <= 20:
                    st.problem("%s:%d" % (rel(sym), no), "%s (%s) -> %s:%s, a line without the name: %r" % (
                        f[0], f[1], f[2], f[3], text[:80]))
        if bad > 20:
            st.problem(rel(sym), "... %d more API rows on a line without their name" % (bad - 20))
    # rendered man pages (docsbuild.py update man)
    if not want or "man" in want:
        midx = os.path.join(B.MANDIR, "index.tsv")
        hashes, man_alias = {}, set()
        import hashlib as _h
        for no, line in enumerate((B.read_text(midx, "") or "").split("\n"), 1):
            f = line.split("\t")
            if len(f) < 5:
                continue
            path = os.path.join(B.MANDIR, f[4])
            if not os.path.exists(path):
                st.problem("%s:%d" % (rel(midx), no), "no rendered page %s" % f[4])
                continue
            if len(f) >= 6 and f[5] == "alias":
                man_alias.add((f[2], f[4]))
                continue
            h = _h.sha256((B.read_text(path, "") or "").encode()).hexdigest()
            if h in hashes and hashes[h] != f[4]:
                st.problem("%s:%d" % (rel(midx), no), "%s has the same text as %s (should be an alias)" % (
                    f[4], hashes[h]))
            hashes.setdefault(h, f[4])
        msym = os.path.join(B.MANDIR, "symbols.tsv")
        nbad = 0
        lines_of = {}
        for no, line in enumerate((B.read_text(msym, "") or "").split("\n"), 1):
            f = line.split("\t")
            if len(f) != 4:
                continue
            if f[2] not in lines_of:
                lines_of[f[2]] = (B.read_text(os.path.join(B.MANDIR, f[2]), None) or "").split("\n") \
                    if os.path.exists(os.path.join(B.MANDIR, f[2])) else None
            ls = lines_of[f[2]]
            ok = ls is not None and f[3].isdigit() and 1 <= int(f[3]) <= len(ls) and \
                B._short(f[0]).lstrip("-").lower() in ls[int(f[3]) - 1].lower()
            # a page's own file name lands on its first line (the page itself)
            if not ok and f[3] == "1" and os.path.basename(f[2]).startswith(f[0] + "."):
                ok = True
            if not ok and (f[0], f[2]) not in man_alias:
                nbad += 1
                if nbad <= 20:
                    st.problem("%s:%d" % (rel(msym), no), "%s (%s) -> %s:%s does not show the name" % tuple(f))
        if nbad > 20:
            st.problem(rel(msym), "... %d more man symbol rows that do not show their name" % (nbad - 20))
    # staging left behind in the library (an interrupted or foreign build's
    # site.new / api.new): the viewer may search or list it
    if not want:
        for root, dirs, _fns in os.walk(B.DATA):
            depth = root[len(B.DATA):].count(os.sep)
            for d in list(dirs):
                if d.endswith(".new") or re.search(r"\.tmp(-promote)?\d*$", d):
                    p = os.path.join(root, d)
                    if time.time() - os.path.getmtime(p) > 6 * 3600:
                        st.problem(rel(p), "leftover staging directory (an interrupted build): remove it")
                    dirs.remove(d)
            if depth >= 3:
                dirs[:] = []
    # version lists: each must say how it is fetched (tags.cmd, what
    # docsbuild's refresh_tags reruns) and have been checked recently
    if not want or "tags" in want:
        import glob as _g
        for tf in sorted(_g.glob(os.path.join(B.DATA, "*", "tags.txt"))):
            if not os.path.exists(tf[:-4] + ".cmd"):
                st.problem(rel(tf), "no tags.cmd beside it: the update cannot refresh this version list "
                           "(open the provider's version picker once, or write the command)")
            age = (time.time() - os.path.getmtime(tf)) / 86400
            if age > 14:
                st.problem(rel(tf), "version list not refreshed for %d days (:DocsUpdate git)" % age)
    # books
    if not want or "books" in want:
        for mod in sorted(os.listdir(os.path.join(B.DOCS, "books"))) if os.path.isdir(os.path.join(B.DOCS, "books")) else []:
            mdir = os.path.join(B.DOCS, "books", mod)
            if not os.path.isdir(mdir):
                continue
            for slug in sorted(os.listdir(mdir)):
                b = os.path.join(mdir, slug)
                if os.path.isdir(b) and not os.path.exists(os.path.join(b, ".complete")):
                    st.problem(rel(b), "book without its .complete marker")
    return st.done("%d index rows, %d pages, %d problems" % (nrows, npages, len(st.problems)))


_key_cache = {}


def _keys_of(names):
    k = tuple(sorted(names))
    if k not in _key_cache:
        s = set()
        for d in names:
            for _t, u in B.set_urls(d) if os.path.isdir(os.path.join(B.DOCS, d)) else []:
                s.add(B.sha(u))
                s.add(B.sha(u.split("#", 1)[0]))
        _key_cache[k] = s
    return _key_cache[k]


def _line_count(path):
    t = B.read_text(path, "") or ""
    return t.count("\n") + (0 if t.endswith("\n") or not t else 1)


# ── lint ────────────────────────────────────────────────────────────────────

def check_lint(names):
    st = Step("lint")
    fd, js = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    env = dict(os.environ, NVIM_DOCS_FROZEN=B.DOCS, NVIM_DOCS_DATA=B.DATA)
    p = subprocess.run([sys.executable, os.path.join(HERE, "docs_lint.py"), "--json", js],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        with open(js, encoding="utf-8") as fh:
            rep = json.load(fh)
    except (OSError, ValueError):
        os.remove(js)
        st.problem("docs_lint.py", "did not run: " + p.stderr[-300:])
        return st.done("docs_lint.py failed")
    os.remove(js)
    must = rep.get("must_be_zero", [])
    want = set(names)
    nsets = 0
    failing_sets = []
    for name, s in sorted(rep.get("sets", {}).items()):
        base = name.split(" ", 1)[-1].split("/")[0] if name.startswith("site ") else name.split("/")[-1]
        if want and base not in want and name not in want:
            continue
        nsets += 1
        bad = {k: s["counts"].get(k, 0) for k in must if s["counts"].get(k)}
        if bad:
            failing_sets.append((name, bad))
    # name every file and line of a MUST_BE_ZERO hit
    if failing_sets:
        import docs_lint as L
        sets, _missing, plain = L.discover()
        sets.update(L.discover_sites())
        for name, bad in failing_sets:
            shown = 0
            for path in sets.get(name, []):
                _p, _sz, counts, _esc, where = L.lint_file((path, path in plain))
                for k in must:
                    if counts.get(k):
                        lines = where.get(k, [])
                        st.problem("%s:%s" % (rel(path), lines[0] if lines else 1),
                                   "%s (MUST_BE_ZERO) x%d%s, set %s" % (
                                       k, counts[k], (" at lines " + ",".join(map(str, lines))) if lines else "", name))
                        shown += 1
            if not shown:
                st.problem(name, "MUST_BE_ZERO: " + ", ".join("%s=%d" % kv for kv in sorted(bad.items())))
    tot = rep.get("total", {})
    return st.done("%d sets/sites linted, %d files, score %s; %d with MUST_BE_ZERO categories" % (
        nsets, tot.get("files", 0), tot.get("score", "?"), len(st.problems)))


# ── search audit ────────────────────────────────────────────────────────────

def check_audit(names):
    st = Step("audit")
    env = dict(os.environ, NVIM_DOCS_FROZEN=B.DOCS, NVIM_DOCS_DATA=B.DATA)
    try:
        p = subprocess.run([B.NVIM, "--headless", "-l", os.path.join(HERE, "docs_grep_audit.lua")] + list(names),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                           cwd=B.CONFIG, timeout=7200)
    except (OSError, subprocess.TimeoutExpired) as e:
        st.problem("docs_grep_audit.lua", str(e))
        return st.done("did not run")
    out = p.stdout
    targets = 0
    cur = "docs_grep_audit.lua"
    for line in out.split("\n"):
        m = re.match(r"^(\S+) \(frozen\): (\d+) symbols, (\d+) not found by search, (\d+) whose", line) or \
            re.match(r"^(\S+ \S+): (\d+) symbols, (\d+) not found, (\d+) found but not", line)
        if m:
            targets += 1
            cur = m.group(1)
            if int(m.group(3)) or int(m.group(4)):
                st.problem(cur, "%s of %s symbols not found, %s not in their page" % (
                    m.group(3), m.group(2), m.group(4)))
            continue
        m = re.match(r"^\s+(NOT FOUND|NOT IN PAGE|WRONG PAGE|BAD LINE)\s+(.*)$", line)
        if m:
            st.problem(cur, "%s %s" % (m.group(1), m.group(2).strip()))
            continue
        m = re.match(r"^MISS\s+(.*)$", line)
        # The fixed regression queries are about the real library (python,
        # linux, "char *" anywhere); a test library cannot answer them.
        if m and not os.environ.get("NVIM_DOCS_FROZEN"):
            st.problem("fixed query", m.group(1).strip())
        m = re.match(r"\s*index lines that are blank or out of range: (\d+)", line)
        if m and int(m.group(1)):
            st.problem(cur, "%s index lines blank or out of range" % m.group(1))
    if not re.search(r"^(PASS|FAIL)", out, re.M):
        st.problem("docs_grep_audit.lua", "did not finish: " + out.strip()[-400:].replace("\n", " | "))
    return st.done("%d symbol indexes audited, %d problems" % (targets, len(st.problems)))


# ── tests ───────────────────────────────────────────────────────────────────

_RUNNER = r"""
import re, sys, unittest
tests, fast, module = sys.argv[1], sys.argv[2] == "1", sys.argv[3]
# fast: of the per-fixture generated tests only the golden one (the golden is
# the specification; words/chrome/selector/universal re-check the same page)
gen = re.compile(r"\.test_(universal|words|chrome|selector|anchors)_")
loader = unittest.TestLoader()
suite = loader.discover(tests, pattern=module, top_level_dir=tests)
def keep(s):
    out = unittest.TestSuite()
    for t in s:
        if isinstance(t, unittest.TestSuite):
            out.addTest(keep(t))
        elif not (fast and gen.search(t.id())):
            out.addTest(t)
    return out
suite = keep(suite)
r = unittest.TextTestRunner(verbosity=0, stream=sys.stderr).run(suite)
print("RESULT %d %d %d %d" % (r.testsRun, len(r.failures), len(r.errors), len(r.skipped)))
for t, tb in r.failures + r.errors:
    last = [l for l in tb.strip().split("\n") if l.strip()][-1][:300]
    print("FAILED %s: %s" % (t.id(), last))
"""


def check_tests(fast):
    """Every test module in its own process, several at once."""
    import concurrent.futures as cf
    st = Step("tests")
    mods = sorted(f for f in os.listdir(B.TESTS) if f.startswith("test_") and f.endswith(".py"))
    if fast:
        mods = [m for m in mods if not FAST_SKIP.match(m[:-3])]
    tot = [0, 0, 0, 0]

    def one(mod):
        try:
            rc, out, err = B.run_child([sys.executable, "-c", _RUNNER, B.TESTS, "1" if fast else "0", mod],
                                       4 * 3600, cwd=B.TESTS)
        except Exception as e:
            return mod, None, str(e)
        return mod, out, err
    # at most 3 modules at once (and a quarter of the cores): each spawns
    # converter pipelines and rg runs of its own, and a check must not starve
    # the builds that may be running beside it (NVIM_DOCS_CHECK_JOBS overrides)
    jobs = int(os.environ.get("NVIM_DOCS_CHECK_JOBS") or min(3, max(1, (os.cpu_count() or 4) // 4)))
    with cf.ThreadPoolExecutor(max_workers=jobs) as ex:
        for mod, out, err in ex.map(one, mods):
            m = re.search(r"RESULT (\d+) (\d+) (\d+) (\d+)", out or "")
            if not m:
                st.problem("tests/%s" % mod, "the module did not run: " + (err or "")[-300:].replace("\n", " | "))
                continue
            for i, v in enumerate(m.groups()):
                tot[i] += int(v)
            for line in out.split("\n"):
                if line.startswith("FAILED "):
                    tid, _, why = line[7:].partition(": ")
                    st.problem("tests/%s" % mod, "%s: %s" % (tid, why))
    return st.done("%d tests in %d modules%s: %d failures, %d errors, %d skipped" % (
        tot[0], len(mods), " (fast subset: no whole-set builds, golden tests only)" if fast else "",
        tot[1], tot[2], tot[3]))


# ── per-entry audit ─────────────────────────────────────────────────────────

def check_entries(names, fast):
    st = Step("entries")
    if not os.path.exists(ENTRIES):
        return st.done("not run: %s does not exist yet (hook ready: see the docstring)"
                       % os.path.basename(ENTRIES), status="n/a")
    fd, js = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    cmd = [sys.executable, ENTRIES, "--json", js] + (["--fast"] if fast else []) + list(names)
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           timeout=4 * 3600, cwd=B.CONFIG)
    except subprocess.TimeoutExpired:
        st.problem("docs_entries_audit.py", "timed out")
        return st.done("timed out")
    data = {}
    try:
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        pass
    os.remove(js)
    probs = data.get("problems") if isinstance(data, dict) else None
    if probs is None:
        probs = [l for l in p.stdout.split("\n") if l.strip() and p.returncode != 0][-50:]
    for pr in probs:
        if isinstance(pr, dict):
            pr = "%s: %s" % (pr.get("where") or pr.get("entry") or "?", pr.get("what") or pr.get("problem") or pr)
        where, _, what = str(pr).partition(": ")
        st.problem(where or "entry", what or str(pr))
    if p.returncode != 0 and not st.problems:
        st.problem("docs_entries_audit.py", "exit %d: %s" % (p.returncode, p.stderr[-300:].replace("\n", " | ")))
    n = data.get("entries") if isinstance(data, dict) else None
    return st.done("%s entries, %d problems" % (len(n) if isinstance(n, list) else "?", len(st.problems)))


# ── report ──────────────────────────────────────────────────────────────────

def write_report(steps, fast, names, t0):
    stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    ok = all(s.status in ("pass", "n/a", "skipped") for s in steps)
    lines = ["# :DocsCheck report %s%s%s" % (stamp, " (fast)" if fast else "",
                                            (" — " + " ".join(names)) if names else ""),
             "", "**%s** in %.0f s." % ("PASS" if ok else "FAIL", time.time() - t0), "",
             "| step | result | detail | s |", "|---|---|---|---|"]
    for s in steps:
        lines.append("| %s | %s | %s | %s |" % (s.name, s.status, s.detail.replace("|", "/"), s.seconds))
    for s in steps:
        if s.problems:
            lines += ["", "## %s: %d problems" % (s.name, len(s.problems)), ""]
            lines += ["- %s" % p for p in s.problems[:300]]
            if len(s.problems) > 300:
                lines.append("- ... %d more (all of them in the .json)" % (len(s.problems) - 300))
    text = "\n".join(lines) + "\n"
    os.makedirs(B.REPORTS, exist_ok=True)
    base = os.path.join(B.REPORTS, "check-" + stamp)
    data = dict(time=time.time(), ok=ok, fast=fast, names=names,
                steps=[dict(name=s.name, status=s.status, detail=s.detail, problems=len(s.problems),
                            seconds=s.seconds) for s in steps],
                problems={s.name: s.problems for s in steps if s.problems})
    B.write_atomic(base + ".md", text)
    B.write_atomic(base + ".json", json.dumps(data, indent=1, ensure_ascii=False))
    B.write_atomic(os.path.join(B.REPORTS, "latest-check.md"), text)
    B.write_atomic(os.path.join(B.REPORTS, "latest-check.json"), json.dumps(data, indent=1, ensure_ascii=False))
    return ok, base + ".md", data


def run_guarded(name, fn):
    """A step whose module is missing or crashes is a clear problem line of
    that step, never a crash of the whole check."""
    try:
        s = fn()
        if not isinstance(s, Step):
            raise TypeError("the step returned %r, not a Step" % type(s).__name__)
        return s
    except Exception as e:
        import traceback
        st = Step(name)
        where = traceback.extract_tb(e.__traceback__)[-1] if e.__traceback__ else None
        st.problem("%s.py" % ("docs_verify_all" if name == "verify" else name),
                   "the step could not run: %s: %s%s" % (
                       type(e).__name__, e, (" (%s:%d)" % (os.path.basename(where.filename), where.lineno))
                       if where else ""))
        return st.done("did not run")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("names", nargs="*", help="`fast`, then set / site names")
    ap.add_argument("--skip", default="", help="comma list of steps to leave out (%s)" % ",".join(STEPS))
    ap.add_argument("--only", default="", help="comma list of the only steps to run")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    names = list(a.names)
    fast = a.fast
    if names and names[0] == "fast":
        fast, names = True, names[1:]
    skip = {s for s in a.skip.split(",") if s}
    only = {s for s in a.only.split(",") if s}
    bad = (skip | only) - set(STEPS)
    if bad:
        ap.error("unknown step(s): %s" % ", ".join(sorted(bad)))
    t0 = time.time()
    steps = []
    for name in STEPS:
        if name in skip or (only and name not in only):
            continue
        step_log(name)
        if name == "integrity":
            s = check_integrity(names)
        elif name == "lint":
            s = check_lint(names)
        elif name == "audit":
            s = check_audit(names)
        elif name == "tests":
            s = check_tests(fast)
        elif name == "verify":
            # the generated invariant checks (docs_verify_all.py): per-entry
            # File/Grep/Symbol/Menus/Src/UI columns, CHECKLIST.md. Part of the
            # fast tier too (it is passed `fast`).
            s = run_guarded(name, lambda: __import__("docs_verify_all").docscheck_step(Step, names, fast))
        else:
            s = check_entries(names, fast)
        step_log("%s: %s (%s)" % (name, s.status, s.detail))
        for p in s.problems:
            sys.stdout.write("PROBLEM %s: %s\n" % (name, p))
        sys.stdout.flush()
        steps.append(s)
    ok, path, data = write_report(steps, fast, names, t0)
    sys.stdout.write("DOCSCHECK-SUMMARY " + json.dumps(dict(ok=ok, report=path, fast=fast,
                                                            steps=data["steps"])) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
