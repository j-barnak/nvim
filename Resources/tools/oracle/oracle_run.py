#!/usr/bin/env python3
"""Run the :Docs source oracles (see oracle_common.py for the module
interface and what "found" means).

    oracle_run.py --all                 every oracle_<project>.py module
    oracle_run.py --project qemu        one (repeatable)
    oracle_run.py --project linux --sample 2000 --jobs 4
    oracle_run.py --list                the modules found
  oracle_run.py --project linux --fresh   start over (runs resume by default:
                                      finished names are kept in a checkpoint)

Writes <out>/<project>.tsv (one row per name: name, kind, class, found,
rank, page:line, ... see oracle_common.FIELDS) and appends a summary with
the defect list (grouped by cause and owner) to <report> (ORACLE.md).
Default out/report: $ORACLE_SCRATCH/oracle and $ORACLE_SCRATCH/reports/ORACLE.md.

Each name goes through the real code paths, captured from one headless nvim
per project (the docs state is cached for the run):
  grep  require("config.docs")._grep_pipeline(name, scope, {header=true}),
        i.e. exactly the live :DocsGrep command (docs_grep_fmt.py run CTX Q)
  sym   the :DocsSymbol <set> rows and fzf options (after M._list_fzf_opts)
        filtered with `fzf --filter <name>`
  file  the :DocsFile <set> rows and fzf options, the same way
--jobs (at most 4) checks run at once.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import collections
import concurrent.futures as cf
import datetime
import json
import importlib
import os
import random
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle_common as C  # noqa: E402

NOT_MODULES = {"oracle_common", "oracle_run"}


def modules():
    out = {}
    for f in sorted(os.listdir(HERE)):
        if not (f.startswith("oracle_") and f.endswith(".py")):
            continue
        name = f[:-3]
        if name in NOT_MODULES or name.endswith("_common"):
            continue
        try:
            m = importlib.import_module(name)
        except Exception as e:  # a module another agent is still writing
            sys.stderr.write("oracle: skipping %s: %s\n" % (name, e))
            continue
        if all(hasattr(m, a) for a in ("PROJECT", "SCOPE", "tree", "extract", "classify")):
            out[m.PROJECT] = m
    return out


# ── one name ────────────────────────────────────────────────────────────────

def on_disk_definition(docs, name, tre):
    """Is there a heading / definition line for `name` anywhere in the set's
    files (what the ranked rows should have offered)? -> 'path:line' or ''."""
    dirs = [p for p in docs.paths if os.path.isdir(p)]
    if not dirs:
        return ""
    try:
        p = subprocess.run(["rg", "--color=never", "-F", "-n", "--no-heading", "-g", "*.md", "-g", "*.yaml", "-g", "*.txt",
                            "-g", "!**/translations/**", "-m", "200", "-e", name] + dirs,
                           capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return ""
    for ln in p.stdout.decode("utf-8", "replace").splitlines():
        parts = ln.split(":", 2)
        if len(parts) == 3 and C.line_defines(parts[2], name, tre):
            return "%s:%s" % (parts[0].replace(C.DATA + "/", ""), parts[1])
    return ""


def fast_source_only(row, docs):
    """A source-only name resolved without a :DocsGrep run (modules with
    FAST_SOURCE_ONLY, e.g. Linux's 400k header names): in the Source API set
    -> "api"; shown by some page of the set (docs.text_names, one batched
    rg) -> "docs"; else "no" + the build cause. The 'No match' pointer is
    checked by real greps on a deterministic sample (fast_sample())."""
    name = row["name"]
    out = dict(row)
    out["class"] = row.get("cls", "")
    an = row.get("api_name") or name
    if an in docs.api_names or an in docs.site_names:
        out.update(found="api", cause="", owner="")
    elif name in docs.text_names:
        out.update(found="docs", cause="", owner="")
    else:
        out.update(found="no", cause="build: source-only name not in the Source API set", owner="build")
    out["note"] = "fast path (no grep)"
    return out


def fast_sample(name, every):
    import zlib
    return zlib.crc32(name.encode()) % every == 0


def text_names(docs, names):
    """The subset of `names` that appear as a whole word in any file of the
    set (one rg -F -w -f run)."""
    import tempfile
    dirs = [p for p in docs.paths if os.path.exists(p)]
    if not names or not dirs:
        return set()
    with tempfile.NamedTemporaryFile("w", delete=False, dir=C.WORK, suffix=".pat") as fh:
        fh.write("\n".join(sorted(names)) + "\n")
        pat = fh.name
    try:
        p = subprocess.run(["nice", "rg", "--color=never", "-o", "-I", "-w", "-F", "--no-filename", "--no-line-number",
                            "-f", pat] + dirs, capture_output=True, timeout=7200)
        return set(p.stdout.decode("utf-8", "replace").split("\n")) & set(names)
    finally:
        os.unlink(pat)


def check(row, docs, mod):
    name = row["name"]
    every = getattr(mod, "FAST_SOURCE_ONLY", 0)
    if every and row.get("cls") == "source-only" and not fast_sample(name, every):
        return fast_source_only(row, docs)
    q = row.get("query") or name
    tre = C.token_re(name)
    rows, header, partial = docs.grep(q)
    out = dict(row)
    out["class"] = row.get("cls", "")
    if rows is None:
        out.update(found="no", rank=0, cause="search: the query timed out", owner="search")
        return out
    sym_name = row.get("sym")

    own = re.compile(r"^\[[^\]]*\]\s+(?:pydoc\s+)?%s\s+\(" % re.escape(name)) if row.get("kind") == "module" else None

    def documents(r):
        # an API-index row of the name's Python spelling documents it too
        if C.row_documents(r, name, tre):
            return True
        # a module's own index-entry / page-title row ("[pydoc] click.core
        # (click 8.1.8)  (index entry)") is the answer for its name
        if own is not None and own.match(r[0]):
            return True
        # pydoc: the name-index row of exactly this name (a re-export such as
        # numpy.lib.Arrayterator lives on its implementing module's page,
        # numpy.lib._arrayterator_impl, and that row opens it)
        if row.get("kind") == "name":
            m = C.SYM_DISP.match(r[0])
            if m and m.group(1) == name and "API index" in m.group(2):
                return True
        rs = C.row_symbol(r) if sym_name else None
        return bool(rs) and rs[0] == sym_name
    doc_rank = next((i for i, r in enumerate(rows, 1) if documents(r)), 0)
    men_rank = next((i for i, r in enumerate(rows, 1) if C.row_mentions(r, name, tre)), 0)
    need = row.get("need", "def")
    if need == "def":
        rank = doc_rank
    else:
        rank = min([x for x in (doc_rank, men_rank) if x] or [0])
    limit = 10 ** 9 if row.get("member") else C.TOP
    out["rank"] = rank
    out["top"] = "%s" % (rows[0][0][:90] if rows else ("(none) " + header[:120]))
    out["page:line"] = C.page_line(rows[rank - 1]) if rank else ""
    exp = None
    try:
        exp = mod.expected_page(row) if hasattr(mod, "expected_page") else None
    except Exception:
        exp = None
    notes = []
    if isinstance(partial, str) and partial.startswith("error"):
        out.update(found="no" if out["class"] == "documented" else "no", cause="search: docs_grep_fmt.py failed: " + partial[7:],
                   owner="search", rank=0, top=partial, note="formatter error")
        return out
    if partial:
        notes.append("partial ranking")
    if rank and exp:
        r = rows[rank - 1]
        if not re.search(exp, r[2] + "\t" + r[6]):
            notes.append("documenting row is not on the expected page")
    cause = owner = ""
    if out["class"] == "documented":
        ok = 0 < rank <= limit
        out["found"] = "yes" if ok else "no"
        if not ok:
            cause, owner = grep_cause(row, docs, rows, header, doc_rank, men_rank, need, limit, tre)
        # :DocsSymbol: the exact row first for a doc-comment API symbol
        if row.get("api"):
            # "sym": the name :DocsSymbol lists when the manual writes a
            # shorter one (GDB's Block.end is the symbol gdb.Block.end)
            sname = row.get("sym") or name
            if sname in docs.sym_names or getattr(docs, "sym_live", None):
                got = docs.sym_filter(sname)
                sr = next((i for i, g in enumerate(got, 1) if C.sym_row_name(g) == sname), 0)
                out["sym_rank"] = sr or ">50"
                if sr != 1:
                    if not cause:
                        cause, owner = ("search: :DocsSymbol exact row not first (%s first)" % (C.sym_row_name(got[0]) if got else "nothing"),
                                        "search")
                    out["found"] = "no"
            else:
                out["sym_rank"] = "missing"
                if not cause:
                    cause, owner = "index: documented API symbol absent from :DocsSymbol %s" % docs.set, "build"
                out["found"] = "no"
        if row.get("file"):
            got = docs.file_filter(row.get("file_query") or name)
            fr = next((i for i, g in enumerate(got, 1) if row["file"] in g.split("\t")[0]), 0)
            out["file_rank"] = fr or "missing"
            if fr != 1:
                if not cause:
                    cause, owner = ("search: :DocsFile page not first" if fr else "index: page absent from :DocsFile"), ("search" if fr else "build")
                out["found"] = "no"
    else:
        an = row.get("api_name") or name
        in_api = an in docs.api_names or an in docs.site_names
        out["found"] = "api" if in_api else ("docs" if (doc_rank or men_rank) else "no")
        cs, os_ = [], []
        if not rows and not C.pointer_ok(header):
            cs.append("search: 'No match' header does not point to Source API / Explore source")
            os_.append("search")
        if not in_api and not rows:
            cs.append("build: source-only name not in the Source API set")
            os_.append("build")
        cause, owner = "; ".join(cs), "; ".join(os_)
    out["cause"], out["owner"] = cause, owner
    out["note"] = "; ".join(notes)
    return out


def grep_cause(row, docs, rows, header, doc_rank, men_rank, need, limit, tre):
    name = row["name"]
    via = row.get("evidence", "")
    kdoc = "kernel-doc" in via
    if doc_rank > limit or (need == "mention" and men_rank > limit):
        r = doc_rank if need == "def" else min(x for x in (doc_rank, men_rank) if x)
        return "search: ranking (documenting row at %d, want <= %d)" % (r, limit), "search"
    if need == "mention":
        if rows:
            d = on_disk_definition(docs, name, tre)
            return ("search: matching (rows shown only contain longer names)", "search")
        return ("content: upstream docs mention it, :Docs has no page with it", "content" if not kdoc else "build")
    # need == def, no documenting row at all
    in_idx = name in docs.api_names or name in docs.site_names
    if in_idx:
        return "search: API-index row exists but no ranked row documents it", "search"
    d = on_disk_definition(docs, name, tre)
    if d:
        return "search: definition on disk (%s) not among the ranked rows" % d, "search"
    if men_rank:
        if kdoc:
            return "index: kernel-doc'd name only in prose, no API-index row/heading", "build"
        return "converter: documented upstream but rendered without a heading/definition line", "converter"
    if kdoc:
        return "index: kernel-doc'd name absent from :Docs (Source API set lacks it)", "build"
    k = row.get("kind", "")
    if k.startswith(("qapi:", "hmp:", "option")):
        return "converter: upstream doc block not in the rendered pages", "converter"
    return "content: documented upstream, absent from :Docs", "content"


# ── one project ─────────────────────────────────────────────────────────────

def run_project(mod, args):
    t0 = time.time()
    tree = mod.tree()
    ver = mod.version()
    log("%s %s: tree %s" % (mod.PROJECT, ver, tree))
    rows = mod.extract(tree)
    rows = mod.classify(rows, C.Upstream(tree))
    seen, uniq = set(), []
    for r in rows:
        key = (r["name"], r["kind"].split(":")[0] if r.get("member") else r["kind"])
        if key in seen or not r["name"]:
            continue
        seen.add(key)
        uniq.append(r)
    rows = uniq
    if args.kinds:
        rows = [r for r in rows if any(r["kind"].startswith(k) for k in args.kinds)]
    if args.names:
        rows = [r for r in rows if r["name"] in args.names]
    rows.sort(key=lambda r: (r["kind"], r["name"]))   # (rg's file order varies)
    if args.sample and len(rows) > args.sample:
        rows = random.Random(args.seed).sample(rows, args.sample)
    log("%s: %d names (%s)" % (mod.PROJECT, len(rows), dict(collections.Counter(r["cls"] for r in rows))))
    docs = C.Docs(mod.SCOPE, os.path.join(C.WORK, "state-%s" % mod.PROJECT))
    log("%s: docs state %s" % (mod.PROJECT, docs.describe()))
    res = [None] * len(rows)
    # Resumable: every finished name is appended to a checkpoint; a later run
    # with the same version (and not --fresh) skips them.
    ck = os.path.join(C.WORK, "checkpoint-%s-%s.jsonl" % (mod.PROJECT, ver))
    if args.fresh and os.path.exists(ck):
        os.remove(ck)
    prev = {}
    if os.path.exists(ck):
        with open(ck, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue  # a line cut by a kill
                if args.recheck_misses and d.get("class") == "documented" and d.get("found") != "yes":
                    continue
                prev[(d["name"], d["kind"], d.get("class"), d.get("need"))] = d
    todo = []
    for i, r in enumerate(rows):
        d = prev.get((r["name"], r["kind"], r.get("cls"), r.get("need")))
        if d is not None:
            res[i] = d
        else:
            todo.append(i)
    if prev:
        log("%s: resuming, %d of %d already checked" % (mod.PROJECT, len(rows) - len(todo), len(rows)))
    done = len(rows) - len(todo)
    docs.text_names = set()
    if getattr(mod, "FAST_SOURCE_ONLY", 0):
        cand = {rows[i]["name"] for i in todo if rows[i].get("cls") == "source-only"
                and (rows[i].get("api_name") or rows[i]["name"]) not in docs.api_names}
        docs.text_names = text_names(docs, cand)
        log("%s: fast path: %d source-only names outside the Source API, %d shown by a page"
            % (mod.PROJECT, len(cand), len(docs.text_names)))
    ckf = open(ck, "a", encoding="utf-8")
    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futs = {ex.submit(check, rows[i], docs, mod): i for i in todo}
        for f in cf.as_completed(futs):
            i = futs[f]
            try:
                res[i] = f.result()
            except Exception as e:
                r = dict(rows[i])
                r.update({"class": r.get("cls", ""), "found": "no", "cause": "oracle error: %s" % e, "owner": "oracle"})
                res[i] = r
            ckf.write(json.dumps({k: res[i].get(k, "") for k in set(C.FIELDS) | {"member", "api", "cls", "parent"}}) + "\n")
            ckf.flush()
            done += 1
            if done % 1000 == 0:
                log("%s: %d/%d (%.0f s)" % (mod.PROJECT, done, len(rows), time.time() - t0))
    ckf.close()
    out = os.path.join(args.out, "%s.tsv" % mod.PROJECT)
    C.write_tsv(out, res)
    summary = summarize(mod, ver, tree, docs, res, time.time() - t0, args)
    if not args.no_report:
        os.makedirs(os.path.dirname(args.report), exist_ok=True)
        with open(args.report, "a", encoding="utf-8") as fh:
            fh.write(summary)
    log("%s: wrote %s (%.0f s)" % (mod.PROJECT, out, time.time() - t0))
    print(summary)
    return res


def summarize(mod, ver, tree, docs, res, secs, args):
    L = []
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    L.append("\n## %s %s (oracle run %s%s)\n" % (mod.PROJECT, ver, now, ", sample %d" % args.sample if args.sample else ""))
    L.append("Source: `%s` at `%s`. Scope `%s` -> %s. %d names, %.0f s, --jobs %d.\n"
             % (tree, C.tree_tag(tree), mod.SCOPE, scope_label(docs.paths),
                len(res), secs, args.jobs))
    by = collections.defaultdict(lambda: collections.Counter())
    for r in res:
        k = r["kind"].split(":")[0] if r["kind"].startswith("field:") else r["kind"]
        by[k][(r["class"], r["found"])] += 1
    L.append("| kind | documented | found | % | source-only | in Source API | in docs | neither |")
    L.append("|---|---|---|---|---|---|---|---|")
    tot = collections.Counter()
    for k in sorted(by):
        c = by[k]
        d = sum(v for (cl, _f), v in c.items() if cl == "documented")
        fy = c[("documented", "yes")]
        s = sum(v for (cl, _f), v in c.items() if cl == "source-only")
        tot.update({"d": d, "fy": fy, "s": s, "api": c[("source-only", "api")], "docs": c[("source-only", "docs")],
                    "no": c[("source-only", "no")]})
        L.append("| %s | %d | %d | %s | %d | %d | %d | %d |" % (k, d, fy, ("%.1f" % (100.0 * fy / d)) if d else "-", s,
                                                             c[("source-only", "api")], c[("source-only", "docs")], c[("source-only", "no")]))
    L.append("| **all** | %d | %d | %s | %d | %d | %d | %d |\n" % (tot["d"], tot["fy"], ("%.1f" % (100.0 * tot["fy"] / tot["d"])) if tot["d"] else "-",
                                                                 tot["s"], tot["api"], tot["docs"], tot["no"]))
    groups = collections.defaultdict(list)
    for r in res:
        if not r.get("cause"):
            continue
        if r["class"] == "documented" and r["found"] != "yes":
            groups[(r.get("owner") or "?", r["class"], re.sub(r"\(.*?\)|\d+", "N", r["cause"]))].append(r)
        elif r["class"] == "source-only":
            for c, o in zip(r["cause"].split("; "), (r.get("owner") or "").split("; ")):
                groups[(o, r["class"], c)].append(r)
    if groups:
        L.append("### Defects by cause (owner, class, count, 5 examples)\n")
        for (owner, cls, cause), rs in sorted(groups.items(), key=lambda kv: (kv[0][1] != "documented", -len(kv[1]))):
            kinds = collections.Counter(r["kind"].split(":")[0] if r["kind"].startswith("field:") else r["kind"] for r in rs)
            L.append("- **%s** / %s / **%d**: %s  (kinds: %s)" % (owner, cls, len(rs), cause,
                                                                ", ".join("%s %d" % kv for kv in kinds.most_common(6))))
            for r in rs[:5]:
                L.append("  - `%s` (%s, %s) rank %s; top row: %s%s" % (r["name"], r["kind"], r.get("where", ""), r.get("rank", ""),
                                                                    r.get("top", "")[:80], ("; " + r["cause"]) if "(" in r.get("cause", "") else ""))
        L.append("")
    return "\n".join(L) + "\n"


def scope_label(paths):
    dirs = [p.replace(C.DATA + "/", "").replace(C.FROZEN + "/", "Resources/docs/") for p in paths
            if not p.endswith(".tsv") and "/.webcache/" not in p]
    web = sum("/.webcache/" in p for p in paths)
    return ", ".join(dirs) + (" + %d web pages" % web if web else "")


def log(s):
    sys.stderr.write("[oracle %s] %s\n" % (time.strftime("%H:%M:%S"), s))
    sys.stderr.flush()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--project", action="append", default=[])
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--kind", dest="kinds", action="append", default=[], help="only kinds starting with this")
    ap.add_argument("--name", dest="names", action="append", default=[], help="only these names")
    ap.add_argument("--out", default=C.OUT)
    ap.add_argument("--report", default=C.REPORT)
    ap.add_argument("--no-report", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="ignore the checkpoint of an interrupted run")
    ap.add_argument("--recheck-misses", action="store_true",
                    help="resume, but check again the documented names the checkpoint has as not found")
    args = ap.parse_args(argv)
    args.jobs = max(1, min(4, args.jobs))
    mods = modules()
    if args.list:
        for k, m in sorted(mods.items()):
            print(k, m.SCOPE, (m.__doc__ or "").strip().split("\n")[0])
        return 0
    names = sorted(mods) if args.all else args.project
    if not names:
        ap.error("--all or --project NAME (see --list)")
    bad = [n for n in names if n not in mods]
    if bad:
        ap.error("no oracle module for %s (have: %s)" % (", ".join(bad), ", ".join(sorted(mods))))
    os.makedirs(args.out, exist_ok=True)
    rc = 0
    for n in names:
        res = run_project(mods[n], args)
        if any(r["class"] == "documented" and r["found"] != "yes" for r in res):
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
