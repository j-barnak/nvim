"""syzkaller oracle (master, what :Docs shows): from the source
  * syzlang keywords     pkg/ast/scanner.go keywords map
  * syzlang attributes   pkg/compiler/attrs.go attrDesc names (struct/union/
                         call/resource attributes: packed, varlen, out ...)
  * syzlang types        pkg/compiler/types.go typeDesc Names (int8, ptr,
                         array, string, flags, len, bytesize, proc ...)
  * manager config       pkg/mgrconfig/config.go json field names
documented  = docs/syscall_descriptions_syntax.md (syzlang) or
              docs/configuration.md / docs/*.md (config) names it:
              need=mention
source-only = the rest
Checked against `:DocsGrep syzkaller`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "syzkaller"
SCOPE = "syzkaller"
TAG = "master"


def version():
    return TAG


def tree():
    return U.src_tree("syzkaller", "https://github.com/google/syzkaller", TAG,
                      ["/pkg/ast/", "/pkg/mgrconfig/", "/pkg/compiler/", "/docs/", "/prog/"])


def extract(tree):
    rows, seen = [], set()

    def add(nm, kind, where):
        if (nm, kind) not in seen:
            seen.add((nm, kind))
            rows.append({"name": nm, "kind": kind, "where": where})

    sc = open(os.path.join(tree, "pkg", "ast", "scanner.go")).read()
    m = re.search(r"var keywords = map\[string\]token\{(.*?)\}", sc, re.S)
    for k in re.findall(r'"(\w+)"', m.group(1)):
        add(k, "keyword", "pkg/ast/scanner.go")
    at = open(os.path.join(tree, "pkg", "compiler", "attrs.go")).read()
    for k in re.findall(r'attrDesc\{\s*Name:\s*"(\w+)"', at):
        add(k, "attribute", "pkg/compiler/attrs.go")
    ty = open(os.path.join(tree, "pkg", "compiler", "types.go")).read()
    for k in re.findall(r'Names:\s*\[\]string\{([^}]*)\}', ty):
        for n in re.findall(r'"(\w+)"', k):
            add(n, "type", "pkg/compiler/types.go")
    cf = open(os.path.join(tree, "pkg", "mgrconfig", "config.go")).read()
    for k in re.findall(r'json:"([\w]+)', cf):
        add(k, "config", "pkg/mgrconfig/config.go")
    return rows


def classify(rows, docs):
    text = U.doc_text([os.path.join(docs.tree, "docs")], (".md",))
    for r in rows:
        nm = r["name"]
        pat = r'"%s"|`%s`|\b%s\b' % (re.escape(nm), re.escape(nm), re.escape(nm))
        if re.search(pat, text):
            r.update({"cls": "documented", "need": "mention", "evidence": "docs/*.md"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
