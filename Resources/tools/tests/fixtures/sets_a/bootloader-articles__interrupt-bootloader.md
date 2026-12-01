This is the third post in our [Zero to main() series](https://interrupt.memfault.com/tag/zero-to-main), where we bootstrap a working firmware from zero code on a cortex-M series microcontroller.

Previously, [we wrote a startup file to bootstrap our C environment](https://interrupt.memfault.com/blog/zero-to-main-1), and [a linker script to get the right data at the right addresses](https://interrupt.memfault.com/blog/how-to-write-linker-scripts-for-firmware). These two will allow us to write a monolithic firmware which we can load and run on our microcontrollers.

In practice, this is not how most firmware is structured. Digging through vendor SDKs, you’ll notice that they all recommend using a *bootloader* to load your applications. A bootloader is a small program which is responsible for loading and starting your application.

In this post, we will explain why you may want a bootloader, how to implement one, and cover a few advanced techniques you may use to make your bootloader more useful.

> If you’d rather listen to me present this information and see some demos in action, watch [this webinar recording](https://hubs.la/Q02hgRrk0)

## Why you may need a bootloader

Bootloaders serve many purposes, ranging from security to software architecture.

Most commonly, you may need a bootloader to load your software. Some microcontrollers like Dialog’s [DA14580](https://www.dialog-semiconductor.com/products/connectivity/bluetooth-low-energy/smartbond-da14580-and-da14583) have little to no onboard flash and instead rely on an external device to store firmware code. In that case, it is the bootloader’s job to copy code from non-executable storage, such as a SPI flash, to an area of memory that can be executed from, such as RAM.

Bootloaders also allow you to decouple parts of the program that are mission critical, or that have security implications, from application code which changes regularly. For example, your bootloader may contain firmware update logic so your device can recover no matter how bad a bug ships in your application firmware.

Last but certainly not least, bootloaders are an essential component of a trusted boot architecture. Your bootloader can, for example, verify a cryptographic signature to make sure the application has not been replaced or tampered with.

## A minimal bootloader

Let’s build a simple bootloader together. To start, our bootloader must do two things:

1.  Execute on MCU boot
2.  Jump to our application code

We’ll need to decide on a memory map, write some bootloader code, and update our application to make it bootload-able.

### Setting the stage

For this example, we’ll be using the same setup as we did in our previous Zero to Main posts:

- Adafruit’s [Metro M0 Express](https://www.adafruit.com/product/3505) as our development board,
- a simple [CMSIS-DAP Adapter](https://www.adafruit.com/product/2764)
- OpenOCD (the [Arduino fork](https://github.com/arduino/OpenOCD)) for programming

### Deciding on a memory map

We must first decide on how much space we want to dedicate to our bootloader. Code space is precious - your application may come to need more of it - and you will not be able to change this without updating your bootloader, so make this as small as you possibly can.

Another important factor is your flash sector size: you want to make sure you can erase app sectors without erasing bootloader data, or vice versa. Consequently, your bootloader region must end on a flash sector boundary (typically 4kB).

I decided to go with a 16kB region, leading to the following memory map:

``` plaintext
        0x0 +---------------------+
            |                     |
            |     Bootloader      |
            |                     |
     0x4000 +---------------------+
            |                     |
            |                     |
            |     Application     |
            |                     |
            |                     |
    0x30000 +---------------------+
```

We can transcribe that memory into a linker script:

``` plaintext
/* memory_map.ld */
MEMORY
{
  bootrom  (rx)  : ORIGIN = 0x00000000, LENGTH = 0x00004000
  approm   (rx)  : ORIGIN = 0x00004000, LENGTH = 0x0003C000
  ram      (rwx) : ORIGIN = 0x20000000, LENGTH = 0x00008000
}

__bootrom_start__ = ORIGIN(bootrom);
__bootrom_size__ = LENGTH(bootrom);
__approm_start__ = ORIGIN(approm);
__approm_size__ = LENGTH(approm);
```

Since linker scripts are composable, we will be able to `include` that memory map into the linker scripts we write for our bootloader and our application.

You’ll notice that the linker script above declares some variables. We’ll need those for our bootloader to know where to find the application. To make them accessible in C code, we declare them in a header file:

``` c
/* memory_map.h */
#pragma once

extern int __bootrom_start__;
extern int __bootrom_size__;
extern int __approm_start__;
extern int __approm_size__;
```

We wrap those two into a `start_app` function which accepts our `pc` and `sp` as arguments, and get our minimal bootloader:

``` c
/* bootloader.c */
#include <inttypes.h>
#include "memory_map.h"

static void start_app(uint32_t pc, uint32_t sp) __attribute__((naked)) {
    __asm("           \n\
          msr msp, r1 /* load r1 into MSP */\n\
          bx r0       /* branch to the address at r0 */\n\
    ");
}

int main(void) {
  uint32_t *app_code = (uint32_t *)__approm_start__;
  uint32_t app_sp = app_code[0];
  uint32_t app_start = app_code[1];
  start_app(app_start, app_sp);
  /* Not Reached */
  while (1) {}
}
```

> Note: hardware resources initialized in the bootloader must be de-initialized before control is transferred to the app. Otherwise, you risk breaking assumptions the app code is making about the state of the system

> Note that the bootloader *must* deinitialize the serial peripheral before starting the app, or you’ll have a hard time trying to initialize it again.

You can compile both these programs and load the resulting elf files with `gdb` which will put them at the correct address. However, the more convenient thing to do is to build a single binary which contains both programs.

To do that, you must go through the following steps:

1.  Pad the bootloader binary to the full 0x4000 bytes
2.  Create the app binary
3.  Concatenate the two

Creating a binary from an elf file is done with `objcopy` . To accommodate our use case, `objcopy` has some handy options:

``` plaintext
$ arm-none-eabi-objcopy --help | grep -C 2 pad
  -b --byte <num>                  Select byte <num> in every interleaved block
     --gap-fill <val>              Fill gaps between sections with <val>
     --pad-to <addr>               Pad the last section up to address <addr>
     --set-start <addr>            Set the start address to <addr>
    {--change-start|--adjust-start} <incr>
```
