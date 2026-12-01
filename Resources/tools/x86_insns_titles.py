#!/usr/bin/env python3
"""Name every mnemonic of a shared page in the x86-insns index rows.

felixcloutier.com keeps several mnemonics on one page (189 pages:
vmlaunch:vmresume, sarx:shlx:shrx, the seven FLD constants ...). The index
keeps one row per mnemonic so each is findable in the :Docs x86-insns picker,
but a search hit in the page is titled by ONE of those rows, so a VMLAUNCH hit
used to read "VMRESUME — Launch/Resume Virtual Machine". Each row of a shared
page now ends with the page's own mnemonic list, in the page's order (its H1
"VMLAUNCH/VMRESUME — ..."):

  [VMX Instruction] VMLAUNCH — Launch/Resume Virtual Machine (VMLAUNCH/VMRESUME)
  [VMX Instruction] VMRESUME — Launch/Resume Virtual Machine (VMLAUNCH/VMRESUME)

so whichever row titles the page, it names them all. Idempotent (an existing
suffix is recomputed). Usage: x86_insns_titles.py INDEX.tsv  (rewritten in place)
"""
import collections
import os
import re
import sys
import tempfile

ROW = re.compile(r"^(\[[^\]]*\] )(\S+)(.*?)(?: \(([^()]*/[^()]*)\))?$")


def retitle(lines):
    parsed = []
    by_url = collections.OrderedDict()
    for ln in lines:
        f = ln.rstrip("\n").split("\t")
        if len(f) < 2:
            parsed.append((ln.rstrip("\n"), None))
            continue
        title, url = f[-2], f[-1]
        m = ROW.match(title)
        if not m:
            parsed.append((ln.rstrip("\n"), None))
            continue
        cat, mnem, rest, _old = m.groups()
        parsed.append(((cat, mnem, rest, f[:-2], url), url))
        by_url.setdefault(url, []).append(mnem)
    out = []
    for item, url in parsed:
        if url is None:
            out.append(item)
            continue
        cat, mnem, rest, lead, url = item
        mnems = by_url[url]
        title = cat + mnem + rest
        if len(set(m.upper() for m in mnems)) > 1:
            # the page's order: the URL path lists its mnemonics ("a:b:c")
            order = [p.lower() for p in url.rstrip("/").rsplit("/", 1)[-1].split(":")]
            rank = {m: (order.index(m.lower()) if m.lower() in order else 99, i)
                    for i, m in enumerate(mnems)}
            group = sorted(dict.fromkeys(mnems), key=lambda m: rank[m])
            title += " (" + "/".join(group) + ")"
        out.append("\t".join(lead + [title, url]))
    return out


def main(path):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    new = retitle(lines)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".x86t")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(new) + "\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    changed = sum(1 for a, b in zip(lines, new) if a != b)
    sys.stderr.write("x86_insns_titles: %d rows, %d retitled\n" % (len(new), changed))


if __name__ == "__main__":
    main(sys.argv[1])
