"""glibc oracle (glibc-2.42: the newest release, which the "latest" manual
:Docs froze documents): every public symbol of every Versions file (all
libraries, all GLIBC_x.y nodes; GLIBC_PRIVATE and __-prefixed names skipped).

documented  = manual/*.texi defines it (@deftypefun/@deftypefn/@deftypevar/
              @deftypevr/@deftp/@defvr ... line: need=def) or names it in
              @code{} (need=mention)
source-only = exported, never in the manual
Checked against `:DocsGrep glibc` (the frozen sourceware manual).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402
import oracle_cutil as U  # noqa: E402

PROJECT = "glibc"
SCOPE = "glibc"
TAG = "glibc-2.42"


def version():
    return "2.42"


def tree():
    return U.src_tree("glibc", "https://github.com/bminor/glibc", TAG, ["**/Versions", "/elf/elf.h", "/manual/"])


def extract(tree):
    rows, seen = [], set()
    for vf in sorted(glob.glob(os.path.join(tree, "**", "Versions"), recursive=True)):
        rel = os.path.relpath(vf, tree)
        txt = re.sub(r"#[^\n]*", "", open(vf, errors="replace").read())
        lib = None
        depth = 0
        node = None
        for tok in re.findall(r"[{}]|[A-Za-z_][\w.]*\s*;|[A-Za-z_][\w.]*", txt):
            if tok == "{":
                depth += 1
                continue
            if tok == "}":
                depth -= 1
                if depth == 0:
                    lib = None
                if depth <= 1:
                    node = None
                continue
            if depth == 0:
                lib = tok
            elif depth == 1:
                node = tok
            elif depth == 2 and tok.endswith(";"):
                nm = tok[:-1].strip()
                if node == "GLIBC_PRIVATE" or nm.startswith("_") or nm in seen:
                    continue
                seen.add(nm)
                rows.append({"name": nm, "kind": "symbol", "where": "%s %s %s" % (rel, lib, node)})
    return rows


def classify(rows, docs):
    defs, code = set(), set()
    for f in glob.glob(os.path.join(docs.tree, "manual", "*.texi")):
        txt = B.texi_clean(open(f, errors="replace").read())
        for m in re.finditer(r"^@def\w+x?\s+(.*)$", txt, re.M):
            line = re.sub(r"\{[^{}]*\}", " ", m.group(1))
            for w in re.findall(r"[A-Za-z_]\w*", line):
                defs.add(w)
        code |= set(re.findall(r"@code\{([A-Za-z_]\w*)", txt))
        code |= set(re.findall(r"^@(?:findex|vindex|tindex)\s+(\w+)", txt, re.M))
    for r in rows:
        nm = r["name"]
        if nm in defs:
            r.update({"cls": "documented", "need": "def", "evidence": "manual @def line", "api": False})
        elif nm in code:
            r.update({"cls": "documented", "need": "mention", "evidence": "manual @code{}"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
