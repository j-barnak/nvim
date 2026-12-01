"""cppreference oracle: every name of the C and C++ standard libraries that
cppreference documents, from cppreference-doc's machine-readable indexes
(index-functions-cpp.xml, index-functions-c.xml: the lists the offline
archive's search and devhelp/qch indexes are generated from) at the
cppreference-doc master the oracle checked out.
Every entry names its page, so every one is documented:
  top-level names ("std::vector", "printf"): a heading/definition row within
      the first rows, on its own page; the :DocsFile cppreference row first
  members ("push_back" of std::vector): looked up through the class
      (member: any rank)
"""
import hashlib
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cppreference"
SCOPE = "cppreference"
BASE = "https://en.cppreference.com/w/"


def version():
    return "cppreference-doc@" + R.git_ref(tree())


def tree():
    return R.tree_at("cppreference-doc", "https://github.com/p12tic/cppreference-doc", "master",
                     ["/index-functions-cpp.xml", "/index-functions-c.xml"])


def _cf(link):
    return hashlib.sha256((BASE + link + ".html").encode()).hexdigest()


def extract(tree):
    rows = []
    for fname, lang in (("index-functions-cpp.xml", "c++"), ("index-functions-c.xml", "c")):
        root = ET.parse(os.path.join(tree, fname)).getroot()
        for el in root:
            name, link = el.get("name"), el.get("link")
            if not name or link is None:
                continue
            # "std::experimental::promise (Concurrency TS)": the index's
            # disambiguation note is not part of the name
            name = re.sub(r"\s*\([^)]*\)\s*$", "", name)
            own = link.rsplit("/", 1)[-1] == name.split("::")[-1]
            rows.append({"name": name, "kind": "%s:%s" % (lang, el.tag), "where": "%s %s" % (fname, link),
                         "cls": "documented", "need": "def", "cf": _cf(link), "link": link,
                         "file": name if own and el.tag in ("class", "function", "enum", "typedef", "const") else "",
                         "evidence": BASE + link})
            for m in el:
                mn = m.get("name")
                if not mn:
                    continue
                ml = m.get("link") or mn
                full = link + "/" + ml if not ml.startswith(("cpp/", "c/")) else ml
                rows.append({"name": mn, "kind": "%s:member" % lang, "where": "%s %s (%s)" % (fname, full, name),
                             "cls": "documented", "need": "def", "member": True, "cf": _cf(full), "link": full,
                             "evidence": BASE + full, "note": "member of " + name})
    return rows


def classify(rows, docs):
    for r in rows:
        if not r.get("file"):
            r.pop("file", None)
    return rows


def expected_page(row):
    return re.escape(row["cf"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
