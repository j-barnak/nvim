#!/usr/bin/env python3
"""Build, update and verify every HTML-sourced doc set of :Docs from one place.

Until this file existed the recipe for a set (which element holds the article,
which webextract opts repair that site's markup) lived in commit messages and
in webextract.py's docstring, and a rebuild meant retyping a three-stage shell
pipeline per page. Now the recipe is a row of recipes.tsv and the pipeline is
convert() below; :DocsUpdate, the per-site *_build.sh scripts and a manual
rebuild all end up here, so a page can only ever be produced one way:

    fetch (cached) -> webextract.py content -> pandoc -> webextract.py clean
                   -> mdnorm.normalise

Commands
--------
  set NAME ...     (re)build a frozen set under Resources/docs/NAME in place.
                   The page list is the set's own *.tsv (last column = URL).
                   Each page is written to Resources/docs/.webcache/
                   <sha256(url)>.txt, with its anchors beside it as <sha>.anc.
                   With a "crawl=<url-prefix>" recipe option, pages the set
                   links to under that prefix are built too.
  site NAME VERSION BASE [--archive URL]
                   a whole built Sphinx site for one version, as a tree of
                   markdown files under ~/.local/share/nvim/docs/NAME/VERSION/
                   site/ (<docname>.md, <docname>.anc, index.tsv
                   section<TAB>title<TAB>path, symbols.tsv name<TAB>kind<TAB>
                   path<TAB>line, source.txt). Without --out it is built in
                   site.new beside the live tree, verified and promoted like an
                   update; with --out it is written straight there (old
                   behaviour, used by scripts that do their own staging).
  symbols [NAME ...]   write symbols.tsv for frozen sets.
  page URL         convert one URL to stdout (for testing).
  update [NAME ...] [--dry-run] [--force] [--rollback] [--sites-plan FILE]
                   the verified update (:DocsUpdate). See below. A NAME is a
                   set, a site provider (all its versions), PROVIDER/VERSION
                   (one site version), a book slug, or a group: sets, sites,
                   books, scripts, git, man (every installed man page,
                   rendered to <DATA>/man for the search).

Recipe driver opts
------------------
recipes.tsv's content-opts column holds webextract opts plus these, which
this driver consumes (split_opts) and never passes on:
  crawl=<prefix>    also build the pages the set links to under <prefix>
                    (their titles go to .webcache/titles.tsv)
  slice[=shallow]   an index row naming page#id holds that section only
  fold              #fragment rows of one page are folded into ONE row and
                    ONE cached copy of the page; the viewer opens it at the
                    anchor (always the case with a sphinx opt)
  reject=<check>    refuse a response that is not the article (lwn: paywall)
  fetch=<url>       fetch this address instead (a Wayback copy)
  fetchsuffix=<s>   fetch <url><s> (GitBook serves <url>.md)
  gitfile=<repo>@<ref>:<path>   read the page with git (a blobless shallow
                    checkout) instead of over HTTP: sourceware's gitweb
                    refuses scripts, its git does not (glibc NEWS)
  texi2html=<repo>@<ref>:<manual.texinfo>   the pages are that Texinfo
                    manual's node files at <ref>, rendered with makeinfo
                    --html (texi_html.py); a row's URL names the node file.
                    For a release whose own HTML is not published any more
                    (gdb-python-17.1)
  rustdoclocal=<crate>@<version>   the pages are that crate's rustdoc built
                    on this machine (rustdoc_local.py), keyed by their docs.rs
                    URLs: docs.rs builds libafl_nyx for macOS, which compiles
                    every item out
  localhtml=<dir>   the pages are local files: a row's URL path names a file
                    under <dir> (~ expanded; <dir> is the site root). rust-std
                    reads the 1.100.1 toolchain's rust-docs component, the
                    same rustdoc output doc.rust-lang.org serves, offline
                    (38,989 std::arch pages are not fetched one by one)
  symbols=<source>  the set's symbols.tsv: inventory | rustdoc | titles |
                    pages:<rules> (page_symbols.py) | module:<name> (the
                    set's own indexer, Resources/tools/<name>.py, whose
                    rows(index, text, anc) returns (name, kind, url, line)
                    rows; it gets the staged pages during an update)
  upstream=<url>    the page that lists the set's pages (removal checks)
  titlesub          a page title is its first heading plus the heading under it
  pre=<script> / post=<script>   filters around the extract / clean pass

The verified update
-------------------
For every target -- a frozen `set`, a `script` set (cppreference), a `site`
version (every one on disk, plus the version window :DocsUpdate passes in
--sites-plan), a chapter `book` with a builder (BOOK_BUILDERS), and every git
clone (`git`) -- update:

  1. builds into STAGING, never into the live library: a frozen set into
     <stage>/set/NAME/{.webcache,NAME}/ (only pages whose output changes are
     staged; the rest are the live files), a script set into
     <stage>/script/NAME (the script's --dest, pre-seeded with the live pages
     so its own incremental logic works), a site into <ver>/site.new, a book
     into <stage>/book/SLUG/. HTML is fetched through fetch_ex with
     conditional requests (an unchanged page costs a 304); a page is
     re-converted only when its HTML changed, when the converter files or the
     recipe row changed since it was built (recorded per target in
     .buildinfo.json: the sha256 of webextract.py, mdnorm.py, every prefilter
     the recipe uses, pandoc's version, the recipe row), or with --force;
  2. verifies the staged result. GATES (a target is promoted only if all pass):
       conversion  failed pages <= max(2, 1% of pages); SKIPPED pages (PDF,
                   browser-only, paywall) are not failures; a failed page keeps
                   its live copy;
       content     per page, words >= 70% of the live copy unless the
                   upstream article itself shrank as much (article word counts
                   are recorded at build time; the previous HTML is kept as
                   <cache>.prev); a page that shrank is NOT promoted (keeps its
                   live copy) and counts against the same failure budget as a
                   failed page; total words >= 90% of the live set's (pages
                   removed upstream excluded);
       lint        docs_lint.py's MUST_BE_ZERO categories are zero on every
                   staged page, and no category grows on the pages that have
                   both copies by more than max(2, 5%);
       symbols     symbols.tsv is regenerated; it may not lose more than 2%
                   of its rows, rows of removed pages excepted;
       anchors     #fragment links inside the target resolve (.anc ids or a
                   heading slug), no more broken ones than the live copy has;
       audit       docs_grep_audit.lua on the staged copy (NVIM_DOCS_FROZEN /
                   NVIM_DOCS_DATA point it at an overlay of the staged files);
                   0 problems, or no more than the live copy has;
       tests       the unittest cases of the target's fixtures (fixture json
                   "set" or a "<set>__case" file name, the Set_<name> classes,
                   TEST_MODULES), cached per tool/fixture hash.
     A gate that cannot compare (no live copy: a new site version) judges
     anchors and audit by absolute counts only as information.
  3. promotes: staged files are renamed over the live ones one by one, pages
     first, then index files, symbols.tsv, titles.tsv, .buildinfo.json last.
     Every replaced or deleted file is first copied to
     <backups>/<run>/files/... and logged in <backups>/<run>/manifest.jsonl;
     `update --rollback [NAME ...]` restores the newest promotion of each
     target (or of the newest run). A promotion interrupted half way is
     rolled back automatically by the next run.
  4. reports: one stdout line `DOCSBUILD-SUMMARY <json list of targets>`, and
     <reports>/<run>.md + latest.md (+ .json). Progress for :DocsUpdate is
     printed on stderr as `DOCSBUILD-PROGRESS <json>`.
  Removal: a page that answers 404/410 is removed (its row, its page and
  anchors, its titles/symbols rows and its cached HTML) only when the
  upstream index no longer lists it: the recipe's `upstream=<url>` opt or the
  recipe row's URL prefix, fetched successfully, linking other pages of the
  set but not this one (a crawled page: no page of the set links it any
  more; a site page: objects.inv no longer lists it). A network error never
  removes anything; with no network at all every target is
  "kept-old: offline".
  Statuses: updated / unchanged / kept-old: <gate>[, <gate>] /
  skipped: <reason>. With --dry-run nothing is promoted ("dry_run": true;
  status "updated" means "would update"). Exit status 0 iff every target is
  updated, unchanged or skipped; 1 otherwise (kept-old, offline, an unknown
  name); 3 when another update holds the lock.

Environment (each takes effect only when set):
  NVIM_DOCS_FROZEN     the frozen library (default: Resources/docs beside
                       tools/), with .webcache/ and .webcache/titles.tsv
  NVIM_DOCS_DATA       built sites and git clones (~/.local/share/nvim/docs)
  NVIM_DOCS_HTMLCACHE  the fetched-HTML cache (~/.cache/nvim/docs-html); the
                       book source clones live in its repos/
  NVIM_DOCS_STATE      one directory for reports (docs-reports/), backups
                       (docs-backup/), staging (docs-stage/), the lock and
                       the tests cache. Unset: reports in
                       ~/.local/state/nvim/docs-reports, backups in
                       ~/.cache/nvim/docs-backup, staging in
                       ~/.cache/nvim/docs-stage
  NVIM_DOCS_RECIPES    recipes.tsv (default: beside this file)
  NVIM_DOCS_SRC        the :Src clones (default: <DATA>/../src)
  NVIM_DOCS_NVIM       nvim binary for the search audit (default: nvim)
  NVIM_DOCS_TESTS      the unittest directory of the tests gate (default:
                       tests/ beside this file)

Nothing here commits.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import argparse
import collections
import concurrent.futures as cf
import datetime
import errno
import fcntl
import fnmatch
import hashlib
import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib


def _env_path(var, default):
    v = os.environ.get(var)
    return os.path.abspath(os.path.expanduser(v)) if v else default


HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.dirname(os.path.dirname(HERE))
DOCS = _env_path("NVIM_DOCS_FROZEN", os.path.normpath(os.path.join(HERE, "..", "docs")))
WEBCACHE = os.path.join(DOCS, ".webcache")
DATA = _env_path("NVIM_DOCS_DATA", os.path.expanduser("~/.local/share/nvim/docs"))
HTMLCACHE = _env_path("NVIM_DOCS_HTMLCACHE", os.path.expanduser("~/.cache/nvim/docs-html"))
RECIPES = _env_path("NVIM_DOCS_RECIPES", os.path.join(HERE, "recipes.tsv"))
_STATE = _env_path("NVIM_DOCS_STATE", "")
REPORTS = os.path.join(_STATE, "docs-reports") if _STATE else \
    os.path.expanduser("~/.local/state/nvim/docs-reports")
BACKUPS = os.path.join(_STATE, "docs-backup") if _STATE else \
    os.path.expanduser("~/.cache/nvim/docs-backup")
STAGE = os.path.join(_STATE, "docs-stage") if _STATE else \
    os.path.expanduser("~/.cache/nvim/docs-stage")
LOCKFILE = os.path.join(_STATE or os.path.expanduser("~/.local/state/nvim"), "docs-update.lock")
TESTCACHE = os.path.join(_STATE or os.path.expanduser("~/.cache/nvim"), "docs-tests-cache.json")
SRCROOT = _env_path("NVIM_DOCS_SRC", os.path.join(os.path.dirname(DATA), "src"))
REPOS = os.path.join(HTMLCACHE, "repos")
NVIM = os.environ.get("NVIM_DOCS_NVIM") or "nvim"
TESTS = _env_path("NVIM_DOCS_TESTS", os.path.join(HERE, "tests"))
WEBEXTRACT = os.path.join(HERE, "webextract.py")
# A generic client name on purpose: no address, nothing about the machine.
UA = "Mozilla/5.0 (X11; Linux x86_64) docs-mirror/1.0"
KEEP_BACKUPS = 12

# Where a Sphinx theme keeps the article, most specific first. The first one
# that matches a page wins, so a site needs a recipe only when none of these
# is right.
SPHINX_SELECTORS = [
    "div[itemprop=articleBody]",      # sphinx_rtd_theme
    "article.bd-article",             # pydata
    "article[role=main]",             # furo
    "div.body[role=main]",            # alabaster, classic, python-docs-theme
    "div.body",
    "div.document",
    "main",
]

# Bump when convert()/the page assembly here changes what a page looks like
# (the converter files themselves are hashed; this covers code in this file).
CONVERT_VERSION = 2       # 2: opens_with_heading ignores fenced code
SITE_VERSION = 3          # 3: symbols beyond objects.inv; 2: titles from the article h1, made unique; same, for build_site's link rewriting / index rows

sys.path.insert(0, HERE)
try:
    import mdnorm
except Exception:  # not written yet, or broken: a build must still work
    mdnorm = None

_print_lock = threading.Lock()


def log(msg):
    with _print_lock:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()


def progress(**kw):
    """One machine-readable progress line for :DocsUpdate."""
    log("DOCSBUILD-PROGRESS " + json.dumps(kw, ensure_ascii=False))


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def write_atomic(path, data, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp%d.%d" % (os.getpid(), threading.get_ident() % 100000)
    if "b" in mode:
        with open(tmp, mode) as fh:
            fh.write(data)
    else:
        with open(tmp, mode, encoding="utf-8", newline="\n") as fh:
            fh.write(data)
    os.replace(tmp, path)


def read_text(path, default=None):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return default


def read_bytes(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


# ── fetching ────────────────────────────────────────────────────────────────

_host_locks = {}
_host_last = {}
_host_guard = threading.Lock()


# A host that answered 429/503 is slowed down for the rest of the run.
_host_slow = {}
MAX_HOST_DELAY = 30.0
MAX_RETRY_WAIT = 300.0
THROTTLE_TRIES = 6


def _throttle(url, delay):
    """At most one request per `delay` seconds per host, however many worker
    threads there are: a crawl of 4,000 pages must not look like an attack."""
    host = urllib.parse.urlsplit(url).netloc
    with _host_guard:
        lock = _host_locks.setdefault(host, threading.Lock())
    with lock:
        delay = max(delay, _host_slow.get(host, 0))
        wait = _host_last.get(host, 0) + delay - time.time()
        if wait > 0:
            time.sleep(wait)
        _host_last[host] = time.time()


def _retry_after(e, attempt):
    """Seconds to wait after a 429/503: the server's Retry-After (seconds or
    an HTTP date), else an exponential backoff from 15 s; capped."""
    v = (e.headers.get("Retry-After") if getattr(e, "headers", None) else None) or ""
    wait = None
    if v.strip().isdigit():
        wait = float(v.strip())
    elif v:
        try:
            import email.utils
            wait = email.utils.parsedate_to_datetime(v).timestamp() - time.time()
        except (TypeError, ValueError):
            wait = None
    if wait is None or wait < 0:
        wait = 15.0 * (2 ** attempt)
    return min(wait, MAX_RETRY_WAIT)


def _slow_host(url):
    """A 429/503: double this host's delay (from 2 s, capped)."""
    host = urllib.parse.urlsplit(url).netloc
    with _host_guard:
        cur = _host_slow.get(host, 0)
        new = min(MAX_HOST_DELAY, max(2.0, cur * 2))
        _host_slow[host] = new
    if new > cur:
        log("  ! %s asks us to slow down: now %.0f s between requests" % (host, new))


def _host_ok(url):
    """A success from a slowed-down host: ease off again (10% per answer),
    so a rate limit that has passed does not keep a long crawl crawling."""
    host = urllib.parse.urlsplit(url).netloc
    with _host_guard:
        cur = _host_slow.get(host)
        if cur:
            cur *= 0.9
            if cur < 0.5:
                del _host_slow[host]
            else:
                _host_slow[host] = cur


class HTTPStatus(Exception):
    """A non-200 answer whose body the caller asked to see (reject= checks)."""

    def __init__(self, code, body):
        Exception.__init__(self, "HTTP %d" % code)
        self.code, self.body = code, body


class Fetched(object):
    """What fetch_ex learned about a URL.
    status: 200, 304, "cached" (no request made), "fresh" (checked recently),
            an HTTP error code, "error" (gave up), "offline".
    data:   the body to use (the cached copy when the request failed), or None.
    ebody:  the body of an error answer (a paywall's 403).
    network: True when the failure was the network, not the server."""
    __slots__ = ("data", "changed", "status", "error", "network", "ebody")

    def __init__(self, data=None, changed=False, status=None, error=None,
                 network=False, ebody=None):
        self.data, self.changed, self.status = data, changed, status
        self.error, self.network, self.ebody = error, network, ebody

    @property
    def ok(self):
        return self.status in (200, 304, "cached", "fresh")


# Per-run fetch state of an update: a memo so a URL is asked once per run (a
# page sliced into 20 rows, a toc walk then the page itself), counters for
# the report, and offline detection.
_RUN = {"memo": None, "offline": False, "neterr": 0, "fresh": 0,
        "counts": collections.Counter()}
_run_lock = threading.Lock()


def _count(key):
    with _run_lock:
        _RUN["counts"][key] += 1


def _note_ok():
    with _run_lock:
        _RUN["neterr"] = 0


def _note_neterr():
    with _run_lock:
        _RUN["neterr"] += 1
        if _RUN["memo"] is not None and _RUN["neterr"] >= 8:
            if not _RUN["offline"]:
                log("  ! 8 network failures in a row: treating the network as down")
            _RUN["offline"] = True


def _is_dns(e):
    r = getattr(e, "reason", e)
    return isinstance(r, socket.gaierror) or "Name or service not known" in str(e) \
        or "Temporary failure in name resolution" in str(e)


