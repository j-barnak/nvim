#!/usr/bin/env python3
"""Text pre-pass over Sphinx-flavoured reStructuredText, before pandoc.

    rst_prepass.py SOURCE.rst < SOURCE.rst > for-pandoc.rst

pandoc's RST reader knows docutils, not Sphinx: it has no Python/C/std
domain, no version or CPython boxes, no toctree, no include options, and it
parses a signature as inline markup. This pass rewrites what pandoc cannot
read into constructs it reads faithfully; rst_sphinx_filter.lua (the pandoc
Lua filter) turns those into the house Markdown. argv[1] is the source
file's path: includes, literalincludes, figures and :doc: targets resolve
relative to it, and "/path" relative to the Sphinx source root (the nearest
directory above it holding conf.py).

The rewritten directives all carry their data in ONE option, `:sx:`, the
hex of a JSON object, so nothing in it is ever re-read as RST:

  .. sx-obj::       object descriptions (function, class, c:function, option,
                    envvar, describe, ...): {"heads": [{"text", "ids"}],
                    "depth": nesting}. The filter writes one heading per
                    signature holding the text as one code span (ruling 12).
  .. sx-version::   versionadded/changed/deprecated(-removed)/versionremoved/
                    soft-deprecated: {"label": "Changed in version 3.12"}
  .. sx-callout::   admonitions: {"kind": "NOTE", "title": "See also"}
  .. sx-box::       sidebar/topic: {"title"}
  .. sx-footnote::  footnote/citation definitions: {"label"}
  .. sx-glossary::  a glossary's definition list
  .. sx-drop::      a box whose content is not shown (todo)

Footnote references become the role :sx-fnref:`label`. Anchors that have no
element of their own (a module's target, index entries) are written as the
private-use anchor token webextract's clean pass records (U+E000 id U+E001).
"""
import ast
import glob
import html.entities
import json
import os
import re
import sys

ANC_OPEN, ANC_CLOSE = "", ""
BAR_PH, UNDERSCORE_PH = "\ue009", "\ue00a"   # width-keeping stand-ins in tables
MAX_INCLUDE_DEPTH = 12

# ── small helpers ────────────────────────────────────────────────────────


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def hexj(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8").hex()


_non_id_at_ends_du = re.compile(r"^[-0-9]+|-+$")
_non_id_at_ends_sx = re.compile(r"^[-0-9._]+|-+$")
_DIGRAPHS = {"ß": "sz", "æ": "ae", "œ": "oe", "ȸ": "db", "ȹ": "qp"}
_TRANS = {"ø": "o", "đ": "d", "ħ": "h", "ı": "i", "ł": "l",
          "ŧ": "t", "ƀ": "b", "ƃ": "b", "ƈ": "c", "ƌ": "d",
          "ƒ": "f", "ƙ": "k", "ƚ": "l", "ƞ": "n", "ƥ": "p",
          "ƫ": "t", "ƭ": "t", "ƴ": "y", "ƶ": "z", "ǥ": "g",
          "ȥ": "z", "ȴ": "l", "ȵ": "n", "ȶ": "t", "ȷ": "j",
          "ȼ": "c", "ȿ": "s", "ɀ": "z", "ɇ": "e", "ɉ": "j",
          "ɋ": "q", "ɍ": "r", "ɏ": "y"}


def _ascii(s):
    import unicodedata
    for k, v in _DIGRAPHS.items():
        s = s.replace(k, v)
    s = "".join(_TRANS.get(c, c) for c in s)
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def du_make_id(text):
    """docutils.nodes.make_id: section and label ids."""
    s = _ascii(text.lower())
    s = re.sub(r"[^a-z0-9]+", "-", " ".join(s.split()))
    return _non_id_at_ends_du.sub("", s)


def sx_make_id(text):
    """sphinx.util.nodes._make_id: object ids (case kept, dots kept)."""
    s = _ascii(text)
    s = re.sub(r"[^a-zA-Z0-9._]+", "-", " ".join(s.split()))
    return _non_id_at_ends_sx.sub("", s)


def norm_name(text):
    """docutils fully_normalize_name."""
    return " ".join(text.lower().split())


# ── project context (conf.py, read, never executed) ──────────────────────


def find_root(path):
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.isfile(os.path.join(d, "conf.py")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.path.dirname(os.path.abspath(path))
        d = up


def find_repo(path):
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def _const(node, names):
    """Value of a simple expression: str literals, f-strings over known
    names, + concatenation, "".join([...])."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.JoinedStr):
        out = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value))
            elif isinstance(v, ast.FormattedValue):
                x = _const(v.value, names)
                if x is None:
                    return None
                out.append(x)
            else:
                return None
        return "".join(out)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _const(node.left, names), _const(node.right, names)
        return a + b if a is not None and b is not None else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
            node.func.attr == "join" and isinstance(node.func.value, ast.Constant) and \
            len(node.args) == 1 and isinstance(node.args[0], (ast.List, ast.Tuple)):
        parts = [_const(e, names) for e in node.args[0].elts]
        if all(p is not None for p in parts):
            return node.func.value.value.join(parts)
    return None


def read_conf(root, repo):
    conf = {"project": "", "version": None, "release": None, "highlight": None,
            "prolog": "", "epilog": "", "default_role": None,
            "add_module_names": True, "add_function_parentheses": True,
            "manpages_url": None}
    path = os.path.join(root, "conf.py")
    names = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError, ValueError):
        tree = None
    # the version first: rst_epilog f-strings use it
    ver = guess_version(root, repo)
    if ver:
        names["version"] = names["release"] = ver
    if tree is not None:
        for node in tree.body:
            targets = []
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        targets.append(t.id)
                    elif isinstance(t, ast.Tuple):
                        targets.extend(e.id for e in t.elts if isinstance(e, ast.Name))
                value = node.value
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                x = _const(node.value, names)
                if x is not None and node.target.id in ("rst_epilog", "rst_prolog"):
                    names[node.target.id] = names.get(node.target.id, "") + x
                continue
            else:
                continue
            if targets and not (isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Tuple) for t in node.targets)):
                x = _const(value, names)
                for tg in targets:
                    if isinstance(value, ast.Constant) and isinstance(value.value, bool):
                        names[tg] = value.value
                    elif x is not None:
                        names[tg] = x
    conf["project"] = names.get("project") or ""
    for k in ("version", "release"):
        v = names.get(k)
        conf[k] = v if isinstance(v, str) and v else ver
    hl = names.get("highlight_language")
    conf["highlight"] = hl if isinstance(hl, str) else None
    for k, n in (("prolog", "rst_prolog"), ("epilog", "rst_epilog")):
        v = names.get(n)
        conf[k] = v if isinstance(v, str) else ""
    dr = names.get("default_role")
    conf["default_role"] = dr if isinstance(dr, str) else None
    for k in ("add_module_names", "add_function_parentheses"):
        if isinstance(names.get(k), bool):
            conf[k] = names[k]
    mu = names.get("manpages_url")
    conf["manpages_url"] = mu if isinstance(mu, str) else None
    sq = names.get("smartquotes")
    conf["smartquotes"] = sq if isinstance(sq, bool) else True
    sa = names.get("smartquotes_action")
    conf["smartquotes_action"] = sa if isinstance(sa, str) else None
    return conf


def guess_version(root, repo):
    """|version| when conf.py computes it: the kernel's Makefile, QEMU's
    VERSION file, CPython's newest whatsnew, else the checkout's name.
    RST_PROJECT_VERSION overrides (test fixtures live outside a checkout)."""
    if os.environ.get("RST_PROJECT_VERSION"):
        return os.environ["RST_PROJECT_VERSION"]
    for base in filter(None, [repo, os.path.dirname(root)]):
        mk = os.path.join(base, "Makefile")
        try:
            with open(mk, encoding="utf-8", errors="replace") as fh:
                head = fh.read(4000)
            v = re.search(r"^VERSION = (\d+)", head, re.M)
            p = re.search(r"^PATCHLEVEL = (\d+)", head, re.M)
            if v and p:
                return v.group(1) + "." + p.group(1)
        except OSError:
            pass
        vf = os.path.join(base, "VERSION")
        try:
            with open(vf, encoding="utf-8", errors="replace") as fh:
                v = fh.read().strip()
            if re.match(r"^\d+(\.\d+)*$", v):
                return v
        except OSError:
            pass
    wn = glob.glob(os.path.join(root, "whatsnew", "3.*.rst"))
    if wn:
        best = max(wn, key=lambda p: [int(x) for x in re.findall(r"\d+", os.path.basename(p))])
        return os.path.basename(best)[:-4]
    if repo:
        name = os.path.basename(repo.rstrip("/"))
        m = re.search(r"(\d+(?:\.\d+)+)", name)
        if m:
            return m.group(1)
        return name
    return None


# ── RST title of another document (toctree, :doc:) ───────────────────────

_ADORN = re.compile(r"^([!-/:-@\[-`{-~])\1+\s*$")


def doc_title(path, _cache={}):
    TOUCHED.add(os.path.abspath(path))
    if path in _cache:
        return _cache[path]
    title = None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read(200000).split("\n")
    except OSError:
        lines = []
    for k in range(len(lines) - 1):
        a, b = lines[k].rstrip(), lines[k + 1].rstrip()
        if a.strip() and not a.startswith(" ") and _ADORN.match(b) and \
                len(b.strip()) >= len(a.strip()) and not _ADORN.match(a):
            if a.startswith(".. "):
                continue
            title = strip_inline(a.strip())
            break
    _cache[path] = title
    return title


def strip_inline(s, subst=None):
    """The text a line of inline RST shows (for parsed-literal, titles)."""
    def role(m):
        t = m.group(2)
        mt = re.match(r"^(.*?)\s*<([^<>]+)>$", t, re.S)
        if mt and mt.group(1):
            return mt.group(1)
        t = t.lstrip("!")
        if t.startswith("~"):
            t = t[1:].split(".")[-1]
        return t
    s = re.sub(r":([\w:+.-]+):`([^`]+)`", role, s)
    s = re.sub(r"``(.+?)``", r"\1", s)
    s = re.sub(r"`([^`<]*?)\s*<[^<>`]+>`__?", r"\1", s)
    s = re.sub(r"`([^`]+)`_{1,2}", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", s)
    if subst:
        s = re.sub(r"\|([^|\s][^|]*)\|", lambda m: subst.get(m.group(1), m.group(0)), s)
    s = re.sub(r"\\ ", "", s)
    s = re.sub(r"\\(.)", r"\1", s)
    return s


# ── signatures and ids, per domain ───────────────────────────────────────

PY_OBJ = {"function", "class", "exception", "method", "classmethod", "staticmethod",
          "attribute", "data", "property", "decorator", "decoratormethod",
          "coroutinefunction", "coroutinemethod", "awaitablefunction",
          "awaitablemethod", "abstractmethod", "type", "opcode", "pdbcommand",
          "monitoring-event", "2to3fixer", "object"}
PY_CLASSLIKE = {"class", "exception"}
C_OBJ = {"function", "macro", "type", "struct", "union", "enum", "enumerator",
         "member", "var", "alias"}
CPP_OBJ = {"function", "class", "struct", "member", "var", "type", "enum",
           "enum-struct", "enum-class", "enumerator", "union", "concept", "alias"}
JS_OBJ = {"function", "method", "class", "data", "attribute", "module"}
STD_OBJ = {"option", "cmdoption", "envvar", "describe", "object", "confval"}
PY_PREFIX = {"class": "class ", "exception": "exception ", "classmethod": "classmethod ",
             "staticmethod": "static ", "property": "property ",
             "coroutinefunction": "coroutine ", "coroutinemethod": "coroutine ",
             "awaitablefunction": "awaitable ", "awaitablemethod": "awaitable ",
             "abstractmethod": "abstractmethod ", "type": "type "}
PY_OPT_PREFIX = [("final", "final "), ("abstractmethod", "abstractmethod "),
                 ("abstract", "abstract "), ("async", "async "),
                 ("classmethod", "classmethod "), ("staticmethod", "static ")]

_py_sig_re = re.compile(r"^([\w.]*\.)?(\w+)\s*(?:\[\s*(.*)\s*\])?\s*"
                        r"(?:\(\s*(.*)\s*\)(?:\s*->\s*(.*))?)?$", re.S)


class Ids:
    """Per-document id registry, Sphinx's make_id with its serial fallback."""

    def __init__(self):
        self.used = set()
        self.serial = {}

    def make(self, prefix, term):
        node = None
        if prefix and term:
            node = sx_make_id(prefix + "-" + term)
            if node == prefix:
                node = None
        elif term:
            node = sx_make_id(term) or None
        while node is None or node in self.used:
            n = self.serial.get(prefix or "id", 0)
            self.serial[prefix or "id"] = n + 1
            node = (prefix + "-%d" % n) if prefix else "id%d" % n
        self.used.add(node)
        return node

    def take(self, i):
        self.used.add(i)
        return i


def c_normalise(sig):
    s = " ".join(sig.split())
    s = re.sub(r"(?<=[\w\]])\s+\(", "(", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r",(?=\S)", ", ", s)
    s = re.sub(r"(?<=[\w)\]])\s*(\*+)\s*(?=[A-Za-z_(])", r" \1", s)
    # an unnamed pointer parameter: "PyObject *)" -> "PyObject*)"
    s = re.sub(r"\s+(\*+)(?=\s*[,)])", r"\1", s)
    return s


def c_name(objtype, sig):
    s = re.sub(r"\s*=.*$", "", sig.strip()) if objtype != "macro" else sig.strip()
    if objtype in ("function", "macro"):
        depth, k = 0, 0
        # the first top-level "(" that follows an identifier
        for k, ch in enumerate(s):
            if ch == "(":
                head = s[:k].rstrip()
                m = re.search(r"([A-Za-z_][\w.:]*)$", head)
                rest = s[k + 1:].lstrip()
                if rest.startswith("*") and not m:
                    m2 = re.match(r"\*+\s*(?:const\s+)?([A-Za-z_]\w*)", rest)
                    if m2:
                        return m2.group(1)
                if m:
                    name = m.group(1)
                    if name in ("struct", "union", "enum", "const", "unsigned", "signed"):
                        continue
                    return name
            depth += 0
        m = re.search(r"([A-Za-z_][\w.]*)\s*$", s)
        return m.group(1) if m else None
    s = re.sub(r"\[[^\]]*\]", "", s)
    s = re.sub(r"\([^()]*\)\s*$", "", s).strip()
    m = re.search(r"([A-Za-z_][\w.]*)\s*$", s)
    return m.group(1) if m else None


def split_option_sig(sig):
    return [p.strip() for p in sig.split(", ") if p.strip()]


_opt_desc_re = re.compile(r"((?:/|--|-|\+)?[^\s=]+)(=?\s*.*)")


# ── cross-document labels and glossary terms ─────────────────────────────

_LABEL_LINE = re.compile(r"^\s*\.\.\s+_([^:`]+|`[^`]+`):\s*$")


def scan_labels(text):
    """-> ({normalised label: (title or None)}, {term (lower): term})"""
    labels, terms = {}, {}
    lines = text.split("\n")
    pending = []
    gl_ind = None
    gl_body = None
    n = len(lines)
    for k, l in enumerate(lines):
        s = l.strip()
        m = _LABEL_LINE.match(l)
        if m:
            pending.append(norm_name(m.group(1).strip("`")))
            continue
        if gl_ind is not None:
            if s and indent_of(l) <= gl_ind:
                gl_ind = gl_body = None
            elif s:
                if gl_body is None:
                    gl_body = indent_of(l)
                if indent_of(l) == gl_body and not s.startswith(".."):
                    t = re.sub(r"\s+:\s+.*$", "", s)
                    terms.setdefault(t.lower(), t)
        if re.match(r"^\s*\.\.\s+glossary::", l):
            gl_ind = indent_of(l)
            gl_body = None
        if not s:
            continue
        if pending:
            title = None
            nxt = lines[k + 1].rstrip() if k + 1 < n else ""
            if _ADORN.match(l.rstrip()) and k + 2 < n and _ADORN.match(lines[k + 2].rstrip()):
                title = lines[k + 1].strip()
            elif nxt and _ADORN.match(nxt) and len(nxt.strip()) >= len(s) and not _ADORN.match(l):
                title = s
            for p in pending:
                labels.setdefault(p, strip_inline(title) if title else None)
            pending = []
    return labels, terms


def label_index(root):
    """{label: [relpath, title]}, {term: [relpath, term]} over the whole
    source tree, cached per tree (the stamp: file count and newest mtime)."""
    import hashlib
    fixed = os.environ.get("RST_LABEL_INDEX")
    if fixed:
        # a snapshot of a real tree's index (test fixtures)
        try:
            with open(fixed, encoding="utf-8") as fh:
                data = json.load(fh)
            return data.get("labels", {}), data.get("terms", {})
        except (OSError, ValueError):
            return {}, {}
    files = []
    newest = 0.0
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith((".", "_build")) and x != "site")
        for nm in names:
            if nm.endswith((".rst", ".txt", ".inc")):
                pth = os.path.join(d, nm)
                try:
                    newest = max(newest, os.stat(pth).st_mtime)
                except OSError:
                    continue
                files.append(pth)
    stamp = "%d:%d" % (len(files), int(newest))
    cdir = os.environ.get("RST_LABEL_CACHE") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nvim", "rst-labels")
    cfile = os.path.join(cdir, hashlib.sha256(root.encode("utf-8")).hexdigest()[:24] + ".json")
    try:
        with open(cfile, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("stamp") == stamp and data.get("v") == 1:
            return data["labels"], data["terms"]
    except (OSError, ValueError):
        pass
    labels, terms = {}, {}
    for pth in sorted(files):
        if not pth.endswith(".rst"):
            continue
        try:
            with open(pth, "rb") as fh:
                txt = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        if not txt or ".. _" not in txt and "glossary::" not in txt:
            continue
        rel = os.path.relpath(pth, root)
        lb, tm = scan_labels(txt)
        for k, v in lb.items():
            labels.setdefault(k, [rel, v])
        for k, v in tm.items():
            terms.setdefault(k, [rel, v])
    try:
        os.makedirs(cdir, exist_ok=True)
        tmp = cfile + ".%d.tmp" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"v": 1, "stamp": stamp, "labels": labels, "terms": terms}, fh)
        os.replace(tmp, cfile)
    except OSError:
        pass
    return labels, terms


