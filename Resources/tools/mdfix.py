#!/usr/bin/env python3
"""Markdown repairs shared by the source-tree book builders
(mdrepo_build.py's nightmare plan, mdbook_build.py).

Everything here works on the text of one markdown document and leaves the
inside of a code block byte-exact unless the function says otherwise.

  blocks(text)            split into prose runs and fenced blocks
  fix_headings(text)      one h1 (the first heading), no level skips
  sniff_fence(body)       a language for an unlabelled listing, from its text
  label_fences(text)      apply sniff_fence to every unlabelled fence
  url_fences_to_lists     a fence holding only URLs -> a list of autolinks
  lone_code_lines         a line that is one code span, glued under a prose
                          line, becomes its own paragraph
  space_fences            a blank line before and after every fence
  space_headings          a blank line before and after every heading
  squeeze_blank           runs of blank lines outside code -> one
"""
import re

FENCE = re.compile(r"^([ \t]*(?:>[ \t]*)*)(`{3,}|~{3,})[ \t]*(.*?)[ \t]*$")


def blocks(text):
    """[("prose", [lines])] / [("code", open_line, [body lines], close_line)].

    A fence left open at EOF is closed (close_line is synthesised)."""
    out, cur, fence = [], [], None
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is None:
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                if cur:
                    out.append(("prose", cur))
                    cur = []
                fence = (m.group(2), line)
                body = []
            else:
                cur.append(line)
        else:
            if m and m.group(2)[0] == fence[0][0] and len(m.group(2)) >= len(fence[0]) \
                    and not m.group(3):
                out.append(("code", fence[1], body, line))
                fence = None
            else:
                body.append(line)
    if fence is not None:
        m = FENCE.match(fence[1])
        out.append(("code", fence[1], body, m.group(1) + m.group(2)))
    elif cur:
        out.append(("prose", cur))
    return out


def join(blks):
    lines = []
    for b in blks:
        if b[0] == "prose":
            lines += b[1]
        else:
            lines += [b[1]] + b[2] + [b[3]]
    return "\n".join(lines)


def map_prose(text, fn):
    """fn(list of lines) -> list of lines, for every prose run."""
    return join([("prose", fn(b[1])) if b[0] == "prose" else b for b in blocks(text)])


# ── headings ────────────────────────────────────────────────────────────

ATX = re.compile(r"^(#{1,6})[ \t]+(\S.*?)[ \t]*#*[ \t]*$")


def fix_headings(text, title=None):
    """The first heading becomes the h1; every later heading nests under the
    nearest earlier heading of a shallower source level, one level deeper than
    it, so a second "# x" becomes an h2 and an h1 -> h3 jump becomes h1 -> h2.
    `title` replaces the first heading's text (or is added when there is none).
    Setext headings are rewritten as ATX."""
    def fix(lines):
        out = []
        for i, line in enumerate(lines):
            # setext -> ATX
            if out and re.match(r"^(=+|-{2,})[ \t]*$", line) and out[-1].strip() \
                    and not ATX.match(out[-1]) and not re.match(r"^\s*([-*+>|]|\d+[.)])\s", out[-1]) \
                    and (len(out) < 2 or not out[-2].strip()) and line[0] == "=":
                out[-1] = "# " + out[-1].strip()
                continue
            out.append(line)
        return out
    blks = [("prose", fix(b[1])) if b[0] == "prose" else b for b in blocks(text)]
    stack, seen = [], False
    for b in blks:
        if b[0] != "prose":
            continue
        for i, line in enumerate(b[1]):
            m = ATX.match(line)
            if not m:
                continue
            lvl, txt = len(m.group(1)), m.group(2).strip()
            if not seen:
                seen = True
                stack = [(lvl, 1)]
                new = 1
                if title:
                    txt = title
            else:
                while len(stack) > 1 and stack[-1][0] >= lvl:
                    stack.pop()
                new = min(stack[-1][1] + 1, 6)
                stack.append((lvl, new))
            b[1][i] = "#" * new + " " + txt
    out = join(blks)
    if not seen and title:
        out = "# " + title + "\n\n" + out.lstrip("\n")
    return out


# ── fence languages ─────────────────────────────────────────────────────

GDB = re.compile(r"^(gef➤|gef>|gdb-peda\$|\(gdb\)|pwndbg>|Breakpoint \d+[, ]|Reading symbols from"
                 r"|Starting program:|Program received signal|Temporary breakpoint|\[\+\] |\[\*\] "
                 r"|\[#\d+\] |─{5,}|━{5,}|\$\d+ = |Dump of assembler code)")
