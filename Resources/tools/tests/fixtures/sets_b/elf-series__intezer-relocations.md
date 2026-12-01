Let’s say we have a program that adds the value of two global variables together. In order for those variables to be successfully referenced in our program, their addresses within the process virtual address space have to be resolved. As an additional example, If our program is calling a function from an external dependency, the address of that function will also have to be computed prior to transferring control of execution to it. These two scenarios are examples of where relocations have to be applied.

During the compilation process of a program there is a specific stage were relocatable objects are generated. These relocatable objects contain all the information required to map symbolic references to its corresponding definitions. Populating symbolic references on symbolic definitions takes place during the linking phase of the compilation process.

![Defining Relocations](https://cdn.prod.website-files.com/6a246004d4c8e03752caba5a/6a2d2b993c44a0b4ee755fcd_6a2d0437be544df394d60057_2018-04-23-152639_924x127_scrot.png)

Figure1: compilation process

There are different types of relocatable files:

- Generic object files (*.o).
- Kernel object files (*.ko).
- Shared object files (*.so).

## 2. Relocation entries

Relocation information is held in relocatable entries, located in specific relocation sections within an ELF object. These entries are implemented in the form of structures. There are two different Relocation entry structures: Elfxx_Rel and Elfxx_Rela:

![Relocation entries](https://cdn.prod.website-files.com/6a246004d4c8e03752caba5a/6a2d2b993c44a0b4ee755fd0_6a2d043859cd193f6f7d16a0_2018-04-23-152616_451x271_scrot.png)

Figure 2: ELF32 relocation entries

As seen in the figure above, the only difference between both structures is that Elfxx_Rela contains one additional field dedicated as a relocation addend.  
It is important to note that these relocation entry types are mutually exclusive within the context of a given ELF object. This means that if one type of entry is used, the other one will not be used consequently.

The reason for using one type of entry over the other, is usually architecture dependant.  
For example, in x86 only Elf32_Rel is used, while on x86_64 only Elf64_Rela is used. However this is not always valid for every architecture, for instance, SPARC always uses some instance of Elfxx_Rela.

The different fields in these structures are the following:

- r_offset: This field holds the location where a particular relocation has to take place, however it may have different interpretations depending on ELF object type.
  - For ET_REL type binaries, this value denotes an offset within a section header. in which the relocations have to take place
  - For ET_EXEC type binaries, this value denotes a virtual address affected by a relocation
- r_info: This field denotes both the symbol index within a symbol table of the correspondent symbol that has to be relocated, as well as the relocation type for that specific symbol. Both of these pieces of information can be retrieved from this field using the following macros:
  - ELF32_R_SYM(info) ((info)>>8)
  - ELF32_R_TYPE(info) ((unsigned char)(info))
  - ELF64_R_SYM(info) ((info)>>32)
  - ELF64_R_TYPE(info) ((Elf64_Word)(info))
- r_addend: This field specifies a constant addend to be added to compute the value to be stored in a given relocation reference.

The following diagram illustrates the previous relationships of the relocation section.

![](https://cdn.prod.website-files.com/6a246004d4c8e03752caba5a/6a2d2b993c44a0b4ee755fd3_6a2d0439f789986bf282c1ac_2018-04-23-152545_877x731_scrot.png)

Figure 3 : Section relationships involved in relocation entries.

Generic relocation suffixes:

- *_NONE: Neglected entry.
- *_64: qword relocation value.
- *_32: dword relocation value.
- *_16: word relocation value.
- *_8: byte relocation value.
- *_PC: relative to program counter.
- *_GOT: relative to GOT.
- *_PLT: relative to PLT (Procedure Linkage Table).
- *_COPY: value copied directly from shared object at load-time.
- *_GLOB_DAT: global variable.
- *_JMP_SLOT: PLT entry.
- *_RELATIVE: relative to image base of program’s image.
- *_GOTOFF: absolute address within GOT.
- *_GOTPC: program counter relative GOT offset.

This being said, in the following tables x86 and x86_64 relocation types and their correspondent calculations are defined:

### x86 Relocation types

| Name           | Value | Field | Calculation                                 |
|----------------|-------|-------|---------------------------------------------|
| R_386_NONE     | 0     | None  | None                                        |
| R_386_32       | 2     | dword | S + A                                       |
| R_386_PC32     | 1     | dword | S + A - P                                   |
| R_386_GOT32    | 3     | dword | G + A                                       |
| R_386_PLT32    | 4     | dword | L + A - P                                   |
| R_386_COPY     | 5     | None  | Value is copied directly from shared object |
| R_386_GLOB_DAT | 6     | dword | S                                           |
| R_386_JMP_SLOT | 7     | dword | S                                           |
| R_386_RELATIVE | 8     | dword | B + A                                       |
| R_386_GOTOFF   | 9     | dword | S + A - GOT                                 |
| R_386_GOTPC    | 10    | dword | GOT + A - P                                 |
| R_386_32PLT    | 11    | dword | L + A                                       |
| R_386_16       | 20    | word  | S + A                                       |
| R_386_PC16     | 21    | word  | S + A - P                                   |
| R_386_8        | 22    | byte  | S + A                                       |
| R_386_PC8      | 23    | byte  | S + A - P                                   |
| R_386_SIZE32   | 38    | dword | z + A                                       |

### x86_64 Relocation types

| Name               | Value | Field | Calculation                                 |
|--------------------|-------|-------|---------------------------------------------|
| R_X86_64_NONE      | 0     | None  | None                                        |
| R_X86_64_64        | 1     | qword | S + A                                       |
| R_X86_64_PC32      | 2     | dword | S + A - P                                   |
| R_X86_64_GOT32     | 3     | dword | G + A                                       |
| R_X86_64_PLT32     | 4     | dword | L + A - P                                   |
| R_X86_64_COPY      | 5     | None  | Value is copied directly from shared object |
| R_X86_64_GLOB_DAT  | 6     | qword | S                                           |
| R_X86_64_JUMP_SLOT | 7     | qword | S                                           |
| R_X86_64_RELATIVE  | 8     | qword | B + A                                       |
| R_X86_64_GOTPCREL  | 9     | dword | G + GOT + A - P                             |
| R_X86_64_32        | 10    | dword | S + A                                       |
| R_X86_64_32S       | 11    | dword | S + A                                       |
| R_X86_64_16        | 12    | word  | S + A                                       |
| R_X86_64_PC16      | 13    | word  | S + A - P                                   |
| R_X86_64_8         | 14    | word8 | S + A                                       |
| R_X86_64_PC8       | 15    | word8 | S + A - P                                   |
| R_X86_64_PC64      | 24    | qword | S + A - P                                   |
| R_X86_64_GOTOFF64  | 25    | qword | S + A - GOT                                 |
| R_X86_64_GOTPC32   | 26    | dword | GOT + A - P                                 |
| R_X86_64_SIZE32    | 32    | dword | Z + A                                       |
| R_X86_64_SIZE64    | 33    | qword | Z + A                                       |