# ── the pass ─────────────────────────────────────────────────────────────

LITERAL_DIRECTIVES = {"code-block", "sourcecode", "code", "math", "raw",
                      "productionlist", "grammar-snippet", "graphviz", "digraph",
                      "graph", "kernel-render", "csv-table", "doctest",
                      "testcode", "testoutput", "testsetup", "testcleanup",
                      "parsed-literal", "highlight", "literalinclude", "qmp-example",
                      "mermaid", "uml", "kernel-include", "include",
                      "hxtool-doc", "qapi-doc", "kernel-doc", "kernel-abi",
                      "kernel-feat", "doxygenfile", "doxygenclass", "doxygenfunction",
                      "doxygenstruct", "doxygengroup", "doxygenindex"}
REMOVE = {"toctree-hidden", "tabularcolumns", "index", "meta", "sectionauthor",
          "moduleauthor", "codeauthor", "default-domain", "contents", "sectnum",
          "title", "cssclass", "testsetup", "testcleanup", "todo", "todolist",
          "maintainers-profile-toc", "c:namespace-push", "c:namespace-pop",
          "cpp:namespace-push", "cpp:namespace-pop", "highlightlang", "nosearch",
          "spelling:word-list", "spelling", "rst-class", "role-hidden"}
GENERATED = {"kernel-doc": "kernel-doc", "kernel-abi": "kernel-abi",
             "kernel-feat": "kernel-feat", "hxtool-doc": "hxtool-doc",
             "qapi-doc": "qapi-doc", "dbus-doc": "dbus-doc",
             "doxygenfile": "doxygen", "doxygenclass": "doxygen",
             "doxygenfunction": "doxygen", "doxygenstruct": "doxygen",
             "doxygengroup": "doxygen", "doxygenindex": "doxygen",
             "automodule": "autodoc", "autoclass": "autodoc",
             "autofunction": "autodoc", "automethod": "autodoc",
             "autoattribute": "autodoc", "autodata": "autodoc",
             "autoexception": "autodoc", "autosummary": "autosummary",
             "audit-event-table": "audit-event-table",
             "limited-api-list": "limited-api-list",
             "version-hex-cheatsheet": "version-hex-cheatsheet",
             "miscnews": "NEWS", "maintainers-include": "MAINTAINERS",
             "kernel-feat-list": "kernel-feat", "program-output": "program output",
             "command-output": "command output", "argparse": "argparse",
             "click": "click", "jinja": "jinja", "exec": "exec",
             "qapi-index": "qapi-index"}
CALLOUT = {"note": ("NOTE", ""), "seealso": ("NOTE", "See also"), "tip": ("TIP", ""),
           "hint": ("TIP", ""), "important": ("IMPORTANT", ""),
           "warning": ("WARNING", ""), "attention": ("WARNING", ""),
           "caution": ("CAUTION", ""), "danger": ("CAUTION", ""),
           "error": ("CAUTION", ""), "admonition": ("NOTE", None)}
VERSION = {"versionadded": "Added in version %s", "versionchanged": "Changed in version %s",
           "deprecated": "Deprecated since version %s", "versionremoved": "Removed in version %s",
           "soft-deprecated": "Soft deprecated since version %s"}
BOX = {"sidebar", "topic"}
UNWRAP = {"container", "ifconfig", "compound", "rst-class-box", "only-html",
          "tab-set", "tabs", "card", "grid", "grid-item", "grid-item-card",
          "dropdown", "details", "epigraph-x", "centered-x", "hlist",
          "list-table-x", "cssclass-x", "class-x", "group-tab", "tab", "tab-item"}
PY_STATE = {"module", "currentmodule", "py:module", "py:currentmodule"}
IMAGE_EXT = [".svg", ".png", ".gif", ".jpg", ".jpeg", ".webp"]

