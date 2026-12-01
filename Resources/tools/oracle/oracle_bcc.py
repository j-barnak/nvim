"""BCC oracle (v0.37.0): from the source at the tag
  * Python API     public methods of the classes in src/python/bcc/*.py
                   (BPF, USDT, the table classes, PerfType/PerfSWConfig ...)
  * C macros       src/cc/export/helpers.h public #defines (BPF_HASH,
                   TRACEPOINT_PROBE, BPF_PERF_OUTPUT ...)
  * tools          tools/*.py (their names; :DocsFile must list the page)
documented  = named by docs/*.md (need=def when a docs/reference_guide.md
              heading names it), or a tool with its tools/<name>_example.txt
source-only = the rest
"""
import ast
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "bcc"
SCOPE = "bcc"
TAG = "v0.37.0"


def version():
    return TAG


def tree():
    return U.src_tree("bcc", "https://github.com/iovisor/bcc", TAG,
                      ["/src/python/", "/docs/", "/tools/", "/src/cc/export/", "/src/cc/libbpf.h", "/src/cc/api/"])


def extract(tree):
    rows = []
    pyd = os.path.join(tree, "src", "python", "bcc")
    for f in sorted(os.listdir(pyd)):
        if not f.endswith(".py"):
            continue
        mod = ast.parse(open(os.path.join(pyd, f)).read())
        for node in mod.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                rows.append({"name": node.name, "kind": "class", "where": "src/python/bcc/%s:%d" % (f, node.lineno)})
                for b in node.body:
                    if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)) and not b.name.startswith("_"):
                        rows.append({"name": b.name, "kind": "method", "cls": node.name,
                                     "where": "src/python/bcc/%s:%d" % (f, b.lineno)})
            elif isinstance(node, ast.FunctionDef) and not node.name.startswith("_") and f != "libbcc.py":
                rows.append({"name": node.name, "kind": "function", "where": "src/python/bcc/%s:%d" % (f, node.lineno)})
    hp = os.path.join(tree, "src", "cc", "export", "helpers.h")
    for i, ln in enumerate(open(hp, errors="replace"), 1):
        m = re.match(r"#define\s+([A-Z][A-Z0-9_]+)\b", ln)
        if m and not m.group(1).startswith("_") and not m.group(1).endswith("_H"):
            rows.append({"name": m.group(1), "kind": "macro", "where": "src/cc/export/helpers.h:%d" % i})
    for f in sorted(os.listdir(os.path.join(tree, "tools"))):
        if f.endswith(".py") and not f.startswith("_"):
            rows.append({"name": f[:-3], "kind": "tool", "where": "tools/" + f})
    return rows


def classify(rows, docs):
    t = docs.tree
    words = U.doc_words([os.path.join(t, "docs")], (".md",))
    rg = open(os.path.join(t, "docs", "reference_guide.md")).read()
    heads = U.words_in("\n".join(re.findall(r"^#+ .*$", rg, re.M)))
    tools = set(os.listdir(os.path.join(t, "tools")))
    for r in rows:
        nm = r["name"]
        if r["kind"] == "tool":
            if nm + "_example.txt" in tools:
                r.update({"cls": "documented", "need": "mention", "evidence": "tools/%s_example.txt" % nm,
                          "file": "tools/%s_example.txt" % nm})
            else:
                r["cls"] = "source-only"
        elif nm in heads:
            r.update({"cls": "documented", "need": "def", "evidence": "docs/reference_guide.md heading"})
        elif nm in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "docs/*.md"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    if row["kind"] == "tool":
        return r"bcc/v[\d.]+/tools/%s" % re.escape(row["name"])
    return r"bcc/v[\d.]+/docs/"
