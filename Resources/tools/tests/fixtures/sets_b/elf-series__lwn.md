February 4, 2015

This article was contributed by David Drysdale

The [previous article](https://lwn.net/Articles/630727/) in this series described the general mechanisms that the Linux kernel has for executing programs as a result of a user-space call to `execve()`. However, the particular format handlers described in that article each deferred the process of execution to an inner call to [`search_binary_handler()`](https://elixir.bootlin.com/linux/v3.18/source/fs/exec.c#L1352). That recursion almost always ends with the invocation of an ELF binary program, which is the subject of this article.

#### The ELF format

The ELF ([Executable and Linkable Format](http://en.wikipedia.org/wiki/Executable_and_Linkable_Format)) format is the main binary format in use on modern Linux systems, and support for it is implemented in the file [`fs/binfmt_elf.c`](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c). It's also a slightly complicated format for the kernel to handle; the main [`load_elf_binary()`](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L571) function spans over 400 lines, and the ELF support code is more than four times as big as the [code that supports the old a.out format](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_aout.c).

An ELF file for an executable program (rather than a shared library or an object file) must always contain a [program header table](http://www.sco.com/developers/gabi/latest/ch5.pheader.html) near the start of the file, after the [ELF header](http://www.sco.com/developers/gabi/latest/ch4.eheader.html); each entry in this table provides information that is needed to run the program.

The kernel only really cares about three types of program header entries. The first type is the `PT_LOAD` segment, which describes areas of the new program's running memory. This includes code and data sections that come from the executable file, together with the size of a [BSS](http://en.wikipedia.org/wiki/.bss) section. The BSS will be filled with zeroes (thus only its length needs to be stored in the executable file). The second entry of interest is a `PT_INTERP` entry, which identifies the run-time linker needed to assemble the complete program; for the time being, we'll assume a statically linked ELF binary and return to dynamic linking later. Finally, the kernel also gets a single bit of information from a `PT_GNU_STACK` entry, if present, which indicates whether the program's stack should be made executable or not.

#### Populating the stack: the auxiliary vector, environment and arguments

The [`create_elf_tables()`](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L149) function adds more information to the new program's stack, below the argument and environment information added by the generic code, as two distinct chunks. An initial [call](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L176) to `arch_align_stack()` [rounds down](https://elixir.bootlin.com/linux/v3.18/source/arch/x86/kernel/process.c#L459) the existing stack position to a 16-byte boundary, and may also further randomize the stack position downward slightly.

The first collection of information forms the ELF auxiliary vector, a collection of (id, value) pairs that describe useful information about the program being run and the environment it is running in, communicated from the kernel to user space. To build this vector, the handler code first needs to push onto the stack any information that doesn't fit within a 64-bit value; for x86_64 this is a [platform capability description](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L178) (the string [`"x86_64"`](https://elixir.bootlin.com/linux/v3.18/source/arch/x86/include/asm/elf.h#L237)) and [16 bytes of random data](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L206) (to help seed user-space random number generators).

Next, the code [assembles](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L233) the (id, value) pairs for the auxiliary vector in the [`saved_auxv`](https://elixir.bootlin.com/linux/v3.18/source/include/linux/mm_types.h#L387) space within the `mm_struct`. An [LWN article](https://lwn.net/Articles/519085/) from Michael Kerrisk describes the contents of this vector, so here we just mention a few interesting entries:

- The (architecture-specific) first entry in the vector is the `AT_SYSINFO_EHDR` value for x86_64; this indicates the location of the vDSO page, as referenced in an [earlier article](https://lwn.net/Articles/604515/#vdso).
- The `AT_PLATFORM` value is the location of the `"x86_64"` platform capability description pushed earlier.
- The `AT_RANDOM` value is the location of the random data pushed earlier.
- The `AT_EXECFN` value holds the location of the program filename that was pushed as the very first thing on the stack (and whose location was stored in the `exec` field of `linux_binprm`), above the arguments and environment values.
- The `AT_ENTRY` value holds the entry point for the text segment, i.e. where program execution should start.

Once this auxiliary vector is created, the code now assembles the rest of the new program's stack. The required [space is calculated](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L278), and then the entries are inserted from low addresses to higher ones:

- The `argc` argument count is [inserted](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L294) first.
- An array of argument pointers is [inserted](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L301) next, ending with a NULL pointer. This is where `main()`'s `argv` will eventually point.
- An array of environment pointers is [inserted](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L313) next, ending with a NULL pointer. This is where [`environ`](http://man7.org/linux/man-pages/man7/environ.7.html) will point.
- The auxiliary vector is [put at the highest address](https://elixir.bootlin.com/linux/v3.18/source/fs/binfmt_elf.c#L326), just below the additional values it references.

Taken together, the top of the new program's address space will have contents like the following example ([this page](http://www.win.tue.nl/~aeb/linux/hh/stack-layout.html) has a similar example):

```
    ------------------------------------------------------------- 0x7fff6c845000
     0x7fff6c844ff8: 0x0000000000000000
            _  4fec: './stackdump\0'                      <------+
      env  /   4fe2: 'ENVVAR2=2\0'                               |    <----+
           \_  4fd8: 'ENVVAR1=1\0'                               |   <---+ |
           /   4fd4: 'two\0'                                     |       | |     <----+
     args |    4fd0: 'one\0'                                     |       | |    <---+ |
           \_  4fcb: 'zero\0'                                    |       | |   <--+ | |
               3020: random gap padded to 16B boundary           |       | |      | | |
    - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -|       | |      | | |
               3019: 'x86_64\0'                        <-+       |       | |      | | |
     auxv      3009: random data: ed99b6...2adcc7        | <-+   |       | |      | | |
     data      3000: zero padding to align stack         |   |   |       | |      | | |
    . . . . . . . . . . . . . . . . . . . . . . . . . . .|. .|. .|       | |      | | |
               2ff0: AT_NULL(0)=0                        |   |   |       | |      | | |
               2fe0: AT_PLATFORM(15)=0x7fff6c843019    --+   |   |       | |      | | |
               2fd0: AT_EXECFN(31)=0x7fff6c844fec      ------|---+       | |      | | |
               2fc0: AT_RANDOM(25)=0x7fff6c843009      ------+           | |      | | |
      ELF      2fb0: AT_SECURE(23)=0                                     | |      | | |
    auxiliary  2fa0: AT_EGID(14)=1000                                    | |      | | |
     vector:   2f90: AT_GID(13)=1000                                     | |      | | |
    (id,val)   2f80: AT_EUID(12)=1000                                    | |      | | |
      pairs    2f70: AT_UID(11)=1000                                     | |      | | |
               2f60: AT_ENTRY(9)=0x4010c0                                | |      | | |
               2f50: AT_FLAGS(8)=0                                       | |      | | |
               2f40: AT_BASE(7)=0x7ff6c1122000                           | |      | | |
               2f30: AT_PHNUM(5)=9                                       | |      | | |
               2f20: AT_PHENT(4)=56                                      | |      | | |
               2f10: AT_PHDR(3)=0x400040                                 | |      | | |
               2f00: AT_CLKTCK(17)=100                                   | |      | | |
               2ef0: AT_PAGESZ(6)=4096                                   | |      | | |
               2ee0: AT_HWCAP(16)=0xbfebfbff                             | |      | | |
               2ed0: AT_SYSINFO_EHDR(33)=0x7fff6c86b000                  | |      | | |
    . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .        | |      | | |
               2ec8: environ[2]=(nil)                                    | |      | | |
               2ec0: environ[1]=0x7fff6c844fe2         ------------------|-+      | | |
               2eb8: environ[0]=0x7fff6c844fd8         ------------------+        | | |
               2eb0: argv[3]=(nil)                                                | | |
               2ea8: argv[2]=0x7fff6c844fd4            ---------------------------|-|-+
               2ea0: argv[1]=0x7fff6c844fd0            ---------------------------|-+
               2e98: argv[0]=0x7fff6c844fcb            ---------------------------+
     0x7fff6c842e90: argc=3
```

Note that although there are two randomizations in the stack layout (the position of the top of memory and the size of the gap between the argument values and the auxiliary vector), the newly running program can still figure out where all of the information on the stack is. The SP register tells the program where the top of the stack is (i.e. the lowest address), and the command-line arguments are arranged upwards in memory from there, with a NULL pointer to mark where they end. The environment values are found next, again with a NULL pointer to terminate, and the auxiliary vector is found at the next consecutive addresses, closing with an `AT_NULL` ID. The values found within all of this information give the addresses of the argument strings, environment strings, and auxiliary data values, so no explicit information about the size of the random gap is needed.

#### Epilogue

Every program that runs on a Linux system passes through the portal of `execve()`; as such it's a key piece of kernel functionality that's worth understanding in detail. Although the kernel natively supports script and other machine-code format programs, program execution on a modern Linux system eventually involves running an ELF binary. ELF is a complicated format, but fortunately the kernel can ignore most of that complexity — it only needs to understand just enough ELF to load segments into memory, and to invoke a user space run-time linker program to finish the job of assembling a complete running program.
