"""Adversarial tests of the :DocsUpdate / :DocsCheck pipeline (docsbuild.py
`update`, docscheck.py), written against the spec (UPDATE_SPEC.md):

    stage -> verify (conversion, lint, content, symbols, audit, anchors,
    tests) -> promote atomically (backup kept) -> report

Everything runs the REAL tools as subprocesses against a LOCAL HTTP server
(http.server in a thread) that serves fake doc sites built from
fixtures/update/:

    /sphinx/   updtest-sphinx   7 Sphinx (alabaster) pages, a PDF row, and an
                                objects.inv (zlib, v2) with 100 functions
    /blog/     updtest-blog     4 WordPress-like posts
    /lwn/      updtest-blog     an LWN article (recipe opt reject=lwn)
    /manual/   updtest-manual   one long page, 4 #fragment rows (slice opt)
    /ref/      updtest-ref      an index page whose 3 probe pages are reached
                                only through crawl= (titles.tsv rows)
    /site/1.0/ updsite 1.0      a whole Sphinx site (toctree + objects.inv)

Every location is overridden into a temp dir (NVIM_DOCS_FROZEN, _DATA,
_HTMLCACHE, _STATE, _RECIPES, plus HOME and XDG_*), so the real library is
never touched and no real network is used. The module refuses to run (skips)
unless docsbuild.py reads all five NVIM_DOCS_* variables, so an older
docsbuild can never be pointed at the real library by this file.

The library is built once (setUpModule) and restored before every test, so
the tests are independent and can run in any order.

Run:
    cd ~/.config/nvim && python3 -m unittest Resources/tools/tests/test_update.py -v
(or: python3 -m unittest discover -s Resources/tools/tests -p 'test_update*.py' -v)

Where the spec is silent the SAFER behaviour is required; each such choice is
written in the docstring of the test that relies on it (search "AMBIGUITY").
Interface assumptions (the contract proposed to the pipeline's author):
  * `docsbuild.py --jobs N --delay 0 update [--dry-run] [--force] [names]`,
    `docsbuild.py update --rollback [names]` (flags found from --help);
  * one stdout line `DOCSBUILD-SUMMARY <json>`: a list of target dicts or
    {"targets": [...]}; per target "target", "status" (updated / unchanged /
    kept-old: <gate> / skipped: <reason>), counts added/changed/removed/failed/
    skipped at top level or under "pages";
  * exit 0 iff no target is kept-old and no lock refused the run (AMBIGUITY:
    the spec gives no exit status; a run that kept anything old reports
    failure so a caller notices);
  * reports and backups somewhere under NVIM_DOCS_STATE (searched recursively;
    latest.md is the human report).
"""
import hashlib
import http.server
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
CONFIG = os.path.normpath(os.path.join(TOOLS, "..", ".."))
REAL_DOCS = os.path.normpath(os.path.join(TOOLS, "..", "docs"))
FIX = os.path.join(HERE, "fixtures", "update")
# The tools under test are COPIED once per module run (setUpModule) and the
# copies are run: other people edit webextract.py / mdnorm.py while the suite
# runs, and a converter that changes between two runs of one test is a "tool
# change" that rebuilds everything (spec 7), which would make the suite
# nondeterministic. The copy also puts the default library root (tools/../docs)
# inside the temp dir, a second guard for the real library.
DOCSBUILD = os.path.join(TOOLS, "docsbuild.py")
DOCSCHECK = os.path.join(TOOLS, "docscheck.py")
WEBEXTRACT = os.path.join(TOOLS, "webextract.py")
TOOLCOPY = None

