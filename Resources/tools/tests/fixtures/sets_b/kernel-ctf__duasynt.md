## Introduction

In this article we discuss changes in the Linux kernel slab allocator implementation and exploitation challenges associated with kernel heap-related vulnerabilities. We focus on the SLUB (unqueued slab allocator) implementation in this article since it is the most common allocator enabled by default on most Linux distributions and Android devices.

We discuss some major changes in modern kernels that affect exploitability of heap-related vulnerabilities. Some of these changes/features were intentional where others were a side-effect hindering or aiding the exploitation process.

## Background

The two common dynamic object allocation mechanisms in the kernel are:

1.  General-purpose allocations performed using `kmalloc/kzalloc/...` API
2.  Special-purpose allocations via `kmem_cache_create/kmem_cache_alloc`

Special-purpose caches are generally created for frequently allocated/used objects such as `task_struct`, `cred`, `inode`, `sock`, etc.

A standard kernel general-purpose allocation may look similar to the following:

```
kmalloc(sizeof(struct some_struct), GFP_KERNEL)
```

There are other flags besides `GFP_KERNEL` that could make the allocation atomic, request high memory, etc. but `GFP_KERNEL` indicates a normal kernel allocation and represents the most common case for the allocation of a vulnerable object in UAF / heapovf related vulnerabilities.

- If there are less general-purpose caches, there are more candidates for a refill. For example, on Android, all `k*alloc` allocations less than or equal to 128 bytes are served from the `kmalloc-128` cache.
- This could be a disadvantage as well. If all allocations ≤ 128 bytes are served by `kmalloc-128`, the cache becomes *hot* and refills become less reliable, i.e., it is more likely that some other unintended allocation takes the slab spot of the freed vulnerable object before the actual refill.

Finally, special-purpose caches / allocations are created using `kmem_cache_create/kmem_cache_alloc` API. For example, creating a special-purpose cache `test_cache` for objects of size 86 bytes and requesting a single allocation:

```
struct kmem_cache *
kmem_cache_create(const char *name, size_t size, size_t align,
		  unsigned long flags, void (*ctor)(void *));
...

struct kmem_cache *s = kmem_cache_create("test_cache", 86, 0,
                           SLAB_HWCACHE_ALIGN, NULL);
void *test_obj = kmem_cache_alloc(s, GFP_KERNEL);
```

There are no restriction on special-purpose cache sizes - they can be arbitrary without any specific alignment. `SLAB_HWCACHE_ALIGN` indicates that the cache needs to be aligned on the cache line size (which is 64 bytes on both x86_64 and aarch64) and almost all special-purpose caches would be using this flag. This flag is also import from the exploitation perspective, since it may influence cache aliasing/mergeability with one of the general-purpose caches (depending on the kernel version, see below).

```
unsigned long calculate_alignment(slab_flags_t flags,
                unsigned long align, unsigned long size)
{
        /*
         * If the user wants hardware cache aligned objects then follow that
         * suggestion if the object is sufficiently large.
         *
         * The hardware cache alignment cannot override the specified
         * alignment though. If that is greater then use it.
         */
        if (flags & SLAB_HWCACHE_ALIGN) {
                unsigned long ralign = cache_line_size();
                while (size <= ralign / 2)
                        ralign /= 2;
                align = max(align, ralign);
        }

        if (align < ARCH_SLAB_MINALIGN)
                align = ARCH_SLAB_MINALIGN;

        return ALIGN(align, sizeof(void *));
}
```

## SLAB_ACCOUNT

This flag is used to account all objects of a particular kmem cache. When kmem accounting is enabled (or disabled but compiled in), special-purpose caches created with `SLAB_ACCOUNT` will not get aliased with any other caches (special- or general-purpose) that are created without the `SLAB_ACCOUNT` flag. For example, the `test_cache` created with `SLAB_ACCOUNT` will not get merged with `kmalloc-128` this time:

```
struct kmem_cache *s = kmem_cache_create("test_cache", 86, 0,
                           SLAB_HWCACHE_ALIGN|SLAB_ACCOUNT, NULL);
void *test_obj = kmem_cache_alloc(s, GFP_KERNEL);
```

For example, for `kmalloc-8`, the following pre-computed index sequence with starting `pos = 2` would result in the following slab layout:

![kmalloc-8 new slab layout](https://duasynt.com/static/img/freelist_random_example-kmalloc-8.svg)

In the example above, there is no way to deterministically place target and vulnerable objects next to each other (when a new `kmalloc-8` slab is created) by simply performing sequential heap allocations. Instead, a common technique to exploit heap overflows with freelist pointer randomisation enabled is to

1.  Exhaust the cache by allocating objects of the right size to fill in all partial slabs and start allocating new slabs.
2.  Start filling in new slabs with target objects.
3.  Free one target object and allocate the vulnerable object.
4.  Perform the overflow and check which target object was modified.

## Conclusion

Modern kernels introduced changes that hinder successful exploitation of kernel heap-related vulnerabilities. Some of these changes were intentional (such as freelist pointer randomisation) and others were a mere side-effect.

Cache aliasing is one of the most import features from the exploitation perspective. Newer kernels keep general `kmalloc` caches unmergeable as a side-effect of hardened usercopy implementation (regardless `CONFIG_HARDENED_USERCOPY` being enabled or disabled).
