"""GDB oracle (gdb-18.1-release: "Debugging with gdb", Tenth Edition, for gdb
version 18.1, is what :Docs shows): every CLI command the source registers -
add_cmd / add_com / add_info / add_prefix_cmd / add_basic_prefix_cmd /
add_setshow_*_cmd / add_*_alias in gdb/*.c, gdb/cli/*.c, gdb/mi, gdb/tui,
gdb/python - with its full spelling ("set print pretty", "info registers"),
resolved through the prefix-command lists.

documented  = gdb/doc/gdb.texinfo has an @kindex / @item / @itemx for the
              full command (need=def: the manual's command entry), or names
              it in text (need=mention)
Besides the CLI commands, every other kind of name the source exposes and
the manual documents:
  mi        GDB/MI commands (gdb/mi/mi-cmds.c add_mi_cmd_*: -break-insert)
  function  convenience functions (add_internal_function, and the Python
            ones under gdb/python/lib/gdb/function: $_streq, $_isvoid)
  variable  convenience variables GDB sets ($_exitcode, $_siginfo, $bpnum)
  packet    remote protocol packets (remote.c's packet table and feature
            list: qSupported, vFile:open, qXfer:features:read)
  option    command-line options (gdb/main.c's long options: --batch)
  env       environment variables GDB reads (getenv: GDBHISTFILE)
source-only = maintenance commands not in the manual, internal commands
Checked against `:DocsGrep gdb` (the gdb-manual-<ver> set, one page per
node); VARIANTS: every other version on disk (gdb-manual-17.1).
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
URL = "https://sourceware.org/git/binutils-gdb.git"
SPARSE = ["/gdb/*.c", "/gdb/cli/", "/gdb/python/", "/gdb/doc/", "/gdb/tui/", "/gdb/mi/", "/gdb/version.in"]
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


def _versions():
    """The gdb-manual-<ver> sets on disk, newest first."""
    import oracle_rest_common as R
    vs = [d_[len("gdb-manual-"):] for d_ in os.listdir(R.FROZEN) if d_.startswith("gdb-manual-")
          and os.path.isfile(os.path.join(R.FROZEN, d_, "index.tsv"))]
    return sorted(vs, key=lambda v: [int(x) for x in v.split(".")], reverse=True) or ["18.1"]


def version():
    return _versions()[0]


def _tree(v):
    d = U.src_tree("gdb", URL, "gdb-%s-release" % v, SPARSE)
    if not glob.glob(os.path.join(d, "gdb", "*.c")):
        # the same checkout made by another oracle (gdb_python: gdb/python
        # and gdb/doc only): add the paths this one reads
        import subprocess
        subprocess.run(["git", "-C", d, "sparse-checkout", "add"] + SPARSE, check=True, timeout=3600)
        subprocess.run(["git", "-C", d, "checkout", "-q"], check=True, timeout=3600)
    return d


def tree():
    return _tree(_versions()[0])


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


def _calls_at(text):
    """(func, [args], line, offset) for every add_*(...) call (as _calls)."""
    starts = [m.start() for m in re.finditer(r"\badd_(\w+)\s*\(", text)]
    for (fn, args, ln), off in zip(_calls(text), starts):
        yield fn, args, ln, off


def _full_names(tree):
    """[(rel, line, offset, func, full name or None, target var, list
    var)] of every registration, in file order, with the full spelling the
    command gets (through the prefix lists, as extract() spells it)."""
    files = []
    for pat in ("gdb/*.c", "gdb/cli/*.c", "gdb/mi/*.c", "gdb/tui/*.c", "gdb/python/*.c"):
        files += glob.glob(os.path.join(tree, pat))
    calls = []
    for f in sorted(files):
        txt = open(f, errors="replace").read()
        for fn, args, ln, off in _calls_at(txt):
            # the variable the call's result goes into: "c = add_cmd (",
            # "cmd_list_element *break_cmd\n    = add_com (", "auto cmds = add_setshow_..."
            before = txt[max(0, off - 120):off]
            vm = re.search(r"(\w+)\s*=\s*$", before)
            calls.append((os.path.relpath(f, tree), ln, fn, args, vm.group(1) if vm else None))
    return calls


def aliases(tree):
    """{alias full name: (command full name, "file:line")} of every alias
    the source registers: add_com_alias ("br", break_cmd, ...), add_info_alias,
    add_alias_cmd ("set", c, class_info, 0, &infolist) - the target is the
    command its variable last held (set_show_commands: cmds.set / cmds.show)."""
    prefix = dict(ROOTS)
    calls = _full_names(tree)
    for _ in range(4):
        for rel, ln, fn, args, var in calls:
            nm = _str(args[0]) if args else None
            ls = _lists(args)
            if not nm:
                continue
            if fn in ("prefix_cmd", "basic_prefix_cmd", "show_prefix_cmd", "prefix_cmd_suppress_notification") \
                    and len(ls) >= 2 and ls[-1] in prefix:
                prefix.setdefault(ls[0], (prefix[ls[-1]] + " " + nm).strip())
            elif fn == "setshow_prefix_cmd" and len(ls) >= 4:
                for own, parent in ((ls[0], ls[2]), (ls[1], ls[3])):
                    if parent in prefix:
                        prefix.setdefault(own, (prefix[parent] + " " + nm).strip())
    held, out = {}, {}
    for rel, ln, fn, args, var in calls:
        nm = _str(args[0]) if args else None
        ls = _lists(args)
        full = None
        if nm and fn in ("com", "prefix_command"):
            full = nm
        elif nm and fn == "info":
            full = "info " + nm
        elif nm and fn in ("cmd", "prefix_cmd", "basic_prefix_cmd", "show_prefix_cmd", "abbrev_prefix_cmd",
                           "prefix_cmd_suppress_notification", "cmd_suppress_notification") and ls and ls[-1] in prefix:
            full = (prefix[ls[-1]] + " " + nm).strip()
        elif nm and fn.startswith("setshow_") and fn.endswith("_cmd") and len(ls) >= 2:
            if var:
                if ls[-2] in prefix:
                    held[var + ".set"] = (prefix[ls[-2]] + " " + nm, "%s:%d" % (rel, ln))
                if ls[-1] in prefix:
                    held[var + ".show"] = (prefix[ls[-1]] + " " + nm, "%s:%d" % (rel, ln))
            continue
        if full and var:
            held[var] = (full, "%s:%d" % (rel, ln))
        if fn in ("com_alias", "info_alias", "alias_cmd") and nm and len(args) >= 2:
            tgt = re.sub(r"[&\s]", "", args[1])
            target = held.get(tgt, (None,))[0]
            if target is None:
                ts = _str(args[1])
                if ts and fn == "alias_cmd" and ls and ls[-1] in prefix:
                    target = (prefix[ls[-1]] + " " + ts).strip()
            if fn == "com_alias":
                alias = nm
            elif fn == "info_alias":
                alias = "info " + nm
            else:
                alias = (prefix[ls[-1]] + " " + nm).strip() if ls and ls[-1] in prefix else None
            if alias and target:
                out.setdefault(alias, (target, "%s:%d" % (rel, ln)))
    return out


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
                # add_cmd ("running", class_run, _("Running the program."),
                # &cmdlist): no function, a help class (`help running`)
                hclass = fn == "cmd" and len(args) == 4 and re.match(r'^(?:_\()?\s*"', args[2] or "")
                add(prefix[ls[-1]] + " " + nm, "alias" if fn == "alias_cmd" else "class" if hclass else "command",
                    rel, ln)
    # settings made from an option table (gdb::option): add_setshow_cmds_for_options
    # (class, &opts, value_print_option_defs, &setprintlist, &showprintlist)
    # makes "set/show print <name>" for every *_option_def { "name", ... }
    for fn, args, rel, ln in calls:
        if fn != "setshow_cmds_for_options" or len(args) < 5:
            continue
        defs = re.sub(r"[&\s]", "", args[2])
        ls = _lists(args)
        txt = open(os.path.join(tree, rel), errors="replace").read()
        m = re.search(r"\b%s\s*\[\s*\]\s*=\s*\{" % re.escape(defs), txt)
        if not m or len(ls) < 2:
            continue
        depth, i = 1, m.end()
        while depth and i < len(txt):
            depth += {"{": 1, "}": -1}.get(txt[i], 0)
            i += 1
        body = txt[m.end():i]
        for om in re.finditer(r"_option_def\b(?:\s*<[^>]*>)?\s*\{\s*\"([\w-]+)\"", body):
            oln = txt[:m.end() + om.start()].count("\n") + 1
            for lst, kind in ((ls[-2], "set"), (ls[-1], "show")):
                if lst in prefix:
                    add(prefix[lst] + " " + om.group(1), kind, rel, oln)
    _other_names(tree, files, add)
    return rows


def _other_names(tree, files, add):
    """MI commands, convenience functions and variables, packets, options
    and environment variables."""
    for f in sorted(files):
        rel = os.path.relpath(f, tree)
        txt = open(f, errors="replace").read()
        for m in re.finditer(r'\badd_mi_cmd_(?:mi|cli)\s*\(\s*"([\w-]+)"', txt):
            add("-" + m.group(1), "mi", rel, txt[:m.start()].count("\n") + 1)
        for m in re.finditer(r'\badd_internal_function\s*\(\s*"(\w+)"', txt):
            add("$" + m.group(1), "function", rel, txt[:m.start()].count("\n") + 1)
        for m in re.finditer(r'\b(?:create_internalvar(?:_type_lazy)?|lookup_internalvar)\s*\(\s*"(\w+)"', txt):
            add("$" + m.group(1), "variable", rel, txt[:m.start()].count("\n") + 1)
        if rel.endswith("remote.c"):
            for m in re.finditer(r'\badd_packet_config_cmd\s*\(\s*\w+\s*,\s*"([^"]+)"', txt):
                add(m.group(1), "packet", rel, txt[:m.start()].count("\n") + 1)
            for m in re.finditer(r'\{\s*"([A-Za-z][\w:.+-]*)"\s*,\s*PACKET_', txt):
                add(m.group(1), "packet", rel, txt[:m.start()].count("\n") + 1)
        if rel.endswith("main.c"):
            for m in re.finditer(r'\{\s*"(\w[\w-]*)"\s*,\s*(?:no|required|optional)_argument', txt):
                # GDB takes - or -- before every long option; the manual
                # writes -batch, -nx, -ex
                add("-" + m.group(1), "option", rel, txt[:m.start()].count("\n") + 1)
        for m in re.finditer(r'\bgetenv\s*\(\s*"([A-Z][A-Z0-9_]+)"', txt):
            add(m.group(1), "env", rel, txt[:m.start()].count("\n") + 1)
    fdir = os.path.join(tree, "gdb", "python", "lib", "gdb", "function")
    for f in sorted(glob.glob(os.path.join(fdir, "*.py"))):
        txt = open(f, errors="replace").read()
        for m in re.finditer(r'__init__\s*\(\s*(?:self\s*,\s*)?"(\w+)"', txt):
            add("$" + m.group(1), "function", os.path.relpath(f, tree), txt[:m.start()].count("\n") + 1)


def classify(rows, docs):
    txt = open(os.path.join(docs.tree, "gdb", "doc", "gdb.texinfo"), errors="replace").read()
    for f in glob.glob(os.path.join(docs.tree, "gdb", "doc", "*.texi")):
        txt += open(f, errors="replace").read()
    clean = re.sub(r"@(?:var|code|samp|r|i|emph)\{([^{}]*)\}", r"\1", B.texi_clean(txt))
    items = set()
    for m in re.finditer(r"^@(?:kindex|item|itemx|deffn|cindex|findex|vindex|subheading|subsubheading)\s+(.*)$",
                         clean, re.M):
        s = re.sub(r"\s+", " ", m.group(1)).strip()
        # "$_exitcode, convenience variable", "The -break-insert Command"
        s = re.sub(r"^The (\S+) Command$", r"\1", s).split(",")[0].strip()
        words = s.split()
        for k in range(1, len(words) + 1):
            items.add(" ".join(words[:k]))
            items.add(" ".join(words[:k]).rstrip(":;"))
    # what the manual's indices index (the :DocsSymbol rows come from them)
    indexed = set()
    for m in re.finditer(r"^@(?:kindex|cindex|findex|vindex)\s+(.*)$", clean, re.M):
        e = re.sub(r"\s+", " ", m.group(1)).strip()
        e = e.split(", ", 1)[0]
        e = re.sub(r"\s+\([^()]*\)$", "", e)
        pm = re.fullmatch(r"[‘'`]?(\S+?)[’']? packet", e)
        indexed.add(pm.group(1) if pm else e.strip("‘’`'"))
    flat = re.sub(r"\s+", " ", clean)
    for r in rows:
        nm = r["name"]
        if r["kind"] == "class" and re.search(r"(?<![\w$-])%s(?![\w-])" % re.escape(nm), flat):
            # a help class is listed by `help`, not a command with an entry
            r.update({"cls": "documented", "need": "mention", "evidence": "gdb.texinfo (help class)"})
        elif nm in items:
            r.update({"cls": "documented", "need": "def", "evidence": "gdb.texinfo @kindex/@item"})
        elif re.search(r"(?<![\w$-])%s(?![\w-])" % re.escape(nm), flat):
            # a whole token: "br" inside "break", "set debug breakpoint"
            # inside "set debug py-breakpoint" is not a mention
            r.update({"cls": "documented", "need": "mention", "evidence": "gdb.texinfo"})
        else:
            r["cls"] = "source-only"
        if r.get("cls") == "documented" and r["kind"] in ("mi", "function", "variable", "packet", "option", "env") \
                and nm in indexed:
            r["api"] = True   # an index entry of the manual: a :DocsSymbol row
    return rows


def expected_page(row):
    return None


def VARIANTS():
    import oracle_rest_common as R
    return [R.variant("gdb-%s" % v, "gdb-manual-" + v, v, (lambda v=v: _tree(v)), extract, classify, expected_page)
            for v in _versions()[1:]]
