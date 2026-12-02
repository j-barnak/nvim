# 11 Debugging our custom board

This section will cover how the previously defined emulated board can be used for debugging and vulnerability research. We use a test firmware to check that everything is working fine.

## 11.1 Testing UART and SPI communication

First, we write a small program designed to run on this board that will read the first 16 bytes of the external Flash memory, compile it and run it with QEMU (listing [55](011%2010%20Step%207%3A%20putting%20everything%20together.md#listing-55)).

We provide QEMU with a *flash.bin* binary file containing the content of Flash memory (starting with `Hello World !`) and emulate the firmware, which reads the first 16 bytes from the emulated Flash memory and return them on its main UART interface (*SERCOM0*). Everything works as expected as the SPI interface operates properly and the user can interact with the firmware’s UART interface through the terminal.

## 11.2 Debugging a firmware with GDB

QEMU can be started with a GDB server attached using the `-s` option that will open a GDB server on port 1234 allowing to debug the target CPU and memory. It can be combined with the `-S` option that will launch the emulated board in a paused state:

```console
 $ ./qemu-system-arm -M qb-lilboard -serial stdio -kernel ./firmware.bin -s -S
```

**Listing 56.** Emulating our firmware with GDB server enabled

And we can then use `gdb-multiarch` to debug the emulated board microcontroller:

```gdb
(gdb) set arch arm
The target architecture is set to "arm".
(gdb) target remote :1234
Remote debugging using :1234
warning: No executable has been specified and target does not support
determining executable automatically.  Try using the "file" command.
0x00000280 in ?? ()
(gdb) x/20i $pc
=> 0x280:        push        {r4, r5, r6, lr}
0x282:        ldr        r1, [pc, #60]        @ (0x2c0)
0x284:        ldr        r4, [pc, #60]        @ (0x2c4)
0x286:        cmp        r1, r4
0x288:        bne.n        0x294
0x28a:        bl        0x390
[...]
(gdb) c
Continuing.
```

**Listing 57.** Debugging with *gdb-multiarch*
