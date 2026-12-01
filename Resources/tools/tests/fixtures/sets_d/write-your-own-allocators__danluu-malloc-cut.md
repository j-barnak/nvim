# Malloc tutorial

Let's write a [malloc](http://man7.org/linux/man-pages/man3/malloc.3.html) and see how it works with existing programs!

This is basically an expanded explanation of what I did after reading [this tutorial](http://www.inf.udec.cl/~leo/Malloc_tutorial.pdf) by Marwan Burelle and then sitting down and trying to write my own implementation, so the steps are going to be fairly similar. The main implementation differences are that my version is simpler and more vulnerable to memory fragmentation. In terms of exposition, my style is a lot more casual.

This tutorial is going to assume that you know what pointers are, and that you know enough C to know that `*ptr` dereferences a pointer, `ptr->foo` means `(*ptr).foo`, that malloc is used to [dynamically allocate space](http://duartes.org/gustavo/blog/post/how-the-kernel-manages-your-memory/), and that you're familiar with the concept of a linked list. For a basic intro to C, [Pointers on C](http://www.amazon.com/gp/product/0673999866/ref=as_li_qf_sp_asin_il_tl?ie=UTF8&camp=1789&creative=9325&creativeASIN=0673999866&linkCode=as2&tag=abroaview-20&linkId=5C3DNUKAQELP2KUL) is one of my favorite books. If you want to look at all of this code at once, it's available [here](https://github.com/danluu/malloc-tutorial/blob/master/malloc.c).

Preliminaries aside, malloc's function signature is

```
void *malloc(size_t size);
```

It takes as input a number of bytes and returns a pointer to a block of memory of that size.

There are a number of ways we can implement this. We're going to arbitrarily choose to use [sbrk](http://man7.org/linux/man-pages/man2/sbrk.2.html). The OS reserves stack and heap space for processes and sbrk lets us manipulate the heap. `sbrk(0)` returns a pointer to the current top of the heap. `sbrk(foo)` increments the heap size by `foo` and returns a pointer to the previous top of the heap.

![Diagram of linux memory layout, courtesy of Gustavo Duarte.](https://danluu.com/images/malloc-tutorial/heap.webp)

If we want to implement a really simple malloc, we can do something like

```
#include <assert.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>


void *malloc(size_t size) {
  void *p = sbrk(0);
  void *request = sbrk(size);
  if (request == (void*) -1) {
    return NULL; // sbrk failed.
  } else {
    assert(p == request); // Not thread safe.
    return p;
  }
}
```

When a program asks malloc for space, malloc asks sbrk to increment the heap size and returns a pointer to the start of the new region on the heap. This is missing a technicality, that `malloc(0)` should either return `NULL` or another pointer that can be passed to free without causing havoc, but it basically works.

But speaking of free, how does free work? Free's prototype is

```
void free(void *ptr);
```

When free is passed a pointer that was previously returned from malloc, it's supposed to free the space. But given a pointer to something allocated by our malloc, we have no idea what size block is associated with it. Where do we store that? If we had a working malloc, we could malloc some space and store it there, but we're going to run into trouble if we need to call malloc to reserve space each time we call malloc to reserve space.

A common trick to work around this is to store meta-information about a memory region in some space that we squirrel away just below the pointer that we return. Say the top of the heap is currently at `0x1000` and we ask for `0x400` bytes. Our current malloc will request `0x400` bytes from `sbrk` and return a pointer to `0x1000`. If we instead save, say, `0x10` bytes to store information about the block, our malloc would request `0x410` bytes from `sbrk` and return a pointer to `0x1010`, hiding our `0x10` byte block of meta-information from the code that's calling malloc.

That lets us free a block, but then what? The heap region we get from the OS has to be contiguous, so we can't return a block of memory in the middle to the OS. Even if we were willing to copy everything above the newly freed region down to fill the hole, so we could return space at the end, there's no way to notify all of the code with pointers to the heap that those pointers need to be adjusted.

Instead, we can mark that the block has been freed without returning it to the OS, so that future calls to malloc can use re-use the block. But to do that we'll need be able to access the meta information for each block. There are a lot of possible solutions to that. We'll arbitrarily choose to use a single linked list for simplicity.

So, for each block, we'll want to have something like

```
struct block_meta {
  size_t size;
  struct block_meta *next;
  int free;
  int magic; // For debugging only. TODO: remove this in non-debug mode.
};

#define META_SIZE sizeof(struct block_meta)
```

We need to know the size of the block, whether or not it's free, and what the next block is. There's a magic number here for debugging purposes, but it's not really necessary; we'll set it to arbitrary values, which will let us easily see which code modified the struct last.

We'll also need a head for our linked list:

```
void *global_base = NULL;
```

#### Debugging

Let's talk about debugging! If you're familiar with using a debugger to set breakpoints, inspect memory, and step through code, you can skip this section and go straight to [the exercises](#exercises).

This section assumes you can figure out how to install gdb on your system. If you're on a mac, you may want to just use lldb and translate the commands appropriately. Since I don't know what bugs you might run into, I'm going to introduce a couple of bugs and show how I'd track them down.

First, we need to figure out how to run gdb without having it segfault. If ls segfaults, and we try to run `gdb ls`, gdb is almost certainly going to segfault, too. We could write a wrapper to do this, but gdb also supports this. If we start gdb and then run `set environment LD_PRELOAD=./malloc.so` before running the program, `LD_PRELOAD` will work as normal.

But here's what happens if we try to use our new malloc:

```
$ /bin/ls
Segmentation fault (core dumped)
gdb /bin/ls
(gdb) set environment LD_PRELOAD=./malloc.so
(gdb) run

Program received signal SIGSEGV, Segmentation fault.
_IO_vfprintf_internal (s=s@entry=0x7fffff7ff5f0, format=format@entry=0x7ffff7567370 "%s%s%s:%u: %s%sAssertion `%s' failed.\n%n", ap=ap@entry=0x7fffff7ff718) at vfprintf.c:1332
1332    vfprintf.c: No such file or directory.
1327    in vfprintf.c
```

This isn't as nice as our last error -- we can see that one of our asserts failed, but gdb drops us into some print function that's being called when the assert fails. But that print function uses our buggy malloc and blows up!

#### Exercises

Personally, this sort of thing never sticks with me unless I work through some exercises, so I'll leave a couple exercises here for anyone who's interested.

1.  malloc is supposed to return a pointer “which is suitably aligned for any built-in type”. Does our malloc do that? If so, why? If not, fix the alignment. Note that “any built-in type” is basically up to 8 bytes for C because SSE/AVX types aren't built-in types.

2.  Our malloc is really wasteful if we try to re-use an existing block and we don't need all of the space. Implement a function that will split up blocks so that they use the minimum amount of space necessary

3.  After doing `2`, if we call malloc and free lots of times with random sizes, we'll end up with a bunch of small blocks that can only be re-used when we ask for small amounts of space. Implement a mechanism to merge adjacent free blocks together so that any consecutive free blocks will get merged into a single block.

4.  Find bugs in the existing code! I haven't tested this much, so I'm sure there are bugs, even if this basically kinda sorta works.

#### Resources

As noted above, there's Marwan Burelle [tutorial](http://www.inf.udec.cl/~leo/Malloc_tutorial.pdf).

For more on how Linux deals with memory management, see [this post](http://duartes.org/gustavo/blog/post/anatomy-of-a-program-in-memory/) by Gustavo Duarte.

For more on how real-world malloc implementations work, [dlmalloc](http://g.oswego.edu/dl/html/malloc.html) and [tcmalloc](http://goog-perftools.sourceforge.net/doc/tcmalloc.html) are both great reading. I haven't read the code for [jemalloc](http://www.canonware.com/jemalloc/), and I've heard that it's a bit more more difficult to understand, but it's also the most widely used high-performance malloc implementation around.

For help debugging, [Address Sanitizer](https://code.google.com/p/address-sanitizer/wiki/AddressSanitizer) is amazing. If you want to write a thread-safe version, [Thread Sanitizer](https://code.google.com/p/data-race-test/wiki/ThreadSanitizer) is also a great tool.

There's a [Spanish translation of this post here](http://mgarciaisaia.github.io/tutorial-c/blog/2014/12/26/un-tutorial-rapido-para-implementar-y-debuggear-malloc/) thanks to Matias Garcia Isaia.

#### Acknowledgements

Thanks to Gustavo Duarte for letting me use one of his images to illustrate sbrk, and to Ian Whitlock, Danielle Sucher, Nathan Kurz, "tedu", @chozu@fedi.absturztau.be, and David Farrel for comments/corrections/discussion. Please [let me know](https://twitter.com/danluu) if you find other bugs in this post (whether they're in the writing or the code).
