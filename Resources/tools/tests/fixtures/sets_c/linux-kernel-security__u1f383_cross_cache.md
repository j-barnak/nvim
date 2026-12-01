# Cross Cache Attack CheatSheet

Jan 3, 2025

Cross-cache attacks are highly powerful in Linux kernel exploitation because they can transfer a UAF from one object to another, even if the other object is allocated from a different slab.

The Theori team has also shared details of their kernelCTF exploitation using cross-cache attacks. You can find more information in [their talk at Hexacon 2024](https://www.hexacon.fr/slides/Cho_Lee-Utilizing_Cross-CPU_Allocation_to_Exploit_Preempt-Disabled_Linux_Kernel.pdf) and in the kernelCTF pull request for CVE-2024-50264 in the [google/security-research repo](https://github.com/google/security-research).

In this post, I will outline a simple process for doing cross-cache attacks, including steps to set up the exploitation environment. Enjoy!

## 1. Overview

The entire process is roughly divided into five steps:

1.  Spray object-A, shares the slab with object-V, and set up the slabs.
2.  Allocate the victim object-V from the slab.
3.  Free object-V.
4.  Free some objects, allowing the buddy system to recycle the slab.
5.  Spray object-B to overlap its memory with the freed object-V.

The key is **step 4**, and the conditions under which the buddy system reclaims a slab are as follows:

1.  Before moving a frozen slab into the partial list, if the number of CPU-level partial slabs (`oldslab->slabs`) is **greater than or equal to** `cpu_partial_slabs`, this partial list will be promoted to node-level partial slabs.
2.  During promotion, a for loop processes each slab. If the number of node-level partial slabs (`n->nr_partial`) is **greater than or equal to** `min_partial`, and the slab in the current iteration contains no active objects, **the slab will be discarded**.

| Attribute | Value | kmalloc-128 |
|----|----|----|
| cpu_partial | `/sys/kernel/slab/<slab>/cpu_partial` | 120 |
| order | `/sys/kernel/slab/<slab>/order` | 0 |
| slab_size | `/sys/kernel/slab/<slab>/slab_size` | 128 |
| objs_per_slab | `/sys/kernel/slab/<slab>/objs_per_slab` | 32 |
| min_partial | `/sys/kernel/slab/<slab>/min_partial` | 5 |
| cpu_partial_slabs | `DIV_ROUND_UP(cpu_partial * 2, ((PAGE_SIZE << order) / slab_size))` | 8 |

## 2. Cross-Cache Attack

> Ref: [PSPRAY: Timing Side-Channel based Linux Kernel Heap Exploitation Technique](https://www.usenix.org/system/files/sec23summer_79-lee-prepub.pdf) ![image-20240615160217077](https://u1f383.github.io/assets/image-20240615160217077.png)

The pseudocode is as follows:

``` c
int object_idx[cpu_partial_slabs + 1][objs_per_slab];
void side_channel_slab_state()
{
    unsigned long t0, t1;
    int obj_idx;

    while (1) {
        sched_yield();
        t0 = rdtsc_begin();
        obj_idx = allocate_objectA();
        t1 = rdtsc_end();

        if (is_time_consuming(t1 - t0)) {
            object_idx[0][0] = obj_idx;
            break;
        }
    }
}
```

Since the partial slabs are linked in reverse order, as follows:

``` plaintext
(kmem_cache->cpu_slab->partial) -> slab_4 -> slab_3 -> slab_2 -> slab_1 -> slab_0
```

Clearly, the time spent peaks every 32 allocations, which corresponds to the `objs_per_slab` value of the `kmalloc-128` slab.

``` plaintext
# [...]
[15]    Time taken: 48740
[16]    Time taken: 5590
# [...]
[46]    Time taken: 3080
[47]    Time taken: 43830
[48]    Time taken: 2090
# [...]
[78]    Time taken: 3460
[79]    Time taken: 31000
[80]    Time taken: 2500
# [...]
```

## 4. Notes

- Move a full slab from one CPU to another:

  ``` plaintext
  kfree(object)
  => x = (void *)object
  => folio = virt_to_folio(object)
  => slab = folio_slab(folio)
  => s = slab->slab_cache
  => slab_free(s, slab, x, _RET_IP_)
  => do_slab_free(s, slab, object, object, 1, addr)
  => c = raw_cpu_ptr(s->cpu_slab)
  => if (slab != c->slab) <----- different CPUs
    => __slab_free(s, slab, head, tail, cnt, addr)
      => if (kmem_cache_has_cpu_partial(s) && !prior)   <------ !prio == originally a full slab
        => put_cpu_partial(s, slab, 1)  <------ slab will be placed into existing CPU partial
      => if (!kmem_cache_has_cpu_partial(s) && !prior)
        => add_partial(n, slab, DEACTIVATE_TO_TAIL)  <------ create a new CPU partial
  ```

- The following is the execution flow of releasing a slab:

  ``` plaintext
  __free_slab()
  => __free_pages()
  => free_the_page()
    => if (pcp_allowed_order(order)) // 0,1,2,3
     => free_unref_page()
       => pcp = pcp_spin_trylock(zone->per_cpu_pageset)
       => free_unref_page_commit(zone, pcp, page, MIGRATE_UNMOVABLE, order=1)
         => list_add(&page->pcp_list, &pcp->lists[pindex])
         => if count exceeds the threshold (pcp->count >= high), some pages will be back to buddy system
          => free_pcppages_bulk()
  ```

- For allocation:

  ``` plaintext
  rmqueue_pcplist()
  => list = &pcp->lists[order_to_pindex(migratetype, order)]
  => __rmqueue_pcplist(..., list)
   => page = list_first_entry(list, struct page, pcp_list)
   => list_del(&page->pcp_list)
  ```
