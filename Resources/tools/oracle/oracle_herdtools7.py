"""herdtools7 oracle (the commit :Docs herdtools7 holds, fd0d0aa):
  herd7 option    every command-line option herd/herd.ml declares
  litmus7 option  every option litmus/litmus.ml declares
  cat model       every .cat model under herd/libdir (aarch64.cat, x86tso.cat, ...)
documented = the herd7/litmus7 manuals (doc/*.tex, in the clone) name it;
options are found by :DocsGrep herdtools7 (default; VARIANTS: the frozen
herd7 manuals entry "herd7") with need=mention, models through their file.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "herdtools7"
SCOPE = "herdtools7"
DOCS = os.path.join(R.DATA, "herdtools7", "master")


def version():
    return "herdtools7@" + R.git_ref(DOCS)


def tree():
    return os.path.join(R.FETCH, "herdtools7-src")


def extract(tree):
    doctext = ""
    for p in glob.glob(os.path.join(DOCS, "doc", "**", "*"), recursive=True):
        if os.path.isfile(p) and p.endswith((".tex", ".txt", ".md", ".html", ".hva")):
            doctext += open(p, encoding="utf-8", errors="replace").read() + "\n"
    doctext = doctext.replace("\\-", "-").replace("{-}", "-")
    rows = []
    for tool, f in (("herd7", "herd/herd.ml"), ("litmus7", "litmus/litmus.ml")):
        t = open(os.path.join(tree, f), encoding="utf-8", errors="replace").read()
        for o in sorted(set(re.findall(r'"(-[a-zA-Z][\w.-]*)"', t))):
            doc = re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(o), doctext) is not None
            rows.append({"name": o, "kind": tool + "-option", "where": f, "cls": "documented" if doc else "source-only",
                         "need": "mention", "member": True, "evidence": "doc/*.tex" if doc else ""})
    for p in sorted(glob.glob(os.path.join(tree, "herd", "libdir", "**", "*.cat"), recursive=True)):
        rel = os.path.relpath(p, os.path.join(tree, "herd", "libdir"))
        rows.append({"name": rel, "kind": "cat-model", "where": "herd/libdir/" + rel, "cls": "documented",
                     "need": "mention", "member": True, "file": rel, "evidence": "herd/libdir/" + rel})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


def VARIANTS():
    return [R.variant("herd7-manuals", "herd7", version, tree, extract, classify, expected_page)]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["herdtools7"] + sys.argv[1:]))
