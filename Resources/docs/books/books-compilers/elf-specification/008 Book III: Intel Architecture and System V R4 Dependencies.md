# Book III: Intel Architecture and System V R4 Dependencies

## Introduction

This appendix describes the ELF features and functions that are both Intel Architecture and System V Release 4 dependent.

## Sections

### Special Sections

Various sections hold program and control information. Sections in the list below are used by the system and have the indicated types and attributes.

*Figure A-1. Special Sections*

```
     Name               Type                    Attributes
.got             SHT_PROGBITS        SHF_ALLOC+SHF_WRITE
.plt             SHT_PROGBITS        SHF_ALLOC+SHF_EXECINSTR
```

|  |  |
|---|---|
| `.got` | This section holds the global offset table. See "Global Offset Table'' below for more information. |
| `.plt` | This section holds the procedure linkage table. See "Procedure Linkage Table'' Chapter 2 for more information. |

## Symbol Table

### Symbol Values

If an executable file contains a reference to a function defined in one of its associated shared objects, the symbol table section for that file will contain an entry for that symbol. The `st_shndx` member of that symbol table entry contains `SHN_UNDEF`. This signals to the dynamic linker that the symbol definition for that function is not contained in the executable file itself. If that symbol has been allocated a procedure linkage table entry in the executable file, and the `st_value` member for that symbol table entry is non-zero, the value will contain the virtual address of the first instruction of that procedure linkage table entry. Otherwise, the `st_value` member contains zero. This procedure linkage table entry address is used by the dynamic linker in resolving references to the address of the function. See "Function Addresses'' below for details.

## Relocation

### Relocation Types

Relocation entries describe how to alter the following instruction and data fields (bit numbers appear in the lower box corners).

*Figure A-2. Relocatable Fields*

![Figure A-2. Relocatable Fields](media/elf-specification-p092-189-68.png)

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
| `B` | This means the base address at which a shared object has been loaded into memory during execution. Generally, a shared object file is built with a 0 base virtual address, but the execution address will be different. |
| `G` | This means the offset into the global offset table at which the address of the relocation entry's symbol will reside during execution. See "Global Offset Table'' below for more information. |
| `GOT` | This means the address of the global offset table. See "Global Offset Table'' below for more information. |
| `L` | This means the place (section offset or address) of the procedure linkage table entry for a symbol. A procedure linkage table entry redirects a function call to the proper destination. The link editor builds the initial procedure linkage table, and the dynamic linker modifies the entries during execution. See "Procedure Linkage Table'' below for more information. |
| `P` | This means the place (section offset or address) of the storage unit being relocated (computed using `r_offset` ). |
| `S` | This means the value of the symbol whose index resides in the relocation entry. |

A relocation entry's `r_offset` value designates the offset or virtual address of the first byte of the affected storage unit. The relocation type specifies which bits to change and how to calculate their values. The Intel architecture uses only `Elf32_Rel` relocation entries, the field to be relocated holds the addend. In all cases, the addend and the computed result use the same byte order.

*Figure A-3. Relocation Types*

```
        Name            Value       Field        Calculation
R_386_GOT32               3      word32       G + A
R_386_PLT32               4      word32       L + A - P
```

```
R_386_COPY                5      none          none
R_386_GLOB_DAT            6      word32       S
R_386_JMP_SLOT            7      word32       S
R_386_RELATIVE            8      word32       B + A
R_386_GOTOFF              9      word32       S + A - GOT
R_386_GOTPC              10      word32       GOT + A - P
```

Some relocation types have semantics beyond simple calculation.

|  |  |
|---|---|
| `R_386_GLOB_DAT` | This relocation type is used to set a global offset table entry to the address of the specified symbol. The special relocation type allows one to determine the correspondence between symbols and global offset table entries. |
| `R_386_JMP_SLOT` | The link editor creates this relocation type for dynamic linking. Its offset member gives the location of a procedure linkage table entry. The dynamic linker modifies the procedure linkage table entry to transfer control to the designated symbol's address [see "Procedure Linkage Table'' below]. |
| `R_386_RELATIVE` | The link editor creates this relocation type for dynamic linking. Its offset member gives a location within a shared object that contains a value representing a relative address. The dynamic linker computes the corresponding virtual address by adding the virtual address at which the shared object was loaded to the relative address. Relocation entries for this type must specify 0 for the symbol table index. |
| `R_386_GOTOFF` | This relocation type computes the difference between a symbol's value and the address of the global offset table. It additionally instructs the link editor to build the global offset table. |
| `R_386_GOTPC` | This relocation type resembles `R_386_PC32`, except it uses the address |

