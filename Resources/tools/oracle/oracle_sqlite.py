"""SQLite oracle: every public name of sqlite3.h (functions, SQLITE_* macros,
types, structs) from sqlite.h.in in the clone :Docs reads (data/sqlite/src,
at the commit it is at). documented = it stands under a CAPI3REF block (the
header's comment blocks ARE the C API reference sqlite.org/c3ref is built
from); source-only = no CAPI3REF block covers it.
Functions must also have their exact :DocsSymbol sqlite row first (api).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "sqlite"
SCOPE = "sqlite"
SRC = os.path.join(R.DATA, "sqlite", "src")
WRAPPERS = {"SQLITE_EXTERN", "SQLITE_API", "SQLITE_CDECL", "SQLITE_APICALL", "SQLITE_STDCALL",
            "SQLITE_CALLBACK", "SQLITE_SYSAPI", "SQLITE_DEPRECATED", "SQLITE_EXPERIMENTAL"}


def version():
    return "trunk@" + R.git_ref(SRC)


def tree():
    return SRC


def extract(tree):
    rows = []
    text = open(os.path.join(tree, "sqlite.h.in"), encoding="utf-8").read()
    seen = set()
    for name, kind, line, doc in R.c_decls(text, sticky="next-comment"):
        if not name.lower().startswith("sqlite") or name in WRAPPERS or name in seen:
            continue
        seen.add(name)   # (typedef struct sqlite3 sqlite3: one row)
        rows.append({"name": name, "kind": "c:" + kind, "where": "sqlite.h.in:%d" % line,
                     "cls": "documented" if doc else "source-only", "need": "def",
                     "api": kind == "function" and doc,
                     "evidence": "CAPI3REF block above sqlite.h.in:%d" % line if doc else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
