"""kAFL oracle (kafl.fuzzer master, the fuzzer frontend the kAFL docs
describe): every configuration key of kafl_fuzzer/common/config/
default_settings.yaml and every --option of its argparse command line
(cmdline.py), plus the kafl subcommands.
documented  = the kAFL documentation (IntelLabs/kAFL docs/ at v0.9.1, the
              source of the frozen kafl-docs site) names it: need=mention
source-only = the rest
Checked against `:DocsGrep kafl` (the frozen kafl-docs set).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "kafl"
SCOPE = "kafl"


def version():
    return "kafl.fuzzer master / kAFL v0.9.1 docs"


def tree():
    return U.src_tree("kafl-fuzzer", "https://github.com/IntelLabs/kafl.fuzzer", "master",
                      ["/kafl_fuzzer/", "/docs/", "/README.md"])


def docs_tree():
    return U.src_tree("kafl", "https://github.com/IntelLabs/kAFL", "v0.9.1", ["/docs/", "/README.md", "/kafl/"])


def extract(tree):
    rows, seen = [], set()
    cfg = os.path.join(tree, "kafl_fuzzer", "common", "config")
    for ln in open(os.path.join(cfg, "default_settings.yaml"), errors="replace"):
        m = re.match(r"^([a-z_][\w]*):", ln)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            rows.append({"name": m.group(1), "kind": "config", "where": "default_settings.yaml"})
    cl = open(os.path.join(cfg, "cmdline.py"), errors="replace").read()
    for o in re.findall(r"add_argument\(\s*'(--[\w-]+)'|add_argument\(\s*\"(--[\w-]+)\"", cl):
        nm = o[0] or o[1]
        if nm not in seen:
            seen.add(nm)
            rows.append({"name": nm, "kind": "option", "where": "cmdline.py"})
    for s in re.findall(r"add_parser\(\s*['\"](\w+)['\"]", cl):
        if s not in seen:
            seen.add(s)
            rows.append({"name": "kafl " + s, "kind": "subcommand", "where": "cmdline.py", "query": "kafl " + s})
    return rows


def classify(rows, docs):
    text = U.doc_text([os.path.join(docs_tree(), "docs"), os.path.join(docs.tree, "docs"),
                       os.path.join(docs.tree, "README.md")], (".md", ".rst"))
    for r in rows:
        nm = r["name"]
        if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(nm), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "kAFL docs/"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
