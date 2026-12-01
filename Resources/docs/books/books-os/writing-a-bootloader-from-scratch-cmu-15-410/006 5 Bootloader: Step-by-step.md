# 5 Bootloader: Step-by-step

This section presents a step-by-step outline of the bootloader stages and their respective tasks. The details of each task is covered in Section [6](007%206%20Bootloader%3A%20Details.md#section-6).

## 5.1 boot0

boot0 minimally must accomplish the following tasks:

1. Disable interrupts.
2. Canonicalize %CS:%EIP (see Section [6.1](007%206%20Bootloader%3A%20Details.md#section-6.1) below).
3. Load segment registers (%DS, %ES, %FS, %GS, %SS).
4. Set the stack pointer.
5. Enable interrupts.
6. Reset the floppy disk controller.
7. Read boot1 sectors from the floppy.
8. Jump to boot1 code.

Should any of the above steps fail, boot0 should fail as follows:

1. Notify the user of a failure condition.
2. Disable interrupts.
3. Permanently suspend progress in execution.

## 5.2 boot1

boot1 minimally must accomplish the following tasks:

1. Set the stack pointer.
2. Query the BIOS for the size of lower memory.
3. Query the BIOS for the size of upper memory.
4. Read kernel sectors from the floppy into lower memory.
5. Enable the A20 gate.
6. Disable interrupts.
7. Load the Global Descriptor Table.
8. Switch to protected mode.
9. Invoke the Multiboot loader.
10. Begin execution of the kernel.

Should any of the above steps fail, boot1 should fail as follows:

1. Notifying the user of a failure condition.
2. Disable interrupts (if not already disabled).
3. Permanently suspend progress in execution.

## 5.3 Multiboot Loader

The Multiboot loader must accomplish the following tasks:

1. Locate the Multiboot header in the preloaded kernel image.
2. Verify the Multiboot header & flags.
3. Load the kernel image into high memory.
4. Write the Multiboot information structure.
5. Return success or failure to boot1.
