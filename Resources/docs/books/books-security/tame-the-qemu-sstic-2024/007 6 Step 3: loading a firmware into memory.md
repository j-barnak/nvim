# 6 Step 3: loading a firmware into memory

Now that we have our *MCU* added to our board, we can load a firmware file into the board memory. Firmware files are usually provided through QEMU CLI `--kernel` option that defines the machine’s `kernel_filename` property of the corresponding state structure given to *lilboard_init()*. That means we will be able to initialize our custom board with a specific firmware like this:

```console
$ qemu-system-arm --machine qb-lilboard --kernel my_firmware.hex
```

There is no check by default performed on this kernel file, but we will use a specific function provided by the ARM CPU implementation to load a file into memory, *armv7m_load_kernel()*. This function tries to load the provided file as an ELF file and will fall back to other file formats like *Intel HEX* if an error occurs. Therefore, multiple file formats are supported:

- ELF: compiled ELF file with or without symbols
- Intel HEX: another type of file produced by a compiler for chip programming purpose
- Raw binary: usually what we get when we dump the memory of a *MCU* with a programmer

Firmware loading is performed in *lilboard_init()* and is quite straightforward, we simply need to tell this function to load the provided file at memory address 0x00000000 with maximum size corresponding to the *MCU* flash size for the first CPU defined in our machine.

```c
armv7m_load_kernel(ARM_CPU(first_cpu), machine->kernel_filename,
  0, s->samd21.flash_size);
```
