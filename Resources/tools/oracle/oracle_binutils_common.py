"""Shared source tree and texinfo evidence for the GNU binutils oracles
(oracle_ld, oracle_as, oracle_binutils): binutils-2_47, the release the
"latest" sourceware manuals :Docs froze document."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

TAG = "binutils-2_47"
URL = "https://sourceware.org/git/binutils-gdb.git"
PATTERNS = ["/ld/*.c", "/ld/*.y", "/ld/*.l", "/ld/*.texi", "/ld/emultempl/", "/gas/*.c", "/gas/config/tc-i386.c",
            "/gas/config/obj-elf.c", "/gas/doc/", "/binutils/*.c", "/binutils/doc/", "/include/elf/",
            "/include/dwarf2.def", "/include/dwarf2.h"]


def tree():
    return U.src_tree("binutils", URL, TAG, PATTERNS)


def texi_clean(txt):
    """Texinfo without what the manual never shows: @ignore blocks, @c / @comment lines."""
    txt = re.sub(r"^@ignore\b.*?^@end ignore\b", "", txt, flags=re.S | re.M)
    return re.sub(r"^@(?:c|comment)\b.*$", "", txt, flags=re.M)


def texi_items(paths):
    """(items, words): the tokens of every @item/@itemx/@kindex/@cindex/@findex/
    @opindex line, and every word of the texinfo files."""
    items, words = set(), set()
    for p in paths:
        txt = texi_clean(open(p, errors="replace").read())
        txt = re.sub(r"@(?:var|code|samp|option|command|file|emph|strong)\{([^{}]*)\}", r"\1", txt)
        for m in re.finditer(r"^@(?:item|itemx|kindex|cindex|findex|opindex|vindex|table|deffn\w*|section|subsection|subsubsection|node|heading|subheading)\s+(.*)$", txt, re.M):
            for w in re.findall(r"(?:-?-?|\.)[A-Za-z_0-9][\w+=.,-]*", m.group(1)):
                items.add(w.rstrip(".,"))
                items.add(w.rstrip(".,").split("=")[0])
        words |= set(re.findall(r"(?:-?-?|\.)[A-Za-z_0-9][\w-]*", txt))
    return items, words


def long_options(text, table):
    """Option names of a `struct option NAME[] = { {"name", ...}, ... }` table."""
    m = re.search(r"\b%s\s*\[\]\s*=\s*\{(.*?)\n\s*\};" % re.escape(table), text, re.S)
    if not m:
        return []
    return re.findall(r'\{\s*"([\w-]+)"\s*,', m.group(1))
