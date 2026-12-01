#!/usr/bin/env python3
"""Mutation canaries for the :Docs verification suite (VERIFY_PLAN.md §3).

    docs_canaries.py [--entry KEY ...] [--mutation NAME ...] [--jobs N] [--out DIR] [--seed N]

Each mutation breaks ONE thing on a scratch copy and the suite must turn
something red that is green on the unmutated copy (the baseline, run the
same way). A mutation that turns nothing red is a hole in the suite.

  data mutations (the entry's frozen set, copied: NVIM_DOCS_FROZEN overlay;
  sites: NVIM_DOCS_DATA overlay, a symlink farm with the changed files real)
    drop_page        every index row of one page removed from index.tsv
    remove_symbol    one row removed from symbols.tsv (a name the source
                     oracle documents); judged by the oracle on that name
    corrupt_anchor   one symbols.tsv row points 7 lines off, at a line that
                     does not show the name
  code mutations (lua/config copied, patched, loaded through DOCS_DUMP_RTP;
  every headless harness of the suite runs docs_dump.lua, which honours it)
    shuffle_ranking  docs_grep_fmt.py's final order shuffled (seeded)
    disable_e        ripgrep's `-e` dropped: a query starting with "-" is a flag
    break_preview    the docs previewer shows a constant text
    break_ctrl_g     ctrl-g in a page does nothing

The suite run per copy is docs_verify_all.py --entry KEY --only
invariants,audit --fresh (the generated invariants: File / Grep / Symbol /
Menus incl. ctrl-g on every level and previews; the search audit) into <out>/canaries/<entry>/<mutation>/, plus
the oracle on the removed name for remove_symbol. Killed = the mutant's
failure ids (checklist.json) include one the baseline does not have.
Writes <out>/verify/canaries.json, which docs_verify_all.py reads for its
Canaries column. Children: docs_verify_all.run (own group, run token, all
killed on exit / SIGINT).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import concurrent.futures as cf
import csv
import datetime
import glob
import json
import os
import random
import re
import shutil
import signal
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docs_verify_all as V  # noqa: E402

CONFIG = V.CONFIG
DATA_MUTS = ["drop_page", "remove_symbol", "corrupt_anchor"]
CODE_MUTS = ["shuffle_ranking", "disable_e", "break_preview", "break_ctrl_g"]
DEFAULT_ENTRIES = ["qemu-qmp", "capstone"]

# (file under lua/config, regex, replacement): must match exactly once
CODE_PATCH = {
    "disable_e": [("docs/search.lua", r'args\[#args \+ 1\] = "-e " \.\. shq\(pat\)', 'args[#args + 1] = shq(pat)')],
    "break_preview": [("docs/search.lua", r"(local function entry_of\(lines, ft\)\n)",
                       '\\1lines = { "canary: broken preview" }\n')],
    "break_ctrl_g": [("docs.lua", r'(vim\.keymap\.set\("n", "<C-g>", function\(\))', "\\1 do return end ")],
    "shuffle_ranking": [("docs/search.lua", r'local GREP_FMT = tools_src \.\. "/docs_grep_fmt\.py"',
                         'local GREP_FMT = "@FMT@"')],
}
FMT_PATCH = (r"(\n    out\.sort\(key=key\)\n)(    return out\n)",
             "\\1    import random as _r\n    _r.Random(7).shuffle(out)\n\\2")


def log(s):
    V.log("canary: " + s)


def sub_once(text, rx, rep, what):
    new, n = re.subn(rx, rep, text, count=1)
    if n != 1:
        raise RuntimeError("%s: pattern not found (%s); the mutation is stale" % (what, rx))
    return new


def make_code_overlay(mut, d):
    """A copy of lua/config with the mutation applied; returns the rtp dir."""
    rtp = os.path.join(d, "rtp")
    shutil.copytree(os.path.join(CONFIG, "lua", "config"), os.path.join(rtp, "lua", "config"))
    for rel, rx, rep in CODE_PATCH[mut]:
        p = os.path.join(rtp, "lua", "config", rel)
        if mut == "shuffle_ranking":
            fmt = os.path.join(d, "docs_grep_fmt.py")
            src = open(os.path.join(HERE, "docs_grep_fmt.py"), encoding="utf-8").read()
            open(fmt, "w", encoding="utf-8").write(sub_once(src, FMT_PATCH[0], FMT_PATCH[1], "docs_grep_fmt.py"))
            rep = rep.replace("@FMT@", fmt)
        txt = open(p, encoding="utf-8").read()
        open(p, "w", encoding="utf-8").write(sub_once(txt, rx, rep, rel))
    return rtp


def overlay(root, keep_real, d, name):
    """A symlink farm of root with the dir keep_real (relative) copied for real."""
    o = os.path.join(d, name)
    os.makedirs(o)
    first = keep_real.split(os.sep)[0]
    for x in os.listdir(root):
        if x != first:
            os.symlink(os.path.join(root, x), os.path.join(o, x))
    # the path down to keep_real: real dirs with symlinked siblings
    cur_src, cur_dst = root, o
    parts = keep_real.split(os.sep)
    for i, part in enumerate(parts):
        cur_src = os.path.join(cur_src, part)
        cur_dst = os.path.join(cur_dst, part)
        if i == len(parts) - 1:
            shutil.copytree(cur_src, cur_dst, symlinks=True)
        else:
            os.makedirs(cur_dst)
            for x in os.listdir(cur_src):
                if x != parts[i + 1]:
                    os.symlink(os.path.join(cur_src, x), os.path.join(cur_dst, x))
    return o


def symbols_file(e):
    """(kind, base root, rel dir holding symbols.tsv) for the entry's first symbol index."""
    for rel in e.frozen:
        top = rel.split("/")[0]
        if os.path.isfile(os.path.join(V.FROZEN, top, "symbols.tsv")):
            return "frozen", V.FROZEN, top
    for p in e.providers:
        for f in sorted(glob.glob(os.path.join(V.DATA, p, "*", "site", "symbols.tsv")), reverse=True):
            return "data", V.DATA, os.path.relpath(os.path.dirname(f), V.DATA)
    return None, None, None


