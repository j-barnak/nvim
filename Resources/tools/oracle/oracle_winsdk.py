"""Win32 API oracle: every reference page of MicrosoftDocs/sdk-api at the
commit :Docs winsdk holds (sdk-api-src/content/**/*.md), by its front-matter
UID (NF: functions, NS: structures, NE: enums, NC: callbacks, NN/NI/NL...:
interfaces, IOCTLs, classes) and the API name its title starts with.
All documented: :DocsGrep winsdk <name> must reach the page's title heading
(need=def) and the page must be the expected row.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "winsdk"
SCOPE = "winsdk"
TREE = os.path.join(R.DATA, "winsdk", "master")


def version():
    return "sdk-api@" + R.git_ref(TREE)


def tree():
    return TREE


def extract(tree):
    return R.ms_docs_rows(os.path.join(tree, "sdk-api-src", "content"), "sdk-api-src/content/")


def classify(rows, docs):
    return rows


def expected_page(row):
    return "/" + re.escape(row["page"]) + r"(\t|$)"


PARTS = 4


def _part(i):
    def extract_part(tree):
        return [r for k, r in enumerate(extract(tree)) if k % PARTS == i]
    return extract_part


def VARIANTS():
    """The same names split in PARTS shares (every k-th page), so several
    runners can check them at once; run with --skip winsdk to use only these."""
    return [R.variant("winsdk-part%d" % (i + 1), SCOPE, version, tree, _part(i), classify, expected_page)
            for i in range(PARTS)]


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
