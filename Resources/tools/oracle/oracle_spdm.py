"""SPDM oracle: every SPDM request and response message (GET_VERSION /
VERSION, KEY_EXCHANGE / KEY_EXCHANGE_RSP, ...) by its request/response
code, from DMTF's reference implementation libspdm
(include/industry_standard/spdm.h at main: the codes table of DSP0274,
SPDM_<NAME> 0xNN), checked in the DSP0274 1.4.0 text :Docs spdm shows.
All documented (each is a message of the spec): the spec's message name
(without the SPDM_ prefix) must be shown by :DocsGrep spdm (need=mention).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "spdm"
SCOPE = "spdm"


def version():
    return "DSP0274 1.4.0 (codes from libspdm@%s)" % R.git_ref(tree())


def tree():
    return R.tree_at("libspdm", "https://github.com/DMTF/libspdm", "main", ["/include/industry_standard/"])


def extract(tree):
    rows = []
    t = open(os.path.join(tree, "include", "industry_standard", "spdm.h"), encoding="utf-8").read()
    for n, line in enumerate(t.split("\n"), 1):
        m = re.match(r"^#define SPDM_([A-Z_]+) (0x[0-9A-Fa-f]{2})\s*$", line)
        if not m:
            continue
        code = int(m.group(2), 16)
        kind = "request" if code >= 0x80 else "response"
        rows.append({"name": m.group(1), "kind": kind, "where": "spdm.h:%d (%s)" % (n, m.group(2)),
                     "cls": "documented", "need": "mention", "evidence": "code %s" % m.group(2)})
        if n > 200:
            break
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
