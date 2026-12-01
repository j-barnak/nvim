"""qemuafl oracle (AFLplusplus/qemuafl master - the fork AFL++ v5.03c's
qemu_mode builds; :Docs lists qemuafl as a source-only entry): every AFL_*
environment variable the fork's own code reads (qemuafl/, accel/tcg/,
linux-user/: AFL_QEMU_PERSISTENT_*, AFL_QEMU_COMPCOV, AFL_ENTRYPOINT ...).
documented  = AFL++ v5.03c's docs name it (docs/env_variables.md,
              qemu_mode/README*.md, the companion's documentation home):
              need=mention
source-only = read by the fork, never documented
Checked against `:DocsGrep aflpp` (qemuafl has no docs set of its own).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "qemuafl"
SCOPE = "aflpp"


def version():
    return "master"


def tree():
    return U.src_tree("qemuafl", "https://github.com/AFLplusplus/qemuafl", "master",
                      ["/qemuafl/", "/accel/tcg/", "/linux-user/*.c", "/linux-user/*.h", "/README*"])


def extract(tree):
    rows, seen = [], set()
    for d in ("qemuafl", "accel/tcg", "linux-user"):
        for f in U.walk(os.path.join(tree, d), (".c", ".h", ".inc")):
            if d == "linux-user" and os.path.dirname(f) != os.path.join(tree, d):
                continue
            txt = open(f, errors="replace").read()
            for m in re.finditer(r'"(AFL_[A-Z0-9_]+)"', txt):
                if m.group(1) not in seen:
                    seen.add(m.group(1))
                    rows.append({"name": m.group(1), "kind": "env",
                                 "where": "%s:%d" % (os.path.relpath(f, tree), txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    a = U.src_tree("aflpp", "https://github.com/AFLplusplus/AFLplusplus", "v5.03c", ["/docs/", "/qemu_mode/"])
    words = U.doc_words([os.path.join(a, "docs"), os.path.join(a, "qemu_mode")], (".md", ".txt"))
    for r in rows:
        if r["name"] in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "AFL++ docs / qemu_mode READMEs"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"aflpp/"