NESTED = os.environ.get("UPDTEST_NESTED") == "1"
SETS = ["updtest-sphinx", "updtest-blog", "updtest-manual", "updtest-ref"]
SITE, SITE_VER = "updsite", "1.0"
SITE_TARGET = "updsite 1.0"


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def fread(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
        return fh.read()


def fwrite(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w",
              **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as fh:
        fh.write(data)


# ── the fake upstream ───────────────────────────────────────────────────────

class Upstream:
    """path -> (status, body bytes, content type). ETag is a hash of the body
    and Last-Modified is fixed per body, so a client that revalidates gets a
    304 for anything that did not change. Every request is logged."""

    def __init__(self):
        self.res = {}
        self.log = []          # (time, path, status, conditional)
        self.holds = {}        # path -> Event: answer only once it is set
        self.held = threading.Event()
        self.lock = threading.Lock()
        self.httpd = None
        self.port = None

    # content
    def put(self, path, body, status=200, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.res[path] = (status, body, ctype)

    def gone(self, path, status=404):
        self.res[path] = (status, b"<html><body><h1>Not Found</h1></body></html>",
                          "text/html")

    def reset_log(self):
        with self.lock:
            self.log = []

    def hits(self, path=None, status=None):
        with self.lock:
            return [e for e in self.log if (path is None or e[1] == path)
                    and (status is None or e[2] == status)]

    def hold(self, path):
        self.held.clear()
        self.holds[path] = threading.Event()

    def release_all(self):
        for ev in self.holds.values():
            ev.set()
        self.holds = {}

    # server
    def start(self, port=0):
        up = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def do_GET(self):
                path = self.path.split("?", 1)[0]
                ev = up.holds.get(path)
                if ev is not None:
                    up.held.set()
                    ev.wait(180)
                r = up.res.get(path)
                if r is None:
                    r = (404, b"<html><body>Not Found</body></html>", "text/html")
                status, body, ctype = r
                etag = '"%s"' % hashlib.sha256(body).hexdigest()[:20]
                lm = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(
                    1700000000 + int(hashlib.sha256(body).hexdigest()[:6], 16)))
                cond = bool(self.headers.get("If-None-Match")
                            or self.headers.get("If-Modified-Since"))
                if status == 200 and self.headers.get("If-None-Match") == etag:
                    status = 304
                with up.lock:
                    up.log.append((time.time(), path, status, cond))
                self.send_response(status)
                if status in (200, 304):
                    self.send_header("ETag", etag)
                    self.send_header("Last-Modified", lm)
                if status == 304:
                    self.end_headers()
                    return
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        class S(http.server.ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.httpd = S(("127.0.0.1", port), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


def objects_inv(project, version, entries):
    """A real Sphinx inventory, version 2: four header lines, then the zlib
    compressed rows `name domain:role priority uri dispname`."""
    head = ("# Sphinx inventory version 2\n# Project: %s\n# Version: %s\n"
            "# The remainder of this file is compressed using zlib.\n" % (project, version))
    rows = "".join("%s %s %s %s %s\n" % e for e in entries)
    return head.encode() + zlib.compress(rows.encode("utf-8"), 9)


def load_functions():
    out = []
    for line in fread(os.path.join(FIX, "sphinx", "functions.tsv")).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        page, name, params, summary = line.split("\t")
        out.append(dict(page=page, name=name, params=params, summary=summary))
    return out


FUNCS = load_functions()


def sphinx_dl(name, params, summary):
    mod, short = name.rsplit(".", 1)
    ps = [p.strip() for p in params.split(",")]
    sig = []
    for p in ps:
        if p == "*":
            sig.append('<em class="sig-param"><span class="o"><span class="pre">*</span></span></em>')
        elif "=" in p:
            k, v = p.split("=")
            sig.append('<em class="sig-param"><span class="n"><span class="pre">%s</span></span>'
                       '<span class="o"><span class="pre">=</span></span><span class="default_value">'
                       '<span class="pre">%s</span></span></em>' % (k, v))
        else:
            sig.append('<em class="sig-param"><span class="n"><span class="pre">%s</span></span></em>' % p)
    return ('<dl class="py function">\n<dt class="sig sig-object py" id="%s">'
            '<span class="sig-prename descclassname"><span class="pre">%s.</span></span>'
            '<span class="sig-name descname"><span class="pre">%s</span></span>'
            '<span class="sig-paren">(</span>%s<span class="sig-paren">)</span>'
            '<a class="headerlink" href="#%s" title="Link to this definition">¶</a></dt>\n'
            '<dd><p>%s</p></dd></dl>\n' % (name, mod, short, ", ".join(sig), name, summary))


API_TITLES = {"api_core": "Core API", "api_util": "Utility API", "api_io": "I/O API"}
PAGE_TITLES = [("intro", "Introduction"), ("tutorial", "Tutorial"),
               ("api_core", "Core API"), ("api_util", "Utility API"),
               ("api_io", "I/O API"), ("faq", "Frequently asked questions"),
               ("changelog", "Changelog")]


def sphinx_page(title, body):
    lay = fread(os.path.join(FIX, "sphinx", "layout.html"))
    return lay.replace("{{TITLE}}", title).replace("{{BODY}}", body)


def sphinx_api_body(page, funcs):
    anchor = API_TITLES[page].lower().replace("/", "").replace(" ", "-")
    dls = "".join(sphinx_dl(f["name"], f["params"], f["summary"]) for f in funcs
                  if f["page"] == page)
    return ('<section id="%s">\n<h1>%s<a class="headerlink" href="#%s" title="Link to this '
            'heading">¶</a></h1>\n<p>The functions of this module take a tree node and return '
            'a new value; none of them modifies its input, and all of them are safe to call '
            'from any thread.</p>\n%s</section>\n' % (anchor, API_TITLES[page], anchor, dls))


def sphinx_inventory(funcs):
    ents = [(f["name"], "py:function", "1", f["page"] + ".html#$", "-") for f in funcs]
    ents += [(p, "std:doc", "-1", p + ".html", "-") for p, _t in PAGE_TITLES]
    return objects_inv("widgetlib", "2.4", ents)


BLOG_POSTS = [("post1", "2026/03/page-tables", "Walking the page tables"),
              ("post2", "2026/04/futex-basics", "How a futex works"),
              ("post3", "2026/05/plt-and-got", "The PLT and the GOT"),
              ("post4", "2026/06/same-page-merging", "Kernel same-page merging")]
MANUAL_ROWS = [("intro", "1. Introduction"), ("install", "2. Installing"),
               ("usage", "3. Usage"), ("faq", "4. FAQ")]
PROBES = ["open", "read", "close"]
SITE_FUNCS = {
    "api": ["open_gadget", "close_gadget", "read_samples", "set_rate", "get_rate",
            "calibrate", "reset_gadget", "firmware_version", "list_gadgets",
            "flush_buffer", "start_stream", "stop_stream"],
    "legacy": ["legacy_open", "legacy_read", "legacy_close"],
}
SITE_PAGES = [("guide", "User guide"), ("api", "API reference"),
              ("legacy", "Legacy interface")]


def site_api_body(page, names):
    dls = "".join(sphinx_dl("gadgetkit." + n, "gadget, *, timeout=None",
                            "%s on the gadget and return when the device has acknowledged the "
                            "request or the timeout has expired." % n.replace("_", " ").capitalize())
                  for n in names)
    return fread(os.path.join(FIX, "site", page + ".body.html")).replace("{{API}}", dls)


def site_index_body(pages):
    toc = "".join('<li class="toctree-l1"><a class="reference internal" href="%s.html">%s</a></li>\n'
                  % (p, t) for p, t in SITE_PAGES if p in pages)
    return fread(os.path.join(FIX, "site", "index.body.html")).replace("{{TOC}}", toc)


def site_inventory(funcs):
    ents = []
    for page, names in funcs.items():
        for n in names:
            ents.append(("gadgetkit." + n, "py:function", "1", page + ".html#$", "-"))
    ents.append(("index", "std:doc", "-1", "index.html", "-"))
    for p, _t in SITE_PAGES:
        if p in funcs or p == "guide":
            ents.append((p, "std:doc", "-1", p + ".html", "-"))
    return objects_inv("gadgetkit", "1.0", ents)


class World:
    """The fake upstream's content, in a form tests can change."""

    def __init__(self, up):
        self.up = up
        self.base = "http://127.0.0.1:%d" % up.port

    def url(self, path):
        return self.base + path

    # sphinx
    def sphinx(self, funcs=None):
        funcs = FUNCS if funcs is None else funcs
        for p, title in PAGE_TITLES:
            if p in API_TITLES:
                body = sphinx_api_body(p, funcs)
            else:
                body = fread(os.path.join(FIX, "sphinx", p + ".body.html"))
            self.up.put("/sphinx/%s.html" % p, sphinx_page(title, body))
        self.up.put("/sphinx/paper.pdf", b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n",
                    ctype="application/pdf")
        self.up.put("/sphinx/objects.inv", sphinx_inventory(funcs),
                    ctype="application/octet-stream")

    def sphinx_body(self, page):
        return fread(os.path.join(FIX, "sphinx", page + ".body.html"))

    def put_sphinx(self, page, body):
        self.up.put("/sphinx/%s.html" % page, sphinx_page(dict(PAGE_TITLES)[page], body))

    # blog + lwn
    def blog(self):
        for f, _slug, _title in BLOG_POSTS:
            self.put_blog(f, fread(os.path.join(FIX, "blog", f + ".body.html")))
        self.up.put("/lwn/Articles/1001/", fread(os.path.join(FIX, "lwn", "free.html")))

    def put_blog(self, f, body):
        lay = fread(os.path.join(FIX, "blog", "layout.html"))
        i = [b[0] for b in BLOG_POSTS].index(f)
        _f, slug, title = BLOG_POSTS[i]
        self.up.put("/blog/%s/" % slug, lay.replace("{{TITLE}}", title)
                    .replace("{{ID}}", str(100 + i)).replace("{{BODY}}", body))

    def blog_path(self, f):
        return "/blog/%s/" % dict((b[0], b[1]) for b in BLOG_POSTS)[f]

    # manual
    def manual(self, html=None):
        self.up.put("/manual/manual.html", html or fread(os.path.join(FIX, "manual", "manual.html")))

    # ref (crawl)
    def ref(self, linked=PROBES):
        lay = fread(os.path.join(FIX, "ref", "layout.html"))
        links = "".join('<li><a href="probe_%s.html">probe_%s</a></li>\n' % (p, p) for p in linked)
        idx = fread(os.path.join(FIX, "ref", "index.body.html")).replace("{{LINKS}}", links)
        self.up.put("/ref/index.html", lay.replace("{{TITLE}}", "Index").replace("{{BODY}}", idx))
        for p in PROBES:
            body = fread(os.path.join(FIX, "ref", "probe_%s.body.html" % p))
            self.up.put("/ref/probe_%s.html" % p,
                        lay.replace("{{TITLE}}", "probe_" + p).replace("{{BODY}}", body))

    # site
    def site(self, funcs=None, pages=("guide", "api", "legacy"), guide=None):
        funcs = SITE_FUNCS if funcs is None else funcs
        b = "/site/1.0/"
        self.up.put(b + "index.html", sphinx_page("gadgetkit documentation", site_index_body(pages)))
        self.up.put(b + "guide.html", sphinx_page("User guide", guide or fread(
            os.path.join(FIX, "site", "guide.body.html"))))
        for p in ("api", "legacy"):
            if p in pages:
                self.up.put(b + p + ".html", sphinx_page(dict(SITE_PAGES)[p],
                                                         site_api_body(p, funcs.get(p, []))))
        self.up.put(b + "objects.inv", site_inventory({k: v for k, v in funcs.items() if k in pages}),
                    ctype="application/octet-stream")

    def all(self):
        self.up.res = {}
        self.sphinx()
        self.blog()
        self.manual()
        self.ref()
        self.site()

    # the local library's description of all this
    def recipes(self):
        b = self.base
        rows = [
            "# test recipes for test_update.py (generated)",
            "updtest-blog\tset\tcontent\tdiv.entry-content\tabs\t-\t%s/blog/" % b,
            "updtest-blog\tset\tcontent\tdiv.middlecolumn\tlwn,barefence,reject=lwn,abs\t-\t%s/lwn/" % b,
            "updtest-manual\tset\tcontent\tbody\tslice,abs\t-\t%s/manual/" % b,
            "updtest-ref\tset\tcontent\tmain\tcrawl=%s/ref/,abs\t-\t%s/ref/" % (b, b),
            "updtest-sphinx\tset\tcontent\tdiv.body[role=main]\tsphinx,anc,abs,symbols=inventory\t-\t%s/sphinx/" % b,
            "updtest-sphinx\t-\t-\t-\t-\t-\t%s/sphinx/paper.pdf the PDF row: no HTML stage" % b,
        ]
        return "\n".join(rows) + "\n"

    def indexes(self):
        b = self.base
        out = {}
        out["updtest-sphinx"] = "".join("%s\t%s/sphinx/%s.html\n" % (t, b, p) for p, t in PAGE_TITLES) + \
            "Widget layout paper (PDF)\t%s/sphinx/paper.pdf\n" % b
        out["updtest-blog"] = "".join("%s\t%s%s\n" % (t, b, self.blog_path(f)) for f, _s, t in BLOG_POSTS) + \
            "Rethinking the page allocator\t%s/lwn/Articles/1001/\n" % b
        out["updtest-manual"] = "".join("%s\t%s/manual/manual.html#%s\n" % (t, b, fr) for fr, t in MANUAL_ROWS)
        out["updtest-ref"] = "probekit reference\t%s/ref/index.html\n" % b
        return out

    def urls(self, name):
        return [l.split("\t")[-1] for l in self.indexes()[name].splitlines()]

    def all_urls(self):
        u = []
        for n in SETS:
            u += self.urls(n)
        u += [self.url("/ref/probe_%s.html" % p) for p in PROBES]
        return u


# ── module state: server, work dir, baseline ───────────────────────────────

UP = None
W = None
TMP = None
WORK = None
BASELINE = None
BASELINE_ERROR = None
HELP = {}
PICKER_FLAGS = None


def paths():
    return dict(frozen=os.path.join(WORK, "frozen"), data=os.path.join(WORK, "data"),
                html=os.path.join(WORK, "htmlcache"), state=os.path.join(WORK, "state"),
                recipes=os.path.join(WORK, "recipes.tsv"), home=os.path.join(WORK, "home"),
                shim=os.path.join(WORK, "shim"))


def env(extra=None):
    p = paths()
    e = dict(os.environ)
    e.update({
        "NVIM_DOCS_FROZEN": p["frozen"], "NVIM_DOCS_DATA": p["data"],
        "NVIM_DOCS_HTMLCACHE": p["html"], "NVIM_DOCS_STATE": p["state"],
        "NVIM_DOCS_RECIPES": p["recipes"], "HOME": p["home"],
        "XDG_CONFIG_HOME": os.path.dirname(CONFIG),
        "XDG_DATA_HOME": os.path.join(p["home"], ".local", "share"),
        "XDG_STATE_HOME": os.path.join(p["home"], ".local", "state"),
        "XDG_CACHE_HOME": os.path.join(p["home"], ".cache"),
        "UPDTEST_NESTED": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "NVIM_DOCS_TESTS": HERE,
        "PATH": p["shim"] + os.pathsep + os.environ.get("PATH", ""),
        "no_proxy": "*", "NO_PROXY": "*",
    })
    for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        e.pop(k, None)
    if extra:
        e.update(extra)
    return e


class Run:
    def __init__(self, rc, out, err):
        self.rc, self.out, self.err = rc, out, err
        self.summary = None
        for line in out.splitlines():
            if line.startswith("DOCSBUILD-SUMMARY "):
                try:
                    self.summary = json.loads(line[len("DOCSBUILD-SUMMARY "):])
                except ValueError:
                    self.summary = "unparsable: " + line[:300]

    def text(self):
        return "rc=%s\n--- stdout ---\n%s\n--- stderr ---\n%s" % (
            self.rc, self.out[-3000:], self.err[-5000:])


def _help(args):
    key = " ".join(args)
    if key not in HELP:
        p = subprocess.run([sys.executable, DOCSBUILD] + args + ["--help"], capture_output=True,
                           text=True, env=env(), cwd=WORK or TMP)
        HELP[key] = p.stdout + p.stderr
    return HELP[key]


def update_cmd(names, dry=False, force=False, rollback=False, jobs=4):
    top, sub = ["--jobs", str(jobs), "--delay", "0"], []
    uh = _help(["update"])
    for flag, on in (("--dry-run", dry), ("--force", force)):
        if on:
            (sub if flag in uh else top).append(flag)
    if rollback:
        if "--rollback" in uh:
            return [sys.executable, DOCSBUILD] + top + ["update", "--rollback"] + sub + list(names)
        if re.search(r"\brollback\b", _help([])):
            return [sys.executable, DOCSBUILD] + top + ["rollback"] + list(names)
        raise AssertionError("docsbuild.py offers no rollback (spec 3: :DocsUpdate --rollback)")
    return [sys.executable, DOCSBUILD] + top + ["update"] + sub + list(names)


def run(cmd, timeout=240, extra_env=None):
    p = subprocess.run(cmd, capture_output=True, text=True, env=env(extra_env),
                       cwd=WORK, timeout=timeout)
    return Run(p.returncode, p.stdout, p.stderr)


def update(*names, **kw):
    timeout = kw.pop("timeout", 240)
    extra = kw.pop("extra_env", None)
    return run(update_cmd(names, **kw), timeout=timeout, extra_env=extra)


def popen_update(*names, **kw):
    return subprocess.Popen(update_cmd(names, **kw), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, env=env(), cwd=WORK,
                            start_new_session=True)


def finish(p, timeout=240):
    out, err = p.communicate(timeout=timeout)
    return Run(p.returncode, out, err)


# summary access, tolerant of the exact JSON shape

def targets(r):
    s = r.summary
    if isinstance(s, dict):
        s = s.get("targets", s.get("results", []))
    if not isinstance(s, list):
        raise AssertionError("no DOCSBUILD-SUMMARY line (spec 4)\n" + r.text())
    return s


def norm_target(t):
    return re.sub(r"[/~\s]+", " ", str(t)).strip()


def entry(r, name):
    for e in targets(r):
        if norm_target(e.get("target", e.get("name", ""))) == norm_target(name):
            return e
    raise AssertionError("target %r missing from DOCSBUILD-SUMMARY %s\n%s" % (
        name, json.dumps(targets(r))[:1500], r.text()))


def status(r, name):
    return str(entry(r, name).get("status", "")).strip()


def count(r, name, key):
    e = entry(r, name)
    for d in (e, e.get("pages") if isinstance(e.get("pages"), dict) else {},
              e.get("counts") if isinstance(e.get("counts"), dict) else {}):
        v = d.get(key)
        if isinstance(v, int):
            return v
        if isinstance(v, list):
            return len(v)
    raise AssertionError("summary entry for %s has no %r count (spec 4): %s" % (
        name, key, json.dumps(e)[:800]))


# library snapshots

def snap(root):
    out = {}
    for d, _dirs, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            st = os.stat(p)
            out[os.path.relpath(p, root)] = (hashlib.sha256(fread(p, "rb")).hexdigest(), st.st_mtime_ns)
    return out


BOOKKEEPING = (".buildinfo.json",)


def library():
    """Every file a reader of the library can see. The pipeline's own
    bookkeeping (.buildinfo.json: html hashes, tool hashes) is left out: it
    may record what a run learnt even when nothing was promoted. Whether it
    learnt something WRONG is tested by the follow-up runs (a kept-old
    target must still be updated once its upstream is fixed)."""
    p = paths()
    s = {"frozen/" + k: v for k, v in snap(p["frozen"]).items()}
    s.update({"data/" + k: v for k, v in snap(p["data"]).items()})
    return {k: v for k, v in s.items() if os.path.basename(k) not in BOOKKEEPING}


def page_path(url):
    return os.path.join(paths()["frozen"], ".webcache", sha(url) + ".txt")


def anc_path(url):
    return os.path.join(paths()["frozen"], ".webcache", sha(url) + ".anc")


def site_dir():
    return os.path.join(paths()["data"], SITE, SITE_VER, "site")


def state_files():
    out = []
    for d, _dirs, files in os.walk(paths()["state"]):
        for f in files:
            out.append(os.path.join(d, f))
    return out


def backups_holding(data):
    """Files under the state dir (backups) whose bytes are exactly `data`."""
    return [p for p in state_files() if not p.endswith(".md")
            and os.path.getsize(p) == len(data) and fread(p, "rb") == data]


def latest_report(kind="latest.md"):
    c = [p for p in state_files() if os.path.basename(p) == kind]
    if not c:
        return None
    return fread(max(c, key=os.path.getmtime))


def words(text):
    return len(re.findall(r"\w+", text))


def make_shim():
    """rg wrapper on PATH that logs every argv, then runs the real rg."""
    real = shutil.which("rg")
    d = paths()["shim"]
    os.makedirs(d, exist_ok=True)
    log = os.path.join(WORK, "rg-calls.log")
    fwrite(os.path.join(d, "rg"), "#!/bin/sh\nprintf '%%s\\n' \"$*\" >> %s\nexec %s \"$@\"\n"
           % (shlex.quote(log), shlex.quote(real)))
    os.chmod(os.path.join(d, "rg"), 0o755)
    return log


def picker_flags():
    """The flags the :DocsGrep picker passes to rg, from the real docs.lua."""
    global PICKER_FLAGS
    if PICKER_FLAGS is None:
        p = subprocess.run(["nvim", "--headless", "-c",
                            'lua io.stdout:write((require("config.docs")._grep_cmd("QQQ", "/nonexistent")))',
                            "-c", "qa!"], capture_output=True, text=True, timeout=60, env=env())
        cmd = p.stdout + p.stderr
        m = re.search(r"(rg\s.*?)\s-e\s", cmd)
        if not m:
            raise AssertionError("could not read _grep_cmd from docs.lua: " + cmd[:500])
        PICKER_FLAGS = [t for t in shlex.split(m.group(1))[1:]]
    return PICKER_FLAGS


def stray_processes():
    """(pid, cmdline) of live processes started for the test library (their
    command line or working directory is inside WORK), except this one."""
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            cmd = fread("/proc/%s/cmdline" % pid, "rb").replace(b"\0", b" ").decode("utf-8", "replace")
            cwd = os.readlink("/proc/%s/cwd" % pid)
            st = fread("/proc/%s/stat" % pid)
        except OSError:
            continue
        if st.split(") ", 1)[-1][:1] == "Z":
            continue
        if WORK and (WORK in cmd or cwd == WORK or cwd.startswith(WORK + os.sep)):
            out.append((int(pid), cmd[:200]))
    return out


# ── setup ───────────────────────────────────────────────────────────────────

def isolation_supported():
    src = fread(DOCSBUILD)
    need = ["NVIM_DOCS_FROZEN", "NVIM_DOCS_DATA", "NVIM_DOCS_HTMLCACHE",
            "NVIM_DOCS_STATE", "NVIM_DOCS_RECIPES"]
    return [n for n in need if n not in src]


def write_library():
    p = paths()
    for k in ("frozen", "data", "html", "state", "home", "shim"):
        os.makedirs(p[k], exist_ok=True)
    os.makedirs(os.path.join(p["frozen"], ".webcache"), exist_ok=True)
    fwrite(p["recipes"], W.recipes())
    for name, text in W.indexes().items():
        fwrite(os.path.join(p["frozen"], name, "index.tsv"), text)
    make_shim()


def build_baseline():
    write_library()
    r1 = update(*SETS, timeout=300)
    r2 = run([sys.executable, DOCSBUILD, "--jobs", "4", "--delay", "0", "site", SITE, SITE_VER,
              W.url("/site/1.0/")], timeout=300)
    problems = []
    if r1.rc != 0:
        problems.append("first `update` failed:\n" + r1.text())
    if r2.rc != 0:
        problems.append("first `site` build failed:\n" + r2.text())
    for n in SETS:
        for u in W.urls(n):
            if u.endswith(".pdf"):
                continue
            if not os.path.exists(page_path(u)):
                problems.append("baseline: no page for %s" % u)
    for p in PROBES:
        if not os.path.exists(page_path(W.url("/ref/probe_%s.html" % p))):
            problems.append("baseline: crawl page probe_%s not built" % p)
    sym = os.path.join(paths()["frozen"], "updtest-sphinx", "symbols.tsv")
    if not os.path.exists(sym):
        problems.append("baseline: updtest-sphinx/symbols.tsv not written (recipe opt symbols=inventory)")
    elif len(fread(sym).splitlines()) != 100:
        problems.append("baseline: updtest-sphinx/symbols.tsv has %d rows, want 100"
                        % len(fread(sym).splitlines()))
    for f in ("index.md", "guide.md", "api.md", "legacy.md", "index.tsv", "symbols.tsv"):
        if not os.path.exists(os.path.join(site_dir(), f)):
            problems.append("baseline: site file %s missing" % f)
    return problems


def setUpModule():
    global UP, W, TMP, WORK, BASELINE, BASELINE_ERROR
    global DOCSBUILD, DOCSCHECK, WEBEXTRACT, TOOLCOPY
    if NESTED:
        raise unittest.SkipTest("nested run (inside a pipeline started by these tests)")
    missing = isolation_supported()
    if missing:
        raise unittest.SkipTest("docsbuild.py does not read %s yet: refusing to run against "
                                "the real library" % ", ".join(missing))
    if not os.path.exists(DOCSCHECK):
        sys.stderr.write("test_update: docscheck.py does not exist yet\n")
    TMP = tempfile.mkdtemp(prefix="docs-update-test-")
    TOOLCOPY = os.path.join(TMP, "config", "Resources", "tools")
    shutil.copytree(TOOLS, TOOLCOPY, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    DOCSBUILD = os.path.join(TOOLCOPY, "docsbuild.py")
    DOCSCHECK = os.path.join(TOOLCOPY, "docscheck.py")
    WEBEXTRACT = os.path.join(TOOLCOPY, "webextract.py")
    WORK = os.path.join(TMP, "work")
    BASELINE = os.path.join(TMP, "baseline")
    UP = Upstream()
    UP.start()
    W = World(UP)
    W.all()
    try:
        problems = build_baseline()
    except Exception as e:  # a crash or timeout of the pipeline itself
        problems = ["baseline build raised %r" % e]
    if problems:
        BASELINE_ERROR = "\n".join(problems)
    shutil.copytree(WORK, BASELINE, symlinks=True)


def tearDownModule():
    if UP:
        UP.release_all()
        UP.stop()
    if TMP and not os.environ.get("UPDTEST_KEEP"):
        shutil.rmtree(TMP, ignore_errors=True)


class UpdateTest(unittest.TestCase):
    maxDiff = 4000

    def setUp(self):
        if BASELINE_ERROR:
            self.fail("baseline library could not be built:\n" + BASELINE_ERROR)
        UP.release_all()
        if UP.httpd is None:
            UP.start(UP.port)
        for _ in range(20):
            shutil.rmtree(WORK, ignore_errors=True)
            if not os.path.exists(WORK):
                break
            time.sleep(0.25)
        shutil.copytree(BASELINE, WORK, symlinks=True)
        W.all()
        UP.reset_log()
        self.before = library()

    def tearDown(self):
        UP.release_all()
        # A finished run leaves no process behind that could still write into
        # the library (a detached worker, an audit nvim, a tests-gate child).
        time.sleep(0.2)
        strays = stray_processes()
        for pid, _cmd in strays:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        self.assertEqual(strays, [], "processes of a finished run still alive")
        # The real library must never see a test URL or a test set.
        for n in SETS:
            self.assertFalse(os.path.exists(os.path.join(REAL_DOCS, n)),
                             "test set %s appeared in the REAL Resources/docs" % n)
        for u in W.all_urls():
            self.assertFalse(os.path.exists(os.path.join(REAL_DOCS, ".webcache", sha(u) + ".txt")),
                             "a test page was written to the REAL .webcache: %s" % u)

    # helpers
    def assertStatus(self, r, name, want):
        got = status(r, name)
        if want.startswith("kept-old"):
            gate = want.split(":", 1)[1].strip() if ":" in want else ""
            ok = got.lower().startswith("kept-old") and (
                not gate or any(g in got.lower() for g in gate.split("|")))
            self.assertTrue(ok, "%s: status %r, want %r\n%s" % (name, got, want, r.text()))
        else:
            self.assertEqual(got, want, "%s: status %r, want %r\n%s" % (name, got, want, r.text()))

    def assertLibraryIs(self, before, ignore=(), msg="", mtimes=True):
        after = library()
        diffs = []
        for k in sorted(set(before) | set(after)):
            if any(k.startswith(i) or k == i for i in ignore):
                continue
            a, b = before.get(k), after.get(k)
            if a is None:
                diffs.append("added    " + k)
            elif b is None:
                diffs.append("removed  " + k)
            elif a[0] != b[0]:
                diffs.append("changed  " + k)
            elif mtimes and a[1] != b[1]:
                diffs.append("rewritten (same bytes, new mtime) " + k)
        self.assertEqual(diffs, [], msg)

    def rel(self, url, ext=".txt"):
        return "frozen/.webcache/" + sha(url) + ext


# ── scenarios ───────────────────────────────────────────────────────────────

class T01Unchanged(UpdateTest):
    def test_01_nothing_changed_upstream(self):
        """Second run with nothing changed upstream: every target "unchanged",
        no file of the library rewritten (bytes AND mtimes intact), every page
        revalidated with a conditional request answered 304 (spec 1: unchanged
        pages cost a 304), no 200 for any page, no backup taken."""
        r = update(*(SETS + [SITE]))
        self.assertEqual(r.rc, 0, r.text())
        for n in SETS + [SITE_TARGET]:
            self.assertStatus(r, n, "unchanged")
            for k in ("added", "changed", "removed"):
                self.assertEqual(count(r, n, k), 0, "%s %s\n%s" % (n, k, r.text()))
        self.assertLibraryIs(self.before, msg="an unchanged run rewrote files\n" + r.text())
        pages = set()
        for n in SETS:
            for u in W.urls(n):
                if not u.endswith(".pdf"):
                    pages.add(u.replace(W.base, "").split("#")[0])
        pages |= {"/ref/probe_%s.html" % p for p in PROBES}
        pages |= {"/site/1.0/%s.html" % p for p in ("index", "guide", "api", "legacy")}
        for p in sorted(pages):
            hs = UP.hits(p)
            self.assertTrue(hs, "page %s was not revalidated at all" % p)
            self.assertTrue(all(h[3] for h in hs), "unconditional request for %s" % p)
            self.assertEqual({h[2] for h in hs}, {304}, "responses for %s: %s" % (p, hs))
        self.assertEqual([h for h in UP.hits(status=200) if not h[1].endswith(".pdf")], [],
                         "full downloads on an unchanged run")
        self.assertEqual(backups_holding(fread(page_path(W.urls("updtest-sphinx")[0]), "rb")), [],
                         "a backup was taken although nothing was replaced")


class T02Changed(UpdateTest):
    def test_02_one_page_changed_backup_and_rollback(self):
        """One upstream page's text changes: only that page (and its .anc) is
        replaced, changed=1, the backup holds the old bytes, and --rollback
        restores the library byte for byte (spec 3)."""
        u = W.url("/sphinx/tutorial.html")
        old = fread(page_path(u), "rb")
        body = W.sphinx_body("tutorial").replace(
            "The spacing between two children is the larger of their two margins, never the sum.",
            "The spacing between two children is now the sum of their two margins, as in CSS.")
        W.put_sphinx("tutorial", body)
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertEqual(count(r, "updtest-sphinx", "changed"), 1, r.text())
        self.assertEqual(count(r, "updtest-sphinx", "added"), 0, r.text())
        self.assertEqual(count(r, "updtest-sphinx", "removed"), 0, r.text())
        new = fread(page_path(u))
        self.assertIn("now the sum of their two margins", new)
        self.assertNotIn("never the sum", new)
        self.assertLibraryIs(self.before, ignore=(self.rel(u), self.rel(u, ".anc")),
                             msg="files other than the changed page were touched")
        self.assertTrue(backups_holding(old), "no backup holds the replaced page's old bytes")
        rb = update("updtest-sphinx", rollback=True)
        self.assertEqual(rb.rc, 0, rb.text())
        self.assertEqual(fread(page_path(u), "rb"), old, "rollback did not restore the page")
        self.assertLibraryIs(self.before, mtimes=False, msg="rollback left differences")

    def test_02b_sliced_section_changed(self):
        """A #fragment row: the long page changes in ONE section; only that
        row's slice is replaced (changed=1), the other three slices keep their
        bytes and mtimes."""
        html = fread(os.path.join(FIX, "manual", "manual.html")).replace(
            "Every thread of the process is traced", "Every thread and every child process is traced")
        W.manual(html)
        r = update("updtest-manual")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-manual", "updated")
        self.assertEqual(count(r, "updtest-manual", "changed"), 1, r.text())
        faq = W.url("/manual/manual.html#faq")
        self.assertIn("every child process", fread(page_path(faq)))
        self.assertLibraryIs(self.before, ignore=(self.rel(faq), self.rel(faq, ".anc")))


class T03Broken(UpdateTest):
    """A broken upstream page keeps its old copy; up to max(2, 1%) such pages
    are tolerated (spec 2, Conversion), more make the target kept-old."""

    def _one_broken(self, breaker):
        u = W.url("/sphinx/faq.html")
        breaker()
        r = update("updtest-sphinx", timeout=300)
        self.assertEqual(r.rc, 0, "one failed page is within tolerance\n" + r.text())
        self.assertIn(status(r, "updtest-sphinx"), ("unchanged", "updated"), r.text())
        self.assertEqual(count(r, "updtest-sphinx", "failed"), 1, r.text())
        self.assertEqual(count(r, "updtest-sphinx", "removed"), 0, r.text())
        self.assertLibraryIs(self.before, msg="a failed page lost its old copy or others changed")
        rep = latest_report() or ""
        self.assertIn(u, rep + r.out + r.err, "the failed page is not named in the report")

    def test_03a_empty_article(self):
        """The article element is still there but empty."""
        self._one_broken(lambda: W.put_sphinx("faq", ""))

    def test_03b_selector_no_longer_matches(self):
        """The theme changed: div.body[role=main] is gone from the page."""
        self._one_broken(lambda: UP.put("/sphinx/faq.html", sphinx_page(
            "FAQ", W.sphinx_body("faq")).replace('<div class="body" role="main">', '<div class="content">')))

    def test_03c_server_error(self):
        """The server answers 500 (every retry)."""
        self._one_broken(lambda: UP.put("/sphinx/faq.html", "<h1>Internal Server Error</h1>", status=500))

    def test_03d_too_many_broken(self):
        """Three of seven HTML pages fail (> max(2, 1%)): the target is
        kept-old (conversion gate) and NOTHING is promoted, not even the page
        that legitimately changed at the same time."""
        W.put_sphinx("faq", "")
        W.put_sphinx("changelog", "")
        UP.put("/sphinx/intro.html", "<h1>Internal Server Error</h1>", status=500)
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        r = update("updtest-sphinx", timeout=300)
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "kept-old: conversion")
        self.assertLibraryIs(self.before, msg="a rejected target changed the live library")
        # Upstream repaired, the tutorial change still pending: the next run
        # must promote it (the rejected run must not have recorded the
        # tutorial's new HTML as built).
        W.sphinx()
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertIn("preferences window", fread(page_path(W.url("/sphinx/tutorial.html"))))


class T04ContentShrink(UpdateTest):
    def test_04a_selector_matches_sidebar(self):
        """Converter regression: the recipe's selector now matches the
        sidebar (a few dozen words instead of the article). Forced rebuild:
        the content-shrink gate rejects the target; live library unchanged."""
        rp = paths()["recipes"]
        fwrite(rp, fread(rp).replace("div.body[role=main]\t", "div.sphinxsidebar\t"))
        r = update("updtest-sphinx", force=True)
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "kept-old: content")
        self.assertLibraryIs(self.before, msg="a shrunken build reached the live library")

    def test_04b_upstream_article_really_shrank(self):
        """The upstream article itself lost most of its text (a page was cut
        down): the shrink is explained by the HTML and the page is updated."""
        body = W.sphinx_body("tutorial")
        # keep #arranging-children: intro.html links to it (anchors gate)
        cut = re.sub(r'<section id="(creating-a-tree|validating-the-result)">.*?</section>\n', "",
                     body, flags=re.S)
        W.put_sphinx("tutorial", cut)
        u = W.url("/sphinx/tutorial.html")
        oldw = words(fread(page_path(u)))
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertEqual(count(r, "updtest-sphinx", "changed"), 1, r.text())
        self.assertLess(words(fread(page_path(u))), 0.7 * oldw)


    def test_04c_linked_section_removed_upstream(self):
        """The tutorial drops its #arranging-children section, which intro.html
        links to: the anchors gate (every #fragment link within the set
        resolves) rejects the target."""
        body = W.sphinx_body("tutorial")
        W.put_sphinx("tutorial", re.sub(r'<section id="arranging-children">.*?</section>\n', "",
                                        body, flags=re.S))
        r = update("updtest-sphinx")
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "kept-old: anchors")
        self.assertLibraryIs(self.before)


class T05Lint(UpdateTest):
    def _lint_rejects(self, html_fix):
        html_fix()
        r = update("updtest-blog")
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-blog", "kept-old: lint")
        self.assertLibraryIs(self.before, msg="a lint regression reached the live library")

    def test_05a_rst_role_in_output(self):
        """The new output has a Sphinx role (:func:`x`, MUST_BE_ZERO rst_role)."""
        b = fread(os.path.join(FIX, "blog", "post2.body.html")).replace(
            "is one atomic compare and swap", "is one :func:`atomic_cmpxchg` call")
        self._lint_rejects(lambda: W.put_blog("post2", b))

    def test_05b_bare_version_line(self):
        """The new output has a version number alone on a line followed by a
        sentence (MUST_BE_ZERO bare_version)."""
        b = fread(os.path.join(FIX, "blog", "post3.body.html")).replace(
            "<h2>Hardening</h2>", "<p>3.3</p><p>Changed the default to immediate binding.</p><h2>Hardening</h2>")
        self._lint_rejects(lambda: W.put_blog("post3", b))


class T06Symbols(UpdateTest):
    def test_06a_inventory_lost_ten_percent(self):
        """objects.inv loses 10 of 100 entries while every page is unchanged:
        an unexplained drop > 2% (spec 2, Search) -> kept-old: symbols; the
        live symbols.tsv keeps its 100 rows."""
        drop = {f["name"] for f in FUNCS if f["page"] == "api_io"}
        drop = set(sorted(drop)[:10])
        UP.put("/sphinx/objects.inv", sphinx_inventory([f for f in FUNCS if f["name"] not in drop]),
               ctype="application/octet-stream")
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        r = update("updtest-sphinx")
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "kept-old: symbol|search")
        self.assertLibraryIs(self.before)
        UP.put("/sphinx/objects.inv", sphinx_inventory(FUNCS), ctype="application/octet-stream")
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertIn("preferences window", fread(page_path(W.url("/sphinx/tutorial.html"))))

    def test_06b_function_legitimately_removed(self):
        """The page drops one function and the inventory drops it too: 1%,
        within the gate; the page and symbols.tsv are updated (99 rows)."""
        gone = "widgetlib.util.thaw_widget"
        if gone not in {f["name"] for f in FUNCS}:
            gone = [f["name"] for f in FUNCS if f["page"] == "api_util"][-1]
        funcs = [f for f in FUNCS if f["name"] != gone]
        W.sphinx(funcs)
        page = [f for f in FUNCS if f["name"] == gone][0]["page"]
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertEqual(count(r, "updtest-sphinx", "changed"), 1, r.text())
        sym = fread(os.path.join(paths()["frozen"], "updtest-sphinx", "symbols.tsv"))
        self.assertEqual(len(sym.splitlines()), 99)
        self.assertNotIn(gone + "\t", sym)
        self.assertNotIn(gone.rsplit(".", 1)[1], fread(page_path(W.url("/sphinx/%s.html" % page))))

    def test_06c_explained_drop_above_two_percent(self):
        """AMBIGUITY (spec: "not drop by more than 2% ... without
        explanation"), ruled by the coordinator: a drop is explained when the
        removed symbols are absent from the new upstream source (the new
        objects.inv and the new page no longer have them) -> promoted, and
        reported as "removed upstream". Three functions (3%) removed from
        their page AND from the inventory: updated, 97 rows."""
        gone = [f["name"] for f in FUNCS if f["page"] == "api_util"][:3]
        W.sphinx([f for f in FUNCS if f["name"] not in gone])
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        sym = fread(os.path.join(paths()["frozen"], "updtest-sphinx", "symbols.tsv"))
        self.assertEqual(len(sym.splitlines()), 97)
        self.assertIn("removed upstream", (latest_report() or "").lower(),
                      "the explained drop is not reported as removed upstream")

    def test_06d_unexplained_loss_of_three_anchors(self):
        """The opposite case (coordinator's ruling): upstream objects.inv
        still lists three functions and their page still documents them, but
        their anchors vanish from the build (the ids are gone from the
        markup, so the symbols can no longer land on their entries): the
        build lost what upstream still lists -> kept-old: symbols, live
        library unchanged."""
        lost = [f["name"] for f in FUNCS if f["page"] == "api_util"][:3]
        body = sphinx_api_body("api_util", FUNCS)
        for n in lost:
            body = body.replace('<dt class="sig sig-object py" id="%s">' % n, '<dt class="sig sig-object py">')
            body = body.replace('<a class="headerlink" href="#%s" title="Link to this definition">¶</a>' % n, "")
        self.assertNotIn('id="%s"' % lost[0], body)
        W.put_sphinx("api_util", body)
        r = update("updtest-sphinx")
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "kept-old: symbol")
        self.assertLibraryIs(self.before)


