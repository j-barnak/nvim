""""Tame The QEMU" oracle (Cauquil, SSTIC 2024; the Books entry
tame-the-qemu-sstic-2024): the reviewer's ground truth from the upstream PDF
(Resources/tools/tests/fixtures/book_tame_qemu/truth.json).
  heading    every numbered section title (need=def: a heading)
  listing    every listing's caption and its first code line (need=mention)
  reference  every bibliography URL (need=mention)
  term       every inline code span (need=mention, member)
All documented (the paper's own text).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "tame-the-qemu"
SCOPE = "tame-the-qemu-sstic-2024"
TRUTH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures",
                     "book_tame_qemu", "truth.json")


def version():
    return "SSTIC 2024 PDF"


def tree():
    return os.path.dirname(TRUTH)


def extract(tree):
    t = json.load(open(os.path.join(tree, "truth.json")))
    rows, seen = [], set()

    def add(name, kind, where, **kw):
        name = (name or "").strip()
        if len(name) < 3 or (kind, name) in seen:
            return
        seen.add((kind, name))
        r = {"name": name, "kind": kind, "where": where, "cls": "documented"}
        r.update(kw)
        rows.append(r)

    for h in t["headings"]:
        add(h["title"], "heading", "page %s, %s" % (h.get("page"), h.get("number")), need="def")
    for l in t["listings"]:
        add(l.get("caption_md") or l.get("caption"), "listing-caption", "listing %s p.%s" % (l["n"], l.get("page")),
            need="mention", member=True)
        first = next((x.strip() for x in l.get("lines", []) if x.strip()), "")
        add(first[:80], "listing-code", "listing %s p.%s" % (l["n"], l.get("page")), need="mention", member=True)
    for k, url in t.get("references", {}).items():
        add(url, "reference", "[%s]" % k, need="mention", member=True)
    for ic in t.get("inline_code", []):
        add(ic, "term", "inline code", need="mention", member=True)
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