_DIR = re.compile(r"^\.\.\s+([A-Za-z0-9](?:[\w+.:-]*[A-Za-z0-9])?)\s?::(?:[ \t]+(.*?)|[ \t]*)$")
_FIELD = re.compile(r"^:((?:[^:\\`]|\\.|`[^`]*`)+):(?:[ \t]+(.*)|[ \t]*)$")
_OPTION = re.compile(r"^:([\w-]+(?: [^:]*)?):(?:[ \t]+(.*)|[ \t]*)$")
_FN_DEF = re.compile(r"^\.\.\s+\[(#[\w.+-]*|\*|\d+|[A-Za-z_][\w.+-]*)\](?:[ \t]+(.*)|[ \t]*)$")
_TARGET = re.compile(r"^\.\.\s+_")
_SUBST_DEF = re.compile(r"^\.\.\s+\|")
_FN_REF = re.compile(r"(?<![\w\\`])\[(#[\w.+-]*|\*|\d+|[A-Za-z_][\w.+-]*)\]_(?![\w`])")
_SIMPLE_BORDER = re.compile(r"^\s*=+(?:\s+=+)+\s*$")
_GRID_BORDER = re.compile(r"^\s*\+-+(?:\+-+)*\+\s*$")
_SUBST_REF = re.compile(r"(^|[\s(\[{'\"<:/-])\|([^|\s`](?:[^|`]*[^|\s`])?)\|(?=(__?)?($|[\s.,;:!?)\]}'\"/>-]))")
_LIST_MARK = re.compile(r"^(\s*)(?:[-*+•‣⁃]|\(?(?:\d+|#|[A-Za-z]|[ivxlcdmIVXLCDM]+)[.)])\s+")


def text_col(line):
    m = _LIST_MARK.match(line)
    if m:
        return len(m.group(0))
    return indent_of(line)