class T07Audit(UpdateTest):
    def test_07_symbol_not_in_its_page(self):
        """The inventory renames frob_widget to frobnicate_all (same count,
        same anchor) while the page still says frob_widget: the name is not
        in its page's text -> the search audit fails -> kept-old: audit (or
        search). Also checks the audit really ran ripgrep with the picker's
        command line (require("config.docs")._grep_cmd flags), on the test
        library and never on the real one."""
        log = make_shim()
        if os.path.exists(log):
            os.remove(log)
        inv = [(f["name"] if f["name"] != "widgetlib.core.frob_widget" else "widgetlib.core.frobnicate_all",
                "py:function", "1", "%s.html#%s" % (f["page"], f["name"]), "-") for f in FUNCS]
        inv += [(p, "std:doc", "-1", p + ".html", "-") for p, _t in PAGE_TITLES]
        UP.put("/sphinx/objects.inv", objects_inv("widgetlib", "2.4", inv), ctype="application/octet-stream")
        r = update("updtest-sphinx")
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "kept-old: audit|search")
        self.assertLibraryIs(self.before)
        self.assertIn("frobnicate_all", latest_report() or r.out + r.err,
                      "the report does not name the symbol the audit missed")
        self.assertTrue(os.path.exists(log), "ripgrep was never run: the search audit did not run")
        calls = fread(log).splitlines()
        flags = picker_flags()
        core = [f for f in flags if f.startswith("--")]
        self.assertTrue(any(all(f in c.split() for f in core) for c in calls),
                        "no rg call carries the picker's flags %s; calls:\n%s" % (core, "\n".join(calls[:5])))
        self.assertFalse([c for c in calls if REAL_DOCS in c],
                         "the audit searched the REAL library:\n" + "\n".join(c for c in calls if REAL_DOCS in c)[:800])
        self.assertTrue([c for c in calls if WORK in c],
                        "no rg call searched the test library (staged or live)")


