# The Linux kernel memory allocators from an exploitation perspective

03 Jan 2012

In anticipation of [Dan Rosenberg’s](https://twitter.com/djrbliss) talk on exploiting the Linux kernel’s SLOB memory allocator at the [Infiltrate security conference](http://infiltratecon.com/) and because I recently had a discussion with some friends about the different kernel memory allocators in Linux, I decided to write this quick introduction. I will present some of the allocators’ characteristics and also provide references to public work on exploitation techniques.

![](https://argp.github.io/public/slabs.jpg)

At the time of this writing, the Linux kernel has three different memory allocators in the official code tree, namely SLAB, SLUB and SLOB. These allocators are on a memory management layer that is logically on top of the system’s low level page allocator and are mutually exclusive (i.e. you can only have one of them enabled/compiled in your kernel). They are used when a kernel developer calls `kmalloc()` or a similar function. Unsurprisingly, they can all be found in the [mm directory](http://lxr.linux.no/linux+v3.1.6/mm/). All of them follow, to various extends and by extending or simplifying, the [traditional slab allocator design](http://citeseerx.ist.psu.edu/viewdoc/summary?doi=10.1.1.29.4759) (notice the lowercase “slab”; that’s the term for the general allocator design approach, while “SLAB” is a slab implementation in the Linux kernel). Slab allocators allocate prior to any request, for example at kernel boot time, large areas of virtual memory (called “slabs”, hence the name). Each one of these slabs is then associated to a kernel structure of a specific type and size. Furthermore, each slab is divided into the appropriate number of slots for the size of the kernel structure it is associated with.

As an example consider that a slab for the structure `task_struct` has 31 slots. The size of a `task_struct` is 1040 bytes, so assuming that a page is 4096 bytes (the default) then a `task_struct` slab is 8 pages long. Apart from the structure-specific slabs, like the one above for `task_struct`, there are also the so called general purpose slabs which are used to serve arbitrary-sized `kmalloc()` requests. These requests are adjusted by the allocator for alignment and assigned to a suitable slab.

Let’s take a look at the slabs of a recent Linux kernel:

``` bash
$ cat /proc/slabinfo
slabinfo - version: 2.1
...
fat_inode_cache       57     57    416   19    2 : tunables    0    0    0 : slabdata      3      3      0
fat_cache            170    170     24  170    1 : tunables    0    0    0 : slabdata      1      1      0
VMBlockInodeCache      7      7   4480    7    8 : tunables    0    0    0 : slabdata      1      1      0
blockInfoCache         0      0   4160    7    8 : tunables    0    0    0 : slabdata      0      0      0
AF_VMCI                0      0    704   23    4 : tunables    0    0    0 : slabdata      0      0      0
fuse_request          80     80    400   20    2 : tunables    0    0    0 : slabdata      4      4      0
fuse_inode         21299  21690    448   18    2 : tunables    0    0    0 : slabdata   1205   1205      0
...
kmalloc-8192          94     96   8192    4    8 : tunables    0    0    0 : slabdata     24     24      0
kmalloc-4096         118    128   4096    8    8 : tunables    0    0    0 : slabdata     16     16      0
kmalloc-2048         173    208   2048   16    8 : tunables    0    0    0 : slabdata     13     13      0
kmalloc-1024         576    640   1024   16    4 : tunables    0    0    0 : slabdata     40     40      0
kmalloc-512          904    992    512   16    2 : tunables    0    0    0 : slabdata     62     62      0
kmalloc-256          540    976    256   16    1 : tunables    0    0    0 : slabdata     61     61      0
kmalloc-128          946   1408    128   32    1 : tunables    0    0    0 : slabdata     44     44      0
kmalloc-64         13013  13248     64   64    1 : tunables    0    0    0 : slabdata    207    207      0
kmalloc-32         23624  27264     32  128    1 : tunables    0    0    0 : slabdata    213    213      0
kmalloc-16          3546   3584     16  256    1 : tunables    0    0    0 : slabdata     14     14      0
kmalloc-8           4601   4608      8  512    1 : tunables    0    0    0 : slabdata      9      9      0
kmalloc-192         3659   4620    192   21    1 : tunables    0    0    0 : slabdata    220    220      0
kmalloc-96         10137  11340     96   42    1 : tunables    0    0    0 : slabdata    270    270      0
kmem_cache            32     32    128   32    1 : tunables    0    0    0 : slabdata      1      1      0
kmem_cache_node      256    256     32  128    1 : tunables    0    0    0 : slabdata      2      2      0
```

Here you can see structure-specific slabs, for example `fuse_inode`, and general purpose slabs, for example `kmalloc-96`.

When it comes to the exploitation of overflow bugs in the context of slab allocators, there are three general approaches to corrupt kernel memory:

- Corruption of the adjacent objects/structures of the same slab.
- Corruption of the slab allocator’s management structures (referred to as *metadata*).
- Corruption of the adjacent *physical* page of the slab your vulnerable structure is allocated on.

The ultimate goal of the above approaches is of course to gain control of the kernel’s execution flow and divert/hijack it to your own code. In order to be able to manipulate the allocator and the state of its slabs, arranging structures on them to your favor (i.e. next to each other on the same slab, or at the end of a slab), it is nice (but not strictly required ;) to have some information on the allocator’s state. The proc filesystem provides us with a way to get this information. Unprivileged local users can simply `cat /proc/slabinfo` (as shown above) and see the allocator’s slabs, the number of used/free structures on them, etc. [Is your distribution still allowing this?](http://thread.gmane.org/gmane.linux.kernel/1108378/)

For each one of the Linux kernel’s allocators I will provide references to papers describing practical attack techniques and examples of public exploits.

### SLAB

Another resource on attacking SLAB is “Exploiting kmalloc overflows to 0wn j00” by amnesia and clflush. In that presentation the authors explained the development process for a reliable exploit for vulnerability [CVE-2004-0424](http://cve.mitre.org/cgi-bin/cvename.cgi?name=CVE-2004-0424) (which was an integer overflow leading to a kernel heap buffer overflow found by ihaquer and cliph). Both the presentation and the exploit are not public as far as I know. However, a full exploit was published by twiz and sgrakkyu in [Phrack #64](http://phrack.org/issues/64/6.html#article) (`castity.c`).

### SLUB

The function `on_freelist()` is used by SLUB to determine if a given object is on a given page’s `freelist` and provides a nice introduction to the use of the above elements. The following snippet is an example invocation of `on_freelist()` (taken from [here](http://lxr.linux.no/linux+v3.1.6/mm/slub.c#L3269)):

``` c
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

### Notes

Wrapping this post up, I would like to mention that there are other slab allocators proposed and implemented for Linux apart from the above three. [SLQB](http://thread.gmane.org/gmane.linux.kernel/780475) and [SLEB](http://thread.gmane.org/gmane.linux.kernel.mm/48394/) come to mind, however [as the benevolent dictator has ruled](http://thread.gmane.org/gmane.linux.kernel.mm/48515) they are not going to be included in the mainline Linux kernel tree until one of the existing three has been removed.

Exploitation techniques and methodologies like the ones I mentioned in this post can be very helpful when you have a vulnerability you’re trying to develop a reliable exploit for. However, you should keep in mind that every vulnerability has its own set of requirements and conditions and therefore every exploit is a different story/learning experience. Understanding a bug and actually developing an exploit for it are two very different things.

Thanks to Dan for his comments.

### References

The following resources were not linked directly in the discussion, but would be helpful in case you want to look more into the subject.

- <http://lxr.linux.no/linux+v3.1.6/>
- <http://lwn.net/Articles/229984/>
- <http://lwn.net/Articles/311502/>
- <http://lwn.net/Articles/229096/>
- <http://phrack.org/issues.html?issue=66&id=15#article>
- <http://phrack.org/issues.html?issue=66&id=8#article>
