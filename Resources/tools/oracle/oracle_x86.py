"""x86 instruction reference oracle: every mnemonic of felixcloutier.com/x86
(the index the frozen x86-insns pages come from: Core, SGX, SMX, VMX and
Xeon Phi instructions, fetched once into the oracle checkout dir).
All documented: the mnemonic's page must be the first :DocsFile x86-insns
row ("MNEMONIC — summary") and :DocsGrep x86-insns must reach its heading
(need=def).
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "x86-insns"
SCOPE = "x86-insns"


def tree():
    d = os.path.join(R.FETCH, "felixcloutier-x86")
    if not os.path.isfile(os.path.join(d, "index.html")):
        os.makedirs(d, exist_ok=True)
        subprocess.run(["curl", "-fsSL", "-o", os.path.join(d, "index.html"), "https://www.felixcloutier.com/x86/"],
                       check=True, timeout=120)
    return d


def version():
    return "felixcloutier.com/x86 index (fetched %s)" % __import__("time").strftime(
        "%Y-%m-%d", __import__("time").localtime(os.path.getmtime(os.path.join(tree(), "index.html"))))


def extract(tree):
    t = open(os.path.join(tree, "index.html"), encoding="utf-8").read()
    rows, seen = [], set()
    for part in re.split(r"<h2[^>]*>", t)[1:]:
        group = re.sub(r"<.*", "", part, flags=re.S).strip()
        for href, mn, summ in re.findall(r"<tr><td><a href='([^']+)'>(.*?)</a></td><td>(.*?)</td></tr>", part):
            mn = re.sub(r"<[^>]+>", "", mn)
            if (mn, href) in seen:
                continue
            seen.add((mn, href))
            rows.append({"name": mn, "kind": "insn:" + group.split()[0], "where": href, "cls": "documented",
                         "need": "def", "file": "%s — " % mn, "file_query": mn, "summary": re.sub(r"<[^>]+>", "", summ),
                         "evidence": "felixcloutier index %s" % group})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
