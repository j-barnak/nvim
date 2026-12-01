# How AUTOSLAB Changes the Memory Unsafety Game

By [Zhenpeng Lin](https://zplin.me/)

August 11, 2021

## Introduction

Memory safety bugs are inevitable in software written in low-level programming languages. A recent [report](https://www.zdnet.com/article/chrome-70-of-all-security-bugs-are-memory-safety-issues/) suggests that roughly 70% of all security bugs found in Chrome are memory safety bugs and about 70% of all security updates for Microsoft products addresses memory safety bugs. The number aligns with my observation for the Linux kernel; my analysis indicates that about 67% of all fixed bugs tracked by [Syzbot](https://syzkaller.appspot.com/) are memory safety bugs.

## Evaluating AUTOSLAB

The evaluation was done during my 3-month internship at Open Source Security, Inc. I was asked to publish whatever I found for AUTOSLAB (either good or bad). To have a systematic evaluation, AUTOSLAB was evaluated from the following aspects:

1.  The completeness of isolation implemented in AUTOSLAB. Incompleteness of isolation means that some objects are not isolated into different caches. If two object types are not isolated and can be allocated into the same cache, the design goal of isolation is not fulfilled. Therefore, the security guarantee cannot be provided.

2.  The possible attacks to abuse the isolation. The mechanism used to enforce the isolation is based on the memory caches in the kernel slab allocator, which is not designed for security purposes. Here, I discuss how the attackers could potentially abuse the isolation mechanism to conduct attacks and how AUTOSLAB mitigates these attacks.

3.  The security improvement of AUTOSLAB. Compared to using general caches without isolation, AUTOSLAB mitigates the memory layout manipulation for exploitation. Here, I evaluate how resilient AUTOSLAB is against memory layout manipulation when it comes to different types of memory corruption.

4.  The performance overhead and usability of AUTOSLAB. Security is not the only factor to consider when adopting a mitigation. I will also evaluate the performance overhead/gain introduced by AUTOSLAB and discuss its usability when deploying AUTOSLAB.

### 1. Completeness of isolation

As AUTOSLAB automatically converts calls of allocation functions to dedicated functions that allocate heap objects from dedicated memory caches, the potential incompleteness of isolation comes from two conditions: 1) the allocation functions to be converted are not included in AUTOSLAB. 2) the call statements of the allocation functions are not identified and thus are not converted by AUTOSLAB.

#### Identifying allocation functions

In addition to the standard allocation functions like `k*alloc*`, there exist some wrappers of `k*alloc*` in the Linux kernel (e.g., sock_kmalloc).

``` c
void *sock_kmalloc(struct sock *sk, int size, gfp_t priority) 
{ 
    ... 
    mem = kmalloc(size, priority); 
    if (mem) 
        return mem; 
    ... 
} 
```

The wrapped allocation function, in this case, is used to allocate memory for different sock options. It is called in different functions and the allocated memory is cast to different types of objects.

``` c
int ip6_mc_source(int add, int omode, struct sock *sk, 
    struct group_source_req *pgsr) 
{ 
    ...
    struct ip6_sf_socklist *newpsl;
    ...
    newpsl = sock_kmalloc(sk, IP6_SFLSIZE(count), GFP_ATOMIC); [1]
    ...
}

static int __ipv6_sock_mc_join(struct sock *sk, int ifindex, const struct in6_addr *addr, unsigned int mode) 
{
    ...
    struct ipv6_mc_socklist *mc_lst;
    ...
    mc_lst = sock_kmalloc(sk, sizeof(struct ipv6_mc_socklist), GFP_KERNEL); [2]
    ...
}
```

#### Cross-cache overflow

When a dedicated memory cache is created for a specific type of object, only that type of object will exist in that cache, thus preventing objects with different types from being adjacent. However, slab pages of different slab caches can be adjacent to each other. When slab A is adjacent to slab B, the object at the end of the slab A becomes adjacent to another object at the beginning of slab B. As such, there is a chance that attackers can place a slab page with any type of victim object right after the slab page of vulnerable objects and overflow the victim object to perform attacks.

