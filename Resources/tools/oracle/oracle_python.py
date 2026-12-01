"""Python oracle: every stdlib module's __all__ plus every documented member
(the Doc/ tree's py: and c: object directives), from the CPython tree at the
tag each :Docs python version shows (the version printed on the built site's
index page: 3.15.2 by default; VARIANTS: 3.11.18 ... 3.14.10).

documented  = the name has an object directive in Doc/ at that tag (need=def,
              api: the :DocsSymbol row must be first), or is in a module's
              __all__ and the module's doc page names it (need=mention)
source-only = in __all__ but never mentioned by Doc/ (where = the Lib/ file)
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
        for n in module_all(path) or []:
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
