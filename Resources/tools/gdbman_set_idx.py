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
ENTRY = re.compile(r"^\s*-\s+\[(?P<e>[^\]]+)\]\((?P<u>[^)\s]+)\)")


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

    def add(name, kind, page, line):
        if page in skip or not name or (name, page, line) in seen:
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
                add(name, "gdb:packet" if packet else entry_kind(name, node), tpage, line)
            continue
        for name, line in item_commands(t):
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
    return out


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


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cmd, ver = argv[1], argv[2]
    if cmd == "index":
        index_cmd(ver)
    elif cmd == "seed":
        seed_cmd(ver, argv[3])
    elif cmd == "nodes":
        for depth, title, url in crawl(ver):
            print("%s%s\t%s" % ("  " * depth, title, url))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
