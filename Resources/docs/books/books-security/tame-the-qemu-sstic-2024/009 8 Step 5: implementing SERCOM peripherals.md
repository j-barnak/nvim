# 8 Step 5: implementing SERCOM peripherals

SAMD21’s *SERCOM* (stands for *SER*ial *COM*munication) peripheral provides an interface for different serial protocols including the *Universal Synchronous/Asynchronous Receiver Transmitter* protocol (USART) and the *Serial Peripheral Interface* (SPI) protocol. The same hardware peripheral can be configured to interact with external components, be it some SPI Flash memory chip or a computer. Microchip’s SAMD21 has 6 SERCOM hardware peripherals (*SERCOM0* to *SERCOM5*) defined in its specification but not all chip variants provide the corresponding physical inputs and outputs.

![Fig. 9](media/tame-the-qemu-sstic-2024-p040-237-129.png)
**Fig. 9.** From *SERCOM0* IRQ to handler execution

SAMD21’s SERCOM peripheral has one interrupt line (IRQ) connected to the main CPU Nested Vector Interrupt Controller (NVIC) that is triggered when specific events occur and conditions are met. This allows the associated vector handler to be called in order to handle a specific event that happened, such as some data received or any error that may happen (as shown in figure [9](#fig-9)). In QEMU, this IRQ is part of the hardware peripheral model and can be connected to the corresponding NVIC interrupt line depending on the peripheral number. The figure [10](#fig-10) taken from the datasheet shows the interrupted lines associated with each *SERCOM* peripheral.

As other hardware peripherals, the SAMD21 SERCOM hardware peripheral has its own set of memory-mapped registers we need to emulate. Again, we follow as strictly as possible the datasheet to implement the correct behavior, but we also need this time to interact with QEMU as we want the SERCOM0 USART interface to be available to the user in a terminal. Instead of outputting bytes to some GPIOs, we will forward the bytes sent over one USART interface (in our case, *SERCOM0*) to an emulated serial interface handled by QEMU. If this serial interface is set to be the standard output by the user, then the produced text output will be displayed in the terminal. In a similar manner, we want any input provided by the user in the terminal (using the standard input) to be fed into our *SERCOM0* hardware peripheral in order for the firmware to catch this data and process it as if it was sent over a real USART interface.

![Fig. 10](media/tame-the-qemu-sstic-2024-p041-79-93.png)
**Fig. 10.** *SERCOM* peripherals NVIC interrupt lines as specified in the datasheet

*SERCOM* implementation is located in `hw/misc/samd21_sercom.c` as this peripheral supports both USART and SPI protocols. Usually, any USART (or UART) peripheral implementation is placed in `hw/char/` while SPI-related peripherals are located in `hw/ssi/`. It implements a new object type `TYPE_SAMD21_SERCOM` as described in previous sections of this document. We will not explain in this section how this new type is declared and initialized, the reader is invited to read the corresponding source code with a focus on the *samd21_sercom_class_init()* and *samd21_sercom_init()* functions.

## 8.1 Adding support for USART protocol

When a byte is sent through the *SERCOM* peripheral, we simply tell QEMU that the associated *character device* has received one byte of data (listing [37](#listing-37)). When data is received on the configured serial interface, we interact with the peripheral registers and notify the hardware that an event occured (if corresponding interrupts have been enabled by software) by setting the peripheral interrupt flags (listing [38](#listing-38)). The corresponding interrupt request (*IRQ*) is triggered by our code if at least one event has been enabled by software (listing [39](#listing-39)), by calling *qemu_set_irq()*.

When `qemu_set_irq()` is called with a level of 1, the corresponding NVIC interrupt line is triggered and this causes the associated vector handler to be executed next. This emulates the way interrupts are triggered on the real hardware and allows the handler code to query this peripheral, retrieve the received byte and process it immediately, interrupting whatever the code was doing. Then the execution resumes to the place it has been interrupted, and the CPU goes on with the next instructions.

```c
static gboolean uart_transmit(void *do_not_use, GIOCondition cond,
  void *opaque)
{
  SAMD21SERCOMState *s = SAMD21_SERCOM(opaque);
  int r;

  /* Extract the byte written into the DATA register. */
  uint8_t c = s->reg16[R_SERCOM_DATA];

  /* Reset DRE bit of INTFLAG (no new byte can be sent). */
  s->reg8[R_SERCOM_INTFLAG] &= (~(1 << R_SERCOM_INTFLAG_DRE_SHIFT) |
    (1 << R_SERCOM_INTFLAG_TXC_SHIFT));

  s->watch_tag = 0;

  /* Send this byte to QEMU associated character device */
  r = qemu_chr_fe_write(&s->chr, &c, 1);
  if (r <= 0) {
    /* If an error occured, try to retransmit later or
       drop the byte. */
    s->watch_tag = qemu_chr_fe_add_watch(&s->chr,
      G_IO_OUT | G_IO_HUP, uart_transmit, s);
    if (!s->watch_tag) {
      /* The hardware has no transmit error reporting,
       * so silently drop the byte
       */
      goto buffer_drained;
    }
    return G_SOURCE_REMOVE;
  }

  buffer_drained:
  /* Set interrupt flags to notify this byte has been sent (DRE)
     and transmission is complete (TXC). */
  s->reg8[R_SERCOM_INTFLAG] |= (1 << R_SERCOM_INTFLAG_DRE_SHIFT);
  s->reg8[R_SERCOM_INTFLAG] |= (1 << R_SERCOM_INTFLAG_TXC_SHIFT);
  s->reg16[R_SERCOM_DATA] = 0;
  s->pending_tx_byte = false;

  return G_SOURCE_REMOVE;
}
```

**Listing 37.** SERCOM USART sending function

```c
static void uart_receive(void *opaque, const uint8_t *buf, int size)
{
  SAMD21SERCOMState *s = SAMD21_SERCOM(opaque);
  int i;

  /* Sanity checks (exit if no byte received or RX FIFO is full). */
  if (size == 0 || s->rx_fifo_len >= UART_FIFO_LENGTH) {
    return;
  }

  /* Load received bytes into RX FIFO. */
  for (i = 0; i < size; i++) {
    uint32_t pos = (s->rx_fifo_pos + s->rx_fifo_len) % UART_FIFO_LENGTH;
    s->rx_fifo[pos] = buf[i];
    s->rx_fifo_len++;
  }

  /* Set RXC bit (receive complete) in INTFLAG register. */
  s->reg8[R_SERCOM_INTFLAG] |= (1 << R_SERCOM_INTFLAG_RXC_SHIFT);

  /* Trigger IRQ if required. */
  samd21_update_irq(s);
}
```

**Listing 38.** SERCOM UART incoming data processing

```c
static void samd21_update_irq(SAMD21SERCOMState *s)
{
  uint8_t intflag = s->reg8[R_SERCOM_INTFLAG];
  uint8_t intenset = s->interrupts;
  bool irq = false;

  /* DRE */
  irq |= (intflag &&
  (intflag & R_SERCOM_INTFLAG_DRE_MASK) &&
  (intenset & R_SERCOM_INTFLAG_DRE_MASK));

  /* TXC */
  irq |= (intflag &&
    (intflag & R_SERCOM_INTFLAG_TXC_MASK) &&
    (intenset & R_SERCOM_INTFLAG_TXC_MASK));

  /* RXC */
  irq |= (intflag &&
    (intflag & R_SERCOM_INTFLAG_RXC_MASK) &&
    (intenset & R_SERCOM_INTFLAG_RXC_MASK));

  /* other conditions here ... */

  /* Set SERCOM IRQ line level to 1 or 0. */
  qemu_set_irq(s->irq, irq);
}
```

**Listing 39.** SAMD21 SERCOM IRQ update

```c
static Property samd21_sercom_properties[] = {
        DEFINE_PROP_CHR("chardev", SAMD21SERCOMState, chr),
        DEFINE_PROP_END_OF_LIST(),
};
```

**Listing 40.** SAMD21 SERCOM peripheral properties

```c
static void samd21_sercom_realize(DeviceState *dev, Error **errp)
{
        SAMD21SERCOMState *s = SAMD21_SERCOM(dev);

        /* Set QEMU character device backend callbacks to handle UART events. */
        qemu_chr_fe_set_handlers(&s->chr, uart_can_receive, uart_receive,
        uart_event, NULL, s, NULL, true);
}
```

**Listing 41.** SAMD21 SERCOM chardev configuration

We also use a specific object property named `chardev` mapped to our `SAMD21SercomState` structure member `chr` to allow external code to assign a character device to use for input/output (listing [40](#listing-40)). This same `chr` structure member is used in our code to read incoming data typed in by the user and write data sent by the firmware back into the user’s terminal. This character device is configured in *samd21_sercom_realize()* (listing [41](#listing-41)).

## 8.2 Adding support for SPI master

The SAMD21 SERCOM peripheral can also acts as an *SPI* master or slave, depending on its configuration. Luckily for us, QEMU provides a way to create a system bus dedicated to synchronous serial interfaces, or *SSI*. Creating a dedicated *SSI* bus is required as we may want to connect multiple devices on it, each device being selected through a dedicated *Chip Select* line (usually called *CS*). We will cover how *CS* lines are handled later in this document. First, we need to update our SERCOM state structure to include a reference to an *SSI* bus that is going to be dynamically allocated (listing [42](#listing-42)). Then, we add in our *sercom_init()* function a few lines to create our bus (*SSIBus*) and save it inside our state structure (listing [43](#listing-43)).

```c
struct SAMD21SERCOMState {
  SysBusDevice parent_obj;

  MemoryRegion iomem;
  CharBackend chr;
  SSIBus *ssi;

  /* ... */
```

**Listing 42.** SERCOM state structure with SSI reference

```c
/* Initialize a new SSI bus. */
s->ssi = ssi_create_bus(dev, "ssi");
```

**Listing 43.** SERCOM SSI bus creation

Once this bus created, we can handle data transmission when a write operation is performed on the *DATA* MMIO register. First, we create a dedicated function (listing [44](#listing-44)) in charge of transferring the content of the *DATA* register to our *SSI* bus, and we call this function every time a byte is written into the *DATA* regiser (listing [45](#listing-45)). Since *SPI* is full-duplex, we send and receive data at the same time, so we end up updating the *DATA* register each time a byte has been sent.

Our SERCOM peripheral has now its own *SSI* bus and is able to send data to and receive data from it. We will later connect an emulated *SPI* Flash chip to one of our SERCOM peripheral in order to communicate with it.

Last but not least, we add some initialization code in the SAMD21 instance initialization callback *samd21_realize()* in order to create our 6 SERCOM interfaces, and assign the first one to our default serial interface (listing [46](#listing-46)).

## 8.3 Creating our default 6 SERCOM interfaces

Once our *SERCOM* object type implemented, we can add the 6 default *SERCOM* interfaces to our SAMD21 *MCU*. We first add an array of `SAMD21SercomState` structures in our `SAMD21State` structure, initialize 6 interfaces in *samd21_init()* (listing [47](#listing-47)) and then configure all of them in *samd21_realize()* (listing [48](#listing-48)). For each interface, we map the corresponding memory region into our container at the expected address using *memory_region_add_subregion_overlap()* and then connect each *SERCOM* IRQ line to the CPU NVIC input GPIO following the datasheet. Interrupt numbers 9 to 15 are connected to our 6 different *SERCOM* interfaces. We create a new property `serial0` for our SAMD21 *MCU* that is an alias of *SERCOM0* `chardev` property.

```c
static void sercom_spi_transfer(SAMD21SERCOMState *s)
{
  /* Send and receive byte. */
  s->reg16[R_SERCOM_DATA] = ssi_transfer(s->ssi, s->reg16[R_SERCOM_DATA] & 0xFF);

  /* Set DRE, RXC and TXC flag in the INTFLAG register, to tell the software that
  more bytes can be sent after this function call. */
  s->reg8[R_SPI_INTFLAG] |= (1 << R_SPI_INTFLAG_DRE_SHIFT);
  s->reg8[R_SPI_INTFLAG] |= (1 << R_SPI_INTFLAG_TXC_SHIFT);
  s->reg8[R_SPI_INTFLAG] |= (1 << R_SPI_INTFLAG_RXC_SHIFT);
}
```

**Listing 44.** SERCOM SPI byte transfer

```c
  case A_SERCOM_DATA:
  {
    switch (s->current_mode)
    {
      /* ... */

      case SERCOM_SPI:
      {
        /* Write register. */
        s->reg16[R_SERCOM_DATA] = (value & 0xffff);

        /* Transfer through SSI. */
        sercom_spi_transfer(s);
      }
      break;

      default:
        break;
      }
    }
    break;
```

**Listing 45.** Handling SPI byte send

```c
for (i=0; i<6; i++)
{
  if (!sysbus_realize(SYS_BUS_DEVICE(&s->sercom[i]), errp)) {
    return;
  }

  /* We retrieve our SERCOM peripheral MMIO region
     into `mr`. */
  mr = sysbus_mmio_get_region(
    SYS_BUS_DEVICE(&s->sercom[i]),
    0);

  /* And we map it to the correct base address inside
     our container.  */
  memory_region_add_subregion_overlap(&s->container,
    SAMD21_SERCOM0_BASE + 0x400*i, mr, 0);

  /*
  * Last but not least, we need to connect our SERCOM IRQ
  * line to the corresponding NVIC input IRQ line, using
  * the `sysbus_connect_irq` function. We need to know the
  * IRQ line number used in the SERCOM peripheral
  * implementation (again, identified by a sequential
  * number that is incremented in the exact order these
  * IRQ lines have been created) and connect it to the
  * correct GPIO exposed by the CPU NVIC.
  * Here we are connecting SERCOM's IRQ line #n to NVIC
  * input GPIO #9+n, as described in the SAMD21
  * documentation (section 11.2.2).
  */
  sysbus_connect_irq(SYS_BUS_DEVICE(&s->sercom[i]), 0,
    qdev_get_gpio_in(DEVICE(&s->cpu), 9 + i));
}
```

**Listing 46.** SAMD21 SERCOM interfaces initialization

```c
for (i=0; i<6; i++)
{
  /* Create an instance of SERCOM peripheral. */
  object_initialize_child(obj, "sercom[*]", &s->sercom[i],
    TYPE_SAMD21_SERCOM);

  /* Special case for SERCOM0: we want to add an alias
     'serial0' for it. */
  if (i == 0)
  {
    object_property_add_alias(obj, "serial0",
      OBJECT(&s->sercom[i]), "chardev");
  }
}
```

**Listing 47.** SAMD21 SERCOM interfaces creation

SAMD21 *SERCOM* peripherals are now supported, Fig **??** shows our progress in our journey to add support for SAMD21 into QEMU.

```c
for (i=0; i<6; i++)
{
  if (!sysbus_realize(SYS_BUS_DEVICE(&s->sercom[i]), errp)) {
    return;
  }

  /* We retrieve our SERCOM peripheral MMIO region into `mr`. */
  mr = sysbus_mmio_get_region(SYS_BUS_DEVICE(&s->sercom[i]), 0);

  /* And we map it to the correct base address inside our
     container. */
  memory_region_add_subregion_overlap(&s->container,
                  SAMD21_SERCOM0_BASE + 0x400*i, mr, 0);

  /* We connect the SERCOM IRQ #0 to our corresponding
     NVIC GPIO. */
  sysbus_connect_irq(SYS_BUS_DEVICE(&s->sercom[i]), 0,
    qdev_get_gpio_in(DEVICE(&s->cpu),
    9 + i));
}
```

**Listing 48.** SAMD21 SERCOM interfaces configuration

![Fig. 11](media/tame-the-qemu-sstic-2024-p050-379-147.png)
**Fig. 11.** SAMD21 MCU overview, core peripherals and SERCOM done
