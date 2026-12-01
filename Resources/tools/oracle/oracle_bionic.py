"""Android bionic oracle: every symbol libc exports (libc/libc.map.txt: the
version script with each symbol's API level) at the bionic commit :Docs
android shows (aosp-mirror/platform_bionic 731631f, data/android/master),
checked against the bionic docs on disk (docs/*.md, the NDK changes
document, linker/README.md).
documented = the bionic docs name it (status.md lists what each API level
added; fdsan.md, mte.md ... describe their APIs); source-only = only the
version script has it (reported with its line).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "android"
SCOPE = "android"
DOCS = os.path.join(R.DATA, "android", "master")
SHA = "731631f300090436d7f5df80d50b6275c8c60a93"


def version():
    return "bionic@" + SHA[:7]


def tree():
    return os.path.join(R.FETCH, "bionic-main")


def extract(tree):
    text = ""
    for p in glob.glob(os.path.join(DOCS, "**", "*.md"), recursive=True):
        text += open(p, encoding="utf-8", errors="replace").read() + "\n"
    words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))
    rows, seen = [], set()
    for n, line in enumerate(open(os.path.join(tree, "libc", "libc.map.txt"), encoding="utf-8"), 1):
        m = re.match(r"^\s+([A-Za-z_][A-Za-z0-9_]*);(.*)$", line)
        if not m or m.group(1) in seen:
            continue
        s = m.group(1)
        seen.add(s)
        doc = s in words
        rows.append({"name": s, "kind": "libc-symbol", "where": "libc/libc.map.txt:%d%s" % (n, m.group(2).strip()[:40]),
                     "cls": "documented" if doc else "source-only", "need": "mention", "member": True,
                     "evidence": "named in the bionic docs" if doc else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
