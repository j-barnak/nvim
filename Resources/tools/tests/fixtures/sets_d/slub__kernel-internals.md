# SLUB Allocator Internals

> struct kmem_cache, freelist mechanics, per-CPU caches, and slab debugging

## Why a slab allocator?

`kmalloc` could just call the page allocator for every allocation, but that's wasteful:

- Page allocator minimum granularity: 4096 bytes
- Typical kernel allocation: 32–512 bytes
- Objects of the same type are created and freed repeatedly

The slab allocator solves this by: 1. Allocating objects from pre-divided pages ("slabs") 2. Caching freed objects for immediate reuse (no page allocator round-trip) 3. Exploiting constructor patterns: objects are often the same type

Linux uses **SLUB** (the "unqueued" slab allocator) since 2.6.23.

## Architecture overview

```
kmalloc(128, GFP_KERNEL)
         │
         ▼
kmalloc-128 cache (struct kmem_cache)
         │
    ┌────┴─────────────────────────────────┐
    │ Per-CPU slab (struct kmem_cache_cpu) │  ← current CPU
    │   freelist: →obj1 →obj2 →obj3        │  ← hot, no lock
    └────┬─────────────────────────────────┘
         │ (per-CPU depleted)
    ┌────▼───────────────────────────────────────────┐
    │ Per-node partial list (struct kmem_cache_node) │
    │   partial slabs with some free objects         │
    └────┬───────────────────────────────────────────┘
         │ (no partial slabs)
         ▼
    Page allocator (get a new slab page)
```

## struct kmem_cache_cpu (per-CPU fast path)

```
struct kmem_cache_cpu {
    void        **freelist;     /* pointer to first free object */
    unsigned long tid;          /* transaction ID (ABA prevention) */
    struct slab *slab;          /* current slab being used */
    /* ... */
};
```

The freelist is an **embedded linked list**: each free object's first bytes contain a pointer to the next free object (or NULL at the end of the list).

```
Slab page layout (objects = 128 bytes, SLUB):
┌────────┬────────┬────────┬────────┬──────────────────┐
│ obj[0] │ obj[1] │ obj[2] │ obj[3] │ ... until end    │
│ free   │ used   │ free   │ free   │                  │
│ →obj[2]│ [data] │ →obj[3]│ NULL   │                  │
└────────┴────────┴────────┴────────┴──────────────────┘
                     ↑
cpu_slab->freelist = &obj[0] → obj[2] → obj[3] → NULL
```

## SLUB debugging

```
# Enable SLUB debugging at boot (heavy overhead!):
# SLUB_DEBUG in config, then:
# slub_debug=FZP (FreeZone, Poison, track Padding)
# or per-cache: slub_debug=FZP,my_struct

# /proc/slabinfo: cache statistics
cat /proc/slabinfo
# name            <active_objs> <num_objs> <objsize> <objperslab> ...
# kmalloc-128        12453       13000       128         32        ...
# my_struct             123         256       256         16        ...

# More detailed: slabtop (like top for slab)
slabtop
# Active / Total Objects (% used)    : 1234567 / 1500000 (82.3%)
# Active / Total Slabs (% used)      : 12345 / 15000 (82.3%)
# ...

# Find which cache holds a pointer:
# (in crash or gdb with vmlinux):
# crash> kmem -s <pointer>

# SLUB debug info for a cache:
ls /sys/kernel/slab/
cat /sys/kernel/slab/kmalloc-128/alloc_fastpath   # per-CPU alloc count
cat /sys/kernel/slab/kmalloc-128/free_fastpath
cat /sys/kernel/slab/kmalloc-128/slabs            # total slab pages
cat /sys/kernel/slab/kmalloc-128/objects          # total objects
cat /sys/kernel/slab/kmalloc-128/object_size      # 128

# KASAN: detects use-after-free and out-of-bounds in slab:
# CONFIG_KASAN=y causes SLUB to insert red zones and poison memory
```

## Further reading

- [kmalloc and slab](https://kernel-internals.org/mm/slab/) — user-facing API
- [Page Allocator](https://kernel-internals.org/mm/page-allocator/) — SLUB gets pages from here
- [KASAN](https://kernel-internals.org/mm/kasan/) — slab memory error detection
- [KFENCE](https://kernel-internals.org/mm/kfence/) — lightweight slab sampling-based detection
- `mm/slub.c` — SLUB implementation (~10,000 lines)
- `Documentation/mm/slub.rst` — SLUB documentation