of the global offset table in its calculation. The symbol referenced in this relocation normally is `_GLOBAL_OFFSET_TABLE_`, which additionally instructs the link editor to build the global offset table.

## Program Loading and Dynamic Linking

### Program Loading

As the system creates or augments a process image, it logically copies a file's segment to a virtual memory segment. When—and if— the system physically reads the file depends on the program's execution behavior, system load, and so on. A process does not require a physical page unless it references the logical page during execution, and processes commonly leave many pages unreferenced. Therefore delaying physical reads frequently obviates them, improving system performance. To obtain this efficiency in practice, executable and shared object files must have segment images whose file offsets and virtual addresses are congruent, modulo the page size.

Virtual addresses and file offsets for the Intel architecture segments are congruent modulo 4KB (0x1000) or larger powers of 2. Because 4KB is the maximum page size for the Intel Architecture, the files will be suitable for paging regardless of physical page size.

*Figure A-4. Executable File Example*

```text
File Offset            File            Virtual Address
        0
                   ELF Header
```

Program Header Table Other Information

```text
0x100                              0x8048100
              Text Segment
```

```text
             . . .
           0x2be00 Bytes 0x8073eff
0x2bf00                  0x8074f00
           Data Segment
             . . .
           0x4ee00 Bytes
                         0x8079cff
0x30d00
          Other Information
             . . .
```

Figure A-5 describes the Executable File Example in Figure A-4.

*Figure A-5. Program Header Segments*

```
       Member                  Text                  Data
p_type                PT_LOAD               PT_LOAD
p_offset              0x100                 0x2bf00
p_vaddr               0x8048100             0x8074f00
p_paddr               unspecified           unspecified
p_filesz              0x2be00               0x4e00
p_memsz               0x2be00               0x5e24
p_flags               PF_R+PF_X             PF_R+PF_W+PF_X
p_align               0x1000                0x1000
```

Although the example's file offsets and virtual addresses are congruent modulo 4KB for both text and data, up to four file pages hold impure text or data (depending on page size and file system block size).

- The first text page contains the ELF header, the program header table, and other information.
- The last text page holds a copy of the beginning of data.
- The first data page has a copy of the end of text.
- The last data page may contain file information not relevant to the running process.

Logically, the system enforces the memory permissions as if each segment were complete and separate; segments' addresses are adjusted to ensure each logical page in the address space has a single set of permissions. In the example above, the region of the file holding the end of text and the beginning of data will be mapped twice: at one virtual address for text and at a different virtual address for data.

The end of the data segment requires special handling for uninitialized data, which the system defines to begin with zero values. Thus if a file's last data page includes information not in the logical memory page, the extraneous data must be set to zero, not the unknown contents of the executable file. "Impurities'' in the other three pages are not logically part of the process image; whether the system expunges them is unspecified. The memory image for this program follows, assuming 4 KB (0x1000 pages).

*Figure A-6. Process Image Segments Example*

```text
Virtual Address           Contents           Segment
     0x8048000
                       Header Padding
                        0x100  Bytes
     0x8048100          Text Segment
```

Text

. . .

0x2be00 Bytes

```text
0x8073f00         Data Padding
                  0x100 Bytes
```

0x8074000 Text Padding 0xf00 Bytes 0x8074f00 Data Segment

Data

. . .

0x4e00 Bytes

```text
0x8079d00        Uninitialized Data
                0x1024 Zero Bytes
0x807ad24         Page Padding
                 0x2dc Zero Bytes
```

One aspect of segment loading differs between executable files and shared objects. Executable file segments typically contain absolute code. To let the process execute correctly, the segments must reside at the virtual addresses used to build the executable file. Thus the system uses the `p_vaddr` values unchanged as virtual addresses.

On the other hand, shared object segments typically contain position-independent code. This lets a segment's virtual address change from one process to another, without invalidating execution behavior. Though the system chooses virtual addresses for individual processes, it maintains the segments relative positions. Because position-independent code uses relative addressing between segments, the difference between virtual addresses in memory must match the difference between virtual addresses in the file. The following table shows possible shared object virtual address assignments for several processes, illustrating constant relative positioning. The table also illustrates the base address computations.

*Figure A-7. Shared Object Segment Addresses Example*

| Source | Text | Data | Base Address |
|---|---|---|---|
| File | `0x200` | `0x2a400` | `0x0` |
| Process 1 | `0x80000200` | `0x8002a400` | `0x80000000` |
| Process 2 | `0x80081200` | `0x800ab400` | `0x80081000` |
| Process 3 | `0x900c0200` | `0x900ea400` | `0x900c0000` |
| Process 4 | `0x900c6200` | `0x900f0400` | `0x900c6000` |

