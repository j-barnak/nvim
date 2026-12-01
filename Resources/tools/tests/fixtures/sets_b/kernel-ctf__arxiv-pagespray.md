# Take a Step Further: Understanding Page Spray in Linux Kernel Exploitation

Ziyi Guo*, Dang K Le*, Zhenpeng Lin*, Kyle Zeng†

Affiliation: Ruoyu Wang†, Tiffany Bao†, Yan Shoshitaishvili†, Adam Doupé†, Xinyu Xing*

Affiliation: * Northwestern University

Email: {n7l8m4,dangle2029,zplin}@u.northwestern.edu

Email: xinyu.xing@northwestern.edu

Affiliation: † Arizona State University

Email: {zengyhkyle,fishw,tbao,yans,doupe}@asu.edu

## 1 Introduction

Despite being an emerging technique in Linux kernel exploitation, the security impact of Page Spray has been underestimated, and Page Spray has been considered obsolete to modern Linux systems. Prior Page Spray attacks [[45](#bib.bib45)][^1] only work under constrained memory environments (hundreds of MBs memory) where the Linux operating system will allocate kernel-freed physical pages for user-space memory requests when the system is under memory pressure. Such situation unlikely happens in modern Linux systems as memory increases significantly and that modern Linux operating systems will kill a memory-intensive user-space process to handle extra user-space memory requests under memory pressure. Therefore, prior Page Spray attacks no longer work in modern Linux operating systems.

In summary, this paper makes the following contributions:

- We provide a well-structured and comprehensive formalization of the Page Spray exploitation technique. Our model showcases the compatibility and adaptability of Page Spray across various vulnerability types.
- We conduct a methodical evaluation of the exploitability and stability of the Page Spray exploitation technique. This emerging and promising technique has been relatively unexplored, making our study a valuable addition to the understanding of Page Spray.
- We systematically analyze the root causes of Page Spray Exploitation within the Linux Kernel. Our analysis identifies key design-level security risks, categorizing these into three distinct root causes. We also introduce an analysis model, and implement it as a LLVM-based analyzer for Page Spray to identify the occurrences of such root causes in the kernel.
- To raise awareness within the community, we discuss and evaluate general and potential mitigation techniques for countering Page Spray exploitation. Additionally, we introduce a lightweight mitigation approach.

## 3 Threat Model

![](https://arxiv.org/html/2406.02624v3/exploitmodel.drawio.png)

Figure 1: Page Spray Exploit Model for Double Free.

In our established threat model, we assume that, in a real-world exploitation scenario, an adversary gains access to unprivileged permissions within the Linux environment and aims to exploit a kernel vulnerability related to heap memory corruption such as UAF, DF, and OOB as a means to escalate their privileges. It is important to note that we take into consideration typical security protections and mitigations that are enabled on most real-world Linux systems, including KASLR [[14](#bib.bib14)], SMEP [[21](#bib.bib21)], SMAP [[41](#bib.bib41)], KPTI [[35](#bib.bib35)], FREELIST RANDOM [[16](#bib.bib16)], HARDENED FREELIST [[37](#bib.bib37)], CFI [[15](#bib.bib15)]. For Android cases, we also include KCFI [[17](#bib.bib17)], and Memory Tagging [[47](#bib.bib47)] on Pixel devices.

## 5 Root Cause of Page Spray

### 5.2 Copy-Write Call Mode

#### Raw Page-Level Buffer.

In consideration of the kernel’s design, several subsystems incorporate a function that initially sets up a buffer and subsequently triggers and writes to this buffer as needed. An example of this can be observed in the code snippet shown in List [1](#LST1), which is part of the pipe subsystem.

Within the pipe subsystem, a meta-control structure responsible for buffer management is referred to as pipe_buffer. This structure employs a pointer to page(s) to locate and access the actual buffer when there’s a buffer-write request originating from user space. In the pipe_write() function’s operations, after simplification, it’s evident that the kernel’s intention is to first allocate multiple pages as required. Subsequently, these allocated pages are assigned to the page buffer pointer inside the corresponding pipe_buffer object. Finally, the function copy_page_from_iter() is invoked to carry out the specific copy-write operations.

It’s worth mentioning that when the pipe_buffer is generated and initialized, the page buffer is not allocated and assigned immediately in practice. Instead, the kernel defers the allocation of page buffers until a buffer’s copy-write request is received and processed. This represents a delay-allocation strategy employed by the kernel for page buffers.

``` c
struct pipe_buffer {
	struct page *page;
	unsigned int offset, len;
	const struct pipe_buf_operations *ops;
        ...
};
static ssize_t
pipe_write(..., struct iov_iter *from) {
for (;;) {
    if (!page) {
        page = alloc_page(GFP_HIGHUSER | __GFP_ACCOUNT);
        ...
    }
    buf->page = page;
    copied = copy_page_from_iter(page, 0, PAGE_SIZE, from);
    }
}
```

Listing 1: Copy-Write implementation in Pipe subsystem.

## 9 Mitigation Discussion

### 9.2 Rethinking Memory Reuse

#### Macro-Performance Overhead.

To assess the macro-performance impact of the aforementioned patches, we implemented both of them in Linux version 6.1. We conducted our experiments on a bare-metal machine equipped with 32GB of memory, a 200GB SSD storage drive, and a 4-core 11th Gen Intel i7 processor running at 2.90GHz. The performance evaluations were executed using Phoronix-Benchmarks [[36](#bib.bib36)]. For each specific benchmark case, we ran the tests five times and calculated the average results. The outcomes of our measurements are summarized in Table [4](#S9.T4). Notably, the introduction of Virtual SLUB seems to result in an approximate 4% macro-overhead in these benchmarks. In contrast, the Hardened patch introduces minimal and practically negligible performance overhead.

| Benchmark          | Slab-Virtual | Direct-Mitigation |
|--------------------|--------------|-------------------|
| Sys-RAM (MB/s)     | 2.26%        | -0.43%            |
| Sys-CPU (Events/s) | -0.95%       | -4.08%            |
| FFmpeg (s)         | -0.95%       | 0.11%             |
| OpenSSL (Verify/s) | 3.43%        | -2.72%            |
| OpenSSL (Sign/s)   | 2.78%        | 1.18%             |
| PHPBench (Score)   | 3.33%        | 0.40%             |
| PyBench (ms)       | 11.70%       | -1.29%            |
| GIMP (s)           | 10.19%       | 5.57%             |
| PostMark (TPS)     | 7.67%        | 1.00%             |
| Apache (Req/s)     | 3.80%        | 1.43%             |
| Memcached(Ops/s)   | 10.64%       | 1.93%             |
| Redis(Req/s)       | 3.68%        | -0.82%            |
| Nginx(Req/s)       | -3.14%       | -1.62%            |
| Geo-Mean           | 4.09%        | 0.02%             |

Table 4: The Overhead on Phoronix Benchmarks.

## References

- [1] Chapter 8 Slab Allocator. [https://www.kernel.org/doc/gorman/html/understand/understand011.html](https://www.kernel.org/doc/gorman/html/understand/understand011.html).
- [2] Weiteng Chen, Xiaochen Zou, Guoren Li, and Zhiyun Qian. KOOBE: Towards facilitating exploit generation of kernel Out-Of-Bounds write vulnerabilities. In Proceedings of the 29th USENIX Security Symposium, 2020.

[^1]: This paper names Page Spray physmap-based attacks. We use the term “Page Spray” in this paper since this name is more broadly used in the Linux kernel security community.
