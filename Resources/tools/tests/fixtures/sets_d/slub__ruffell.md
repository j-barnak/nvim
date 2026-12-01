Recently I was asked to do some homework to prepare for an interview on Linux kernel internals, and I was given the following to analyse:

> Specifically, we would like you to study and be able to discuss the code path that is exercised when a kernel caller allocates an object from the kernel memory allocator using a call of the form:
>
> ``` plaintext
> object = kmalloc(sizeof(*object), GFP_KERNEL);
> ```
>
> For this discussion, assume that (a) sizeof(*object) is 128, (b) there is no process context associated with the allocation, and (c) we’re referencing an Ubuntu 4.4 series kernel, as found at
>
> git://kernel.ubuntu.com/ubuntu/ubuntu-xenial.git
>
> In addition, we will discuss the overall architecture of the SLUB allocator and memory management in the kernel, and the specifics of the slab_alloc_node() function in mm/slub.c.

I spent quite a lot of time, maybe 8-10 hours, studying how the SLUB memory allocator functions, and looking at the implementation of `kmalloc()`. It’s a pretty interesting process, and it is well worth writing up.

Let’s get started, and I will try to keep this simple.

# Virtual Memory Principles

The translation is done with a linear page table:

![linear page table](https://ruffell.nz/assets/images/2019_068.png)

The general process for SLAB is this:

1.  The kernel is asked for memory for an object of size x
2.  The SLAB allocator looks in the slab index for the slab that holds objects of size x
3.  The SLAB allocator gets a pointer to the slab where objects are stored
4.  The SLAB allocator finds the first place with an empty slot
5.  The SLAB allocator returns the address of the empty slot, with some housekeeping to do on the side.

A similar process is used for freeing memory, namely, marking the slot as unused.

Now, SLAB had some scalability problems, and is best put by the creator of SLUB, Christoph Lameter:

> SLAB Object queues exist per node, per CPU. The alien cache queue even has a queue array that contain a queue for each processor on each node.
>
> For very large systems the number of queues and the number of objects that may be caught in those queues grows exponentially.
>
> On our systems with 1k nodes / processors we have several gigabytes just tied up for storing references to objects for those queues
>
> This does not include the objects that could be on those queues.
>
> One fears that the whole memory of the machine could one day be consumed by those queues.

Information about all active slabs are kept in a list in the `kmem_cache` structure. Per-slab metadata is kept to three basic fields in `struct page`, and are:

``` c
void *freelist;
short unsigned int inuse;
short unsigned int offset;
```

`freelist` is a pointer to the first available object inside a slab, `inuse` is a counter which keeps track of the number of objects being used, and `offset` is the offset to the next free object. This can be calculated by

``` c
next_object = freelist + offset;
```

When `inuse` is 0, it means that all objects are not being used, and if necessary, the slab can be freed and the pages returned back to the system if memory gets low.

Remember that the homework was for the call:

``` plaintext
object = kmalloc(128, GFP_KERNEL);
```

`kmalloc()` is the recommended function to call when you want to allocate an object which is smaller than a page.

`kmalloc()` is defined in /include/linux/slab.h:446

``` c
static __always_inline void *kmalloc(size_t size, gfp_t flags)
{
	if (__builtin_constant_p(size)) {
		if (size > KMALLOC_MAX_CACHE_SIZE)
			return kmalloc_large(size, flags);
#ifndef CONFIG_SLOB
		if (!(flags & GFP_DMA)) {
			int index = kmalloc_index(size);

			if (!index)
				return ZERO_SIZE_PTR;

			return kmem_cache_alloc_trace(kmalloc_caches[index],
					flags, size);
		}
#endif
	}
	return __kmalloc(size, flags);
}
```

# Finishing Up

That is a general overview of what happens when `kmalloc()` is called. It requires a surprising amount of theory to be able to understand its implementation, and even then, the implementation is quite tricky to understand fully.

I was surprised by the complexity of kernel memory allocators, but in the end I suppose it all makes perfect sense.

Being able to pre-allocate objects of fixed sizes and then offer up available objects to callers is much less work than allocating individual objects on demand. SLUB is a great part of the Linux kernel.

I learned quite a lot about memory management in the Linux kernel studying up for this homework. I’m happy I did it, as now /mm isn’t as scary as it was before.

Hope you liked the read!

Matthew Ruffell
