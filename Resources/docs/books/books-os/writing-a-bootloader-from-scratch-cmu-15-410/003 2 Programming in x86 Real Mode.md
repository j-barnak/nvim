# 2 Programming in x86 Real Mode

The original IBM PC (model 5150) utilized an Intel 8088 CPU with a single operating “mode,” which has been retained for software backwards compatibility in later processors. This primeval 8086-compatible operating mode is now known as real address mode (or real mode), and contrasts with protected mode which has been used thus far in this course.

All descendants of the original IBM PC boot in real mode, and it is often the duty of the bootloader to enter protected mode and transfer control over to the kernel. In addition, bootloaders often rely on services provided by the PC BIOS, most of which are available only while in real mode. Fortunately programming in real mode is similar to programming in protected mode without paging, except for a few key differences.

## 2.1 Default Operand Size

In order to emulate an 8086 processor with 16-bit registers, real mode instructions default to a 16-bit operand size. This means that all memory accesses use 16-bit offsets, and the %EIP and %ESP registers may contain only 16-bit values. Registers are generally referred to by their word-size counterparts (%AX, %BX, %CX, %DX, %SI, %DI, %BP, and %SP). Finally, some instructions have different semantics in real mode than in 32-bit protected mode (i.e., `PUSHA` which, in real mode, pushes only the lower 16 bits of each register on the stack). Here is an illustration of a 32-bit register (%EAX) with its word-size (16-bit) and byte-size (8-bit) counterparts:

![Figure](media/writing-a-bootloader-from-scratch-cmu-15-410-p003-125-156.png)

It is possible to use 32-bit (register & immediate) operands while in real mode. While real mode code is typically written with 16-bit operands “by default,” there is at least one place in the bootloader code where you may wish to use a 32-bit register for arithmetic computation. When using a 32-bit operand instruction (e.g., `ADDL %EAX, %EBX` instead of `ADDW %AX, %BX`) the assembler will properly emit 32-bit code.

While 32-bit register & immediate operands are allowed in real mode, 32-bit memory accesses are not allowed as each memory segment has a 64 kB limit, as is explained below.

## 2.2 Real Mode Segmentation

The 8086 processor was designed to support a 20-bit (1 MB, 1 megabyte) address space. Since the 8086 consists of only 16-bit registers, all memory accesses support only 16-bit operands. Thus, real mode uses segmentation in order to address the entire 20-bit address space.

Segmentation in real mode is quite unlike segmentation is protected mode. In real mode, the segment registers contain a segment base address that is shifted left by 4 bits and *added to* a 16-bit offset to form a 20-bit linear (and physical) address. This is perhaps best explained by example:

```
movw    $0x1234, %ax
movw    %ax, %ds

movw    $0x5678, %bx

# The following instruction is the same as "movw $0x1337, (%bx)".
movw    $0x1337, %ds:(%bx)  # Places 0x1337 into memory word 0x179b8.

# Segment Base: %ds << 4:   12340
# Offset:       %bx:      +  5678
#                         -------
# Linear Address:           179b8
```

and by illustration:

|  |  |
|---|---|
| Segment Base (%ds): | `1234` |
| Offset (%bx): `+` | `5678` |
| Linear Address: | `179B8` |

As an alternative to specifying the computed linear address, many texts refer to real mode memory addresses using a segment:offset pair notation. For example, the above linear address (0x179b8) can be written as the segment:offset pair 1234:5678.

As twelve bits of the segment base and the offset address overlap, it is possible to represent any (< 1 MB) linear address in real mode by many segment/offset combinations (e.g., 3000:1337 and 3123:0107 both equal 0x31337).

Since segment registers contain segment base addresses, and not protected mode segment selectors, real mode does not use the Local Descriptor Table nor the Global Descriptor Table.

## 2.3 Physical Memory Layout

The PC address space is primarily divided into two major sections. The first section is the lower 1 MB that corresponds to the entire 20-bit address space of the original IBM PC and is fully addressable in real mode. The second section is the memory above the first 1 MB known as “high” (or “extended”) memory that was first featured on the IBM PC AT and is addressable only in protected mode.[^1]

Since lower memory corresponds to the entire address space of the original IBM PC, lower memory itself is divided into subsections. Historically, the first 640 kB of lower memory was backed by RAM, and most of it was made available to the operating system and user programs.[^2] In contrast, the last 384 kB of lower memory was not backed by RAM, but rather reserved for video memory, memory mapped I/O, and the BIOS ROM. In real mode, this reserved area appears at the top of the real mode address space. However in protected mode, the reserved area forms a memory hole between 640 kB and 1 MB that must not be disturbed (except for video memory) by either the bootloader or the operating system.

While the first 640 kB of lower memory is backed by RAM, the BIOS reserves the first 1.25 kB and the last 1 kB for its own use. Since the Pebbles kernel does not use any memory below 1 MB, the remainder of the unreserved lower memory space is available for use by your bootloader.

The following memory map summarizes the entire physical memory address space that Simics makes available to your bootloader and kernel. The address range marked “Bootloader Memory” corresponds to the memory available exclusively for your bootloader’s use.

![Figure](media/writing-a-bootloader-from-scratch-cmu-15-410-p005-157-194.png)

Bootloader & kernel physical memory map.

## 2.4 Real Mode Interrupts

In protected mode, interrupts are identified by interrupt gate & task gate entries in an Interrupt Descriptor Table (IDT). In real mode, an Interrupt Vector Table (IVT) is used instead of the IDT. The IVT serves the same purpose as the IDT, but it uses a different format. As you will not be writing interrupt handlers for this project (they are already installed by the BIOS) it is not necessary to know the details of the IVT. However, you should be aware that the table is located at address 0x0 in memory. Thus, the first 1.25 kB of memory should be considered as reserved and not used by your bootloader.

[^1]: Actually, the first 64 kB of high memory is also addressable in real mode due to real mode’s odd segmentation mechanism. This fact lead to an incompatibility with the original IBM PC which resulted in the A20 gate hack (see Section [6.6](007%206%20Bootloader%3A%20Details.md#section-6.6)).
[^2]: “640k ought to be enough for anybody”—Bill Gates, 1981.
