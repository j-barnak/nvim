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
import functools
import json
import math
import os
import re
import sys
import time

BUDGET = 1.2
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
FENCED_DEF_RE = re.compile(r"^\s*(?:#\s*define\s+\w+\(|(?:pub\s+)?(?:typedef\s+)?(?:struct|enum|union|class|trait)\s+\w+\s*\{?\s*$)")
CHANGELOG_RE = re.compile(r"(?i)^(?:change[-_ ]?log|changes|news|history|release[-_ ]?notes)(?:[-_.]?\d[\w.-]*)?\.(?:md|rst|txt|markdown)$|^(?:CHANGELOG|ChangeLog|NEWS|CHANGES)$")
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


def clean(text):
    """Text as the reader sees it: no markdown escapes, link targets, roles,
    emphasis or code-span marks."""
    t = ESCAPE_RE.sub(r"\1", text)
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
    m = re.match(r"^(?:[\w\s*&<>:,\[\]]*?[\s*&])?([A-Za-z_~][\w.:~]*)\s*\(", t)
    if m:
        return t, m.group(1)
    m = re.match(r"^(-{1,2}[\w.-]+)", t)
    if m:
        return t, m.group(1)
    m = re.match(r"^(?:class|struct|enum|union|module|function|macro|type|data|exception)\s+([\w.:]+)", t)
    if m:
        return t, m.group(1)
    return t, t.split(" ")[0] if t else ""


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
            m = {}
            try:
                with open(self.ctx["map"], encoding="utf-8", errors="replace") as fh:
                    for ln in fh:
                        p = ln.rstrip("\n").split("\t")
                        if len(p) >= 3:
                            m[p[0]] = (p[1], p[2], p[3] if len(p) > 3 else "")
            except (OSError, KeyError):
                pass
            self._titles = m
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
    r"|[A-Za-z_][\w.:]*\s*\(|(?:struct|enum|union|typedef|class|def|fn|pub|func|static|extern|inline|const"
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
        sig = name != full and (name + "(") in full and q.rx is not None and not q.regex
        if sig and not q.name_eq(name) and q.grade(name) >= 3:
            # a signature heading that has it only among its parameters
            # (`bool qdev_realize(DeviceState *dev, ..., Error **errp)` for
            # "Error **errp", `int kunit_platform_driver_register(..., struct
            # platform_driver *drv)`): a use of it, not where it is documented
            return 4, 2, len(m.group(1)) * 1000 + len(full)
        # (a signature heading is graded by the name it declares, not by the
        # parameters that follow it)
        g = q.grade(name) if sig else min(q.grade(full), q.grade(name) if name != full else 4)
        if g == 1 and C_NAME_RE.fullmatch(q.norm or "") and not q.name_eq(name):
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
            if q.name_eq(name) or q.name_eq(name.split("(")[0].strip()):
                return 2, 0, len(name)
            g = q.grade(name)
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
    t = text.replace("\t", " ").strip()
    return t[:200] + ("…" if len(t) > 200 else "")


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
        else:
            tier, sub = (0, 0) if q.name_eq(sym) else (2, min(q.grade(sym), 3))
            if tier == 2 and sub == 1 and C_NAME_RE.fullmatch(q.norm or "") and \
                    re.match(re.escape(q.norm) + r"\w", sym.split("::")[-1].split(".")[-1], 0 if q.sensitive else re.I):
                tier, sub = 4, -0.5  # (platform_driver_unregister for platform_driver: a related name)
            if tier == 0 and kindname.endswith(":envvar"):
                sub += 0.1  # (CMAKE_BUILD_TYPE: the CMake variable before the environment variable)
            if tier == 0 and not q.full(sym):
                sub = 1  # only the last component (angr's ...pthread.pthread_mutex_lock)
                if not q.regex and not SYMBOL_VIEW and re.fullmatch(r"[a-z]+", q.norm):
                    # a plain word ("objective"): a member of that name
                    # (StdFuzzer::objective) after the docs' headings about it
                    tier, sub = 2, 1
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
        dirp = os.path.dirname(path)
        if where.startswith("@") and os.path.basename(dirp) == "pydoc-names":
            # pydoc's name index (every module of every Python package):
            # the page when it is rendered, else the row that renders it
            m = pydoc_module(dirp, where[1:])
            if not m:
                return None
            _n, mod, key, title, sha = m[:5]
            local = os.path.dirname(dirp)
            cf = os.path.join(local, sha + ".txt")
            if os.path.exists(cf):
                ln = pydoc_anchor(cf, sym) or 1
                return Hit(kind="r", path=cf, lnum=ln, col=1, text="", exact=1, provider="pydoc", title=title,
                           label="[pydoc] %s" % title, tier=tier, sub=sub, aux=len(sym), group=None, prov="pydoc",
                           name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                           sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
            return Hit(kind="z", path="", lnum=1, col=1, text="pydoc:@%s#%s" % (_n, sym), exact=1, provider="pydoc",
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
        if not re.match(r"https?://", where):  # rows naming pages beside the index
            lab, rest, title, prov, ver = lib.label(os.path.join(dirp, where))
            # (a generated API page's index row after the hand-written docs' own
            # row: the page about KF_ACQUIRE, its "### KF_ACQUIRE flag" heading or
            # the page titled for BPF_MAP_TYPE_PERCPU_HASH, before btf.h's entry;
            # still above every page that only mentions the name)
            if "/api/" in path and tier <= 1 and kindname.startswith("c:"):
                tier = 3
                bare_decl = not lib.api_entry_documented(os.path.join(dirp, where), sl)
                if bare_decl and kindname == "c:function":
                    # a function's bare prototype (copy_to_user in uaccess.h):
                    # its signature, after the hand-written headings and
                    # definitions, before pages that only mention it
                    tier, sub = 3, 0.5
                elif bare_decl:
                    # an enumerator in its enum, a macro's one-line expansion:
                    # after the sentences of the hand-written docs that
                    # mention it, before the lines of their code that use it
                    tier, sub = 4, 0.5
            else:
                bare_decl = False
            return Hit(kind="f", path=os.path.join(dirp, where), lnum=sl, col=1, text="", exact=1,
                       trans=0.5 if "/api/" in path and not (bare_decl and tier == 4) else 0,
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
        return Hit(kind="w", path=cf, lnum=sl, col=1, provider=fset, title=title, text="", exact=1,
                   label="[%s] %s" % (fset, title), tier=tier, sub=sub, group=None, prov=fset, aux=len(sym),
                   trans=1 if TRANSLATION_RE.search(where) else 0,
                   name="%s  %s(%s, API index)%s" % (sym, C_API, kindname, C_OFF),
                   sym=sym, kindname=kindname, casefit=0 if q.raw in sym else 1)
    # A hit only inside a link destination (`](...#command-QMP-...)`) or a
    # markup attribute is not text the reader sees: dropped. (82% of the raw
    # lines for `qmp` in QEMU's docs were such URLs.)
    if " " not in q.norm and ("](" in text or "<" in text or "\\" in text or "`" in text) \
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
                       trans=1 if TRANSLATION_RE.search(url) else (0.5 if prov.endswith("-api") else 0))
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
                else:
                    tier, sub, aux = (1, -1, 0) if q.name_eq(name) else (2, 0, len(name))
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
            # API-index row still leads for the exact name)
            tier = 4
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


def row(h, extra=""):
    if SYMBOL_VIEW and h.sym:
        disp = "%s  %s(%s)%s  %s%s%s" % (h.sym, C_DIM, h.kindname, C_OFF, C_LABEL, h.label, C_OFF)
    elif h.name:
        disp = "%s%s%s%s  %s" % (C_LABEL, h.label, C_OFF, "", h.name)
    else:
        disp = "%s%s%s%s:%d%s  %s" % (C_LABEL, h.label, C_OFF, C_LNUM, h.lnum, C_OFF, snippet(clean(h.text) or h.text))
    if extra:
        disp += "  " + C_DIM + extra + C_OFF
    if RANK_DEBUG:
        disp += "  {t%s tr%s tm%s s%s c%s}" % (h.tier, h.trans, getattr(h, "tmatch", "-"), h.sub, getattr(h, "casefit", "-"))
    fields = [disp.replace("\t", " "), h.kind, h.path, str(h.lnum), str(h.col), h.provider or "",
              (h.title or "").replace("\t", " "), h.text.replace("\t", " ")[:TEXT_MAX], str(h.exact)]
    return "\t".join(fields)


def message(kind, text):
    return "\t".join([text.replace("\t", " "), kind, "", "0", "0", "", "", "", "0"])


def rank(lib, hits, q=None):
    """Collapse per page and order best first."""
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
                ext_q = re.fullmatch(r"([A-Za-z][\w-]*)\.[a-z]{2,5}", q.norm)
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
                elif not q.regex and len(nq) >= 4 and ns.startswith(nq) and h.group not in exact_pages:
                    # a page named after the topic the query begins (bpf_iter ->
                    # bpf_iterators.md): above headings that merely contain it
                    exact_pages[h.group] = 0
        # (a page whose exact index row is already listed is that row: its
        # own title heading is not a second "page named for it" row)
        indexed = {h.path for h in hits if h.group is None and h.sym and h.tier <= 1}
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
    # A query that only begins a family of names (hw_compat -> hw_compat_9_2,
    # hw_compat_9_1, ... 40 of them in boards.h): the family is one row, after
    # the pages that explain it ("the hw_compat_X_Y arrays"), not 40 rows above
    family = {}
    if not SYMBOL_VIEW:
        for h in singles:
            if h.sym and h.tier >= 2 and not (q is not None and q.name_eq(h.sym)):
                family.setdefault(h.path, []).append(h)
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
        # (one name listed twice for one place: an alias row; or for one page:
        # Java/C++ overloads, FlatProgramAPI's three constructors)
        k = (h.path, h.sym) if h.sym else (h.path, h.lnum, h.name)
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
        return (1 if h.trans >= 1 else 0, h.tier, h.trans, h.tmatch if h.tier >= 1 else 0, h.sub, h.casefit,
                0 if (c_name and man_defines(h)) else 1, vrank.get((h.prov, h.ver), 0), h.aux,
                -h.count, h.label.lower(), h.lnum, size)

    out.sort(key=key)
    return out


# ── the literal-mode pattern (a port of literal_pattern in docs.lua; the
# tests compare both on a list of queries) ──
WS_ALT = r"(?:[ \t\x{a0}]|\\?\r?\n[ \t>]*)+"
SPACE_PAT = (r"(?:<[^>\n]*>`_{0,2})?(?:</[a-zA-Z][\w:.-]*>)*[*_`]*(?:\]\([^)\n]*\))?[*_`]*" + WS_ALT
             + r"(?:<[^>\n]*>`_{0,2}" + WS_ALT + r")?(?::[a-z][\w:+-]*:)?[*_`\[]*(?:<[a-zA-Z][^>\n]*>)*")
ESC_PUNCT = set("_*[]#|~`!$^=+.(){}&")
PLAIN_PUNCT = set("?/,:;@%")
CLOSE_PUNCT = set("),.;:!?]}")


def is_word(c):
    """Lua's [%w_] (ASCII letters, digits, underscore)."""
    return len(c) == 1 and (c.isascii() and (c.isalnum() or c == "_"))


def lp_open(c):
    return r"\[?" if c in "([{" else ""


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
        if c in " \t\n\v\f\r":
            while i + 1 < n and chars[i + 1] in " \t\n\v\f\r":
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
            out.append(r"(?:\\?[-\x{2010}-\x{2015}\x{2212}]|[ \t\x{a0}]+|\r?\n[ \t>]*)")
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
        first = title.split("  ")[0]
        names.append(first)
        names.append(re.split(r"\s+[\u2014\u2013-]\s+|\s+\(also ", first)[0])
        for a in ALSO_RE.findall(d):
            names.extend(x.strip() for x in a.split(","))
        path = f[2] if len(f) > 2 and f[2] else ""
        base = path.rsplit("/", 1)[-1]
        stem = re.sub(r"(\.\d\w*)?\.(txt|md|rst|html?|adoc)$", "", base)
        if stem:
            names.append(stem)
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
        out.append(n)
        n2 = re.sub(r"\(\d\w*\)$", "", n)  # bash(1) -> bash
        n2 = re.sub(r"(!|\(\))$", "", n2)  # tuple_list! -> tuple_list, foo() -> foo
        leaf = re.split(r"::|\.|/", n2)[-1] if re.search(r"::|\.|/", n2) else n2
        out.extend(x for x in (n2, leaf) if x and x != n)
    return shown, out


def list_grade(q, names, shown, sens):
    """(grade, casefit): grade 0 a name is the query, 1 the last component /
    short form is, 2 a name starts with it as a word, 3 starts with it, 4
    holds it as a word, 5 holds it, 6 the row shows it elsewhere, 7 every
    word somewhere; casefit 0 when that name has it in the case typed.
    None when the row does not match."""
    cmpf = (lambda x: x) if sens else (lambda x: x.lower())
    qq = " ".join(q.split())
    ql = cmpf(qq)
    best = None
    for i, n in enumerate(names):
        c = cmpf(n)
        if c == ql:
            g = 0 if i == 0 else 1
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
        key = (g, 0 if qq in n else 1)
        best = key if best is None else min(best, key)
    if best is not None:
        return best
    s = cmpf(shown)
    if ql in s:
        return (6, 0 if qq in shown else 1)
    if all(t in s for t in ql.split()):
        return (7, 1)
    return None


def rank_list(rows, query, kind):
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
            scored.append((g, i, r))
    scored.sort(key=lambda x: x[:2])
    return [x[2] for x in scored]


def list_kind(rows):
    """"sym" / "file" for rows of a list picker (tab fields: a symbol row's
    second field is "  (kind) ...", a file row's is a one-letter kind), else
    None (menus, plain lists)."""
    for r in rows[:20]:
        f = r.split("\t")
        if len(f) >= 4 and f[1].startswith("  ("):
            return "sym"
        if len(f) >= 4 and len(f[1]) == 1 and f[1] in "fwrmyuz":
            return "file"
    return None


def rank_rows_auto(rows, query):
    """rank_list for a list picker's rows, None for anything else: the
    helper the task harnesses call where they used fzf --filter."""
    kind = list_kind(rows)
    return rank_list(rows, query, kind) if kind else None


def list_main(path, kind, query):
    """list FILE KIND QUERY: the picker's live command. ripgrep picks the
    candidate lines (the longest word, a fixed string), Python ranks them."""
    q = " ".join(query.split())
    if not q:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                sys.stdout.write(ln)
        return 0
    import subprocess
    if kind == "auto":
        with open(path, encoding="utf-8", errors="replace") as fh:
            kind = list_kind([next(fh, "") for _ in range(20)]) or "file"
    term = max(q.split(), key=len)
    sens = any(c.isupper() for c in q)
    argv = ["rg", "--no-filename", "--no-line-number", "-F", "-s" if sens else "-i", "-e", term, "--", path]
    try:
        out = subprocess.run(argv, capture_output=True, text=True, errors="replace").stdout
    except OSError:
        out = ""
    lines = out.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    try:
        sys.stdout.write("".join(r + "\n" for r in rank_list(lines, q, kind)))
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
            man_in_scope = any(p.startswith(lib.data + "/man") for p in paths)
            early = [] if (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", q.norm) and man_in_scope) else \
                [h for h in coll.hits if h.tier == 0 and h.sub == 0 and h.casefit == 0 and not h.trans and h.kind != "m"]
            # (a C name waits for the man pages when they are searched: the one
            # that defines it leads; a scope without them - linux, qemu - shows
            # its index's exact row at once while ripgrep reads the pages)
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
    if not coll.hits and not coll.msgs:
        # said in fzf's header (the first output line, --header-lines=1),
        # so the counter stays an honest 0/0
        elsewhere = find_elsewhere(lib, ctx, query, deadline + 1.0) if mode == "run" and ctx.get("global_paths") else ""
        head = none_line(ctx, query, elsewhere)
        if mode == "run" and ctx.get("source_rg_args") and ctx.get("paths"):
            n_src = count_files(ctx, query, ctx["source_rg_args"], ctx["paths"], deadline + 1.5)
            if n_src:
                head = "%d source file%s match \u201c%s\u201d: ctrl-s includes source files. %s" % (
                    n_src, "" if n_src == 1 else "s", query, head)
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
    steps = []
    if ctx.get("scoped"):
        steps.append("ctrl-a: search all sets")
    code_name = re.fullmatch(r"[A-Za-z_]\w*", query.strip() or "x") is not None and "_" in query
    if not ctx.get("source"):
        # (a code name the docs never mention - AFL_NYX_HANDLE_INVALID_WRITE -
        # lives in the source: say where to look)
        where = (":Docs %s > Explore source" % ctx["label"].split()[0]) if ctx.get("scoped") and ctx.get("label") \
            else "Explore source"
        steps.append("ctrl-s: include source files" + (" (or %s)" % where if code_name else ""))
    elif code_name:
        steps.append("Explore source for names only the code has")
    if not ctx.get("versions"):
        steps.append("ctrl-v: all versions")
    if not ctx.get("translations"):
        steps.append("ctrl-t: translations")
    steps.append("ctrl-r: regex mode" if not ctx.get("regex") else "ctrl-r: literal mode")
    return "No match for “%s” in %s. Try fewer or different words, or %s." % (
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
