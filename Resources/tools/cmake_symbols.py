"""Symbol rows (and index grouping) for the CMake site that its objects.inv
does not give.

The recipe row `cmake site` names this module (`sitesyms=cmake_symbols.py`);
docsbuild.site_hook_symbols calls extra_symbols(built) after the inventory
rows and adds what it returns to symbols.tsv.

CMake documents a command's forms two ways. A `.. signature::` block
(install(TARGETS ...), file(READ ...)) renders as a heading that holds the
whole signature, and the inventory already lists it (cmake:command
"install(targets)"). Many commands instead give each form as a cmake code
block under a section heading (target_link_libraries, add_library,
target_include_directories, ...): those forms have no inventory row, so
:DocsSymbol could only find the command as a whole. Each such block becomes a
`cmake:signature` row named by the form, written on one line with its
whitespace collapsed (`target_link_libraries(<target> <PRIVATE|PUBLIC|INTERFACE>
<item>... [<PRIVATE|PUBLIC|INTERFACE> <item>...]...)`), landing on the
block's first code line.

A block is a form, not an example, when it is a ```cmake fence on a
command/<name>.md page whose first line starts `<name>(` and that writes a
placeholder (`<...>`, not a `$<...>` generator expression) in the form
itself; a block right under a heading that already is that
signature (the `.. signature::` case) is skipped.
"""
import re

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*(\S*)")
_PLACEHOLDER = re.compile(r"(?<!\$)<[A-Za-z_][^<>]*>")
_SIG_HEAD = re.compile(r"^#{2,6}\s+`([^`]+)`\s*$")


def _forms(md, cmd):
    lines = md.split("\n")
    out = []
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        fence, lang = m.group(1), m.group(2)
        j = i + 1
        while j < len(lines):
            e = _FENCE.match(lines[j])
            if e and e.group(1)[0] == fence[0] and len(e.group(1)) >= len(fence) and not e.group(2):
                break
            j += 1
        body = lines[i + 1:j]
        if lang == "cmake" and body and body[0].lstrip().startswith(cmd + "(") and "<" in "\n".join(body):
            prev = i - 1
            while prev >= 0 and not lines[prev].strip():
                prev -= 1
            h = _SIG_HEAD.match(lines[prev]) if prev >= 0 else None
            if not (h and h.group(1).startswith(cmd + "(")):
                # the form only: a block may go on with a second call or a
                # comment after the closing parenthesis
                text, depth, done = [], 0, False
                for ln in body:
                    seg = []
                    for ch in ln:
                        seg.append(ch)
                        if ch == "(":
                            depth += 1
                        elif ch == ")":
                            depth -= 1
                            if depth == 0:
                                done = True
                                break
                    text.append("".join(seg))
                    if done:
                        break
                name = " ".join(" ".join(text).split())
                # a form writes a placeholder (<target>, <item>...); a
                # generator expression ($<CONFIG>) is not one: such a block
                # is an example
                if done and name and _PLACEHOLDER.search(name):
                    out.append((name, i + 2))
        i = j + 1
    return out


_GENEX_HEAD = re.compile(r"^(?:\s*>)*\s*#{2,6}\s+`(\$<[^`]+>)`\s*$")
_STUB = "This page was once part of an older version of the CMake tutorial"


def _genex(md):
    """Every generator-expression signature heading of a page: `.. genex::`
    gives one inventory object per directive, but a directive with several
    signatures ($<STRING:LENGTH,...>, $<STRING:SUBSTRING,...>, ...) lists
    only its first; each one is a heading on the page."""
    out, fence = [], None
    for no, line in enumerate(md.split("\n"), 1):
        f = _FENCE.match(line.lstrip(" >"))
        if fence:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence):
                fence = None
            continue
        if f:
            fence = f.group(1)
            continue
        m = _GENEX_HEAD.match(line)
        if m:
            out.append((m.group(1), no))
    return out


def index_items(items, text):
    """index.tsv rows [section, title, rel.md], reading order. The old
    tutorial's steps are :orphan: redirect stubs since 4.2 ("This page was
    once part of an older version of the CMake tutorial"): no toctree reaches
    them, so they landed in the CMake Tutorial group again, after the release
    notes, as a second set of "Step N" rows. They get a group of their own,
    in step order, at the end."""
    keep, stubs = [], []
    for it in items:
        if it[2].startswith("guide/tutorial/") and _STUB in (text(it[2]) or "")[:2000]:
            stubs.append(it)
        else:
            keep.append(it)

    def step(it):
        m = re.match(r"Step (\d+)", it[1])
        return (int(m.group(1)) if m else 999, it[1])
    for it in sorted(stubs, key=step):
        it[0] = "CMake Tutorial: old steps (moved)"
        keep.append(it)
    return keep


def extra_symbols(built):
    rows = []
    for rel, (_anchors, md) in sorted(built.items()):
        for name, line in _genex(md):
            rows.append((name, "cmake:genex", rel[:-5] + ".md", line))
        m = re.match(r"^command/([A-Za-z_][A-Za-z0-9_]*)\.html$", rel)
        if not m:
            continue
        seen = set()
        for name, line in _forms(md, m.group(1)):
            if name not in seen:
                seen.add(name)
                rows.append((name, "cmake:signature", rel[:-5] + ".md", line))
    return rows
