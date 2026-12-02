#!/usr/bin/env python3
"""GDB's Python API manual, one frozen set per GDB release (gdb-python-<ver>).

The set is the "Extending GDB using Python" node of the GDB manual and every
node under it (Python Commands, Python API and its 45-odd subnodes, Python
Auto-loading, Python modules: gdb.printing, gdb.types, gdb.prompt,
gdb.ptwrite), one page per node in the manual's own order.

Where the pages come from (recipes.tsv, one row per version):
  newest release   the release's own HTML, sourceware.org/gdb/download/
                   onlinedocs/gdb.html/ (what `make html` of the release made)
  older releases   their HTML is not published any more: the manual's
                   Texinfo at the gdb-<ver>-release tag, rendered with
                   makeinfo --html (docsbuild's texi2html= opt, texi_html.py)
                   under a version-specific base URL (no page online; links
                   that leave the set point at the published manual)

    gdbpy_set_idx.py index VER
        Resources/docs/gdb-python-VER/index.tsv: chapter<TAB>title<TAB>url,
        crawled from the Python node's menus (depth first = reading order).
        Chapters: the Python node itself, Python Commands, Python API (its
        intro first, then each subnode), Python Auto-loading, Python modules.
        Then `docsbuild.py set gdb-python-VER` builds the pages and their
        symbols (recipe opt symbols=module:gdbpy_set_idx -> rows()).

    gdbpy_set_idx.py nodes VER      the node list as crawled (name, url)
    gdbpy_set_idx.py oracle VER     every public name the release's source
                                    exposes to Python (gdb/python/*.c method,
                                    getset, member and module tables, the
                                    constants, gdb/python/lib/gdb/**/*.py)
    gdbpy_set_idx.py coverage VER   oracle vs symbols.tsv: what the manual
                                    does not document (upstream), and what
                                    it documents that is not in symbols.tsv

Symbol rows (rows()): every definition heading (Function:, Variable:,
Method on ...:, Instance Variable of ...:, class:) and every term of the
manual's tables that names a Python object (gdb.TYPE_CODE_*, gdb.BP_*,
gdb.COMMAND_*, gdb.PARAM_*, events.stop ...), each landing on the line that
documents it. Names are qualified as Python spells them (gdb.Value.cast,
gdb.events.stop, gdb.printing.register_pretty_printer); the manual's own
short form (Value.cast) is the last part of it, so the search finds both.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import ast
import html as htmlmod
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

REPO = "https://sourceware.org/git/binutils-gdb.git"
# The published manual (the newest release): where links that leave a set
# rendered from Texinfo point.
PUBLISHED = "https://sourceware.org/gdb/download/onlinedocs/gdb.html/"


def set_name(ver):
    return "gdb-python-" + ver


def recipe(ver):
    rows = d.load_recipes().get(set_name(ver)) or []
    rows = [r for r in rows if r["kind"] == "set"]
    if not rows:
        raise SystemExit("no recipe row for " + set_name(ver))
    return rows[0]


def versions():
    """The versions with a recipe row, newest first."""
    out = []
    for n in d.load_recipes():
        m = re.fullmatch(r"gdb-python-(\d+(?:\.\d+)*)", n)
        if m:
            out.append(m.group(1))
    return sorted(out, key=lambda v: [int(x) for x in v.split(".")], reverse=True)


def base_url(ver):
    return recipe(ver)["prefix"]


def page_html(ver, url):
    r = recipe(ver)
    return d.decode(d.fetch(d.fetch_source(r, url), delay=1.0)[0])


# ── the node tree ───────────────────────────────────────────────────────────

def _soup(html):
    from bs4 import BeautifulSoup
    return BeautifulSoup(html, "lxml")


def menu_children(soup, url):
    """(node file, menu label) of each entry of a node's menu, in order
    (makeinfo 5/6: a <table class="menu">, 7: <ul class="mini-toc">). The
    label is the node's name as the manual's menus list it."""
    out, seen = [], set()
    for box in soup.select("table.menu, ul.mini-toc"):
        for a in box.find_all("a", href=True):
            href = a["href"]
            if href.startswith(("http:", "https:", "mailto:")):
                continue
            page = urllib.parse.urljoin(url, href).partition("#")[0]
            if page not in seen:
                seen.add(page)
                out.append((page, re.sub(r"\s+", " ", a.get_text(" ", strip=True))))
    return out


SECNUM = re.compile(r"^(?:Appendix [A-Z]\s+|[0-9]+(?:\.[0-9]+)*\.?\s+|[A-Z](?:\.[0-9]+)+\.?\s+)")


def node_title(soup):
    """The node's heading without its section number."""
    for h in soup.find_all(re.compile(r"^h[1-6]$")):
        cls = " ".join(h.get("class") or [])
        if re.search(r"chapter|section|appendix|unnumbered", cls) or h.name in ("h2", "h3", "h4"):
            for a in h.select("a.copiable-link, a.copiable-anchor"):
                a.decompose()
            t = re.sub(r"\s+", " ", h.get_text(" ", strip=True)).strip()
            return SECNUM.sub("", t)
    return None


