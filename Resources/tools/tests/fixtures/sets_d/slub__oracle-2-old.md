## SLUB allocator debugging

The previous article covered the internals of the SLUB allocator. It described the organization, allocation and freeing of objects from a slab-cache (managed by the SLUB allocator). It also touched upon the fact that different types of memory corruption involving SLUB objects can lead to undesired system behaviour. The SLUB allocator on its own is not able to detect these errors but we can use different debugging mechanisms to debug memory corruption issues involving SLUB objects. These debugging mechanisms are the focus of these next articles.

At the time of writing there are 3 ways to debug memory errors involving SLUB objects:

- slub_debug (or CONFIG_SLUB_DEBUG_ON)
- KASan (Kernel Address Sanitizer)
- KFENCE (Kernel Electric-Fence)

In this article we will focus on the first technique SLUB debugger.

### Errror detection

So far we have seen some of the different options available with slub_debug and how they can be used to detect errors and provide relevant information. A slub_debug error report has the following format:

``` bash
===============================================
BUG <slab cache affected>: <What went wrong>
-----------------------------------------------

<start address of corruption>-<end address of corruption> <more info>
Allocated in <kernel function> age=<jiffies since alloc> cpu=<allocated by
   cpu> pid=<pid of the process>
Freed in <kernel function> age=<jiffies since free> cpu=<freed by cpu>
   pid=<pid of the process>
Slab <address> <slab information>
Object <address> <object information>
Redzone <address and content of Redzone if it's present (can span multiple lines, depending on size of left Redzone>
Object <address and payload of affected object (can span multiple lines, depending on object_size)
Redzone <address and content of right Redzone>
Padding <address and content of padding bytes, this too can span multiple lines>
A stackdump leading to the point of error detection
Fix <slab cache affected> : <corrective action taken>
```

Depending on the slub_debug options, currently in use, some lines from the above snippet may be absent. For example information about Redzone is available only for slub_debug=Z. Similarly information about the last allocator and freer (i.e Allocated in, Freed in) is present only if slub_debug=U has been set. The line starting with “Fix” i.e. the last line indicates what corrective actions were taken by the SLUB allocator to ensure continued operation of the system.

For example the following snippet shows a 1 byte OOB access for a kmalloc-64 object and this was detected at the time of freeing the object:

![Fig 1: OOB access reported by slub debugger](https://blogs.oracle.com/content/published/api/v1.1/assets/CONT8E3BCFE0B4E048D686B21D09605CC818/Medium?cb=_cache_5c97&channelToken=3189ef66cf584820b5b19e6b10792d6f&format=jpg)

Fig 1: OOB access reported by slub debugger

1.  “*Redzone after the object was overwritten*”

2.  “*Slub debugger expected 0xcc (SLUB_RED_ACTIVE) but found 0x40 (overwritten value)*”

3.  “*Call stack for current allocation*”

4.  “*Call stack for current free*”

5.  “*Redzone (first byte) overwritten*”

6.  “*Slub debugger found OOB error at the time of freeing the object*”

7.  “*Corrective action taken by slub debugging subsystem*”

8.  “*Object for which OOB write happened*”

9.  “*Left Redzone of an active (not yet free) object*”

10. “*Padding of an active object*”

At the end of this report we see that as a corrective action the Redzone was restored and the object was not freed at this point of time.

1.  Error reporting is not synchronous. As can be seen for *Z* and/or *P* options, a bug can change the markers but the bug is not reported at that point of time. The bug is reported when the SLUB allocator checks these regions during the next allocation or freeing of these objects. If the SLUB allocator does not allocate this object again or if the object is not freed we will not know about these errors.
2.  If an OOB access ends up writing the same values as the markers, these OOB writes will not be detected. Similarly if an object holds the same value as the POISON values (0x5a or 0x6b) we can’t detect use-after-free or uninitialized access errors.
3.  As made obvious from the above points, most of the bad reads go undetected by SLUB debugger.

## Summary

This article covered the first of three debugging mechanism available to assist discovering memory errors related to slub objects. Subsequent articles will focus on the other two mechanisms namely KASan and KFENCE.

# References

- [SLUB debugger - https://www.kernel.org/doc/Documentation/vm/slub.txt](https://www.kernel.org/doc/Documentation/vm/slub.txt)
