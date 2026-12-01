"""Shared extraction for the Ghidra Java API oracles (oracle_ghidra_<ver>.py):
one module per Ghidra release whose API :Docs has converted
(~/.local/share/nvim/docs/ghidra/<tag>/api).

Ground truth: the Ghidra source at the release tag. The published API
javadoc (gradle/root/distribution.gradle createJavadocs) covers exactly the
modules whose build.gradle applies gradle/javadoc.gradle; javadoc lists
every public top-level type of their src/main/java (comment or not), so:
  documented  = a public top-level class / interface / enum / record /
                annotation type of a javadoc'd module, outside the
                createJavadocs.exclude globs its build.gradle sets (need=def: its class
                page heading or API-index row; api: the exact :DocsSymbol
                row first)
  source-only = public types of modules the javadoc does not include
Plus the scripting API every Ghidra script calls: every public method of
ghidra.program.flatapi.FlatProgramAPI and ghidra.app.script.GhidraScript
(documented when it carries a javadoc comment; looked up as `Class.method`
is not how javadoc spells it, so by method name, need=mention).
"""
import glob
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

URL = "https://github.com/NationalSecurityAgency/ghidra"
PATTERNS = ["/Ghidra/**/src/main/java/**", "/Ghidra/**/build.gradle", "/gradle/javadoc.gradle"]
TYPE_RE = re.compile(r"^public\s+(?:(?:abstract|final|sealed|non-sealed|static|strictfp)\s+)*"
                     r"(class|interface|enum|record|@interface)\s+([A-Z_$][\w$]*)", re.M)


def tree(tag):
    return U.src_tree("ghidra", URL, tag, PATTERNS)


def javadoc_modules(tree):
    mods = []
    for bg in glob.glob(os.path.join(tree, "Ghidra", "*", "*", "build.gradle")):
        try:
            if "javadoc.gradle" in open(bg, errors="replace").read():
                mods.append(os.path.dirname(bg))
        except OSError:
            pass
    return mods


def javadoc_excludes(tree):
    """The `rootProject.createJavadocs.exclude '<glob>'` patterns of every
    module (Base excludes ghidra/app/plugin/core/**, SoftwareModeling
    pcodeCPort/** ...)."""
    pats = []
    for bg in glob.glob(os.path.join(tree, "Ghidra", "*", "*", "build.gradle")):
        try:
            txt = open(bg, errors="replace").read()
        except OSError:
            continue
        pats += re.findall(r"createJavadocs\.exclude\s*\(?\s*['\"]([^'\"]+)['\"]", txt)
    return pats


def excluded(rel_in_src, pats):
    import fnmatch
    p = "x/" + rel_in_src
    return any(fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(rel_in_src, pat.lstrip("*/")) for pat in pats)


def extract(tree):
    rows, seen = [], set()
    doc_mods = set(javadoc_modules(tree))
    pats = javadoc_excludes(tree)
    for src in sorted(glob.glob(os.path.join(tree, "Ghidra", "*", "*", "src", "main", "java"))):
        mod = os.path.dirname(os.path.dirname(os.path.dirname(src)))
        for f in U.walk(src, (".java",)):
            in_doc = mod in doc_mods and not excluded(os.path.relpath(f, src), pats)
            try:
                txt = open(f, errors="replace").read()
            except OSError:
                continue
            body = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), txt, flags=re.S)
            m = TYPE_RE.search(body)
            if not m:
                continue
            name = m.group(2)
            if name != os.path.basename(f)[:-5]:
                continue
            pkg = re.search(r"^package\s+([\w.]+)\s*;", body, re.M)
            q = (pkg.group(1) + "." + name) if pkg else name
            if q in seen:
                continue
            seen.add(q)
            rows.append({"name": name, "kind": m.group(1).lstrip("@"), "qual": q, "in_doc": in_doc,
                         "where": "%s:%d [%s]" % (os.path.relpath(f, tree), body[:m.start()].count("\n") + 1, q)})
            if q in ("ghidra.program.flatapi.FlatProgramAPI", "ghidra.app.script.GhidraScript"):
                rows += _methods(txt, name, q, os.path.relpath(f, tree))
    return rows


def _methods(txt, cls, q, rel):
    out, seen = [], set()
    lines = txt.split("\n")
    for i, ln in enumerate(lines):
        m = re.match(r"^\s+public\s+(?:(?:static|final|synchronized|abstract)\s+)*[\w<>\[\],.? ]+\s+([a-z]\w*)\s*\(", ln)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        j = i - 1
        while j >= 0 and (lines[j].strip().startswith("@") or not lines[j].strip()):
            j -= 1
        doc = j >= 0 and lines[j].strip().endswith("*/")
        out.append({"name": m.group(1), "kind": "method:" + cls, "qual": q + "." + m.group(1), "in_doc": doc,
                    "where": "%s:%d" % (rel, i + 1), "method": True})
    return out


def classify(rows, docs):
    for r in rows:
        if r.get("in_doc"):
            if r.get("method"):
                r.update({"cls": "documented", "need": "mention", "evidence": "javadoc comment (scripting API)"})
            else:
                r.update({"cls": "documented", "need": "def", "evidence": "public type of a javadoc'd module",
                          "api": True})
        else:
            r["cls"] = "source-only"
    return rows
