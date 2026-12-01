"""Python oracle: every stdlib module's __all__ plus every documented member
(the Doc/ tree's py: and c: object directives), from the CPython tree at the
tag each :Docs python version shows (the version printed on the built site's
index page: 3.15.2 by default; VARIANTS: 3.11.18 ... 3.14.10).

Two sides, both at the CPython tag:
  doc side     every py:/c: object directive of Doc/**/*.rst
  source side  every public stdlib module's public names from Lib/**/*.py
               (ast: __all__, else the public top-level defs/classes; plus the
               public methods/properties of each public class), and every
               name the C modules expose: the PyMethodDef / PyMemberDef /
               PyGetSetDef tables of Modules/**/*.c, Objects/*.c, Python/*.c
               (Argument Clinic METHODDEF/GETSETDEF macros expanded), tied to
               their module (PyModuleDef) or type (PyType_Spec .name /
               PyTypeObject tp_name); a private C module's names take the
               public module that imports them (_io.FileIO -> io.FileIO,
               posix.getcwd -> os.getcwd), builtins and the core types are
               unqualified (len, list.append). Not taken: dunder methods,
               encodings.<codec> implementation modules without a doc page,
               test/idlelib/private modules.
A source name with a directive (also through a re-exporting package:
asyncio.tasks.gather = asyncio.gather) is that directive's row.

documented  = the name has an object directive in Doc/ at that tag (need=def,
              api: the :DocsSymbol row must be first), or is a source name the
              module's doc page names (need=mention)
source-only = a public source name Doc/ never names (where = the source file)
"""
import ast
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

CPY = "https://github.com/python/cpython"
PY_DIRECTIVES = ("module", "function", "class", "method", "classmethod", "staticmethod",
                 "attribute", "data", "exception", "decorator", "decoratormethod", "property",
                 "coroutinefunction", "coroutinemethod", "abstractmethod", "awaitablefunction",
                 "awaitablemethod", "type")
C_DIRECTIVES = ("function", "macro", "type", "struct", "member", "var", "data", "union", "enum",
                "enumerator")
SKIP_TOP = {"test", "idlelib", "lib2to3", "tkinter.test", "site-packages", "turtledemo", "__phello__",
            "ensurepip._bundled", "venv.scripts", "pydoc_data"}
DIR_RX = re.compile(r"^(\s*)\.\.\s+(?:(py|c):)?(\w+)::\s*(.*)$")


def site_version(site):
    try:
        with open(os.path.join(site, "index.md"), encoding="utf-8") as fh:
            m = re.search(r"Python (3\.\d+\.\d+\w*)", fh.read(4000))
            return m.group(1) if m else None
    except OSError:
        return None


def sites():
    """[(dir version, full version, site)] newest first."""
    out = []
    for site in glob.glob(os.path.join(R.DATA, "python", "*", "site")):
        full = site_version(site)
        if full:
            out.append((os.path.basename(os.path.dirname(site)), full, site))
    return sorted(out, key=lambda t: [int(x) for x in re.findall(r"\d+", t[1])[:3]], reverse=True)


def _site_for(tree):
    for d, full, site in _S:
        if tree.rstrip("/").endswith("v" + full):
            return site
    return None


def _tree_for(full):
    return R.tree_at("cpython", CPY, "v" + full, ["/Lib/", "/Doc/", "/Include/"])


PROJECT = "python"
_S = sites()
SCOPE = "python/%s/site" % _S[0][0] if _S else "python"


def version():
    return _S[0][1] if _S else "?"


def tree():
    return _tree_for(_S[0][1])


