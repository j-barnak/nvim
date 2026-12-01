#!/usr/bin/env python3
"""Pre-pass for markdown written for MkDocs (Material + pymdownx), so the
SOURCE of an mkdocs site reads like the site and not like its markup.

    mkdocs_md.py [FILE]          markdown on stdin (or FILE) -> stdout
    import mkdocs_md; mkdocs_md.convert(text)

The viewer runs it (through md_convert.py mkdocs FILE) on every .md file of a
clone that is an mkdocs source tree: a provider spec with `mkdocs = true`
(ebpf-docs, whose sparse clone has no mkdocs.yml) or any tree with an
mkdocs.yml above the file. What it rewrites, outside fenced code only:

  <!-- comments -->        dropped, one-line or multi-line (ebpf-docs fences
                           generated parts with <!-- [HELPER_FUNC_DEF] -->,
                           <!-- [FEATURE_TAG](x) --> ...)
  :octicons-tag-24: v5.8   icon shortcodes go (the text after them stays);
                           :material-check: / :material-close: in a support
                           table become ✓ / ✗, since there they ARE the data
  `#!c code`               pymdownx inline-highlight hint dropped: `code`
  !!! kind "title"         admonitions (and collapsible ??? / ???+) become
  ??? kind "title"         GFM callouts per the converter rulings:
      body                   > [!NOTE] title
                             > body
                           kinds: note/info/abstract/summary/example/question/
                           quote -> NOTE (example etc. keep their name as the
                           title when there is none), tip/hint/success -> TIP,
                           warning/caution/attention -> WARNING,
                           danger/error/failure/bug -> CAUTION,
                           important -> IMPORTANT. The body is the indented
                           block, converted recursively (nested admonitions,
                           code fences).
  === "Tab"                content tabs: the label as a bold line, the
      body                 indented body dedented under it
  > Copyright (c) ... All rights reserved.
                           a copyright line quoted on its own (ebpf-docs pastes
                           libbpf's header notice into every helper page's
                           Definition) is boilerplate, not documentation
"""
import re
import sys

KIND = {
    "note": "NOTE", "info": "NOTE", "abstract": "NOTE", "summary": "NOTE", "tldr": "NOTE",
    "example": "NOTE", "question": "NOTE", "help": "NOTE", "faq": "NOTE", "quote": "NOTE",
    "cite": "NOTE", "seealso": "NOTE",
    "tip": "TIP", "hint": "TIP", "success": "TIP", "check": "TIP", "done": "TIP",
    "warning": "WARNING", "caution": "WARNING", "attention": "WARNING",
    "danger": "CAUTION", "error": "CAUTION", "failure": "CAUTION", "fail": "CAUTION",
    "missing": "CAUTION", "bug": "CAUTION",
    "important": "IMPORTANT",
}
# the kinds a callout marker names itself; the others keep their own word
NATIVE = {"note", "tip", "warning", "caution", "important"}
ADMON = re.compile(r'^(\s*)(?:!!!|\?\?\?\+?)\s+([A-Za-z][\w-]*)((?:\s+[\w-]+)*)\s*(?:"([^"]*)")?\s*$')
TAB = re.compile(r'^(\s*)===\+?\s+"([^"]*)"\s*$')
FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})")
ICON = re.compile(r":(?:octicons|material|fontawesome|simple)-[a-z0-9-]+:")
INLINE_HL = re.compile(r"`#!([A-Za-z0-9_+-]+)\s+")
COPYRIGHT = re.compile(r"^\s*>\s*Copyright\s*\([cC]\)\s.*\ball rights reserved\.?\s*$", re.I)


def _indent(l):
    return len(l) - len(l.lstrip(" "))


def _dedent(lines, n):
    out = []
    for l in lines:
        if l.strip() == "":
            out.append("")
        else:
            k = min(n, _indent(l))
            out.append(l[k:])
    return out


def _inline(l):
    l = l.replace(":material-check:", "✓").replace(":material-close:", "✗")
    l = ICON.sub("", l)
    # "[ v5.8](url)" left by a dropped icon at the start of a link text
    l = re.sub(r"\[\s+", "[", l)
    l = INLINE_HL.sub("`", l)
    return l


def _strip_comments(lines):
    """Drop <!-- ... --> outside fences; a line left empty by it goes."""
    out, fence, in_c = [], None, False
    for l in lines:
        m = FENCE.match(l)
        if fence is None and not in_c and m:
            fence = m.group(2)[0] * 3
            out.append(l)
            continue
        if fence is not None:
            if l.strip().startswith(fence):
                fence = None
            out.append(l)
            continue
        orig = l
        buf = ""
        while l:
            if in_c:
                j = l.find("-->")
                if j < 0:
                    l = ""
                    break
                l = l[j + 3:]
                in_c = False
            else:
                i = l.find("<!--")
                if i < 0:
                    buf += l
                    break
                buf += l[:i]
                l = l[i + 4:]
                in_c = True
        if buf.strip() == "" and orig.strip() != "":
            continue          # the line was only a comment
        out.append(buf.rstrip() if buf != orig else orig)
    return out


def _blocks(lines):
    out, i, n, fence = [], 0, len(lines), None
    while i < n:
        l = lines[i]
        m = FENCE.match(l)
        if fence is not None:
            out.append(l)
            if l.strip().startswith(fence):
                fence = None
            i += 1
            continue
        if m:
            fence = m.group(2)[0] * 3
            out.append(l)
            i += 1
            continue
        am, tm = ADMON.match(l), TAB.match(l)
        if am or tm:
            base = _indent(l)
            j = i + 1
            body = []
            while j < n and (lines[j].strip() == "" or _indent(lines[j]) > base):
                body.append(lines[j])
                j += 1
            while body and body[-1].strip() == "":
                body.pop()
                j -= 1
            inner = [x for x in body if x.strip()]
            step = min((_indent(x) for x in inner), default=base + 4) - base
            sub = _blocks(_dedent(body, base + max(step, 1)))
            pad = " " * base
            if am:
                kind = am.group(2).lower()
                title = (am.group(4) or "").strip()
                if not title and kind not in NATIVE and am.group(4) is None:
                    title = kind.capitalize()
                out.append(pad + "> [!%s]%s" % (KIND.get(kind, "NOTE"), (" " + _inline(title)) if title else ""))
                while sub and sub[0].strip() == "":
                    sub.pop(0)
                for x in sub:
                    out.append(pad + (("> " + x) if x.strip() else ">"))
            else:
                out.append(pad + "**%s**" % _inline(tm.group(2)))
                out.append("")
                out.extend((pad + x) if x.strip() else "" for x in sub)
            i = j
            continue
        if COPYRIGHT.match(l):
            i += 1
            # and the blank line it leaves behind, when one already precedes
            if i < n and lines[i].strip() == "" and out and out[-1].strip() == "":
                i += 1
            continue
        out.append(_inline(l))
        i += 1
    return out


def convert(text):
    lines = text.replace("\r\n", "\n").split("\n")
    lines = _strip_comments(lines)
    lines = _blocks(lines)
    # runs of blank lines left by dropped comments
    out = []
    for l in lines:
        if l.strip() == "" and out and out[-1].strip() == "":
            continue
        out.append(l)
    return "\n".join(out)


def main():
    src = open(sys.argv[1], encoding="utf-8", errors="replace").read() if len(sys.argv) > 1 else sys.stdin.read()
    sys.stdout.write(convert(src))
    if not src.endswith("\n"):
        return 0
    sys.stdout.write("" if convert(src).endswith("\n") else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