def oracle_names(e):
    for f in e.oracle_files:
        projs, _deps = V.oracle_projects(f)
        for p in projs:
            tsv = os.path.join(V.ORACLE_SHARED, "oracle", p + ".tsv")
            if os.path.exists(tsv):
                with open(tsv, encoding="utf-8") as fh:
                    rows = list(csv.DictReader(fh, delimiter="\t"))
                return p, {r["name"] for r in rows if r.get("class") == "documented" and r.get("found") == "yes"}
    return None, set()


def make_data_mutation(mut, e, d, rnd):
    """Returns (env, info) for the mutant copy."""
    kind, base, rel = symbols_file(e)
    if mut == "drop_page":
        rel = next((r.split("/")[0] for r in e.frozen if glob.glob(os.path.join(V.FROZEN, r.split("/")[0], "*.tsv"))), None)
        if not rel:
            raise LookupError("no frozen index for drop_page")
        kind, base = "frozen", V.FROZEN
    if not rel:
        raise LookupError("no symbols.tsv")
    o = overlay(base, rel, d, "frozen" if kind == "frozen" else "data")
    env = {"NVIM_DOCS_FROZEN" if kind == "frozen" else "NVIM_DOCS_DATA": o}
    sdir = os.path.join(o, rel)
    info = {}
    if mut == "drop_page":
        idx = sorted(f for f in glob.glob(os.path.join(sdir, "*.tsv")) if not f.endswith("symbols.tsv"))[0]
        lines = open(idx, encoding="utf-8").read().splitlines()
        urls = sorted({ln.split("\t")[-1].split("#")[0] for ln in lines if "\t" in ln})
        u = rnd.choice(urls)
        os.unlink(idx) if os.path.islink(idx) else None
        keep = [ln for ln in lines if ln.split("\t")[-1].split("#")[0] != u]
        open(idx, "w", encoding="utf-8").write("\n".join(keep) + "\n")
        info = {"page": u, "rows_removed": len(lines) - len(keep), "index": os.path.relpath(idx, o)}
    else:
        sf = os.path.join(sdir, "symbols.tsv")
        lines = open(sf, encoding="utf-8").read().splitlines()
        proj, names = oracle_names(e)
        idxs = [i for i, ln in enumerate(lines) if ln.split("\t")[0] in names] if mut == "remove_symbol" and names \
            else list(range(len(lines)))
        if not idxs:
            raise LookupError("no symbols.tsv row to mutate")
        i = rnd.choice(idxs)
        f = lines[i].split("\t")
        if mut == "remove_symbol":
            del lines[i]
            info = {"symbol": f[0], "oracle_project": proj}
        else:
            # point 7+ lines away, at a line that does not show the name
            f[-1] = str(int(f[-1]) + 7)
            lines[i] = "\t".join(f)
            info = {"symbol": f[0], "line": f[-1]}
        open(sf, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return env, info


def suite(e, d, env, args, tag):
    out = os.path.join(d, "reports")
    env = dict(env)
    env["DOCS_ROOT_OUT"] = os.path.join(d, "root_entries")
    # mutants must not add to the permanent regression cases
    env["DOCS_INV_REGRESSIONS"] = os.path.join(d, "invariants_regressions.jsonl")
    cmd = [sys.executable, os.path.join(HERE, "docs_verify_all.py"), "--entry", e.key, "--only",
           "invariants,audit", "--fresh", "--jobs", "1", "--out", out]
    rc, tail = V.run(cmd, tag, args.timeout, os.path.join(d, "suite.log"), env=env)
    try:
        js = json.load(open(os.path.join(out, "checklist.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None, "suite did not finish (rc %s): %s" % (rc, tail[-600:])
    ids = set()
    for col, c in js["entries"].get(e.key, {}).get("cells", {}).items():
        for f in c.get("failures") or []:
            ids.add("%s: %s" % (col, f["id"]))
    return ids, None


def oracle_on(e, d, env, name, proj, args, tag):
    if not proj:
        return None
    ora = os.path.join(d, "ora")
    env = dict(env, ORACLE_SCRATCH=ora)
    cmd = [sys.executable, os.path.join(HERE, "oracle", "oracle_run.py"), "--project", proj, "--name", name,
           "--no-report", "--fresh", "--jobs", "1"]
    V.run(cmd, tag, args.timeout, os.path.join(d, "oracle.log"), env=env)
    tsv = os.path.join(ora, "oracle", proj + ".tsv")
    if not os.path.exists(tsv):
        return None
    with open(tsv, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r["name"] == name:
                return r.get("found")
    return None


def run_entry(e, muts, args, base_dir):
    rnd = random.Random("%s:%s" % (args.seed, e.key))
    ed = os.path.join(base_dir, V.walk_slug(e.key))
    shutil.rmtree(ed, ignore_errors=True)
    os.makedirs(ed)
    res = {"key": e.key, "mutations": {}, "seed": args.seed}
    bd = os.path.join(ed, "baseline")
    os.makedirs(bd)
    base_ids, err = suite(e, bd, {}, args, "can-%s-base" % V.slug(e.key))
    if base_ids is None:
        res["error"] = "baseline: " + err
        return res
    res["baseline_failures"] = len(base_ids)

    def one(mut):
        try:
            V._oomguard.wait_for_memory()
        except Exception:
            pass
        d = os.path.join(ed, mut)
        os.makedirs(d)
        r = {"mutation": mut}
        try:
            if mut in CODE_MUTS:
                env = {"DOCS_DUMP_RTP": make_code_overlay(mut, d)}
                info = {}
            else:
                env, info = make_data_mutation(mut, e, d, random.Random(rnd.random()))
        except LookupError as ex:
            r.update({"status": "n/a", "why": str(ex)})
            return r
        except RuntimeError as ex:
            r.update({"status": "stale", "why": str(ex)})
            return r
        r["info"] = info
        ids, err = suite(e, d, env, args, "can-%s-%s" % (V.slug(e.key), mut))
        if ids is None:
            r.update({"status": "error", "why": err})
            return r
        new = sorted(ids - base_ids)
        if mut == "remove_symbol" and info.get("oracle_project"):
            b = oracle_on(e, os.path.join(d, "ob"), {}, info["symbol"], info["oracle_project"], args, "can-ob")
            m = oracle_on(e, d, env, info["symbol"], info["oracle_project"], args, "can-om")
            r["oracle"] = {"baseline": b, "mutant": m}
            if b == "yes" and m and m != "yes":
                new.append("Oracle: %s %r not found" % (info["oracle_project"], info["symbol"]))
        r.update({"status": "killed" if new else "survived", "new_failures": new[:30], "n_new": len(new)})
        log("%s %s: %s (%d new failures)" % (e.key, mut, r["status"], len(new)))
        return r

    with cf.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for r in ex.map(one, muts):
            res["mutations"][r["mutation"]] = r
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--entry", action="append", default=[])
    ap.add_argument("--mutation", action="append", default=[], help="(default: all) %s" % ", ".join(DATA_MUTS + CODE_MUTS))
    ap.add_argument("--jobs", type=int, default=1, help="mutants at once per entry")
    ap.add_argument("--seed", type=int, default=int(datetime.date.today().strftime("%Y%m%d")))
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--out", default=V.OUT_DEFAULT)
    args = ap.parse_args(argv)
    try:
        os.nice(10)
    except OSError:
        pass
    signal.signal(signal.SIGINT, V._on_signal)
    signal.signal(signal.SIGTERM, V._on_signal)
    import atexit
    atexit.register(V.kill_all)
    muts = args.mutation or (DATA_MUTS + CODE_MUTS)
    vdir = os.path.join(args.out, "verify")
    base_dir = os.path.join(vdir, "canaries")
    os.makedirs(base_dir, exist_ok=True)
    ents, groups = V.enumerate_entries(base_dir, 300)
    a = argparse.Namespace(all=False, entry=args.entry or DEFAULT_ENTRIES, focus=False)
    sel = V.select(ents, groups, a)
    V.load_scopes(sel, base_dir, 300)
    V.map_tests(sel, a)
    t0 = time.time()
    out = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "seed": args.seed, "entries": {}}
    cf_path = os.path.join(vdir, "canaries.json")
    try:
        out["entries"] = json.load(open(cf_path, encoding="utf-8")).get("entries", {})
    except (OSError, ValueError):
        pass
    for e in sel:
        out["entries"][e.key] = run_entry(e, muts, args, base_dir)
        with open(cf_path, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
    killed = sum(m.get("status") == "killed" for r in out["entries"].values() for m in r.get("mutations", {}).values())
    total = sum(m.get("status") in ("killed", "survived") for r in out["entries"].values()
                for m in r.get("mutations", {}).values())
    log("done in %.0f min: %d/%d mutations killed; %s" % ((time.time() - t0) / 60, killed, total, cf_path))
    return 0 if killed == total else 1


if __name__ == "__main__":
    sys.exit(main())
