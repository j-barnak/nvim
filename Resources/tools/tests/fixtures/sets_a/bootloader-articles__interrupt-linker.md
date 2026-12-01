This is the second post in our [Zero to main() series](https://interrupt.memfault.com/tag/zero-to-main).

[Last time](https://interrupt.memfault.com/blog/zero-to-main-1), we talked about bootstrapping a C environment on an MCU before invoking our `main` function. One thing we took for granted was the fact that functions and data end up in the right place in our binary. Today, we’re going to dig into how that happens by learning about memory regions and linker scripts.

You may remember the following things happening auto-magically:

1.  We used variables like `&_ebss`, `&_sdata`, …etc. to know where each of our sections was placed in flash and to define where some needed to go in RAM.
2.  A pointer to our `ResetHandler` was found at address 0x00000004 for the MCU to find.

While these things are true for many projects, they are held together at best by convention, at worst by generations of copy/paste engineering. You’ll find some MCUs have different memory maps, some startup scripts name those variables differently, and some programs have more or less segments.

Since they are not standardized, those things need to be specified somewhere in our project. In the case of projects linked with a Unix-`ld`-like tool, that somewhere is the linker script.

Once again, we will use our simple “minimal” program, available [on Github](https://github.com/memfault/zero-to-main/blob/master/minimal).

## Brief Primer on Linking

## Memory Layout

In order to allocate program space, the linker needs to know how much memory is available, and at what addresses that memory exists. This is what the `MEMORY` definition in the linker script is for.

The syntax for MEMORY is defined in the [binutils docs](https://sourceware.org/binutils/docs/ld/MEMORY.html#MEMORY) and is as follow:

``` plaintext
MEMORY
  {
    name [(attr)] : ORIGIN = origin, LENGTH = len
    …
  }
```

Where

- `name` is a name you want to use for this region. Names do not carry meaning, so you’re free to use anything you want. You’ll often find “flash”, and “ram” as region names.
- `(attr)` are optional attributes for the region, like whether it’s writable (`w`), readable (`r`), or executable (`x`). Flash memory is usually `(rx)`, while ram is `rwx`. Marking a region as non-writable does not magically make it write protected: these attributes are meant to describe the properties of the memory, not set it.
- `origin` is the start address of the memory region.
- `len` is the size of the memory region, in bytes.

The memory map for the SAMD21G18 chip we’ve got on our board can be found in its [datasheet](http://ww1.microchip.com/downloads/en/DeviceDoc/SAMD21-Family-DataSheet-DS40001882D.pdf) in table 10-1, reproduced below.

**SAMD21G18 Memory Map**

| Memory         | Start Address | Size       |
|----------------|---------------|------------|
| Internal Flash | 0x00000000    | 256 Kbytes |
| Internal SRAM  | 0x20000000    | 32 Kbytes  |

Transcribed into a `MEMORY` definition, this gives us:

``` plaintext
MEMORY
{
  rom      (rx)  : ORIGIN = 0x00000000, LENGTH = 0x00040000
  ram      (rwx) : ORIGIN = 0x20000000, LENGTH = 0x00008000
}
```

### `.text` Section

Let’s start by adding our `.text` section. We want that section in ROM. The syntax is simple:

``` plaintext
SECTIONS
{
    .text :
    {

    } > rom
}
```

This defines a section named `.text`, and adds it to the ROM. We now need to tell the linker what to put in that section. This is accomplished by listing all of the sections from our input object files we want in `.text`.

To find out what sections are in our object file, we can once again use `objdump`:

``` plaintext
$ arm-none-eabi-objdump -h
build/objs/a/b/c/minimal.o:     file format elf32-littlearm

Sections:
Idx Name          Size      VMA       LMA       File off  Algn
  0 .text         00000000  00000000  00000000  00000034  2**1
                  CONTENTS, ALLOC, LOAD, READONLY, CODE
  1 .data         00000000  00000000  00000000  00000034  2**0
                  CONTENTS, ALLOC, LOAD, DATA
  2 .bss          00000000  00000000  00000000  00000034  2**0
                  ALLOC
  3 .bss.cpu_irq_critical_section_counter 00000004  00000000  00000000  00000034
2**2
                  ALLOC
  4 .bss.cpu_irq_prev_interrupt_state 00000001  00000000  00000000  00000034
2**0
                  ALLOC
  5 .text.system_pinmux_get_group_from_gpio_pin 0000005c  00000000  00000000
00000034  2**2
                  CONTENTS, ALLOC, LOAD, READONLY, CODE
  6 .text.port_get_group_from_gpio_pin 00000020  00000000  00000000  00000090
2**1
                  CONTENTS, ALLOC, LOAD, RELOC, READONLY, CODE
  7 .text.port_get_config_defaults 00000022  00000000  00000000  000000b0  2**1
                  CONTENTS, ALLOC, LOAD, READONLY, CODE
  8 .text.port_pin_set_output_level 0000004e  00000000  00000000  000000d2  2**1
                  CONTENTS, ALLOC, LOAD, RELOC, READONLY, CODE
  9 .text.port_pin_toggle_output_level 00000038  00000000  00000000  00000120
2**1
                  CONTENTS, ALLOC, LOAD, RELOC, READONLY, CODE
 10 .text.set_output 00000040  00000000  00000000  00000158  2**1
                  CONTENTS, ALLOC, LOAD, RELOC, READONLY, CODE
 11 .text.main    0000002c  00000000  00000000  00000198  2**2
                  CONTENTS, ALLOC, LOAD, RELOC, READONLY, CODE
```

We see that each of our symbol has a section. This is due to the fact that we compiled our firmware with the `-ffunction-sections` and `-fdata-sections` flags. Had we not included them, the compiler would have been free to merge several functions into a single `text.<some identifier>` section.

To put all of our functions in the `.text` section in our linker script, we use the following syntax: `<filename>(<section>)`, where `filename` is the name of the input files whose symbols we want to include, and `section` is the name of the input sections. Since we want all `.text...` sections in all files, we use the wildcard `*`:

``` plaintext
.text :
{
    KEEP(*(.vector*))
    *(.text*)
} > rom
```

Note the `.vector` input section, which contains functions we want to keep at the very start of our `.text` section. This is so the `Reset_Handler` is where the MCU expects it to be. We’ll talk more about the vector table in a future post.

Dumping our elf file, we now see all of our functions (but no data)!

``` terminal
$ arm-none-eabi-objdump -t build/minimal.elf

build/minimal.elf:     file format elf32-littlearm

SYMBOL TABLE:
00000000 l    d  .text  00000000 .text
...
00000000 l    df *ABS*  00000000 minimal.c
00000000 l     F .text  0000005c system_pinmux_get_group_from_gpio_pin
0000005c l     F .text  00000020 port_get_group_from_gpio_pin
0000007c l     F .text  00000022 port_get_config_defaults
0000009e l     F .text  0000004e port_pin_set_output_level
000000ec l     F .text  00000038 port_pin_toggle_output_level
00000124 l     F .text  00000040 set_output
00000000 l    df *ABS*  00000000 port.c
00000190 l     F .text  00000028 system_pinmux_get_config_defaults
00000000 l    df *ABS*  00000000 pinmux.c
00000208 l     F .text  0000005c system_pinmux_get_group_from_gpio_pin
00000264 l     F .text  00000110 _system_pinmux_config
00000164 g     F .text  0000002c main
000001b8 g     F .text  0000004e port_pin_set_config
00000374 g     F .text  00000040 system_pinmux_pin_set_config
...
```

## Variables

In the first post, our `ResetHandler` relied on seemingly magic variables to know the address of each of our sections of memory. It turns out, those variable came

In order to make section addresses available to code, the linker is able to generate symbols and add them to the program.

You can find the syntax in the [linker documentation](https://sourceware.org/binutils/docs/ld/Simple-Assignments.html#Simple-Assignments), it looks exactly like a C assignment: `symbol = expression;`

Here, we need:

1.  `_etext` the end of the code in `.text` section in flash.
2.  `_sdata` the start of the `.data` section in RAM
3.  `_edata` the end of the `.data` section in RAM
4.  `_sbss` the start of the `.bss` section in RAM
5.  `_ebss` the end of the `.bss` section in RAM

They are all relatively straightforward: we can assign our symbols to the value of the location counter (`.`) at the start and at the end of each section definition.

The code is below:

``` plaintext
    .text :
    {
        KEEP(*(.vectors .vectors.*))
        *(.text.*)
        *(.rodata.*)
        _etext = .;
    } > rom

    .bss (NOLOAD) :
    {
        _sbss = . ;
        *(.bss .bss.*)
        *(COMMON)
        _ebss = . ;
    } > ram

    .data :
    {
        _sdata = .;
        *(.data*);
        _edata = .;
    } > ram AT >rom
```

One quirk of these linker-provided symbols: you must use a reference to them, never the variable themselves. For example, the following gets us a pointer to the start of the `.data` section:

``` c
uint8_t *data_byte = &_sdata;
```

You can read more details about this in the [binutils docs](https://sourceware.org/binutils/docs/ld/Source-Code-Reference.html).

## Closing

I hope this post gave you confidence in writing your own linker scripts.

In my next post, we’ll talk about writing a bootloader to assist with loading and starting your application.

*EDIT: Post written!* - [Writing a Bootloader from Scratch](https://interrupt.memfault.com/blog/how-to-write-a-bootloader-from-scratch)

As with previous posts, code examples are available on Github in the [zero to main repository](https://github.com/memfault/zero-to-main)
