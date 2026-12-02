# 2 The QEMU Object Model

QEMU is developed in C but the developers created a specific code architecture that allows QEMU to provide some sort of *pseudo-classes* that can be instanciated at run-time, these *pseudo-classes* being the basic building blocks of an emulated system. For simplicity, we will call them *classes* for the rest of the paper even if they are not real classes.

Each supported CPU is a *class* that derives from a generic CPU class, and this is the same for all emulated hardware peripherals, system-on-chips, boards and machines. These classes allow a great modularity, and each derived class must implement a set of functions to provide the expected behavior. These classes compose the *QEMU Object Model (QOM)*.

## 2.1 QEMU devices lifecycle

In the QEMU Object Model, devices follow a specific lifecycle: they are first created, then initialized, *realized* and optionnally *unrealized*.

The creation step is the most straightforward one as it consists in allocating in memory a structure corresponding to the device class instance. Once allocated, the device is initialized through a call to its *initialize()* callback function. If the corresponding device class has not been already initialized at this point, it is initialized first and then the device gets initialized. This is required as the device callbacks may reference its parent class members.

Once initialized, the device’s properties can be set with the help of various `qdev_prop_set*()` functions to assign values to some properties or link them to other existing objects such as memory regions. Setting the object properties is not enough as it will only set some members of its device state structure and will have no real effect until the device’s *realize()* callback is called.

Device *realization* consists in setting up the real device based on its properties and its initial state, thus connecting everything and configuring the device for its use in the emulated machine. This step may fail, this is why the *realize()* callback has a dedicated `Error` pointer to report any error that might happen during the device *realization*. Some devices may also need to provide an *unrealize()* callback if they can be unplugged from the machine after creation.

```c
struct ADS7846State {
  SSIPeripheral ssidev;
  qemu_irq interrupt;

  int input[8];
  int pressure;
  int noise;

  int cycle;
  int output;
};
```

**Listing 1.** ADS7846 class definition

