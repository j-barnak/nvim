#!/usr/bin/env python3
"""The GDB user manual ("Debugging with GDB"), one frozen set per GDB release
(gdb-manual-<ver>): every node of the manual, one page per node, in the
manual's order, chapter -> node.

Where the pages come from (recipes.tsv, one row per version), as for the
Python API sets (gdbpy_set_idx.py, which shares the pages: the Python nodes
are the same URLs, converted with the same opts):
  newest release   the release's own HTML, sourceware.org/gdb/download/
                   onlinedocs/gdb.html/ (`seed VER TARBALL` puts the
                   release's gdb.html.html.tar.gz into docsbuild's HTML
                   cache, so a first build does not fetch 880 pages one by
                   one; an update still asks the server, conditionally)
  older releases   the gdb-<ver>-release Texinfo rendered with makeinfo
                   (texi2html=, texi_html.py)

    gdbman_set_idx.py index VER     Resources/docs/gdb-manual-VER/index.tsv:
                                    chapter<TAB>node<TAB>url from the Top
                                    node's menus, depth first; a chapter is
                                    a child of Top (its own row first)
    gdbman_set_idx.py seed VER TARBALL
    gdbman_set_idx.py nodes VER

Symbols (recipe opt symbols=module:gdbman_set_idx -> rows()): every entry of
the manual's two indices (the Concept Index and the "Command, Variable, and
Function Index": @kindex commands, @vindex settings and variables, @findex
functions and MI commands, @cindex concepts that are names) that is a name
as it is typed (a command, a setting, an option, an MI command, a
convenience variable or function, a remote packet), landing on the line the
index entry points at; and every definition heading. Rows on the Python API
nodes are left to the gdb-python set (no duplicate rows for :DocsSymbol gdb,
which searches both).
"""
import html as htmlmod
import json
import os
import re
import sys
import tarfile
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402
import gdbpy_set_idx as G  # noqa: E402


def set_name(ver):
    return "gdb-manual-" + ver


def recipe(ver):
    rows = [r for r in (d.load_recipes().get(set_name(ver)) or []) if r["kind"] == "set"]
    if not rows:
        raise SystemExit("no recipe row for " + set_name(ver))
    return rows[0]


def base_url(ver):
    return recipe(ver)["prefix"]


def page_html(ver, url):
    return d.decode(d.fetch(d.fetch_source(recipe(ver), url), delay=1.0)[0])


def crawl(ver):
    """[(depth, title, url)] of every node reachable from Top's menus."""
    base = base_url(ver)
    out, seen = [], set()

    def walk(url, depth):
        if url in seen:
            return
        seen.add(url)
        soup = G._soup(page_html(ver, url))
        out.append((depth, G.node_name(url) if depth else "Top", url))
        kids = G.menu_children(soup, url)
        if not kids and depth == 0:
            # makeinfo 7 writes no menu on Top, only the Table of Contents:
            # its first level is Top's menu
            box = soup.select_one("div.contents > ul")
            for li in (box.find_all("li", recursive=False) if box else []):
                a = li.find("a", href=True)
                if a and "#" not in a["href"]:
                    kids.append((urllib.parse.urljoin(url, a["href"]), a.get_text(" ", strip=True)))
        for child, _text in kids:
            if child.startswith(base) and not child.endswith("/index.html"):
                walk(child, depth + 1)
    walk(base + "index.html", 0)
    return out


def index_rows(ver):
    rows, chapter = [], None
    for depth, title, url in crawl(ver):
        if depth == 0:
            rows.append(("Summary of GDB (Top)", "Top: Debugging with GDB", url))
            continue
        if depth == 1:
            chapter = title
        rows.append((chapter, title, url))
    return rows


def index_cmd(ver):
    rows = index_rows(ver)
    out = os.path.join(d.DOCS, set_name(ver))
    os.makedirs(out, exist_ok=True)
    d.write_atomic(os.path.join(out, "index.tsv"), "".join("%s\t%s\t%s\n" % r for r in rows))
    print("%s: %d nodes" % (set_name(ver), len(rows)))


def seed_cmd(ver, tarball):
    """The release's HTML tarball into docsbuild's HTML cache, marked as
    checked now (docsbuild's --fresh then trusts it)."""
    base = base_url(ver)
    n = 0
    with tarfile.open(tarball) as tf:
        for m in tf.getmembers():
            if not m.isfile() or not m.name.endswith(".html"):
                continue
            url = base + os.path.basename(m.name)
            key = d.sha(url)
            body = os.path.join(d.HTMLCACHE, key[:2], key)
            data = tf.extractfile(m).read()
            if os.path.exists(body):
                continue
            os.makedirs(os.path.dirname(body), exist_ok=True)
            d.write_atomic(body, data, "wb")
            d.write_atomic(body + ".json", json.dumps({"url": url, "checked": time.time(),
                                                       "seeded_from": os.path.basename(tarball)}))
            n += 1
    print("%s: %d pages seeded into %s" % (set_name(ver), n, d.HTMLCACHE))


