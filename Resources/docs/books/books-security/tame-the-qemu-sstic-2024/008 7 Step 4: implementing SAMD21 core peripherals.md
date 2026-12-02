# 7 Step 4: implementing SAMD21 core peripherals

The SAMD21 *MCU* has multiple hardware peripherals including some of them critical for its operation:

- **SYSCTRL**: the main system controller as defined in datasheet section 17
- **GCLK**: clock controller that controls the various clocks and dividers as defined in datasheet section 15
- **PM**: power manager controller as defined in datasheet section 16

These controllers are specific peripherals that control how the microcontroller works and may have critical impact on its behavior. These peripherals must be initialized before using any other peripheral and therefore are usually set up first by a bootstrap code. This bootstrap code is usually automatically included at compilation time and cannot be easily modified by an application developer.

We are going to implement these controllers as part of our SAMD21 *MCU* in `hw/arm/samd21.c`.

## 7.1 System controller (SYSCTRL)

We don’t need to implement the complete behavior of *SYSCTRL* as most of the startup code included in most firmwares only read registers and don’t really *interact* with the peripheral. If we configure the registers with the correct values in memory and allow the application to read and write into them, everything will work as expected.

First, we declare the system controller registers offsets in a header file, based on the datasheet, in `include/hw/arm/samd21_mcu.h` (listing [28](#listing-28)). We then add an array to hold the values of the system controller peripheral in our `SAMD21State` structure (listing [29](#listing-29)) and initialize them in *samd21_realize()* with the defaults values except for the ready bits that we want to force, as the system is supposed to be fully initialized (listing [30](#listing-30)).

Eventually, we tell QEMU to call some special callbacks on every read or write operation performed on the SAMD21 system controller’s memory-mapped registers by defining a `MemoryRegionOps` structure as shown in listing [31](#listing-31). This structure references two callback functions: *sysctrl_read()* that controls any read operation performed on the memory region and *sysctrl_write()* that handles any write operation performed on any MMIO register. Since we don’t need to fully emulate the *SYSCTRL* peripheral, we simply have to keep track of the registers value (listing [32](#listing-32)). Eventually, we update our *samd21_realize()* function to initialize our SYSCTRL peripheral memory and its associated read/write handlers (listing [33](#listing-33)).

```c
/* Define SYSCTRL registers offsets. */
REG32(SYSCTRL_INTENCLR, 0x00)
REG32(SYSCTRL_INTENSET, 0x04)
REG32(SYSCTRL_INTFLAG, 0x08)
REG32(SYSCTRL_PCLKSR, 0x0C)
REG32(SYSCTRL_XOSC, 0x10)
// ... skipped code ...
REG32(SYSCTRL_DPLLRATIO, 0x48)
REG32(SYSCTRL_DPLLCTRLB, 0x4C)
REG32(SYSCTRL_DPLLSTATUS, 0x50)
```

**Listing 28.** SYSCTRL registers declaration

```c
/* SYSCTRL registers. */
uint32_t sysctrl_regs[0x15];
```

**Listing 29.** SYSCTRL registers array definition

```c
/* Initialize our system controller (SYSCTRL) MMIO. */
memset(&s->sysctrl_regs, 0, sizeof(s->sysctrl_regs));

// Reset registers to their initial value
s->sysctrl_regs[R_SYSCTRL_XOSC] = 0x0080;
s->sysctrl_regs[R_SYSCTRL_XOSC32K] = 0x0080;
s->sysctrl_regs[R_SYSCTRL_OSC32K] = 0x003F0080;
s->sysctrl_regs[R_SYSCTRL_OSC8M] = 0x00000382;
s->sysctrl_regs[R_SYSCTRL_DFLLCTRL] = 0x0080;
s->sysctrl_regs[R_SYSCTRL_VREG] = 0x0002;
s->sysctrl_regs[R_SYSCTRL_DPLLCTRLA] = 0x80;

/* Mark all clocks as enabled and ready by default
   (initialization bypass) */

/* EN32K=1 and ENABLE=1 */
s->sysctrl_regs[R_SYSCTRL_XOSC32K] |= 0x06;

/* DFLLRDY=1, OSC32KRDY=1 and OSC8MRDY=1 */
s->sysctrl_regs[R_SYSCTRL_PCLKSR] |= 0x1C;
```

**Listing 30.** SYSCTRL registers initialization

```c
/* Memory operation handlers for SYSCTRL. */
static const MemoryRegionOps sysctrl_ops = {
        /* read operation handler. */
        .read = sysctrl_read,
        /* write operation handler. */
        .write = sysctrl_write,
        .endianness = DEVICE_NATIVE_ENDIAN,
        /* Min access size is 4 bytes */
        .impl.min_access_size = 4,
        /* Max access size is 4 bytes */
        .impl.max_access_size = 4
};
```

**Listing 31.** SYSCTRL `MemoryRegionOps` definition

```c
static uint64_t sysctrl_read(void *opaque, hwaddr addr, unsigned int size)
{
  SAMD21State *s = SAMD21_MCU(opaque);

  /* Return register value. */
  return s->sysctrl_regs[addr/4];
}

static void sysctrl_write(void *opaque, hwaddr addr, uint64_t data,
unsigned int size)
{
  SAMD21State *s = SAMD21_MCU(opaque);
  s->sysctrl_regs[addr/4] = (data & 0xffffffff);
}
```

**Listing 32.** SYSCTRL register read/write callback functions

```c
static void samd21_realize(DeviceState *dev_mcu, Error **errp)
{
  SAMD21State *s = SAMD21_MCU(dev_mcu);
  Error *err = NULL;

  // ... skipped code ...

  /*
    Tell QEMU to call our handlers if any read/write is
    requested on our SYSCTRL peripheral registers.
  */

  memory_region_init_io(&s->sys, OBJECT(dev_mcu),
    &sysctrl_ops, (void *)s, "samd21.sysctrl",
    SAMD21_SYSCTRL_PERIPH_SIZE);

  /*
   Add our SYSCTRL memory region into our container.
   */
  memory_region_add_subregion_overlap(&s->container,
  SAMD21_SYSCTRL_BASE, &s->sys, -1);
}
```

**Listing 33.** SYSCTRL peripheral initialization

```c
static uint64_t clock_read(void *opaque, hwaddr addr, unsigned int size)
{
        SAMD21State *s = SAMD21_MCU(opaque);

        /* Return register value. */
        return s->gclk_regs[addr/4];
}

static void clock_write(void *opaque, hwaddr addr, uint64_t data,
unsigned int size)
{
        SAMD21State *s = SAMD21_MCU(opaque);
        s->gclk_regs[addr/4] = (data & 0xffffffff);
}

static const MemoryRegionOps clock_ops = {
        .read = clock_read,
        .write = clock_write,
        .endianness = DEVICE_NATIVE_ENDIAN,
        .impl.min_access_size = 4,
        .impl.max_access_size = 4
};
```

**Listing 34.** GCLK memory read/write handlers

## 7.2 Generic clock controller (GCLK)

Adding the SAMD21 generic clock controller is very similar to what we did with the system controller, as most of the application bootstrap code only performs only read operations. The implementation follows the same scheme: we first define the registers offsets, create a structure in our microcontroller state structure to store the registers in memory and tell QEMU to map every read-/write operation to this structure.

We define a new `MemoryRegionOps` structure for this peripheral (listing [34](#listing-34)), and define the corresponding memory region in our *samd21_init()* function (listing [35](#listing-35)).

```c
/*
 * Initialize our generic clock controller (GCLK) MMIO.
 *
 * We first initialize our MMIO registers to zero and then
 * create a dedicated MMIO region with specific read/write
 * handlers. Then this region is mapped into our memory
 * container at the expected address (again as defined in the
 * datasheet).
 */

memset(s->gclk_regs, 0, sizeof(s->gclk_regs));
memory_region_init_io(&s->clock, OBJECT(dev_mcu), &clock_ops, (void *)s,
"samd21.clock", SAMD21_GCLK_PERIPH_SIZE);

/* Map our GCLK MMIO registers into our memory container. */
memory_region_add_subregion_overlap(&s->container,
SAMD21_GCLK_BASE, &s->clock, -1);
```

**Listing 35.** GCLK MMIO registers mapping

```c
create_unimplemented_device("samd21_mcu.io", SAMD21_IOMEM_BASE,
SAMD21_IOMEM_SIZE);
```

**Listing 36.** SAMD21 unimplemented devices support

## 7.3 Power manager

SAMD21’s power manager initialization is handled very easily by the official application bootstrap code, as shown in the disassembled code extracted from a test firmware we built with Microchip’s *MPLabX* integrated development environment (fig. [7](#fig-7)).

Defining a memory region at the expected base address initialized with zeroes is strictly enough to get the application code started. We do not need any read/write memory handlers to handle this peripheral, so we use it as an excuse to add a wide memory region to handle any unimplemented peripherals (listing [36](#listing-36)). We use QEMU *create_unimplemented_device()* function to create a default memory region starting at address `SAMD21_IOMEM_BASE` (0x40000000) with a size of `SAMD21_IOMEM_SIZE` (0x02010000).

![Fig. 7](media/tame-the-qemu-sstic-2024-p038-79-93.png)
**Fig. 7.** *Microchip MPLabX* bootstrap code for SAMD21 Power Manager controller

The previously implemented *GCLK* core peripheral could also have been supported by this default memory region, but we may need to react to some read or write operations in the future if we want or need to support multiple clock sources (but for now our simple solution is enough to do the job).

We now have implemented our core peripherals. Fig **??** shows our progression in our journey to support this SAMD21 MCU.

![Fig. 8](media/tame-the-qemu-sstic-2024-p039-227-147.png)
**Fig. 8.** SAMD21 MCU overview, core peripherals done
