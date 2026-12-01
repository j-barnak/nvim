"""TinyInst oracle (googleprojectzero/TinyInst master, what :Docs shows):
every command-line option the source reads (GetOption / GetBinaryOption /
GetIntOption / GetOptionAll ... "-name" in *.cpp).
documented  = README.md (or the platform READMEs, hook.md) names it
              (need=mention)
source-only = the rest
Checked against `:DocsGrep tinyinst`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "tinyinst"
SCOPE = "tinyinst"


def version():
    return "master"


def tree():
    return U.src_tree("tinyinst", "https://github.com/googleprojectzero/TinyInst", "master", [])


def extract(tree):
    rows, seen = [], set()
    for f in sorted(U.walk(tree, (".cpp",), skip_dirs=(".git", "third_party"))):
        txt = open(f, errors="replace").read()
        for m in re.finditer(r'Get\w*Option\w*\(\s*"(-[a-z_0-9]+)"', txt):
            if m.group(1) not in seen:
                seen.add(m.group(1))
                rows.append({"name": m.group(1), "kind": "option",
                             "where": "%s:%d" % (os.path.relpath(f, tree), txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    text = U.doc_text([os.path.join(docs.tree, f) for f in ("README.md", "hook.md", "Linux", "macOS", "Android")],
                      (".md",))
    for r in rows:
        if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(r["name"]), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "README"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
