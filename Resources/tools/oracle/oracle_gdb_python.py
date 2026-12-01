"""GDB Python API oracle (the gdb-python-<ver> sets: the "Extending GDB using
Python" chapter; 18.1 by default, VARIANTS 17.1), from binutils-gdb at
gdb-<ver>-release:
  C API    every entry of the PyMethodDef / PyGetSetDef tables of
           gdb/python/py-*.c and python.c, named as the manual names them:
           gdb.<function> for the gdb module, <Type>.<member> for a type
           whose tp_name is gdb[.<module>].<Type> (Frame.name, Value.address,
           DisassembleInfo.read_memory); a defined name is also checked in
           :DocsSymbol under its Python name ("sym": gdb.Frame.name,
           gdb.disassembler.DisassembleInfo.read_memory)
  Python   every public class / function of gdb/python/lib/gdb/*.py and its
           sub-packages (gdb.printing.RegexpCollectionPrettyPrinter, ...;
           the DAP server is internal and left out)
documented = gdb/doc/python.texi at that tag defines it (@defun/@defvar/
@deffn: need=def) or names it (need=mention); source-only = neither.
"""
import ast
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "gdb-python"
SCOPE = "gdb-python-18.1"
URL = "https://sourceware.org/git/binutils-gdb.git"


def _versions():
    vs = [d.split("-", 2)[2] for d in os.listdir(R.FROZEN) if d.startswith("gdb-python-")
          and os.path.isfile(os.path.join(R.FROZEN, d, "index.tsv"))]
    return sorted(vs, key=lambda v: [int(x) for x in v.split(".")], reverse=True)


def _tree(v):
    tag = "gdb-%s-release" % v
    d = os.path.join(R.FETCH, "gdb-" + tag)
    if os.path.isdir(os.path.join(d, "gdb", "python")) and os.path.isfile(os.path.join(d, "gdb", "doc", "python.texi")):
        return d
    return R.tree_at("gdb", URL, tag, ["/gdb/python/", "/gdb/doc/"])


def version():
    return "gdb " + (_versions() or ["18.1"])[0]


def tree():
    return _tree((_versions() or ["18.1"])[0])


def extract(tree):
    texi = open(os.path.join(tree, "gdb", "doc", "python.texi"), encoding="utf-8", errors="replace").read()
    defs = set(re.findall(r"^@def(?:un|var|fn|vr|tp|op)x?\s+(?:\{[^}]*\}\s+)?([\w.]+)", texi, re.M))
    rows, seen = [], set()

    def add(name, kind, where, sym=None):
        if name in seen:
            return
        seen.add(name)
        short = name
        d = name in defs
        m = d or re.search(r"(?<![\w.])%s(?![\w])" % re.escape(short), texi) is not None
        row = {"name": name, "kind": kind, "where": where, "cls": "documented" if m else "source-only",
               "need": "def" if d else "mention", "member": True,
               "evidence": "python.texi @def" if d else ("python.texi mentions it" if m else "")}
        if d:
            # a definition is a :DocsSymbol row under its Python name
            # (gdb.Block.end for the manual's Block.end): exact-first there too
            row["api"] = True
            row["sym"] = sym or name
        rows.append(row)

    for f in sorted(glob.glob(os.path.join(tree, "gdb", "python", "*.c"))):
        rel = os.path.relpath(f, tree)
        t = open(f, encoding="utf-8", errors="replace").read()
        # table name -> type names that use it
        owner = {}
        for tm in re.finditer(r"PyTypeObject\s+\w+\s*=\s*\{(.*?)\};", t, re.S):
            body = tm.group(1)
            tp = re.search(r'"(gdb(?:\.\w+)+)"', body)
            if not tp:
                continue
            # (the full tp_name: gdb.disassembler.DisassembleInfo, not
            # "disassembler")
            for ref in re.findall(r"\b(\w+_(?:methods|getset|object_methods|object_getset))\b", body):
                owner.setdefault(ref, tp.group(1))
        for tm in re.finditer(r"(?:static\s+)?(?:const\s+)?(PyMethodDef|PyGetSetDef)\s+(\w+)\s*\[\s*\]\s*=\s*\{(.*?)\n\};", t, re.S):
            kind, tab, body = tm.group(1), tm.group(2), tm.group(3)
            full = "gdb" if tab in ("python_GdbMethods", "GdbMethods") or (f.endswith("python.c") and kind == "PyMethodDef") \
                else owner.get(tab)
            if not full:
                continue
            # the manual's name: gdb.<function>, <Type>.<member>
            prefix = full if full == "gdb" else full.rsplit(".", 1)[1]
            for nm in re.findall(r'\{\s*"(\w+)"', body):
                if nm.startswith("_"):
                    continue
                add("%s.%s" % (prefix, nm), "c:" + ("method" if kind == "PyMethodDef" else "attribute"), rel,
                    sym="%s.%s" % (full, nm))
    lib = os.path.join(tree, "gdb", "python", "lib", "gdb")
    for f in sorted(glob.glob(os.path.join(lib, "**", "*.py"), recursive=True)):
        rel = os.path.relpath(f, lib)
        if rel.startswith("dap" + os.sep):
            continue
        mod = "gdb" + ("" if rel == "__init__.py" else "." + rel[:-3].replace(os.sep, ".").replace(".__init__", ""))
        try:
            m = ast.parse(open(f, encoding="utf-8", errors="replace").read())
        except SyntaxError:
            continue
        for n in m.body:
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith("_"):
                add("%s.%s" % (mod, n.name), "py:" + ("class" if isinstance(n, ast.ClassDef) else "function"),
                    "gdb/python/lib/gdb/" + rel)
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


def VARIANTS():
    return [R.variant("gdb-python-" + v, "gdb-python-" + v, "gdb " + v, (lambda v=v: _tree(v)), extract, classify,
                      expected_page) for v in _versions()[1:]]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["gdb_python"] + sys.argv[1:]))