def node_name(url):
    """A node's name from its file (makeinfo writes a space as "-" and any
    other character outside [A-Za-z0-9] as _XXXX): Frame-Filter-API.html ->
    Frame Filter API, GDB_002fMI-Commands-In-Python.html -> GDB/MI Commands
    In Python. makeinfo 7 menus show the section titles instead, 5/6 the
    node names; the node name is the same for both."""
    f = url.rsplit("/", 1)[-1]
    f = f[:-5] if f.endswith(".html") else f
    return re.sub(r"_([0-9a-f]{4})", lambda m: chr(int(m.group(1), 16)), f.replace("-", " "))


def crawl(ver):
    """[(depth, title, url)] of the Python node and everything under it:
    a node is titled by its node name (Frame Filter API, Frames In Python),
    the top node by its heading."""
    base = base_url(ver)
    out, seen = [], set()

    def walk(url, depth, label):
        if url in seen:
            return
        seen.add(url)
        soup = _soup(page_html(ver, url))
        out.append((depth, node_name(url) if depth else (node_title(soup) or node_name(url)), url))
        for child, text in menu_children(soup, url):
            if child.startswith(base):
                walk(child, depth + 1, text)
    walk(base + "Python.html", 0, None)
    return out


def index_rows(ver):
    """chapter, title, url rows: the top node, then each child of it as a
    chapter holding itself and its subtree."""
    nodes = crawl(ver)
    rows, chapter = [], None
    for depth, title, url in nodes:
        if depth == 0:
            chapter = title
        elif depth == 1:
            chapter = title
        rows.append((chapter, title, url))
    return rows


def index_cmd(ver):
    rows = index_rows(ver)
    out = os.path.join(d.DOCS, set_name(ver))
    os.makedirs(out, exist_ok=True)
    d.write_atomic(os.path.join(out, "index.tsv"), "".join("%s\t%s\t%s\n" % r for r in rows))
    print("%s: %d nodes" % (set_name(ver), len(rows)))


# ── symbols ─────────────────────────────────────────────────────────────────

# A class the manual names by its short name (Value.cast) -> the module that
# defines it. Classes of the gdb module itself need no entry: anything not
# listed here, and not already qualified, is gdb.<Class>. The protocol
# "classes" the manual documents (pretty_printer, FrameFilter, the xmethod
# matcher's get_filter ...) are not Python objects of GDB's: their members
# keep the manual's spelling (pretty_printer.to_string).
SUBMODULE_CLASSES = {
    "FrameDecorator": "gdb.FrameDecorator",
    "DisassembleInfo": "gdb.disassembler", "Disassembler": "gdb.disassembler",
    "DisassemblerResult": "gdb.disassembler", "DisassemblerPart": "gdb.disassembler",
    "DisassemblerTextPart": "gdb.disassembler", "DisassemblerAddressPart": "gdb.disassembler",
    "MissingDebugHandler": "gdb.missing_debug", "MissingObjfileHandler": "gdb.missing_objfile",
    "Unwinder": "gdb.unwinder", "FrameId": "gdb.unwinder",
    "XMethod": "gdb.xmethod", "XMethodMatcher": "gdb.xmethod", "XMethodWorker": "gdb.xmethod",
    "SimpleXMethodMatcher": "gdb.xmethod",
    "PrettyPrinter": "gdb.printing", "SubPrettyPrinter": "gdb.printing",
    "RegexpCollectionPrettyPrinter": "gdb.printing", "FlagEnumerationPrinter": "gdb.printing",
    "TypePrinter": "gdb.types",
}
PROTOCOLS = {"pretty_printer", "FrameFilter", "type_printer", "type_recognizer", "frame_filter",
             "FrameDecorator_like", "matcher", "worker"}
# A node whose unqualified module-level functions belong to a submodule (the
# manual documents `register_xmethod_matcher` under "Xmethod API").
NODE_MODULE = {
    "Xmethod-API.html": "gdb.xmethod", "Disassembly-In-Python.html": "gdb.disassembler",
    "gdb_002eprinting.html": "gdb.printing", "gdb_002etypes.html": "gdb.types",
    "gdb_002eprompt.html": "gdb.prompt", "gdb_002eptwrite.html": "gdb.ptwrite",
    "Missing-Debug-Info-In-Python.html": "gdb.missing_debug",
    "Missing-Objfiles-In-Python.html": "gdb.missing_objfile",
    "Unwinding-Frames-in-Python.html": "gdb.unwinder",
}

# A node whose attributes the manual writes without their class ("Variable:
# name" under "An instance of XMethodMatcher has the following attributes").
BARE_OWNER = {"Xmethod-API.html": "gdb.xmethod.XMethodMatcher"}

DEF_HEAD = re.compile(r"^(#{2,6}) (?:(?P<cat>[^`]*?): )?`(?P<sig>[^`]+)`\s*$")
CATS = {
    "Function": "function", "Variable": "attribute", "class": "class", "Data Type": "class",
    "Method": "method", "Instance Variable": "attribute", "Constant": "data", "Command": "command",
}


