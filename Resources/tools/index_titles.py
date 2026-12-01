#!/usr/bin/env python3
"""Give the repeated titles of a frozen set's index the context that tells
them apart.

A Sphinx toctree names a page by its own h1, and some projects reuse the same
h1 under every section: LIEF has 27 pages called "Python", "C++" or "Rust"
(formats/elf/python.html, extended/dwarf/cpp.html ...), so :DocsFile and the
search rows read "Python" with nothing to say which format. A title that
occurs more than once in the index is prefixed with the titles of the
section pages above it (the nearest <dir>/index.html rows), going further up
while the prefix is itself a repeated title, until the row is unique:

  Python  formats/elf/python.html                       -> ELF — Python
  AArch64 extended/disassembler/cpp/arch/aarch64.html   -> Disassembler — C++ — AArch64

A directory without an index row contributes its own name ("api" -> "API").
Rows whose title is already unique are left alone; re-running is a no-op.
Usage: index_titles.py SET_DIR/index.tsv [--dry-run]   (rewritten in place)
"""
import collections
import os
import sys
import tempfile
import urllib.parse

SEP = " — "


def _parts(url):
    """URL -> (site, [dir parts], is_index): .../formats/elf/python.html ->
    ([.., "formats", "elf"], False); .../formats/elf/index.html -> ([.., "elf"], True)."""
    p = urllib.parse.urlsplit(url)
    segs = p.path.split("/")
    is_index = segs[-1] in ("", "index.html")
    return p.scheme + "://" + p.netloc, [x for x in segs[:-1] if x], is_index


def retitle(rows):
    """rows: [(lead_cols, title, url)] -> new titles (list)."""
    base = [t for _l, t, _u in rows]
    count = collections.Counter(base)
    info = [_parts(u) for _l, _t, u in rows]
    section = {}
    for (site, dirs, is_index), t in zip(info, base):
        if is_index:
            section[(site, tuple(dirs))] = t
    common = os.path.commonprefix([d for _s, d, _i in info]) if info else []
    root_len = len(common)

    def chain(k):
        """Section titles above row k, nearest first (the set's root
        excluded); a directory with no section page is skipped, unless no
        section page is above the row at all (then its name stands in)."""
        site, dirs, is_index = info[k]
        dirs = list(dirs)
        if is_index:
            dirs = dirs[:-1]           # a section page: start at its parent
        out, synth = [], None
        while len(dirs) > root_len:
            t = section.get((site, tuple(dirs)))
            if t is not None:
                out.append(t)
            elif synth is None:
                name = dirs[-1]
                synth = name.upper() if len(name) <= 3 else name.replace("_", " ").replace("-", " ").title()
            dirs = dirs[:-1]
        return out or ([synth] if synth else [])

    chains = [chain(k) for k in range(len(rows))]
    new = list(base)
    for t, c in count.items():
        if c < 2:
            continue
        group = [k for k in range(len(rows)) if base[k] == t]
        # the shortest prefix that makes every row of the group unique and
        # does not start with a title that is itself repeated ("C++")
        cand = {}
        for depth in range(1, 1 + max(len(chains[k]) for k in group)):
            cand = {k: SEP.join(list(reversed(chains[k][:depth])) + [t]) for k in group}
            outer_generic = any(len(chains[k]) > depth and count[chains[k][depth - 1]] > 1 for k in group)
            if len(set(cand.values())) == len(group) and not outer_generic:
                break
        for k in group:
            new[k] = cand.get(k, t)
    return new


def main(path, dry=False):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    rows, where = [], []
    for n, ln in enumerate(lines):
        f = ln.split("\t")
        if len(f) >= 2 and f[-1].startswith(("http://", "https://")):
            rows.append((f[:-2], f[-2], f[-1]))
            where.append(n)
    titles = retitle(rows)
    changed = 0
    for (lead, old, url), t, n in zip(rows, titles, where):
        if t != old:
            changed += 1
            lines[n] = "\t".join(lead + [t, url])
            if dry:
                print("%s\t->\t%s" % (old, t))
    left = [t for t, c in collections.Counter(titles).items() if c > 1]
    sys.stderr.write("index_titles: %d rows, %d retitled, %d titles still repeated%s\n" % (
        len(rows), changed, len(left), (": " + ", ".join(left[:8])) if left else ""))
    if dry or not changed:
        return
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".idx")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


if __name__ == "__main__":
    main(sys.argv[1], "--dry-run" in sys.argv[2:])
