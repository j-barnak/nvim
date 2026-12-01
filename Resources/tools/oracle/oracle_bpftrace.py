"""bpftrace oracle (v0.27.1, the version :Docs shows): from the source at the tag
  * builtins            src/parser.cpp is_builtin() (__builtin_x -> x) + argN/sargN
  * stdlib functions    src/stdlib/*.bt `// :function` / `// :variant` / `macro`
  * probe types         src/probe_types.h PROBE_LIST names (+ long aliases)
  * config variables    src/config.cpp keys
  * env variables       BPFTRACE_* read by src/
  * CLI options         src/main.cpp long_options
documented  = named by docs/*.md or man/adoc/bpftrace.adoc at the tag
              (stdlib functions with a `:function` doc comment: need=def,
              they generate docs/stdlib.md)
source-only = the rest
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "bpftrace"
SCOPE = "bpftrace"
TAG = "v0.27.1"


def version():
    return TAG


def tree():
    return U.src_tree("bpftrace", "https://github.com/bpftrace/bpftrace", TAG, ["/src/", "/docs/", "/man/"])


def extract(tree):
    src = os.path.join(tree, "src")
    rows = []
    p = open(os.path.join(src, "parser.cpp")).read()
    m = re.search(r"is_builtin\(std::string_view name\)\s*\{.*?builtins = \{(.*?)\};", p, re.S)
    for b in re.findall(r'"(\w+)"', m.group(1)):
        nm = b[len("__builtin_"):] if b.startswith("__builtin_") else b
        rows.append({"name": nm, "kind": "builtin", "where": "src/parser.cpp is_builtin"})
    for nm in ("arg0", "sarg0", "retval"):
        rows.append({"name": nm, "kind": "builtin", "where": "src/parser.cpp is_builtin"})
    for f in sorted(os.listdir(os.path.join(src, "stdlib"))):
        if not f.endswith(".bt"):
            continue
        txt = open(os.path.join(src, "stdlib", f)).read()
        for i, ln in enumerate(txt.split("\n"), 1):
            m = re.match(r"^// :function (\w+)", ln) or re.match(r"^// :variant [^(]*?\b(\w+)\(", ln)
            if m:
                rows.append({"name": m.group(1), "kind": "function", "where": "src/stdlib/%s:%d" % (f, i),
                             "doccomment": True})
                continue
            m = re.match(r"^(?:macro|fn)\s+(\w+)\s*\(", ln)
            if m and not m.group(1).startswith("_"):
                rows.append({"name": m.group(1), "kind": "function", "where": "src/stdlib/%s:%d" % (f, i)})
    pt = open(os.path.join(src, "probe_types.h")).read()
    for m in re.finditer(r'\.name = "(\w+)",\s*\.aliases = \{([^}]*)\}', pt):
        if m.group(1) in ("test", "bench", "self"):
            pass
        rows.append({"name": m.group(1), "kind": "probe", "where": "src/probe_types.h"})
        for a in re.findall(r'"(\w+)"', m.group(2)):
            if len(a) > 2:
                rows.append({"name": a, "kind": "probe-alias", "where": "src/probe_types.h"})
    cfg = open(os.path.join(src, "config.cpp")).read()
    for nm in sorted(set(re.findall(r'\{\s*"(\w+)",', cfg))):
        rows.append({"name": nm, "kind": "config", "where": "src/config.cpp"})
    envs = set()
    for dp, _, fs in os.walk(src):
        for f in fs:
            if f.endswith((".cpp", ".h")):
                for e in re.findall(r'"(BPFTRACE_[A-Z_]+)"', open(os.path.join(dp, f), errors="replace").read()):
                    envs.add(e)
    for e in sorted(envs):
        rows.append({"name": e, "kind": "env", "where": "src/"})
    mc = open(os.path.join(src, "main.cpp")).read()
    for o in re.findall(r'option\{ \.name = "([\w-]+)"', mc):
        rows.append({"name": "--" + o, "kind": "option", "where": "src/main.cpp long_options"})
    return rows


def classify(rows, docs):
    t = docs.tree
    text = U.doc_text([os.path.join(t, "docs"), os.path.join(t, "man", "adoc")], (".md", ".adoc"))
    words = U.words_in(text)
    for r in rows:
        nm = r["name"]
        present = (nm in text) if nm.startswith("--") else (nm in words)
        if r.get("doccomment"):
            r.update({"cls": "documented", "need": "def", "evidence": ":function doc comment (docs/stdlib.md)"})
        elif present:
            r.update({"cls": "documented", "need": "mention", "evidence": "docs/ or man page"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"bpftrace/v[\d.]+/(docs|man)/"
