#!/usr/bin/env python3
"""Run the "rest of the root" oracles with every VERSION they list: the
module itself (what oracle_run.py --all runs: its default version) plus each
entry of its VARIANTS (other versions / sections / books), all through
oracle_run.run_project, i.e. the same checks, TSV layout and ORACLE.md
summary as every other oracle.

    oracle_rest_run.py python               default + every variant
    oracle_rest_run.py python --only python-3.11
    oracle_rest_run.py --list
Options after the module names are oracle_run.py's (--jobs, --out, --report,
--no-report, --sample, --kind, --name).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle_run as R  # noqa: E402


# :DocsGrep <set> scopes a search to EVERY directory the set covers
# (M._set_scope_arg: sqlite = sqlite/src + sqlite-docs, rust = the Reference +
# rust-books, uefi = edk2 + uefi-wiki + uefi-specs); oracle_common's capture
# asks M._set_scope, which is only the first of them. Use what the command
# uses (when this docs.lua has it).
_OLD = "local scope = d._set_scope(IN.set)"
if _OLD in R.C.CAPTURE_LUA:
    R.C.CAPTURE_LUA = R.C.CAPTURE_LUA.replace(_OLD, "local scope = (d._set_scope_arg or d._set_scope)(IN.set)")


def variants(modname):
    m = importlib.import_module("oracle_" + modname)
    out = []
    if all(hasattr(m, a) for a in ("PROJECT", "SCOPE", "tree", "extract", "classify")):
        out.append(m)
    vs = getattr(m, "VARIANTS", None)
    if callable(vs):
        vs = vs()
    out += list(vs or [])
    return out


def unscoped(v, args, err):
    """The set name resolves to nothing (:DocsGrep/:DocsSymbol/:DocsFile
    <set> say "no doc set called ..."): every documented name is a miss,
    recorded with that cause; the summary goes to ORACLE.md like any run."""
    import time
    t0 = time.time()
    tree = v.tree()
    ver = v.version()
    rows = v.classify(v.extract(tree), R.C.Upstream(tree))
    note = getattr(v, "UNSCOPED_NOTE", "")
    res = []
    for r in rows:
        o = dict(r)
        o["class"] = r.get("cls", "")
        o["found"] = "no"
        o["rank"] = 0
        if o["class"] == "documented":
            o["cause"] = "search: set %r resolves to no :Docs scope (:DocsGrep/:DocsSymbol/:DocsFile %s fail)%s" % (
                v.SCOPE, v.SCOPE, (": " + note) if note else "")
            o["owner"] = "search"
        res.append(o)
    out = os.path.join(args.out, "%s.tsv" % v.PROJECT)
    R.C.write_tsv(out, res)

    class _D:
        paths = []
        set = v.SCOPE
    summary = R.summarize(v, ver, tree, _D(), res, time.time() - t0, args)
    if not args.no_report:
        with open(args.report, "a", encoding="utf-8") as fh:
            fh.write(summary)
    R.log("%s: no scope; wrote %s" % (v.PROJECT, out))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modules", nargs="*")
    ap.add_argument("--only", action="append", default=[], help="only these PROJECT names")
    ap.add_argument("--skip", action="append", default=[], help="not these PROJECT names")
    ap.add_argument("--list", action="store_true")
    a, rest = ap.parse_known_args(argv)
    rargs = R.main.__globals__["argparse"].ArgumentParser()
    rargs.add_argument("--sample", type=int, default=0)
    rargs.add_argument("--seed", type=int, default=0)
    rargs.add_argument("--jobs", type=int, default=4)
    rargs.add_argument("--kind", dest="kinds", action="append", default=[])
    rargs.add_argument("--name", dest="names", action="append", default=[])
    rargs.add_argument("--out", default=R.C.OUT)
    rargs.add_argument("--report", default=R.C.REPORT)
    rargs.add_argument("--no-report", action="store_true")
    rargs.add_argument("--fresh", action="store_true", help="ignore the checkpoint of an interrupted run")
    rargs.add_argument("--recheck-misses", action="store_true",
                       help="re-check the checkpoint's documented misses (oracle_run.py's option)")
    args = rargs.parse_args(rest)
    args.jobs = max(1, min(4, args.jobs))
    rc = 0
    for mn in a.modules:
        for v in variants(mn):
            if a.only and v.PROJECT not in a.only:
                continue
            if v.PROJECT in a.skip:
                continue
            if a.list:
                print(mn, v.PROJECT, v.SCOPE)
                continue
            try:
                res = R.run_project(v, args)
            except RuntimeError as e:
                if "no :Docs scope" not in str(e):
                    R.log("%s: FAILED %s" % (v.PROJECT, e))
                    rc = 2
                    continue
                res = unscoped(v, args, str(e))
            except Exception as e:  # one variant failing must not stop the rest
                R.log("%s: FAILED %s" % (v.PROJECT, e))
                rc = 2
                continue
            if any(r["class"] == "documented" and r["found"] != "yes" for r in res):
                rc = rc or 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
