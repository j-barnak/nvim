"""Shared machinery of the :Docs source oracles (QEMU, Linux, and any other
oracle_<project>.py module that oracle_run.py discovers).

Ground truth comes from the project's real source at the version :Docs
shows, never from memory: each module extracts every name a developer
touches, classifies it from the project's own docs tree / doc comments, and
the runner checks each name through the REAL code paths of the viewer.

── The module interface (all a new oracle_<project>.py has to provide) ──────

    PROJECT = "qemu"             name used for --project and the TSV file
    SCOPE   = "qemu"             the set name :DocsGrep/:DocsSymbol/:DocsFile
                                 take (M._set_scopes(SCOPE))
    def version() -> str         the version :Docs shows for SCOPE
    def tree() -> path           the project's source tree at that version
                                 (fetched sparse/blobless if missing)
    def extract(tree) -> [row]   every name; row = dict(name, kind, where)
    def classify(rows, docs) -> [row]
                                 sets row["cls"]:
                                   "documented"  appears in the project's docs
                                                 or doc comments: MUST be found
                                   "source-only" reachable via Source API /
                                                 Explore source only
                                 and row["need"]:
                                   "def"     a page must DEFINE it (heading,
                                             definition line, API-index row)
                                   "mention" upstream only mentions it in
                                             prose: any ranked row that shows
                                             the name counts
                                 optional: row["member"] = True (a struct
                                 field / QAPI member: looked up through its
                                 parent, so any rank counts, not top 5),
                                 row["api"] = True (an API symbol: the exact
                                 :DocsSymbol row must be first),
                                 row["file"] = "<title or path fragment>"
                                 (a page name: :DocsFile must list it first),
                                 row["evidence"] = where upstream documents it.
                                 `docs` is an Upstream(tree) (helpers below).
    def expected_page(row) -> regex or None
                                 over "path<TAB>title" of a page that
                                 documents the name (reported, not required)

Rows are plain dicts, so modules stay small.

── What "found" means ────────────────────────────────────────────────────
A ranked :DocsGrep row DOCUMENTS a name when it is
  * an API-index (symbols.tsv) row whose name is exactly the name, or
  * a heading whose text contains the name as a whole token, or
  * a definition line that starts with it (a list item / bold term /
    code span, `.. c:function::`, `#define`, `What:`, `-option`,
    `const: vendor,dev` in a binding, `name(`).
documented + need=def:  found = a documenting row within the first TOP rows
documented + need=mention: found = a row within the first TOP rows whose
                         text or name shows the name as a whole token
member rows: the same, at any rank.
source-only: found = "api" when the name is in the version's Source API set
             (api/symbols.tsv), else "no"; a zero-row result must point the
             reader to Source API / Explore source in its "No match" header.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
NVIM_CFG = os.path.dirname(os.path.dirname(TOOLS))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(NVIM_CFG, "Resources", "docs")
SRC = os.path.expanduser("~/.local/share/nvim/src")
REPOS = os.path.expanduser("~/.cache/nvim/docs-html/repos")
# Sparse checkouts the oracles make themselves (never inside another
# agent's repos/ or the source explorer's src/).
FETCH = os.environ.get("ORACLE_SRC") or os.path.expanduser("~/.cache/nvim/oracle-src")
SCRATCH = os.environ.get("ORACLE_SCRATCH") or \
    "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
OUT = os.path.join(SCRATCH, "oracle")
REPORT = os.path.join(SCRATCH, "reports", "ORACLE.md")
WORK = os.environ.get("ORACLE_WORK") or os.path.join(SCRATCH, "oracle_work")
GREP_FMT = os.path.join(TOOLS, "docs_grep_fmt.py")
FZF = shutil.which("fzf")
TOP = int(os.environ.get("ORACLE_TOP", "5"))

FIELDS = ["name", "kind", "class", "found", "rank", "page:line",
          "sym_rank", "file_rank", "need", "cause", "owner", "where", "evidence", "top", "note"]

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def sh(cmd, cwd=None, timeout=3600, check=False):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace",
                       timeout=timeout, shell=isinstance(cmd, str))
    if check and p.returncode not in (0, 1):
        raise RuntimeError("%s: %s" % (cmd, p.stderr[:500]))
    return p.stdout


def rg(args, cwd=None, timeout=3600):
    """ripgrep, output lines (no colour)."""
    return sh(["rg", "--color=never"] + list(args), cwd=cwd, timeout=timeout).splitlines()


# ── source trees ────────────────────────────────────────────────────────────

def sparse_tree(name, url, tag, patterns):
    """A blobless, depth-1, sparse (non-cone) checkout of `url` at `tag`
    under FETCH/<name>-<tag>, made once; extra patterns are added later."""
    d = os.path.join(FETCH, "%s-%s" % (name, tag))
    if not os.path.isdir(os.path.join(d, ".git")):
        os.makedirs(FETCH, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--depth", "1", "--branch", tag,
                        "--no-checkout", url, d], check=True, timeout=3600)
        subprocess.run(["git", "-C", d, "sparse-checkout", "set", "--no-cone"] + patterns, check=True)
        subprocess.run(["git", "-C", d, "checkout", "-q", tag], check=True, timeout=3600)
    else:
        have = sh(["git", "-C", d, "sparse-checkout", "list"]).split()
        if have and any(p not in have for p in patterns):
            subprocess.run(["git", "-C", d, "sparse-checkout", "set", "--no-cone"] + sorted(set(have) | set(patterns)),
                           check=True, timeout=3600)
    return d


def tree_tag(tree):
    return sh(["git", "-C", tree, "describe", "--tags", "--exact-match"]).strip() or \
        sh(["git", "-C", tree, "describe", "--tags"]).strip()


# ── upstream docs evidence (classification) ─────────────────────────────────

IDENT = r"[A-Za-z_][A-Za-z0-9_]*"


class Upstream:
    """Evidence from the project's own tree at the tag: which names its docs
    tree mentions and which carry a doc comment."""

    def __init__(self, tree):
        self.tree = tree
        self._tokens = {}

    def tokens(self, dirs, globs=(), pattern=IDENT, exclude=()):
        """Every token matching `pattern` in the files under dirs (relative
        to the tree): a set."""
        key = (tuple(dirs), tuple(globs), pattern, tuple(exclude))
        if key not in self._tokens:
            args = ["-o", "-I", "--no-filename", "--no-line-number", "--no-heading", "-a"]
            for g in globs:
                args += ["-g", g]
            for g in exclude:
                args += ["-g", "!" + g]
            args += ["-e", pattern] + [d for d in dirs if os.path.exists(os.path.join(self.tree, d))]
            p = subprocess.Popen(["rg", "--color=never"] + args, cwd=self.tree, stdout=subprocess.PIPE)
            s = set()
            for ln in p.stdout:
                s.add(ln.decode("utf-8", "replace").rstrip("\n"))
            p.wait()
            self._tokens[key] = s
        return self._tokens[key]


KDOC_HEAD = re.compile(
    r"^\s*\*?\s*(?:(struct|union|enum|typedef|define)\s+)?([A-Za-z_]\w*)\s*(?:\(\s*\w*\s*(?:,\s*\w+\s*)*\.{0,3}\))?\s*(?:-|:)(?:\s|$)")
KDOC_MEMBER = re.compile(r"^\s*\*\s*@([A-Za-z_][\w.]*)\s*:")


def kerneldoc(tree, paths, globs=("*.c", "*.h", "*.rs")):
    """Every kernel-doc comment (/** ... */) under `paths`: {name: [(file,
    line, kind, members)]}. kind: function|struct|union|enum|typedef|define.
    The name line is the first line after `/**` (or on it)."""
    files = rg(["-l", "-g", "!*.rst"] + sum([["-g", g] for g in globs], []) + ["-e", r"/\*\*"] +
               [p for p in paths if os.path.exists(os.path.join(tree, p))], cwd=tree)
    out = {}
    for rel in files:
        try:
            with open(os.path.join(tree, rel), encoding="utf-8", errors="replace") as fh:
                lines = fh.read().split("\n")
        except OSError:
            continue
        i = 0
        n = len(lines)
        while i < n:
            ln = lines[i]
            k = ln.find("/**")
            if k < 0 or ln[k:k + 4] == "/***" or (ln[k + 3:k + 4] == "/"):
                i += 1
                continue
            start = i
            rest = ln[k + 3:]
            head = None
            members = []
            j = i
            if rest.strip() and "*/" not in rest:
                head = rest
            elif "*/" in rest:
                head = rest.split("*/")[0]
                i += 1
                m = KDOC_HEAD.match(head.strip() and (" * " + head.strip()) or "")
                if m and m.group(2) != "DOC":
                    out.setdefault(m.group(2), []).append((rel, start + 1, m.group(1) or "function", ()))
                continue
            j = i + 1
            while j < n and "*/" not in lines[j]:
                if head is None and lines[j].strip() not in ("", "*"):
                    head = lines[j]
                else:
                    mm = KDOC_MEMBER.match(lines[j])
                    if mm:
                        members.append(mm.group(1).split(".")[-1])
                j += 1
            i = j + 1
            if head is None:
                continue
            m = KDOC_HEAD.match(head if head.lstrip().startswith("*") else " * " + head.strip())
            if not m or m.group(2) == "DOC":
                continue
            kind = m.group(1) or "function"
            out.setdefault(m.group(2), []).append((rel, start + 1, kind, tuple(members)))
    return out


C_STRUCT_RE = r"^\s*(?:typedef\s+)?struct\s+%s\s*\{"


def c_struct_fields(text, start):
    """Field names of the struct whose `{` is at or after `start` (top
    level only: nested anonymous struct/union members are flattened)."""
    i = text.index("{", start) + 1
    depth = 1
    body = []
    while i < len(text) and depth:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if depth:
            body.append(c)
        i += 1
    s = "".join(body)
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    s = re.sub(r"//[^\n]*", " ", s)
    s = re.sub(r"^\s*#.*$", " ", s, flags=re.M)
    fields = []
    for decl in re.split(r";", s):
        d = decl.strip()
        if not d:
            continue
        d = re.sub(r"\b(?:struct|union)\s*\{|\}", " ", d)
        m = re.search(r"\(\s*\*\s*(\w+)\s*\)\s*\(", d)
        if m:
            fields.append(m.group(1))
            continue
        d = re.sub(r"\[[^\]]*\]", "", d)
        d = re.sub(r":\s*\w+\s*$", "", d)
        d = re.sub(r"\b__\w+\s*\(\([^)]*\)\)|\b__\w+\s*\([^)]*\)", "", d)
        for part in d.split(","):
            m = re.search(r"(\w+)\s*$", part.strip())
            if m and m.group(1) not in ("const", "unsigned", "int", "char", "long", "void"):
                fields.append(m.group(1))
    return fields


def find_structs(tree, names, paths=("include",)):
    """{struct name: (file, line, [fields])} for each name defined under paths."""
    out = {}
    pat = r"^\s*(?:typedef\s+)?struct\s+(%s)\s*\{" % "|".join(re.escape(n) for n in names)
    for ln in rg(["-n", "--no-heading", "-g", "*.h", "-e", pat] + list(paths), cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.match(pat, text)
        if not m or m.group(1) in out:
            continue
        with open(os.path.join(tree, rel), encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        off = sum(len(l) + 1 for l in src.split("\n")[:int(lnum) - 1])
        try:
            out[m.group(1)] = (rel, int(lnum), c_struct_fields(src, off))
        except ValueError:
            pass
    return out


# ── the real code paths (one headless nvim per run) ─────────────────────────

CAPTURE_LUA = r"""
vim.notify = function() end
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild", 1, true) or s:find(" pull", 1, true) or s:find("fetch", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "blocked by oracle" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
local d = require("config.docs")
local fzf = require("fzf-lua")
local got
fzf.fzf_exec = function(e, o) got = { e, o or {} } end
fzf.fzf_live = function(e, o) got = { {}, o or {}, live = type(e) == "string" and e or nil } end
local function rows(e)
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local r = real_system({ "sh", "-c", e }, { text = true }):wait()
    return vim.split(r.stdout or "", "\n", { trimempty = true })
  end
  local acc, done = {}, false
  pcall(e, function(x) if x == nil then done = true else acc[#acc + 1] = x end end)
  vim.wait(120000, function() return done end, 20)
  return acc
end
local function capture(fn, file)
  got = nil
  local ok, err = pcall(fn)
  vim.wait(120000, function() return got ~= nil end, 20)
  if not got then return { n = 0, opts = {}, err = tostring(err) } end
  if got.live then
    -- a LIVE search (pydoc's :DocsSymbol): no list to capture, its command
    return { n = 0, opts = got[2].fzf_opts or {}, prompt = got[2].prompt or "", live = got.live }
  end
  local r = rows(got[1])
  local fh = assert(io.open(file, "wb"))
  for _, v in ipairs(r) do fh:write(tostring(v), "\n") end
  fh:close()
  return { n = #r, opts = got[2].fzf_opts or {}, prompt = got[2].prompt or "" }
end
local IN = vim.json.decode(INPUT)
local out = {}
out.scopes = d._set_scopes(IN.set) or vim.NIL
local scope = d._set_scope(IN.set)
out.scope = scope or vim.NIL
if scope then
  local cmd, paths, ctx = d._grep_pipeline("@@ORACLE_Q@@", scope, { header = true })
  out.grep = cmd
  out.ctx = ctx
  out.paths = paths
  out.sym = capture(function() vim.cmd("DocsSymbol " .. IN.set) end, IN.symfile)
  out.file = capture(function() vim.cmd("DocsFile " .. IN.set) end, IN.filefile)
end
io.stdout:write(vim.json.encode(out))
"""


def nvim_lua(code, timeout=1800):
    os.makedirs(WORK, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False, dir=WORK) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, timeout=timeout)
        return p.stdout, p.stderr
    finally:
        os.unlink(path)


def fzf_args(opts):
    """fzf options of a captured picker as --filter arguments (matching and
    ordering only; display/keys dropped)."""
    keep = ("--exact", "-e", "--delimiter", "--nth", "--with-nth", "--tiebreak", "--scheme",
            "--no-sort", "--ansi", "-i", "+i", "--smart-case", "--ignore-case", "--no-ignore-case",
            "--algo", "--literal", "--tabstop")
    a = []
    for k, v in (opts or {}).items():
        if k not in keep or v is False or v is None:
            continue
        if v is True or v == "":
            a.append(k)
        else:
            v = str(v)
            if v == "\\t":
                v = "\t"
            a += [k, v]
    return a


class Docs:
    """The docs state of one set for one run: the picker's grep command,
    the :DocsSymbol and :DocsFile lists with their fzf options, the Source
    API names. Built once (one nvim) and cached on disk for the run."""

    def __init__(self, set_name, workdir):
        self.set = set_name
        os.makedirs(workdir, exist_ok=True)
        self.symfile = os.path.join(workdir, "sym-%s.rows" % re.sub(r"\W", "_", set_name))
        self.filefile = os.path.join(workdir, "file-%s.rows" % re.sub(r"\W", "_", set_name))
        inp = {"set": set_name, "symfile": self.symfile, "filefile": self.filefile}
        out, err = nvim_lua(CAPTURE_LUA.replace("INPUT", json.dumps(json.dumps(inp))))
        try:
            st = json.loads(out[out.index("{"):])
        except Exception:
            raise RuntimeError("docs state capture failed for %s: %s %s" % (set_name, out[:300], err[-800:]))
        self.state = st
        self.scope = st.get("scope")
        if not self.scope:
            raise RuntimeError("no :Docs scope for set %r" % set_name)
        self.scopes = st.get("scopes") or []
        self.paths = st.get("paths") or []
        tmpl = st["grep"]
        self.grep_argv = shlex.split(tmpl.replace("2>/dev/null", ""))
        self.qi = self.grep_argv.index("@@ORACLE_Q@@")
        self.sym_args = fzf_args(st.get("sym", {}).get("opts"))
        self.file_args = fzf_args(st.get("file", {}).get("opts"))
        self.sym_names = {}
        # a live :DocsSymbol (pydoc): the command it runs per keystroke
        self.sym_live = st.get("sym", {}).get("live")
        self._sym_rows = []
        if os.path.exists(self.symfile):
            with open(self.symfile, "rb") as fh:
                self._sym_rows = fh.read().split(b"\n")
            if self._sym_rows and not self._sym_rows[-1]:
                self._sym_rows.pop()
            for ln in self._sym_rows:
                nm = sym_row_name(ln.decode("utf-8", "replace"))
                self.sym_names[nm] = self.sym_names.get(nm, 0) + 1
        # field 1 of every row, lowercased, one per line: a substring search
        # here finds the rows fzf --exact can match (a superset), so fzf is
        # handed only those, in list order (same scores, same order)
        self._sym_hay = "\n".join(r.split(b"\t", 1)[0].decode("utf-8", "replace").lower()
                                   for r in self._sym_rows) + "\n"
        self._sym_offs = []
        o = 0
        for r in self._sym_rows:
            self._sym_offs.append(o)
            o += len(r.split(b"\t", 1)[0].decode("utf-8", "replace").lower()) + 1
        self.api_names = set()
        self.api_dirs = []
        for p in self.paths:
            if p.endswith("/api/symbols.tsv") and os.path.exists(p):
                self.api_dirs.append(os.path.dirname(p))
                with open(p, encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        self.api_names.add(ln.split("\t", 1)[0])
        self.site_names = set()
        for p in self.paths:
            if p.endswith("symbols.tsv") and not p.endswith("/api/symbols.tsv") and os.path.exists(p):
                with open(p, encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        self.site_names.add(ln.split("\t", 1)[0])

    def describe(self):
        return {"set": self.set, "scope": self.scope, "paths": self.paths,
                "sym_rows": self.state.get("sym", {}).get("n"), "file_rows": self.state.get("file", {}).get("n"),
                "sym_args": self.sym_args, "file_args": self.file_args}

    # :DocsGrep, exactly the picker's command (header line included)
    def grep(self, query, timeout=120):
        argv = list(self.grep_argv)
        argv[self.qi] = query
        try:
            p = subprocess.run(argv, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "timeout", False
        rows, header, partial = [], "", False
        first = True
        for l in p.stdout.decode("utf-8", "replace").split("\n"):
            if not l:
                continue
            f = (ANSI.sub("", l).split("\t") + [""] * 9)[:9]
            if f[1] in ("x", "n"):
                if first and f[1] == "n" or (first and f[0]):
                    header = f[0]
                if "Ranked the first" in f[0] or "more rows not shown" in f[0]:
                    partial = partial or True
                if "docs search failed" in f[0]:
                    partial = "error: " + f[0][:160]
                first = False
                continue
            first = False
            rows.append(f)
        return rows, header, partial

    def sym_live_rows(self, query):
        """The rows the live :DocsSymbol search shows for `query` (its own
        command, header line dropped)."""
        cmd = self.sym_live.replace("<query>", shlex.quote(query))
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, timeout=300)
        lines = [ANSI.sub("", x) for x in p.stdout.decode("utf-8", "replace").splitlines()]
        return lines[1:51] if lines else []

    def sym_filter(self, query):
        """fzf --filter over the :DocsSymbol rows with the picker's options.
        Rows that cannot match (field 1 lacks the query) are left out first;
        a query with a space or a non-ASCII character uses the whole list."""
        if self.sym_live:
            return self.sym_live_rows(query)
        if " " in query or not query.isascii() or "--nth" not in self.sym_args:
            return fzf_filter(self.symfile, query, self.sym_args)
        import bisect
        q = query.lower()
        hay = self._sym_hay
        idx = []
        k = hay.find(q)
        while k >= 0:
            i = bisect.bisect_right(self._sym_offs, k) - 1
            if not idx or idx[-1] != i:
                idx.append(i)
            k = hay.find(q, k + 1)
        if not idx:
            return []
        data = b"\n".join(self._sym_rows[i] for i in idx) + b"\n"
        p = subprocess.run([FZF, "--filter", query] + self.sym_args, input=data, capture_output=True, timeout=300)
        return [ANSI.sub("", x) for x in p.stdout.decode("utf-8", "replace").splitlines()[:50]]

    def file_filter(self, query):
        return fzf_filter(self.filefile, query, self.file_args)


def fzf_filter(rows_file, query, args, limit=50):
    p = subprocess.run([FZF, "--filter", query] + args, stdin=open(rows_file, "rb"),
                       capture_output=True, timeout=300)
    return [ANSI.sub("", x) for x in p.stdout.decode("utf-8", "replace").splitlines()[:limit]]


def sym_row_name(row):
    """The name of a :DocsSymbol row ("name<TAB>  (kind)  [set] page<TAB>...")."""
    f = row.split("\t")
    if len(f) > 2 and len(f[2]) == 1:
        return f[0]
    d = f[0]
    if d.startswith("[") and "] " in d:
        d = d.split("] ", 1)[1]
    return d.split("  (", 1)[0]


# ── does a ranked row document the name? ────────────────────────────────────

SYM_DISP = re.compile(r"^\[[^\]]*\]\s.*?  (.+?)  \(([^()]*)\)(?:\s.*)?$")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
STRIP = re.compile(r"`|\*\*|\\")


def token_re(name):
    """`name` as a whole token: not glued to identifier characters (or to a
    dash, for option names)."""
    left = r"(?<![\w-])" if name[:1].isalnum() or name[:1] in "_-" else ""
    if re.match(r"^-[A-Za-z]", name):
        left += "-?"   # QEMU takes -opt and --opt alike
    right = r"(?![\w])" if name[-1:].isalnum() or name[-1:] == "_" else ""
    if name[-1:].isalnum() and "-" in name:
        right = r"(?![\w-])"
    return re.compile(left + re.escape(name) + right)


def row_symbol(row):
    """(name, kind) of an API-index row, or None."""
    if row[7]:
        return None
    m = SYM_DISP.match(row[0])
    if not m:
        return None
    return m.group(1), m.group(2)


# a C declaration's return type before the name: "static inline int *",
# "struct clk *", "MachineState *" (never prose: "Use this instead of")
DECL_PREFIX = r"^(?:(?:const|static|inline|extern|unsigned|signed|volatile|struct|union|enum|void|int|long|short|char|bool|float|double|size_t|ssize_t|[a-z_]\w*_t|u8|u16|u32|u64|s8|s16|s32|s64|__\w+|[A-Z][a-z0-9]+[A-Z]\w*|[A-Z][A-Z0-9_]+|\w+_\w+)\s*\**\s+){1,4}\**"


QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def line_defines(text, name, tre=None):
    """Is this page line a heading or definition line for `name`?
    Besides headings and leading terms it accepts the shapes generated
    references use for a definition:
      * a curly-quoted term (texinfo @samp tables render as ‘combreloc’)
      * an option-table line naming several spellings ("-v, --verbose",
        "--start-group archives --end-group")
      * a table row whose first cell is the name ("| `ELFCLASS32` | 1 |",
        "ELFCLASS32    1    32-bit objects")"""
    tre = tre or token_re(name)
    text = text.translate(QUOTES)
    t = text.replace("\\_", "_").replace("\\-", "-").replace("\\*", "*")
    if _wide_defines(t, name, tre):
        return True
    m = HEADING.match(t)
    if m:
        head = STRIP.sub("", m.group(1))
        if tre.search(head):
            return True
        # ruling 24: rustdoc titles a macro page "Macro libafl::feedback_and"
        # (no "!"); that heading defines `feedback_and!`
        if name.endswith("!") and re.match(r"\s*Macro\s", head):
            return bool(token_re(name[:-1]).search(head))
        return False
    s = re.sub(r"^(?:>\s?)+", "", t.strip()).strip()   # (a blockquote: an alert / nested list)
    s2 = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", s)          # list item
    s2 = re.sub(r"^\[(.*?)\]\([^)]*\)", r"\1", s2)       # a leading link
    s3 = STRIP.sub("", s2).lstrip("'\"")
    if s3.startswith("*") and not name.startswith("*"):
        s3 = s3[1:]   # *emphasis*
    after = s3[len(name):]
    if s3.startswith(name) and s2[:1] not in "`*" and re.match(r"\(\)\s+[a-z]", after):
        pass  # "kmalloc() is the normal method": a sentence, not a definition
    elif s3.startswith(name) and not re.match(r"[\w]", s3[len(name):len(name) + 1] or " "):
        # (only a leading code span / bold term / option / call / item)
        if s2[:1] in "`*" or s3[len(name):len(name) + 1] in ("(", " ", ":", "", ",", "=", "[", "'", '"', "<", ".") :
            if s2[:1] in "`*'\"" or s3[len(name):].lstrip()[:1] in ("(", ":", "", "=", "[", "<", "-", "–", ",") \
                    or s[:1] in "-*+" or name.startswith("-") or "/" in name:
                return True
    if "compatible" in s and ('"%s"' % name in s or "'%s'" % name in s):
        return True  # a DT binding's compatible property (old .txt bindings)
    for rx in (r"^\.\.\s+[\w:.-]+::.*", r"^#\s*define\s+", r"^What:\s*", r"^(?:-\s*)?const:\s*['\"]?",
               r"^-\s*['\"]?", r"^(?:struct|union|enum|typedef)\s+", DECL_PREFIX):
        m = re.match(rx, s)
        if m:
            rest = STRIP.sub("", s[m.end():])
            if rx.startswith(r"^\.\.") and tre.search(rest):
                return True
            if rest.startswith(name) and not re.match(r"[\w]", rest[len(name):len(name) + 1] or " "):
                if rx == DECL_PREFIX and not rest[len(name):].lstrip().startswith("("):
                    continue
                return True
    return False


def _wide_defines(t, name, tre):
    s = re.sub(r"^\s*(?:>\s?)*(?:[-*+]\s+|\d+\.\s+)?", "", t).strip()
    plain = re.sub(r"[`*]", "", s)
    # a quoted term at the start of a list item / definition term
    if re.match(r"^(['\"])%s\1(?:\s|$|[=,:(\[])" % re.escape(name), plain):
        return True
    # an option-table line: starts with an option and names this one too
    if name.startswith("-") and plain.startswith("-") and len(plain) < 160 and tre.search(plain):
        return True
    # a table row: the name in the first cell
    if re.match(r"^\|\s*[`*]*%s[`*]*\s*\|" % re.escape(name), t.strip()):
        return True
    if re.match(r"^%s\s{2,}\S" % re.escape(name), t.strip()):
        return True
    return False


def row_documents(row, name, tre=None):
    sym = row_symbol(row)
    if sym:
        # an API-index row names the item qualified (libafl::Error,
        # pwnlib.tubes.process.process): the last path element is the name
        if sym[0] == name:
            return True
        if "::" not in name and "." not in name and re.search(r"(?:::|\.)%s$" % re.escape(name), sym[0]):
            return True
        return False
    return line_defines(row[7], name, tre)


def row_mentions(row, name, tre=None):
    tre = tre or token_re(name)
    sym = row_symbol(row)
    if sym:
        return bool(tre.search(sym[0]))
    t = row[7].replace("\\_", "_").replace("\\-", "-")
    return bool(tre.search(t)) or bool(tre.search(STRIP.sub("", t)))


def page_line(row):
    p = row[2]
    for pre in (DATA + "/", FROZEN + "/"):
        if p.startswith(pre):
            p = p[len(pre):]
    return "%s:%s" % (p, row[3])


def pointer_ok(header):
    """Does a "No match" header send the reader to the Source API set /
    Explore source?"""
    h = header.lower()
    return "source api" in h or "explore source" in h


def write_tsv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\t".join(FIELDS) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(k, "")).replace("\t", " ").replace("\n", " ") for k in FIELDS) + "\n")
    os.replace(tmp, path)


def read_tsv(path):
    with open(path, encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        return [dict(zip(head, ln.rstrip("\n").split("\t"))) for ln in fh if ln.strip()]