def _git_file(spec):
    """The bytes of one file of a git repository, through a blobless
    shallow checkout kept in <htmlcache>/repos/ (spec: <repo>@<ref>:<path>).
    For a file whose web front refuses scripts (sourceware's gitweb) while
    git itself answers."""
    repo, _, rest = spec.rpartition("@")
    ref, _, path = rest.partition(":")
    d = os.path.join(REPOS, "gitfile-" + sha(repo)[:12])
    if not os.path.isdir(os.path.join(d, ".git")):
        os.makedirs(REPOS, exist_ok=True)
        rc, _o, err = _git(["clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1",
                            "--branch", ref, repo, d], timeout=600)
        if rc != 0:
            raise RuntimeError("git clone %s: %s" % (repo, err[-200:]))
    else:
        rc, _o, err = _git(["-C", d, "fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", ref],
                           timeout=600)
        if rc != 0:
            raise RuntimeError("git fetch %s: %s" % (repo, err[-200:]))
        _git(["-C", d, "update-ref", "refs/remotes/origin/" + ref, "FETCH_HEAD"])
    p = subprocess.run(["git", "-C", d, "show", "FETCH_HEAD:" + path if os.path.exists(
        os.path.join(d, ".git", "FETCH_HEAD")) else "HEAD:" + path],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    if p.returncode != 0:
        raise RuntimeError("git show %s: %s" % (path, p.stderr.decode("utf-8", "replace")[-200:]))
    return p.stdout


def _fetch_git(url, refresh, memo_done):
    """fetch_ex for a git+<repo>@<ref>:<path> address (and a texi+ one: a
    node file of a Texinfo manual at a tag, rendered by texi_html.py)."""
    if url.startswith("file+"):
        # localhtml=: read in place, never copied into the HTML cache
        data = read_bytes(url[5:])
        # (no memo entry: a memo hit reads the HTML cache, which has no copy)
        _count("cached" if data is not None else "error")
        if data is None:
            return Fetched(None, False, "error", "no such file: " + url[5:], False)
        return Fetched(data, False, "cached")
    key = sha(url)
    body = os.path.join(HTMLCACHE, key[:2], key)
    have = os.path.exists(body)
    if have and not refresh:
        return Fetched(read_bytes(body), False, "cached")
    if _RUN["offline"]:
        return memo_done(Fetched(read_bytes(body) if have else None, False, "offline",
                                 "network unreachable", True))
    try:
        if url.startswith("texi+"):
            # a Texinfo manual at a tag, rendered with makeinfo (texi2html=)
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import texi_html
            data = texi_html.page(url[5:])
        elif url.startswith("rdoc+"):
            # a crate's rustdoc built here (rustdoclocal=): docs.rs compiled its
            # items out (libafl_nyx is built for macOS there)
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import rustdoc_local
            data = rustdoc_local.page(url[5:])
        else:
            data = _git_file(url[4:])
    except Exception as e:
        net = _offline_err(str(e))
        if net:
            _note_neterr()
        return memo_done(Fetched(read_bytes(body) if have else None, False, "error", str(e), net))
    _note_ok()
    old = read_bytes(body) if have else None
    if old != data:
        if old is not None:
            try:
                os.replace(body, body + ".prev")
            except OSError:
                pass
        write_atomic(body, data, "wb")
        return memo_done(Fetched(data, True, 200))
    return memo_done(Fetched(data, False, 304))


def fetch_ex(url, refresh=False, delay=0.25, tries=4, fresh=None):
    """The body of `url` (fragment ignored), from the HTML cache when it is
    there and `refresh` is off. With `refresh`, a conditional request (ETag /
    Last-Modified); a 200 whose body equals the cached one is not a change;
    the previous body is kept as <cache>.prev so a gate can compare."""
    url = url.split("#", 1)[0]
    memo = _RUN["memo"]
    key = sha(url)
    body = os.path.join(HTMLCACHE, key[:2], key)
    meta = body + ".json"
    if memo is not None and url in memo:
        m = memo[url]
        data = read_bytes(body) if m.data is not None or m.ok else None
        return Fetched(data, m.changed, m.status, m.error, m.network, m.ebody)

    def done(f):
        if memo is not None:
            memo[url] = Fetched(b"" if f.data is not None else None, f.changed,
                                f.status, f.error, f.network, f.ebody)
        _count(str(f.status))
        return f
    if url.startswith(("git+", "texi+", "rdoc+", "file+")):
        return _fetch_git(url, refresh, done)

    have = os.path.exists(body)
    if have and not refresh:
        _count("cached")
        return Fetched(read_bytes(body), False, "cached")
    m = {}
    if have and os.path.exists(meta):
        try:
            with open(meta, encoding="utf-8") as fh:
                m = json.load(fh)
        except Exception:
            m = {}
    fresh = _RUN["fresh"] if fresh is None else fresh
    if have and fresh and time.time() - m.get("checked", 0) < fresh:
        return done(Fetched(read_bytes(body), False, "fresh"))
    if _RUN["offline"]:
        return done(Fetched(read_bytes(body) if have else None, False, "offline",
                            "network unreachable", True))
    headers = {"User-Agent": UA, "Accept-Encoding": "gzip"}
    if have:
        if m.get("etag"):
            headers["If-None-Match"] = m["etag"]
        if m.get("last_modified"):
            headers["If-Modified-Since"] = m["last_modified"]
    last, status, network, ebody = None, None, False, None
    throttled = 0
    attempt = 0
    while attempt < tries or (status in (429, 503) and throttled < THROTTLE_TRIES):
        attempt += 1
        _throttle(url, delay)
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = zlib.decompress(data, 16 + zlib.MAX_WBITS)
                old = read_bytes(body) if have else None
                changed = old != data
                if changed:
                    if old is not None:
                        try:
                            os.replace(body, body + ".prev")
                        except OSError:
                            pass
                    write_atomic(body, data, "wb")
                m.update({"url": url, "etag": r.headers.get("ETag"),
                          "last_modified": r.headers.get("Last-Modified"),
                          "content_type": r.headers.get("Content-Type"),
                          "final_url": r.geturl(), "checked": time.time()})
                write_atomic(meta, json.dumps(m))
                _note_ok()
                _host_ok(url)
                return done(Fetched(data, changed, 200))
        except urllib.error.HTTPError as e:
            if e.code == 304 and have:
                m["checked"] = time.time()
                try:
                    write_atomic(meta, json.dumps(m))
                except OSError:
                    pass
                _note_ok()
                _host_ok(url)
                return done(Fetched(read_bytes(body), False, 304))
            _note_ok()             # the server answered: the network is up
            last, status, network = e, e.code, False
            try:
                ebody = e.read()
            except Exception:
                ebody = b""
            if e.code in (401, 402, 403, 404, 410, 451):
                break
            if e.code in (429, 503):
                # Too many requests / overloaded: wait as long as the server
                # says (minutes, capped), slow this host down for the rest of
                # the run, and only then give up.
                throttled += 1
                if throttled >= THROTTLE_TRIES:
                    break
                _slow_host(url)
                time.sleep(_retry_after(e, throttled - 1))
                continue
            time.sleep(min(2 ** (attempt - 1), 8))
        except Exception as e:  # timeouts, resets, DNS
            last, network = e, True
            if _is_dns(e) or _RUN["offline"]:
                break
            time.sleep(min(2 ** (attempt - 1), 8))
    if status in (429, 503):
        # A refusal that outlasted every retry is the network's fault as far
        # as the build is concerned: the page keeps its copy, nothing is
        # deleted, the target is reported as kept-old: offline.
        network = True
    elif network:
        _note_neterr()
    return done(Fetched(read_bytes(body) if have else None, False,
                        status if status is not None else "error", str(last),
                        network, ebody))


def fetch(url, refresh=False, delay=0.25, binary=False, tries=4,
          keep_stale=True):
    """The body of `url` (fragment ignored), from the HTML cache when it is
    there. Returns (bytes, changed) or raises. `changed` is False when the
    cached copy was used or the server answered 304 (or the same bytes)."""
    f = fetch_ex(url, refresh=refresh, delay=delay, tries=tries)
    if f.ok:
        return f.data, f.changed
    if not keep_stale and f.status in (401, 402, 403, 451):
        # The caller decides what a refusal means from its body; a stale
        # cached copy must not stand in for it.
        raise HTTPStatus(f.status, f.ebody or b"")
    if f.data is not None:
        log("  ! %s: %s (keeping cached copy)" % (url, f.error))
        return f.data, False
    raise RuntimeError("fetch failed: %s: %s" % (url.split("#", 1)[0], f.error))


def decode(data):
    """HTML bytes to text: the charset the page declares, else UTF-8."""
    head = data[:4096].decode("ascii", "replace")
    m = re.search(r'charset=["\']?([-\w]+)', head, re.I)
    for enc in ([m.group(1)] if m else []) + ["utf-8", "latin-1"]:
        try:
            return data.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", "replace")


# ── conversion ──────────────────────────────────────────────────────────────

class ConvertError(Exception):
    pass


def _run(cmd, text):
    p = subprocess.run(cmd, input=text.encode("utf-8"), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise ConvertError("%s exited %d: %s" % (
            os.path.basename(cmd[1] if cmd[0] == sys.executable else cmd[0]),
            p.returncode, p.stderr.decode("utf-8", "replace")[-400:]))
    return p.stdout.decode("utf-8")


_TAG_RE = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)
_WORD_RE = re.compile(r"\w+", re.U)


def html_words(html):
    """Words of an HTML fragment's text."""
    import html as _h
    return len(_WORD_RE.findall(_h.unescape(_TAG_RE.sub(" ", html))))


def md_words(md):
    """Words a reader sees in a markdown page (link destinations left out)."""
    md = re.sub(r"\]\([^)\s]*(?:\s+\"[^\"]*\")?\)", "]", md)
    md = re.sub(r"https?://\S+", " ", md)
    return len(_WORD_RE.findall(md))


def _prefilter(html, copts, page_url):
    """The pre= scripts and NAME_prefilter.py passes a content opts string
    names, in order (as convert() runs them)."""
    mine, _rest = split_opts(copts)
    for script in mine.get("pre", []):
        html = _filter(script, html)
    for o in [x for x in copts.split(",") if x]:
        name, _, value = o.partition("=")
        if re.fullmatch(r"[a-z][a-z0-9_]*", name) and os.path.exists(
                os.path.join(HERE, name + "_prefilter.py")):
            html = _run([sys.executable, os.path.join(HERE, name + "_prefilter.py"),
                         page_url, value], html)
    return html


def convert(html, mode, selector, page_url, copts, clopts, anc_path=None, info=None):
    """One page of HTML to the markdown the viewer shows. `selector` may be a
    list, tried in order (first whose extract is not empty). `info`, a dict,
    receives "article_words": the words of the extracted article."""
    selectors = selector if isinstance(selector, (list, tuple)) else [selector]
    if mode != "content" and selectors == SPHINX_SELECTORS:
        selectors = [""]  # the theme list means nothing to mediawiki mode
    # Filters around the extract. Besides an explicit pre=<script> /
    # post=<script>, an opt NAME (or NAME=value) with a file NAME_prefilter.py
    # beside this one runs that file first: a generator's repair pass can live
    # in its own module (rustdoc_prefilter.py for the `rustdoc` opt, like
    # cppref_prefilter.py) and a recipe or a test fixture just names the opt.
    # A prefilter reads HTML on stdin, gets the page URL and the opt's value as
    # arguments, and writes HTML.
    html = _prefilter(html, copts, page_url)
    _mine, copts = split_opts(copts)
    post, clopts = split_opts(clopts)
    body, err = None, None
    for sel in selectors:
        try:
            body = _run([sys.executable, WEBEXTRACT, mode, sel, page_url, copts],
                        html)
            if body.strip():
                break
        except ConvertError as e:
            err = e
            body = None
    if not body or not body.strip():
        raise ConvertError("no content matched %r (%s)" % (selectors, err))
    if info is not None:
        info["article_words"] = html_words(body)
    md = _run(["pandoc", "-f", "html", "-t", "gfm-raw_html", "--wrap=none",
               "--preserve-tabs"], body)
    cl = clopts
    tmp = None
    if anc_path:
        fd, tmp = tempfile.mkstemp(suffix=".anc")
        os.close(fd)
        cl = (cl + "," if cl else "") + "anc=" + tmp
    try:
        md = _run([sys.executable, WEBEXTRACT, "clean", "", "", cl], md)
        anchors = []
        if tmp:
            with open(tmp, encoding="utf-8") as fh:
                anchors = [l.rstrip("\n").split("\t") for l in fh if "\t" in l]
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    for script in post.get("post", []):
        before = md
        md = _filter(script, md)
        if anchors and md != before:
            anchors = _remap_anchors(before, md, anchors)
    if mdnorm is not None:
        before = md
        md, _ = mdnorm.normalise(md)
        if anchors and md != before:
            anchors = _remap_anchors(before, md, anchors)
    md = md.rstrip("\n") + "\n"
    return md, anchors


def article_words(html, mode, selector, page_url, copts):
    """Words of the article element alone (prefilters + webextract content)."""
    selectors = selector if isinstance(selector, (list, tuple)) else [selector]
    if mode != "content" and selectors == SPHINX_SELECTORS:
        selectors = [""]
    try:
        html = _prefilter(html, copts, page_url)
        _m, rest = split_opts(copts)
        for sel in selectors:
            try:
                body = _run([sys.executable, WEBEXTRACT, mode, sel, page_url, rest], html)
            except ConvertError:
                continue
            if body.strip():
                return html_words(body)
    except Exception:
        return None
    return None


def _remap_anchors(before, after, anchors):
    """mdnorm may drop or add lines (an empty paragraph, a fence). Anchors were
    numbered against `before`; carry each to the same text in `after`."""
    import difflib
    a, b = before.split("\n"), after.split("\n")
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    mapping = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        for k in range(i2 - i1):
            mapping[i1 + k + 1] = min(j1 + k, max(j2 - 1, j1)) + 1
    out = []
    for i, n in anchors:
        out.append([i, str(mapping.get(int(n), min(int(n), len(b))))])
    return out


def opens_with_heading(md):
    """True when the page has an h1 anywhere, or its first block is a
    heading of any level (a manual page whose title is an h3, like glibc's):
    then it already says what it is and the index title is not prepended.
    Lines inside fenced code (a shell `# comment`) are not headings."""
    first = None
    fence = None
    for line in md.split("\n"):
        m = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not line.strip()[len(m.group(1)):].strip():
                fence = None
            continue
        if m:
            fence = m.group(1)
            if first is None:
                first = False
            continue
        if re.match(r"#\s", line):
            return True
        if first is None and line.strip():
            first = bool(re.match(r"#{1,6}\s", line))
    return bool(first)


def clamp_anchors(anchors, md):
    """An anchor on an element the page ends with but that renders to no
    line (rustdoc's empty "implementors-list" after "## Implementors") is
    recorded one past the last line: it lands on the last line instead."""
    if not anchors:
        return anchors
    last = max(1, md.rstrip("\n").count("\n") + 1)
    return [(i, min(int(n), last)) for i, n in anchors]


def anc_text(anchors):
    return "".join("%s\t%s\n" % (i, n) for i, n in anchors)


def write_page(path, md, anchors, anc_path):
    write_atomic(path, md)
    if anc_path:
        if anchors:
            write_atomic(anc_path, anc_text(anchors))
        elif os.path.exists(anc_path):
            os.remove(anc_path)


# ── recipes ─────────────────────────────────────────────────────────────────

def load_recipes():
    """recipes.tsv -> {name: [row, ...]}. Columns: name, kind, mode, selector,
    content opts, clean opts, source. '#' starts a comment line; '-' is an
    empty field. A set whose chapters come from several sites has one row per
    site; `source` begins with the URL prefix that row applies to (anything
    after the first space is a note) and the longest matching prefix wins."""
    out = {}
    if not os.path.exists(RECIPES):
        return out
    with open(RECIPES, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            f = [("" if x == "-" else x) for x in line.split("\t")]
            f += [""] * (7 - len(f))
            src = f[6].split(" ", 1)[0]
            out.setdefault(f[0], []).append(dict(
                name=f[0], kind=f[1], mode=f[2] or "content", selector=f[3],
                copts=f[4], clopts=f[5], source=f[6],
                prefix=src if re.match(r"https?://", src) else ""))
    return out


def recipe_for(rows, url):
    """The row that builds `url`: longest URL-prefix match, else the row with
    no usable prefix, else (a one-row set) that row."""
    best, best_len = None, -1
    for r in rows:
        if r["kind"] != "set":
            continue
        pre = r["prefix"]
        if not pre:
            continue
        # a prefix with "*" is a pattern over the whole URL: a variant page
        # "https://docs.rs/*?variant=systemmode" (its literal characters
        # count as its length, so it beats the plain https://docs.rs/ row)
        hit = fnmatch.fnmatchcase(url, pre if pre.endswith("*") else pre + "*") if "*" in pre \
            else url.startswith(pre)
        if hit:
            n = len(pre.replace("*", ""))
            if n > best_len:
                best, best_len = r, n
    if best is None:
        sets = [r for r in rows if r["kind"] == "set"]
        loose = [r for r in sets if not r["prefix"]]
        if loose:
            best = loose[0]
        elif len(sets) == 1:
            best = sets[0]
    return best


def index_files(name, root=None):
    d = os.path.join(root or DOCS, name)
    try:
        return sorted(f for f in os.listdir(d) if f.endswith(".tsv") and f != "symbols.tsv")
    except OSError:
        return []


def set_urls(name, root=None):
    """Every (title, url) a set's *.tsv files name, in file order, URLs unique."""
    d = os.path.join(root or DOCS, name)
    rows, seen = [], set()
    for fn in index_files(name, root):
        with open(os.path.join(d, fn), encoding="utf-8") as fh:
            for line in fh:
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 2 or not re.match(r"https?://", cols[-1]):
                    continue
                url = cols[-1]
                if url not in seen:
                    seen.add(url)
                    rows.append((cols[-2].strip(), url))
    return rows


def split_opts(copts):
    """Recipe options that are instructions to this driver, not webextract."""
    mine, rest = {}, []
    for o in [x for x in copts.split(",") if x]:
        if o.startswith("crawl="):
            mine["crawl"] = o[6:]
        elif o == "slice" or o.startswith("slice="):
            mine["slice"] = o[6:] or "deep"  # one #fragment section of a page
        elif o.startswith("reject="):
            mine["reject"] = o[7:]         # refuse a page that is not the article
        elif o.startswith("fetch="):
            mine["fetch"] = o[6:]          # get this URL instead (a Wayback copy)
        elif o.startswith("gitfile="):
            mine["gitfile"] = o[8:]        # <repo>@<ref>:<path>: read it with git
        elif o.startswith("texi2html="):
            mine["texi2html"] = o[10:]     # <repo>@<ref>:<manual>: makeinfo --html of a tag
        elif o.startswith("localhtml="):
            mine["localhtml"] = o[10:]     # <dir>: the site's pages are files under it
        elif o.startswith("rustdoclocal="):
            mine["rustdoclocal"] = o[13:]  # <crate>@<version>: rustdoc built here (rustdoc_local.py)
        elif o.startswith("fetchsuffix="):
            mine["fetchsuffix"] = o[12:]   # GitBook serves <url>.md
        elif o.startswith("symbols="):
            mine["symbols"] = o[8:]        # inventory | rustdoc | titles
        elif o.startswith("sitesyms="):
            mine["sitesyms"] = o[9:]       # a site's own symbol module (site_hook_symbols)
        elif o.startswith("skip="):
            mine["skip"] = o[5:]           # site pages left out: a|b|c (404.html)
        elif o.startswith("builder="):
            mine["builder"] = o[8:]        # an mdrepo site's builder script
        elif o.startswith("upstream="):
            mine["upstream"] = o[9:]       # the page that lists the set's pages
        elif o == "titlesub":
            mine["titlesub"] = True        # title = first heading — the heading under it
        elif o == "fold":
            mine["fold"] = True            # #fragment rows open their page at the anchor (one copy per page)
        elif o.startswith("pre="):
            mine.setdefault("pre", []).append(o[4:])
        elif o.startswith("post="):
            mine.setdefault("post", []).append(o[5:])
        else:
            rest.append(o)
    return mine, ",".join(rest)


class NotThePage(Exception):
    """The server answered, but not with the document (a paywall, a login
    wall, a bot challenge). Such a response must never be stored as a page."""


class SkipPage(Exception):
    """A page that is deliberately not built (its reason is reported)."""


# Named checks for the `reject=` recipe opt: (response status, html) -> reason
# or None. LWN serves a subscriber-only article to everyone else as a 403 whose
# body still has the article container (so a selector match proves nothing)
# and enough boilerplate to pass any length check.
def _reject_lwn(status, html):
    head = html[:4000]
    if status == 403 or re.search(r"<title>\s*Subscription required", head, re.I):
        return "subscriber-only (not yet freely available)"
    if "is currently available to LWN subscribers only" in html:
        return "subscriber-only (not yet freely available)"
    if 'class="ArticleText"' not in html and "ArticleText" not in html:
        return "no article on the page"
    return None


REJECT = {"lwn": _reject_lwn}


def slice_html(html, fragment, mode, sibling_fragments=()):
    """The part of a page that one index row names. A row's URL may end in
    #fragment because the set lists the sections of one long page separately
    (a single-page manual, a FAQ); building the whole page for each row made
    N copies of it. The slice is the element with that id when it is a
    container, or, when the id is on a heading, the heading and everything up
    to the next heading of the same or a higher level. mode "shallow" also
    removes nested sections that have an index row of their own (a chapter
    row then holds the chapter's own text, not its sub-sections again).
    Returns a document whose article is div.docs-slice, or None when the page
    has no such id."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    el = soup.find(id=fragment) or soup.find("a", attrs={"name": fragment})
    if el is None:
        return None
    box = soup.new_tag("div")
    box["class"] = "docs-slice"
    # An empty anchor placed just before, or inside, a heading names the heading.
    if el.name in ("a", "span") and not el.get_text(strip=True):
        if el.parent is not None and re.fullmatch(r"h[1-6]", el.parent.name or ""):
            el = el.parent
        else:
            nxt = el.find_next_sibling()
            if nxt is not None and re.fullmatch(r"h[1-6]", nxt.name or ""):
                el = nxt
    if re.fullmatch(r"h[1-6]", el.name or ""):
        level = int(el.name[1])
        nodes = [el]
        for sib in el.next_siblings:
            nm = getattr(sib, "name", None)
            if nm and re.fullmatch(r"h[1-6]", nm) and int(nm[1]) <= level:
                break
            nodes.append(sib)
        for n in nodes:
            box.append(n.extract())
    else:
        box.append(el.extract())
    if mode == "shallow":
        for frag in sibling_fragments:
            if frag == fragment:
                continue
            sub = box.find(id=frag)
            if sub is not None and sub.name in ("section", "div"):
                sub.decompose()
    out = BeautifulSoup("<html><body></body></html>", "lxml")
    out.body.append(box)
    return str(out)


def _filter(script, text):
    """Run one of the per-site repair scripts in this directory as a filter
    (stdin -> stdout): fc_tables.py before the extract, align_tables.py after
    the clean pass, and so on."""
    path = os.path.join(HERE, script.split()[0])
    return _run([sys.executable, path] + script.split()[1:], text)


def plan_row(rows, url):
    """(recipe, None) for an index URL, or (None, why) when it has no HTML
    stage ("SKIPPED: ...") or no recipe."""
    page = url.partition("#")[0]
    recipe = recipe_for(rows, url)
    # A row with kind "-" says this address has no HTML stage (a PDF, a
    # video, a slide deck): it belongs to pdf_build.sh or to nothing.
    # A "-" row wins over the set row when its prefix is at least as long,
    # and also whenever the chosen set row only matched by default (no
    # prefix of its own matched this URL).
    set_matched = recipe is not None and recipe["prefix"] and url.startswith(recipe["prefix"])
    exact = [r for r in rows if r["kind"] != "set" and r["prefix"]
             and url.startswith(r["prefix"])
             and (not set_matched or len(r["prefix"]) >= len(recipe["prefix"]))]
    if exact or re.search(r"\.pdf($|[?#])", page, re.I):
        # a PDF (a "-" row whose note says so, or an address ending .pdf):
        # converted from its text (pdf_page); anything else ("browser-only":
        # a video, a slide viewer) has no stage at all
        r0 = max(exact, key=lambda r: len(r["prefix"])) if exact else None
        if r0 is None or re.match(r"\s*PDF\b", r0["source"].split(" ", 1)[1] if " " in r0["source"] else ""):
            base = r0 or recipe or {"name": "", "prefix": ""}
            return dict(name=base["name"], kind="pdf", mode="pdf", selector="", copts="abs", clopts="-",
                        source=(r0 or {}).get("source", ""), prefix=base.get("prefix", "")), None
        return None, "SKIPPED: no HTML stage (PDF or browser-only)"
    if recipe is None:
        return None, "no recipe row matches this URL"
    return recipe, None


def fetch_source(recipe, url):
    """The address actually fetched for an index URL (fetch=, fetchsuffix=)."""
    mine, _ = split_opts(recipe["copts"])
    if recipe.get("mode") == "pdf":
        # a PDF in a GitHub repository: the file, not its viewer page
        u = url.partition("#")[0]
        m = re.match(r"https://github\.com/([^/]+/[^/]+)/blob/(.+)$", u)
        return "https://raw.githubusercontent.com/%s/%s" % (m.group(1), m.group(2)) if m else u
    if mine.get("gitfile"):
        return "git+" + mine["gitfile"]
    if mine.get("texi2html"):
        return "texi+%s!%s" % (mine["texi2html"], url.partition("#")[0].rstrip("/").rsplit("/", 1)[-1])
    if mine.get("localhtml"):
        rel = urllib.parse.unquote(urllib.parse.urlsplit(url).path).lstrip("/")
        if not rel or rel.endswith("/"):
            rel += "index.html"
        return "file+" + os.path.join(os.path.expanduser(mine["localhtml"]), rel)
    if mine.get("rustdoclocal"):
        # https://docs.rs/<crate>/<version>/<crate_>/<rel>[?variant=T]
        #   -> rdoc+<spec>!<rel>[?variant=T]   (spec: rustdoc_local.py; a
        #   crate of "*" is the one the URL names)
        spec = mine["rustdoclocal"]
        m = re.match(r"https?://docs\.rs/([^/]+)/[^/]+/[^/]+/([^?]*)(\?.*)?$", url.partition("#")[0])
        if spec.startswith("*") and m:
            spec = m.group(1) + spec[1:]
        return "rdoc+%s!%s%s" % (spec, (m.group(2) if m else "") or "index.html", (m.group(3) or "") if m else "")
    return mine.get("fetch") or (url.partition("#")[0] + mine.get("fetchsuffix", ""))


def pdf_page(data, title, url):
    """A PDF's text: pdftotext (reading order) through pdf2md's plain-text
    repair (ligatures, running heads, hyphenation, paragraphs)."""
    import tempfile
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import pdf2md
    with tempfile.NamedTemporaryFile(suffix=".pdf") as fh:
        fh.write(data)
        fh.flush()
        p = subprocess.run(["pdftotext", "-enc", "UTF-8", fh.name, "-"], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=600)
    if p.returncode != 0:
        raise ConvertError("pdftotext: %s" % p.stderr.decode("utf-8", "replace")[-200:])
    text = p.stdout.decode("utf-8", "replace")
    if len(text.split()) < 20:
        raise ConvertError("the PDF has no text layer (a scan or slides drawn as pictures)")
    return pdf2md.repair_text(text, None, url)


def convert_fetched(title, url, data, status, recipe, page_fragments, want_anchors=True, info=None):
    """convert_row on the fetched bytes, or pdf_page when they are a PDF:
    routed by the first bytes, not the address (jstage .../_pdf, iopscience
    .../pdf and conference attachments serve PDFs under any name)."""
    if data is not None and data.lstrip()[:5] == b"%PDF-":
        if status != 200:
            raise RuntimeError("HTTP %d" % status)
        # its text then takes the markdown path: the clean pass, mdnorm,
        # and the index title as its heading
        return convert_row(title, url, pdf_page(data, title, url), status,
                           dict(recipe, mode="markdown", clopts="-"), page_fragments, want_anchors, info)
    if recipe.get("mode") == "pdf":
        raise ConvertError("not a PDF (the address serves %r)" % (data or b"")[:40])
    return convert_row(title, url, decode(data), status, recipe, page_fragments, want_anchors, info)


def convert_row(title, url, html, status, recipe, page_fragments, want_anchors=True,
                info=None):
    """One index row's page from its fetched HTML -> (md, anchors). Raises
    SkipPage (a reject= check refused it) or another exception (failure)."""
    page, _, fragment = url.partition("#")
    mine, _copts = split_opts(recipe["copts"])
    sel = recipe["selector"]
    # An index row that names one section of a page (valgrind's FAQ is 21
    # rows into a single file): the selector's {fragment} is that section.
    if "{fragment}" in sel:
        sel = sel.replace("{fragment}", fragment)
    selector = sel.split(" || ") if sel else (
        SPHINX_SELECTORS if recipe["mode"] == "content" else [""])
    if mine.get("reject"):
        why = REJECT[mine["reject"]](status, html)
        if why:
            raise SkipPage(why)
    elif status != 200:
        raise RuntimeError("HTTP %d" % status)
    if mine.get("slice") and fragment:
        sliced = slice_html(html, fragment, mine["slice"], page_fragments.get(page, ()))
        if sliced is None:
            raise ConvertError("no element with id %r on the page" % fragment)
        html, selector = sliced, ["div.docs-slice"]
    if recipe["mode"] in ("markdown", "text"):
        # No HTML stage: a page published as markdown (a README, a
        # GitBook <url>.md) goes through the clean pass alone, and a
        # plain-text paper is shown verbatim in a bare fence.
        _post, clopts = split_opts(recipe["clopts"])
        md = html.replace("\r\n", "\n")
        if info is not None:
            info["article_words"] = len(_WORD_RE.findall(md))
        if recipe["mode"] == "text":
            fence = "```"
            while fence in md:
                fence += "`"
            md = fence + "\n" + md.rstrip("\n") + "\n" + fence + "\n"
        else:
            md = _run([sys.executable, WEBEXTRACT, "clean", "", "", clopts], md)
            if mdnorm is not None:
                md, _ = mdnorm.normalise(md)
        md, anchors = md.rstrip("\n") + "\n", []
    else:
        md, anchors = convert(html, recipe["mode"], selector, page,
                              recipe["copts"], recipe["clopts"],
                              "anchors" if want_anchors else None, info)
    # The page's title, when its <h1> sits outside the article
    # element (a site banner): the index knows what the page is called.
    if title and not opens_with_heading(md):
        md = "# " + title + "\n\n" + md
        anchors = [[i, str(int(n) + 2)] for i, n in anchors]
    if mine.get("localhtml"):
        md = drop_dead_fragments(md, page, html, recipe)
    return md, anchors


_LOCAL_IDS = {}


def drop_dead_fragments(md, page, html, recipe):
    """localhtml= sets (every target page is a local file): a link whose
    #fragment the target page itself does not define - rustdoc's shared doc
    text linking "#method.to_ascii_uppercase" on core's [u8] page, which has
    no such method, or "index.html#insert-and-complex-keys" - keeps its link
    to the page and loses the fragment, so it goes where it can."""
    ids_rx = re.compile(r'\b(?:id|name)\s*=\s*["\']([^"\']+)["\']')
    host = "%s://%s/" % urllib.parse.urlsplit(page)[:2]

    def ids_of(u):
        if u == page:
            if page not in _LOCAL_IDS:
                _LOCAL_IDS[page] = set(ids_rx.findall(html))
            return _LOCAL_IDS[page]
        if u not in _LOCAL_IDS:
            src = fetch_source(recipe, u)
            data = read_bytes(src[5:]) if src.startswith("file+") else None
            _LOCAL_IDS[u] = set(ids_rx.findall(decode(data))) if data is not None else None
            if len(_LOCAL_IDS) > 4096:
                _LOCAL_IDS.clear()
        return _LOCAL_IDS[u]

    def fix(m):
        target, frag = m.group(1), m.group(2)
        u = page if not target else target
        if u != page and not u.startswith(host):
            return m.group(0)
        got = ids_of(u)
        if got is None or frag in got or urllib.parse.unquote(frag) in got:
            return m.group(0)
        return "](%s)" % (target or page)
    return re.sub(r"\]\(([^)\s#]*)#([^)\s]+)\)", fix, md)


def collapse_fragments(index, rows):
    """The page list of a set: (title, url) rows, with every #anchor row of a
    Sphinx page that is not sliced (drgn's api.tsv names helpers.html 62
    times, once per chapter) folded into ONE row for the page itself, built
    and cached once; the viewer finds the anchor on that page. Returns
    (pages, folded) where folded maps each folded anchor URL to its page."""
    out, seen, folded = [], set(), {}
    for title, url in index:
        page, _, frag = url.partition("#")
        if frag:
            recipe, _why = plan_row(rows, url)
            if recipe is not None:
                mine, rest = split_opts(recipe["copts"])
                if not mine.get("slice") and "{fragment}" not in recipe["selector"] and \
                        (mine.get("fold") or any(o == "sphinx" or o.startswith("sphinx=") for o in rest.split(","))):
                    folded[url] = page
                    url, title = page, ""
        if url in seen:
            continue
        seen.add(url)
        out.append((title, url))
    return out, folded


def drop_folded_copies(folded, root=None):
    """The separate copies an older build cached for folded anchor rows:
    page, anchors and titles.tsv row go (every trace). Returns the keys."""
    cache = root or WEBCACHE
    gone = []
    for u in folded:
        k = sha(u)
        hit = False
        for ext in (".txt", ".anc", ".anc.none"):
            p = os.path.join(cache, k + ext)
            if os.path.exists(p):
                os.remove(p)
                hit = True
        if hit:
            gone.append(k)
    tp = os.path.join(cache, "titles.tsv")
    rows = read_titles(tp)
    if any(sha(u) in rows for u in folded):
        for u in folded:
            rows.pop(sha(u), None)
        write_atomic(tp, titles_text(rows))
    return gone


def _page_fragments(index):
    out = {}
    for _t, u in index:
        pg, _, fr = u.partition("#")
        if fr:
            out.setdefault(pg, []).append(fr)
    return out


def build_set(name, rows, args):
    """The old in-place build of a frozen set (`set NAME`): every page is
    rebuilt and written atomically straight into the live .webcache (or
    --out). The verified path is update_set()."""
    if isinstance(rows, dict):
        rows = [rows]
    index, folded = collapse_fragments(set_urls(name), rows)
    done, failed, changed = set(), [], 0
    queue = list(index)
    seen = {u.split("#")[0] for _, u in queue}
    crawl_prefixes = set()
    page_fragments = _page_fragments(index)
    dry = getattr(args, "dry_run", False)

    def one(item):
        title, url = item
        dest = os.path.join(args.out or WEBCACHE, sha(url) + ".txt")
        recipe, why = plan_row(rows, url)
        if recipe is None:
            return url, None, why, []
        mine, _copts = split_opts(recipe["copts"])
        try:
            # The cache key is always the index URL; what is fetched may be a
            # different address for the same page.
            status = 200
            try:
                data, _ = fetch(fetch_source(recipe, url), refresh=args.refresh,
                                delay=args.delay, keep_stale=not mine.get("reject"))
            except HTTPStatus as e:
                status, data = e.code, e.body
            md, anchors = convert_fetched(title, url, data, status, recipe,
                                      page_fragments)
        except SkipPage as e:
            return url, None, "SKIPPED: %s" % e, []
        except Exception as e:
            return url, None, str(e), []
        old = read_text(dest)
        links = []
        if mine.get("crawl"):
            crawl_prefixes.add(mine["crawl"])
            links = re.findall(r"\]\((https?://[^)\s]+)\)", md)
        if not dry:
            write_page(dest, md, anchors, dest[:-4] + ".anc")
        return url, (old != md), None, links

    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        while queue:
            batch, queue = queue, []
            for url, ch, err, links in ex.map(one, batch):
                if err:
                    failed.append((url, err))
                    continue
                done.add(url)
                changed += 1 if ch else 0
                for l in links:
                    l0 = l.split("#")[0]
                    if any(l0.startswith(p) for p in crawl_prefixes) and l0 not in seen and \
                            not re.search(r"\.(png|jpe?g|gif|svg|pdf|zip|gz)$", l0):
                        seen.add(l0)
                        queue.append(("", l0))
    # Pages reached only through a link have no index row, so nothing names
    # them; record a title for each so a search hit in one is not a bare hash.
    indexed = {u for _, u in index}
    extra = [u for u in done if u not in indexed]
    if extra and not dry and not args.out:
        merge_titles(name, extra, rows)
    # anchor rows now served by their page: the old per-anchor copies go
    if folded and not dry and not args.out:
        built_pages = {folded[u] for u in folded if folded[u] in done}
        gone = drop_folded_copies([u for u in folded if folded[u] in built_pages])
        if gone:
            log("%s: %d per-anchor copies removed (their page holds them)" % (name, len(gone)))
    log("%s: %d pages built, %d changed, %d failed" % (
        name, len(done), changed, len(failed)))
    # A page that is not public yet is not a failure of the build.
    skipped = [(u, e) for u, e in failed if e.startswith("SKIPPED")]
    failed = [(u, e) for u, e in failed if not e.startswith("SKIPPED")]
    reasons = {}
    for _u, e in skipped:
        reasons[e[9:]] = reasons.get(e[9:], 0) + 1
    for why, n in sorted(reasons.items()):
        log("  %d pages skipped: %s" % (n, why))
    for url, err in failed[:20]:
        log("  FAILED %s: %s" % (url, err))
    STATS.append(dict(target=name, built=len(done), changed=changed,
                      failed=len(failed), skipped=len(skipped),
                      errors=[u for u, _ in failed[:5]]))
    return len(failed) == 0


STATS = []


def page_title(md, url, sub=False):
    """A crawled page's title: its first heading. With `sub` (the recipe's
    titlesub opt) a heading that is directly followed by a deeper one is a
    bare reference ("Int 13/AH=42h") and the deeper one says what it is
    ("IBM/MS INT 13 Extensions - EXTENDED READ"): both, joined by " — "."""
    lines = md.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"(#+)\s+(.*)", line)
        if m:
            t = re.sub(r"[`*\\]", "", m.group(2)).strip()
            if t:
                if sub:
                    nxt = next((l for l in lines[i + 1:i + 6] if l.strip()), "")
                    m2 = re.match(r"(#+)\s*(.*)", nxt)
                    if m2 and len(m2.group(1)) > len(m.group(1)):
                        t2 = re.sub(r"[`*\\]", "", m2.group(2)).strip()
                        if not t2:
                            # an empty sub-heading: the entry's own first line
                            # ("INT 26 - DOS 1+ - ABSOLUTE DISK WRITE") says it
                            j = lines.index(nxt, i + 1) + 1
                            body = [l for l in lines[j:j + 4] if l.strip() and not l.startswith("```")]
                            t2 = re.sub(r"^INT [0-9A-F]+h?\s+-\s+", "", body[0].strip()) if body else ""
                        if t2:
                            t += " — " + t2
                return t
    return url.rsplit("/", 1)[-1] or url


def _titlesub(rows, url):
    r = recipe_for(rows, url) if rows else None
    return bool(r and split_opts(r["copts"])[0].get("titlesub"))


def read_titles(path=None):
    rows = collections.OrderedDict()
    for line in (read_text(path or os.path.join(WEBCACHE, "titles.tsv"), "") or "").split("\n"):
        f = line.split("\t")
        if len(f) == 3:
            rows[f[0]] = (f[1], f[2])
    return rows


def titles_text(rows):
    return "".join("%s\t%s\t%s\n" % (k, v[0], v[1]) for k, v in sorted(rows.items()))


class titles_lock(object):
    """An exclusive flock around every read-modify-write of titles.tsv. The
    file is shared by every crawl set, and two builds that rewrote it at once
    (`set rbil` and `set angr-docs`) each wrote back only what it had read:
    angr's 1,131 rows were lost. The lock file sits beside the update lock
    (NVIM_DOCS_STATE), keyed by the library it guards."""

    def __enter__(self):
        d = os.path.dirname(LOCKFILE)
        os.makedirs(d, exist_ok=True)
        self.fh = open(os.path.join(d, "docs-titles-%s.lock" % sha(WEBCACHE)[:12]), "a+")
        fcntl.flock(self.fh, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()
        return False


def merge_titles(provider, urls, recipe_rows=None):
    """<webcache>/titles.tsv: sha<TAB>provider<TAB>title, one row per page
    that no index names. Rows of other providers are kept."""
    path = os.path.join(WEBCACHE, "titles.tsv")
    with titles_lock():
        rows = read_titles(path)
        for url in urls:
            key = sha(url)
            md = read_text(os.path.join(WEBCACHE, key + ".txt"))
            if md is None:
                continue
            rows[key] = (provider, page_title(md, url, _titlesub(recipe_rows, url)))
        write_atomic(path, titles_text(rows))


def crawl_reach(name, rows=None):
    """The pages a crawl= set reaches, from the pages already cached (no
    request): every link under the crawl prefix of the set's own pages,
    followed through the cached pages it leads to. -> [url]."""
    rows = rows if rows is not None else load_recipes().get(name, [])
    prefixes = set()
    for r in rows:
        mine, _ = split_opts(r["copts"])
        if mine.get("crawl"):
            prefixes.add(mine["crawl"])
    if not prefixes:
        return []
    index = set_urls(name)
    indexed = {u for _t, u in index} | {u.split("#")[0] for _t, u in index}
    queue = [u for _t, u in index]
    seen, out = set(queue), []
    while queue:
        u = queue.pop()
        md = read_text(os.path.join(WEBCACHE, sha(u) + ".txt"))
        if md is None:
            continue
        if u not in indexed:
            out.append(u)
        for l in re.findall(r"\]\((https?://[^)\s]+)\)", md):
            l0 = l.split("#")[0]
            if l0 in seen or not any(l0.startswith(p) for p in prefixes) or \
                    re.search(r"\.(png|jpe?g|gif|svg|pdf|zip|gz)$", l0):
                continue
            seen.add(l0)
            queue.append(l0)
    return sorted(out)


# ── whole Sphinx sites ──────────────────────────────────────────────────────

def read_inventory(data):
    """objects.inv (version 2) -> list of (name, domain:role, uri, dispname)."""
    pos = 0
    for _ in range(4):
        pos = data.index(b"\n", pos) + 1
    out = []
    for line in zlib.decompress(data[pos:]).decode("utf-8", "replace").splitlines():
        m = re.match(r"(.+?)\s+(\S+:\S+)\s+(-?\d+)\s+(\S*)\s+(.*)", line)
        if not m:
            continue
        name, kind, _prio, uri, disp = m.groups()
        if uri.endswith("$"):
            uri = uri[:-1] + name
        out.append((name, kind, uri, name if disp == "-" else disp))
    return out


def site_url(base, rel):
    """The URL of a site page from its path. A site page's path is always the
    DECODED one (CMake's "generator/Unix Makefiles.html", which objects.inv
    and the HTML write as Unix%20Makefiles.html), so the .md on disk has the
    name a reader's link resolves to once the viewer decodes it; the URL
    quotes it again (a path with nothing to quote is unchanged)."""
    return urllib.parse.urljoin(base, urllib.parse.quote(rel, safe=_URL_SAFE))


_URL_SAFE = "/:@!$&'()*+,;=-._~"


def site_link(md):
    """A relative link to a written .md, quoted where its decoded name needs
    it (a space), and otherwise exactly as before."""
    return urllib.parse.quote(md, safe=_URL_SAFE)


def site_fetch(base, rel, args, local=None):
    """A file of the site: from the unpacked archive when there is one."""
    if local:
        p = os.path.join(local, rel)
        with open(p, "rb") as fh:
            return fh.read()
    return fetch(site_url(base, rel), refresh=args.refresh,
                 delay=args.delay)[0]


def _extract_archive(tarpath, dest):
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(tarpath) as tf:
        try:
            tf.extractall(dest, filter="data")
        except TypeError:     # Python without extraction filters
            tf.extractall(dest)


def _archive_root(dest, url):
    for root, _dirs, files in os.walk(dest):
        if "objects.inv" in files and "index.html" in files:
            return root
    raise RuntimeError("no index.html + objects.inv in archive " + url)


def unpack_archive(url, args):
    """Download and unpack a published HTML archive once; return the directory
    that holds index.html."""
    key = sha(url)
    dest = os.path.join(HTMLCACHE, "archives", key)
    stamp = os.path.join(dest, ".done")
    if not os.path.exists(stamp) or args.refresh:
        data, _ = fetch(url, refresh=args.refresh, delay=0, binary=True)
        tmp = os.path.join(HTMLCACHE, "archives", key + ".tar")
        write_atomic(tmp, data, "wb")
        _extract_archive(tmp, dest)
        os.remove(tmp)
        open(stamp, "w").close()
    return _archive_root(dest, url)


def unpack_archive_ex(url, refresh, delay=0):
    """The update's archive step: (dir, changed, Fetched). Re-unpacks only when
    the archive itself changed (a 304 reuses the tree already unpacked); an
    archive that cannot be fetched falls back to that tree, if any."""
    key = sha(url)
    root = os.path.join(HTMLCACHE, "archives")
    dest = os.path.join(root, key)
    stamp = os.path.join(dest, ".done")
    f = fetch_ex(url, refresh=refresh, delay=delay)
    have = os.path.exists(stamp)
    if f.data is None:
        if have:
            return _archive_root(dest, url), False, f
        raise RuntimeError("archive unavailable: %s: %s" % (url, f.error))
    if f.changed or not have:
        tmp = os.path.join(root, key + ".tar")
        write_atomic(tmp, f.data, "wb")
        new = dest + ".new%d" % os.getpid()
        shutil.rmtree(new, ignore_errors=True)
        _extract_archive(tmp, new)
        os.remove(tmp)
        open(os.path.join(new, ".done"), "w").close()
        if os.path.exists(dest):
            old = dest + ".old%d" % os.getpid()
            os.rename(dest, old)
            os.rename(new, dest)
            shutil.rmtree(old, ignore_errors=True)
        else:
            os.rename(new, dest)
        return _archive_root(dest, url), True, f
    return _archive_root(dest, url), False, f


def rewrite_links(html, rel, pages, base=""):
    """Point links between the site's own pages at the .md files written for
    them, relative to this page, and make everything else absolute. Done on
    the HTML because that is where a link's target is unambiguous."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    here = os.path.dirname(rel)
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("#"):
            # (parentheses quoted, as below)
            a["href"] = href.replace("(", "%28").replace(")", "%29")
            continue
        if re.match(r"[a-z][a-z0-9+.-]*:", href, re.I):
            continue
        path, _, frag = href.partition("#")
        target = os.path.normpath(os.path.join(here, urllib.parse.unquote(path))) if path else rel
        target = target.replace(os.sep, "/")
        if target.endswith("/"):
            target += "index.html"
        if target in pages:
            md = os.path.relpath(target[:-5] + ".md", here or ".").replace(os.sep, "/")
            # parentheses in a fragment (CMake's "#manual:cmake(1)") are
            # quoted: a markdown link target ends at the first unbalanced ")"
            # for many readers; the viewer decodes the fragment
            frag = frag.replace("(", "%28").replace(")", "%29")
            a["href"] = site_link(md) + ("#" + frag if frag else "")
        elif base:
            a["href"] = urllib.parse.urljoin(base + rel, href)
    if base:
        # Images and downloads stay on the site; a relative path would point
        # at a file that was never written here.
        for tag, attr in (("img", "src"), ("source", "src"), ("object", "data")):
            for el in soup.find_all(tag):
                if el.get(attr) and not re.match(r"[a-z][a-z0-9+.-]*:", el[attr], re.I):
                    el[attr] = urllib.parse.urljoin(base + rel, el[attr])
    return soup


def page_heading(soup, selectors=None):
    """A site page's own title: the first h1 inside the article element,
    else the first h1 anywhere, else the document's <title> (its first part)."""
    h1 = None
    for sel in selectors or SPHINX_SELECTORS:
        try:
            art = soup.select_one(sel)
        except Exception:
            art = None
        if art is not None:
            h1 = art.find("h1")
            if h1 is not None:
                break
    if h1 is None:
        h1 = soup.find("h1")
    if h1 is not None:
        for a in h1.select("a.headerlink"):
            a.decompose()
        t = " ".join(h1.get_text().split())
        if t:
            return t
    if soup.title is not None:
        t = " ".join(soup.title.get_text().split())
        return re.split(r"\s+[—|–-]\s+", t)[0] if t else None
    return None


def toc_order(base, args, local, pages, getter=None, selectors=None):
    """(section, relpath) for every page, in reading order, and {rel: title}.
    The site's own contents tree is walked from the root: a page's children
    are its toctree entries, or, when its toctrees rendered empty (LLVM's are
    :hidden:; its index and hub pages link their topics in plain lists), the
    internal links of its article. Each page belongs to the
    SHALLOWEST page that links it (breadth first), so a hub's cross-links do
    not pull a page out of its own part; the list is then read depth first,
    a page followed by its children. `section` is the title of the top-level
    entry a page sits under. Pages nothing reaches go last
    (unreached_section)."""
    from bs4 import BeautifulSoup
    get = getter or (lambda rel: site_fetch(base, rel, args, local))
    titles, section_of, kids, seen = {}, {}, collections.defaultdict(list), set()

    def children(soup, rel):
        here = os.path.dirname(rel)
        found = []
        wraps = soup.select("div.toctree-wrapper")
        for wrap in wraps:
            for li in wrap.select("li.toctree-l1"):
                a = li.find("a", href=True)
                if a is not None:
                    found.append(a)
        # a toctree that rendered empty is a :hidden: one: the page links its
        # topics in its own text instead (LLVM's index and hub pages). A page
        # with no toctree at all is a leaf; its cross-references are not a
        # contents tree.
        if not found and wraps:
            art = None
            for sel in selectors or SPHINX_SELECTORS:
                try:
                    art = soup.select_one(sel)
                except Exception:
                    art = None
                if art is not None:
                    break
            found = (art or soup).select("a.reference.internal[href]")
        out, dup = [], set()
        for a in found:
            path = a["href"].split("#")[0]
            if not path or re.match(r"[a-z][a-z0-9+.-]*:", path):
                continue
            child = os.path.normpath(os.path.join(here, urllib.parse.unquote(path))).replace(os.sep, "/")
            if child.endswith("/"):
                child += "index.html"
            if child in pages and child != rel and child not in dup:
                dup.add(child)
                out.append((child, " ".join(a.get_text().split())))
        return out

    roots = [r for r in ("contents.html", "index.html") if r in pages][:1]
    queue = collections.deque((r, "", 0) for r in roots)
    seen.update(roots)
    while queue:
        c = _CURRENT.get("ctx")
        if c is not None and c.interrupted:
            raise Interrupted()
        rel, section, depth = queue.popleft()
        section_of[rel] = section
        try:
            soup = BeautifulSoup(decode(get(rel)), "lxml")
        except Exception:
            continue
        t = page_heading(soup, selectors)
        if t:
            titles[rel] = t
        if depth >= 12:
            continue
        for child, text in children(soup, rel):
            if child in seen:
                continue
            seen.add(child)
            kids[rel].append(child)
            queue.append((child, section if depth > 0 else (text or child[:-5]), depth + 1))
    order = []

    def emit(rel):
        order.append(rel)
        for c in kids.get(rel, ()):
            emit(c)
    import sys as _sys
    _sys.setrecursionlimit(max(_sys.getrecursionlimit(), 20000))
    for r in roots:
        emit(r)
    reached = [(r, section_of.get(r, "")) for r in order]
    for rel in sorted(p for p in pages if p not in seen):
        order.append(rel)
        section_of[rel] = unreached_section(rel, reached, titles)
    return [(section_of[r] or "(top)", r) for r in order], titles


def readable(name):
    """A directory name as a section title: CommandGuide -> Command Guide."""
    t = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name.replace("_", " ").replace("-", " "))
    t = " ".join(t.split())
    return t[:1].upper() + t[1:] if t else name


def unreached_section(rel, reached, titles=None):
    """The section of a page no toctree or link reaches (an `.. include`d
    page, an orphan): the section most reached pages of its directory (or
    the nearest parent directory) have; a top-level index page goes under
    "Indexes"; otherwise the directory's own index page title, or its name
    made readable ("CommandGuide" -> "Command Guide"); "Other pages" for
    stray top-level pages."""
    d = os.path.dirname(rel)
    # top-level pages are each their own toctree entry: no neighbours to follow
    while d:
        votes = collections.Counter(sec for r, sec in reached
                                    if sec and sec != "(top)" and os.path.dirname(r) == d)
        if votes:
            return votes.most_common(1)[0][0]
        d = os.path.dirname(d)
    base = os.path.basename(rel)
    if "/" not in rel:
        return "Indexes" if "index" in base else "Other pages"
    top = rel.split("/")[0]
    for cand in (top + "/index.html", top + ".html"):
        if titles and titles.get(cand):
            return titles[cand]
    return readable(top)


def site_recipe(name):
    recipe = next((r for r in load_recipes().get(name, []) if r["kind"] == "site"), {})
    selector = (recipe.get("selector") or "").split(" || ") \
        if recipe.get("selector") else SPHINX_SELECTORS
    _mine, copts = split_opts(recipe.get("copts") or "sphinx,anc")
    copts = ",".join(o for o in copts.split(",") if o != "abs")
    return recipe, selector, copts, recipe.get("clopts") or ""


def inventory_pages(inv, local=None):
    pages = set()
    for _n, kind, uri, _d in inv:
        page = urllib.parse.unquote(uri.split("#")[0])
        if page.endswith("/"):
            page += "index.html"
        if page.endswith(".html"):
            pages.add(page)
    pages.add("index.html")
    if local:
        pages = {p for p in pages if os.path.exists(os.path.join(local, p))}
    # Generated listings that are not documents: the index is replaced by
    # symbols.tsv and the search page needs JavaScript.
    pages -= {"genindex.html", "search.html", "py-modindex.html", "modindex.html"}
    return {p for p in pages if not p.startswith("genindex-") and not p.startswith("_modules/")}


def site_index_rows(ordered, titles, built, name=None):
    """index.tsv: section, title, path. A page's title is its own first
    heading; titles shared by several pages of one section get the part of
    the path that tells them apart ("C++ (elf)", "C++ (pe)"). With `name`,
    the site's own hook (site_hook_index) may regroup the rows."""
    items = []
    for section, rel in ordered:
        if rel not in built:
            continue
        own = md_title(built[rel][1])
        title = own or titles.get(rel) or rel[:-5]
        items.append([section, title, rel])
    if name:
        items = site_hook_index(name, items, lambda r: built.get(
            r if r.endswith(".html") else r[:-3] + ".html", (None, ""))[1])
    return unique_titles(items)


def site_hook_index(name, items, text):
    """The recipe's `sitesyms=<module>.py` module may also define
    index_items(items, text) -> items: [section, title, rel] rows in reading
    order, `text(rel)` the page's markdown (rel as the row has it, .html or .md). CMake moves the redirect stubs
    of its old tutorial (pages no toctree reaches) out of the current
    tutorial's group."""
    mod = site_opts(name).get("sitesyms")
    if not mod:
        return items
    import importlib.util
    spec = importlib.util.spec_from_file_location("_siteidx_" + re.sub(r"\W", "_", name),
                                                  os.path.join(HERE, mod))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if not hasattr(m, "index_items"):
        return items
    return m.index_items([list(it) for it in items], text)


def md_title(md):
    """A converted page's own title: its first h1 (outside code)."""
    fence = None
    for line in md.split("\n"):
        m = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        if m:
            fence = m.group(1)
            continue
        h = re.match(r"#\s+(.*?)\s*#*\s*$", line)
        if h:
            t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h.group(1))
            t = re.sub(r"\\(.)", r"\1", re.sub(r"[`*]", "", t)).strip()
            if t:
                return t
    return None


def unique_titles(items):
    """[[section, title, rel.html|rel.md]] -> index.tsv rows; a title several
    pages of one section share gets the path part that tells them apart."""
    seen = collections.Counter((s, t) for s, t, _r in items)
    for it in items:
        if seen[(it[0], it[1])] > 1:
            parts = re.sub(r"\.(html|md)$", "", it[2]).split("/")
            others = [re.sub(r"\.(html|md)$", "", r).split("/") for s, t, r in items
                      if (s, t) == (it[0], it[1]) and r != it[2]]
            tag = None
            for i, part in enumerate(parts):
                if all(len(o) <= i or o[i] != part for o in others):
                    tag = part
                    break
            it[1] = "%s (%s)" % (it[1], tag or re.sub(r"\.(html|md)$", "", it[2]))
    return ["%s\t%s\t%s\n" % (s, t, re.sub(r"\.html$", ".md", r)) for s, t, r in items]


