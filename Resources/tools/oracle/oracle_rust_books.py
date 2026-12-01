"""Rust books oracle: every chapter of The Rust Programming Language, the
Rustonomicon and the Cargo Book at the commits rust 1.100.1 pins as
submodules (book 1500248d, nomicon 5791ca9f, cargo 3acc79c0), and of the
Async Book (master), from each book's own src/SUMMARY.md.
Source-derived: the four SUMMARY.md files in the fetched tree are byte-equal
to the books' own src/SUMMARY.md at those commits (cargo: doc/book/src/
SUMMARY.md at 3acc79c0; checked 2026-12-01 against raw.githubusercontent).
Each chapter title must be the first :DocsFile rust-books row (file) and
its heading must be found by :DocsGrep rust-books (need=def).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "rust-books"
SCOPE = "rust-books"
BOOKS = {"book.md": "The Rust Programming Language", "nomicon.md": "The Rustonomicon",
         "cargo.md": "The Cargo Book", "async.md": "Asynchronous Programming in Rust (Async Book)"}


def version():
    return "rust 1.100.1 submodules + async-book master"


def tree():
    return os.path.join(R.FETCH, "rust-books-1.100.1")


def extract(tree):
    rows = []
    for f, book in BOOKS.items():
        for n, line in enumerate(open(os.path.join(tree, f), encoding="utf-8"), 1):
            m = re.match(r"^\s*(?:[-*]\s+)?\[(.+?)\]\((\S+?\.md)\)", line)
            if not m:
                continue
            title = re.sub(r"`", "", m.group(1)).strip()
            rows.append({"name": title, "kind": "chapter", "where": "%s %s:%d (%s)" % (book, f, n, m.group(2)),
                         "cls": "documented", "need": "def", "file": title, "book": book,
                         "evidence": "%s SUMMARY.md" % book})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"\t%s$" % re.escape(row["name"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
