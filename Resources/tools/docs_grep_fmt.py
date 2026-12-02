#!/usr/bin/env python3
"""Rank and label ripgrep output for the :Docs live search (:DocsGrep).

    rg --null ... | python3 docs_grep_fmt.py CTX.json QUERY

CTX.json is written by lua/config/docs.lua for each picker: the library roots,
the page-title map file, the scope filter, the toggles and the scope's name.
Input is ripgrep's `--null --line-number --column` output (path NUL
lnum:col:text); anything else on stdin (an rg error, an invalid regex) is shown
as a message line.

Each output line is one picker row, tab-separated; fzf shows field 1 only
(--with-nth=1) and the open action / previewer read the rest:

    display  kind  path  lnum  col  provider  title  text  exact

kind: f stored file, w cached web page of a set, r page rendered on the fly
(registry row), m cached man page with no registry row, y row of an on-the-fly
index (path = the index .txt, lnum = the row), x message, n "nothing found".

Ranking, best first (the place that DOCUMENTS the name before the places
that mention it):
  0  symbol-index row (or on-the-fly index row) whose name is the query
  1  a heading that matches (exact heading / signature name first)
  2  a definition or signature line (option lines, `name(`, `.. directive::`,
     #define), and symbol-index rows that only contain the query
  3  body text on a page whose title matches
  4  other body text
Within a tier: exact > starts-with > whole word > substring, then the newest
version, the main docs before translations, shorter pages first. Body hits on
one page collapse into a single row carrying the count.

The whole result set has to be read before it can be ranked, so reading
stops after BUDGET seconds or MAX_LINES lines (a one-word query such as
"the" matches 1.6 million lines); the rows then say they are a partial
ranking and ask for more words.
"""
import collections
import functools
import json
import math
import os
import re
import sys
import time

BUDGET = 1.2
HARD_EXTRA = 15.0  # (seconds past the budget a search with no row yet keeps reading)
SEP = "\x01"  # rg --field-match-separator: path SEP lnum SEP col SEP text
MAX_ROWS = 3000
MAX_LINES = 300_000
STRONG_PER_FILE = 3
TEXT_MAX = 300

ESC = "\x1b["
C_LABEL = ESC + "34m"
C_LNUM = ESC + "2m"
C_API = ESC + "33m"
C_DIM = ESC + "2m"
C_OFF = ESC + "0m"

# pages about what is going away: below the reference pages
DEPRECATED_RE = re.compile(r"(?:^|/)(?:deprecated|removed[-_]features|obsolete|removed)(?:[-_.][\w-]*)?(?:\.md|\.rst|\.txt)?$", re.I)
TRANSLATION_RE = re.compile(
    r"[._-](?:zh|ja|ko|ru|fr|de|es|pt|it|cn|chinese|japanese|korean|russian|french|german|spanish|portuguese)(?:[-_][A-Za-z]{2,4})?\.(?:md|rst|txt|markdown)$"
    r"|/(?:zh|ja|ko|ru)(?:[-_][A-Za-z]{2,4})?/"
    r"|/(?:translations|locale|i18n)/|/(?:zh_CN|zh_TW|ja_JP|ko_KR|it_IT|sp_SP|pt_BR|es_ES|fr_FR|de_DE|ru_RU)/"
    r"|//[^/]+/(?:zh|ja|ko|fr|de|es|pt|ru|it)(?:[-_][a-zA-Z]+)?/")
MARKDOWN_RE = re.compile(r"(\.md|\.markdown|/\.webcache/(?:local/)?[0-9a-f]{64}\.txt)$")
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*)$")
# A line that defines something: an option, a call signature, an RST/Sphinx
# directive, a C macro, a list item that starts with a code span or bold term.
DEF_RES = [
    re.compile(r"^\s{0,12}(?:[-*+]\s+)?[`*]{1,2}([^`*]+)[`*]{1,2}"),
    re.compile(r"^\s{0,12}(-{1,2}[A-Za-z0-9][\w.-]*)"),
    re.compile(r"^\s*\.\.\s+[\w:.-]+::\s*(\S+)"),
    re.compile(r"^\s*#\s*define\s+(\w+)"),
    re.compile(r"^\s{0,4}(?:(?:struct|enum|union|typedef|class|def|fn|pub fn|func|static|extern|inline|const|unsigned|signed|void|int|long|char|bool|u8|u16|u32|u64|size_t)\s+)+\**([A-Za-z_]\w*)\s*\("),
    # name(args) opening a line, but not a bare mention "name()." / "name(),"
    # or a sentence about it ("afl_custom_fuzz() creates additional ...")
    re.compile(r"^\s{0,4}([A-Za-z_][\w.:]*)\s*\((?!\)\s*[.,;:]?\s*$)(?!\)\s+[a-z])"),
    # mdoc / man source: .Nm name, .Fn name, .Fo name, .Dv NAME
    re.compile(r"^\.(?:Nm|Fn|Fo|Dv|Cd|Va)\s+(\S+)"),
    # pod: =item B<name>, =head2 name
    re.compile(r"^=(?:item|head\d)\s+(?:[BCIL]<)?([^>\s]+)"),
    # front matter of reference pages (sdk-api, learn.microsoft): title:, UID:, api_name:
    re.compile(r"^(?:title|UID|uid|api_name)\s*:\s*['\"]?([A-Za-z_][\w.:]*)"),
    # a type defined: "pub enum StyxHook {", "struct foo {", "class Bar:"
    re.compile(r"^\s{0,8}(?:pub(?:\([^)]*\))?\s+)?(?:typedef\s+)?(?:struct|enum|union|class|trait|interface)\s+([A-Za-z_]\w*)\s*(?:[{:(<]|$)"),
    # a kernel command-line parameter's entry ("        pci=option[,option...]  [PCI,EARLY]",
    # "        mce=            [X86-{32,64}]"): name= then its [FLAGS]
    re.compile(r"^\s{0,8}([a-z][\w.\-]*)=\S*\s+\[[A-Z][^\]]*\]"),
    # a C type defined in a man page's SYNOPSIS / DESCRIPTION, indented
    # ("           struct addrinfo {")
    re.compile(r"^\s{0,16}(?:typedef\s+)?(?:struct|union|enum)\s+([A-Za-z_]\w*)\s*\{\s*$"),
    # a list entry naming a code name, then what it is ("- RTC_RD_TIME,
    # RTC_SET_TIME: Read or set the RTC time."; not "* LLMP: A fast ...")
    re.compile(r"^\s{0,12}[-*+]\s+([A-Za-z]\w*_\w+)(?:,\s*[A-Za-z_]\w*)*:\s+\S"),
]
# a line of code or a shell command, not a sentence (body hits only)
CODE_LINE_RE = re.compile(r"^\s*(?:#\s*(?:include|define|if|ifdef|ifndef|endif|import)\b|\$\s|>>>\s|//|/\*|[{}]\s*$)|;\s*(?://.*)?$")
LEAD_MARK_RE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)+")
# a call statement on a line of its own: `monitor_printf(mon, "%s", x);`,
# `DEFINE_PROP_UINT32("acpi-index", PCIDevice, acpi_index, 0),`
CALL_LINE_RE = re.compile(r"^\s*(?:[\w.\[\]>*-]+\s*=\s*)?[A-Za-z_][\w.:>-]*\s*\(.*\)\s*[,;{]?\s*$")
FENCED_DEF_RE = re.compile(r"^\s*(?:[a-z][\w.\-]*=\S*\s+\[[A-Z][^\]]*\]|#\s*define\s+\w+(?:\(|\s+\S)|(?:pub\s+)?(?:typedef\s+)?(?:struct|enum|union|class|trait)\s+\w+\s*\{?\s*$)")
CHANGELOG_RE = re.compile(r"(?i)^(?:change[-_ ]?log|changes|news|history|release[-_ ]?notes)(?:[-_.]?\d[\w.-]*)?\.(?:md|rst|txt|markdown)$|^(?:CHANGELOG|ChangeLog|NEWS|CHANGES)$")
MEMBER_KIND_RE = re.compile(r"(?:^|:)(?:method|tymethod|field|structfield|variant|associatedtype|associatedconstant|attribute|member)$")
NEWS_TITLE_RE = re.compile(r"(?i)\b(?:NEWS|release notes|change ?log|changes)\b")
MAINTAINERS_RE = re.compile(r"(?i)^maintainers(?:\.(?:md|rst|txt))?$")
JOIN_RE = re.compile(r"[A-Za-z]{2,} [A-Za-z]{2,}")
PROSE_AFTER_RE = re.compile(r"\s+[a-z]+\s+\S+\s+\S")
# (a destination may hold one level of parentheses and a title:
# "[launch](#launch(ghidra.GhidraApplicationLayout,java.lang.String%5B%5D))")
LINK_RE = re.compile(r"\[([^\]]*)\]\((?:[^()\s]|\([^()]*\))*(?:\s+\"[^\"]*\")?\)")
ROLE_RE = re.compile(r":[a-z][\w:+-]*:`")
ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!<>|~$^=&])")
WS_RE = re.compile(r"\s+")


def natural_key(v):
    if v in ("master", "main", "latest", "stable"):
        return (math.inf,)
    return tuple(int(n) for n in re.findall(r"\d+", v)) or (-1,)


def unescape_md(text):
    """Markdown's backslash escapes removed (Command.\\_\\_init\\_\\_ ->
    Command.__init__), outside code spans only: a backslash inside `...`
    is the author's (a C string, a regex, a path) and stays."""
    if "\\" not in text:
        return text
    t = text.replace("\\`", "\x00")
    parts = t.split("`")
    for i in range(0, len(parts), 2):
        parts[i] = ESCAPE_RE.sub(r"\1", parts[i])
    return "`".join(parts).replace("\x00", "`")


def clean(text):
    """Text as the reader sees it: no markdown escapes, link targets, roles,
    emphasis or code-span marks."""
    t = unescape_md(text)
    t = LINK_RE.sub(r"\1", t)
    # two code spans that now touch read as one: "`launch``(GhidraApplicationLayout ...)`"
    t = re.sub(r"(?<=[^`\s])``(?=[^`\s])", "", t)
    t = ROLE_RE.sub("`", t)
    # code spans are kept verbatim (`char **argv`); emphasis only outside them
    parts = t.split("`")
    for i in range(0, len(parts), 2):
        parts[i] = parts[i].replace("**", "")
    t = "".join(parts).replace("\u00a0", " ")
    return WS_RE.sub(" ", t).strip()


def py_regex(rust_pat):
    """A ripgrep (Rust regex) pattern from literal_pattern as a Python one."""
    return re.sub(r"\\x\{([0-9a-fA-F]+)\}", lambda m: "\\u%04x" % int(m.group(1), 16), rust_pat)


def _memo_file(path, tag, build):
    """build(path) for a file, kept on disk (marshal) beside the search's
    other caches and rebuilt when the file changes: the titles map and an
    index's per-page counts cost 50-90 ms to parse on every keystroke."""
    import marshal
    import hashlib
    st = os.stat(path)
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nvim", "docs-grep")
    f = os.path.join(d, "memo-%s-%s.marshal" % (tag, hashlib.sha1(path.encode()).hexdigest()[:16]))
    key = (st.st_mtime_ns, st.st_size)
    try:
        with open(f, "rb") as fh:
            k, v = marshal.load(fh)
        if tuple(k) == key:
            return v
    except (OSError, EOFError, ValueError, TypeError):
        pass
    v = build(path)
    try:
        os.makedirs(d, exist_ok=True)
        tmp = "%s.%d" % (f, os.getpid())
        with open(tmp, "wb") as fh:
            marshal.dump((key, v), fh)
        os.replace(tmp, f)
    except (OSError, ValueError):
        pass
    return v


class _SortedTsv:
    """.get(key) over a "key\tf1\tf2[\tf3]" file without parsing it: a
    sorted copy (rebuilt when the file changes), binary-searched through
    mmap. The titles map (80,000 pages) took 60-90 ms to load per keystroke."""

    def __init__(self, path):
        import hashlib
        import mmap
        st = os.stat(path)
        d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nvim", "docs-grep")
        base = os.path.join(d, "memo-sorted-%s" % hashlib.sha1(path.encode()).hexdigest()[:16])
        stamp = "%d:%d" % (st.st_mtime_ns, st.st_size)
        sf = base + ".tsv"
        try:
            with open(base + ".stamp", encoding="utf-8") as fh:
                ok = fh.read() == stamp and os.path.exists(sf)
        except OSError:
            ok = False
        if not ok:
            with open(path, "rb") as fh:
                lines = [ln if ln.endswith(b"\n") else ln + b"\n" for ln in fh if ln.strip()]
            lines.sort()
            os.makedirs(d, exist_ok=True)
            tmp = "%s.%d" % (sf, os.getpid())
            with open(tmp, "wb") as fh:
                fh.writelines(lines)
            os.replace(tmp, sf)
            with open(base + ".stamp.%d" % os.getpid(), "w", encoding="utf-8") as fh:
                fh.write(stamp)
            os.replace(base + ".stamp.%d" % os.getpid(), base + ".stamp")
        self._fh = open(sf, "rb")
        self._mm = mmap.mmap(self._fh.fileno(), 0, access=mmap.ACCESS_READ) if os.path.getsize(sf) else b""
        self._memo = {}

    def _line_at(self, pos):
        mm = self._mm
        a = mm.rfind(b"\n", 0, pos) + 1
        b = mm.find(b"\n", pos)
        return a, (b if b >= 0 else len(mm))

    def get(self, key, default=None):
        if key in self._memo:
            return self._memo[key]
        mm, k = self._mm, key.encode() + b"\t"
        lo, hi = 0, len(mm)
        val = default
        while lo < hi:
            mid = (lo + hi) // 2
            a, b = self._line_at(mid)
            ln = mm[a:b]
            if ln.startswith(k):
                p = ln.decode("utf-8", "replace").split("\t")
                val = (p[1], p[2], p[3] if len(p) > 3 else "") if len(p) >= 3 else default
                break
            if ln < k:
                lo = b + 1
            else:
                hi = a
        self._memo[key] = val
        return val


class Query:
    """The query as typed, matched the way ripgrep matched it: in literal
    mode through the same pattern (markdown escapes, typographic dashes and
    quotes, `--opt` = `-opt`, hyphen = space), case from what was typed."""

    def __init__(self, q, regex):
        self.raw = q
        self.regex = regex
        self.sensitive = is_sensitive(q)
        flags = 0 if self.sensitive else re.IGNORECASE
        self.norm = WS_RE.sub(" ", q).strip()
        self.cmp = self.norm if self.sensitive else self.norm.lower()
        pat = q if regex else py_regex(literal_pattern(self.norm)[0])
        try:
            self.rx = re.compile(pat, flags)
        except re.error:
            self.rx = None

    def low(self, s):
        return s if self.sensitive else s.lower()

    def contains(self, s):
        if self.rx is None:
            return True
        return bool(self.rx.search(s))

    def word(self, s):
        """A match not glued to word characters on either side."""
        if self.rx is None:
            return True
        for m in self.rx.finditer(s):
            a, b = m.start(), m.end()
            left = a == 0 or not (s[a - 1].isalnum() or s[a - 1] == "_") or not (s[a].isalnum() or s[a] == "_")
            right = b >= len(s) or not (s[b].isalnum() or s[b] == "_") or not (s[b - 1].isalnum() or s[b - 1] == "_")
            # (a hyphen joining on to more of a name: "info migrate" is not a
            # whole word of "info migrate-cache-size")
            if right and b + 1 < len(s) and s[b] == "-" and s[b + 1].isalnum() and (s[b - 1].isalnum() or s[b - 1] == "_"):
                right = False
            if left and right:
                return True
        return False

    def full(self, s):
        return self.rx is not None and self.rx.fullmatch(s.strip()) is not None

    def name_eq(self, name):
        """The query names this identifier: whole name, or its last
        component (ABCMeta.register, std::vec::Vec, struct foo)."""
        if self.regex or not name or self.rx is None:
            return False
        n = name.strip()
        if self.full(n):
            return True
        for sep in ("::", ".", " "):
            if sep in n and self.full(n.rsplit(sep, 1)[1]):
                return True
        # a dotted tail of more than one part: the query `Value.cast` (or
        # `DisassembleInfo.address`) names gdb.Value.cast /
        # gdb.disassembler.DisassembleInfo.address
        for sep in ("::", "."):
            if sep in self.norm:
                parts = n.split(sep)
                for i in range(1, len(parts) - 1):
                    if self.full(sep.join(parts[i:])):
                        return True
        return False

    def grade(self, s):
        """0 exact, 1 starts with, 2 whole word, 3 substring, 4 no match."""
        if not s or self.rx is None:
            return 4
        s = s.strip()
        if self.regex:
            return 3 if self.contains(s) else 4
        if self.full(s):
            return 0
        if self.rx.match(s):
            return 1
        if self.word(s):
            return 2
        if self.contains(s):
            return 3
        return 4


