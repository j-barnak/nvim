# 7 Boot Floppy Disk Layout

Your bootloader may assume that all boot floppies are 1.44 MB double-sided disks with 80 tracks (per head), 18 sectors per track, and 512 bytes per sector. All boot floppies for this project conform the following disk layout:

|  |  |  |  |  |
|---|---|---|---|---|
| C | H | S | Item |  |
| 0 | 0 | 1 | boot0 |  |
| 0 | 0 | 2 | boot1 | (start) |
| : | : | : |  | : |
| 0 | 0 | 18 | boot1 | (end) |
| 0 | 1 | 1 | (unused) |  |
| : | : | : |  | : |
| 0 | 1 | 18 | (unused) |  |
| 1 | 0 | 1 | kernel | (start) |
| : | : | : |  | : |
| 32 | 1 | 18 | kernel | (end) |
| 33 | 0 | 1 | (unused) |  |
| : | : | : |  | : |
| 79 | 1 | 18 | (unused) |  |

Here is a helpful illustration of the layout (there are also unused cylinders at the end (center) of the disk that are not represented):

![Figure](media/writing-a-bootloader-from-scratch-cmu-15-410-p014-418-57.png)

Due to this layout, the maximum size of boot0 is 512 bytes. The maximum size of boot1 is 8.5 kB, and the maximum size of the kernel is 576 kB. boot0 should load the entirety of the maximum amount of boot1, and boot1 should preload the entirety of the maximum amount of the kernel. If your boot1 is (< 8.5 kB) or if your kernel is (< 576 kB) some garbage sectors will also be loaded, but this simplifies boot0 and boot1 dramatically.

The portions of the boot floppy disk layout marked unused are considered unused with respect to the bootloader. It is possible that those portions of the disk may actually contain extra kernel data and be loaded by the kernel itself.
