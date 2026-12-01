![](https://dangokyo.wordpress.com/wp-content/uploads/2018/10/20181030004.jpg?w=809&h=455)

## Introduction

I will continue to talk about the exploitation of CVE-2017-7308. In this post, I will discuss the implementation details of buddy allocator and SLUB allocator in Linux-4.10.6. I will show how to put the victim object (struct packet_sock in this post) next adjacent to the vulnerable buffer (packet rv_ring buffer in [previous post](https://dangokyo.wordpress.com/2018/10/11/linux-kernel-exploitation-setting-up-debugging-environment/)).  
In [3], a general abstraction of Linux Kernel memory management is given as following picture. From the picture, we can find that two types of allocators (slab allocator and buddy allocator) are provided for Linux kernel functions. For both allocators, I will give some debugging info to give a straight view on how those objects are allocated and shaped in memory combined with some explanation on the source code.  

![](https://dangokyo.wordpress.com/wp-content/uploads/2018/10/20181027001.png?w=809)

To avoid potential confusions, I need to explain what is “slab allocator”, “SLAB allocator” and “SLUB allocator” based on the explanation in [5] and [6].  
“slab” is a special data structure, which is used in the memory management in Linux kernel.  
“slab allocator” is in the core of the kernel’s memory management, which is built upon slab.  
“SLAB allocator” is one of the implementations of slab allocator, which is the default allocator for entire 2.4 and early 2.6 Linux Kernel releases.[7]  
“SLUB allocator” is another implementation of slab allocator, which has become the default allocator since 2.6.30.[7]  
In this post, I will only discuss the SLUB allocator. For other information about SLAB allocator and SLUB allocator could be found on Phrack magazine.[8][9]

## Buddy Allocator

We will introduce the Buddy allocator starting from the invoking *alloc_pg_vec* in *packet_set_ring* function.

``` cpp
// net/packet/af_packet.c:4100
static struct pgv *alloc_pg_vec(struct tpacket_req *req, int order)
{
	unsigned int block_nr = req->tp_block_nr;
	pg_vec = kcalloc(block_nr, sizeof(struct pgv), GFP_KERNEL);
	if (unlikely(!pg_vec))
		goto out;

	for (i = 0; i < block_nr; i++) {
		pg_vec[i].buffer = alloc_one_pg_vec_page(order);
		if (unlikely(!pg_vec[i].buffer))
			goto out_free_pgvec;
	}
}

// net/packet/af_packet.c#L4075
static char *alloc_one_pg_vec_page(unsigned long order)
{
	char *buffer;
	gfp_t gfp_flags = GFP_KERNEL | __GFP_COMP |
			  __GFP_ZERO | __GFP_NOWARN | __GFP_NORETRY;

	buffer = (char *) __get_free_pages(gfp_flags, order);
	if (buffer)
		return buffer;
}

// mm/page_alloc.c:3869
unsigned long __get_free_pages(gfp_t gfp_mask, unsigned int order)
{
	struct page *page;
	page = alloc_pages(gfp_mask, order);
	if (!page)
		return 0;
	return (unsigned long) page_address(page);
}

// mm/page_alloc.c:3768
/*
 * This is the 'heart' of the zoned buddy allocator.
 */
struct page *
__alloc_pages_nodemask(gfp_t gfp_mask, unsigned int order,
			struct zonelist *zonelist, nodemask_t *nodemask)
{
	/* First allocation attempt */
	page = get_page_from_freelist(alloc_mask, order, alloc_flags, &ac);
	if (likely(page))
		goto out;

no_zone:
	/*
	 * Runtime PM, block IO and its error handling path can deadlock
	 * because I/O on the device might not complete.
	 */
	alloc_mask = memalloc_noio_flags(gfp_mask);
	ac.spread_dirty_pages = false;
	if (unlikely(ac.nodemask != nodemask))
		ac.nodemask = nodemask;
	page = __alloc_pages_slowpath(alloc_mask, order, &ac);
}

// mm/page_alloc.c:1789
/*
 * Go through the free lists for the given migratetype and remove
 * the smallest available page from the freelists
 */
static inline
struct page *__rmqueue_smallest(struct zone *zone, unsigned int order,
						int migratetype)
{
	unsigned int current_order;
	struct free_area *area;
	struct page *page;

	/* Find a page of the appropriate size in the preferred list */
	for (current_order = order; current_order < MAX_ORDER; ++current_order) {
		area = &(zone->free_area[current_order]);
		page = list_first_entry_or_null(&area->free_list[migratetype],
							struct page, lru);
		if (!page)
			continue;
		list_del(&page->lru);
		rmv_page_order(page);
		area->nr_free--;
		expand(zone, page, order, current_order, area, migratetype);
		set_pcppage_migratetype(page, migratetype);
		return page;
	}
	return NULL;
}
```

At present, I give a execution flow from invoking buddy allocator API to the low-level implementation. Let me give an overview of buddy allocator now.

``` cpp
struct free_area  free_area[MAX_ORDER];

struct free_area {
	struct list_head	free_list[MIGRATE_TYPES];
	unsigned long		nr_free;
};
```

And the overview of memory management of buddy allocator is given below:  
![](https://dangokyo.wordpress.com/wp-content/uploads/2018/10/20181029001.png?w=809&h=294)

The size of each page is decided by the **order** and can be calculated as 2^(order) * PAGE_SIZE. In my test, PAGE_SIZE is 4KB. To be more particular, if **order** is 0, the size of allocated page is 0x1000 bytes. If **order** is 3, the size of allocated page is 0x8000 bytes.

We give [10] to present a direct view of how the allocated pages are arranged. Via setting the breakpoint in *alloc_one_pg_vec_page*, we can get the address of every allocated page in memory as below in the chronological order:  
![](https://dangokyo.wordpress.com/wp-content/uploads/2018/10/20181029002.png?w=809)  
Since there are hundreds of allocated pages there, I list the allocated page below

``` bash
0xffff88007a7c0000 -> 0xffff88007a7d8000 [4]
0xffff8800798a0000 -> 0xffff880079bf8000 [108]
0xffff880076c00000 -> 0xffff880076ff8000 [128]
0xffff880076800000 -> 0xffff880076bf8000 [128]
0xffff880076400000 -> 0xffff8800767f8000 [128]
0xffff880076000000 -> 0xffff8800763f8000 [128]
0xffff880075c00000 -> 0xffff880075ff8000 [128]
0xffff880075800000 -> 0xffff880075bf8000 [128]
0xffff880075400000 -> 0xffff8800757f8000 [128]
0xffff880075000000 -> 0xffff880075088000 [18]
```

From the observation above, we can find that what we do here is de-fragmentation. We can find that the first line and second line is to exhaust all of the available pages of size 0x8000 bytes in *free_area*. From third line to ninth line, buddy allocator allocates 128 pages of size 0x8000 bytes (0x400000 bytes in total). Another interesting observation is that the base address of allocated memory for holding the 128 pages is actually decreasing.  
Next job is to put the victim object right after the buffer.

## Overwrite the Victim

We use some debugging script to test [11].

``` bash
Breakpoint 1, 0xffffffff8174206c in skb_copy_from_linear_data_offset (skb=<optimized out>, len=<optimized out>, to=<optimized out>, offset=<optimized out>) at /home/dango/Kernel/linux-4.10.6/include/linux/skbuff.h:3172
3172		memcpy(to, skb->data + offset, len);

(gdb) x/10i $rip
=> 0xffffffff8174206c <skb_copy_bits+92>:	callq  0xffffffff8134c330 <memcpy>
   0xffffffff81742071 <skb_copy_bits+97>:	sub    %r12d,%r13d
   0xffffffff81742074 <skb_copy_bits+100>:	mov    -0x38(%rbp),%r10
   0xffffffff81742078 <skb_copy_bits+104>:	je     0xffffffff817421ec <skb_copy_bits+476>
   0xffffffff8174207e <skb_copy_bits+110>:	add    %rbx,-0x30(%rbp)
   0xffffffff81742082 <skb_copy_bits+114>:	mov    %r14d,%ebx
   0xffffffff81742085 <skb_copy_bits+117>:	mov    0xc4(%r10),%eax
   0xffffffff8174208c <skb_copy_bits+124>:	xor    %ecx,%ecx
   0xffffffff8174208e <skb_copy_bits+126>:	mov    $0x30,%r9d
   0xffffffff81742094 <skb_copy_bits+132>:	add    0xc8(%r10),%rax
(gdb) x/8gx $rsi
0xffff88007a6c9010:	0x4242424242424242	0x4242424242424242
0xffff88007a6c9020:	0x0000000000024242	0x0000000000022ca0
0xffff88007a6c9030:	0x0000000000200000	0x0000000600000001
0xffff88007a6c9040:	0x0000000000023bc0	0x0000000000223bc0
(gdb) p/x $rdx
$1 = 0x12

(gdb) x/8gx $rdi-0x37a
0xffff880075068800:	0x0000000000000000	0x0000000000000000
0xffff880075068810:	0x0000000040070011	0x0000000000000000
0xffff880075068820:	0x0000000000000000	0xffffffff81ee8720
0xffff880075068830:	0xffffffff81eda440	0x0000000000000000
(gdb) x/8gx $rdi-0x37a-0x800
0xffff880075068000:	0x0000000000000000	0x0000000000000000
0xffff880075068010:	0x0000000040070011	0x0000000000000000
0xffff880075068020:	0x0000000000000000	0xffffffff81ee8720
0xffff880075068030:	0xffffffff81eda440	0x0000000000000000
```

We can clearly observe that we can successfully overwrite a *packet_sock* structure in memory.

By far, there is another question arising during to the test: must the value be 0x8000 in function *pagealloc_pad(int count)*? According to our test, the answer is no. I change to value to 0x4000, 0x2000 and 0x1000, the overwrite on *packet_sock* is still successful.

## Conclusion

In this post, I give a detailed explanation on how two types of allocators work in the Linux Kernel. Based on their implementation details, I give two PoC files of CVE-2017-7308 to successfully overwrite the victim *packet_sock*.  
The next post should be about basic ROP chain to gain root privilege.

## Reference

[1] [https://googleprojectzero.blogspot.com/2017/05/exploiting-linux-kernel-via-packet.html](https://googleprojectzero.blogspot.com/2017/05/exploiting-linux-kernel-via-packet.html)  
[2] [https://events.static.linuxfound.org/sites/events/files/slides/slaballocators.pdf](https://events.static.linuxfound.org/sites/events/files/slides/slaballocators.pdf)  
[3] [http://students.mimuw.edu.pl/ZSO/Wyklady/05_pamiec/5_pamiec_en.html](http://students.mimuw.edu.pl/ZSO/Wyklady/05_pamiec/5_pamiec_en.html)  
[4] [http://fliphtml5.com/traq/olio/basic](http://fliphtml5.com/traq/olio/basic)  
[5] [https://lwn.net/Articles/229984/](https://lwn.net/Articles/229984/)  
[6] [https://events.static.linuxfound.org/images/stories/pdf/klf2012_kim.pdf](https://events.static.linuxfound.org/images/stories/pdf/klf2012_kim.pdf)  
[7] A Guide to Kernel Exploitation Attacking the Core, p160  
[8] [http://phrack.org/issues/64/6.html](http://phrack.org/issues/64/6.html)  
[9] [http://phrack.org/issues/66/15.html](http://phrack.org/issues/66/15.html)  
[10] [https://github.com/dangokyo/LinuxKernelExploit/blob/master/CVE-2017-7308/HeapPOC/HeapShapePOC.c](https://github.com/dangokyo/LinuxKernelExploit/blob/master/CVE-2017-7308/HeapPOC/HeapShapePOC.c)  
[11] [https://github.com/dangokyo/LinuxKernelExploit/blob/master/CVE-2017-7308/HeapPOC/HeapCrash.c](https://github.com/dangokyo/LinuxKernelExploit/blob/master/CVE-2017-7308/HeapPOC/HeapCrash.c)