def extract(tree):
    rows = []
    lib = os.path.join(tree, "Lib")
    doc = doc_objects(os.path.join(tree, "Doc"))
    objs = doc["objects"]
    names = {q for q, _k in objs}
    for path in sorted(glob.glob(os.path.join(lib, "**", "*.py"), recursive=True)):
        rel = os.path.relpath(path, lib)
        mod = rel[:-3].replace(os.sep, ".")
        if mod.endswith(".__init__"):
            mod = mod[: -len(".__init__")]
        parts = mod.split(".")
        if any(p.startswith("_") and p not in ("__future__", "__main__") for p in parts):
            continue
        if any(mod == s or mod.startswith(s + ".") for s in SKIP_TOP) or \
                any(p in ("test", "tests") for p in parts):
            continue
        if mod.endswith(".__main__") or mod == "__main__":
            continue
        if mod.startswith("encodings.") and mod not in doc["modules"]:
            continue   # one codec's implementation (encodings.cp1252.Codec ...); codecs.lookup is the API
        alln = module_all(path)
        for n in alln or []:
            q = mod + "." + n
            if q in names:
                continue   # its directive row stands for it
            r = {"name": q, "kind": "py:__all__", "where": "Lib/%s" % rel}
            page = doc["modules"].get(mod)
            if page and re.search(r"(?<![\w.])" + re.escape(n) + r"(?!\w)", doc["text"].get(page, "")):
                r.update(cls="documented", need="mention", rst=page,
                         evidence="Doc/%s mentions it (no directive)" % page)
            else:
                r.update(cls="source-only", note="in __all__, no directive%s" % ("" if page else "; module has no doc page"))
            rows.append(r)
        for q, kind, ln, short, owner in lib_defs(path, mod, alln):
            rows.append(_src_row(q, kind, "Lib/%s:%d" % (rel, ln), mod, short, owner, names, doc))
    for q, kind, where, mod, short, owner in c_names(tree, lib):
        rows.append(_src_row(q, kind, where, mod, short, owner, names, doc))
    rows = [r for r in rows if r is not None]
    # The built site's inventory spells a few names differently from this
    # parse (Sphinx's own qualification rules); a directive whose name is not
    # in it takes the inventory's spelling when the same page has exactly one
    # inventory name ending in the same last component. Otherwise the name
    # stays as written (and a missing :DocsSymbol row is a real defect).
    inv = {}
    site = _site_for(tree)
    if site and os.path.isfile(os.path.join(site, "symbols.tsv")):
        for ln in open(os.path.join(site, "symbols.tsv"), encoding="utf-8", errors="replace"):
            f = ln.rstrip("\n").split("\t")
            if len(f) >= 3:
                inv.setdefault(f[2], {}).setdefault(re.split(r"[.]", f[0])[-1], set()).add(f[0])
    allinv = {n for p in inv.values() for ns in p.values() for n in ns}
    for (qual, kind), (rst, line) in objs.items():
        if allinv and qual not in allinv:
            cands = inv.get(rst[:-4] + ".md", {}).get(qual.split(".")[-1], set())
            if len(cands) == 1:
                qual = next(iter(cands))
        rows.append({"name": qual, "kind": kind, "where": "Doc/%s:%d" % (rst, line), "rst": rst,
                     "cls": "documented", "need": "def", "api": True,
                     "evidence": "Doc/%s:%d directive" % (rst, line)})
    return rows


def classify(rows, docs):
    return rows


# ── source side ─────────────────────────────────────────────────────────────

def _known(q, names):
    """q (or the same name through a re-exporting parent package) has a
    directive row: asyncio.tasks.gather -> asyncio.gather."""
    if q in names:
        return True
    parts = q.split(".")
    # the data model spells a builtin type's attributes on "<type>object"
    # (code.co_consts is codeobject.co_consts)
    if len(parts) == 2 and parts[0] + "object." + parts[1] in names:
        return True
    for cut in range(1, len(parts) - 1):
        # drop one or more module components in the middle
        for i in range(1, len(parts) - cut):
            if ".".join(parts[:i] + parts[i + cut:]) in names:
                return True
    return False


