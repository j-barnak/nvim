"""Rust Reference oracle: every rule identifier (the `r[rule.id]` markers
the Reference's test-suite and rustc link to) in rust-lang/reference at the
commit :Docs reads (data/rust/reference, browsed live from its src/):
source-derived (the markers are the Reference source's own rule ids).
That clone is a88e9b8 (2026-10-06), 20 commits ahead of e24eecf9, the
commit rust 1.100.1 pins as src/doc/reference (checked 2026-12-01 with
GitHub's compare API); the oracle checks what :Docs shows.
All documented: the page that carries the marker must be the row
(need=mention: the id appears there; any :DocsGrep rust row naming it on
that page counts) within the first rows.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "rust-reference"
SCOPE = "rust"
TREE = os.path.join(R.DATA, "rust", "reference")


def version():
    return R.git_ref(TREE)


def tree():
    return TREE


def extract(tree):
    rows = []
    src = os.path.join(tree, "src")
    for path in sorted(glob.glob(os.path.join(src, "**", "*.md"), recursive=True)):
        rel = os.path.relpath(path, src)
        for n, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
            m = re.match(r"^r\[([^\]]+)\]\s*$", line)
            if m:
                rows.append({"name": m.group(1), "kind": "rule", "where": "src/%s:%d" % (rel, n),
                             "cls": "documented", "need": "mention", "page": rel,
                             "evidence": "src/%s:%d" % (rel, n)})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return "/src/" + re.escape(row["page"]) + r"(\t|$)"


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
