"""Mathematics in Lean oracle: from the book's own Lean source
(leanprover-community/mathematics_in_lean master, MIL/Cnn_*/Snn_*.lean, the
files the HTML book is generated from):
  section  every section (Cnn chapter / Snn section file -> its title):
           the first :DocsFile mathematics-in-lean row, a heading in :DocsGrep
  tactic   every tactic the book's proofs use (the first word of a tactic
           line, used at least twice): mentioned on a page (need=mention)
  lemma    every Mathlib lemma the text #check's: mentioned (need=mention)
"""
import collections
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "mathematics-in-lean"
SCOPE = "mathematics-in-lean"
NOT_TACTIC = {"fun", "with", "at", "using", "only", "then", "else", "if", "match", "end", "variable",
              "section", "theorem", "lemma", "example", "def", "open", "namespace", "instance", "structure",
              "class", "where", "import", "public", "module", "noncomputable", "attribute", "set_option",
              "local", "private", "protected", "abbrev", "notation", "macro", "syntax", "deriving", "in",
              "let", "do", "return", "for", "by", "sorry", "true", "false", "mutual", "universe", "omit",
              "include", "termination_by", "decreasing_by", "case", "next", "all_goals", "any_goals"}


def version():
    return "mathematics_in_lean_source@" + R.git_ref(tree())


def tree():
    # the book's SOURCE (narrative in /- TEXT: -/ blocks, .rst chapter
    # intros): mathematics_in_lean is only its generated exercise copy
    return R.tree_at("mil-source", "https://github.com/avigad/mathematics_in_lean_source", "master", ["/MIL/"])


def extract(tree):
    rows, seen = [], set()
    files = sorted(glob.glob(os.path.join(tree, "MIL", "C*", "*.rst")) +
                   glob.glob(os.path.join(tree, "MIL", "C*", "S*.lean")))
    for path in files:
        rel = os.path.relpath(path, tree)
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        for n, line in enumerate(lines, 1):
            nxt = lines[n] if n < len(lines) else ""
            if line.strip() and re.match(r"^([-=~^*])\1{3,}\s*$", nxt) and len(nxt.strip()) >= len(line.strip()) - 2 \
                    and not line.startswith(("..", "--", "/-")):
                t = line.strip()
                if ("section", t) not in seen:
                    seen.add(("section", t))
                    r = {"name": t, "kind": "section" if nxt.strip()[0] in "=-" else "subsection",
                         "where": "%s:%d" % (rel, n), "cls": "documented", "need": "def",
                         "evidence": "%s:%d heading" % (rel, n)}
                    if nxt.strip()[0] in "=-":   # chapters and sections are pages / :DocsFile rows
                        r["file"] = t
                    rows.append(r)
            m = re.match(r"^\.\.\s+index::\s*(.+)$", line.strip())
            if m:
                for term in m.group(1).split(","):
                    term = term.split(";")[-1].strip()
                    # the index's display form: "ring (tactic)" is the term "ring",
                    # "rw and rewrite" the terms "rw" and "rewrite"
                    term = re.sub(r"\s*\([^)]*\)\s*$", "", term)
                    if " and " in term and len(term.split()) == 3:
                        term = term.split(" and ")[0]
                    if term and ("index", term) not in seen:
                        seen.add(("index", term))
                        rows.append({"name": term, "kind": "index-term", "where": "%s:%d" % (rel, n),
                                     "cls": "documented", "need": "mention", "member": True,
                                     "evidence": "%s:%d .. index::" % (rel, n)})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