def _short(name):
    return re.split(r"[.:/]+", name.strip().rstrip(":"))[-1].split("(")[0].strip().lower()


def symbol_line_ok(text, name, kind):
    """Does a symbol row's line show what it indexes? Its name (last
    component, escapes out), or a heading (a label, or an alias that the site
    itself lands on another name's heading); a label may also name a
    paragraph."""
    t = _plain(text)
    if not t.strip():
        return False
    if t.lstrip(" >").startswith("#"):
        return True
    if kind.endswith("label"):
        return True
    return _short(name) in t


def _plain(line):
    return re.sub(r"\\(.)", r"\1", line).lower()


def snap_line(lines, line, name, kind=""):
    """The line a symbol row should point at. An anchor recorded on a
    neighbouring line (a module's id before its "Added in version" note, a
    target on the paragraph above a definition) is moved to the nearest
    line that is the symbol's heading, else that names it, within a few
    lines; a label (std:label) lands on the heading it names. Unchanged when
    nothing near names it (an alias: the site lands there itself)."""
    if not lines or line < 1 or line > len(lines):
        return line
    short = _short(name)
    if not short:
        return line
    here = _plain(lines[line - 1])
    is_head = here.lstrip().startswith("#")
    if (short in here and (is_head or not kind.endswith("label"))) or (kind.endswith("label") and is_head):
        return line
    lo, hi = max(1, line - 3), min(len(lines), line + 8)
    order = sorted(range(lo, hi + 1), key=lambda n: (abs(n - line), n < line))
    for n in order:
        t = _plain(lines[n - 1])
        if t.lstrip().startswith("#") and (short in t or kind.endswith("label")):
            return n
    if not kind.endswith("label"):
        for n in order:
            if short in _plain(lines[n - 1]):
                return n
    return line


def site_symbol_rows(inv, built):
    """symbols.tsv: name, kind, path, line. An entry whose anchor did not
    survive (it sat inside a code block, say) points at line 1 of its page
    rather than being dropped: finding the page is still worth having."""
    syms, missing = [], 0
    for sname, kind, uri, disp in inv:
        page, _, frag = uri.partition("#")
        page = urllib.parse.unquote(page)
        if page.endswith("/"):
            page += "index.html"
        if page not in built or kind in ("std:doc",):
            continue
        sname = label_name(sname, kind, disp, uri)
        if sname is None:
            continue
        line = anc_lookup(built[page][0], frag) if frag else 1
        if line is None:
            missing += 1
            line = 1
        elif frag:
            md = built[page][1]
            line = snap_line(md.split("\n"), line, sname, kind)
        if kind.startswith("cmake:"):
            mdl = built[page][1].split("\n")
            sname = cmake_symbol_name(sname, kind, mdl[line - 1] if 0 < line <= len(mdl) else "")
        syms.append("%s\t%s\t%s\t%d\n" % (sname, kind, page[:-5] + ".md", line))
    return syms, missing


def cmake_symbol_name(sname, kind, line):
    """A CMake-domain inventory name as a reader types it. The domain writes
    every name with its object type in front ("command:target_link_libraries",
    "policy:CMP0077", "prop_tgt:LINK_OPTIONS"): that prefix is the row's kind
    already, so it goes. A command signature target ("install(targets)",
    lower-cased by the domain) and a generator expression ("genex:TARGET_FILE")
    are named by the heading they land on, which holds the whole signature as
    written (`install(TARGETS <target>... [...])`, `$<TARGET_FILE:tgt>`); a
    genex with no such heading is `$<NAME>`."""
    typ = kind.split(":", 1)[1]
    name = sname[len(typ) + 1:] if sname.startswith(typ + ":") else sname
    # (a form nested in a list or quote: `list(TRANSFORM ...)` under its action)
    m = _CODE_HEADING.match(re.sub(r"^(?:\s*>)*\s*", "", line or ""))
    head = m.group(2).strip() if m else None
    if head and head.lower() == name.lower():
        # the domain lower-cases command names (fetchcontent_declare); the
        # heading has them as written (FetchContent_Declare)
        return head
    if typ == "genex":
        if head and head.startswith("$<" + name) and head[2 + len(name):3 + len(name)] in (":", ">"):
            return head
        return "$<%s>" % name
    if typ == "command" and "(" in name and head and head.lower().startswith(name.split("(")[0].lower() + "("):
        return head
    if typ == "command" and head is None:
        # a command whose anchor sits on its prose (or a code block): its name
        # as the page writes it, when the page writes it in another case
        w = re.search(r"(?<![\w$])(%s)(?![\w])" % re.escape(name), line or "", re.I)
        if w and w.group(1) != name:
            return w.group(1)
    t = re.match(r"#\s+(.+?)\s*$", line or "")
    if typ == "guide" and "/" in name and t:
        # a tutorial step's target is its document path
        # ("tutorial/Getting Started with CMake"): the step's own title
        return re.sub(r"\\(.)", r"\1", t.group(1))
    return name


_QAPI_ID = re.compile(r"^(command|event|type|object|enum|struct|union|alternate)-(QMP|QGA|QSD)-(.+)$")
_CODE_HEADING = re.compile(r"^(#{2,6})\s+`([^`]+)`(?:\s*\[source\]\([^)]*\))?\s*$")
_HMP_ITEM = re.compile(r"^(?:>\s*)*[-*]\s+\*\*`([^`]+)`")


def site_extra_symbols(built, known, landed=()):
    """Names a site documents that its objects.inv does not list:
      * QAPI commands/events/types from the `command-QMP-...` style anchors
        of the QMP/QGA/QSD references (kinds qapi:command, qapi:event, ...);
      * HMP commands, the `- **`name`**` items of a monitor page (hmp:command);
      * every heading that is one code span (ruling 12: signatures, options):
        an option ("-machine ...") as std:cmdoption, anything else by the
        name before its argument list (heading:code).
    `built`: {page.html: (anchors {id: line}, md)}; `known`: names already in
    the index; `landed`: (page.md, line) pairs an inventory row already points
    at (that heading is documented under its qualified name: no short-name
    duplicate). -> [(name, kind, page.md, line)]"""
    landed = set(landed)
    out, seen = [], set(known)

    def add(name, kind, rel, line):
        name = name.strip()
        if name and (name, kind) not in seen and name not in known:
            seen.add((name, kind))
            out.append((name, kind, rel[:-5] + ".md", line))
    for rel, (anchors, md) in sorted(built.items()):
        for i, n in anchors.items():
            m = _QAPI_ID.match(i)
            if m:
                add(m.group(3).rsplit(".", 1)[-1], "qapi:" + m.group(1), rel, int(n))
        hmp = re.search(r"(^|/)monitor\.html$", rel) is not None
        fence = None
        for no, line in enumerate(md.split("\n"), 1):
            f = re.match(r" {0,3}(`{3,}|~{3,})", line)
            if fence:
                if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence):
                    fence = None
                continue
            if f:
                fence = f.group(1)
                continue
            m = _CODE_HEADING.match(line)
            if m and (rel[:-5] + ".md", no) in landed:
                continue
            if m:
                code = m.group(2).strip()
                if code.startswith("$<"):
                    # a generator expression's signature (CMake): no name
                    # before an argument list to take, and splitting it gave
                    # rows like "$" and ",FROM:"; the site's own hook
                    # (sitesyms) indexes these whole
                    continue
                if code.startswith("-"):
                    add(code.split()[0].split("=")[0].split(",")[0], "std:cmdoption", rel, no)
                else:
                    nm = re.split(r"[\s(<\[]", code.split("(")[0].strip())
                    cand = [t for t in nm if t]
                    if cand:
                        add(cand[-1] if len(cand) > 1 and "(" in code else cand[0], "heading:code", rel, no)
                continue
            if hmp:
                m = _HMP_ITEM.match(line)
                if m:
                    words = m.group(1).split()
                    # `info mtree`: the subcommands of info are commands of
                    # their own, named with both words
                    add(" ".join(words[:2]) if words[0] == "info" and len(words) > 1 else words[0],
                        "hmp:command", rel, no)
                    for alt in re.findall(r"\bor\s+`([^`]+)`", line):
                        add(alt.split()[0], "hmp:command", rel, no)
    return out


def site_opts(name):
    """The driver opts (split_opts' own half) of a site's recipe row."""
    recipe = next((r for r in load_recipes().get(name, []) if r["kind"] == "site"), {})
    return split_opts(recipe.get("copts") or "")[0]


def site_skip(name):
    """Inventory pages a site's recipe leaves out (`skip=404.html|...`): pages
    that are not documents (Conan's "Page Not Found")."""
    return {p for p in (site_opts(name).get("skip") or "").split("|") if p}


def site_hook_symbols(name, built, rows, version=None):
    """Rows from the site recipe's `sitesyms=<module>.py` opt: a module beside
    this file whose extra_symbols(built[, version[, known {name: (kind, page.md, line)}]]) returns [(name, kind, page.md, line)]
    for names the inventory and site_extra_symbols cannot see (Conan: every
    CLI subcommand and option from the help blocks, every conf key, the
    conanfile attributes and methods). A row already present (same name,
    page and line) is not repeated. -> rows as text lines."""
    mod = site_opts(name).get("sitesyms")
    if not mod:
        return []
    import importlib.util
    spec = importlib.util.spec_from_file_location("_sitesyms_" + re.sub(r"\W", "_", name),
                                                  os.path.join(HERE, mod))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    have = {tuple(r.rstrip("\n").split("\t")[i] for i in (0, 2, 3)) for r in rows}
    out = []
    import inspect
    nparams = len(inspect.signature(m.extra_symbols).parameters)
    known = {}
    for r in rows:      # name -> (kind, page.md, line) of its first row
        f = r.rstrip("\n").split("\t")
        if len(f) >= 4 and f[0] not in known:
            known[f[0]] = (f[1], f[2], int(f[3]) if f[3].isdigit() else 1)
    args = ((built, version, known) if nparams > 2 else (built, version) if nparams > 1 else (built,))
    for sname, kind, rel, line in m.extra_symbols(*args):
        key = (sname, rel, str(line))
        if key not in have:
            have.add(key)
            out.append("%s\t%s\t%s\t%d\n" % (sname, kind, rel, line))
    return out


