# 8 Bootloader Memory Map

It is suggested that your bootloader implement the following memory map:

Linear Address Item `100000` Top of memory hole `0F0000` Video memory, MMIO, BIOS `0A0000` Bottom of memory hole `090000` kernel preload (end: 0x9f000) `010000` :

`00F000` kernel preload (start: 0xf000) `00E000` Protected mode stack (top: 0xf000) `00D000` :

`00C000` Disk buffer (end: 0xc7ff)

```
00B000             :
00A000             :
009000             :
```

`008000` Disk buffer (start: 0x8000) `007000` boot0 (0x7c00–0x7dff) `006000` Real mode stack (top: 0x7000)

```
005000             :
004000
```

`003000` boot1 (end: 0x31ff) `002000` :

`001000` boot1 (start: 0x1000) `000000` Reserved (real mode IVT, BIOS data)

If you choose not to implement this exact memory map, you still must load boot1 in the indicated location, and must be able to load a kernel of the indicated size.
