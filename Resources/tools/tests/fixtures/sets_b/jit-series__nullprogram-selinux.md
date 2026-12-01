## A JIT Compiler Skirmish with SELinux

November 15, 2018

This is a debugging war story.

Once upon a time I wrote a fancy data conversion utility. The input was a complex binary format defined by a data dictionary supplied at run time by the user alongside the input data. Since the converter was typically used to process massive quantities of input, and the nature of that input wasn’t known until run time, I wrote [an x86-64 JIT compiler](https://nullprogram.com/blog/2015/03/19/) to speed it up. The converter generated a fast, native binary parser in memory according to the data dictionary specification. Processing data now took much less time and everyone rejoiced.

Then along came SELinux, Sheriff of Pedantry. Not liking all the shenanigans with page protections, SELinux huffed and puffed and made `mprotect(2)` return `EACCES` (“Permission denied”). Believing I was following all the rules and so this would never happen, I foolishly did not check the result and the converter was now crashing for its users. What made SELinux so unhappy, and could this somehow be resolved?

#### Anonymous memory mapping

The most common and most sensible is to create an anonymous memory mapping: a file memory map that’s not actually backed by a file. The `mmap(2)` function has a flag specifically for this purpose: `MAP_ANONYMOUS`.

```
#include <sys/mman.h>

void *
anon_alloc(size_t len)
{
    int prot = PROT_READ | PROT_WRITE;
    int flags = MAP_ANONYMOUS | MAP_PRIVATE;
    void *p = mmap(0, len, prot, flags, -1, 0);
    return p != MAP_FAILED ? p : 0;
}

void
anon_free(void *p, size_t len)
{
    munmap(p, len);
}
```

Consider this little example program:

```
int
main(void)
{
    printf("%p\n", malloc(1));
    printf("%p\n", malloc(1024 * 1024));
}
```

When *not* compiled as a Position Independent Executable (PIE), here’s what the output looks like. The first pointer is near where the program was loaded, low in memory. The second pointer is a randomly selected address high in memory.

```
0x1077010
0x7fa9b998e010
```

### Two SELinux policies

With a little bit of research, I found the [two SELinux policies](https://akkadia.org/drepper/selinux-mem.html) at play here. In my minimal example, I was blocked by `allow_execheap`.

```
/selinux/booleans/allow_execheap
```

This prohibits programs from setting the execute protection on any “heap” page.

> The POSIX specification does not permit it, but the Linux implementation of `mprotect` allows changing the access protection of memory on the heap (e.g., allocated using `malloc`). This error indicates that heap memory was supposed to be made executable. Doing this is really a bad idea. If anonymous, executable memory is needed it should be allocated using `mmap` which is the only portable mechanism.

Obviously this is pretty loose since I was still able to do it with `posix_memalign(3)`, which, technically speaking, allocates from the heap. So this policy applies to pages mapped by `brk(2)`.

The second policy was `allow_execmod`.

```
/selinux/booleans/allow_execmod
```

> The program mapped from a file with `mmap` and the `MAP_PRIVATE` flag and write permission. Then the memory region has been written to, resulting in copy-on-write (COW) of the affected page(s). This memory region is then made executable […]. The `mprotect` call will fail with `EACCES` in this case.

I don’t understand what purpose this policy serves, but this is what was causing my original problem. Pages mapped to `/dev/zero` are not *actually* considered anonymous by Linux, at least as far as this policy is concerned. I think this is a mistake, and that mapping the special `/dev/zero` device should result in effectively anonymous pages.

From this I learned a little lesson about baking assumptions — that `mprotect(2)` was solely at fault — into my minimal debugging examples. And the fix was ultimately easy: I just had to suck it up and use the slightly less pure `MAP_ANONYMOUS` flag.