GDB_PROMPT = ("gef➤", "gdb-peda$", "(gdb)", "pwndbg>")
PROMPT = re.compile(r"^(\$|#|>|\w+@[\w.-]+[:~][^$#]*[$#]|PS [A-Z]:\\[^>]*>|C:\\[^>]*>)\s+[\w./~-]")
PY = re.compile(r"^(from \w[\w.]* import |import \w|def \w+\(.*\):|class \w+.*:|print[ (]|if __name__"
                r"|\w+ = (process|remote|ELF|gdb\.debug)\(|#!/usr/bin/(env )?python"
                r"|target\.(send|recv)|for \w+ in .*:|while .*:$|try:$|with .*:$)")
CSIG = re.compile(r"^(static |unsigned |const |extern |struct |typedef |enum |union )*"
                  r"(undefined\d*|void|int|uint|long|ulong|ulonglong|longlong|char|uchar|byte|bool"
                  r"|short|ushort|float|double|size_t|ssize_t|u?int\d+_t|code|FILE|\w+_t|struct \w+"
                  r"|dword|qword|word)\s*\**\s*\w+\s*\([^;]*\)?\s*\{?$")
CLINE = re.compile(r"((;|\{|\}|\*/|\)\s*\{)\s*(//.*|/\*.*\*/)?$"
                   r"|^(case .*:|default:|if \(.*|else\b.*|while \(.*|for \(.*|do \{?|switch ?\(.*)$)")
MNEM = (r"(mov[a-z]*|push[a-z]*|pop[a-z]*|lea[a-z]*|call[a-z]*|jmp[a-z]*|j[a-z]{1,3}|ret[a-z]*"
        r"|xor[a-z]*|add[a-z]*|sub[a-z]*|cmp[a-z]*|test[a-z]*|syscall|int|nop[a-z]*|and[a-z]*|or[a-z]*"
        r"|inc[a-z]*|dec[a-z]*|leave|sh[lr][a-z]*|sar[a-z]*|imul[a-z]*|mul[a-z]*|i?div[a-z]*|cdqe?"
        r"|endbr(64|32)|hlt|not[a-z]*|neg[a-z]*|xchg[a-z]*|movzx|movsx|bnd|rep[a-z]*|stos[a-z]*"
        r"|loop[a-z]*|cvt[a-z0-9]+|pxor|[a-z]+ps|[a-z]+pd|[a-z]+ss|[a-z]+sd|b[a-z]{0,2}|ldr|str|swap)")
ASM_ADDR = re.compile(r"^\s*(=>\s*)?(0x)?[0-9a-f]{3,16}(\s+<[^>]*>)?:?\s+"
                      r"((([0-9a-f]{2}\s)+\s*)" + MNEM + r"\b|" + MNEM + r"(\s|$))", re.I)
ASM_GH = re.compile(r"^\s*([0-9a-f]{4}:)?[0-9a-f]{4,16}\s+([0-9a-f]{2}\s?)+\s+[A-Z]{2,10}\b")
ASM_PLAIN = re.compile(r"^\s*(\w+:\s*)?" + MNEM + r"(\s+[%$\w\[\]().,:+*\- <>@]+)?\s*([;#].*)?$", re.I)
HEXBYTES = re.compile(r"^\s*([0-9a-f]{2}\s?)+$", re.I)


def sniff_fence(body):
    """A language label for an unlabelled listing, or "" when it can't be told.

    Written for exploit write-ups: decompiler C, pwntools scripts, objdump and
    Ghidra listings, shell and debugger transcripts.  A debugger transcript,
    a run of the target, a hexdump or a hand-drawn layout is "text"."""
    lines = [l.rstrip() for l in body if l.strip()]
    if not lines:
        return ""
    st = [l.strip() for l in lines]
    first = st[0]
    n = len(lines)
    if any(GDB.match(l) for l in st[:3]) or any(l.startswith(GDB_PROMPT) for l in st):
        return "text"
    if first.startswith(">>> "):
        return "pycon"
    py = sum(1 for l in st if PY.match(l))
    inc = sum(1 for l in st if re.match(r"^#\s*(include|define)\b", l))
    if PROMPT.match(first) and not inc and not (first[0] == "#" and py):
        return "console"
    c_sig = sum(1 for l in st if CSIG.match(l))
    c_line = sum(1 for l in st if CLINE.search(l))
    hexonly = sum(1 for l in lines if HEXBYTES.match(l))
    asm = sum(1 for l in lines if not HEXBYTES.match(l)
              and (ASM_ADDR.match(l) or ASM_GH.match(l) or ASM_PLAIN.match(l)))
    if inc or (c_sig and c_line >= 1) or first.startswith("/* WARNING"):
        return "c"
    if py >= 2 or (py >= 1 and n <= 6 and not c_line) or first.startswith("#!/usr/bin/env python") \
            or first.startswith("#!/usr/bin/python"):
        return "python"
    if asm and asm >= (n - hexonly) * 0.5:
        return "asm"
    if first.startswith(("#!/bin/sh", "#!/bin/bash", "#!/usr/bin/env bash")):
        return "sh"
    if py == 0 and re.search(r"[{};]", "\n".join(st)) and \
            (c_line >= max(2, n * 0.45) or (c_line == n and re.search(r"[(=]", first))):
        return "c"
    # what is left is output: a run of the target, a hexdump, a memory map, a
    # hand-drawn layout.  Only call it text when nothing in it reads as code.
    if c_line + py + asm <= n * 0.15:
        return "text"
    return ""


