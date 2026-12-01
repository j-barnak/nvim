"""gem5 oracle (v26.0.0.0, the release gem5.org's docs describe): every
SimObject (a Python class with `type = '...'` under src/**) and each of its
parameters (`name = Param.X(...)` / VectorParam), from the gem5 tree at
that tag. documented = gem5.org's documentation (the frozen gem5 set: Getting
Started, Learning gem5, reference pages) names it; source-only = only the
SimObject source / the generated Doxygen know it (where = file).
SimObjects: :DocsGrep gem5 must show it (need=mention); params: member.
"""
import glob
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "gem5"
SCOPE = "gem5"
TAG = "v26.0.0.0"


def version():
    return TAG


def tree():
    return R.tree_at("gem5", "https://github.com/gem5/gem5", TAG, ["/src/**/*.py"])


def _doctext():
    t = ""
    for line in open(os.path.join(R.FROZEN, "gem5", "index.tsv"), encoding="utf-8"):
        url = line.rstrip("\n").split("\t")[-1]
        f = os.path.join(R.FROZEN, ".webcache", hashlib.sha256(url.encode()).hexdigest() + ".txt")
        if os.path.isfile(f):
            t += open(f, encoding="utf-8", errors="replace").read() + "\n"
    return t


def extract(tree):
    words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", _doctext()))
    rows, seen = [], set()
    for f in sorted(glob.glob(os.path.join(tree, "src", "**", "*.py"), recursive=True)):
        rel = os.path.relpath(f, tree)
        t = open(f, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"^class (\w+)\((\w+(?:,\s*\w+)*)\):\s*\n((?:[ \t]+.*\n|\n)*)", t, re.M):
            if not re.search(r"^\s+type\s*=\s*[\"']", m.group(3), re.M) or m.group(1) in seen:
                continue
            so = m.group(1)
            seen.add(so)
            doc = so in words
            rows.append({"name": so, "kind": "simobject", "where": rel, "cls": "documented" if doc else "source-only",
                         "need": "mention", "evidence": "gem5.org docs" if doc else ""})
            for p in re.findall(r"^\s+(\w+)\s*=\s*(?:Param|VectorParam)\.", m.group(3), re.M):
                doc = doc and p in words
                rows.append({"name": p, "kind": "param", "where": "%s %s" % (rel, so),
                             "cls": "documented" if (so in words and p in words) else "source-only",
                             "need": "mention", "member": True, "evidence": "of " + so})
    return rows


def classify(rows, docs):
    seen, out = set(), []
    for r in rows:   # a parameter name shared by many SimObjects: one row
        k = (r["name"], r["kind"], r["cls"])
        if r["kind"] == "param" and k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
