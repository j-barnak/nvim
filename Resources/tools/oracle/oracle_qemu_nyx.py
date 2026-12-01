"""QEMU-Nyx oracle (nyx-fuzz/QEMU-Nyx qemu-nyx-4.2.0, the default branch:
the repository's v* tags are upstream QEMU's and carry no Nyx code): the
Nyx-specific interface of nyx/ -
  * hypercalls   every KVM_EXIT_KAFL_<X> the hypercall dispatcher handles,
                 named as the agent calls it, HYPERCALL_KAFL_<X>
  * device props the nyx interface device's DEFINE_PROP_* (workdir,
                 sharedir, bitmap_size, ip0_a ...)
  * env vars     getenv() names of nyx/
documented  = named by the Nyx documentation (the nyx-fuzz docs repo :Docs
              clones, QEMU-Nyx's README, the kAFL docs, libnyx's README):
              need=mention
source-only = the rest
Checked against `:DocsGrep nyx`.
"""
import glob
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "qemu_nyx"
SCOPE = "nyx"
FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")


def version():
    return "qemu-nyx-4.2.0"


def tree():
    return U.src_tree("qemu-nyx", "https://github.com/nyx-fuzz/QEMU-Nyx", "qemu-nyx-4.2.0", ["/nyx/", "/README*"])


def extract(tree):
    rows, seen = [], set()

    def add(nm, kind, where):
        if nm not in seen:
            seen.add(nm)
            rows.append({"name": nm, "kind": kind, "where": where})

    for f in U.walk(os.path.join(tree, "nyx"), (".c", ".h")):
        rel = os.path.relpath(f, tree)
        txt = open(f, errors="replace").read()
        for m in re.finditer(r"KVM_EXIT_KAFL_([A-Z0-9_]+)", txt):
            add("HYPERCALL_KAFL_" + m.group(1), "hypercall", rel)
        for m in re.finditer(r'DEFINE_PROP_\w+\(\s*"([\w-]+)"', txt):
            add(m.group(1), "device-prop", rel)
        for m in re.finditer(r'getenv\(\s*"(\w+)"', txt):
            add(m.group(1), "env", rel)
    return rows


def classify(rows, docs):
    paths = [os.path.join(docs.tree, "README.md"), os.path.join(docs.tree, "README.rst"),
             os.path.join(U.DOCS_DATA, "nyx", "master"), os.path.join(U.DOCS_DATA, "libnyx", "master"),
             os.path.join(U.DOCS_DATA, "nyx-packer", "master")]
    text = U.doc_text([p for p in paths if os.path.exists(p)], (".md", ".rst", ".txt"))
    for ln in open(os.path.join(FROZEN, "kafl-docs", "index.tsv"), errors="replace"):
        p = ln.rstrip("\n").split("\t")
        if len(p) >= 2 and p[1].startswith("http"):
            cf = os.path.join(FROZEN, ".webcache", hashlib.sha256(p[1].encode()).hexdigest() + ".txt")
            if os.path.exists(cf):
                text += open(cf, errors="replace").read()
    for r in rows:
        if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(r["name"]), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "Nyx / kAFL docs"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
