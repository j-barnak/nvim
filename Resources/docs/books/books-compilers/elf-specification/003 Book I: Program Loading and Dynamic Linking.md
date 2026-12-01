# Book I: Program Loading and Dynamic Linking

## Introduction

This chapter describes the object file information and system actions that create running programs. Executable and shared object files statically represent programs. To execute such programs, the system uses the files to create dynamic program representations, or process images. A process image has segments that hold its text, data, stack, and so on. This section describes the program header and complements Chapter 1, by describing object file structures that relate directly to program execution. The primary data structure, a program header table, locates segment images within the file and contains other information necessary to create the memory image for the program.

Given an object file, the system must load it into memory for the program to run. After the system loads the program, it must complete the process image by resolving symbolic references among the object files that compose the process.

## Program Header

An executable or shared object file's program header table is an array of structures, each describing a segment or other information the system needs to prepare the program for execution. An object file *segment* contains one or more *sections*. Program headers are meaningful only for executable and shared object files. A file specifies its own program header size with the ELF header's `e_phentsize` and `e_phnum` members [see "ELF Header'' in Chapter 1].

*Figure 2-1.* Program Header

```c
typedef struct {
          Elf32_Word    p_type;
          Elf32_Off     p_offset;
          Elf32_Addr    p_vaddr;
          Elf32_Addr    p_paddr;
          Elf32_Word    p_filesz;
          Elf32_Word    p_memsz;
          Elf32_Word    p_flags;
          Elf32_Word    p_align;
} Elf32_Phdr;
```

|  |  |
|---|---|
| `p_type` | This member tells what kind of segment this array element describes or how to interpret the array element's information. Type values and their meanings appear below. |
| `p_offset` | This member gives the offset from the beginning of the file at which the first byte of the segment resides. |
| `p_vaddr` | This member gives the virtual address at which the first byte of the segment resides in memory. |
| `p_paddr` | On systems for which physical addressing is relevant, this member is reserved for the segment's physical address. This member requires operating system specific information, which is described in the appendix at the end of Book III. |
| `p_filesz` | This member gives the number of bytes in the file image of the segment; it may be zero. |
| `p_memsz` | This member gives the number of bytes in the memory image of the segment; it may be zero. |
| `p_flags` | This member gives flags relevant to the segment. Defined flag values appear below. |
| `p_align` | Loadable process segments must have congruent values for `p_vaddr` and `p_offset`, modulo the page size.This member gives the value to which the segments are aligned in memory and in the file. Values 0 and 1 mean that no alignment is required. Otherwise, `p_align` should be a positive, integral power of 2, and `p_addr` should equal `p_offset`, modulo `p_align`. |

Some entries describe process segments; others give supplementary information and do not contribute to the process image.

*Figure 2-2.* Segment Types, `p_type`

```
      Name             Value
PT_NULL                         0
PT_LOAD                         1
PT_DYNAMIC                      2
PT_INTERP                       3
PT_NOTE                         4
PT_SHLIB                        5
PT_PHDR                         6
PT_LOPROC              0x70000000
PT_HIPROC              0x7fffffff
```

|  |  |
|---|---|
| `PT_NULL` | The array element is unused; other members' values are undefined. This type lets the program header table have ignored entries. |
| `PT_LOAD` | The array element specifies a loadable segment, described by `p_filesz` and `p_memsz`. The bytes from the file are mapped to the beginning of the memory segment. If the segment's memory size (`p_memsz`) is larger than the file size (`p_filesz`), the "extra'' bytes are defined to hold the value 0 and to follow the segment's initialized area. The file size may not be larger than the memory size. Loadable segment entries in the program header table appear in ascending order, sorted on the `p_vaddr` member. |
| `PT_DYNAMIC` | The array element specifies dynamic linking information. See Book III. |
| `PT_INTERP` | The array element specifies the location and size of a null-terminated path name to invoke as an interpreter. See Book III. |
| `PT_NOTE` | The array element specifies the location and size of auxiliary information. |
| `PT_SHLIB` | This segment type is reserved but has unspecified semantics. See Book III. |
| `PT_PHDR` | The array element, if present, specifies the location and size of the program header table itself, both in the file and in the memory image of the program. This segment type may not occur more than once in a file. Moreover, it may occur only if the program header table is part of the memory image of the program. If it is present, it must precede any loadable segment entry. See "Program Interpreter" in the appendix at the end of Book III for further information. |
| `PT_LOPROC` | Values in this inclusive range are reserved for processor-specific semantics. |

through `PT_HIPROC`

*NOTE. Unless specifically required elsewhere, all program header segment types are optional.That is, a file's program header table may contain only those elements relevant to its contents.*

### Note Section

Sometimes a vendor or system builder needs to mark an object file with special information that other programs will check for conformance, compatibility, etc. Sections of type `SHT_NOTE` and program header elements of type `PT_NOTE` can be used for this purpose. The note information in sections and program header elements holds any number of entries, each of which is an array of 4-byte words in the format of the target processor. Labels appear below to help explain note information organization, but they are not part of the specification.

*Figure 2-3.* Note Information

```
namesz
descsz
 type
 name
 . . .
 desc
 . . .
```

```text
namesz and name     The first namesz bytes in name contain a null-terminated character
                    representation of the entry's owner or originator. There is no formal
                    mechanism for avoiding name conflicts. By convention, vendors use their
                    own name, such as "XYZ Computer Company,'' as the identifier.  If no name
                    is present, namesz contains 0. Padding is present, if necessary, to ensure
                    4-byte alignment for the descriptor. Such padding is not included in
```

```
namesz.
```

|  |  |
|---|---|
| `descsz` and `desc` | The first `descsz` bytes in `desc` hold the note descriptor. ELF places no constraints on a descriptor's contents. If no descriptor is present, `descsz` contains 0. Padding is present, if necessary, to ensure 4-byte alignment for the next note entry. Such padding is not included in `descsz`. |
| `type` | This word gives the interpretation of the descriptor. Each originator controls its own types; multiple interpretations of a single type value may exist. Thus, a program must recognize both the name and the type to "understand" a descriptor. Types currently must be non-negative. ELF does not define what descriptors mean. |

To illustrate, the following note segment holds two entries.

*Figure 2-4.* Example Note Segment

|  | +0 | +1 |  | +2 | +3 |
|---|---|---|---|---|---|
| namesz |  |  | 7 |  |  |
| descsz |  |  | 0 |  | No descriptor |
| type |  |  | 1 |  |  |
| name | X | Y |  | Z |  |
|  | C | o |  | \0 | pad |
| namesz |  |  | 7 |  |  |
| descsz |  |  | 8 |  |  |
| type |  |  | 3 |  |  |
| name | X | Y |  | Z |  |
|  | C | o |  | \0 | pad |
| desc |  | word |  | 0 |  |
|  |  | word |  | 1 |  |

*NOTE. The system reserves note information with no name* (`namesz==0`)* and with a zero-length name *(`name[0]=='\0'`*) but currently defines no types. All other names must have at least one non-null character.*

*NOTE. Note information is optional. The presence of note information does not affect a program's TIS conformance, provided the information does not affect the program's execution behavior. Otherwise, the program does not conform to the TIS ELF specification and has undefined behavior.*

## Program Loading

Program loading is the process by which the operating system creates or augments a process image. The manner in which this process is accomplished and how the page management functions for the process are handled are dictated by the operating system and processor. See the appendix at the end of Book III for more details.

## Dynamic Linking

The dynamic linking process resolves references either at process initialization time and/or at execution time. Some basic mechanisms need to be set up for a particular linkage model to work, and there are ELF sections and header elements reserved for this purpose. The actual definition of the linkage model is determined by the operating system and implementation. Therefore, the contents of these sections are both operating system and processor specific. (See the appendix at the end of Book III.)