def sig_name(htext):
    """The identifier a signature heading documents: `int qmp_foo(QDict *a)`
    -> qmp_foo; `-enable-kvm` -> -enable-kvm; plain text -> itself."""
    t = re.sub(r"\s*\[source\]\([^)]*\)\s*$", "", htext)
    t = re.sub(r"\s*\{#[^}]*\}\s*$", "", t)
    t = clean(t)
    m = re.match(r"^(?:[\w\s*&<>:,\[\]]*?[\s*&])?([A-Za-z_~][\w.:~]*)\s*(?:\[[^\]]*\])?\(", t)
    if m:
        return t, m.group(1)
    m = re.match(r"^(-{1,2}[\w.-]+)", t)
    if m:
        return t, m.group(1)
    m = re.match(r"^(?:class|struct|enum|union|module|function|macro|type|data|exception)\s+([\w.:]+)", t)
    if m:
        return t, m.group(1)
    # plain text: the name before a separator ("kmalloc — allocate memory",
    # "EventListener: ..."), else the whole heading ("EventListener Tutorial"
    # is no heading OF EventListener)
    m = re.match(r"^(\S+)(?:\s+[\u2014\u2013/-]\s+|:\s+|,\s+)", t)
    if m:
        return t, m.group(1)
    return t, t


