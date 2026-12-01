"""Valgrind oracle (VALGRIND_3_26_0: the current release, which the frozen
valgrind.org manual documents): from the source at the tag
  * tools            the tool directories (memcheck, cachegrind, callgrind,
                     helgrind, drd, massif, dhat, lackey, none, exp-bbv)
  * options          every --option the command-line parsers accept
                     (VG_*_CLO / VG_STREQ / VG_STRINDEX ... in coregrind/m_main.c,
                     the tools' *_main.c, callgrind/clo.c)
  * client requests  VALGRIND_* / RUNNING_ON_VALGRIND macros of the public
                     headers (valgrind.h, memcheck.h, callgrind.h,
                     helgrind.h, drd.h, cachegrind.h, dhat.h)
documented  = the DocBook manual (docs/xml/*.xml, <tool>/docs/*.xml) names it
              (an <option> / <varlistentry> / <function> entry: need=def;
              elsewhere: need=mention)
source-only = the rest
Checked against `:DocsGrep valgrind` (manual + FAQ + quick start).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "valgrind"
SCOPE = "valgrind"
TAG = "VALGRIND_3_26_0"
TOOLS = ("memcheck", "cachegrind", "callgrind", "helgrind", "drd", "massif", "dhat", "lackey", "none", "exp-bbv")
HEADERS = ("include/valgrind.h", "memcheck/memcheck.h", "callgrind/callgrind.h", "helgrind/helgrind.h",
           "drd/drd.h", "cachegrind/cachegrind.h", "dhat/dhat.h")


def version():
    return "3.26.0"


def tree():
    return U.src_tree("valgrind", "https://sourceware.org/git/valgrind.git", TAG,
                      ["/coregrind/m_main.c", "/*/*_main.c", "/*/docs/", "/docs/xml/", "/callgrind/clo.c", "/*/*.h"])


def extract(tree):
    rows, seen = [], set()
    for t in TOOLS:
        rows.append({"name": t, "kind": "tool", "where": t + "/"})
    files = [os.path.join(tree, "coregrind", "m_main.c"), os.path.join(tree, "callgrind", "clo.c")] + \
        glob.glob(os.path.join(tree, "*", "*_main.c"))
    for f in files:
        if not os.path.exists(f):
            continue
        txt = open(f, errors="replace").read()
        rel = os.path.relpath(f, tree)
        for m in re.finditer(r'(?:VG_\w+_CLO\w*|VG_STREQ\w*|VG_STRINDEX|VG_STREQN|VG_USERREQ\w*|VG_(?:B?U?INT|DBL|XACT|BHEX|STR|BOOL|BINT|BUINT)_CLOM?)'
                             r'\s*\([^"]*"(--[\w-]+)', txt):
            nm = m.group(1)
            if nm in seen:
                continue
            seen.add(nm)
            rows.append({"name": nm, "kind": "option", "where": "%s:%d" % (rel, txt[:m.start()].count("\n") + 1)})
    for h in HEADERS:
        p = os.path.join(tree, h)
        if not os.path.exists(p):
            continue
        txt = open(p, errors="replace").read()
        for m in re.finditer(r"^#\s*define\s+((?:VALGRIND|RUNNING_ON_VALGRIND|CALLGRIND|DRD|ANNOTATE|HG|CACHEGRIND|DHAT)\w*)",
                             txt, re.M):
            nm = m.group(1)
            if nm in seen or nm.endswith("_H") or "__" in nm:
                continue
            seen.add(nm)
            rows.append({"name": nm, "kind": "client-request", "where": "%s:%d" % (h, txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    xml = []
    for f in glob.glob(os.path.join(docs.tree, "docs", "xml", "*.xml")) + \
            glob.glob(os.path.join(docs.tree, "*", "docs", "*.xml")):
        xml.append(open(f, errors="replace").read())
    xml = re.sub(r"<!--.*?-->", "", "\n".join(xml), flags=re.S)
    defs = set()
    # a definition = an option in a <varlistentry><term> (the option tables)
    for t in re.findall(r"<term>(.*?)</term>", xml, re.S):
        for m in re.finditer(r"<option>(?:<!\[CDATA\[)?\s*(--[\w-]+)", t):
            defs.add(m.group(1))
    words = set(re.findall(r"--?[\w-]+|[A-Za-z_][\w-]*", xml))
    for r in rows:
        nm = r["name"]
        if r["kind"] == "tool":
            r.update({"cls": "documented", "need": "mention", "evidence": "manual"})
        elif nm in defs and r["kind"] == "option":
            r.update({"cls": "documented", "need": "def", "evidence": "DocBook <option>/<function>"})
        elif nm in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "DocBook manual"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