class Pass:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.root = find_root(self.path)
        self.repo = find_repo(self.path)
        self.conf = read_conf(self.root, self.repo)
        self.ids = Ids()
        self.module = None
        self.program = None
        self.c_ns = None
        self.stack = []          # open object directives: dicts with "indent"
        self.files = [self.path]
        self.subst = {}          # substitutions known to have a plain value
        self.index_serial = 0
        self.entity_subst = False
        self.used_subst = set()
        self.footnote_labels = set()
        self.defined = set()
        self._xindex = None
        self.own_labels = set()
        self.own_terms = set()

    # resolution of a path written in a directive
    def resolve(self, arg, here=None):
        here = here or self.files[-1]
        arg = arg.strip()
        if arg.startswith("<") and arg.endswith(">"):
            return None
        for var, val in (("$srctree", self.repo or os.path.dirname(self.root)),
                         ("${srctree}", self.repo or os.path.dirname(self.root))):
            if arg.startswith(var):
                return os.path.normpath(val + arg[len(var):])
        if arg.startswith("/"):
            return os.path.normpath(os.path.join(self.root, arg.lstrip("/")))
        return os.path.normpath(os.path.join(os.path.dirname(here), arg))

    def rel(self, target):
        return os.path.relpath(target, os.path.dirname(self.path))

    # ── top of the document ──
    def strip_file_fields(self, lines):
        """Sphinx takes a field list that is the document's first element as
        file-wide metadata (:orphan:, :tocdepth:, :github_url:) and shows
        none of it."""
        i, n = 0, len(lines)
        while i < n:
            s = lines[i].strip()
            if not s:
                i += 1
                continue
            if lines[i].startswith(".."):
                m = _DIR.match(lines[i])
                if (m and m.group(1).lower() not in ("meta", "highlight", "index")) or \
                        _TARGET.match(lines[i]) or _SUBST_DEF.match(lines[i]) or \
                        _FN_DEF.match(lines[i]):
                    break
                i += 1
                while i < n and (not lines[i].strip() or indent_of(lines[i]) > 0):
                    i += 1
                continue
            break
        if i < n and _FIELD.match(lines[i]) and not lines[i].startswith(" "):
            j = i
            while j < n and (_FIELD.match(lines[j]) and not lines[j].startswith(" ")
                             or (lines[j].strip() and indent_of(lines[j]) > 0)):
                j += 1
            nxt = j
            while nxt < n and not lines[nxt].strip():
                nxt += 1
            # a title must not be what follows a "field list" that is really
            # a definition: only true metadata names
            del lines[i:j]

    # ── main scanner ──
    def process(self, lines, base=0):
        out = []
        i, n = 0, len(lines)
        literal = None           # absolute indent of what opened a literal block
        pending = None           # text column of a paragraph that ended in "::"
        pending_item = False
        pending_idx = None
        para_item = False
        prev_blank = True
        prev_ind = 0
        prev_adorn = False
        para_col = 0
        table = None             # {"kind", "spans", "start"} inside a table
        while i < n:
            line = lines[i]
            s = line.strip()
            if table is not None:
                if table["kind"] == "grid":
                    if s.startswith(("+", "|")):
                        out.append(self.table_line(line, table))
                        i += 1
                        continue
                    table = None
                else:
                    if _SIMPLE_BORDER.match(line) and (i + 1 >= n or not lines[i + 1].strip()):
                        out.append(line)
                        table["borders"] += 1
                        if table["borders"] >= 2 or not table["header"]:
                            self.table_end(out, table)
                            table = None
                        i += 1
                        prev_blank = False
                        continue
                    if _SIMPLE_BORDER.match(line):
                        table["borders"] += 1
                        out.append(line)
                        i += 1
                        continue
                    out.append(self.table_line(line, table) if s else line)
                    i += 1
                    continue
            if literal is not None:
                if not s or indent_of(line) + base > literal:
                    out.append(line)
                    i += 1
                    continue
                literal = None
            if not s:
                out.append(line)
                prev_blank = True
                i += 1
                continue
            ind = indent_of(line) + base
            if pending is not None:
                # in a list item the literal may sit at the item's text column
                if prev_blank and (ind > pending or (pending_item and ind >= pending)):
                    # "text ::" (the expanded form): docutils drops the marker
                    # entirely; pandoc keeps a ":". A lone "::" paragraph is
                    # read the same by both.
                    k = pending_idx
                    if k is not None and k < len(out) and re.search(r"\s::$", out[k]) and out[k].strip() != "::":
                        pad = " " * indent_of(out[k]) if not _LIST_MARK.match(out[k]) else " " * text_col(out[k])
                        out[k:k + 1] = [out[k].rstrip()[:-2].rstrip(), "", pad + "::"]
                    elif k is not None and 0 < k < len(out) and out[k].strip() == "::" and out[k - 1].strip():
                        # "::" alone as a paragraph's last line
                        out[k:k] = [""]
                    literal = pending
                    pending = None
                    out.append(line)
                    i += 1
                    continue
                if prev_blank:
                    pending = None
            while self.stack and self.stack[-1]["indent"] >= ind:
                self.stack.pop()
            body = line[indent_of(line):]
            if body.startswith(".."):
                m = _DIR.match(body)
                if m:
                    res = self.directive(lines, i, base, m)
                    kind, payload, j = res
                    if kind == "emit":
                        out.extend(payload)
                        i = j
                    elif kind == "literal":
                        out.extend(payload)
                        literal = ind
                        i = j
                    elif kind == "splice":
                        lines[i:j] = payload
                        n = len(lines)
                    prev_blank = True
                    continue
                mf = _FN_DEF.match(body)
                if mf:
                    payload, j = self.footnote_def(lines, i, base, mf)
                    lines[i:j] = payload
                    n = len(lines)
                    continue
                if _TARGET.match(body) or _SUBST_DEF.match(body):
                    if _SUBST_DEF.match(body):
                        self.note_subst(body)
                        out.append(self.inline(line))
                    else:
                        out.append(line)
                    i += 1
                    # continuation lines of the target / definition
                    while i < n and lines[i].strip() and indent_of(lines[i]) + base > ind:
                        out.append(lines[i])
                        i += 1
                    # docutils lets explicit markup follow without a blank
                    # line; pandoc then swallows the next directive
                    if i < n and lines[i].strip().startswith(".."):
                        out.append("")
                        prev_blank = True
                    else:
                        prev_blank = False
                    continue
                if body == ".." or body.startswith(".. ") or body.startswith("..\t"):
                    # a comment: docutils takes every following line that is
                    # blank or indented deeper (pandoc stops at the first
                    # blank line and shows the rest). An empty ".." before a
                    # blank line only separates blocks.
                    if body.strip() == ".." and (i + 1 >= n or not lines[i + 1].strip()):
                        out.append(line)
                        i += 1
                        continue
                    i = self._block_end(lines, i, base, ind)
                    prev_blank = True
                    continue
            if prev_blank and (_SIMPLE_BORDER.match(line) or _GRID_BORDER.match(line)) and \
                    i + 1 < n and lines[i + 1].strip():
                kind = "grid" if _GRID_BORDER.match(line) else "simple"
                spans = [(m.start(), m.end()) for m in re.finditer(r"=+", line)] if kind == "simple" else []
                # a simple table with a header has three borders, else two
                header = False
                if kind == "simple":
                    k = i + 1
                    while k < n and lines[k].strip():
                        if _SIMPLE_BORDER.match(lines[k]):
                            header = k + 1 < n and lines[k + 1].strip() != ""
                            break
                        k += 1
                table = {"kind": kind, "spans": spans, "start": len(out), "ids": [],
                         "borders": 0, "header": header,
                         "cols": {k for k, ch in enumerate(line) if ch == "+"}}
                out.append(line)
                i += 1
                continue
            if prev_blank and body.startswith(">>>"):
                j = i
                while j < n and lines[j].strip():
                    j += 1
                pad = " " * (indent_of(line))
                out.append(pad + ".. code-block:: python")
                out.append(pad + "   :class: doctest")
                out.append("")
                for k in range(i, j):
                    out.append(pad + "   " + lines[k][indent_of(line):] if lines[k].strip() else "")
                i = j
                prev_blank = False
                continue
            mlm = _LIST_MARK.match(line)
            if mlm and prev_blank and _FIELD.match(line[mlm.end():]):
                # a field list opening on a list item's first line: the
                # item's text column is the field list's indent
                marker = line[:mlm.end()]
                lines[i] = " " * len(marker) + line[mlm.end():]
                res = self.field_list(lines, i, base, len(marker) + base)
                if res:
                    payload, j = res
                    k = 0
                    while k < len(payload) and not payload[k].strip():
                        k += 1
                    if k < len(payload):
                        payload[k] = marker + payload[k][len(marker):]
                    lines[i:j] = payload
                    n = len(lines)
                    prev_blank = False
                    continue
                lines[i] = line
            if (prev_blank or ind > prev_ind) and _FIELD.match(body) and not body.startswith(":sx"):
                res = self.field_list(lines, i, base, ind)
                if res:
                    payload, j = res
                    # scanned again: field bodies hold directives too
                    lines[i:j] = payload
                    n = len(lines)
                    prev_blank = True
                    continue
            if prev_blank or prev_adorn or (ind > prev_ind and ind != para_col):
                # a new block: after a blank line, or a definition's body
                # right under its term (a list item's next line, at its text
                # column, only continues the paragraph)
                para_col = text_col(line) + base
                para_item = text_col(line) > indent_of(line)
            if s == "::" and out and out[-1].strip() and not prev_blank:
                # docutils never takes a 2-character "::" for a title
                # underline (pandoc does): it is the paragraph's literal marker
                out.append("")
            if s.endswith("::") and not s.endswith("\\::"):
                pending = para_col
                pending_item = para_item
                pending_idx = len(out)
            new = self.inline(line)
            grow = len(new.rstrip()) - len(line.rstrip())
            if grow > 0 and not _ADORN.match(s):
                # a section title grew (an escape, a resolved :ref:): its
                # adornment must stay at least as long
                if i + 1 < n and _ADORN.match(lines[i + 1].strip()) and \
                        len(lines[i + 1].rstrip()) >= len(line.rstrip()) and \
                        len(lines[i + 1].rstrip()) < len(new.rstrip()):
                    a = lines[i + 1].rstrip()
                    lines[i + 1] = a + a.strip()[0] * (len(new.rstrip()) - len(a))
                if out and _ADORN.match(out[-1].strip()) and len(out[-1].rstrip()) >= len(line.rstrip()) \
                        and len(out[-1].rstrip()) < len(new.rstrip()):
                    a = out[-1].rstrip()
                    out[-1] = a + a.strip()[0] * (len(new.rstrip()) - len(a))
            out.append(new)
            prev_blank = False
            prev_ind = ind
            prev_adorn = bool(_ADORN.match(s))
            i += 1
        return out

    def _under_term(self, lines, i, base):
        k = i - 1
        return k >= 0 and lines[k].strip() and indent_of(lines[k]) < indent_of(lines[i])

    def table_line(self, line, table):
        """A table row: no rewrite may change its width (columns are
        positions). An object directive in a cell is shown as its signature
        in a literal; its ids go in front of the table."""
        def repl(m):
            name, rest = m.group(1).lower(), m.group(2).rstrip()
            dom, _, obj = name.rpartition(":")
            dom = dom or ("py" if obj in PY_OBJ else "")
            try:
                text, ids, _p = self.signature(dom, obj, name, rest, {})
            except Exception:
                text, ids = rest, []
            table["ids"].extend(ids)
            new = "``" + rest + "``"
            width = len(m.group(0))
            return new + " " * max(0, width - len(new)) if len(new) <= width else m.group(0)
        if ".. " in line:
            line = re.sub(r"\.\.\s([A-Za-z][\w:-]*)::\s(\S(?:\S| (?! ))*)", repl, line)
        # what inline() escapes with a backslash (a stray bar, "_Bool") gets a
        # one-column placeholder here, turned back by the filter
        borders = set()
        if table["kind"] == "grid":
            borders = table.get("cols", set())
            if _GRID_BORDER.match(line) or re.match(r"^\s*\+[-=+]+\+\s*$", line):
                table["cols"] = {k for k, ch in enumerate(line) if ch == "+"}
                return line
        chars = list(line)
        defined = [(m.start(2) - 1, m.end(2)) for m in _SUBST_REF.finditer(line)
                   if m.group(2) in self.defined or m.group(2) in ("version", "release", "today")
                   or (m.group(2) + ";") in html.entities.html5]
        keep = {k for a, b in defined for k in (a, b)}
        for k, ch in enumerate(chars):
            if ch == "|" and k not in borders and k not in keep and (k == 0 or chars[k - 1] != "\\"):
                if table["kind"] == "grid" and not borders and (k == indent_of(line) or k == len(line.rstrip()) - 1):
                    continue
                chars[k] = BAR_PH
            elif ch == "_" and (k == 0 or chars[k - 1] in " \t([{'\"/") and k + 1 < len(chars) and \
                    chars[k + 1].isalnum():
                chars[k] = UNDERSCORE_PH
        for a, b in defined:
            self.used_subst.add(line[a + 1:b])
        return "".join(chars)

    def table_end(self, out, table):
        if table["ids"]:
            ws = " " * indent_of(out[table["start"]])
            out[table["start"]:table["start"]] = \
                [ws + "".join(ANC_OPEN + i + ANC_CLOSE for i in table["ids"]), ""]

    def head_end(self, lines, i, base):
        """End of a directive's header chunk (arguments and options): the
        first blank line, or the end of its block."""
        ind = indent_of(lines[i]) + base
        j = i + 1
        while j < len(lines) and lines[j].strip() and indent_of(lines[j]) + base > ind:
            j += 1
        return j

    def _block_end(self, lines, i, base, ind):
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or indent_of(lines[j]) + base > ind):
            j += 1
        # trailing blank lines belong to what follows
        while j > i + 1 and not lines[j - 1].strip():
            j -= 1
        return j

    # ── inline rewrites done in text: footnote refs, :doc:, subst use ──
    def inline(self, line):
        if re.match(r"^\s*(?:[-*+\u2022]|\(?(?:\d+|#|[A-Za-z])[.)])\s+\.\.(\s|$)", line):
            # explicit markup opening a list item (a label in a table cell)
            return line
        if line.endswith("-") and re.search(r"[^-\\\s]-$|\s-$", line) and re.search(r"\w", line):
            # pandoc joins "a-" + "b" on the next line into "a-b"; docutils
            # keeps the line break (a space)
            line = line[:-1] + "\\-"
        if "`" not in line and "|" not in line and "_" not in line:
            return line
        parts = re.split(r"(``.+?``|:[\w:+.-]+:`[^`]*`|`[^`]*`_{0,2})", line)
        for k in range(0, len(parts)):
            p = parts[k]
            if k % 2 == 0:
                if "_" in p:
                    # "_Bool": docutils text, pandoc an inline target
                    p = re.sub(r"(^|(?<=[\s(\[{'\"/]))_(?=[A-Za-z0-9])", r"\\_", p)
                if "|" in p and not (k == 0 and re.match(r"^\s*(\|(\s|$)|\+[-=+])", line)):
                    # every bar that is not a real substitution reference is
                    # text (pandoc's reader trips on some, e.g. "a|b__c|d")
                    segs = []
                    last = 0
                    for mm in _SUBST_REF.finditer(p):
                        segs.append(re.sub(r"(?<!\\)\|", r"\\|", p[last:mm.start()]))
                        segs.append(self._subst_ref(mm))
                        last = mm.end()
                    segs.append(re.sub(r"(?<!\\)\|", r"\\|", p[last:]))
                    p = "".join(segs)
                parts[k] = p
            elif p.startswith(":doc:`"):
                parts[k] = self.doc_role(p[6:-1])
            elif p.startswith((":ref:`", ":std:ref:`")):
                parts[k] = self.ref_role(p, p[p.index("`") + 1:-1])
            elif p.startswith(":term:`"):
                parts[k] = self.term_role(p, p[7:-1])
        return "".join(parts)

    def _subst_ref(self, m):
        name = m.group(2)
        if name in self.defined or name in ("version", "release", "today") or \
                (name + ";") in html.entities.html5:
            self.used_subst.add(name)
            return m.group(0)
        # nothing defines it: the bars are the author's own text (Sphinx
        # would flag the reference and print it as written)
        return m.group(1) + "\\|" + name + "\\|"

    def prescan(self, text, path, depth=0):
        """Substitution names defined by the page, its includes and the
        project's prolog/epilog, known before the scan reaches their use."""
        for mm in re.finditer(r"^\s*\.\.\s+\|([^|]+)\|", text, re.M):
            self.defined.add(mm.group(1))
        if depth > MAX_INCLUDE_DEPTH:
            return
        for mm in re.finditer(r"^\s*\.\.\s+(?:kernel-)?include::\s*(\S+)", text, re.M):
            tgt = self.resolve(mm.group(1), here=path)
            if tgt and os.path.isfile(tgt):
                sub = read_text(tgt)
                if sub:
                    self.prescan(sub, tgt, depth + 1)

    def xindex(self):
        if self._xindex is None:
            try:
                self._xindex = label_index(self.root)
            except Exception:
                self._xindex = ({}, {})
        return self._xindex

    def ref_role(self, whole, t):
        """A :ref: to another document: the target's title, linked to the
        file. A label on this page is left to the filter."""
        mt = re.match(r"^(.*?)\s*<([^<>]+)>$", t, re.S)
        title, label = (mt.group(1), mt.group(2)) if mt and mt.group(1) else (None, t)
        key = norm_name(label.strip().lstrip("!~"))
        if key in self.own_labels:
            return whole
        hit = self.xindex()[0].get(key)
        if not hit:
            return whole
        rel, ttl = hit
        disp = title or ttl
        if not disp:
            return whole
        target = self.rel(os.path.join(self.root, rel)) + "#" + du_make_id(key)
        return "`%s <%s>`__" % (rst_escape_title(strip_inline(disp)), target)

    def term_role(self, whole, t):
        mt = re.match(r"^(.*?)\s*<([^<>]+)>$", t, re.S)
        title, term = (mt.group(1), mt.group(2)) if mt and mt.group(1) else (None, t)
        key = " ".join(term.split()).lower()
        if key in self.own_terms:
            return whole
        hit = self.xindex()[1].get(key)
        if not hit:
            return whole
        rel, real = hit
        target = self.rel(os.path.join(self.root, rel)) + "#" + sx_make_id("term-" + real)
        return "`%s <%s>`__" % (rst_escape_title(" ".join((title or term).split())), target)

    def doc_role(self, t):
        mt = re.match(r"^(.*?)\s*<([^<>]+)>$", t, re.S)
        title, target = (mt.group(1), mt.group(2)) if mt and mt.group(1) else (None, t)
        target = target.strip().lstrip("!~")
        path = self.resolve(target + ".rst")
        if path and not os.path.exists(path):
            alt = self.resolve(target + ".txt")
            if alt and os.path.exists(alt):
                path = alt
        if not title:
            title = (doc_title(path) if path and os.path.exists(path) else None) or \
                target.rsplit("/", 1)[-1]
        if path and os.path.exists(path):
            return "`%s <%s>`__" % (rst_escape_title(title), self.rel(path))
        return rst_escape_text(title)

    def note_subst(self, body):
        m = re.match(r"^\.\.\s+\|([^|]+)\|\s+replace::\s+(.*)$", body)
        if m:
            self.subst[m.group(1)] = strip_inline(m.group(2))
        m = re.match(r"^\.\.\s+\|([^|]+)\|", body)
        if m:
            self.subst.setdefault(m.group(1), None)

    # ── directives ──
    def gather(self, lines, i, base, takes_args=True):
        """-> header arg, arg continuation lines, [(opt, value)], content
        start index, block end index, []. For a directive that takes no
        argument, lines right under the header that are not options are
        content: the content start index then points at the first of them."""
        line = lines[i]
        ind = indent_of(line) + base
        m = _DIR.match(line.strip())
        arg = (m.group(2) or "").strip() if m else ""
        end = self._block_end(lines, i, base, ind)
        j = i + 1
        while j < end and lines[j].strip():
            j += 1
        chunk = list(range(i + 1, j))
        cont, opts = [], []
        k = 0
        if takes_args:
            while k < len(chunk) and not _OPTION.match(lines[chunk[k]].strip()):
                cont.append(lines[chunk[k]].strip())
                k += 1
        while k < len(chunk):
            l = lines[chunk[k]].strip()
            mo = _OPTION.match(l)
            if mo and (takes_args or not opts or True):
                opts.append([mo.group(1), (mo.group(2) or "").strip()])
            elif opts and indent_of(lines[chunk[k]]) > indent_of(lines[chunk[k - 1]]):
                opts[-1][1] = (opts[-1][1] + " " + l).strip()
            elif not takes_args:
                # content starts here, without a blank line
                return arg, [], opts, chunk[k], end, []
            else:
                cont.append(l)
            k += 1
        content_start = j + 1 if j < end else end
        return arg, cont, opts, content_start, end, []

    def directive(self, lines, i, base, m):
        name = m.group(1)
        lname = name.lower()
        line = lines[i]
        ws = " " * indent_of(line)
        ind = indent_of(line) + base
        if lname.startswith("sx-"):
            j = i + 1
            if j < len(lines) and lines[j].strip().startswith(":sx:"):
                j += 1
            return ("emit", lines[i:j], j)
        dom, _, obj = lname.rpartition(":")
        if dom == "py" or (not dom and obj in PY_OBJ and obj not in ("type", "object")):
            dom = dom or "py"
        # docutils' own `class` directive (a CSS class on what follows) and
        # Python's `.. class::` share a name
        if lname == "class":
            arg = (m.group(2) or "").strip()
            j = i + 1
            has_body = False
            while j < len(lines) and lines[j].strip() == "":
                j += 1
            if j < len(lines) and indent_of(lines[j]) + base > ind:
                has_body = True
            if re.match(r"^[a-z][a-z0-9-]*( [a-z][a-z0-9-]*)*$", arg) and not has_body:
                return ("emit", [], self._block_end(lines, i, base, ind))
        if lname in PY_STATE:
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            mod = arg.strip()
            out = []
            if obj == "module":
                self.module = mod or None
                if mod:
                    out = [ws + ANC_OPEN + self.ids.take("module-" + mod) + ANC_CLOSE, ""]
                    for o, v in opts:
                        if o == "deprecated":
                            pass
            else:
                self.module = None if mod in ("", "None") else mod
            self.stack = [e for e in self.stack if e.get("dom") != "py"]
            return ("emit", out, end)
        if lname in ("program", "std:program"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            a = arg.strip()
            self.program = None if a in ("", "None") else re.sub(r"\s+", "-", a)
            return ("emit", [], end)
        if lname in ("c:namespace", "cpp:namespace"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            a = arg.strip()
            self.c_ns = None if a in ("", "0", "NULL", "None") else a
            return ("emit", [], end)
        if lname in ("default-role", "role"):
            return ("emit", lines[i:self._block_end(lines, i, base, ind)],
                    self._block_end(lines, i, base, ind))
        if lname in ("highlight", "highlightlang"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            return ("emit", [ws + ".. highlight:: " + arg.strip(), ""], end)
        if lname == "index":
            # Sphinx gives every index directive a target, index-N
            # (numbered by the filter, together with the roles that make one)
            return ("emit", [ws + ANC_OPEN + "index-?" + ANC_CLOSE, ""],
                    self._block_end(lines, i, base, ind))
        if lname in REMOVE:
            # right under a definition-list term the body must not vanish
            # from the structure
            return ("emit", [ws + ".."] if self._under_term(lines, i, base) else [],
                    self._block_end(lines, i, base, ind))
        if lname == "toctree":
            return ("emit", self.toctree(lines, i, base, ws), self._block_end(lines, i, base, ind))
        if lname in GENERATED:
            return ("emit", self.generated(lines, i, base, ws, lname),
                    self._block_end(lines, i, base, ind))
        if lname in ("include", "kernel-include"):
            return ("emit", self.include(lines, i, base, ws), self._block_end(lines, i, base, ind))
        if lname == "literalinclude":
            return ("emit", self.literalinclude(lines, i, base, ws),
                    self._block_end(lines, i, base, ind))
        if lname == "only":
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            expr = " ".join([arg] + cont)
            keep = eval_only(expr)
            return ("splice", dedent_block(lines[cs:end], ind - base) if keep else [], end)
        if lname in UNWRAP:
            arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=False)
            body = dedent_block(lines[cs:end], ind - base)
            head = []
            if lname in ("tab", "group-tab", "tab-item", "card", "dropdown",
                         "grid-item-card", "details") and arg:
                head = [ws + "**" + rst_escape_text(arg) + "**", ""]
            if extra:
                head += [ws + x for x in extra] + [""]
            return ("splice", head + body, end)
        if lname in ("code-tab",):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            parts = arg.split(None, 1)
            lang = parts[0] if parts else ""
            label = parts[1] if len(parts) > 1 else lang
            out = [ws + "**" + rst_escape_text(label) + "**", "", ws + ".. code-block:: " + lang, ""]
            out += lines[cs:end]
            return ("splice", out, end)
        if lname in ("doctest", "testcode", "testoutput", "pycon", "ipython"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            lang = "text" if lname == "testoutput" else "python"
            if any(o == "hide" for o, _v in opts):
                return ("emit", [], end)
            head = [ws + ".. code-block:: " + lang]
            if lang == "python":
                head.append(ws + "   :class: doctest")
            return ("literal", head + [""], cs)
        if lname in ("productionlist", "grammar-snippet"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            body = [x.strip() for x in [arg] + cont if x.strip()] if lname == "productionlist" else []
            rest = [l for l in lines[cs:end]]
            out = [ws + ".. code-block:: text", ""]
            for b in body:
                out.append(ws + "   " + b)
            out += rest
            return ("emit", out, end)
        if lname in ("graphviz", "digraph", "graph", "kernel-render", "mermaid", "uml"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            lang = {"kernel-render": "dot" if arg.strip().upper() == "DOT" else "text",
                    "mermaid": "mermaid", "uml": "text"}.get(lname, "dot")
            out = []
            caption = dict(opts).get("caption")
            if caption:
                out += [ws + rst_escape_text(caption), ""]
            if lname in ("digraph", "graph"):
                out += [ws + ".. code-block:: dot", "", ws + "   " + lname + " " + arg + " {"]
                out += lines[cs:end]
                out += [ws + "   }"]
                return ("emit", out, end)
            if cs >= end and lname == "graphviz" and arg:
                path = self.resolve(arg)
                body = read_text(path) if path else None
                if body is None:
                    return ("emit", [], end)
                out += [ws + ".. code-block:: dot", ""] + [ws + "   " + l if l.strip() else ""
                                                           for l in body.rstrip("\n").split("\n")]
                return ("emit", out, end)
            out += [ws + ".. code-block:: " + lang, ""] + lines[cs:end]
            return ("emit", out, end)
        if lname == "parsed-literal":
            arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=False)
            body = lines[cs:end]
            while body and not body[-1].strip():
                body.pop()
            out = [ws + ".. code-block:: text", ""]
            plain = []
            for l in extra:
                plain.append(ws + "   " + strip_inline(l, self.subst_values()))
            for l in body:
                plain.append(strip_inline(l, self.subst_values()) if l.strip() else "")
            return ("emit", out + plain, end)
        if lname in ("code-block", "sourcecode", "code"):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            lang = arg.strip()
            out = [ws + ".. code-block::" + (" " + lang if lang else "")]
            for o, v in opts:
                out.append(ws + "   :%s: %s" % (o, v) if v else ws + "   :%s:" % o)
            out.append("")
            body = lines[cs:end]
            dd = dict(opts).get("dedent")
            if dd is not None:
                body = dedent_code(body, dd)
            out += body
            return ("emit", out, end)
        if lname in ("figure", "image", "kernel-figure", "kernel-image"):
            return self.figure(lines, i, base, ws, lname, m)
        if lname == "flat-table":
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            out = [ws + ".. list-table::" + (" " + arg if arg else "")]
            for o, v in opts:
                if o in ("header-rows", "stub-columns", "widths", "align", "width"):
                    out.append(ws + "   :%s: %s" % (o, v))
            out.append(ws + "   :class: flat-table")
            out.append("")
            return ("emit", out, cs)
        if lname in VERSION or lname == "deprecated-removed":
            out, nxt = self.version_box(lines, i, base, ws, lname)
            return ("splice", out, nxt)
        if lname in CALLOUT:
            return self.callout(lines, i, base, ws, lname)
        if lname in BOX:
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            title = " ".join([arg] + cont).strip()
            return ("emit", [ws + ".. sx-box::", ws + "   :sx: " + hexj({"title": title}), ""], cs)
        if lname == "rubric":
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            return ("emit", [ws + "**" + rst_escape_text(" ".join([arg] + cont).strip()) + "**", ""], end)
        if lname == "glossary":
            arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=False)
            body = list(lines[cs:end])
            ti = min([indent_of(l) for l in body if l.strip()] or [0])
            # the glossary's own parser allows blank lines between a term and
            # its definition; a definition list does not
            fixed = []
            k = 0
            while k < len(body):
                l = body[k]
                fixed.append(l)
                if l.strip() and indent_of(l) == ti and not l.strip().startswith(".."):
                    # more term lines for the same definition: the site shows
                    # them as bold paragraphs at the top of the definition
                    extra = []
                    j = k + 1
                    while j < len(body) and body[j].strip() and indent_of(body[j]) == ti:
                        extra.append(body[j].strip())
                        j += 1
                    while j < len(body) and not body[j].strip():
                        j += 1
                    if j < len(body) and indent_of(body[j]) > ti:
                        di = " " * indent_of(body[j])
                        for t in extra:
                            tid = sx_make_id("term-" + re.sub(r"\s+:\s+.*$", "", t))
                            fixed += [di + ANC_OPEN + tid + ANC_CLOSE, "",
                                      di + "**" + rst_escape_text(t) + "**", ""]
                        k = j
                        continue
                k += 1
            return ("splice", [ws + ".. sx-glossary::", ws + "   :sx: " + hexj({}), ""] + fixed, end)
        if lname == "impl-detail":
            arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=False)
            lab = "**CPython implementation detail:**"
            first = " ".join([arg] + extra).strip()
            body = dedent_block(lines[cs:end], ind - base)
            if first:
                return ("splice", [ws + lab + " " + first, ""] + body, end)
            # the label joins the first paragraph of the body
            k = 0
            while k < len(body) and not body[k].strip():
                k += 1
            if k < len(body):
                body[k] = ws + lab + " " + body[k].lstrip()
            return ("splice", body, end)
        if lname == "availability":
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            plat = " ".join([arg] + cont).strip()
            intro = os.path.join(self.root, "library", "intro.rst")
            lab = ("`Availability <%s#availability>`__" % self.rel(intro)) if exists(intro) \
                else "Availability"
            txt = ws + lab + ": " + plat
            return ("splice", [txt, ""] + dedent_block(lines[cs:end], ind - base), end)
        if lname == "audit-event":
            return ("emit", self.audit_event(lines, i, base, ws), self._block_end(lines, i, base, ind))
        if lname == "corresponding-type-slot":
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            return ("emit", [ws + "**Corresponding type slot:** ``" + arg.strip() + "``", ""], end)
        if lname == "monitoring-event" or (dom == "py" and obj in PY_OBJ) or \
                (dom in ("c", "cpp", "js") and obj in (C_OBJ | CPP_OBJ | JS_OBJ)) or \
                (dom in ("", "std") and obj in STD_OBJ) or \
                (dom in ("rst", "qapi", "dbus", "kernel", "confval")) or lname in ("opcode", "pdbcommand"):
            return self.object(lines, i, base, ws, dom, obj, lname)
        if lname in ("raw",):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            return ("emit", [], end)
        if lname in ("epigraph", "highlights", "pull-quote"):
            arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=False)
            return ("splice", reindent_quote(dedent_block(lines[cs:end], ind - base), ws, extra), end)
        if lname in ("centered",):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            return ("emit", [ws + "**" + " ".join([arg] + cont) + "**", ""], end)
        if lname in ("hlist",):
            arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
            return ("splice", dedent_block(lines[cs:end], ind - base), end)
        if lname in ("math",):
            return ("literal", lines[i:i + 1], i + 1)
        if lname in ("list-table", "table", "csv-table", "figure", "image",
                     "container", "compound", "line-block", "replace", "unicode",
                     "date", "rubric", "class", "sidebar", "topic"):
            if lname == "csv-table":
                return self.csv_table(lines, i, base, ws)
            j = self.head_end(lines, i, base)
            return ("emit", lines[i:j], j)
        # any other directive: Sphinx would need an extension pandoc does not
        # have. Show its content as plain blocks (with its argument as a bold
        # lead-in when it has one), never the directive line itself.
        arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=True)
        head = []
        a = " ".join([arg] + cont).strip()
        if a:
            head = [ws + "**" + rst_escape_text(a) + "**", ""]
        return ("splice", head + dedent_block(lines[cs:end], ind - base), end)

    def subst_values(self):
        out = {}
        for k, v in self.subst.items():
            if v is not None:
                out[k] = v
        for k in ("version", "release"):
            if self.conf.get(k):
                out.setdefault(k, self.conf[k])
        return out

    # ── csv-table: pandoc's CSV reader is stricter than docutils' ──
    def csv_table(self, lines, i, base, ws):
        import csv
        import io
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        od = dict(opts)
        if od.get("file"):
            path = self.resolve(od["file"])
            data = read_text(path) if path and os.path.isfile(path) else None
            if data is None:
                return ("emit", [ws + "*Table file not available:* ``%s``" % od["file"].replace("``", ""), ""], end)
        elif od.get("url"):
            return ("emit", [ws + "*Table at* <%s>" % od["url"], ""], end)
        else:
            body = lines[cs:end]
            mi = min([indent_of(l) for l in body if l.strip()] or [0])
            data = "\n".join(l[mi:] for l in body)
        delim = od.get("delim", ",")
        delim = {"tab": "\t", "space": " ", "comma": ","}.get(delim, delim[:1] or ",")
        quote = (od.get("quote") or '"')[:1]
        esc = od.get("escape") or None
        try:
            rows = list(csv.reader(io.StringIO(data), delimiter=delim, quotechar=quote,
                                   escapechar=esc[:1] if esc else None,
                                   skipinitialspace="keepspace" not in od))
        except csv.Error:
            rows = [l.split(delim) for l in data.split("\n")]
        rows = [r for r in rows if any(c.strip() for c in r)]
        if not rows:
            return ("emit", [], end)
        out = [ws + ".. list-table::" + (" " + arg if arg else "")]
        hdr = od.get("header-rows")
        extra = []
        if od.get("header"):
            try:
                extra = [next(csv.reader(io.StringIO(od["header"]), delimiter=",", quotechar=quote,
                                         skipinitialspace=True))]
            except (csv.Error, StopIteration):
                extra = []
        if extra:
            hdr = str(int(hdr or 0) + len(extra))
        if hdr:
            out.append(ws + "   :header-rows: " + hdr)
        if od.get("stub-columns"):
            out.append(ws + "   :stub-columns: " + od["stub-columns"])
        out.append("")
        width = max(len(r) for r in extra + rows)
        for r in extra + rows:
            r = list(r) + [""] * (width - len(r))
            for k, c in enumerate(r):
                cl = c.strip().split("\n") if c.strip() else [""]
                lead = ws + ("   * - " if k == 0 else "     - ")
                out.append((lead + cl[0]).rstrip() if cl[0] else lead.rstrip())
                for more in cl[1:]:
                    out.append(ws + "       " + more.strip() if more.strip() else "")
        out.append("")
        return ("emit", out, end)

    # ── version boxes ──
    def version_box(self, lines, i, base, ws, lname):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        words = arg.split(None, 2 if lname == "deprecated-removed" else 1)
        if lname == "deprecated-removed":
            ver, rem = (words + ["", ""])[:2]
            rest = words[2] if len(words) > 2 else ""
            cur = self.conf.get("version") or ""
            try:
                gone = [int(x) for x in re.findall(r"\d+", rem)] <= [int(x) for x in re.findall(r"\d+", cur)]
            except ValueError:
                gone = False
            label = ("Deprecated since version %s, removed in version %s" if gone and cur
                     else "Deprecated since version %s, will be removed in version %s") % (ver, rem)
        else:
            ver = words[0] if words else ""
            rest = words[1] if len(words) > 1 else ""
            label = VERSION[lname] % ver
        first = " ".join(x for x in [rest] + cont if x).strip()
        out = [ws + ".. sx-version::", ws + "   :sx: " + hexj({"label": label}), ""]
        body_ind = None
        for l in lines[cs:end]:
            if l.strip():
                body_ind = indent_of(l)
                break
        pad = " " * (body_ind if body_ind is not None else len(ws) + 3)
        if first:
            out += [pad + first, ""]
        return out, min(cs, end)

    # ── admonitions ──
    def callout(self, lines, i, base, ws, lname):
        kind, title = CALLOUT[lname]
        takes = lname == "admonition"
        arg, cont, opts, cs, end, extra = self.gather(lines, i, base, takes_args=takes)
        if lname == "admonition":
            title = " ".join([arg] + cont).strip()
            first = []
        else:
            first = ([arg] if arg else []) + extra
        out = [ws + ".. sx-callout::", ws + "   :sx: " + hexj({"kind": kind, "title": title or ""})]
        name = dict(opts).get("name")
        out.append("")
        body_ind = None
        for l in lines[cs:end]:
            if l.strip():
                body_ind = indent_of(l)
                break
        pad = " " * (body_ind if body_ind is not None else len(ws) + 3)
        if name:
            out += [pad + ANC_OPEN + self.ids.take(du_make_id(name)) + ANC_CLOSE, ""]
        if first:
            out += [pad + x for x in first] + [""]
        return ("splice", out, cs if cs < end else end)

    # ── object descriptions ──
    def object(self, lines, i, base, ws, dom, obj, lname):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        raw = [arg] + cont
        # a trailing backslash continues a signature on the next line
        sigs = []
        for r in raw:
            if sigs and sigs[-1].endswith("\\"):
                sigs[-1] = sigs[-1][:-1] + " " + r.strip()
            elif r.strip():
                sigs.append(r.strip())
        if not sigs:
            sigs = [""]
        optd = {}
        for o, v in opts:
            optd[o] = v
        noindex = any(k in optd for k in ("noindex", "no-index", "noindexentry", "no-index-entry"))
        ind = len(ws) + base
        depth = len([e for e in self.stack if e["indent"] < ind])
        heads = []
        pushed = None
        for sig in sigs:
            text, ids, push = self.signature(dom, obj, lname, sig, optd)
            if noindex:
                ids = []
            heads.append({"text": text, "ids": ids})
            pushed = push or pushed
        self.stack.append({"indent": ind, "dom": dom, "cls": pushed,
                           "kind": obj})
        data = {"heads": heads, "depth": depth}
        if "no-typesetting" in optd:
            # Sphinx 7.2+: the target only, nothing shown
            data["anchor_only"] = True
        out = [ws + ".. sx-obj::", ws + "   :sx: " + hexj(data), ""]
        self._doc_ctx = True
        if cs >= end:
            return ("emit", out, end)
        return ("emit", out, cs)

    def cur_class(self, dom):
        for e in reversed(self.stack):
            if e.get("dom") == dom and e.get("cls"):
                return e["cls"]
        return None

    def signature(self, dom, obj, lname, sig, opts):
        """-> (display text, [ids], class pushed for nested members)"""
        sig1 = " ".join(sig.split())
        if lname == "opcode":
            name = sig1.split()[0] if sig1 else ""
            return sig1, [self.ids.make("opcode", name)] if name else [], None
        if lname == "pdbcommand":
            name = sig1.split()[0] if sig1 else ""
            while "(" in name:
                name2 = re.sub(r"\(([^()]*)\)", r"\1", name)
                if name2 == name:
                    break
                name = name2
            return sig1, [self.ids.make("pdbcommand", name)] if name else [], None
        if lname == "monitoring-event":
            return sig1, [self.ids.make("monitoring-event", sig1)] if sig1 else [], None
        if dom == "py":
            if obj == "2to3fixer":
                return sig1, [self.ids.make("2to3fixer", sig1)], None
            m = _py_sig_re.match(sig1)
            if not m:
                return sig1, [], None
            prefix, name = m.group(1) or "", m.group(2)
            modname = opts.get("module", self.module)
            classname = self.cur_class("py")
            add_module = True
            if classname:
                add_module = False
                if prefix and (prefix == classname or prefix.startswith(classname + ".")):
                    fullname = prefix + name
                    prefix = prefix[len(classname):].lstrip(".")
                elif prefix:
                    fullname = classname + "." + prefix + name
                else:
                    fullname = classname + "." + name
            else:
                fullname = prefix + name
            rest = sig1[len(m.group(1) or ""):]
            disp = rest
            if obj in ("attribute", "data", "property", "type"):
                if opts.get("type"):
                    disp += ": " + opts["type"]
                if opts.get("value"):
                    disp += " = " + opts["value"]
            if prefix:
                disp = prefix + disp
            elif modname and add_module and self.conf["add_module_names"] and obj != "module":
                disp = modname + "." + disp
            ann = PY_PREFIX.get(obj, "")
            if obj in ("decorator", "decoratormethod"):
                ann = "@"
            for o, a in PY_OPT_PREFIX:
                if o in opts and a not in ann:
                    ann = a + ann
            if "type" in opts and obj == "method":
                pass
            full = (modname + "." + fullname) if modname else fullname
            ids = [self.ids.take(full)] if full not in self.ids.used else []
            push = fullname if obj in PY_CLASSLIKE else None
            return ann + disp, ids, push
        if dom == "c":
            disp = c_normalise(sig1)
            name = c_name(obj, sig1)
            if obj in ("struct", "union", "enum") and not disp.startswith(obj + " "):
                disp = obj + " " + disp
            elif obj == "type" and not re.match(r"^(typedef|struct|union|enum)\b", disp) and \
                    re.match(r"^[A-Za-z_]\w*$", disp):
                disp = "type " + disp
            elif obj == "enumerator" and re.match(r"^[A-Za-z_]\w*(\s*=.*)?$", disp):
                disp = "enumerator " + disp
            if not name:
                return disp, [], None
            parent = self.cur_class("c")
            q = name
            if obj in ("member", "enumerator", "var") and parent and "." not in name:
                q = parent + "." + name
            if self.c_ns:
                q = self.c_ns + "." + q
            i = "c." + q
            ids = [self.ids.take(i)] if i not in self.ids.used else []
            push = name if obj in ("struct", "union", "enum") else None
            return disp, ids, push
        if dom == "cpp":
            disp = c_normalise(sig1)
            name = c_name("function" if "(" in sig1 and obj == "function" else obj, sig1)
            return disp, [self.ids.make("cpp", name)] if name else [], None
        if dom == "js":
            return sig1, [self.ids.make("js", sig1.split("(")[0])] if sig1 else [], None
        if obj in ("option", "cmdoption"):
            ids = []
            for part in split_option_sig(sig1):
                mo = _opt_desc_re.match(part)
                if not mo:
                    continue
                optname = mo.group(1)
                if optname[-1] in "[" and optname.endswith("[="):
                    optname = optname[:-2]
                prefixes = ["cmdoption"]
                if self.program:
                    prefixes.append(self.program)
                if not optname.startswith(("-", "/")):
                    prefixes.append("arg")
                ids.append(self.ids.make("-".join(prefixes), optname))
                # Sphinx keeps the old docutils-style id too (lowercase)
                old = du_make_id("-".join(prefixes) + "-" + optname)
                if old and old not in self.ids.used:
                    ids.append(self.ids.take(old))
            return sig1, ids, None
        if obj == "envvar":
            return sig1, [self.ids.make("envvar", sig1)], None
        if obj == "confval":
            return sig1, [self.ids.make("confval", sig1)], None
        if dom == "rst":
            if obj == "directive":
                nm = sig1.strip(".: ")
                return ".. %s::" % nm, [self.ids.make("directive", nm)], None
            if obj == "role":
                return ":%s:" % sig1.strip(":"), [self.ids.make("role", sig1.strip(":"))], None
            return sig1, [], None
        if dom in ("qapi", "dbus"):
            return sig1, [self.ids.make(dom + "-" + obj, sig1.split("(")[0].strip())] if sig1 else [], None
        return sig1, [], None

    # ── field lists ──
    def field_list(self, lines, i, base, ind):
        n = len(lines)
        fields = []
        j = i
        while j < n:
            l = lines[j]
            if not l.strip():
                k = j
                while k < n and not lines[k].strip():
                    k += 1
                if k < n and indent_of(lines[k]) + base == ind and _FIELD.match(lines[k].strip()):
                    j = k
                    continue
                if k < n and indent_of(lines[k]) + base > ind and fields:
                    fields[-1][1].extend(lines[j:k])
                    j = k
                    continue
                break
            li = indent_of(l) + base
            if li == ind and _FIELD.match(l.strip()):
                mf = _FIELD.match(l.strip())
                fields.append([mf.group(1), [mf.group(2) or ""]])
                j += 1
                continue
            if li > ind and fields:
                fields[-1][1].append(l)
                j += 1
                continue
            break
        if not fields:
            return None
        while j > i and not lines[j - 1].strip():
            j -= 1
        ws = " " * (ind - base)
        in_obj = bool(self.stack) and self.stack[-1]["indent"] < ind
        out = []
        if in_obj:
            out = self.docfields(fields, ws)
        if not out:
            for name, body in fields:
                out += self.field_paragraph("**%s:**" % rst_escape_text(strip_inline(name)), body, ws)
        out.append("")
        # (scanned again by the caller: inline rewrites happen then, and
        # never inside a literal block of the body)
        return out, j

    def field_body(self, body):
        """The field body's lines, dedented: first line, then the rest."""
        first = body[0]
        rest = body[1:]
        while rest and not rest[-1].strip():
            rest.pop()
        mi = min([indent_of(x) for x in rest if x.strip()] or [0])
        return first, [x[mi:] if x.strip() else "" for x in rest]

    def field_paragraph(self, label, body, ws, item=False):
        first, rest = self.field_body(body)
        out = []
        if item:
            # a list item: everything indented under the bullet
            lead = ws + "- "
            pad = ws + "  "
        else:
            lead = ws
            pad = ws
        more = [x for x in rest if x.strip()]
        k0 = 0
        while k0 < len(rest) and rest[k0].strip():
            k0 += 1
        multi = first.strip() and any(x.strip() for x in rest[k0:])
        if multi and not item:
            # several blocks: the label on its own line, the body below it
            out.append(lead + label)
            out.append("")
            out.append(pad + first.strip())
            out += [pad + x for x in rest[:k0]]
            rest = rest[k0:]
        elif first.strip():
            out.append(lead + label + " " + first.strip())
            k = 0
            while k < len(rest) and rest[k].strip():
                out.append(pad + rest[k])
                k += 1
            rest = rest[k:]
        else:
            # body starts on the next line: if it is a paragraph, join it
            k = 0
            while k < len(rest) and not rest[k].strip():
                k += 1
            if k < len(rest) and not re.match(r"^(\.\.|[-*+] |\d+\. |>>>|\| |\+-|=+\s|=+$|::$)", rest[k]) \
                    and not (k + 1 < len(rest) and rest[k + 1].strip() and indent_of(rest[k + 1]) > indent_of(rest[k])):
                out.append(lead + label + " " + rest[k].strip())
                k += 1
                while k < len(rest) and rest[k].strip():
                    out.append(pad + rest[k])
                    k += 1
                rest = rest[k:]
            else:
                out.append(lead + label)
                rest = rest[k:]
        if rest:
            out.append("")
            out += [pad + x if x.strip() else "" for x in rest]
        out.append("")
        return out

    def docfields(self, fields, ws):
        groups = []      # [(title, kind, [entries])]
        types = {}
        index = {}
        PARAM = {"param", "parameter", "arg", "argument", "key", "keyword", "kwarg", "kwparam"}
        RAISE = {"raises", "raise", "except", "exception"}
        VAR = {"var", "ivar", "cvar"}
        RET = {"returns", "return"}
        any_doc = False
        for name, body in fields:
            parts = name.split(None, 1)
            fn = parts[0].lower()
            argname = parts[1].strip() if len(parts) > 1 else ""
            if fn in ("type", "vartype"):
                types[(fn, argname)] = body
                any_doc = True
                continue
            if fn == "meta":
                any_doc = True
                continue
            if fn in PARAM:
                key, title, kind = "param", "Parameters", "list"
                if argname and " " in argname:
                    # ":param int x:" carries the type
                    t, argname = argname.rsplit(None, 1)
                    types[("type", argname)] = [t]
            elif fn in RAISE:
                key, title, kind = "raises", "Raises", "list"
            elif fn in VAR:
                key, title, kind = "var", "Variables", "list"
            elif fn in RET:
                key, title, kind = "returns", "Returns", "single"
            elif fn == "rtype":
                key, title, kind = "rtype", "Return type", "single"
            elif fn in ("retval", "retvals"):
                key, title, kind = "retval", "Return values", "list"
            elif fn in ("yields", "yield"):
                key, title, kind = "yields", "Yields", "single"
            elif fn == "ytype":
                key, title, kind = "ytype", "Yield type", "single"
            else:
                key, title, kind = "field:" + name, strip_inline(name)[:1].upper() + strip_inline(name)[1:], "single"
            if key not in index:
                index[key] = len(groups)
                groups.append([title, kind, []])
            groups[index[key]][2].append((fn, argname, body))
            any_doc = any_doc or not key.startswith("field:")
        if not any_doc:
            return []
        out = []
        for title, kind, entries in groups:
            if kind == "single" and len(entries) == 1:
                out += self.field_paragraph("**%s:**" % title, entries[0][2], ws)
                continue
            out += [ws + "**%s:**" % title, ""]
            for fn, argname, body in entries:
                label = ""
                if argname:
                    label = "**%s**" % rst_escape_text(argname)
                    t = types.get(("vartype" if fn in ("var", "ivar", "cvar") else "type", argname))
                    if t:
                        label += " (%s)" % " ".join(x.strip() for x in t if x.strip())
                    label += " –"
                out += self.field_paragraph(label, body, ws, item=True) if label else \
                    self.field_paragraph("", body, ws, item=True)
            out.append("")
        return out

    # ── footnotes ──
    def footnote_def(self, lines, i, base, mf):
        """`.. [#x] text` -> an sx-footnote directive; its body stays in
        place and is scanned like any other content."""
        line = lines[i]
        ws = " " * indent_of(line)
        label = mf.group(1)
        first = (mf.group(2) or "").strip()
        ind = indent_of(line) + base
        end = self._block_end(lines, i, base, ind)
        bi = None
        for l in lines[i + 1:end]:
            if l.strip():
                bi = indent_of(l)
                break
        pad = " " * (bi if bi is not None else len(ws) + 3)
        out = [ws + ".. sx-footnote::", ws + "   :sx: " + hexj({"label": label}), ""]
        if first:
            out.append(pad + first)
        return out, i + 1

    # ── toctree ──
    def toctree(self, lines, i, base, ws):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        od = dict(opts)
        if "hidden" in od:
            return []
        entries = [l.strip() for l in lines[cs:end] if l.strip()]
        if not entries and cont:
            entries = cont
        out = []
        cap = od.get("caption")
        if cap:
            out += [ws + "**" + rst_escape_text(cap) + "**", ""]
        here = os.path.dirname(self.files[-1])
        items = []
        for e in entries:
            if e.startswith(".."):
                continue
            mt = re.match(r"^(.*?)\s*<([^<>]+)>$", e)
            title, target = (mt.group(1), mt.group(2)) if mt and mt.group(1) else (None, e)
            if target == "self":
                continue
            if re.match(r"^[a-z]+://", target):
                items.append((title or target, target))
                continue
            if "glob" in od and any(c in target for c in "*?["):
                pat = self.resolve(target)
                found = sorted(p for p in glob.glob(pat + ".rst") + glob.glob(pat + ".txt")
                               if os.path.abspath(p) != self.path)
                for p in found:
                    items.append((doc_title(p) or os.path.basename(p)[:-4], self.rel(p)))
                continue
            p = self.resolve(target + ".rst")
            if p and not os.path.exists(p):
                for alt in (target + ".txt", target + ".md", target, target + "/index.rst"):
                    q = self.resolve(alt)
                    if q and os.path.isfile(q):
                        p = q
                        break
            if p and os.path.isfile(p):
                t = title or (doc_title(p) if p.endswith((".rst", ".txt")) else None) or \
                    os.path.basename(target)
                items.append((t, self.rel(p)))
            else:
                items.append((title or os.path.basename(target), None))
        for t, url in items:
            if url:
                out.append(ws + "- `%s <%s>`__" % (rst_escape_title(t), url))
            else:
                out.append(ws + "- " + rst_escape_text(t))
        if items:
            out.append("")
        return out

    # ── generated references ──
    def generated(self, lines, i, base, ws, lname):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        what = GENERATED[lname]
        src = arg.strip()
        bits = []
        od = dict(opts)
        for k in ("functions", "identifiers", "export", "internal", "doc", "members"):
            if k in od and od[k]:
                bits.append("%s: %s" % (k, od[k]))
        line = ws + "*Generated reference (%s):*" % what
        if src:
            line += " ``%s``" % src.replace("``", "")
        if bits:
            line += " (" + rst_escape_text("; ".join(bits)) + ")"
        line += "; it is in the built site of the versions that have one."
        return [line, ""]

    # ── include ──
    def include(self, lines, i, base, ws):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        od = dict(opts)
        target = arg.strip()
        if target.startswith("<") and target.endswith(">"):
            # docutils' standard substitution sets (isonum, isopub, ...):
            # defined from the HTML entity table on demand
            self.entity_subst = True
            return []
        path = self.resolve(target)
        if not path or not os.path.isfile(path) or len(self.files) > MAX_INCLUDE_DEPTH:
            return [ws + "*Included file not available:* ``%s``" % target.replace("``", ""), ""] \
                if not ("$BUILDDIR" in target or "$(" in target) else []
        text = read_text(path)
        if text is None:
            return []
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = select_text(text, od)
        if "literal" in od or "code" in od:
            lang = od.get("code", "")
            body = text.rstrip("\n").split("\n")
            if "tab-width" in od:
                body = [l.expandtabs(int(od["tab-width"])) for l in body]
            else:
                body = [l.expandtabs(8) for l in body]
            out = [ws + ".. code-block::" + (" " + lang if lang else ""), ""]
            out += [ws + "   " + l if l else "" for l in body]
            return out + [""]
        sub = [l.expandtabs(8) for l in text.split("\n")]
        self.files.append(path)
        try:
            saved = self.stack
            res = self.process(sub, base=len(ws) + base)
            self.stack = saved
        finally:
            self.files.pop()
        return [ws + l if l.strip() else "" for l in res] + [""]

    def literalinclude(self, lines, i, base, ws):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        od = dict(opts)
        path = self.resolve(arg.strip())
        text = read_text(path) if path and os.path.isfile(path) else None
        if text is None:
            return [ws + "*Included file not available:* ``%s``" % arg.strip().replace("``", ""), ""]
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if "pyobject" in od:
            text = pyobject(text, od["pyobject"]) or text
        text = select_text(text, od, literal=True)
        body = text.split("\n")
        if body and body[-1] == "":
            body.pop()
        if "lines" in od:
            body = pick_lines(body, od["lines"])
        if "dedent" in od:
            body = dedent_code(body, od["dedent"])
        if "tab-width" in od:
            try:
                body = [l.expandtabs(int(od["tab-width"])) for l in body]
            except ValueError:
                pass
        if "prepend" in od:
            body = [od["prepend"]] + body
        if "append" in od:
            body = body + [od["append"]]
        lang = od.get("language") or ("diff" if "diff" in od else "")
        if not lang:
            ext = os.path.splitext(path)[1].lower()
            lang = {".py": "python", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp",
                    ".sh": "sh", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
                    ".rs": "rust", ".js": "javascript", ".toml": "toml", ".ini": "ini",
                    ".s": "asm", ".S": "asm", ".ll": "llvm", ".cmake": "cmake",
                    ".xml": "xml", ".html": "html"}.get(ext, "")
        out = []
        if od.get("caption"):
            out += [ws + rst_escape_text(od["caption"]), ""]
        if od.get("name"):
            out += [ws + ANC_OPEN + self.ids.take(du_make_id(od["name"])) + ANC_CLOSE, ""]
        out += [ws + ".. code-block::" + (" " + lang if lang else ""), ""]
        # tabs stay: the listing is the file as it is
        out += [ws + "   " + l if l.strip() else "" for l in body]
        return out + [""]

    # ── audit-event (CPython) ──
    def audit_event(self, lines, i, base, ws):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        parts = (arg + " " + " ".join(cont)).split(None, 2)
        name = parts[0] if parts else ""
        argstr = parts[1] if len(parts) > 1 else ""
        args = [a.strip() for a in argstr.split(",") if a.strip() and a.strip() not in ('""', "''")]
        content = [l for l in lines[cs:end]]
        sysrst = os.path.join(self.root, "library", "sys.rst")
        link = ("`auditing event <%s#auditing>`__" % self.rel(sysrst)) if exists(sysrst) \
            else "auditing event"
        if any(l.strip() for l in content):
            return [ws + l.strip() for l in content if l.strip()] + [""]
        if not args:
            txt = "Raises an %s ``%s`` with no arguments." % (link, name)
        elif len(args) == 1:
            txt = "Raises an %s ``%s`` with argument ``%s``." % (link, name, args[0])
        else:
            txt = "Raises an %s ``%s`` with arguments %s." % (
                link, name, ", ".join("``%s``" % a for a in args))
        key = "audit_event_" + re.sub(r"\W", "_", name)
        num = 0
        while "%s_%d" % (key, num) in self.ids.used:
            num += 1
        anchor = ANC_OPEN + self.ids.take("%s_%d" % (key, num)) + ANC_CLOSE
        return [ws + anchor + txt, ""]

    # ── figures ──
    def figure(self, lines, i, base, ws, lname, m):
        arg, cont, opts, cs, end, _ = self.gather(lines, i, base)
        target = " ".join([arg] + cont).strip()
        fixed = self.image_path(target)
        name = "figure" if lname in ("figure", "kernel-figure") else "image"
        out = [ws + ".. %s:: %s" % (name, fixed)]
        for o, v in opts:
            if o in ("alt", "align", "width", "height", "scale", "target", "class", "name",
                     "figwidth", "figclass"):
                out.append(ws + "   :%s: %s" % (o, v) if v else ws + "   :%s:" % o)
        out.append("")
        if name == "figure":
            out += lines[cs:end]
            return ("emit", out, end)
        return ("emit", out, end)

    def image_path(self, target):
        if re.match(r"^[a-z]+://", target):
            return target
        p = self.resolve(target)
        if p is None:
            return target
        if target.endswith(".*"):
            stem = p[:-2]
            for ext in IMAGE_EXT:
                if os.path.exists(stem + ext):
                    p = stem + ext
                    break
            else:
                cands = sorted(glob.glob(glob.escape(stem) + ".*"))
                if cands:
                    p = cands[0]
        return self.rel(p) if (target.startswith("/") or target.endswith(".*")) else target

    # ── whole document ──
    def run(self, text):
        text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
        text = text.replace("\v", " ").replace("\f", " ")
        self.prescan(text, self.path)
        lb, tm = scan_labels(text)
        self.own_labels = set(lb)
        self.own_terms = set(tm)
        self.prescan(self.conf["prolog"] + "\n" + self.conf["epilog"], self.path)
        # (no rstrip: trailing spaces inside a literal block are code)
        lines = [l.expandtabs(8) for l in text.split("\n")]
        self.strip_file_fields(lines)
        if self.conf["prolog"]:
            lines = [l.expandtabs(8) for l in self.conf["prolog"].split("\n")] + [""] + lines
        epilog = [l.expandtabs(8) for l in self.conf["epilog"].split("\n")] if self.conf["epilog"] else []
        out = self.process(lines + [""] + epilog)
        out = self.add_substitutions(out)
        return "\n".join(out).rstrip("\n") + "\n"

    def add_substitutions(self, out):
        """Definitions for the substitutions the page uses but nothing
        defines: Sphinx's |version|, |release|, |today|, docutils' standard
        entity sets, and (last resort) the name itself, so that pandoc never
        prints "|name|"."""
        extra = []
        defined = set(self.subst)
        for u in sorted(self.used_subst):
            if u in defined:
                continue
            val = None
            if u in ("version", "release") and self.conf.get(u):
                val = self.conf[u]
            elif u == "today":
                val = ""
            elif u in html.entities.html5 or (u + ";") in html.entities.html5:
                ch = html.entities.html5.get(u + ";") or html.entities.html5.get(u)
                extra.append(".. |%s| unicode:: %s" % (u, " ".join("U+%04X" % ord(c) for c in ch)))
                continue
            if val is None:
                val = u
            extra.append(".. |%s| replace:: %s" % (u, rst_escape_text(val) if val else "\\ "))
        if extra:
            out = out + [""] + extra + [""]
        return out


