"""What The Fuzz oracle (v0.5.8, the release :Docs shows): every command-line
option and subcommand wtf.cc registers (CLI11 add_option / add_flag /
add_subcommand), plus the backend names.
documented  = README.md (or the wtf-articles set's pages, which :Docs pairs
              with it) names it: need=mention
source-only = the rest
Checked against `:DocsGrep wtf`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "wtf"
SCOPE = "wtf"
TAG = "v0.5.8"


def version():
    return TAG


def tree():
    return U.src_tree("wtf", "https://github.com/0vercl0k/wtf", TAG, ["/src/wtf/", "/README.md"])


def extract(tree):
    txt = open(os.path.join(tree, "src", "wtf", "wtf.cc"), errors="replace").read()
    rows, seen = [], set()
    for m in re.finditer(r'add_(option|flag|subcommand)\(\s*"([^"]+)"', txt):
        kind, spec = m.group(1), m.group(2)
        names = [s for s in spec.split(",") if s.startswith("--")] or [spec.split(",")[-1]]
        for nm in names:
            if nm not in seen:
                seen.add(nm)
                rows.append({"name": nm, "kind": "subcommand" if kind == "subcommand" else "option",
                             "where": "src/wtf/wtf.cc:%d" % (txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    text = open(os.path.join(docs.tree, "README.md"), errors="replace").read()
    for r in rows:
        if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(r["name"]), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "README.md"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