class T08Removed(UpdateTest):
    def blog_listing(self, posts):
        """The blog's own archive page at the recipe's URL prefix (/blog/):
        the set's upstream index."""
        links = "".join('<li><a href="/blog/%s/">%s</a></li>\n' % (slug, t)
                        for f, slug, t in BLOG_POSTS if f in posts)
        UP.put("/blog/", "<html><body><h1>Archive</h1><ul>%s</ul></body></html>" % links)

    def test_08a_listed_but_404_is_kept(self):
        """A frozen page answers 404 but the upstream index (the blog's archive
        page) still lists it: kept byte for byte, index row intact,
        removed=0, the 404 named in the report."""
        u = W.url(W.blog_path("post4"))
        self.blog_listing(["post1", "post2", "post3", "post4"])
        UP.gone(W.blog_path("post4"), 404)
        r = update("updtest-blog")
        self.assertNotIn("kept-old", status(r, "updtest-blog").lower(), r.text())
        self.assertEqual(count(r, "updtest-blog", "removed"), 0, r.text())
        self.assertTrue(os.path.exists(page_path(u)))
        self.assertLibraryIs(self.before, msg="a 404 page that is still listed was touched")
        self.assertIn(u, (latest_report() or "") + r.out + r.err, "the 404 is not reported")

    def test_08a2_404_with_no_upstream_index_is_kept(self):
        """A frozen page answers 404 and there is no upstream index to ask
        (the prefix URL itself is a 404): never deleted (a missing index
        proves nothing)."""
        UP.gone(W.blog_path("post4"), 404)
        r = update("updtest-blog")
        self.assertEqual(count(r, "updtest-blog", "removed"), 0, r.text())
        self.assertLibraryIs(self.before, msg="a 404 page was removed without an upstream index")

    def test_08e_frozen_page_gone_and_unlisted_is_removed(self):
        """A frozen page answers 410 AND the upstream index (archive page) no
        longer lists it: removed with every trace: its .txt, its .anc, its
        index.tsv row (other rows untouched); removed=1; the target is
        updated; the report lists it."""
        u = W.url(W.blog_path("post4"))
        self.blog_listing(["post1", "post2", "post3"])
        UP.gone(W.blog_path("post4"), 410)
        idx = os.path.join(paths()["frozen"], "updtest-blog", "index.tsv")
        rows = fread(idx).splitlines()
        r = update("updtest-blog")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-blog", "updated")
        self.assertEqual(count(r, "updtest-blog", "removed"), 1, r.text())
        self.assertFalse(os.path.exists(page_path(u)), "the removed page's .txt is still there")
        self.assertFalse(os.path.exists(anc_path(u)), "the removed page's .anc is still there")
        self.assertEqual(fread(idx).splitlines(), [l for l in rows if not l.endswith("\t" + u)])
        # (symbols.tsv: the book index loses the gone page's rows, and only those)
        self.assertLibraryIs(self.before, ignore=(self.rel(u), self.rel(u, ".anc"),
                                                  "frozen/updtest-blog/index.tsv",
                                                  "frozen/updtest-blog/symbols.tsv"))
        sym = os.path.join(paths()["frozen"], "updtest-blog", "symbols.tsv")
        self.assertFalse([l for l in fread(sym).splitlines() if l.split("\t")[2:3] == [u]],
                         "the gone page's symbol rows are still listed")
        self.assertIn(u, latest_report() or "", "the removal is not in the report")

    def test_08b_site_page_gone_and_unlisted_is_removed(self):
        """A site page answers 410 and the upstream index (objects.inv and the
        toctree) no longer lists it: removed with every trace: .md, .anc, its
        index.tsv row and all its symbols.tsv rows; removed=1."""
        W.site(funcs={"api": SITE_FUNCS["api"]}, pages=("guide", "api"))
        UP.gone("/site/1.0/legacy.html", 410)
        r = update(SITE)
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, SITE_TARGET, "updated")
        self.assertEqual(count(r, SITE_TARGET, "removed"), 1, r.text())
        sd = site_dir()
        self.assertFalse(os.path.exists(os.path.join(sd, "legacy.md")))
        self.assertFalse(os.path.exists(os.path.join(sd, "legacy.anc")))
        self.assertNotIn("legacy.md", fread(os.path.join(sd, "index.tsv")))
        self.assertNotIn("legacy.md", fread(os.path.join(sd, "symbols.tsv")))
        for f in ("guide.md", "api.md", "index.md"):
            self.assertTrue(os.path.exists(os.path.join(sd, f)))

    def test_08c_site_page_404_but_listed_is_kept(self):
        """A site page answers 404 but objects.inv still lists it: kept."""
        UP.gone("/site/1.0/legacy.html", 404)
        r = update(SITE)
        self.assertNotIn("kept-old", status(r, SITE_TARGET).lower(), r.text())
        self.assertEqual(count(r, SITE_TARGET, "removed"), 0, r.text())
        self.assertLibraryIs(self.before, msg="a listed 404 site page was touched")

    def test_08d_crawled_page_unlinked_and_gone_is_removed(self):
        """crawl= pages: the upstream index page no longer links probe_close
        and it answers 410 -> removed with every trace (.txt, .anc,
        titles.tsv row). probe_read is still linked but answers 404 -> kept."""
        W.ref(linked=["open", "read"])
        UP.gone("/ref/probe_close.html", 410)
        UP.gone("/ref/probe_read.html", 404)
        close, read = W.url("/ref/probe_close.html"), W.url("/ref/probe_read.html")
        r = update("updtest-ref")
        self.assertEqual(count(r, "updtest-ref", "removed"), 1, r.text())
        self.assertFalse(os.path.exists(page_path(close)))
        self.assertFalse(os.path.exists(anc_path(close)))
        titles = os.path.join(paths()["frozen"], ".webcache", "titles.tsv")
        self.assertNotIn(sha(close), fread(titles) if os.path.exists(titles) else "")
        self.assertIn(sha(read), fread(titles))
        self.assertEqual(fread(page_path(read), "rb"),
                         fread(os.path.join(BASELINE, "frozen", ".webcache", sha(read) + ".txt"), "rb"))
        # nothing else touched: the index page changed only by a link
        idx = W.url("/ref/index.html")
        self.assertLibraryIs(self.before, ignore=(self.rel(close), self.rel(close, ".anc"),
                                                  self.rel(idx), self.rel(idx, ".anc"),
                                                  "frozen/.webcache/titles.tsv"))


