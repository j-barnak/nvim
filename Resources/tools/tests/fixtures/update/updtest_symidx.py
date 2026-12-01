"""A set's own symbol indexer for test_update.py (recipe opt
symbols=module:updtest_symidx): one row per h2 heading of each page, at the
heading's line, and one per anchor id that starts with "sec-"."""
import re


def rows(index, text, anc):
    out = []
    for _title, url in index:
        for no, line in enumerate((text(url) or "").split("\n"), 1):
            m = re.match(r"##\s+(.+?)\s*$", line)
            if m:
                out.append((m.group(1), "updtest:heading", url, no))
        for i, n in sorted((anc(url) or {}).items()):
            if i.startswith("sec-"):
                out.append((i, "updtest:anchor", url, int(n)))
    return out