def _src_row(q, kind, where, mod, short, owner, names, doc):
    """A source name -> None (its directive row stands for it) or a row."""
    if _known(q, names):
        return None
    r = {"name": q, "kind": kind, "where": where}
    if mod in ("builtins", ""):
        # the built-in functions / types / exceptions / constants pages
        # (Doc/library/ up to 3.14, Doc/builtins/ in 3.15), the data model
        # (code, frame, generator attributes) and types
        pages = [p for p in doc["text"] if os.path.basename(p) in ("functions.rst", "stdtypes.rst", "exceptions.rst",
                                                                   "constants.rst", "datamodel.rst", "types.rst")]
    else:
        page = doc["modules"].get(mod)
        if not page:
            # a submodule of a documented package (asyncio.tasks -> asyncio)
            m = mod
            while "." in m and not page:
                m = m.rsplit(".", 1)[0]
                page = doc["modules"].get(m)
        pages = [page] if page else []
    txt = "\n".join(doc["text"].get(p, "") for p in pages)
    tok = lambda w: re.search(r"(?<![\w])" + re.escape(w) + r"(?!\w)", txt)  # noqa: E731
    # a member counts as named when the page writes Class.member (the
    # spelling a reader searches); a top-level name, its bare name
    named = tok(owner + "." + short) if owner else tok(short)
    if pages and named:
        r.update(cls="documented", need="mention", rst=pages[0],
                 evidence="Doc/%s mentions it (no directive)" % pages[0])
    else:
        r.update(cls="source-only", note="public in source, no directive%s" % (
            "" if not pages else ("; the page names only the bare word %r" % short) if tok(short) else "")
            if pages else "public in source, no directive; module has no doc page")
    return r


def _pub(n):
    return bool(n) and not n.startswith("_")


def lib_defs(path, mod, alln):
    """-> [(qualname, kind, line, short, owner class)] the module's public
    top-level functions/classes (when it has no __all__) and the public
    methods/properties of its public classes."""
    try:
        t = ast.parse(open(path, encoding="utf-8", errors="replace").read())
    except (SyntaxError, ValueError, OSError):
        return []
    out = []

    def top(body):
        for node in body:
            if isinstance(node, (ast.If, ast.Try)):
                yield from top(node.body)
                yield from top(getattr(node, "orelse", []))
                for h in getattr(node, "handlers", []):
                    yield from top(h.body)
                yield from top(getattr(node, "finalbody", []))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                yield node
    public = set(alln) if alln is not None else None
    seen = set()
    for node in top(t.body):
        if not _pub(node.name) or node.name in seen:
            continue
        if public is not None and node.name not in public:
            continue
        seen.add(node.name)
        if public is None:
            out.append((mod + "." + node.name, "py:src-class" if isinstance(node, ast.ClassDef) else "py:src-function",
                        node.lineno, node.name, None))
        if isinstance(node, ast.ClassDef):
            mseen = set()
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and _pub(m.name) and m.name not in mseen:
                    mseen.add(m.name)
                    out.append(("%s.%s.%s" % (mod, node.name, m.name), "py:src-method", m.lineno, m.name, node.name))
    return out


_TABLE_RX = re.compile(r"\b(?:static\s+)?(?:const\s+)?(?:struct\s+)?Py(MethodDef|MemberDef|GetSetDef)\s+(\w+)\s*\[\s*\w*\s*\]\s*=\s*\{(.*?)\n\s*\}\s*;",
                       re.S)
_MACRO_RX = re.compile(r'#\s*define\s+(\w+_(?:METHODDEF|GETSETDEF|MEMBERDEF))\s*\\\s*\{\s*"(\w+)"')


def _strip_c_comments(t):
    return re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), t, flags=re.S)


