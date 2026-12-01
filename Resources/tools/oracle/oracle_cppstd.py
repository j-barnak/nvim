"""C++ standard draft oracle: every section label ("[basic.life]") of the
working draft :Docs cppstd shows (N4950, the document number on its front
page), from the draft's LaTeX source at tag n4950 (cplusplus/draft
source/*.tex: \\rSec0..5[label]{Title}).
All documented; the label is printed next to its section heading in the
draft, so :DocsGrep cppstd "[label]" must show that line (need=mention), in
the clause's file.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cppstd"
SCOPE = "cppstd"
TAG = "n4950"
DRAFT = os.path.join(R.DATA, "std", "cpp-draft")


def version():
    return TAG.upper()


def tree():
    return R.tree_at("cppdraft", "https://github.com/cplusplus/draft", TAG, ["/source/"])


def extract(tree):
    rows = []
    for path in sorted(glob.glob(os.path.join(tree, "source", "*.tex"))):
        rel = os.path.relpath(path, tree)
        for n, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
            for lvl, lab, title in re.findall(r"\\rSec([0-9])\[([^\]]+)\]\{(.*?)\}\s*$", line):
                rows.append({"name": "[%s]" % lab, "kind": "section%s" % lvl, "where": "%s:%d" % (rel, n),
                             "cls": "documented", "need": "mention", "title": title,
                             "evidence": "%s:%d %s" % (rel, n, title)})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