# ── text helpers used by the directives ──────────────────────────────────


def rst_escape_text(s):
    return re.sub(r"([\\`*_|<>\[\]])", r"\\\1", s)


def rst_escape_title(s):
    return re.sub(r"([\\`<>])", r"\\\1", s)


TOUCHED = set()   # every file the pass read (fixture building)


def exists(path):
    """os.path.exists that records what was looked at (fixture building)."""
    if os.path.exists(path):
        TOUCHED.add(os.path.abspath(path))
        return True
    return False


def read_text(path):
    TOUCHED.add(os.path.abspath(path))
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def dedent_block(block, ind):
    """Lines of a directive's content, moved to the directive's own indent."""
    block = list(block)
    while block and not block[-1].strip():
        block.pop()
    mi = min([indent_of(l) for l in block if l.strip()] or [ind])
    shift = mi - ind
    out = []
    for l in block:
        out.append(l[shift:] if l.strip() and shift > 0 else (l if l.strip() else ""))
    return out + ([""] if out else [])


def reindent_quote(body, ws, extra):
    out = []
    for x in extra:
        out.append(ws + "   " + x)
    if extra:
        out.append("")
    for l in body:
        out.append(ws + "   " + l[len(ws):] if l.strip() else "")
    return out


def dedent_code(body, dd):
    try:
        n = int(dd) if str(dd).strip() else None
    except ValueError:
        n = None
    if n is None:
        mi = min([indent_of(l) for l in body if l.strip()] or [0])
        n = mi
    return [l[n:] if l[:n].strip() == "" else l.lstrip() for l in body]