def c_names(tree, lib):
    """-> [(qualname, kind, where, public module, short, owner class)] for
    every entry of the C method/member/getset tables of Modules/, Objects/,
    Python/ tied to a public module or type."""
    files = []
    for sub in ("Modules", "Objects", "Python"):
        files += glob.glob(os.path.join(tree, sub, "**", "*.c"), recursive=True)
    files = [f for f in sorted(files) if not re.search(r"/(_test\w*|_xxtest\w*|xx\w*|_testcapi|_testinternalcapi|"
                                                         r"_testlimitedcapi|clinic|PC)(/|\.c$)", f)]
    # Argument Clinic macros, from every clinic/*.c.h
    macros = {}
    for h in glob.glob(os.path.join(tree, "**", "clinic", "*.h"), recursive=True):
        for m in _MACRO_RX.finditer(open(h, encoding="utf-8", errors="replace").read()):
            macros[m.group(1)] = m.group(2)
    reexp = _lib_reexports(lib)
    out = []
    for f in files:
        rel = os.path.relpath(f, tree)
        t = _strip_c_comments(open(f, encoding="utf-8", errors="replace").read())
        # MODULE_NAME ".Cursor" -> "sqlite3.Cursor" (string macros of the file and its directory's headers)
        defs = {}
        for src in sorted(glob.glob(os.path.join(os.path.dirname(f), "*.h"))) + [f]:
            for dm in re.finditer(r'#\s*define\s+(\w+)\s+"([\w.]*)"', open(src, encoding="utf-8", errors="replace").read()):
                defs[dm.group(1)] = dm.group(2)
        t = re.sub(r'\b([A-Z_]\w*)\s+"(\.[\w.]+)"', lambda dm: '"%s%s"' % (defs[dm.group(1)], dm.group(2))
                   if dm.group(1) in defs else dm.group(0), t)
        mods = _module_defs(t)
        types = _type_defs(t)
        for m in _TABLE_RX.finditer(t):
            what, tab, body = m.group(1), m.group(2), m.group(3)
            line = t.count("\n", 0, m.start()) + 1
            ents = []
            for e in re.finditer(r'\{\s*"(\w+)"|\b(\w+_(?:METHODDEF|GETSETDEF|MEMBERDEF))\b', body):
                n = e.group(1) or macros.get(e.group(2))
                if n:
                    ents.append(n)
            owner_mod = next((mn for mn, tabs in mods if tab in tabs), None)
            owner_type = next((tn for tn, tabs in types if tab in tabs), None)
            if owner_mod is not None and what == "MethodDef":
                cmod, cls = owner_mod, None
            elif owner_type:
                cmod, cls = (owner_type.rsplit(".", 1) if "." in owner_type else ("builtins", owner_type))
            else:
                continue
            if not cmod:
                continue   # a type name the source spells through a macro this parse cannot expand
            pub = _public_module(cmod, reexp, cls)
            if pub is None:
                continue
            pmod, pcls = pub
            if cls and not _pub(pcls):
                continue
            kind = "py:c-function" if not cls else ("py:c-method" if what == "MethodDef" else "py:c-attribute")
            for n in ents:
                if not _pub(n):
                    continue
                if cls is None and pmod != cmod and n not in reexp.get(cmod, {}).get("names", {}) \
                        and not reexp.get(cmod, {}).get("star"):
                    continue   # a private module's function its public module does not take
                if cls is None:
                    pm = reexp.get(cmod, {}).get("names", {}).get(n, pmod) if pmod != cmod else pmod
                    q = n if pm == "builtins" else pm + "." + n
                    out.append((q, kind, "%s:%d (%s)" % (rel, line, tab), pm, n, None))
                else:
                    base = pcls if pmod == "builtins" else pmod + "." + pcls
                    out.append((base + "." + n, kind, "%s:%d (%s)" % (rel, line, tab), pmod, n, pcls))
    return out


def _module_defs(t):
    """[(module name, text of its PyModuleDef)]"""
    out = []
    for m in re.finditer(r"(?:struct\s+)?PyModuleDef\s+\w+\s*=\s*\{(.*?)\}\s*;", t, re.S):
        b = m.group(1)
        nm = re.search(r'\.m_name\s*=\s*"([\w.]+)"', b) or re.search(r'"([\w.]+)"', b)
        if nm:
            out.append((nm.group(1), set(re.findall(r"\w+", b))))
    return out


def _type_defs(t):
    """[(tp_name, identifiers its PyType_Spec slots / PyTypeObject name)]"""
    out = []
    slots = {}
    for m in re.finditer(r"PyType_Slot\s+(\w+)\s*\[\s*\]\s*=\s*\{(.*?)\}\s*;", t, re.S):
        slots[m.group(1)] = set(re.findall(r"\w+", m.group(2)))
    for m in re.finditer(r"PyType_Spec\s+\w+\s*=\s*\{(.*?)\}\s*;", t, re.S):
        b = m.group(1)
        nm = re.search(r'\.name\s*=\s*"([\w.]+)"', b) or re.search(r'"([\w.]+)"', b)
        sl = re.search(r"\.slots\s*=\s*(\w+)", b)
        if nm:
            ids = set(re.findall(r"\w+", b))
            if sl:
                ids |= slots.get(sl.group(1), set())
            out.append((nm.group(1), ids))
    for m in re.finditer(r"PyTypeObject\s+\w+\s*=\s*\{(.*?)\n\}\s*;", t, re.S):
        b = m.group(1)
        nm = re.search(r'\.tp_name\s*=\s*"([\w.]+)"', b) or re.search(r'"([\w.]+)"', b)
        if nm:
            out.append((nm.group(1), set(re.findall(r"\w+", b))))
    return out


