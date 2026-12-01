"""AFL++ oracle (v5.03c, the release :Docs shows): from the source at the tag
  * environment variables   include/envs.h afl_environment_variables[]
  * custom mutator API      the afl_custom_* symbols src/afl-fuzz-mutators.c
                            and src/afl-fuzz-python.c look up
  * tool options            the usage() text of afl-fuzz, afl-showmap,
                            afl-tmin, afl-analyze, afl-cmin (`-X` lines),
                            kind "option:<tool>"
documented  = docs/*.md or the mode READMEs (instrumentation/, qemu_mode/,
              frida_mode/, unicorn_mode/, nyx_mode/, custom_mutators/,
              utils/) name it (need=mention: env_variables.md documents
              them in prose bullets, not as headings)
source-only = the rest
Checked against `:DocsGrep aflpp`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "aflpp"
SCOPE = "aflpp"
TAG = "v5.03c"
DOCS = ("docs", "instrumentation", "qemu_mode", "frida_mode", "unicorn_mode", "nyx_mode", "custom_mutators",
        "utils", "README.md", "coresight_mode")


def version():
    return TAG


def tree():
    return U.src_tree("aflpp", "https://github.com/AFLplusplus/AFLplusplus", TAG,
                      ["/include/", "/src/", "/docs/", "/custom_mutators/", "/utils/", "/instrumentation/", "/frida_mode/",
                       "/qemu_mode/", "/unicorn_mode/", "/nyx_mode/", "/README.md", "/*.md"])


def extract(tree):
    rows, seen = [], set()
    envs = open(os.path.join(tree, "include", "envs.h"), errors="replace").read()
    m = re.search(r"afl_environment_variables\[\]\s*=\s*\{(.*?)\};", envs, re.S)
    for e in re.findall(r'"(\w+)"', m.group(1)):
        if e not in seen:
            seen.add(e)
            rows.append({"name": e, "kind": "env", "where": "include/envs.h"})
    for f in ("afl-fuzz-mutators.c", "afl-fuzz-python.c"):
        txt = open(os.path.join(tree, "src", f), errors="replace").read()
        for nm in re.findall(r'"(afl_custom_\w+)"', txt):
            if nm not in seen:
                seen.add(nm)
                rows.append({"name": nm, "kind": "custom-mutator-api", "where": "src/" + f})
    for tool in ("afl-fuzz", "afl-showmap", "afl-tmin", "afl-analyze", "afl-cmin"):
        txt = open(os.path.join(tree, "src", tool + ".c"), errors="replace").read()
        m = re.search(r"static void usage\(.*?\n\}", txt, re.S)
        if not m:
            continue
        for o in sorted(set(re.findall(r'"\s{2,}(-{1,2}[A-Za-z][\w-]*)\b', m.group(0)))):
            rows.append({"name": o, "kind": "option:" + tool, "where": "src/%s.c usage()" % tool})
    return rows


def classify(rows, docs):
    paths = [os.path.join(docs.tree, d) for d in DOCS]
    words = U.doc_words(paths, (".md", ".txt", ".rst"))
    text = U.doc_text(paths, (".md", ".txt", ".rst"))
    for r in rows:
        key = r.get("match") or r["name"]
        if r["kind"].startswith("option"):
            ok = re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(key), text)
            if ok:
                r.update({"cls": "documented", "need": "mention", "evidence": "docs", "member": True})
            else:
                r["cls"] = "source-only"
        elif key in words:
            # (docs/env_variables.md documents them in prose bullets: "- Setting
            # AFL_ALLOW_CORES will ..."; a row showing the name is the answer)
            r.update({"cls": "documented", "need": "mention", "evidence": "docs/*.md"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"aflpp/v5\.03c/"
