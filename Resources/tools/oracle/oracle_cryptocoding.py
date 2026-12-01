"""Cryptocoding oracle: every rule of veorq/cryptocoding (README.md at
master: each "## <rule>" heading - "Compare secret strings in constant
time", "Avoid branchings controlled by secret data", ...).
All documented: the rule must be the first :DocsFile cryptocoding row and
its heading found by :DocsGrep cryptocoding (need=def).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cryptocoding"
SCOPE = "cryptocoding"


def version():
    return "cryptocoding@" + R.git_ref(tree())


def tree():
    return R.tree_at("cryptocoding", "https://github.com/veorq/cryptocoding", "master", ["/README.md"])


def extract(tree):
    rows = []
    for n, line in enumerate(open(os.path.join(tree, "README.md"), encoding="utf-8"), 1):
        m = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if m and m.group(2).lower() not in ("cryptocoding",):
            lvl = len(m.group(1))
            rows.append({"name": m.group(2).strip(), "kind": "rule" if lvl == 2 else "h%d" % lvl,
                         "where": "README.md:%d" % n, "cls": "documented", "need": "def",
                         **({"file": m.group(2).strip()} if lvl == 2 else {})})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