class T09Offline(UpdateTest):
    def test_09_offline(self):
        """No network (server stopped): every target "kept-old: offline",
        nothing deleted or rewritten, the report says offline.
        AMBIGUITY: exit status unspecified; required non-zero (nothing was
        verified as current)."""
        UP.stop()
        try:
            t0 = time.time()
            r = update("updtest-sphinx", "updtest-blog", SITE, timeout=300)
            took = time.time() - t0
        finally:
            UP.start(UP.port)
        self.assertNotEqual(r.rc, 0, r.text())
        for n in ("updtest-sphinx", "updtest-blog", SITE_TARGET):
            self.assertStatus(r, n, "kept-old: offline")
            self.assertEqual(count(r, n, "removed"), 0, r.text())
        self.assertLibraryIs(self.before, msg="an offline run touched the library")
        self.assertIn("offline", (latest_report() or "").lower(), "the human report does not say offline")
        self.assertLess(took, 120, "offline detection took %.0fs" % took)


class T10Interrupted(UpdateTest):
    def test_10_killed_mid_build(self):
        """SIGKILL while the build is waiting on a page (one page already
        changed and staged): the live library is identical to before. The
        next run is not blocked by the dead run's lock, completes, promotes
        the change, and leaves no staging leftovers in the library."""
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        UP.hold("/sphinx/faq.html")
        p = popen_update("updtest-sphinx", jobs=1)
        try:
            self.assertTrue(UP.held.wait(120), "the run never reached the held page")
            time.sleep(0.5)
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate(timeout=30)
        finally:
            UP.release_all()
        self.assertLibraryIs(self.before, msg="a killed run changed the live library")
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        u = W.url("/sphinx/tutorial.html")
        self.assertIn("preferences window", fread(page_path(u)))
        self.assertLibraryIs(self.before, ignore=(self.rel(u), self.rel(u, ".anc")),
                             msg="leftovers of the killed run in the library")


