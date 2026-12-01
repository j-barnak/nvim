"""Rust std oracle: every public item of `std` at 1.100.1 (the version the
frozen doc.rust-lang.org/std pages carry: data-channel="1.100.1"), from
rustdoc's own machine-readable item list for that release,
doc.rust-lang.org/1.100.1/std/all.html (structs, enums, unions, primitives,
traits, macros, attributes, derives, functions, type aliases, trait aliases,
constants), fetched once into the oracle checkout dir.
Every item has a rustdoc page, so every one is documented; api: its exact
"std::path::Item" :DocsSymbol rust-std row must be first.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "rust-std"
SCOPE = "rust-std"
VER = "1.100.1"
KIND = {"structs": "struct", "enums": "enum", "unions": "union", "primitives": "primitive",
        "traits": "trait", "macros": "macro", "attributes": "attribute", "derives": "derive",
        "functions": "function", "types": "type", "trait-aliases": "traitalias", "constants": "constant"}


def version():
    return VER


def tree():
    d = os.path.join(R.FETCH, "rust-std-" + VER)
    f = os.path.join(d, "all.html")
    if not os.path.isfile(f):
        os.makedirs(d, exist_ok=True)
        subprocess.run(["curl", "-fsSL", "-o", f, "https://doc.rust-lang.org/%s/std/all.html" % VER],
                       check=True, timeout=120)
    return d


def extract(tree):
    t = open(os.path.join(tree, "all.html"), encoding="utf-8").read()
    secs = re.split(r'<h3 id="([\w-]+)"', t)
    rows = []
    for i in range(1, len(secs), 2):
        kind = KIND.get(secs[i], secs[i])
        for href, text in re.findall(r'<li><a href="([^"]+)">(.*?)</a></li>', secs[i + 1]):
            text = re.sub(r"<[^>]+>", "", text)
            name = text if kind == "primitive" else "std::" + text
            rows.append({"name": name, "kind": "rust:" + kind, "where": "std/" + href, "cls": "documented",
                         "need": "def", "api": kind != "primitive", "href": href,
                         "evidence": "rustdoc page std/" + href})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    if row["kind"] == "rust:primitive":
        return r"\tPrimitive Type %s$" % re.escape(row["name"])
    return r"\t\w+(?: \w+)? %s$" % re.escape(row["name"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