def label_fences(text, sniff=sniff_fence, stats=None):
    blks = blocks(text)
    for i, b in enumerate(blks):
        if b[0] != "code":
            continue
        m = FENCE.match(b[1])
        if m.group(3):
            continue
        lang = sniff(b[2])
        if stats is not None:
            stats[lang or "(bare)"] = stats.get(lang or "(bare)", 0) + 1
        if lang:
            blks[i] = ("code", m.group(1) + m.group(2) + lang, b[2], b[3])
    return join(blks)


URL_LINE = re.compile(r"^\s*(https?://\S+)\s*$")


def url_fences_to_lists(text):
    """A fence whose every line is a bare URL is a list of links, not code:
    inside the fence the reader cannot follow them."""
    out = []
    for b in blocks(text):
        if b[0] == "code" and not FENCE.match(b[1]).group(3):
            nz = [l for l in b[2] if l.strip()]
            if nz and all(URL_LINE.match(l) for l in nz):
                pre = FENCE.match(b[1]).group(1)
                out.append(("prose", [pre + "- <" + URL_LINE.match(l).group(1) + ">" for l in nz]))
                continue
        out.append(b)
    return join(out)


LONE_CODE = re.compile(r"^`[^`\n]+`[ \t]*$")


def lone_code_lines(text):
    """A line that is nothing but one code span, written directly under a line
    of prose (a command under the sentence that introduces it), would be
    joined into that sentence when rendered: make it its own paragraph."""
    def fix(lines):
        out = []
        for i, line in enumerate(lines):
            if LONE_CODE.match(line):
                prev = out[-1] if out else ""
                if prev.strip() and not re.match(r"^\s*([-*+>|#]|\d+[.)])", prev) and not LONE_CODE.match(prev):
                    out.append("")
                out.append(line)
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if nxt.strip() and not LONE_CODE.match(nxt) and not re.match(r"^\s*([-*+>|#]|\d+[.)])", nxt):
                    out.append("")
                continue
            out.append(line)
        return out
    return map_prose(text, fix)


def space_fences(text):
    """A blank line before and after every fenced block (top level only)."""
    lines = []
    for b in blocks(text):
        if b[0] == "prose":
            lines += b[1]
            continue
        nested = FENCE.match(b[1]).group(1).strip() != "" or b[1][:1] in " \t"
        if not nested and lines and lines[-1].strip():
            lines.append("")
        lines += [b[1]] + b[2] + [b[3]]
        lines.append("\0FENCE_END" if not nested else "\0NESTED_END")
    out = []
    for i, l in enumerate(lines):
        if l == "\0NESTED_END":
            continue
        if l == "\0FENCE_END":
            nxt = next((x for x in lines[i + 1:] if not x.startswith("\0")), None)
            if nxt is not None and nxt.strip():
                out.append("")
            continue
        out.append(l)
    return "\n".join(out)


def space_headings(text):
    """A blank line before and after every ATX heading."""
    def fix(lines):
        out = []
        for i, l in enumerate(lines):
            if ATX.match(l):
                if out and out[-1].strip():
                    out.append("")
                out.append(l)
                if i + 1 < len(lines) and lines[i + 1].strip():
                    out.append("")
            else:
                out.append(l)
        return out
    blks = blocks(text)
    res = []
    for k, b in enumerate(blks):
        if b[0] == "prose":
            b = ("prose", fix(b[1]))
            # a heading that is the last prose line before a fence
            if b[1] and ATX.match(b[1][-1]) and k + 1 < len(blks):
                b[1].append("")
        res.append(b)
    return join(res)


def squeeze_blank(text):
    def fix(lines):
        out = []
        for l in lines:
            if not l.strip() and out and not out[-1].strip():
                continue
            out.append(l if l.strip() else "")
        return out
    return map_prose(text, fix)