def def_kind(cat, name):
    if not cat:
        return None
    c = cat.split(" on ")[0].split(" of ")[0].strip()
    k = CATS.get(c)
    if k is None:
        return None
    if k == "function" and "." in name and not name.startswith(("gdb.", "events.")):
        k = "method"
    if k == "function" and name.startswith("gdb.") and name.count(".") >= 1:
        parts = name.split(".")
        if len(parts) >= 3 and parts[-2][:1].isupper():
            k = "method"
        elif len(parts) == 2 and parts[1][:1].isupper():
            k = "class"
    return k


def qualify(name, page, owner=None):
    """The Python spelling of a name the manual writes: Value.cast ->
    gdb.Value.cast; events.stop -> gdb.events.stop; a bare function of a
    submodule's node -> gdb.<mod>.<function>. `owner` is the class of a
    "Method on <owner>:" definition."""
    if owner:
        name = owner + "." + name
    if name.startswith("gdb."):
        return name
    if name.startswith("events."):
        return "gdb." + name
    head = name.split(".")[0]
    if head in PROTOCOLS:
        return name
    if head in SUBMODULE_CLASSES:
        return SUBMODULE_CLASSES[head] + "." + name
    mod = NODE_MODULE.get(page.rsplit("/", 1)[-1])
    if "." not in name:
        return (mod or "gdb") + "." + name
    if head[:1].isupper():
        return "gdb." + name
    return name


SIG_NAME = re.compile(r"^\s*(?:class\s+)?([A-Za-z_][\w.]*)")
TERM = re.compile(r"^(\s*)- \*\*`(?P<t>[^`]+)`\*\*\s*$")
# a @table term of a module node: "register_pretty_printer (obj, printer,
# replace=False)", "TypePrinter"
TERM_CALL = re.compile(r"^([A-Za-z_]\w*)\s*(\(.*\))?$")
PYNAME = re.compile(r"^(?:gdb\.)?(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*$")


