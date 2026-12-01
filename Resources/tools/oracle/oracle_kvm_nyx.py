"""KVM-Nyx oracle (nyx-fuzz/KVM-Nyx master, the tree :Docs shows; it is Linux
5.10.75 with the Nyx changes): everything KVM-Nyx adds to upstream KVM -
every #define of include/uapi/linux/kvm.h and arch/x86/include/uapi/asm/kvm.h
that upstream v5.10.75 does not have (the KVM_VMX_PT_* / KVM_VMX_FDL_* ioctls,
KVM_NYX_* capabilities, KVM_EXIT_KAFL_* exit reasons, HYPERCALL_KAFL_* ids)
- plus the README-level topics (every README heading).
documented  = the Nyx documentation names it (KVM-Nyx's README, the
              nyx-fuzz docs repo, libnyx / packer READMEs, the kAFL docs):
              need=mention; README headings: need=def
source-only = added in the source, never documented
Checked against `:DocsGrep kvm-nyx` (its README).
Upstream baseline: gregkh/linux v5.10.75 (the same two headers).
"""
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "kvm_nyx"
SCOPE = "kvm-nyx"
HEADERS = ("include/uapi/linux/kvm.h", "arch/x86/include/uapi/asm/kvm.h")
FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")


def version():
    return "master"


def tree():
    d = os.path.expanduser("~/.local/share/nvim/src/kvm-nyx")
    if os.path.exists(os.path.join(d, HEADERS[0])):
        return d
    return U.src_tree("kvm-nyx", "https://github.com/nyx-fuzz/KVM-Nyx", "master", ["/include/uapi/", "/arch/x86/include/uapi/",
                                                                                   "/README.md"])


def upstream():
    d = os.path.join(U.FETCH, "linux-stable-v5.10.75")
    if not os.path.exists(os.path.join(d, HEADERS[0])):
        for f in HEADERS:
            os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
            subprocess.run(["curl", "-sfL", "-A", "Mozilla/5.0", "-o", os.path.join(d, f),
                            "https://raw.githubusercontent.com/gregkh/linux/v5.10.75/" + f], check=True, timeout=300)
    return d


def _defines(path):
    txt = open(path, errors="replace").read()
    return {m.group(1): txt[:m.start()].count("\n") + 1
            for m in re.finditer(r"^#\s*define\s+([A-Z_][A-Z0-9_]+)", txt, re.M)}


def extract(tree):
    rows = []
    up = upstream()
    seen = set()
    for f in HEADERS:
        base = set(_defines(os.path.join(up, f)))
        for nm, ln in sorted(_defines(os.path.join(tree, f)).items(), key=lambda kv: kv[1]):
            if nm not in base and nm not in seen and not nm.endswith("_H"):
                seen.add(nm)
                kind = "ioctl" if re.match(r"KVM_VMX_(PT|FDL)_", nm) else \
                    "exit-reason" if nm.startswith("KVM_EXIT_KAFL") else \
                    "hypercall" if nm.startswith("HYPERCALL_") else "define"
                rows.append({"name": nm, "kind": kind, "where": "%s:%d (not in v5.10.75)" % (f, ln)})
    readme = os.path.join(U.DOCS_DATA, "kvm-nyx", "master")
    for r in U.readme_headings(readme):
        r["heading"] = True
        rows.append(r)
    return rows


def classify(rows, docs):
    D = U.DOCS_DATA
    paths = [os.path.join(D, "kvm-nyx", "master"), os.path.join(D, "nyx", "master"), os.path.join(D, "libnyx", "master"),
             os.path.join(D, "nyx-packer", "master")]
    text = U.doc_text([p for p in paths if os.path.exists(p)], (".md", ".rst", ".txt"))
    for ln in open(os.path.join(FROZEN, "kafl-docs", "index.tsv"), errors="replace"):
        p = ln.rstrip("\n").split("\t")
        if len(p) >= 2 and p[1].startswith("http"):
            cf = os.path.join(FROZEN, ".webcache", hashlib.sha256(p[1].encode()).hexdigest() + ".txt")
            if os.path.exists(cf):
                text += open(cf, errors="replace").read()
    for r in rows:
        if r.get("heading"):
            r.update({"cls": "documented", "need": "def", "evidence": "upstream README heading"})
        elif re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(r["name"]), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "Nyx / kAFL docs"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
