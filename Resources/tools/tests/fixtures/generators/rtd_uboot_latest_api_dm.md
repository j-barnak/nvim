# Driver Model

## Uclass and Driver

### `struct uclass`

a U-Boot drive class, collecting together similar drivers

**Definition**

```
struct uclass {
  void *priv_;
  struct uclass_driver *uc_drv;
  struct list_head dev_head;
  struct list_head sibling_node;
};
```

**Members**

- **`priv_`**

  Private data for this uclass (do not access outside driver model)

- **`uc_drv`**

  The driver for the uclass itself, not to be confused with a ‘struct driver’

- **`dev_head`**

  List of devices in this uclass (devices are attached to their uclass when their bind method is called)

- **`sibling_node`**

  Next uclass in the linked list of uclasses

**Description**

A uclass provides an interface to a particular function, which is implemented by one or more drivers. Every driver belongs to a uclass even if it is the only driver in that uclass. An example uclass is GPIO, which provides the ability to change read inputs, set and clear outputs, etc. There may be drivers for on-chip SoC GPIO banks, I2C GPIO expanders and PMIC IO lines, all made available in a unified way through the uclass.

### `DM_UCLASS_DRIVER_REF`

`DM_UCLASS_DRIVER_REF (_name)`

> Get a reference to a uclass driver

**Parameters**

- **`_name`**

  Name of the uclass_driver. This must be a valid C identifier, used by the linker_list.

**Description**

This is useful in data structures and code for referencing a uclass_driver at build time. Before this is used, an extern UCLASS_DRIVER() must have been declared.

For example:

```
extern UCLASS_DRIVER(clk);
struct uclass_driver *drvs[] = {
    DM_UCLASS_DRIVER_REF(clk),
};
```

## Device

### `const void *dev_read_prop(const struct udevice *dev, const char *propname, int *lenp)`

- read a property from a device’s node

**Parameters**

- **`const struct udevice *dev`**

  device to check

- **`const char *propname`**

  property to read

- **`int *lenp`**

  place to put length on success

**Return**

pointer to property, or NULL if not found
