"""lldb oracle (llvmorg-23.1.6 source; :Docs shows the lldb site built from
main): every command the CommandObject* classes in lldb/source/Commands
register by name ("breakpoint set", "memory read", "target modules lookup" ...).
documented  = lldb/docs (rst/md) names the full command (need=mention)
source-only = the rest
Checked against `:DocsGrep lldb`.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_clang as CL  # noqa: E402
import oracle_cutil as U  # noqa: E402

PROJECT = "lldb"
SCOPE = "lldb"


def version():
    return CL.TAG


def tree():
    return CL.tree()


def extract(tree):
    rows, seen = [], set()
    for f in sorted(glob.glob(os.path.join(tree, "lldb", "source", "Commands", "*.cpp"))):
        txt = open(f, errors="replace").read()
        for m in re.finditer(r"CommandObject\w*\s*\(\s*interpreter\s*,\s*\"([a-z][\w -]*)\"", txt):
            nm = re.sub(r"\s+", " ", m.group(1)).strip()
            if nm in seen:
                continue
            seen.add(nm)
            rows.append({"name": nm, "kind": "command",
                         "where": "%s:%d" % (os.path.relpath(f, tree), txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    text = re.sub(r"\s+", " ", U.doc_text([os.path.join(docs.tree, "lldb", "docs")], (".rst", ".md")))
    for r in rows:
        if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(r["name"]), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "lldb/docs"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