def build_site(name, version, base, args):
    """The old direct build of a site version into --out (or the live tree)."""
    if not base.endswith("/"):
        base += "/"
    _recipe, selector, copts, clopts = site_recipe(name)
    out = args.out or os.path.join(DATA, name, version.replace("/", "~"), "site")
    local = unpack_archive(args.archive, args) if args.archive else None
    inv = read_inventory(site_fetch(base, "objects.inv", args, local))
    pages = inventory_pages(inv, local) - site_skip(name)
    log("%s %s: %d pages" % (name, version, len(pages)))

    ordered, titles = toc_order(base, args, local, pages, selectors=selector)
    failed, built = [], {}
    dry = getattr(args, "dry_run", False)

    def one(rel):
        dest = os.path.join(out, rel[:-5] + ".md")
        try:
            html = decode(site_fetch(base, rel, args, local))
            soup = rewrite_links(html, rel, pages, base)
            # No page URL and no "abs": the links were settled just above, and
            # webextract must not turn the relative .md ones back into URLs.
            md, anchors = convert(str(soup), "content", selector, "", copts,
                                  clopts, dest[:-3] + ".anc")
            if not dry:
                write_page(dest, md, anchors, dest[:-3] + ".anc")
            return rel, anchors, md, None
        except Exception as e:
            return rel, [], "", str(e)

    n = 0
    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for rel, anchors, md, err in ex.map(one, sorted(pages)):
            n += 1
            if err:
                failed.append((rel, err))
            else:
                built[rel] = (dict((i, int(l)) for i, l in anchors), md)
            if n % 250 == 0:
                log("  %d / %d" % (n, len(pages)))
    rows = site_index_rows(ordered, titles, built, name)
    syms, missing = site_symbol_rows(inv, built)
    known = {r.split("\t")[0] for r in syms}
    landed = {(r.split("\t")[2], int(r.split("\t")[3])) for r in syms}
    syms += ["%s\t%s\t%s\t%d\n" % r for r in site_extra_symbols(built, known, landed)]
    syms += site_hook_symbols(name, built, syms, version)
    syms = clean_symbol_lines(syms)
    if not dry:
        write_atomic(os.path.join(out, "index.tsv"), "".join(rows))
        write_atomic(os.path.join(out, "symbols.tsv"), "".join(syms))
        write_atomic(os.path.join(out, "source.txt"),
                     "%s\n%s\n%s\n" % (base, time.strftime("%Y-%m-%d"), args.archive or ""))
    STATS.append(dict(target="%s %s" % (name, version), built=len(built),
                      changed=None, failed=len(failed),
                      errors=[r for r, _ in failed[:5]]))
    log("%s %s: %d pages built, %d failed, %d symbols (%d without an anchor)"
        % (name, version, len(built), len(failed), len(syms), missing))
    for rel, err in failed[:20]:
        log("  FAILED %s: %s" % (rel, err))
    # A handful of pages that will not convert (a 404 the inventory still
    # lists) must not throw away four thousand that did; they are reported.
    return len(built) > 0 and len(failed) <= max(2, len(pages) // 50)


# ── symbol indexes for frozen sets ──────────────────────────────────────────
#
# A built site has symbols.tsv from its objects.inv. A frozen set (pages in
# .webcache keyed by URL) gets the same thing as Resources/docs/<set>/
# symbols.tsv, rows name<TAB>kind<TAB>url<TAB>line, so :DocsSymbol lists every
# documented name and :DocsGrep finds a qualified name ("ABCMeta.register",
# "std::vec::Vec::push") that the page itself only writes in its short form.
# Sources, by what the set offers (a recipe's `symbols=<source>` opt, else
# this table):
#   inventory  a Sphinx set: the project's own objects.inv (fetched, cached);
#   rustdoc    rustdoc pages: the page title is the item, each section id of
#              its .anc (method.push, impl-Clone-for-Vec<T>, variant.None ...)
#              is a member;
#   titles     every index row's title is a name (cppreference: one page per
#              symbol, titles like "printf, fprintf, sprintf").
SYMBOL_SOURCES = {
    "pwntools-docs": "inventory", "angr-docs": "inventory", "drgn-docs": "inventory",
    "lief-docs": "inventory", "qbdi-docs": "inventory", "qbindiff-docs": "inventory",
    "kafl-docs": "inventory", "kernel-labs": "inventory", "llvm-tutorial": "inventory",
    "podman": "inventory", "mathematics-in-lean": "inventory",
    "rust-std": "rustdoc", "cppreference": "titles",
    # no inventory published: read the rendered pages (page_symbols.py)
    "frida-docs": "pages:defs", "triton-docs": "pages:defs", "miasm-docs": "pages:defs",
    "rizin-book": "pages:defs", "x86-insns": "pages:x86",
    "dynamorio-docs": "pages:defs;apilinks",
    "binja-dev-docs": "pages:defs",
    "qiling-docs": r"pages:defs;calls:\bql(?:\.[A-Za-z_]\w*)+",
    "capstone-docs": r"pages:defs;calls:\b(?:cs_[a-z_]+|CS_[A-Z0-9_]+|Cs[A-Za-z]*(?:\.[A-Za-z_]\w*)*)",
}
# Where a set's objects.inv lives when it is not at the recipe's URL prefix
# (the set is a sub-tree of a larger site).
INVENTORY_BASE = {
    "llvm-tutorial": "https://llvm.org/docs/",
    "qbindiff-docs": "https://diffing.quarkslab.com/",
}
_RUST_MEMBER = re.compile(r"^(method|tymethod|associatedtype|associatedconstant|"
                          r"structfield|variant|field)\.(.+)$")


def symbol_source(name, rows=None):
    for r in rows if rows is not None else load_recipes().get(name, []):
        mine, _ = split_opts(r.get("copts") or "")
        if mine.get("symbols"):
            return mine["symbols"]
    # every other set (the web books, article series) gets the book index:
    # its headings and the code it defines or discusses (book_symbols.py)
    # - unless another tool writes the set's index (docker_set_idx.py,
    # sfml_docs_idx.py ...: a symbols.tsv with rows of other kinds)
    if SYMBOL_SOURCES.get(name):
        return SYMBOL_SOURCES[name]
    return BOOK_SYMBOLS if book_owned(os.path.join(DOCS, name, "symbols.tsv")) else None


BOOK_SYMBOLS = "module:book_symbols"
BOOK_KINDS = {"heading", "code"}


def book_owned(path):
    """True when a set's symbols.tsv is absent or is the book index (only
    heading/code rows): the book default may (re)write it."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                f = line.split("\t")
                if len(f) >= 2 and f[1] not in BOOK_KINDS:
                    return False
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def read_anc(path):
    out = {}
    for line in (read_text(path, "") or "").split("\n"):
        i, _, n = line.rpartition("\t")
        if i:
            try:
                out.setdefault(i, int(n))
            except ValueError:
                pass
    return out


def anc_lookup(anchors, frag):
    """The line of `frag` in an anchor table: as written, percent-decoded,
    or (last resort) ignoring case."""
    if not frag or not anchors:
        return None
    n = anchors.get(frag)
    if n is None:
        u = urllib.parse.unquote(frag)
        n = anchors.get(u)
        if n is None:
            low = u.lower()
            for k, v in anchors.items():
                if k.lower() == low or urllib.parse.unquote(k).lower() == low:
                    return v
    return n


def _anc(url):
    return read_anc(os.path.join(WEBCACHE, sha(url) + ".anc"))


def label_name(sname, kind, disp, uri=""):
    """The name a symbol row shows. A std:label that sphinx-autosectionlabel
    named by its source path ("/qbindiff/doc/source/export.rst#csv") is no
    name at all: a label for the whole page duplicates the page (dropped),
    a section label shows its section title ("CSV"). None = drop the row."""
    if kind != "std:label" or not re.search(r"(^/|\.(rst|md|txt)(#|$))", sname):
        return sname
    if "#" not in sname:
        return None
    d = (disp or "").strip()
    return d if d and d != "-" else sname.rsplit("#", 1)[1]


_OPERATOR = re.compile(r"operator\s*(?:<=>|<<=|>>=|<<|>>|<=|>=|->\*|->|\(\)|\[\]|\bnew\b(?:\[\])?|"
                       r"\bdelete\b(?:\[\])?|\bco_await\b|\"\"\s*\w*|[-+*/%^&|~!=<>]=?|,|&&|\|\||\+\+|--)")


def title_symbols(title):
    """The names a page title lists, as symbols. Commas separate names only
    at the top level (not inside <...>, (...), [...]: "std::vector<T,
    Allocator>::push_back" is one name); template argument lists attached to
    a name are dropped (std::vector::push_back); a run of operators after one
    name ("std::error_category::operator==,!=,<,<=>") is one row per
    operator; a trailing parameter list ("operator==(std::error_code)") goes."""
    keep = {}

    def protect(m):
        k = "\x00%d\x00" % len(keep)
        keep[k] = re.sub(r"\s+", "", m.group(0))
        return k
    t = _OPERATOR.sub(protect, title)
    parts, depth, cur = [], 0, ""
    stack = []
    for ch in t:
        prev = cur.rstrip()[-1:] if cur.strip() else ""
        if ch in "([" or (ch == "<" and prev != "" and (prev.isalnum() or prev in "_]")):
            stack.append(ch)
            depth += 1
        elif depth and ch == {"(": ")", "[": "]", "<": ">"}[stack[-1]]:
            stack.pop()
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    out, last_op_prefix = [], None
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # a bare operator after "...::operator==" (",!=", ",<"): same prefix
        if p[:1] in "<>=!+-*/%^&|~" and "(" in p:
            p = p[:p.index("(")].strip()          # "<=>(std::error_code)"
        bare = re.fullmatch(r"(?:[-+*/%^&|~!=<>]=?|<=>|<<|>>|<<=|>>=|&&|\|\||\+\+|--|->|->\*|\(\)|\[\])", p)
        if bare and last_op_prefix:
            p = last_op_prefix + p
        for k, v in keep.items():
            p = p.replace(k, v)
        while True:                       # template argument lists of a name
            q = re.sub(r"(?<=[\w\]])(?<!operator)<[^<>]*>", "", p)
            if q == p:
                break
            p = q
        p = re.sub(r"(?<=[\w=!<>*&|^%+\-~\]])\s*\([^()]*\)$", "", p) if "operator" in p else p
        p = p.strip()
        m = re.search(r"^(.*\boperator)", p)
        last_op_prefix = m.group(1) if m else None
        if p:
            out.append(p)
    return out


_OP_TOKEN = re.compile(r"operator\s*(?:<=>|<<=|>>=|<<|>>|<=|>=|->\*|->|<|>|\(\)|\[\])")


def symbol_name_unbalanced(name):
    """True when a symbol name has unbalanced <>, () or [] (operator tokens
    such as operator< and operator() aside): a name cut at a comma inside a
    template argument list ("std::vector<T") or a parameter list."""
    n = _OP_TOKEN.sub("", name)
    n = re.sub(r"->", "", n)
    return any(n.count(a) != n.count(b) for a, b in ("<>", "()", "[]"))


_REEXPORT = re.compile(r"`pub use (?:(\w+)(?: as (\w+))?|self);`\]\(https?://docs\.rs/([\w-]+)/[^/]+/(\w+)/index\.html\)")


def rustdoc_reexport_aliases(index, have, text, rows):
    """A facade crate that re-exports whole crates as its modules
    (libafl_bolts: `pub use fast_rands as rands;`, `pub use ll_mp as llmp;`,
    `pub use tuple_list_ex as tuples;`): rustdoc documents the items only
    under the source crate (and a glob prelude), so `libafl_bolts::rands::
    StdRand`, the path user code writes, had no row. Every item of a
    re-exported crate gets an alias row under the facade's module path, same
    page and kind. Read from each crate root's "Re-exports" list."""
    out = []
    for title, url in index:
        m = re.match(r"Crate (\w+)$", title.strip())
        if not m or url.split("#")[0] not in have:
            continue
        facade = m.group(1)
        for mm in _REEXPORT.finditer(text(url) or ""):
            src = mm.group(4)
            alias = mm.group(2) or mm.group(1) or src
            if alias == "self":
                alias = src          # `pub use ownedref::{self, ..}`
            if src == facade:
                continue
            for name, kind, u, line in rows:
                if name.startswith(src + "::"):
                    out.append(("%s::%s::%s" % (facade, alias, name[len(src) + 2:]), kind, u, line))
    return out


def rustdoc_module_reexports(rows, text):
    """A module's Re-exports entry (`pub use crate::sync::mpsc::RecvError;`
    on std::sync::mpmc, `pub use bench::Bencher;` on the test crate root)
    names an item documented on another page: its row goes to that page (the
    link on the entry's line) with the item's kind, and every member row of
    the item is also found under the re-exported path
    (std::sync::mpmc::RecvError::fmt, test::Bencher::iter). An entry whose
    target is not in the set keeps its row at the module's line."""
    items, members = {}, {}
    for r in rows:
        if r[3] == 1 and r[1] != "rust:reexport":
            items.setdefault(r[2], r)
        else:
            members.setdefault(r[2], []).append(r)
    lines_of, out, mods = {}, [], []
    for r in rows:
        if r[1] != "rust:reexport":
            out.append(r)
            continue
        if r[2] not in lines_of:
            lines_of[r[2]] = (text(r[2]) or "").split("\n")
        ls = lines_of[r[2]]
        line = ls[r[3] - 1] if 0 < r[3] <= len(ls) else ""
        links = re.findall(r"\]\((https?://[^)\s#]+)\)", line)
        target = items.get(links[-1]) if links else None
        if target is None:
            out.append(r)
            continue
        name = r[0]
        if name.endswith("::self"):
            # `pub use ownedref::{self, ..}`: the module under its own name
            name = name[:-4] + target[0].rsplit("::", 1)[-1]
        out.append((name, target[1], target[2], 1))
        pre = target[0] + "::"
        for m in members.get(target[2], ()):
            if m[0].startswith(pre):
                out.append((name + "::" + m[0][len(pre):], m[1], m[2], m[3]))
        if target[1] in ("rust:module", "rust:crate"):
            mods.append((name, pre))
    # a re-exported module or crate: every row under its path is also found
    # under the re-exporting path (libafl_bolts::rands::StdRand)
    if mods:
        import bisect
        srt = sorted(out, key=lambda x: x[0])
        keys = [x[0] for x in srt]
        for name, pre in mods:
            i = bisect.bisect_left(keys, pre)
            while i < len(keys) and keys[i].startswith(pre):
                x = srt[i]
                out.append((name + "::" + x[0][len(pre):],) + tuple(x[1:]))
                i += 1
    return out


def compute_symbols(name, kind, index, exists, anc, recipe_rows, refresh, delay, upstream=None,
                    text=None):
    """Rows (name, kind, url, line) of a frozen set's symbol index. `exists`
    and `anc` look a page up by URL (the live library, or a staged view).
    Returns None when the inventory could not be fetched at all."""
    have = {u.split("#")[0]: u for _t, u in index if exists(u)}
    by_page = {}
    for _t, u in index:
        if exists(u):
            by_page.setdefault(u.split("#")[0], []).append(u)
    out = []
    if kind == "inventory":
        base = None
        for r in recipe_rows:
            if r["kind"] == "set" and r["prefix"]:
                base = r["prefix"]
                break
        base = INVENTORY_BASE.get(name, base)
        if not base:
            raise RuntimeError("no base URL for " + name)
        f = fetch_ex(urllib.parse.urljoin(base, "objects.inv"), refresh=refresh, delay=delay)
        if f.data is None:
            return None
        for sname, k, uri, _disp in read_inventory(f.data):
            if k in ("std:doc",) or k.endswith(":functionParam"):
                continue
            sname = label_name(sname, k, _disp, uri)
            if sname is None:
                continue
            page, _, frag = uri.partition("#")
            url = urllib.parse.urljoin(base, page)
            if upstream is not None and not k.endswith(":templateParam"):
                upstream.add((sname, url))
            # A long page the set lists as several #fragment rows is stored
            # as one slice per row: the symbol belongs to the slice whose
            # anchors contain its id.
            cands = [u for u in by_page.get(url, [])]
            if exists(url) and url not in cands:
                cands.insert(0, url)
            if not cands:
                continue
            cached, line = cands[0], 1
            if frag:
                for u in cands:
                    n = anc_lookup(anc(u), frag)
                    if n:
                        cached, line = u, n
                        if text is not None:
                            line = snap_line((text(u) or "").split("\n"), n, sname, k)
                        break
            if k.endswith(":templateParam"):
                continue
            out.append((sname, k, cached, line))
    elif kind == "rustdoc":
        for title, url in index:
            m = re.match(r"(\w[\w ]*?) ((?:\w+::)*\w+!?)$", title.strip())
            item = m.group(2) if m else title.strip()
            if upstream is not None:
                upstream.add((item, url.split("#")[0]))
            if url.split("#")[0] not in have:
                continue
            if title.strip().startswith("List of all items"):
                # all.html names its crate ("List of all items in libafl"):
                # the crate's row is its own page's, never this list's
                continue
            ikind = (m.group(1).lower() if m else "item")
            out.append((item, "rust:" + ikind.replace(" ", "-"), url, 1))
            if "::" in item and ikind not in ("macro", "module", "crate", "list of all"):
                # the name code writes after a `use` (IntelPTBuilder,
                # availability, debug_print, Vec), at the item's title line
                out.append((item.rsplit("::", 1)[-1], "rust:" + ikind.replace(" ", "-"), url, 1))
            if ikind == "keyword" and item == "SelfTy":
                # rustdoc names the page of the `Self` keyword SelfTy (a
                # file name may not differ from keyword.self.html by case)
                out.append(("Self", "rust:keyword", url, 1))
            if ikind == "macro":
                # ruling 24: a macro is found as it is written in code: the
                # path with "!", `name!` and the bare name, all at the page's
                # title line (rustdoc's heading itself has no "!"; docs.rs
                # set indexes title it "Macro libafl::feedback_and!", the std
                # index "Macro std::vec")
                bang = item if item.endswith("!") else item + "!"
                short = bang.rsplit("::", 1)[-1]
                for alias in (bang, short, short[:-1]):
                    if alias != item:
                        out.append((alias, "rust:macro", url, 1))
            short_type = item.rsplit("::", 1)[-1]
            for i, n in anc(url).items():
                if i.startswith("reexport.") and ikind in ("module", "crate"):
                    # a module's Re-exports list (`pub use crate::sync::mpsc::
                    # RecvError;` on std::sync::mpmc): the path code writes,
                    # std::sync::mpmc::RecvError, has no page of its own
                    rx = urllib.parse.unquote(i[9:])
                    if re.match(r"^\w+$", rx):
                        out.append((item + "::" + rx, "rust:reexport", url, n))
                    continue
                mm = _RUST_MEMBER.match(i)
                if mm:
                    member = urllib.parse.unquote(mm.group(2))
                    out.append((item + "::" + member, "rust:" + mm.group(1), url, n))
                    if mm.group(1) in ("method", "tymethod", "associatedtype", "associatedconstant") \
                            and re.match(r"^\w+$", member):
                        # the names code writes: `Emulator::run`, `run` (a
                        # method, associated fn / const / type, or a
                        # trait-provided method shown on the type's page),
                        # at the member's heading line
                        out.append((short_type + "::" + member, "rust:" + mm.group(1), url, n))
                        out.append((member, "rust:" + mm.group(1), url, n))
        # std::arch re-exports core::arch's per-architecture modules, whose
        # item pages exist only under core/arch/ (rust-std): every core::arch
        # row is also found as std::arch::..., the path std code writes
        out.extend([("std::arch::" + r[0][12:],) + tuple(r[1:]) for r in out
                    if r[0].startswith("core::arch::") and "/core/arch/" in r[2]])
        if text is not None:
            out = rustdoc_module_reexports(out, text)
            out.extend(rustdoc_reexport_aliases(index, have, text, out))
    elif kind.startswith("pages:"):
        # read from the rendered pages (page_symbols.py): sets whose site
        # publishes no inventory (Frida, Triton, Miasm, Rizin, x86 ...)
        import page_symbols
        if text is None:
            raise RuntimeError("pages symbols need the page texts")
        live = [(t, u) for t, u in index if u.split("#")[0] in have]
        out.extend(page_symbols.rows(kind[6:], live, text))
    elif kind.startswith("module:"):
        # a set's own indexer (Resources/tools/<module>.py): rows(index, text,
        # anc) -> [(name, kind, url, line)], fed the same view (live, or the
        # staged pages during an update) as every other source
        import importlib
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        if text is None:
            raise RuntimeError("module symbols need the page texts")
        mod = importlib.import_module(kind[7:])
        live = [(t, u) for t, u in index if u.split("#")[0] in have]
        out.extend(tuple(r) for r in mod.rows(live, text, anc))
    elif kind == "titles":
        for title, url in index:
            names = title_symbols(title)
            if upstream is not None:
                for part in names:
                    upstream.add((part, url.split("#")[0]))
            if url.split("#")[0] not in have:
                continue
            for part in names:
                out.append((part, "title", url, 1))
    else:
        raise RuntimeError("no symbol source for " + name)
    seen, uniq = set(), []
    # a set's own indexer decides what is one row (nasm lists a section flag
    # under each format that has it: same name and page, another line)
    whole = kind.startswith("module:")
    out = [(clean_symbol_name(r[0]),) + tuple(r[1:]) for r in out]
    for r in out:
        k = tuple(r) if whole else (r[0], r[2])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    if not uniq and kind != BOOK_SYMBOLS and text is not None:
        # an inventory of pages only (kAFL, podman) documents no API: the
        # set is read as a book (headings, the code it discusses)
        return compute_symbols(name, BOOK_SYMBOLS, index, exists, anc, recipe_rows, refresh, delay,
                               upstream, text)
    return uniq


_EMPH = re.compile(r"(?<![\w*\\/])(\*\*|\*|__)(?=[^\s/])([^*]+?)(?<=[^\s/])\1(?![\w*/])")


def clean_symbol_name(name):
    """A symbol name as it is typed: inline markup that a heading or label
    carried into its name goes (`DUMP_FILE` -> DUMP_FILE, ``klogd`` ->
    klogd, **--append**, **-a** -> --append, -a, *prdbg* -> prdbg). A
    backtick is never part of a name; asterisks stay when they are the
    name's own (operator*, void**, SIG*, MSG_*)."""
    if "`" not in name and "*" not in name and "__" not in name:
        return name
    n = name.replace("`", "")
    prev = None
    while prev != n:
        prev = n
        n = _EMPH.sub(lambda m: m.group(2) if m.group(1) != "__" or not re.match(r"\w", m.group(2)) or " " in m.group(2) else m.group(0), n)
    return " ".join(n.split()) or name


def clean_symbol_lines(lines):
    """clean_symbol_name over symbols.tsv lines (name<TAB>...); a row that
    becomes a duplicate of an earlier one (same name, page and line) goes."""
    out, seen = [], set()
    for ln in lines:
        f = ln.rstrip("\n").split("\t")
        if f and f[0]:
            f[0] = clean_symbol_name(f[0])
        key = (f[0],) + tuple(f[2:4])
        if key in seen:
            continue
        seen.add(key)
        out.append("\t".join(f) + "\n")
    return out


def symbols_text(rows):
    return "".join("%s\t%s\t%s\t%d\n" % r for r in rows)


def build_symbols(name, args):
    kind = symbol_source(name)
    if not kind:
        raise RuntimeError("no symbol source for " + name)
    uniq = compute_symbols(
        name, kind, collapse_fragments(set_urls(name), load_recipes().get(name, []))[0],
        lambda u: os.path.exists(os.path.join(WEBCACHE, sha(u) + ".txt")), _anc,
        load_recipes().get(name, []), args.refresh, args.delay,
        text=lambda u: read_text(os.path.join(WEBCACHE, sha(u) + ".txt"), ""))
    if uniq is None:
        raise RuntimeError("objects.inv could not be fetched")
    path = os.path.join(args.out or os.path.join(DOCS, name), "symbols.tsv")
    dry = getattr(args, "dry_run", False)
    if not uniq:
        # An inventory with pages only (podman, kAFL) documents no API.
        if os.path.exists(path) and not dry:
            os.remove(path)
        log("%s: no API symbols" % name)
        return True
    if not dry:
        write_atomic(path, symbols_text(uniq))
    log("%s: %d symbols" % (name, len(uniq)))
    return True


# ════════════════════════════════════════════════════════════════════════════
# The verified update
# ════════════════════════════════════════════════════════════════════════════

ROOTS = {"frozen": lambda: DOCS, "data": lambda: DATA}
SPECIAL_LAST = ("index.tsv", "symbols.tsv", "source.txt", ".buildinfo.json")


class Interrupted(Exception):
    pass


_CURRENT = {"ctx": None}


def _die_with_parent():
    """In a child: ask the kernel for SIGKILL when the parent dies, so an
    audit or test run started in its own session is never left orphaned
    (and spinning) when docsbuild or docscheck is killed."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    except Exception:
        pass


# The wrapper every gate child runs under: a child subreaper (prctl
# PR_SET_CHILD_SUBREAPER) that, once the command exits, kills whatever the
# command left behind, even what escaped its session (an audit's nvim
# starting a `setsid` background scan): no process outlives its gate.
_REAPER = r"""
import ctypes, os, signal, subprocess, sys, time
try:
    ctypes.CDLL(None).prctl(36, 1, 0, 0, 0)
except Exception:
    pass
p = subprocess.Popen(sys.argv[1:])
try:
    rc = p.wait()
except KeyboardInterrupt:
    rc = 130
me = str(os.getpid())
def orphans():
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open("/proc/%s/stat" % d) as fh:
                    if fh.read().rsplit(")", 1)[1].split()[1] == me:
                        out.append(int(d))
            except (OSError, IndexError):
                pass
    return out
for _ in range(100):
    kids = orphans()
    if not kids:
        break
    for k in kids:
        try:
            os.kill(k, signal.SIGKILL)
        except OSError:
            pass
    deadline = time.time() + 2
    while time.time() < deadline:
        try:
            if os.waitpid(-1, os.WNOHANG) == (0, 0):
                time.sleep(0.02)
        except ChildProcessError:
            break
sys.exit(rc)
"""


def run_child(cmd, timeout, **kw):
    """subprocess.run that is killed when the update is interrupted (a
    SIGTERM to docsbuild must not leave an audit or a test run behind), and
    whose leftover background processes are killed when it exits.
    Returns (returncode, stdout, stderr); raises subprocess.TimeoutExpired."""
    if sys.platform.startswith("linux"):
        cmd = [sys.executable, "-c", _REAPER] + list(cmd)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=kw.pop("stderr", subprocess.PIPE),
                         text=True, start_new_session=True, preexec_fn=_die_with_parent, **kw)
    t0 = time.time()
    while True:
        try:
            out, err = p.communicate(timeout=1)
            # what the child left running in its session (an audit's nvim
            # starting a background index scan) ends with it
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            return p.returncode, out, err
        except subprocess.TimeoutExpired:
            ctx = _CURRENT["ctx"]
            if (ctx is not None and ctx.interrupted) or time.time() - t0 > timeout:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except OSError:
                    pass
                p.communicate()
                if ctx is not None and ctx.interrupted:
                    raise Interrupted()
                raise subprocess.TimeoutExpired(cmd, timeout)


# ── tool hashes ─────────────────────────────────────────────────────────────

_fhash = {}
_fhash_lock = threading.Lock()


def file_sha(path):
    """sha256 hex of a file's bytes (memoised on mtime/size), None if absent."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime_ns, st.st_size)
    with _fhash_lock:
        if key in _fhash:
            return _fhash[key]
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    d = h.hexdigest()
    with _fhash_lock:
        _fhash[key] = d
    return d


_pandoc = []


def pandoc_version():
    if not _pandoc:
        try:
            p = subprocess.run(["pandoc", "--version"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True)
            _pandoc.append(p.stdout.split("\n", 1)[0].strip())
        except OSError:
            _pandoc.append("missing")
    return _pandoc[0]


def converter_files(copts, clopts=""):
    """The files a page built with these opts depends on."""
    files = ["webextract.py", "mdnorm.py"]
    pre = False
    for o in [x for x in (copts or "").split(",") if x]:
        name = o.partition("=")[0]
        if re.fullmatch(r"[a-z][a-z0-9_]*", name) and os.path.exists(
                os.path.join(HERE, name + "_prefilter.py")):
            files.append(name + "_prefilter.py")
            pre = True
    if pre and os.path.exists(os.path.join(HERE, "prefilter_common.py")):
        files.append("prefilter_common.py")
    for opts in (copts or "", clopts or ""):
        mine, _ = split_opts(opts)
        for s in mine.get("pre", []) + mine.get("post", []):
            files.append(s.split()[0])
    out = []
    for f in files:
        if f not in out:
            out.append(f)
    return out


def toolset(recipe, extra=None):
    """What a page's output depends on besides its HTML: the sha256 of every
    converter file (by name), pandoc's version, the recipe row, the version
    of this file's page assembly."""
    ts = {}
    for f in converter_files(recipe.get("copts"), recipe.get("clopts")):
        ts[f] = file_sha(os.path.join(HERE, f)) or "absent"
    ts["pandoc"] = pandoc_version()
    ts["recipe"] = "\t".join(recipe.get(k) or "" for k in ("mode", "selector", "copts", "clopts"))
    ts["convert"] = CONVERT_VERSION
    if extra:
        ts.update(extra)
    return ts


def ts_id(ts):
    return hashlib.sha256(json.dumps(ts, sort_keys=True).encode()).hexdigest()[:16]


def load_buildinfo(path):
    try:
        with open(path, encoding="utf-8") as fh:
            bi = json.load(fh)
    except (OSError, ValueError):
        bi = {}
    bi.setdefault("toolsets", {})
    bi.setdefault("pages", {})
    bi.setdefault("skipped", {})
    return bi


def buildinfo_text(bi):
    # Drop toolsets no page uses any more.
    used = {r[1] for r in bi["pages"].values() if len(r) > 1}
    bi["toolsets"] = {k: v for k, v in bi["toolsets"].items() if k in used or k == bi.get("toolset")}
    return json.dumps(bi, indent=0, sort_keys=True, ensure_ascii=False) + "\n"


def html_hash(data):
    return hashlib.sha256(data).hexdigest()[:20]


# ── backups, promotion, rollback ────────────────────────────────────────────

class Backup(object):
    """One run's backup directory: copies of every live file a promotion
    replaced or deleted, and manifest.jsonl, written (and fsync'ed) BEFORE
    each change so an interrupted promotion can be undone."""

    def __init__(self, run_id):
        self.dir = os.path.join(BACKUPS, run_id)
        self.lock = threading.Lock()
        self.fh = None

    def _rec(self, entry):
        with self.lock:
            if self.fh is None:
                os.makedirs(self.dir, exist_ok=True)
                self.fh = open(os.path.join(self.dir, "manifest.jsonl"), "a", encoding="utf-8")
            self.fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self.fh.flush()
            os.fsync(self.fh.fileno())

    def begin(self, target):
        self._rec({"target": target, "op": "begin", "time": time.time(), "pid": os.getpid()})

    def end(self, target):
        self._rec({"target": target, "op": "end", "time": time.time()})

    def save(self, target, root, rel, op=None):
        """Before `rel` under root is replaced or deleted: keep its copy."""
        live = os.path.join(ROOTS[root](), rel)
        if os.path.lexists(live) and not os.path.isdir(live):
            b = os.path.join(self.dir, "files", root, rel)
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(live, b)
            self._rec({"target": target, "op": op or "replace", "root": root, "rel": rel,
                       "backup": os.path.relpath(b, self.dir)})
        else:
            self._rec({"target": target, "op": "create", "root": root, "rel": rel})

    def created_dir(self, target, root, rel):
        self._rec({"target": target, "op": "create-dir", "root": root, "rel": rel})

    def close(self):
        if self.fh:
            self.fh.close()
            self.fh = None


def same_file(a, b):
    """True when two paths hold the same bytes (or are the same inode)."""
    try:
        sa, sb = os.stat(a), os.stat(b)
    except OSError:
        return False
    if (sa.st_ino, sa.st_dev) == (sb.st_ino, sb.st_dev):
        return True
    if sa.st_size != sb.st_size:
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(1 << 20), fb.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def promote_file(bk, target, root, rel, src, move=False):
    """Put the staged file `src` at root/rel atomically, keeping a backup."""
    dst = os.path.join(ROOTS[root](), rel)
    if os.path.exists(dst) and same_file(src, dst):
        return False
    bk.save(target, root, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp-promote%d" % os.getpid()
    if move:
        try:
            os.replace(src, dst)
            return True
        except OSError:
            pass
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    return True


def promote_text(bk, target, root, rel, text):
    dst = os.path.join(ROOTS[root](), rel)
    if read_text(dst) == text:
        return False
    bk.save(target, root, rel)
    write_atomic(dst, text)
    return True


def delete_live(bk, target, root, rel):
    dst = os.path.join(ROOTS[root](), rel)
    if not os.path.lexists(dst):
        return False
    bk.save(target, root, rel, op="delete")
    os.remove(dst)
    return True


def _manifests():
    """[(run_id, [entries])], newest first."""
    out = []
    try:
        runs = sorted(os.listdir(BACKUPS), reverse=True)
    except OSError:
        return out
    for r in runs:
        p = os.path.join(BACKUPS, r, "manifest.jsonl")
        if not os.path.exists(p):
            continue
        ents = []
        for line in (read_text(p, "") or "").split("\n"):
            if line.strip():
                try:
                    ents.append(json.loads(line))
                except ValueError:
                    pass
        out.append((r, ents))
    return out


def _is_index_rel(rel):
    b = os.path.basename(rel)
    return b.endswith(".tsv") or b in (".buildinfo.json", "source.txt", ".complete", "SUMMARY.md")


def _restore(run_id, entries, target):
    """Undo one target's promotion in one run. Returns files touched."""
    bdir = os.path.join(BACKUPS, run_id)
    mine = [e for e in entries if e.get("target") == target and e.get("op") in
            ("replace", "delete", "create", "create-dir")]
    n = 0
    # pages back first, then the indexes, then away with what was new: a
    # reader never sees an index row whose page is missing.
    order = [e for e in mine if e["op"] in ("replace", "delete") and not _is_index_rel(e["rel"])] + \
            [e for e in mine if e["op"] in ("replace", "delete") and _is_index_rel(e["rel"])] + \
            [e for e in reversed(mine) if e["op"] in ("create", "create-dir")]
    done = set()
    for e in order:
        key = (e["op"] in ("create", "create-dir"), e["root"], e["rel"])
        live = os.path.join(ROOTS[e["root"]](), e["rel"])
        if e["op"] in ("replace", "delete"):
            if (e["root"], e["rel"]) in done:
                continue          # the first backup of a file is its state before the run
            done.add((e["root"], e["rel"]))
            src = os.path.join(bdir, e["backup"])
            if os.path.exists(src):
                os.makedirs(os.path.dirname(live), exist_ok=True)
                tmp = live + ".tmp-rollback%d" % os.getpid()
                shutil.copy2(src, tmp)
                os.replace(tmp, live)
                n += 1
        elif e["op"] == "create":
            if (e["root"], e["rel"]) in done:
                continue
            if os.path.lexists(live) and not os.path.isdir(live):
                os.remove(live)
                n += 1
        elif e["op"] == "create-dir":
            if os.path.isdir(live):
                shutil.rmtree(live)
                n += 1
        del key
    return n


def rollback(names, log_results=True):
    """Restore the newest promotion of each named target (every target of
    the newest run that promoted anything, when none is named)."""
    results = []
    mans = _manifests()

    def promoted_targets(ents):
        rolled = {e["target"] for e in ents if e.get("op") == "rolledback"}
        out = []
        for e in ents:
            if e.get("op") == "begin" and e["target"] not in rolled and e["target"] not in out:
                out.append(e["target"])
        return out

    todo = []                    # (run_id, entries, target)
    if not names:
        for run_id, ents in mans:
            ts = promoted_targets(ents)
            if ts:
                todo = [(run_id, ents, t) for t in ts]
                break
    else:
        for want in names:
            hit = None
            for run_id, ents in mans:
                for t in promoted_targets(ents):
                    if t == want or t.split(" ")[0] == want:
                        hit = (run_id, ents, t)
                        break
                if hit:
                    break
            if hit:
                todo.append(hit)
            else:
                r = new_result(want, "rollback")
                r["status"] = "skipped: nothing to roll back"
                results.append(r)
    for run_id, ents, t in todo:
        n = _restore(run_id, ents, t)
        with open(os.path.join(BACKUPS, run_id, "manifest.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"target": t, "op": "rolledback", "time": time.time()}) + "\n")
        log("%s: rolled back to the state before run %s (%d files)" % (t, run_id, n))
        r = new_result(t, "rollback")
        r.update(status="rolled-back", run=run_id, files=n)
        r["notes"].append("restored the state before run %s (%d files)" % (run_id, n))
        results.append(r)
    return results


def recover_interrupted():
    """A promotion that began but never ended (the process was killed half
    way) is undone, so the library is exactly as it was before that run."""
    out = []
    def alive(e):
        # runs now proceed side by side: a promotion another live process
        # is making is not an interrupted one
        pid = e.get("pid")
        if not pid:
            return time.time() - e.get("time", 0) < 6 * 3600
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    for run_id, ents in _manifests()[:12]:
        began = [e for e in ents if e.get("op") == "begin"]
        ended = {e["target"] for e in ents if e.get("op") in ("end", "rolledback")}
        for b in began:
            t = b["target"]
            if t not in ended and not alive(b):
                n = _restore(run_id, ents, t)
                with open(os.path.join(BACKUPS, run_id, "manifest.jsonl"), "a",
                          encoding="utf-8") as fh:
                    fh.write(json.dumps({"target": t, "op": "rolledback", "time": time.time(),
                                         "why": "interrupted promotion"}) + "\n")
                log("%s: undid an interrupted promotion of run %s (%d files)" % (t, run_id, n))
                out.append("%s (run %s, %d files)" % (t, run_id, n))
    return out


def prune_backups():
    try:
        runs = sorted(d for d in os.listdir(BACKUPS) if os.path.isdir(os.path.join(BACKUPS, d)))
    except OSError:
        return
    for d in runs[:-KEEP_BACKUPS]:
        p = os.path.join(BACKUPS, d)
        # never a run that may still be going (runs proceed side by side)
        if time.time() - os.path.getmtime(p) > 86400:
            shutil.rmtree(p, ignore_errors=True)


# ── the run ─────────────────────────────────────────────────────────────────

class Ctx(object):
    def __init__(self, args):
        self.dry_run = getattr(args, "dry_run", False)
        self.force = getattr(args, "force", False)
        self.delay = getattr(args, "delay", 0.25)
        self.jobs = max(1, getattr(args, "jobs", 4))
        self.refresh = not getattr(args, "no_refresh", False)
        self.run_id = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
        self.backup = Backup(self.run_id)
        self.promote_lock = threading.Lock()
        self.interrupted = False
        self.gates_skip = set(x for x in (getattr(args, "skip_gates", "") or "").split(",") if x)
        self.accept_lint = parse_accept_lint(getattr(args, "accept_lint", None),
                                             getattr(args, "accept_reason", "") or "")
        self.n = 0
        self.i = 0

    def check(self):
        if self.interrupted:
            raise Interrupted()


def new_result(target, kind):
    return dict(target=target, kind=kind, status="unchanged", added=0, changed=0,
                removed=0, failed=0, skipped=0, kept=0, built=0, gates={},
                lint_before={}, lint_after={}, symbols_before=None, symbols_after=None,
                audit="n/a", failed_pages=[], removed_pages=[], kept_pages=[],
                shrunk_pages=[], skipped_pages=[], changed_pages=[], added_pages=[],
                notes=[], errors=[], fetch={},
                promoted=False, seconds=0.0)


def _budget(n):
    return max(2, int(math.ceil(n * 0.01)))


# ── gates (shared) ──────────────────────────────────────────────────────────

_lint_mod = []


def _lint():
    if not _lint_mod:
        import docs_lint
        _lint_mod.append(docs_lint)
    return _lint_mod[0]


def _lint_one(args):
    path, plain = args
    _p, _size, counts, _esc, _where = _lint().lint_file((path, plain))
    return path, dict(counts)


def lint_paths(paths, jobs):
    """{path: Counter} for (path, plain) pairs."""
    out = {}
    work = [p for p in paths if p[0] and os.path.exists(p[0])]
    if len(work) > 64 and jobs > 1:
        with cf.ProcessPoolExecutor(min(jobs, os.cpu_count() or 1)) as ex:
            for path, c in ex.map(_lint_one, work, chunksize=32):
                out[path] = collections.Counter(c)
    else:
        for w in work:
            path, c = _lint_one(w)
            out[path] = collections.Counter(c)
    return out


def gate_lint(res, pairs, jobs, accept=None):
    """pairs: [(key, old_path|None, new_path, plain)]. MUST_BE_ZERO must be
    zero on every new page; no category grows (pages with both copies) by
    more than max(2, 5%), plus what `accept` ({category: n}, from
    `update --accept-lint SET:category=+N`) explicitly allows for this
    target: a reviewed growth (the new count is the correct output), logged
    in the report with its reason. MUST_BE_ZERO categories cannot be
    accepted."""
    accept = accept or {}
    L = _lint()
    lint = lint_paths([(o, pl) for _k, o, _n, pl in pairs if o] +
                      [(n, pl) for _k, _o, n, pl in pairs], jobs)
    before, after, after_all, must = (collections.Counter(), collections.Counter(),
                                      collections.Counter(), collections.Counter())
    must_where = []
    for key, old, new, _pl in pairs:
        cn = lint.get(new, collections.Counter())
        after_all.update(cn)
        for k in L.MUST_BE_ZERO:
            if cn.get(k):
                must[k] += cn[k]
                if len(must_where) < 20:
                    must_where.append("%s: %s=%d" % (key, k, cn[k]))
        if old:
            before.update(lint.get(old, collections.Counter()))
            after.update(cn)
    regress = []
    for k in L.KEYS:
        if k in L.UNSCORED or k == "no_cached_page":
            continue
        b, a = before.get(k, 0), after.get(k, 0)
        tol = max(2, int(math.ceil(b * 0.05)))
        extra = accept.get(k, 0) if k not in L.MUST_BE_ZERO else 0
        if a > b + tol + extra:
            regress.append("%s %d -> %d" % (k, b, a) + (" (accepted +%d)" % extra if extra else ""))
        elif a > b + tol:
            res.setdefault("lint_accepted", []).append("%s %d -> %d within the accepted +%d" % (k, b, a, extra))
    res["lint_before"] = {k: v for k, v in sorted(before.items()) if v}
    res["lint_after"] = {k: v for k, v in sorted(after_all.items()) if v}
    ok = not must and not regress
    detail = []
    if must:
        detail.append("MUST_BE_ZERO: " + ", ".join("%s=%d" % kv for kv in sorted(must.items())))
    if regress:
        detail.append("worse: " + "; ".join(regress))
    if res.get("lint_accepted"):
        detail.append("ACCEPTED (--accept-lint): " + "; ".join(res["lint_accepted"]) +
                      ((" — " + accept["_reason"]) if accept.get("_reason") else ""))
        res["notes"].append("lint growth accepted by --accept-lint: " + "; ".join(res["lint_accepted"]) +
                            ((" (reason: %s)" % accept["_reason"]) if accept.get("_reason") else ""))
    res["gates"]["lint"] = dict(ok=ok, detail="; ".join(detail) or
                                "%d pages, MUST_BE_ZERO clean, no category worse" % len(pairs),
                                where=must_where)
    return ok


def parse_accept_lint(specs, reason=""):
    """--accept-lint SET:category=+N[,category=+N] (repeatable) ->
    {target: {category: n, "_reason": reason}}."""
    out = {}
    for spec in specs or []:
        tgt, _, rest = spec.partition(":")
        d = out.setdefault(tgt.strip(), {})
        for part in rest.split(","):
            m = re.fullmatch(r"\s*(\w+)\s*=\s*\+?(\d+)\s*", part)
            if not m:
                raise SystemExit("--accept-lint: cannot read %r (want SET:category=+N)" % spec)
            d[m.group(1)] = int(m.group(2))
        if reason:
            d["_reason"] = reason
    return out


def shrank(old_w, new_w, aw_old, aw_new):
    """True when a page lost too much text for its upstream's own change."""
    if not old_w or new_w >= 0.7 * old_w:
        return False
    if aw_old and aw_new is not None and aw_new < 0.7 * aw_old:
        # the article itself shrank: the page may follow it
        return (new_w / float(old_w)) < 0.7 * (aw_new / float(aw_old))
    return True


_SLUG_DROP = re.compile(r"[^\w\s-]", re.U)


def heading_slugs(text):
    out = set()
    for line in text.split("\n"):
        m = re.match(r"#+\s+(.*)$", line)
        if m:
            h = re.sub(r"[`*_]", "", m.group(1).lower())
            out.add(re.sub(r"\s+", "-", _SLUG_DROP.sub("", h)).strip())
    return out


def _page_has(text, name):
    """Does a page's text still document `name` (its last component)?"""
    short = re.split(r"\.|::", name)[-1].split("(")[0].lower()
    return bool(short) and short in re.sub(r"\\(.)", r"\1", text).lower()


def classify_symbol_loss(old_rows, new_rows, upstream_has, page_text):
    """old/new rows: (name, page, line[, kind]). A row that disappears, or
    whose line falls back to 1 (its anchor was lost), is EXPLAINED when
    upstream no longer lists the name AND the new page no longer documents
    it (or the page itself is gone); otherwise the build lost it. A row the
    upstream index listed that survives only as a name taken from a heading
    (kind heading:code, not from the index) counts as gone. -> (up, build)."""
    # (the book index's heading/code rows are read from the pages themselves:
    # what a page no longer says is gone with it, never a lost name)
    derived = ("heading:code", "heading", "code")
    new = {}
    for r in new_rows:
        n, pg, ln = r[:3]
        kind = r[3] if len(r) > 3 else None
        new.setdefault((n, pg), []).append((ln, kind))
    up, build = [], []
    for r in old_rows:
        n, pg, ln = r[:3]
        kind = r[3] if len(r) > 3 else None
        cands = new.get((n, pg), [])
        if kind not in derived:
            cands = [c for c in cands if c[1] not in derived or kind is None]
        nl = cands[0][0] if cands else None
        if nl is not None and not (ln > 1 and nl == 1):
            continue
        if kind in ("heading", "code"):
            continue
        text = page_text(pg)
        if nl is None and not upstream_has(n, pg) and (text is None or not _page_has(text, n)):
            up.append(n)
        elif nl is None and text is None:
            up.append(n)
        else:
            build.append(n)
    return up, build


_LINK_RE = re.compile(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")


# ── the search audit ────────────────────────────────────────────────────────

def _link_or_copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        # (the same page listed twice - a script set's index row and its
        # page list - is linked already: nothing to copy)
        if os.path.exists(dst) and os.path.samefile(src, dst):
            return
        shutil.copy2(src, dst)


AUDIT_TIMEOUT = 1500


def run_audit(name, frozen_root, data_root, version=None, timeout=None):
    """docs_grep_audit.lua for one set (frozen) or one site version, with
    the library roots pointed at `frozen_root` / `data_root`. Returns
    dict(problems=int|None, symbols=int, text=...)."""
    env = dict(os.environ, NVIM_DOCS_FROZEN=frozen_root, NVIM_DOCS_DATA=data_root)
    cmd = [NVIM, "--headless", "-l", os.path.join(HERE, "docs_grep_audit.lua"), name]
    try:
        _rc, out, _e = run_child(cmd, timeout or AUDIT_TIMEOUT, stderr=subprocess.STDOUT,
                                 env=env, cwd=CONFIG)
    except subprocess.TimeoutExpired:
        return dict(problems=None, symbols=0, timeout=True,
                    text="the audit did not finish in %d s" % (timeout or AUDIT_TIMEOUT))
    except OSError as e:
        return dict(problems=None, symbols=0, text=str(e))
    if version is None:
        m = re.search(r"^%s \(frozen\): (\d+) symbols, (\d+) not found by search, (\d+) whose"
                      % re.escape(name), out, re.M)
        if m:
            return dict(problems=int(m.group(2)) + int(m.group(3)), symbols=int(m.group(1)),
                        text=out[-3000:])
    else:
        m = re.search(r"^%s %s: (\d+) symbols, (\d+) not found, (\d+) found but not on their own"
                      % (re.escape(name), re.escape(version)), out, re.M)
        b = re.search(r"index lines that are blank or out of range: (\d+)", out[m.end():] if m else "")
        if m:
            return dict(problems=int(m.group(2)) + int(m.group(3)) + (int(b.group(1)) if b else 0),
                        symbols=int(m.group(1)), text=out[-3000:])
    return dict(problems=None, symbols=0, text=out[-3000:])


def gate_audit(res, new_audit, old_audit_fn, ctx):
    """0 problems, or no more than the live copy has."""
    if "audit" in ctx.gates_skip:
        res["gates"]["audit"] = dict(ok=True, detail="not run (--skip-gates)")
        return True
    new = new_audit()
    if new is None:
        res["audit"] = "n/a (no symbol index)"
        res["gates"]["audit"] = dict(ok=True, detail="no symbol index")
        return True
    if new["problems"] == 0:
        res["audit"] = "pass (%d symbols)" % new["symbols"]
        res["gates"]["audit"] = dict(ok=True, detail=res["audit"])
        return True
    if new["problems"] is None and new.get("timeout"):
        # The audit tool cannot get through this target in time (thousands
        # of names searched one by one): inconclusive, said so in the report.
        res["audit"] = "inconclusive (timed out)"
        res["gates"]["audit"] = dict(ok=True, informational=True, detail=new["text"] +
                                     "; not counted against the update")
        res["notes"].append("search audit timed out: inconclusive")
        return True
    old = old_audit_fn()
    oldp = old["problems"] if old else None
    if new["problems"] is None:
        ok = old is not None and oldp is None
        res["audit"] = "error" + (" (live copy errors too)" if ok else "")
        res["gates"]["audit"] = dict(ok=ok, detail="the audit did not finish: " +
                                     new["text"][-300:].replace("\n", " | "))
        return ok
    if old is None:
        res["audit"] = "%d problems (no live copy to compare)" % new["problems"]
        res["gates"]["audit"] = dict(ok=True, detail=res["audit"], informational=True)
        return True
    ok = oldp is not None and new["problems"] <= oldp
    res["audit"] = "%d problems (live copy: %s)" % (new["problems"], "error" if oldp is None else oldp)
    res["gates"]["audit"] = dict(ok=ok, detail=res["audit"] + "; " +
                                 " | ".join(l for l in new["text"].split("\n")
                                            if l.startswith("  NOT") or l.startswith("  WRONG")
                                            or l.startswith("  BAD"))[:600])
    return ok


# ── the tests gate ──────────────────────────────────────────────────────────

# Test modules that belong to a target as a whole (their names do not carry
# the set's name).
TEST_MODULES = {
    "rbil": ["test_rbil_build"], "glibc": ["test_texinfo_build"],
    "cppreference": ["test_cppreference", "test_cppreference_build"],
    "python": ["test_sphinx_python_build", "test_sphinx_python_golden", "test_sphinx_python_rules"],
    # the module checks kernel and QEMU pages: each provider its own cases
    "linux": ["test_sphinx_kernel_qemu.*.test_*kernel*", "test_sphinx_kernel_qemu.*.test_*_v[0-9]*",
              "test_sphinx_kernel_qemu.KernelDoc.*"],
    "qemu": ["test_sphinx_kernel_qemu.*.test_*qemu*", "test_sphinx_kernel_qemu.Qemu.*"],
    "rust-std": ["test_rustdoc_build"], "lwn-index": ["test_sets_c_lwn"],
    # GDB's Python API, one set per release: the prefilter's own cases (this
    # gate runs on the live library, so the per-page checks of
    # test_gdb_python_docs run after a promotion, not here)
    "gdb-python-18.1": ["test_gdb_python_docs.Prefilter"],
    "gdb-python-17.1": ["test_gdb_python_docs.Prefilter"],
}

_TEST_RUNNER = r"""
import sys, unittest
tests, pats = sys.argv[1], sys.argv[2:]
loader = unittest.TestLoader()
loader.testNamePatterns = pats
suite = loader.discover(tests, pattern="test_*.py", top_level_dir=tests)
def keep(s):
    out = unittest.TestSuite()
    for t in s:
        if isinstance(t, unittest.TestSuite):
            out.addTest(keep(t))
        elif t.id().startswith("unittest.loader._FailedTest."):
            # a test module that does not even import: it counts only when
            # it is one this target asked for (test_rbil_build.*), not when
            # it is another agent's half-written module (test_cmake_docs)
            mod = t.id().rsplit(".", 1)[1]
            if any(p.startswith(mod + ".") for p in pats):
                out.addTest(t)
        elif not t.id().startswith("test_update."):
            out.addTest(t)
    return out
suite = keep(suite)
n = suite.countTestCases()
print("SELECTED %d" % n, flush=True)
if n:
    r = unittest.TextTestRunner(verbosity=1, stream=sys.stderr).run(suite)
    print("RESULT %d %d %d %d" % (r.testsRun, len(r.failures), len(r.errors), len(r.skipped)))
    for t, _tb in (r.failures + r.errors)[:20]:
        print("FAILED " + t.id())
    sys.exit(0 if r.wasSuccessful() else 1)
"""


def test_patterns(name, urls=None):
    """-k patterns that select the tests of a target's fixtures. With
    `urls` (the pages this update changes or adds), only the fixtures of
    those pages: a failing fixture of a page the update leaves as it is fails
    the live copy just the same and is not this update's doing."""
    safe = re.sub(r"\W", "_", name)
    pats = [] if urls is not None else ["*.Set_%s.*" % safe]
    pages = {u.split("#")[0].rstrip("/") for u in urls} if urls is not None else None
    fx = os.path.join(TESTS, "fixtures")
    files = []
    for root, _dirs, fns in os.walk(fx):
        for fn in fns:
            if not fn.endswith(".json"):
                continue
            case = fn[:-5]
            hit = case.startswith(name + "__")
            if not hit:
                try:
                    with open(os.path.join(root, fn), encoding="utf-8") as fh:
                        meta = json.load(fh)
                    hit = isinstance(meta, dict) and meta.get("set") == name
                except (OSError, ValueError):
                    pass
            if hit and pages is not None:
                try:
                    with open(os.path.join(root, fn), encoding="utf-8") as fh:
                        u = (json.load(fh) or {}).get("url") or ""
                except (OSError, ValueError, AttributeError):
                    u = ""
                hit = u.split("#")[0].rstrip("/") in pages
            if hit:
                pats.append("*_" + re.sub(r"\W", "_", case))
                files.append(os.path.join(root, fn))
    for mod in TEST_MODULES.get(name, []):
        pats.append(mod if "*" in mod else mod + ".*")
    return pats, files


def gate_tests(res, name, ctx, urls=None):
    if "tests" in ctx.gates_skip:
        res["gates"]["tests"] = dict(ok=True, detail="not run (--skip-gates)")
        return True
    if not os.path.isdir(TESTS):
        res["gates"]["tests"] = dict(ok=True, detail="no test directory")
        return True
    pats, files = test_patterns(name, urls)
    if not pats:
        res["gates"]["tests"] = dict(ok=True, detail="no fixtures for the pages this update changes")
        return True
    h = hashlib.sha256()
    for d in (HERE, TESTS):
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".py") and fn != "test_update.py":
                h.update(fn.encode() + (file_sha(os.path.join(d, fn)) or "").encode())
    for f in sorted(files):
        base = f[:-5]
        for ext in (".json", ".html", ".md", ".anc"):
            st = file_sha(base + ext)
            h.update((ext + (st or "")).encode())
    h.update(pandoc_version().encode())
    h.update(json.dumps(pats).encode())
    key = h.hexdigest()
    try:
        with open(TESTCACHE, encoding="utf-8") as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}
    hit = cache.get(name)
    if hit and hit.get("key") == key and hit.get("ok"):
        res["gates"]["tests"] = dict(ok=True, detail=hit["detail"] + " (cached)")
        return True
    try:
        rc, out, perr = run_child([sys.executable, "-c", _TEST_RUNNER, TESTS] + pats, 3600, cwd=TESTS)
    except subprocess.TimeoutExpired:
        res["gates"]["tests"] = dict(ok=False, detail="timed out after an hour")
        return False
    m = re.search(r"SELECTED (\d+)", out)
    if not m:
        res["gates"]["tests"] = dict(ok=False, detail="the test runner failed: " +
                                     (perr or "")[-300:].replace("\n", " | "))
        return False
    if int(m.group(1)) == 0:
        detail, ok = "no fixtures for this target", True
    else:
        r = re.search(r"RESULT (\d+) (\d+) (\d+) (\d+)", out)
        ran, fl, er, sk = (int(x) for x in r.groups()) if r else (0, 0, 1, 0)
        ok = rc == 0 and fl == 0 and er == 0
        detail = "%d tests, %d failures, %d errors, %d skipped" % (ran, fl, er, sk)
        if not ok:
            detail += ": " + ", ".join(re.findall(r"^FAILED (\S+)", out, re.M)[:8])
    res["gates"]["tests"] = dict(ok=ok, detail=detail)
    cache[name] = dict(key=key, ok=ok, detail=detail, time=time.time())
    try:
        write_atomic(TESTCACHE, json.dumps(cache, indent=0, sort_keys=True))
    except OSError:
        pass
    return ok


# ── frozen sets ─────────────────────────────────────────────────────────────

class FrozenStage(object):
    """A frozen set's staging directory: .webcache/<sha>.txt|.anc for the
    pages whose output changed (<sha>.anc.none = the live .anc goes), and
    <name>/ for index files and symbols.tsv; records.jsonl remembers what
    each staged page was built from, so an interrupted run resumes."""

    def __init__(self, kind, name):
        self.name = name
        self.dir = os.path.join(STAGE, kind, name)
        self.cache = os.path.join(self.dir, ".webcache")
        self.setdir = os.path.join(self.dir, name)
        os.makedirs(self.cache, exist_ok=True)
        os.makedirs(self.setdir, exist_ok=True)
        self.records = {}
        rp = os.path.join(self.dir, "records.jsonl")
        for line in (read_text(rp, "") or "").split("\n"):
            try:
                k, v = json.loads(line)
                self.records[k] = v
            except ValueError:
                pass
        self._rfh = open(rp, "a", encoding="utf-8")
        self._lock = threading.Lock()

    def record(self, key, rec):
        with self._lock:
            self.records[key] = rec
            self._rfh.write(json.dumps([key, rec]) + "\n")
            self._rfh.flush()

    def close(self):
        self._rfh.close()

    def wipe(self):
        self.close()
        shutil.rmtree(self.dir, ignore_errors=True)


class FrozenView(object):
    """The set as it would be after promotion: staged pages over live ones."""

    def __init__(self, stage, removed=()):
        self.stage = stage
        self.removed = set(removed)

    def txt(self, key, new=True):
        if new:
            if key in self.removed:
                return None
            p = os.path.join(self.stage.cache, key + ".txt")
            if os.path.exists(p):
                return p
        p = os.path.join(WEBCACHE, key + ".txt")
        return p if os.path.exists(p) else None

    def anc_path(self, key, new=True):
        if new:
            if key in self.removed:
                return None
            if os.path.exists(os.path.join(self.stage.cache, key + ".anc.none")):
                return None
            p = os.path.join(self.stage.cache, key + ".anc")
            if os.path.exists(p):
                return p
        p = os.path.join(WEBCACHE, key + ".anc")
        return p if os.path.exists(p) else None

    def anc(self, key, new=True):
        p = self.anc_path(key, new)
        return read_anc(p) if p else {}


def frozen_anchor_breaks(urls, view, new=True, local_html=None):
    """#fragment links inside a frozen set that lead nowhere: (count, examples).
    A fragment the fetched page itself does not define is the site's own
    broken link and is not counted (upstream_lacks)."""
    by_page = {}
    for u in urls:
        if view.txt(sha(u), new):
            by_page.setdefault(u.split("#")[0], []).append(u)
    anc_cache, slug_cache = {}, {}

    def ids(u):
        k = sha(u)
        if k not in anc_cache:
            p = view.anc_path(k, new)
            anc_cache[k] = read_anc(p) if p else None
        return anc_cache[k]

    def slugs(u):
        k = sha(u)
        if k not in slug_cache:
            slug_cache[k] = heading_slugs(read_text(view.txt(k, new), "") or "")
        return slug_cache[k]

    html_ids = {}

    def upstream_lacks(u, frag):
        """The fetched page itself has no element with this id: a link the
        site already ships broken (rustdoc's copy of a std doc linking
        "#method.map" on a type without that method), not one the
        conversion lost. Unknown (no cached HTML) counts as present."""
        k = sha(u.split("#")[0])
        if k not in html_ids:
            # the page as fetched now and, when this run refetched it, as it
            # was before (<cache>.prev): a section upstream removed while
            # another page still links to it is a break this update makes,
            # not a link the site always shipped broken
            got = []
            # (a set read from local files, localhtml= / rustdoclocal=: the
            # file itself; it is not in the HTML cache)
            loc = local_html(u.split("#")[0]) if local_html else None
            if loc is not None:
                got.append(set(re.findall(r'\b(?:id|name)\s*=\s*["\']([^"\']+)["\']', decode(loc))))
            for suffix in ("", ".prev") if loc is None else ():
                data = read_bytes(os.path.join(HTMLCACHE, k[:2], k) + suffix)
                if data is not None:
                    got.append(set(re.findall(r'\b(?:id|name)\s*=\s*["\']([^"\']+)["\']', decode(data))))
            html_ids[k] = got or None
        got = html_ids[k]
        return got is not None and all(frag not in g for g in got)

    def resolves(u, frag):
        frag = urllib.parse.unquote(frag)
        a = ids(u)
        return (a is not None and frag in a) or frag.lower() in slugs(u) or upstream_lacks(u, frag)

    broken, ex = 0, []
    for u in urls:
        p = view.txt(sha(u), new)
        if not p:
            continue
        for m in _LINK_RE.finditer(read_text(p, "") or ""):
            dest = m.group(1)
            if "#" not in dest:
                continue
            page, _, frag = dest.partition("#")
            if not frag:
                continue
            if not page:
                if ids(u) is None:
                    continue        # a page built without anchors: nothing to check
                ok = resolves(u, frag)
            elif re.match(r"https?://", page) and page in by_page:
                if view.txt(sha(dest), new):
                    continue        # a row of its own (a slice)
                cands = by_page[page]
                if all(ids(c) is None for c in cands):
                    continue
                ok = any(resolves(c, frag) for c in cands)
            else:
                continue
            if not ok:
                broken += 1
                if len(ex) < 10:
                    ex.append("%s -> %s" % (u, dest))
    return broken, ex


def upstream_lists(url, recipe, set_page_urls, ctx):
    """Does the set's upstream index still list `url`? -> (True|False|None,
    why). None: cannot tell (no index known, unreachable) - never delete."""
    mine, _ = split_opts(recipe["copts"]) if recipe else ({}, "")
    idx = mine.get("upstream") or (recipe or {}).get("prefix")
    page = url.split("#")[0]
    if not idx:
        return None, "no upstream index known"
    if idx.rstrip("/") == page.rstrip("/"):
        return None, "the page is the upstream index itself"
    f = fetch_ex(idx, refresh=ctx.refresh, delay=ctx.delay)
    if not f.ok or f.data is None:
        return None, "upstream index %s unreachable (%s)" % (idx, f.status)
    html = decode(f.data)
    links = set()
    for href in re.findall(r"""href\s*=\s*["']([^"'#]+)""", html, re.I):
        links.add(urllib.parse.urljoin(idx, href.strip()).rstrip("/"))
    if page.rstrip("/") in links:
        return True, "the upstream index %s still lists it" % idx
    others = {u.split("#")[0].rstrip("/") for u in set_page_urls} - {page.rstrip("/")}
    if not (links & others):
        return None, "%s lists no page of this set (not its index)" % idx
    return False, "gone from the upstream index %s" % idx


def _other_citers(name):
    """sha -> set of other sets citing it (index rows) or providers (titles)."""
    out = collections.defaultdict(set)
    try:
        dirs = os.listdir(DOCS)
    except OSError:
        dirs = []
    for d in dirs:
        if d == name or d.startswith(".") or d in ("books", "rust"):
            continue
        if not os.path.isdir(os.path.join(DOCS, d)):
            continue
        for _t, u in set_urls(d):
            out[sha(u)].add(d)
            out[sha(u.split("#")[0])].add(d)
    for k, (prov, _t) in read_titles().items():
        if prov != name:
            out[k].add(prov)
    return out


def update_set(name, rows, ctx, script=None):
    """The verified update of one frozen set (or, with `script`, of a set a
    build script produces)."""
    res = new_result(name, "script" if script else "set")
    t0 = time.time()
    if not os.path.isdir(os.path.join(DOCS, name)):
        res["status"] = "skipped: not in the library (%s)" % os.path.join(DOCS, name)
        return res
    stage = FrozenStage("script" if script else "set", name)
    bi_path = os.path.join(DOCS, name, ".buildinfo.json")
    bi = load_buildinfo(bi_path)
    nbi = json.loads(json.dumps(bi))
    try:
        if script:
            pages = _script_pages(name, script, stage, ctx, res)
        else:
            pages = _set_pages(name, rows, stage, bi, nbi, ctx, res)
    except Interrupted:
        stage.close()
        res["status"] = "skipped: interrupted"
        return res
    if res["status"].startswith(("kept-old", "skipped")):
        stage.close()
        res["seconds"] = round(time.time() - t0, 1)
        return res
    out = _finish_frozen(name, rows, stage, bi, nbi, pages, ctx, res)
    out["seconds"] = round(time.time() - t0, 1)
    return out


def _set_pages(name, rows, stage, bi, nbi, ctx, res):
    """Fetch and (re)convert every page of a set into its stage. Returns the
    page table {url: info}."""
    index, _folded = collapse_fragments(set_urls(name), rows)
    page_fragments = _page_fragments(index)
    queue = list(index)
    seen = {u.split("#")[0] for _, u in queue}
    # pages an earlier crawl reached: visited again, so one that is gone
    # upstream is noticed even when nothing links to it any more
    for u in bi.get("crawled", []):
        if u.split("#")[0] not in seen:
            seen.add(u.split("#")[0])
            queue.append(("", u))
    crawl_prefixes = set()
    pages = collections.OrderedDict()
    counts = collections.Counter()
    for r in rows:
        mine, _ = split_opts(r["copts"])
        if mine.get("crawl"):
            crawl_prefixes.add(mine["crawl"])
    # A crawl set whose project publishes an inventory: every page the
    # objects.inv lists under the crawl prefix is a page of the set, linked
    # from another page or not (angr's API reference has modules no page
    # links), so the crawl starts from all of them.
    if crawl_prefixes and symbol_source(name, rows) == "inventory":
        base = next((r["prefix"] for r in rows if r["kind"] == "set" and r["prefix"]), None)
        base = INVENTORY_BASE.get(name, base)
        if base:
            f = fetch_ex(urllib.parse.urljoin(base, "objects.inv"), refresh=ctx.refresh, delay=ctx.delay)
            if f.data:
                added = 0
                for _n, k, uri, _d in read_inventory(f.data):
                    u = urllib.parse.urljoin(base, uri.partition("#")[0])
                    if u.endswith(".html") and any(u.startswith(p) for p in crawl_prefixes) and u not in seen:
                        seen.add(u)
                        queue.append(("", u))
                        added += 1
                if added:
                    log("%s: %d more pages from the objects.inv" % (name, added))
    tsids = {}

    def one(item):
        if ctx.interrupted:
            return dict(url=item[1], kind="interrupted")
        title, url = item
        key = sha(url)
        info = dict(url=url, key=key, title=title, kind=None, links=[])
        recipe, why = plan_row(rows, url)
        if recipe is None:
            if why.startswith("SKIPPED"):
                info.update(kind="skipped", reason=why[9:])
            else:
                info.update(kind="failed", reason=why)
            return info
        info["recipe"] = recipe
        if recipe.get("mode") == "pdf" and os.path.exists(os.path.join(WEBCACHE, key + ".txt")) and \
                key not in bi["pages"]:
            # a PDF page made outside this pipeline (pdf_build.sh's XY-cut of
            # a two-column paper, a slide deck with its watermark dropped) is
            # better than plain pdftotext: kept as it is
            info.update(kind="skipped", reason="kept: a PDF page built by pdf_build.sh")
            return info
        mine, _ = split_opts(recipe["copts"])
        f = fetch_ex(fetch_source(recipe, url), refresh=ctx.refresh, delay=ctx.delay)
        info["fetch"] = f.status
        live = os.path.join(WEBCACHE, key + ".txt")
        have_live = os.path.exists(live)
        if f.status in (404, 410):
            info.update(kind="gone", reason="HTTP %d" % f.status)
            return info
        status, data = 200, f.data
        if mine.get("reject") and f.status in (401, 402, 403, 451):
            status, data = f.status, f.ebody or b""
        elif not f.ok:
            if f.status in (401, 403, 451) and not have_live:
                # a site that refuses automated readers (Medium, Oracle's
                # blogs): listed in the set's notes as unfetchable, not a
                # conversion failure; a page it already has is kept
                info.update(kind="skipped", reason="unfetchable: HTTP %d (read it in a browser)" % f.status)
                return info
            if data is None or not f.network:
                # a server error is a failed page (it keeps its live copy);
                # a network error is not the page's fault
                info.update(kind="neterr" if f.network else "failed",
                            reason="%s" % (f.error or f.status))
                return info
            info["stale"] = True          # the cached HTML stands in
        hh = html_hash(data)
        ts = toolset(recipe)
        tid = ts_id(ts)
        with _run_lock:
            tsids[tid] = ts
        rec = bi["pages"].get(key)
        rec_ts = bi["toolsets"].get(rec[1]) if rec and len(rec) > 1 else None
        if mine.get("crawl") or crawl_prefixes:
            pass
        if not ctx.force and have_live and rec and rec[0] == hh and rec_ts == ts:
            info.update(kind="unchanged", rec=rec)
            if crawl_prefixes:
                info["links"] = re.findall(r"\]\((https?://[^)\s]+)\)", read_text(live, ""))
            return info
        sp = os.path.join(stage.cache, key + ".txt")
        srec = stage.records.get(key)
        md = anchors = None
        aw = None
        if srec and srec[0] == hh and srec[1] == tid and not ctx.force and \
                (os.path.exists(sp) or srec[4] in ("same",)):
            # converted by an earlier, interrupted or dry run: reuse it
            if os.path.exists(sp):
                md = read_text(sp)
                ap = os.path.join(stage.cache, key + ".anc")
                anchors = [l.split("\t") for l in (read_text(ap, "") or "").split("\n") if "\t" in l]
            else:
                md = read_text(live)
                anchors = [l.split("\t") for l in (read_text(live[:-4] + ".anc", "") or "").split("\n")
                           if "\t" in l]
            aw = srec[2]
        if md is None:
            try:
                cinfo = {}
                md, anchors = convert_fetched(title, url, data, status, recipe,
                                          page_fragments, True, cinfo)
                aw = cinfo.get("article_words")
                if aw == 0:
                    # the article is filled in by script (a JS-only page):
                    # unfetchable, listed in the set's notes
                    if have_live:
                        raise ConvertError("the article element is empty (0 words)")
                    raise SkipPage("unfetchable: the article is empty without JavaScript")
            except SkipPage as e:
                info.update(kind="skipped", reason=str(e))
                return info
            except Exception as e:
                info.update(kind="failed", reason=str(e)[:500])
                return info
        anchors = clamp_anchors(anchors, md)
        w = md_words(md)
        info["new_rec"] = [hh, tid, aw, w]
        info["aw_new"], info["w_new"] = aw, w
        if crawl_prefixes:
            info["links"] = re.findall(r"\]\((https?://[^)\s]+)\)", md)
        old = read_text(live) if have_live else None
        old_anc = read_text(live[:-4] + ".anc", "") if have_live else ""
        if old == md and (old_anc or "") == anc_text(anchors):
            info["kind"] = "same"
            for ext in (".txt", ".anc", ".anc.none"):
                p = os.path.join(stage.cache, key + ext)
                if os.path.exists(p):
                    os.remove(p)
            stage.record(key, [hh, tid, aw, w, "same"])
            return info
        write_atomic(sp, md)
        apath = os.path.join(stage.cache, key + ".anc")
        none = apath + ".none"
        if anchors:
            write_atomic(apath, anc_text(anchors))
            if os.path.exists(none):
                os.remove(none)
        else:
            if os.path.exists(apath):
                os.remove(apath)
            open(none, "w").close()
        info["kind"] = "changed" if have_live else "new"
        if old is not None:
            info["w_old"] = (rec[3] if rec and len(rec) > 3 and rec[0] else None) or md_words(old)
            info["aw_old"] = rec[2] if rec and len(rec) > 2 else None
        stage.record(key, [hh, tid, aw, w, info["kind"]])
        return info

    done_n = 0
    total = len(queue)
    with cf.ThreadPoolExecutor(max_workers=ctx.jobs) as ex:
        while queue:
            batch, queue = queue, []
            for info in ex.map(one, batch):
                if info["kind"] == "interrupted":
                    continue
                pages[info["url"]] = info
                counts[info["kind"]] += 1
                done_n += 1
                if done_n % 100 == 0:
                    log("  %s: %d / %d" % (name, done_n, total))
                    progress(target=name, phase="pages", done=done_n, total=total)
                for l in info.get("links", []):
                    l0 = l.split("#")[0]
                    if any(l0.startswith(p) for p in crawl_prefixes) and l0 not in seen and \
                            not re.search(r"\.(png|jpe?g|gif|svg|pdf|zip|gz)$", l0):
                        seen.add(l0)
                        queue.append(("", l0))
                        total += 1
    ctx.check()
    nbi["toolsets"].update(tsids)
    indexed = {u for _t, u in index}
    nbi["crawled"] = sorted(u for u, p in pages.items() if u not in indexed
                            and p["kind"] not in ("gone", "failed", "skipped"))
    res["fetch"] = dict(counts)
    attempted = sum(1 for p in pages.values() if p.get("fetch") not in (None, "cached", "fresh"))
    neterr = sum(1 for p in pages.values() if p["kind"] == "neterr" or
                 (p.get("stale") and p.get("fetch") in ("error", "offline")))
    if attempted and neterr == attempted:
        res["status"] = "kept-old: offline"
        res["notes"].append("no page could be fetched (%d network failures)" % neterr)
    return pages


def _script_pages(name, script, stage, ctx, res):
    """Run a set's own build script into its stage (pre-seeded with the live
    pages, so the script's incremental build rebuilds only what changed)."""
    path = os.path.join(HERE, script)
    src = read_text(path, "") or ""
    if "--dest" not in src:
        res["status"] = "skipped: %s cannot write elsewhere (no --dest)" % script
        return {}
    dest = os.path.join(stage.dir, "dest")
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(os.path.join(dest, ".webcache"))
    os.makedirs(os.path.join(dest, name))
    index = set_urls(name)
    for fn in index_files(name):
        shutil.copy2(os.path.join(DOCS, name, fn), os.path.join(dest, name, fn))
    for _t, u in index:
        for ext in (".txt", ".anc"):
            p = os.path.join(WEBCACHE, sha(u) + ext)
            if os.path.exists(p):
                _link_or_copy(p, os.path.join(dest, ".webcache", sha(u) + ext))
    cmd = [sys.executable, path, "--dest", dest, "--jobs", str(ctx.jobs)]
    if ctx.force:
        cmd.append("--force")
    log("%s: running %s" % (name, " ".join(os.path.basename(c) for c in cmd[1:3])))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    err_lines = []
    try:
        for line in proc.stderr:
            err_lines.append(line.rstrip("\n"))
            m = re.search(r"\[(\d+)/(\d+)\]", line)
            if m:
                progress(target=name, phase="pages", done=int(m.group(1)), total=int(m.group(2)))
            if ctx.interrupted:
                proc.terminate()
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    ctx.check()
    last = next((l for l in reversed(err_lines) if "pages built" in l), "")
    m = re.search(r"(\d+) pages built, (\d+) up to date, (\d+) failed", last)
    res["notes"].append("%s: %s" % (script, last or "(no summary line)"))
    res["failed_pages"] = [l[5:] for l in err_lines if l.startswith("FAIL ")][:50]
    if not os.path.exists(os.path.join(dest, name, "index.tsv")):
        res["status"] = "kept-old: conversion"
        res["gates"]["conversion"] = dict(ok=False, detail="the script wrote no index (exit %d): %s"
                                          % (proc.returncode, " | ".join(err_lines[-3:])))
        return {}
    # The page table: every row of the new index, compared with the live copy.
    pages = collections.OrderedDict()
    new_index = set_urls(name, dest)
    for title, u in new_index:
        key = sha(u)
        sp = os.path.join(dest, ".webcache", key + ".txt")
        live = os.path.join(WEBCACHE, key + ".txt")
        info = dict(url=u, key=key, title=title, kind="unchanged", links=[])
        if not os.path.exists(sp):
            info.update(kind="failed", reason="not built")
        elif os.path.exists(live) and same_file(sp, live) and \
                (same_file(sp[:-4] + ".anc", live[:-4] + ".anc") or
                 not (os.path.exists(sp[:-4] + ".anc") or os.path.exists(live[:-4] + ".anc"))):
            pass
        else:
            md = read_text(sp, "")
            info["kind"] = "changed" if os.path.exists(live) else "new"
            shutil.copy2(sp, os.path.join(stage.cache, key + ".txt"))
            if os.path.exists(sp[:-4] + ".anc"):
                shutil.copy2(sp[:-4] + ".anc", os.path.join(stage.cache, key + ".anc"))
            else:
                open(os.path.join(stage.cache, key + ".anc.none"), "w").close()
            info["w_new"] = md_words(md)
            if os.path.exists(live):
                info["w_old"] = md_words(read_text(live, ""))
        pages[u] = info
    # Rows the script's index no longer has: its source (a pinned archive)
    # does not list them, so they go.
    new_urls = {u for _t, u in new_index}
    for _t, u in index:
        if u not in new_urls:
            pages[u] = dict(url=u, key=sha(u), title=_t, kind="gone", reason="not in the source",
                            confirmed=True, links=[])
    for fn in index_files(name, dest):
        shutil.copy2(os.path.join(dest, name, fn), os.path.join(stage.setdir, fn))
    if m and int(m.group(3)) and not res["failed_pages"]:
        res["failed_pages"] = ["%s pages failed" % m.group(3)]
    res["script_failed"] = int(m.group(3)) if m else (0 if proc.returncode == 0 else 1)
    return pages


def _finish_frozen(name, rows, stage, bi, nbi, pages, ctx, res):
    """Removals, indexes, symbols, gates and promotion of a frozen set."""
    script = res["kind"] == "script"
    index, folded = (set_urls(name), {}) if script else collapse_fragments(set_urls(name), rows)
    indexed = {u for _t, u in index}
    # per-anchor copies an older build cached for rows now served by their page
    folded_keys = [sha(u) for u in folded
                   if os.path.exists(os.path.join(WEBCACHE, sha(u) + ".txt"))
                   and pages.get(folded[u], {}).get("kind") in ("changed", "new", "same", "unchanged")]
    res["folded_copies"] = len(folded_keys)
    # ── what disappeared upstream
    gone = [p for p in pages.values() if p["kind"] == "gone"]
    removed = []
    linked = set()
    for p in pages.values():
        for l in p.get("links", []):
            linked.add(l.split("#")[0])
    for p in gone:
        u = p["url"]
        if p.get("confirmed"):
            removed.append(u)
        elif u not in indexed:            # a crawled page
            if u.split("#")[0] in linked:
                res["kept_pages"].append("%s: %s, but pages of the set still link it" % (u, p["reason"]))
            else:
                removed.append(u)
        else:
            lists, why = upstream_lists(u, p.get("recipe") or recipe_for(rows, u), indexed, ctx)
            if lists is False:
                removed.append(u)
            else:
                res["kept_pages"].append("%s: %s; kept (%s)" % (u, p["reason"], why))
    res["removed_pages"] = removed
    removed_keys = {sha(u) for u in removed}
    # ── index files without the removed rows
    index_changes = {}
    for fn in index_files(name, stage.setdir if script else None) if script else index_files(name):
        live_txt = read_text(os.path.join(DOCS, name, fn), "") or ""
        src_txt = read_text(os.path.join(stage.setdir, fn)) if script else live_txt
        src_txt = src_txt if src_txt is not None else live_txt
        keep = []
        for line in src_txt.split("\n"):
            cols = line.split("\t")
            if len(cols) >= 2 and cols[-1] in removed:
                continue
            keep.append(line)
        new_txt = "\n".join(keep)
        if new_txt != live_txt:
            index_changes[fn] = new_txt
    new_index = [(t, u) for t, u in (set_urls(name, os.path.dirname(stage.setdir)) if script else index)
                 if u not in removed]
    removed_keys |= set(folded_keys)
    view = FrozenView(stage, removed_keys)
    # ── titles of crawled pages
    extras = [u for u, p in pages.items() if u not in indexed and p["kind"] in
              ("changed", "new", "same", "unchanged") and u not in removed]
    titles_add = {}
    for u in extras:
        t = view.txt(sha(u))
        if t:
            titles_add[sha(u)] = (name, page_title(read_text(t, ""), u, _titlesub(rows, u)))
    live_titles = read_titles()
    titles_changed = any(live_titles.get(k) != v for k, v in titles_add.items()) or \
        any(k in live_titles and live_titles[k][0] == name for k in removed_keys)
    # ── symbols
    kind = symbol_source(name, rows)
    sym_live = os.path.join(DOCS, name, "symbols.tsv")
    old_syms = [l for l in (read_text(sym_live, "") or "").split("\n") if l.strip()]
    new_sym_text = None
    if kind:
        try:
            upstream_syms = set()
            syms = compute_symbols(name, kind, new_index, lambda u: view.txt(sha(u)) is not None,
                                   lambda u: view.anc(sha(u)), rows, ctx.refresh, ctx.delay,
                                   upstream_syms,
                                   text=lambda u: read_text(view.txt(sha(u)) or "", ""))
        except Exception as e:
            syms = None
            res["notes"].append("symbols: %s" % e)
        if syms is None:
            res["notes"].append("symbols: objects.inv unavailable; symbols.tsv kept")
        else:
            new_sym_text = symbols_text(syms)
            res["symbols_before"], res["symbols_after"] = len(old_syms), len(syms)
    sym_changed = new_sym_text is not None and new_sym_text != "".join(l + "\n" for l in old_syms)
    # ── counts
    by = collections.defaultdict(list)
    for p in pages.values():
        by[p["kind"]].append(p)
    res["built"] = sum(len(by[k]) for k in ("changed", "new", "same", "unchanged"))
    res["added"] = len(by["new"])
    res["changed"] = len(by["changed"])
    res["removed"] = len(removed)
    res["skipped"] = len(by["skipped"])
    res["skipped_pages"] = ["%s: %s" % (p["url"], p["reason"]) for p in by["skipped"]][:50]
    failed = by["failed"] + by["neterr"]
    if not script:
        res["failed_pages"] = ["%s: %s" % (p["url"], p.get("reason")) for p in failed][:100]
    res["failed"] = len(failed) if not script else max(len(by["failed"]), res.get("script_failed", 0))
    res["changed_pages"] = [p["url"] for p in by["changed"]][:200]
    res["added_pages"] = [p["url"] for p in by["new"]][:200]
    res["kept"] = len(failed) + len([p for p in gone if p["url"] not in removed])
    records_changed = any(p.get("new_rec") and p.get("new_rec") != bi["pages"].get(p["key"])
                          for p in pages.values())
    changed_pages = by["changed"] + by["new"]
    anything = bool(changed_pages or removed or index_changes or sym_changed or titles_changed
                    or folded_keys)
    res["_folded_keys"] = folded_keys
    # explicit skips, for :DocsCheck's integrity pass
    for p in by["skipped"]:
        nbi["skipped"][p["key"]] = p["reason"]
    for p in pages.values():
        if p["kind"] in ("changed", "new", "same", "unchanged") and p["key"] in nbi["skipped"]:
            del nbi["skipped"][p["key"]]
    if not anything:
        res["status"] = "unchanged"
        for g in ("conversion", "content", "lint", "symbols", "anchors", "audit", "tests"):
            res["gates"].setdefault(g, dict(ok=True, detail="nothing changed"))
        if not script and (records_changed or nbi["skipped"] != bi["skipped"]) and not ctx.dry_run:
            for p in pages.values():
                if p.get("new_rec"):
                    nbi["pages"][p["key"]] = p["new_rec"]
            with ctx.promote_lock:
                ctx.backup.begin(name)
                promote_text(ctx.backup, name, "frozen", os.path.join(name, ".buildinfo.json"),
                             buildinfo_text(nbi))
                ctx.backup.end(name)
        _conversion_gate(res, failed, by, res["built"] + len(failed), script)
        if not res["gates"]["conversion"]["ok"]:
            res["status"] = "kept-old: conversion"
        stage.wipe() if not ctx.dry_run else stage.close()
        return res
    # ── gates
    n_pages = res["built"] + len(failed)
    oks = []
    # content: per page shrink (shrunk pages keep their live copy)
    shrunk = []
    for p in by["changed"]:
        aw_old = p.get("aw_old")
        if not aw_old and p.get("w_old") and p.get("aw_new") and p.get("w_new", 0) < 0.7 * p["w_old"]:
            prev = os.path.join(HTMLCACHE, sha(fetch_source(p["recipe"], p["url"]))[:2],
                                sha(fetch_source(p["recipe"], p["url"]))) + ".prev" if p.get("recipe") else None
            if prev and os.path.exists(prev):
                r = p["recipe"]
                sel = r["selector"].replace("{fragment}", p["url"].partition("#")[2])
                aw_old = article_words(decode(read_bytes(prev)), r["mode"],
                                       sel.split(" || ") if sel else SPHINX_SELECTORS,
                                       p["url"].partition("#")[0], r["copts"])
        if shrank(p.get("w_old"), p.get("w_new", 0), aw_old, p.get("aw_new")):
            shrunk.append(p)
    for p in shrunk:
        for ext in (".txt", ".anc", ".anc.none"):
            q = os.path.join(stage.cache, p["key"] + ext)
            if os.path.exists(q):
                os.remove(q)
        res["shrunk_pages"].append("%s: %s -> %s words" % (p["url"], p.get("w_old"), p.get("w_new")))
        res["failed_pages"].append("%s: shrank from %s to %s words (kept the old copy)" % (
            p["url"], p.get("w_old"), p.get("w_new")))
    res["failed"] += len(shrunk)
    res["kept"] += len(shrunk)
    ok_conv = _conversion_gate(res, failed, by, n_pages, script, len(shrunk))
    oks.append(ok_conv)
    tot_old = tot_new = 0
    for p in pages.values():
        if p["kind"] not in ("changed", "new", "same", "unchanged") or p["url"] in removed:
            continue
        lp = os.path.join(WEBCACHE, p["key"] + ".txt")
        np_ = view.txt(p["key"])
        if os.path.exists(lp):
            ow = p.get("w_old") if p["kind"] == "changed" else None
            ow = ow if ow is not None else (bi["pages"].get(p["key"], [None] * 4)[3]
                                            if len(bi["pages"].get(p["key"], [])) > 3 else None)
            tot_old += ow if ow is not None else md_words(read_text(lp, ""))
        if np_:
            if np_ == lp and p["kind"] in ("unchanged", "same"):
                tot_new += tot_old and (ow if ow is not None else 0) or md_words(read_text(np_, ""))
            else:
                tot_new += md_words(read_text(np_, ""))
    grew = ["%s: %s -> %s words" % (p["url"], p.get("w_old"), p.get("w_new")) for p in by["changed"]
            if p.get("w_old") and p["w_old"] >= 50 and p.get("w_new", 0) > 3 * p["w_old"]]
    if grew:
        res["notes"].append("%d pages grew more than 3x (check for duplicated content, e.g. a "
                            "#fragment row that now holds the whole page): %s" % (len(grew), "; ".join(grew[:5])))
    # Rows naming sections of one page (#fragment) that now all hold the same
    # text, where the live copies differed: the slicing broke and every row
    # would show the whole page.
    groups = collections.defaultdict(list)
    for p in pages.values():
        if "#" in p["url"] and p["kind"] in ("changed", "new", "same", "unchanged") and p not in shrunk:
            groups[p["url"].split("#")[0]].append(p)
    dup = []
    for pg, ps in groups.items():
        if len(ps) < 2:
            continue
        new_txt = {hashlib.sha256((read_text(view.txt(p["key"]), "") or "").encode()).hexdigest() for p in ps}
        old_txt = {hashlib.sha256((read_text(os.path.join(WEBCACHE, p["key"] + ".txt"), "") or "").encode()).hexdigest()
                   for p in ps if os.path.exists(os.path.join(WEBCACHE, p["key"] + ".txt"))}
        if len(new_txt) < len(ps) / 2.0 and len(old_txt) > len(new_txt):
            dup.append("%s: %d rows, %d distinct texts (live copy: %d)" % (pg, len(ps), len(new_txt), len(old_txt)))
    content_ok = (len(failed) + len(shrunk) <= _budget(n_pages) or not shrunk) and \
        (tot_old == 0 or tot_new >= 0.9 * tot_old) and not dup
    res["gates"]["content"] = dict(
        ok=content_ok, detail="%d pages shrank below 70%%; set %d -> %d words%s%s" % (
            len(shrunk), tot_old, tot_new,
            "" if tot_old == 0 or tot_new >= 0.9 * tot_old else " (below 90%)",
            ("; #fragment rows collapsed into one text: " + "; ".join(dup[:5])) if dup else ""))
    oks.append(content_ok)
    # lint on the staged pages
    staged = [p for p in changed_pages if p not in shrunk]
    pairs = []
    for p in staged:
        sp = os.path.join(stage.cache, p["key"] + ".txt")
        lp = os.path.join(WEBCACHE, p["key"] + ".txt")
        plain = bool(p.get("recipe") and p["recipe"]["mode"] == "text")
        pairs.append((p["url"], lp if os.path.exists(lp) else None, sp, plain))
    oks.append(gate_lint(res, pairs, ctx.jobs, ctx.accept_lint.get(name)))
    # symbols
    if new_sym_text is not None and old_syms:
        # A symbol that is gone is EXPLAINED when upstream no longer has it
        # (its page was removed, the new objects.inv / index lacks it); one
        # that upstream still lists but the build lost is UNEXPLAINED, and
        # only a sanity cap of 2% of those is tolerated.
        def rows_of(lines):
            out = []
            for r in lines:
                f = r.split("\t")
                if len(f) >= 4 and f[3].isdigit():
                    out.append((f[0], f[2], int(f[3]), f[1]))
            return out
        up_pages = {(n, pg) for n, pg in upstream_syms}
        lost_up, lost_build = classify_symbol_loss(
            rows_of(old_syms), rows_of(new_sym_text.split("\n")),
            lambda n, pg: (n, pg.split("#")[0]) in up_pages,
            lambda pg: None if sha(pg) in removed_keys or not view.txt(sha(pg))
            else read_text(view.txt(sha(pg)), ""))
        ok = len(lost_build) <= 0.02 * len(old_syms)
        res["symbols_removed_upstream"] = lost_up[:200]
        res["symbols_lost"] = lost_build[:200]
        res["gates"]["symbols"] = dict(ok=ok, detail="%d -> %d rows; %d removed upstream%s" % (
            len(old_syms), res["symbols_after"], len(lost_up),
            ("; %d lost by the build although upstream lists them: %s" % (
                len(lost_build), ", ".join(lost_build[:10]))) if lost_build else ""))
    else:
        ok = True
        res["gates"]["symbols"] = dict(ok=True, detail="no symbol index" if not kind else
                                       "%s rows (new index)" % res["symbols_after"])
    oks.append(ok)
    # anchors
    all_urls = [u for _t, u in new_index] + extras
    def local_html(u):
        r, _w = plan_row(rows, u)
        src = fetch_source(r, u) if r else u
        if not src.startswith(("file+", "rdoc+")):
            return None
        f = fetch_ex(src, refresh=False)
        return f.data if f.ok else None
    nb, ex = frozen_anchor_breaks(all_urls, view, True, local_html)
    ob, _ = frozen_anchor_breaks([u for _t, u in index] + [u for u in pages if u not in indexed], view, False,
                                 local_html)
    ok = nb <= ob
    res["gates"]["anchors"] = dict(ok=ok, detail="%d broken #fragment links (live copy: %d)%s" % (
        nb, ob, ("; " + "; ".join(ex[:5])) if nb and not ok else ""))
    oks.append(ok)
    # audit and tests: only when the cheap gates passed
    if all(oks):
        stage_syms = os.path.join(stage.setdir, "symbols.tsv")
        if new_sym_text is not None:
            if new_sym_text:
                write_atomic(stage_syms, new_sym_text)
            elif os.path.exists(stage_syms):
                os.remove(stage_syms)
        for fn, txt in index_changes.items():
            write_atomic(os.path.join(stage.setdir, fn), txt)

        def audit_for(new):
            have_syms = (new_sym_text if new else "".join(old_syms)) if (new_sym_text is not None or not new) \
                else "".join(l + "\n" for l in old_syms)
            if not have_syms:
                return None
            root = os.path.join(stage.dir, "audit-new" if new else "audit-old")
            shutil.rmtree(root, ignore_errors=True)
            os.makedirs(os.path.join(root, "frozen", ".webcache"))
            os.makedirs(os.path.join(root, "data"))
            sd = os.path.join(root, "frozen", name)
            os.makedirs(sd)
            for fn in index_files(name):
                txt = index_changes.get(fn) if new and fn in index_changes else \
                    read_text(os.path.join(DOCS, name, fn), "")
                write_atomic(os.path.join(sd, fn), txt)
            write_atomic(os.path.join(sd, "symbols.tsv"), have_syms if new else
                         "".join(l + "\n" for l in old_syms))
            urls = all_urls if new else [u for _t, u in index] + [u for u in pages if u not in indexed]
            tit = {}
            for u in urls:
                for k in {sha(u), sha(u.split("#")[0])}:
                    p = view.txt(k, new)
                    if p:
                        _link_or_copy(p, os.path.join(root, "frozen", ".webcache", k + ".txt"))
                        a = view.anc_path(k, new)
                        if a:
                            _link_or_copy(a, os.path.join(root, "frozen", ".webcache", k + ".anc"))
                if u not in indexed and sha(u) in (titles_add if new else live_titles):
                    tit[sha(u)] = (titles_add if new else live_titles)[sha(u)]
            if tit:
                write_atomic(os.path.join(root, "frozen", ".webcache", "titles.tsv"), titles_text(tit))
            r = run_audit(name, os.path.join(root, "frozen"), os.path.join(root, "data"))
            shutil.rmtree(root, ignore_errors=True)
            return r
        progress(target=name, phase="audit")
        oks.append(gate_audit(res, lambda: audit_for(True),
                              lambda: audit_for(False) if old_syms else None, ctx))
        progress(target=name, phase="tests")
        oks.append(gate_tests(res, name, ctx, [p["url"] for p in staged]))
    else:
        res["gates"]["audit"] = dict(ok=True, detail="not run (an earlier gate failed)", skipped=True)
        res["gates"]["tests"] = dict(ok=True, detail="not run (an earlier gate failed)", skipped=True)
    failing = [g for g in ("conversion", "content", "lint", "symbols", "anchors", "audit", "tests")
               if not res["gates"].get(g, {}).get("ok", True)]
    if failing:
        res["status"] = "kept-old: " + ", ".join(failing)
        stage.close()
        return res
    res["status"] = "updated"
    res["changed"] = len([p for p in by["changed"] if p not in shrunk])
    res["changed_pages"] = [p["url"] for p in by["changed"] if p not in shrunk][:200]
    if ctx.dry_run:
        stage.close()
        return res
    # ── promote
    for p in pages.values():
        if p.get("new_rec") and p not in shrunk and p["kind"] in ("changed", "new", "same", "unchanged"):
            nbi["pages"][p["key"]] = p["new_rec"]
    for k in removed_keys:
        nbi["pages"].pop(k, None)
        nbi["skipped"].pop(k, None)
    nbi["crawled"] = [u for u in nbi.get("crawled", []) if u not in removed]
    _promote_frozen(name, stage, staged, removed, index_changes, new_sym_text if sym_changed else None,
                    titles_add, removed_keys, nbi, ctx, res)
    stage.wipe()
    return res


def _conversion_gate(res, failed, by, n_pages, script, shrunk=0):
    if script:
        nf = res.get("script_failed", 0)
    else:
        nf = len(by["failed"])
    net = len(by["neterr"])
    b = _budget(n_pages)
    ok = nf + shrunk <= b
    res["gates"]["conversion"] = dict(ok=ok, detail="%d failed%s of %d pages (budget %d)%s" % (
        nf, (" + %d shrunk" % shrunk) if shrunk else "", n_pages, b,
        ("; %d network errors kept their old copy" % net) if net else ""))
    return ok


# media=SET (webextract clean opt): during an update the pictures a page
# references are written into MEDIA_POOL/<set>/media/ (DOCS_MEDIA_ROOT),
# never into the live library; the ones the promoted pages reference are
# promoted beside the set (Resources/docs/<set>/media/), backed up like the
# pages. The pool persists, so a page converted from the conversion cache
# still finds its picture.
MEDIA_POOL = os.path.join(STAGE, "media-pool")
_MEDIA_REF = re.compile(r"!\[[^\]]*\]\(media/([\w.+-]+)\)")


def _promote_media(bk, name, staged, stage, res):
    want = set()
    for p in staged:
        sp = os.path.join(stage.cache, p["key"] + ".txt")
        if os.path.exists(sp):
            want.update(_MEDIA_REF.findall(read_text(sp, "") or ""))
    missing = []
    for f in sorted(want):
        rel = os.path.join(name, "media", f)
        src = os.path.join(MEDIA_POOL, name, "media", f)
        if os.path.exists(os.path.join(DOCS, rel)):
            continue
        if os.path.exists(src):
            promote_file(bk, name, "frozen", rel, src)
            res.setdefault("media_added", []).append(f)
        else:
            missing.append(f)
    if missing:
        res["notes"].append("media: %d referenced picture(s) not downloaded: %s" % (
            len(missing), ", ".join(missing[:5])))


def _promote_frozen(name, stage, staged, removed, index_changes, sym_text, titles_add,
                    removed_keys, nbi, ctx, res):
    bk = ctx.backup
    with ctx.promote_lock:
        bk.begin(name)
        progress(target=name, phase="promote")
        for p in staged:
            k = p["key"]
            sp = os.path.join(stage.cache, k + ".txt")
            if not os.path.exists(sp):
                continue
            promote_file(bk, name, "frozen", os.path.join(".webcache", k + ".txt"), sp)
            ap = os.path.join(stage.cache, k + ".anc")
            if os.path.exists(ap):
                promote_file(bk, name, "frozen", os.path.join(".webcache", k + ".anc"), ap)
            elif os.path.exists(ap + ".none"):
                delete_live(bk, name, "frozen", os.path.join(".webcache", k + ".anc"))
        _promote_media(bk, name, staged, stage, res)
        # removed pages: every trace, unless another set still cites the page
        if removed:
            citers = _other_citers(name)
            for u in removed:
                k = sha(u)
                if citers.get(k):
                    res["notes"].append("%s: row removed; page kept (also in %s)" % (
                        u, ", ".join(sorted(citers[k]))))
                    continue
                for ext in (".txt", ".anc"):
                    delete_live(bk, name, "frozen", os.path.join(".webcache", k + ext))
                hk = sha(u.split("#")[0])
                for suffix in ("", ".json", ".prev"):
                    try:
                        os.remove(os.path.join(HTMLCACHE, hk[:2], hk) + suffix)
                    except OSError:
                        pass
        # per-anchor copies of rows their page now serves (collapse_fragments)
        for k in res.pop("_folded_keys", []):
            for ext in (".txt", ".anc"):
                delete_live(bk, name, "frozen", os.path.join(".webcache", k + ext))
        for fn, txt in sorted(index_changes.items()):
            promote_text(bk, name, "frozen", os.path.join(name, fn), txt)
        if sym_text is not None:
            if sym_text:
                promote_text(bk, name, "frozen", os.path.join(name, "symbols.tsv"), sym_text)
            else:
                delete_live(bk, name, "frozen", os.path.join(name, "symbols.tsv"))
        with titles_lock():
            rows = read_titles()
            before = dict(rows)
            rows.update(titles_add)
            for k in removed_keys:
                if k in rows and rows[k][0] == name:
                    del rows[k]
            if rows != before:
                promote_text(bk, name, "frozen", os.path.join(".webcache", "titles.tsv"), titles_text(rows))
        promote_text(bk, name, "frozen", os.path.join(name, ".buildinfo.json"), buildinfo_text(nbi))
        bk.end(name)
        res["promoted"] = True


# ── trees: sites and books ──────────────────────────────────────────────────

def tree_files(top, exts=None):
    out = {}
    if not os.path.isdir(top):
        return out
    for root, dirs, fns in os.walk(top):
        dirs[:] = [d for d in dirs if not d.startswith(".")] if exts else dirs
        for fn in fns:
            rel = os.path.relpath(os.path.join(root, fn), top)
            if exts is None or fn.endswith(exts):
                out[rel] = os.path.join(root, fn)
    return out


def tree_anchor_breaks(top, md_ext=(".md",)):
    """#fragment links between the files of a tree that lead nowhere."""
    files = tree_files(top, md_ext)
    anc_cache, slug_cache = {}, {}
    broken, ex = 0, []

    def resolves(rel, frag):
        if rel not in anc_cache:
            a = os.path.join(top, os.path.splitext(rel)[0] + ".anc")
            anc_cache[rel] = read_anc(a) if os.path.exists(a) else None
            slug_cache[rel] = None
        frag = urllib.parse.unquote(frag)
        if anc_cache[rel] is not None and frag in anc_cache[rel]:
            return True
        if slug_cache[rel] is None:
            slug_cache[rel] = heading_slugs(read_text(os.path.join(top, rel), "") or "")
        return frag.lower() in slug_cache[rel]

    for rel, path in files.items():
        here = os.path.dirname(rel)
        for m in _LINK_RE.finditer(read_text(path, "") or ""):
            dest = m.group(1)
            if re.match(r"[a-z][a-z0-9+.-]*:", dest, re.I):
                continue
            pth, _, frag = dest.partition("#")
            pth = urllib.parse.unquote(pth)
            target = os.path.normpath(os.path.join(here, pth)) if pth else rel
            if not target.endswith(md_ext):
                continue
            if target not in files:
                broken += 1
                if len(ex) < 10:
                    ex.append("%s -> %s (no such file)" % (rel, dest))
                continue
            if frag and not resolves(target, frag):
                broken += 1
                if len(ex) < 10:
                    ex.append("%s -> %s" % (rel, dest))
    return broken, ex


def _promote_tree(bk, target, root, base, new_dir, removed, ctx, res, move=True):
    """Move every file of new_dir that differs over base/, pages first and
    the index files last, then delete what upstream dropped."""
    files = tree_files(new_dir)
    files.pop(".docsupdate", None)
    files.pop(".stage-records.jsonl", None)
    ordered = sorted(r for r in files if os.path.basename(r) not in SPECIAL_LAST + (".complete", "SUMMARY.md"))
    ordered += sorted(r for r in files if os.path.basename(r) in (".complete", "SUMMARY.md") and r not in ordered)
    ordered += [r for s in SPECIAL_LAST for r in sorted(files) if os.path.basename(r) == s]
    n = 0
    for rel in ordered:
        if promote_file(bk, target, root, os.path.join(base, rel), files[rel], move=move):
            n += 1
    for rel in sorted(removed):
        if delete_live(bk, target, root, os.path.join(base, rel)):
            n += 1
    return n


def tree_gates(res, live_dir, new_dir, changed, added, removed, failed_n, n_pages, ctx,
               md_ext=(".md",), plain_ext=(".txt",), symbols=False, audit=None, test_name=None):
    """Gates of a site version or a book. changed/added: rel paths of pages."""
    oks = []
    b = _budget(n_pages)
    shrunk = []
    for rel in changed:
        ow = md_words(read_text(os.path.join(live_dir, rel), "") or "")
        nw = md_words(read_text(os.path.join(new_dir, rel), "") or "")
        rec_old = res.get("_aw_old", {}).get(rel)
        rec_new = res.get("_aw_new", {}).get(rel)
        if shrank(ow, nw, rec_old, rec_new):
            shrunk.append((rel, ow, nw))
    res["shrunk_pages"] = ["%s: %d -> %d words" % s for s in shrunk[:100]]
    # a page that shrank keeps its live copy: put it back in the staged
    # tree now, so every later gate (anchors, audit) sees what would land
    for rel, ow, nw in shrunk:
        base = os.path.splitext(rel)[0]
        for ext in (os.path.splitext(rel)[1], ".anc"):
            lq, q = os.path.join(live_dir, base + ext), os.path.join(new_dir, base + ext)
            if os.path.exists(q):
                os.remove(q)
            if os.path.exists(lq):
                _link_or_copy(lq, q)
        res["failed_pages"].append("%s: shrank from %d to %d words (kept the old copy)" % (rel, ow, nw))
    shr_set = {s[0] for s in shrunk}
    res["changed"] = len([r for r in changed if r not in shr_set])
    res["changed_pages"] = [r for r in changed if r not in shr_set][:200]
    res["failed"] = res.get("failed", 0) + len(shrunk)
    grew = []
    for rel in changed:
        ow = md_words(read_text(os.path.join(live_dir, rel), "") or "")
        nw = md_words(read_text(os.path.join(new_dir, rel), "") or "")
        if ow >= 50 and nw > 3 * ow:
            grew.append("%s: %d -> %d words" % (rel, ow, nw))
    if grew:
        res["notes"].append("%d pages grew more than 3x (check for duplicated content): %s" % (
            len(grew), "; ".join(grew[:5])))
    ok = failed_n + len(shrunk) <= b
    res["gates"]["conversion"] = dict(ok=failed_n <= b, detail="%d failed of %d pages (budget %d)" % (
        failed_n, n_pages, b))
    oks.append(failed_n <= b)
    tot_old = sum(md_words(read_text(p, "") or "") for r, p in tree_files(live_dir, md_ext).items()
                  if r not in removed)
    tot_new = sum(md_words(read_text(p, "") or "") for p in tree_files(new_dir, md_ext).values())
    cok = ok and (tot_old == 0 or tot_new >= 0.9 * tot_old)
    res["gates"]["content"] = dict(ok=cok, detail="%d pages shrank below 70%%; %d -> %d words" % (
        len(shrunk), tot_old, tot_new))
    oks.append(cok)
    shr = {s[0] for s in shrunk}
    pairs = []
    for rel in list(changed) + list(added):
        if rel in shr or not rel.endswith(md_ext + plain_ext):
            continue
        old = os.path.join(live_dir, rel) if rel in changed else None
        pairs.append((rel, old, os.path.join(new_dir, rel), rel.endswith(plain_ext)))
    lok = gate_lint(res, pairs, ctx.jobs, ctx.accept_lint.get(res["target"]) or
                    ctx.accept_lint.get(res["target"].split(" ")[0]))
    if not lok and not os.path.isdir(live_dir):
        # A first build (a site version never downloaded): there is nothing
        # better to keep, and the viewer would otherwise fall back to the raw
        # sources. Installed; the lint findings are reported.
        res["gates"]["lint"].update(ok=True, informational=True)
        res["gates"]["lint"]["detail"] += " (first build: installed anyway, see the report)"
        res["notes"].append("first build installed with lint findings: " + res["gates"]["lint"]["detail"])
        lok = True
    oks.append(lok)
    if symbols:
        old = [l for l in (read_text(os.path.join(live_dir, "symbols.tsv"), "") or "").split("\n") if l]
        new = [l for l in (read_text(os.path.join(new_dir, "symbols.tsv"), "") or "").split("\n") if l]
        res["symbols_before"], res["symbols_after"] = (len(old) if os.path.isdir(live_dir) else None), len(new)
        up = res.get("_inv_names") or set()

        def rows_of(lines):
            out = []
            for r in lines:
                f = r.split("\t")
                if len(f) >= 4 and f[3].isdigit():
                    out.append((f[0], f[2], int(f[3]), f[1]))
            return out
        lost_up, lost_build = classify_symbol_loss(
            rows_of(old), rows_of(new), lambda n, pg: n in up,
            lambda pg: read_text(os.path.join(new_dir, pg)))
        sok = not old or len(lost_build) <= 0.02 * len(old)
        res["symbols_removed_upstream"] = lost_up[:200]
        res["symbols_lost"] = lost_build[:200]
        res["gates"]["symbols"] = dict(ok=sok, detail="%d -> %d rows; %d removed upstream%s" % (
            len(old), len(new), len(lost_up), ("; %d lost by the build although upstream lists them: %s"
                                               % (len(lost_build), ", ".join(lost_build[:10]))) if lost_build else ""))
        oks.append(sok)
    else:
        res["gates"]["symbols"] = dict(ok=True, detail="no symbol index")
    nb, ex = tree_anchor_breaks(new_dir, md_ext)
    if os.path.isdir(live_dir):
        ob, _ = tree_anchor_breaks(live_dir, md_ext)
        aok = nb <= ob
        res["gates"]["anchors"] = dict(ok=aok, detail="%d broken links (live copy: %d)%s" % (
            nb, ob, ("; " + "; ".join(ex[:5])) if not aok else ""))
    else:
        aok = True
        res["gates"]["anchors"] = dict(ok=True, informational=True,
                                       detail="%d broken links (no live copy to compare)" % nb)
    oks.append(aok)
    if all(oks):
        if audit:
            progress(target=res["target"], phase="audit")
            oks.append(gate_audit(res, audit[0], audit[1], ctx))
        else:
            res["gates"]["audit"] = dict(ok=True, detail="no symbol index")
        progress(target=res["target"], phase="tests")
        tok = gate_tests(res, test_name or res["target"].split(" ")[0], ctx)
        if not tok and not os.path.isdir(live_dir):
            # A first build: the provider's tests cover every version and
            # every converter rule (test_sphinx_kernel_qemu checks kernel
            # pages too); a failure there is not this version's, and without
            # it the viewer falls back to the raw sources. Installed, reported.
            res["gates"]["tests"].update(ok=True, informational=True)
            res["gates"]["tests"]["detail"] += " (first build: installed anyway)"
            res["notes"].append("first build installed although tests fail: " + res["gates"]["tests"]["detail"])
            tok = True
        oks.append(tok)
    else:
        res["gates"]["audit"] = dict(ok=True, detail="not run (an earlier gate failed)", skipped=True)
        res["gates"]["tests"] = dict(ok=True, detail="not run (an earlier gate failed)", skipped=True)
    return shr


# ── sites ───────────────────────────────────────────────────────────────────

def site_dirs(name, version):
    """(version dir, live site, staging dir). The staging dir is outside
    DATA, so the picker's search and docs_lint never see a half-built tree."""
    v = version.replace("/", "~")
    vdir = os.path.join(DATA, name, v)
    return vdir, os.path.join(vdir, "site"), os.path.join(STAGE, "site", name, v, "site.new")


def update_site(name, version, sources, ctx):
    """The verified update (or first build) of one site version."""
    target = "%s %s" % (name, version)
    res = new_result(target, "site")
    t0 = time.time()
    vdir, site, new = site_dirs(name, version)
    # Somebody else's staging (a script that builds into <ver>/site.new
    # with `site --out`) that is still being written: leave that version be.
    foreign = os.path.join(vdir, "site.new")
    if os.path.isdir(foreign):
        age = time.time() - max([os.path.getmtime(p) for p in tree_files(foreign).values()] +
                                [os.path.getmtime(foreign)])
        if age < 2 * 3600:
            res["status"] = "skipped: another build is writing %s" % foreign
            return res
    shutil.rmtree(new, ignore_errors=True)
    built = None
    errs = []
    for src in sources:
        try:
            if site_recipe(name)[0].get("mode") == "mdrepo":
                built = _build_mdrepo_staged(name, version, src["base"], site, new, ctx, res)
            else:
                built = _build_site_staged(name, version, src["base"], src.get("archive"), site, new,
                                           ctx, res)
            if built is not None:
                break
        except Interrupted:
            res["status"] = "skipped: interrupted"
            return res
        except Exception as e:
            errs.append("%s: %s" % (src["base"], e))
            shutil.rmtree(new, ignore_errors=True)
    if built is None:
        if res["status"].startswith("kept-old") or res["status"].startswith("skipped"):
            pass
        elif _RUN["offline"] or any("unreachable" in e or "unavailable" in e for e in errs):
            res["status"] = "kept-old: offline" if os.path.isdir(site) else "skipped: offline"
        else:
            res["status"] = "kept-old: conversion" if os.path.isdir(site) else "skipped: no build could be made"
        res["errors"] = errs
        res["seconds"] = round(time.time() - t0, 1)
        shutil.rmtree(new, ignore_errors=True)
        return res
    changed, added, removed, failed_n, n_pages, nothing = built
    removed_md = [r for r in removed if r.endswith(".md")]
    res.update(added=len(added), changed=len(changed), removed=len(removed_md), failed=failed_n,
               built=n_pages - failed_n)
    res["removed_pages"] = removed_md[:200]
    res["changed_pages"] = changed[:200]
    res["added_pages"] = added[:200]
    if nothing:
        res["status"] = "unchanged"
        for g in ("conversion", "content", "lint", "symbols", "anchors", "audit", "tests"):
            res["gates"].setdefault(g, dict(ok=True, detail="nothing changed"))
        if not ctx.dry_run and res.pop("_records_changed", False) and os.path.isdir(site):
            with ctx.promote_lock:
                ctx.backup.begin(target)
                promote_file(ctx.backup, target, "data",
                             os.path.join(os.path.relpath(site, DATA), ".buildinfo.json"),
                             os.path.join(new, ".buildinfo.json"))
                ctx.backup.end(target)
        shutil.rmtree(new, ignore_errors=True)
        res["seconds"] = round(time.time() - t0, 1)
        return res

    def audit_new():
        if not os.path.exists(os.path.join(new, "symbols.tsv")):
            return None
        return _site_audit(name, version, new, vdir, "new")

    def audit_old():
        if not os.path.exists(os.path.join(site, "symbols.tsv")):
            return None
        return _site_audit(name, version, site, vdir, "old")
    shr = tree_gates(res, site, new, changed, added, removed, failed_n, n_pages, ctx,
                     symbols=True, audit=(audit_new, audit_old), test_name=name)
    for rel in shr:          # a page that shrank keeps its live copy
        for ext in (".md", ".anc"):
            q = os.path.join(new, os.path.splitext(rel)[0] + ext)
            lq = os.path.join(site, os.path.splitext(rel)[0] + ext)
            if os.path.exists(lq):
                os.remove(q) if os.path.exists(q) else None
                _link_or_copy(lq, q)
    failing = [g for g in ("conversion", "content", "lint", "symbols", "anchors", "audit", "tests")
               if not res["gates"].get(g, {}).get("ok", True)]
    res["seconds"] = round(time.time() - t0, 1)
    if failing:
        res["status"] = "kept-old: " + ", ".join(failing) if os.path.isdir(site) else \
            "skipped: new version failed " + ", ".join(failing)
        shutil.rmtree(new, ignore_errors=True)
        return res
    res["status"] = "updated"
    if ctx.dry_run:
        shutil.rmtree(new, ignore_errors=True)
        return res
    if not (changed or added or removed) and os.path.isdir(site) and all(
            same_file(os.path.join(new, f), os.path.join(site, f)) for f in ("index.tsv", "symbols.tsv", "source.txt")):
        res["status"] = "unchanged"        # only failures, within the budget: nothing to promote
        shutil.rmtree(new, ignore_errors=True)
        return res
    if ctx.dry_run:
        return res
    with ctx.promote_lock:
        bk = ctx.backup
        bk.begin(target)
        progress(target=target, phase="promote")
        rel = os.path.relpath(site, DATA)
        os.remove(os.path.join(new, ".docsupdate"))
        if os.path.exists(os.path.join(new, ".stage-records.jsonl")):
            os.remove(os.path.join(new, ".stage-records.jsonl"))
        if not os.path.isdir(site):
            bk.created_dir(target, "data", rel)
            os.makedirs(vdir, exist_ok=True)
            try:
                os.rename(new, site)
            except OSError:          # staging on another file system
                tmp = site + ".tmp-promote%d" % os.getpid()
                shutil.copytree(new, tmp, symlinks=True)
                os.rename(tmp, site)
                shutil.rmtree(new, ignore_errors=True)
        else:
            _promote_tree(bk, target, "data", rel, new, [r for r in removed], ctx, res)
            shutil.rmtree(new, ignore_errors=True)
        bk.end(target)
    res["promoted"] = True
    res["seconds"] = round(time.time() - t0, 1)
    return res


def _site_audit(name, version, tree, vdir, tag):
    root = os.path.join(STAGE, "audit", name, version.replace("/", "~"), tag)
    shutil.rmtree(root, ignore_errors=True)
    d = os.path.join(root, "data", name, version.replace("/", "~"))
    os.makedirs(d)
    os.makedirs(os.path.join(root, "frozen"))
    os.symlink(tree, os.path.join(d, "site"))
    try:
        return run_audit(name, os.path.join(root, "frozen"), os.path.join(root, "data"),
                         version.replace("/", "~"))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _local_imports(path, seen=None):
    """The modules of this directory a tool imports, recursively (its
    dependencies for the toolset hash); docsbuild.py itself is left out."""
    seen = set() if seen is None else seen
    for m in re.findall(r"^\s*(?:import|from)\s+(\w+)", read_text(path, "") or "", re.M):
        f = m + ".py"
        if f not in seen and f != "docsbuild.py" and os.path.exists(os.path.join(HERE, f)):
            seen.add(f)
            _local_imports(os.path.join(HERE, f), seen)
    return seen


def _build_mdrepo_staged(name, version, repo_url, site, new, ctx, res):
    """A site built from a git repository of markdown by its own builder
    (recipe mode `mdrepo`, opt `builder=<script>`; vcpkg: microsoft/vcpkg-docs
    and vcpkg_docs_build.py). The clone <REPOS>/<repo name> is pulled (cloned
    the first time), and unless its HEAD and the builder's tools are what the
    live tree was built from, `<builder> <clone> <new>` writes the whole tree
    (pages, .anc, index.tsv, symbols.tsv) into staging. A page the builder
    could not convert keeps its live copy. Returns what _build_site_staged
    returns, or None."""
    recipe = site_recipe(name)[0]
    mine, _copts = split_opts(recipe.get("copts") or "")
    builder = mine.get("builder")
    if not builder or not os.path.exists(os.path.join(HERE, builder)):
        raise RuntimeError("mdrepo site %s: no builder= script" % name)
    clone = os.path.join(REPOS, repo_url.rstrip("/").rsplit("/", 1)[-1])
    if os.path.isdir(os.path.join(clone, ".git")):
        if not _RUN["offline"]:
            rc, _o, err = _git(["-C", clone, "pull", "--ff-only", "-q"], timeout=300)
            res["fetch"]["git"] = "ok" if rc == 0 else "error"
            if rc != 0:
                if _offline_err(err) and os.path.isdir(site):
                    res["status"] = "kept-old: offline"
                    res["notes"].append("git pull: %s" % err[-200:])
                    return None
                res["notes"].append("git pull failed (%s); building from the clone as it is" % err[-200:])
    else:
        if _RUN["offline"]:
            res["status"] = "kept-old: offline" if os.path.isdir(site) else "skipped: offline"
            return None
        os.makedirs(REPOS, exist_ok=True)
        rc, _o, err = _git(["clone", "--depth", "1", "-q", repo_url, clone], timeout=900)
        if rc != 0:
            res["errors"].append(err[-300:])
            if _offline_err(err):
                res["status"] = "kept-old: offline" if os.path.isdir(site) else "skipped: offline"
                return None
            raise RuntimeError("git clone %s failed: %s" % (repo_url, err[-200:]))
    _rc, head, _e = _git(["-C", clone, "rev-parse", "HEAD"])
    tools = sorted({builder} | _local_imports(os.path.join(HERE, builder)))
    ts = toolset(recipe, {"site": SITE_VERSION, "base": repo_url,
                          "builder": {t: file_sha(os.path.join(HERE, t)) or "absent" for t in tools}})
    tid = ts_id(ts)
    bi = load_buildinfo(os.path.join(site, ".buildinfo.json"))
    nbi = {"toolsets": {tid: ts}, "toolset": tid, "pages": {}, "skipped": {}, "head": head}
    os.makedirs(new, exist_ok=True)
    if not ctx.force and os.path.isdir(site) and bi.get("head") == head and \
            bi["toolsets"].get(bi.get("toolset", "")) == ts:
        res["notes"].append("source %s and builder unchanged" % (head or "")[:12])
        res["_records_changed"] = False
        return [], [], [], 0, len(tree_files(site, (".md",))), True
    progress(target=res["target"], phase="build")
    try:
        rc, out, err = run_child([sys.executable, os.path.join(HERE, builder), clone, new,
                                  "--jobs", str(ctx.jobs)], 3600, cwd=HERE)
    except subprocess.TimeoutExpired:
        raise RuntimeError("the builder timed out")
    if rc not in (0, 1) or not os.path.exists(os.path.join(new, "index.tsv")):
        raise RuntimeError("builder exit %d: %s" % (rc, (err or out)[-400:].replace("\n", " | ")))
    failed = re.findall(r"^FAILED (\S+): (.*)$", err or "", re.M)
    for rel, why in failed:
        live = os.path.join(site, rel)
        if os.path.exists(live):
            _link_or_copy(live, os.path.join(new, rel))
            if os.path.exists(live[:-3] + ".anc"):
                _link_or_copy(live[:-3] + ".anc", os.path.join(new, rel[:-3] + ".anc"))
    res["failed_pages"] = ["%s: %s" % f for f in failed][:100]
    write_atomic(os.path.join(new, ".docsupdate"), ctx.run_id + "\n")
    src_old = (read_text(os.path.join(site, "source.txt"), "") or "").split("\n")
    if len(src_old) >= 3 and src_old[0] == repo_url and bi.get("head") == head:
        src_txt = "\n".join(src_old)
    else:
        src_txt = "%s\n%s\n\n" % (repo_url, time.strftime("%Y-%m-%d"))
    write_atomic(os.path.join(new, "source.txt"), src_txt)
    for rel, path in tree_files(new, (".md",)).items():
        nbi["pages"][rel] = [None, tid, None, md_words(read_text(path, "") or "")]
    write_atomic(os.path.join(new, ".buildinfo.json"), buildinfo_text(nbi))
    new_md = tree_files(new, (".md", ".anc"))
    live_md = tree_files(site, (".md", ".anc"))
    removed = sorted(r for r in live_md if r not in new_md)
    changed = sorted(r for r in new_md if r.endswith(".md") and r in live_md and
                     not (same_file(new_md[r], live_md[r]) and
                          same_file(new_md[r][:-3] + ".anc", live_md[r][:-3] + ".anc")))
    added = sorted(r for r in new_md if r.endswith(".md") and r not in live_md)
    meta_changed = any(not same_file(os.path.join(new, f), os.path.join(site, f))
                       for f in ("index.tsv", "symbols.tsv", "source.txt"))
    res["_records_changed"] = True
    n_pages = len([r for r in new_md if r.endswith(".md")])
    nothing = not (changed or added or removed or meta_changed or failed) and os.path.isdir(site)
    return changed, added, removed, len(failed), n_pages, nothing


def _build_site_staged(name, version, base, archive, site, new, ctx, res):
    """Build one site version into `new`, reusing every live page whose HTML
    and converter are unchanged (hard links). Returns (changed, added,
    removed, failed, pages, nothing_changed) or None (this source failed)."""
    if not base.endswith("/"):
        base += "/"
    recipe, selector, copts, clopts = site_recipe(name)
    local = None
    if archive:
        local, _ch, af = unpack_archive_ex(archive, ctx.refresh)
        res["fetch"]["archive"] = af.status
        if not af.ok and (af.network or _RUN["offline"]) and os.path.isdir(site):
            res["status"] = "kept-old: offline"
            res["notes"].append("archive: %s" % (af.error or af.status))
            return None
    inv_f = fetch_ex(urllib.parse.urljoin(base, "objects.inv"), refresh=ctx.refresh,
                     delay=ctx.delay) if not local else None
    if local:
        inv_data = read_bytes(os.path.join(local, "objects.inv"))
    else:
        if inv_f.network or _RUN["offline"]:
            # no network (or the host refuses us, 429): nothing can be
            # verified as current; the live tree stays as it is
            res["status"] = "kept-old: offline" if os.path.isdir(site) else "skipped: offline"
            res["notes"].append("objects.inv: %s" % (inv_f.error or inv_f.status))
            return None
        if inv_f.data is None or not inv_f.ok:
            raise RuntimeError("objects.inv unavailable (HTTP %s)" % (inv_f.status,))
        inv_data = inv_f.data
    inv = read_inventory(inv_data)
    res["_inv_names"] = {n for n, k, _u, _d in inv if k not in ("std:doc",)}
    pages = inventory_pages(inv, local) - site_skip(name)
    log("%s %s: %d pages" % (name, version, len(pages)))
    os.makedirs(new, exist_ok=True)
    write_atomic(os.path.join(new, ".docsupdate"), ctx.run_id + "\n")
    bi = load_buildinfo(os.path.join(site, ".buildinfo.json"))
    nbi = {"toolsets": {}, "pages": {}, "skipped": {}}
    pageset = hashlib.sha256("\n".join(sorted(pages)).encode()).hexdigest()[:16]
    ts = toolset(dict(recipe, copts=copts, clopts=clopts, selector=" || ".join(selector)),
                 {"site": SITE_VERSION, "pageset": pageset, "base": base})
    tid = ts_id(ts)
    nbi["toolsets"][tid] = ts
    nbi["toolset"] = tid
    same_tools = bi["toolsets"].get(bi.get("toolset", "")) == ts
    html_memo = {}

    def get(rel):
        if rel in html_memo:
            return html_memo[rel]
        if local:
            data = read_bytes(os.path.join(local, rel))
            st = 200 if data is not None else 404
            f = Fetched(data, False, st)
        else:
            f = fetch_ex(site_url(base, rel), refresh=ctx.refresh, delay=ctx.delay)
        html_memo[rel] = f
        return f

    def getter(rel):
        f = get(rel)
        if f.data is None:
            raise RuntimeError(str(f.status))
        return f.data
    ordered, titles = toc_order(base, None, local, pages, getter=getter, selectors=selector)
    aw_old, aw_new = {}, {}
    res["_aw_old"], res["_aw_new"] = aw_old, aw_new

    def one(rel):
        if ctx.interrupted:
            return rel, "interrupted", None, None
        mdrel = rel[:-5] + ".md"
        live = os.path.join(site, mdrel)
        dest = os.path.join(new, mdrel)
        f = get(rel)
        rec = bi["pages"].get(rel)
        if f.data is None or f.status in (404, 410):
            # cannot rebuild it: the live copy stays (the inventory lists it)
            if os.path.exists(live):
                _link_or_copy(live, dest)
                if os.path.exists(live[:-3] + ".anc"):
                    _link_or_copy(live[:-3] + ".anc", dest[:-3] + ".anc")
                if rec:
                    nbi["pages"][rel] = rec
                return rel, "kept", "%s %s" % (f.status, f.error or ""), None
            if f.network:
                return rel, "neterr", "%s %s" % (f.status, f.error or ""), None
            return rel, "failed", "%s %s" % (f.status, f.error or ""), None
        if not f.ok and not f.network:
            # a server error: the page fails (its live copy stays meanwhile)
            if os.path.exists(live):
                _link_or_copy(live, dest)
                if os.path.exists(live[:-3] + ".anc"):
                    _link_or_copy(live[:-3] + ".anc", dest[:-3] + ".anc")
                if rec:
                    nbi["pages"][rel] = rec
            return rel, "failed", "HTTP %s" % f.status, None
        if not f.ok:
            if os.path.exists(live):
                _link_or_copy(live, dest)
                if os.path.exists(live[:-3] + ".anc"):
                    _link_or_copy(live[:-3] + ".anc", dest[:-3] + ".anc")
                if rec:
                    nbi["pages"][rel] = rec
                return rel, "kept", "network: %s" % (f.error or f.status), None
            return rel, "neterr", "network: %s" % (f.error or f.status), None
        hh = html_hash(f.data)
        if not ctx.force and same_tools and rec and rec[0] == hh and os.path.exists(live):
            _link_or_copy(live, dest)
            if os.path.exists(live[:-3] + ".anc"):
                _link_or_copy(live[:-3] + ".anc", dest[:-3] + ".anc")
            nbi["pages"][rel] = [hh, tid] + list(rec[2:])
            return rel, "unchanged", None, None
        try:
            soup = rewrite_links(decode(f.data), rel, pages, base)
            info = {}
            md, anchors = convert(str(soup), "content", selector, "", copts, clopts, "anchors", info)
            if info.get("article_words") == 0:
                raise ConvertError("the article element is empty (0 words)")
        except Exception as e:
            if os.path.exists(live):
                _link_or_copy(live, dest)
                if os.path.exists(live[:-3] + ".anc"):
                    _link_or_copy(live[:-3] + ".anc", dest[:-3] + ".anc")
            return rel, "failed", str(e)[:400], None
        write_page(dest, md, anchors, dest[:-3] + ".anc")
        nbi["pages"][rel] = [hh, tid, info.get("article_words"), md_words(md)]
        aw_new[mdrel] = info.get("article_words")
        if rec and len(rec) > 2:
            aw_old[mdrel] = rec[2]
        if not os.path.exists(live):
            return rel, "new", None, None
        if same_file(live, dest) and (same_file(live[:-3] + ".anc", dest[:-3] + ".anc") or
                                      not (os.path.exists(live[:-3] + ".anc") or anchors)):
            return rel, "same", None, None
        return rel, "changed", None, None

    kinds = collections.defaultdict(list)
    errors = []
    n = 0
    with cf.ThreadPoolExecutor(max_workers=ctx.jobs) as ex:
        for rel, kind, err, _x in ex.map(one, sorted(pages)):
            n += 1
            kinds[kind].append(rel)
            if err:
                errors.append("%s: %s" % (rel, err))
            if n % 100 == 0:
                log("  %d / %d" % (n, len(pages)))
                progress(target=res["target"], phase="pages", done=n, total=len(pages))
    ctx.check()
    neterr = kinds["neterr"]
    if not local and inv_f is not None and not inv_f.ok and (kinds["kept"] or neterr) and \
            not (kinds["changed"] or kinds["new"] or kinds["same"] or kinds["unchanged"]):
        res["status"] = "kept-old: offline" if os.path.isdir(site) else "skipped: offline"
        return None
    if neterr and not os.path.isdir(site):
        # a first build with holes the network made: not a version to keep
        res["status"] = "skipped: offline (%d pages could not be fetched)" % len(neterr)
        res["failed_pages"] = errors[:50]
        return None
    if neterr:
        res["kept_pages"] = ["%s: not fetched (%s)" % (r, "network") for r in neterr][:100]
    res["failed_pages"] = [e for e in errors if e.split(":", 1)[0] in set(kinds["failed"])][:100]
    res["kept_pages"] = res.get("kept_pages", []) + \
        [e for e in errors if e.split(":", 1)[0] in set(kinds["kept"])][:100]
    built = {}
    for rel in pages:
        p = os.path.join(new, rel[:-5] + ".md")
        if os.path.exists(p):
            built[rel] = (read_anc(p[:-3] + ".anc"), read_text(p, ""))
    if not built:
        return None
    write_atomic(os.path.join(new, "index.tsv"), "".join(site_index_rows(ordered, titles, built, name)))
    syms, _missing = site_symbol_rows(inv, built)
    known = {r.split("\t")[0] for r in syms}
    landed = {(r.split("\t")[2], int(r.split("\t")[3])) for r in syms}
    syms += ["%s\t%s\t%s\t%d\n" % r for r in site_extra_symbols(built, known, landed)]
    syms += site_hook_symbols(name, built, syms, version)
    syms = clean_symbol_lines(syms)
    write_atomic(os.path.join(new, "symbols.tsv"), "".join(syms))
    src_old = (read_text(os.path.join(site, "source.txt"), "") or "").split("\n")
    if len(src_old) >= 3 and src_old[0] == base and src_old[2] == (archive or ""):
        src_txt = "\n".join(src_old)
    else:
        src_txt = "%s\n%s\n%s\n" % (base, time.strftime("%Y-%m-%d"), archive or "")
    write_atomic(os.path.join(new, "source.txt"), src_txt)
    live_md = tree_files(site, (".md", ".anc"))
    removed = sorted(r for r in live_md if not os.path.exists(os.path.join(new, r)))
    changed = sorted(r[:-5] + ".md" for r in kinds["changed"])
    added = sorted(r[:-5] + ".md" for r in kinds["new"])
    meta_changed = any(not same_file(os.path.join(new, f), os.path.join(site, f))
                       for f in ("index.tsv", "symbols.tsv", "source.txt"))
    res["_records_changed"] = nbi["pages"] != bi["pages"] or nbi["toolsets"] != bi["toolsets"]
    write_atomic(os.path.join(new, ".buildinfo.json"), buildinfo_text(nbi))
    if kinds["kept"]:
        res["notes"].append("%d pages kept their live copy (listed upstream, could not be fetched)"
                            % len(kinds["kept"]))
    nothing = not (changed or added or removed or meta_changed or kinds["failed"]) and os.path.isdir(site)
    if nothing and src_txt != "\n".join(src_old):
        nothing = False
    return changed, added, removed, len(kinds["failed"]), len(pages), nothing


# ── script sets ─────────────────────────────────────────────────────────────

def update_script(name, rows, ctx):
    script = [r for r in rows if r["kind"] == "script"][0]["source"].split()[0]
    return update_set(name, rows, ctx, script=script)


# ── books ───────────────────────────────────────────────────────────────────

# The chapter books that have a builder: where they live under
# Resources/docs, their source, and the command (run from tools/) that builds
# them into {out} (a directory whose basename is the book's).
BOOK_BUILDERS = {
    "rust-by-example": dict(dest="rust/rust-by-example", repo="https://github.com/rust-lang/rust-by-example",
                            clone="rust-by-example", cmd=["mdbook_src_build.py", "{repo}", "{out}"],
                            tools=["mdbook_src_build.py", "mdrepo_polish.py", "mdnorm.py"]),
    "too-many-lists": dict(dest="rust/too-many-lists", repo="https://github.com/rust-unofficial/too-many-lists",
                           clone="too-many-lists", cmd=["mdbook_src_build.py", "{repo}", "{out}"],
                           tools=["mdbook_src_build.py", "mdrepo_polish.py", "mdnorm.py"]),
    "linux-insides": dict(dest="books/books-linux/linux-insides", repo="https://github.com/0xAX/linux-insides",
                          clone="linux-insides"),
    "heap-exploitation-dhaval-kapil": dict(dest="books/books-security/heap-exploitation-dhaval-kapil",
                                           repo="https://github.com/DhavalKapil/heap-exploitation",
                                           clone="heap-exploitation"),
    "ir0nstone-binary-exploitation": dict(dest="books/books-security/ir0nstone-binary-exploitation",
                                          repo="https://github.com/ir0nstone/cybersec-notes",
                                          clone="cybersec-notes"),
    "nightmare-binary-exploitation": dict(dest="books/books-security/nightmare-binary-exploitation",
                                          repo="https://github.com/guyinatuxedo/nightmare", clone="nightmare",
                                          tools=["mdrepo_build.py", "mdrepo_polish.py", "mdrepo_nightmare.py",
                                                 "mdfix.py", "mdnorm.py"]),
    "build-your-own-docker": dict(dest="books/books-container/build-your-own-docker",
                                  repo="https://github.com/codecrafters-io/build-your-own-docker",
                                  clone="build-your-own-docker"),
    "build-your-own-sqlite": dict(dest="books/books-db/build-your-own-sqlite",
                                  repo="https://github.com/codecrafters-io/build-your-own-sqlite",
                                  clone="build-your-own-sqlite"),
    "build-your-own-git": dict(dest="books/books-vcs/build-your-own-git",
                               repo="https://github.com/codecrafters-io/build-your-own-git",
                               clone="build-your-own-git"),
    "linternals-sam4k": dict(dest="books/books-security/linternals-sam4k", repo=None,
                             cmd=["sam4k_build.py", "{out}", "--refresh"],
                             tools=["sam4k_build.py", "sam4k_prefilter.py", "mdrepo_build.py",
                                    "mdrepo_polish.py", "webextract.py", "mdnorm.py", "prefilter_common.py"]),
    # Linux Device Drivers, 3rd ed. (CC BY-SA 2.0): one PDF per chapter from the
    # publisher's open book page (lwn.net rate-limits automated downloads)
    "ldd3": dict(dest="books/books-linux/ldd3", repo=None, cmd=["ldd3_build.py", "{out}"],
                 tools=["ldd3_build.py", "pdf2md.py", "pdf_extract.js"]),
    "writing-a-bootloader-from-scratch-cmu-15-410": dict(
        dest="books/books-os/writing-a-bootloader-from-scratch-cmu-15-410", kind="pdf",
        url="https://www.cs.cmu.edu/~410-s07/p4/p4-boot.pdf"),
    "sat-smt-by-example": dict(dest="books/books-compilers/sat-smt-by-example", kind="pdf",
                               url="https://yurichev.com/writings/SAT_SMT_by_example.pdf"),
    "elf-specification": dict(dest="books/books-compilers/elf-specification", kind="pdf",
                              url="https://refspecs.linuxfoundation.org/elf/elf.pdf"),
    # "Tame the (q)emu: debug firmware on custom emulated board" (Cauquil, SSTIC 2024): one
    # bookmark only, so pdf2md splits it at its printed sections (1 Introduction .. References)
    "tame-the-qemu-sstic-2024": dict(
        dest="books/books-security/tame-the-qemu-sstic-2024", kind="pdf",
        url="https://www.sstic.org/media/SSTIC2024/SSTIC-actes/tame_the_qemu_debug_firmware_on_custom_emulated_bo/"
            "SSTIC2024-Article-tame_the_qemu_debug_firmware_on_custom_emulated_board-cauquil_gwqDg32.pdf"),
}
BOOK_VERSION = 1


def _git(args, cwd=None, timeout=300):
    try:
        p = subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=timeout,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def book_symbols_text(top):
    """A chapter book's symbols.tsv (book_symbols.tree_rows): its headings
    and code names, rows naming the chapter files relative to the book."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import book_symbols
    return "".join("%s\t%s\t%s\t%d\n" % r for r in book_symbols.tree_rows(top)
                   if "\t" not in r[0] and "\n" not in r[0])


def book_root(top):
    """Where a chapter book is browsed (and :DocsSymbol reads its index): an
    mdBook's src/, else the book's directory."""
    src = os.path.join(top, "src")
    return src if os.path.isdir(src) and not any(f.endswith(".md") for f in os.listdir(top)) else top


def write_book_symbols(top):
    top = book_root(top)
    text = book_symbols_text(top)
    path = os.path.join(top, "symbols.tsv")
    if text:
        write_atomic(path, text)
    elif os.path.exists(path):
        os.remove(path)


def update_book(slug, spec, ctx):
    target = "book " + slug
    res = new_result(target, "book")
    t0 = time.time()
    dest = os.path.join(DOCS, spec["dest"])
    pdf = None
    if spec.get("kind") == "pdf":
        # a PDF book: pdf_build.sh book mode (pdf2md.py) on the PDF cached by
        # pdf2md.fetch_pdf; the source revision is the PDF's sha256, and the
        # build goes through the same staging, gates and promotion as a repo
        missing = [t for t in ("mutool", "pdfinfo", "pdftotext", "pdftocairo") if not shutil.which(t)]
        if missing:
            res["status"] = "skipped: %s not installed (pdf_build.sh needs it)" % ", ".join(missing)
            return res
    if not os.path.isdir(dest):
        res["status"] = "skipped: not in the library"
        return res
    head = None
    if spec.get("kind") == "pdf":
        sys.path.insert(0, HERE)
        import pdf2md
        cached = os.path.join(pdf2md.PDFCACHE, hashlib.sha256(spec["url"].encode()).hexdigest() + ".pdf")
        if _RUN["offline"] and not os.path.exists(cached):
            res["status"] = "kept-old: offline"
            return res
        pdf = pdf2md.fetch_pdf(spec["url"])
        if not pdf:
            res["status"] = "kept-old: offline"
            res["fetch"]["pdf"] = "error"
            return res
        head = file_sha(pdf)
    elif spec.get("repo"):
        clone = os.path.join(REPOS, spec["clone"])
        if os.path.isdir(os.path.join(clone, ".git")):
            if not _RUN["offline"]:
                rc, _o, err = _git(["-C", clone, "pull", "--ff-only", "-q"], timeout=300)
                if rc != 0:
                    res["notes"].append("git pull failed (%s); building from the clone as it is" % err[-200:])
                    res["fetch"]["git"] = "error"
                else:
                    res["fetch"]["git"] = "ok"
        else:
            if _RUN["offline"]:
                res["status"] = "kept-old: offline"
                return res
            rc, _o, err = _git(["clone", "--depth", "1", "-q", spec["repo"], clone], timeout=900)
            if rc != 0:
                res["status"] = "kept-old: offline" if "resolve" in err or "unable to access" in err \
                    else "kept-old: conversion"
                res["errors"].append(err[-300:])
                return res
        rc, head, _e = _git(["-C", clone, "rev-parse", "HEAD"])
    tools = spec.get("tools") or (["pdf_build.sh", "pdf2md.py", "pdf_extract.js", "folio.awk", "mdnorm.py",
                                    "mdrepo_polish.py"] if pdf else
                                   ["mdrepo_build.py", "mdrepo_polish.py", "mdfix.py", "mdnorm.py"])
    ts = {t: file_sha(os.path.join(HERE, t)) or "absent" for t in tools}
    ts["book"] = BOOK_VERSION
    ts["book_symbols.py"] = file_sha(os.path.join(HERE, "book_symbols.py")) or "absent"
    ts["cmd"] = "pdf_build.sh {pdf} {out} {url} book" if pdf else \
        " ".join(spec.get("cmd") or ["mdrepo_build.py", slug, "{repo}", "{out}"])
    bi = load_buildinfo(os.path.join(dest, ".buildinfo.json"))
    if not ctx.force and bi.get("head") == head and bi.get("tools") == ts and head is not None:
        res["status"] = "unchanged"
        res["notes"].append("source %s and builder unchanged" % (head or "")[:12])
        return res
    stage_root = os.path.join(STAGE, "book", slug)
    shutil.rmtree(stage_root, ignore_errors=True)
    # (the staged tree mirrors the library's layout, docs/<dest>: a builder
    # may check where it writes, mdbook_src_build.py wants docs/rust/<name>)
    out = os.path.join(stage_root, "docs", spec["dest"])
    os.makedirs(os.path.dirname(out))
    cmd = [(os.path.join(HERE, c) if i == 0 else
            c.replace("{repo}", os.path.join(REPOS, spec.get("clone") or "")).replace("{out}", out))
           for i, c in enumerate(spec.get("cmd") or ["mdrepo_build.py", slug, "{repo}", "{out}"])]
    cmd = [sys.executable] + cmd
    if pdf:
        cmd = ["sh", os.path.join(HERE, "pdf_build.sh"), pdf, out, spec["url"], "book"]
    progress(target=target, phase="build")
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           timeout=3600, cwd=HERE)
    except subprocess.TimeoutExpired:
        res["status"] = "kept-old: conversion"
        res["gates"]["conversion"] = dict(ok=False, detail="the builder timed out")
        return res
    if p.returncode != 0 or not os.path.isdir(out):
        res["status"] = "kept-old: conversion"
        res["gates"]["conversion"] = dict(ok=False, detail="builder exit %d: %s" % (
            p.returncode, (p.stderr or p.stdout)[-400:].replace("\n", " | ")))
        res["seconds"] = round(time.time() - t0, 1)
        return res
    write_book_symbols(out)
    new_files = tree_files(out)
    live_files = tree_files(dest)
    live_files.pop(".buildinfo.json", None)
    changed = sorted(r for r in new_files if r in live_files and not same_file(new_files[r], live_files[r]))
    added = sorted(r for r in new_files if r not in live_files)
    removed = sorted(r for r in live_files if r not in new_files)
    pages = [r for r in new_files if r.endswith((".md", ".txt"))]
    res.update(changed=len([r for r in changed if r.endswith((".md", ".txt"))]),
               added=len([r for r in added if r.endswith((".md", ".txt"))]),
               removed=len([r for r in removed if r.endswith((".md", ".txt"))]),
               built=len(pages))
    res["removed_pages"] = removed[:100]
    nbi = {"toolsets": {}, "pages": {}, "skipped": {}, "head": head, "tools": ts}
    if not (changed or added or removed):
        res["status"] = "unchanged"
        if not ctx.dry_run:
            with ctx.promote_lock:
                ctx.backup.begin(target)
                promote_text(ctx.backup, target, "frozen", os.path.join(spec["dest"], ".buildinfo.json"),
                             json.dumps(nbi, sort_keys=True) + "\n")
                ctx.backup.end(target)
        shutil.rmtree(stage_root, ignore_errors=True)
        res["seconds"] = round(time.time() - t0, 1)
        return res
    md_changed = [r for r in changed if r.endswith((".md", ".txt"))]
    md_added = [r for r in added if r.endswith((".md", ".txt"))]
    shr = tree_gates(res, dest, out, md_changed, md_added, [r for r in removed if r.endswith((".md", ".txt"))],
                     0, len(pages), ctx, md_ext=(".md",), plain_ext=(".txt",), test_name=slug)
    for rel in shr:
        shutil.copy2(live_files[rel], new_files[rel])
    failing = [g for g in ("conversion", "content", "lint", "symbols", "anchors", "audit", "tests")
               if not res["gates"].get(g, {}).get("ok", True)]
    res["seconds"] = round(time.time() - t0, 1)
    if failing:
        res["status"] = "kept-old: " + ", ".join(failing)
        return res
    res["status"] = "updated"
    if ctx.dry_run:
        return res
    write_atomic(os.path.join(out, ".buildinfo.json"), json.dumps(nbi, sort_keys=True) + "\n")
    with ctx.promote_lock:
        ctx.backup.begin(target)
        progress(target=target, phase="promote")
        _promote_tree(ctx.backup, target, "frozen", spec["dest"], out, removed, ctx, res)
        ctx.backup.end(target)
    res["promoted"] = True
    shutil.rmtree(stage_root, ignore_errors=True)
    return res


def refresh_books_md(ctx, results):
    """BOOKS.md lists chapter counts: regenerate it when a book changed."""
    if not any(r["kind"] == "book" and r.get("promoted") for r in results):
        return None
    tool = os.path.join(HERE, "books_inventory.py")
    if not os.path.exists(tool) or os.environ.get("NVIM_DOCS_FROZEN"):
        return "BOOKS.md not regenerated (no books_inventory.py, or a test library)"
    before = read_text(os.path.join(DOCS, "BOOKS.md"))
    p = subprocess.run([sys.executable, tool], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    after = read_text(os.path.join(DOCS, "BOOKS.md"))
    if p.returncode != 0:
        return "BOOKS.md: books_inventory.py failed: %s" % p.stderr[-200:]
    return "BOOKS.md regenerated" + (" (changed)" if before != after else " (no change)")


# ── git clones ──────────────────────────────────────────────────────────────

def git_clones():
    """(rel label, path) of every git clone under DATA and SRCROOT."""
    out, seen = [], set()
    for root in (DATA, SRCROOT):
        if not os.path.isdir(root):
            continue
        for depth in (1, 2, 3):
            pattern = [root] + ["*"] * depth
            import glob
            for d in sorted(glob.glob(os.path.join(*pattern))):
                if d in seen or d.endswith(".tmp") or not os.path.isdir(os.path.join(d, ".git")):
                    continue
                seen.add(d)
                out.append((("src/" if root == SRCROOT else "") + os.path.relpath(d, root), d))
    return out


def update_git(ctx, plan_names=()):
    """`git pull --ff-only` every clone on a branch (a clone at a tag is
    immutable), then drop what was derived from a clone that moved."""
    results = []
    clones = git_clones()
    if not clones:
        return results
    if not shutil.which("git"):
        r = new_result("git clones", "git")
        r["status"] = "skipped: git not installed"
        return [r]

    def one(item):
        label, d = item
        r = new_result("git " + label, "git")
        head_file = read_text(os.path.join(d, ".git", "HEAD"), "") or ""
        if not head_file.strip():
            r["status"] = "skipped: unreadable clone (delete it to re-fetch)"
            return r
        if not head_file.startswith("ref: "):
            r["status"] = "skipped: pinned to a tag"
            return r
        _rc, before, _e = _git(["-C", d, "rev-parse", "HEAD"])
        if ctx.dry_run:
            rc, _o, err = _git(["-C", d, "fetch", "-q"], timeout=180)
            if rc != 0:
                r["status"] = "kept-old: offline" if _offline_err(err) else "kept-old: conversion"
                r["errors"].append(err[-200:])
                return r
            _rc, behind, _e = _git(["-C", d, "rev-list", "--count", "HEAD..@{u}"])
            r["status"] = "updated" if behind not in ("", "0") else "unchanged"
            r["notes"].append("%s commits behind" % (behind or "0"))
            return r
        rc, _o, err = _git(["-C", d, "pull", "--ff-only", "-q"], timeout=180)
        if rc != 0:
            r["status"] = "kept-old: offline" if _offline_err(err) else "kept-old: conversion"
            r["errors"].append(err[-200:])
            return r
        _rc, after, _e = _git(["-C", d, "rev-parse", "HEAD"])
        if after != before:
            r["status"] = "updated"
            r["notes"].append("%s -> %s" % (before[:10], after[:10]))
            # derived indexes describe the old checkout
            for f in ("api-index.tsv", ".srctags"):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass
            shutil.rmtree(os.path.join(d, ".dox"), ignore_errors=True)
            r["promoted"] = True
        return r
    if _RUN["offline"]:
        for label, _d in clones:
            r = new_result("git " + label, "git")
            r["status"] = "kept-old: offline"
            results.append(r)
        return results
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for r in ex.map(one, clones):
            results.append(r)
            progress(target=r["target"], phase="done", status=r["status"])
    # The old :DocsUpdate wiped DATA/.webcache (and .webcache/local) here. Never
    # again: it holds fetched pages (LWN, crates, ansible collections) and the
    # rendered man pages that search depends on, and it was wiped even on a dry
    # run. Those caches are refreshed by their own targets (conditional fetches,
    # the `man` target); only derived lists that describe old checkouts go.
    if not ctx.dry_run and results and not any(r["status"].startswith("kept-old") for r in results):
        import glob
        for t in glob.glob(os.path.join(DATA, "*", "tags.txt")):
            if os.path.basename(os.path.dirname(t)) not in plan_names:
                try:
                    os.remove(t)
                except OSError:
                    pass
        for f in ("ocaml/modules.txt", "aya-api/items.tsv"):
            try:
                os.remove(os.path.join(DATA, f))
            except OSError:
                pass
        conv = os.path.join(DATA, ".convcache")
        cutoff = time.time() - 90 * 86400
        for root, _dirs, fns in os.walk(conv):
            for fn in fns:
                p = os.path.join(root, fn)
                try:
                    if os.path.getmtime(p) < cutoff:
                        os.remove(p)
                except OSError:
                    pass
    return results


def _vkey(v):
    return [(0, int(x)) if x.isdigit() else (1, x) for x in re.findall(r"\d+|[A-Za-z]+", v)]


def _tag_shape(tag):
    """A tag with its numbers generalised: glibc-2.39 -> ^glibc-\\d+\\.\\d+$."""
    return "^" + re.sub(r"\\d\+", r"\\d+", re.sub(r"\d+", "\x00", re.escape(tag)).replace("\x00", r"\d+")) + "$"


def refresh_tags(ctx, skip=()):
    """Every provider's version list (<DATA>/<name>/tags.txt) fetched again,
    so a new release shows up in its picker. The list's source is the exact
    command the picker ran when it is recorded beside it (tags.cmd), else the
    origin of a clone of that provider, filtered to tags shaped like the ones
    already listed. A list that cannot be refreshed is left as it is."""
    results = []
    import glob
    for tf in sorted(glob.glob(os.path.join(DATA, "*", "tags.txt"))):
        name = os.path.basename(os.path.dirname(tf))
        if name in skip:
            continue
        r = new_result("tags " + name, "tags")
        old = [l for l in (read_text(tf, "") or "").split("\n") if l.strip()]
        cmdf = tf[:-4] + ".cmd"
        new = None
        if os.path.exists(cmdf):
            cmd = (read_text(cmdf, "") or "").strip()
            try:
                p = subprocess.run(["sh", "-c", cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, timeout=120, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
                if p.returncode == 0:
                    new = [l for l in p.stdout.split("\n") if l.strip()]
                else:
                    r["errors"].append(p.stderr[-200:])
            except (OSError, subprocess.TimeoutExpired) as e:
                r["errors"].append(str(e))
        else:
            url = None
            for g in sorted(glob.glob(os.path.join(os.path.dirname(tf), "*", ".git"))):
                rc, out, _e = _git(["-C", os.path.dirname(g), "remote", "get-url", "origin"])
                if rc == 0 and out:
                    url = out
                    break
            if not url:
                r["status"] = "skipped: no recorded source (tags.cmd) and no clone to ask"
                results.append(r)
                continue
            rc, out, err = _git(["ls-remote", "--tags", "--refs", url], timeout=120)
            if rc != 0:
                r["status"] = "kept-old: offline" if _offline_err(err) else "skipped: ls-remote failed"
                r["errors"].append(err[-200:])
                results.append(r)
                continue
            remote = [l.split("refs/tags/", 1)[1] for l in out.split("\n") if "refs/tags/" in l]
            # same shapes as the listed tags, and nothing older than the oldest
            # listed one of that shape (the picker's own filters, a minimum
            # major, stay in force)
            floor = {}
            for t in old:
                sh = _tag_shape(t)
                floor[sh] = min(floor.get(sh, _vkey(t)), _vkey(t))
            new = sorted({t for t in remote for sh in floor if re.match(sh, t) and _vkey(t) >= floor[sh]},
                         key=_vkey, reverse=True)
            if old and len(set(old) & set(remote)) < len(old) / 2.0:
                r["status"] = "skipped: the list is not of this clone's tags"
                results.append(r)
                continue
        if not new:
            r["status"] = r["status"] if r["errors"] == [] else "kept-old: offline"
            if not r["errors"]:
                r["status"] = "skipped: the source listed nothing"
            results.append(r)
            continue
        added = [t for t in new if t not in old]
        r["added"] = len(added)
        if added:
            r["notes"].append("new: " + ", ".join(added[:8]))
        if new == old:
            r["status"] = "unchanged"
            if not ctx.dry_run:
                os.utime(tf, None)     # checked now: :DocsCheck reads the date
        else:
            r["status"] = "updated"
            if not ctx.dry_run:
                write_atomic(tf, "\n".join(new) + "\n")
        results.append(r)
    return results


def _offline_err(err):
    return any(s in err for s in ("Could not resolve", "unable to access", "Network is unreachable",
                                  "Connection timed out", "Failed to connect", "Temporary failure"))


# ── installed man pages ─────────────────────────────────────────────────────
#
# Every installed man page (sections 1-8 of each manpath tree, plus the NetBSD
# tree the :Docs provider downloads) rendered once to text, so :DocsGrep finds
# bpf(2) or ld.so(8) before anyone has opened them, and a cache wipe loses
# nothing. Same render as the viewer (MANWIDTH=90 man -l FILE | col -bx), run
# niced (MAN_RENDER). Layout under <DATA>/man/:
#     <tree>/man<N>/<page file name without .gz>.txt
#     index.tsv    tree<TAB>section<TAB>name<TAB>title (NAME line)<TAB>path
#     .buildinfo.json   source path -> [mtime, size], for incremental runs

MANDIR = os.path.join(DATA, "man")
# The render command (the viewer's man paths use the same flags, so a phrase
# copied from a page is found by the search): no hyphenation, no
# justification. Part of each page's record: changing it re-renders all.
MAN_RENDER = "MANWIDTH=90 man --nh --nj -l FILE | col -bx"


_MAN_PAGE_RE = re.compile(r"^(.+)\.([0-9][a-z0-9]*)$")


def man_sources():
    """(tree label, section dir, source path, tree root) of every installed
    man page: files named <name>.<section>[.gz] in man0..man9 of each manpath
    tree and of the NetBSD tree. Anything else there (a Makefile) is not a
    page."""
    trees = []
    try:
        mp = subprocess.run(["manpath"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True).stdout.strip()
    except OSError:
        mp = ""
    for d in [x for x in mp.split(":") if x] or ["/usr/share/man"]:
        trees.append(("system", d))
    trees.append(("netbsd", os.path.join(DATA, "netbsd", "share", "man")))
    out, seen = [], set()
    for label, root in trees:
        if not os.path.isdir(root):
            continue
        for sec in sorted(os.listdir(root)):
            m = re.fullmatch(r"man([0-9])[a-z]*", sec)
            if not m:
                continue
            d = os.path.join(root, sec)
            for fn in sorted(os.listdir(d)):
                p = os.path.join(d, fn)
                base = re.sub(r"\.(gz|bz2|xz|Z)$", "", fn)
                pm = _MAN_PAGE_RE.match(base)
                if not pm or pm.group(2)[0] != m.group(1):
                    continue
                key = (label, sec, base)
                if key in seen or not os.path.isfile(p):
                    continue
                seen.add(key)
                out.append((label, sec, p, root))
    return out


def _man_source_head(path):
    import gzip
    import bz2
    import lzma
    opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(os.path.splitext(path)[1], open)
    try:
        with opener(path, "rb") as fh:
            return fh.read(4096).decode("utf-8", "replace")
    except Exception:
        return ""


def man_alias_target(path, root):
    """The page a source file only points at: a symlink, or a `.so
    man2/mmap.2` stub, followed to the end of a chain (qemu-system-arm64.1
    -> qemu-system-aarch64.1, itself `.so man1/qemu-system.1`). -> real
    path of the page, or None (not an alias, or a chain into nothing)."""
    t, seen = path, set()
    for _ in range(8):
        nxt = _man_alias_step(t, root)
        if nxt is None or nxt in seen:
            break
        seen.add(nxt)
        t = nxt
    if t == path:
        return None
    return t if _man_alias_step(t, root) is None else None


def _man_alias_step(path, root):
    if os.path.islink(path):
        t = os.path.realpath(path)
        return t if os.path.isfile(t) else None
    head = _man_source_head(path)
    body = [l for l in head.split("\n") if l.strip() and not l.startswith(('.\\"', "'\\\"", '.\\\\"'))]
    if body and len(body) <= 2:
        m = re.match(r"\.so\s+(\S+)", body[0])
        if m:
            for cand in (os.path.join(root, m.group(1)), os.path.join(os.path.dirname(path), m.group(1))):
                for ext in ("", ".gz", ".bz2", ".xz"):
                    if os.path.isfile(cand + ext):
                        return os.path.realpath(cand + ext)
    return None


def man_render(path):
    env = dict(os.environ, MANWIDTH="90", MAN_KEEP_FORMATTING="", LC_ALL=os.environ.get("LC_ALL", "C.UTF-8"))
    p = subprocess.run("nice -n 10 man --nh --nj -l %s 2>/dev/null | col -bx" % _shq(path), shell=True,
                       stdout=subprocess.PIPE, env=env, timeout=120)
    return p.stdout.decode("utf-8", "replace")


def _shq(s):
    return "'" + s.replace("'", "'\\''") + "'"


def man_title(text):
    """The NAME section's line: "bpf - perform a command on an extended BPF map"."""
    m = re.search(r"^NAME\s*\n((?:[ \t]+\S.*\n?)+)", text, re.M)
    if not m:
        return ""
    return " ".join(m.group(1).split())


def man_names(text):
    """(names the NAME line lists, its line number): "epoll_wait,
    epoll_pwait, epoll_pwait2 - wait ..." -> three names."""
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if l.strip() == "NAME" and not l.startswith(" "):
            for j in range(i + 1, min(i + 4, len(lines))):
                if lines[j].strip():
                    head = re.split(r"\s+(?:\\?-|—|–)\s+", man_title(text), maxsplit=1)[0]
                    names = [n.strip() for n in head.split(",") if n.strip()]
                    return [n for n in names if re.fullmatch(r"[\w.:+\-\[\]/]+", n)], j + 1
    return [], 1


_MAN_NOT_CONST = {"NOTE", "NOTES", "BUGS", "EXAMPLE", "EXAMPLES", "POSIX", "LINUX", "GNU", "ISO",
                  "SEE", "ALSO", "WARNING", "TODO", "FIXME", "AUTHOR", "AUTHORS", "NAME", "SYNOPSIS",
                  "DESCRIPTION", "OPTIONS", "ERRORS", "FILES", "HISTORY", "VERSIONS", "STANDARDS",
                  "AND", "THE", "FOR", "NOT", "ALL", "ANY", "DEFAULT", "USAGE"}
_TERM_LINE = re.compile(r"^( {7,})(\S.*?)\s*$")


def man_terms(text, sec):
    """Definitions inside a page, as (name, kind, line): the terms of tagged
    paragraphs (a term at its own indent, its description indented below or
    after two spaces on the same line). Sections 2-5, 7: constants and flags
    (MAP_ANONYMOUS, EAGAIN, SO_REUSEPORT: man:const), struct fields and
    other identifiers with an underscore (man:field), options (man:option);
    sections 1, 6, 8: options (`-l, --long`: man:option)."""
    lines = text.split("\n")
    out = []
    for i, line in enumerate(lines):
        m = _TERM_LINE.match(line)
        if not m:
            continue
        indent, body = len(m.group(1)), m.group(2)
        same = re.match(r"(\S.*?)\s{2,}\S", body)
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        below = nxt.strip() and (len(nxt) - len(nxt.lstrip(" "))) >= indent + 4
        if same and indent <= 14:
            term = same.group(1)
        elif below:
            term = body
        elif indent == 7 and re.fullmatch(r"[A-Z][A-Z0-9]*_[A-Z0-9_]+", body):
            term = body                  # a bare list of constants (prctl(2))
        else:
            continue
        if len(term) > 80:
            continue
        if term.startswith("-"):
            for o in re.findall(r"(?<![\w-])(--?[A-Za-z0-9?][\w-]*)", term):
                out.append((o, "man:option", i + 1))
            continue
        if sec[:1] in "16":
            continue
        first = re.split(r",\s*|\s+or\s+", term)
        for tok in first:
            tok = re.sub(r"\s*\(.*$", "", tok.strip()).strip("*;:")
            if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", tok) and tok not in _MAN_NOT_CONST:
                out.append((tok, "man:const", i + 1))
            elif re.fullmatch(r"[a-z_][a-z0-9]*_[a-z0-9_]*(?:\[\])?", tok):
                out.append((tok.rstrip("[]"), "man:field", i + 1))
            if " " in tok:
                break
    return out


def update_man(ctx):
    """Every installed man page rendered once (the viewer's render) into
    <DATA>/man/<tree>/man<N>/<name>.<sec>.txt, plus:
      index.tsv    tree, section, name, NAME line, path, kind (page | alias):
                   an alias (a symlink, a `.so` stub, or a page whose text is
                   identical to another's: epoll_pwait.2) points at the page
                   it shows; it has no text file of its own
      symbols.tsv  name, kind, path, line (as a built site's symbols.tsv):
                   every name of each NAME line and every alias
                   (man:<section>), the tagged-paragraph terms inside pages
                   (man:const, man:field, man:option)"""
    res = new_result("man pages", "man")
    t0 = time.time()
    if not shutil.which("man") or not shutil.which("col"):
        res["status"] = "skipped: man or col not installed"
        return res
    srcs = man_sources()
    bi_path = os.path.join(MANDIR, ".buildinfo.json")
    try:
        with open(bi_path, encoding="utf-8") as fh:
            bi = json.load(fh)
    except (OSError, ValueError):
        bi = {}
    old_index = {}
    for line in (read_text(os.path.join(MANDIR, "index.tsv"), "") or "").split("\n"):
        f = line.split("\t")
        if len(f) >= 5 and (len(f) < 6 or f[5] == "page"):
            old_index[f[4]] = f[:5]
    # the real file behind each source: a symlinked name (dlclose.3 ->
    # dlopen.3) must resolve to the page whose own file it is
    by_real = {}
    for label, sec, p, root in srcs:
        if not os.path.islink(p):
            by_real.setdefault(os.path.realpath(p), (label, sec, p, root))
    for label, sec, p, root in srcs:
        by_real.setdefault(os.path.realpath(p), (label, sec, p, root))
    pages, aliases, nbi, todo, dup_known = [], [], {}, [], []
    for label, sec, p, root in srcs:
        base = re.sub(r"\.(gz|bz2|xz|Z)$", "", os.path.basename(p))
        rel = os.path.join(label, sec, base + ".txt")
        tgt = man_alias_target(p, root)
        if tgt and tgt in by_real and by_real[tgt][2] != p:
            aliases.append((label, sec, base, by_real[tgt]))
            continue
        st = os.stat(p)
        stamp = [int(st.st_mtime), st.st_size]
        nbi[p] = stamp
        dup = (bi.get("_dup") or {}).get(p)
        if dup and not ctx.force and bi.get("_render") == MAN_RENDER and bi.get(p) == stamp:
            # rendered before and found to be a copy of another page
            dup_known.append((label, sec, base, dup, p, rel, stamp))
            continue
        pages.append((label, sec, p, base, rel))
        if ctx.force or bi.get("_render") != MAN_RENDER or bi.get(p) != stamp \
                or not os.path.exists(os.path.join(MANDIR, rel)):
            todo.append((label, sec, p, base, rel))
    # a copy whose original is no longer a page of its own (it became a
    # symlink alias, or went away) is a page again
    page_rels = {t[4] for t in pages}
    keep_dups = []
    for d in dup_known:
        label, sec, base, dup, p, rel, stamp = d
        if dup in page_rels:
            keep_dups.append(d)
        else:
            pages.append((label, sec, p, base, rel))
            if not os.path.exists(os.path.join(MANDIR, rel)):
                todo.append((label, sec, p, base, rel))
    dup_known = keep_dups
    res["fetch"] = {"sources": len(srcs), "aliases": len(aliases), "to render": len(todo)}
    if ctx.dry_run:
        res.update(added=sum(1 for t in todo if t[4] not in old_index),
                   changed=sum(1 for t in todo if t[4] in old_index), built=len(pages))
        res["status"] = "updated" if todo else "unchanged"
        res["seconds"] = round(time.time() - t0, 1)
        return res
    failed, rendered = [], set()

    def one(t):
        label, sec, p, base, rel = t
        if ctx.interrupted:
            return t, None
        try:
            text = man_render(p)
        except Exception as e:
            return t, e
        if not text.strip():
            return t, RuntimeError("empty render")
        out = os.path.join(MANDIR, rel)
        changed = read_text(out) != text
        if changed:
            write_atomic(out, text)
        return t, changed
    n = 0
    with cf.ThreadPoolExecutor(max_workers=ctx.jobs) as ex:
        for t, r in ex.map(one, todo):
            n += 1
            if n % 500 == 0:
                progress(target=res["target"], phase="pages", done=n, total=len(todo))
            if r is None or isinstance(r, Exception):
                failed.append("%s: %s" % (t[2], r or "interrupted"))
                nbi.pop(t[2], None)
                continue
            rendered.add(t[4])
            if t[4] not in old_index:
                res["added"] += 1
            elif r:
                res["changed"] += 1
    # every page's text, its identity, its NAME names
    info = {}
    for label, sec, p, base, rel in pages:
        text = read_text(os.path.join(MANDIR, rel))
        if text is None:
            continue
        info[rel] = (label, sec, base, text, hashlib.sha256(text.encode()).hexdigest())
    # identical text under two names (epoll_pwait.2 is a copy of
    # epoll_wait.2): the copy is an alias of the page its NAME line leads with
    by_hash = collections.defaultdict(list)
    for rel, (label, sec, base, text, h) in info.items():
        by_hash[(label, h)].append(rel)
    alias_rows = []
    dup_of = {}                         # a copy's text file -> the page kept
    for (label, h), rels in by_hash.items():
        if len(rels) < 2:
            continue
        lead = (man_names(info[rels[0]][3])[0] or [""])[0]
        res["notes"].append("identical text, kept one: %s" % ", ".join(sorted(rels)))
        keep = next((r for r in sorted(rels) if info[r][2].rsplit(".", 1)[0] == lead), sorted(rels)[0])
        for r in rels:
            if r != keep:
                dup_of[r] = keep
                alias_rows.append((info[r][0], info[r][1], info[r][2], keep))
                src = next((t[2] for t in pages if t[4] == r), None)
                if src:
                    nbi.setdefault("_dup", {})[src] = keep
                del info[r]
    for label, sec, base, target, src, _rel, _st in dup_known:
        if target in info:
            dup_of[_rel] = target
            alias_rows.append((label, sec, base, target))
            nbi.setdefault("_dup", {})[src] = target
    for label, sec, base, (tl, tsec, tp, troot) in aliases:
        tbase = re.sub(r"\.(gz|bz2|xz|Z)$", "", os.path.basename(tp))
        alias_rows.append((label, sec, base, os.path.join(tl, tsec, tbase + ".txt")))
    # text files no page owns any more (a removed page, an alias that used
    # to be rendered as a copy): every trace goes
    owned = set(info)
    removed = 0
    for root, _dirs, fns in os.walk(MANDIR):
        for fn in fns:
            if fn.endswith(".txt"):
                rel = os.path.relpath(os.path.join(root, fn), MANDIR)
                if rel not in owned:
                    os.remove(os.path.join(root, fn))
                    removed += 1
    res["removed"] = removed
    rows, syms = [], []
    for rel, (label, sec, base, text, h) in sorted(info.items()):
        names, nline = man_names(text)
        name, section = base.rsplit(".", 1)
        rows.append([label, section, name, man_title(text).replace("\t", " "), rel, "page"])
        s = "man:" + section
        tl = text.split("\n")
        for nm in ([name] + [x for x in names if x != name]):
            # the NAME line (it may wrap) that lists the name; the header line
            # for a file name the NAME section does not list
            at = 1
            k = nline
            while 0 < k <= len(tl) and tl[k - 1].strip():
                if re.search(r"(?<![\w.])%s(?![\w])" % re.escape(nm.lower()), tl[k - 1].lower()):
                    at = k
                    break
                k += 1
            syms.append((nm, s, rel, at))
        for term, kind, line in man_terms(text, section):
            syms.append((term, kind, rel, line))
    for label, sec, base, target in sorted(alias_rows):
        # an alias of a copy (g++-15 -> x86_64-linux-gnu-g++-15, whose text
        # is aarch64-linux-gnu-g++-15's): the page the copy is an alias of
        for _ in range(4):
            if target in info or target not in dup_of:
                break
            target = dup_of[target]
        if target not in info:
            continue
        name, section = base.rsplit(".", 1)
        rows.append([label, section, name, info[target][3] and man_title(info[target][3]).replace("\t", " "),
                     target, "alias"])
        syms.append((name, "man:" + base.rsplit(".", 1)[1], target, man_names(info[target][3])[1]))
    rows.sort(key=lambda f: (f[0], f[1], f[2]))
    # an identifier that is itself a page's name (a function listed in a
    # tagged paragraph of another page) is not a field of that page
    page_names = {r[0] for r in syms if r[1][4:5].isdigit()}
    syms = [r for r in syms if not (r[1] == "man:field" and r[0] in page_names)]
    seen, uniq = set(), []
    for r in syms:
        if (r[0], r[1], r[2]) not in seen:
            seen.add((r[0], r[1], r[2]))
            uniq.append(r)
    write_atomic(os.path.join(MANDIR, "index.tsv"), "".join("\t".join(f) + "\n" for f in rows))
    write_atomic(os.path.join(MANDIR, "symbols.tsv"), "".join("%s\t%s\t%s\t%d\n" % r for r in uniq))
    nbi["_render"] = MAN_RENDER
    write_atomic(bi_path, json.dumps(nbi))
    kinds = collections.Counter("name" if r[1][4:5].isdigit() else r[1][4:] for r in uniq)
    res["failed"] = len(failed)
    res["failed_pages"] = failed[:50]
    res["built"] = len(info)
    res["symbols_after"] = len(uniq)
    res["status"] = "updated" if (res["added"] or res["changed"] or removed) else "unchanged"
    res["notes"].append("%d pages, %d aliases, %d symbols (%s) in %s" % (
        len(info), sum(1 for r in rows if r[5] == "alias"), len(uniq),
        ", ".join("%s %d" % kv for kv in sorted(kinds.items())), MANDIR))
    res["seconds"] = round(time.time() - t0, 1)
    return res


# ── titles.tsv housekeeping ─────────────────────────────────────────────────

def prune_titles(ctx):
    """Rows of titles.tsv whose page no longer exists go."""
    path = os.path.join(WEBCACHE, "titles.tsv")
    with titles_lock():
        rows = read_titles(path)
        keep = collections.OrderedDict((k, v) for k, v in rows.items()
                                       if os.path.exists(os.path.join(WEBCACHE, k + ".txt")))
        if len(keep) == len(rows) or ctx.dry_run:
            return len(rows) - len(keep)
        with ctx.promote_lock:
            ctx.backup.begin("titles.tsv")
            promote_text(ctx.backup, "titles.tsv", "frozen", os.path.join(".webcache", "titles.tsv"),
                         titles_text(keep))
            ctx.backup.end("titles.tsv")
    return len(rows) - len(keep)


# ── targets, the run, reports ───────────────────────────────────────────────

def sites_on_disk():
    """(name, version, base, archive) of every built site version."""
    out = []
    if not os.path.isdir(DATA):
        return out
    for name in sorted(os.listdir(DATA)):
        pdir = os.path.join(DATA, name)
        if name.startswith(".") or not os.path.isdir(pdir):
            continue
        for ver in sorted(os.listdir(pdir)):
            src = os.path.join(pdir, ver, "site", "source.txt")
            if os.path.exists(src):
                lines = (read_text(src, "") or "").split("\n")
                out.append((name, ver.replace("~", "/"), lines[0],
                            lines[2] if len(lines) > 2 and lines[2] else None))
    return out


def plan_targets(names, plan):
    """The ordered target list: [(kind, key, payload)] and unknown names."""
    recipes = load_recipes()
    want = set(names)
    alls = not want
    group = {"sets", "sites", "books", "scripts", "git", "man"} & want
    targets, matched = [], set()

    def wanted(n, grp):
        if alls or n in want or grp in want:
            matched.add(n if n in want else grp)
            return True
        return False
    if alls or "git" in want:
        targets.append(("git", "git", None))
        matched.add("git")
    for name, rows in sorted(recipes.items()):
        if any(r["kind"] == "set" for r in rows) and wanted(name, "sets"):
            if os.path.isdir(os.path.join(DOCS, name)):
                targets.append(("set", name, rows))
            elif name in want:
                targets.append(("missing", name, "no %s in the library" % name))
    for name, rows in sorted(recipes.items()):
        if any(r["kind"] == "script" for r in rows) and not any(r["kind"] == "set" for r in rows) \
                and wanted(name, "scripts"):
            if os.path.isdir(os.path.join(DOCS, name)):
                targets.append(("script", name, rows))
    seen_sites = set()
    for name, ver, base, arch in sites_on_disk():
        one = "%s/%s" % (name, ver.replace("/", "~"))
        if one in want:
            matched.add(one)
        if one in want or wanted(name, "sites"):
            seen_sites.add((name, ver))
            srcs = [{"base": base, "archive": arch}]
            for p in plan or []:
                if p["name"] == name and p["version"] == ver:
                    srcs += [s for s in p.get("sources", []) if s not in srcs]
            targets.append(("site", "%s %s" % (name, ver), (name, ver, srcs)))
    for p in plan or []:
        one = "%s/%s" % (p["name"], p["version"].replace("/", "~"))
        if one in want:
            matched.add(one)
        if (p["name"], p["version"]) not in seen_sites and (one in want or wanted(p["name"], "sites")) \
                and p.get("sources"):
            seen_sites.add((p["name"], p["version"]))
            targets.append(("site", "%s %s" % (p["name"], p["version"]),
                            (p["name"], p["version"], p["sources"])))
    for slug, spec in sorted(BOOK_BUILDERS.items()):
        if wanted(slug, "books"):
            targets.append(("book", slug, spec))
    if alls or "man" in want:
        targets.append(("man", "man", None))
        matched.add("man")
    unknown = sorted(n for n in want if n not in matched and n not in group)
    return targets, unknown


def run_target(kind, key, payload, ctx):
    try:
        if kind == "set":
            return update_set(key, payload, ctx)
        if kind == "script":
            return update_script(key, payload, ctx)
        if kind == "site":
            name, ver, srcs = payload
            return update_site(name, ver, srcs, ctx)
        if kind == "book":
            return update_book(key, payload, ctx)
        if kind == "man":
            return update_man(ctx)
        if kind == "missing":
            r = new_result(key, "set")
            r["status"] = "skipped: " + payload
            return r
    except Interrupted:
        r = new_result(key, kind)
        r["status"] = "skipped: interrupted"
        return r
    except Exception as e:
        import traceback
        r = new_result(key, kind)
        r["status"] = "kept-old: error"
        r["errors"].append("%s: %s" % (type(e).__name__, e))
        r["notes"].append(traceback.format_exc()[-1500:])
        return r


def summary_entry(r):
    """The DOCSBUILD-SUMMARY form of a result (no bulky internals)."""
    out = {k: v for k, v in r.items() if not k.startswith("_")}
    for k in ("failed_pages", "removed_pages", "kept_pages", "shrunk_pages", "skipped_pages",
              "changed_pages", "added_pages"):
        out[k] = out.get(k, [])[:50]
    out["pages"] = dict(added=r.get("added", 0), changed=r.get("changed", 0), removed=r.get("removed", 0),
                        failed=r.get("failed", 0), skipped=r.get("skipped", 0), built=r.get("built", 0))
    return out


def write_report(results, ctx, extra, kind="update"):
    os.makedirs(REPORTS, exist_ok=True)
    stamp = ctx.run_id
    base = os.path.join(REPORTS, ("%s" if kind == "update" else kind + "-%s") % stamp)
    stat = collections.Counter(r["status"].split(":")[0] for r in results)
    lines = ["# :DocsUpdate report %s%s" % (stamp, " (dry run: nothing promoted)" if ctx.dry_run else ""),
             "",
             "%d targets: %s. %s" % (len(results), ", ".join("%d %s" % (n, s) for s, n in sorted(stat.items())),
                                     extra.get("time", "")),
             ""]
    for note in extra.get("notes", []):
        lines.append("- " + note)
    if extra.get("notes"):
        lines.append("")
    lines += ["| target | status | +added | ~changed | -removed | failed | lint (MUST_BE_ZERO) | symbols | audit | s |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    try:
        must = set(_lint().MUST_BE_ZERO)
    except Exception:
        must = set()
    for r in results:
        r = dict(new_result(r.get("target", "?"), r.get("kind", "?")), **r)
        if r["kind"] in ("git", "tags") and (r["status"] == "unchanged" or r["status"].startswith("skipped")):
            continue
        la = sum(v for k, v in r.get("lint_after", {}).items() if k in must)
        sym = ""
        if r.get("symbols_after") is not None:
            sym = "%s -> %s" % (r.get("symbols_before"), r.get("symbols_after"))
        lines.append("| %s | %s | %d | %d | %d | %d | %s | %s | %s | %s |" % (
            r["target"], r["status"].replace("|", "/"), r.get("added", 0), r.get("changed", 0),
            r.get("removed", 0), r.get("failed", 0), la if r.get("lint_after") else "",
            sym, r.get("audit", ""), r.get("seconds", "")))
    gits = [r for r in results if r["kind"] == "git"]
    if gits:
        lines.append("")
        lines.append("Git clones: %d checked, %d updated, %d pinned to a tag, %d failed." % (
            len(gits), sum(r["status"] == "updated" for r in gits),
            sum(r["status"] == "skipped: pinned to a tag" for r in gits),
            sum(r["status"].startswith("kept-old") for r in gits)))
    for r in results:
        interesting = r["status"] != "unchanged" or r.get("failed_pages") or r.get("kept_pages") \
            or r.get("removed_pages")
        if r["kind"] in ("git", "tags") or not interesting or r["status"].startswith("skipped: pinned"):
            continue
        lines += ["", "## %s: %s" % (r["target"], r["status"]), ""]
        for g in ("conversion", "content", "lint", "symbols", "anchors", "audit", "tests"):
            gr = r.get("gates", {}).get(g)
            if gr:
                lines.append("- **%s** %s: %s" % (g, "ok" if gr.get("ok") else "FAILED", gr.get("detail", "")))
                for w in gr.get("where", [])[:10]:
                    lines.append("    - %s" % w)
        if r.get("lint_before") or r.get("lint_after"):
            lines.append("- lint on the rebuilt pages: before %s, after %s" % (
                json.dumps(r.get("lint_before", {})), json.dumps(r.get("lint_after", {}))))
        for title, key in (("Changed", "changed_pages"), ("Added", "added_pages"),
                           ("Failed (kept the old copy)", "failed_pages"), ("Removed upstream", "removed_pages"),
                           ("Kept although gone upstream / not fetched", "kept_pages"),
                           ("Shrunk (kept the old copy)", "shrunk_pages"), ("Skipped", "skipped_pages"),
                           ("Symbols removed upstream", "symbols_removed_upstream"),
                           ("Symbols lost by the build", "symbols_lost")):
            items = r.get(key) or []
            if items:
                lines.append("- %s (%d):" % (title, len(items)))
                lines += ["    - %s" % i for i in items[:40]]
                if len(items) > 40:
                    lines.append("    - ... %d more" % (len(items) - 40))
        for n in r.get("notes", [])[:10]:
            lines.append("- note: %s" % n.replace("\n", " | ")[:600])
        for e in r.get("errors", [])[:5]:
            lines.append("- error: %s" % e.replace("\n", " | ")[:600])
    if not ctx.dry_run and any(r.get("promoted") for r in results):
        lines += ["", "Undo: `:DocsUpdate --rollback [set]` (backups in %s)." % ctx.backup.dir]
    text = "\n".join(lines) + "\n"
    write_atomic(base + ".md", text)
    data = dict(run=stamp, kind=kind, dry_run=ctx.dry_run, time=time.time(), extra=extra,
                targets=[summary_entry(r) for r in results])
    write_atomic(base + ".json", json.dumps(data, indent=1, ensure_ascii=False))
    latest = "latest" if kind == "update" else "latest-" + kind
    write_atomic(os.path.join(REPORTS, latest + ".md"), text)
    write_atomic(os.path.join(REPORTS, latest + ".json"), json.dumps(data, indent=1, ensure_ascii=False))
    return base + ".md"


def _lock_path(key):
    return os.path.join(os.path.dirname(LOCKFILE), "docs-locks",
                        re.sub(r"[^\w.+-]+", "_", key)[:120] + ".lock")


def target_keys(targets):
    """Lock keys of an update's targets: one per set, script set, site
    version, book; "git" and "man" for those steps."""
    keys = []
    for kind, key, payload in targets:
        if kind == "site":
            keys.append("site:%s %s" % (payload[0], payload[1]))
        elif kind in ("git", "man"):
            keys.append(kind)
        else:
            keys.append("%s:%s" % ("set" if kind == "missing" else kind, key))
    return keys


def acquire_locks(keys, wait=0):
    """Per-target locks (flock: a killed holder releases them). Two runs
    that share no target proceed side by side; a run that wants a target
    another run holds waits up to `wait` seconds, else gives up. All or
    nothing, taken in sorted order. -> (handles, None) or (None, holder)."""
    keys = sorted(set(keys))
    t0 = time.time()
    while True:
        got, busy = [], None
        for k in keys:
            p = _lock_path(k)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            fh = open(p, "a+")
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                    raise
                fh.seek(0)
                busy = "%s (pid %s)" % (k, fh.read().strip() or "?")
                fh.close()
                break
            got.append(fh)
        if busy is None:
            for fh in got:
                fh.seek(0)
                fh.truncate()
                fh.write(str(os.getpid()))
                fh.flush()
            return got, None
        for fh in got:
            fcntl.flock(fh, fcntl.LOCK_UN)
            fh.close()
        if time.time() - t0 >= wait:
            return None, busy
        time.sleep(2)


def acquire_lock(wait=0):
    """The update lock (flock: a killed holder releases it). With `wait`,
    try for that many seconds before giving up."""
    os.makedirs(os.path.dirname(LOCKFILE), exist_ok=True)
    fh = open(LOCKFILE, "a+")
    t0 = time.time()
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError as e:
            if e.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                raise
            if time.time() - t0 < wait:
                time.sleep(2)
                continue
            fh.seek(0)
            holder = fh.read().strip()
            fh.close()
            return None, holder
    fh.seek(0)
    fh.truncate()
    fh.write(str(os.getpid()))
    fh.flush()
    return fh, None


def cmd_update(args):
    """`update`: the verified update. Returns the exit status. Locks are per
    target: runs over different sets or site versions proceed side by side."""
    os.environ.setdefault("DOCS_MEDIA_ROOT", MEDIA_POOL)
    plan = []
    if getattr(args, "sites_plan", None):
        try:
            with open(args.sites_plan, encoding="utf-8") as fh:
                plan = json.load(fh)
        except (OSError, ValueError):
            plan = []
    if getattr(args, "rollback", False):
        keys = ["rollback"] + ["set:%s" % n for n in args.names]
    else:
        keys = target_keys(plan_targets(args.names, plan)[0]) or ["(empty)"]
    lock, holder = acquire_locks(keys, wait=getattr(args, "wait_lock", 0) or 0)
    if lock is None:
        msg = "another docs update is running (lock on %s; lock dir %s)" % (
            holder or "?", os.path.dirname(_lock_path("x")))
        log(msg)
        sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([dict(
            target="(run)", kind="run", status="skipped: " + msg)]) + "\n")
        return 3
    ctx = Ctx(args)
    _CURRENT["ctx"] = ctx
    t0 = time.time()

    def on_signal(signum, _frame):
        if not ctx.interrupted:
            log("interrupted (signal %d): finishing the current step, promoting nothing more" % signum)
        ctx.interrupted = True
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        try:
            signal.signal(s, on_signal)
        except (ValueError, OSError):
            pass
    if getattr(args, "rollback", False):
        results = rollback(args.names)
        path = write_report(results, ctx, {"time": "rollback"}, kind="rollback")
        sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([summary_entry(r) for r in results]) + "\n")
        sys.stdout.write("DOCSBUILD-REPORT %s\n" % path)
        return 0 if all(r["status"] in ("rolled-back",) or r["status"].startswith("skipped")
                        for r in results) else 1
    notes = ["recovered: " + x for x in recover_interrupted()]
    _RUN["memo"] = {}
    _RUN["fresh"] = (getattr(args, "fresh", 0) or 0) * 3600
    _RUN["offline"] = bool(getattr(args, "offline", False))
    plan = []
    if getattr(args, "sites_plan", None):
        try:
            with open(args.sites_plan, encoding="utf-8") as fh:
                plan = json.load(fh)
        except (OSError, ValueError) as e:
            notes.append("sites plan unreadable: %s" % e)
    targets, unknown = plan_targets(args.names, plan)
    results = []
    ctx.n = len(targets)
    progress(phase="start", total=len(targets), dry_run=ctx.dry_run)
    # git first (book and site sources may depend on fresh clones)
    rest = []
    for t in targets:
        if t[0] == "git":
            if not getattr(args, "no_git", False):
                results += update_git(ctx, {p["name"] for p in plan})
                # version lists (the site providers' were fetched by :DocsUpdate
                # just before the run, for its plan)
                results += refresh_tags(ctx, skip={p["name"] for p in plan})
        else:
            rest.append(t)
    sets = [t for t in rest if t[0] in ("set", "missing")]
    others = [t for t in rest if t[0] not in ("set", "missing")]
    done = [0]

    def finished(r):
        done[0] += 1
        progress(phase="target", done=done[0], total=len(rest), target=r["target"],
                 status=r["status"])
        log("%s: %s (%s added, %s changed, %s removed, %s failed)" % (
            r["target"], r["status"], r.get("added", 0), r.get("changed", 0),
            r.get("removed", 0), r.get("failed", 0)))
    par = max(1, getattr(args, "parallel", 3) or 1)
    if sets:
        with cf.ThreadPoolExecutor(max_workers=par) as ex:
            futs = {ex.submit(run_target, k, key, p, ctx): key for k, key, p in sets}
            order = {key: i for i, (_k, key, _p) in enumerate(sets)}
            got = []
            for f in cf.as_completed(futs):
                r = f.result()
                finished(r)
                got.append(r)
            got.sort(key=lambda r: order.get(r["target"], 0))
            results += got
    for k, key, p in others:
        if ctx.interrupted:
            r = new_result(key if k != "book" else "book " + key, k)
            r["status"] = "skipped: interrupted"
        else:
            r = run_target(k, key, p, ctx)
        finished(r)
        results.append(r)
    for n in unknown:
        r = new_result(n, "unknown")
        r["status"] = "skipped: unknown target (no recipe, site or book of that name)"
        results.append(r)
    if not ctx.interrupted:
        bm = refresh_books_md(ctx, results)
        if bm:
            notes.append(bm)
        pruned = prune_titles(ctx)
        if pruned:
            notes.append("titles.tsv: %d rows without a page %s" % (
                pruned, "would be dropped" if ctx.dry_run else "dropped"))
    else:
        notes.append("interrupted: the remaining targets were not run; nothing half-promoted")
    ctx.backup.close()
    prune_backups()
    c = _RUN["counts"]
    notes.append("requests: %d answered 304, %d answered 200, %d not modified locally (cached/fresh), "
                 "%d errors" % (c.get("304", 0), c.get("200", 0), c.get("cached", 0) + c.get("fresh", 0),
                                sum(v for k, v in c.items() if k not in ("304", "200", "cached", "fresh"))))
    if _RUN["offline"]:
        notes.append("the network was unreachable: everything kept its old copy")
    el = time.time() - t0
    path = write_report(results, ctx, {"time": "%.0f s." % el, "notes": notes,
                                       "args": sys.argv[1:]})
    sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([summary_entry(r) for r in results],
                                                       ensure_ascii=False) + "\n")
    sys.stdout.write("DOCSBUILD-REPORT %s\n" % path)
    sys.stdout.flush()
    log("report: %s (%.0f s)" % (path, el))
    bad = [r for r in results if not (r["status"] in ("updated", "unchanged")
                                      or (r["status"].startswith("skipped") and r["kind"] != "unknown"))]
    if ctx.interrupted:
        return 130
    return 1 if bad else 0


def _cached_toc(name, ver, site, mdrels):
    """toc_order over a built site's pages using only cached HTML, or None."""
    src = (read_text(os.path.join(site, "source.txt"), "") or "").split("\n")
    base = src[0] if src else ""
    arch = src[2] if len(src) > 2 and src[2] else None
    if not base:
        return None
    if not base.endswith("/"):
        base += "/"
    local = None
    if arch:
        try:
            local = _archive_root(os.path.join(HTMLCACHE, "archives", sha(arch)), arch)
        except Exception:
            local = None
    pages = {m[:-3] + ".html" for m in mdrels}

    def get(rel):
        if local:
            data = read_bytes(os.path.join(local, rel))
        else:
            u = site_url(base, rel).split("#", 1)[0]
            data = read_bytes(os.path.join(HTMLCACHE, sha(u)[:2], sha(u)))  # cache only
        if data is None:
            raise RuntimeError("not cached")
        return data
    try:
        get("index.html" if "index.html" in pages else sorted(pages)[0])
    except Exception:
        return None
    _r, selector, _c, _cl = site_recipe(name)
    return toc_order(base, None, local, pages, getter=get, selectors=selector)


def cmd_booksymbols(args):
    """`booksymbols [NAME ...]`: write the book index (book_symbols.py) of
    every chapter book (<book>/symbols.tsv) and of every frozen set whose
    symbol source is the book default or whose inventory documents no API
    (<set>/symbols.tsv), from the pages on disk. Nothing is fetched or
    rebuilt; each file is backed up (`update --rollback booksymbols:NAME`).
    Later updates write the same index through the gates."""
    want = set(args.names)
    recipes = load_recipes()
    books = [(slug, spec["dest"]) for slug, spec in sorted(BOOK_BUILDERS.items())
             if os.path.isdir(os.path.join(DOCS, spec["dest"])) and (not want or slug in want)]
    sets = []
    for n in sorted(recipes):
        if want and n not in want:
            continue
        if not any(r["kind"] == "set" for r in recipes[n]) or not os.path.exists(os.path.join(DOCS, n, "index.tsv")):
            continue
        kind = symbol_source(n, recipes[n])
        if kind == BOOK_SYMBOLS or not os.path.exists(os.path.join(DOCS, n, "symbols.tsv")):
            sets.append((n, kind))
    keys = ["book:%s" % b for b, _d in books] + ["set:%s" % n for n, _k in sets]
    lock, holder = (None, None) if args.dry_run else acquire_locks(keys or ["(empty)"], wait=7200)
    if lock is None and not args.dry_run:
        log("another docs update is running (lock on %s)" % (holder or "?"))
        return 3
    ctx = Ctx(args)
    results = []

    def put(target, rel, text):
        r = new_result(target, "booksymbols")
        old = read_text(os.path.join(DOCS, rel), "") or ""
        r["symbols_before"], r["symbols_after"] = old.count("\n"), text.count("\n")
        if not text:
            r["status"] = "skipped: no headings or code names"
        elif text == old:
            r["status"] = "unchanged"
        elif ctx.dry_run:
            r["status"] = "updated"
        else:
            with ctx.promote_lock:
                ctx.backup.begin(target)
                promote_text(ctx.backup, target, "frozen", rel, text)
                ctx.backup.end(target)
            r["status"], r["promoted"] = "updated", True
        log("%s: %s (%d -> %d rows)" % (target, r["status"], r["symbols_before"], r["symbols_after"]))
        results.append(r)

    for slug, dest in books:
        root = os.path.relpath(book_root(os.path.join(DOCS, dest)), DOCS)
        old = os.path.join(dest, "symbols.tsv")
        if root != dest and os.path.exists(os.path.join(DOCS, old)) and not args.dry_run:
            # (an index once written beside an mdBook's src/: it lives in src/)
            with ctx.promote_lock:
                ctx.backup.begin("booksymbols:" + slug)
                ctx.backup.save("booksymbols:" + slug, "frozen", old, op="delete")
                os.remove(os.path.join(DOCS, old))
                ctx.backup.end("booksymbols:" + slug)
        put("booksymbols:" + slug, os.path.join(root, "symbols.tsv"), book_symbols_text(os.path.join(DOCS, root)))
    for n, kind in sets:
        rows = recipes[n]
        try:
            syms = compute_symbols(
                n, kind, collapse_fragments(set_urls(n), rows)[0],
                lambda u: os.path.exists(os.path.join(WEBCACHE, sha(u) + ".txt")), _anc, rows, False, 0,
                text=lambda u: read_text(os.path.join(WEBCACHE, sha(u) + ".txt"), ""))
        except Exception as e:
            r = new_result("booksymbols:" + n, "booksymbols")
            r["status"] = "kept-old: symbols"
            r["errors"].append(str(e)[:300])
            log("booksymbols:%s: %s" % (n, e))
            results.append(r)
            continue
        if syms is None:
            continue
        put("booksymbols:" + n, os.path.join(n, "symbols.tsv"),
            symbols_text([x for x in syms if "\t" not in x[0] and "\n" not in x[0]]))
    ctx.backup.close()
    write_report(results, ctx, {"time": "booksymbols"}, kind="booksymbols")
    sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([summary_entry(x) for x in results]) + "\n")
    return 0


def cmd_reindex(args):
    """`reindex [NAME|NAME/VERSION ...]`: rewrite every built site's
    index.tsv from the .md files already on disk (each page's own h1, made
    unique per section), keeping the order and the sections. No page is
    rebuilt; each rewritten index is backed up (`update --rollback reindex:NAME`)."""
    want = set(args.names)
    keys = ["site:%s %s" % (n, v) for n, v, _b, _a in sites_on_disk()
            if not want or n in want or "%s/%s" % (n, v.replace("/", "~")) in want]
    lock, holder = (None, None) if args.dry_run else acquire_locks(keys, wait=7200)
    if lock is None and not args.dry_run:
        log("another docs update is running (lock on %s)" % (holder or "?"))
        return 3
    ctx = Ctx(args)
    results = []
    for name, ver, _b, _a in sites_on_disk():
        one = "%s/%s" % (name, ver.replace("/", "~"))
        if want and name not in want and one not in want:
            continue
        vdir, site, _new = site_dirs(name, ver)
        idx = os.path.join(site, "index.tsv")
        items = []
        for line in (read_text(idx, "") or "").split("\n"):
            f = line.split("\t")
            if len(f) != 3:
                continue
            t = md_title(read_text(os.path.join(site, f[2]), "") or "") or f[1]
            items.append([f[0], t, f[2]])
        # Sections and order again from the site's own contents tree, read
        # from the cached HTML (the unpacked archive, or the HTML cache; no
        # request is made). Without it, only the rows an older build filed
        # under a directory name or "(other)" are moved.
        toc = _cached_toc(name, ver, site, [it[2] for it in items])
        if toc:
            ordered, ttitles = toc
            old_title = {it[2]: it[1] for it in items}
            items = []
            for sec, relh in ordered:
                relm = relh[:-5] + ".md"
                if relm in old_title:
                    t = md_title(read_text(os.path.join(site, relm), "") or "") or ttitles.get(relh) \
                        or old_title[relm]
                    items.append([sec, t, relm])
            r_note = "sections from the site's contents tree"
        else:
            r_note = "no cached HTML: sections kept"
        secs = {it[0] for it in items}
        stray = [it for it in items if it[0] == "(other)" or
                 (it[0] == it[2].split("/")[0] and "/" in it[2])]
        good = [(re.sub(r"\.md$", ".html", it[2]), it[0]) for it in items if it not in stray]
        for it in stray:
            new_sec = unreached_section(re.sub(r"\.md$", ".html", it[2]), good)
            if new_sec != "(other)" or it[0] == "(other)":
                it[0] = new_sec
        del secs
        items = site_hook_index(name, items, lambda relm: read_text(os.path.join(site, relm), "") or "")
        rows = "".join(unique_titles(items))
        old = read_text(idx, "")
        target = "reindex:%s %s" % (name, ver)
        r = new_result(target, "reindex")
        r["notes"].append(r_note)
        before = collections.Counter(l.split("\t")[1] for l in old.split("\n") if l.count("\t") == 2)
        after = collections.Counter(l.split("\t")[1] for l in rows.split("\n") if l.count("\t") == 2)
        r["notes"].insert(0, "most common title before: %s; after: %s; sections: %s" % (
            before.most_common(1), after.most_common(1),
            len({l.split("\t")[0] for l in rows.split("\n") if l})))
        if rows == old:
            r["status"] = "unchanged"
        elif ctx.dry_run:
            r["status"] = "updated"
        else:
            with ctx.promote_lock:
                ctx.backup.begin(target)
                promote_text(ctx.backup, target, "data", os.path.relpath(idx, DATA), rows)
                ctx.backup.end(target)
            r["status"] = "updated"
            r["promoted"] = True
        r["changed"] = sum(1 for a, b in zip(old.split("\n"), rows.split("\n")) if a != b)
        log("%s %s: %s (%d rows changed; %s)" % (name, ver, r["status"], r["changed"], r["notes"][0]))
        results.append(r)
    ctx.backup.close()
    write_report(results, ctx, {"time": "reindex"}, kind="reindex")
    sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([summary_entry(r) for r in results]) + "\n")
    return 0


def cmd_resymbol(args):
    """`resymbol [NAME|NAME/VERSION ...]`: rewrite every built site's
    symbols.tsv from its objects.inv (the cached copy or the unpacked
    archive; nothing is fetched) and the pages on disk, plus the names the
    inventory lacks (site_extra_symbols). No page is rebuilt; backed up."""
    want = set(args.names)
    keys = ["site:%s %s" % (n, v) for n, v, _b, _a in sites_on_disk()
            if not want or n in want or "%s/%s" % (n, v.replace("/", "~")) in want]
    lock, holder = (None, None) if args.dry_run else acquire_locks(keys, wait=7200)
    if lock is None and not args.dry_run:
        log("another docs update is running (lock on %s)" % (holder or "?"))
        return 3
    ctx = Ctx(args)
    results = []
    for name, ver, base, arch in sites_on_disk():
        one = "%s/%s" % (name, ver.replace("/", "~"))
        if want and name not in want and one not in want:
            continue
        _vdir, site, _new = site_dirs(name, ver)
        target = "resymbol:%s %s" % (name, ver)
        r = new_result(target, "resymbol")
        if site_recipe(name)[0].get("mode") == "mdrepo":
            r["status"] = "skipped: an mdrepo site's builder writes its symbols (update it)"
            results.append(r)
            continue
        inv_data = None
        if arch:
            d = os.path.join(HTMLCACHE, "archives", sha(arch))
            try:
                inv_data = read_bytes(os.path.join(_archive_root(d, arch), "objects.inv"))
            except Exception:
                inv_data = None
        if inv_data is None:
            f = fetch_ex(urllib.parse.urljoin(base if base.endswith("/") else base + "/", "objects.inv"),
                         refresh=False)
            inv_data = f.data
        if not inv_data:
            r["status"] = "skipped: no cached objects.inv"
            results.append(r)
            continue
        inv = read_inventory(inv_data)
        built = {}
        for relmd, path in tree_files(site, (".md",)).items():
            built[relmd[:-3] + ".html"] = (read_anc(path[:-3] + ".anc"), read_text(path, "") or "")
        syms, _m = site_symbol_rows(inv, built)
        known = {x.split("\t")[0] for x in syms}
        landed = {(x.split("\t")[2], int(x.split("\t")[3])) for x in syms}
        extra = site_extra_symbols(built, known, landed)
        text = "".join(syms) + "".join("%s\t%s\t%s\t%d\n" % x for x in extra)
        hook = site_hook_symbols(name, built, syms + ["%s\t%s\t%s\t%d\n" % x for x in extra], ver)
        text += "".join(hook)
        text = "".join(clean_symbol_lines(text.splitlines(True)))
        old = read_text(os.path.join(site, "symbols.tsv"), "") or ""
        r["symbols_before"], r["symbols_after"] = old.count("\n"), text.count("\n")
        kinds = collections.Counter(x[1] for x in extra)
        r["notes"].append("added beyond objects.inv: " + ", ".join("%s %d" % kv for kv in sorted(kinds.items())))
        if text == old:
            r["status"] = "unchanged"
        elif ctx.dry_run:
            r["status"] = "updated"
        else:
            with ctx.promote_lock:
                ctx.backup.begin(target)
                promote_text(ctx.backup, target, "data", os.path.relpath(os.path.join(site, "symbols.tsv"), DATA), text)
                ctx.backup.end(target)
            r["status"], r["promoted"] = "updated", True
        log("%s %s: %s (%d -> %d rows; %s)" % (name, ver, r["status"], r["symbols_before"],
                                               r["symbols_after"], r["notes"][0]))
        results.append(r)
    ctx.backup.close()
    write_report(results, ctx, {"time": "resymbol"}, kind="resymbol")
    sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([summary_entry(x) for x in results]) + "\n")
    return 0


