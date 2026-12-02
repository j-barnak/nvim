#!/usr/bin/env python3
"""GDB's commands that the manual does not document, one generated page per
release: the frozen set gdb-commands-<ver> (recipe kind `script`), so a
search finds every command the source registers.

    gdbcmds_build.py --dest DIR [--jobs N] [--force]

DIR holds the set's directory (gdb-commands-<ver>/) and a .webcache/
(docsbuild's staging). The page lists every name of
Resources/docs/gdb-manual-<ver>/source-commands.txt (gdbman_set_idx.py
source <ver>: the CLI commands, settings, info and maintenance commands,
aliases and MI commands the gdb-<ver>-release source registers) that the
manual's own symbol index (gdb-manual-<ver>/symbols.tsv) has no row for,
grouped by kind, each with the first line of its `help` text and where it is
registered (file:line, linked to the source at the tag). Its symbols
(recipe opt symbols=module:gdbcmds_build -> rows()) are those entries.
"""
import argparse
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "oracle"))
import docsbuild as d  # noqa: E402

GITWEB = "https://sourceware.org/git/?p=binutils-gdb.git"
KINDS = [("command", "Commands"), ("info", "info commands"), ("set", "Settings (set)"), ("show", "Settings (show)"),
         ("maint", "Maintenance commands"), ("alias", "Aliases"), ("class", "Help classes"), ("mi", "GDB/MI commands")]


def page_url(ver):
    return "%s;a=tree;f=gdb;hb=gdb-%s-release" % (GITWEB, ver)


def blob_url(ver, where):
    f, _, ln = where.rpartition(":")
    return "%s;a=blob;f=%s;hb=gdb-%s-release#l%s" % (GITWEB, f, ver, ln)


def help_line(tree, where, cache):
    """The first line of the help text of the registration at file:line."""
    import oracle_gdb as O
    f, _, ln = where.rpartition(":")
    if f not in cache:
        try:
            with open(os.path.join(tree, f), errors="replace") as fh:
                txt = fh.read()
        except OSError:
            txt = ""
        cache[f] = {l: args for _fn, args, l, _o in O._calls_at(txt)}
    args = cache[f].get(int(ln) if ln.isdigit() else -1) or []
    for a in args[1:]:
        m = re.match(r'^(?:_\()?\s*((?:"(?:[^"\\]|\\.)*"\s*)+)', a or "", re.S)
        if m:
            s = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1), re.S))
            s = s.encode().decode("unicode_escape", "ignore") if "\\" in s else s
            first = s.strip().split("\n")[0].strip()
            if first:
                return first
    return ""


def build(name, dest):
    ver = name[len("gdb-commands-"):]
    man = os.path.join(d.DOCS, "gdb-manual-" + ver)
    src_path = os.path.join(man, "source-commands.txt")
    with open(src_path, encoding="utf-8") as fh:
        src = [l.rstrip("\n").split("\t") for l in fh if l.count("\t") == 3]
    have = set()
    for f in ("symbols.tsv",):
        with open(os.path.join(man, f), encoding="utf-8") as fh:
            have |= {l.split("\t", 1)[0] for l in fh}
    import oracle_gdb as O
    tree = O._tree(ver)
    cache = {}
    groups = {k: [] for k, _t in KINDS}
    for nm, kind, tgt, where in src:
        if nm in have:
            continue
        if kind in ("command", "set", "show", "info", "class") and nm.split()[0] in ("maint", "maintenance"):
            k = "maint"
        elif kind in groups:
            k = kind
        else:
            continue
        groups[k].append((nm, tgt, where, help_line(tree, where, cache)))
    title = "Commands not in the manual (GDB %s source)" % ver
    lines = ["# " + title, "",
             "GDB %s registers these commands, settings and aliases, but *Debugging with GDB* does not document "
             "them. Each one is listed with the first line of its `help` text and where the source registers "
             "it (at the `gdb-%s-release` tag). `help NAME` inside GDB prints the rest." % (ver, ver), ""]
    n = 0
    for k, t in KINDS:
        items = sorted(groups[k])
        if not items:
            continue
        lines += ["## %s (%d)" % (t, len(items)), ""]
        for nm, tgt, where, hl in items:
            desc = (" (an alias of `%s`)" % tgt if tgt else "") + (": " + hl if hl else "")
            lines += ["- **`%s`**%s" % (nm, desc),
                      "  Registered at [`%s`](%s)." % (where, blob_url(ver, where)), ""]
            n += 1
    url = page_url(ver)
    key = hashlib.sha256(url.encode()).hexdigest()
    os.makedirs(os.path.join(dest, ".webcache"), exist_ok=True)
    os.makedirs(os.path.join(dest, name), exist_ok=True)
    d.write_atomic(os.path.join(dest, ".webcache", key + ".txt"), "\n".join(lines).rstrip("\n") + "\n")
    d.write_atomic(os.path.join(dest, name, "index.tsv"), "%s\t%s\n" % (title, url))
    sys.stderr.write("%s: %d names\n1 pages built, 0 up to date, 0 failed\n" % (name, n))


ENTRY = re.compile(r"^- \*\*`([^`]+)`\*\*")


def rows(index, text, anc, log=None):
    out = []
    for _t, u in index:
        t = text(u) or ""
        for i, ln in enumerate(t.split("\n"), 1):
            m = ENTRY.match(ln)
            if m:
                out.append((m.group(1), "gdb:source-command", u, i))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    names = [n for n in os.listdir(a.dest) if n.startswith("gdb-commands-")]
    if not names:
        raise SystemExit("no gdb-commands-<ver>/ in " + a.dest)
    for n in names:
        build(n, a.dest)


if __name__ == "__main__":
    main()