# ── symbols ─────────────────────────────────────────────────────────────────

INDEX_PAGES = ("Concept-Index.html", "Command-and-Variable-Index.html")
# an index entry that is a name as it is typed: a command or setting (words
# of lower-case letters, digits, dashes), an MI command (-break-insert), a
# convenience variable / function ($_exitcode, $_streq), a remote packet
# (qSupported, vFile:open), an option (--batch, -nx), an environment
# variable (GDBHISTFILE), a Python / Guile name (gdb.Value)
NAME = re.compile(r"^(?:"
                  r"<gdb:[\w-]+>"                                  # Guile's smob types
                  r"|\^[a-z]+|[*=+~@&][a-z][\w-]*"                 # MI records and notifications
                  r"|[a-z][\w-]*&"                                  # background execution: run&
                  r"|C-[a-zA-Z](?: [\w-])?|M-[a-zA-Z]|[!|#@]|::"        # TUI keys, shell commands
                  r"|[a-z][a-z0-9_-]*(?: [a-z0-9][a-z0-9_-]*)*"      # commands, settings
                  r"|-{1,2}[A-Za-z][\w-]*(?:=\S+)?"                 # options, MI commands
                  r"|\$_?[A-Za-z_]\w*"                              # convenience vars / functions
                  r"|[A-Z][A-Z0-9_]{2,}"                            # env vars
                  r"|[A-Za-z_][\w.]*\.[A-Za-z_]\w*"                 # dotted names
                  r"|[qQvXmMgGpPzZ][A-Za-z][\w:.-]*"                # packets: qSupported, vFile:open
                  r")$")
# (an entry's text may hold brackets inside its code span: "`quit [expression]`")
ENTRY = re.compile(r"^\s*-\s+\[(?P<e>(?:`[^`]*`|[^\]`])+)\]\((?P<u>[^)\s]+)\)")


def _clean_entry(e):
    e = htmlmod.unescape(e).replace("\\", "")
    e = re.sub(r"[`*]", "", e)
    return re.sub(r"\s+", " ", e).strip().rstrip(":").strip()


def entry_name(e):
    """The name an index entry indexes: "$bpnum, convenience variable" ->
    $bpnum, "b (break)" -> b, "abort (C-g)" -> abort, "break … thread
    thread-id" -> break (the entry's own words after the name only say
    what it is)."""
    n = e
    if not n.startswith(","):
        n = n.split(", ", 1)[0]
    n = re.sub(r"\s+\([^()]*\)$", "", n)
    n = n.split(" …", 1)[0].split(" ...", 1)[0]
    # "quit [expression]", "commands [list…]": the command, not its arguments
    n = re.split(r" [\[<{]", n, 1)[0]
    # "‘qSupported’ packet", "‘vFile:open’ packet": the packet
    pm = re.fullmatch(r"[‘']?(\S+?)[’']? packet", n.strip())
    if pm:
        n = pm.group(1)
    return n.strip().strip("‘’")


def entry_kind(name, idx):
    if name.startswith("<gdb:"):
        return "gdb:guile-type"
    if name[:1] in "^*=+~@&" and len(name) > 1:
        return "gdb:mi-record"
    if re.match(r"^[CM]-", name):
        return "gdb:key"
    if name.startswith("$"):
        return "gdb:variable"
    if name.startswith("-") and not name.startswith("--") and idx.startswith("Command"):
        return "gdb:mi-command"     # (@findex -break-insert; options are @cindex)
    if name.startswith("-"):
        return "gdb:option"
    if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", name):
        return "gdb:env"
    if "." in name:
        return "gdb:name"
    if re.match(r"^[qQvXmMgGpPzZ][A-Za-z][\w:.-]*$", name) and name[1:2].isupper() or ":" in name:
        return "gdb:packet"
    return "gdb:command" if idx.startswith("Command") else "gdb:index"


def python_pages(index):
    """The Python API nodes (left to the gdb-python set)."""
    out = set()
    for v in G.versions():
        try:
            with open(os.path.join(d.DOCS, G.set_name(v), "index.tsv"), encoding="utf-8") as fh:
                out |= {ln.rstrip("\n").split("\t")[-1] for ln in fh if "\t" in ln}
        except OSError:
            pass
    return out


