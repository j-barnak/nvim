"""angr dependencies oracle: the public Python API of the packages angr
v10.0.7 pins (pyproject: cle==10.0.7, archinfo==10.0.7, pyvex==10.0.7) from
their source at tag v10.0.7, plus claripy, which v10 bundles inside angr
(angr/rustylib/claripy/*.pyi stubs, re-exported as angr.claripy; the docs
write claripy.X). ailment is bundled too (angr/ailment) and is the angr
oracle's.

:Docs angr is docs.angr.io's main site: its API reference (api.rst
autosummary) covers the `angr` package only; the dependencies' references
are separate Read-the-Docs projects (docs.angr.io/projects/{cle,archinfo,
pyvex}, intersphinx in docs/conf.py) that :Docs does not carry. So:

documented  = a dependency name the angr docs' prose / roles write
              (cle.Loader, claripy.BVS, pyvex.IRSB, archinfo.ArchAMD64 ...),
              confirmed against the dependency source: need=mention through
              :DocsGrep angr
source-only = every other public name of the dependency (its reference is
              not in :Docs angr; see NOT_UPSTREAM.md)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "angr-deps"
SCOPE = "angr"
TAG = "v10.0.7"
DEPS = ("cle", "archinfo", "pyvex")
ANGR = "https://github.com/angr/angr"


def version():
    return TAG


def tree():
    # the angr tree (docs + bundled claripy); the deps are fetched beside it
    for d in DEPS:
        U.src_tree(d, "https://github.com/angr/%s" % d, TAG, ["/%s/" % d])
    return U.src_tree("angr", ANGR, TAG, ['/angr/', '/docs/'])


def _dep_tree(d):
    return os.path.join(U.FETCH, "%s-%s" % (d, TAG))


def extract(tree):
    rows = []
    for d in DEPS:
        root = _dep_tree(d)
        for it in U.py_items(os.path.join(root, d), d):
            rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"],
                         "where": "%s %s:%d" % (d, os.path.relpath(it["file"], root), it["line"])})
    cl = os.path.join(tree, "angr", "rustylib", "claripy")
    for it in U.py_items(cl, "claripy"):
        rows.append({"name": it["name"], "short": it["short"], "kind": it["kind"],
                     "where": "angr %s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def _doc_names(tree):
    text = U.doc_text([os.path.join(tree, "docs")], (".rst", ".md", ".txt", ".py"))
    names = set(re.findall(r"\b((?:cle|archinfo|pyvex|claripy)\.[A-Za-z_][\w.]*[A-Za-z0-9_])", text))
    return names


def classify(rows, docs):
    named = _doc_names(docs.tree)
    have = {r["name"] for r in rows}
    # claripy's public functions are re-exported at the package top
    # (claripy.BVS is claripy.ast.bv.BVS): the docs' spelling counts for both
    short_pkg = {}
    for r in rows:
        if r["kind"] in ("class", "function"):
            short_pkg.setdefault((r["name"].split(".")[0], r["short"]), []).append(r["name"])
    hit, matched = set(), set()
    for n in named:
        if n in have:
            hit.add(n)
            matched.add(n)
            continue
        pk, last = n.split(".")[0], n.split(".")[-1]
        for full in short_pkg.get((pk, last), []):
            hit.add(full)
            matched.add(n)
    for r in rows:
        if r["name"] in hit:
            spelled = next((n for n in named if n == r["name"]), None) or \
                next((n for n in named if n.split(".")[0] == r["name"].split(".")[0] and n.endswith("." + r["short"])), r["name"])
            r.update(cls="documented", need="mention", evidence="angr docs write %s" % spelled)
            if spelled != r["name"]:
                r["where"] += " [%s]" % r["name"]
                r["name"] = spelled
        else:
            r.update(cls="source-only", note="dependency API: reference at docs.angr.io/projects/%s, not in :Docs angr"
                     % r["name"].split(".")[0])
    extra = sorted(n for n in named if n not in matched and not any(h.startswith(n + ".") for h in have))
    for n in extra:
        # the docs name something the dependency source at v10.0.7 does not
        # define publicly (a module attribute, a constant, a removed name)
        rows.append({"name": n, "kind": "doc-only", "cls": "documented", "need": "mention",
                     "where": "angr docs", "evidence": "angr docs prose",
                     "note": "not a public def/class/module of %s at %s (constant, attribute or removed)"
                     % (n.split(".")[0], TAG)})
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
