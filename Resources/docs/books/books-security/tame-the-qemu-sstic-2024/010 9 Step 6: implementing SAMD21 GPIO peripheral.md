# 9 Step 6: implementing SAMD21 GPIO peripheral

The SAMD21 *MCU* provides a dedicated peripheral to interact with the *MCU* physical input /ouput lines or *GPIO*s (for *G*eneral *P*urpose *I*nput/*O*utput). Emulating *GPIO*s in QEMU may seem pointless but since these *GPIO*s may be connected to other emulated devices, it makes sense to get it supported in our *MCU* implementation. Especially because our custom board also hosts an SPI Flash chip that is connected to a SAMD21 *MCU* through an SPI interface and a dedicated GPIO line (used for SPI chip selection).

Implementation is really no different from what we have done so far and follows the same logic:

1. We create a dedicated source file (and header file) in which we define a new object type
2. We populate our new object type state structure and properties with the required members
3. We handle read/write operations performed on the peripheral MMIO registers

## 9.1 Creating a new object type and associated source file

We create a new file named `samd21_gpio.c` in `hw/gpio/` and its associated header file in `include/hw/gpio/samd21_gpio.h`, and implement the basic code to create a new type named `TYPE_SAMD21_GPIO`.

One of the main interesting characteristic of the state structure associated to this peripheral is the use of `qemu_irq`, which is a type dedicated to IRQs but that will be used in our case as outputs that can be connected to any other object input GPIO. This mechanism will allow to propagate a GPIO state to other components of the board and make them react to these changes.

The state structure (listing [49](#listing-49)) contains multiple members to handle the peripheral operations and associated registers. As for our previous hardware peripherals, we define a memory region (referenced by `mmio` in our structure) to handle any read and write operation on the peripheral MMIO registers and update the object state accordingly.

## 9.2 Handling read and write operations on MMIO registers

We set up a dedicated memory region with its read/write operation handlers referenced in a `MemoryOps` structure (listing [50](#listing-50)) and implemented two handlers: *samd21_port_read()* for read operations and *samd21_port_write()* for write operations.

```c
struct SAMD21GPIOState {
  SysBusDevice parent_obj;

  MemoryRegion mmio;
  qemu_irq irq;


  uint32_t out;
  uint32_t old_out;
  uint32_t old_out_connected;

  uint32_t in;
  uint32_t in_mask;
  uint32_t dir;
  uint32_t control;
  uint32_t cnf[SAMD21_PORT_PINS];

  qemu_irq output[SAMD21_PORT_PINS];
  qemu_irq detect;
};
```

**Listing 49.** SAMD21 GPIO peripheral state structure

```c
static const MemoryRegionOps gpio_ops = {
        .read =  samd21_port_read,
        .write = samd21_port_write,
        .endianness = DEVICE_LITTLE_ENDIAN,
        .impl.min_access_size = 4,
        .impl.max_access_size = 4,
};
```

**Listing 50.** SAMD21 GPIO peripheral MMIO operations

```c
static void update_output_irq(SAMD21GPIOState *s, size_t i,
bool connected, bool level)
{
  /* If pin is not connected, reflect its floating state by
    setting the IRQ level to -1. */
  int64_t irq_level = connected ? level : -1;
  bool old_connected = extract32(s->old_out_connected, i, 1);
  bool old_level = extract32(s->old_out, i, 1);

  /* If output has been disconnected/connected or level
     changed, notify. */
  if ((old_connected != connected) || (old_level != level)) {
    qemu_set_irq(s->output[i], irq_level);
  }

  /* Save current pin state. */
  s->old_out = deposit32(s->old_out, i, 1, level);
  s->old_out_connected = deposit32(s->old_out_connected, i,
                                   1, connected);
}
```

**Listing 51.** SAMD21 GPIO update

This GPIO peripheral provides an optional pull-up resistor that can be programmatically set, we need to take this into account when the register (*IN*) holding our input values is read. Writing to registers *OUTSET*, *OUTCLR* or *OUTTGL* cause the *OUT* register to be modified accordingly. Setting a bit in *OUTSET* causes the same bit to be forced in the *OUT* register while setting a bit in *OUTCLR* clears the corresponding bit in *OUT*. Setting a bit in *OUTTGL* toggles the corresponding bit in *OUT*. This behavior is implemented in *samd21_port_write()*.

Whenever the *OUT* register value changes we need to update our object *GPIO*s, which is implemented in *update_output_irq()* (listing [51](#listing-51)). We track each output individually and update the corresponding IRQ when a change is observed.

## 9.3 Adding our GPIO peripheral to SAMD21

Once this *GPIO* peripheral implemented, we can use it in our SAMD21 *MCU* implementation. As usual, we start by adding a new member `port` of type `SAMD21GPIOState` into our `SAMD21State` structure and initializing it in *samd21_init*:

```c
/*
 * Initialize our PORT (GPIO) controller.
 */
object_initialize_child(obj, "port", &s->port,
  TYPE_SAMD21_PORT);
```

And we realize it in *samd21_realize()* and map its MMIO memory region at the correct address (listing [52](#listing-52)).

```c
/*
* Initialize PORT controller.
*/
if (!sysbus_realize(SYS_BUS_DEVICE(&s->port), errp)) {
        return;
}

/* We retrieve our PORT controller MMIO region into `mr`. */
mr = sysbus_mmio_get_region(SYS_BUS_DEVICE(&s->port), 0);

/* And we map it to the correct base address inside our container. */
memory_region_add_subregion_overlap(&s->container, SAMD21_PORT_BASE, mr, 0);
```

**Listing 52.** SAMD21 GPIO initialization

SAMD21 now supports all our required peripherals as shown in Fig [12](#fig-12), we have everything we need to start emulating a compatible firmware. Note that some other hardware peripherals are still missing, but since they are not critical for our target firmware they have been left unimplemented. These peripherals can be added by following the same methodology, based on the SAMD21 datasheet.

![Fig. 12](media/tame-the-qemu-sstic-2024-p055-227-147.png)
**Fig. 12.** SAMD21 MCU overview, all our target peripherals are now supported
