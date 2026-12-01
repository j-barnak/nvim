"""libbpf oracle: every exported symbol (src/libbpf.map, all LIBBPF_x.y
version nodes) plus the public names of the user-facing and BPF-side headers
(libbpf.h, bpf.h, btf.h, libbpf_common.h, libbpf_legacy.h, bpf_helpers.h,
bpf_tracing.h, bpf_core_read.h, bpf_endian.h, usdt.bpf.h), at the tag :Docs
shows (libbpf/v1.8.0: the clone carries the real src/ tree at that tag).

documented  = the declaration carries a doc comment in the header (the
              API reference is generated from these), or docs/*.rst names it
              (need=def for a doc comment: the api/<header>.md heading or the
              eBPF-docs page must define it; need=mention for rst prose)
source-only = exported / declared, never documented upstream
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "libbpf"
SCOPE = "libbpf"
DATA = os.path.expanduser("~/.local/share/nvim/docs")
API_MACROS = ("LIBBPF_API", "LIBBPF_DEPRECATED_SINCE", "LIBBPF_DEPRECATED", "LIBBPF_OPTS_RESET",
              "__weak", "__always_inline")
HEADERS = ("libbpf.h", "bpf.h", "btf.h", "libbpf_common.h", "libbpf_legacy.h", "bpf_helpers.h",
           "bpf_tracing.h", "bpf_core_read.h", "bpf_endian.h", "usdt.bpf.h", "skel_internal.h")


def version():
    vs = sorted(d for d in os.listdir(os.path.join(DATA, "libbpf")) if d.startswith("v"))
    return vs[-1]


def tree():
    return os.path.join(DATA, "libbpf", version())


def extract(tree):
    rows = []
    mp = os.path.join(tree, "src", "libbpf.map")
    with open(mp) as fh:
        node = None
        for n, ln in enumerate(fh, 1):
            m = re.match(r"^(LIBBPF_[\d.]+)\s*\{", ln)
            if m:
                node = m.group(1)
            m = re.match(r"^\s+([A-Za-z_]\w*);", ln)
            if m and m.group(1) not in ("global", "local"):
                rows.append({"name": m.group(1), "kind": "export", "where": "src/libbpf.map:%d %s" % (n, node)})
    exported = {r["name"] for r in rows}
    for h in HEADERS:
        for d in U.c_decls(os.path.join(tree, "src", h), API_MACROS):
            nm = d["name"]
            if nm.startswith("_") or nm.endswith("__last_field") or re.match(r"^__?[A-Z_]+_H$", nm):
                continue
            if d["kind"] == "macro" and nm.isupper() and nm.endswith("_H"):
                continue
            row = {"name": nm, "kind": d["kind"], "where": "src/%s:%d" % (h, d["line"]), "hdoc": d["doc"],
                   "header": h}
            if nm in exported:
                for r in rows:
                    if r["name"] == nm and r["kind"] == "export":
                        r.update({"hdoc": r.get("hdoc") or d["doc"], "header": h,
                                  "where": r["where"] + "; src/%s:%d" % (h, d["line"])})
                continue
            if d["kind"] == "function" and h not in ("bpf_helpers.h", "bpf_tracing.h", "bpf_core_read.h",
                                                       "bpf_endian.h", "usdt.bpf.h", "skel_internal.h"):
                continue  # a non-exported prototype in a userspace header (inline helpers are kept below)
            rows.append(row)
    return rows


def classify(rows, docs):
    rst = U.doc_words([os.path.join(docs.tree, "docs")], (".rst",))
    for r in rows:
        if r.get("hdoc"):
            r["cls"], r["need"], r["evidence"] = "documented", "def", "doc comment in " + r.get("header", "")
        elif r["name"] in rst:
            r["cls"], r["need"], r["evidence"] = "documented", "mention", "docs/*.rst"
        else:
            r["cls"] = "source-only"
        r["api"] = r["cls"] == "documented" and r.get("need") == "def"
    return rows


def expected_page(row):
    h = re.escape(row.get("header") or "libbpf.h")
    return r"libbpf/v[\d.]+/api/%s\.md|ebpf/master/docs/ebpf-library/libbpf/.*/%s\.md" % (h, re.escape(row["name"]))
