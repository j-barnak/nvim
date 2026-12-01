"""PE/COFF oracle: every IMAGE_* constant and structure name the PE Format
specification defines (desktop-src/Debug/pe-format.md in MicrosoftDocs
win32 at the commit :Docs pe holds: the spec itself is that page; names are
read with markdown escapes removed, IMAGE\\_FILE\\_MACHINE\\_AMD64 ->
IMAGE_FILE_MACHINE_AMD64). All documented: :DocsGrep pe <name> must show
the spec's row for it (need=mention: they live in tables).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "pe"
SCOPE = "pe"
TREE = os.path.join(R.DATA, "pe", "master")
SPEC = os.path.join("desktop-src", "Debug", "pe-format.md")


def version():
    return "win32@" + R.git_ref(TREE)


def tree():
    return TREE


def extract(tree):
    rows, seen = [], set()
    for n, line in enumerate(open(os.path.join(tree, SPEC), encoding="utf-8", errors="replace"), 1):
        for nm in re.findall(r"IMAGE(?:\\?_[A-Z0-9]+)+", line):
            nm = nm.replace("\\_", "_")
            if nm in seen or nm.endswith("_"):
                continue
            seen.add(nm)
            rows.append({"name": nm, "kind": "pe:constant", "where": "%s:%d" % (SPEC, n), "cls": "documented",
                         "need": "mention", "member": True, "evidence": "%s:%d" % (SPEC, n)})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"pe-format\.md"


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
