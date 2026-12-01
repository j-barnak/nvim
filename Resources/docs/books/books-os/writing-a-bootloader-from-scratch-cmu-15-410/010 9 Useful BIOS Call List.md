# 9 Useful BIOS Call List

The following is a list of BIOS calls you may find useful in programming your bootloader. Your bootloader is not obligated to use all of these calls, and may use calls not found in this particular list. However, if you’re unsure of which BIOS call to use to achieve a certain task, this list may provide some guidance.

|  |  |
|---|---|
| Call | Description |
| INT 0x10, %AH=0x00 | Set Video Mode |
| INT 0x10, %AH=0x03 | Read Cursor Position |
| INT 0x10, %AH=0x0e | Write Teletype to Active Page |
| INT 0x10, %AH=0x13 | Write String |
| INT 0x12 | Get Lower Memory Size |
| INT 0x13, %AH=0x00 | Reset Disk System (FDC) |
| INT 0x13, %AH=0x02 | Read Sectors |
| INT 0x15, %AH=0x24 | A20 Gate Support |
| INT 0x15, %AX=0xe801 | Get Upper Memory Size (EISA) |
| INT 0x18 | Start BASIC |

The above BIOS calls are fully documented (argument registers, return codes, etc) in [[5]](013%2012%20Frequently%20Asked%20Questions.md#ref-5), except *Write String* which is documented in [[7]](013%2012%20Frequently%20Asked%20Questions.md#ref-7), *Get Upper Memory Size (EISA)* which is documented in [[1]](013%2012%20Frequently%20Asked%20Questions.md#ref-1), and *Start BASIC*. The *Start BASIC* call takes no arguments and starts the ROM BASIC interpreter[^4] (this call is not supported by Simics).

[^4]: Only on machines that contain BASIC in ROM, which is very few. Most BIOSes displays a `BOOT FAILURE` message with an option to reboot the machine (often after clearing the screen of any useful diagnostic output).
