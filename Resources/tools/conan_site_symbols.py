"""Names the Conan 2 docs document that objects.inv does not list.

docsbuild.py loads this module for the `conan` site (recipe opt
`sitesyms=conan_site_symbols.py`, site_hook_symbols) and calls
extra_symbols(built), built = {page.html: (anchors {id: line}, markdown)}.
It returns [(name, kind, page.md, line)], each line showing the name:

  cli:command        every `conan ...` command and subcommand: the `usage:`
                     line of its help block ("conan install", "conan config
                     install", "conan workspace super-install"), or the
                     heading of a command group that has none ("conan cache")
  cli:option         every option of every help block, long and short form
                     ("conan install --build", "conan install -b"), on its
                     own line of the help text
  conf               every configuration key: the `conan config list`
                     listing in global.conf ("tools.cmake.cmaketoolchain:
                     generator") and every `**tools.x:y**` item of a tool's
                     own page (the same key, landing where that tool
                     documents it)
  conanfile:method   every recipe method ("package_info()", reference/
                     conanfile/methods/*), also as "conanfile.package_info()"
  conanfile:attribute every attribute heading of reference/conanfile/
                     attributes ("conanfile.exports_sources")
"""
import re

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
OPT = re.compile(r"^  (-[\w:-]+)(?: [A-Z_\[\]{}.,|a-z]+?)?(?:, (--?[\w:-]+)(?: [A-Z_\[\]{}.,|a-z]+?)?)?(?:  |$)")
CONF_LIST = re.compile(r"^((?:core|tools|user)\.[\w.-]+:[\w.-]+):\s")
CONF_ITEM = re.compile(r"^\s*[-*]\s+\*\*((?:core|tools|user)\.[\w.-]+:[\w.-]+)\*\*")
HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*$")


def _blocks(md):
    """(start line, [lines]) of every fenced block; line numbers 1-based."""
    out, cur, fence, start = [], None, None, 0
    for no, ln in enumerate(md.split("\n"), 1):
        m = FENCE.match(ln)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                out.append((start, cur))
                fence = None
            else:
                cur.append(ln)
            continue
        if m:
            fence, start, cur = m.group(1), no + 1, []
    return out


def _cli(rel, md):
    rows = []
    for start, lines in _blocks(md):
        cmd = None
        for i, ln in enumerate(lines):
            no = start + i
            if ln.startswith("$ "):
                cmd = None
                continue
            if ln.startswith("usage: conan"):
                words = []
                for t in ln.split()[1:]:
                    if re.match(r"^[a-z][\w-]*$", t):
                        words.append(t)
                    else:
                        break
                cmd = " ".join(words)
                rows.append((cmd, "cli:command", rel, no))
                continue
            if cmd:
                m = OPT.match(ln)
                if m:
                    for o in (m.group(1), m.group(2)):
                        if o and o not in ("-h", "--help"):
                            rows.append(("%s %s" % (cmd, o), "cli:option", rel, no))
    return rows


def _plain(s):
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return re.sub(r"\\(.)", r"\1", s).replace("`", "").strip()


def extra_symbols(built):
    rows, heads = [], []
    for page, (_anchors, md) in sorted(built.items()):
        rel = page[:-5] + ".md"
        if rel.startswith("reference/commands"):
            rows += _cli(rel, md)
        if rel == "reference/config_files/global_conf.md":
            for start, lines in _blocks(md):
                for i, ln in enumerate(lines):
                    m = CONF_LIST.match(ln)
                    if m:
                        rows.append((m.group(1), "conf", rel, start + i))
        fence = None
        for no, ln in enumerate(md.split("\n"), 1):
            f = FENCE.match(ln)
            if fence:
                if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence):
                    fence = None
                continue
            if f:
                fence = f.group(1)
                continue
            m = CONF_ITEM.match(ln)
            if m:
                rows.append((m.group(1), "conf", rel, no))
                continue
            h = HEAD.match(ln)
            if not h:
                continue
            level, text = len(h.group(1)), _plain(h.group(2))
            if rel.startswith("reference/commands") and re.match(r"^conan( [a-z][\w-]*)+$", text):
                heads.append((text, "cli:command", rel, no))
                continue
            if rel.startswith("reference/conanfile/methods/") and level == 1 and \
                    re.match(r"^[a-z_]+\(\)$", text):
                rows.append((text, "conanfile:method", rel, no))
                rows.append(("conanfile." + text, "conanfile:method", rel, no))
            elif rel == "reference/conanfile/attributes.md" and level >= 3:
                for name in re.split(r",\s*", text):
                    if re.match(r"^[a-z_][a-z0-9_.]*$", name):
                        rows.append(("conanfile." + name, "conanfile:attribute", rel, no))
    have = {r[0] for r in rows if r[1] == "cli:command"}
    return rows + [h for h in heads if h[0] not in have]
