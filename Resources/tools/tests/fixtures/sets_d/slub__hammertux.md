# `#include <linux/slab.h>`

Author: Andrea Di Dio

If you have any further questions or suggestions after reading this writeup feel free to contact me at a.didio@student.vu.nl or on Twitter ([@hammertux](https://twitter.com/hammertux)). I will try to answer any questions or adopt any suggestions :)

## Introduction

Seeing as the Slab allocator is a fairly hard and advanced topic to grasp but also essential to start programming in the Linux kernel, I wrote this document which explains how it works. I will briefly explain what the buddy allocator is in order to make it clear why a slab allocator is handy in the linux kernel and then continue with a more detailed explanation of the slab allocator(s). This writeup has been written based on the 5.3.13 Linux kernel (latest stable release at the time of writing — *Fri 15 Nov 22:13:17 CET 2019*). I will illustrate what happens on x86-64 systems in which the page sizes are:

- Normal Pages: 4KB (defined as the PAGE_SIZE constant in the kernel).
- Huge Pages: 2MB or 1GB.

The buddy allocator keeps track of free areas via an array of “queues” of type `struct free_area` which keeps track of the free chunks (in reality we are talking about page frames –> `struct page`). It goes from 0 (min order) to 10 (MAX_ORDER - 1).

``` c
struct free_area {
		struct list_head free_list[MIGRATE_TYPES];
		unsigned long nr_free;
};

```

Note that the buddy allocator (and the slab allocator) allocate physically contiguous memory blocks. The third allocator in the Linux kernel, vmalloc() (which won’t be discussed for the time being) on the other hand, allocates memory that is ONLY virtually contiguous but not necessarily physical. It is primarily used for very large allocations, and cannot be used in cases where virtual addressing is not possible (e.g., devices)

![buddy](https://hammertux.github.io/img/buddy.png)

As it might be clear by now, the buddy allocator has one big problem. Say we want to allocate 33 pages. Seen as the buddy allocator works with the order queues explained above, the minimum amount of pages we can get is 2^6 = 64 because 33 > 2^5 (=32). This *“wastes”* 31 pages (i.e., for an allocation of 33 pages, we would have an overhead of 31/64 * 100 = 48\\%). This is also known as **internal fragmentation**. This problem in Linux is addressed using the **slab allocator** which slices pages into smaller blocks of memory (slabs) for allocation.

## The Slab Allocator

The slab allocator in Linux sits on top of the buddy allocator and the basic idea behind it is to keep caches of commonly used objects available for allocation in the kernel. This is particularly useful because the Linux kernel allocates and frees many structures continuously (for example, the `struct task_struct` which is the structure that represents a process, `inodes`, `dentries`, etc…). By caching the freed object, it is possible for the basic structure to be preserved between uses thus allowing for quick allocation of new copies of the same structures. I.e., By reusing the freed objects, in some cases, the kernel doesn’t necessarily have to reinitialise them from scratch. Over the years (and many kernel versions…) the Linux slab allocator has evolved, and changed substantially. There have been three different implementations to this day:

1.  **SLOB Allocator**: Was the original slab allocator as implemented in *Solaris OS*. Now used for embedded systems where memory is scarce, performs well when allocating very small chunks of memory. Based on the *first-fit* allocation algorithm.
2.  **SLAB Allocator**: An improvement over the SLOB allocator, aims to be very *“cache-friendly”*.
3.  **SLUB Allocator**: Has better execution time than the SLAB allocator by reducing the number of queues/chains used.

### **Caches**

The slab allocator provides two main classes of caches:

1.  **Dedicated**: These are caches that are created in the kernel for commonly used objects (e.g., `mm_struct`, `vm_area_struct`, etc…). Structures allocated in this cache are initialised and when they are freed, they remain initialised so that the next allocation will be faster.
2.  **Generic** (*size-N* and *size-N(DMA)*): These are general purpose caches, which in most cases are of sizes corresponding to powers of two.

This separation can be seen in the dedicated file for slab in the proc file system:

``` bash
sudo cat /proc/slabinfo #I will only show partial output for brevity

# name <active_objs> <num_objs> <objsize> <objperslab> <pagesperslab> : tunables <limit> <batchcount> <sharedfactor>
# : slabdata <active_slabs> <num_slabs> <sharedavail>


vm_area_struct     65543  66082    208   19    1 : tunables    0    0    0 : slabdata   3478   3478      0
mm_struct            213    225   2112   15    8 : tunables    0    0    0 : slabdata     15     15      0
files_cache          228    230    704   23    4 : tunables    0    0    0 : slabdata     10     10      0
signal_cache         399    448   1024   16    4 : tunables    0    0    0 : slabdata     28     28      0
sighand_cache        414    435   2112   15    8 : tunables    0    0    0 : slabdata     29     29      0
task_struct         1102   1125   5952    5    8 : tunables    0    0    0 : slabdata    225    225      0
dma-kmalloc-256        0      0    256   16    1 : tunables    0    0    0 : slabdata      0      0      0
dma-kmalloc-128        0      0    128   32    1 : tunables    0    0    0 : slabdata      0      0      0
dma-kmalloc-64         0      0     64   64    1 : tunables    0    0    0 : slabdata      0      0      0
dma-kmalloc-32         0      0     32  128    1 : tunables    0    0    0 : slabdata      0      0      0
dma-kmalloc-16         0      0     16  256    1 : tunables    0    0    0 : slabdata      0      0      0
dma-kmalloc-8          0      0      8  512    1 : tunables    0    0    0 : slabdata      0      0      0
kmalloc-256         1801   2064    256   16    1 : tunables    0    0    0 : slabdata    129    129      0
kmalloc-192         4410   4410    192   21    1 : tunables    0    0    0 : slabdata    210    210      0
kmalloc-128         2689   2752    128   32    1 : tunables    0    0    0 : slabdata     86     86      0
kmalloc-96          6952   7350     96   42    1 : tunables    0    0    0 : slabdata    175    175      0
kmalloc-64         25933  26496     64   64    1 : tunables    0    0    0 : slabdata    414    414      0
kmalloc-32         15150  15616     32  128    1 : tunables    0    0    0 : slabdata    122    122      0
kmalloc-16         18432  18432     16  256    1 : tunables    0    0    0 : slabdata     72     72      0
kmalloc-8          10149  10240      8  512    1 : tunables    0    0    0 : slabdata     20     20      0

```

- `unsigned int gfporder` : defines the order (in powers of two – 2^n) of pages per slab. This is used by the slab allocator to request memory from the buddy allocator.
- `void (*ctor)(void *obj)` : defines the constructor of the object which we want to allocate.
- `int object size` : size of the object being allocated through the slab cache.
- `size_t colour` and `unsigned int colour_off` : used for cache coloring (I will skip the details of cache coloring for the time being).
- `struct array_cache __percpu *cpu_cache` : Used to reduce the number of linked list traversals/operations. Has **LIFO ordering** to take advantage of cache hotness and aims to hand out “cache warm” objects. The member `void *entry[]` of this structure holds an array of recently freed pointers (i.e., free’d objects which are cache hot). Note that these pointers don’t preserve locality of access as the entry pointers can point to free objects in multiple page frames.
- `struct kmem_cache_node *node[MAN_NUMNODES]` : Used to keep track of slabs in different states, i.e., It keeps three linked lists (`struct list_head slabs_partial`, `struct list_head slabs_full` and `struct list_head slabs_free`) where each list holds, respectively, the slabs that are partially filled, the slabs which are full and the slabs that are free and can be allocated. It also contains an array of alien caches (`struct alien_cache **alien`) which is used to keep array caches for other nodes in the system.
- Other fields are present for data management and debugging purposes but don’t add much to the understanding of the slab caches.

## Concluding Thoughts

In this writeup I have covered the basics of two of the memory allocators that live in the Linux kernel, i.e., Buddy allocator and Slab allocator. By this point it should be somewhat clear how they work together in order to increase memory usage. I have covered how SLAB and SLUB differ and gave a brief explanation of SLOB. I might cover vmalloc() in the future as well, possibly in a separate post. Hopefully the `mm` subtree is now *slightly* less scary :).

## References

- [Linux Kernel 5.3.13 Source Code](https://elixir.bootlin.com/linux/v5.3.13/source)
- [LWN – Toward a more efficient slab allocator](https://lwn.net/Articles/629152/)
- [LWN – Cramming more into struct page](https://lwn.net/Articles/565097/)
- [Christopher Lameter’s awesome slides](https://events.static.linuxfound.org/sites/events/files/slides/slaballocators.pdf)
- [Buddy allocator, Slab allocator](http://students.mimuw.edu.pl/ZSO/Wyklady/05_pamiec/5_pamiec_en.html)
- [LWN – slab: overload struct slab over struct page to reduce memory usage](https://lwn.net/Articles/564381/)
- Mel Gorman, Understanding the Linux Virtual Memory Manager (kern 2.6)
