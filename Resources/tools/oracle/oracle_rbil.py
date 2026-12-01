"""Ralf Brown's Interrupt List oracle: every function entry of every
interrupt :Docs rbil freezes ("Int 21/AH=0Eh - DOS 1+ - SELECT DEFAULT
DRIVE"), from the upstream per-interrupt index pages the set was built from
(ctyme.com/intr/int-XX.htm, raw HTML as fetched, in the docs-html cache).
All documented: the "Int XX/AH=..h" key must be shown on that interrupt's
page by :DocsGrep rbil (need=mention, member).
"""
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "rbil"
SCOPE = "rbil"
HTML = os.path.expanduser("~/.cache/nvim/docs-html")


def version():
    return "RBIL release 61 (ctyme.com HTML)"


def tree():
    return os.path.join(R.FROZEN, "rbil")


def _raw(url):
    h = hashlib.sha256(url.encode()).hexdigest()
    return os.path.join(HTML, h[:2], h)


def extract(tree):
    rows = []
    for line in open(os.path.join(tree, "index.tsv"), encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        url = f[-1]
        p = _raw(url)
        if not os.path.isfile(p):
            rows.append({"name": f[0], "kind": "interrupt", "where": url, "cls": "documented", "need": "def",
                         "note": "raw page not cached"})
            continue
        t = open(p, encoding="utf-8", errors="replace").read()
        rows.append({"name": f[0].split(" - ")[0], "query": f[0].split(" - ")[0], "kind": "interrupt", "where": url,
                     "cls": "documented", "need": "mention", "file": f[0].split(" - ")[0], "evidence": url})
        for key, title in re.findall(r"<b>(Int [0-9A-Fa-f]{2}[^<]*)</b></a>\s*-\s*([^<]+)<br>", t):
            rows.append({"name": key, "kind": "function", "where": url, "cls": "documented", "need": "mention",
                         "member": True, "title": title.strip(), "evidence": "%s: %s" % (url, title.strip()[:60])})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