def _lib_reexports(lib):
    """{C module: {"names": {name: public module}, "star": public module}}
    from the Lib/ modules' `from _x import ...` (posix -> os too)."""
    out = {}
    for path in glob.glob(os.path.join(lib, "**", "*.py"), recursive=True):
        rel = os.path.relpath(path, lib)
        mod = rel[:-3].replace(os.sep, ".")
        if mod.endswith(".__init__"):
            mod = mod[: -len(".__init__")]
        if any(p.startswith("_") for p in mod.split(".")) or any(p in ("test", "tests", "idlelib") for p in mod.split(".")):
            continue
        try:
            t = ast.parse(open(path, encoding="utf-8", errors="replace").read())
        except (SyntaxError, ValueError, OSError):
            continue
        for node in ast.walk(t):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 and \
                    "." not in node.module and (node.module.startswith("_") or node.module in ("posix", "nt")):
                e = out.setdefault(node.module, {"names": {}, "star": None})
                for a in node.names:
                    if a.name == "*":
                        e["star"] = e["star"] or mod
                    elif _pub(a.asname or a.name):
                        e["names"].setdefault(a.name, mod)
    return out


def _public_module(cmod, reexp, cls):
    """C module (+ class) -> (public module, public class name) or None."""
    top = cmod.split(".")[0]
    if not top.startswith("_") and top not in ("posix", "nt"):
        return cmod, cls
    e = reexp.get(cmod) or reexp.get(top)
    if not e:
        return None
    if cls:
        pm = e["names"].get(cls) or e["star"]
        return (pm, cls) if pm else None
    return (e["star"] or (next(iter(e["names"].values())) if e["names"] else None), None) \
        if (e["star"] or e["names"]) else None


def expected_page(row):
    rst = row.get("rst")
    if not rst:
        return None
    return "/" + re.escape(rst[:-4]) + r"\.md(\t|$)"


def VARIANTS():
    out = []
    for d, full, _site in _S[1:]:
        out.append(R.variant("python-%s" % d, "python/%s/site" % d, full,
                             (lambda full=full: _tree_for(full)), extract, classify, expected_page,
                             doc="Python %s" % full))
    return out


def module_all(path):
    try:
        src = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    if "__all__" not in src:
        return None
    try:
        tree = ast.parse(src)
    except SyntaxError:
        tree = None
    names = []
    if tree is not None:
        for node in tree.body:
            tgt = val = None
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                tgt, val = node.targets[0], node.value
            elif isinstance(node, ast.AugAssign):
                tgt, val = node.target, node.value
            elif isinstance(node, ast.AnnAssign):
                tgt, val = node.target, node.value
            if isinstance(tgt, ast.Name) and tgt.id == "__all__" and val is not None:
                names += _strs(val)
            # __all__.extend([...]) / __all__.append("x") / __all__ += mod.__all__ skipped
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                f = node.value.func
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and \
                        f.value.id == "__all__" and f.attr in ("extend", "append"):
                    for a in node.value.args:
                        names += _strs(a)
        return list(dict.fromkeys(names))
    m = re.search(r"^__all__\s*=\s*[\[(](.*?)[\])]", src, re.S | re.M)
    return re.findall(r"['\"](\w+)['\"]", m.group(1)) if m else None


def _strs(node):
    out = []
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for e in node.elts:
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                out.append(e.value)
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        out.append(node.value)
    elif isinstance(node, ast.BinOp):
        out += _strs(node.left) + _strs(node.right)
    return out


