# Book III: Program Loading and Dynamic Linking

## Introduction

This section describes the operating system specific information, including the object file information and system actions used to create running programs on systems running the UNIX System V Release 4 operating system.

## Program Header

The following program header information is specific to UNIX System V Release 4.

|  |  |
|---|---|
| `p_paddr` | On systems for which physical addressing is relevant, this member is reserved for the segment's physical address. Because System V ignores physical addressing for application programs, this member has unspecified contents for executable files and shared objects. |
| `p_align` | Loadable process segments must have congruent values for `p_vaddr` and `p_offset`, modulo the page size. |

Some entries describe process segments; others give supplementary information and do not contribute to the process image. Segment entries may appear in any order, except as explicitly noted below. Defined type values follow; other values are reserved for future use.

*Figure 2-1. Segment Types, `p_type`*

```
          Name                Value
PT_NULL                              0
PT_LOAD                              1
PT_DYNAMIC                           2
PT_INTERP                            3
PT_NOTE                              4
PT_SHLIB                             5
PT_PHDR                              6
PT_LOPROC                   0x70000000
PT_HIPROC                   0x7fffffff
```

```
PT_LOAD    Thearrayelementspecifiesaloadablesegment,describedbyp_filesz and
           p_memsz.
```

`PT_DYNAMIC` The array element specifies dynamic linking information. See "Dynamic Section'' below for more information.

|  |  |
|---|---|
| `PT_INTERP` | The array element specifies the location and size of a null-terminated path name to invoke as an interpreter. This segment type is meaningful only for executable files (though it may occur for shared objects); it may not occur more than once in a file. If it is present, it must precede any loadable segment entry. See "Program Interpreter'' below for further information. |
| `PT_SHLIB` | This segment type is reserved but has unspecified semantics. Programs that contain an array element of this type do not conform to the ELF specification for UNIX System V. |
| `PT_PHDR` | The array element, if present, specifies the location and size of the program header table itself, both in the file and in the memory image of the program. |

### Base Address

The virtual addresses in the program headers might not represent the actual virtual addresses of the program's memory image. Executable files typically contain absolute code. To let the process execute correctly, the segments must reside at the virtual addresses used to build the executable file. On the other hand, shared object segments typically contain position-independent code. This lets a segment's virtual address change from one process to another, without invalidating execution behavior. Though the system chooses virtual addresses for individual processes, it maintains the segments’ relative positions. Because position-independent code uses relative addressing between segments, the difference between virtual addresses in memory must match the difference between virtual addresses in the file. The difference between the virtual address of any segment in memory and the corresponding virtual address in the file is thus a single constant value for any one executable or shared object in a given process. This difference is the base address. One use of the base address is to relocate the memory image of the program during dynamic linking.

An executable or shared object file's base address is calculated during execution from three values: the virtual memory load address, the maximum page size, and the lowest virtual address of a program's loadable segment. To compute the base address, one determines the memory address associated with the lowest `p_vaddr` value for a `PT_LOAD` segment. This address is truncated to the nearest multiple of the maximum page size. The corresponding `p_vaddr` value itself is also truncated to the nearest multiple of the maximum page size. The base address is the difference between the truncated memory address and the truncated `p_vaddr` value.

Segment Permissions

A program to be loaded by the system must have at least one loadable segment (although this is not required by the file format). When the system creates loadable segments' memory images, it gives access permissions as specified in the `p_flags` member.

*Figure 2-2. Segment Flag Bits, `p_flags`*

| Name Value |  | Meaning |
|---|---|---|
| `PF_X` | `0x1` | Execute |
| `PF_W` | `0x2` | Write |
| `PF_R` | `0x4` | Read |
| `PF_MASKPROC 0xf0000000` |  | Unspecified |

All bits included in the `PF_MASKPROC` mask are reserved for processor-specific semantics. If meanings are specified, the processor supplement explains them.

If a permission bit is 0, that type of access is denied. Actual memory permissions depend on the memory management unit, which may vary from one system to another. Although all flag combinations are valid, the system may grant more access than requested. In no case, however, will a segment have write permission unless it is specified explicitly. The following table shows both the exact flag interpretation and the allowable flag interpretation. TIS-conforming systems may provide either.

*Figure 2-3. Segment Permissions*

