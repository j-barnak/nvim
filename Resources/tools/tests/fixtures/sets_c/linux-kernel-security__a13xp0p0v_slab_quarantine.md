# Linux kernel heap quarantine versus use-after-free exploits

Nov 30, 2020

It's 2020. Quarantines are everywhere – and here I'm writing about one, too. But this quarantine is of a different kind. In this article I'll describe the Linux Kernel Heap Quarantine that I developed for mitigating kernel use-after-free exploitation.

I will also summarize the discussion about the prototype of this security feature on the Linux Kernel Mailing List (LKML).

# Use-after-free in the Linux kernel

Use-after-free (UAF) vulnerabilities in the Linux kernel are very popular for exploitation. There are many exploit examples, some of them include:

- [CVE-2016-8655](https://seclists.org/oss-sec/2016/q4/607)
- [CVE-2017-6074](https://www.openwall.com/lists/oss-security/2017/02/26/2)
- [CVE-2017-2636](https://a13xp0p0v.tech/2017/03/24/CVE-2017-2636.html)
- [CVE-2017-15649](https://ssd-disclosure.com/ssd-advisory-linux-kernel-af_packet-use-after-free/)
- [CVE-2019-18683](https://a13xp0p0v.tech/2020/02/15/CVE-2019-18683.html)

UAF exploits usually involve **heap spraying**. Generally speaking, this technique aims to put attacker-controlled bytes at a defined memory location on the heap. Heap spraying for exploiting UAF in the Linux kernel relies on the fact that when `kmalloc()` is called, the slab allocator returns the address of memory that was recently freed:

![](https://a13xp0p0v.github.io/img/no_quarantine.png)

So allocating a kernel object with the same size and attacker-controlled contents allows overwriting the vulnerable freed object:

![](https://a13xp0p0v.github.io/img/uaf.png)

Note: Heap spraying for out-of-bounds exploitation is a separate technique.

# An idea

The first test is called `lkdtm_HEAP_SPRAY`. It allocates and frees an object from a separate `kmem_cache` and then allocates 400,000 similar objects. In other words, this test attempts an original heap spraying technique for UAF exploitation:

``` c
#define SPRAY_LENGTH 400000
    ...
    addr = kmem_cache_alloc(spray_cache, GFP_KERNEL);
    ...
    kmem_cache_free(spray_cache, addr);
    pr_info("Allocated and freed spray_cache object %p of size %d\n",
                    addr, SPRAY_ITEM_SIZE);
    ...
    pr_info("Original heap spraying: allocate %d objects of size %d...\n",
                    SPRAY_LENGTH, SPRAY_ITEM_SIZE);
    for (i = 0; i < SPRAY_LENGTH; i++) {
        spray_addrs[i] = kmem_cache_alloc(spray_cache, GFP_KERNEL);
        ...
        if (spray_addrs[i] == addr) {
            pr_info("FAIL: attempt %lu: freed object is reallocated\n", i);
            break;
        }
    }
    
    if (i == SPRAY_LENGTH)
        pr_info("OK: original heap spraying hasn't succeeded\n");
```

If `CONFIG_SLAB_QUARANTINE` is disabled, the freed object is instantly reallocated and overwritten:

``` plaintext
  # echo HEAP_SPRAY > /sys/kernel/debug/provoke-crash/DIRECT
   lkdtm: Performing direct entry HEAP_SPRAY
   lkdtm: Allocated and freed spray_cache object 000000002b5b3ad4 of size 333
   lkdtm: Original heap spraying: allocate 400000 objects of size 333...
   lkdtm: FAIL: attempt 0: freed object is reallocated
```

# What about performance?

I made [brief performance tests](https://www.openwall.com/lists/kernel-hardening/2020/10/01/7) of the quarantine PoC on real hardware and in virtual machines:

1.  Network throughput test using `iperf`  
    server: `iperf -s -f K`  
    client: `iperf -c 127.0.0.1 -t 60 -f K`

2.  Scheduler stress test  
    `hackbench -s 4000 -l 500 -g 15 -f 25 -P`

3.  Building the defconfig kernel  
    `time make -j2`

I compared vanilla Linux kernel in three modes:

- `init_on_free=off`
- `init_on_free=on` (upstreamed feature)
- `CONFIG_SLAB_QUARANTINE=y` (which enables `init_on_free`)

Network throughput test with `iperf` showed that:

- `init_on_free=on` gives **28.0 percent** less throughput compared to `init_on_free=off`.
- `CONFIG_SLAB_QUARANTINE` gives **2.0 percent** less throughput compared to `init_on_free=on`.

Amazingly, that discussion with Jann happened during Kees's Twitch stream in which he was testing my patch series (by the way, I recommend [watching the recording](https://www.youtube.com/watch?v=1sBMwnKNSw0)).

Quoting the mailing list:

``` plaintext
On 06.10.2020 21:37, Jann Horn wrote:
> On Tue, Oct 6, 2020 at 7:56 PM Alexander Popov wrote:
>> So I think the control over the time of the use-after-free access doesn't help
>> attackers, if they don't have an "infinite spray" -- unlimited ability to store
>> controlled data in the kernelspace objects of the needed size without freeing them.
   [...]
>> Would you agree?
>
> But you have a single quarantine (per CPU) for all objects, right? So
> for a UAF on slab A, the attacker can just spam allocations and
> deallocations on slab B to almost deterministically flush everything
> in slab A back to the SLUB freelists?

Aaaahh! Nice shot Jann, I see.

Another slab cache can be used to flush the randomized quarantine, so eventually
the vulnerable object returns into the allocator freelist in its cache, and
original heap spraying can be used again.

For now I think the idea of a global quarantine for all slab objects is dead.
```
