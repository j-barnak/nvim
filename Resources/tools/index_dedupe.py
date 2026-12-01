#!/usr/bin/env python3
"""One row per page in a frozen set's index.

    index_dedupe.py SET_DIR/index.tsv [--dry-run] [--keep URL=TITLE-PREFIX ...]

An index that lists the same URL twice shows the page twice in :Docs pickers
and makes every search hit in it ambiguous (which title?). The LWN kernel
index files an article under every topic it touches ("[Kswapd] ...",
"[Memory management] ...", "[Networking] ..."), and the kernel-exploitation
curriculum cites one write-up under two techniques. Each URL keeps ONE row,
in its proper section, and that row names the other sections:

  [Memory management] Kswapd and high-order allocations (also: /proc/buddyinfo, Kswapd, Networking)
  msg_msg / msg_msg I (also: CONFIG_HARDENED_USERCOPY / Bypass)

The proper section is, in order: the row a --keep option names (URL=start of
the title to keep); else, for "[Topic] Title" rows, the topic with the most
rows in this index (the broad subsystem rather than a one-article keyword);
else the first row. The other rows' sections are what the note lists: the
"[Topic]" of a topic row, otherwise the whole title. Re-running is a no-op.

x86-insns is deliberately left alone (one row per mnemonic of a shared page;
x86_insns_titles.py names every mnemonic in each row) and docscheck.py exempts
it the same way.
"""
import collections
import os
import re
import sys
import tempfile

TOPIC = re.compile(r"^\[([^\]]+)\]\s*(.*)$")


def section(title):
    m = TOPIC.match(title)
    return m.group(1) if m else title


def dedupe(lines, keep):
    rows = []
    for ln in lines:
        f = ln.split("\t")
        rows.append(f if len(f) >= 2 and re.match(r"https?://", f[-1]) else None)
    topic_count = collections.Counter(section(r[-2]) for r in rows if r and TOPIC.match(r[-2]))
    by_url = collections.OrderedDict()
    for i, r in enumerate(rows):
        if r:
            by_url.setdefault(r[-1], []).append(i)
    drop, retitle = set(), {}
    for url, idx in by_url.items():
        if len(idx) < 2:
            continue
        titles = [rows[i][-2] for i in idx]
        k = None
        if url in keep:
            k = next((i for i in idx if rows[i][-2].startswith(keep[url])), None)
        if k is None and all(TOPIC.match(t) for t in titles):
            k = max(idx, key=lambda i: (topic_count[section(rows[i][-2])], -i))
        if k is None:
            k = idx[0]
        others = [section(rows[i][-2]) for i in idx if i != k]
        base = re.sub(r" \(also: [^()]*\)$", "", rows[k][-2])
        retitle[k] = "%s (also: %s)" % (base, ", ".join(dict.fromkeys(others)))
        drop.update(i for i in idx if i != k)
    out = []
    for i, ln in enumerate(lines):
        if i in drop:
            continue
        if i in retitle:
            f = rows[i][:]
            f[-2] = retitle[i]
            ln = "\t".join(f)
        out.append(ln)
    return out, len(drop), len(retitle)


def main(argv):
    path = argv[0]
    dry = "--dry-run" in argv
    keep = {}
    for a in argv[1:]:
        if a.startswith("--keep="):
            u, _, t = a[7:].partition("=")
            keep[u] = t
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    trail = lines and lines[-1] == ""
    if trail:
        lines.pop()
    out, nd, nk = dedupe(lines, keep)
    sys.stderr.write("index_dedupe: %s: %d duplicate rows folded into %d\n" % (path, nd, nk))
    if dry or not nd:
        return 0
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".dedupe")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + ("\n" if trail else ""))
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    return 0


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.stderr.write(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