| Flag Value |  | Exact | Allowable |
|---|---|---|---|
| none | `0` | All access denied | All access denied |
| `PF_X` | `1` | Execute only | Read, execute |
| `PF_W` | `2` | Write only | Read, write, execute |
| `PF_W + PF_X` | `3` | Write, execute | Read, write, execute |
| `PF_R` | `4` | Read only | Read, execute |
| `PF_R + PF_X` | `5` | Read, execute | Read, execute |
| `PF_R + PF_W` | `6` | Read, write | Read, write, execute |
| `PF_R + PF_W + PF_X` | `7` | Read, write, execute | Read, write, execute |

For example, typical text segments have read and execute —but not write —permissions. Data segments normally have read, write, and execute permissions.

### Segment Contents

An object file segment comprises one or more sections, though this fact is transparent to the program header. Whether the file segment holds one or many sections also is immaterial to program loading. Nonetheless, various data must be present for program execution, dynamic linking, and so on. The diagrams below illustrate segment contents in general terms. The order and membership of sections within a segment may vary; moreover, processor-specific constraints may alter the examples below.

Text segments contain read-only instructions and data, typically including the following sections. Other sections may also reside in loadable segments; these examples are not meant to give complete and exclusive segment contents.

*Figure 2-4. Text Segment*

```
  .text
.rodata
  .hash
.dynsym
.dynstr
  .plt
.rel.got
```

Data segments contain writable data and instructions, typically including the following sections.

*Figure 2-5. Data Segment*

```
  .data
.dynamic
  .got
  .bss
```

A `PT_DYNAMIC` program header element points at the `.dynamic` section, explained in "Dynamic Section" below. The `.got` and `.plt` sections also hold information related to position-independent code and dynamic linking. Although the `.plt` appears in a text segment above, it may reside in a text or a data segment, depending on the processor.

As "Sections" describes, the `.bss` section has the type `SHT_NOBITS`. Although it occupies no space in the file, it contributes to the segment's memory image. Normally, these uninitialized data reside at the end of the segment, thereby making `p_memsz` larger than `p_filesz`.

## Dynamic Linking

### Program Interpreter

An executable file that participates in dynamic linking shall have one `PT_INTERP` program header element. During exec (BA_OS), the system retrieves a path name from the `PT_INTERP` segment and creates the initial process image from the interpreter file's segments. That is, instead of using the original executable file's segment images, the system composes a memory image for the interpreter. It then is the interpreter's responsibility to receive control from the system and provide an environment for the application program.

The interpreter receives control in one of two ways. First, it may receive a file descriptor to read the executable file, positioned at the beginning. It can use this file descriptor to read and/or map the executable file's segments into memory. Second, depending on the executable file format, the system may load the executable file into memory instead of giving the interpreter an open file descriptor. With the possible exception of the file descriptor, the interpreter's initial process state matches what the executable file would have received. The interpreter itself may not require a second interpreter. An interpreter may be either a shared object or an executable file.

- A shared object (the normal case) is loaded as position-independent, with addresses that may vary from one process to another; the system creates its segments in the dynamic segment area used by `mmap` (KE_OS) and related services. Consequently, a shared object interpreter typically will not conflict with the original executable file's original segment addresses.
- An executable file is loaded at fixed addresses; the system creates its segments using the virtual addresses from the program header table. Consequently, an executable file interpreter's virtual addresses may collide with the first executable file; the interpreter is responsible for resolving conflicts.

### Dynamic Linker

When building an executable file that uses dynamic linking, the link editor adds a program header element of type `PT_INTERP` to an executable file, telling the system to invoke the dynamic linker as the program interpreter.

NOTE. The locations of the system provided dynamic linkers are processor—specific.

The executable file and the dynamic linker cooperate to create the process image for the program, which entails the following actions:

- Adding the executable file's memory segments to the process image;
- Adding shared object memory segments to the process image;
- Performing relocations for the executable file and its shared objects;
- Closing the file descriptor that was used to read the executable file, if one was given to the dynamic linker;
- Transferring control to the program, making it look as if the program had received control directly from the executable file.

The link editor also constructs various data that assist the dynamic linker for executable and shared object files. As shown above in "Program Header,'' these data reside in loadable segments, making them available during execution. (Note that the exact segment contents are processor-specific.)

- A `.dynamic` section with type `SHT_DYNAMIC` holds various data. The structure residing at the beginning of the section holds the addresses of other dynamic linking information.
- The `.hash` section with type `SHT_HASH` holds a symbol hash table.
- The `.got` and `.plt` sections with type `SHT_PROGBITS` hold two separate tables: the global offset table and the procedure linkage table. Programs use the global offset table for position-independent code. Sections below explain how the dynamic linker uses and changes the tables to create memory images for object files.