![Diagram of a cross-cache overflow](https://grsecurity.net/img/cross_cache_overflow.png)

##### a. In-cache overflow

This type of overflow belongs to the cases that always overwrite the memory region within a single cache. Compared to using general caches without isolation, some conditions need to be satisfied to achieve successful exploitation with AUTOSLAB.

###### i. The vulnerable object can be exploited as the victim object.

The vulnerable object itself has some critical data (e.g., data pointer) that can be utilized to perform exploitation. In this case, no memory manipulation is required for exploitation. According to my investigation of the public exploits and write-ups for the Linux kernel in the past 5 years, only [CVE-2016-8633](https://eyalitkin.wordpress.com/2016/11/06/cve-publication-cve-2016-8633/), [CVE-2016-9793](https://github.com/xairy/kernel-exploits/blob/master/CVE-2016-9793/poc.c) and [CVE-2017-1000112](https://github.com/xairy/kernel-exploits/blob/master/CVE-2017-1000112/poc.c) satisfy this condition among 18 heap overflow vulnerabilities.

###### ii. Corrupting the heap allocator’s freelist

###### ii. Trigger the overflow from the end of the slab page

Attackers can also trigger the overflow from the end of the vulnerable slab page and reliably overflow to the adjacent slab page. This requires the attackers to have the ability of probing the detailed object layout in the cache, i.e., which vulnerable object is at the end of the slab page. The conditions are:

- The vulnerable object can be used to probe the position of the overflow. The attackers can partially overwrite the adjacent vulnerable object and probe which one has been overwritten, thus determining the cache layout: which one is behind which one.
- The vulnerability has the overread ability. The attackers can utilize the ability to leak the memory content and thus probe the memory layout in the cache, identifying the vulnerable object at the end of the slab page. This ability also empowers the attacker to bypass the random offset at the beginning of the slab page.

### 4. Performance and usability

#### Performance

To evaluate the performance of AUTOSLAB, I used iperf to test network throughput, hackbench to test the scheduler, and [lmbench](https://sourceforge.net/projects/lmbench/files/development/lmbench-3.0-a9/) to test the overall system performance. The performance evaluation was done on a physical machine with a Intel Core i7-4600U (dual core, 2.10GHz), 16 GB memory, and 500G HDD. Before running any benchmark, I disabled the CPU turbo and SMT for benchmark stability. I also changed cpufreq governor to to performance. The kernel used was Linux 5.12.19 patched with grsecurity. The comparison was performed between a config that enabled the AUTOSLAB feature and another one that does not (baseline).

In the network throughput test, I ran iperf for 5 rounds, with each round being run for 60 seconds. It turns out, on average, the kernel built with AUTOSLAB enabled has **1.2%** more throughput than the baseline kernel.

For the scheduler stress test, I used the following command and ran the test for 50 rounds.

```
hackbench -s 8000 -l 1000 -g 100 -f 10
```

On average, the kernel with AUTOSLAB enabled runs **0.08%** slower than the one without AUTOSLAB.

For lmbench, I ran the benchmark for 10 rounds with the default configuration. Lmbench measures the latency and bandwidth of the system. The results are the following:

| Latency in ms             | Baseline | AUTOSLAB | Overhead |
|---------------------------|----------|----------|----------|
| Context Switching (2p/0k) | 0.92     | 0.88     | - 4.3%   |
| UDP                       | 8.66     | 9.17     | +5.9%    |
| TCP                       | 11.36    | 10.76    | -5.3%    |
| 0K File Create            | 6.37     | 6.65     | +4.3%    |
| 0K File Delete            | 4.43     | 4.77     | +7.7%    |
| 10K File Create           | 13.29    | 13.62    | +2.5%    |
| 10K File Delete           | 6.68     | 7.10     | +6.3%    |
| Mmap                      | 91.33    | 91.00    | -0.4%    |

| Bandwidth in MB/s | Baseline | AUTOSLAB | Overhead |
|-------------------|----------|----------|----------|
| Pipe              | 4122.1   | 4380.8   | -6.3%    |
| AF UNIX           | 8922.8   | 8933.6   | -0.1%    |
| TCP               | 5839.1   | 5881.0   | -0.7%    |
| File Reread       | 6658.1   | 6752.4   | -1.4%    |
| Mmap Reread       | 12.03K   | 11.6K    | +3.6%    |
| Bcopy(libc)       | 8471.9   | 8165.6   | +3.6%    |
| Bcopy(hand)       | 5375.9   | 5369.8   | +0.1%    |
| Mem Read          | 9086.1   | 9520.2   | -4.8%    |
| Mem Write         | 8265.3   | 8045.6   | +2.7%    |

#### Usability

Enabling AUTOSLAB in grsecurity's kernel is simple; what needed is to enable it in the kernel configuration. No additional effort is required.
