#!/usr/bin/env python3
"""Menu for the :Docs "PE / COFF format" entry.

    pe_index.py PE_CLONE [WINSDK_CLONE]    (default: PE_CLONE/../../winsdk/master)

PE_CLONE is the sparse clone of github.com/MicrosoftDocs/win32 holding
desktop-src/Debug (the PE/COFF specification lives there as pe-format.md,
next to ~120 pages about debugging, error handling, structured exception
handling and DbgHelp symbol handling). A file picker over it showed bare file
names (abnormaltermination.md, about-dbghelp.md ...) and made those other
pages look like part of "PE format". Writes, atomically:

  PE_CLONE/menu.tsv    the PE entry: display<TAB>path
      PE Format (the PE/COFF specification)             desktop-src/Debug/pe-format.md
      IMAGE_NT_HEADERS64 structure (winnt.h)  [structures]   <WINSDK>/.../ns-winnt-...md
      ... the winnt.h IMAGE_* structures and the ImageHlp / DbgHelp
      image functions (ImageNtHeader, ImageRvaToVa, MapAndLoad,
      CheckSumMappedFile ...) from the Win32 API clone when it is on disk,
      and the Debug pages about the Image Help Library;
      last row: "Other Debug pages ..." -> @other.tsv (a sub-menu)
  PE_CLONE/other.tsv   every other Debug page, titled, grouped by the
                       section of toc.yml it sits in (Error Handling,
                       Structured Exception Handling, Debugging, DbgHelp ...)

Titles come from each page's front matter (`title:`). Paths outside the
clone are absolute; "@file" rows name a sub-menu beside menu.tsv.
"""
import os
import re
import sys
import tempfile


def title_of(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(3000)
    except OSError:
        return None
    m = re.search(r"^title:\s*(.+?)\s*$", head, re.M)
    if not m:
        return None
    t = m.group(1)
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        t = t[1:-1]
    return t


def toc_sections(toc):
    """href (file name) -> top-level toc section name."""
    out, top = {}, None
    try:
        lines = open(toc, encoding="utf-8").read().split("\n")
    except OSError:
        return out
    name = None
    for l in lines:
        m = re.match(r"^(\s*)- name:\s*\"?(.*?)\"?\s*$", l)
        if m:
            name = m.group(2)
            if m.group(1) == "":
                top = name
            continue
        m = re.match(r"^\s*href:\s*(\S+)", l)
        if m and top and not m.group(1).startswith(("/", "http")):
            out.setdefault(m.group(1), top)
    return out


def write(path, rows):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".menu")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.writelines(rows)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main(clone, winsdk=None):
    dbg = os.path.join(clone, "desktop-src", "Debug")
    if not os.path.isfile(os.path.join(dbg, "pe-format.md")):
        sys.stderr.write("pe_index: no desktop-src/Debug/pe-format.md under %s\n" % clone)
        return 1
    sect = toc_sections(os.path.join(dbg, "toc.yml"))
    menu = ["PE Format (the PE/COFF specification)  [format]\tdesktop-src/Debug/pe-format.md\n"]
    image_pages, other = [], []
    for fn in sorted(os.listdir(dbg)):
        if not fn.endswith(".md") or fn == "pe-format.md":
            continue
        t = title_of(os.path.join(dbg, fn)) or fn[:-3]
        rel = "desktop-src/Debug/" + fn
        if re.search(r"\bimage", fn, re.I) or re.search(r"\bImage(Hlp| Help| Access| Integrity| Modification)", t):
            image_pages.append((t, rel))
        else:
            other.append((sect.get(fn, "Other"), t, rel))
    if winsdk:
        content = os.path.join(winsdk, "sdk-api-src", "content")
        structs, funcs = [], []
        wd = os.path.join(content, "winnt")
        if os.path.isdir(wd):
            for fn in sorted(os.listdir(wd)):
                if fn.startswith("ns-winnt-image_") or fn in ("ns-winnt-image_dos_header.md",):
                    p = os.path.join(wd, fn)
                    structs.append((title_of(p) or fn[:-3], p))
        for hdr, pat in (("imagehlp", r"^n[fc]-imagehlp-"), ("dbghelp", r"^nf-dbghelp-image")):
            hd = os.path.join(content, hdr)
            if os.path.isdir(hd):
                for fn in sorted(os.listdir(hd)):
                    if re.match(pat, fn):
                        p = os.path.join(hd, fn)
                        funcs.append((title_of(p) or fn[:-3], p))
        menu += ["%s  [structures]\t%s\n" % (t, p) for t, p in structs]
        menu += ["%s  [image functions]\t%s\n" % (t, p) for t, p in funcs]
    menu += ["%s  [Image Help Library]\t%s\n" % (t, r) for t, r in image_pages]
    if other:
        menu.append("Other Debug pages: error handling, structured exception handling, debugging, "
                    "DbgHelp (%d pages)  [not the PE format]\t@other.tsv\n" % len(other))
    other.sort(key=lambda x: (x[0].lower(), x[1].lower()))
    write(os.path.join(clone, "menu.tsv"), menu)
    write(os.path.join(clone, "other.tsv"), ["%s  [%s]\t%s\n" % (t, s, r) for s, t, r in other])
    sys.stderr.write("pe_index: %d PE rows, %d other Debug pages\n" % (len(menu), len(other)))
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.stderr.write(__doc__)
        sys.exit(2)
    ws = sys.argv[2] if len(sys.argv) == 3 else None
    if ws is None:
        # the :Docs layout: <data>/pe/master beside <data>/winsdk/master
        guess = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))), "winsdk", "master")
        ws = guess if os.path.isdir(os.path.join(guess, "sdk-api-src")) else None
    sys.exit(main(sys.argv[1], ws))
