> **WAIT! Have you read [Getting Started](https://wiki.osdev.org/Getting_Started), [Beginner Mistakes](https://wiki.osdev.org/Beginner_Mistakes), and some of the related [OS theory](https://wiki.osdev.org/Category:OS_theory)?**

| Difficulty level |
|------------------|
| Beginner         |

In this tutorial you will write a simple kernel for [32-bit x86](https://wiki.osdev.org/IA32_Architecture_Family) and boot it. This is the first step in creating your own operating system. This tutorial serves as an example of how to create a minimal system, but not as an example of how to properly structure your project. These instructions are community reviewed and follow the current recommendations for good reasons. Beware of the many other tutorials available online as they do not follow modern advice and were written by the inexperienced.

You are about to begin development of a new operating system. Perhaps one day, your new operating system can be developed under itself. This is a process known as bootstrapping or going self-hosted. Today, you will simply set up a system that can compile your new operating system from an existing operating system. This process is known as [cross-compiling](https://wiki.osdev.org/Why_do_I_need_a_Cross_Compiler%3F) and it is the first step in operating systems development.

This tutorial uses existing technology to get you started and straight into [kernel](https://wiki.osdev.org/Kernel) development, rather than developing your own [programming language](https://wiki.osdev.org/Languages), your own [compiler](https://wiki.osdev.org/Compiler), and your own [bootloader](https://wiki.osdev.org/Bootloader). In this tutorial, you will use:

- The [GNU Linker](https://wiki.osdev.org/LD) from [Binutils](https://wiki.osdev.org/Binutils) to link your [object files](https://wiki.osdev.org/Object_File) into the final kernel.
- The [GNU Assembler](https://wiki.osdev.org/GAS) from [Binutils](https://wiki.osdev.org/Binutils) (or optionally [NASM](https://wiki.osdev.org/NASM)) to [assemble instructions](https://wiki.osdev.org/Assembly) into object files containing machine code.
- The [GNU Compiler Collection](https://wiki.osdev.org/GCC) to compile your high level code into assembly.
- The [C](https://wiki.osdev.org/C) programming language (or optionally [C++](https://wiki.osdev.org/C%2B%2B)) to write the high level parts of your [kernel](https://wiki.osdev.org/Kernel).
- The [GRUB](https://wiki.osdev.org/GRUB) bootloader to [bootload](https://wiki.osdev.org/Bootloader) your kernel using the [Multiboot](https://wiki.osdev.org/Multiboot) boot protocol that loads us into 32-bit protected mode with [paging](https://wiki.osdev.org/Paging) disabled.
- The [ELF](https://wiki.osdev.org/ELF) as the [executable format](https://wiki.osdev.org/Executable_Formats) that gives us control of where and how the kernel is loaded.

This article assumes you are using a Unix-like operating system such as Linux which supports operating systems development well. Windows users should be able to complete it from a [WSL](https://wiki.osdev.org/WSL), [MinGW](https://wiki.osdev.org/MinGW), or [Cygwin](https://wiki.osdev.org/Cygwin) environment.

Succeeding at operating systems development requires becoming an expert, having patience, and reading all the instructions very carefully. You need to read everything in this article before proceeding. If you run into problems, you need to reread the article even more carefully and then do it thrice more for good measure. If you still have issues, the OSDev community is experienced and will gladly help at the [forums](http://forum.osdev.org) or on [IRC](https://wiki.osdev.org/Chat).

## Building a Cross-Compiler

*Main article: [GCC Cross-Compiler](https://wiki.osdev.org/GCC_Cross-Compiler), [Why do I need a Cross Compiler?](https://wiki.osdev.org/Why_do_I_need_a_Cross_Compiler%3F)*

The first thing you should do is set up a [GCC Cross-Compiler](https://wiki.osdev.org/GCC_Cross-Compiler) for **i686-elf**. You have not yet modified your compiler to know about the existence of your operating system, so you will use a generic target called i686-elf, which provides you with a toolchain targeting the System V ABI. This setting is well tested and understood by the osdev community and will allow you to easily set up a bootable kernel using GRUB and Multiboot. (Note that if you are already using an ELF platform, such as Linux, you may already have a GCC that produces ELF programs. This is not suitable for osdev work, as this compiler will produce programs for Linux, and your operating system is **not** Linux, no matter how similar it is. You will certainly run into trouble if you don't use a cross-compiler.)

You will *not* be able to correctly compile your operating system without a cross-compiler.

You will *not* be able to correctly complete this tutorial with a x86_64-elf cross-compiler, as GRUB is only able to load 32-bit multiboot kernels. If this is your first operating system project, you should do a 32-bit kernel first. If you use a x86_64 compiler instead and somehow bypass the later sanity check, you will end up with a kernel that GRUB doesn't know how to boot.

## Booting the Operating System

To start the operating system, an existing piece of software will be needed to load it. This is called the bootloader and in this tutorial you will be using [GRUB](https://wiki.osdev.org/GRUB). Writing your own bootloader is an advanced subject, but it is commonly done. We'll later configure the bootloader, but the operating system needs to handle when the bootloader passes control to it. The kernel is passed a very minimal environment, in which the stack is not set up yet, virtual memory is not yet enabled, hardware is not initialized, and so on.

The first task you will deal with is how the bootloader starts the kernel. OSDevers are lucky because there exists a Multiboot Standard, which describes an easy interface between the bootloader and the operating system kernel. It works by putting a few magic values in some global variables (known as a multiboot header), which is searched for by the bootloader. When it sees these values, it recognizes the kernel as multiboot compatible and it knows how to load us, and it can even forward us important information such as memory maps, but you won't need that yet.

Since there is no stack yet and you need to make sure the global variables are set correctly, you will do this in assembly.

### Bootstrap Assembly

*Alternatively, you can use [NASM](https://wiki.osdev.org/Bare_Bones_with_NASM) as your assembler.*

You will now create a file called boot.s and discuss its contents. In this example, you are using the GNU assembler, which is part of the cross-compiler toolchain you built earlier. This assembler integrates very well with the rest of the GNU toolchain.

The very most important piece to create is the multiboot header, as it must be very early in the kernel binary, or the bootloader will fail to recognize us.

``` text
/* Declare constants for the multiboot header. */
.set ALIGN,    1<<0             /* align loaded modules on page boundaries */
.set MEMINFO,  1<<1             /* provide memory map */
.set FLAGS,    ALIGN | MEMINFO  /* this is the Multiboot 'flag' field */
.set MAGIC,    0x1BADB002       /* 'magic number' lets bootloader find the header */
.set CHECKSUM, -(MAGIC + FLAGS) /* checksum of above, to prove we are multiboot */

/* 
Declare a multiboot header that marks the program as a kernel. These are magic
values that are documented in the multiboot standard. The bootloader will
search for this signature in the first 8 KiB of the kernel file, aligned at a
32-bit boundary. The signature is in its own section so the header can be
forced to be within the first 8 KiB of the kernel file.
*/
.section .multiboot
.align 4
```

You can then assemble boot.s using:

``` bash
i686-elf-as boot.s -o boot.o
```

## Linking the Kernel

You can now assemble boot.s and compile kernel.c. This produces two object files that each contain part of the kernel. To create the full and final kernel you will have to link these object files into the final kernel program, usable by the bootloader. When developing user-space programs, your toolchain ships with default scripts for linking such programs. However, these are unsuitable for kernel development and you need to provide your own customized linker script. Save the following in linker.ld:

``` c
/* The bootloader will look at this image and start execution at the symbol
   designated as the entry point. */
ENTRY(_start)

/* Tell where the various sections of the object files will be put in the final
   kernel image. */
SECTIONS
{
	/* It used to be universally recommended to use 1M as a start offset,
	   as it was effectively guaranteed to be available under BIOS systems.
	   However, UEFI has made things more complicated, and experimental data
	   strongly suggests that 2M is a safer place to load. In 2016, a new
	   feature was introduced to the multiboot2 spec to inform bootloaders
	   that a kernel can be loaded anywhere within a range of addresses and
	   will be able to relocate itself to run from such a loader-selected
	   address, in order to give the loader freedom in selecting a span of
	   memory which is verified to be available by the firmware, in order to
	   work around this issue. This does not use that feature, so 2M was
	   chosen as a safer option than the traditional 1M. */
	. = 2M;

	/* First put the multiboot header, as it is required to be put very early
	   in the image or the bootloader won't recognize the file format.
	   Next we'll put the .text section. */
	.text BLOCK(4K) : ALIGN(4K)
	{
		*(.multiboot)
		*(.text)
	}

	/* Read-only data. */
	.rodata BLOCK(4K) : ALIGN(4K)
	{
		*(.rodata)
	}

	/* Read-write data (initialized) */
	.data BLOCK(4K) : ALIGN(4K)
	{
		*(.data)
	}

	/* Read-write data (uninitialized) and stack */
	.bss BLOCK(4K) : ALIGN(4K)
	{
		*(COMMON)
		*(.bss)
	}

	/* The compiler may produce other sections, by default it will put them in
	   a segment with the same name. Simply add stuff here as needed. */
}
```

With these components you can now actually build the final kernel. We use the compiler as the linker as it allows it greater control over the link process. Note that if your kernel is written in C++, you should use the C++ compiler instead.

You can then link your kernel using:

``` bash
i686-elf-gcc -T linker.ld -o myos.bin -ffreestanding -O2 -nostdlib boot.o kernel.o -lgcc
```

## Booting the Kernel

In a few moments, you will see your kernel in action.

### Building a bootable cdrom image

You can easily create a bootable CD-ROM image containing the GRUB bootloader and your kernel using the program `grub-mkrescue`. You may need to install the GRUB utility programs and the program `xorriso` (version 0.5.6 or higher). First you should create a file called grub.cfg containing the contents:

``` c
menuentry "myos" {
	multiboot /boot/myos.bin
}
```

Note that the braces must be placed as shown here. You can now create a bootable image of your operating system by typing these commands:

``` bash
mkdir -p isodir/boot/grub
cp myos.bin isodir/boot/myos.bin
cp grub.cfg isodir/boot/grub/grub.cfg
grub-mkrescue -o myos.iso isodir
```

Congratulations! You have now created a file called myos.iso that contains your Hello World operating system. If you don't have the program `grub-mkrescue` installed, now is a good time to install GRUB. It should already be installed on Linux systems. Windows users will likely want to use a Cygwin variant if no native grub-mkrescue program is available.

**Warning:** GNU GRUB, the bootloader used by `grub-mkrescue`, is licensed under the GNU General Public License. Your iso file contains copyrighted material under that license and redistributing it in violation of the GPL constitutes copyright infringement. The GPL requires you publish the source code corresponding to the bootloader. You need to get the exact source package corresponding to the GRUB package you have installed from your distribution, at the time `grub-mkrescue` is invoked (as distro packages are occasionally updated). You then need to publish that source code along with your ISO to satisfy the GPL. Alternative, you can build GRUB from source code yourself. Extract it somewhere, then build GRUB from it, and install it in a isolated prefix in your PATH to ensure its `grub-mkrescue` program is used to produce your iso. You can then publish the official GRUB tarball along with your OS release. You're not required to publish the source code of your OS at all, only the code for the bootloader that's inside the iso.

### Calling Global Constructors

*Main article:* [Calling Global Constructors](https://wiki.osdev.org/Calling_Global_Constructors)

This tutorial showed a small example of how to create a minimal environment for C and C++ kernels. Unfortunately, you don't have everything set up yet. For instance, C++ with global objects will not have their constructors called because you never do it. The compiler uses a special mechanism for performing tasks at program initialization time through the `crt*.o` objects, which may be valuable even for C programmers. If you combine the `crt*.o` files correctly, you will create an `_init` function that invokes all the program initialization tasks. Your boot.o object file can then invoke `_init` before calling `kernel_main`.

## Frequently Asked Questions

**Why the Multiboot header? Wouldn't a pure [ELF](https://wiki.osdev.org/ELF) file be loadable by GRUB anyway?**  
GRUB is capable of loading a variety of formats. However, in this tutorial we are creating a Multiboot compliant kernel that could be loaded by any other compliant bootloader. To achieve this, the multiboot header is mandatory.

**Is the AOUT kludge required for my kernel?**  
The AOUT kludge is not necessary for kernels in ELF format: a multiboot-compliant loader will recognize an ELF executable as such and use the program header to load things in their proper place. You can provide an AOUT kludge with your ELF kernel, in which case the headers of the ELF file are ignored. With any other format, such as AOUT, COFF or PE kernels, the AOUT kludge it is required, however.

**Can the Multiboot header be anywhere in the kernel file, or does it have to be in a specific offset?**  
The Multiboot header must be in the first 8kb of the kernel file and must be aligned to a 32-bit (4 byte) boundary for GRUB to find it. You can ensure that this is the case by putting the header in its own source code file and passing that as the first object file to LD.

**Will GRUB wipe the BSS section before loading the kernel?**  
Yes. For ELF kernels, the .bss section is automatically identified and cleared (despite the Multiboot specification being a bit vague about it). For other formats, if you ask it politely to do so, that is if you use the 'address override' information from the Multiboot header (flag #16) and give a non-zero value to the bss_end_addr field. Note that using "address override" with an ELF kernel will disable the default behavior and do what is described by the "address override" header instead.

**What is the state of registers/memory/etc. when GRUB calls my kernel?**  
GRUB is an implementation of the Multiboot specification. Anything not specified there is "undefined behavior", which should ring a bell (not only) with C/C++ programmers... Better check the Machine State section of Multiboot documentation, and assume nothing else.

**I still get `Error 13: Invalid or unsupported executable format from GRUB`...**  
Chances are the Multiboot header is missing from the final executable, or it is not at the right location.

If you are using some other format than ELF (such as PE), you should specify the AOUT kludge in the Multiboot header. The `grub-file` program describe aboveand "objdump -h" should give you more hints about what is going on.

It may also happen if you use an ELF object file instead of an executable (e.g. you have an ELF file with unresolved symbols or unfixable relocations). Try to link your ELF file to a binary executable to get more accurate error messages.

A common problem when your kernel size increases, is that the Multiboot header does no longer appear at the start of the output binary. The common solutions is to put the Multiboot header in a separate section and make sure that section is first in the output binary, or to include the Multiboot header itself in the linker script.

**I get `Boot failed: Could not read from CD-ROM (code 0009)` when trying to boot the iso image in QEMU**  
If your development system is booted from EFI it may be that you don't have the PC-BIOS version of the grub binaries installed anywhere. If you install them then grub-mkrescue will by default produce a hybrid ISO that will work in QEMU. On Ubuntu this can be achieved with: **apt-get install grub-pc-bin**.

## See Also

### Articles

- [Books](https://wiki.osdev.org/Books)
- [Limine Bare Bones](https://wiki.osdev.org/Limine_Bare_Bones)
- [BOOTBOOT](https://wiki.osdev.org/BOOTBOOT)

### External Links

- [Limine Boot Protocol Specification](https://github.com/limine-bootloader/limine/blob/trunk/PROTOCOL.md)
- [Multiboot Specification](https://www.gnu.org/software/grub/manual/multiboot/multiboot.html)
- [Multiboot2 Specification](https://www.gnu.org/software/grub/manual/multiboot2/multiboot.html)
- [BOOTBOOT Specification](https://gitlab.com/bztsrc/bootboot/raw/master/bootboot_spec_1st_ed.pdf)
- [The POSIX Standard](https://pubs.opengroup.org/onlinepubs/9699919799/)