### Dynamic Linking

### Dynamic Section

Dynamic section entries give information to the dynamic linker. Some of this information is processor-specific, including the interpretation of some entries in the dynamic structure.

```text
DT_PLTGOT    On the Intel architecture, this entry's d_ptr member gives the address of the first
             entry in the global offset table. As mentioned below, the first three global offset
             table entries are reserved, and two are used to hold procedure linkage table
             information.
```

### Global Offset Table

Position-independent code cannot, in general, contain absolute virtual addresses. Global offset tables hold absolute addresses in private data, thus making the addresses available without compromising the position-independence and sharability of a program's text. A program references its global offset table using position-independent addressing and extracts absolute values, thus redirecting position-independent references to absolute locations.

Initially, the global offset table holds information as required by its relocation entries [see "Relocation'' in Chapter 1]. After the system creates memory segments for a loadable object file, the dynamic linker processes the relocation entries, some of which will be type `R_386_GLOB_DAT` referring to the global offset table. The dynamic linker determines the associated symbol values, calculates their absolute addresses, and sets the appropriate memory table entries to the proper values. Although the absolute addresses are unknown when the link editor builds an object file, the dynamic linker knows the addresses of all memory segments and can thus calculate the absolute addresses of the symbols contained therein.

If a program requires direct access to the absolute address of a symbol, that symbol will have a global offset table entry. Because the executable file and shared objects have separate global offset tables, a symbol's address may appear in several tables. The dynamic linker processes all the global offset table relocations before giving control to any code in the process image, thus ensuring the absolute addresses are available during execution.

The table's entry zero is reserved to hold the address of the dynamic structure, referenced with the symbol `_DYNAMIC`. This allows a program, such as the dynamic linker, to find its own dynamic structure without having yet processed its relocation entries. This is especially important for the dynamic linker, because it must initialize itself without relying on other programs to relocate its memory image. On the Intel architecture, entries one and two in the global offset table also are reserved. "Procedure Linkage Table'' below describes them. The system may choose different memory segment addresses for the same shared object in different programs; it may even choose different library addresses for different executions of the same program. Nonetheless, memory segments do not change addresses once the process image is established. As long as a process exists, its memory segments reside at fixed virtual addresses.

A global offset table's format and interpretation are processor-specific. For the Intel architecture, the symbol `_GLOBAL_OFFSET_TABLE_` may be used to access the table.

*Figure A-8. Global Offset Table*

```
extern  Elf32_Addr    _GLOBAL_OFFSET_TABLE_[];
```

The symbol `_GLOBAL_OFFSET_TABLE_` may reside in the middle of the `.got` section, allowing both negative and non-negative "subscripts'' into the array of addresses.

**Function Addresses** References to the address of a function from an executable file and the shared objects associated with it might not resolve to the same value. References from within shared objects will normally be resolved by the dynamic linker to the virtual address of the function itself. References from within the executable file to a function defined in a shared object will normally be resolved by the link editor to the address of the procedure linkage table entry for that function within the executable file.

To allow comparisons of function addresses to work as expected, if an executable file references a function defined in a shared object, the link editor will place the address of the procedure linkage table entry for that function in its associated symbol table entry. [See "Symbol Values'' in Chapter 1]. The dynamic linker treats such symbol table entries specially. If the dynamic linker is searching for a symbol, and encounters a symbol table entry for that symbol in the executable file, it normally follows the rules below.

1. If the `st_shndx` member of the symbol table entry is not `SHN_UNDEF`, the dynamic linker has found a definition for the symbol and uses its `st_value` member as the symbol's address.
2. If the `st_shndx` member is `SHN_UNDEF` and the symbol is of type `STT_FUNC` and the `st_value` member is not zero, the dynamic linker recognizes this entry as special and uses the `st_value` member as the symbol's address.
3. Otherwise, the dynamic linker considers the symbol to be undefined within the executable file and continues processing.

Some relocations are associated with procedure linkage table entries. These entries are used for direct function calls rather than for references to function addresses. These relocations are not treated in the special way described above because the dynamic linker must not redirect procedure linkage table entries to point to themselves.

**Procedure Linkage Table** Much as the global offset table redirects position-independent address calculations to absolute locations, the procedure linkage table redirects position-independent function calls to absolute locations. The link editor cannot resolve execution transfers (such as function calls) from one executable or shared object to another. Consequently, the link editor arranges to have the program transfer control to entries in the procedure linkage table. On the Intel architecture, procedure linkage tables reside in shared text, but they use addresses in the private global offset table. The dynamic linker determines the destinations' absolute addresses and modifies the global offset table's memory image accordingly. The dynamic linker thus can redirect the entries without compromising the position-independence and sharability of the program's text. Executable files and shared object files have separate procedure linkage tables.

*Figure A-9. Absolute Procedure Linkage Table*

```
.PLT0:    pushl   got_plus_4
          jmp     *got_plus_8
          nop; nop
          nop; nop
.PLT1:    jmp     *name1_in_GOT
          pushl   $offset
          jmp     .PLT0@PC
.PLT2:    jmp     *name2_in_GOT
          pushl   $offset
          jmp     .PLT0@PC
            ...
```

*Figure A-10. Position-Independent Procedure Linkage Table*

```
.PLT0:    pushl   4(%ebx)
          jmp     *8(%ebx)
          nop; nop
          nop; nop
.PLT1:    jmp     *name1@GOT(%ebx)
          pushl   $offset
          jmp     .PLT0@PC
.PLT2:    jmp     *name2@GOT(%ebx)
          pushl   $offset
          jmp     .PLT0@PC
            ...
```

NOTE. As the figures show, the procedure linkage table instructions use different operand addressing modes for absolute code and for position-independent code. Nonetheless, their interfaces to the dynamic linker are the same.

Following the steps below, the dynamic linker and the program "cooperate'' to resolve symbolic references through the procedure linkage table and the global offset table.

1. When first creating the memory image of the program, the dynamic linker sets the second and the third entries in the global offset table to special values. Steps below explain more about these values.
2. If the procedure linkage table is position-independent, the address of the global offset table must reside in `%ebx` . Each shared object file in the process image has its own procedure linkage table, and control transfers to a procedure linkage table entry only from within the same object file. Consequently, the calling function is responsible for setting the global offset table base register before calling the procedure linkage table entry.
3. For illustration, assume the program calls `name1`, which transfers control to the label `.PLT1` .
4. The first instruction jumps to the address in the global offset table entry for `name1`. Initially, the global offset table holds the address of the following `pushl` instruction, not the real address of `name1`.
5. Consequently, the program pushes a relocation offset ( `offset`) on the stack. The relocation offset is a 32-bit, non-negative byte offset into the relocation table. The designated relocation entry will have type `R_386_JMP_SLOT`, and its offset will specify the global offset table entry used in the previous `jmp` instruction. The relocation entry also contains a symbol table index, thus telling the dynamic linker what symbol is being referenced, `name1` in this case.
6. After pushing the relocation offset, the program then jumps to `.PLT0`, the first entry in the procedure linkage table. The `pushl` instruction places the value of the second global offset table entry ( `got_plus_4` or 4(%ebx)) on the stack, thus giving the dynamic linker one word of identifying information. The program then jumps to the address in the third global offset table entry ( `got_plus_8` or 8(%ebx)), which transfers control to the dynamic linker.
7. When the dynamic linker receives control, it unwinds the stack, looks at the designated relocation entry, finds the symbol's value, stores the "real'' address for `name1` in its global offset table entry, and transfers control to the desired destination.
8. Subsequent executions of the procedure linkage table entry will transfer directly to `name1`, without calling the dynamic linker a second time. That is, the `jmp` instruction at `.PLT1` will transfer to `name1`, instead of "falling through'' to the `pushl` instruction.

The `LD_BIND_NOW` environment variable can change dynamic linking behavior. If its value is non-null, the dynamic linker evaluates procedure linkage table entries before transferring control to the program. That is, the dynamic linker processes relocation entries of type `R_3862_JMP_SLOT` during process initialization. Otherwise, the dynamic linker evaluates procedure linkage table entries lazily, delaying symbol resolution and relocation until the first execution of a table entry.

NOTE. Lazy binding generally improves overall application performance, because unused symbols do not incur the dynamic linking overhead. Nevertheless, two situations make lazy binding undesirable for some applications. First, the initial reference to a shared object function takes longer than subsequent calls, because the dynamic linker intercepts the call to resolve the symbol. Some applications cannot tolerate this unpredictability. Second, if an error occurs and the dynamic linker cannot resolve the symbol, the dynamic linker will terminate the program. Under lazy binding, this might occur at arbitrary times. Once again, some applications cannot tolerate this unpredictability. By turning off lazy binding, the dynamic linker forces the failure to occur during process initialization, before the application receives control.

### Program Interpreter

There is one valid program interpreter for programs conforming to the ELF specification for the Intel architecture: `/usr/lib/libc.so.1`
