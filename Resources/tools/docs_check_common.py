"""Shared plumbing for the per-entry check tools that docs_verify_all.py runs
(docs_src_invariants.py, docs_ui_smoke.py):

  * the CLI contract:  <tool> --entry KEY [--entry KEY ...] [--seed N]
                       [--jobs N] [--timeout S] --out DIR
  * one result file per entry, DIR/<slug>.json:
      {"key", "tool", "seed", "generated", "complete", "secs",
       "checks": {COLUMN: {"passed": N, "failures": [{"id", "msg", "owner"}],
                           "counts": {...}} | {"na": "reason"}}}
  * processes: every child runs through docs_verify_all.run() (own session,
    PR_SET_PDEATHSIG, a run token in its environment, killed with its group
    and every token holder afterwards). The token nests under the caller's
    (DOCS_VERIFY_TOKEN), so the runner's own cleanup reaches our children
    too; SIGINT / SIGTERM kill everything (and the tool's extra cleanups,
    such as private tmux servers) before exiting.
"""
import argparse
import contextlib
import fcntl
import concurrent.futures as cf
import datetime
import json
import os
import re
import signal
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docs_verify_all as DV  # noqa: E402  (process control: run, kill_all, tokens)

OWNERS = DV.OWNERS
# /tmp is RAM-backed with a small per-user quota: every child (nvim, servers,
# tmux) puts its temporary files on disk
_T = os.path.expanduser("~/Scratch/tmp")
try:
    os.makedirs(_T, exist_ok=True)
    os.environ["TMPDIR"] = _T
    import tempfile as _tf
    _tf.tempdir = _T
except OSError:
    pass
CLEANUPS = []          # callables run on exit / signal (before the token sweep)
_CLEAN_LOCK = threading.Lock()


@contextlib.contextmanager
def ls_lock():
    """One language-server session at a time across the check tools (the
    machine is shared): an flock on <scratch>/ls.lock."""
    f = open(os.path.join(DV.SCRATCH, "ls.lock"), "a+")
    try:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if DV.STOP.is_set():
                    raise KeyboardInterrupt
                time.sleep(1)
        yield
    finally:
        try:
            fcntl.flock(f, fcntl.LOCK_UN)
        except OSError:
            pass
        f.close()


def mem_available_mb():
    try:
        with open("/proc/meminfo") as fh:
            for ln in fh:
                if ln.startswith("MemAvailable:"):
                    return int(ln.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return 1 << 30


def wait_mem(min_mb=3072, what="nvim"):
    """Start nothing big while the machine is short of memory (the kernel
    OOM killer took a whole session down once)."""
    t0 = time.time()
    while mem_available_mb() < min_mb:
        if DV.STOP.is_set():
            raise KeyboardInterrupt
        if time.time() - t0 > 5 and int(time.time() - t0) % 60 < 2:
            DV.log("waiting for %d MB available before starting %s (now %d MB)" % (min_mb, what, mem_available_mb()))
        time.sleep(2)


# every nvim the tools start: the first the OOM killer takes, low priority
LAUNCH = ["choom", "-n", "1000", "--", "nice", "-n", "10"] if os.path.exists("/usr/bin/choom") else ["nice", "-n", "10"]


def slug(key):
    return re.sub(r"[^\w\-.]+", "_", key)[:80]


def setup_token(tool_tag):
    """Nest our run token under the caller's, export it to every child
    (including ones not started through DV.run, e.g. tmux servers)."""
    parent = os.environ.get(DV.TOKEN_VAR)
    DV.RUN_ID = ("%s/" % parent if parent else "") + "%s%d.%d" % (tool_tag, os.getpid(), int(time.time()))
    os.environ[DV.TOKEN_VAR] = DV.RUN_ID + ":main"


def cleanup():
    with _CLEAN_LOCK:
        fns = list(CLEANUPS)
    for fn in fns:
        try:
            fn()
        except Exception:
            pass
    DV.kill_all()


def _on_signal(signum, _frame):
    DV.STOP.set()
    DV.log("signal %d: killing every child" % signum)
    cleanup()
    os._exit(130 if signum == signal.SIGINT else 143)


def install_signals():
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGHUP, _on_signal)


def nice(n=10):
    try:
        os.nice(n)
    except OSError:
        pass


class Column(object):
    """One column's result for one entry."""

    def __init__(self):
        self.passed = 0
        self.failures = []
        self.counts = {}
        self.na_reason = None
        self.notes = []

    def ok(self, n=1):
        self.passed += n

    def fail(self, fid, msg, owner):
        assert owner in OWNERS, owner
        if any(f["id"] == fid and f["msg"] == msg[:2000] for f in self.failures):
            return
        self.failures.append({"id": fid, "msg": msg[:2000], "owner": owner})

    def count(self, k, n=1):
        self.counts[k] = self.counts.get(k, 0) + n

    def na(self, why):
        self.na_reason = why

    def to_json(self):
        if self.na_reason and not self.passed and not self.failures:
            d = {"na": self.na_reason}
            if self.counts:
                d["counts"] = self.counts
            return d
        d = {"passed": self.passed, "failures": self.failures, "counts": self.counts}
        if self.notes:
            d["notes"] = self.notes[:50]
        return d


def write_result(out_dir, key, tool, seed, column, col, complete, secs, extra=None):
    os.makedirs(out_dir, exist_ok=True)
    d = {"key": key, "tool": tool, "seed": seed,
         "generated": datetime.datetime.now().isoformat(timespec="seconds"),
         "complete": bool(complete), "secs": round(secs, 1), "checks": {column: col.to_json()}}
    if extra:
        d["detail"] = extra
    f = os.path.join(out_dir, slug(key) + ".json")
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, f)
    return f


def base_args(desc, jobs, timeout):
    ap = argparse.ArgumentParser(description=desc)
    ap.add_argument("--entry", action="append", required=True, help="entry key (repeatable)")
    ap.add_argument("--seed", type=int, default=int(datetime.date.today().strftime("%Y%m%d")))
    ap.add_argument("--jobs", type=int, default=jobs)
    ap.add_argument("--timeout", type=int, default=timeout, help="seconds per entry")
    ap.add_argument("--out", required=True)
    return ap


def run_entries(args, tool, column, fn):
    """fn(key, args, col, deadline) -> (complete, extra). Runs every entry in a
    pool of args.jobs; each entry's file is written even when fn raises."""
    install_signals()
    nice(10)
    t_all = time.time()

    def one(key):
        t0 = time.time()
        col = Column()
        complete, extra = False, None
        try:
            complete, extra = fn(key, args, col, t0 + args.timeout)
        except Exception:
            col.fail("harness.exception", traceback.format_exc()[-1500:], "test")
        if time.time() > t0 + args.timeout:
            complete = False
            col.notes.append("entry timeout (%ss) reached" % args.timeout)
        f = write_result(args.out, key, tool, args.seed, column, col, complete, time.time() - t0, extra)
        js = col.to_json()
        DV.log("%s %s: %s in %.0fs -> %s" % (tool, key, js.get("na") and ("n/a: " + js["na"]) or
                                              "%d passed, %d failed" % (js["passed"], len(js["failures"])),
                                              time.time() - t0, f))
        return key, js

    results = {}
    try:
        with cf.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
            for key, js in ex.map(one, args.entry):
                results[key] = js
    finally:
        cleanup()
    DV.log("%s: %d entries in %.0fs" % (tool, len(results), time.time() - t_all))
    bad = any(js.get("failures") for js in results.values())
    return 1 if bad else 0