QEMU’s official documentation details the QEMU Object Model[[8]](015%20References.md#ref-8) and provides some example code for new device class implementation including some very specific usages that are not covered in this document.

## 2.2 Definition of object classes in QEMU

From a technical perspective, those classes are basically defined as C structures, as shown in listing [1](#listing-1). In this example the `SSIPeripheral` structure defines the base class with its members (a serial synchronous interface peripheral), and listing [2](#listing-2) shows how this structure is defined in QEMU. And of course this `SSIPeripheral` structure inherits from the base device class `DeviceClass`, defined with its own structure as shown in listing [3](#listing-3).

This method based on nested structures allows generic APIs to manipulate the various fields of a defined class that inherits from a base class, while keeping the APIs manipulating the base class functional. This mechanism is at the core of the QEMU Object Model.

Defining a new hardware peripheral or a new SPI flash memory chip is basically done the same way: we first need to define a dedicated structure associated to the emulated component with its first member declaring the base class structure, and then add our own fields after. Each time QEMU is asked to create an object of this specific type, it will allocate the corresponding structure, initialize it by calling some specific functions and then let the associated code handle everything.

```c
struct SSIPeripheral {
  DeviceState parent_obj;

  /* cache the class */
  SSIPeripheralClass *spc;

  /* Chip select state */
  bool cs;

  /* Chip select index */
  uint8_t cs_index;
};
```

**Listing 2.** SSIPeripheral structure definition

```c
typedef struct DeviceClass {
  /*< private >*/
  ObjectClass parent_class;

  /*< public >*/

  // [...]

  bool user_creatable;
  bool hotpluggable;

  /* callbacks */
  DeviceReset reset;
  DeviceRealize realize;
  DeviceUnrealize unrealize;

  /* device state */
  const VMStateDescription *vmsd;

  /* Private to qdev / bus.  */
  const char *bus_type;
} DeviceClass;
```

**Listing 3.** QEMU DeviceClass structure definition

```c
/**
* struct ObjectClass:
*
* The base for all classes.  The only thing that #ObjectClass
* contains is an integer type handle.
*/
struct ObjectClass
{
  /* private: */
  Type type;
  GSList *interfaces;

  const char *object_cast_cache[OBJECT_CLASS_CAST_CACHE];
  const char *class_cast_cache[OBJECT_CLASS_CAST_CACHE];

  ObjectUnparent *unparent;

  GHashTable *properties;
};
```

**Listing 4.** QEMU ObjectClass type definition

Moreover, each class type is given a unique name that is used to reference it by other building blocks, and QEMU provides all the required primitives to instanciate an object based on its class name as well as access its properties from outside its implementation, this is covered later in this paper (see [5.2](006%205%20Step%202%3A%20adding%20a%20new%20SAMD21%20MCU%20in%20QEMU.md#section-5.2)).

Using nested structures and specific members for each of them allows QEMU to define a *type hierarchy*, each type being by a structure placed at its beginning that inherits from a base type (in this case, `ObjectClass`) completed with a set of other members defined by each derived type successively. Fig [1](#fig-1) shows the type hierarchy of the *ADS7846* peripheral structure. The resulting structure once unfolded is presented in Fig [2](#fig-2). Using these nested structures, QEMU can easily retrieve the different members corresponding to the related classes as they are stored at specific offsets in memory.

Every declared class inherits from `ObjectClass` (defined in `include/qom/object.h`), a structure that stores critical information regarding an object but also a set of properties that this object exposes stored in its `properties` member (listing [4](#listing-4)).

![Fig. 1](media/tame-the-qemu-sstic-2024-p007-114-147.png)
**Fig. 1.** QEMU type hierarchy example

![Fig. 2](media/tame-the-qemu-sstic-2024-p007-416-181.png)
**Fig. 2.** Resulting structure for ADS7846 peripheral state

## 2.3 Communication between objects

Creating objects is one thing but allowing them to interact with other objects is another. For instance, we may have a *CPU* defined with a *Nested Vector Interrupt Controller (NVIC)* that manages every possible incoming interrupt request or *IRQ*, but this *NVIC* needs to be connected to some other objects that need to trigger an *IRQ*. This is why QEMU provide support for *GPIO*s and *IRQ*s.

Basically, a *GPIO* is an output line that can hold a value (usually 0 or 1) and can be connected to an *IRQ* of another object. By doing so, each time this *GPIO* value is updated it may trigger a callback associated with the *IRQ* it is connected to and let an object trigger a specific behaviour of another object. Fig [3](#fig-3) shows how multiple peripherals of a machine can be connected to its *NVIC* to trigger a call to the corresponding interrupt handlers through dedicated *IRQ*s. Section [8](009%208%20Step%205%3A%20implementing%20SERCOM%20peripherals.md#section-8) below in this document demonstrates a possible use of this mechanism to handle events triggered by the user such as characters sent to a serial port by QEMU.

![Fig. 3](media/tame-the-qemu-sstic-2024-p008-294-146.png)
**Fig. 3.** Example of peripherals connected to a NVIC

## 2.4 Assembling components like Lego bricks

To create a new custom board we will rely on QEMU basic building blocks: device classes. Since any device exposes its own properties, can be added to a machine and connected to other devices through *GPIO*s and *IRQ*s, we can elaborate a new emulated machine in which we may create different devices and plug them together to mimic a real machine, therefore providing all the required devices to get some firmware correctly emulated. Just like assembling Lego bricks to build a machine.

QEMU provides a lot of different building bricks:

- Various *CPU*s, *MCU*s and *SoC*s, usually implemented in `hw/_ARCH_/` depending on the target architecture
- External storage devices such as SPI or I^(2)C Flash memory or NAND memory devices that can be dynamically created and connected to a *SoC* or a *MCU*
- Various UART controllers and devices to support one or more serial interfaces

## 2.5 QEMU source code tree

The QEMU source code tree is quite huge, but there is some logic behind it. This section details the most important sections, what they contain and what role they play in QEMU software architecture.

**/hw** This folder is one of the most important regarding our purpose, as it is where all hardware devices emulation code is stored. Subfolders include:

- `/hw/arm` containing every supported ARM-based system-on-chips and boards.
- `/hw/block` containing block device drivers (usually devices that provides storage capabilities like Flash memory chips).
- `/hw/char` containing character device drivers, mostly serial devices (UART).
- `/hw/i2c` containing various i2c devices implementation.
- `/hw/intc` containing different interrupt controllers.
- `/hw/misc` containing different controllers and devices that do not fit the other categories.
- `/hw/ssi` containing various SPI hardware peripherals implementation.

**/qom and /qobject** These folders provide the main code for the QEMU Object Model and QEMU Object. This code should not be modified as it is part of the core code of QEMU. However, it can be interesting if you want to understand how the QEMU Object Model and objects are managed by QEMU.

**/target** This folder provides the various implementations of target CPUs. Again, this is not a part of QEMU source code we need to modify, but it may be of interest if you need some information regarding how a specific CPU is supported or the different variants it can accept.