Because every UNIX System V conforming program imports the basic system services from a shared object library, the dynamic linker participates in every TIS ELF-conforming program execution.

As "Program Loading" explains in the appendix at the end of this book, shared objects may occupy virtual memory addresses that are different from the addresses recorded in the file's program header table. The dynamic linker relocates the memory image, updating absolute addresses before the application gains control. Although the absolute address values would be correct if the library were loaded at the addresses specified in the program header table, this normally is not the case.

If the process environment contains a variable named `LD_BIND_NOW` with a non-null value, the dynamic linker processes all relocation before transferring control to the program.. For example, all the following environment entries would specify this behavior.

```
• LD_BIND_NOW=1
• LD_BIND_NOW=on
• LD_BIND_NOW=off
```

Otherwise, `LD_BIND_NOW` either does not occur in the environment or has a null value. The dynamic linker is permitted to evaluate procedure linkage table entries lazily, thus avoiding symbol resolution and relocation overhead for functions that are not called.

### Dynamic Section

If an object file participates in dynamic linking, its program header table will have an element of type `PT_DYNAMIC`. This "segment" contains the `.dynamic` section. A special symbol, `_DYNAMIC`, labels the section, which contains an array of the following structures.

*Figure 2-6. Dynamic Structure*

```
typedef struct {
          Elf32_Sword   d_tag;
          union {
                  Elf32_Word    d_val;
                  Elf32_Addr    d_ptr;
          } d_un;
} Elf32_Dyn;
extern Elf32_Dyn _DYNAMIC[];
```

For each object with this type, `d_tag` controls the interpretation of `d_un`.

|  |  |
|---|---|
| `d_val` | These `Elf32_Word` objects represent integer values with various interpretations. |
| `d_ptr` | These `Elf32_Addr` objects represent program virtual addresses. As mentioned previously, a file's virtual addresses might not match the memory virtual addresses during execution. When interpreting addresses contained in the dynamic structure, the dynamic linker computes actual addresses, based on the original file value and the memory base address. For consistency, files do not contain relocation entries to "correct" addresses in the dynamic structure. |

The following table summarizes the tag requirements for executable and shared object files. If a tag is marked "mandatory," then the dynamic linking array for a TIS ELF conforming file must have an entry of that type. Likewise, "optional" means an entry for the tag may appear but is not required.

*Figure 2-7. Dynamic Array Tags, `d_tag`*

|  |  |  |  |  |  |
|---|---|---|---|---|---|
| Name | Value |  | `d_un` | Executable | Shared Object |
| `DT_NULL` |  | `0` | ignored | mandatory | mandatory |
| `DT_NEEDED` |  | `1` | `d_val` | optional | optional |
| `DT_PLTRELSZ` |  | `2` | `d_val` | optional | optional |
| `DT_PLTGOT` |  | `3` | `d_ptr` | optional | optional |
| `DT_HASH` |  | `4` | `d_ptr` | mandatory | mandatory |
| `DT_STRTAB` |  | `5` | `d_ptr` | mandatory | mandatory |
| `DT_SYMTAB` |  | `6` | `d_ptr` | mandatory | mandatory |
| `DT_RELA` |  | `7` | `d_ptr` | mandatory | optional |
| `DT_RELASZ` |  | `8` | `d_val` | mandatory | optional |
| `DT_RELAENT` |  | `9` | `d_val` | mandatory | optional |
| `DT_STRSZ` |  | `10` | `d_val` | mandatory | mandatory |
| `DT_SYMENT` |  | `11` | `d_val` | mandatory | mandatory |
| `DT_INIT` |  | `12` | `d_ptr` | optional | optional |
| `DT_FINI` |  | `13` | `d_ptr` | optional | optional |
| `DT_SONAME` |  | `14` | `d_val` | ignored | optional |
| `DT_RPATH` |  | `15` | `d_val` | optional | ignored |
| `DT_SYMBOLIC` |  | `16` | ignored | ignored | optional |
| `DT_REL` |  | `17` | `d_ptr` | mandatory | optional |
| `DT_RELSZ` |  | `18` | `d_val` | mandatory | optional |
| `DT_RELENT` |  | `19` | `d_val` | mandatory | optional |
| `DT_PLTREL` |  | `20` | `d_val` | optional | optional |
| `DT_DEBUG` |  | `21` | `d_ptr` | optional | ignored |
| `DT_TEXTREL` |  | `22` | ignored | optional | optional |
| `DT_JMPREL` |  | `23` | `d_ptr` | optional | optional |
| `DT_BIND_NOW` |  | `24` | ignored | optional | optional |
| `DT_LOPROC` | `0x70000000` |  | unspecified | unspecified | unspecified |
| `DT_HIPROC` | `0x7fffffff` |  | unspecified | unspecified | unspecified |

