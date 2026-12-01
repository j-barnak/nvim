## Overview

The PS/2 Keyboard is a device that talks to a PS/2 controller using [serial communication](https://wiki.osdev.org/PS/2). Ideally, each different type of PS/2 controller driver should provide some sort of standard/simple "send byte/receive byte" interface, and the PS/2 Keyboard driver would use this interface without caring about lower level details (like what type of PS/2 controller the device is plugged into).

The PS/2 Keyboard accepts commands and sends responses to those commands, and also sends scan codes indicating when a key was pressed or released. Keep in mind that these scan codes (from the tables below) may be altered (i.e. translated) by the PS/2 controller, depending on the controller's settings.

## Commands

A PS/2 Keyboard accepts many types of commands. A command is one byte. Some commands have data byte/s which must be sent after the command byte. The keyboard typically responds to a command by sending either an "ACK" (to acknowledge the command) or a "Resend" (to say something was wrong with the previous command) back. Don't forget to wait between the command, the data and the response from keyboard.

The commands that a PS/2 Keyboard accepts are:

| Command Byte | Data Byte/s | Meaning | Response |
|----|----|----|----|
| 0xED | LED states: Bit / Use; 0 / ScrollLock; 1 / NumberLock; 2 / CapsLock; Note: Other bits may be used in international keyboards for other purposes (e.g. a Japanese keyboard might use bit 4 for a "Kana mode" LED). | Set LEDs | 0xFA (ACK) or 0xFE (Resend) |
| 0xEE | None | Echo (for diagnostic purposes, and useful for device removal detection) | 0xEE (Echo) or 0xFE (Resend) |
| 0xF0 | Sub-command: Value / Use; 0 / Get current scan code set; 1 / Set scan code set 1; 2 / Set scan code set 2; 3 / Set scan code set 3 | Get/set current scan code set | 0xFA (ACK) or 0xFE (Resend) if scan code is being set; 0xFA (ACK) then the scan code set number, or 0xFE (Resend) if you're getting the scancode. If getting the scancode the table indicates the value that identify each set: Raw / Translated / Use; 1 / 0x43 / Scan code set 1; 2 / 0x41 / Scan code set 2; 3 / 0x3F / Scan code set 3 |
| 0xF2 | None | Identify keyboard | 0xFA (ACK) followed by none or more ID bytes (see ["Detecting Device Types"](https://wiki.osdev.org/%228042%22_PS/2_Controller#Detecting_PS.2F2_Device_Types)) |
| 0xF3 | Typematic byte: Bit/s / Meaning; 0 to 4 / Repeat rate (00000b = 30 Hz, ..., 11111b = 2 Hz); 5 to 6 / Delay before keys repeat (00b = 250 ms, 01b = 500 ms, 10b = 750 ms, 11b = 1000 ms); 7 / Must be zero | Set typematic rate and delay | 0xFA (ACK) or 0xFE (Resend) |
| 0xF4 | None | Enable scanning (keyboard will send scan codes) | 0xFA (ACK) or 0xFE (Resend) |
| 0xF5 | None | Disable scanning (keyboard won't send scan codes) Note: May also restore default parameters | 0xFA (ACK) or 0xFE (Resend) |
| 0xF6 | None | Set default parameters | 0xFA (ACK) or 0xFE (Resend) |
| 0xF7 | None | Set all keys to typematic/autorepeat only (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xF8 | None | Set all keys to make/release (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xF9 | None | Set all keys to make only (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xFA | None | Set all keys to typematic/autorepeat/make/release (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xFB | Scancode for key | Set specific key to typematic/autorepeat only (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xFC | Scancode for key | Set specific key to make/release (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xFD | Scancode for key | Set specific key to make only (scancode set 3 only) | 0xFA (ACK) or 0xFE (Resend) |
| 0xFE | None | Resend last byte | Previously sent byte or 0xFE (Resend) |
| 0xFF | None | Reset and start self-test | 0xFA (ACK) or 0xFE (Resend) followed by 0xAA (self-test passed), 0xFC or 0xFD (self test failed) |

## Special Bytes

The keyboard sends bytes to the system. Some of these bytes have special meaning (e.g. responses from the commands above). The bytes the keyboard may send are:

| Response Byte | Meaning |
|----|----|
| 0x00 | Key detection error or internal buffer overrun |
| 0xAA | Self test passed (sent after "0xFF (reset)" command or keyboard power up) |
| 0xEE | Response to "0xEE (echo)" command |
| 0xFA | Command acknowledged (ACK) |
| 0xFC and 0xFD | Self test failed (sent after "0xFF (reset)" command or keyboard power up) |
| 0xFE | Resend (keyboard wants controller to repeat last command it sent) |
| 0xFF | Key detection error or internal buffer overrun |

All other bytes sent by the keyboard are scan codes, where interpretation depends on the currently selected scan code set.

## Scan Code Sets

As there are 3 different scan code sets, there are 3 different tables (one for each scan code set). Some of the scan codes correspond to extra keys that have been added over time and have become "relatively standard". To help keep track scan codes have been categorized and tagged in the tables below. The tags used are:

| Tag | Meaning |
|----|----|
| (keypad) | A key that is on the numerics keypad (typically found on the right hand side of the keyboard). |
| (ACPI) | A key that is part of the "ACPI" group of keys (typically found near the top of the keyboard). A lot of modern keyboards don't actually have these keys (if I remember right, they were fashionable in the late 1990's but have become less common since). Note: Don't let the name fool you - these keys have nothing to do with ACPI at all and do behave like any other normal key (but could be useful for an OS that supports power management). |
| (multimedia) | A key that is part of the multimedia group of keys (typically found near the top of the keyboard). A lot of modern keyboards do have at least some of these keys. Some of these keys are intended to be used for media players (volume control, play/pause, next track, previous track, etc), some are intended for web browsing (previous web page, next web page, refresh, favourites/bookmarks, etc), and and some are intended for launching applications (e.g. starting an email client, starting a calculator, opening "my computer", etc). |

### Scan Code Set 1

The following table shows which scan codes correspond to which keys when using scan code set 1 (for a "US QWERTY" keyboard only):

Note that scancodes with extended byte (E0) generates two different interrupts: the first containing the E0 byte, the second containing the scancode

| Scan code | Key | Scan code | Key | Scan code | Key | Scan code | Key |
|----|----|----|----|----|----|----|----|
|  |  | 0x01 | escape pressed | 0x02 | 1 pressed | 0x03 | 2 pressed |
| 0x04 | 3 pressed | 0x05 | 4 pressed | 0x06 | 5 pressed | 0x07 | 6 pressed |
| 0x08 | 7 pressed | 0x09 | 8 pressed | 0x0A | 9 pressed | 0x0B | 0 (zero) pressed |
| 0x0C | - pressed | 0x0D | = pressed | 0x0E | backspace pressed | 0x0F | tab pressed |
| 0x10 | Q pressed | 0x11 | W pressed | 0x12 | E pressed | 0x13 | R pressed |
| 0x14 | T pressed | 0x15 | Y pressed | 0x16 | U pressed | 0x17 | I pressed |
| 0x18 | O pressed | 0x19 | P pressed | 0x1A | [ pressed | 0x1B | ] pressed |
| 0x1C | enter pressed | 0x1D | left control pressed | 0x1E | A pressed | 0x1F | S pressed |
|  |  |  |  |  |  | 0xE0, 0xB7, 0xE0, 0xAA | print screen released |
|  |  | 0xE1, 0x1D, 0x45, 0xE1, 0x9D, 0xC5 | pause pressed |  |  |  |  |

Note: There is no scan code for "pause key released" (it behaves as if it is released as soon as it's pressed)

### Scan Code Set 3

The following table shows which scan codes correspond to which keys when using scan code set 3 (for a "US QWERTY" keyboard only):

| Key | Code for Scan code set 3 |
|-----|--------------------------|
| A   | 1C                       |
| B   | 32                       |
| C   | 21                       |
| D   | 23                       |
| E   | 24                       |
| F   | 2B                       |
| G   | 34                       |
| H   | 33                       |
| I   | 43                       |
| J   | 3B                       |
| K   | 42                       |
| L   | 4B                       |
| M   | 3A                       |
| N   | 31                       |
| O   | 44                       |
| P   | 4D                       |
| Q   | 15                       |
| R   | 2D                       |
| S   | 1B                       |
| T   | 2C                       |
| U   | 3C                       |
| V   | 2A                       |
| W   | 1D                       |
| X   | 22                       |
| Y   | 35                       |
| Z   | 1A                       |

[Scan code](https://web.archive.org/web/20170108131104/http://www.computer-engineering.org/ps2keyboard/scancodes3.html)

## See Also

- [PS/2](https://wiki.osdev.org/PS/2)
- ["8042" PS/2 Controller](https://wiki.osdev.org/%228042%22_PS/2_Controller)
- [PL050 PS/2 Controller (ARM)](https://wiki.osdev.org/PL050_PS/2_Controller)
- [PS/2 Mouse](https://wiki.osdev.org/PS/2_Mouse)

### Forum Threads

- [Keyboard input](http://forum.osdev.org/viewtopic.php?t=9746)
- [Up or down press?](http://forum.osdev.org/viewtopic.php?t=9761)
- [Change typerate](http://forum.osdev.org/viewtopic.php?t=9711)
- [Converting the scancodes](http://forum.osdev.org/viewtopic.php?t=9648)
- [Discussion about keyboard input in a GUI](http://forum.osdev.org/viewtopic.php?t=9448)
- [Scroll-lock LED](http://forum.osdev.org/viewtopic.php?t=9590)
- [Keyboard LEDs (asm source)](http://forum.osdev.org/viewtopic.php?t=10153)
- [Keyboard LEDs (C source)](http://forum.osdev.org/viewtopic.php?t=10053)

### External Links

- [Keyboard scancodes](http://www.win.tue.nl/~aeb/linux/kbd/scancodes.html) - A complete reference on all scancodes you might encounter.
- [USB HID to PS/2 Translation Table](https://web.archive.org/web/20030621203107/http://www.microsoft.com/whdc/hwdev/tech/input/Scancode.mspx) - Microsoft's table of scancodes and USB equivalents
- [Keyboard Scan Code Specification](https://web.archive.org/web/20190301075756/http://download.microsoft.com/download/1/6/1/161ba512-40e2-4cc9-843a-923143f3456c/scancode.doc) - Microsoft's specification for scancodes
- [PS/2 keyboard interface playlist](https://www.youtube.com/playlist?list=PLUZozxlhse-NUto5JeJ0EDXEUFloWBdAj) - A video playlist of building a PS/2 keyboard interface on bread boards, by Ben Eater.

#### Implementations

- [Linux](http://lxr.linux.no/#linux+v3.5.4/drivers/input/keyboard/atkbd.c) (C,GPL)
- [Minix](https://github.com/Stichting-MINIX-Research-Foundation/minix/blob/master/minix/drivers/hid/pckbd/pckbd.c)
