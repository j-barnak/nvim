## Arm Heap Exploitation

### Part 1: Understanding the Glibc Heap Implementation

Published March 6, 2019

In a [previous article](https://azeria-labs.com/process-memory-and-memory-corruption/), I’ve discussed an old (but important) category of memory-corruption vulnerability called “stack buffer overflows”, and how we, as attackers, can exploit these vulnerabilities to take control of a remote program and make it run our shellcode.

### What is the heap, and why do people use it?

First things first: What is the heap, and what is it for?

The *heap* is used by C and C++ programmers to manually allocate new regions of process memory during program execution. Programmers ask the heap manager to allocate these regions of memory via calls to heap functions like [*malloc*](https://linux.die.net/man/3/malloc). These allocated regions of memory, or “allocations”, can then be used, modified or referenced by the programmer up until the programmer no longer needs it and returns the allocation back to the heap manager via a call to [*free*](https://linux.die.net/man/3/free).

Here is an example of how a C program might allocate, use, and later free a structure on the heap:

```
typedef struct 
{
    int field1;
    char* field2;
} SomeStruct;

int main()
{
    SomeStruct* myObject = (SomeStruct*)malloc(sizeof(SomeStruct));
    if(myObject != NULL)
    {
        myObject->field1 = 1234;
        myObject->field2 = “Hello World!”;
        do_stuff(myObject);
	free(myObject);
    }
    return 0;
}
```

So long as the programmer follows a few simple rules, the heap manager ensures that each live allocation won’t overlap any other. This feature makes the heap a very useful, highly used, and therefore very performance-sensitive feature of most C and C++ programs.

The following graphic lists some basic rules that programmers must follow when using the heap, alongside some of the vulnerability categories that occur if the programmer violates these rules. In later posts I will discuss all of these heap-related vulnerability classes in more detail, but for now I’ll just show how the heap behaves when it is being used correctly.

[![](https://azeria-labs.com/wp-content/uploads/2019/03/heap-rules-CS.png.pagespeed.ce.lgpwKF2QNH.png)](https://azeria-labs.com/wp-content/uploads/2019/03/heap-rules-CS.png)

Of course, *malloc* and *free* aren’t the only way C and C++ programmers interact with the heap. C++ developers often instead allocate memory via the C++ operators *new* and *new[]*. These allocations must be released using the corresponding C++ operators *delete* and *delete[]* rather than using *free*. Programmers can also allocate memory via malloc-compatible heap functions like [*calloc*](http://man7.org/linux/man-pages/man3/calloc.3p.html), [*realloc*](http://man7.org/linux/man-pages/man3/realloc.3p.html) and [*memalign*](https://linux.die.net/man/3/memalign), which, like *malloc*, are eventually released via *free*.

For simplicity I’ll initially just discuss *malloc* and *free*. Later we’ll see that once we understand these two, most of the other heap functions become very easy to understand.

Here is an example of how a C++ program might allocate, use, and later free a structure on the heap:

```
class SomeClass
{
public:
    int field1;
    char* field2;
};

int main()
{
    SomeClass* myObject = new SomeClass();
    myObject->field1 = 1234;
    myObject->field2 = “Hello World!”;
    do_stuff(myObject);
    delete myObject;
    return 0;
}
```

![](https://azeria-labs.com/wp-content/uploads/2019/03/chunk-allocated-simple-CS.png)

This allocation metadata and alignment-padding bytes is stored alongside the region of memory that *malloc* will give back to the programmer. For this reason, the heap manager internally allocates “chunks” of memory that are slightly bigger than the programmer initially asked for. When the programmer asks for 10 bytes of memory, the heap manager finds or creates a new chunk of memory that is big enough to store the 10-byte space plus the metadata and alignment padding bytes. The heap manager then marks this chunk as “allocated”, and returns a pointer to the aligned 10-byte “user data” region inside the chunk, which the programmer sees as the return value of the *malloc* call.

### Chunk allocation: basic strategy

So how does the heap manager internally allocate these chunks?

First, let’s look at the (heavily simplified) strategy for allocating small chunks of memory, which is the bulk of what the heap manager does. I’ll explain each of these steps in a bit more detail below, and once we’ve done that we can look at the special case of huge allocations.

The simplified chunk-allocation strategy for small chunks is this:

1.  If there is a previously-freed chunk of memory, and that chunk is big enough to service the request, the heap manager will use that freed chunk for the new allocation.
2.  Otherwise, if there is available space at the top of the heap, the heap manager will allocate a new chunk out of that available space and use that.
3.  Otherwise, the heap manager will ask the kernel to add new memory to the end of the heap, and then allocates a new chunk from this newly allocated space.
4.  If all these strategies fail, the allocation can’t be serviced, and *malloc* returns NULL.

### Off-heap allocations via MMAP

Very large allocation requests* [get special treatment](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l866) in the heap manager. These large chunks are allocated off-heap using a direct call to *mmap*, and this fact is marked using a flag in the chunk metadata. When these huge allocations are later returned to the heap manager via a call to *free*, the heap manager releases the entire *mmap*ed region back to the system via *munmap*.

**\*By default [this threshold is](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l858) 128KB up to 512KB on 32-bit systems and 32MB on 64-bit systems, however this threshold [can also dynamically increase](https://sourceware.org/git/gitweb.cgi?p=glibc.git;a=blob;f=malloc/malloc.c;h=6e766d11bc85b6480fa5c9f2a76559f8acf9deb5;hb=HEAD#l949) if the heap manager detects that these large allocations are being used transiently.**

### Subheaps

![](https://azeria-labs.com/wp-content/uploads/2019/03/heap-arenas-0-CS.png)

Sub-heaps work mostly the same way as the initial program heap, with two main differences. Recall that the initial heap is located immediately after where the program is loaded into memory, and is dynamically expanded by *sbrk*. By contrast, each subheap is positioned into memory using *mmap*, and the heap manager manually emulates growing the subheap using *mprotect*.

When the heap manager wants to create a subheap, it first asks the kernel to reserve a region of memory that the subheap can grow into by calling *`mmap*`.* Reserving this region does not directly allocate memory into the subheap; it just asks the kernel to refrain from allocating things like thread stacks, mmap regions and other allocations inside this region.

*By default, the maximum size of a subheap–and therefore the region of memory reserved for the subheap to grow into–is 1MB on 32-bit processes and 64MB on 64-bit systems.

This is done by asking *mmap* for pages that are marked *PROT_NONE*, which acts as a hint to the kernel that it only needs to reserve the address range for the region; it doesn’t yet need the kernel to attach memory to it.

![](https://azeria-labs.com/wp-content/uploads/2019/03/heap-arenas-CS.png)

Where the initial heap grew using *sbrk*, the heap manager emulates “growing” the subheap into this reserved address range by manually invoking [*mprotect*](http://man7.org/linux/man-pages/man2/mprotect.2.html) to change pages in the region from PROT_NONE to PROT_READ | PROT_WRITE. This causes the kernel to attach physical memory to those addresses, in effect causing the subheap to slowly grow until the whole *mmap* region is full. Once the entire subheap is exhausted, the arena just allocates another subheap. This allows the secondary arenas to keep growing almost indefinitely, only eventually failing when the kernel runs out of memory, or when the process runs out of address space.

For now, we’ll just look at live allocations, which have a single *`size_t*`* header that is positioned just behind the “user data” region given to the programmer. This field, which the source code calls *mchunk_size*, is written to during *malloc*, and later used by *free* to decide how to handle the release of the allocation.

*A size_t value is an 4 byte integer on a 32-bit system and an 8 byte integer on on a 64-bit system.

![](https://azeria-labs.com/wp-content/uploads/2019/03/chunk-allocated-CS.png)

In my next post, I’ll talk in more detail about how these free chunks are “coalesced” together, and I’ll discuss how chunks are allocated and recycled using different types of “bins”. After that we’ll look at some different categories of heap vulnerabilities, and how they can be exploited by attackers to remotely take control of vulnerable programs.

There are a couple of nice phrack articles on heaps I would like to share with you in case you want to read more before I publish the next parts.

- [Once upon a free()](http://phrack.org/issues/57/9.html)
- [Malloc des-maleficarum](http://phrack.org/issues/66/10.html)
- [The house of lore](http://phrack.org/issues/67/8.html)
- [Advanced Doug Lea’s malloc exploits](http://phrack.org/issues/61/6.html)
- [Yet another free() exploitation technique](http://phrack.org/issues/66/6.html)
