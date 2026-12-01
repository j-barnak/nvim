"""BAP oracle (v2.5.0, the release :Docs lists): every plugin under plugins/
at the tag (what `bap --list-plugins` lists).
documented  = the plugin carries its own manual (Config.manpage / a
              DESCRIPTION in its .ml - what `bap --<plugin>-help` prints):
              need=mention
source-only = plugins without one
Checked against `:DocsGrep bap` (:Docs has the BAP wiki).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "bap"
SCOPE = "bap"
TAG = "v2.5.0"


def version():
    return TAG


def tree():
    return U.src_tree("bap", "https://github.com/BinaryAnalysisPlatform/bap", TAG,
                      ["/plugins/", "/lib/bap/bap.mli", "/README.md", "/docs/"])


def extract(tree):
    rows = []
    for d in sorted(glob.glob(os.path.join(tree, "plugins", "*"))):
        if not os.path.isdir(d):
            continue
        nm = os.path.basename(d)
        ml = "\n".join(open(f, errors="replace").read() for f in glob.glob(os.path.join(d, "*.ml")))
        rows.append({"name": nm.replace("_", "-"), "kind": "plugin", "where": "plugins/" + nm,
                     "man": bool(re.search(r"manpage|DESCRIPTION|Extension\.documentation|~doc:", ml))})
    return rows


def classify(rows, docs):
    for r in rows:
        if r.get("man"):
            r.update({"cls": "documented", "need": "mention", "evidence": "plugin manpage in source"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
