## Introduction

In this two-part blog series, we will explore Apple’s groundbreaking Memory Integrity Enforcement (MIE) feature. In Part 1, we’ll cover the fundamentals: what memory corruption vulnerabilities are, how MIE works at a technical level, and how to analyze the kernel implementation using Binary Ninja. In Part 2, we’ll shift to the practical side—enabling MIE in applications, checking entitlements, and analyzing crash logs.

Memory corruption vulnerabilities represent the most critical and persistent security challenge facing the industry today. When we look at the statistics, both Google and Microsoft have published data showing that approximately **70%** of all severe security vulnerabilities in their codebases stem from memory safety issues. These aren’t just theoretical problems, they are the foundation of virtually every sophisticated attack that we see in the wild.

### The Memory Safety Crisis

Let’s break down what we mean by memory corruption. The three most common categories are:

- **Buffer Overflows** – Where an attacker writes beyond the bounds of an allocated memory region
- **Use-After-Free (UAF)** – Where memory is accessed after it has been freed and potentially reallocated
- **Type Confusion** – Where memory is interpreted as the wrong type

### MIE vs AddressSanitizer: Why Hardware Matters

Before MIE, the industry’s best tool for finding memory bugs was **AddressSanitizer (ASan)**—a compiler-based instrumentation tool. While ASan has been invaluable for developers, it has fundamental limitations that make it unsuitable for production deployment:

| Aspect | AddressSanitizer (ASan) | Memory Integrity Enforcement (MIE) |
|----|----|----|
| **Implementation** | Software instrumentation | Hardware-enforced (A19 silicon) |
| **Performance Overhead** | 50-100% slowdown | Near-zero (tag checks in LDR/STR) |
| **Memory Overhead** | 2-3x memory usage | ~3% for tag storage |
| **Deployment** | Development/testing only | Always-on in production |
| **Bypass Difficulty** | Software-bypassable | Hardware-enforced |

ASan is a *detection* tool for developers—it helps find bugs during testing but cannot be shipped to end users due to its massive overhead. MIE, by contrast, is a *protection* mechanism that runs on every customer device with no performance penalty.

``` plaintext
┌─────────────────────────────────────────────────────────────────┐
│                    DEVELOPMENT → PRODUCTION                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   ASan (Development)          MIE (Production)                  │
│   ┌─────────────────┐         ┌─────────────────┐               │
│   │ Find bugs in    │         │ Stop exploits   │               │
│   │ testing         │   →→→   │ on user devices │               │
│   │                 │         │                 │               │
│   │ 50-100% slower  │         │ Zero overhead   │               │
│   │ 2-3x memory     │         │ ~3% memory      │               │
│   └─────────────────┘         └─────────────────┘               │
│                                                                 │
│   "Find bugs before release"  "Block exploits in the wild"      │
└─────────────────────────────────────────────────────────────────┘
```

### The Philosophy

Apple combined their hardware innovations (A19 silicon), software security measures, and secure allocators into one unified design. The result is a **complete end-to-end memory safety solution** that closes entire classes of exploitation techniques.

------------------------------------------------------------------------

### Step 2: Tag the Pointer (IRG Instruction)

The pointer is tagged using the **IRG (Insert Random Tag)** instruction:

``` asm
IRG x0, x0, x1
; x0: Untagged address (0xFFFFFE0008493520)
; x1: Exclusion mask (recent tags to avoid)
; Result: Tagged address (0xAFFFFFFE0008493520, tag = 0xA)
```

### Step 3: Tag the Memory (STG Instruction)

The memory that this pointer points to must also be tagged using the **STG (Store Tag)** instruction:

``` asm
STG x0, [x0], #16   ; Tag granule 0 with 0xA
STG x0, [x0], #16   ; Tag granule 1 with 0xA
STG x0, [x0], #16   ; Tag granule 2 with 0xA
STG x0, [x0], #16   ; Tag granule 3 with 0xA
```

### Step 1: Download the Kernelcache

Using the `ipsw` tool from [blacktop’s ipsw repository](https://github.com/blacktop/ipsw):

``` bash
$ ipsw extract --remote --kernel \
  "https://updates.cdn-apple.com/.../iPhone18,3_26.1_23B85_Restore.ipsw"

Extracting kernelcache
  • Created 23B85__iPhone18,3/kernelcache.release.iPhone18,3
```

### Finding the IRG and STG Instructions

Search for `IRG` in Binary Ninja. You’ll find a function that implements MTE tag initialization. Let’s rename it **irg-stg**:

![Binary Ninja function implementing MTE tag initialization (IRG-STG)](https://www.8ksec.io/images/blog/bin1.webp)

![Binary Ninja disassembly showing IRG and STG instructions in the MTE tag initialization function](https://www.8ksec.io/images/blog/bin2.webp)

![Binary Ninja IRG-STG function](https://www.8ksec.io/images/blog/bin3.png)

``` plaintext
┌─────────────────────────────────────────────────────────────────┐
│ Function: irg-stg (0xfffffe00084934a8)                          │
│ Purpose: MTE tag initialization for kernel memory regions       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   IRG x0, x0, x1      ; Generate random tag                     │
│   ...                                                           │
│   STG x0, [x0], #16   ; Store tag to memory                     │
│   STG x0, [x0], #16                                             │
│   ...                                                           │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### MTE Instructions Reference

| Instruction | Purpose                                                |
|-------------|--------------------------------------------------------|
| `IRG`       | Insert Random Tag – generates random 4-bit tag         |
| `STG`       | Store Tag – stores tag for 16-byte granule             |
| `ST2G`      | Store Tag Pair – stores tags for 32 bytes (2 granules) |
| `STGM`      | Store Tag Multiple – bulk tagging for large regions    |
| `GMI`       | Get Mask of Included tags – builds exclusion mask      |
| `LDG`       | Load Tag – reads tag from memory                       |