```
DT_NULL
DT_NEEDED
```

```
DT_PLTRELSZ
DT_PLTGOT
DT_HASH
DT_STRTAB
DT_SYMTAB
DT_RELA
```

```
DT_RELASZ
DT_RELAENT
DT_STRSZ
DT_SYMENT
DT_INIT

DT_FINI
```

An entry with a `DT_NULL` tag marks the end of the `_DYNAMIC` array.

This element holds the string table offset of a null-terminated string, giving the name of a needed library. The offset is an index into the table recorded in the `DT_STRTAB` entry. See "Shared Object Dependencies'' for more information about these names. The dynamic array may contain multiple entries with this type. These entries' relative order is significant, though their relation to entries of other types is not.

This element holds the total size, in bytes, of the relocation entries associated with the procedure linkage table. If an entry of type `DT_JMPREL` is present, a `DT_PLTRELSZ` must accompany it.

This element holds an address associated with the procedure linkage table and/or the global offset table.

This element holds the address of the symbol hash table, described in "Hash Table". This hash table refers to the symbol table referenced by the `DT_SYMTAB` element.

This element holds the address of the string table, described in Chapter 1. Symbol names, library names, and other strings reside in this table.

This element holds the address of the symbol table, described in Chapter 1, with `Elf32_Sym` entries for the 32-bit class of files.

This element holds the address of a relocation table, described in Chapter 1. Entries in the table have explicit addends, such as `Elf32_Rela` for the 32-bit file class. An object file may have multiple relocation sections. When building the relocation table for an executable or shared object file, the link editor catenates those sections to form a single table. Although the sections remain independent in the object file, the dynamic linker sees a single table. When the dynamic linker creates the process image for an executable file or adds a shared object to the process image, it reads the relocation table and performs the associated actions. If this element is present, the dynamic structure must also have `DT_RELASZ` and `DT_RELAENT` elements. When relocation is "mandatory" for a file, either `DT_RELA` or `DT_REL` may occur (both are permitted but not required).

This element holds the total size, in bytes, of the `DT_RELA` relocation table.

This element holds the size, in bytes, of the `DT_RELA` relocation entry.

This element holds the size, in bytes, of the string table.

This element holds the size, in bytes, of a symbol table entry.

This element holds the address of the initialization function, discussed in "Initialization and Termination Functions" below.

This element holds the address of the termination function, discussed in "Initialization and Termination Functions" below.

```
DT_SONAME
```

```
DT_RPATH
DT_SYMBOLIC
```

```
DT_REL

DT_RELSZ
DT_RELENT
DT_PLTREL
```

```
DT_DEBUG
DT_TEXTREL
```

```
DT_JMPREL
```

```
DT_BIND_NOW
```

This element holds the string table offset of a null-terminated string, giving the name of the shared object. The offset is an index into the table recorded in the `DT_STRTAB` entry. See "Shared Object Dependencies" below for more information about these names.

This element holds the string table offset of a null-terminated search library search path string, discussed in "Shared Object Dependencies". The offset is an index into the table recorded in the `DT_STRTAB` entry.

This element's presence in a shared object library alters the dynamic linker's symbol resolution algorithm for references within the library. Instead of starting a symbol search with the executable file, the dynamic linker starts from the shared object itself. If the shared object fails to supply the referenced symbol, the dynamic linker then searches the executable file and other shared objects as usual.

This element is similar to `DT_RELA`, except its table has implicit addends, such as `Elf32_Rel` for the 32-bit file class. If this element is present, the dynamic structure must also have `DT_RELSZ` and `DT_RELENT` elements.

This element holds the total size, in bytes, of the `DT_REL` relocation table.

This element holds the size, in bytes, of the `DT_REL` relocation entry.

This member specifies the type of relocation entry to which the procedure linkage table refers. The `d_val` member holds `DT_REL` or `DT_RELA`, as appropriate. All relocations in a procedure linkage table must use the same relocation.

