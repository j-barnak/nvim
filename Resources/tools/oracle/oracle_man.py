"""Man pages oracle: every manual page installed on this machine, by the
whatis database (`man -k .`: "name (section) - description", one row per
name a page's NAME line declares, links and aliases included), checked in
the :Docs man section it belongs to (man1..man8; 3pm/3ssl/2const/... live
in their base section). The rendered pages are data/man/system/manN.
Each name: its NAME line is found by :DocsGrep manN <name> (need=def), and
the page is the first :DocsFile manN row (file "<name>(<sec>)" / page path).
The default run is man2; VARIANTS: man1 man3 man4 man5 man6 man7 man8.
"""
import collections
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

_WHATIS = None


def whatis():
    global _WHATIS
    if _WHATIS is None:
        out = subprocess.run(["man", "-k", "."], capture_output=True, text=True, timeout=300).stdout
        rows = []
        for line in out.splitlines():
            m = re.match(r"^(\S+)\s+\(([^)]+)\)\s+-\s+(.*)$", line)
            if m:
                rows.append(m.groups())
        _WHATIS = rows
    return _WHATIS


def man_version():
    try:
        v = subprocess.run(["man", "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        v = "man"
    return "installed pages (%s), %d whatis entries" % (v, len(whatis()))


def make_extract(sec):
    def extract(tree):
        rows = []
        for name, s, desc in whatis():
            if s[:1] != sec or name.endswith("..."):
                continue   # (whatis truncates very long names with "...")
            page = os.path.join(R.DATA, "man", "system", "man" + sec, "%s.%s.txt" % (name, s))
            rows.append({"name": name, "kind": "man" + s, "where": "%s(%s)" % (name, s), "cls": "documented",
                         # the NAME line lists every name a page documents
                         # ("CPU_SET, CPU_CLR, ... - macros for ..."): any
                         # row showing the name there counts
                         "need": "mention", "file": name, "evidence": "whatis: %s (%s) - %s" % (name, s, desc[:60]),
                         "page_exists": os.path.isfile(page)})
        return rows
    return extract


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"/man%s/" % row["kind"][3]


PROJECT = "man2"
SCOPE = "man2"
extract = make_extract("2")


def version():
    return man_version()


def tree():
    return "/usr/share/man"


def VARIANTS():
    return [R.variant("man" + s, "man" + s, man_version, "/usr/share/man", make_extract(s), classify, expected_page)
            for s in "1345678"]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["man"] + sys.argv[1:]))
