# 4 Step 1: creating a skeleton for our custom board

First thing first, we need to create a basic custom board that provides no CPU and no memory in QEMU, just a board that is known by QEMU and will be made available from QEMU’s board list. Since our custom board is based on an ARM CPU, we will consider placing our files in `/hw/arm/` (for source files) and `/include/hw/arm/` (for header files).

As previously explained, our new custom board will be defined as a specific QEMU object type with its own properties, child objects and associated callbacks.

## 4.1 Board state structure

We create a dedicated file `/hw/arm/qblilboard.c` that will hold the code in charge of our new board. No need of a custom header file, this board will not be used by anything else but the final user through QEMU’s CLI. We add the mandatory includes directives as well as a custom structure that will hold our board state (listing [5](#listing-5))

This state structure has a single member declared as a `MachineState` structure and named `parent`, which is mandatory as it is required by the parent type of our board.

## 4.2 Board type definition

We then add some code to declare our new object type and its associated name (listing [6](#listing-6)), declaring a new `TYPE_LILBOARD_MACHINE` macro that will hold our board name. We also add some code to populate a new `TypeInfo` structure describing our new object type and some basic callbacks required to initialize the board (listing [7](#listing-7)).

Our new type declaration requires a first callback function to be implemented, *lilboard_machine_class_init()* (listing [8](#listing-8)). This function is called by QEMU on type initialization, and will set the machine display name, the type instance initialization callback and the maximum number of CPUs of the board. The instance initialization callback, *lilboard_init()*, will be in charge of the board initialization but is now defined as an empty function (listing [9](#listing-9)). This callback function will be called by QEMU when our custom board is instanciated to setup everything before running the firmware.

## 4.3 Modifying the build system

QEMU uses *Meson* as its main build system, we need to modify one of its configuration file to include our custom board in the build process: `/hw/arm/meson.build`. We add a line telling *Meson* to include our C file when the `CONFIG_QBLILBOARD` option is set (listing [10](#listing-10)).

```c
#include "qemu/osdep.h"
#include "qapi/error.h"
#include "hw/qdev-properties.h"
#include "hw/boards.h"
#include "hw/arm/boot.h"
#include "sysemu/sysemu.h"
#include "exec/address-spaces.h"
#include "hw/qdev-properties.h"
#include "qom/object.h"

/**
* Like our SAMD21 SERCOM device class or our MCU device class,
* we need to define a specific device class for our board, as well
* as a device state structure:
*/

struct LilboardMachineState {
        /* Parent machine state. */
        MachineState parent;
};
```

**Listing 5.** Qb Lilboard state structure

```c
#define TYPE_LILBOARD_MACHINE MACHINE_TYPE_NAME("qb-lilboard")
OBJECT_DECLARE_SIMPLE_TYPE(LilboardMachineState, LILBOARD_MACHINE)
```

**Listing 6.** Custom board type creation

```c
/**
* The following structure describes our machine class type:
*
* - It sets the machine name ("qb-lilboard").
* - It sets the parent class type (a QEMU machine).
* - It sets the instance size (the size of our state structure).
* - It sets the class initialization callback.
*
*/

static const TypeInfo lilboard_info = {
        .name = TYPE_LILBOARD_MACHINE,
        .parent = TYPE_MACHINE,
        .instance_size = sizeof(LilboardMachineState),
        .class_init = lilboard_machine_class_init,
};

/**
* The following function is in charge of declaring every types related
* to our class.
*
* In fact, it only registers our machine type.
*/

static void lilboard_machine_init(void)
{
        type_register_static(&lilboard_info);
}

/* Tells QEMU to register our module type registration callback. */
type_init(lilboard_machine_init);
```

**Listing 7.** Custom board type definition

```c
static void lilboard_machine_class_init(ObjectClass *oc, void *data)
{
        MachineClass *mc = MACHINE_CLASS(oc);

        mc->desc = "Qb Lil'board (SAMD21)";
        mc->init = lilboard_init;
        mc->max_cpus = 1;
}
```

**Listing 8.** Type initialization callback function

```c
static void lilboard_init(MachineState *machine)
{
}
```

**Listing 9.** Type instance initialization callback function

## 4.4 Building QEMU

Following QEMU build instructions, we build our modified version of QEMU for ARM targets (listing [11](#listing-11)). Once completed, running *qemu-system-arm* with the *–machine help* option displays every supported machine types, including our new custom board !

```meson
[...]
arm_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('vexpress.c'))
arm_ss.add(when: 'CONFIG_ZYNQ', if_true: files('xilinx_zynq.c'))
arm_ss.add(when: 'CONFIG_SABRELITE', if_true: files('sabrelite.c'))
arm_ss.add(when: 'CONFIG_QBLILBOARD', if_true: files('qblilboard.c'))
```

**Listing 10.** Meson build script for ARM boards

```bash
mkdir build && cd build
../configure --target-list=arm-softmmu
make -j4
```

**Listing 11.** Building QEMU for arm targets
