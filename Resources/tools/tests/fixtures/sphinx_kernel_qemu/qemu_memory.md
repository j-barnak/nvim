# The memory API

The memory API models the memory and I/O buses and controllers of a QEMU machine. It attempts to allow modelling of:

- ordinary RAM
- memory-mapped I/O (MMIO)
- memory controllers that can dynamically reroute physical memory regions to different destinations

## Example memory map

```
system_memory: container@0-2^48-1
 |
 +---- lomem: alias@0-0xdfffffff ---> #ram (0-0xdfffffff)
 |
 +---- himem: alias@0x100000000-0x11fffffff ---> #ram (0xe0000000-0xffffffff)
 |
 +---- vga-window: alias@0xa0000-0xbffff ---> #pci (0xa0000-0xbffff)
 |      (prio 1)
 |
 +---- pci-hole: alias@0xe0000000-0xffffffff ---> #pci (0xe0000000-0xffffffff)

pci (0-2^32-1)
 |
 +--- vga-area: container@0xa0000-0xbffff
 |      |
 |      +--- alias@0x00000-0x7fff  ---> #vram (0x010000-0x017fff)
 |      |
 |      +--- alias@0x08000-0xffff  ---> #vram (0x020000-0x027fff)
 |
 +---- vram: ram@0xe1000000-0xe1ffffff
 |
 +---- vga-mmio: mmio@0xe2000000-0xe200ffff

ram: ram@0x00000000-0xffffffff
```

This is a (simplified) PC memory map. The 4GB RAM block is mapped into the system address space via two aliases: “lomem” is a 1:1 mapping of the first 3.5GB; “himem” maps the last 0.5GB at address 4GB. This leaves 0.5GB for the so-called PCI hole, that allows a 32-bit PCI bus to exist in a system with 4GB of memory.

The memory controller diverts addresses in the range 640K-768K to the PCI address space. This is modelled using the “vga-window” alias, mapped at a higher priority so it obscures the RAM at the same addresses. The vga window can be removed by programming the memory controller; this is modelled by removing the alias and exposing the RAM underneath.

The pci address space is not a direct child of the system address space, since we only want parts of it to be visible (we accomplish this using aliases). It has two subregions: vga-area models the legacy vga window and is occupied by two 32K memory banks pointing at two sections of the framebuffer. In addition the vram is mapped as a BAR at address e1000000, and an additional BAR containing MMIO registers is mapped after it.

Note that if the guest maps a BAR outside the PCI hole, it would not be visible as the pci-hole alias clips it to a 0.5GB range.

## API Reference

### `struct MemoryRegionSection`

describes a fragment of a `MemoryRegion`

**Definition**:

```
struct MemoryRegionSection {
    Int128 size;
    MemoryRegion *mr;
    FlatView *fv;
    hwaddr offset_within_region;
    hwaddr offset_within_address_space;
    bool readonly;
    bool nonvolatile;
    bool unmergeable;
};
```

**Members**

- **`size`**

  the size of the section; will not exceed **mr**’s boundaries

- **`mr`**

  the region, or `NULL` if empty

- **`fv`**

  the flat view of the address space the region is mapped in

- **`offset_within_region`**

  the beginning of the section, relative to **mr**’s start

- **`offset_within_address_space`**

  the address of the first byte of the section relative to the region’s address space

- **`readonly`**

  writes to this section are ignored

- **`nonvolatile`**

  this section is non-volatile

- **`unmergeable`**

  this section should not get merged with adjacent sections

### `struct AddressSpace`

describes a mapping of addresses to `MemoryRegion` objects

**Definition**:

```
struct AddressSpace {
};
```

**Members**

### `flatview_cb`

**Typedef**: callback for flatview_for_each_range()

**Syntax**

> `bool flatview_cb (Int128 start, Int128 len, const MemoryRegion *mr, hwaddr offset_in_region, void *opaque)`

**Parameters**

- **`Int128 start`**

  start address of the range within the FlatView

- **`Int128 len`**

  length of the range in bytes

- **`const MemoryRegion *mr`**

  MemoryRegion covering this range

- **`hwaddr offset_in_region`**

  offset of the first byte of the range within **mr**

- **`void *opaque`**

  data pointer passed to flatview_for_each_range()

**Return**

true to stop the iteration, false to keep going.

### `void memory_region_init_io(MemoryRegion *mr, Object *owner, const MemoryRegionOps *ops, void *opaque, const char *name, uint64_t size)`

Initialize an I/O memory region.

**Parameters**

- **`MemoryRegion *mr`**

  the `MemoryRegion` to be initialized.

- **`Object *owner`**

  the object that tracks the region’s reference count

- **`const MemoryRegionOps *ops`**

  a structure containing read and write callbacks to be used when I/O is performed on the region.

- **`void *opaque`**

  passed to the read and write callbacks of the **ops** structure.

- **`const char *name`**

  used for debugging; not visible to the user or ABI

- **`uint64_t size`**

  size of the region.

**Description**

Accesses into the region will cause the callbacks in **ops** to be called. if **size** is nonzero, subregions will be clipped to **size**.