class T11ToolChange(UpdateTest):
    def test_11_converter_hash_changed(self):
        """The recorded hash of webextract.py no longer matches (as after a
        converter change): pages are rebuilt although the HTML is unchanged
        (spec 7). Observable: a live page carrying stale converter output is
        replaced by the current output, and the record holds the real hash
        again afterwards."""
        h = hashlib.sha256(fread(WEBEXTRACT, "rb")).hexdigest()
        hits = []
        for root in (paths()["frozen"], paths()["state"], paths()["data"]):
            for d, _ds, fs in os.walk(root):
                for f in fs:
                    p = os.path.join(d, f)
                    if os.path.getsize(p) < 5_000_000 and h[:16].encode() in fread(p, "rb"):
                        hits.append(p)
        self.assertTrue(hits, "no record of webextract.py's sha256 found under FROZEN/STATE/DATA "
                              "(spec 7: record the tool hashes used for each target)")
        for p in hits:
            b = fread(p, "rb")
            fwrite(p, re.sub(re.escape(h[:16]).encode() + rb"[0-9a-f]*", b"0" * 64, b))
        u = W.url("/sphinx/intro.html")
        good = fread(page_path(u))
        fwrite(page_path(u), good.replace("deterministic", "deterministic (stale converter output)"))
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertEqual(fread(page_path(u)), good, "page not rebuilt after the tool hash changed")
        self.assertTrue(any(h[:16].encode() in fread(p, "rb") for p in hits if os.path.exists(p)),
                        "the tool hash record was not refreshed")


class T12DryForce(UpdateTest):
    def test_12a_dry_run_never_promotes(self):
        """--dry-run builds and verifies but never promotes: library
        identical, no backup; the summary still says what would change."""
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        old = fread(page_path(W.url("/sphinx/tutorial.html")), "rb")
        r = update("updtest-sphinx", dry=True)
        self.assertEqual(r.rc, 0, r.text())
        self.assertLibraryIs(self.before, msg="--dry-run promoted")
        self.assertEqual(backups_holding(old), [], "--dry-run took a backup")
        self.assertEqual(count(r, "updtest-sphinx", "changed"), 1, r.text())

    def test_12b_force_rebuilds_unchanged_html(self):
        """A live page with stale output and unchanged HTML: the default run
        leaves it alone (304, same tools: "unchanged"); --force rebuilds it."""
        u = W.url("/sphinx/intro.html")
        good = fread(page_path(u))
        fwrite(page_path(u), good.replace("deterministic", "deterministic (stale converter output)"))
        stale = library()
        r = update("updtest-sphinx")
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "unchanged")
        self.assertLibraryIs(stale, msg="the default run rebuilt pages whose HTML and tools did not change")
        r = update("updtest-sphinx", force=True)
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertEqual(fread(page_path(u)), good)


class T13Paywall(UpdateTest):
    def test_13a_403_paywall_keeps_good_copy(self):
        """The free LWN article is now behind the paywall (403, "Subscription
        required"): never stored, the existing good copy is kept byte for byte
        and the target is not kept-old (the page is skipped)."""
        UP.put("/lwn/Articles/1001/", fread(os.path.join(FIX, "lwn", "paywall.html")), status=403)
        r = update("updtest-blog")
        self.assertEqual(r.rc, 0, r.text())
        self.assertIn(status(r, "updtest-blog"), ("unchanged", "updated"), r.text())
        self.assertLibraryIs(self.before, msg="the paywall response replaced the good copy")

    def test_13b_200_with_subscriber_marker(self):
        """Same with a 200 whose body is the subscriber-only notice."""
        UP.put("/lwn/Articles/1001/", fread(os.path.join(FIX, "lwn", "paywall.html")), status=200)
        r = update("updtest-blog")
        self.assertEqual(r.rc, 0, r.text())
        self.assertLibraryIs(self.before, msg="the subscriber-only notice replaced the good copy")

    def test_13c_new_paywalled_row_never_stored(self):
        """A new index row whose article is paywalled from the start: no page
        is ever written for it; the run is not a failure (skipped)."""
        idx = os.path.join(paths()["frozen"], "updtest-blog", "index.tsv")
        new = W.url("/lwn/Articles/1002/")
        fwrite(idx, fread(idx) + "Subscriber article\t%s\n" % new)
        UP.put("/lwn/Articles/1002/", fread(os.path.join(FIX, "lwn", "paywall.html")), status=403)
        before = library()
        r = update("updtest-blog")
        self.assertEqual(r.rc, 0, r.text())
        self.assertFalse(os.path.exists(page_path(new)), "a paywall page was stored")
        self.assertGreaterEqual(count(r, "updtest-blog", "skipped"), 1, r.text())
        self.assertLibraryIs(before)