def pick_lines(body, spec):
    keep = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a = int(a) if a.strip() else 1
            b = int(b) if b.strip() else len(body)
            keep.extend(range(a, b + 1))
        else:
            keep.append(int(part))
    return [body[k - 1] for k in keep if 0 < k <= len(body)]


def select_text(text, od, literal=False):
    if "start-line" in od or "end-line" in od:
        ls = text.split("\n")
        a = int(od.get("start-line") or 0)
        b = int(od["end-line"]) if od.get("end-line") else len(ls)
        text = "\n".join(ls[a:b])
    for key in ("start-after", "start-at"):
        if od.get(key):
            k = text.find(od[key])
            if k >= 0:
                if key == "start-after":
                    k += len(od[key])
                    nl = text.find("\n", k)
                    text = text[nl + 1:] if (literal and nl >= 0) else text[k:]
                else:
                    ls = text.rfind("\n", 0, k)
                    text = text[ls + 1:]
    for key in ("end-before", "end-at"):
        if od.get(key):
            k = text.find(od[key])
            if k >= 0:
                if key == "end-before":
                    text = text[:k]
                    if literal:
                        ls = text.rfind("\n")
                        text = text[:ls + 1] if ls >= 0 else ""
                else:
                    nl = text.find("\n", k)
                    text = text[:nl + 1] if nl >= 0 else text
    return text