class Lib:
    """Lazy lookups into the library: page titles, the render registry, the
    on-the-fly indexes, the site indexes, file sizes."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.frozen = ctx.get("frozen_root", "")
        self.data = ctx.get("data_root", "")
        self.fly = ctx.get("fly_dir", "")
        self.webcache = os.path.join(self.data, ".webcache")
        self._titles = None
        self._rendered = None
        self._fly = {}
        self._site = {}
        self._size = {}
        self._first = {}
        self._fence = {}
        self._apidoc = {}
        self.scope_shas = None
        sf = ctx.get("scope_shas")
        if sf:
            try:
                with open(sf, encoding="utf-8") as fh:
                    self.scope_shas = {ln.strip() for ln in fh if ln.strip()}
            except OSError:
                self.scope_shas = set()

    def titles(self):
        if self._titles is None:
            def build(path):
                m = {}
                with open(path, encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        p = ln.rstrip("\n").split("\t")
                        if len(p) >= 3:
                            m[p[0]] = (p[1], p[2], p[3] if len(p) > 3 else "")
                return m
            try:
                self._titles = _SortedTsv(self.ctx["map"])
            except (OSError, KeyError, ValueError):
                try:
                    self._titles = build(self.ctx["map"])
                except (OSError, KeyError):
                    self._titles = {}
        return self._titles

    def conv_map(self):
        """converted copy (.convcache/<key>.md) -> its source file."""
        if getattr(self, "_conv", None) is None:
            m = {}
            f = self.ctx.get("conv_map")
            if f:
                try:
                    with open(f, encoding="utf-8", errors="replace") as fh:
                        for ln in fh:
                            p = ln.rstrip("\n").split("\t")
                            if len(p) == 2:
                                m[p[0]] = p[1]
                except OSError:
                    pass
            self._conv = m
        return self._conv

    def man_index(self):
        """data/man/index.tsv: path under data/man -> (tree, section, name,
        NAME line). Empty when the man pages are not pre-rendered."""
        if getattr(self, "_man", None) is None:
            m = {}
            self._man_alias_files = {}
            try:
                with open(os.path.join(self.data, "man", "index.tsv"), encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        p = ln.rstrip("\n").split("\t")
                        if len(p) >= 5:
                            # (alias rows name the page they repeat: the page's own row
                            # wins; column 6 says which, when the index has it)
                            if len(p) >= 6 and p[5] == "alias":
                                # the alias's own file (man2/epoll_pwait.2.txt) is that page
                                d = os.path.dirname(p[4])
                                self._man_alias_files["%s/%s.%s.txt" % (d, p[2], p[1])] = p[4]
                                if p[4] in m:
                                    continue
                            m[p[4]] = (p[0], p[1], p[2], p[3])
            except OSError:
                pass
            self._man = m
        return self._man

    def man_canonical(self, path):
        """The page an alias page repeats (same tree, section and NAME line):
        the one whose own name the NAME line lists first."""
        if getattr(self, "_man_canon", None) is None:
            groups = {}
            for rel, (tree, sec, name, nameline) in self.man_index().items():
                if nameline:
                    # (mmap64(3) repeats mmap(2): the same NAME line in another section)
                    groups.setdefault((tree, nameline), []).append((rel, name, sec))
            canon = {}
            for (tree, nameline), rels in groups.items():
                if len(rels) < 2:
                    continue
                first = nameline.split(" - ", 1)[0].split(" \u2014 ", 1)[0].split(",")[0].strip()
                rels.sort(key=lambda x: (x[1] != first, x[2], x[0]))
                main = rels[0][0]
                for r, _, _ in rels:
                    canon[r] = main
            self._man_canon = canon
        mandir = self.data + "/man/"
        rel = path[len(mandir):] if path.startswith(mandir) else None
        if rel and rel not in self.man_index():
            rel = self._man_alias_files.get(rel, rel)
        c = rel and (self._man_canon.get(rel) or rel)
        return mandir + c if c else path

    def scope_titles(self):
        """sha -> (set, title, url) for the set being searched: a page two
        sets share is labelled with the scoped set and its own title."""
        if getattr(self, "_scope_titles", None) is None:
            m = {}
            f = self.ctx.get("scope_map")
            if f:
                try:
                    with open(f, encoding="utf-8", errors="replace") as fh:
                        for ln in fh:
                            p = ln.rstrip("\n").split("\t")
                            if len(p) >= 3:
                                m[p[0]] = (p[1], p[2], p[3] if len(p) > 3 else "")
                except OSError:
                    pass
            self._scope_titles = m
        return self._scope_titles

    def rendered(self):
        if self._rendered is None:
            m = {}
            for d in (self.webcache, os.path.join(self.webcache, "local")):
                try:
                    with open(os.path.join(d, "rendered.tsv"), encoding="utf-8", errors="replace") as fh:
                        for ln in fh:
                            p = ln.rstrip("\n").split("\t")
                            if len(p) >= 4 and re.fullmatch(r"[0-9a-f]+", p[0]):
                                m[p[0]] = {"ft": p[1], "title": p[2], "key": p[3], "set": p[4] if len(p) > 4 else ""}
                except OSError:
                    pass
            self._rendered = m
        return self._rendered

    def fly_rows(self, slug):
        if slug not in self._fly:
            rows = []
            try:
                with open(os.path.join(self.fly, slug + ".tsv"), encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        p = ln.rstrip("\n").split("\t")
                        rows.append(p if len(p) >= 5 else None)
            except OSError:
                pass
            self._fly[slug] = rows
        return self._fly[slug]

    def site_title(self, site, rel):
        """The page's title from the site index; when the index gives one
        title to many pages (the kernel's 3,950 "The Linux Kernel" rows),
        the page's own first heading instead."""
        if site not in self._site:
            m, count = {}, {}
            try:
                with open(os.path.join(site, "index.tsv"), encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        p = ln.rstrip("\n").split("\t")
                        if len(p) >= 3:
                            m.setdefault(p[2], p[1])
                            count[p[1]] = count.get(p[1], 0) + 1
            except OSError:
                pass
            self._site[site] = (m, count)
        m, count = self._site[site]
        t = m.get(rel)
        if t and "  (" in t:
            t = t.split("  (", 1)[0]  # api/ titles list the page's names after the header
        if t is not None and count.get(t, 0) > 3:
            h = self.first_line(os.path.join(site, rel))
            return h if h and h != "cached page" else t
        return t

    def size(self, path):
        s = self._size.get(path)
        if s is None:
            try:
                s = os.path.getsize(path)
            except OSError:
                s = 0
            self._size[path] = s
        return s

    def fenced(self, path):
        """Line numbers (1-based) inside fenced code blocks of a markdown
        page: a `# comment` there is not a heading, a call there is not a
        definition."""
        if path not in self._fence:
            inside, marker, lines = False, "", set()
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    for i, ln in enumerate(fh, 1):
                        m = FENCE_RE.match(ln)
                        rest = ln[m.end():].strip() if m else ""
                        # (CommonMark: "```x``` y" opening a line is a code span,
                        # not a fence; a closing fence has nothing after it)
                        if m and not inside and m.group(1)[0] == "`" and "`" in rest:
                            m = None
                        if m and inside and (m.group(1)[0] != marker[0] or len(m.group(1)) < len(marker) or rest):
                            m = None
                        if m:
                            if inside:
                                inside = False
                            else:
                                inside, marker = True, m.group(1)
                            lines.add(i)
                        elif inside:
                            lines.add(i)
            except OSError:
                pass
            self._fence[path] = lines
        return self._fence[path]

    def page_symbol_count(self, symf, where):
        """How many index rows of `symf` point into page `where` (its API's size)."""
        cache = self.__dict__.setdefault("_pagecount", {})
        if symf not in cache:
            def build(path):
                counts = collections.Counter()
                with open(path, encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        p = ln.split("\t")
                        if len(p) >= 3:
                            counts[p[2]] += 1
                return dict(counts)
            try:
                cache[symf] = _memo_file(symf, "pagecount", build)
            except OSError:
                cache[symf] = {}
        return cache[symf].get(where, 0)

    def api_entry_documented(self, path, lnum):
        """Whether a generated API page's entry at `lnum` says more than its
        declaration: a doc comment (prose before the next heading) or a
        definition with a body (a struct's fields). A bare prototype, a
        macro's one-line expansion or an enumerator inside its enum does not.
        A bare prototype or an enumerator inside its enum's listing does not."""
        key = (path, lnum)
        if key not in self._apidoc:
            doc = False
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    lines = fh.read().split("\n")
            except OSError:
                lines = []
            if 0 < lnum <= len(lines) and HEADING_RE.match(lines[lnum - 1]):
                inside, code, braces = False, 0, False
                for ln in lines[lnum:lnum + 400]:
                    if FENCE_RE.match(ln):
                        inside = not inside
                        continue
                    if inside:
                        code += 1
                        braces = braces or "{" in ln
                        continue
                    t = ln.strip()
                    if HEADING_RE.match(ln):
                        break
                    if t and not re.match(r"^\[source\]\(", t):
                        doc = True
                        break
                doc = doc or braces
            self._apidoc[key] = doc
        return self._apidoc[key]

    def points_elsewhere(self, path, lnum):
        """The entry at `lnum` (a term ending in ":") is described, within its
        next few lines, by a link to another page ("See [X](x.md)")."""
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for i, ln in enumerate(fh, 1):
                    if i <= lnum:
                        continue
                    t = ln.strip(" >\t\n")
                    if not t:
                        if i > lnum + 6:
                            break
                        continue
                    if t.rstrip().endswith(":") and i > lnum + 1:
                        break  # the next entry
                    if re.search(r"\bSee\b[^.]*\]\([^)#]+\.(?:md|html|rst)\b", t):
                        return True
                    if i > lnum + 6:
                        break
        except OSError:
            pass
        return False

    def first_line(self, path):
        if path not in self._first:
            t = ""
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    t = fh.readline()
            except OSError:
                pass
            t = re.sub(r"^#+\s*", "", t.strip())
            t = re.sub(r"\s\s+.*$", "", t)
            self._first[path] = t or "cached page"
        return self._first[path]

    def webcache_file(self, sha):
        for root in (self.frozen, self.data):
            p = os.path.join(root, ".webcache", sha + ".txt")
            if os.path.exists(p):
                return p
        return None

    def render_cache(self, key):
        local = re.match(r"^(man|pydoc|nbsd|gcc):", key)
        import hashlib
        h = hashlib.sha256(key.encode()).hexdigest()
        return os.path.join(self.webcache, "local", h + ".txt") if local else os.path.join(self.webcache, h + ".txt")

    def label(self, path):
        """label_uncached, memoised per path (called once per hit line)."""
        memo = self.__dict__.setdefault("_labels", {})
        r = memo.get(path)
        if r is None:
            r = memo[path] = self.label_uncached(path)
        return r

    def label_uncached(self, path):
        """[set] rest for a stored file, plus (provider, version) and the page
        title when the set's index names it."""
        d, f = self.data + "/", self.frozen + "/"
        src = os.path.dirname(self.data) + "/src/"
        if path.startswith(src):
            # a source tree (ctrl-s, Explore source): "[qemu src v11.1.4] plugins/api.c"
            m = re.match(r"^([^/]+)/([^/]+)/(.*)$", path[len(src):])
            if m:
                prov, ver, rest = m.groups()
                return "[%s src %s]" % (prov, ver), rest, None, prov, ver
        if path.startswith(d):
            m = re.match(r"^([^/]+)/([^/]+)/(.*)$", path[len(d):])
            if m:
                prov, ver, rest = m.groups()
                title = None
                if rest.startswith("site/"):
                    rest = rest[5:]
                    title = self.site_title(os.path.join(self.data, prov, ver, "site"), rest)
                elif rest.startswith("api/"):
                    # the generated API reference: "[linux v7.2] api/include/linux/fs.h"
                    t = self.site_title(os.path.join(self.data, prov, ver, "api"), rest[4:])
                    title = ("api/" + t) if t else None
                return "[%s %s]" % (prov, ver), rest, title, prov, ver
        elif path.startswith(f):
            rest = path[len(f):]
            m = re.match(r"^books/[^/]+/([^/]+)/(.*)$", rest) or re.match(r"^rust/([^/]+)/src/(.*)$", rest)
            if m:
                return "[%s]" % m.group(1), m.group(2), None, m.group(1), ""
            m = re.match(r"^([^/]+)/(.*)$", rest)
            if m:
                return "[%s]" % m.group(1), m.group(2), None, m.group(1), ""
        return "", path, None, "", ""


class Hit:
    __slots__ = ("kind", "path", "lnum", "col", "provider", "title", "text", "exact",
                 "label", "tier", "sub", "group", "prov", "ver", "trans", "count", "name", "aux", "tmatch",
                 "sym", "kindname", "casefit", "conv")

    def __init__(self, **kw):
        self.count = 1
        self.name = ""
        self.prov = self.ver = ""
        self.trans = 0
        self.exact = 0
        self.aux = 0
        self.tmatch = 1
        self.sym = ""
        self.kindname = ""
        self.casefit = 0
        self.conv = False
        self.provider = self.title = ""
        for k, v in kw.items():
            setattr(self, k, v)


# A line that may be a heading or a definition (cheap test first: most hits
# are prose, and the full classification of every one of thousands of prose
# lines was most of the search's time).
STRUCT_RE = re.compile(
    r"^\s{0,12}(?:[#`*=.]|[-*+]\s+[`*]|[-*+]\s+[A-Za-z_]\w*(?:,\s*[A-Za-z_]\w*)*:\s|-{1,2}[A-Za-z0-9]|(?:title|UID|uid|api_name)\s*:"
    r"|[a-z][\w.\-]*=\S*\s+\[[A-Z]|[A-Za-z_][\w.:]*\s*\(|(?:struct|enum|union|typedef|class|def|fn|pub|func|static|extern|inline|const"
    r"|unsigned|signed|void|int|long|char|bool|u8|u16|u32|u64|size_t)\s)")
@functools.lru_cache(maxsize=None)
def path_webcache(path):
    return re.search(r"/\.webcache/(?:(local)/)?([0-9a-f]{64})\.txt$", path)


@functools.lru_cache(maxsize=None)
def path_trans(path):
    return 1 if (TRANSLATION_RE.search(path) or DEPRECATED_RE.search(path)) else 0


@functools.lru_cache(maxsize=None)
def path_netbsd(data, path):
    return re.match(re.escape(data) + r"/netbsd/[^/]+/man/(man\w+)/([^/]+)$", path)


# a parameter list that declares (a type and a name: "struct device *dev",
# "const char *s", "u64 flags", "void") rather than passes values
PROTO_ARGS_RE = re.compile(r"\(\s*(?:void\s*\)|(?:const\s+|struct\s+|unsigned\s+|enum\s+)*[A-Za-z_]\w*[\s*&]+[A-Za-z_*]\w*)")
# a man page's tagged term: alone on its line, indented as a definition list
# term ("       MAP_ANONYMOUS", "       SO_REUSEPORT (since Linux 3.9)")
MAN_TERM_RE = re.compile(r"^ {3,8}[A-Za-z_][\w.]*(?:\s*\([^)]{0,40}\)|,\s*[A-Za-z_][\w., ]*)?\s*$")
# a C identifier as typed: with an underscore or in capitals (SO_REUSEPORT, epoll_wait)
C_NAME_RE = re.compile(r"(?=[A-Za-z0-9_]*(?:_|^[A-Z0-9]+$))[A-Za-z_][A-Za-z0-9_]*")
def man_file_name(path, name, sec):
    """(name, section) of a rendered man page from its file: dlopen.3.txt ->
    (dlopen, 3), pthread_mutex_lock.3posix.txt -> (pthread_mutex_lock, 3posix)."""
    m = re.match(r"^(.+)\.(\d\w*)\.txt$", os.path.basename(path))
    return (m.group(1), m.group(2)) if m else (name, sec)


# what may stand before a listed item: indentation, quote marks, a bullet, a code mark
BARE_ITEM_RE = re.compile(r"^[\s>]*(?:[-*+]\s+|\d+\.\s+)?[`*]*|[`*]+(?=\s|$)")
@functools.lru_cache(maxsize=None)
def title_initials(title):
    """qemu machine protocol specification -> qmps (capitalised words only)."""
    return "".join(w[0] for w in re.findall(r"\b[A-Z][A-Za-z0-9]*", title)).lower()


# sets that carry another set's documentation again (a downstream fork):
# their copies rank after the original's pages
FORK_SETS = {"android-kernel"}
LAZY = 1  # a prose hit's sub-grade, computed for the row that represents its page


def title_grade(q, title):
    memo = q.__dict__.setdefault("_tg", {})
    g = memo.get(title)
    if g is None:
        g = memo[title] = q.grade(title) if title else 4
    return g


def lead_grade(q, ct):
    """-1 a line that opens with it ("- args.filename accesses the args
    struct"): about it; 0 a whole-word mention; 1 inside a longer word."""
    if not q.word(ct):
        return 1
    lead = LEAD_MARK_RE.sub("", ct)
    if lead == ct.lstrip():
        return 0  # (only a list item: "qemu-img create x.img" is a command line)
    m = q.rx.match(lead) if q.rx is not None else None
    # (the subject of its sentence: "args.filename accesses ...", not
    # "bpf-linker, and ..." or "bpf-linker: cargo install ...")
    return -1 if (m and re.match(r"\s+[a-z]", lead[m.end():])) else 0


def classify(q, text, title):
    """(tier, sub, aux) of an ordinary text hit; aux orders hits of one
    grade: a top-level, short heading before a deep, long one."""
    bare = BARE_ITEM_RE.sub("", text).strip() if (" " in q.norm or q.norm.startswith("-")) else ""
    if bare and "*" not in bare and len(bare) <= len(q.norm) + 40 and q.full(bare.split(" [")[0].split(" <")[0].rstrip(":")):
        # (not a C parameter in a kernel-doc list, "- Error **errp")
        # a line that is the name itself (a list item "> - info mtree", a
        # term "info mtree [-f|-d]"): where a command is listed, not prose
        return 2, 0, len(bare)
    if not STRUCT_RE.match(text):
        # prose: tier from the page title only; the word grade is computed
        # later for the one row that stands for the page (rank: lazy_sub)
        return (3 if title_grade(q, title) < 4 else 4), LAZY, -1
    m = HEADING_RE.match(text)
    if m:
        full, name = sig_name(m.group(2))
        # an attribute heading "NAME = VALUE" ("### signed = True") that has
        # the query only in its value: not a heading about it
        av = re.match(r"^((?:\w+\s+)?[\w.:]+)\s*(?::[^=(]*)?=\s*(.+)$", full)
        if av and q.rx is not None and not q.regex and not q.contains(av.group(1)) and q.contains(av.group(2)):
            return 4, 2, len(m.group(1)) * 1000 + len(full)
        if av and " " not in av.group(1).strip():
            name = av.group(1).strip()  # ("Xor = 64": the attribute Xor)
            if not q.sensitive and re.fullmatch(r"[a-z_][a-z0-9_]*", q.norm or "") \
                    and name.split(".")[-1] != q.norm and name.split(".")[-1].lower() == q.norm:
                return 3.5, 0.9, len(m.group(1)) * 1000 + len(full)  # (an attribute of another case)
        sig = name != full and re.search(re.escape(name) + r"\s*(?:\[[^\]]*\])?\(", full) is not None \
            and q.rx is not None and not q.regex
        par = re.search(r"\(([^()]*)\)", full)
        if sig and par and q.full(par.group(1).strip()):
            sig = False  # ("Low Level Message Passing (LLMP)": a title with its acronym)
        if sig and q.rx is not None and (q.full(full) or (
                re.sub(r"\s+", "", q.norm).lower().startswith(re.sub(r"\s+", "", name).lower() + "(")
                and q.grade(full) <= 2)):
            # the signature typed, whole or its start ("propagate(flag=['_noarg_'])",
            # "from_string(source: str | ..."): that heading
            return 1, 0 if q.full(full) else 1, len(m.group(1)) * 1000 + len(full)
        if sig and not q.name_eq(name) and q.grade(name) >= 3:
            # a signature heading that has it only among its parameters
            # (`bool qdev_realize(DeviceState *dev, ..., Error **errp)` for
            # "Error **errp", `int kunit_platform_driver_register(..., struct
            # platform_driver *drv)`): a use of it, not where it is documented
            return 4, 2, len(m.group(1)) * 1000 + len(full)
        # (a signature heading is graded by the name it declares, not by the
        # parameters that follow it)
        g = q.grade(name) if sig else min(q.grade(full), q.grade(name) if name != full else 4)
        cont = q.rx.match(name) if q.rx is not None else None
        rest_ = name[cont.end():] if cont else ""
        if g == 1 and re.fullmatch(r"[A-Za-z_]\w*", q.norm or "") and not q.name_eq(name) and cont \
                and re.match(r"\w", rest_[:1]) and not re.fullmatch(r"e?s", rest_.split()[0] if rest_.split() else ""):
            # a longer identifier it begins (copy_to_user_nofault for
            # copy_to_user): a related name, after the exact definitions and
            # the generated reference's entry, before mere mentions
            return 4, -0.5, len(m.group(1)) * 1000 + len(full)
        if q.name_eq(name):
            g = min(g, 0)
        if g < 3:
            return 1, g, len(m.group(1)) * 1000 + len(full)
        if g == 3 or q.contains(full):
            # only inside a longer name (i3c_master_dma_map_single for
            # dma_map_single): a related item, after the prose that names it
            return 4, 2, len(m.group(1)) * 1000 + len(full)
    for rx in DEF_RES:
        m = rx.match(text)
        if m and rx is DEF_RES[5] and text.rstrip().endswith(";") and q.name_eq(clean(m.group(1))):
            # `printf("%s is sleeping.\n", comm);` is a call, not where printf
            # is defined: a use in code, after the sentences that mention it
            return 4, 1, 0
        if m and rx is DEF_RES[0] and (PROSE_AFTER_RE.match(text[m.end():])
                                       or re.match(r"[).,;]", text[m.end():].lstrip(" "))):
            # (or one that ends a clause: "`__AFL_LOOP()`), you can run ...",
            # "`__AFL_LOOP()`." is a mention, not a term)
            # a wrapped sentence that happens to start with a code span
            # ("``vmlinux.h`` in your BPF program eliminates ..."), not a term
            break
        if m:
            name = clean(m.group(1))
            if q.name_eq(name) or q.name_eq(name.split("(")[0].strip()) or q.name_eq(name + "="):
                return 2, 0, len(name)
            g = q.grade(name)
            cont = q.rx.match(name) if (g == 1 and q.rx is not None) else None
            if cont and re.fullmatch(r"[A-Za-z_]\w*", q.norm or "") and re.match(r"\w", name[cont.end():][:1]) \
                    and not re.fullmatch(r"e?s", (name[cont.end():].split() or [""])[0]):
                # a longer identifier it begins, as a term (a parameter list's
                # "- **true_set** (frozenset)" for true): a related name, ranked
                # as the heading of one is - after the exact definitions and
                # the generated reference's entry, before mere mentions
                return 4, -0.5, len(name)
            if g <= 1:
                return 2, g, len(name)
            break
    ct = clean(text)
    tg = title_grade(q, title)
    w = lead_grade(q, ct)
    if tg < 4:
        return 3, (0 if tg == 0 else 1) * 3 + w + 1, 0
    return 4, w, 0


def snippet(text):
    """The line's text, at most 200 characters: around the match when it
    lies further in (vfio_intx_update at column 394 of a paragraph)."""
    t = text.replace("\t", " ").strip()
    if len(t) <= 200:
        return t
    i = t.lower().find(ROW_QUERY.lower()) if ROW_QUERY else -1
    if i < 0 and ROW_QUERY:
        w = ROW_QUERY.split()
        i = t.lower().find(max(w, key=len).lower()) if w else -1
    if i + len(ROW_QUERY) > 190:
        start = max(0, i - 60)
        return "…" + t[start:start + 199] + ("…" if start + 199 < len(t) else "")
    return t[:200] + "…"


def parse(lib, q, raw, prev):
    """One rg line -> Hit, or None (dropped), or a str (message)."""
    parts = raw.split(SEP, 3)
    if len(parts) != 4:
        if "(os error 2)" in raw or "(os error 13)" in raw:
            return None  # a file that vanished / is unreadable mid-walk (a build writing)
        return raw
    path, lnum, col, text = parts
    if not (lnum.isdigit() and col.isdigit()):
        return None
    lnum, col = int(lnum), int(col)
    # a multiline match prints the lines it spans: keep its first line only
    if prev and prev[0] == path and lnum == prev[1] + 1 and not q.contains(clean(text)) \
            and not q.contains(text):
        return None
    base = os.path.basename(path)
    sha = None
    mm = path_webcache(path)
    if not mm and lib.scope_shas is not None and "/.webcache/" in path:
        # a side file of the page cache (<sha>.sym, .anc) found while a scoped
        # search reads the whole .webcache: not a page of the set
        return None
    if mm:
        sha = mm.group(2)
        if lib.scope_shas is not None and sha not in lib.scope_shas:
            return None
    # an on-the-fly provider's index: line N is row N
    if lib.fly and path.startswith(lib.fly + "/") and base.endswith(".txt"):
        slug = base[:-4]
        rows = lib.fly_rows(slug)
        r = rows[lnum - 1] if 0 < lnum <= len(rows) else None
        if not r:
            return None
        title, key, ft, cmd, setname = r[:5]
        if (setname.startswith("man ") or setname == "binutils") and lib.man_index():
            return None  # the pre-rendered man pages (data/man) answer for these
        label = text.strip()
        name = re.split(r"\s+-\s+|\(", label, maxsplit=1)[0].strip()
        tier, sub = (0, 0) if q.name_eq(name) else (2, min(q.grade(name), 3))
        cf = lib.render_cache(key)
        kind = "r" if os.path.exists(cf) else "y"
        return Hit(kind=kind, path=cf if kind == "r" else path, lnum=1 if kind == "r" else lnum, col=1,
                   title=title, provider=setname, text="", exact=1, label="[%s] %s" % (setname, label),
                   tier=tier, sub=sub, group=None, name=C_DIM + "(index entry)" + C_OFF, aux=len(name))
    if base == "index.tsv" and path == lib.data + "/man/index.tsv":
        # a pre-rendered man page's index row: tree, section, name, NAME line, path
        p = text.split("\t")
        if len(p) < 5 or not q.contains(p[2]):
            return None
        tree, sec, name, rel = p[0], p[1], p[2], p[4]
        tier, sub = (0, 0) if q.full(name) else (2, min(q.grade(name), 3))
        if tier == 2 and sub >= 2:
            tier = 4
        return Hit(kind="m", path=os.path.join(lib.data, "man", rel), lnum=1, col=1, text="", exact=1,
                   title="%s(%s)" % (name, sec), provider="man " + tree, label="[man %s] %s(%s)" % (tree, name, sec),
                   tier=tier, sub=sub, aux=len(name), group=None, prov="man",
                   name="%s  %s(man %s)%s" % (name, C_API, sec, C_OFF), sym=name, kindname="man " + sec,
                   casefit=0 if q.raw in name else 1)
    if base == "symbols.tsv":
        p = text.split("\t")
        if len(p) < 4 or not p[3].strip().isdigit() or p[1] == "c:functionParam":
            return None
        sym, kindname, where, sl = p[0], p[1], p[2], int(p[3])
        if not lib.ctx.get("translations") and TRANSLATION_RE.search("/" + where):
            return None  # translations are hidden unless ctrl-t
        loose = getattr(q, "loose_ns", None)
        if not q.contains(sym) and not (loose and loose.search(sym)):
            return None  # the hit was in the kind / url column
        if kindname == "man:option" and not q.norm.startswith("-"):
            return None  # 58,000 man-page options: only for a query that is one
        if kindname.endswith(":label") or kindname.endswith(":doc") or kindname == "std:term":
            # a section label ("...:remove the struct file_operations"): its last
            # word is no name of its own
            tier, sub = (0, 0) if q.full(sym) else (2, min(q.grade(sym), 3))
        elif loose is not None and not q.contains(sym) and loose.search(sym):
            # the name through a re-export path (claripy.SI is
            # angr.rustylib.claripy.ast.bv.SI): its definition
            tier, sub = 0, 0.8
        else:
            tier, sub = (0, 0) if q.name_eq(sym) else (2, min(q.grade(sym), 3))
            if tier == 2 and sub == 1 and re.fullmatch(r"[A-Za-z_]\w*", q.norm or "") and \
                    re.match(re.escape(q.norm) + r"\w", sym.split("::")[-1].split(".")[-1], 0 if q.sensitive else re.I):
                # (platform_driver_unregister for platform_driver, address_space_unmap
                # for addr, Appendix for append: a longer name)
                tier, sub = 4, -0.5
            if tier == 0 and kindname.endswith(":envvar"):
                sub += 0.1  # (CMAKE_BUILD_TYPE: the CMake variable before the environment variable)
            if tier == 0 and not q.full(sym):
                sub = 1  # only the last component (angr's ...pthread.pthread_mutex_lock)
                if not q.regex and not SYMBOL_VIEW and re.fullmatch(r"[a-z]+", q.norm):
                    # a plain word ("objective"): a member of that name
                    # (StdFuzzer::objective) after the docs' headings named so or
                    # starting so, before headings that merely contain the word
                    tier, sub = 1, 1.5
            elif tier == 0 and MEMBER_KIND_RE.search(kindname) and not kindname.startswith("rust:") \
                    and not re.search(r"\.|::", sym) and not q.regex and not SYMBOL_VIEW \
                    and re.fullmatch(r"[a-z]+", q.norm or ""):
                # a member's bare copy (qemu_sitesyms: "icount" beside
                # SnapshotInfo.icount, ReplayInfo.icount): one of many fields of
                # that name, ranked as its owner-qualified row is - after the
                # docs' headings and pages about the word (TCG Instruction
                # Counting for icount). (Rust's bare members: below.) A hair
                # after it, so the place shows the owner-qualified name.
                tier, sub = 1, 1.51
        if tier == 2 and sub >= 2:
            tier = 4  # the query inside a longer name: a related item, not the answer
        if tier == 2 and "/api/" in path:
            # (a generated reference's related names: after the docs' headings
            # and after the exact name, wherever that one is placed)
            tier, sub = 4, max(sub, 2)
        if tier == 0 and not q.sensitive and q.norm not in (sym, re.split(r"::|\.", sym)[-1]):
            # the name only in another case (SCHED_EXT for sched_ext): below a
            # page named exactly so, still above any heading that contains it
            # (but after the headings that start with it: QMP Index for qmp)
            tier, sub = 1, 1
            if re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+", q.norm) and re.fullmatch(r"[A-Z][A-Z0-9_]+", sym.split(".")[-1]):
                # (a lowercase C name and a capitalised constant or environment
                # variable of that spelling - afl_dump_pc_map / AFL_DUMP_PC_MAP:
                # another thing; after the definitions named as typed)
                tier, sub = 3.5, 0.9
        last = re.split(r"::|\.", sym)[-1]
        if tier <= 1 and not q.sensitive and re.fullmatch(r"[a-z_][a-z0-9_]*", q.norm or "") and last != q.norm \
                and last.lower() == q.norm and MEMBER_KIND_RE.search(kindname or ""):
            # a member of another case (ArithmeticExpression.Xor for xor): a
            # different thing of that spelling, after the definitions named
            # as typed (claripy's xor) and the docs' own headings
            tier, sub = 3.5, 0.9
        dirp = os.path.dirname(path)
        if os.path.basename(dirp) == "pydoc-names":
            # pydoc's name index (every module of every Python package): the
            # page, rendered or still to be made when it is opened (kind z)
            m = pydoc_module(dirp, os.path.basename(where)[:-4])
            if not m:
                return None
            _n, mod, key, title, sha = m[:5]
            anchor = p[4].strip() if len(p) > 4 and p[4].strip() else sym  # (a re-export: its own place)
            cf = os.path.normpath(os.path.join(dirp, where))
            if os.path.exists(cf):
                ln = pydoc_anchor(cf, anchor) or 1
                return Hit(kind="r", path=cf, lnum=ln, col=1, text="", exact=1, provider="pydoc", title=title,
                           label="[pydoc] %s" % title, tier=tier, sub=sub, aux=len(sym), group=None, prov="pydoc",
                           name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                           sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
            return Hit(kind="z", path=cf, lnum=1, col=1, text="pydoc:@%s#%s" % (_n, anchor), exact=1, provider="pydoc",
                       title=title, label="[pydoc] %s" % title, tier=tier, sub=sub, aux=len(sym), group=None,
                       prov="pydoc", name="%s  %s(%s, API index, not rendered yet)%s" % (sym, C_API, kindname, C_OFF),
                       sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
        if not re.match(r"https?://", where) and dirp == lib.data + "/man":
            # the man pages' own index (every NAME-line name, alias, tagged term)
            mp = lib.man_canonical(os.path.join(dirp, where))
            fname, fsec = man_file_name(mp, "", "")
            if kindname in ("man:field", "man:option") and tier == 0:
                sub = max(sub, 2)  # a name a page lists or tags, after the page that documents it
            info = lib.man_index().get(mp[len(dirp) + 1:]) or ("", "", sym, "")
            mtitle = "%s(%s)" % (fname, fsec) if fname else os.path.basename(where)
            return Hit(kind="m", path=mp, lnum=sl, col=1, text="", exact=1, title=mtitle,
                       trans=0.3 if ("posix" in info[1] or info[1].endswith("p")) else 0,
                       provider="man " + info[0], label="[man %s] %s" % (info[0], mtitle), tier=tier, sub=sub,
                       aux=len(sym), group=None, prov="man",
                       name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                       sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
        if not re.match(r"https?://", where) and re.fullmatch(r"[0-9a-f]{64}\.txt", where) \
                and os.path.basename(dirp) == "local" and lib.rendered().get(where[:-4]):
            # a page rendered on the fly with an index of its names (pydoc's)
            r = lib.rendered()[where[:-4]]
            setname = r["set"] or "rendered"
            return Hit(kind="r", path=os.path.join(dirp, where), lnum=sl, col=1, text="", exact=1,
                       provider=setname, title=r["title"], label="[%s] %s" % (setname, r["title"]),
                       tier=tier, sub=sub, aux=len(sym), group=None, prov=setname,
                       name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                       sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
        if not re.match(r"https?://", where) and where.startswith("../") and not lib.ctx.get("source") \
                and "/src/" in os.path.normpath(os.path.join(dirp, where)) \
                and not os.path.normpath(os.path.join(dirp, where)).startswith(os.path.dirname(dirp.rstrip("/")) + "/"):
            # an index row pointing into the source checkout (afl-cmin -A in
            # src/aflpp/.../afl-cmin.bash): source, shown with ctrl-s only
            return None
        if not re.match(r"https?://", where):  # rows naming pages beside the index
            lab, rest, title, prov, ver = lib.label(os.path.join(dirp, where))
            # (a generated API page's index row after the hand-written docs' own
            # row: the page about KF_ACQUIRE, its "### KF_ACQUIRE flag" heading or
            # the page titled for BPF_MAP_TYPE_PERCPU_HASH, before btf.h's entry;
            # still above every page that only mentions the name)
            if "/api/" in path and tier <= 1 and (kindname.startswith(("c:", "rust:", "py:")) or kindname == "env"):
                tier = 3
                bare_decl = not lib.api_entry_documented(os.path.join(dirp, where), sl)
                if bare_decl and kindname == "c:function":
                    # a function's bare prototype (copy_to_user in uaccess.h):
                    # its signature, after the hand-written headings and
                    # definitions, before pages that only mention it
                    tier, sub = 3, 0.5
                elif bare_decl and MEMBER_KIND_RE.search(kindname) and not re.search(r"\.|::", q.norm or ""):
                    # a struct member listed bare, found by its last component
                    # (TypeInfo.class_init for class_init): one of many things
                    # of that name - after the sentences of the hand-written
                    # docs that explain it (their headings and definitions),
                    # before the pages that only mention the word
                    tier, sub = 3.95, 0.5
                elif bare_decl:
                    # an enumerator in its enum, a macro's one-line expansion:
                    # still its definition - before pages that only mention it
                    # when no hand-written page defines it (claripy's true /
                    # false / xor, IntelPTBuilder), after the hand-written
                    # headings and definitions
                    tier, sub = 3, 0.6
            else:
                bare_decl = False
            return Hit(kind="f", path=os.path.join(dirp, where), lnum=sl, col=1, text="", exact=1,
                       # (the generated reference's definition of the exact name
                       # goes by its sub among the tier-3 pages: before pages
                       # that only have the word in their title)
                       trans=0.5 if "/api/" in path and not (tier == 3 and re.split(r"::|\.", sym)[-1] == q.norm) else 0,
                       title=title or rest, label="%s %s" % (lab, title or rest), tier=tier, sub=sub, aux=len(sym),
                       group=None, prov=prov, ver=ver, name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                       sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
        fset = os.path.basename(dirp)
        import hashlib
        h = hashlib.sha256(where.encode()).hexdigest()
        cf = lib.webcache_file(h)
        if not cf:
            return None
        meta = lib.titles().get(h)
        title = meta[1] if meta else where
        aux = len(sym)
        if tier <= 1 and (kindname or "").startswith("rust:") and MEMBER_KIND_RE.search(kindname):
            # a method / field of that name after an item (struct, trait, fn)
            # of the name; among the members, the one of a type with a larger
            # API first (Vec's push before ByteString's)
            sub += 0.1
            aux = len(sym) - min(lib.page_symbol_count(os.path.join(dirp, "symbols.tsv"), where), 5000) / 10000.0
            if "::" not in sym and "." not in sym:
                # rustdoc's bare copy of a member's name ("objective", "Mutator"
                # the associated type): after the items whose last component
                # it is (the trait libafl::mutators::Mutator) and the docs'
                # headings of that name
                tier, sub = 1, max(sub, 1.6)
        return Hit(kind="w", path=cf, lnum=sl, col=1, provider=fset, title=title, text="", exact=1,
                   label="[%s] %s" % (fset, title), tier=tier, sub=sub, group=None, prov=fset, aux=aux,
                   # (release notes - "glibc NEWS", a changelog - name things,
                   # they do not document them: after the docs)
                   trans=1 if TRANSLATION_RE.search(where) else (0.6 if NEWS_TITLE_RE.search(title or "") else 0),
                   name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                   sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
    # A hit only inside a link destination (`](...#command-QMP-...)`) or a
    # markup attribute is not text the reader sees: dropped. (82% of the raw
    # lines for `qmp` in QEMU's docs were such URLs.)
    if " " not in q.norm and "](" not in q.norm and "://" not in q.norm and ("](" in text or "<" in text or "\\" in text or "`" in text) \
            and not q.contains(clean(text)):
        return None
    if sha:
        # the scoped set's own title for a page it shares with another set;
        # the page's title when the page is the set's own (lkmpg's one page,
        # whose index rows are all "#section" rows)
        st, gm = lib.scope_titles().get(sha), lib.titles().get(sha)
        meta = gm if (gm and (not st or st[0] == gm[0])) else (st or gm)
        if meta:
            prov, title, url = meta
            tier, sub, aux = classify(q, text, title)
            # a generated API reference set (libafl-api, z3py-api): its pages
            # after the hand-written docs, as an api/ tree's are
            return Hit(kind="w", path=path, lnum=lnum, col=col, provider=prov, title=title, text=text,
                       label="[%s] %s" % (prov, title), tier=tier, sub=sub, aux=aux, group=path, prov=prov,
                       trans=1 if TRANSLATION_RE.search(url) else (0.5 if prov.endswith("-api") else
                                                                    0.6 if NEWS_TITLE_RE.search(title or "") else 0))
        if lib.scope_shas is not None:
            return None
        r = lib.rendered().get(sha)
        if mm.group(1) == "local" and lib.man_index() and (not r or r["ft"] == "man"):
            return None  # an old man render: the pre-rendered pages (data/man) answer
        if r:
            setname = r["set"] or "rendered"
            tier, sub, aux = classify(q, text, r["title"])
            return Hit(kind="r", path=path, lnum=lnum, col=col, provider=setname, title=r["title"], text=text,
                       exact=1, label="[%s] %s" % (setname, r["title"]), tier=tier, sub=sub, aux=aux, group=path,
                       prov=setname)
        title = lib.first_line(path)
        man = mm.group(1) == "local"
        tier, sub, aux = classify(q, text, title)
        return Hit(kind="m" if man else "w", path=path, lnum=lnum, col=col, title=title, text=text, exact=1,
                   provider="", label="[%s] %s" % ("man" if man else "web", title), tier=tier, sub=sub, aux=aux,
                   group=path)
    if "/.convcache/" in path and lib.conv_map():
        src = lib.conv_map().get(path)
        if not src:
            return None
        # a hit in the converted page: it opens the source file, found by text
        lab, rest, title, prov, ver = lib.label(src)
        page_title = title or os.path.splitext(os.path.basename(rest))[0]
        tier, sub, aux = classify(q, text, page_title)
        hit = Hit(kind="f", path=src, lnum=lnum, col=col, title=title or "", text=text,
                  label=("%s %s" % (lab, title or rest)).strip(), tier=tier, sub=sub, aux=aux, group=src,
                  prov=prov, ver=ver, trans=1 if TRANSLATION_RE.search(src) else 0)
        hit.conv = True  # (its line number is the converted copy's)
        return hit
    mandir = lib.data + "/man/"
    nb = path_netbsd(lib.data, path) if "/netbsd/" in path else None
    if nb and lib.man_index():
        # NetBSD's raw mdoc source: the hit opens the rendered page, found by its text
        rendered = "netbsd/%s/%s.txt" % (nb.group(1), nb.group(2))
        if rendered in lib.man_index():
            path, lnum, col = mandir + rendered, 1, 1
    if path.startswith(mandir):
        # an alias page (epoll_pwait.2 is epoll_wait.2): one page, the one
        # its NAME line lists first
        path = lib.man_canonical(path)
        info = lib.man_index().get(path[len(mandir):])
        if info:
            tree, sec, name, nameline = info
            # a page is named by its own file (dlopen.3.txt -> dlopen(3)), never
            # by the first name of its NAME line
            name, sec = man_file_name(path, name, sec)
            mtitle = "%s(%s)" % (name, sec)
            tier, sub, aux = classify(q, text, name)
            kindname = ""
            st = text.strip()
            if lnum <= 12 and (st.startswith(name + " ") or st.startswith(name + ",")):
                # the NAME line: what the page documents; a C name it lists
                # (pthread_mutex_lock, getaddrinfo) leads over every index row
                # that only ends with it (angr's ...pthread.pthread_mutex_lock)
                kindname = "man:name"
                names = [n.strip() for n in st.split(" - ", 1)[0].split(",")]
                if q.full(name):
                    tier, sub, aux = 0, 0, len(name)  # the page named so (pthread_mutex_lock(3))
                elif any(q.full(n) for n in names):
                    tier, sub, aux = 0, 1, len(name)  # a page whose NAME line lists it
                elif q.name_eq(name):
                    tier, sub, aux = 1, -1, 0
                elif q.rx is not None and not q.word(st):
                    # only inside longer names (getaddrinfo, freeaddrinfo for
                    # addrinfo): a related page, after the lines that show the name
                    tier, sub, aux = 4, 0.5, len(name)
                else:
                    tier, sub, aux = 2, 0, len(name)
            elif lnum <= 3 and re.match(r"^\S+\(\w+\)\s.*\S+\(\w+\)$", st):
                # the running header "io_uring_sqe_set_data(3) liburing Manual
                # io_uring_sqe_set_data(3)": the page's name, nothing about the
                # query unless it is that name
                if q.full(name):
                    tier, sub, aux = 0, 0.5, len(name)
                elif q.rx is not None and not q.word(st):
                    tier, sub, aux = 4, 0.5, len(name)
            elif MAN_TERM_RE.match(text) and q.full(st.split(" ")[0].rstrip(",")):
                # a tagged term the page defines (MAP_ANONYMOUS in mmap(2),
                # SO_REUSEPORT in socket(7)): the definition of that C constant;
                # a lowercase word as a term ("kmalloc" in a tool's option list)
                # is no definition of a function
                tier, sub, aux = (0, 0, 0) if C_NAME_RE.fullmatch(q.norm) else (2, 0, 0)
                if tier == 0 and not q.sensitive and st.split(" ")[0].rstrip(",") != q.norm:
                    # only in another case (BPF_MAP_UPDATE_ELEM for the function
                    # bpf_map_update_elem): below what is named exactly so
                    tier, sub = 1, 1
                kindname = "man:term"
            return Hit(kind="m", path=path, lnum=lnum, col=col, title=mtitle, text=text, exact=0,
                       provider="man " + tree, label="[man %s] %s" % (tree, mtitle), tier=tier, sub=sub, aux=aux,
                       group=path, prov="man", trans=0.3 if "posix" in sec or sec.endswith("p") else 0,
                       kindname=kindname)
    lab, rest, title, prov, ver = lib.label(path)
    page_title = title or os.path.splitext(os.path.basename(rest))[0]
    tier, sub, aux = classify(q, text, page_title)
    trans = path_trans(path)
    if not trans and prov in FORK_SETS:
        trans = 0.4  # a fork's copy of another set's docs (android-kernel of linux)
    if not trans and (CHANGELOG_RE.search(os.path.basename(path)) or MAINTAINERS_RE.search(os.path.basename(path))):
        # a changelog's "fix for afl_custom_queue_get", the MAINTAINERS table's
        # "| MODULE SUPPORT | ...": after the docs of their tier
        trans = 0.6
    if DEPRECATED_RE.search(path) and tier < 3:
        # what was removed or is going away: its headings after the pages that
        # document the thing as it is (qemu-img convert, blockdev-add)
        tier = min(4, tier + 2)
    if not trans and rest.startswith("api/"):
        # a generated API page (headers' doc comments): its API-index row
        # still leads, but its headings come after the hand-written docs'
        trans = 0.5
        if tier in (1, 2, 3):
            # an api/ page's own headings come after the hand-written docs (its
            # API-index row still leads for the exact name), though before
            # that page's own lines that only use the name (struct queue_entry's
            # heading before a prototype taking a struct queue_entry *)
            tier, sub = 4, sub - (3 - min(tier, 3)) - 1
    return Hit(kind="f", path=path, lnum=lnum, col=col, title=title or "", text=text,
               label=("%s %s" % (lab, title or rest)).strip(), tier=tier, sub=sub, aux=aux, group=path,
               prov=prov, ver=ver, trans=trans)


FAMILY_MIN = 5  # partial-name index rows of one page that make a family
RANK_DEBUG = bool(os.environ.get("DOCS_RANK_DEBUG"))  # (tests / tuning: the rank key on each row)
SYMBOL_VIEW = False  # set by the "symbols" mode: rows lead with the name


_PYDOC_MODS = {}
_PYDOC_ANC = {}


def pydoc_module(d, n):
    """Row `n` of pydoc's module table (n, module, key, title, sha, python)."""
    if d not in _PYDOC_MODS:
        t = {}
        try:
            with open(os.path.join(d, "modules.tsv"), encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    p = ln.rstrip("\n").split("\t")
                    if len(p) >= 5:
                        t[p[0]] = p
                        t[p[4]] = p  # (and by its page's sha)
        except OSError:
            pass
        _PYDOC_MODS[d] = t
    return _PYDOC_MODS[d].get(n)


def pydoc_anchor(cf, name):
    """The line of `name`'s heading on a rendered pydoc page (its .anc)."""
    if cf not in _PYDOC_ANC:
        t = {}
        try:
            with open(cf[:-4] + ".anc", encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    i, _, n = ln.rstrip("\n").rpartition("\t")
                    if n.isdigit():
                        t.setdefault(i, int(n))
        except OSError:
            pass
        _PYDOC_ANC[cf] = t
    return _PYDOC_ANC[cf].get(name)


# ── fitting a row to the picker's width ──
# fzf cuts a row too long for the list at its right edge ("··"), and rows of
# one book read the same there: both "A deep dive into QEMU: The Tiny Code
# Generator (TCG), part 1" and "... part 2" showed as "...(TCG), part··",
# and a :DocsGrep row lost its line number and the matched text. With the
# list's width known (fzf gives its commands FZF_COLUMNS) a long title is cut
# in the MIDDLE, keeping the start and the end that tell titles apart, and
# the line number and the match always stay in view.
ROW_QUERY = ""


def row_width():
    try:
        n = int(os.environ.get("FZF_COLUMNS") or "0")
        if n <= 0:  # (fzf's first run, before its window is sized: the viewer's estimate)
            n = int(os.environ.get("DOCS_ROW_COLUMNS") or "0")
    except ValueError:
        n = 0
    return n - 3 if n > 20 else 0  # (fzf's pointer and marker gutter, one spare)


def dwidth(s):
    import unicodedata
    w = 0
    for c in s:
        if unicodedata.combining(c):
            continue
        w += 2 if unicodedata.east_asian_width(c) in "WF" else 1
    return w


def _take(s, n, from_end=False):
    out, w = [], 0
    for c in (reversed(s) if from_end else s):
        cw = dwidth(c)
        if w + cw > n:
            break
        out.append(c)
        w += cw
    return "".join(reversed(out) if from_end else out)


def mid_cut(s, n):
    """`s` in at most `n` columns, cut in the middle with "…" (the end, which
    tells "part 1" from "part 2", gets the larger share)."""
    if dwidth(s) <= n:
        return s
    if n < 6:
        return _take(s, n)
    tail_n = (n - 1) * 11 // 20
    head = _take(s, n - 1 - tail_n).rstrip()
    tail = _take(s, tail_n, True).lstrip()
    return head + "\u2026" + tail


def fit_snippet(text, n):
    """The matched text in view: a line whose match lies past `n` columns
    starts a little before it, with a leading "…"."""
    if n <= 0 or dwidth(text) <= n or not ROW_QUERY:
        return text
    i = text.lower().find(ROW_QUERY.lower())
    if i < 0:
        w = ROW_QUERY.split()
        i = text.lower().find(max(w, key=len).lower()) if w else -1
    if i < 0 or dwidth(text[:i + len(ROW_QUERY)]) <= n:
        return text
    start = max(0, i - max(8, (n - len(ROW_QUERY)) // 3))
    return "\u2026" + text[start:].lstrip()


def fit_grep(label, lnum, snip, width):
    """A :DocsGrep row's label, line number and text in `width` columns: the
    text keeps at least a third of the row (its match in view), the label
    gives way, cut in the middle."""
    if width <= 0:
        return label, snip
    fixed = len(":%d  " % lnum)
    snip = fit_snippet(snip, max(20, width - fixed - min(dwidth(label), width // 2)))
    if dwidth(label) + fixed + dwidth(snip) <= width:
        return label, snip
    keep = min(dwidth(snip), max(20, width // 3))
    label = mid_cut(label, max(16, width - fixed - keep))
    return label, snip


def fit_list_row(r, width):
    """A :DocsFile row ("Title  [set] path") in `width` columns: a title too
    long is cut in the middle, so that the set label after it stays in view
    when the title alone would fill the row."""
    if width <= 0:
        return r
    tab = r.find("\t")
    disp, rest = (r, "") if tab < 0 else (r[:tab], r[tab:])
    plain = ANSI_RE.sub("", disp)
    if dwidth(plain) <= width or plain != disp:
        return r
    title, sep, tail = disp.partition("  [")
    if not sep:
        return mid_cut(disp, width) + rest
    tail = sep + tail
    budget = max(width - dwidth(tail), width * 7 // 10)
    if dwidth(title) <= budget:
        return r
    return mid_cut(title, budget) + tail + rest


def row(h, extra=""):
    # (no markdown escape is ever shown: titles and names from pages that keep
    # them, "Command.\\_\\_init\\_\\_", read as the page renders them)
    h.label = unescape_md(h.label or "")
    if h.name:
        h.name = unescape_md(h.name)
    if SYMBOL_VIEW and h.sym:
        disp = "%s  %s(%s)%s  %s%s%s" % (h.sym, C_DIM, h.kindname, C_OFF, C_LABEL, h.label, C_OFF)
    elif h.name:
        label, w = h.label, row_width()
        if w and dwidth(label) + 2 + dwidth(h.name) > w:
            label = mid_cut(label, max(16, w - 2 - min(dwidth(h.name), max(20, w // 3))))
        disp = "%s%s%s%s  %s" % (C_LABEL, label, C_OFF, "", h.name)
    else:
        label, snip = fit_grep(h.label, h.lnum, snippet(clean(h.text) or h.text), row_width())
        disp = "%s%s%s%s:%d%s  %s" % (C_LABEL, label, C_OFF, C_LNUM, h.lnum, C_OFF, snip)
    if extra:
        disp += "  " + C_DIM + extra + C_OFF
    if RANK_DEBUG:
        disp += "  {t%s tr%s tm%s s%s c%s}" % (h.tier, h.trans, getattr(h, "tmatch", "-"), h.sub, getattr(h, "casefit", "-"))
    fields = [disp.replace("\t", " "), h.kind, h.path, str(h.lnum), str(h.col), h.provider or "",
              (h.title or "").replace("\t", " "), h.text.replace("\t", " ")[:TEXT_MAX], str(h.exact)]
    return "\t".join(fields)


def message(kind, text):
    return "\t".join([text.replace("\t", " "), kind, "", "0", "0", "", "", "", "0"])


def _natural_label(label):
    """A label as a reader orders it: "6 Character Device drivers" before
    "10 Talking To Device Files" (numbers by value, not by digit)."""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", (label or "").lower())]


def rank(lib, hits, q=None):
    """Collapse per page and order best first."""
    # (a rustdoc member's heading - "#### pub fn push(&mut self, value: T)" -
    # where its index row also matched is that row: one place, ordered with
    # the other types' rows by the type's API, not a heading of its own)
    # (a bare struct member found by its last component leads the mentions
    # when it is one or two structs' - nyx's patch_info_t.addr for addr; a
    # name many structs have - realize, class_init - is generic: after the
    # pages that mention it)
    nmem = collections.Counter(h.sym.split(".")[-1] for h in hits if h.sym and h.tier == 3.95)
    if nmem:
        # (or when a hand-written page is about it: QOM's page shows
        # class_init a dozen times)
        per_page = collections.Counter(h.group for h in hits if h.group is not None and not h.sym
                                       and not h.trans and "/api/" not in h.path)
        about = bool(per_page) and max(per_page.values()) >= 5
        for h in hits:
            if h.sym and h.tier == 3.95 and (about or nmem[h.sym.split(".")[-1]] >= 3):
                h.tier = 4
    rust_places = {(h.path, h.lnum) for h in hits if h.sym and (h.kindname or "").startswith("rust:")}
    if rust_places:
        hits = [h for h in hits if h.sym or (h.path, h.lnum) not in rust_places]
    checked = 0
    for h in hits:
        if h.group is not None and h.tier in (1, 2, 3) and checked < 3000:
            if h.tier == 3 and not HEADING_RE.match(h.text):
                continue
            if not MARKDOWN_RE.search(h.path) and h.tier in (1, 3):
                h.tier, h.sub = 4, 1  # "# x" in an .rst / .txt source is not a heading
                continue
            checked += 1
            if h.tier == 2 and h.text.rstrip().endswith(":") and lib.points_elsewhere(h.path, h.lnum):
                # a list entry that sends the reader to another page ("uprobe_events:
                # Add dynamic tracepoints ... See [Uprobe-tracer](uprobetracer.md)"):
                # that page documents it, this one only names it
                h.tier, h.sub = 4, 1
                continue
            if h.lnum in lib.fenced(h.path) and not (h.tier == 2 and FENCED_DEF_RE.match(h.text)):
                # (a "#define NAME(...)" or "enum NAME {" shown in a block
                # is where it is defined: kept)
                # in a code block: a "# comment" is no heading and a call
                # "foo(x);" no definition, but a prototype the docs show in a
                # block ("dma_map_single(struct device *dev, ...") is one
                if h.tier in (1, 3) or "=" in h.text.split("(")[0] or not PROTO_ARGS_RE.search(h.text):
                    # (a call in an example - `Interceptor.attach(f, {` - is no
                    # definition; a prototype declares typed parameters)
                    h.tier, h.sub, h.aux = 4, 1, 0
    if q is not None:
        exact_pages = {}
        acro = q.norm.lower() if (not q.regex and q.norm.isalpha() and 3 <= len(q.norm) <= 6) else None
        for h in hits:
            h.tmatch = 0 if (h.title and q.grade(h.title) <= 2) else 1
            if h.tmatch and acro and h.title and title_initials(h.title).startswith(acro):
                h.tmatch = 0  # "QEMU Machine Protocol Specification" for qmp
            # the page whose name IS the query (helpers/bpf_redirect.md, a
            # page titled "bpf_redirect"): its best hit leads, above a heading
            # of that name on some other page
            if h.group is not None and h.group not in exact_pages:
                stem = os.path.splitext(os.path.basename(h.path))[0]
                if h.kind == "m":
                    stem = re.sub(r"\.\d\w*$", "", stem)  # ls.1.txt -> ls
                ns = stem.lower().replace("-", "_")
                nq = q.norm.lower().replace("-", "_").replace(" ", "_")
                # (a file name - CMakePresets.json - not a module's member: solver.eval)
                ext_q = re.fullmatch(r"([A-Za-z][\w-]*)\.(?:json|ya?ml|toml|conf|cfg|ini|txt|md|rst|xml|html?|"
                                     r"service|socket|timer|target|mount|path|slice|scope|network|netdev|link|"
                                     r"container|pod|volume|kube|image|build|sh|py|rs|c|h|cc|cpp|lua|mk|cmake|in|"
                                     r"lock|env|d|so|a|o|ld|lds|S|s|asm|bpf|rules|desktop|plist|nix|spec)", q.norm)
                if ext_q and re.sub(r"[^a-z0-9]", "", re.sub(r"\(\d\w*\)$|\.\d\w*$", "", stem.lower())) \
                        == re.sub(r"[^a-z0-9]", "", ext_q.group(1).lower()) and h.group not in exact_pages:
                    # the page about a file named so: cmake-presets(7) for
                    # CMakePresets.json
                    exact_pages[h.group] = -1
                elif q.full(stem) or ns == nq or (h.title and q.name_eq(h.title)):
                    exact_pages[h.group] = -1
                    if not q.sensitive and q.norm == q.norm.lower() and stem != stem.lower() \
                            and "_" in q.norm and stem.lower() == q.norm.lower():
                        # named so only in another case (BPF_MAP_UPDATE_ELEM.md, the
                        # command, for bpf_map_update_elem, the function)
                        exact_pages[h.group] = 0.5
                elif not q.regex and len(nq) >= 5 and ns.endswith("_" + nq) and h.group not in exact_pages \
                        and re.fullmatch(r"[a-z]{3,}(?:_[a-z]{3,})*", ns[:-len(nq) - 1]):
                    # a page named for it after a prefix (tcg-icount.md for icount)
                    exact_pages[h.group] = 0
                elif not q.regex and len(nq) >= 4 and ns.startswith(nq) and h.group not in exact_pages \
                        and not ("_" in nq and ns[len(nq):len(nq) + 1] == "_"):
                    # (not a longer identifier: io_uring_sqe_set_data(3) is no page
                    # about struct io_uring_sqe)
                    # a page named after the topic the query begins (bpf_iter ->
                    # bpf_iterators.md): above headings that merely contain it
                    exact_pages[h.group] = 0
        # (a page whose exact index row is already listed is that row: its
        # own title heading is not a second "page named for it" row)
        indexed = {h.path for h in hits if h.group is None and h.sym and h.tier <= 1 and q.name_eq(h.sym)}
        for g in [g for g in exact_pages if g in indexed]:
            del exact_pages[g]
        best = {}
        for h in hits:
            if h.group in exact_pages:
                k = (h.tier, h.sub, h.lnum)
                if h.group not in best or k < best[h.group][0]:
                    best[h.group] = (k, h)
        for g, (_, h) in best.items():
            # a page named after the query (af_xdp.md, sched-ext.md) is the topic
            # page: it leads; a page named after its first words follows the headings
            h.tier = 0 if exact_pages[g] < 0 else min(h.tier, 1)
            h.sub, h.aux, h.tmatch = exact_pages[g], 0, 0
    # newest version first, per provider
    vers = {}
    for h in hits:
        if h.ver:
            vers.setdefault(h.prov, set()).add(h.ver)
    vrank = {}
    for prov, vs in vers.items():
        for i, v in enumerate(sorted(vs, key=natural_key, reverse=True)):
            vrank[(prov, v)] = i
    pages = {}
    singles = []
    for h in hits:
        if h.group is None:
            singles.append(h)
        else:
            pages.setdefault(h.group, []).append(h)
    # a C identifier (SO_REUSEPORT, pthread_mutex_lock): the man page that
    # defines it before another set's index row of the same name
    def man_defines(h):
        # a man page's NAME line, its index row of a name or a constant
        return h.prov == "man" and (h.kindname in ("man:name", "man:const", "man:term")
                                    or re.match(r"man:\d", h.kindname or "") is not None)
    c_name = q is not None and not q.regex and (C_NAME_RE.fullmatch(q.norm) is not None or any(
        man_defines(h) and h.tier == 0 and h.sub == 0 for h in hits))  # (getaddrinfo: a man page named so)
    out = []
    strong_pages = {g for g, hs in pages.items() if any(x.tier == 0 for x in hs)}
    seen_single = set()
    if SYMBOL_VIEW:
        # (:DocsGrep rows carry the page title - "Trait libafl::mutators::Mutator" -
        # and show exact names as they come; the symbol view leads with the name)
        _fold_rust_bare_hits(singles)
    singles.sort(key=lambda h: (h.tier, h.sub, h.aux))  # (so the best name of a place is the one kept)
    # A query that only begins a family of names (hw_compat -> hw_compat_9_2,
    # hw_compat_9_1, ... 40 of them in boards.h): the family is one row, after
    # the pages that explain it ("the hw_compat_X_Y arrays"), not 40 rows above
    family = {}
    if not SYMBOL_VIEW:
        for h in singles:
            if h.sym and h.tier >= 2 and not (q is not None and q.name_eq(h.sym)):
                family.setdefault(h.path, []).append(h)
    # An inline-code index row ("code": a name a set's pages show in code
    # spans): the set that shows it on more pages first (qemu-internals'
    # three MachineState pages before podman's one)
    # (and one whose line is the page's heading for it - the Hypercall API's
    # "### GET_PAYLOAD" - before one whose line merely mentions it)
    heads = {(h.path, h.lnum) for hs_ in pages.values() for h in hs_ if h.tier <= 1 and HEADING_RE.match(h.text or "")}
    # (or whose page title shares a word with the name: "kAFL/Nyx Hypercall
    # API" for HYPERCALL_KAFL_ACQUIRE, before the tutorials that call it)
    qwords = {w for w in re.split(r"[_\W]+", (q.norm if q is not None else "").lower()) if len(w) >= 4}
    for h in singles:
        if h.sym and h.kindname == "code" and (h.path, h.lnum) in heads:
            h.sub = min(h.sub, -0.5)
        elif h.sym and h.kindname == "code" and qwords and \
                qwords & {w for w in re.split(r"[_\W]+", (h.title or "").lower()) if len(w) >= 4}:
            h.sub = min(h.sub, -0.25)
        elif h.sym and h.kindname == "code" and h.tier == 0:
            # (a mere mention in code: after an index row for the heading that
            # documents the name - the Hypercall API's GET_PAYLOAD)
            h.sub = max(h.sub, 0.1)
    code_count = collections.Counter((h.prov, h.sym) for h in singles if h.sym and h.kindname == "code")
    for h in singles:
        if h.sym and h.kindname == "code":
            h.aux = len(h.sym) - min(code_count[(h.prov, h.sym)], 9) * 0.1
    fam_shown = {}
    # One option of many programs (qemu-img.--trace, qemu-nbd.--trace, ... six
    # std:cmdoption rows): one row for them, after the headings of the docs
    shared = {}
    if q is not None and not SYMBOL_VIEW:
        for h in singles:
            if h.sym and h.tier == 0 and h.sub == 1 and "cmdoption" in (h.kindname or ""):
                shared.setdefault(re.split(r"\.|::", h.sym)[-1], []).append(h)
    shared = {k: v for k, v in shared.items() if len(v) >= 3}
    shared_shown = set()
    for h in singles:
        leaf = re.split(r"\.|::", h.sym)[-1] if h.sym else None
        if leaf in shared and h in shared[leaf]:
            if leaf in shared_shown:
                continue
            shared_shown.add(leaf)
            progs = [x.sym.rsplit(".", 1)[0] for x in shared[leaf][1:4]]
            h.tier, h.sub = 1, 1
            out.append((h, "(also %s%s)" % (", ".join(progs), ", ..." if len(shared[leaf]) > 4 else "")))
            continue
        if h.kind == "m" and h.path in strong_pages:
            continue  # the man page's index row: the page's own NAME line already leads
        # (one place listed under several names - Vec::push, std::vec::Vec::push,
        # push; an alias row - is one row, the best-named; a second definition
        # on the page - an overload, gdb.Value.__init__ (val, type) - is a row
        # of its own: one row per page and line)
        # (one row per name, page and line - overloads keep theirs; rustdoc's
        # path::Type::push, Type::push and push of one place are one name)
        k = (h.path, h.lnum, re.split(r"::|\.", h.sym)[-1] if h.sym else h.name)
        if k in seen_single:
            continue
        seen_single.add(k)
        fam = family.get(h.path) if h.sym and h.tier >= 2 and not (q is not None and q.name_eq(h.sym)) else None
        if fam and len(fam) >= FAMILY_MIN:
            if h.path in fam_shown:
                continue
            first = min(fam, key=lambda x: (x.tier, x.sub, len(x.sym or ""), x.sym or ""))
            fam_shown[h.path] = first
            first.tier, first.sub = max(first.tier, 4), max(first.sub, 2)
            out.append((first, "(+%d more names)" % (len(fam) - 1)))
            continue
        out.append((h, ""))
    fence_budget = [2000]  # (pages whose code blocks are looked up: each is a file read)
    for path, hs in pages.items():
        hs.sort(key=lambda h: (h.tier, h.sub, h.lnum))
        # (one hit per line: the alias pages of a man page are one page)
        seen_l, uniq = set(), []
        for h in hs:
            if h.lnum not in seen_l:
                seen_l.add(h.lnum)
                uniq.append(h)
        hs = uniq
        strong = [h for h in hs if h.tier <= 2]
        # (a page gives more than one row only for exact names: "## QMP Data
        # Models" after "# QMP Messages" made one page fill the list)
        strong = strong[:1] + [h for h in strong[1:] if h.sub <= 0][:STRONG_PER_FILE - 1]
        for h in strong:
            h.count = len(hs)  # (a page naming it more often is the one about it)
        body = len(hs) - len(strong)
        if strong:
            for i, h in enumerate(strong):
                extra = ""
                if i == 0 and body > 0:
                    extra = "(+%d more on this page)" % body
                out.append((h, extra))
        else:
            h = hs[0]
            # the row shows the page's best line: one about it before a bare mention
            # (uprobetracer.md: "add probe points via .../uprobe_events", not
            # its first hit, "CONFIG_UPROBE_EVENTS=y")
            if h.tier >= 3:
                same = [x for x in hs[:300] if x.tier == h.tier]
                # (a line of the file itself before one of its converted copy,
                # whose numbers differ; the name as typed before it in another case; a structured
                # line - a definition, a list entry - before
                # prose of the same grade, prose before a line of code that
                # uses it, then the earliest: `enum StyxHook {`)
                h = min(same, key=lambda x: (1 if getattr(x, "conv", False) else 0,
                                             0 if (q is None or q.raw in x.text) else 1,
                                             ((lead_grade(q, clean(x.text)) if q is not None else 1)
                                              if x.aux == -1 else x.sub),
                                             2 if (CODE_LINE_RE.search(x.text) or CALL_LINE_RE.match(x.text))
                                             else 1 if x.aux == -1 else 0, x.lnum))
            if h.aux == -1:  # a prose row: its real word grade now
                h.aux = 0
                ct = clean(h.text)
                # a line that opens with it ("- args.filename accesses the args
                # struct ...") is about it; a whole word is a mention; a part of
                # a longer word least
                w = lead_grade(q, ct) if q is not None else 1
                if ct.rstrip().endswith(":") and lib.points_elsewhere(h.path, h.lnum):
                    w = max(w, 0) + 1  # an entry that sends the reader to another page
                if h.tier == 3:
                    h.sub = (0 if title_grade(q, h.title) == 0 else 1) * 3 + w + 1
                else:
                    h.sub = w

            if h.tier >= 3 and len(hs) <= 2 and q is not None and re.fullmatch(r"[A-Za-z_]\w*", q.norm) \
                    and not PROTO_ARGS_RE.search(h.text) and (
                    CODE_LINE_RE.search(h.text) or CALL_LINE_RE.match(h.text) or (
                    fence_budget[0] > 0 and MARKDOWN_RE.search(h.path) and h.lnum in lib.fenced(h.path))):
                # a page that only uses a name in an example or two: after the
                # sentences about it (a page of a dozen examples is about it; a
                # query that is itself code - a probe, a syntax - is not penalised,
                # nor a declaration: "long (*unlocked_ioctl) (struct file *, ...);")
                h.sub = max(h.sub, 1)
            if MARKDOWN_RE.search(h.path):
                fence_budget[0] -= 1
            h.count = len(hs)
            out.append((h, "(+%d more on this page)" % (len(hs) - 1) if len(hs) > 1 else ""))

    def key(item):
        h = item[0]
        size = lib.size(h.path) if h.group is not None else 0
        # (page length only as the very last tiebreak: the canonical long
        # page, memory-barriers.txt or LKMPG, must not sink)
        # (a translation or a removed feature after every main-docs row, its
        # definition-looking lines included: "- args.filename用来..." in
        # tutorial_one_liners_chinese.md above the English tutorial's)
        # (a C name: the man page that defines it before another set's index
        # row of it - getaddrinfo(3), pthread_mutex_init(3) before glibc's
        # manual and NEWS rows - within the same tier)
        return (1 if h.trans >= 1 else 0, h.tier, h.trans, 0 if (c_name and man_defines(h)) else 1,
                h.tmatch if h.tier >= 1 else 0, h.sub, h.casefit, vrank.get((h.prov, h.ver), 0), h.aux,
                -h.count, _natural_label(h.label), h.lnum, size)

    out.sort(key=key)
    # The same heading text on several pages ("## License" in nyx's, libnyx's
    # and the packer's READMEs): among them the entry's own set first, then the
    # shortest path (its main page) - in the slots they hold
    main = ((lib.ctx.get("label") or "").split() or [""])[0]
    same = collections.defaultdict(list)
    for i, (h, e) in enumerate(out):
        if h.group is not None and h.tier <= 1 and HEADING_RE.match(h.text or ""):
            same[clean(HEADING_RE.match(h.text).group(2)).lower()].append(i)
    for idx in same.values():
        if len(idx) >= 2:
            items = sorted((out[i] for i in idx), key=lambda x: (
                (x[0].prov or "") != main, x[0].path.count("/"), len(x[0].path)))
            for i, it in zip(idx, items):
                out[i] = it
    # The same section heading on many pages ("## Run" in eight fuzzers'
    # READMEs): the first two lead, the rest follow the other answers
    seen_heads = collections.Counter()
    late = []
    for i, (h, e) in enumerate(out):
        if h.group is not None and h.tier <= 1 and HEADING_RE.match(h.text or ""):
            t = clean(HEADING_RE.match(h.text).group(2)).lower()
            seen_heads[t] += 1
            if seen_heads[t] > 2:
                late.append(i)
    if late:
        lateset = set(late)
        moved = [out[i] for i in late]
        rest = [x for i, x in enumerate(out) if i not in lateset]
        # (after every row of a better tier than body text)
        cut = next((j for j, (h, _e) in enumerate(rest) if h.tier >= 3), len(rest))
        out = rest[:cut] + moved + rest[cut:]
    return out


# ── the literal-mode pattern (a port of literal_pattern in docs.lua; the
# tests compare both on a list of queries) ──
WS_ALT = r"(?:[ \t\x{a0}\x{202f}\x{2007}]|\\?\r?\n[ \t>]*)+"
SPACE_PAT = (r"(?:<[^>\n]*>`_{0,2})?(?:</[a-zA-Z][\w:.-]*>)*[*_`]*(?:\]\([^)\n]*\))?[*_`]*" + WS_ALT
             + r"(?:<[^>\n]*>`_{0,2}" + WS_ALT + r")?(?::[a-z][\w:+-]*:)?[*_`\[]*(?:<[a-zA-Z][^>\n]*>)*")
ESC_PUNCT = set("_*[]#|~`!$^=+.(){}&")
PLAIN_PUNCT = set("?/,:;@%")
CLOSE_PUNCT = set("),.;:!?]}")


def is_word(c):
    """Lua's [%w_] (ASCII letters, digits, underscore)."""
    return len(c) == 1 and (c.isascii() and (c.isalnum() or c == "_"))


def lp_open(c):
    # (and markup opening right after it: "(`-device nyx,...`)", "[`libafl_frida`](...)")
    return r"\[?[*_`]*" if c in "([{" else ""


def lp_close(c):
    return r"[*_`]*(?:\]\([^)\n]*\))?[*_`]*" if c in CLOSE_PUNCT else ""


def esc_name(s):
    """A name as a regex for the symbols mode: literal, except that NASM's
    __?NASM_VER?__ and its alias __NASM_VER__ find each other."""
    s = re.sub(r"(?<![\w?])__\??(?=[A-Za-z0-9])", "\0S", s)
    s = re.sub(r"(?<=[A-Za-z0-9])\??__(?![\w?])", "\0E", s)
    s = re.sub(r"([\\.+*?()\[\]{}|^$#&~-])", r"\\\1", s)
    return s.replace("\0S", r"__\??").replace("\0E", r"\??__")


def literal_pattern(q):
    """(pattern, multiline) for text typed as a literal (see docs.lua)."""
    out, multiline = [], False
    chars = list(q)
    i = 0
    n = len(chars)
    while i < n:
        c = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ""
        if c in " \t\n\v\f\r\u00a0\u202f\u2007":  # (a typed no-break space is a space)
            while i + 1 < n and chars[i + 1] in " \t\n\v\f\r\u00a0\u202f\u2007":
                i += 1
            # two plain words also match joined ("work queue" finds
            # "workqueue", "page cache" "pagecache" or "page-cache")
            out.append("(?:" + SPACE_PAT + "|[-_]?)" if JOIN_RE.fullmatch(q) else SPACE_PAT)
            multiline = True
        elif c == "-" and nxt == "-" and i == 0 and i + 2 < n and is_word(chars[i + 2]):
            out.append(r"(?:(?:\\?-){1,2}|[\x{2013}\x{2014}])")
            i += 1
        elif c == "-" and nxt == "-":
            out.append(r"(?:\\?-\\?-|[\x{2013}\x{2014}])")
            i += 1
        elif c == "-" and i > 0 and is_word(chars[i - 1]) and is_word(nxt):
            # (markup on either side: "Trap-`VM-Exit`")
            out.append(r"[*_`]*(?:\\?[-\x{2010}-\x{2015}\x{2212}]|[ \t\x{a0}\x{202f}\x{2007}]+|\r?\n[ \t>]*)[*_`]*")
            multiline = True
        elif c == "-":
            out.append(r"\\?[-\x{2010}-\x{2015}\x{2212}]")
        elif c in "'\u2018\u2019":
            out.append(r"\\?['\x{2018}\x{2019}]")
        elif c in '"\u201c\u201d':
            out.append(r'\\?["\x{201c}\x{201d}]')
        elif c in "\u2013\u2014":
            out.append(r"(?:\\?-\\?-(?:\\?-)?|[\x{2013}\x{2014}])")
        elif c == "\u2026":
            out.append(r"(?:\\?\.\\?\.\\?\.|\x{2026})")
        elif c == "." and nxt == "." and i + 2 < n and chars[i + 2] == ".":
            out.append(r"(?:\\?\.\\?\.\\?\.|\x{2026})")
            i += 2
        elif c in "<>":
            out.append(r"\\?" + c)
        elif c == "." and 0 < i < n - 1 and is_word(chars[i - 1]) and is_word(nxt):
            # a dotted name also as a path of another language: ELF.got,
            # ELF::got
            out.append(r"(?:\\?\.|::)")
        elif c == "(" and i == n - 1 and i > 0 and is_word(chars[i - 1]):
            # "printf(" ends a function's name: also the name alone, as a
            # reference heads its entry ("### printf")
            out.append(r"(?:\\?\(\[?|\b)")
        elif (c == "_" and nxt == "_" and (i == 0 or not is_word(chars[i - 1])) and i + 2 < n
              and (chars[i + 2] == "?" or (is_word(chars[i + 2]) and chars[i + 2] != "_"))):
            # NASM's __?NASM_VER?__ is also spelled __NASM_VER__ (the manual
            # says so once): either spelling finds the other
            out.append(r"\\?\_\\?\_\??")
            i += 2 if chars[i + 2] == "?" else 1
        elif (c == "?" and nxt == "_" and i + 2 < n and chars[i + 2] == "_" and i > 0 and is_word(chars[i - 1])
              and (i + 3 >= n or not is_word(chars[i + 3]))):
            out.append(r"\??\\?\_\\?\_")
            i += 2
        elif (c == "_" and nxt == "_" and i > 0 and is_word(chars[i - 1]) and chars[i - 1] != "_"
              and (i + 2 >= n or not is_word(chars[i + 2]))):
            out.append(r"\??\\?\_\\?\_")
            i += 1
        elif c in ESC_PUNCT:
            out.append(lp_close(c) + r"\\?" + "\\" + c + lp_open(c))
        elif c == "\\":
            out.append(r"\\\\?")
        elif c in PLAIN_PUNCT:
            out.append(lp_close(c) + "\\" + c + lp_open(c))
        else:
            out.append(c)
        i += 1
    return "".join(out), multiline


def is_sensitive(q):
    """Case matters only when a word of the query is an identifier whose
    case means something: mixed case after the first letter (TaskGroup,
    MachineState), all capitals (LLMP, VMXON) or capitals with _ . :: (R_X86_64_PC32,
    os.Path). A capitalised ordinary word ("Format strings") does not.
    Decided on what was typed, never on the pattern built from it."""
    for w in re.findall(r"[^\s]+", q):
        letters = [c for c in w if c.isalpha()]
        if not any(c.isupper() for c in letters):
            continue
        if any(c.isupper() for c in letters[1:]):
            return True
        if re.search(r"[_.:]|\d", w):
            return True
        if all(c.isupper() for c in letters) and len(letters) < len(w):
            return True  # an option or symbol in capitals: -B, -O, @A
    return False


def case_flag(q):
    """-s when case matters in the query (is_sensitive), else -i."""
    return "-s" if is_sensitive(q) else "-i"


def expand_webcache(lib, paths):
    """A scoped search names a .webcache directory (100,000 cached pages of
    every set) and keeps the scope's own pages by sha: ripgrep read them all
    (libafl + its 3,896-page API set: 400-500 ms). Up to 8,000 scope pages
    are named one by one instead, so only they are read."""
    shas = lib.scope_shas
    if not shas or len(shas) > 8000:
        return paths
    dirs = [p for p in paths if p.rstrip("/").endswith("/.webcache")]
    if not dirs:
        return paths
    files = []
    for sha in sorted(shas):
        for d in dirs:
            for sub in ("", "local/"):
                f = "%s/%s%s.txt" % (d.rstrip("/"), sub, sha)
                if os.path.exists(f):
                    files.append(f)
    return [p for p in paths if p not in dirs] + files


def rg_argv(ctx, query, paths):
    case = "-i" if ctx.get("force_insensitive") else case_flag(query)
    args = ["rg"] + list(ctx.get("rg_args") or []) + ["--field-match-separator", SEP, case]
    if ctx.get("regex"):
        pat, multiline = query, False
    else:
        pat, multiline = literal_pattern(query)
    if multiline:
        args.append("--multiline")
    return args + ["-e", pat, "--"] + list(paths)


class Collector:
    """Parses rg lines into hits, under a time / line budget."""

    def __init__(self, lib, q, deadline, max_lines):
        self.lib, self.q = lib, q
        self.deadline, self.max_lines = deadline, max_lines
        self.hits, self.msgs = [], []
        self.n = 0
        self.truncated = False
        self.prev = None

    def feed(self, stream):
        for bline in stream:
            self.n += 1
            line = bline.decode("utf-8", "replace").rstrip("\n").rstrip("\r")
            if line:
                r = parse(self.lib, self.q, line, self.prev)
                if isinstance(r, str):
                    self.msgs.append(r)
                elif r is not None:
                    self.hits.append(r)
                parts = line.split(SEP, 2)
                self.prev = (parts[0], int(parts[1])) if len(parts) == 3 and parts[1].isdigit() else None
            if self.n % 1000 == 0 and (self.n >= self.max_lines or time.monotonic() > self.deadline):
                # (past the budget with nothing kept yet - a busy machine, a
                # scope read through the whole page cache - keep reading: a
                # search must not come back empty only because it was slow;
                # a hard limit still ends it, and says so)
                if self.n < self.max_lines and not self.hits and time.monotonic() < self.deadline + HARD_EXTRA:
                    continue
                self.truncated = True
                return False
        return True


class Proc:
    """A child with its stdout on a pipe, started with posix_spawn (the
    subprocess module alone costs ~10 ms to import, run on every keystroke)."""

    def __init__(self, argv, stderr_to_stdout):
        r, w = os.pipe()
        null = os.open(os.devnull, os.O_RDWR)
        acts = [(os.POSIX_SPAWN_DUP2, null, 0), (os.POSIX_SPAWN_DUP2, w, 1),
                (os.POSIX_SPAWN_DUP2, w if stderr_to_stdout else null, 2),
                (os.POSIX_SPAWN_CLOSE, r), (os.POSIX_SPAWN_CLOSE, w), (os.POSIX_SPAWN_CLOSE, null)]
        try:
            self.pid = os.posix_spawnp(argv[0], argv, os.environ, file_actions=acts)
        finally:
            os.close(w)
            os.close(null)
        self.stdout = os.fdopen(r, "rb")
        self.done = False

    def kill(self):
        if not self.done:
            try:
                os.kill(self.pid, 9)
            except OSError:
                pass

    def wait(self):
        if not self.done:
            try:
                os.waitpid(self.pid, 0)
            except OSError:
                pass
            self.done = True


def run_rg(argv, coll):
    try:
        proc = Proc(argv, True)
    except OSError as e:
        coll.msgs.append("cannot run ripgrep: %s" % e)
        return
    _CHILDREN.append(proc)
    try:
        if not coll.feed(proc.stdout):
            proc.kill()
    finally:
        try:
            proc.stdout.close()
        except OSError:
            pass
        proc.wait()


_CHILDREN = []


def _die(*_):
    for p in _CHILDREN:
        try:
            p.kill()
        except OSError:
            pass
    os._exit(0)


def emit(out, rows):
    out.write("".join(r + "\n" for r in rows))
    out.flush()


def run_with_lines(ctx, query, lines):
    """The ranked rows :DocsGrep would show for `query` given ripgrep's
    output lines (path\x01lnum\x01col\x01text, or the same with ":" as the
    separator) instead of running ripgrep: the code path of "rank" mode, for
    the invariant checker (docs_invariants.py). `ctx` is a ctx dict or the
    path of a ctx file. Returns the rows (tab-separated fields)."""
    if isinstance(ctx, str):
        with open(ctx, encoding="utf-8") as fh:
            ctx = json.load(fh)
    q = Query(query, bool(ctx.get("regex")))
    lib = Lib(ctx)
    coll = Collector(lib, q, time.monotonic() + 30.0, MAX_LINES)
    data = []
    for ln in lines:
        if SEP not in ln:
            parts = ln.split(":", 3)
            ln = SEP.join(parts) if len(parts) == 4 else ln
        data.append(ln.encode("utf-8", "replace") + b"\n")
    coll.feed(data)
    return [row(h, extra) for h, extra in rank(lib, coll.hits, q)]


# ── the list pickers (:DocsSymbol <set>, :DocsFile): one ranking rule ──
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
ALSO_RE = re.compile(r"\(also ([^)]*)\)")


def _list_names(row, kind):
    """The names a list row answers to: its name (the symbol, the page title,
    a man page's name), the last component of a qualified name, an alias,
    a file's stem, a README's directory, a web page's command path."""
    f = ANSI_RE.sub("", row).split("\t")
    shown = f[0] if kind == "file" else (f[0] + " " + (f[1] if len(f) > 1 else ""))
    names = []
    if kind == "sym":
        name = f[0].strip()
        names.append(name)
        for a in ALSO_RE.findall(f[1] if len(f) > 1 else ""):
            names.extend(x.strip() for x in a.split(","))
    else:
        d = f[0].lstrip("\u00b7 ").strip()
        title = d.split("  [", 1)[0].strip()
        if title.startswith("API: "):
            title = title[5:]
        # ("qemu_mode/README.md  High-performance ...", "custom_mutators.md  Custom
        # Mutators in AFL++": a file name may lead; the page's title is the part
        # that is not one)
        parts = [x.strip() for x in title.split("  ") if x.strip()]
        fileish = [x for x in parts if re.search(r"(/|\.(md|rst|txt|html?|h|adoc)$)", x)]
        titles = [x for x in parts if x not in fileish] or parts[:1]
        first = titles[0] if titles else ""
        names.append(first)
        mm = re.match(r"^(\S+\(\w+\))\s", first)  # a man page's name before its description
        if mm:
            names.append(mm.group(1))
        names.append(re.split(r"\s+[\u2014\u2013-]\s+|\s+\(also ", first)[0])
        names.extend("\x02" + re.sub(r"\.(md|rst|txt|html?)$", "", x) for x in fileish)
        for a in ALSO_RE.findall(d):
            names.extend(x.strip() for x in a.split(","))
        path = f[2] if len(f) > 2 and f[2] else ""
        if not path:
            # (a row shown without its fields - "Sysfs files  [linux v7.2]
            # infiniband/sysfs.md": the path after the set label)
            mp = re.search(r"\]\s+(\S[^\t]*?)(?:\s+\(also .*)?$", d)
            path = mp.group(1).strip() if mp and "  [" in d else ""
        base = path.rsplit("/", 1)[-1]
        stem = re.sub(r"(\.\d\w*)?\.(txt|md|rst|html?|adoc)$", "", base)
        if stem and "\u2192" not in first:
            # (a file's name: after the page's own title / name; an alias row -
            # "clone3(2) -> clone(2)" - opens another page's file: not its name)
            names.append("\x02" + stem)
        if re.fullmatch(r"(?i)(readme|index)(\.(md|rst|txt|html?))?", base) and "/" in path:
            names.append("\x03" + path.rsplit("/", 2)[-2])  # a directory's README answers to the directory
        m = re.search(r"\((/[^)]*?)/?\)\s*$", d)  # a web page's location: /reference/cli/docker/exec/
        if m:
            segs = [x for x in m.group(1).split("/") if x]
            if len(segs) >= 2:
                names.append(" ".join(segs[-2:]))
    out = []
    for n in names:
        n = n.strip()
        if not n:
            continue
        if n[:1] in ("\x02", "\x03"):
            out.append(n)
            w = re.sub(r"[_-]+", " ", n[1:])
            if w != n[1:]:
                out.append(n[0] + w)
            continue
        out.append(n)
        n2 = re.sub(r"\(\d\w*\)$", "", n)  # bash(1) -> bash
        n2 = re.sub(r"(!|\(\))$", "", n2)  # tuple_list! -> tuple_list, foo() -> foo
        leaf = re.split(r"::|\.|/", n2)[-1] if re.search(r"::|\.|/", n2) else n2
        words = re.sub(r"[_-]+", " ", n2) if kind == "file" else n2  # custom_mutators -> custom mutators
        out.extend(x for x in (n2, words) if x and x != n)
        if leaf and leaf != n and leaf != n2:
            out.append("\x01" + leaf)  # (a last component: weaker than the whole name - afl-cmin.bash(8) for bash)
    return shown, out


def list_grade(q, names, shown, sens):
    """(grade, casefit): grade 0 a name is the query, 1 the last component /
    short form is, 2 a name starts with it as a word, 3 starts with it, 4
    holds it as a word, 5 holds it, 6 the row shows it elsewhere, 7 every
    word somewhere; casefit 0 when that name has it in the case typed.
    None when the row does not match."""
    nb = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2007": " "})  # (no-break spaces are spaces)
    cmpf = (lambda x: x.translate(nb)) if sens else (lambda x: x.translate(nb).lower())
    qq = " ".join(q.split())
    ql = cmpf(qq)
    best = None
    for i, n in enumerate(names):
        weak = n.startswith("\x01")
        fname = n.startswith("\x02")
        dirname = n.startswith("\x03")
        if weak or fname or dirname:
            n = n[1:]
        c = cmpf(n)
        if c == ql:
            g = 0 if i == 0 else 1 + i * 0.001  # (an earlier form - title, stem - first)
            if fname:
                g = 1.2 + i * 0.001
            if dirname:
                g = 1.3 + i * 0.001
            if weak:
                g = 1.5 + i * 0.001
            if not sens and n != qq and n.lower() == qq and any(ch.isupper() for ch in n):
                # equal only in another case (QMP for qmp): after the names
                # that start with it as typed ("qmp ref", "qmp-shell")
                g = 2.5
        elif c.startswith(ql):
            nx = c[len(ql):len(ql) + 1]
            g = 3 if (nx.isalnum() or nx == "_") else 2
        elif ql in c:
            g = 4 if re.search(r"(?<![\w])" + re.escape(ql) + r"(?![\w])", c) else 5
        else:
            continue
        key = (g, 0 if qq in n.translate(nb) else 1)
        best = key if best is None else min(best, key)
    if best is not None:
        return best
    s = cmpf(shown)
    if ql in s:
        return (6, 0 if qq in shown.translate(nb) else 1)
    if all(t in s for t in ql.split()):
        # (the rows that have the words as words first: "Implementing
        # Deserialize [serde-guide]" before serdeany::DeserializeCallback)
        part = sum(1 for t in ql.split() if not re.search(r"(?<![^\W_])" + re.escape(t) + r"(?![^\W_])", s))
        return (7 + 0.1 * part, 1)
    return None


def _page_sizes_of(lines):
    """{"pages": {page: rust rows}, "ends": {page: line where its own members end}}
    of symbol-list rows (_list_page_sizes, rank_rows_auto)."""
    pages = collections.Counter()
    for ln in lines:
        f = ln.split("\t", 5)
        if len(f) > 4 and "(rust:" in f[1]:
            pages[f[3]] += 1
    # where each page's own methods end ("## Methods from `Deref<...>`",
    # "## Trait Implementations"): a member listed after it is another
    # type's (slice::windows on Vec's page) or a trait's
    roots = {"@F": os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")),
             "@D": os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nvim", "docs")}
    real = {}
    for pg in pages:
        pre = pg[:2]
        real[roots[pre] + pg[2:] if pre in roots else pg] = pg
    ends = {}
    files = [f for f in real if os.path.exists(f)]
    import subprocess
    for k in range(0, len(files), 2000):
        try:
            o = subprocess.run(["rg", "--no-config", "-n", "-m", "1", "--with-filename", "--field-match-separator", SEP,
                                "-e", r"^## (?:Methods from|Trait Implementations|Auto Trait|Blanket Impl)", "--"]
                               + files[k:k + 2000], capture_output=True, text=True, errors="replace").stdout
        except OSError:
            break
        for ln in o.split("\n"):
            f = ln.split(SEP, 2)
            if len(f) == 3 and f[1].isdigit() and f[0] in real:
                ends[real[f[0]]] = int(f[1])
    return {"pages": pages, "ends": ends}


def _list_page_sizes(path):
    """{page: rows} of a symbol list (the size of each type's API: Vec's push
    before ByteString's), cached beside the list by its mtime."""
    cache = path + ".pages.json"
    try:
        st = os.stat(path)
        try:
            with open(cache, encoding="utf-8") as fh:
                d = json.load(fh)
            if d.get("mtime") == st.st_mtime and d.get("size") == st.st_size and "ends" in d:
                return d
        except (OSError, ValueError, KeyError):
            pass
        with open(path, encoding="utf-8", errors="replace") as fh:
            d = _page_sizes_of(fh)
        pages, ends = d["pages"], d["ends"]
        try:
            tmp = cache + ".%d" % os.getpid()
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"mtime": st.st_mtime, "size": st.st_size, "pages": pages, "ends": ends}, fh)
            os.replace(tmp, cache)
        except OSError:
            pass
        return {"pages": pages, "ends": ends}
    except OSError:
        return None


def _fold_rust_bare_hits(singles):
    """The search's form of _fold_rust_bare_items: a rustdoc item's bare-name
    row (`Mutator`) and its path row (libafl::mutators::Mutator) are one
    place; the place is kept once (seen_single), so the bare hit - the better
    grade - takes the path's name, and among equal grades the shorter path
    leads (the trait libafl::mutators::Mutator before nautilus' struct)."""
    full = {}
    for h in singles:
        if h.sym and "::" in h.sym and (h.kindname or "").startswith("rust:") and not MEMBER_KIND_RE.search(h.kindname):
            k = (h.path, h.lnum, h.kindname, h.sym.rsplit("::", 1)[-1])
            # (the item's own path - the page's title - before a re-export's,
            # then the shorter)
            rank = (0 if re.search(r"(?:^|\s)" + re.escape(h.sym) + r"(?:\s|$)", h.title or "") else 1, len(h.sym))
            if k not in full or rank < full[k][0]:
                full[k] = (rank, h)
    if not full:
        return
    for h in singles:
        if h.sym and "::" not in h.sym and "." not in h.sym and (h.kindname or "").startswith("rust:"):
            p = full.get((h.path, h.lnum, h.kindname, h.sym))
            p = p and p[1]
            if p is not None:
                h.name = p.name
                h.aux = p.aux
                h.sym = p.sym


def _fold_rust_bare_items(scored):
    """A rustdoc item is indexed under its path and under its bare name
    (docsbuild.compute_symbols: the name code writes after a `use`), both at
    the item's title line. When both match, the picker lists the item ONCE:
    the path row (it says where the item lives, with its "(also ...)" forms),
    ranked with the bare name's grade, and among equal grades by the path's
    place in the list (shortest path first: libafl::mutators::Mutator before
    libafl::common::nautilus::grammartec::mutator::Mutator). Members keep
    their own rule (one row per place, the Type::member form)."""
    full = {}
    for k, x in enumerate(scored):
        f = ANSI_RE.sub("", x[3]).split("\t")
        if len(f) > 4 and "::" in f[0]:
            mk = re.match(r"\s*\((rust:[^)]*)\)", f[1])
            if mk and not MEMBER_KIND_RE.search(mk.group(1)):
                full.setdefault((f[3], f[4], mk.group(1), f[0].rsplit("::", 1)[-1]), []).append(k)
    if not full:
        return scored
    drop, out = set(), []
    for k, x in enumerate(scored):
        f = ANSI_RE.sub("", x[3]).split("\t")
        mk = re.match(r"\s*\((rust:[^)]*)\)", f[1]) if len(f) > 4 and "::" not in f[0] else None
        ks = full.get((f[3], f[4], mk.group(1), f[0])) if mk else None
        if ks:
            # (the item's own path - the page's title - before a re-export's)
            best = min(ks, key=lambda j: scored[j][1][1:2] + (scored[j][2],))
            if best not in drop:
                drop.add(best)
                y = scored[best]
                x = (min(x[0], y[0]), min(x[1], y[1]), y[2], y[3])
        out.append(x)
    return [x for k, x in enumerate(out) if k not in drop]


def rank_list(rows, query, kind, sizes=None):
    """The rows of a list picker that match `query`, best first: the shared
    rule of :DocsSymbol <set> and :DocsFile (and the tests' helper). Ties keep
    the list's own order (shortest name first)."""
    q = " ".join(query.split())
    if not q:
        return list(rows)
    sens = any(c.isupper() for c in q)  # (fzf's smart case)
    scored = []
    for i, r in enumerate(rows):
        shown, names = _list_names(r, kind)
        g = list_grade(q, names, shown, sens)
        if g is not None:
            # (a file that is no document - "\u00b7 frida.map" - after the pages)
            # (and a generated API page - "API: cmplog.h" - after the guides)
            plain = ANSI_RE.sub("", r)
            nondoc = (2 if plain.startswith("\u00b7 ") else 1 if plain.startswith("API: ") else 0) if kind == "file" else 0
            if kind == "file" and " \u2192 " in plain.split("\t", 1)[0] and g[0] < 1.1:
                # an alias row ("sd_bus_error_map(3) \u2192 sd_bus_error_add_map(3)")
                # right after the page that lists that name: the page first
                g = (1.1,) + tuple(g[1:])
            if kind == "sym":
                # (a method / field named so after the item of that name:
                # std::os::windows before ByteStr::windows)
                mk = re.match(r"[^\t]*\t\s*\(([^)]*)\)", plain)
                if mk and mk.group(1).startswith("rust:") and MEMBER_KIND_RE.search(mk.group(1)):
                    # (its bare form "push" counts as Type::push, a last component)
                    g = (max(g[0], 1.5) + 0.05,) + tuple(g[1:])
                    if sizes:
                        # (among the members: the type's own methods before those
                        # it has from Deref or a trait impl; then the type with
                        # the larger API first)
                        f = plain.split("\t", 6)
                        pg = f[3] if len(f) > 4 else ""
                        end = sizes["ends"].get(pg)
                        own = 1 if (end and f[4].isdigit() and int(f[4]) > end) else 0
                        g = g + (own, -min(sizes["pages"].get(pg, 0), 5000))
            if kind == "sym":
                # (the item's own path - the page's title - before its re-exports
                # of the same name: libafl::inputs::bytes::BytesInput, then
                # libafl::inputs::BytesInput)
                f2 = plain.split("\t", 2)
                nm = f2[0]
                canon = 0 if (len(f2) > 1 and "::" in nm and re.search(r"\] [A-Z][\w ]* " + re.escape(nm) + r"(?:\s|$)", f2[1])) else 1
                g = tuple(g[:1]) + (canon,) + tuple(g[1:]) if g[0] < 2 else g
            scored.append((nondoc, g, i, r))
    if kind == "sym":
        scored = _fold_rust_bare_items(scored)
    scored.sort(key=lambda x: x[:3])
    if kind == "sym":
        # rustdoc indexes a member three times (std::vec::Vec::push,
        # Vec::push, push): one row per place, the Type::member form, which
        # says whose member it is
        seen, kept = {}, []
        for x in scored:
            f = ANSI_RE.sub("", x[3]).split("\t")
            mk = re.match(r"\s*\(([^)]*)\)", f[1]) if len(f) > 4 else None
            if mk and mk.group(1).startswith("rust:") and MEMBER_KIND_RE.search(mk.group(1)):
                place = (f[3], f[4])
                if place in seen:
                    continue
                seen[place] = len(kept)
            kept.append(x)
        # (shown in the Type::member form when that row also matched)
        byplace = {}
        for x in scored:
            f = ANSI_RE.sub("", x[3]).split("\t")
            if len(f) > 4 and f[0].count("::") == 1:
                byplace.setdefault((f[3], f[4]), x[3])
        out = []
        for x in kept:
            f = ANSI_RE.sub("", x[3]).split("\t")
            out.append(byplace.get((f[3], f[4]), x[3]) if len(f) > 4 and "::" not in f[0] else x[3])
        return out
    return [x[3] for x in scored]


def list_kind(rows):
    """"sym" / "file" for rows of a list picker (tab fields: a symbol row's
    second field is "  (kind) ...", a file row's is a one-letter kind), else
    None (menus, plain lists)."""
    plain = 0
    for r in rows[:20]:
        f = r.split("\t")
        if len(f) >= 4 and f[1].startswith("  ("):
            return "sym"
        if len(f) >= 4 and len(f[1]) == 1 and f[1] in "fwrmyuz":
            return "file"
        if len(f) == 1 and re.search(r"  \[[^\]]+\]", ANSI_RE.sub("", r)):
            plain += 1
    # (:DocsFile rows shown without their fields: "title  [set] path")
    return "file" if rows and plain >= min(len(rows), 20) * 0.8 else None


def rank_rows_auto(rows, query):
    """rank_list for a list picker's rows, None for anything else: the
    helper the task harnesses call where they used fzf --filter."""
    kind = list_kind(rows)
    if not kind:
        return None
    # (the live command's tie rule for Rust members: the larger API first)
    sizes = None
    if kind == "sym" and any("(rust:" in r for r in rows[:2000]):
        key = (len(rows), rows[0], rows[-1])
        sizes = _SIZES_MEMO.get(key)
        if sizes is None:
            sizes = _SIZES_MEMO[key] = _page_sizes_of(rows)
    return rank_list(rows, query, kind, sizes)


_SIZES_MEMO = {}


def list_main(path, kind, query):
    """list FILE KIND QUERY: the picker's live command. ripgrep picks the
    candidate lines (the longest word, a fixed string), Python ranks them."""
    q = " ".join(query.split())
    width = row_width()
    if not q:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                sys.stdout.write(fit_list_row(ln.rstrip("\n"), width) + "\n" if width else ln)
        return 0
    import subprocess
    if kind == "auto":
        with open(path, encoding="utf-8", errors="replace") as fh:
            kind = list_kind([next(fh, "") for _ in range(20)]) or "file"
    term = max(q.split(), key=len)
    sens = any(c.isupper() for c in q)
    if len(q) <= 2:
        # (one or two characters: the names that start with them, as the
        # symbol search does; a substring of 500,000 rows is no answer)
        argv = ["rg", "--no-filename", "--no-line-number", "-s" if sens else "-i", "-e", "^" + re.escape(q), "--", path]
    else:
        argv = ["rg", "--no-filename", "--no-line-number", "-F", "-s" if sens else "-i", "-e", term, "--", path]
    try:
        out = subprocess.run(argv, capture_output=True, text=True, errors="replace").stdout
    except OSError:
        out = ""
    lines = out.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    del lines[(8000 if len(q) <= 2 else 60000):]  # (the list is shortest name first: the best come early)
    try:
        sizes = _list_page_sizes(path) if kind == "sym" and any("(rust:" in ln for ln in lines[:2000]) else None
        sys.stdout.write("".join(fit_list_row(r, width) + "\n" for r in rank_list(lines, q, kind, sizes)))
        sys.stdout.flush()
    except BrokenPipeError:
        os._exit(0)
    return 0


def main(argv):
    """run CTX QUERY: search and print ranked rows (what the picker runs).
    rank CTX QUERY: rank rg output given on stdin (tests).
    pattern QUERY: print the literal-mode pattern (tests)."""
    import signal
    if len(argv) >= 3 and argv[1] == "pattern":
        pat, ml = literal_pattern(argv[2])
        sys.stdout.write(pat + "\n" + ("1" if ml else "0") + "\n")
        return 0
    if len(argv) >= 5 and argv[1] == "list":
        return list_main(argv[2], argv[3], argv[4])
    if len(argv) < 4 or argv[1] not in ("run", "rank", "symbols"):
        sys.stderr.write("usage: docs_grep_fmt.py run|rank CTX.json QUERY | pattern QUERY\n")
        return 2
    signal.signal(signal.SIGTERM, _die)
    signal.signal(signal.SIGHUP, _die)
    mode, query = argv[1], argv[3]
    if not query.strip():
        return 0
    with open(argv[2], encoding="utf-8") as fh:
        ctx = json.load(fh)
    q = Query(query, bool(ctx.get("regex")))
    global ROW_QUERY
    ROW_QUERY = query.strip()
    lib = Lib(ctx)
    start = time.monotonic()
    deadline = start + float(ctx.get("budget", BUDGET))
    max_lines = int(ctx.get("max_lines", MAX_LINES))
    out = sys.stdout
    coll = Collector(lib, q, deadline, max_lines)
    shown = set()
    first = []
    header_done = False
    case_note = ""
    small = big = []
    if mode == "rank":
        coll.feed(sys.stdin.buffer)
    elif mode == "symbols":
        # :DocsSymbol over every index: ripgrep on the index files (the name
        # anywhere on the row; parse keeps rows whose NAME matches), ranked
        # exact name first, then names starting with it, shortest first
        global SYMBOL_VIEW
        SYMBOL_VIEW = True
        c2 = dict(ctx)
        c2["regex"] = True
        pat = esc_name(q.norm)
        # in the name column only: column 1 of a symbols.tsv row, column 3
        # (after tree and section) of the man index
        if "::" in q.norm and not q.norm.startswith("::"):
            # a C++ name also matches with inline namespaces / aliases between
            # its components (std::views::filter -> std::ranges::views::filter)
            comps = [esc_name(c) for c in q.norm.split("::")]
            pat = "(?:[A-Za-z_][\\w]*::)*".join(c + "::" for c in comps[:-1]) + "(?:[A-Za-z_][\\w]*::)*" + comps[-1]
            q.loose_ns = re.compile(pat.replace("\\w", "\\w"), 0 if q.sensitive else re.I)
        if len(q.norm) <= 2:
            # one or two characters: names that start with them (or whose last
            # component does); a substring of every name is no answer
            pat = "^(?:[^\\t]*\\t[^\\t]*\\t)?(?:[^\\t]*(?:::|\\.))?" + pat
        else:
            pat = "^(?:[^\\t]*\\t[^\\t]*\\t)?[^\\t]*" + pat
        argv = ["rg"] + list(ctx.get("rg_args") or []) + ["--field-match-separator", SEP, case_flag(query),
                                                          "-e", pat, "--"] + list(ctx.get("paths") or [])
        run_rg(argv, coll)
    else:
        paths = expand_webcache(lib, list(ctx.get("paths") or []))
        small = [p for p in paths if p.endswith("/symbols.tsv") or p == lib.fly]
        big = [p for p in paths if p not in small]
        # Pass 1: the symbol indexes and on-the-fly indexes (small files):
        # an exact name match is the documenting place; it goes out at once.
        if small:
            run_rg(rg_argv(ctx, query, small), coll)
            dq = re.fullmatch(r"([A-Za-z_]\w*)((?:\.[A-Za-z_]\w*)*)\.([A-Za-z_]\w*)", q.norm) if not ctx.get("regex") else None
            if dq and not any(h.tier == 0 and h.sub == 0 for h in coll.hits):
                # a dotted name the index writes with more modules between
                # (claripy.SI -> angr.rustylib.claripy.ast.bv.SI): the index
                # rows whose name has these components in order, the last last
                comps = [dq.group(1)] + [c for c in dq.group(2).split(".") if c] + [dq.group(3)]
                lp = r"(?:^|\.)" + r"\.(?:[A-Za-z_]\w*\.)*".join(re.escape(c) for c in comps) + r"$"
                q.loose_ns = re.compile(lp, 0 if q.sensitive else re.I)
                pat = r"^(?:[^\t]*\.)?" + r"\.(?:[A-Za-z_]\w*\.)*".join(re.escape(c) for c in comps) + r"\t"
                argv = ["rg"] + list(ctx.get("rg_args") or []) + ["--field-match-separator", SEP, case_flag(query),
                                                                  "-e", pat, "--"] + small
                run_rg(argv, coll)
            man_in_scope = any(p.startswith(lib.data + "/man") for p in paths)
            early = [] if (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", q.norm) and man_in_scope) else \
                [h for h in coll.hits if h.tier == 0 and h.sub == 0 and h.casefit == 0 and not h.trans and h.kind != "m"]
            # (a C name waits for the man pages when they are searched: the one
            # that defines it leads; a scope without them - linux, qemu - shows
            # its index's exact row at once while ripgrep reads the pages, when
            # there is exactly one: several are ordered with the pages' help)
            if len(early) > 1:
                early = []
            for h, extra in rank(lib, early, q):
                r = row(h, extra)
                first.append(r)
                shown.add((h.path, h.lnum, h.name))
            if first:
                emit(out, ([] if ctx.get("no_header") else [header_line("")]) + first)
                header_done = True
        # Pass 2: everything else, ranked together with pass 1's partial matches.
        if big:
            run_rg(rg_argv(ctx, query, big), coll)
        # Pass 2b: the converted copies of a raw RST/DocBook tree's files
        if lib.conv_map():
            run_rg(rg_argv(ctx, query, list(lib.conv_map())), coll)
        # Pass 3: the headers of header-documented sets (whole library only)
        if ctx.get("extra_paths"):
            c3 = dict(ctx)
            c3["rg_args"] = ctx.get("extra_rg_args") or []
            run_rg(rg_argv(c3, query, ctx["extra_paths"]), coll)
        # An identifier typed in a case the docs never use (CmpLog for cmplog):
        # nothing matched case-sensitively, so search again ignoring case and say so.
        if not coll.hits and not ctx.get("regex") and case_flag(query) == "-s" and not ctx.get("force_insensitive"):
            ci = dict(ctx)
            ci["force_insensitive"] = True
            q = Query(query.lower(), False)  # ranking compares without case too
            coll2 = Collector(lib, q, time.monotonic() + float(ctx.get("budget", BUDGET)), max_lines)
            for part in ([small] if small else []) + ([big] if big else []):
                run_rg(rg_argv(ci, query, part), coll2)
            if coll2.hits:
                coll = coll2
                case_note = "No match in the case typed (%s): showing matches in any case." % query
    # Pass 4: a few words that never occur as a phrase ("explore find avoid"):
    # the lines that hold all of them, below every phrase hit
    words = q.norm.split()
    if mode == "run" and not ctx.get("regex") and 2 <= len(words) <= 5 and len(coll.hits) < 5 \
            and all(re.fullmatch(r"[\w.:-]+", w) for w in words):
        pat = "^" + "".join(r"(?=.*(?<![\w])%s(?![\w]))" % re.escape(w) for w in words)
        c4 = dict(ctx)
        c4["regex"] = True
        argv = ["rg"] + list(ctx.get("rg_args") or []) + ["--field-match-separator", SEP, case_flag(query), "-P",
                                                         "-e", pat, "--"] + (small + big if (small or big) else paths)
        loose = Query(query, False)
        loose.rx = re.compile(pat, 0 if loose.sensitive else re.I)
        coll4 = Collector(lib, loose, time.monotonic() + 0.8, max_lines)
        run_rg(argv, coll4)
        seen4 = {(h.path, h.lnum) for h in coll.hits}
        for h in coll4.hits:
            if (h.path, h.lnum) not in seen4 and h.group is not None:
                h.tier, h.sub = 4, 3
                coll.hits.append(h)
    # Pass 5: a qualified name the docs write bare on its module's page
    # (enum.CONFORM: "CONFORM" in enum's page; inspect.AGEN_CLOSED): the leaf,
    # on the pages whose title or path names the module
    # (the query as typed: the case retry above lowercased q)
    mq = re.fullmatch(r"([A-Za-z_][\w.]*)\.([A-Za-z_]\w*)", query.strip()) if not ctx.get("regex") else None
    def _names_it(h):
        # (a hit that shows the name itself, not only a longer one it begins:
        # configparser.InterpolationError for configparser.Interpolation)
        if h.trans >= 0.6 or CHANGELOG_RE.search(os.path.basename(h.path)) or "/whatsnew/" in h.path:
            return False  # (release notes name things; they do not document them)
        if h.tier == 0 and h.sub <= 0.5:
            return True  # (an index row of exactly that name: pydoc's numpy.dtypes module)
        if h.name and q.rx is not None and q.rx.match(re.sub(r"\x1b\[[0-9;]*m", "", h.name).strip()) \
                and not re.match(r"\w", re.sub(r"\x1b\[[0-9;]*m", "", h.name).strip()[len(q.norm):len(q.norm) + 1]):
            return True
        t = h.sym or clean(h.text) or h.text or ""
        for m in (q.rx.finditer(t) if q.rx is not None else []):
            if not re.match(r"\w", t[m.end():m.end() + 1]):
                return True
        return False
    only_longer = bool(coll.hits) and mq is not None and not any(_names_it(h) for h in coll.hits[:3000])
    ci_only = bool(case_note) and mq is not None  # (only matches in another case: difflib.match for difflib.Match)
    if mode == "run" and mq and (not coll.hits or only_longer or ci_only):
        mod, leaf = mq.group(1), mq.group(2)
        had = len(coll.hits)
        lq = Query(leaf, False)
        argv5 = rg_argv(ctx, leaf, small + big if (small or big) else paths)
        if is_sensitive(query) and any(c.isupper() for c in leaf) and not lq.sensitive:
            # (the leaf keeps the case the qualified name gave it: Match in
            # difflib.Match, not every "match")
            lq.sensitive, lq.cmp = True, lq.norm
            lq.rx = re.compile(lq.rx.pattern) if lq.rx is not None else None
            argv5 = [("-s" if a == "-i" else a) for a in argv5]
        c5 = Collector(lib, lq, time.monotonic() + 0.8, max_lines)
        run_rg(argv5, c5)
        # (the module, else its parent: multiprocessing.dummy.Lock on the
        # multiprocessing page, os.stat_result.st_creator on os's)
        parts = mod.split(".")
        for k in range(len(parts), 0, -1):
            modl = ".".join(parts[:k]).lower()
            for h in c5.hits:
                where = ((h.title or "") + " " + (h.label or "") + " " + h.path).lower()
                if (modl in where or modl.replace(".", "/") in where) and lq.word(clean(h.text) or h.text):
                    coll.hits.append(h)
            if len(coll.hits) > had:
                mod = ".".join(parts[:k])
                break
        if ci_only and len(coll.hits) > had:
            # (the name in the case typed on its module's page leads; the other-case rows follow)
            for h in coll.hits[:had]:
                h.tier = max(h.tier, 4)
        if len(coll.hits) > had:
            case_note = "No match for %s as written: showing %s on %s's pages%s." % (
                query, leaf, mod, " (and longer names)" if had else "")
    rows = []
    for m in list(dict.fromkeys(coll.msgs))[:20]:  # (each pass reports an invalid regex)
        rows.append(message("x", m))
    ranked = [(h, e) for h, e in rank(lib, coll.hits, q) if (h.path, h.lnum, h.name) not in shown]
    for h, extra in ranked[:MAX_ROWS]:
        rows.append(row(h, extra))
    if len(ranked) > MAX_ROWS:
        rows.append(message("x", "%s… %d more rows not shown: add words to narrow.%s" % (C_DIM, len(ranked) - MAX_ROWS, C_OFF)))
    if coll.truncated:
        rows.append(message("x", "%sRanked the first %d matching lines only (too many to rank in time): add words to narrow.%s"
                            % (C_DIM, coll.n, C_OFF)))
    head = case_note  # (said in fzf's header line, never as a row)
    if not coll.hits and coll.truncated:
        # (never an empty "No match" for a search that was cut off)
        head = "The search timed out before finding a match for \u201c%s\u201d (%d lines read): try again, " \
               "or add words to narrow." % (query, coll.n)
        rows.append(message("n", head))
    elif not coll.hits and not coll.msgs:
        # said in fzf's header (the first output line, --header-lines=1),
        # so the counter stays an honest 0/0
        elsewhere = find_elsewhere(lib, ctx, query, deadline + 1.0) if mode == "run" and ctx.get("global_paths") else ""
        head = none_line(ctx, query, elsewhere)
        if mode == "run" and ctx.get("source_rg_args") and ctx.get("paths"):
            n_src = count_files(ctx, query, ctx["source_rg_args"], ctx["paths"], deadline + 1.5)
            if n_src:
                where = (":Docs %s > Source API / Explore source" % ctx["label"].split()[0]) \
                    if ctx.get("scoped") and ctx.get("label") else "Source API / Explore source"
                head = "%d source file%s match \u201c%s\u201d: ctrl-s includes source files, or %s. %s" % (
                    n_src, "" if n_src == 1 else "s", query, where, head)
        if ctx.get("no_header"):
            rows.append(message("n", head))
    if not header_done and not ctx.get("no_header"):
        rows.insert(0, header_line(head))
    try:
        emit(out, rows)
    except BrokenPipeError:
        pass
    if ctx.get("timing"):
        sys.stderr.write("docs_grep_fmt: %.0f ms, %d lines\n" % ((time.monotonic() - start) * 1000, coll.n))
    return 0


def count_files(ctx, query, rg_args, paths, deadline):
    """How many files under `paths` match with these rg options (bounded)."""
    c2 = dict(ctx)
    c2["rg_args"] = [a for a in rg_args if a not in ("--line-number", "--column", "--no-heading")]
    argv = rg_argv(c2, query, paths)
    argv.insert(1, "--files-with-matches")
    n = 0
    try:
        proc = Proc(argv, False)
    except OSError:
        return 0
    _CHILDREN.append(proc)
    for _ in proc.stdout:
        n += 1
        if time.monotonic() > deadline:
            proc.kill()
            break
    proc.wait()
    return n


def find_elsewhere(lib, ctx, query, deadline):
    """On a scoped miss: which other sets have the text (pages per set)."""
    c2 = dict(ctx)
    c2["rg_args"] = [a for a in (ctx.get("global_rg_args") or []) if a not in ("--line-number", "--column", "--no-heading")]
    argv = rg_argv(c2, query, ctx["global_paths"])
    argv.insert(1, "--files-with-matches")
    counts = {}
    try:
        proc = Proc(argv, False)
    except OSError:
        return ""
    _CHILDREN.append(proc)
    for bline in proc.stdout:
        path = bline.decode("utf-8", "replace").rstrip("\n")
        if path.endswith("symbols.tsv") or "/.flyidx/" in path:
            continue
        m = re.search(r"/\.webcache/(?:local/)?([0-9a-f]{64})\.txt$", path)
        if m:
            meta = lib.titles().get(m.group(1))
            name = meta[0] if meta else (lib.rendered().get(m.group(1)) or {}).get("set") or "web"
        else:
            name = lib.label(path)[0].strip("[]") or "library"
        counts[name] = counts.get(name, 0) + 1
        if time.monotonic() > deadline:
            proc.kill()
            break
    proc.wait()
    if not counts:
        return ""
    best = sorted(counts.items(), key=lambda kv: -kv[1])[:4]
    return ", ".join("%s (%d page%s)" % (n, c, "" if c == 1 else "s") for n, c in best)


def header_line(text):
    """fzf's header line (first line of every result): empty, or the
    "nothing found" message. Hidden fields as a message row."""
    return message("n" if text else "x", text)


def none_line(ctx, query, elsewhere=""):
    if elsewhere:
        return "No match for \u201c%s\u201d in %s, but found in %s: ctrl-a searches all sets." % (
            query, ctx.get("label") or "this set", elsewhere)
    # (where names only the code has are found - a define, an option, a
    # trace event - said first, for every query and set: the pointer the
    # header always carries, also when the line is cut to the window)
    where = (":Docs %s > Source API / Explore source" % ctx["label"].split()[0]) if ctx.get("scoped") and ctx.get("label") \
        else "Source API / Explore source"
    name_like = " " not in query.strip()  # (a name, an option, a define: not a phrase)
    steps = []
    if ctx.get("scoped"):
        steps.append("ctrl-a: search all sets")
    if not ctx.get("source"):
        steps.append("ctrl-s: include source files")
    if not ctx.get("versions"):
        steps.append("ctrl-v: all versions")
    if not ctx.get("translations"):
        steps.append("ctrl-t: translations")
    steps.append("ctrl-r: regex mode" if not ctx.get("regex") else "ctrl-r: literal mode")
    if name_like:
        return "No match for \u201c%s\u201d in %s. Names only the code has: %s. Or try fewer or different words, %s." % (
            query, ctx.get("label") or "the library", where, ", ".join(steps))
    return "No match for \u201c%s\u201d in %s. Try fewer or different words, or %s." % (
        query, ctx.get("label") or "the library", ", ".join(steps))


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (BrokenPipeError, KeyboardInterrupt):
        _die()
    except Exception as e:  # one readable row, never a traceback in the list
        try:
            sys.stdout.write(message("x", "docs search failed: %s: %s" % (type(e).__name__, e)) + "\n")
            sys.stdout.flush()
        except Exception:
            pass
        sys.exit(1)