class T14Site(UpdateTest):
    def test_14a_failed_site_build_keeps_previous(self):
        """Three of four site pages answer 500: kept-old, the previous site
        directory is intact (bytes and mtimes), no site.new left behind
        (a leftover site.new sits inside the version directory the picker's
        rg command searches, so it would show up in :DocsGrep)."""
        for p in ("index", "guide", "api"):
            UP.put("/site/1.0/%s.html" % p, "<h1>Internal Server Error</h1>", status=500)
        r = update(SITE, timeout=300)
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, SITE_TARGET, "kept-old")
        self.assertLibraryIs(self.before)

    def test_14b_inventory_unreachable_keeps_previous(self):
        """objects.inv answers 500: the page list is unknown; kept-old, site
        intact (never "every page vanished -> delete everything")."""
        UP.put("/site/1.0/objects.inv", "error", status=500)
        r = update(SITE, timeout=300)
        self.assertNotEqual(r.rc, 0, r.text())
        self.assertStatus(r, SITE_TARGET, "kept-old")
        self.assertLibraryIs(self.before)

    def test_14c_good_site_swapped_atomically(self):
        """A good change (guide text, one new API function) is promoted; a
        reader polling the live site during the run never sees an index.tsv
        or symbols.tsv row whose page is missing, and nothing is left over
        (site.new / site.old) in the version directory."""
        funcs = dict(SITE_FUNCS)
        funcs["api"] = SITE_FUNCS["api"] + ["blink_led"]
        W.site(funcs=funcs, guide=fread(os.path.join(FIX, "site", "guide.body.html")).replace(
            "The device name depends on the operating system.",
            "The device name depends on the operating system and must be a member of the allowed list."))
        sd = site_dir()
        bad, stop = [], threading.Event()

        def watch():
            while not stop.is_set():
                for f in ("index.tsv", "symbols.tsv"):
                    try:
                        rows = fread(os.path.join(sd, f)).splitlines()
                    except OSError:
                        if os.path.isdir(os.path.dirname(sd)):
                            pass
                        continue
                    for row in rows:
                        c = row.split("\t")
                        rel = c[2] if len(c) >= 3 else None
                        if rel and rel.endswith(".md") and not os.path.exists(os.path.join(sd, rel)):
                            bad.append((f, rel))
                time.sleep(0.003)

        t = threading.Thread(target=watch, daemon=True)
        t.start()
        try:
            r = update(SITE)
        finally:
            stop.set()
            t.join()
        self.assertEqual(r.rc, 0, r.text())
        self.assertStatus(r, SITE_TARGET, "updated")
        self.assertEqual(bad[:5], [], "a reader saw index rows pointing at missing pages")
        self.assertIn("must be a member of", fread(os.path.join(sd, "guide.md")))
        self.assertIn("gadgetkit.blink_led\t", fread(os.path.join(sd, "symbols.tsv")))
        self.assertEqual(sorted(os.listdir(os.path.dirname(sd))), ["site"],
                         "leftovers beside the site directory")


class T15Check(UpdateTest):
    def _check(self, *names):
        if not os.path.exists(DOCSCHECK):
            self.fail("Resources/tools/docscheck.py does not exist (spec :DocsCheck)")
        h = subprocess.run([sys.executable, DOCSCHECK, "--help"], capture_output=True, text=True,
                           env=env(), cwd=WORK, timeout=60)
        h = h.stdout + h.stderr
        opts = []
        if "--skip" in h:
            # (tests, entries and verify run the whole config's suites / entry
            # oracles against the real library - not this hermetic one)
            opts = ["--skip", "tests,entries" + (",verify" if "verify" in h else "")]
        else:
            for o in ("--no-tests", "--no-entries", "--no-audit-entries"):
                if o in h:
                    opts.append(o)
        return run([sys.executable, DOCSCHECK] + opts + list(names), timeout=300)

    def test_15a_clean_library_passes(self):
        """docscheck.py on the freshly built (clean) test library exits 0."""
        r = self._check(*SETS)
        self.assertEqual(r.rc, 0, r.text())
        self.assertLibraryIs(self.before, msg="docscheck changed the library (it must only read)")

    def test_15b_corrupted_library_reports_each_problem(self):
        """An orphan page, an index row without its page, an .anc line past
        the end of its page and a MUST_BE_ZERO lint hit (zero-width space):
        exit non-zero and each problem named precisely (file / row / line)."""
        wc = os.path.join(paths()["frozen"], ".webcache")
        orphan = sha("http://orphan.invalid/nobody-cites-me")
        fwrite(os.path.join(wc, orphan + ".txt"), "# Orphan\n\nA page that no index or titles row names.\n")
        missing = W.url(W.blog_path("post2"))
        os.remove(page_path(missing))
        intro = W.url("/sphinx/intro.html")
        n = len(fread(page_path(intro)).splitlines())
        fwrite(anc_path(intro), fread(anc_path(intro)) + "bogus-anchor\t%d\n" % (n + 50))
        faq = W.url("/sphinx/faq.html")
        fwrite(page_path(faq), fread(page_path(faq)) + "\nA zero​width space hides here.\n")
        r = self._check(*SETS)
        self.assertNotEqual(r.rc, 0, r.text())
        txt = r.out + r.err + (latest_report("latest-check.md") or "")
        self.assertIn(orphan, txt, "orphan page not reported")
        self.assertTrue(missing in txt or sha(missing) in txt, "index row without page not reported")
        self.assertTrue(re.search(r"bogus-anchor|%s\.anc" % sha(intro), txt), "out-of-range .anc not reported")
        self.assertIn(str(n + 50), txt, "the out-of-range line number is not reported")
        self.assertIn("zero_width", txt, "MUST_BE_ZERO zero_width hit not reported")
        self.assertTrue(sha(faq) in txt or faq in txt, "the page with the lint hit is not named")


class T16Concurrency(UpdateTest):
    def test_16_two_runs_at_once(self):
        """A second update while one is running either refuses (non-zero,
        says lock/running) or waits until the first finished; it never makes
        requests or writes interleaved with the first."""
        r0 = update("updtest-sphinx", jobs=1)  # calibration: requests of one run
        self.assertEqual(r0.rc, 0, r0.text())
        n_single = len(UP.hits())
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        UP.reset_log()
        UP.hold("/sphinx/faq.html")
        p1 = popen_update("updtest-sphinx", jobs=1)
        p2 = None
        try:
            self.assertTrue(UP.held.wait(120), "first run never reached the held page")
            time.sleep(1.0)   # let any other in-flight request of run 1 land
            during = len(UP.hits())
            p2 = popen_update("updtest-sphinx", jobs=1)
            try:
                p2.wait(10)
            except subprocess.TimeoutExpired:
                pass
            self.assertEqual(len(UP.hits()), during,
                             "the second run fetched while the first was running (interleaved)")
        finally:
            UP.release_all()
        r1 = finish(p1)
        t1 = time.time()
        r2 = finish(p2)
        self.assertEqual(r1.rc, 0, r1.text())
        self.assertStatus(r1, "updtest-sphinx", "updated")
        before_exit = [h for h in UP.hits() if h[0] <= t1]
        self.assertLessEqual(len(before_exit), n_single, "more requests than one run makes before "
                                                         "the first run ended: the runs interleaved")
        if r2.rc != 0:
            self.assertRegex((r2.out + r2.err).lower(), r"lock|running|in progress|busy", r2.text())
        else:
            self.assertStatus(r2, "updtest-sphinx", "unchanged")
        u = W.url("/sphinx/tutorial.html")
        self.assertIn("preferences window", fread(page_path(u)))
        self.assertLibraryIs(self.before, ignore=(self.rel(u), self.rel(u, ".anc")))


class T17Report(UpdateTest):
    def test_17_summary_and_report(self):
        """One run with mixed outcomes: updtest-sphinx updated (changed=1),
        updtest-blog unchanged, updtest-manual unchanged, the site kept-old
        (its inventory lost 3 of 15 symbols, pages unchanged). The
        DOCSBUILD-SUMMARY line has exactly those statuses and counts, the exit
        status is non-zero, and the human report (latest.md, same text as the
        newest timestamped report) names every target with its status."""
        W.put_sphinx("tutorial", W.sphinx_body("tutorial").replace("settings dialog", "preferences window"))
        UP.put("/site/1.0/objects.inv", site_inventory({"api": SITE_FUNCS["api"],
                                                        "legacy": []}),
               ctype="application/octet-stream")
        r = update("updtest-sphinx", "updtest-blog", "updtest-manual", SITE)
        self.assertNotEqual(r.rc, 0, r.text())
        lines = [l for l in r.out.splitlines() if l.startswith("DOCSBUILD-SUMMARY ")]
        self.assertEqual(len(lines), 1, "exactly one summary line per run")
        names = sorted(norm_target(e.get("target", e.get("name"))) for e in targets(r))
        self.assertEqual(names, sorted(["updtest-sphinx", "updtest-blog", "updtest-manual", SITE_TARGET]))
        self.assertStatus(r, "updtest-sphinx", "updated")
        self.assertEqual((count(r, "updtest-sphinx", "added"), count(r, "updtest-sphinx", "changed"),
                          count(r, "updtest-sphinx", "removed")), (0, 1, 0))
        self.assertStatus(r, "updtest-blog", "unchanged")
        self.assertStatus(r, "updtest-manual", "unchanged")
        self.assertStatus(r, SITE_TARGET, "kept-old: symbol|search")
        rep = latest_report()
        self.assertIsNotNone(rep, "no latest.md report under NVIM_DOCS_STATE")
        stamped = [p for p in state_files() if re.search(r"\d{4}.*\.md$", os.path.basename(p))
                   and not os.path.basename(p).startswith("check")]
        self.assertTrue(stamped, "no timestamped report")
        self.assertEqual(fread(max(stamped, key=os.path.getmtime)), rep)
        for n, s in (("updtest-sphinx", "updated"), ("updtest-blog", "unchanged"),
                     ("updtest-manual", "unchanged"), ("updsite", "kept-old")):
            self.assertIn(n, rep)
            self.assertRegex(rep, r"(?m)^.*%s.*%s" % (re.escape(n), re.escape(s)),
                             "report has no line naming %s with status %s" % (n, s))


