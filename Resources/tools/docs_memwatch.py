#!/usr/bin/env python3
"""Memory watchdog for long :Docs build/test/oracle sessions.

The kernel's OOM killer only acts once RAM *and* swap are exhausted, after the
machine has been thrashing for minutes; on 2026-12-01 it then took down the
interactive session. This watchdog acts earlier and only on :Docs jobs: every
few seconds it reads MemAvailable, and when it drops below --min-mb it sends
SIGTERM (then SIGKILL after a grace period) to the largest process that marked
itself kill-first (oom_score_adj == 1000, set by _oomguard.py and inherited by
its children). Editors, terminals and agents are never touched.

  python3 docs_memwatch.py [--min-mb 2048] [--interval 5] [--grace 20]
"""
import argparse
import os
import signal
import sys
import time


def mem_available_mb():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 1 << 30


def kill_first_procs():
    me = os.getpid()
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open(f"/proc/{pid}/oom_score_adj") as f:
                if f.read().strip() != "1000":
                    continue
            with open(f"/proc/{pid}/status") as f:
                rss = 0
                for line in f:
                    if line.startswith("VmRSS:"):
                        rss = int(line.split()[1])
                        break
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ").decode("utf-8", "replace")[:160]
            out.append((rss, int(pid), cmd))
        except (OSError, ValueError):
            continue
    return sorted(out, reverse=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-mb", type=int, default=2048)
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--grace", type=float, default=20.0)
    a = ap.parse_args()
    pending = {}
    while True:
        avail = mem_available_mb()
        now = time.time()
        for pid, t in list(pending.items()):
            if now - t > a.grace and os.path.exists(f"/proc/{pid}"):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
                pending.pop(pid, None)
            elif not os.path.exists(f"/proc/{pid}"):
                pending.pop(pid, None)
        if avail < a.min_mb:
            for rss, pid, cmd in kill_first_procs():
                if pid in pending:
                    continue
                print(time.strftime("%H:%M:%S"), f"MemAvailable {avail} MB < {a.min_mb}: "
                      f"SIGTERM pid {pid} ({rss // 1024} MB): {cmd}", flush=True)
                try:
                    os.kill(pid, signal.SIGTERM)
                    pending[pid] = now
                except OSError:
                    pass
                break
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
