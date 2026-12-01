"""LibAFL oracle (0.16.1, the release :Docs shows; the clone carries the real
crates/ tree at the tag): every module-level pub item (struct, enum, trait,
fn, type, macro) of the published crates libafl, libafl_bolts, libafl_core,
libafl_targets, libafl_cc, libafl_qemu, libafl_frida, libafl_nyx,
libafl_sugar, libafl_tinyinst, libafl_unicorn, libafl_intelpt.

documented  = a rustdoc comment (/// or #[doc]) documents it: docs.rs shows
              it, and :Docs (the libafl-api frozen docs.rs set + the book)
              must find it (need=def: its rustdoc page heading or API-index
              row)
source-only = pub but undocumented
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "libafl"
SCOPE = "libafl"
TAG = "0.16.1"
CRATES = ("libafl", "libafl_bolts", "libafl_core", "libafl_targets", "libafl_cc", "libafl_qemu", "libafl_frida",
          "libafl_nyx", "libafl_sugar", "libafl_tinyinst", "libafl_unicorn", "libafl_intelpt")


def version():
    return TAG


def tree():
    d = os.path.expanduser("~/.local/share/nvim/docs/libafl/" + TAG)
    if os.path.isdir(os.path.join(d, "crates", "libafl", "src")):
        return d
    return U.src_tree("libafl", "https://github.com/AFLplusplus/LibAFL", TAG, ["/crates/", "/docs/", "/README.md"])


def extract(tree):
    rows, seen = [], set()
    for c in CRATES:
        root = os.path.join(tree, "crates", c, "src")
        if not os.path.isdir(root):
            continue
        private = U.rust_private_files(root)
        reexp = U.rust_reexported_names(root, private)
        for it in U.rust_items(root, skip=("tests", "benches", "examples", "target", "bindings")):
            if it["inner"] or it["kind"] in ("const", "static", "union", "mod"):
                continue
            mod = os.path.basename(os.path.dirname(it["file"])) if it["file"].endswith("mod.rs") \
                else os.path.splitext(os.path.basename(it["file"]))[0]
            if it["file"] in private and it["name"] not in reexp and "mod:" + mod not in reexp:
                continue      # pub in a private module, not re-exported: no API
            key = (it["name"], it["kind"])
            if key in seen:
                continue
            seen.add(key)
            rows.append({"name": it["name"], "kind": it["kind"],
                         "where": "%s:%d" % (os.path.relpath(it["file"], tree), it["line"]), "doc": it["doc"],
                         "crate": c})
    return rows


def classify(rows, docs):
    for r in rows:
        if r.get("doc"):
            r.update({"cls": "documented", "need": "def", "evidence": "rustdoc comment (%s)" % r["crate"]})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"libafl"
