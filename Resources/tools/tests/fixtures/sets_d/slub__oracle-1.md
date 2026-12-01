## Introduction

The Linux kernel uses the slab allocator to avoid memory fragmentation and to speedup allocation of frequently used objects. Since the slab allocator is one of the main memory allocation mechanisms (others being page/buddy allocator and the vmalloc allocator), memory corruption bugs often involve slab objects and in such cases it is helpful to know the internals of the slab allocator so that we can retrieve as much information as possible from the available data (usually a vmcore). Further, knowing the different debugging mechanisms that can be used for debugging the slab allocator is also beneficial as it helps in catching issues at runtime. This series of 2 articles describes the internals of the slab allocator and slab debugging mechanisms currently available in the kernel. In the first part we will look into details of how the slab allocator has been designed and how it works. In second part we will see how each of the debugging mechanisms, covered here, detect different types of memory errors. We will also see the advantages and limitations of each of these mechanisms so that one can decide which mechanism to use in which case.

In this article we will look into the internals of the slub allocator. This article is based on the v5.19 kernel but can it be used as a reference for other kernel versions as well.

## Linux SLUB allocator

The Linux kernel is responsible for managing the available physical memory that it needs to satisfy memory allocation/de-allocation requests coming from different sources like device drivers, usermode processes, filesystems etc. It needs to ensure that it efficiently serves these requests under the specified constraints (if any) and to do so it relies on different types of memory allocators. Each allocator has its own interface and underlying implementation. The three main memory allocators used by the kernel are:

1.  Page allocator
2.  Slab allocator
3.  Vmalloc allocator

## slab object layout for the SLUB allocator

A slub object consists of one or more of the following parts:

![Fig 1: Layout of slab object for SLUB allocator](https://blogs.oracle.com/wp-content/uploads/sites/49/2025/10/slab-object-layout.png)

Fig 1: Layout of slab object for SLUB allocator

Out of these only “Object content” is always present. This is the actual payload of a slab object. The presence/absence of other fields depends on SLUB debugging options that have been enabled.

### REDZONE left padding

This field is present whenever the RED zoning slub_debug (slub_debug = Z) option has been enabled. If enabled it exists at the beginning of the object.

kmem_cache→ red_left_pad indicates the size of this field. The actual object content lies at an offset of kmem_cache→ red_left_pad from the start of the object address. Also when this field is present for a slab cache the free pointer (pointer to the next free object) does not point to the start address of the object, rather than that it points to an offset of kmem_cache→ red_left_pad from the start of the object address. This allows clients of the SLUB allocator to work seamlessly with addresses obtained from the SLUB allocator.

Freepointer : Slub allocation tracker (struct track) : Kasan allocation meta

The SLUB allocator uses the following locks:

- **slab_mutex**: This is a global mutex and is used to protect the list of slab caches (i.e. slab_caches), to synchronize metadata changes to slab cache structures and to synchronize memory hotplug callbacks
- **kmem_cache_node→list_lock**: This spinlock protects the partial and full slab list on each node. It also protects the partial slab counter. Since this lock is centralized (being per-node rather than per-cpu) it has significant overhead associated with it
- **kmem_cache_cpu→lock**: This is a spinlock which protects per-cpu kmem_cache_cpu (i.e. kmem_cache.cpu_slab) against preemption or irq on the same CPU
- **slab_lock(slab)**: This is a wrapper around page lock, thus it is a bit spinlock that protects freelist, inuse, objects and frozen attributes of a slab. This is needed when we can’t use cmpxchg for these attributes either because the underlying architecture does not support it or because some slub debugging option has been enabled
- **object_map_lock**: This is a global spinlock that is used only in case of debugging

The figure below shows detailed layout of a slab cache:

![Fig 4: slab cache layout and objects for SLUB allocator](https://blogs.oracle.com/wp-content/uploads/sites/49/2025/10/slab-cache-layout-and-ds.png)

Fig 4: slab cache layout and objects for SLUB allocator

## Freeing a slub object

Just like allocation, multiple scenarios can arise while freeing a slub object. One or more objects may be getting freed from:

- per-cpu active slab
- per-cpu partial slab list
- per-node partial slab list
- Full slab

## Conclusion

This article described the organization of SLUB allocator and how allocation/freeing mechanisms work. The way SLUB objects and associated metadata (if any) is organized and managed, memory corruption involving objects and/or metadata can lead to all sorts of weird outcomes which mostly result in system crashs. For example as the objects within a slab are lying adjacent to each other an out-of-bound (OOB) access in one object can corrupt the content of an allocated object and this can lead to various issues arising due to the wrong state of the impacted object. An OOB access can also corrupt the freepointer (FP) residing at the beginning of an object, this in turn will corrupt the freelist and cause a crash when the object allocation path would try to dereference the object pointed to by this corrupted freelist. A use-after-free (UAF) error can also lead to similar issues where a dangling pointer ends up corrupting an allocated object or corrupting the freepointer of a free object. Also as the freed objects are put at the head of a freelist, freeing the same object twice or freeing an invalid object (whose address is not a slab address or whose address is not the start address of an object) can cause freelist corruption.

SLUB allocator, on its own, will not be able to detect and report such errors and this brings into fold different debugging mechanisms (slub_debug, KASAN and KFENCE) that can be used with SLUB allocator. These debugging mechanisms will be described in next article(s).

## References

- [Different slab alloctors](https://www.youtube.com/watch?v=VRw3oaRsV9g&t=12451s)
- [The Slub Allocator (https://lwn.net/Articles/229984/)](https://lwn.net/Articles/229984/)
- [Slab allocators in the Linux Kernel: SLAB, SLOB, SLUB (https://events.static.linuxfound.org/sites/events/files/slides/slaballocators.pdf)](https://events.static.linuxfound.org/sites/events/files/slides/slaballocators.pdf)
