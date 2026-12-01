"""ELF oracle: the generic (gABI) constants of glibc-2.42's elf/elf.h - ET_,
EI_, ELFCLASS, ELFDATA, ELFOSABI_, SHT_, SHF_, SHN_, STB_, STT_, STV_, PT_,
PF_, DT_, GRP_, VER_ - checked against the ELF (TIS) specification
(`:DocsGrep elf-tis`).

documented  = a generic constant the TIS ELF 1.2 specification itself
              defines (it is the edition :Docs has; elf.h's own comment says
              which constants are generic): need=def
source-only = OS- / processor- / vendor-specific (GNU, SUNW, HP, MIPS, ...),
              the LOOS..HIPROC range markers, and generic constants added by
              later gABI editions (SHT_INIT_ARRAY, DT_RUNPATH, STT_TLS ...)
              which the TIS edition predates - they are reported with
              note=later-gABI
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_glibc as G  # noqa: E402

PROJECT = "elf"
SCOPE = "elf-tis"
PREFIXES = ("ET_", "EI_", "ELFCLASS", "ELFDATA", "ELFOSABI_", "SHT_", "SHF_", "SHN_", "STB_", "STT_", "STV_",
            "PT_", "PF_", "DT_", "GRP_", "VER_DEF_", "VER_NDX_", "VER_FLG_", "EV_", "ELFMAG", "EM_")
VENDOR = re.compile(r"_(GNU|SUNW|SUN|HP|MIPS|ARM|IA_64|PARISC|ALPHA|PPC|PPC64|SPARC|X86_64|AARCH64|RISCV|"
                    r"LOOS|HIOS|LOPROC|HIPROC|LOUSER|HIUSER|LOSUNW|HISUNW|VALRNG|ADDRRNG|NUM|CHECKSUM|PLTPADSZ|"
                    r"MOVEENT|MOVESZ|FEATURE|POSFLAG|SYMINSZ|SYMINENT|GNU_|VERSYM|VERDEF|VERNEED|FLAGS_1|"
                    r"AUXILIARY|FILTER|ENCODING|MIPS_|IA64|S390|LOAD|TLS|ORDERED|EXCLUDE|COMPRESSED|RETAIN|GNU)", re.I)
TIS_GENERIC = set("""ET_NONE ET_REL ET_EXEC ET_DYN ET_CORE ET_LOPROC ET_HIPROC EI_MAG0 EI_MAG1 EI_MAG2 EI_MAG3
EI_CLASS EI_DATA EI_VERSION EI_PAD EI_NIDENT ELFCLASSNONE ELFCLASS32 ELFCLASS64 ELFDATANONE ELFDATA2LSB ELFDATA2MSB
EV_NONE EV_CURRENT SHN_UNDEF SHN_LORESERVE SHN_LOPROC SHN_HIPROC SHN_ABS SHN_COMMON SHN_HIRESERVE SHT_NULL
SHT_PROGBITS SHT_SYMTAB SHT_STRTAB SHT_RELA SHT_HASH SHT_DYNAMIC SHT_NOTE SHT_NOBITS SHT_REL SHT_SHLIB SHT_DYNSYM
SHT_LOPROC SHT_HIPROC SHT_LOUSER SHT_HIUSER SHF_WRITE SHF_ALLOC SHF_EXECINSTR SHF_MASKPROC STB_LOCAL STB_GLOBAL
STB_WEAK STB_LOPROC STB_HIPROC STT_NOTYPE STT_OBJECT STT_FUNC STT_SECTION STT_FILE STT_LOPROC STT_HIPROC PT_NULL
PT_LOAD PT_DYNAMIC PT_INTERP PT_NOTE PT_SHLIB PT_PHDR PT_LOPROC PT_HIPROC PF_X PF_W PF_R PF_MASKPROC DT_NULL
DT_NEEDED DT_PLTRELSZ DT_PLTGOT DT_HASH DT_STRTAB DT_SYMTAB DT_RELA DT_RELASZ DT_RELAENT DT_STRSZ DT_SYMENT
DT_INIT DT_FINI DT_SONAME DT_RPATH DT_SYMBOLIC DT_REL DT_RELSZ DT_RELENT DT_PLTREL DT_DEBUG DT_TEXTREL DT_JMPREL
DT_LOPROC DT_HIPROC EM_NONE EM_M32 EM_SPARC EM_386 EM_68K EM_88K EM_860 EM_MIPS ELFMAG0 ELFMAG1 ELFMAG2
ELFMAG3""".split())


def version():
    return "TIS 1.2 (elf.h from glibc-2.42)"


def tree():
    return G.tree()


def extract(tree):
    txt = open(os.path.join(tree, "elf", "elf.h"), errors="replace").read()
    rows, seen = [], set()
    for m in re.finditer(r"^#define\s+([A-Z][A-Z0-9_]+)\s", txt, re.M):
        nm = m.group(1)
        if nm in seen or not nm.startswith(PREFIXES):
            continue
        seen.add(nm)
        rows.append({"name": nm, "kind": nm.split("_")[0] if "_" in nm else nm[:5],
                     "where": "elf/elf.h:%d" % (txt[:m.start()].count("\n") + 1)})
    return rows


def classify(rows, docs):
    for r in rows:
        nm = r["name"]
        if nm in TIS_GENERIC:
            r.update({"cls": "documented", "need": "def", "evidence": "generic constant of the TIS ELF 1.2 spec"})
        else:
            r["cls"] = "source-only"
            if not VENDOR.search(nm) and not nm.startswith("EM_"):
                r["note"] = "later-gABI"
    return rows


def expected_page(row):
    return r"elf-specification"
