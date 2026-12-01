"""WDK DDI oracle: every reference page of MicrosoftDocs/windows-driver-docs-ddi
at the commit :Docs keeps (data/wdkddi/master/wdk-ddi-src/content), by its
front-matter UID and the DDI name its title starts with (IoCreateDevice,
WDF_DRIVER_CONFIG, IOCTL_...). All documented: :DocsGrep windriver <name>
(the Windows Driver entry: WDK guides + DDI reference) must reach the
page's title heading (need=def); the :DocsSymbol windriver row first (api).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "wdkddi"
SCOPE = "windriver"
TREE = os.path.join(R.DATA, "wdkddi", "master")


def version():
    return "wdk-ddi@" + R.git_ref(TREE)


def tree():
    return TREE


def extract(tree):
    rows = R.ms_docs_rows(os.path.join(tree, "wdk-ddi-src", "content"), "wdk-ddi-src/content/")
    for r in rows:
        r["api"] = True
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return "/" + re.escape(row["page"]) + r"(\t|$)"


PARTS = 2


def _part(i):
    def extract_part(tree):
        return [r for k, r in enumerate(extract(tree)) if k % PARTS == i]
    return extract_part


def VARIANTS():
    """The same names split in PARTS shares (every k-th page), so several
    runners can check them at once; run with --skip wdkddi to use only these."""
    return [R.variant("wdkddi-part%d" % (i + 1), SCOPE, version, tree, _part(i), classify, expected_page)
            for i in range(PARTS)]


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
