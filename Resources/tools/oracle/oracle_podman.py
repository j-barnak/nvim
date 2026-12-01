"""Podman oracle: every podman command and each command's options, from
containers/podman at v6.2.1 (the release docs.podman.io "latest" shows):
docs/source/markdown/podman-*.1.md(.in), the man pages the site renders
("#### **--opt**" entries; a .md.in pulls shared options from options/*.md
through its @@option lines). All documented.
command: :DocsFile podman lists "podman <cmd>" first; :DocsGrep defines it.
option:  :DocsGrep podman "--opt": a documenting row (any rank: member).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "podman"
SCOPE = "podman"
TAG = "v6.2.1"


def version():
    return TAG


def tree():
    return R.tree_at("podman", "https://github.com/containers/podman", TAG, ["/docs/source/markdown/"])


def extract(tree):
    md = os.path.join(tree, "docs", "source", "markdown")
    rows = []
    for path in sorted(glob.glob(os.path.join(md, "podman*.1.md")) + glob.glob(os.path.join(md, "podman*.1.md.in"))):
        cmd = os.path.basename(path).split(".1.md")[0].replace("-", " ")
        rel = os.path.relpath(path, tree)
        text = open(path, encoding="utf-8").read()
        rows.append({"name": cmd, "kind": "command", "where": rel, "cls": "documented", "need": "def",
                     "file": cmd, "evidence": rel})
        opts = re.findall(r"^#### \*\*(--[\w-]+)", text, re.M)
        for inc in re.findall(r"^@@option ([\w.-]+)", text, re.M):
            f = os.path.join(md, "options", inc + ".md")
            if os.path.isfile(f):
                opts += re.findall(r"^#### \*\*(--[\w-]+)", open(f, encoding="utf-8").read(), re.M)
        for o in dict.fromkeys(opts):
            rows.append({"name": o, "query": o, "kind": "option:" + cmd, "where": rel, "cls": "documented",
                         "need": "def", "member": True, "cmd": cmd, "evidence": rel})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"\t%s$" % re.escape(row.get("cmd") or row["name"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
