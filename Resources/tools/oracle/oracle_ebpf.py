"""eBPF oracle: the kernel's BPF interface at the version :Docs shows (v7.2):
helpers (___BPF_FUNC_MAPPER in include/uapi/linux/bpf.h), syscall commands
(enum bpf_cmd), map / program / attach / link types, BPF_F_* flags, and
every kfunc (BTF_ID_FLAGS(func, ...) registrations in the kernel tree),
checked against the eBPF reference set (`:DocsGrep ebpf`).

documented  = helpers: their description block in bpf.h (need=def);
              commands: the bpf_cmd description block in bpf.h (need=def);
              types / flags / kfuncs: named by Documentation/ (bpf/,
              userspace-api/ebpf/, networking/) or bpf.h's comments
              (need=mention), or a kernel-doc comment on the kfunc (need=def)
source-only = defined only in code
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "ebpf"
SCOPE = "ebpf"
KVER = "v7.2"
DOC_DIRS = ("Documentation/bpf", "Documentation/userspace-api/ebpf", "Documentation/networking",
            "Documentation/scheduler", "Documentation/trace", "Documentation/hid", "Documentation/filesystems")


def version():
    return KVER


def tree():
    d = os.path.expanduser("~/.local/share/nvim/src/linux/" + KVER)
    if os.path.exists(os.path.join(d, "include/uapi/linux/bpf.h")):
        return d
    return U.src_tree("linux", "https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git", KVER,
                      ["/include/", "/kernel/", "/net/", "/fs/", "/drivers/", "/Documentation/", "/security/",
                       "/mm/", "/crypto/", "/block/", "/lib/"])


def _enum(text, name):
    m = re.search(r"^enum %s \{(.*?)^\};" % name, text, re.S | re.M)
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    out = []
    for e in re.finditer(r"^\s*([A-Z][A-Z0-9_]+)\s*(?:=[^,]*)?,", body, re.M):
        if not e.group(1).startswith("__"):
            out.append(e.group(1))
    return out


def extract(tree):
    bh = os.path.join(tree, "include/uapi/linux/bpf.h")
    text = open(bh).read()
    lines = text.split("\n")
    rows = []
    m = re.search(r"#define ___BPF_FUNC_MAPPER\(FN, ctx\.\.\.\)(.*?)\n\n", text, re.S)
    for f in re.finditer(r"FN\((\w+),\s*(\d+)", m.group(1)):
        if f.group(1) != "unspec":
            rows.append({"name": "bpf_" + f.group(1), "kind": "helper", "where": "bpf.h helper #%s" % f.group(2)})
    for kind, en in (("cmd", "bpf_cmd"), ("map_type", "bpf_map_type"), ("prog_type", "bpf_prog_type"),
                     ("attach_type", "bpf_attach_type"), ("link_type", "bpf_link_type")):
        for nm in _enum(text, en):
            if nm.endswith("_DEPRECATED") or nm.startswith("MAX_"):
                continue
            rows.append({"name": nm, "kind": kind, "where": "bpf.h enum " + en})
    flags = set()
    for i, ln in enumerate(lines):
        for f in re.finditer(r"\b(BPF_F_[A-Z0-9_]+)\s*(?:=|\(|\s+\()", ln):
            if f.group(1) not in flags and ("#define" in ln or re.match(r"^\s*BPF_F_", ln)):
                flags.add(f.group(1))
                rows.append({"name": f.group(1), "kind": "flag", "where": "bpf.h:%d" % (i + 1)})
    # kfuncs: BTF_ID_FLAGS(func, name ...) registrations outside tools/ samples/
    out = subprocess.run(["rg", "-n", "--no-heading", "-g", "*.c", "-g", "!tools/**", "-g", "!samples/**",
                          "-o", r"BTF_ID_FLAGS\(func,\s*\w+", "."], cwd=tree, capture_output=True, text=True).stdout
    seen = set()
    for ln in out.splitlines():
        p, lnum, txt = ln.split(":", 2)
        nm = re.search(r"func,\s*(\w+)", txt).group(1)
        if nm in ("name", "func", "fn", "kfunc") or not nm.startswith(("bpf_", "scx_", "crash_", "hid_", "__", "cgroup_",
                                                                         "css_", "task_", "xdp_", "nf_", "tcp_", "cubictcp_",
                                                                         "dctcp_", "bbr_", "bpf")) and nm.islower() is False:
            continue  # (a macro parameter, not a kfunc)
        if nm not in seen:
            seen.add(nm)
            rows.append({"name": nm, "kind": "kfunc", "where": "%s:%s" % (p.lstrip("./"), lnum)})
    return rows


def classify(rows, docs):
    tree = docs.tree
    text = open(os.path.join(tree, "include/uapi/linux/bpf.h")).read()
    comments = "\n".join(re.findall(r"/\*.*?\*/", text, re.S))
    helper_doc = set(re.findall(r"^ \* [^\n(]*?\b(bpf_\w+)\(", comments, re.M))
    cmd_doc = set(re.findall(r"^ \* (BPF_[A-Z_]+)\s*$", comments, re.M))
    cwords = U.words_in(comments)
    dw = U.doc_words([os.path.join(tree, d) for d in DOC_DIRS], (".rst", ".txt"))
    # kernel-doc'd kfuncs: a /** name - ... */ comment in the defining files
    kf = [r for r in rows if r["kind"] == "kfunc"]
    kdoc = set()
    if kf:
        names = {r["name"] for r in kf}
        out = subprocess.run(["rg", "--no-heading", "-o", "-g", "*.c", "-g", "!tools/**", r"^ \* (\w+)\(?\)? - ",
                              "kernel", "net", "fs", "drivers", "security", "mm", "crypto", "block", "lib"],
                             cwd=tree, capture_output=True, text=True).stdout
        for ln in out.splitlines():
            m = re.search(r"\* (\w+)", ln)
            if m and m.group(1) in names:
                kdoc.add(m.group(1))
    for r in rows:
        nm, k = r["name"], r["kind"]
        r["api"] = False
        if k == "helper" and nm in helper_doc:
            r.update({"cls": "documented", "need": "def", "evidence": "bpf.h helper description", "api": True})
        elif k == "cmd" and nm in cmd_doc:
            r.update({"cls": "documented", "need": "def", "evidence": "bpf.h bpf_cmd description"})
        elif k == "kfunc" and nm in kdoc:
            r.update({"cls": "documented", "need": "def", "evidence": "kernel-doc comment", "api": True})
        elif nm in dw:
            r.update({"cls": "documented", "need": "mention", "evidence": "Documentation/"})
        elif k != "kfunc" and nm in cwords:
            r.update({"cls": "documented", "need": "mention", "evidence": "bpf.h comments"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    k = row["kind"]
    sub = {"helper": "helper-function", "map_type": "map-type", "prog_type": "program-type", "kfunc": "kfuncs",
           "cmd": "syscall"}.get(k)
    if sub:
        return r"ebpf/master/docs/linux/%s/%s\.md" % (sub, re.escape(row["name"]))
    return None
