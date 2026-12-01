#!/usr/bin/env python3
"""Index and symbol index of the frozen `rust-books` set: four mdBooks read
from their published, current-stable HTML (The Rust Programming Language,
the Rustonomicon and the Cargo Book on doc.rust-lang.org, the Async Book on
rust-lang.github.io).

    rust_books_idx.py index
        Resources/docs/rust-books/index.tsv, category<TAB>title<TAB>url: the
        category is the book, the rows are its chapters in the book's own
        sidebar order (mdBook's toc.html), titled with the book's numbering
        ("4.2. References and Borrowing"). A sidebar entry with no page (a
        draft chapter) has no row. Then: `docsbuild.py --delay 1 set
        rust-books` (recipe `main  mdbook,anc,abs`).

    rust_books_idx.py symbols
        Resources/docs/rust-books/symbols.tsv (name<TAB>kind<TAB>url<TAB>line)
        from the built pages:
          cargo:command   every command page of the Cargo Book ("cargo build",
                          from commands/cargo-build.html; line 1)
          cargo:manifest  every Cargo.toml key the manifest / workspace /
                          profile / features references head ("The `version`
                          field" -> version, "[profile.*]" tables, `opt-level`)
          cargo:config    every .cargo/config.toml key (reference/config.html
                          "#### `build.jobs`" headings)
          cargo:env       every CARGO_* / RUST* environment variable the
                          environment-variables page defines (a list item
                          that opens with it)
          book:chapter    every chapter of the other three books, by its
                          title without the number ("References and
                          Borrowing"; line 1), so :DocsSymbol jumps to it
        A name is kept only when it is written on its page.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "rust-books"
BOOKS = [("The Rust Programming Language", "https://doc.rust-lang.org/book/"),
         ("The Rustonomicon", "https://doc.rust-lang.org/nomicon/"),
         ("Asynchronous Programming in Rust (Async Book)", "https://rust-lang.github.io/async-book/"),
         ("The Cargo Book", "https://doc.rust-lang.org/cargo/")]
CARGO = BOOKS[3][1]


def toc(base):
    from bs4 import BeautifulSoup
    s = BeautifulSoup(d.decode(d.fetch(base + "toc.html", delay=1.0)[0]), "lxml")
    rows, seen = [], set()
    for a in s.select("ol.chapter a[href]"):
        href = a["href"]
        if "://" in href or not href.endswith(".html"):
            continue
        url = urllib.parse.urljoin(base, href)
        if url in seen:
            continue
        seen.add(url)
        title = " ".join(a.get_text(" ", strip=True).split())
        rows.append((title, url))
    return rows


def index_cmd():
    out = []
    for book, base in BOOKS:
        for title, url in toc(base):
            out.append("%s\t%s\t%s\n" % (book, title, url))
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"), "".join(out))
    print("%s: %d chapters" % (SET, len(out)))


def lines_of(url):
    t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
    return None if t is None else t.split("\n")


def symbols_cmd():
    rows = []
    for l in (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines():
        c = l.split("\t")
        if len(c) == 3:
            rows.append(c)
    out, seen = [], set()

    def add(name, kind, url, n, text):
        name = name.strip()
        if not name or (name, url) in seen or name not in text:
            return
        seen.add((name, url))
        out.append((name, kind, url, n))

    for book, title, url in rows:
        lines = lines_of(url)
        if lines is None:
            continue
        text = re.sub(r"\\(.)", r"\1", "\n".join(lines))
        rel = url[len(CARGO):] if url.startswith(CARGO) else None
        if rel is None:
            add(re.sub(r"^[0-9.]+\s+", "", title), "book:chapter", url, 1, text)
            continue
        m = re.match(r"commands/cargo-([a-z-]+)\.html$", rel)
        if m:
            add("cargo " + m.group(1), "cargo:command", url, 1, text)
            continue
        if rel in ("reference/manifest.html", "reference/workspaces.html",
                   "reference/profiles.html", "reference/features.html",
                   "reference/cargo-targets.html", "reference/specifying-dependencies.html"):
            for i, l in enumerate(lines, 1):
                if not l.startswith("#"):
                    continue
                for k in re.findall(r"`([a-z][a-z0-9_.*-]*|\[[a-z.*-]+\])`", l):
                    add(k, "cargo:manifest", url, i, text)
        elif rel == "reference/config.html":
            for i, l in enumerate(lines, 1):
                m = re.match(r"#{3,6} `([a-z][A-Za-z0-9_.<>*-]*)`\s*$", l)
                if m:
                    add(m.group(1), "cargo:config", url, i, text)
        elif rel == "reference/environment-variables.html":
            for i, l in enumerate(lines, 1):
                m = re.match(r"\s*[-*] `((?:CARGO|RUST)[A-Z0-9_<>]*)`", l)
                if m:
                    add(m.group(1), "cargo:env", url, i, text)
    path = os.path.join(d.DOCS, SET, "symbols.tsv")
    if out:
        d.write_atomic(path, d.symbols_text(out))
    print("%s: %d symbols" % (SET, len(out)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "index":
        index_cmd()
    elif cmd == "symbols":
        symbols_cmd()
    else:
        sys.exit(__doc__)
