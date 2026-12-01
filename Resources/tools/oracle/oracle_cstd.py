"""C standard draft oracle: every numbered section and annex of the C23
draft :Docs cstd shows (ISO/IEC 9899:2024 working draft), from the draft's
own table of contents (the "Contents" of its front matter, the list the
document itself declares). WG14 publishes the drafts as PDF only, so the
ToC is the machine-readable list.
Each section title must be found in the clause it belongs to
(need=mention: the heading line of a PDF-derived text page).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cstd"
SCOPE = "cstd"
DRAFT = os.path.join(R.DATA, "std", "c-draft")


def version():
    return "ISO-IEC 9899-2024 draft"


def tree():
    return DRAFT


def extract(tree):
    files = sorted(os.path.basename(f) for f in glob.glob(os.path.join(tree, "*.txt")))
    fm = os.path.join(tree, files[0])
    rows, seen = [], set()
    for n, line in enumerate(open(fm, encoding="utf-8", errors="replace"), 1):
        m = re.match(r"^\s*((?:Annex )?[A-Z0-9]+(?:\.\d+)*)\s+(.+?)\s*(?:\.\s?){3,}\s*[0-9ivxlc]+\s*$", line) or \
            re.match(r"^\s*((?:Annex )?[A-Z0-9]+(?:\.\d+)*)\s+(.+?)\s{3,}[0-9ivxlc]+\s*$", line)
        if not m:
            continue
        num, title = m.group(1), re.sub(r"\s+", " ", m.group(2)).strip(" .")
        if (num, title) in seen or not re.search(r"[A-Za-z]", title):
            continue
        seen.add((num, title))
        top = num.split(".")[0].replace("Annex ", "")
        f = next((x for x in files if re.match(r"\d+ (Annex )?%s\b" % re.escape(top), x)), "")
        rows.append({"name": title, "kind": "section", "where": "Contents: %s %s" % (num, title),
                     "cls": "documented", "need": "mention", "num": num, "clause_file": f,
                     "evidence": "front matter line %d" % n})
    # the Contents stops at three levels; the fourth ("7.23.6.1 The fprintf
    # function") is listed from the clauses' own numbered heading lines
    for f in files[1:]:
        for n, line in enumerate(open(os.path.join(tree, f), encoding="utf-8", errors="replace"), 1):
            m = re.match(r"^\s{2,8}(\d+(?:\.\d+){3,})\s+([A-Z_a-z][^.]{2,80}?)\s*$", line)
            if not m:
                continue
            num, title = m.group(1), re.sub(r"\s+", " ", m.group(2))
            if (num, title) in seen:
                continue
            seen.add((num, title))
            rows.append({"name": title, "kind": "subsection", "where": "%s:%d %s" % (f, n, num),
                         "cls": "documented", "need": "mention", "num": num, "clause_file": f,
                         "evidence": "numbered heading %s" % num})
    return rows


def classify(rows, docs):
    # a title used by several sections ("General", "Description") is found
    # by browsing its clause, not by typing it: any rank in that clause counts
    import collections
    n = collections.Counter(r["name"] for r in rows)
    for r in rows:
        if n[r["name"]] > 1:
            r["member"] = True
    return rows


def expected_page(row):
    return re.escape(row["clause_file"]) if row.get("clause_file") else None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
