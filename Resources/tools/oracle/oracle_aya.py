"""Aya oracle (aya-v0.16.0, the newest release :Docs lists): every module-level
pub item (struct, enum, trait, fn, type, macro, mod) of the user-facing crates
aya, aya-obj, aya-log, aya-build (user space) and aya-ebpf, aya-log-ebpf
(kernel side), generated bindings excluded.

documented  = carries a rustdoc comment (/// or #[doc]) at the tag: docs.rs
              renders it, so :Docs must find it (need=mention: the book or
              the API index naming it is enough)
source-only = pub but undocumented
Methods are not listed (their names - load, attach, pin - are not lookups
on their own); the types that own them are.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "aya"
SCOPE = "aya"
TAG = "aya-v0.16.0"
CRATES = ("aya", "aya-obj", "aya-log", "aya-build", "ebpf/aya-ebpf", "ebpf/aya-log-ebpf")


def version():
    return TAG


def tree():
    return U.src_tree("aya", "https://github.com/aya-rs/aya", TAG,
                      ["/aya/", "/aya-obj/", "/aya-log/", "/aya-build/", "/ebpf/", "/README.md"])


def extract(tree):
    rows = []
    for c in CRATES:
        root = os.path.join(tree, c, "src")
        if not os.path.isdir(root):
            continue
        for it in U.rust_items(root, skip=("tests", "benches", "examples", "generated", "bindings")):
            if it["inner"] or it["kind"] in ("const", "static", "union"):
                continue
            rel = os.path.relpath(it["file"], tree)
            if "/generated/" in rel or "bindings" in rel:
                continue
            rows.append({"name": it["name"], "kind": it["kind"], "where": "%s:%d" % (rel, it["line"]),
                         "doc": it["doc"], "crate": c.split("/")[-1]})
    return rows


def classify(rows, docs):
    for r in rows:
        if r.get("doc"):
            r.update({"cls": "documented", "need": "mention", "evidence": "rustdoc comment (%s)" % r["crate"]})
        else:
            r["cls"] = "source-only"
        if r["kind"] == "macro":
            r["query"] = r["name"]
    return rows


def expected_page(row):
    return r"aya"
