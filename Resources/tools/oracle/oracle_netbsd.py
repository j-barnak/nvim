"""NetBSD kernel man pages oracle (man9: kernel internals; man4: drivers),
from NetBSD's own build list at the commit :Docs netbsd holds
(data/netbsd/share/man/man{9,4}/Makefile: MAN= the pages, MLINKS+= every
extra name a page documents, e.g. bus_space.9 bus_space_read_4.9).
Every name is documented (it is a manual page or a link to one).
Each name must be found by :DocsGrep <set> <name> (need=mention: the
page's NAME line / .Nm names it) and a page name must be the first
:DocsFile <set> row. Default: man9 through the "nbsd9" entry key;
VARIANTS: man9 through "netbsd" (the mdoc sources), man4 through "nbsd4".
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

TREE = os.path.join(R.DATA, "netbsd")
UNSCOPED_NOTE = "data/man/netbsd/man9 was never rendered (only man4 is), so the nbsd9 alias names no directory"


def version():
    return "NetBSD src@" + R.git_ref(TREE)


def tree():
    return TREE


def make_extract(sec):
    def extract(tree):
        mk = open(os.path.join(tree, "share", "man", "man" + sec, "Makefile"), encoding="utf-8",
                  errors="replace").read().replace("\\\n", " ")
        rows, seen = [], set()
        for m in re.finditer(r"^MAN\s*\+?=(.*)$", mk, re.M):
            for p in m.group(1).split():
                if p.endswith("." + sec):
                    n = p[:-len(sec) - 1]
                    if n not in seen:
                        seen.add(n)
                        rows.append({"name": n, "kind": "page%s" % sec, "where": "share/man/man%s/Makefile MAN" % sec,
                                     "cls": "documented", "need": "mention", "file": n,
                                     "evidence": "share/man/man%s/%s" % (sec, p)})
        for m in re.finditer(r"^MLINKS\s*\+?=(.*)$", mk, re.M):
            toks = m.group(1).split()
            for src, dst in zip(toks[0::2], toks[1::2]):
                n = re.sub(r"\.%s$" % sec, "", dst)
                if n in seen:
                    continue
                seen.add(n)
                rows.append({"name": n, "kind": "mlink%s" % sec, "where": "MLINKS %s -> %s" % (dst, src),
                             "cls": "documented", "need": "mention", "member": True,
                             "evidence": "documented in %s" % src})
        return rows
    return extract


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


PROJECT = "netbsd-man9"
SCOPE = "nbsd9"
extract = make_extract("9")


def VARIANTS():
    return [R.variant("netbsd-man9-src", "netbsd", version, TREE, make_extract("9"), classify, expected_page),
            R.variant("netbsd-man4", "nbsd4", version, TREE, make_extract("4"), classify, expected_page)]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["netbsd"] + sys.argv[1:]))
