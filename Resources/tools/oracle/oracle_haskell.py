"""Haskell oracle: every export of `base` (4.22.0.0, the version Hackage
serves as current, which Hoogle indexes), from Haddock's machine-readable
Hoogle database for the package (hackage.haskell.org/package/base/docs/
base.txt: one declaration per line under its "module" line).
Every entry is a Haddock-documented export.
:Docs haskell is a live Hoogle query box: nothing is stored, so
:DocsGrep / :DocsSymbol / :DocsFile haskell have no set to search.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "haskell"
SCOPE = "haskell"
UNSCOPED_NOTE = "the entry is a live Hoogle search (hoogle.haskell.org JSON), nothing is stored offline"


def tree():
    d = os.path.join(R.FETCH, "hoogle-base")
    f = os.path.join(d, "base.txt")
    if not os.path.isfile(f):
        os.makedirs(d, exist_ok=True)
        subprocess.run(["curl", "-fsSL", "-o", f, "https://hackage.haskell.org/package/base/docs/base.txt"],
                       check=True, timeout=120)
    return d


def version():
    for l in open(os.path.join(tree(), "base.txt"), encoding="utf-8"):
        if l.startswith("@version"):
            return "base " + l.split()[1]
    return "?"


def extract(tree):
    rows, mod = [], None
    for n, line in enumerate(open(os.path.join(tree, "base.txt"), encoding="utf-8"), 1):
        if line.startswith("--") or not line.strip() or line.startswith("@"):
            continue
        m = re.match(r"^module\s+(\S+)", line)
        if m:
            mod = m.group(1)
            rows.append({"name": mod, "kind": "hs:module", "where": "base.txt:%d" % n, "cls": "documented",
                         "need": "def"})
            continue
        m = re.match(r"^(?:data|newtype|type family|type|class)\s+(?:\([^)]*\)\s*=>\s*)?([A-Z][\w']*)", line) or \
            re.match(r"^\(?([^\s()]+)\)?\s+::", line) or re.match(r"^pattern\s+([A-Z][\w']*)", line)
        if m and mod:
            rows.append({"name": m.group(1), "kind": "hs:export", "where": "base.txt:%d %s" % (n, mod),
                         "cls": "documented", "need": "def", "module": mod})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
