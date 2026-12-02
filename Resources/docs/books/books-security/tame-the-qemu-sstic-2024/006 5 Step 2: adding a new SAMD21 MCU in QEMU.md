# 5 Step 2: adding a new SAMD21 MCU in QEMU

The SAMD21 microcontroller is based on a Cortex-M0+ ARM CPU that is supported out-of-the-box by QEMU. Most of its hardware peripherals are however not supported by QEMU and we need to add some dedicated code to emulate them. These peripherals are documented in the SAMD21’s datasheet[[6]](015%20References.md#ref-6), including the different memory-mapped registers and their expected behaviors. Having the datasheet or the reference manual is key when implementing a specific microcontroller or system-on-chip in QEMU. Fig [6](#fig-6) shows the existing parts (grey background) and those we need to implement (white background).

![Fig. 6](media/tame-the-qemu-sstic-2024-p019-239-147.png)
**Fig. 6.** SAMD21 MCU overview

## 5.1 Creating a skeleton for our SAMD21 MCU

First, we need to create a dedicated source file for this SAMD21 microcontroller in order to implement a new object type in `/hw/arm/`. Let’s create a file named `samd21.c` with the minimum object type declaration code needed (listing [12](#listing-12)). We also define a dedicated header file in `/include/hw/arm/samd21_mcu.h` (listing [13](#listing-13)).

We add some basic functions required for class and instance initialization, *samd21_class_init()* and *samd21_init()* respectively and we now have a basic SAMD21 MCU object type (listing [14](#listing-14)).

## 5.2 Let’s add an ARM Cortex-M0+ CPU

Our code skeleton for this SAMD21 *MCU* can now be improved by creating an ARM Cortex-M0+ CPU during instance initialization. We modify its state structure to include our future ARM CPU state structure that will be initialized when our SAMD21 MCU is initialized (listing [13](#listing-13)). Note we use a `ARMv7MState` structure as it also supports ARM v6 instruction set. Note that the `/include/hw/arm/armv7m.h` file is included from our SAMD21 header file.

This new CPU state structure must be initialized each time an instance of our SAMD21 MCU is created, so we do this in the *samd21_init()* function (listing [16](#listing-16)). We use QEMU’s *object_initialize_child()* function to create a new child object that will be attached to our MCU object of type `TYPE_ARMV7M` and *qdev_prop_set_string()* (line 6) and *qdev_prop_set_uint32()* (line 8) to set the correct CPU type and number of IRQ.

This is basically how we reuse an object defined in QEMU: we initialize a child object by providing a pointer to the corresponding state structure and then we set its properties before *realizing* the object itself. In our case, our child CPU will be added to our system bus and will provide code emulation. The child object *realization* is performed through a call to its *realization* callback that will consider its properties and configure the object instance accordingly.

So we now have a CPU inside our MCU, but we have no firmware to execute and no memory defined where this firmware can be stored. We need to fix this to get some code emulated.

## 5.3 Defining SAMD21 MCU memory regions

In order for our CPU to work properly, we need to define at least one memory region that will contain some code and that is exposed to our CPU. This is done by adding a new memory region `container` into our SAMD21 state structure (listing [21](#listing-21)) and initializing it in *samd21_init()* (listing [20](#listing-20)). Once initialized, this memory region can be given to the CPU during our *MCU realization* in order for it to be able to access its virtual memory fron the emulated code (listing [18](#listing-18)) thanks to the *object_poperty_set_link()* (line 7).

We also need to define two extra memory regions: one for the SAMD21 static RAM (SRAM) and another one for the SAMD21 embedded Flash. This is done by defining two `MemoryRegion` structures inside our MCU state structure, initializing them in *samd21_init()* and mapping them into our MCU memory space represented by our `container` memory region (listing [19](#listing-19)). SRAM and Flash memory regions are mapped using *memory_region_add_subregion()* at their respective memory addresses as specified in the *MCU* datasheet.

```c
#include "qemu/osdep.h"
#include "qapi/error.h"
#include "hw/arm/boot.h"
#include "hw/sysbus.h"
#include "hw/qdev-clock.h"
#include "hw/misc/unimp.h"
#include "qemu/log.h"

/* Include our SAMD21 header files. */
#include "hw/arm/samd21_mcu.h"

/* ... */

static const TypeInfo samd21_info = {
        .name          = TYPE_SAMD21_MCU,
        .parent        = TYPE_SYS_BUS_DEVICE,
        .instance_size = sizeof(SAMD21State),
        .instance_init = samd21_init,
        .class_init    = samd21_class_init,
};

static void samd21_types(void)
{
        type_register_static(&samd21_info);
}

type_init(samd21_types)
```

**Listing 12.** SAMD21 skeleton code

```c
#ifndef SAMD21_MCU_H
#define SAMD21_MCU_H

#include "hw/sysbus.h"
#include "hw/arm/armv7m.h"
#include "hw/clock.h"
#include "qom/object.h"

#define TYPE_SAMD21_MCU "samd21-mcu"
OBJECT_DECLARE_SIMPLE_TYPE(SAMD21State, SAMD21_MCU)

/* SAMD21 state structure. */
struct SAMD21State {
        /*< private >*/
        SysBusDevice parent_obj;

        /*< public >*/
};

#endif /* SAMD21_MCU_H */
```

**Listing 13.** SAMD21 MCU header file

```c
static void samd21_init(Object *obj)
{
}

static void samd21_realize(DeviceState *dev_mcu, Error **errp)
{
}

static Property samd21_properties[] = {
        DEFINE_PROP_END_OF_LIST(),
};

static void samd21_class_init(ObjectClass *klass, void *data)
{
        DeviceClass *dc = DEVICE_CLASS(klass);

        dc->realize = samd21_realize;
        device_class_set_props(dc, samd21_properties);
}
```

**Listing 14.** SAMD21 class and instance callbacks

```c
struct SAMD21State {
        /*< private >*/
        SysBusDevice parent_obj;

        /*< public >*/

        /* We need an ARMv7M CPU object. */
        ARMv7MState cpu;
};
```

**Listing 15.** ARM CPU state member added to SAMD21State

```c
static void samd21_init(Object *obj)
{
  SAMD21State *s = SAMD21_MCU(obj);

  object_initialize_child(OBJECT(s), "armv7m", &s->cpu,
    TYPE_ARMV7M);
  qdev_prop_set_string(DEVICE(&s->cpu), "cpu-type",
    ARM_CPU_TYPE_NAME("cortex-m0"));
  qdev_prop_set_uint32(DEVICE(&s->cpu), "num-irq", 32);
}
```

**Listing 16.** ARM CPU initialization

```c
struct SAMD21State {
        /*< private >*/
        SysBusDevice parent_obj;

        /*< public >*/

        /* We need an ARMv7M CPU object. */
        ARMv7MState cpu;

        /* Our main MCU memory container. */
        MemoryRegion container;
}
```

**Listing 17.** SAMD21 MCU memory container

```c
/* Link container memory to system memory. */
object_property_set_link(OBJECT(&s->cpu), "memory", OBJECT(&s->container),
&error_abort);
```

**Listing 18.** Setting ou ARM CPU memory region

```c
/* Initialize SRAM memory region. */
memory_region_init_ram(&s->sram, OBJECT(s), "samd21.sram", s->sram_size,
&err);
if (err) {
        error_propagate(errp, err);
        return;
}

/* Map the SRAM memory region in our memory container at the correct
base address (provided in the SAMD21 datasheet). */
memory_region_add_subregion(&s->container, SAMD21_SRAM_BASE, &s->sram);
```

**Listing 19.** SRAM memory region initialization and mapping

The listing [19](#listing-19) uses a member from `SAMD21State` structure named `sram_size`, that has been added to allow our SAMD21 object to have its SRAM size configurable through its properties. We declared `sram_size` as an unsigned 32-bit integer in `SAMD21State` and added a property named `sram-size` to our object type properties, as shown in listing [22](#listing-22). We also added a property named `flash-size` to allow flash size configuration, and a property named `memory` linked to a memory region declared in our state structure as `board_memory`. The latter memory region will be mapped into our container and allow the code creating an instance of our MCU to specify its memory region previously initialized with code and data.

## 5.4 Defining a clock for our CPU

Our ARM CPU needs a system clock to run properly, therefore we must create a system clock object and assign it to the corresponding CPU property. Creating an input system clock is quite easy, a simple call to *qdev_init_clock_in()* is enough to create such a clock. This function also needs a dedicated `Clock` structure that will hold the clock status, we added one into our `SAMD21State` structure and initialize this system clock in our *samd21_init()* function (listing [23](#listing-23)). We then connect this system clock to our ARM CPU with a call to *qdev_connect_clock_in()* in *samd21_realize()*.

```c
static void samd21_init(Object *obj)
{
  SAMD21State *s = SAMD21_MCU(obj);

  /* Initialize the MCU memory container. */
  memory_region_init(&s->container, obj,
    "samd21-container",
    UINT64_MAX);

  object_initialize_child(OBJECT(s), "armv7m", &s->cpu,
    TYPE_ARMV7M);
  qdev_prop_set_string(DEVICE(&s->cpu), "cpu-type",
    ARM_CPU_TYPE_NAME("cortex-m0"));
  qdev_prop_set_uint32(DEVICE(&s->cpu), "num-irq", 32);
}
```

**Listing 20.** Initializing memory region during init

```c
struct SAMD21State {
  /*< private >*/
  SysBusDevice parent_obj;

  /*< public >*/

  /* We need an ARMv7M CPU object. */
  ARMv7MState cpu;

  /* Our main MCU memory container. */
  MemoryRegion container;
}
```

**Listing 21.** SAMD21 MCU memory container

```c
static Property samd21_properties[] = {
        DEFINE_PROP_LINK("memory", SAMD21State, board_memory, TYPE_MEMORY_REGION,
        MemoryRegion *),
        DEFINE_PROP_UINT32("sram-size", SAMD21State, sram_size, SAMD21_X18_SRAM_SIZE),
        DEFINE_PROP_UINT32("flash-size", SAMD21State, flash_size,
        SAMD21_X18_FLASH_SIZE),
        DEFINE_PROP_END_OF_LIST(),
};
```

**Listing 22.** SAMD21 final object properties

```c
/*
 * Initialize a clock for this device called "sysclk".
 */
s->sysclk = qdev_init_clock_in(DEVICE(s), "sysclk", NULL, NULL, 0);
```

**Listing 23.** CPU input clock initialization

The frequency of this clock is set with a call to *clock_set_hz()*, which is 48MHz based on the *MCU* datasheet.

Now that our CPU has its memory and clock defined, we can *realize* in our *MCU* realization callback *samd21_realize()* (listing [24](#listing-24)).

## 5.5 Using our MCU in our custom board type

The SAMD21 *CPU* now has its clock and memory region defined and is realized when the *MCU* is realized. SRAM and Flash memory regions are also defined as subregions of the *MCU* virtual memory container, this first version of the SAMD21 *MCU* can now be used in our custom board implementation. Note that we only have a CPU, SRAM and Flash memory and no hardware peripheral so we cannot expect it to run smoothly a firmware designed for the SAMD21, but we then can run some code and debug it. Well, once we have an instance of this *MCU* defined in our board and are able to load some code in memory.

```c
/* CPU has been correctly configured, we call
   its realize callback and exit if an error
   occurs during this operation. */
if (!sysbus_realize(SYS_BUS_DEVICE(&s->cpu), errp)) {
        return;
}
```

**Listing 24.** CPU realization

```c
struct LilboardMachineState {
  /* Parent machine state. */
  MachineState parent;

  /* MCU state. */
  SAMD21State samd21;
};
```

**Listing 25.** Adding a SAMD21 MCU state structure in our SAMD21State structure

Since our board needs to create a SAMD21 *MCU* object instance we need to add the corresponding state structure in our `SAMD21State` structure (listing [25](#listing-25)). We also update our *lilboard_init()* function to create a SAMD21 *MCU* and realize it (listing [26](#listing-26)).

Now our *MCU* will be initialized when our custom board is initialized, some of its properties will be set to get it running as expected and it will be ready to emulate some code. It does not support any hardware peripheral yet, but this will be added later.

## 5.6 Updating QEMU build system

We also need to update QEMU’s build configuration files to add our *MCU* to the compilation targets. We update the `/hw/arm/meson.build` configuration file to include our SAMD21 *MCU* source file (listing [27](#listing-27)).

```c
/*
 * We retrieve the system memory region allocated to this
 * machine. QEMU allocates by itself the machine' system
 * memory (in fact a structure representing the system
 * memory space, not pre-allocating a huge chunk of memory).
 */
MemoryRegion *system_memory = get_system_memory();

/* Create a SAMD21 MCU. */
object_initialize_child(OBJECT(machine), "samd21", &s->samd21,
TYPE_SAMD21_MCU);

/**
 * After that, we link our MCU "property" to the board system
 * memory, in order for our MCU to be able to access our board
 * memory map.
 */
object_property_set_link(OBJECT(&s->samd21), "memory",
OBJECT(system_memory), &error_fatal);

/**
* When all the properties have been set, we can ask QEMU to
* realize our MCU: it will call the object `realize`
* callback in charge of setting the object state and child
* objects based on the properties we defined.
*/
sysbus_realize(SYS_BUS_DEVICE(&s->samd21), &error_fatal);
```

**Listing 26.** MCU initialization in our custom board

```meson
arm_ss.add(when: 'CONFIG_NRF51_SOC', if_true: files('nrf51_soc.c'))
arm_ss.add(when: 'CONFIG_XEN', if_true: files('xen_arm.c'))
arm_ss.add(when: 'CONFIG_SAMD21', if_true: files('samd21.c'))
```

**Listing 27.** QEMU Meson build configuration file for ARM targets
