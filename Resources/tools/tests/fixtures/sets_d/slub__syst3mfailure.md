In recent years, with the rise of new kernel mitigations - from [CFI](https://lwn.net/Articles/810077/) to [Google’s SLUB virtual](https://lwn.net/Articles/944647/) to [randomized slab caches](https://lwn.net/Articles/938246/) - there has been a trend shift from slab-level object exploitation to page-level exploitation. All the new attacks have something in common: how the Linux kernel manages pages of memory. In this article, I decided to organize some of my sparse notes about this topic.

## Overview

Behind the scenes, the Linux page allocator utilizes the [buddy memory allocation technique](https://en.wikipedia.org/wiki/Buddy_memory_allocation) to manage blocks of memory in powers of two. The base block (the smallest portion of contiguous memory), consists of a 4KB page, larger blocks are this base unit times powers of two.

The exponent is referred to as the `order`. There are [NR_PAGE_ORDERS](https://elixir.bootlin.com/linux/v6.6.84/source/include/linux/mmzone.h#L37) (11) possible orders, ranging from 0 to [MAX_ORDER](https://elixir.bootlin.com/linux/v6.6.84/source/include/linux/mmzone.h#L29) (10). Consequently, the largest portion of contiguous memory managed by the buddy system corresponds to 4KB * 2¹⁰, or 4MB, which is equivalent to 1024 4KB pages.

The page order is stored in the `page->private` (see [set_buddy_order()](https://elixir.bootlin.com/linux/v6.6.84/source/mm/page_alloc.c#L608) -> [set_page_private()](https://elixir.bootlin.com/linux/v6.6.84/source/include/linux/mm_types.h#L517)) of the first page in the block. The entire block is considered itself a page of order N.

Migration types are defined in the [migratetype](https://elixir.bootlin.com/linux/v6.6.84/source/include/linux/mmzone.h#L47) enum:

- **MIGRATE_UNMOVABLE**: Pages of this type cannot be moved. This group comprises slabs, page tables, etc.

> One of the reasons why these pages cannot be moved, can be found using the QEMU monitor, and the `info tlb` command to obtain the virtual address to physical address mapping.
>
> For example, here is the area where kmalloc slabs are allocated:
>
> ``` txt
> Virtual address   Physical address
>
> ffff888100000000: 0000000100000000 X-PDA---W
> ffff888100200000: 0000000100200000 X-PDA---W
> ffff888100400000: 0000000100400000 X-PDA---W
> ffff888100600000: 0000000100600000 X-PDA---W
> ffff888100800000: 0000000100800000 X--DA---W
> ...
> ```
>
> We have a 1:1 linear mapping. The virtual address is calculated as the physical address plus a constant (`page_offset_base` in this case). Therefore, moving data between these physical page frames would also require updating the corresponding virtual address, which would cause invaid memory accesses in all the processes that still refer to the old virtual address.
>
> For user-space allocations, this does not happen, as when a page is migrated, the physical address changes, but the virtual address remains the same. Only the corresponding page table entry is modified.

- **MIGRATE_MOVABLE**: These pages can be migrated. This type is mainly used for user-space allocations. These pages are easy to move as they are accessed via page tables, therefore, when the physical address is modified, it is only necessary to update the corresponding PTE.
- **MIGRATE_RECLAIMABLE**: These pages cannot be moved, but they can be reclaimed under memory pressure. Their contents can be restored from disk later.
- **MIGRATE_HIGHATOMIC**: Pages with this migration type are reserved for high-order atomic allocations.
- **MIGRATE_CMA**: This migration type is used by pages managed by the CMA allocator. Only movable pages can be allocated from pageblocks with this type.
- **MIGRATE_ISOLATE**: Type temporarily used during the migration of movable pages.
- **MIGRATE_PCPTYPE**: This is a special type used by per-CPU pagesets, we will analyze it more in detail later.

## Nodes, Zones and Free Lists

On NUMA machines, the memory layout of each NUMA node is described by the [pglist_data](https://elixir.bootlin.com/linux/v6.6.84/source/include/linux/mmzone.h#L1266) structure:

``` c
typedef struct pglist_data {
	/*
	 * node_zones contains just the zones for THIS node. Not all of the
	 * zones may be populated, but it is the full list. It is referenced by
	 * this node's node_zonelists as well as other node's node_zonelists.
	 */
	struct zone node_zones[MAX_NR_ZONES];
	/*
	 * node_zonelists contains references to all zones in all nodes.
	 * Generally the first zones will be references to this node's
	 * node_zones.
	 */
	struct zonelist node_zonelists[MAX_ZONELISTS];
	// ...
}
```

All this can be visualized by the following diagram:

![](https://syst3mfailure.io/linux-page-allocator/assets/images/buddy.png)

## Source Code Analysis

> The following analysis is conducted on Linux 6.6.84

## Conclusion

The Linux page allocator is a complex system, and this short analysis is just the tip of the iceberg. In any case, I hope you found it useful! I plan to extend (or maybe I should say `expand()`…) the article by adding more information, new diagrams, and notes as soon as I have time. For every question, correction or clarification, feel free to contact me.

## References

- Physical Memory (<https://docs.kernel.org/mm/physical_memory.html>)
- Page migration (<https://www.kernel.org/doc/html/v6.14-rc7/mm/page_migration.html>)
- Memory management, Buddy allocator, Slab allocator (<https://students.mimuw.edu.pl/ZSO/Wyklady/06_memory2/BuddySlabAllocator.pdf>)
- Physical Memory Management (<https://www.slideshare.net/slideshow/physical-memory-managementpdf/252219128>)
- Memory Management - The Buddy Allocator (<https://grimoire.carcano.ch/blog/memory-management-the-buddy-allocator/>)
- Control-flow integrity for the kernel (<https://lwn.net/Articles/810077/>)
- Prevent cross-cache attacks in the SLUB allocator (<https://lwn.net/Articles/944647/>)
- Randomized slab caches for kmalloc() (<https://lwn.net/Articles/938246/>)
