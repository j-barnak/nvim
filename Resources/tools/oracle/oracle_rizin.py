"""Rizin oracle (v0.9.1, the release :Docs lists): every command of the
command-descriptor tree (librz/core/cmd_descs/*.yaml `name:` entries, at
every nesting level) - what `rizin` itself lists with `?`.
documented  = the descriptor carries a summary (rizin's own built-in help
              documents it); :Docs (the rizin book) must find the command
              name as a whole token (need=mention)
source-only = descriptors without a summary
Checked against `:DocsGrep rizin` (the frozen book.rizin.re set).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "rizin"
SCOPE = "rizin"
TAG = "v0.9.1"


def version():
    return TAG


def tree():
    return U.src_tree("rizin", "https://github.com/rizinorg/rizin", TAG, ["/librz/core/cmd_descs/", "/doc/"])


def extract(tree):
    rows, seen = [], set()
    for f in sorted(glob.glob(os.path.join(tree, "librz", "core", "cmd_descs", "cmd_*.yaml"))):
        rel = os.path.relpath(f, tree)
        lines = open(f, errors="replace").read().split("\n")
        for i, ln in enumerate(lines):
            m = re.match(r"^\s*-?\s*name:\s*\"?([^\"#]+?)\"?\s*$", ln)
            if not m or re.match(r"^name:", ln):
                continue
            nm = m.group(1).strip()
            if not nm or nm in seen or " " in nm:
                continue
            ind = len(ln) - len(ln.lstrip(" -"))
            summ, isarg, iscmd = False, False, False
            for k in range(i + 1, min(i + 8, len(lines))):
                if re.match(r"^\s*-\s*name:", lines[k]):
                    break
                if re.match(r"^\s*summary:\s*\S", lines[k]):
                    summ = True
                if re.match(r"^\s*(type|entries|text|comment|arg_str):", lines[k]):
                    isarg = True
                if re.match(r"^\s*(cname|subcommands|args|handler|type: RZ_CMD_DESC_TYPE)", lines[k]):
                    iscmd = True
            if isarg and not iscmd:
                continue
            seen.add(nm)
            rows.append({"name": nm, "kind": "command", "where": "%s:%d" % (rel, i + 1), "summary": summ})
    return rows


def classify(rows, docs):
    for r in rows:
        if r.get("summary"):
            r.update({"cls": "documented", "need": "mention", "evidence": "cmd_descs summary (built-in help)"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
