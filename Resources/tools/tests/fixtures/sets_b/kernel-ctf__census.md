# The Linux kernel memory allocators from an exploitation perspective

In anticipation of [Dan Rosenberg's](https://twitter.com/djrbliss) talk on exploiting the Linux kernel's SLOB memory allocator at the [Infiltrate security conference](http://immunityinc.com/infiltrate/) and because I recently had a discussion with some friends about the different kernel memory allocators in Linux, I decided to write this quick introduction. I will present some of the allocators' characteristics and also provide references to public work on exploitation techniques.

![](https://www.census-labs.com/api/cms-media/media/original_images/slabs.jpg)

At the time of this writing, the Linux kernel has three different memory allocators in the official code tree, namely SLAB, SLUB and SLOB. These allocators are on a memory management layer that is logically on top of the system's low level page allocator and are mutually exclusive (i.e. you can only have one of them enabled/compiled in your kernel). They are used when a kernel developer calls `kmalloc()` or a similar function. Unsurprisingly, they can all be found in the [mm directory](http://lxr.linux.no/linux+v3.1.6/mm/). All of them follow, to various extends and by extending or simplifying, the [traditional slab allocator design](http://citeseerx.ist.psu.edu/viewdoc/summary?doi=10.1.1.29.4759) (notice the lowercase "slab"; that's the term for the general allocator design approach, while "SLAB" is a slab implementation in the Linux kernel). Slab allocators allocate prior to any request, for example at kernel boot time, large areas of virtual memory (called "slabs", hence the name). Each one of these slabs is then associated to a kernel structure of a specific type and size. Furthermore, each slab is divided into the appropriate number of slots for the size of the kernel structure it is associated with. As an example consider that a slab for the structure `task_struct` has 31 slots. The size of a `task_struct` is 1040 bytes, so assuming that a page is 4096 bytes (the default) then a `task_struct` slab is 8 pages long. Apart from the structure-specific slabs, like the one above for `task_struct`, there are also the so called general purpose slabs which are used to serve arbitrary-sized `kmalloc()` requests. These requests are adjusted by the allocator for alignment and assigned to a suitable slab.

Let's take a look at the slabs of a recent Linux kernel:

``` plaintext
struct slab
{
    union
    {
        struct
        {
            struct list_head list;
            unsigned long colouroff;
            void *s_mem;            /* including colour offset */
            unsigned int inuse;     /* num of objs active in slab */
            kmem_bufctl_t free;
            unsigned short nodeid;
        };

        struct slab_rcu __slab_cover_slab_rcu;
    };
};
```

Since there are no metadata on the slab itself, a `page`'s `freelist` pointer is used to point to the first free object of the slab. A free object of a slab has a small header with metadata that contain a pointer to the next free object of the slab. The `index` variable holds the offset to these metadata within a free object. `inuse` and `objects` hold respectively the allocated and total number of objects of the slab. `frozen` is a flag that specifies whether the page can be used by SLUB's list management functions. Specifically, if a page has been frozen by a CPU core, only this core can retrieve free objects from the page, while the other available CPU cores can only add free objects to it. The last interesting for our discussion variable is `slab` which is of type `struct kmem_cache` and is a pointer to the slab on the page.

The function `on_freelist()` is used by SLUB to determine if a given object is on a given page's `freelist` and provides a nice introduction to the use of the above elements. The following snippet is an example invocation of `on_freelist()` (taken from [here](http://lxr.linux.no/linux+v3.1.6/mm/slub.c#L3269)):

``` plaintext
slab_lock(page);

if(on_freelist(page->slab, page, object))
{
    object_err(page->slab, page, object, "Object is on free-list");
    rv = false;
}
else
{
    rv = true;
}

slab_unlock(page);
```

Locking is required to avoid inconsistencies since `on_freelist()` makes some modifications and it could be interrupted. Let's take a look at an excerpt from `on_freelist()` (the full version is [here](http://lxr.linux.no/linux+v3.1.6/mm/slub.c#L929)):

I think this is a good place to stop since I don't want to go into too many details and because I really look forward to [Dan Rosenberg's talk](http://immunityinc.com/infiltrate/speakers.html).

Edit: Dan has published a whitepaper to accompany his talk with all the details on SLOB exploitation; you can find it [here](http://vsecurity.com/download/papers/slob-exploitation.pdf).

Wrapping this post up, I would like to mention that there are other slab allocators proposed and implemented for Linux apart from the above three. [SLQB](http://thread.gmane.org/gmane.linux.kernel/780475) and [SLEB](http://thread.gmane.org/gmane.linux.kernel.mm/48394/) come to mind, however [as the benevolent dictator has ruled](http://thread.gmane.org/gmane.linux.kernel.mm/48515) they are not going to be included in the mainline Linux kernel tree until one of the existing three has been removed.

Exploitation techniques and methodologies like the ones I mentioned in this post can be very helpful when you have a vulnerability you're trying to develop a reliable exploit for. However, you should keep in mind that every vulnerability has its own set of requirements and conditions and therefore every exploit is a different story/learning experience. Understanding a bug and actually developing an exploit for it are two very different things.

Thanks to Dan and Dimitris for their comments.

The following resources were not linked directly in the discussion, but would be helpful in case you want to look more into the subject.

<http://lxr.linux.no/linux+v3.1.6/>  
<http://lwn.net/Articles/229984/>  
<http://lwn.net/Articles/311502/>  
<http://lwn.net/Articles/229096/>  
<http://phrack.org/issues.html?issue=66&id=15#article>  
<http://phrack.org/issues.html?issue=66&id=8#article>