def pyobject(text, name):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    parts = name.split(".")
    nodes = tree.body
    found = None
    for p in parts:
        found = None
        for nd in nodes:
            if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and nd.name == p:
                found = nd
                break
            if isinstance(nd, ast.Assign) and any(isinstance(t, ast.Name) and t.id == p for t in nd.targets):
                found = nd
                break
        if found is None:
            return None
        nodes = getattr(found, "body", [])
    ls = text.split("\n")
    start = found.lineno - 1
    if getattr(found, "decorator_list", None):
        start = min(d.lineno for d in found.decorator_list) - 1
    return "\n".join(ls[start:found.end_lineno]) + "\n"


def eval_only(expr):
    """Sphinx `only` expressions over the html builder's tags."""
    toks = re.findall(r"\(|\)|[A-Za-z_][\w-]*", expr)
    tags = {"html", "builder_html", "format_html", "dirhtml", "singlehtml"}
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def take():
        t = peek()
        pos[0] += 1
        return t

    def atom():
        t = take()
        if t == "not":
            return not atom()
        if t == "(":
            v = orx()
            if peek() == ")":
                take()
            return v
        return t in tags

    def andx():
        v = atom()
        while peek() == "and":
            take()
            v = atom() and v
        return v

    def orx():
        v = andx()
        while peek() == "or":
            take()
            v = andx() or v
        return v

    try:
        return bool(orx())
    except Exception:
        return True


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "stdin.rst"
    text = sys.stdin.buffer.read()
    try:
        text = text.decode("utf-8")
    except UnicodeDecodeError:
        text = text.decode("latin-1")
    p = Pass(path)
    sys.stdout.write(p.run(text))
    # the filter needs a few project settings
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as fh:
            json.dump({"highlight": p.conf["highlight"], "project": p.conf["project"],
                       "default_role": p.conf["default_role"],
                       "add_function_parentheses": p.conf["add_function_parentheses"],
                       "manpages_url": p.conf["manpages_url"]}, fh)


if __name__ == "__main__":
    main()
