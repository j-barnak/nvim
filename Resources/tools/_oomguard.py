"""Keep :Docs build/test/oracle jobs from taking the machine (and the owner's
editor and terminal sessions) down when memory runs out.

Imported for its side effects by every :Docs tool entry point (via _toolpy and
the oracle/verify/test runners). It:

  * raises this process's oom_score_adj to 1000, so when RAM + swap run out the
    kernel kills these jobs (and everything they spawn: rg, pandoc, nvim, cargo
    inherit the value) before anything interactive. Raising it needs no
    privileges; nothing here ever lowers it.
  * points TMPDIR at ~/Scratch/tmp (a real disk) unless the caller set one:
    /tmp is a RAM-backed tmpfs on this machine, so big temp files there eat
    the same memory the jobs need. Set DOCS_KEEP_TMPDIR=1 to opt out.
  * wait_for_memory(): heavy steps call it before starting; it blocks until
    MemAvailable is above DOCS_MIN_FREE_MB (default 3072) so parallel agents
    queue instead of pushing the machine into swap.
"""
import os
import time

OOM_ADJ = "1000"


def _raise_oom_score():
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write(OOM_ADJ)
    except OSError:
        pass


def _scratch_tmpdir():
    if os.environ.get("DOCS_KEEP_TMPDIR") == "1":
        return
    cur = os.environ.get("TMPDIR", "")
    if cur and not cur.startswith("/tmp"):
        return
    d = os.path.join(os.path.expanduser("~"), "Scratch", "tmp")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        return
    os.environ["TMPDIR"] = d
    try:
        import tempfile
        tempfile.tempdir = d
    except Exception:
        pass


def mem_available_mb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 1 << 30


def wait_for_memory(min_mb=None, poll=5.0, max_wait=1800):
    """Block until MemAvailable >= min_mb (or max_wait seconds pass)."""
    if min_mb is None:
        min_mb = int(os.environ.get("DOCS_MIN_FREE_MB", "3072"))
    t0 = time.time()
    while mem_available_mb() < min_mb and time.time() - t0 < max_wait:
        time.sleep(poll)


_raise_oom_score()
_scratch_tmpdir()