TERM_LINE = re.compile(r"^\s*(?:[-*+] )?\*\*`([^`]+)`\*\*\s*$")
CMD_WORD = re.compile(r"^[a-z][a-z0-9-]*$")


def item_commands(t):
    """(name, line) of the settings and info commands the manual documents
    as @table items without an index entry ("set print elements
    number-of-elements" / "show print elements"): a "show"/"info"/"maint"
    item is its words up to the first argument in brackets; a "set" item is
    named after the "show" item that pairs with it (the words after "set"
    that the show item has), so its argument is not taken for a word of it."""
    terms = []
    for i, ln in enumerate(t.split("\n"), 1):
        m = TERM_LINE.match(ln)
        if m:
            words = htmlmod.unescape(m.group(1)).replace("\\", "").split()
            cut = []
            for w in words:
                if not CMD_WORD.match(w):
                    break
                cut.append(w)
            if len(cut) >= 2:
                terms.append((cut, len(cut) == len(words), i))
    shows = {" ".join(c[1:]) for c, _full, _i in terms if c[0] == "show"}
    out = []
    for cut, full, i in terms:
        if cut[0] in ("show", "info", "maint", "maintenance") and len(cut) <= 6:
            out.append((" ".join(cut), i))
        elif cut[0] == "set":
            for k in range(len(cut), 1, -1):
                if " ".join(cut[1:k]) in shows:
                    out.append(("set " + " ".join(cut[1:k]), i))
                    break
    return out


def rows(index, text, anc, log=None):
    pages = {u.split("#")[0] for _t, u in index}
    skip = python_pages(index)
    out, seen = [], set()
    known = set()
    for n, _k, _t, _w in source_names(index):
        known.add(n)
        if n.startswith("maintenance "):
            known.add("maint " + n[12:])
        elif n.startswith("maint "):
            known.add("maintenance " + n[6:])

    def add(name, kind, page, line):
        # (the Python nodes' API names are gdb-python's rows; their CLI
        # commands - python, pi, set python print-stack - are this set's)
        if page in skip and (kind == "gdb:name" or ("." in name and not name.startswith(("-", "$")))):
            return
        if not name or (name, page, line) in seen:
            return
        seen.add((name, page, line))
        out.append((name, kind, page, line))
    for _t, u in index:
        page = u.split("#")[0]
        node = page.rsplit("/", 1)[-1]
        t = text(page)
        if not t:
            continue
        if node in INDEX_PAGES:
            for ln in t.split("\n"):
                m = ENTRY.match(ln)
                if not m:
                    continue
                name = entry_name(_clean_entry(m.group("e")))
                target = urllib.parse.urljoin(page, m.group("u"))
                tpage, _, frag = target.partition("#")
                packet = re.search(r"\bpacket$", _clean_entry(m.group("e"))) is not None
                if tpage not in pages or not (NAME.match(name) or (packet and re.fullmatch(r"[^\s]+", name))):
                    continue      # (a packet is any token: P, X, Z0, qXfer:auxv:read)
                if node.startswith("Concept") and not packet and (" " in name or re.fullmatch(r"[a-z][a-z0-9]*", name)):
                    continue       # a concept ("conditional breakpoints", "traceback"), not a name
                am = re.fullmatch(r"(\S+) annotation", name)
                annotation = am is not None
                if am:
                    name = am.group(1)   # "post-query annotation": the annotation post-query
                a = anc(tpage) or {}
                line = a.get(frag) or 1
                tt = (text(tpage) or "").split("\n")
                low = re.sub(r"\\(\W)", r"\1", "\n".join(tt)).lower()
                if name.startswith("--") and name.lower() not in low and name[1:].lower() in low:
                    name = name[1:]   # indexed as --batch, the page writes -batch
                if name.lower() not in low and not (" " in name and all(w in low for w in name.lower().split())):
                    # an index spelling the page never writes (ARC600 for
                    # "ARC 600"; post-query, from "pre- and post- annotations";
                    # set com2irq, of "set com1irq"): :DocsSymbol would
                    # land on a page that does not show it
                    continue
                # the index anchor sits on the paragraph or heading that
                # indexes it: the nearest line that writes the name
                line = _near(tt, name, line, entry_kind(name, node) == "gdb:command")
                add(name, "gdb:packet" if packet else "gdb:annotation" if annotation else entry_kind(name, node),
                    tpage, line)
            continue
        for name, line in item_commands(t):
            # (named after the command the source registers: "maint set
            # symbol-cache-size size" is the command maint set
            # symbol-cache-size and its argument)
            if known:
                words = name.split()
                name = next((" ".join(words[:k]) for k in range(len(words), 0, -1)
                             if " ".join(words[:k]) in known), None)
                if not name or " " not in name:
                    continue
            add(name, "gdb:command", page, line)
        # definition headings (Guile's "Scheme Procedure: (value-cast value
        # type)", @deffn of the manual): "<category>: `<signature>`"
        for i, ln in enumerate(t.split("\n"), 1):
            m = G.DEF_HEAD.match(ln.strip())
            if not m or not m.group("cat"):
                continue
            sig = htmlmod.unescape(m.group("sig")).replace("\\", "").strip()
            nm = re.match(r"^\(?\s*([^\s()]+)", sig)
            if nm:
                cat = re.sub(r"[^a-z]+", "-", m.group("cat").lower()).strip("-")
                add(nm.group(1), "gdb:" + cat, page, i)
    _source_rows(index, text, out, add)
    # both spellings of every maintenance command ("maint info sections" /
    # "maintenance info sections"), on the same line
    have = {r[0] for r in out}
    for name, kind, page, line in list(out):
        if kind == "gdb:command":
            other = ("maintenance " + name[6:]) if name.startswith("maint ") else \
                ("maint " + name[12:]) if name.startswith("maintenance ") else None
            if other and other not in have:
                add(other, kind, page, line)
                have.add(other)
    return out