def page_rows(url, text, anc):
    """(name, kind, url, line) of one page."""
    lines = text.split("\n")
    out = []
    page = url.split("#")[0]
    in_fence = False
    cls = None   # (level, qualified name) of the class definition we are in
    for i, ln in enumerate(lines, 1):
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        s = ln.strip()
        hm = re.match(r"^(#{1,6}) ", s)
        if hm and cls and len(hm.group(1)) <= cls[0]:
            cls = None
        m = DEF_HEAD.match(s)
        if m:
            cat = (m.group("cat") or "").strip()
            sig = htmlmod.unescape(m.group("sig")).replace("\\", "")
            owner = None
            om = re.match(r"(?:Method|Instance Variable) (?:on|of) (\S+)$", cat)
            if om:
                owner = om.group(1)
            nm = SIG_NAME.match(sig)
            if not nm:
                continue
            raw = nm.group(1).rstrip(".")
            kind = def_kind(cat, (owner + "." + raw) if owner else raw)
            if kind is None:
                continue
            if not owner and "." not in raw and kind == "attribute" and BARE_OWNER.get(page.rsplit("/", 1)[-1]):
                owner = BARE_OWNER[page.rsplit("/", 1)[-1]]
            name = qualify(raw, page, owner)
            level = len(m.group(1))
            if kind == "class":
                cls = (level, name)
            elif cls and level > cls[0] and not name.startswith(cls[1] + "."):
                # a member written without its class (the manual's
                # "gdb.unwinder.name" under class gdb.unwinder.Unwinder)
                name = cls[1] + "." + name.rsplit(".", 1)[-1]
                kind = "method" if kind == "function" else kind
            if kind == "attribute" and name.startswith("gdb.") and re.fullmatch(r"gdb\.[A-Z][A-Z0-9_]+", name):
                kind = "data"
            out.append((name, "py:" + kind, page, i))
            continue
        m = TERM.match(ln)
        if m and NODE_MODULE.get(page.rsplit("/", 1)[-1], "").startswith(("gdb.printing", "gdb.types",
                                                                              "gdb.prompt")):
            c = TERM_CALL.match(htmlmod.unescape(m.group("t")).strip())
            if c and not m.group(1):
                nm = c.group(1)
                kind = "class" if nm[:1].isupper() else "function"
                out.append((NODE_MODULE[page.rsplit("/", 1)[-1]] + "." + nm, "py:" + kind, page, i))
                continue
        if m:
            t = m.group("t").strip()
            if PYNAME.match(t) and ("." in t or re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", t)):
                if re.fullmatch(r"(?:gdb\.)?[A-Z][A-Z0-9_]+", t):
                    out.append((t if t.startswith("gdb.") else _const_owner(t, page), "py:data", page, i))
                elif t.startswith("events."):
                    out.append(("gdb." + t, "py:data", page, i))
                elif t.startswith("gdb.") and not re.search(r"\.[A-Z]\w*[a-z]\w*$", t):
                    # (a class written as a term, "gdb.Value" in the list of
                    # what Value.__init__ converts, is not its definition)
                    out.append((t, "py:data" if re.search(r"\.[A-Z][A-Z0-9_]+$", t) else "py:attribute",
                                page, i))
    return out


MODULES = ("gdb", "gdb.events", "gdb.printing", "gdb.types", "gdb.prompt", "gdb.ptwrite", "gdb.unwinder",
           "gdb.xmethod", "gdb.disassembler", "gdb.missing_debug", "gdb.missing_objfile", "gdb.FrameDecorator")
# Where a module that has no index entry of its own is introduced.
MODULE_PAGE = {"gdb": "Python-API.html", "gdb.events": "Events-In-Python.html",
               "gdb.xmethod": "Xmethod-API.html", "gdb.disassembler": "Disassembly-In-Python.html",
               "gdb.missing_debug": "Missing-Debug-Info-In-Python.html",
               "gdb.missing_objfile": "Missing-Objfiles-In-Python.html",
               "gdb.unwinder": "Unwinding-Frames-in-Python.html"}


def module_line(t, mod):
    """Where a module is introduced on its page: a heading that names it
    ("The `gdb.unwinder` Module"), else the page's first line (the page is
    the module: Disassembly In Python for gdb.disassembler)."""
    lines = t.split("\n")
    for i, ln in enumerate(lines, 1):
        if re.match(r"^\s*#{1,6} ", ln) and re.search(r"`%s`|\b%s\b" % (re.escape(mod), re.escape(mod)), ln):
            return i
    # else the first line that writes it ("python help (gdb)" for gdb)
    for i, ln in enumerate(lines, 1):
        if re.search(r"(?<![\w.])%s(?![\w])" % re.escape(mod), ln):
            return i
    return 1


def decode_anchor(ident):
    """index-gdb_002eValue -> gdb.Value (Texinfo's _00XX escapes; a trailing
    -N tells repeated entries apart)."""
    i = re.sub(r"-\d+$", "", ident[6:])
    return re.sub(r"_00([0-9a-f]{2})", lambda m: chr(int(m.group(1), 16)), i)


def anchor_rows(page, anc, written):
    """Names the manual indexes on a page without a definition of their own
    (@findex gdb.string_to_argv, @cindex gdb.Value at the top of its node):
    the index entries that are Python names. Concept entries ("values from
    inferior, with Python") are spelled with dashes and left out, and so are
    the names a definition heading already gave (`written`)."""
    out = []
    for ident, line in sorted(anc.items(), key=lambda kv: kv[1]):
        if not ident.startswith("index-"):
            continue
        n = decode_anchor(ident)
        if n in written or not re.fullmatch(r"[A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)*", n):
            continue
        if "." not in n and not n[:1].isupper():
            continue          # python, pi, py: the commands, not Python names
        if n in ("KeyboardInterrupt",):
            continue          # Python's own exception
        q = qualify(n, page)
        if q in MODULES:
            kind = "module"
        elif q.rsplit(".", 1)[-1][:1].isupper():
            kind = "data" if re.fullmatch(r"[A-Z][A-Z0-9_]+", q.rsplit(".", 1)[-1]) else "class"
        elif "(" in n or q.count(".") == 1:
            kind = "function"
        else:
            kind = "method"
        out.append((q, "py:" + kind, page, line))
    return out


def _const_owner(t, page):
    mod = NODE_MODULE.get(page.rsplit("/", 1)[-1])
    return (mod or "gdb") + "." + t


def rows(index, text, anc, log=None):
    """docsbuild's symbols=module: hook: every page's rows, in index order."""
    out, seen = [], set()
    for _t, u in index:
        page = u.split("#")[0]
        if page in seen:
            continue
        seen.add(page)
        t = text(page)
        if not t:
            continue
        a = (anc(page) if anc else None) or {}
        prows = page_rows(page, t, a)
        written = set()
        for ln in t.split("\n"):
            m = DEF_HEAD.match(ln.strip())
            if m:
                nm = SIG_NAME.match(htmlmod.unescape(m.group("sig")))
                if nm:
                    written.add(nm.group(1).rstrip("."))
        have = {r[0] for r in prows}
        tl = t.split("\n")

        def near(name, line):
            """An index anchor sits on the paragraph that indexes the name
            (or on the heading of the function an alias stands for): the
            nearest line that writes the name, the anchor's own otherwise."""
            short = name.rsplit(".", 1)[-1].lower()
            for cand in [line] + [line + k for k in range(1, 11)] + [line - k for k in range(1, 4)]:
                if 1 <= cand <= len(tl) and short in tl[cand - 1].replace("\\", "").lower():
                    return cand
            return line
        for r in anchor_rows(page, a, written):
            r = (r[0], r[1], r[2], near(r[0], r[3]))
            if r[0] not in have:
                have.add(r[0])
                prows.append(r)
        out.extend(prows)
    names = {r[0] for r in out}
    # Classes the manual documents through their members only (gdb.Frame,
    # gdb.Value ...) or names in its text (the event types: "Emits
    # `gdb.StopEvent`"), and the module's data lists (`gdb.frame_filters`):
    # a row on the first line that writes the name as code, on the page that
    # documents most of its members (else the first page that writes it).
    mentions = {}
    order = []
    for _t, u in index:
        page = u.split("#")[0]
        if page in order:
            continue
        order.append(page)
        t = text(page) or ""
        fence = False
        for i, ln in enumerate(t.split("\n"), 1):
            if ln.lstrip().startswith("```"):
                fence = not fence
                continue
            if fence:
                continue
            for m in re.finditer(r"`((?:gdb\.(?:xmethod|disassembler|printing|types|unwinder)\.)?"
                                 r"gdb\.[A-Za-z_]\w*|gdb\.(?:xmethod|disassembler|printing|types|unwinder)"
                                 r"\.[A-Z]\w*)`", ln):
                n = m.group(1)
                mentions.setdefault(n, {}).setdefault(page, i)
            # a class of a submodule written by its short name (`XMethodMatcher`)
            for m in re.finditer(r"`([A-Z]\w+)`", ln):
                if m.group(1) in SUBMODULE_CLASSES:
                    n = SUBMODULE_CLASSES[m.group(1)] + "." + m.group(1)
                    mentions.setdefault(n, {}).setdefault(page, i)
    members = {}
    for r in out:
        parent = r[0].rsplit(".", 1)[0]
        members.setdefault(parent, {}).setdefault(r[2], 0)
        members[parent][r[2]] += 1
    for n, where in sorted(mentions.items()):
        last = n.rsplit(".", 1)[-1]
        if n in names:
            continue
        if last[:1].isupper() and not re.fullmatch(r"[A-Z][A-Z0-9_]+", last):
            kind = "class"
        elif re.fullmatch(r"gdb\.[a-z_]+s", n):     # the lists: gdb.frame_filters, gdb.xmethods
            kind = "data"
        else:
            continue
        own = members.get(n) or {}
        best = max((p for p in where if p in own), key=lambda p: own[p], default=None)
        if best is None:
            if kind == "class" and own:
                best = max(own, key=own.get)
                line = 1
            else:
                best = min(where, key=order.index)
                line = where[best]
        else:
            line = where[best]
        names.add(n)
        out.append((n, "py:" + kind, best, line))
    pages = {u.split("#")[0].rsplit("/", 1)[-1]: u.split("#")[0] for _t, u in index}
    for mod, node in MODULE_PAGE.items():
        if mod not in names and node in pages and text(pages[node]):
            out.append((mod, "py:module", pages[node], module_line(text(pages[node]), mod)))
    return out


# ── the source oracle ───────────────────────────────────────────────────────

def src_tree(ver):
    """A blobless sparse checkout of gdb-<ver>-release holding gdb/python,
    gdb/doc and the .def files the Python layer includes."""
    tree = os.path.join(d.REPOS, "gdb-src-" + ver)
    want = ["/gdb/doc", "/gdb/python", "/gdb/version.in", "/gdb/*.def"]
    if not os.path.isdir(os.path.join(tree, "gdb", "python")):
        import subprocess
        tmp = tree + ".tmp"
        subprocess.run(["rm", "-rf", tmp])
        for cmd in (["git", "-c", "core.autocrlf=false", "clone", "-q", "-n", "--depth=1",
                     "--filter=blob:none", "--branch", "gdb-%s-release" % ver, REPO, tmp],
                    ["git", "-C", tmp, "sparse-checkout", "set", "--no-cone"] + want,
                    ["git", "-C", tmp, "checkout", "-q"]):
            if subprocess.run(cmd).returncode != 0:
                raise SystemExit("checkout of gdb-%s-release failed" % ver)
        os.replace(tmp, tree)
    return tree


def _def_file(tree, name):
    for p in (os.path.join(tree, "gdb", name), os.path.join(tree, ".extra", "gdb", name)):
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as fh:
                return fh.read()
    return None


def _blocks(src, decl):
    """Initializer bodies of `<decl> NAME[] = { ... };` / `<decl> NAME = {`."""
    out = {}
    for m in re.finditer(r"%s\s+(\w+)\s*(?:\[\s*\])?\s*=\s*\{" % decl, src):
        depth, i = 1, m.end()
        while depth and i < len(src):
            c = src[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == '"':
                i += 1
                while i < len(src) and src[i] != '"':
                    i += 2 if src[i] == "\\" else 1
            i += 1
        out[m.group(1)] = src[m.end():i - 1]
    return out


def _table_body(src, table):
    """The initializer of `table[] = { ... }` (any declaration before it)."""
    m = re.search(r"\b%s\s*\[[^\]]*\]\s*=\s*\{" % re.escape(table), src)
    if not m:
        return ""
    depth, i = 1, m.end()
    while depth and i < len(src):
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.end():i - 1]


def _strip_comments(src):
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), src, flags=re.S)


