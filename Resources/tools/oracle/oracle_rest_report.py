#!/usr/bin/env python3
"""Summary of the "rest of the root" oracles: reads every TSV the
oracle_rest_run.py projects wrote ($ORACLE_SCRATCH/oracle/<project>.tsv)
and writes one section (per-project table + defects grouped by owner and
cause, with counts and examples) to reports/ORACLE_REST.md, which is then
appended to reports/ORACLE.md between markers (replaced on each run).

    oracle_rest_report.py [--modules python man books ...]
"""
import argparse
import collections
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle_common as C  # noqa: E402
import oracle_rest_run  # noqa: E402

MODULES = ["python", "pydoc", "cmake", "rust_std", "rust_reference", "rust_books", "crates", "ocaml", "haskell", "mil",
           "cppreference", "cppstd", "cstd", "z3", "sqlite", "sfml", "sdl2", "sdl3", "opengl", "systemd",
           "docker", "podman", "ansible", "ns3", "herdtools7", "man", "bash", "uefi", "coreboot", "uboot",
           "osdev", "multiboot", "sel4", "netbsd", "bionic", "winsdk", "wdkddi", "pe", "macho", "x86",
           "rbil", "spdm", "lkl", "gem5", "cryptocoding", "books"]
FOCUS = ["python", "pydoc", "rust_std", "rust_reference", "rust_books", "cppstd", "cstd", "cppreference",
         "man", "osdev", "docker", "cmake", "qemu_qmp", "qemu_internals", "tame_qemu", "cilium", "gdb_python"]
BEGIN = "<!-- ORACLE-REST BEGIN -->"
END = "<!-- ORACLE-REST END -->"


NOT_RUN = [
    ("codeql", "CodeQL (library classes)", "not downloaded: data/codeql holds only tags.txt (the entry clones "
     "github/codeql /docs on first open), so :DocsGrep/:DocsSymbol/:DocsFile codeql have nothing; no oracle run"),
    ("android-kernel", "Android kernel (ACK)", "not downloaded (data/android-kernel is empty); the kernel API "
     "itself is the Linux oracle's"),
]


def recause(r):
    """A few causes the shared runner words from its own vantage point,
    restated where the oracle knows better (the TSVs keep the original)."""
    c = r.get("cause") or ""
    if r.get("kind") == "py:__all__" and c.startswith("content: upstream docs mention it"):
        return ("search: qualified name (module.NAME) finds nothing; the module page lists NAME unqualified",
                "search")
    if "resolves to no :Docs scope" in c:
        return (c, "search")
    return (c, r.get("owner") or "?")


