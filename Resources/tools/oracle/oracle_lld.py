"""lld (ELF) oracle (llvmorg-23.1.6): every option of lld/ELF/Options.td -
`def x: F<"name">` / J<"name="> / S<"name"> / Eq<"name"> (both name and
name=) / B<"name"> (and no-name) / BB<...> - the spelling ld.lld accepts
with "--".
documented  = lld/docs/ld.lld.1 (the man page) or lld/docs/*.rst names it
              (need=def when ld.lld.1 has an `.It Fl` entry for it,
              need=mention otherwise)
source-only = the rest
Checked against `:DocsGrep lld` (lld/docs of the llvm clone at the tag).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_clang as CL  # noqa: E402
import oracle_cutil as U  # noqa: E402

PROJECT = "lld"
SCOPE = "lld"


def version():
    return CL.TAG


def tree():
    return CL.tree()


def extract(tree):
    txt = open(os.path.join(tree, "lld", "ELF", "Options.td"), errors="replace").read()
    rows, seen = [], set()

    def add(nm, ln):
        if nm not in seen:
            seen.add(nm)
            rows.append({"name": "--" + nm, "kind": "option", "where": "lld/ELF/Options.td:%d" % ln, "bare": nm})

    for m in re.finditer(r"^\s*(def|defm)\s+\w*\s*:\s*(FF|JJ|F|J|S|Eq|EEq|B|BB|Flag|Joined|Separate|JoinedOrSeparate)\s*<"
                         r"\s*(?:\[[^\]]*\]\s*,\s*)?\"([\w.+-]+=?)\"", txt, re.M | re.S):
        kind, nm = m.group(2), m.group(3)
        ln = txt[:m.start()].count("\n") + 1
        add(nm.rstrip("="), ln)
        if kind == "B" or kind == "BB":
            add("no-" + nm, ln)
    return rows


def classify(rows, docs):
    man = open(os.path.join(docs.tree, "lld", "docs", "ld.lld.1"), errors="replace").read()
    items = set(re.findall(r"^\.It Fl (?:-)?([\w.+-]+)", man, re.M))
    for m in re.finditer(r"^\.It Fl .*$", man, re.M):
        items |= set(re.findall(r"(?:Fl -?)([\w.+-]+)", m.group(0)))
    words = U.doc_words([os.path.join(docs.tree, "lld", "docs")], (".rst", ".1", ".md"))
    for r in rows:
        b = r["bare"]
        if b in items or b.lstrip("-") in items:
            r.update({"cls": "documented", "need": "def", "evidence": "ld.lld.1 .It Fl"})
        elif r["name"] in words or b in words and len(b) > 3:
            r.update({"cls": "documented", "need": "mention", "evidence": "lld/docs"})
        else:
            r["cls"] = "source-only"
        r["match"] = b  # the man page spells --name and -name
    return rows


def expected_page(row):
    return r"lld/docs/"