def _first_names(body):
    """The first string of each { "name", ... } entry of a table."""
    return [m.group(1) for m in re.finditer(r"\{\s*\"([^\"]+)\"", body)]


def oracle_c(tree):
    """{public name: kind} of the C layer."""
    pydir = os.path.join(tree, "gdb", "python")
    names = {}
    srcs = {}
    for fn in sorted(os.listdir(pydir)):
        if fn.endswith(".c"):
            with open(os.path.join(pydir, fn), encoding="utf-8", errors="replace") as fh:
                srcs[fn] = fh.read()
    meth_tables, getset_tables, member_tables, type_blocks, moddefs = {}, {}, {}, {}, {}
    for fn, raw in srcs.items():
        src = raw  # keep comments: the positional initializers are labelled by them
        meth_tables.update(_blocks(src, r"PyMethodDef"))
        getset_tables.update(_blocks(src, r"(?:gdb_)?PyGetSetDef"))
        member_tables.update(_blocks(src, r"PyMemberDef"))
        type_blocks.update({k: (fn, v) for k, v in _blocks(src, r"PyTypeObject").items()})
        moddefs.update(_blocks(src, r"(?:struct\s+)?PyModuleDef"))

    def slot(body, slot_name):
        m = re.search(r"(\w+)\s*,?\s*/\*\s*%s\s*\*/" % slot_name, body)
        if m:
            return m.group(1)
        m = re.search(r"\.%s\s*=\s*(\w+)" % slot_name, body)
        return m.group(1) if m else None

    used = set()
    allsrc = "\n".join(_strip_comments(x) for x in srcs.values())

    def assigned(var, sl):
        m = re.search(r"\b%s\.%s\s*=\s*&?\s*(\w+|\"[^\"]*\")" % (re.escape(var), sl), allsrc)
        return m.group(1) if m else None
    for var, (fn, body) in type_blocks.items():
        m = re.search(r"\"((?:_?gdb)(?:\.\w+)+)\"", _strip_comments(body))
        tn = m.group(1) if m else (assigned(var, "tp_name") or "").strip('"')
        if not re.match(r"_?gdb\.", tn or ""):
            continue
        tname = re.sub(r"^_gdb\b", "gdb", tn)
        names[tname] = "class"
        for sl, dunder in (("tp_init", "__init__"), ("tp_call", "__call__")):
            v = slot(body, sl) or assigned(var, sl)
            if v and v not in ("0", "NULL", "nullptr"):
                names[tname + "." + dunder] = "method"
        for sl, tables, kind in (("tp_methods", meth_tables, "method"), ("tp_getset", getset_tables, "attribute"),
                                 ("tp_members", member_tables, "attribute")):
            t = slot(body, sl)
            if not (t and t in tables):
                t = assigned(var, sl)
            if t and t in tables:
                used.add(t)
                for n in _first_names(_strip_comments(tables[t])):
                    if not n.startswith("_") or n in ("__init__", "__call__"):
                        names[tname + "." + n] = kind
    for var, body in moddefs.items():
        b = _strip_comments(body)
        m = re.search(r"\"((?:_?gdb)(?:\.\w+)*)\"", b)
        if not m:
            continue
        mod = re.sub(r"^_gdb\b", "gdb", m.group(1))
        for t in re.findall(r"\b(\w+)\b", b):
            if t in meth_tables and t not in used:
                for n in _first_names(_strip_comments(meth_tables[t])):
                    if not n.startswith("_"):
                        names[mod + "." + n] = "function"
    # attributes a type answers in its own tp_getattro (gdb.Color's
    # components, gdb.Parameter's value / set_doc / show_doc): the names its
    # file compares an attribute name with, given to the file's one type
    for fn, raw in srcs.items():
        src = _strip_comments(raw)
        attrs = set(re.findall(r"PyUnicode_CompareWithASCIIString\s*\(\s*\w+\s*,\s*\"(\w+)\"", src))
        attrs |= set(re.findall(r"\w+_cst\s*=\s*PyUnicode_FromString\s*\(\s*\"(\w+)\"", src))
        types_ = [v for v, (f, _b) in type_blocks.items() if f == fn]
        tnames = []
        for v in types_:
            m = re.search(r"\"((?:_?gdb)(?:\.\w+)+)\"", _strip_comments(type_blocks[v][1]))
            if m:
                tnames.append(re.sub(r"^_gdb\b", "gdb", m.group(1)))
        if attrs and len(tnames) == 1:
            for a in attrs:
                if not a.startswith("_"):
                    names.setdefault(tnames[0] + "." + a, "attribute")
    # the exception classes
    for m in re.finditer(r"PyErr_NewException\s*\(\s*\"(gdb\.\w+)\"", allsrc):
        names[m.group(1)] = "class"
    # events: the registries and the event types
    ev = os.path.join(pydir, "py-all-events.def")
    if os.path.exists(ev):
        with open(ev, encoding="utf-8") as fh:
            for m in re.finditer(r"^GDB_PY_DEFINE_EVENT\s*\((\w+)\)", fh.read(), re.M):
                names["gdb.events." + m.group(1)] = "data"
    et = os.path.join(pydir, "py-event-types.def")
    evvar = {}
    if os.path.exists(et):
        with open(et, encoding="utf-8") as fh:
            for m in re.finditer(r"^GDB_PY_DEFINE_EVENT_TYPE\s*\((\w+),\s*\"(\w+)\"", fh.read(), re.M):
                names["gdb." + m.group(2)] = "class"
                evvar[m.group(1) + "_event_object_type"] = "gdb." + m.group(2)
    # the attributes each event constructor sets
    for fn, raw in srcs.items():
        src = _strip_comments(raw)
        for fm in re.finditer(r"\n\w[^\n;]*\([^;{]*\)\s*\{", src):
            start = fm.end()
            depth, i = 1, start
            while depth and i < len(src):
                depth += {"{": 1, "}": -1}.get(src[i], 0)
                i += 1
            body = src[start:i]
            fname = re.search(r"(\w+)\s*\([^(]*$", fm.group(0)[:fm.group(0).index("(") + 1])
            fname = fname.group(1) if fname else ""
            if not re.search(r"create_\w*event_object\s*\(", body):
                continue
            # the event types this constructor makes (passed straight in, or
            # chosen into a variable first: new/free_progspace)
            ets = {evvar[e] for e in re.findall(r"&\s*(\w+_event_object_type)\b", body) if e in evvar}
            # the shared constructors fill in the attributes of a base class
            base = {"create_thread_event_object": "gdb.ThreadEvent",
                    "create_stop_event_object": "gdb.StopEvent"}.get(fname)
            if base:
                ets = {base}
            for am in re.finditer(r"evpy_add_attribute\s*\(\s*[^,]+,\s*\"(\w+)\"", body):
                for et in ets:
                    names[et + "." + am.group(1)] = "attribute"
    # an event made by the thread / stop constructor has their attributes
    inherit = {}
    for fn, raw in srcs.items():
        for kind_, et in re.findall(r"create_(thread|stop)_event_object\s*\(\s*&(\w+)", _strip_comments(raw)):
            if et in evvar:
                inherit.setdefault(evvar[et], set()).add(kind_)
    base_attrs = {b: [n.rsplit(".", 1)[1] for n in list(names) if n.startswith(b + ".")]
                  for b in ("gdb.ThreadEvent", "gdb.StopEvent")}
    for et, kinds in inherit.items():
        bases = ["gdb.ThreadEvent"] + (["gdb.StopEvent"] if "stop" in kinds else [])
        for b in bases:
            for a in base_attrs[b]:
                names.setdefault(et + "." + a, "attribute")
    # constants
    for fn, raw in srcs.items():
        src = _strip_comments(raw)
        for m in re.finditer(r"PyModule_Add(?:Int|String)Constant\s*\(\s*(\w+)\s*,\s*([^,]+),", src):
            mod = "gdb.disassembler" if "disassembler" in m.group(1) else "gdb"
            arg = m.group(2).strip()
            lit = re.fullmatch(r"\"(\w+)\"", arg)
            if lit:
                names[mod + "." + lit.group(1)] = "data"
                continue
            tm = re.match(r"(\w+)\s*\[", arg)
            table = tm.group(1) if tm else None
            if table is None and re.match(r"\w+\.name$", arg):
                # for (auto &pair : TABLE)
                lm = re.search(r"for\s*\(\s*(?:const\s+)?auto\s*&\s*\w+\s*:\s*(\w+)\s*\)[^;]*$",
                               src[:m.start()][-300:])
                table = lm.group(1) if lm else None
            if table:
                body = _table_body(src, table)
                for n in re.findall(r"\"([A-Z][A-Z0-9_]+)\"", body):
                    names[mod + "." + n] = "data"
                if table == "pyty_codes":
                    tc = _def_file(tree, "type-codes.def") or ""
                    for n in re.findall(r"^OP\s*\((TYPE_CODE_\w+)\)", tc, re.M):
                        names["gdb." + n] = "data"
            elif "style_name" in arg:
                for n in re.findall(r"\"(STYLE_\w+)\"", src):
                    names["gdb.disassembler." + n] = "data"
        if re.search(r"\"FRAME_\"\s*#\s*name", src):
            us = _def_file(tree, "unwind_stop_reasons.def") or ""
            for n in re.findall(r"^SET\s*\((UNWIND_\w+)", us, re.M):
                names["gdb.FRAME_" + n] = "data"
            for n in re.findall(r"^#define\s+(UNWIND_FIRST_ERROR)\b", us, re.M):
                names["gdb.FRAME_" + n] = "data"
        if re.search(r"\"SYMBOL_\"\s*#\s*X\s*\"_DOMAIN\"", src):
            sd = _def_file(tree, "sym-domains.def") or ""
            for n in re.findall(r"^SYM_DOMAIN\s*\((\w+)\)", sd, re.M):
                names["gdb.SYMBOL_%s_DOMAIN" % n] = "data"
                if re.search(r"\"SEARCH_\"\s*#\s*X\s*\"_DOMAIN\"", src):
                    names["gdb.SEARCH_%s_DOMAIN" % n] = "data"
    return names


