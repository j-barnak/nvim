### Part 2: Understanding the GLIBC Heap Implementation

Published March 28, 2019

[![](https://azeria-labs.com/wp-content/uploads/2019/03/chunk-allocated-simple-CS.png.pagespeed.ce.4F7IE_9i1S.png)](https://azeria-labs.com/wp-content/uploads/2019/03/chunk-allocated-simple-CS.png)

### How Does Free Work?

When a programmer is finished with an allocation from *malloc* (or a malloc-compatible allocation like *calloc*), the programmer releases it back to the heap manager by passing it to [*free*](https://linux.die.net/man/3/free). The [C standard](http://www.open-std.org/JTC1/SC22/wg14/www/docs/n1124.pdf) defines *free(NULL)* to do nothing, but for all other calls to free, the heap manager’s first job is to resolve the pointer back to its corresponding chunk. The heap manager does this by [subtracting the size of the chunk metadata from the pointer](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l1172) that was passed to free.

This conversion from pointer to chunk works because the user data region lies inside the chunk, but it is, of course, only valid if the pointer passed to free really is from a live allocation from *malloc*. If some other pointer were passed to free, the heap manager might release or recycle an invalid chunk leading to memory corruption problems that could cause the process to crash or potentially even let hackers remotely takeover the process.

For this reason, *free* first does a couple of basic sanity checks to see if the freed pointer is obviously invalid before attempting to process it. If any of the checks fail, the program aborts. The checks include:

1.  A check that the allocation [is aligned](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l4182) on an 8-byte (or 16-byte on 64-bit) boundary, since *malloc* ensures all allocations are aligned.
2.  A check that the chunk’s size field isn’t impossible–either because it is [too small](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l4318), too large, not an aligned size, or [would overlap the end of the process’ address space](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l4175).
3.  A check the chunk lies [within the boundaries of the arena](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l4318).
4.  A check that the chunk is [not already marked as free](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l4182) by checking the corresponding “P” bit that lies in the metadata at the start of the next chunk.

There are 5 type of bins: [62](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l1407) **small bins,** 63 **large bins,** 1 **unsorted bin,** 10 **fast bins** and 64 **tcache bins** per thread.

The small, large, and unsorted bins are the oldest type of bin and are used to implement what I’ll refer to here as the *basic* recycling strategy of the heap. The fast bins and tcache bins are optimizations that layer on top of these.

Confusingly, the small, large, and unsorted bins all [live together in the same array](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l1686) in the heap manager’s source code. Index 0 is unused, 1 is the unsorted bin, bins 2-64 are small bins and bins 65-127 are large bins.

![](https://azeria-labs.com/wp-content/uploads/2019/05/bins-new.png.pagespeed.ce.1uJk6oyDtu.png)

### Unsorted Bin

![](https://azeria-labs.com/wp-content/uploads/2019/03/bins-unsorted.png)

The heap manager improves this basic algorithm one step further using an optimizing cache layer called the “unsorted bin”. This optimization is based on the observation that often frees are clustered together, and frees are often immediately followed by allocations of similarly sized chunks. For example, a program releasing a tree or a list will often release many allocations for every entry all at once, and a program updating an entry in a list might release the previous entry before allocating space for its replacement.

### Fast Bins

![](https://azeria-labs.com/wp-content/uploads/2019/03/bins-fast.png)

Fast bins are a further optimization layered on top of the three basic bins we’ve already seen. These bins essentially keep recently released small chunks on a “fast-turnaround queue”, intentionally keeping the chunk live and not merging the chunk with its neighbors so that it can be immediately repurposed if a malloc request for that chunk size comes in very soon after the chunk is freed.

### Putting it all together

We now know enough to fully understand the entire behavior of *malloc* and *free* in the *glibc* heap implementation, and why each part of the algorithm exists. Let’s recap.

First, every allocation exists as a memory chunk which is aligned and contains metadata as well as the region the programmer wants. When a programmer requests memory from the heap, the heap manager first works out what chunk size the allocation request corresponds to, and then searches for the memory in the following order:

1.  If the size corresponds with a *tcache* bin and there is a *tcache* chunk available, return that immediately.
2.  If the request is enormous allocate a chunk off-heap via *mmap.*
3.  Otherwise we obtain the arena heap lock and then perform the following strategies, in order:
    1.  **Try the *fastbin/smallbin* recycling strategy**
        - If a corresponding *fast bin* exists, try and find a chunk from there (and also opportunistically prefill the *tcache* with entries from the fast bin).
        - Otherwise, if a corresponding *small bin* exists, allocate from there (opportunistically prefilling the *tcache* as we go).
    2.  **Resolve all the deferred frees**
        - Otherwise “truly free” the entries in the fast-bins and move their consolidated chunks to the *unsorted* bin.
        - Go through each entry in the *unsorted* bin. If it is suitable, stop. Otherwise, put the unsorted entry on its corresponding small/large bin as we go (possibly promoting small entries to the *tcache* as we go).
    3.  **Default back to the basic recycling strategy**
        - If the chunk size corresponds with a large bin, search the corresponding large bin now.
    4.  **Create a new chunk from scratch**
        - Otherwise, there are no chunks available, so try and get a chunk from the top of the heap.
        - If the top of the heap is not big enough, extend it using *sbrk*.
        - If the top of the heap can’t be extended because we ran into something else in the address space, create a discontinuous extension using *mmap* and allocate from there
    5.  **If all else fails, return NULL.**

And the corresponding *free* strategy:

1.  If the pointer is NULL, the C standard defines the behavior as “do nothing”.
2.  Otherwise, convert the pointer back to a chunk by subtracting the size of the chunk metadata.
3.  Perform a few sanity checks on the chunk, and abort if the sanity checks fail.
4.  If the chunk fits into a *tcache* bin, store it there.
5.  If the chunk has the *M* bit set, give it back to the operating system via *munmap*.
6.  Otherwise we obtain the arena heap lock and then:
    1.  If the chunk fits into a fastbin, put it on the corresponding fastbin, and we’re done.
    2.  If the chunk is > 64KB, consolidate the fastbins immediately and put the resulting merged chunks on the unsorted bin.
    3.  Merge the chunk backwards and forwards with neighboring freed chunks in the small, large, and unsorted bins.
    4.  If the resulting chunk lies at the top of the heap, merge it into the top of the heap rather than storing it in a bin.
    5.  Otherwise store it in the *unsorted bin*. (*Malloc* will later do the work to put entries from the unsorted bin into the small or large bins).
