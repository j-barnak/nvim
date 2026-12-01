# A deep dive into QEMU: a new machine

In this post, we will see how to create a new machine. Opportunity is given to introduce the so called QOM.

## Available Machines and CPUs

The available machines for a given architecture can be listed with the `-M ?` command line option.

For the PowerPC target architecture we have:

``` plaintext
$ qemu-system-ppc -M ?
Supported machines are:
40p                  IBM RS/6000 7020 (40p)
bamboo               bamboo
g3beige              Heathrow based PowerMAC (default)
mac99                Mac99 based PowerMAC
mpc8544ds            mpc8544ds
none                 empty machine
ppce500              generic paravirt e500 platform
prep                 PowerPC PREP platform (deprecated)
ref405ep             ref405ep
sam460ex             aCube Sam460ex
taihu                taihu
virtex-ml507         Xilinx Virtex ML507 reference design
```

Once you picked-up your favorite machine, you can also choose between available CPUs for the related machine.

``` plaintext
$ qemu-system-ppc -M 40p -cpu ?
PowerPC 601_v0           PVR 00010001
PowerPC 601_v1           PVR 00010001
...
PowerPC 755_v2.8         PVR 00083208
PowerPC 755              (alias for 755_v2.8)
PowerPC goldfinger       (alias for 755_v2.8)
...
```

## The CPIOM machine

Let’s create a new machine to support [CPIOM](http://www.artist-embedded.org/docs/Events/2007/IMA/Slides/ARTIST2_IMA_Itier.pdf) in QEMU.

In Integrated Modular Avionics (IMA), the Core Processing Input Output Modules (CPIOMs) are PowerPC MPC-755 CPU based embeded equipements with RAM, Flash, NVM, Timers, Interrupt controller, DMA engine, PCI controller and others components we won’t cover (AFDX, DSP).

![CPIOM architecture](https://airbus-seclab.github.io/qemu_blog/docs/assets/images/34A45ACD-6EBF-4C3F-93E4-DF4EE3009469.png)

## Code organisation

First let’s prepare our environment by isolating our cpiom code in a dedicated directory. Usually, every single object you add to QEMU should be placed in the right directory. They are organized by nature, not target usage or association.

- a new PowerPC based machine should land in `hw/ppc/`
- a new serial device in `hw/char/`
- a new PCI host controller in `hw/pci-host/`
- a new network controller in `hw/net/`
- …

So let’s do the opposite and put everything at the same place in `hw/cpiom`. The first thing we have to do is tell QEMU how to build our new machine and futur devices:

``` plaintext
$ cat hw/cpiom/Makefile.objs
obj-y += board.o dev1.o dev2.o

$ cat hw/Makefile.objs
...
devices-dirs-y += cpiom/
```

## Creating a new machine: `hw/cpiom/board.c`

To implement a new machine in QEMU we will need to create QOM [`TypeInfo`](https://github.com/qemu/qemu/tree/v4.2.0/include/qom/object.h#L426) and its associated [`MachineClass`](https://github.com/qemu/qemu/tree/v4.2.0/include/hw/boards.h#L107) and [`MachineState`](https://github.com/qemu/qemu/tree/v4.2.0/include/hw/boards.h#268) initialization functions.

You can find documentation about [QOM conventions](https://wiki.qemu.org/Documentation/QOMConventions).

### The TypeInfo

We can use the predefined macro:

``` c
DEFINE_MACHINE("cpiom", cpiom_machine_init)
```

Which generates the following code:

``` c
static void cpiom_machine_init_class_init(ObjectClass *oc, void *data)
{
    MachineClass *mc = MACHINE_CLASS(oc);
    cpiom_machine_init(mc);
}

static const TypeInfo cpiom_machine_init_typeinfo = {
    .name       = MACHINE_TYPE_NAME("cpiom"),
    .parent     = TYPE_MACHINE,
    .class_init = cpiom_machine_init_class_init,
};

static void cpiom_machine_init_register_types(void)
{
    type_register_static(&cpiom_machine_init_typeinfo);
}
type_init(cpiom_machine_init_register_types)
```

This will register a new machine class type for our CPIOM. This is the highest level definition.

### The MachineClass

As the API states, our `class_init` function will be called after all parent class init methods have been called. The class is initialized before any object instance of the class.

Let’s write it :

``` c
void cpiom_machine_init(MachineClass *mc)
{
    mc->desc = "CPIOM board";
    mc->init = cpiom_init;
    mc->default_cpu_type = POWERPC_CPU_TYPE_NAME("755_v2.8");
    mc->default_ram_size = CPIOM_MMAP_SDRAM_SIZE;
}
```

At this point we are able to define specific properties of the machine, such as the CPU model, the RAM size, and most importantly the instance initialization method `cpiom_init`.

### The MachineState

This is not exhaustive, but you got the point. If you need more control over your CPU init, have a look at its [definition](https://github.com/qemu/qemu/tree/v4.2.0/target/ppc/cpu.h#L1180).
