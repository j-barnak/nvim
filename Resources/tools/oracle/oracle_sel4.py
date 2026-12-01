"""seL4 oracle (17.0.0, the release the frozen seL4 manual / docs describe:
seL4-manual-latest): every API function of libsel4 at that tag, from the
kernel's own interface definitions the manual's API appendix is generated
from:
  method   libsel4/**/interfaces/*.xml: seL4_<Interface>_<Method>
           (seL4_Untyped_Retype, seL4_TCB_Configure, seL4_X86_Page_Map...)
  syscall  libsel4/include/api/syscall.xml: seL4_<Name> (seL4_Call, ...)
All documented (each has its manual section). Found by :DocsGrep on the
seL4 entry (need=mention, member: looked up through its object type).
Default scope: the entry key "sel4-docs"; VARIANTS: "sel4" (docs+manual).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "sel4"
SCOPE = "sel4-docs"
TAG = "17.0.0"


def version():
    return TAG


def tree():
    return R.tree_at("sel4", "https://github.com/seL4/seL4", TAG, ["/libsel4/"])


def extract(tree):
    rows, seen = [], set()
    for f in sorted(glob.glob(os.path.join(tree, "libsel4", "**", "interfaces", "*.xml"), recursive=True)):
        if os.path.islink(f):
            continue
        t = open(f, encoding="utf-8", errors="replace").read()
        for im in re.finditer(r'<interface name="(\w+)"(.*?)</interface>', t, re.S):
            iface = im.group(1)
            for mm in re.finditer(r'<method id="\w+" name="(\w+)"', im.group(2)):
                n = "%s_%s" % (iface, mm.group(1))
                if n in seen:
                    continue
                seen.add(n)
                rows.append({"name": n, "kind": "method", "where": os.path.relpath(f, tree), "cls": "documented",
                             "need": "mention", "member": True, "evidence": "manual API appendix"})
    t = open(os.path.join(tree, "libsel4", "include", "api", "syscall.xml"), encoding="utf-8").read()
    for n in re.findall(r'<syscall name="(\w+)"', t) or re.findall(r'name="(\w+)"', t):
        nm = "seL4_" + n
        if nm in seen:
            continue
        seen.add(nm)
        rows.append({"name": nm, "kind": "syscall", "where": "libsel4/include/api/syscall.xml", "cls": "documented",
                     "need": "mention", "member": True, "evidence": "manual system calls"})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


def VARIANTS():
    return [R.variant("sel4-all", "sel4", TAG, tree, extract, classify, expected_page)]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["sel4"] + sys.argv[1:]))
