"""Rust crates oracle (chumsky by default; VARIANTS serde, dioxus): every
public item of the crate at the version docs.rs serves as "latest" (the
version :Docs' crate pickers browse: chumsky 0.14.2, serde 1.0.229,
dioxus 0.7.10), from rustdoc's machine-readable item list
docs.rs/<crate>/<ver>/<crate>/all.html (fetched once).
All documented (each has a rustdoc page). The crate picker's own item
list (data/crate-docs/<crate>/items.tsv) is compared too: "evidence" says
whether the item is listed there. :DocsGrep/:DocsSymbol use the entry's
set (chumsky: none - its pages are rendered live; serde/dioxus: their
frozen guides), need=mention.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

D = os.path.join(R.FETCH, "docsrs")
UNSCOPED_NOTE = "crate pages are rendered live from docs.rs when opened; only items.tsv (the picker list) is stored"


def _all(crate):
    f = os.path.join(D, crate + "-all.html")
    if not os.path.isfile(f):
        os.makedirs(D, exist_ok=True)
        subprocess.run(["curl", "-fsSL", "-o", f, "https://docs.rs/%s/latest/%s/all.html" % (crate, crate)],
                       check=True, timeout=120)
    return f


def _ver(crate):
    m = re.search(r'<span class="version">([^<]+)', open(_all(crate), encoding="utf-8").read())
    return m.group(1) if m else "?"


def make_extract(crate):
    def extract(tree):
        t = open(_all(crate), encoding="utf-8").read()
        listed = set()
        it = os.path.join(R.DATA, "crate-docs", crate, "items.tsv")
        if os.path.isfile(it):
            for l in open(it, encoding="utf-8"):
                f = l.rstrip("\n").split("\t")
                if len(f) >= 3:
                    listed.add(f[2])
        rows = []
        for sec, body in re.findall(r'<h3 id="([\w-]+)"[^>]*>.*?</h3>\s*<ul class="all-items">(.*?)</ul>', t, re.S):
            for href, text in re.findall(r'<li><a href="([^"]+)">(.*?)</a></li>', body):
                text = re.sub(r"<[^>]+>", "", text)
                short = text.split("::")[-1]
                rows.append({"name": short, "kind": "rust:" + sec, "where": "%s::%s (%s)" % (crate, text, href),
                             "cls": "documented", "need": "mention", "member": True,
                             "evidence": ("in the crate picker" if href in listed else "NOT in the crate picker items.tsv")})
        return rows
    return extract


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


PROJECT = "chumsky"
SCOPE = "chumsky"
extract = make_extract("chumsky")


def version():
    return "chumsky " + _ver("chumsky")


def tree():
    return D


def VARIANTS():
    return [R.variant("serde", "serde-guide", "serde " + _ver("serde"), D, make_extract("serde"), classify, expected_page),
            R.variant("dioxus", "dioxus-guide", "dioxus " + _ver("dioxus"), D, make_extract("dioxus"), classify, expected_page)]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["crates"] + sys.argv[1:]))
