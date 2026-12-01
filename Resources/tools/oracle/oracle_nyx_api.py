"""Nyx API oracle: everything a Nyx target / harness developer touches, from
the source of the Nyx repositories at the refs :Docs shows (master/main):
  * guest agent API   nyx-fuzz/packer nyx.h: every #define (HYPERCALL_KAFL_*,
                      NYX_* magic/versions, KAFL_* ...), every typedef'd struct
                      (kAFL_payload, host_config_t, agent_config_t ...) and
                      its fields, the inline helpers (kAFL_hypercall, hprintf,
                      habort, is_nyx_vcpu ...)
  * packer CLI        packer/common/config.py add_argument names
                      (nyx_packer.py / nyx_config_gen.py options and positionals)
  * fuzzer config     libnyx config/src/config.rs pub fields (the config.ron
                      keys a harness sets)
documented  = the Nyx documentation names it: the nyx-fuzz docs repo (:Docs
              `nyx`), packer's README and help.txt, libnyx's and KVM-Nyx's
              READMEs, QEMU-Nyx's README, the kAFL docs (need=mention)
source-only = never documented (reported; nyx.h itself is the only reference)
Checked against `:DocsGrep nyx`.
"""
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "nyx_api"
SCOPE = "nyx"
FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")


def version():
    return "master"


def tree():
    return U.src_tree("nyx-packer", "https://github.com/nyx-fuzz/packer", "master", [])


def libnyx_tree():
    return U.src_tree("libnyx", "https://github.com/nyx-fuzz/libnyx", "main", [])


def extract(tree):
    rows, seen = [], set()

    def add(nm, kind, where):
        if (nm, kind) not in seen and nm and not nm.startswith("_"):
            seen.add((nm, kind))
            rows.append({"name": nm, "kind": kind, "where": where})

    h = open(os.path.join(tree, "nyx.h"), errors="replace").read()
    for m in re.finditer(r"^#\s*define\s+([A-Za-z_]\w*)", h, re.M):
        if not m.group(1).endswith("_H"):
            add(m.group(1), "define", "nyx.h:%d" % (h[:m.start()].count("\n") + 1))
    for m in re.finditer(r"typedef\s+struct\s*\w*\s*\{(.*?)\}\s*(?:__attribute__\s*\(\([^)]*\)\)\s*)?(\w+)\s*;", h, re.S):
        ln = h[:m.start()].count("\n") + 1
        add(m.group(2), "struct", "nyx.h:%d" % ln)
        for f in re.findall(r"(\w+)\s*(?:\[[^\]]*\])?\s*;", re.sub(r"/\*.*?\*/|//[^\n]*", "", m.group(1), flags=re.S)):
            if not re.match(r"^(u?int\d+_t|char|int|long|void|size_t|bool)$", f):
                add(f, "field:" + m.group(2), "nyx.h:%d" % ln)
    for m in re.finditer(r"^static\s+(?:inline\s+)?[\w\s\*]+?\b(\w+)\s*\(", h, re.M):
        add(m.group(1), "function", "nyx.h:%d" % (h[:m.start()].count("\n") + 1))
    cfg = os.path.join(tree, "packer", "common", "config.py")
    for m in re.finditer(r"add_argument\(\s*'([-\w]+)'", open(cfg, errors="replace").read()):
        add(m.group(1), "packer-option", "packer/common/config.py")
    lt = libnyx_tree()
    cr = os.path.join(lt, "config", "src", "config.rs")
    txt = open(cr, errors="replace").read()
    for m in re.finditer(r"^\s*pub\s+(\w+)\s*:", txt, re.M):
        add(m.group(1), "config-key", "libnyx config/src/config.rs:%d" % (txt[:m.start()].count("\n") + 1))
    return rows


def classify(rows, docs):
    D = U.DOCS_DATA
    paths = [os.path.join(D, "nyx", "master"), os.path.join(D, "libnyx", "master"), os.path.join(D, "nyx-packer", "master"),
             os.path.join(D, "kvm-nyx", "master"), os.path.join(docs.tree, "README.md"),
             os.path.join(docs.tree, "packer", "help.txt")]
    text = U.doc_text([p for p in paths if os.path.exists(p)], (".md", ".rst", ".txt"))
    for ln in open(os.path.join(FROZEN, "kafl-docs", "index.tsv"), errors="replace"):
        p = ln.rstrip("\n").split("\t")
        if len(p) >= 2 and p[1].startswith("http"):
            cf = os.path.join(FROZEN, ".webcache", hashlib.sha256(p[1].encode()).hexdigest() + ".txt")
            if os.path.exists(cf):
                text += open(cf, errors="replace").read()
    for r in rows:
        nm = r["name"]
        if r["kind"] == "packer-option" and not nm.startswith("-"):
            pat = r"<%s>|\b%s\b" % (re.escape(nm), re.escape(nm))
        else:
            pat = r"(?<![\w-])%s(?![\w-])" % re.escape(nm)
        if len(nm) > 2 and re.search(pat, text):
            r.update({"cls": "documented", "need": "mention", "evidence": "Nyx / kAFL docs"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