def cmd_site(args):
    """`site` without --out: build into site.new, verify, promote. Waits
    (up to an hour) for another update or site build to finish."""
    lock, holder = acquire_locks(["site:%s %s" % (args.name, args.version)], wait=3600)
    if lock is None:
        log("another docs update is running (lock on %s)" % (holder or "?"))
        return 3
    ctx = Ctx(args)
    _RUN["memo"] = {}
    r = update_site(args.name, args.version, [{"base": args.base, "archive": args.archive}], ctx)
    ctx.backup.close()
    log("%s: %s" % (r["target"], r["status"]))
    for g, v in r["gates"].items():
        if not v.get("ok", True):
            log("  gate %s: %s" % (g, v.get("detail")))
    sys.stdout.write("DOCSBUILD-SUMMARY " + json.dumps([summary_entry(r)], ensure_ascii=False) + "\n")
    write_report([r], ctx, {"time": "%.0f s." % r["seconds"]}, kind="site")
    _vdir, site, _new = site_dirs(args.name, args.version)
    if r["status"] in ("updated", "unchanged") and (ctx.dry_run or os.path.exists(os.path.join(site, "index.tsv"))):
        return 0
    return 1


# ── cli ─────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) // 2))
    ap.add_argument("--delay", type=float, default=0.25,
                    help="seconds between requests to one host")
    ap.add_argument("--refresh", action="store_true",
                    help="revalidate cached HTML with the server")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="update: rebuild every page even when nothing changed")
    ap.add_argument("--out", help="write here instead of the real location")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("set")
    s1.add_argument("names", nargs="+")
    s2 = sub.add_parser("site")
    s2.add_argument("name")
    s2.add_argument("version")
    s2.add_argument("base")
    s2.add_argument("--archive")
    s2.add_argument("--dry-run", action="store_true", dest="dry_run_sub")
    s2.add_argument("--force", action="store_true", dest="force_sub")
    s4 = sub.add_parser("update", help="verified update of every set, site version, "
                        "book and git clone (or just the ones named)")
    s4.add_argument("names", nargs="*")
    s4.add_argument("--dry-run", action="store_true", dest="dry_run_sub",
                    help="build and verify, promote nothing")
    s4.add_argument("--force", action="store_true", dest="force_sub",
                    help="rebuild every page even when its HTML and converter are unchanged")
    s4.add_argument("--rollback", action="store_true",
                    help="restore the newest promotion of the named targets (or of the last run)")
    s4.add_argument("--sites-plan", help="JSON [{name, version, sources: [{base, archive}]}]: "
                    "the site versions to keep downloaded (:DocsUpdate's window)")
    s4.add_argument("--offline", action="store_true", help="make no request (test)")
    s4.add_argument("--no-refresh", action="store_true",
                    help="use the cached HTML as it is; fetch only pages never fetched "
                         "(a throttled host: fill the gaps without revalidating everything)")
    s4.add_argument("--wait-lock", type=float, default=0, metavar="SECONDS",
                    help="wait this long for another update / site build to finish")
    s4.add_argument("--no-git", action="store_true", help="leave the git clones alone")
    s4.add_argument("--fresh", type=float, default=0,
                    help="hours within which a page checked before is not asked again")
    s4.add_argument("--parallel", type=int, default=3, help="frozen sets updated at once")
    s4.add_argument("--skip-gates", default="", help="comma list: audit,tests (debugging only)")
    s4.add_argument("--accept-lint", action="append", metavar="SET:category=+N",
                    help="accept a reviewed growth of one lint category for one target (logged "
                         "in the report); repeatable; never for MUST_BE_ZERO categories")
    s4.add_argument("--accept-reason", default="", help="why the --accept-lint growth is correct")
    s5 = sub.add_parser("symbols", help="write symbols.tsv for frozen sets "
                        "(all known ones when none is named)")
    s5.add_argument("names", nargs="*")
    s3 = sub.add_parser("page", help="convert one URL to stdout (for testing)")
    s3.add_argument("url")
    s3.add_argument("--selector", default="")
    s3.add_argument("--opts", default="sphinx,anc,abs")
    s3.add_argument("--clean", default="")
    s3.add_argument("--mode", default="content")
    s3.add_argument("--anc", metavar="OUT", help="write the anchors (id<TAB>line) to OUT")
    s7 = sub.add_parser("reindex", help="rewrite the built sites' index.tsv from the pages on "
                        "disk (titles = each page's own h1), rebuilding nothing")
    s7.add_argument("names", nargs="*")
    s8b = sub.add_parser("booksymbols", help="write the book symbol index (headings, code names) of "
                         "the chapter books and of the sets with no other symbol source")
    s8b.add_argument("names", nargs="*")
    s8 = sub.add_parser("resymbol", help="rewrite the built sites' symbols.tsv from the cached "
                        "objects.inv and the pages on disk, rebuilding nothing")
    s8.add_argument("names", nargs="*")
    s9 = sub.add_parser("titles", help="rewrite the titles.tsv rows of crawl= sets from the "
                        "pages already cached (no request)")
    s9.add_argument("names", nargs="*")
    s6 = sub.add_parser("rollback", help="same as update --rollback")
    s6.add_argument("names", nargs="*")
    args = ap.parse_args()
    args.dry_run = args.dry_run or getattr(args, "dry_run_sub", False)
    args.force = args.force or getattr(args, "force_sub", False)

    if args.cmd == "set":
        recipes = load_recipes()
        ok = True
        for name in args.names:
            if name not in recipes:
                log("%s: no recipe in recipes.tsv" % name)
                ok = False
                continue
            ok = build_set(name, recipes[name], args) and ok
        sys.exit(0 if ok else 1)
    if args.cmd == "site":
        if args.out:
            sys.exit(0 if build_site(args.name, args.version, args.base, args) else 1)
        sys.exit(cmd_site(args))
    if args.cmd == "symbols":
        ok = True
        recipes = load_recipes()
        names = args.names or sorted(set(SYMBOL_SOURCES) | {n for n, rows in recipes.items()
                                                           if symbol_source(n, rows)})
        for n in names:
            try:
                ok = build_symbols(n, args) and ok
            except Exception as e:
                log("%s: %s" % (n, e))
                ok = False
        sys.exit(0 if ok else 1)
    if args.cmd == "titles":
        recipes = load_recipes()
        names = args.names or sorted(n for n, rows in recipes.items()
                                     if any("crawl=" in (r["copts"] or "") for r in rows))
        for n in names:
            urls = crawl_reach(n, recipes.get(n, []))
            before = sum(1 for v in read_titles().values() if v[0] == n)
            if not args.dry_run:
                merge_titles(n, urls, recipes.get(n, []))
            after = sum(1 for v in read_titles().values() if v[0] == n)
            log("%s: %d crawled pages cached; titles.tsv rows %d -> %d" % (n, len(urls), before, after))
        sys.exit(0)
    if args.cmd == "resymbol":
        sys.exit(cmd_resymbol(args))
    if args.cmd == "booksymbols":
        sys.exit(cmd_booksymbols(args))
    if args.cmd == "reindex":
        sys.exit(cmd_reindex(args))
    if args.cmd in ("update", "rollback"):
        if args.cmd == "rollback":
            args.rollback = True
        sys.exit(cmd_update(args))
    if args.cmd == "page":
        data, _ = fetch(args.url, refresh=args.refresh, delay=args.delay)
        sel = args.selector.split(" || ") if args.selector else SPHINX_SELECTORS
        md, anchors = convert(decode(data), args.mode, sel, args.url, args.opts,
                              args.clean, "anchors")
        sys.stdout.write(md)
        if args.anc:
            write_atomic(os.path.abspath(args.anc), anc_text(anchors))
        log("%d anchors" % len(anchors))


if __name__ == "__main__":
    main()