def _source_rows(index, text, out, add):
    """Rows the index cannot give, from the source's own names
    (source-commands.txt):
      a command the index writes with its arguments ("load filename") -> a
            row of the command itself on that line
      the other spelling of "maint ..." / "maintenance ..."
      an alias (br, bre, tp, pi, inf, info s ...) -> a row on its command's
            entry line
      a help class (running, data, files) -> the line of `help`'s class list
            that names it"""
    src = source_names(index)
    if not src:
        return
    at = {}
    for name, kind, page, line in out:
        if kind in ("gdb:command", "gdb:mi-command", "gdb:option") and name not in at:
            at[name] = (page, line)
    for name, kind, page, line in out:
        if kind.startswith("gdb:") and name not in at:
            at[name] = (page, line)

    def spellings(n):
        yield n
        if n.startswith("maint "):
            yield "maintenance " + n[6:]
        elif n.startswith("maintenance "):
            yield "maint " + n[12:]

    def place(n):
        for sp in spellings(n):
            if sp in at:
                return at[sp]
        # an index entry with arguments: "load filename", "frame address addr"
        best = None
        for sp in spellings(n):
            for k, v in at.items():
                if k.startswith(sp + " ") and (best is None or len(k) < len(best[0])):
                    best = (k, v)
        return best[1] if best else None
    names = {r[0]: r for r in src}
    for name, kind, _tgt, _w in src:
        if kind in ("command", "set", "show", "info", "class") and name not in at:
            p = place(name)
            if p:
                add(name, "gdb:command", p[0], p[1])
                at.setdefault(name, p)
        if kind in ("command", "set", "show", "info") and name.startswith(("maint ", "maintenance ")):
            p = place(name)
            if p:
                for sp in spellings(name):
                    if sp not in at:
                        add(sp, "gdb:command", p[0], p[1])
                        at[sp] = p
    help_page = next((u.split("#")[0] for _t, u in index if u.split("#")[0].endswith("/Help.html")), None)
    hl = (text(help_page) or "").split("\n") if help_page else []
    for name, kind, _tgt, _w in src:
        if kind == "class" and name not in at:
            for i, ln in enumerate(hl, 1):
                if re.match(r"^\s*%s -- " % re.escape(name), ln):
                    add(name, "gdb:class", help_page, i)
                    at[name] = (help_page, i)
                    break
    # a name the manual only writes in its text ("show remote
    # memory-read-packet-size", COLORTERM, "N stop reply"): a row on the first
    # line that writes it - as code first, else as a whole token
    pages = []
    for _t, u in index:
        pg = u.split("#")[0]
        t = text(pg)
        if t:
            pages.append((pg, t))
    kinds = {"command": "gdb:command", "set": "gdb:command", "show": "gdb:command", "info": "gdb:command",
             "mi": "gdb:mi-command", "env": "gdb:env", "packet": "gdb:packet", "variable": "gdb:variable",
             "function": "gdb:variable", "option": "gdb:option"}
    for name, kind, _tgt, _w in src:
        if name in at or kind not in kinds or len(name) < (2 if kind == "option" else 3):
            continue
        hit = None
        for pg, t in pages:
            i = t.find("`%s`" % name)
            if i < 0:
                i = t.find("`%s " % name)
            if i >= 0:
                hit = (pg, t.count("\n", 0, i) + 1)
                break
        if hit is None:
            rx = re.compile(r"(?<![\w$-])%s(?![\w-])" % re.escape(name))
            for pg, t in pages:
                m = rx.search(t)
                if m:
                    hit = (pg, t.count("\n", 0, m.start()) + 1)
                    break
        if hit:
            add(name, kinds[kind], hit[0], hit[1])
            at[name] = hit
    for name, kind, tgt, _w in src:
        if kind == "alias" and tgt and name not in at:
            p = place(tgt)
            if p:
                # on the line that writes the alias, when the page does
                # ("set var x = 4" near "set variable"), else the command's
                lines = (text(p[0]) or "").split("\n")
                p = (p[0], _near(lines, name, p[1], True) if " " in name else p[1])
                add(name, "gdb:alias", p[0], p[1])
                at[name] = p


