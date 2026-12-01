# Page Cache eviction and page reclaim

*Last updated: Oct 2025*

**Contents**

- [Essesntial theory](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#theory)
- [Manual pages eviction with `POSIX_FADV_DONTNEED`](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#manual-pages-eviction-with-posix_fadv_dontneed)
- [Make your memory unevictable](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#make-your-memory-unevictable)
- [Page Cache, `vm.swappiness` and modern kernels](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#page-cache-vmswappiness-and-modern-kernels)
- [Understanding memory reclaim process with `/proc/pid/pagemap`](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#understanding-memory-reclaim-process-with-procpidpagemap)
  - [`page-types` kernel page tool](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#page-types-kernel-page-tool)
  - [Writing Page Cache LRU monitor tool](https://biriukov.dev/docs/page-cache/4-page-cache-eviction-and-page-reclaim/#writing-page-cache-lru-monitor-tool)

------------------------------------------------------------------------

So far, we have talked about adding data to Page Cache by reading and writing files, checking the existence of files in the cache, and flushing the cache content manually. But the most crucial part of any cache system is its **eviction policy**, or regarding Linux Page Cache, it’s also the memory **page reclaim** policy. Like any other cache, Linux Page Cache continuously monitors the last used pages and makes decisions about which pages should be deleted and which should be kept in the cache.

The primary approach to control and tune Page Cache is the cgroup subsystem. You can divide the server’s memory into several smaller caches (cgroups) and thus control and protect applications and services. In addition, the cgroup memory and IO controllers provide a lot of statistics that are useful for tuning your software and understanding the internals of the cache.

## Theory

Linux Page Cache is closely tightened with Linux Memory Management, cgroup and virtual file system (VFS). So, in order to understand how eviction works, we need to start with some basic internals of the memory reclaim policy. Its core building block is a **per cgroup pair** of **active and inactive lists**:

1.  the first pair for anonymous memory (for instance, allocated with `malloc()` or not file backended `mmap()`);
2.  the second pair for Page Cache file memory (all file operations including `read()`, `write`, file`mmap()` accesses, etc.).

The former is exactly what we are interested in. This pair is what linux uses for Page Cache evection process. The least recently used algorithm [LRU](https://en.wikipedia.org/wiki/Cache_replacement_policies#Least_recently_used_%28LRU%29) is the core of each list. In turn, these 2 lists form a [double clock](https://en.wikipedia.org/wiki/Page_replacement_algorithm#Clock) data structure. In general, Linux should choose pages that have not been used recently (inactive) based on the fact that the pages that have not been used recently will not be used frequently in a short period of time. It is the basic idea of the LRU algorithm. Both the active and the inactive lists adopt the form of FIFO (First In First Out) for their entries. New elements are added to the head of the linked list, and the elements in between gradually move toward the end. When memory reclamation is needed, the kernel always selects the page at the end of the inactive list for releasing. The following figure shows the simplified concept of the idea:

![inactive active LRU page cache lists](https://biriukov.dev/docs/page-cache/images/lru.png)

**Shadow entries** help to mitigate **the [memory thrashing problem](https://en.wikipedia.org/wiki/Thrashing_%28computer_science%29)**. This issue happens when the programs’ working set size is close to or greater than the real memory size (maybe cgroup limit or the system RAM limitation). In such a situation, the reading pattern may evict pages from the inactive list before the subsequent second read request has appeared. The full idea is described in the [mm/workingset.c](https://elixir.bootlin.com/linux/v5.14-rc7/source/mm/workingset.c) and includes calculating **refault distance**. This distance is used to judge whether to put the page from the shadow entries immediately to the active LRU list.

Another simplification I made was about [`PG_referenced`](https://elixir.bootlin.com/linux/v5.14.3/source/include/linux/page-flags.h#L105) page flag. In reality, the page promotion and demotion use this flag as an additional input parameter in the decision algorithm. A more correct flow of the page promotion:

``` mermaid
flowchart LR
 A[Inactive LRU,\nunreferenced] --> B[Inactive LRU,\nreferenced]
 B --> C[Active LRU,\nunreferenced]
 C --> D[Active LRU,\nreferenced]
```

## Manual pages eviction with `POSIX_FADV_DONTNEED`

I’ve already shown how to drop all Page Cache entries using `/proc/sys/vm/drop_caches` file. But what if we want for some reason to clear the cache for a file?

> [!NOTE] EXAMPLE
> It could sometimes be useful to evict a file from the cache in a real life situation. Assume we want to test how fast our MongoDB gets back to optimal condition after a system reboot. You can stop a replica, clean all its files from Page Cache and start it back.

`vmtouch` already can do that. Its `-e` flag commands the kernel to evict all pages of the requested file from Page Cache:

For example:

``` bash
$ vmtouch /var/tmp/file1.db -e
           Files: 1
     Directories: 0
   Evicted Pages: 32768 (128M)
         Elapsed: 0.000704 seconds
```

``` bash
$ vmtouch /var/tmp/file1.db
           Files: 1.    LOOK HERE
     Directories: 0        ⬇
  Resident Pages: 0/32768  0/128M  0%

         Elapsed: 0.000566 seconds
```

Code:

``` py
import os

with open("/var/tmp/file1.db", "br") as f:
    fd = f.fileno()
    os.posix_fadvise(fd, 0, os.fstat(fd).st_size, os.POSIX_FADV_DONTNEED)
```

`mlock2()` is a preferable syscall for Page Cache routines because it has the handy flag `MLOCK_ONFAULT`:

> Lock pages that are currently resident and mark the entire range so that the remaining nonresident pages are locked when they are populated by a page fault.

And don’t forget about *limits* (`man 5 limits.conf`). You likely need to increased it:

``` bash
$ ulimit -l
64
```

First of all, by default `vm.swappiness` is set 60, [the min is 0 and the max is 200](https://github.com/torvalds/linux/blob/a3fa7a101dcff93791d1b1bdb3affcad1410c8c1/mm/vmscan.c#L174-L177):

``` c
/*
 * From 0 .. 200.  Higher means more swappy.
 */
int vm_swappiness = 60;
```

The full code you can find in the [github repo](https://github.com/brk0v/sre-page-cache-article/tree/main/lru), however here, I would like to focus on a few important moments:

``` bash
    ...
①  err = syscall.Madvise(mm, syscall.MADV_RANDOM)
    ...

②  ret, _, err := syscall.Syscall(syscall.SYS_MINCORE, mmPtr, sizePtr, cachedPtr)

    for i, p := range cached {
③      if p%2 == 1 {
④           _ = *(*int)(unsafe.Pointer(mmPtr + uintptr(pageSize*int64(i))))
        }
    }
   ...

⑤  err = syscall.Madvise(mm, syscall.MADV_SEQUENTIAL)
    ...
```

- ① – Here, we need to disable the read ahead logic for the target file in order to protect ourselves from loading (charging) unneeded data to Page Cache by our tool;
- ② – Use `mincore()` syscall to get a vector of the pages in Page Cache;
- ③ – Here, we check whether a page is in Page Cache or not;
- ④ – If Page Cache contains a page, we need to update the corresponding process’s page table entry by referencing this page. Our tool has to do this in order to use the `/proc/pid/pagemap`. Otherwise the `/proc/pid/pagemap` file will not contain the target file pages and thus their flags.
- ⑤ – Here, we are turning off the harvesting of reference bits. This is required due to kernel reclaim logic. Our tool read memory and hence influences the kerne LRU lists. By using `madvise()` with `MADV_SEQUENTIAL` we notify linux kernel to ignore our operations.

Demo of what you should see:

*Video:* [asciicast](https://asciinema.org/a/a6Ox5TnM6R8WiwfxlvKUM1hys)

Using the above approach, you can now perform low-level Page Cache investigations.
