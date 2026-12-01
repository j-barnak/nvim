"""QEMU QMP library oracle (python-qemu-qmp at its default branch, which
qemu.readthedocs.io/projects/python-qemu-qmp "latest" documents): from the
package source
  class    every name of qemu.qmp.__all__, at the module that defines it
           (qemu.qmp.qmp_client.QMPClient: the autodoc name)
  member   every public method / property / attribute assignment in the
           body of those classes (Class.member)
  option   every qmp-shell / qmp-shell-wrap command-line option
           (qemu/qmp/qmp_shell.py argparse)
documented = autodoc documents it (a docstring; options are in the
qmp-shell page's usage); source-only = no docstring. :DocsGrep qemu-qmp
defines it (need=def), classes/members also have their :DocsSymbol row
first (api).
"""
import ast
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "qemu-qmp"
SCOPE = "qemu-qmp"


def tree():
    d = os.path.join(R.FETCH, "python-qemu-qmp-main")
    if not os.path.isdir(os.path.join(d, ".git")):
        import subprocess
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none",
                        "https://gitlab.com/qemu-project/python-qemu-qmp.git", d], check=True, timeout=600)
    return d


def version():
    return "python-qemu-qmp " + R.git_ref(tree())


def extract(tree):
    pkg = os.path.join(tree, "qemu", "qmp")
    init = ast.parse(open(os.path.join(pkg, "__init__.py"), encoding="utf-8").read())
    exported, origin = [], {}
    for node in init.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            exported = [e.value for e in node.value.elts]
        if isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                origin[a.asname or a.name] = node.module.lstrip(".")
    rows = []
    for name in exported:
        mod = origin.get(name)
        if not mod:
            continue
        path = os.path.join(pkg, mod + ".py")
        t = ast.parse(open(path, encoding="utf-8").read())
        q = "qemu.qmp.%s.%s" % (mod, name)
        node = next((n for n in t.body if isinstance(n, ast.ClassDef) and n.name == name), None)
        if node is None:
            rows.append({"name": q, "kind": "py:data", "where": "qemu/qmp/%s.py" % mod, "cls": "documented",
                         "need": "def", "api": True})
            continue
        doc = ast.get_docstring(node) is not None
        rows.append({"name": q, "kind": "py:class", "where": "qemu/qmp/%s.py:%d" % (mod, node.lineno),
                     "cls": "documented" if doc else "source-only", "need": "def", "api": doc})
        for m in node.body:
            nm, mdoc = None, False
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("_"):
                nm, mdoc = m.name, ast.get_docstring(m) is not None
            elif isinstance(m, (ast.AnnAssign, ast.Assign)):
                tgt = m.target if isinstance(m, ast.AnnAssign) else m.targets[0]
                if isinstance(tgt, ast.Name) and not tgt.id.startswith("_"):
                    nm, mdoc = tgt.id, True
            if nm:
                rows.append({"name": "%s.%s" % (q, nm), "kind": "py:member", "where": "qemu/qmp/%s.py:%d" % (mod, m.lineno),
                             "cls": "documented" if mdoc else "source-only", "need": "def", "api": mdoc,
                             "member": True})
    sh = open(os.path.join(pkg, "qmp_shell.py"), encoding="utf-8").read()
    for o in dict.fromkeys(re.findall(r"add_argument\(\s*'-\w',\s*'(--[\w-]+)'", sh)):
        rows.append({"name": o, "kind": "qmp-shell-option", "where": "qemu/qmp/qmp_shell.py", "cls": "documented",
                     "need": "mention", "member": True})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
