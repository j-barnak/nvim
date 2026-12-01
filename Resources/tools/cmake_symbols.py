"""Symbol rows for the CMake site that its objects.inv does not list.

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
placeholder (`<...>`); a block right under a heading that already is that
signature (the `.. signature::` case) is skipped.
"""
import re

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*(\S*)")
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
                if done and name:
                    out.append((name, i + 2))
        i = j + 1
    return out


def extra_symbols(built):
    rows = []
    for rel, (_anchors, md) in sorted(built.items()):
        m = re.match(r"^command/([A-Za-z_][A-Za-z0-9_]*)\.html$", rel)
        if not m:
            continue
        seen = set()
        for name, line in _forms(md, m.group(1)):
            if name not in seen:
                seen.add(name)
                rows.append((name, "cmake:signature", rel[:-5] + ".md", line))
    return rows
