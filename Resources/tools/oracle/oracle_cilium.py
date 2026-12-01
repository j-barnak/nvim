"""Cilium eBPF guide oracle (:Docs cilium: the "BPF and XDP Reference Guide"
of the Cilium docs, Documentation/reference-guides/bpf at the commit the
clone holds): from the reStructuredText source
  page     every .rst page's title: the first :DocsFile cilium row,
           a heading in :DocsGrep cilium (need=def)
  heading  every section heading (need=def, member)
  term     every ``BPF_*`` / ``bpf_*`` literal and every `.. code-block`'s
           first line (need=mention, member)
All documented (the guide's own text).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cilium"
SCOPE = "cilium"
TREE = os.path.join(R.DATA, "cilium", "master")


def version():
    return "cilium@" + R.git_ref(TREE)


def tree():
    return TREE


def extract(tree):
    rows, seen = [], set()

    def add(name, kind, where, **kw):
        name = name.strip()
        if len(name) < 3 or (kind, name) in seen:
            return
        seen.add((kind, name))
        r = {"name": name, "kind": kind, "where": where, "cls": "documented"}
        r.update(kw)
        rows.append(r)

    for f in sorted(glob.glob(os.path.join(tree, "Documentation", "reference-guides", "bpf", "**", "*.rst"),
                        recursive=True)):
        rel = os.path.relpath(f, tree)
        lines = open(f, encoding="utf-8", errors="replace").read().split("\n")
        first = True
        for i, l in enumerate(lines[:-1]):
            u = lines[i + 1]
            if l.strip() and not l.startswith(("..", " ")) and re.match(r"^([-=^~*#\"'`])\1+\s*$", u) \
                    and len(u.strip()) >= len(l.strip()):
                if first:
                    add(l, "page", "%s:%d" % (rel, i + 1), need="def", file=l.strip())
                    first = False
                else:
                    add(l, "heading", "%s:%d" % (rel, i + 1), need="def", member=True)
            for t in re.findall(r"``((?:BPF|bpf)_[A-Za-z0-9_]+)``", l):
                add(t, "term", "%s:%d" % (rel, i + 1), need="mention", member=True)
            if re.match(r"^\s*\.\. code-block::", l):
                body = next((x.strip() for x in lines[i + 1:i + 6] if x.strip() and not x.strip().startswith(":")), "")
                add(body[:80], "code", "%s:%d" % (rel, i + 1), need="mention", member=True)
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
