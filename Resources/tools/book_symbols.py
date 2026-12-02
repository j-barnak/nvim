#!/usr/bin/env python3
"""The default symbol index of a book: every web book (a frozen set with no
other symbol source, or whose inventory documents no API: docsbuild
symbol_source / compute_symbols, "module:book_symbols") and every chapter
book (docsbuild update_book and `booksymbols`: <book>/symbols.tsv, rows
naming the chapter files relative to the book).

    rows(index, text, anc) -> [(name, kind, url, line)]     a web book
    tree_rows(top) -> [(name, kind, relpath, line)]          a chapter book

What a reader looks up in a book is what it defines or discusses:

  heading   every section heading, as the page writes it ("Translating
            instructions", "Creating a new machine: `hw/cpiom/board.c`"),
            at its line;
  code      the identifiers of the code listings and of the inline code:
            functions (tb_gen_code, cpu_exec, qemu_set_irq, kmalloc), types
            (MemoryRegion, TranslationBlock, task_struct, HashMap) and
            macros (TYPE_DEVICE, GFP_KERNEL), each once per page, at the
            first line that holds it.

An identifier counts when it looks like a name of a code base: it has an
underscore, or inner capitals (CamelCase), or is an ALL_CAPS macro, and is
not a C keyword or a standard-library word.
"""
import os
import re

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
IDENT = re.compile(r"(?<![\w.$])([A-Za-z_][A-Za-z0-9_]{2,})(?![\w$])")
SPAN = re.compile(r"`([^`]+)`")
SKIP = {
    "int", "void", "char", "long", "short", "unsigned", "signed", "static", "const", "struct",
    "union", "enum", "typedef", "return", "sizeof", "while", "for", "switch", "case", "break",
    "continue", "default", "goto", "else", "extern", "inline", "volatile", "register", "bool",
    "true", "false", "NULL", "uint8_t", "uint16_t", "uint32_t", "uint64_t", "int8_t", "int16_t",
    "int32_t", "int64_t", "size_t", "ssize_t", "uintptr_t", "intptr_t", "printf", "fprintf",
    "malloc", "free", "memcpy", "memset", "strlen", "assert", "EOF", "TODO", "FIXME", "QEMU",
    "API", "CPU", "TCG", "IRQ", "PCI", "MMIO", "RAM", "ROM", "BIOS",
}


def _plain(heading):
    """The heading as the page writes it, inline code kept, but readable in
    a picker: images dropped, a link reduced to its text, bold markers and
    no-break spaces out ("## [![](#x)How printf() Works](#x)" -> "How
    printf() Works")."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", heading)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"\2", t)
    t = t.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", t).strip()


_DEST = re.compile(r"\]\([^)\s]*(?:\s+\"[^\"]*\")?\)|<[a-z][\w+.-]*:[^>\s]*>|\b(?:https?|ftp|file)://\S+")


def _no_dest(line):
    """The line without link destinations and URLs ("[`reload`](fuzzer_
    configuration.md#reload)" -> "[`reload`]"): a path or URL is where a
    link goes, not a name the page shows or defines."""
    return _DEST.sub("]", line) if ("](" in line or "://" in line or "<" in line) else line


def _wanted(name):
    if name in SKIP or name.lower() in SKIP:
        return False
    return "_" in name.strip("_") or re.search(r"[a-z][A-Z]", name) is not None or \
        re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", name) is not None


def rows(index, text, anc=None):
    out = []
    done = set()
    for _title, url in index:
        # a page listed once per section (url#frag) is read once, as the
        # page (a section kept as a page of its own keeps its URL)
        base = url.split("#", 1)[0]
        md = text(base) if base != url else None
        if md:
            url = base
        else:
            md = text(url) or ""
        if url in done:
            continue
        done.add(url)
        seen = set()
        fence = None
        for no, line in enumerate(md.split("\n"), 1):
            m = FENCE.match(line)
            if fence:
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                    fence = None
                    continue
                for name in IDENT.findall(_no_dest(line)):
                    if _wanted(name) and name not in seen:
                        seen.add(name)
                        out.append((name, "code", url, no))
                continue
            if m:
                fence = m.group(1)
                continue
            h = HEADING.match(line)
            if h:
                t = _plain(h.group(2))
                if t and ("heading", t) not in seen:
                    seen.add(("heading", t))
                    out.append((t, "heading", url, no))
            for span in SPAN.findall(_no_dest(line)):
                for name in IDENT.findall(span):
                    if _wanted(name) and name not in seen:
                        seen.add(name)
                        out.append((name, "code", url, no))
    return out


def tree_rows(top):
    """Rows of a chapter book: its markdown chapters, in file order."""
    files = []
    for d, _dirs, fs in os.walk(top):
        for f in fs:
            if f.endswith(".md") and f != "SUMMARY.md":
                files.append(os.path.relpath(os.path.join(d, f), top))
    files.sort()

    def text(rel):
        try:
            with open(os.path.join(top, rel), encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""
    return rows([("", rel) for rel in files], text)
