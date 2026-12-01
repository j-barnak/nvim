# Book I: Reserved Names

## Introduction

This appendix lists the operating system and processor specific reserved names, as well as historical names and pre-existing naming conventions.

RESERVED NAMES A-1

## Special Sections Names

Various sections hold program and control information. Sections in the list below are specified in Book I and Book III.

*Figure A-1. Special Sections*

Name

```
.bss
.comment
.data
.data1
.debug
.dynamic
.dynstr
.dynsym
.fini
.got
.hash
.init
.interp
.line
.note
.plt
.relname
.relaname
.rodata
.rodata1
.shstrtab
.strtab
.symtab
.text
```

A-2 Book I: ELF (Executable and Linking Format)

## Dynamic Section Names

```
_DYNAMIC
```

*Figure A-2. Dynamic Array Tags, `d_tag`*

Name

```
DT_NULL
DT_NEEDED
DT_PLTRELSZ
DT_PLTGOT
DT_HASH
DT_STRTAB
DT_SYMTAB
DT_RELA
DT_RELASZ
DT_RELAENT
DT_STRSZ
DT_SYMENT
DT_INIT
DT_FINI
DT_SONAME
DT_RPATH
DT_SYMBOLIC
DT_REL
DT_RELSZ
DT_RELENT
DT_PLTREL
DT_DEBUG
DT_TEXTREL
DT_JMPREL
DT_BIND_NOW
DT_LOPROC
DT_HIPROC
```

RESERVED NAMES A-3

## Pre-existing Extensions

There are naming conventions for ELF constants that have processor ranges specified. Names such as `DT_`, `PT_`, for processor specific extensions, incorporate the name of the processor: `DT_M32_SPECIAL`, for example. However, pre-existing processor extensions not using this convention will be supported.

Pre-existing Extensions

```
DT_JMP_REL
```

Section names reserved for a processor architecture are formed by placing an abbreviation of the architecture name ahead of the section name. The name should be taken from the architecture names used for `e_machine`. For instance `.FOO.psect` is the `psect` section defined by the FOO architecture. Existing extensions are called by their historical names. Pre-existing Extensions

```
                       .sdata     .tdesc
                       .sbss      .lit4
.                      .lit8      .reginfo
                       .gptab     .liblist
                       .conflict
```

A-4 Book I: ELF (Executable and Linking Format)