This member is used for debugging. Its contents are not specified in this document.

This member's absence signifies that no relocation entry should cause a modification to a non-writable segment, as specified by the segment permissions in the program header table. If this member is present, one or more relocation entries might request modifications to a non-writable segment, and the dynamic linker can prepare accordingly.

If present, this entries `d_ptr` member holds the address of relocation entries associated solely with the procedure linkage table. Separating these relocation entries lets the dynamic linker ignore them during process initialization, if lazy binding is enabled. If this entry is present, the related entries of types `DT_PLTRELSZ` and `DT_PLTREL` must also be present.

If present in a shared object or executable, this entry instructs the dynamic linker to process all relocations for the object containing this entry before transferring control to the program. The presence of this entry takes precedence over a directive to use lazy binding for this object when specified through the environment or via `dlopen`(`BA_LIB`).

`DT_LOPROC` through `DT_HIPROC`

Values in this inclusive range are reserved for processor-specific semantics. If meanings are specified, the processor supplement explains them. Except for the `DT_NULL` element at the end of the array, and the relative order of `DT_NEEDED` elements, entries may appear in any order. Tag values not appearing in the table are reserved.

### Shared Object Dependencies

When the link editor processes an archive library, it extracts library members and copies them into the output object file. These statically linked services are available during execution without involving the dynamic linker. Shared objects also provide services, and the dynamic linker must attach the proper shared object files to the process image for execution. Thus executable and shared object files describe their specific dependencies.

When the dynamic linker creates the memory segments for an object file, the dependencies (recorded in `DT_NEEDED` entries of the dynamic structure) tell what shared objects are needed to supply the program's services. By repeatedly connecting referenced shared objects and their dependencies, the dynamic linker builds a complete process image. When resolving symbolic references, the dynamic linker examines the symbol tables with a breadth-first search. That is, it first looks at the symbol table of the executable program itself, then at the symbol tables of the `DT_NEEDED` entries (in order), then at the second level `DT_NEEDED` entries, and so on. Shared object files must be readable by the process; other permissions are not required.

NOTE. Even when a shared object is referenced multiple times in the dependency list, the dynamic linker will connect the object only once to the process.

Names in the dependency list are copies either of the `DT_SONAME` strings or the path names of the shared objects used to build the object file. For example, if the link editor builds an executable file using one shared object with a `DT_SONAME` entry of `lib1` and another shared object library with the path name `/usr/lib/lib2`, the executable file will contain `lib1` and `/usr/lib/lib2` in its dependency list.

If a shared object name has one or more slash (/) characters anywhere in the name, such as `/usr/lib/lib2` above or `directory/file`, the dynamic linker uses that string directly as the path name. If the name has no slashes, such as `lib1` above, three facilities specify shared object path searching, with the following precedence.

- First, the dynamic array tag `DT_RPATH` may give a string that holds a list of directories, separated by colons (:). For example, the string `/home/dir/lib:/home/dir2/lib:` tells the dynamic linker to search first the directory `/home/dir/lib`, then `/home/dir2/lib`, and then the current directory to find dependencies.
- Second, a variable called `LD_LIBRARY_PATH` in the process environment [see `exec`(BA_OS)] may hold a list of directories as above, optionally followed by a semicolon (;) and another directory list. The following values would be equivalent to the previous example:
  - `LD_LIBRARY_PATH=/home/dir/lib:/home/dir2/lib:`
  - `LD_LIBRARY_PATH=/home/dir/lib;/home/dir2/lib:`
  - `LD_LIBRARY_PATH=/home/dir/lib:/home/dir2/lib:;`

All `LD_LIBRARY_PATH` directories are searched after those from `DT_RPATH`. Although some programs (such as the link editor) treat the lists before and after the semicolon differently, the dynamic linker does not. Nevertheless, the dynamic linker accepts the semicolon notation, with the semantics described above.

- Finally, if the other two groups of directories fail to locate the desired library, the dynamic linker searches `/usr/lib`.

NOTE. For security, the dynamic linker ignores environmental search specifications (such as `LD_LIBRARY_PATH`) for set-user and set-group ID programs. It does, however, search `DT_RPATH` directories and `/usr/lib`. The same restriction may be applied to processes that have more then minimal privileges on systems with installed extended security systems.

### Global Offset Table

