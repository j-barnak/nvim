"""OCaml oracle: every value, type, exception and submodule the standard
library's interfaces declare (stdlib/*.mli at 5.5.2: ocaml.org/api, which
:Docs ocaml renders, says "Version 5.5"). documented = a (** doc comment *)
stands next to the declaration (odoc renders those); source-only = none.
:Docs ocaml renders each module page live from ocaml.org when it is opened
(nothing is stored for :DocsGrep / :DocsSymbol / :DocsFile ocaml).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "ocaml"
SCOPE = "ocaml"
TAG = "5.5.2"
UNSCOPED_NOTE = "module pages are rendered live from ocaml.org/api when opened"


def version():
    return TAG


def tree():
    return R.tree_at("ocaml", "https://github.com/ocaml/ocaml", TAG, ["/stdlib/*.mli"])


def extract(tree):
    rows = []
    mods = set()
    mt = os.path.join(R.DATA, "ocaml", "modules.txt")
    if os.path.isfile(mt):
        mods = {l.strip() for l in open(mt) if l.strip()}
    for path in sorted(glob.glob(os.path.join(tree, "stdlib", "*.mli"))):
        base = os.path.basename(path)[:-4]
        if base.startswith(("camlinternal", "std_exit")):
            continue
        mod = base[0].upper() + base[1:]
        if "__" in mod:
            mod = mod.split("__", 1)[1]
            mod = mod[0].upper() + mod[1:]
        text = open(path, encoding="utf-8", errors="replace").read()
        rows.append({"name": mod, "kind": "module", "where": "stdlib/%s.mli" % base, "cls": "documented",
                     "need": "def", "file": mod, "evidence": "ocaml.org/api/%s.html" % mod,
                     "listed": mod in mods})
        lines = text.split("\n")
        for n, line in enumerate(lines, 1):
            m = re.match(r"^\s*(val|external|type|exception|module)\s+(?:rec\s+|nonrec\s+)?(?:\([^)]*\)\s*)?([a-z_A-Z][\w']*)", line)
            if not m:
                continue
            kw, nm = m.group(1), m.group(2)
            if kw == "type" and nm in ("t",) and False:
                pass
            ctx = "\n".join(lines[max(0, n - 4):n + 6])
            doc = "(**" in ctx
            rows.append({"name": "%s.%s" % (mod, nm), "kind": "ocaml:" + ("val" if kw == "external" else kw),
                         "where": "stdlib/%s.mli:%d" % (base, n), "cls": "documented" if doc else "source-only",
                         "need": "def", "evidence": "doc comment" if doc else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
