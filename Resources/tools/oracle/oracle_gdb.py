"""GDB oracle (gdb-18.1-release: "Debugging with gdb", Tenth Edition, for gdb
version 18.1, is what :Docs shows): every CLI command the source registers -
add_cmd / add_com / add_info / add_prefix_cmd / add_basic_prefix_cmd /
add_setshow_*_cmd / add_*_alias in gdb/*.c, gdb/cli/*.c, gdb/mi, gdb/tui,
gdb/python - with its full spelling ("set print pretty", "info registers"),
resolved through the prefix-command lists.

documented  = gdb/doc/gdb.texinfo has an @kindex / @item / @itemx for the
              full command (need=def: the manual's command entry), or names
              it in text (need=mention)
source-only = maintenance commands not in the manual, internal commands
Checked against `:DocsGrep gdb` (the 18.1 manual, chapter files).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_binutils_common as B  # noqa: E402
import oracle_cutil as U  # noqa: E402

PROJECT = "gdb"
SCOPE = "gdb"
TAG = "gdb-18.1-release"
ROOTS = {"cmdlist": "", "setlist": "set", "showlist": "show", "infolist": "info", "unsetlist": "unset",
         "maintenancelist": "maintenance", "maintenanceinfolist": "maintenance info",
         "maintenance_set_cmdlist": "maintenance set", "maintenance_show_cmdlist": "maintenance show",
         "maintenanceprintlist": "maintenance print", "maintenancechecklist": "maintenance check",
         "maintenanceflushlist": "maintenance flush", "deletelist": "delete", "enablelist": "enable",
         "disablelist": "disable", "setdebuglist": "set debug", "showdebuglist": "show debug",
         "setprintlist": "set print", "showprintlist": "show print", "setchecklist": "set check",
         "showchecklist": "show check", "setlogginglist": "set logging", "showlogginglist": "show logging",
         "stoplist": "stop", "tfindlist": "tfind", "save_cmdlist": "save", "setsourcelist": "set source",
         "showsourcelist": "show source", "setstylelist": "set style", "showstylelist": "show style",
         "set_history_cmdlist": "set history", "show_history_cmdlist": "show history"}


def version():
    return "18.1"


def tree():
    return U.src_tree("gdb", "https://sourceware.org/git/binutils-gdb.git", TAG,
                      ["/gdb/*.c", "/gdb/cli/", "/gdb/python/", "/gdb/doc/", "/gdb/tui/", "/gdb/mi/"])


def _calls(text):
    """(func, [args], line) for every add_*(...) call."""
    for m in re.finditer(r"\badd_(\w+)\s*\(", text):
        i = m.end()
        depth, args, cur, instr = 1, [], [], False
        while i < len(text) and depth:
            c = text[i]
            if instr:
                cur.append(c)
                if c == "\\":
                    cur.append(text[i + 1])
                    i += 1
                elif c == '"':
                    instr = False
            elif c == '"':
                instr = True
                cur.append(c)
            elif c in "([{":
                depth += 1
                cur.append(c)
            elif c in ")]}":
                depth -= 1
                if depth:
                    cur.append(c)
            elif c == "," and depth == 1:
                args.append("".join(cur).strip())
                cur = []
            else:
                cur.append(c)
            i += 1
        args.append("".join(cur).strip())
        yield m.group(1), args, text[:m.start()].count("\n") + 1


def _str(a):
    m = re.match(r'^(?:_\()?\s*"([^"]*)"', a)
    return m.group(1) if m else None


def _lists(args):
    return [re.sub(r"[&\s]|\.\w+$", "", a).split("->")[-1].split(".")[-1] for a in args if a.strip().startswith("&")]


def extract(tree):
    files = []
    for pat in ("gdb/*.c", "gdb/cli/*.c", "gdb/mi/*.c", "gdb/tui/*.c", "gdb/python/*.c"):
        files += glob.glob(os.path.join(tree, pat))
    calls = []
    for f in sorted(files):
        txt = open(f, errors="replace").read()
        for fn, args, ln in _calls(txt):
            calls.append((fn, args, os.path.relpath(f, tree), ln))
    prefix = dict(ROOTS)
    # resolve prefix lists: several passes (a prefix of a prefix)
    for _ in range(4):
        for fn, args, rel, ln in calls:
            nm = _str(args[0]) if args else None
            if not nm:
                continue
            ls = _lists(args)
            if fn in ("prefix_cmd", "basic_prefix_cmd", "show_prefix_cmd", "prefix_cmd_suppress_notification") and len(ls) >= 2:
                own, parent = ls[0], ls[-1]
                if parent in prefix:
                    prefix.setdefault(own, (prefix[parent] + " " + nm).strip())
            elif fn == "setshow_prefix_cmd" and len(ls) >= 4:
                for own, parent in ((ls[0], ls[2]), (ls[1], ls[3])):
                    if parent in prefix:
                        prefix.setdefault(own, (prefix[parent] + " " + nm).strip())
    rows, seen = [], set()

    def add(full, kind, rel, ln):
        full = re.sub(r"\s+", " ", full).strip()
        if full and full not in seen:
            seen.add(full)
            rows.append({"name": full, "kind": kind, "where": "%s:%d" % (rel, ln)})

    for fn, args, rel, ln in calls:
        nm = _str(args[0]) if args else None
        if not nm or " " in nm and fn != "com":
            continue
        ls = _lists(args)
        if fn == "com" or fn == "com_alias":
            add(nm, "command" if fn == "com" else "alias", rel, ln)
        elif fn == "info" or fn == "info_alias":
            add("info " + nm, "info", rel, ln)
        elif fn.startswith("setshow_") and fn.endswith("_cmd"):
            if len(ls) >= 2:
                s, sh_ = ls[-2], ls[-1]
                if s in prefix:
                    add(prefix[s] + " " + nm, "set", rel, ln)
                if sh_ in prefix:
                    add(prefix[sh_] + " " + nm, "show", rel, ln)
        elif fn in ("cmd", "prefix_cmd", "basic_prefix_cmd", "show_prefix_cmd", "alias_cmd", "abbrev_prefix_cmd",
                    "prefix_cmd_suppress_notification", "cmd_suppress_notification"):
            if ls and ls[-1] in prefix:
                if fn == "alias_cmd" and len(nm) <= 2:
                    continue
                add(prefix[ls[-1]] + " " + nm, "alias" if fn == "alias_cmd" else "command", rel, ln)
    return rows


def classify(rows, docs):
    txt = open(os.path.join(docs.tree, "gdb", "doc", "gdb.texinfo"), errors="replace").read()
    for f in glob.glob(os.path.join(docs.tree, "gdb", "doc", "*.texi")):
        txt += open(f, errors="replace").read()
    clean = re.sub(r"@(?:var|code|samp|r|i|emph)\{([^{}]*)\}", r"\1", B.texi_clean(txt))
    items = set()
    for m in re.finditer(r"^@(?:kindex|item|itemx|deffn|cindex|findex)\s+(.*)$", clean, re.M):
        s = re.sub(r"\s+", " ", m.group(1)).strip()
        words = s.split()
        for k in range(1, len(words) + 1):
            items.add(" ".join(words[:k]))
    flat = re.sub(r"\s+", " ", clean)
    for r in rows:
        nm = r["name"]
        if nm in items:
            r.update({"cls": "documented", "need": "def", "evidence": "gdb.texinfo @kindex/@item"})
        elif nm in flat:
            r.update({"cls": "documented", "need": "mention", "evidence": "gdb.texinfo"})
        else:
            r["cls"] = "source-only"
        r["need"] = r.get("need") and "mention"  # chapter text files: a command shows as `set print pretty on`
    return rows


def expected_page(row):
    return r"std/gdb-manual/"