The Global Offset Table holds the absolute addresses in private data. This makes it possible to have the addresses available without compromising the position-independence and sharability of program text. This table is essential in the System V environment for the dynamic linking process to work. The actual contents and form of this table depend upon the processor, and are described in the appendix at the end of this book.

### Procedure Linkage Table

Similar to how the global offset table redirects position-independent address calculations to absolute locations, the procedure linkage table redirects position-independent function calls to absolute locations. The link editor cannot resolve execution transfers, such as function calls, from one executable or shared object to another. Consequently, the link editor arranges to have the program transfer control to entries in the procedure linkage table. The actual contents, layout and location of the procedure linkage table is determined by the processor and are described in the appendix at the end of this book.

### Hash Table

A hash table of `Elf32_Word` objects supports symbol table access. Labels appear below to help explain the hash table organization, but they are not part of the specification.

*Figure 2-8. Symbol Hash Table*

```
nbucket
nchain
bucket[0]
. . .
bucket[nbucket-1]
chain[0]
. . .
chain[nchain-1]
```

The bucket array contains `nbucket` entries, and the chain array contains `nchain` entries; indexes start at 0. Both `bucket` and `chain` hold symbol table indexes. Chain table entries parallel the symbol table. The number of symbol table entries should equal `nchain`; so symbol table indexes also select chain table entries. A hashing function (shown below) accepts a symbol name and returns a value that may be used to computea `bucket` index. Consequently, if the hashing function returns the value `x` for some name, `bucket`[`x%nbucket`] gives an index, `y`, into both the symbol table and the chain table. If the symbol table entry is not the one desired, `chain`[`y`] gives the next symbol table entry with the same hash value. One can follow the chain links until either the selected symbol table entry holds the desired name or the chain entry contains the value `STN_UNDEF`.

*Figure 2-9. Hashing Function*

```c
unsigned long
elf_hash(const unsigned char *name)
{
          unsigned long h = 0, g;
          while (*name)
            {
                  h = (h << 4) + *name++;
                  if (g = h & 0xf0000000)
                         h ^= g >> 24;
                  h &= ~g;
            }
          return h;
}
```

### Initialization and Termination Functions

After the dynamic linker has built the process image and performed the relocations, each shared object gets the opportunity to execute some initialization code. All shared object initializations happen before the executable file gains control.

Before the initialization code for any object A is called, the initialization code for any other objects that object A depends on are called. For these purposes, an object A depends on another object B, if B appears in A’s list of needed objects (recorded in the DT_NEEDED entries of the dynamic structure). The order of initialization for circular dependencies is undefined. The initialization of objects occurs by recursing through the needed entries of each object. The initialization code for an object is invoked after the needed entries for that object have been processed. The order of processing among the entries of a particular list of needed objects is unspecified

NOTE. Each processor supplement may optionally further restrict the algorithm used to determine the order of initialization. Any such restriction, however, may not conflict with the rules described by this specification.

The following example illustrates two of the possible correct orderings which can be generated for the example NEEDED lists. In this example the a.out is dependent on b, d, and e. b is dependent on d and f, while d is dependent on e and g. From this information, a dependency graph can be drawn. The above algorithm on initialization will then allow the following specified initialization orderings among others.

.

*Figure 2-10. Initialization Ordering Example*

![Figure 2-10. Initialization Ordering Example](media/elf-specification-p086-141-156.png)

Similarly, shared objects may have termination functions, which are executed with the `atexit`(BA_OS) mechanism after the base process begins its termination sequence. The order in which the dynamic linker calls termination functions is the exact reverse order of their corresponding initialization functions. If a shared object has a termination function, but no initialization function, the termination function will execute in the order it would have as if the shared object's initialization function was present. The dynamic linker ensures that it will not execute any initialization or termination functions more than once.

Shared objects designate their initialization and termination functions through the `DT_INIT` and `DT_FINI` entries in the dynamic structure, described in "Dynamic Section'' above. Typically, the code for these functions resides in the `.init` and `.fini` sections, mentioned in "Sections" of Chapter 1.

NOTE. Although the `atexit`(BA_OS) termination processing normally will be done, it is not guaranteed to have executed upon process death. In particular, the process will not execute the termination processing if it calls `_exit` [see exit (BA_OS)] or if the process dies because it received a signal that it neither caught nor ignored.

The dynamic linker is not responsible for calling the executable file's `.init` section or registering the executable file's `.fini` section with `atexit`(BA_OS). Termination functions specified by users via the `atexit`(BA_OS) mechanism must be executed before any termination functions of shared objects.
