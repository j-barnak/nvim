"""PANDA oracle (panda-re/panda master, what :Docs shows): every plugin
directory under panda/plugins/ at the ref (git ls-tree: the full upstream
list) and the PyPANDA (pandare) public API from panda/python/core/pandare.
documented  = a plugin with its own README.md upstream (need=mention: the
              plugin's name must find its README); a pandare name with a
              docstring (need=mention)
source-only = plugins without a README, undocumented pandare names
Checked against `:DocsGrep panda`.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "panda"
SCOPE = "panda"


def version():
    return "master"


def tree():
    return U.src_tree("panda", "https://github.com/panda-re/panda", "master",
                      ["/panda/plugins/*/README.md", "/panda/plugins/*/*.h", "/panda/python/core/pandare/", "/panda/docs/"])


def extract(tree):
    out = subprocess.run(["git", "-C", tree, "ls-tree", "-d", "--name-only", "HEAD", "panda/plugins/"],
                         capture_output=True, text=True).stdout.split()
    rows = []
    for d in out:
        nm = os.path.basename(d)
        if nm.startswith((".", "_")) or nm in ("include", "common", "plugin_list"):
            continue
        rows.append({"name": nm, "kind": "plugin", "where": d,
                     "readme": os.path.exists(os.path.join(tree, d, "README.md")), "file": d + "/README.md"})
    pr = os.path.join(tree, "panda", "python", "core", "pandare")
    if os.path.isdir(pr):
        for it in U.py_items(pr, "pandare", methods=True):
            rows.append({"name": it["name"], "kind": it["kind"], "doc": it["doc"],
                         "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    return rows


def classify(rows, docs):
    for r in rows:
        if r["kind"] == "plugin":
            ok = r.get("readme")
        else:
            ok = r.get("doc")
        if ok:
            r.update({"cls": "documented", "need": "mention",
                      "evidence": "plugin README.md" if r["kind"] == "plugin" else "docstring"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"panda/master/panda/plugins/%s/" % row["name"] if row["kind"] == "plugin" else None
