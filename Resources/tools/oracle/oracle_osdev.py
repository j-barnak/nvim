"""OSDev wiki oracle: every article the wiki's own main indexes link to
(Expanded_Main_Page and Categorized_Main_Page: the wiki's table of contents
by topic group), read from those two pages as :Docs froze them (the wiki
answers automated requests with 403, so Special:AllPages / api.php cannot
be fetched). Namespaced links (Category:, Special:, File:) are left out.
All documented: the article must be in the set (the first :DocsFile osdev
row by its title) and its title heading found by :DocsGrep osdev.
"""
import hashlib
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "osdev"
SCOPE = "osdev"
INDEXES = ("https://wiki.osdev.org/Expanded_Main_Page", "https://wiki.osdev.org/Categorized_Main_Page")


def version():
    return "wiki.osdev.org (frozen main indexes)"


def tree():
    return os.path.join(R.FROZEN, ".webcache")


def extract(tree):
    rows, seen = [], set()
    for u in INDEXES:
        f = os.path.join(tree, hashlib.sha256(u.encode()).hexdigest() + ".txt")
        t = open(f, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"\[([^\]]+)\]\((https://wiki\.osdev\.org/((?:[^()#\s]|\([^()\s]*\))+))", t):
            page = urllib.parse.unquote(m.group(3))
            if ":" in page or page.endswith(".html") or page in seen or page in ("Main_Page", "Expanded_Main_Page", "Categorized_Main_Page"):
                continue
            seen.add(page)
            title = page.replace("_", " ")
            rows.append({"name": title, "kind": "article", "where": "%s -> %s" % (u.rsplit("/", 1)[1], page),
                         "cls": "documented", "need": "def", "file": title, "url": "https://wiki.osdev.org/" + page,
                         "evidence": m.group(2)})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return re.escape(hashlib.sha256(row["url"].encode()).hexdigest())


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