# lib/gdb modules the manual documents as API; the rest (dap, command,
# function, printer, the frame-filter machinery, styling) are GDB's own
# implementation, reported separately.
API_MODULES = ("gdb", "gdb.printing", "gdb.types", "gdb.prompt", "gdb.unwinder", "gdb.xmethod",
               "gdb.disassembler", "gdb.missing_debug", "gdb.missing_objfile", "gdb.FrameDecorator",
               "gdb.ptwrite")


def _py_body(body, prefix, names, in_class=False):
    for node in body:
        if isinstance(node, (ast.If, ast.Try)):
            for part in [node.body, node.orelse] + [h.body for h in getattr(node, "handlers", [])] + \
                    [getattr(node, "finalbody", [])]:
                _py_body(part, prefix, names, in_class)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_") or (in_class and node.name in ("__init__", "__call__")):
                names[prefix + "." + node.name] = "method" if in_class else "function"
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            names[prefix + "." + node.name] = "class"
            _py_body(node.body, prefix + "." + node.name, names, True)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and not in_class:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and not t.id.startswith("_"):
                    names[prefix + "." + t.id] = "data"


def _py_inherit(root, names):
    """Members a public class of lib/gdb inherits from a base class of lib/gdb
    (MissingDebugHandler <- missing_files.MissingFileHandler, FrameDecorator
    <- _FrameDecoratorBase): GDB's own classes, so their members are part of
    the subclass's API."""
    classes = {}
    for dp, _dn, fns in os.walk(root):
        for fn in fns:
            if not fn.endswith(".py"):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), root)[:-3].replace(os.sep, ".")
            mod = rel[:-9] if rel.endswith(".__init__") else rel
            with open(os.path.join(dp, fn), encoding="utf-8") as fh:
                try:
                    t = ast.parse(fh.read())
                except SyntaxError:
                    continue
            for node in t.body:
                if isinstance(node, ast.ClassDef):
                    meths = [b.name for b in node.body if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef))
                             and (not b.name.startswith("_") or b.name in ("__init__", "__call__"))]
                    bases = [b.id if isinstance(b, ast.Name) else b.attr if isinstance(b, ast.Attribute) else None
                             for b in node.bases]
                    classes.setdefault(node.name, []).append((mod, meths, [b for b in bases if b]))
    for cname, defs in classes.items():
        for mod, _m, bases in defs:
            full = mod + "." + cname
            if full not in names:
                continue
            todo, seen = list(bases), set()
            while todo:
                b = todo.pop()
                if b in seen or b not in classes:
                    continue
                seen.add(b)
                bmod, bmeths, bbases = classes[b][0]
                for m in bmeths:
                    names.setdefault(full + "." + m, "method")
                todo.extend(bbases)


