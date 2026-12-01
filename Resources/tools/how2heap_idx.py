#!/usr/bin/env python3
"""Index and symbol index of the frozen `how2heap` set: shellphish/how2heap
(github.com/shellphish/how2heap, branch master), the educational glibc heap
exploitation techniques.

    how2heap_idx.py index
        Resources/docs/how2heap/index.tsv, category<TAB>title<TAB>url:
          Overview     README.md (the technique table: each technique, its
                       file and the glibc versions it applies to, the CTF
                       challenges that use it) and glibc_ChangeLog.md
          Techniques   every technique's .c file, from the NEWEST
                       glibc_<version>/ directory that has it (the
                       repository keeps one copy per glibc release it still
                       works on; the README table lists the range), titled
                       "fastbin_dup (glibc 2.42)", by name
          Helpers      the top-level programs (first_fit.c,
                       calc_tcache_idx.c, malloc_playground.c)
        The file list is the repository tree (one GitHub API request);
        the README and ChangeLog are GitHub's rendered pages (links
        resolved), the .c files the raw files. Then `docsbuild.py --delay 1
        set how2heap` (recipes: github.com `article.markdown-body ghcode,abs`,
        the raw .c files through `rawcode=c`).

    how2heap_idx.py symbols
        Resources/docs/how2heap/symbols.tsv: every technique and helper by
        name (house_of_botcake; kind how2heap:technique / how2heap:helper)
        at line 1 of its page, and at the README table row that lists it.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "how2heap"
RAW = "https://raw.githubusercontent.com/shellphish/how2heap/master/"
BLOB = "https://github.com/shellphish/how2heap/blob/master/"
TREE = "https://api.github.com/repos/shellphish/how2heap/git/trees/master?recursive=1"


def vkey(v):
    return tuple(int(x) for x in v.split("."))


def index_cmd():
    paths = [t["path"] for t in json.loads(d.decode(d.fetch(TREE, delay=1.0)[0]))["tree"]]
    best = {}
    for p in paths:
        m = re.match(r"glibc_(\d+\.\d+)/([^/]+)\.c$", p)
        if m and (m.group(2) not in best or vkey(m.group(1)) > vkey(best[m.group(2)])):
            best[m.group(2)] = m.group(1)
    rows = [("Overview", "how2heap — README (techniques and glibc versions)", BLOB + "README.md")]
    if "glibc_ChangeLog.md" in paths:
        rows.append(("Overview", "glibc ChangeLog (heap changes per release)", BLOB + "glibc_ChangeLog.md"))
    for n in sorted(best):
        rows.append(("Techniques", "%s (glibc %s)" % (n, best[n]), RAW + "glibc_%s/%s.c" % (best[n], n)))
    for p in sorted(paths):
        if "/" not in p and p.endswith(".c"):
            rows.append(("Helpers", p[:-2], RAW + p))
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"), "".join("%s\t%s\t%s\n" % r for r in rows))
    print("%s: %d pages" % (SET, len(rows)))


def symbols_cmd():
    rows = [l.split("\t") for l in (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines()]
    readme = BLOB + "README.md"
    rtext = (d.read_text(os.path.join(d.WEBCACHE, d.sha(readme) + ".txt")) or "").split("\n")
    out = []
    for cat, title, url in rows:
        if cat not in ("Techniques", "Helpers"):
            continue
        name = title.split(" ")[0]
        kind = "how2heap:" + ("technique" if cat == "Techniques" else "helper")
        if os.path.exists(os.path.join(d.WEBCACHE, d.sha(url) + ".txt")):
            out.append((name, kind, url, 1))
        for i, l in enumerate(rtext, 1):
            if l.startswith("|") and ("[" + name + ".c]") in l.replace("\\_", "_"):
                out.append((name, kind, readme, i))
                break
    path = os.path.join(d.DOCS, SET, "symbols.tsv")
    if out:
        d.write_atomic(path, d.symbols_text(out))
    print("%s: %d symbols" % (SET, len(out)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "index":
        index_cmd()
    elif cmd == "symbols":
        symbols_cmd()
    else:
        sys.exit(__doc__)
