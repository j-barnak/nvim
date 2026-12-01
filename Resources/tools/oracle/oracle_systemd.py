"""systemd oracle (v262, the release freedesktop.org's man/latest shows):
every configuration directive from src/**/*.gperf(.in) (unit files, networkd
.network/.netdev/.link, journald/logind/resolved/timesyncd/coredump/homed/
nspawn configs) and every unit type (src/basic/unit-def.c).
documented  = the man XML at v262 has a <varlistentry> term for it (the
              directive; api: the "Name=" :DocsSymbol row first) / a
              systemd.<type>(5) page (the unit type: first :DocsFile row)
source-only = parsed by the code but no man page lists it (compat names,
              deprecated spellings), reported with the gperf file.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "systemd"
SCOPE = "systemd"
TAG = "v262"


def version():
    return TAG


def tree():
    return R.tree_at("systemd", "https://github.com/systemd/systemd", TAG,
                     ["*.gperf", "*.gperf.in", "/man/", "/src/basic/unit-def.c", "/src/basic/unit-def.h"])


def extract(tree):
    terms = {}
    for x in sorted(glob.glob(os.path.join(tree, "man", "*.xml"))):
        page = os.path.basename(x)[:-4]
        t = open(x, encoding="utf-8", errors="replace").read()
        for term in re.findall(r"<term>(.*?)</term>", t, re.S):
            for v in re.findall(r"<varname>([A-Za-z][A-Za-z0-9]*=)", term):
                terms.setdefault(v, []).append(page)
    pages = {os.path.basename(x)[:-4] for x in glob.glob(os.path.join(tree, "man", "*.xml"))}
    rows, seen = [], set()
    for path in sorted(glob.glob(os.path.join(tree, "src", "**", "*.gperf*"), recursive=True)):
        rel = os.path.relpath(path, tree)
        body = False
        for n, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
            if line.startswith("%%"):
                body = not body
                continue
            if not body:
                continue
            m = re.match(r"^([A-Za-z{][\w{} ]*?)\.([A-Za-z][A-Za-z0-9]*)\s*,", line)
            if not m:
                continue
            name = m.group(2) + "="
            if name in seen:
                continue
            seen.add(name)
            sect = m.group(1).replace("{{type}}", "<unit>")
            pg = sorted(set(terms.get(name, [])))
            rows.append({"name": name, "kind": "directive", "where": "%s:%d [%s]" % (rel, n, sect),
                         "cls": "documented" if pg else "source-only", "need": "def", "api": bool(pg),
                         "pages": pg, "evidence": ("man/%s.xml" % ",".join(pg[:4])) if pg else ""})
    ud = open(os.path.join(tree, "src", "basic", "unit-def.c"), encoding="utf-8").read()
    tbl = re.search(r"unit_type_table\[_UNIT_TYPE_MAX\]\s*=\s*\{(.*?)\};", ud, re.S)
    for t in re.findall(r'"(\w+)"', tbl.group(1)):
        nm = "systemd." + t
        rows.append({"name": nm, "kind": "unit-type", "where": "src/basic/unit-def.c",
                     "cls": "documented" if nm in pages else "source-only", "need": "mention",
                     "pages": [nm], "file": nm + "(5)", "evidence": "man/%s.xml" % nm})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    if not row.get("pages"):
        return None
    return r"\t(%s)\(\d" % "|".join(re.escape(p) for p in row["pages"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