def norm_cause(c):
    c = re.sub(r"\(.*?\)", "(…)", c or "")
    c = re.sub(r"\d+", "N", c)
    c = re.sub(r"set '[^']*'|set \S+ resolves", "set <set> resolves", c)
    return c


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--modules", nargs="*", default=None)
    ap.add_argument("--all", action="store_true", help="every module, not only the round-3 focus entries")
    ap.add_argument("--out", default=os.path.join(C.SCRATCH, "reports", "ORACLE_REST.md"))
    a = ap.parse_args(argv)
    if a.modules is None:
        a.modules = MODULES if a.all else FOCUS
    L = ["# Source oracle: the rest of the root (languages, libraries, system tools, firmware, Windows, books)",
         "", "Generated %s by `oracle_rest_report.py` from the TSVs in `%s`." % (
             datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), C.OUT), "",
         "found = the runner's rule (oracle_common.py): a documenting :DocsGrep row within the first 5 "
         "(need=def) or a row showing the name (need=mention; any rank for members), plus the exact "
         ":DocsSymbol row first (api) and the named page first in :DocsFile (file).", "",
         "| module | project | version | names | documented | found | % | source-only | not run |",
         "|---|---|---|---|---|---|---|---|---|"]
    groups = collections.defaultdict(list)
    tot = collections.Counter()
    for m in a.modules:
        try:
            vs = oracle_rest_run.variants(m)
        except Exception as e:
            L.append("| %s | - | - | - | - | - | - | - | import failed: %s |" % (m, e))
            continue
        for v in vs:
            tsv = os.path.join(C.OUT, v.PROJECT + ".tsv")
            if not os.path.exists(tsv):
                L.append("| %s | %s | | | | | | | not run yet |" % (m, v.PROJECT))
                continue
            rows = C.read_tsv(tsv)
            d = [r for r in rows if r.get("class") == "documented"]
            f = sum(r.get("found") == "yes" for r in d)
            s = len(rows) - len(d)
            try:
                ver = v.version()
            except Exception:
                ver = "?"
            tot.update({"n": len(rows), "d": len(d), "f": f, "s": s})
            L.append("| %s | %s | %s | %d | %d | %d | %s | %d | |" % (
                m, v.PROJECT, str(ver)[:40], len(rows), len(d), f, ("%.1f" % (100.0 * f / len(d))) if d else "-", s))
            for r in rows:
                if r.get("class") == "documented" and r.get("found") != "yes":
                    c, o = recause(r)
                    groups[(o, "documented", norm_cause(c))].append((v.PROJECT, r))
                elif r.get("class") == "source-only" and r.get("cause"):
                    for c, o in zip(r["cause"].split("; "), (r.get("owner") or "").split("; ")):
                        groups[(o, "source-only", norm_cause(c))].append((v.PROJECT, r))
    L.append("| **all** | | | %d | %d | %d | %s | %d | |" % (
        tot["n"], tot["d"], tot["f"], ("%.1f" % (100.0 * tot["f"] / tot["d"])) if tot["d"] else "-", tot["s"]))
    if a.all:
        L += ["", "Entries with no oracle run:", ""]
    for k, t, why in (NOT_RUN if a.all else []):
        L.append("- **%s** (`%s`): %s" % (t, k, why))
    man = os.path.join(C.OUT, "man-pickers.tsv")
    if os.path.exists(man):
        mr = C.read_tsv(man)
        miss = [r for r in mr if r["in_section_picker"] != "yes"]
        L += ["", "Man pickers (`oracle_man_pickers.py`): %d installed page names (`man -k .`), %d not a row of "
              "their section's :Docs picker%s." % (len(mr), len(miss), (": " + ", ".join(
                  "%s(%s)" % (r["name"], r["section"]) for r in miss[:20])) if miss else "")]
    L += ["", "## Defects by owner and cause (count, projects, examples)", ""]
    by_owner = collections.defaultdict(list)
    for k, v in groups.items():
        by_owner[k[0]].append((k, v))
    for owner in sorted(by_owner, key=lambda o: -sum(len(v) for _k, v in by_owner[o])):
        items = sorted(by_owner[owner], key=lambda kv: (kv[0][1] != "documented", -len(kv[1])))
        L.append("### %s (%d)" % (owner, sum(len(v) for _k, v in items)))
        L.append("")
        for (o, cls, cause), rs in items:
            projs = collections.Counter(p for p, _r in rs)
            L.append("- **%d** %s / %s — %s" % (len(rs), cls, cause or "(no cause)",
                                                ", ".join("%s %d" % kv for kv in projs.most_common(8))))
            for p, r in rs[:4]:
                L.append("  - %s `%s` (%s, %s) rank %s; top: %s" % (p, r["name"], r.get("kind"), r.get("where", "")[:70],
                                                                  r.get("rank") or "-", (r.get("top") or "")[:90]))
        L.append("")
    text = "\n".join(L) + "\n"
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write(text)
    rep = C.REPORT
    old = open(rep, encoding="utf-8").read() if os.path.exists(rep) else ""
    block = "%s\n%s%s\n" % (BEGIN, text, END)
    if BEGIN in old and END in old:
        new = old[:old.index(BEGIN)] + block + old[old.index(END) + len(END) + 1:]
    else:
        new = old + "\n" + block
    open(rep, "w", encoding="utf-8").write(new)
    print(a.out)


if __name__ == "__main__":
    main()
