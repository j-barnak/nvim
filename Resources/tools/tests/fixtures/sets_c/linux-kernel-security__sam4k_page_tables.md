# Kernel Exploitation Techniques: Turning The (Page) Tables

May 7, 2025

![Kernel Exploitation Techniques: Turning The (Page) Tables](https://sam4k.com/content/images/2025/07/tired_computer.gif)

Two posts in the space of two weeks?! What on earth has gotten into me. Well, I figured I ought to get into the OffensiveCon spirit and get another post on exploitation out there.

So today we’ll be looking at (user) page table exploitation. If you’ve been keeping up with some of the great kernel exploitation research put out there lately (of which I will be sharing plenty of in this article, don’t worry!), you might have noticed a trend in techniques targeting page tables in order to gain powerful read/write primitives.

## Paging Primer

![](https://sam4k.com/content/images/2025/05/what_am_i_looking_at.gif)

he’s looking at pages, get it?

Some more useful bits (figuratively speaking) worth mentioning are that:

- Page table entries aren’t just pointers to the next level/memory, they can also contain important metadata like permissions (spoiler alert).
- It’s not just PTEs that can point to physical memory. There’s a concept of huge pages, whereby a PMD points to a huge page of physical memory (a bit out of scope for this).
- The kernel’s page tables are setup at boot time. A process’ page tables are setup when it’s created. It used to be the case that the kernel’s page tables were copied into each process’ tables (remember, they span a mutually exclusive virtual address range).
- However, since Meltdown (2018) and speculative execution side-channely shenanigans, Kernel Page Table Isolation (KPTI, [`CONFIG_PAGE_TABLE_ISOLATION`](https://cateee.net/lkddb/web-lkddb/PAGE_TABLE_ISOLATION.html) / [`CONFIG_MITIGATION_PAGE_TABLE_ISOLATION`](https://cateee.net/lkddb/web-lkddb/MITIGATION_PAGE_TABLE_ISOLATION.html)) was introduced. This removes the kernel mappings from userspace, switching to a separate page table will all the mappings when entering “kernel mode” (i.e. during a syscall, interrupt).

I’ll touch on all of this in much more detail in the next instalment of my memory [management linternals series](https://sam4k.com/linternals/#memory-management), but there’s also plenty of great resources out there[[1]](https://docs.kernel.org/mm/page_tables.html)[[2]](https://github.com/lorenzo-stoakes/linux-vm-notes/blob/master/sections/page-tables.md).

------------------------------------------------------------------------

1.  <https://docs.kernel.org/mm/page_tables.html>
2.  <https://github.com/lorenzo-stoakes/linux-vm-notes/blob/master/sections/page-tables.md>

With that mildly relevant tangent out of the way, let’s look at some code. Due to the tight integration with the hardware, some of the page table handling code is architecture specific. For `x86_64` our trail starts here:

``` c
gfp_t __userpte_alloc_gfp = GFP_PGTABLE_USER | PGTABLE_HIGHMEM;

pgtable_t pte_alloc_one(struct mm_struct *mm)
{
	return __pte_alloc_one(mm, __userpte_alloc_gfp);
}
```

For our little walk, I’m going to use the following program to setup an interesting virtual address space to explore via kernel debugging:

``` c
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#define PAGE_SIZE (0x1000UL)
#define PT_SIZE (512 * PAGE_SIZE) // 0x200000
#define PMD_SIZE (512 * PT_SIZE)  // 0x40000000
#define PUD_SIZE (512 * PMD_SIZE) // 0x8000000000
#define PGD_SIZE (512 * PUD_SIZE) // 0x1000000000000

int main()
{
    int fd = open("test.txt", O_RDONLY);

    mmap((void*)PUD_SIZE + PMD_SIZE + PT_SIZE, 0x1000, PROT_READ | PROT_WRITE, MAP_ANONYMOUS | MAP_PRIVATE | MAP_FIXED | MAP_POPULATE, -1, 0);
    mmap((void*)PUD_SIZE + PMD_SIZE + PT_SIZE + PAGE_SIZE, 0x1000, PROT_READ, MAP_ANONYMOUS | MAP_PRIVATE | MAP_FIXED | MAP_POPULATE, -1, 0);
    mmap((void*)PUD_SIZE + PMD_SIZE + PT_SIZE + PAGE_SIZE + PAGE_SIZE, 0x1000, PROT_READ, MAP_PRIVATE | MAP_FIXED | MAP_POPULATE, fd, 0);

    getchar(); // pause program so i can set a bp to trigger on the next mmap()
    mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_ANONYMOUS | MAP_PRIVATE, -1, 0);

    return 0;
}
```

We can also do it the technical way and explore the bits of the address. `PUD_SIZE + PMD_SIZE + PT_SIZE == 0x8040200000`. Let’s check out the bits:

```
Bit:  63 62 61 60 59 58 57 56 55 54 53 52 51 50 49 48 47 46 45 44 43 42 41 40 39 38 37 36 35 34 33 32
Val:   0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  1  0  0  0  0  0  0  0

Bit:  31 30 29 28 27 26 25 24 23 22 21 20 19 18 17 16 15 14 13 12 11 10  9  8  7  6  5  4  3  2  1  0
Val:   0  1  0  0  0  0  0  0  0  0  1  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0  0
```

[`CONFIG_RANDOMIZE_BASE`](https://cateee.net/lkddb/web-lkddb/RANDOMIZE_BASE.html) is the kernel config option that enables randomising the address of the kernel image (KASLR). Below is the description for the x86_64 option:

> In support of Kernel Address Space Layout Randomization (KASLR), this randomizes the physical address at which the kernel image is decompressed and the virtual address where the kernel image is mapped, as a security feature that deters exploit attempts relying on knowledge of the location of kernel code internals.
>
> **On 64-bit, the kernel physical and virtual addresses are randomized separately.**