def _near(lines, name, line, command=False):
    """The line an index entry lands on. makeinfo puts the entry's anchor
    on the paragraph that indexes it (for a @table item, the description
    under the item): the nearest line that writes the name - a term or a
    heading first (up to 8 lines back, 14 ahead), else any line - or the
    anchor's own. A command matches on its last word ("catch exec" is the
    item "exec" under "catch event")."""
    words = name.lower().split()
    key = words[-1] if command and len(words) > 1 else name.lower()

    def shows(n):
        return 1 <= n <= len(lines) and key in lines[n - 1].replace("\\", "").lower()

    def term(n):
        return re.match(r"^\s*(?:#{1,6} |[-*+] \*\*|\*\*)", lines[n - 1]) is not None
    if shows(line):
        return line
    window = [line - k for k in range(1, 9)] + [line + k for k in range(1, 15)]
    window.sort(key=lambda n: abs(n - line))
    for n in window:
        if shows(n) and term(n):
            return n
    for n in window:
        if shows(n):
            return n
    # (anywhere on the page: the nearest line that writes it)
    alln = sorted(range(1, len(lines) + 1), key=lambda n: abs(n - line))
    for n in alln:
        if shows(n) and term(n):
            return n
    for n in alln:
        if shows(n):
            return n
    return line


def source_cmd(ver):
    """Resources/docs/gdb-manual-VER/source-commands.txt: every name the
    release's source registers (oracle_gdb.py: CLI commands with their full
    spelling, settings, help classes, MI commands, convenience variables and
    functions, packets, options) and every alias with the command it stands
    for - name<TAB>kind<TAB>alias target<TAB>file:line - so the symbol rows
    can give an alias, a "maint" spelling or a command the index writes with
    its arguments a row of its own (rows())."""
    sys.path.insert(0, os.path.join(HERE, "oracle"))
    import oracle_gdb as O
    tree = O._tree(ver)
    names = O.extract(tree)
    al = O.aliases(tree)
    out = []
    seen = set()
    for r in names:
        tgt = al.get(r["name"], ("", ""))[0]
        out.append((r["name"], "alias" if tgt else r["kind"], tgt, r["where"]))
        seen.add(r["name"])
    for a, (t, w) in sorted(al.items()):
        if a not in seen:
            out.append((a, "alias", t, w))
    d.write_atomic(os.path.join(d.DOCS, set_name(ver), "source-commands.txt"),
                   "".join("%s\t%s\t%s\t%s\n" % r for r in out))
    print("%s: %d source names (%d aliases)" % (set_name(ver), len(out), sum(1 for r in out if r[1] == "alias")))


def source_names(index):
    """The set's source-commands.txt rows, [(name, kind, target, where)]."""
    for _t, u in index:
        for v in G.versions() + [m for m in re.findall(r"gdb-(\d+(?:\.\d+)*)-release", u)]:
            pass
        break
    path = None
    for n in os.listdir(d.DOCS):
        if n.startswith("gdb-manual-") and index:
            idx = os.path.join(d.DOCS, n, "index.tsv")
            try:
                with open(idx, encoding="utf-8") as fh:
                    first = fh.readline().rstrip("\n").split("\t")[-1]
            except OSError:
                continue
            if first == index[0][1]:
                path = os.path.join(d.DOCS, n, "source-commands.txt")
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [tuple(l.rstrip("\n").split("\t")) for l in fh if l.count("\t") == 3]


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cmd, ver = argv[1], argv[2]
    if cmd == "index":
        index_cmd(ver)
    elif cmd == "source":
        source_cmd(ver)
    elif cmd == "seed":
        seed_cmd(ver, argv[3])
    elif cmd == "nodes":
        for depth, title, url in crawl(ver):
            print("%s%s\t%s" % ("  " * depth, title, url))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
