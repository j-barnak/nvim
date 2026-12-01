"""GCC oracle (GCC 16.2.0: the manual :Docs froze is gcc.gnu.org/onlinedocs/gcc-16.2.0):
from the source at releases/gcc-16.2.0
  * options     every option record of gcc/common.opt, gcc/c-family/c.opt,
                gcc/config/i386/i386.opt (+ the other i386 .opt files)
  * params      gcc/params.opt (`--param NAME=`)
  * attributes  the c-family attribute tables (c-attribs.cc) + i386 ones
  * builtins    gcc/builtins.def (+ sync / omp builtins.def) names
documented  = options/params: an @item/@opindex/@itemx line of gcc/doc/*.texi
              names it, unless the record is `Undocumented` (need=def: the
              manual's option list defines `-name`);
              attributes / builtins: named in gcc/doc/extend.texi (need=mention)
source-only = an Undocumented option record, or never named by gcc/doc
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402
import oracle_cutil as U  # noqa: E402

PROJECT = "gcc"
SCOPE = "gcc"
TAG = "releases/gcc-16.2.0"
SKIP_RECORDS = ("Variable", "TargetVariable", "TargetSave", "HeaderInclude", "SourceInclude", "Language",
                "Enum", "EnumValue", "TargetHeaderInclude", "Mask", "InverseMask", "Name", "EnumBitSet",
                "TargetSourceInclude")


def version():
    return "16.2.0"


def tree():
    return U.src_tree("gcc", "https://github.com/gcc-mirror/gcc", TAG,
                      ["/gcc/*.opt", "/gcc/c-family/*.opt", "/gcc/config/i386/*.opt", "/gcc/builtins.def",
                       "/gcc/c-family/c-attribs.cc", "/gcc/doc/", "/gcc/sync-builtins.def", "/gcc/omp-builtins.def",
                       "/gcc/config/i386/i386-options.cc", "/gcc/attribs.cc", "/gcc/params.opt"])


def opt_records(path):
    """[(name, props, help, line)] of a .opt file."""
    recs = []
    cur, start = [], 0
    lines = open(path, errors="replace").read().split("\n")
    for i, ln in enumerate(lines + [""]):
        if ln.startswith(";"):
            continue
        if not ln.strip():
            if cur:
                recs.append((cur[0].strip(), cur[1] if len(cur) > 1 else "", " ".join(cur[2:]), start + 1))
            cur = []
            continue
        if not cur:
            start = i
        cur.append(ln)
    return recs


def extract(tree):
    g = os.path.join(tree, "gcc")
    rows = []
    files = [os.path.join(g, "common.opt"), os.path.join(g, "c-family", "c.opt")] + \
        sorted(glob.glob(os.path.join(g, "config", "i386", "*.opt")))
    for f in files:
        for name, props, hlp, ln in opt_records(f):
            if name in SKIP_RECORDS or " " in name or name.startswith("#"):
                continue
            if "Alias(" in props and "Undocumented" in props:
                continue
            rows.append({"name": "-" + name, "kind": "option", "where": "%s:%d" % (os.path.relpath(f, tree), ln),
                         "undoc": "Undocumented" in props, "props": props[:80]})
    for name, props, hlp, ln in opt_records(os.path.join(g, "params.opt")):
        if name.startswith("-param="):
            nm = name[len("-param="):].rstrip("=")
            rows.append({"name": nm, "kind": "param", "where": "gcc/params.opt:%d" % ln,
                         "undoc": "Undocumented" in props})
    for f in ("c-family/c-attribs.cc", "config/i386/i386-options.cc"):
        txt = open(os.path.join(g, f), errors="replace").read()
        for m in re.finditer(r'^\s*\{\s*"([a-z_][\w]*)",\s*-?\d+,\s*-?\d+,', txt, re.M):
            nm = m.group(1)
            if nm.startswith("*") or " " in nm:
                continue
            ln = txt[:m.start()].count("\n") + 1
            rows.append({"name": nm, "kind": "attribute", "where": "gcc/%s:%d" % (f, ln)})
    for f in ("builtins.def", "sync-builtins.def", "omp-builtins.def"):
        txt = open(os.path.join(g, f), errors="replace").read()
        for m in re.finditer(r'^DEF_\w+\s*\(\s*\w+,\s*"(\w+)"', txt, re.M):
            nm = m.group(1)
            ln = txt[:m.start()].count("\n") + 1
            if f == "builtins.def" and not nm.startswith("__builtin_"):
                nm = "__builtin_" + nm
            rows.append({"name": nm, "kind": "builtin", "where": "gcc/%s:%d" % (f, ln)})
    return rows


def classify(rows, docs):
    d = os.path.join(docs.tree, "gcc", "doc")
    items = set()
    allw = set()
    for f in glob.glob(os.path.join(d, "*.texi")):
        txt = B.texi_clean(open(f, errors="replace").read())
        for m in re.finditer(r"^@(?:item|itemx|opindex|gccoptlist|table|deftypefn\w*)\s+(.*)$", txt, re.M):
            for w in re.findall(r"-?-?[A-Za-z_][\w+=.,-]*", m.group(1)):
                items.add(w.rstrip("."))
        allw |= set(re.findall(r"[A-Za-z_][\w-]*=?", txt))
    prefixed = {}
    for w in items:
        prefixed.setdefault(w[:4], []).append(w)
    for r in rows:
        nm = r["name"]
        if r["kind"] == "option":
            bare = nm[1:]
            hit = nm in items or bare in items or nm.rstrip("=") in items or bare.rstrip("=") in items \
                or ("-" + nm) in items  # --name options
            if not hit and nm[-1:] in "=,-":
                stem = nm.rstrip(",")
                hit = any(w.startswith(stem) for w in prefixed.get(stem[:4], ()))
            if r.get("undoc"):
                r["cls"] = "source-only"
            elif hit:
                r.update({"cls": "documented", "need": "def", "evidence": "gcc/doc/*.texi @item/@opindex"})
                # (a joined option -foo= is looked up as -foo=, its manual entry is -foo=VALUE)
            else:
                r["cls"] = "source-only"
        elif r["kind"] == "param":
            if not r.get("undoc") and nm in items:
                r.update({"cls": "documented", "need": "def", "evidence": "invoke.texi --param list"})
            else:
                r["cls"] = "source-only"
        else:
            if nm in allw or (r["kind"] == "builtin" and nm in items):
                r.update({"cls": "documented", "need": "mention", "evidence": "gcc/doc/extend.texi"})
            else:
                r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
