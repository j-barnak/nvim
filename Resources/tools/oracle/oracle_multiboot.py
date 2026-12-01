"""Multiboot oracle: every header/tag constant and structure field of the
Multiboot specifications, from GNU GRUB's spec sources (branch multiboot2:
doc/multiboot2.h; branch multiboot: doc/multiboot.h - the headers the specs
print in full and the texinfo explains): MULTIBOOT_* macros, struct names,
and every struct member ("multiboot_tag_mmap.entry_size").
All documented: the spec prints its header in full (@include of the
src2texi'd header) and explains the fields;
the :Docs multiboot entry renders the two specs live from gnu.org when
opened, so :DocsGrep / :DocsSymbol / :DocsFile multiboot have no set.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "multiboot"
SCOPE = "multiboot"
UNSCOPED_NOTE = "the specs are rendered live from gnu.org (on-the-fly rows), nothing is stored to search"
SPECS = (("multiboot2", "multiboot2", "multiboot2.h"), ("multiboot1", "multiboot", "multiboot.h"))


def version():
    return "grub branches multiboot2@%s, multiboot@%s" % tuple(R.git_ref(os.path.join(R.FETCH, "%s-%s" % (d, b)))
                                                              for d, b, _h in SPECS)


def tree():
    for d, b, _h in SPECS:
        R.tree_at(d, "https://git.savannah.gnu.org/git/grub.git", b, ["/doc/"])
    return R.FETCH


def extract(tree):
    rows, seen = [], set()
    for d, b, h in SPECS:
        base = os.path.join(tree, "%s-%s" % (d, b), "doc")
        texi = open(os.path.join(base, "multiboot.texi"), encoding="utf-8", errors="replace").read()
        text = open(os.path.join(base, h), encoding="utf-8", errors="replace").read()
        for name, kind, line, _doc in R.c_decls(text, sticky="blank"):
            if (d, name) in seen:
                continue
            seen.add((d, name))
            doc = re.search(r"(?<![\w])%s(?![\w])" % re.escape(name), texi) is not None
            rows.append({"name": name, "kind": "%s:%s" % (d, kind), "where": "%s:%d" % (h, line),
                         "cls": "documented", "need": "mention", "evidence": "explained in the texinfo" if doc else "printed header"})
        for sm in re.finditer(r"struct\s+(\w+)\s*\{(.*?)\};", text, re.S):
            for fm in re.finditer(r"^\s*[\w\s\*]+?\b(\w+)\s*(?:\[[^\]]*\])?\s*;", sm.group(2), re.M):
                n = fm.group(1)
                if (d, sm.group(1), n) in seen:
                    continue
                seen.add((d, sm.group(1), n))
                doc = re.search(r"(?<![\w])%s(?![\w])" % re.escape(n), texi) is not None
                rows.append({"name": n, "kind": "%s:field" % d, "where": "%s struct %s" % (h, sm.group(1)),
                             "cls": "documented", "need": "mention", "member": True})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
