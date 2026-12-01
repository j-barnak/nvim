# Book II: Object Files (Intel Architecture)

Book II: Processor Specific (Intel Architecture)

## Introduction

This section describes the Intel Architecture specific information necessary to comply with the ELF object file format. This information is independent of operating system type. Further information on Intel platforms that is both Intel Architecture and operating system dependent, is described in Book III.

## ELF Header

### Machine Information

For file identification in `e_ident`, the Intel architecture requires the following values.

*Figure 1-1.* Intel Identification, `e_ident`

```
Position              Value
e_ident[EI_CLASS]     ELFCLASS32
e_ident[EI_DATA]      ELFDATA2LSB
```

Processor identification resides in the ELF header's `e_machine` member and must have the value `EM_386`.

The ELF header's `e_flags` member holds bit flags associated with the file. The Intel architecture defines no flags; so this member contains zero.

## Relocation

### Relocation Types

Relocation entries describe how to alter the following instruction and data fields (bit numbers appear in the lower box corners).

*Figure 1-2.* Relocatable Fields

word32 31 0

```text
word32       This specifies a 32-bit field occupying 4 bytes with arbitrary byte alignment. These
             values use the same byte order as other word values in the Intel architecture.
```

```text
                              3              2              1               0

0x01020304              01             02             03              04
                   31                                                       0
```

Calculations below assume the actions are transforming a relocatable file into either an executable or a shared object file. Conceptually, the link editor merges one or more relocatable files to form the output. It first decides how to combine and locate the input files, then updates the symbol values, and finally performs the relocation. Relocations applied to executable or shared object files are similar and accomplish the same result. Descriptions below use the following notation.

|  |  |
|---|---|
| `A` | This means the addend used to compute the value of the relocatable field. |
| `P` | This means the place (section offset or address) of the storage unit being relocated (computed using `r_offset`. |
| `S` | This means the value of the symbol whose index resides in the relocation entry. |

A relocation entry's `r_offset` value designates the offset or virtual address of the first byte of the affected storage unit. The relocation type specifies which bits to change and how to calculate their values. The Intel architecture uses only `Elf32_Rel` relocation entries, the field to be relocated holds the addend. In all cases, the addend and the computed result use the same byte order.

*Figure 1-3.* Relocation Types

| Name Value |  | Field | Calculation |
|---|---|---|---|
| `R_386_NONE` | `0` | none | none |
| `R_386_32` | `1` | word32 | `S+A` |
| `R_386_PC32` | `2` | word32 | `S+A-P` |

*NOTE. Relocation types 3 through 10 are reserved. (See Book III, Appendix A.)*
