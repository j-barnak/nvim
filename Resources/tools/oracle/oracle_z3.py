"""Z3 oracle: the z3py API (z3/z3.py at z3-5.4.1, the release the
z3prover.github.io API reference documents): every public module-level
function and class, and every public method of those classes.
The Doxygen reference lists every def of z3.py, so every name is documented;
api: the exact :DocsSymbol programming-z3 row ("BitVec", "Solver.check")
first. :DocsGrep programming-z3 spans the Programming Z3 book and the
z3py API reference.
"""
import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "z3"
SCOPE = "programming-z3"
TAG = "z3-5.4.1"


def version():
    return TAG


def tree():
    return R.tree_at("z3", "https://github.com/Z3Prover/z3", TAG, ["/src/api/python/z3/"])


def extract(tree):
    path = os.path.join(tree, "src", "api", "python", "z3", "z3.py")
    mod = ast.parse(open(path, encoding="utf-8").read())
    rows = []
    for node in mod.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            rows.append({"name": node.name, "kind": "z3py:" + kind, "where": "z3.py:%d" % node.lineno,
                         "cls": "documented", "need": "def", "api": True,
                         "evidence": "Doxygen z3py reference"})
            if kind == "class":
                for m in node.body:
                    if isinstance(m, ast.FunctionDef) and not m.name.startswith("_"):
                        rows.append({"name": "%s.%s" % (node.name, m.name), "query": "%s.%s" % (node.name, m.name),
                                     "kind": "z3py:method", "where": "z3.py:%d" % m.lineno,
                                     "cls": "documented", "need": "def", "api": True, "member": True,
                                     "evidence": "Doxygen class page %s" % node.name})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
