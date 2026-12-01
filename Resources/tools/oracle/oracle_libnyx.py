"""libnyx oracle (nyx-fuzz/libnyx main, what :Docs shows): the C API the
crate exports (libnyx/src/ffi.rs `pub extern "C" fn nyx_*`), the Rust
pub items of libnyx/src/lib.rs, and the config keys of config/src/config.rs.
documented  = README.md names it, or a rustdoc comment documents it
              (need=mention)
source-only = the rest
Checked against `:DocsGrep libnyx`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "libnyx"
SCOPE = "libnyx"


def version():
    return "main"


def tree():
    return U.src_tree("libnyx", "https://github.com/nyx-fuzz/libnyx", "main", [])


def extract(tree):
    rows, seen = [], set()
    for it in U.rust_items(os.path.join(tree, "libnyx", "src")):
        if it["kind"] in ("fn", "struct", "enum", "trait", "type") and (it["name"], it["kind"]) not in seen:
            seen.add((it["name"], it["kind"]))
            rows.append({"name": it["name"], "kind": it["kind"], "doc": it["doc"],
                         "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"])})
    ffi = os.path.join(tree, "libnyx", "src", "ffi.rs")
    for m in re.finditer(r'pub (?:unsafe )?extern "C" fn (\w+)', open(ffi).read()):
        if (m.group(1), "fn") not in seen:
            seen.add((m.group(1), "fn"))
            rows.append({"name": m.group(1), "kind": "ffi", "where": "libnyx/src/ffi.rs"})
    return rows


def classify(rows, docs):
    text = open(os.path.join(docs.tree, "README.md"), errors="replace").read()
    for r in rows:
        if r.get("doc") or re.search(r"\b%s\b" % re.escape(r["name"]), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "README / rustdoc"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return None
