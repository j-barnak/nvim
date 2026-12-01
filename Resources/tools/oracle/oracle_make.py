"""GNU Make oracle (make 4.4.1, the release :Docs' man page and the system
make document): from the source at the tag
  * functions        src/function.c function_table (FT_ENTRY)
  * directives       src/read.c conditional / definition keywords
  * special targets  the ".NAME" targets src/ looks up
  * special vars     the variables src/ defines or reads (MAKEFLAGS, .RECIPEPREFIX ...)
  * options          src/main.c switches[] long names
documented  = doc/make.texi names it (@item/@findex/@vindex/@cindex lines:
              need=def; elsewhere: need=mention)
source-only = the rest
Checked against `:DocsGrep make` (man make(1) + the Makefile tutorial):
:Docs has no copy of the GNU Make manual itself.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402  (texi_items)
import oracle_cutil as U  # noqa: E402

PROJECT = "make"
SCOPE = "make"
TAG = "4.4.1"
DIRECTIVES = ("ifdef", "ifndef", "ifeq", "ifneq", "else", "endif", "define", "endef", "undefine", "include",
              "-include", "sinclude", "override", "export", "unexport", "vpath", "private", "load", "-load")


def version():
    return TAG


def tree():
    return U.src_tree("make", "https://git.savannah.gnu.org/git/make.git", TAG, ["/src/", "/doc/"])


def extract(tree):
    src = os.path.join(tree, "src")
    rows = []
    fn = open(os.path.join(src, "function.c")).read()
    for m in re.finditer(r'FT_ENTRY \("([\w-]+)"', fn):
        rows.append({"name": m.group(1), "kind": "function", "where": "src/function.c function_table"})
    rd = open(os.path.join(src, "read.c")).read()
    for d in DIRECTIVES:
        if '"%s"' % d.lstrip("-") in rd or ('"%s' % d) in rd:
            rows.append({"name": d, "kind": "directive", "where": "src/read.c"})
    targets, vars_ = set(), set()
    for f in os.listdir(src):
        if not f.endswith(".c"):
            continue
        t = open(os.path.join(src, f), errors="replace").read()
        targets |= set(re.findall(r'"(\.[A-Z][A-Z_]+)"', t))
        vars_ |= set(re.findall(r'(?:define_variable_cstring|define_variable_global|lookup_variable)\s*\(\s*"([A-Z.][A-Z_.]+)"', t))
        vars_ |= set(re.findall(r'STRING_SIZE_TUPLE\s*\(\s*"([A-Z.][A-Z_.]+)"\)', t))
    for t_ in sorted(targets - vars_):
        rows.append({"name": t_, "kind": "special-target", "where": "src/"})
    for v in sorted(vars_):
        rows.append({"name": v, "kind": "variable", "where": "src/"})
    mn = open(os.path.join(src, "main.c")).read()
    m = re.search(r"switches\[\]\s*=\s*\{(.*?)\n\s*\};", mn, re.S)
    for o in re.findall(r'"([a-z][\w-]+)",\s*\w+\s*\}', m.group(1)):
        rows.append({"name": "--" + o, "kind": "option", "where": "src/main.c switches"})
    return rows


def classify(rows, docs):
    items, words = B.texi_items([os.path.join(docs.tree, "doc", "make.texi")])
    for r in rows:
        nm = r["name"]
        if nm in items:
            r.update({"cls": "documented", "need": "def", "evidence": "doc/make.texi index entry"})
        elif nm in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "doc/make.texi"})
        else:
            r["cls"] = "source-only"
        if r["cls"] == "documented" and r["kind"] in ("function", "directive"):
            r["need"] = "mention"  # $(subst ...), ifeq (...): written inside text, not as a heading
    return rows


def expected_page(row):
    return None