class T18GitKeepsWebcache(UpdateTest):
    def _git(self, *a, cwd=None):
        p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "init.defaultBranch=main"] + list(a),
                           cwd=cwd, capture_output=True, text=True, env=env())
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def test_18_git_update_keeps_webcache(self):
        """The git step pulls clones and drops what was DERIVED from a clone
        that moved; it must never delete the live-fetched page caches
        (<DATA>/.webcache: man renders in local/, LWN, crate pages) - not in a
        dry run and not after a successful pull (data loss found by the
        systools simulation)."""
        if not shutil.which("git"):
            self.skipTest("git not installed")
        data = paths()["data"]
        up = os.path.join(WORK, "upstream.git")
        seed = os.path.join(WORK, "seed")
        self._git("init", "--bare", "-q", up)
        self._git("clone", "-q", up, seed)
        fwrite(os.path.join(seed, "README"), "one\n")
        self._git("add", "README", cwd=seed)
        self._git("commit", "-q", "-m", "one", cwd=seed)
        self._git("push", "-q", "origin", "HEAD:main", cwd=seed)
        clone = os.path.join(data, "gitprov", "main")
        self._git("clone", "-q", "--branch", "main", up, clone)
        keep = {os.path.join(data, ".webcache", "local", "man1", "ls.1.txt"): "LS(1)\n",
                os.path.join(data, ".webcache", "abc123.txt"): "an LWN page\n",
                os.path.join(data, ".webcache", "rendered.tsv"): "x\ty\n"}
        for f, t in keep.items():
            fwrite(f, t)
        fwrite(os.path.join(seed, "README"), "two\n")
        self._git("commit", "-q", "-am", "two", cwd=seed)
        self._git("push", "-q", "origin", "HEAD:main", cwd=seed)
        before = self._git("rev-parse", "HEAD", cwd=clone)
        r = update("git", dry=True)
        for f, t in keep.items():
            self.assertTrue(os.path.exists(f), "dry run deleted %s\n%s" % (f, r.text()))
        self.assertEqual(self._git("rev-parse", "HEAD", cwd=clone), before, "dry run moved the clone")
        r = update("git")
        self.assertEqual(r.rc, 0, r.text())
        self.assertNotEqual(self._git("rev-parse", "HEAD", cwd=clone), before, "the clone was not pulled")
        self.assertStatus(r, "git gitprov/main", "updated")
        for f, t in keep.items():
            self.assertTrue(os.path.exists(f), "a real git update deleted %s\n%s" % (f, r.text()))
            self.assertEqual(fread(f), t)


class T19ManAliases(UpdateTest):
    def test_19_man_aliases(self):
        """The man target: a page is rendered once, under its REAL file's
        name; a symlink (same section or ../man2 from man3) and a `.so`
        stub are alias rows pointing at it, with no text of their own; a
        file that is not a page (a Makefile) is left out; every name of the
        NAME line and every alias is in symbols.tsv."""
        if not (shutil.which("man") and shutil.which("col")):
            self.skipTest("man/col not installed")
        tree = os.path.join(WORK, "mantree")
        page = (".TH REALCALL 2 2026-01-01 \"test\"\n.SH NAME\nrealcall, othername \\- do a real thing\n"
                ".SH DESCRIPTION\nThe flags:\n.TP\n.B REAL_FLAG_ONE\nThe first flag.\n")
        fwrite(os.path.join(tree, "man2", "realcall.2"), page)
        os.symlink("realcall.2", os.path.join(tree, "man2", "othername.2"))
        fwrite(os.path.join(tree, "man2", "stubcall.2"), ".so man2/realcall.2\n")
        os.makedirs(os.path.join(tree, "man3"), exist_ok=True)
        os.symlink("../man2/realcall.2", os.path.join(tree, "man3", "realcall64.3"))
        fwrite(os.path.join(tree, "man3", "Makefile"), "all:\n")
        r = update("man", extra_env={"MANPATH": tree})
        self.assertEqual(r.rc, 0, r.text())
        mandir = os.path.join(paths()["data"], "man")
        rows = [l.split("\t") for l in fread(os.path.join(mandir, "index.tsv")).splitlines()]
        mine = {(f[1], f[2]): f for f in rows if f[0] == "system"}
        self.assertIn(("2", "realcall"), mine, rows)
        self.assertEqual(mine[("2", "realcall")][5], "page")
        target = mine[("2", "realcall")][4]
        self.assertTrue(target.endswith("man2/realcall.2.txt"), target)
        for key in (("2", "othername"), ("2", "stubcall"), ("3", "realcall64")):
            self.assertIn(key, mine, rows)
            self.assertEqual(mine[key][5], "alias", mine[key])
            self.assertEqual(mine[key][4], target, mine[key])
        self.assertFalse(any(f[2] == "Makefile" for f in rows), "a Makefile was indexed as a page")
        texts = [os.path.relpath(os.path.join(d, f), mandir) for d, _ds, fs in os.walk(mandir)
                 for f in fs if f.endswith(".txt") and d.startswith(os.path.join(mandir, "system"))]
        self.assertEqual(texts, [target], "aliases must not have text files of their own")
        syms = {(l.split("\t")[0], l.split("\t")[1]) for l in fread(os.path.join(mandir, "symbols.tsv")).splitlines()}
        for want in (("realcall", "man:2"), ("othername", "man:2"), ("stubcall", "man:2"),
                     ("realcall64", "man:3"), ("REAL_FLAG_ONE", "man:const")):
            self.assertIn(want, syms)


class T20Fold(UpdateTest):
    def test_20_fold_rows_into_one_page_copy(self):
        """Recipe opt `fold`: the #fragment rows of one page (here the four
        rows of manual.html, built as slices so far) are folded into ONE
        cached copy of the page, which the viewer opens at the anchor; the
        per-row copies go (every trace) and the index rows stay."""
        rp = paths()["recipes"]
        fwrite(rp, fread(rp).replace("\tslice,abs\t", "\tfold,anc,abs\t"))
        page = W.url("/manual/manual.html")
        rows = [W.url("/manual/manual.html#%s" % fr) for fr, _t in MANUAL_ROWS]
        for u in rows:
            self.assertTrue(os.path.exists(page_path(u)), "baseline: no slice copy for " + u)
        r = update("updtest-manual")
        self.assertEqual(r.rc, 0, r.text())
        self.assertTrue(os.path.exists(page_path(page)), "no single copy of the folded page\n" + r.text())
        text = fread(page_path(page))
        for _fr, title in MANUAL_ROWS:
            self.assertIn(title.split(". ", 1)[1], text, "the page copy lacks a section")
        for u in rows:
            self.assertFalse(os.path.exists(page_path(u)), "a per-row copy was left behind: " + u)
        idx = fread(os.path.join(paths()["frozen"], "updtest-manual", "index.tsv"))
        self.assertEqual(len([l for l in idx.splitlines() if l.strip()]), len(MANUAL_ROWS),
                         "the index rows must stay (they are the reader's entries)")


class T21ModuleSymbols(UpdateTest):
    def test_21_symbols_from_a_module(self):
        """Recipe opt `symbols=module:NAME`: the set's own indexer
        (Resources/tools/NAME.py, rows(index, text, anc)) builds symbols.tsv
        from the pages the update would promote, with the lines of those
        pages."""
        shutil.copy(os.path.join(FIX, "updtest_symidx.py"), os.path.join(TOOLCOPY, "updtest_symidx.py"))
        rp = paths()["recipes"]
        fwrite(rp, fread(rp).replace("\tdiv.entry-content\tabs\t",
                                     "\tdiv.entry-content\tabs,symbols=module:updtest_symidx\t"))
        r = update("updtest-blog")
        self.assertEqual(r.rc, 0, r.text())
        sym = os.path.join(paths()["frozen"], "updtest-blog", "symbols.tsv")
        self.assertTrue(os.path.exists(sym), "no symbols.tsv from the module\n" + r.text())
        rows = [l.split("\t") for l in fread(sym).splitlines() if l]
        heads = [x for x in rows if x[1] == "updtest:heading"]
        self.assertTrue(heads, rows[:5])
        for name, _k, url, line in heads[:20]:
            text = fread(page_path(url)).split("\n")
            self.assertIn(name, text[int(line) - 1], "the row's line is not its heading")



class T22BookSymbols(UpdateTest):
    def test_22_book_index_by_default(self):
        """A set with no symbol source gets the book index by default
        (book_symbols.py): its headings and code names, each at a line of
        the promoted page that holds it; an index another tool wrote (rows
        of other kinds) is never replaced by it."""
        r = update("updtest-blog")
        self.assertEqual(r.rc, 0, r.text())
        sym = os.path.join(paths()["frozen"], "updtest-blog", "symbols.tsv")
        self.assertTrue(os.path.exists(sym), "no book index by default\n" + r.text())
        rows = [l.split("\t") for l in fread(sym).splitlines() if l]
        self.assertTrue([x for x in rows if x[1] == "heading"], rows[:5])
        self.assertFalse([x for x in rows if x[1] not in ("heading", "code")], rows[:5])
        for name, _k, url, line in rows[:40]:
            text = fread(page_path(url)).split("\n")
            self.assertIn(name.lower(), text[int(line) - 1].lower(), "the row's line does not hold its name")
        own = "own\tmytool:thing\t%s\t1\n" % rows[0][2]
        fwrite(sym, own)
        r = update("updtest-blog", force=True)
        self.assertEqual(r.rc, 0, r.text())
        self.assertEqual(fread(sym), own, "another tool's index replaced")


if __name__ == "__main__":
    unittest.main()
