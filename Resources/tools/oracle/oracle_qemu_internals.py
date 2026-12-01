"""QEMU Internals oracle (the Airbus Seclab "A deep dive into QEMU" blog,
:Docs qemu-internals): the reviewer's ground truth built from the upstream
raw HTML (Resources/tools/tests/fixtures/book_qemu_internals/truth.json:
every article with its headings, code blocks and inline code).
  article   the article title: first :DocsFile qemu-internals row, its
            heading found by :DocsGrep (need=def)
  heading   every heading of every article (need=def, member)
  code      the first line of every code block (need=mention, member)
  term      every inline code span used as a term (need=mention, member)
All documented (they are the articles' own text).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "qemu-internals"
SCOPE = "qemu-internals"
TRUTH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures",
                     "book_qemu_internals", "truth.json")


def version():
    import re
    m = re.search(r"fetched (\S+?);", json.load(open(TRUTH))["source"])
    return "qemu_blog fetched " + (m.group(1) if m else "unknown")


def tree():
    return os.path.dirname(TRUTH)


def extract(tree):
    t = json.load(open(os.path.join(tree, "truth.json")))
    rows, seen = [], set()

    def add(name, kind, where, **kw):
        name = (name or "").strip()
        if "\n" in name:
            return   # a multi-line code span is a code block's text, not a term
        if len(name) < 3 or (kind, name) in seen:
            return
        seen.add((kind, name))
        r = {"name": name, "kind": kind, "where": where, "cls": "documented"}
        r.update(kw)
        rows.append(r)

    for a in t["articles"]:
        w = a["url"]
        add(a["title"], "article", w, need="def", file=a["title"], evidence="truth.json")
        for h in a.get("headings", []):
            add(h[1], "heading", w, need="def", member=True)
        for c in a.get("code", []):
            first = next((l.strip() for l in c[1].split("\n") if l.strip()), "")
            add(first[:80], "code", w, need="mention", member=True)
        for ic in a.get("inline_code", []):
            add(ic, "term", w, need="mention", member=True)
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
