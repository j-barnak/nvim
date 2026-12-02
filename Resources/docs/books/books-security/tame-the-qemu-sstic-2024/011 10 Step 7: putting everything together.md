# 10 Step 7: putting everything together

Once the main MCU and its required hardware peripherals have been implemented, defining a board using this MCU and other peripherals is pretty straightforward. It looks like a Lego game as we need to create objects of different classes and interconnect them altogether.

## 10.1 Connecting the QEMU console to our *SERCOM0* interface

First, we need to assign our machine first serial interface to our SAMD21 *MCU*’s `serial0` character device (listing [53](#listing-53)). QEMU *serial_hd()* function retrieves the first serial device configured for our custom board and assign it to our *SERCOM0* interface, allowing the user to interact with it through a terminal.

```c
/**
 * We then set the MCU "serial0" property in order to use the
 * first defined serial hardware device specified in command
 * line.
 */
qdev_prop_set_chr(DEVICE(&s->samd21), "serial0", serial_hd(0));
```

**Listing 53.** Qb Lil’board serial interface initialization

## 10.2 Creating and plugging an external SPI Flash

Once our MCU and its interfaces initialized, we can create an SPI Flash device and connect it to our MCU’s SERCOM4 interface similarly to our real custom board (listing [54](#listing-54)). This flash device will be linked to a character device which content will be used as this Flash chip content, and this behavior is implemented off-the-shelf in QEMU’s M25P80 Flash chip emulation code. This flash chip will be created and connected to SERCOM4 if and only if at least one device drive is provided through QEMU command-line arguments.

We use QEMU’s *qdev_new()* to dynamically create a specific device, in our case an *SST25VF016B* Flash chip, and we connect it to SERCOM4’s interface SSI bus with a call to *qdev_realize_and_unref()*. Last but not least, we also need to tie this chip *CS* line to a dedicated *GPIO* (#21) of our SAMD21 MCU with a call to *qdev_connect_gpio_out()*.

```c
/* Look for a block device that represents our SPI flash device content. */
di = drive_get(IF_NONE, 0, 0);
blk = di ? blk_by_legacy_dinfo(di) : NULL;
if (blk != NULL)
{
  /* Create an SPI flash device and attach to
     SERCOM4 SSI interface. */
  dev = qdev_new("sst25vf016b");
  qdev_prop_set_drive(dev, "drive", blk);
  qdev_prop_set_uint8(dev, "cs", 0);
  qdev_realize_and_unref(
  dev, BUS(s->samd21.sercom[4].ssi), &error_fatal);

  /* Connect Flash CS line to our GPIO. */
  cs_line = qdev_get_gpio_in_named(dev, SSI_GPIO_CS, 0);
  qdev_connect_gpio_out(DEVICE(&s->samd21.port), 21, cs_line);
}
```

**Listing 54.** Flash creation

```console
./qemu-system-arm -M qb-lilboard --kernel /tmp/QemuTest.ino.elf -drive file=flash.bin,if=none,format=raw -serial stdio
  ___  _       _     _ _ _ ____                      _
 / _ \| |__   | |   (_) ( ) __ )  ___   __ _ _ __ __| |
| | | | '_ \  | |   | | |/|  _ \ / _ \ / _` | '__/ _` |
| |_| | |_) | | |___| | | | |_) | (_) | (_| | | | (_| |
 \__\_\_.__/  |_____|_|_| |____/ \___/ \__,_|_|  \__,_|

Loading 16 bytes from SPI Flash ...
HEX>>> 48 65 6C 6C 6F 20 57 6F 72 6C 64 20 21 0 0 0
CHR>>> H  e  l  l  o     W  o  r  l  d     !

Enter some text> test
> You wrote: test
Enter some text>
```

**Listing 55.** Testing firmware
