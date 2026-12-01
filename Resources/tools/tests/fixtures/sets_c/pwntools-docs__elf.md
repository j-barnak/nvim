# `pwnlib.elf.elf` — ELF Files

Exposes functionality for manipulating ELF files

Stop hard-coding things! Look them up at runtime with [`pwnlib.elf`](https://docs.pwntools.com/en/stable/elf.html#module-pwnlib.elf).

## Example Usage

``` python
>>> e = ELF('/bin/cat')
>>> print(hex(e.address))
0x400000
>>> print(hex(e.symbols['write']))
0x401680
>>> print(hex(e.got['write']))
0x60b070
>>> print(hex(e.plt['write']))
0x401680
```

You can even patch and save the files.

``` python
>>> e = ELF('/bin/cat')
>>> e.read(e.address+1, 3)
b'ELF'
>>> e.asm(e.address, 'ret')
>>> e.save('/tmp/quiet-cat')
>>> disasm(open('/tmp/quiet-cat','rb').read(1))
'   0:   c3                      ret'
```

## Module Members

## `class pwnlib.elf.elf.ELF(path, checksec=True)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L179-L2508)

Bases: `ELFFile`

Encapsulates information about an ELF file.

**Example**

``` python
>>> bash = ELF(which('bash'))
>>> hex(bash.symbols['read'])
0x41dac0
>>> hex(bash.plt['read'])
0x41dac0
>>> u32(bash.read(bash.got['read'], 4))
0x41dac6
>>> print(bash.disasm(bash.plt.read, 16))
0:   ff 25 1a 18 2d 00       jmp    QWORD PTR [rip+0x2d181a]        # 0x2d1820
6:   68 59 00 00 00          push   0x59
b:   e9 50 fa ff ff          jmp    0xfffffffffffffa60
```

### `write(address, data)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L1532-L1558)

Writes data to the specified virtual address

**Parameters:**

- **address** ([*int*](https://docs.python.org/3/builtins/functions.html#int)) – Virtual address to write
- **data** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Bytes to write

> [!NOTE]
> This routine does not check the bounds on the write to ensure that it stays in the same segment.

**Examples**

``` python
>>> bash = ELF(which('bash'))
>>> bash.read(bash.address+1, 3)
b'ELF'
>>> bash.write(bash.address, b"HELO")
>>> bash.read(bash.address, 4)
b'HELO'
```

### `property libc` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L751-L768)

If this [`ELF`](#pwnlib.elf.elf.ELF) imports any libraries which contain `/libc[.-]`, and we can determine the appropriate path to it on the local system, returns a new [`ELF`](#pwnlib.elf.elf.ELF) object pertaining to that library. Prints the *checksec* output of the library if it was printed for the original ELF too.

If not found, the value will be `None`.

> [!WARNING]
> Getting this attribute actually runs the executable. Make sure that you trust the binary you are exploiting (see [`ELF.libs`](#pwnlib.elf.elf.ELF.libs)).

**Type:** [`ELF`](#pwnlib.elf.elf.ELF)

### `property non_writable_segments` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L707-L714)

List of all segments which are NOT writeable.

- **See:**

  [`ELF.segments`](#pwnlib.elf.elf.ELF.segments)

**Type:** [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### `property nx` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L1759-L1986)

Whether the current binary uses NX protections.

Specifically, we are checking for `READ_IMPLIES_EXEC` being set by the kernel, as a result of honoring `PT_GNU_STACK` in the kernel.

`READ_IMPLIES_EXEC` is set, according to a set of architecture specific rules, that depend on the CPU features, and the presence of `PT_GNU_STACK`.

Unfortunately, [`ELF`](#pwnlib.elf.elf.ELF) is not context-aware, so it’s not always possible to determine whether the process of a binary that’s missing `PT_GNU_STACK` will have NX or not.

The rules are as follows:

> | ELF arch | linux | GNU_STACK | other | NX |
> |----|----|----|----|----|
> | i386 | < 5.8 [[1]](#x86-5-7) | non-exec |  | enabled |
> | i386 | < 5.8 [[1]](#x86-5-7) | exec / missing |  | disabled |
> | i386 | >= 5.8 [[2]](#x86-5-8) | exec / non-exec |  | enabled |
> | i386 | >= 5.8 [[2]](#x86-5-8) | missing |  | disabled |
> | amd64 | < 5.8 [[1]](#x86-5-7) | non-exec |  | enabled |
> | amd64 | < 5.8 [[1]](#x86-5-7) | exec / missing |  | disabled |
> | amd64 | >= 5.8 [[2]](#x86-5-8) | exec / non-exec / missing |  | enabled |
> | arm | < 5.8 [[3]](#arm-5-7) | non-exec* |  | enabled |
> | arm | < 5.8 [[3]](#arm-5-7) | exec / missing |  | disabled |
> | arm | >= 5.8 [[4]](#arm-5-8) | exec / non-exec* |  | enabled |
> | arm | >= 5.8 [[4]](#arm-5-8) | missing |  | disabled |
> | mips | < 5.18 [[5]](#mips-5-17) | non-exec* |  | enabled |
> | mips | < 5.18 [[5]](#mips-5-17) | exec / missing |  | disabled |
> | mips | >= 5.18 [[6]](#mips-5-18) | exec / non-exec* |  | enabled |
> | mips | >= 5.18 [[6]](#mips-5-18) | missing |  | disabled |
> | powerpc | [[7]](#powerpc) | non-exec / exec |  | enabled |
> | powerpc | [[7]](#powerpc) | missing |  | disabled |
> | powerpc64 | [[7]](#powerpc) | exec / non-exec / missing |  | enabled |
> | ia64 | [[8]](#ia64) | non-exec |  | enabled |
> | ia64 | [[8]](#ia64) | exec / missing | e_flags & EF_IA_64_LINUX_EXECUTABLE_STACK == 0 | enabled |
> | ia64 | [[8]](#ia64) | exec / missing | e_flags & EF_IA_64_LINUX_EXECUTABLE_STACK != 0 | disabled |
> | the rest | [[9]](#the-rest) | exec / non-exec / missing |  | enabled |
>
> \* Hardware limitations are ignored.

If `READ_IMPLIES_EXEC` is set, then [all readable pages are executable](https://github.com/torvalds/linux/blob/v6.3/fs/binfmt_elf.c#L1008-L1009).

``` c
if (elf_read_implies_exec(loc->elf_ex, executable_stack))
    current->personality |= READ_IMPLIES_EXEC;
```

[[1](#id5)] [source](https://github.com/torvalds/linux/blob/v5.7/arch/x86/include/asm/elf.h#L285-L286)

``` c
#define elf_read_implies_exec(ex, executable_stack) \
    (executable_stack != EXSTACK_DISABLE_X)
```

[[2](#id6)] [source](https://github.com/torvalds/linux/blob/v5.8/arch/x86/include/asm/elf.h#L305-L306)

``` c
#define elf_read_implies_exec(ex, executable_stack) \
    (mmap_is_ia32() && executable_stack == EXSTACK_DEFAULT)
```

[mmap_is_ia32()](https://github.com/torvalds/linux/blob/v5.8/arch/x86/include/asm/elf.h#L318-L321):

``` c
/*
 * True on X86_32 or when emulating IA32 on X86_64
 */
static inline int mmap_is_ia32(void)
```

[[3](#id9)] [source](https://github.com/torvalds/linux/blob/v5.7/arch/arm/kernel/elf.c#L85-L92)

``` c
int arm_elf_read_implies_exec(int executable_stack)
{
    if (executable_stack != EXSTACK_DISABLE_X)
        return 1;
    if (cpu_architecture() < CPU_ARCH_ARMv6)
        return 1;
    return 0;
}
```

[[4](#id10)] [source](https://github.com/torvalds/linux/blob/v5.8/arch/arm/kernel/elf.c#L104-L111)

``` c
int arm_elf_read_implies_exec(int executable_stack)
{
    if (executable_stack == EXSTACK_DEFAULT)
        return 1;
    if (cpu_architecture() < CPU_ARCH_ARMv6)
        return 1;
    return 0;
}
```

[[5](#id11)] [source](https://github.com/torvalds/linux/blob/v5.17/arch/mips/kernel/elf.c#L329-L342)

``` c
int mips_elf_read_implies_exec(void *elf_ex, int exstack)
{
    if (exstack != EXSTACK_DISABLE_X) {
        /* The binary doesn't request a non-executable stack */
        return 1;
    }
    if (!cpu_has_rixi) {
        /* The CPU doesn't support non-executable memory */
        return 1;
    }
    return 0;
}
```

[[6](#id12)] [source](https://github.com/torvalds/linux/blob/v5.18/arch/mips/kernel/elf.c#L329-L336)

``` c
int mips_elf_read_implies_exec(void *elf_ex, int exstack)
{
    /*
     * Set READ_IMPLIES_EXEC only on non-NX systems that
     * do not request a specific state via PT_GNU_STACK.
     */
    return (!cpu_has_rixi && exstack == EXSTACK_DEFAULT);
}
```

[[7](#id13)] [source](https://github.com/torvalds/linux/blob/v6.3/arch/powerpc/include/asm/elf.h#L82-L108)

``` c
#ifdef __powerpc64__
/* stripped */
# define elf_read_implies_exec(ex, exec_stk) (is_32bit_task() ? \
        (exec_stk == EXSTACK_DEFAULT) : 0)
#else
# define elf_read_implies_exec(ex, exec_stk) (exec_stk == EXSTACK_DEFAULT)
#endif /* __powerpc64__ */
```

[[8](#id15)] [source](https://github.com/torvalds/linux/blob/v6.3/arch/ia64/include/asm/elf.h#L203-L204)

``` c
#define elf_read_implies_exec(ex, executable_stack)                                 \
    ((executable_stack!=EXSTACK_DISABLE_X) && ((ex).e_flags & EF_IA_64_LINUX_EXECUTABLE_STACK) != 0)
```

[EF_IA_64_LINUX_EXECUTABLE_STACK](https://github.com/torvalds/linux/blob/v6.3/arch/ia64/include/asm/elf.h#L33):

``` c
#define EF_IA_64_LINUX_EXECUTABLE_STACK     0x1     /* is stack (& heap) executable by default? */
```

[[9](#id16)] [source](https://github.com/torvalds/linux/blob/v6.3/include/linux/elf.h#L13)

``` c
# define elf_read_implies_exec(ex, have_pt_gnu_stack)       0
```

**Type:** [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### `path = '/path/to/the/file'` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py)

Path to the file

**Type:** [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### `property relro` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L1691-L1757)

Whether the current binary uses RELRO protections.

This requires both presence of the dynamic tag `DT_BIND_NOW`, and a `GNU_RELRO` program header.

The [ELF Specification](https://refspecs.linuxbase.org/elf/elf.pdf) describes how the linker should resolve symbols immediately, as soon as a binary is loaded. This can be emulated with the `LD_BIND_NOW=1` environment variable.

> `DT_BIND_NOW`
>
> If present in a shared object or executable, this entry instructs the dynamic linker to process all relocations for the object containing this entry before transferring control to the program. The presence of this entry takes precedence over a directive to use lazy binding for this object when specified through the environment or via `dlopen(BA_LIB)`.
>
> ([page 81](https://refspecs.linuxbase.org/elf/elf.pdf#page=81))

Separately, an extension to the GNU linker allows a binary to specify a [PT_GNU_RELRO](https://refspecs.linuxbase.org/LSB_3.1.1/LSB-Core-generic/LSB-Core-generic.html#PROGHEADER) program header, which describes the *region of memory which is to be made read-only after relocations are complete.*

Finally, a new-ish extension which doesn’t seem to have a canonical source of documentation is [DF_BIND_NOW](https://refspecs.linuxbase.org/elf/gabi4+/ch5.dynamic.html#df_bind_now), which has supposedly superceded `DT_BIND_NOW`.

> `DF_BIND_NOW`
>
> If set in a shared object or executable, this flag instructs the dynamic linker to process all relocations for the object containing this entry before transferring control to the program. The presence of this entry takes precedence over a directive to use lazy binding for this object when specified through the environment or via `dlopen(BA_LIB)`.

``` python
>>> path = pwnlib.data.elf.relro.path
>>> for test in glob(os.path.join(path, 'test-*')):
...     e = ELF(test)
...     expected = os.path.basename(test).split('-')[2]
...     actual = str(e.relro).lower()
...     assert actual == expected
```

**Type:** [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

## `class pwnlib.elf.elf.dotdict` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/elf/elf.py#L141-L177)

Wrapper to allow dotted access to dictionary elements.

Is a real [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) object, but also serves up keys as attributes when reading attributes.

Supports recursive instantiation for keys which contain dots.

**Example**

``` python
>>> x = pwnlib.elf.elf.dotdict()
>>> isinstance(x, dict)
True
>>> x['foo'] = 3
>>> x.foo
3
>>> x['bar.baz'] = 4
>>> x.bar.baz
4
```