def oracle_py(tree):
    """{public name: kind} of gdb/python/lib/gdb/**/*.py (module-level
    functions, classes and their methods, public data)."""
    root = os.path.join(tree, "gdb", "python", "lib")
    names = {}
    for dp, _dn, fns in os.walk(root):
        for fn in sorted(fns):
            if not fn.endswith(".py"):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), root)[:-3].replace(os.sep, ".")
            mod = rel[:-9] if rel.endswith(".__init__") else rel
            if any(p.startswith("_") for p in mod.split(".")):
                continue
            with open(os.path.join(dp, fn), encoding="utf-8") as fh:
                try:
                    tree_ = ast.parse(fh.read())
                except SyntaxError:
                    continue
            _py_body(tree_.body, mod, names)
    return names


def oracle(ver):
    tree = src_tree(ver)
    names = oracle_c(tree)
    names.update(oracle_py(tree))
    _py_inherit(os.path.join(tree, "gdb", "python", "lib"), names)
    for m in API_MODULES + ("gdb.events",):
        names.setdefault(m, "module")
    return names


def is_api(name):
    if name in API_MODULES or name == "gdb.events":
        return True
    return _is_api(name)


def _is_api(name):
    """A name of a module the manual documents (not GDB's own commands,
    convenience functions, DAP server or frame-filter plumbing)."""
    for m in sorted(API_MODULES, key=len, reverse=True):
        if name.startswith(m + "."):
            rest = name[len(m) + 1:]
            if m == "gdb" and rest.split(".")[0] in ("dap", "command", "function", "printer", "frames",
                                                     "FrameIterator", "styling", "missing_files"):
                return False
            return True
    return False


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cmd, ver = argv[1], argv[2]
    if cmd == "index":
        index_cmd(ver)
    elif cmd == "nodes":
        for depth, title, url in crawl(ver):
            print("%s%s\t%s" % ("  " * depth, title, url))
    elif cmd == "oracle":
        for n, k in sorted(oracle(ver).items()):
            print("%s\t%s\t%s" % (n, k, "api" if is_api(n) else "internal"))
    elif cmd == "coverage":
        names = oracle(ver)
        symf = os.path.join(d.DOCS, set_name(ver), "symbols.tsv")
        syms = set()
        with open(symf, encoding="utf-8") as fh:
            for ln in fh:
                syms.add(ln.split("\t")[0])
        undoc = sorted(n for n in names if is_api(n) and n not in syms)
        print("%d public names in the source (%d of the API modules); %d in symbols.tsv" % (
            len(names), sum(1 for n in names if is_api(n)), len(syms)))
        print("in the source, not documented by the manual (%d):" % len(undoc))
        for n in undoc:
            print("  %s (%s)" % (n, names[n]))
        extra = sorted(s for s in syms if s not in names)
        print("documented, not found in the source tables (%d):" % len(extra))
        for n in extra:
            print("  " + n)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
