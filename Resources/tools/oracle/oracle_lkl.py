"""LKL oracle: every public function, type and macro of the Linux Kernel
Library's API (tools/lkl/include/lkl.h and lkl_host.h in lkl/linux at
master, the tree :Docs lkl's "API, source" rows open), documented = a
doc comment (/** ...) stands before it. Found by :DocsGrep lkl (the LKL
articles and API pages; need=mention).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "lkl"
SCOPE = "lkl"


def version():
    return "lkl/linux@" + R.git_ref(tree())


def tree():
    return R.tree_at("lkl", "https://github.com/lkl/linux", "master",
                     ["/tools/lkl/include/", "/Documentation/lkl.txt", "/tools/lkl/README.md", "/Documentation/virt/"])


def extract(tree):
    rows = R.header_rows(os.path.join(tree, "tools", "lkl", "include"), ("lkl.h", "lkl_host.h"),
                         prefix=r"(lkl_|LKL_)")
    for r in rows:
        r["need"] = "mention"
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
