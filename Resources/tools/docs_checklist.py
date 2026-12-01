#!/usr/bin/env python3
"""The per-entry :Docs checklist: scratchpad/reports/CHECKLIST.md.

    docs_checklist.py [--run] [--out FILE]

One row per root entry of :Docs (grouped rows expanded to their members,
hidden keys included) and per book of the Books menu, from:

  Resources/tools/tests/test_root_entries.py results
      (<scratchpad>/reports/root_entries/<slug>.json, one per entry; --run
      runs that test file first): opened, levels (+ rows), pages-lint,
      preview, label-first, grep (+ the negative checks), file, symbol, nav,
      source;
  walker   <scratchpad>/walk/<key>.json (docs_walk_all.py) when present;
  oracle   <scratchpad>/oracle/<project>.tsv when present (documented names
           not found; man-pickers.tsv for the man sections);
  simulation tests
           Resources/tools/tests/test_tasks_*.py that name the key (as a
           :Docs / :DocsGrep / :DocsFile / :DocsSymbol argument or a quoted
           set name);
  open defects
           every failing check's details, grouped by owner, with a repro;
  listed-only rows (opening them would build or download; the probe refuses
           that) are listed in the details, not counted as defects.

Cells: ✓ pass, ✗ fail (linked to its details), n/a (nothing of that kind; the
reason is in the details), "-" (no data yet).
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.normpath(os.path.join(HERE, "..", ".."))
SCRATCH = "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
RES = os.environ.get("DOCS_ROOT_OUT") or os.path.join(SCRATCH, "reports", "root_entries")
WALK = os.path.join(SCRATCH, "walk")
ORACLE = os.path.join(SCRATCH, "oracle")
TESTS = os.path.join(HERE, "tests")
OUT = os.path.join(SCRATCH, "reports", "CHECKLIST.md")

COLS = [("opened", ["opens"]), ("levels", ["levels", "rows"]), ("pages-lint", ["pages"]), ("preview", ["preview"]),
        ("label-first", ["label_first"]), ("grep", ["grep", "negative"]), ("file", ["file"]), ("symbol", ["symbol"]),
        ("nav", ["nav"]), ("source", ["source"]), ("no-builds", ["no_builds"])]


def slug(s):
    return re.sub(r"[^\w\-.]+", "_", s)[:80]


def anchor(*parts):
    return "d-" + re.sub(r"[^a-z0-9]+", "-", "-".join(parts).lower()).strip("-")[:90]


def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def load_json(f):
    try:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def entry_specs(en):
    sys.path.insert(0, TESTS)
    out = []
    for r in en.get("root", []):
        out.append(("root:%s" % r["key"], r["key"], r["label"]))
    for gk, g in sorted((en.get("groups") or {}).items()):
        for m in g["members"]:
            out.append(("member:%s:%s" % (gk, m), m, "%s / %s" % (g["name"].split(" (")[0], m)))
    for h in en.get("hidden", []):
        out.append(("hidden:%s" % h["key"], h["key"], h["name"] + " (hidden key)"))
    for b in en.get("books", []):
        out.append(("book:%s" % b["title"], b.get("key"), "Book: " + b["title"]))
    return out


# ── walker ──
def walker_cell(key):
    if not key:
        return "-", None
    w = load_json(os.path.join(WALK, slug(key) + ".json"))
    if not w:
        return "-", None
    fails = {c: n for c, n in (w.get("counts") or {}).items() if not c.startswith("info:")}
    part = "" if w.get("walk_complete") else " (partial)"
    if fails:
        ex = []
        for c in sorted(fails, key=lambda c: -fails[c])[:6]:
            exs = (w.get("failures") or {}).get(c) or []
            ex.append("%s (%d)%s" % (c, fails[c], (": " + str(exs[0])[:160]) if exs else ""))
        return "✗" + part, ex
    return "✓" + part, None


# ── oracle ──
def oracle_files(key):
    if not key:
        return []
    out = []
    for cand in (key, "book-" + key):
        f = os.path.join(ORACLE, cand + ".tsv")
        if os.path.exists(f):
            out.append(f)
    if re.match(r"^man\d$", key) or key == "manpages":
        f = os.path.join(ORACLE, "man-pickers.tsv")
        if os.path.exists(f):
            out.append(f)
    return out


def oracle_cell(key):
    files = oracle_files(key)
    if not files:
        return "-", None
    total = found = 0
    misses = []
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            head = fh.readline().rstrip("\n").split("\t")
            ix = {h: i for i, h in enumerate(head)}
            for line in fh:
                c = line.rstrip("\n").split("\t")
                if "class" in ix and "found" in ix:
                    if len(c) <= max(ix["class"], ix["found"]) or c[ix["class"]] != "documented":
                        continue
                    total += 1
                    if c[ix["found"]] == "yes":
                        found += 1
                    elif len(misses) < 5:
                        misses.append("%s (%s; %s)" % (c[0], c[ix["kind"]] if "kind" in ix else "", c[ix["cause"]] if "cause" in ix and len(c) > ix["cause"] else ""))
                elif "in_section_picker" in ix:
                    sec = c[ix["section"]] if "section" in ix else ""
                    if re.match(r"^man\d$", key) and sec != key[3:]:
                        continue
                    total += 1
                    if c[ix["in_section_picker"]] == "yes":
                        found += 1
                    elif len(misses) < 5:
                        misses.append("%s(%s) not in its section picker" % (c[0], sec))
    if not total:
        return "-", None
    if found == total:
        return "✓ %d/%d" % (found, total), None
    return "✗ %d/%d" % (found, total), ["%s: %d documented names not found, e.g. %s" % (", ".join(os.path.basename(f) for f in files), total - found, "; ".join(misses))]


# ── simulation tests ──
_SIM = None


def sim_index():
    global _SIM
    if _SIM is None:
        _SIM = {}
        for f in sorted(glob.glob(os.path.join(TESTS, "test_tasks_*.py"))):
            try:
                _SIM[os.path.basename(f)] = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                pass
    return _SIM


def sim_cell(key, title=None):
    if not key and not title:
        return "-"
    hits = []
    for name, text in sim_index().items():
        n = 0
        if key:
            k = re.escape(key)
            n += len(re.findall(r"(?:Docs(?:Grep|File|Symbol)?!?\s+|[\"'])%s(?=[\"'\s,)\]])" % k, text))
        if title and len(title) > 6:
            n += text.count(title)
        if n:
            hits.append("%s (%d)" % (name.replace("test_tasks_", "").replace(".py", ""), n))
    return ", ".join(hits) if hits else "none"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="run test_root_entries.py first")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.run:
        subprocess.run([sys.executable, "-m", "unittest", os.path.join(TESTS, "test_root_entries.py")], cwd=CONFIG)
    en = load_json(os.path.join(RES, "enum.json"))
    if not en:
        print("no enumeration at %s: run test_root_entries.py (or --run)" % RES, file=sys.stderr)
        return 1
    specs = entry_specs(en)
    rows, details = [], []
    by_owner = collections.defaultdict(list)
    tot = collections.Counter()
    for spec, key, label in specs:
        r = load_json(os.path.join(RES, slug(spec) + ".json"))
        cells = []
        dlines = []
        title = spec[5:] if spec.startswith("book:") else None
        if not r:
            cells = ["-"] * len(COLS)
        else:
            checks = r.get("checks") or {}
            for col, names in COLS:
                st = [checks.get(n, {}).get("status") for n in names if n in checks]
                if not st:
                    cells.append("-")
                    continue
                if "fail" in st:
                    an = anchor(spec, col)
                    cells.append("[✗](#%s)" % an)
                    tot[col + " ✗"] += 1
                    dlines.append('<a id="%s"></a>**%s**' % (an, col))
                    for n in names:
                        c = checks.get(n) or {}
                        if c.get("status") != "fail":
                            continue
                        for d in c.get("details") or []:
                            dlines.append("- [%s] %s" % (d.get("owner"), esc(d.get("detail"))[:600]))
                            by_owner[d.get("owner") or "unassigned"].append((spec, n, d.get("detail"), r.get("repro")))
                elif all(s == "n/a" for s in st):
                    cells.append("n/a")
                    tot[col + " n/a"] += 1
                else:
                    cells.append("✓")
                    tot[col + " ✓"] += 1
        wc, wex = walker_cell(key if not spec.startswith("book:") else None)
        if wex:
            an = anchor(spec, "walker")
            wc = "[%s](#%s)" % (wc, an)
            dlines.append('<a id="%s"></a>**walker** (scratchpad/walk/%s.json)' % (an, slug(key)))
            dlines += ["- %s" % esc(x) for x in wex]
            for x in wex:
                by_owner["walker (see WALK.md; owner per class)"].append((spec, "walker", x, "python3 Resources/tools/docs_walk_all.py analyse %s" % key))
        oc, oex = oracle_cell(key)
        if oex:
            an = anchor(spec, "oracle")
            oc = "[%s](#%s)" % (oc, an)
            dlines.append('<a id="%s"></a>**oracle**' % an)
            dlines += ["- %s" % esc(x) for x in oex]
            for x in oex:
                by_owner["oracle (see ORACLE.md; owner per row)"].append((spec, "oracle", x, "python3 Resources/tools/oracle/oracle_run.py %s" % key))
        lo = ((r or {}).get("listed_only_rows") or [])
        if lo:
            dlines.append('<a id="%s"></a>**listed-only** (would build or download; refused, not a failure): %d' % (anchor(spec, "listed"), len(lo)))
            dlines += ["  - %s" % esc(x)[:300] for x in lo[:8]]
        sc = sim_cell(key, title)
        nd = sum(1 for l in dlines if l.startswith("- "))
        defects = "[%d](#%s)" % (nd, anchor(spec)) if nd else "0"
        rows.append("| %s | %s | %s | %s | %s | %s |" % (esc(label)[:70], esc(key or "-"), " | ".join(cells), wc, oc, "%s | %s" % (esc(sc), defects)))
        if dlines:
            details.append('\n<a id="%s"></a>\n### %s (`%s`)\n\nrepro: `%s`\n' % (anchor(spec), esc(label), spec, (r or {}).get("repro", "")))
            details += dlines
    L = ["# :Docs per-entry checklist", "",
         "Generated %s by Resources/tools/docs_checklist.py from Resources/tools/tests/test_root_entries.py results "
         "(%s), the walker (scratchpad/walk), the oracle (scratchpad/oracle) and test_tasks_*.py." % (time.strftime("%F %T"), RES), "",
         "%d entries: %d root rows, %d group members, %d hidden keys, %d books. ✓ pass, ✗ fail (click for details), n/a nothing of that kind, - no data." % (
             len(specs), len(en.get("root", [])), sum(len(g["members"]) for g in (en.get("groups") or {}).values()), len(en.get("hidden", [])), len(en.get("books", []))), "",
         "Totals: " + ", ".join("%s %d" % (k, v) for k, v in sorted(tot.items())), "",
         "| entry | key | " + " | ".join(c for c, _ in COLS) + " | walker | oracle | simulation tests | open defects |",
         "|" + "---|" * (len(COLS) + 6)]
    L += rows
    L += ["", "## Open defects by owner", ""]
    for owner in sorted(by_owner, key=lambda o: -len(by_owner[o])):
        items = by_owner[owner]
        L += ["### %s (%d)" % (owner, len(items)), ""]
        for spec, check, det, repro in items:
            L.append("- `%s` %s: %s  \n  repro: `%s`" % (spec, check, esc(det)[:500], repro or ""))
        L.append("")
    L += ["## Details per entry", ""] + details
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    os.replace(tmp, a.out)
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
