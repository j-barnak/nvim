#!/usr/bin/env python3
"""symbols.tsv for a specification split into chapter files (the std/ PDF
documents: DWARF 5, the x86-64 psABI; the TIS ELF book): every constant the
spec defines (DW_TAG_*, DW_AT_*, DW_FORM_*, DW_OP_*, DW_CFA_*, R_X86_64_*,
SHT_*, STT_*, STB_*, PT_*, DT_*, ET_*, EM_*, ...) -> the line that defines it,
so :DocsSymbol and :DocsGrep land on the defining table row instead of the
first passing mention.

    spec_symbols.py DIR PRESET          (writes DIR/symbols.tsv)
    spec_symbols.py DIR PRESET --print  (to stdout)

Rows: name<TAB>kind<TAB>file<TAB>line, `file` relative to DIR (a chapter
file), `line` 1-based in that file (the viewer opens the file at it).
Kinds:
  spec:constant    a table row giving the name its value ("DW_TAG_subprogram
                   0x2e", "R_X86_64_PC32  2  word32  S + A - P", "PT_LOAD  1",
                   a markdown table row "| `ET_EXEC` | | `2` |"): the encoding
  spec:definition  the name opening a row of a descriptive table or a
                   definition list ("DW_TAG_subprogram   A subroutine or
                   function", "| `PT_LOAD` | The array element ..."), in the
                   normative chapters
A name with neither is listed at its first mention (spec:mention). Chapters
that only list names (contents, list of tables, the index, informative
annexes of examples) are read last, so a definition elsewhere wins.
"""
import os
import re
import sys

PRESETS = {
    # DWARF 5 (dwarfstd.org): every DW_<class>_<name>
    "dwarf": dict(names=r"\bDW_[A-Z]+_[A-Za-z0-9_]+", last=r"Contents|List of|Index|Examples|Compression|Front Matter"),
    # x86-64 psABI: relocations and the ELF extensions it defines
    "psabi": dict(names=r"\b(?:R_X86_64|SHT_X86_64|SHF_X86_64|PT_GNU|GNU_PROPERTY_X86|DT_X86_64|STT_GNU|SHN_X86_64)_[A-Z0-9_]+",
                  last=r"Front Matter|Index"),
    # TIS ELF 1.2
    "elf": dict(names=r"\b(?:SHT|SHF|SHN|STT|STB|STV|PT|DT|ET|EM|EI|EV|PF|R_386|ELFCLASS|ELFDATA|ELFOSABI)_?[A-Z0-9][A-Z0-9_]*",
                last=r"Contents|Index|Reserved Names"),
}

_VALUE = r"(?:0x[0-9A-Fa-f]+|[0-9]+|-?[0-9]+)"


def classify(line, name):
    """'constant', 'definition' or None for one line mentioning `name`."""
    s = re.sub(r"^\s*[0-9]{1,3}\s{2,}", "", line)       # a PDF line number
    plain = s.replace("`", "").replace("*", "")
    # a markdown table row: | NAME | ... | value | ...
    if plain.lstrip().startswith("|"):
        cells = [c.strip() for c in plain.strip().strip("|").split("|")]
        if cells and cells[0] == name:
            if any(re.fullmatch(_VALUE, c) for c in cells[1:4]):
                return "constant"
            return "definition"
        return None
    m = re.match(r"\s*" + re.escape(name) + r"(?:\s*[‡†*]+)?(?:\s*\([A-Za-z]*\))?\s{2,}(\S.*)$", plain)
    if not m:
        m2 = re.match(r"\s*" + re.escape(name) + r"\s*$", plain)
        return "definition" if m2 else None
    rest = m.group(1)
    if re.match(_VALUE + r"(?:\s|$)", rest) or re.match(r"[*†‡]?\s*" + _VALUE + r"\b", rest):
        return "constant"
    return "definition"


def scan(top, preset):
    p = PRESETS[preset]
    names_re = re.compile(p["names"])
    files = sorted(f for f in os.listdir(top)
                   if f.endswith((".txt", ".md")) and f != "symbols.tsv")
    late = [f for f in files if re.search(p["last"], f)]
    files = [f for f in files if f not in late] + late
    best = {}   # name -> {kind: (file, line)}
    order = []
    for f in files:
        with open(os.path.join(top, f), encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh, 1):
                for name in set(names_re.findall(line)):
                    name = name.rstrip("_")
                    if len(name) < 4 or "_" not in name:
                        continue
                    slot = best.get(name)
                    if slot is None:
                        slot = best[name] = {}
                        order.append(name)
                    kind = classify(line, name)
                    if kind and kind not in slot:
                        slot[kind] = (f, n)
                    slot.setdefault("mention", (f, n))
    rows = []
    for name in order:
        slot = best[name]
        got = False
        for kind in ("constant", "definition"):
            if kind in slot:
                rows.append((name, "spec:" + kind) + slot[kind])
                got = True
        if not got:
            rows.append((name, "spec:mention") + slot["mention"])
    return rows


def main(argv):
    if len(argv) < 2 or argv[1] not in PRESETS:
        sys.exit(__doc__)
    rows = scan(argv[0], argv[1])
    text = "".join("%s\t%s\t%s\t%d\n" % r for r in rows)
    if "--print" in argv:
        sys.stdout.write(text)
        return
    path = os.path.join(argv[0], "symbols.tsv")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    kinds = {}
    for r in rows:
        kinds[r[1]] = kinds.get(r[1], 0) + 1
    print("%s: %d symbols %s" % (argv[0], len(rows), kinds))


if __name__ == "__main__":
    main(sys.argv[1:])