def doc_objects(doc):
    """Doc/**/*.rst -> {objects: {(qualname, kind): (rst, line)},
    modules: {module: rst}, where: {qualname: rst}, text: {rst: text}}"""
    objects, modules, where, text = {}, {}, {}, {}
    for path in sorted(glob.glob(os.path.join(doc, "**", "*.rst"), recursive=True)):
        rel = os.path.relpath(path, doc)
        if rel.startswith(("includes" + os.sep, "tools" + os.sep)):
            continue
        try:
            lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        except OSError:
            continue
        text[rel] = "\n".join(lines)
        cur_mod = None
        stack = []  # (indent, classname)
        cstack = []  # (indent, c struct)
        prev_dir = None
        for i, line in enumerate(lines, 1):
            m = DIR_RX.match(line)
            if not m:
                continue
            indent = len(m.group(1))
            dom, d, arg = m.group(2) or "py", m.group(3), m.group(4).strip()
            if d == "currentmodule" or (d == "module" and dom == "py"):
                name = arg.split()[0] if arg else ""
                if d == "module" and name:
                    modules.setdefault(name, rel)
                    objects.setdefault((name, "py:module"), (rel, i))
                    where.setdefault(name, rel)
                cur_mod = None if name in ("None", "") else name
                stack = []
                continue
            while stack and stack[-1][0] >= indent:
                stack.pop()
            if dom == "c" and d in C_DIRECTIVES:
                nm = c_name(arg, d)
                while cstack and cstack[-1][0] >= indent:
                    cstack.pop()
                if nm and d == "member" and cstack:
                    nm = cstack[-1][1] + "." + nm
                if nm and d in ("struct", "type", "union"):
                    cstack.append((indent, nm))
                if nm:
                    objects.setdefault((nm, "c:" + d), (rel, i))
                    where.setdefault(nm, rel)
                continue
            if m.group(2) is None and d not in PY_DIRECTIVES:
                continue
            if d not in PY_DIRECTIVES or d in ("module", "type"):
                continue
            nm = re.match(r"([\w.]+)", arg)
            if not nm or re.match(r"[\w.]+\s*[*<]", arg) or nm.group(1).endswith("."):
                continue   # a placeholder: "SIG*", "<protocol>_open", "SO_*"
            nm = nm.group(1)
            cls_short = stack[-1][1][len(cur_mod) + 1:] if (stack and cur_mod and
                                                             stack[-1][1].startswith(cur_mod + ".")) else None
            if stack and cls_short and nm.startswith(cls_short + "."):
                qual = cur_mod + "." + nm      # "FTP.set_debuglevel" inside class FTP
            elif stack and not nm.startswith(stack[-1][1] + ".") and not (cur_mod and nm.startswith(cur_mod + ".")):
                qual = stack[-1][1] + "." + nm
            elif cur_mod and not ("." in cur_mod and nm.startswith(cur_mod + ".")):
                qual = cur_mod + "." + nm      # Sphinx prepends the module even to "datetime.today"
            else:
                qual = nm
            kind = "py:" + {"classmethod": "method", "staticmethod": "method", "coroutinemethod": "method",
                            "abstractmethod": "method", "awaitablemethod": "method", "decoratormethod": "method",
                            "coroutinefunction": "function", "awaitablefunction": "function",
                            "decorator": "function", "property": "attribute"}.get(d, d)
            objects.setdefault((qual, kind), (rel, i))
            where.setdefault(qual, rel)
            if d in ("class", "exception"):
                stack.append((indent, qual))
            prev_dir = (indent, d)
    return {"objects": objects, "modules": modules, "where": where, "text": text}


def c_name(arg, d="function"):
    a = re.sub(r"\[.*?\]", "", arg).strip()
    if not a:
        return None
    if d == "macro":
        m = re.match(r"([A-Za-z_]\w*)", a)
        return m.group(1) if m else None
    m = re.search(r"\(\s*\*\s*([A-Za-z_]\w*)\s*\)\s*\(", a)   # (*Name)(args): a function pointer
    if m and d != "function" and a.find(m.group(0)) <= a.find("("):
        return m.group(1)
    m = re.match(r"^(.*?)([A-Za-z_]\w*)\s*\(", a)
    if m:
        return m.group(2)
    ids = re.findall(r"[A-Za-z_][\w.]*", a)
    return ids[-1] if ids else None


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["python"] + sys.argv[1:]))
