"""NASM oracle (nasm-3.02: the manual :Docs froze is nasm.us/docs/3.02): from
the source at the tag
  * directives      asm/directiv.dat (BITS, SECTION, GLOBAL, DEFAULT ...)
  * preprocessor    asm/pptok.dat (%define, %macro, every %if*/%elif* form
                    built from the condition stems, with the %ifn negatives)
  * warnings        asm/warnings.dat classes (-w+NAME)
  * instructions    x86/insns.dat mnemonics (the manual's instruction list
                    appendix is generated from this file by doc/inslist.pl)
  * options         asm/nasm.c textopts[] (--NAME)
  * output formats  output/*.c struct ofmt short names (-f NAME)
  * standard macros macros/*.mac %define/%macro/%imacro names (__?NASM_VER?__ ...)
documented  = doc/*.src names it (\\c{...}, \\i, \\I, an index entry, or the
              generated instruction list): need=def for directives,
              preprocessor directives, instructions (the manual and the
              API index define them), need=mention for the rest
source-only = never named by doc/
Checked against `:DocsGrep nasm` (the frozen nasm-docs set).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "nasm"
SCOPE = "nasm"
TAG = "nasm-3.02"


def version():
    return "3.02"


def tree():
    return U.src_tree("nasm", "https://github.com/netwide-assembler/nasm", TAG,
                      ["/asm/", "/x86/insns.dat", "/x86/*.pl", "/macros/", "/doc/", "/output/", "/include/"])


def _dat(path):
    for ln in open(path, errors="replace"):
        s = ln.strip()
        if s and not s.startswith((";", "#")):
            yield s


def extract(tree):
    rows, seen = [], set()

    def add(nm, kind, where):
        if (nm, kind) not in seen:
            seen.add((nm, kind))
            rows.append({"name": nm, "kind": kind, "where": where})

    for s in _dat(os.path.join(tree, "asm", "directiv.dat")):
        nm = s.split()[0]
        if re.match(r"^[a-z_][\w]*$", nm):
            add(nm.upper(), "directive", "asm/directiv.dat")
    pp = list(_dat(os.path.join(tree, "asm", "pptok.dat")))
    conds = [c[1:] for c in pp if c.startswith("*")]
    for s in pp:
        if not s.startswith("%"):
            continue
        tok = s.split()[0]
        if tok.endswith("*"):
            stem = tok[:-1]
            for c in conds:
                add(stem + c, "preproc", "asm/pptok.dat")
                add(stem + "n" + c, "preproc", "asm/pptok.dat")
        else:
            add(tok, "preproc", "asm/pptok.dat")
    for ln in open(os.path.join(tree, "asm", "warnings.dat"), errors="replace"):
        m = re.match(r"^([a-z][\w-]*)\s+\[", ln)
        if m:
            add(m.group(1), "warning", "asm/warnings.dat")
    for s in _dat(os.path.join(tree, "x86", "insns.dat")):
        f = s.split()
        if len(f) >= 4 and re.match(r"^[A-Z][A-Z0-9]*$", f[0]):
            add(f[0], "insn", "x86/insns.dat")
    nc = open(os.path.join(tree, "asm", "nasm.c"), errors="replace").read()
    m = re.search(r"textopts\[\]\s*=\s*\{(.*?)\n\};", nc, re.S)
    for o in re.findall(r'\{\s*"([\w-]+)"\s*,', m.group(1)):
        if len(o) > 1:
            add("--" + o, "option", "asm/nasm.c textopts")
    for f in glob.glob(os.path.join(tree, "output", "*.c")):
        for m in re.finditer(r"const struct ofmt of_\w+\s*=\s*\{\s*\"[^\"]*\"\s*,\s*\"(\w+)\"", open(f, errors="replace").read()):
            add(m.group(1), "format", os.path.relpath(f, tree))
    for f in glob.glob(os.path.join(tree, "macros", "*.mac")):
        for m in re.finditer(r"^\s*%(?:i?define|i?macro|idefalias|defalias)\s+(__\?\w+\?__|[A-Za-z_]\w*)",
                             open(f, errors="replace").read(), re.M):
            add(m.group(1), "stdmac", os.path.relpath(f, tree))
    return rows


def classify(rows, docs):
    text = U.doc_text([os.path.join(docs.tree, "doc")], (".src",))
    words = set(re.findall(r"%?[A-Za-z_?][\w?.-]*", text))
    lower = {w.lower() for w in words}
    for r in rows:
        nm, k = r["name"], r["kind"]
        if "_BOGUS" in nm:
            r["cls"] = "source-only"
            continue
        if k == "warning":
            # (doc/warnings.pl generates the manual's warning list from warnings.dat's descriptions)
            r.update({"cls": "documented", "need": "mention", "evidence": "asm/warnings.dat description -> manual"})
            continue
        if k == "insn":
            r.update({"cls": "documented", "need": "def", "evidence": "x86/insns.dat -> doc/inslist.pl appendix"})
            continue
        bare = nm.lstrip("-")
        hit = nm in words or bare in words or (k in ("directive", "preproc", "format") and nm.lower() in lower) or \
            (k == "warning" and ("w+" + nm) in text)
        if hit:
            need = "def" if k in ("directive", "preproc") else "mention"
            r.update({"cls": "documented", "need": need, "evidence": "doc/*.src"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"nasm"
