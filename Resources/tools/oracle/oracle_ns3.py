"""ns-3 oracle: every class and struct in namespace ns3 (and its nested
namespaces) declared by the module headers (src/<module>/**/*.h) at the
release :Docs ns3 shows (ns-3.48 by default; VARIANTS: ns-3.47), from
nsnam/ns-3-dev at that tag.
documented = a Doxygen block (/** or ///) stands before the class (the
Doxygen class list :Docs keeps under api-classes is generated from those);
source-only = no doc block (test fixtures, internals).
A documented class must be the first :DocsFile ns3 row and be found by
:DocsGrep ns3 (need=mention: its page names it).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "ns3"
SCOPE = "ns3"


def _versions():
    d = os.path.join(R.DATA, "ns3")
    vs = [v for v in os.listdir(d) if v.startswith("ns-3.")] if os.path.isdir(d) else []
    return sorted(vs, key=lambda v: [int(x) for x in re.findall(r"\d+", v)], reverse=True)


def _tree(v):
    return R.tree_at("ns3", "https://gitlab.com/nsnam/ns-3-dev.git", v, ["/src/**/*.h"])


def version():
    return _versions()[0]


def tree():
    return _tree(version())


def extract(tree):
    rows, seen = [], set()
    for path in sorted(glob.glob(os.path.join(tree, "src", "**", "*.h"), recursive=True)):
        rel = os.path.relpath(path, tree)
        if "/test/" in rel or "/examples/" in rel:
            continue
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        ns = []
        depth = 0
        nsdepth = []
        doc = False
        in_doc = False
        for n, raw in enumerate(lines, 1):
            line = raw.strip()
            if in_doc:
                if "*/" in line:
                    in_doc = False
                continue
            if line.startswith("/**") or line.startswith("/*!"):
                doc = True
                in_doc = "*/" not in line
                continue
            if line.startswith("///"):
                doc = True
                continue
            if not line or line.startswith(("//", "#", "*")):
                continue
            m = re.match(r"^namespace\s+(\w+)\s*\{?", line)
            if m:
                ns.append(m.group(1))
                nsdepth.append(depth + 1)
            m2 = re.match(r"^(?:template\s*<.*>\s*)?(class|struct)\s+(?:(?:[A-Z0-9_]+_EXPORT|NS_DEPRECATED\w*)\s+)*([A-Z]\w*)\b(?!.*;\s*$)", line)
            if m2 and ns and ns[0] == "ns3" and depth == (nsdepth[-1] if nsdepth else 0):
                full = "::".join(ns + [m2.group(2)])
                if full not in seen:
                    seen.add(full)
                    rows.append({"name": full, "kind": m2.group(1), "where": "%s:%d" % (rel, n),
                                 "cls": "documented" if doc else "source-only", "need": "mention",
                                 "file": full if doc else "", "evidence": "doxygen block" if doc else ""})
            if not line.startswith(("template",)):
                doc = False
            for ch in re.sub(r'"[^"]*"|\'.\'', "", line):
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    if nsdepth and nsdepth[-1] == depth:
                        nsdepth.pop()
                        ns.pop()
                    depth -= 1
    for r in rows:
        if not r["file"]:
            r.pop("file")
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


def VARIANTS():
    return [R.variant("ns3-" + v, "ns3/" + v, v, (lambda v=v: _tree(v)), extract, classify, expected_page)
            for v in _versions()[1:]]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["ns3"] + sys.argv[1:]))
