# Book III: Object Files

Book III:

Operating System Specific (UNIX System V Release 4)

## Introduction

This book describes aspects of the ELF format that are specific to application programs designed to run on UNIX System V Release 4 or other operating systems that comply with the System V Interface Definition.

*NOTE. For information on references such as BA_OS, refer to the System V Interface Definition, 3rd Edition.*

## Sections

The following sections are UNIX System V Release 4 specific:

|  |  |
|---|---|
| `SHT_SYMTAB` and | These sections hold a symbol table. Currently, an object file may have only |
| `SHT_DYNSYM` | one section of each type, but this restriction may be relaxed in the future. Typically, `SHT_SYMTAB` provides symbols for link editing, though it may also be used for dynamic linking. As a complete symbol table, it may contain many symbols unnecessary for dynamic linking. Consequently, an object file may also contain a `SHT_DYNSYM` section, which holds a minimal set of dynamic linking symbols, to save space. See "Symbol Table" descriptions in Book I for details. |
| `SHT_STRTAB` | An object file may have multiple string table sections. See "String Table'' in Book I for details. |
| `SHT_HASH` | All objects participating in dynamic linking must contain a symbol hash table. Currently, an object file may have only one hash table, but this restriction may be relaxed in the future. See "Hash Table" in Chapter 2 for details. |
| `SHT_DYNAMIC` | Currently, an object file may have only one dynamic section, but this restriction may be relaxed in the future. See "Dynamic Section" in Chapter 2 for details. |

Two members in the section header, `sh_link` and `sh_info`, hold special information, depending on section type. A symbol table section's `sh_info` section header member holds the symbol table index for the first non-local symbol.

.

*Figure 1-1.* `sh_link` and `sh_info` Interpretation

```
sh_type               sh_link               sh_info
```

|  |  |  |
|---|---|---|
| `SHT_SYMTAB` | The section header index | One greater than the |
| `SHT_DYNSYM` | of the associated string | symbol table index of the |
|  | table. | last local symbol (binding `STB_LOCAL`). |

### Special Sections

The following sections hold program and control information used in UNIX System V Release 4. The sections in the list below are used by the system and have the indicated types and attributes. Most of these sections are required for the linking process. The information for dynamic linking is provided in the `.dynsym`, `.dynstr`, `.interp`, `.hash`, `.dynamic`, `.rel`, `.rela`, `.go`t and`.plt` sections. The actual contents of some of these sections (`.plt` and `.got`, for example) are processor specific, but they all support the same linkage model.

The `.init` and `.fini` sections contribute to the process initialization and termination code.

*Figure 1-2.* Special Sections

```
    Name             Type                   Attributes
.dynstr        SHT_STRTAB         SHF_ALLOC
.dynsym        SHT_DYNSYM         SHF_ALLOC
.fini          SHT_PROGBITS       SHF_ALLOC + SHF_EXECINSTR
.init          SHT_PROGBITS       SHF_ALLOC + SHF_EXECINSTR
```

|  |  |  |
|---|---|---|
| `.interp` | `SHT_PROGBITS` | see below |
| `.relname` | `SHT_REL` | see below |
| `.relaname` | `SHT_RELA` | see below |

|  |  |
|---|---|
| `.dynstr` | This section holds strings needed for dynamic linking, most commonly the strings that represent the names associated with symbol table entries. See Chapter 2 for more information. |
| `.dynsym` | This section holds the dynamic linking symbol table, as "Symbol Table'' describes. See Chapter 2 for more information. |
| `.fini` | This section holds executable instructions that contribute to the process termination code. When a program exits normally, the system executes the code in this section. |
| `.init` | This section holds executable instructions that contribute to the process initialization code. When a program starts to run, the system executes the code in this section before calling the main program entry point (called `main` for C programs). |
| `.interp` | This section holds the path name of a program interpreter. If the file has a loadable segment that includes the section, the section's attributes will include the `SHF_ALLOC` bit; otherwise, that bit will be off. See Chapter 2 for more information. |
| `.relname` and | These sections hold relocation information, as "Relocation'' below |
| `.relaname` | describes. If the file has a loadable segment that includes relocation, the sections' attributes will include the `SHF_ALLOC` bit; otherwise, that bit will be off. Conventionally, `name` is supplied by the section to which the relocations apply. Thus a relocation section for `.text` normally would have the name `.rel.text` or `.rela.text`. |

## Symbol Table

```text
st_name      If the value is non-zero, it represents a string table index that gives the symbol name.
             Otherwise, the symbol table entry has no name.
```

*NOTE. External C symbols have the same names in C and object files' symbol tables.*

Function symbols (those with type `STT_FUNC`) in shared object files have special significance. When another object file references a function from a shared object, the link editor automatically creates a procedure linkage table entry for the referenced symbol. Shared object symbols with types other than `STT_FUNC` will not be referenced automatically through the procedure linkage table. See "Symbol Table" descriptions in Book I and "Function Addresses'' in the appendix at the end of this book for details.

Global and weak symbols differ in two major ways.

- When the link editor combines several relocatable object files, it does not allow multiple definitions of `STB_GLOBAL` symbols with the same name. On the other hand, if a defined global symbol exists, the appearance of a weak symbol with the same name will not cause an error. The link editor honors the global definition and ignores the weak ones. Similarly, if a common symbol exists (that is, a symbol whose `st_shndx` field holds `SHN_COMMON`), the appearance of a weak symbol with the same name will not cause an error. The link editor honors the common definition and ignores the weak ones.
- When the link editor searches archive libraries, it extracts archive members that contain definitions of undefined global symbols. The member's definition may be either a global or a weak symbol. The link editor does *not* extract archive members to resolve undefined weak symbols. Unresolved weak symbols have a zero value.
