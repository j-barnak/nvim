December 20, 2019

# Sanitized Emulation with QASan

> Update: the new QASan architecture is described and evaluated in this paper: <https://andreafioraldi.github.io/assets/qasan-secdev20.pdf>

Fuzzing techniques evolved and tools are nowadays able to reach a good coverage of target programs with techniques that allow fuzzers to bypass roadblocks [1] [2] [3] [4].

Source-level fuzzers such as AFL [5], AFLplusplus [6], libFuzzer [7] and honggfuzz [8] can make use of sanitization frameworks provided by compilers (GCC and LLVM) such as ASAN, MSAN, UBSAN [9] to detect bugs that don’t necessary crash the programs such as uninitialized reads, heap negative OOBs, and many others.

## AddressSanitizer

AddressSanitizer [11] is one of the most popular memory error detectors nowadays, mainly for its ease of use and speed (~2x slowdown respect to native) that makes it well suited for fuzzing.

It can catch different classes of bugs [12] and in a sound way thanks to the information provided by source-code analysis before instrumentation that enables the detection of bugs like OOB access of stack objects.

ASan uses a shadow memory to keep track of invalid areas of memory. Every memory access (or almost, some may be optimized out if proven to be safe) is instrumented in this way:

``` c
ShadowAddr = (Addr >> 3) + Offset;
if (ShadowIsPoisoned(ShadowAddr))
  ReportAndCrash(Addr);
ActualMemoryAccess(Addr);
```

Offset is architecture and OS-dependent, in general, it is an uncommon not used address in the program address space in a way that every 8 bytes of regular memory can be hashed to a single byte of shadow memory and each byte of the shadow memory hashed to unmapped memory (so that the program crashes if trying to do `MemoryAccess(ShadowAddr)`).

![BBs](https://andreafioraldi.github.io/assets/qasan_img1.png)

(picture from [11])

So, the workflow is the following:

- Expose a new syscall that is a dispatcher of routines like malloc/free/memcpy and other routines that ASan hooks.
- Instrument memory accesses in TCG [13] (the IR).
- Link QEMU with ASan.

In particular, when allocating memory from this new syscall for malloc/calloc/realloc/valloc/…, we have also to make it reachable from the guest marking its pages as readable and writeable in the target context.

Looking at the code, the QASan fake syscall dispatcher is similar to the following snippet:

``` c
static abi_long qasan_fake_syscall(abi_long action, abi_long arg1,
                    abi_long arg2, abi_long arg3, abi_long arg4,
                    abi_long arg5, abi_long arg6, abi_long arg7) {

    switch(action) {

      ...

      case QASAN_ACTION_MALLOC: {
          abi_long r = h2g(__interceptor_malloc(arg1));
          if (r) page_set_flags(r, r + arg1, PROT_READ | PROT_WRITE | PAGE_VALID);
          return r;
      }

      ...

    }
    
    return 0;

}
```

Fuzzing the Ubuntu 18.04 objdump binary with QASan vs. plain QEMU mode I experienced a 2x slowdown respect unsanitized QEMU mode that is reasonable and coherent with the ASan slowdown respect to native executables.

The graph represents the exec/sec (Y-axis) over 10 minutes of fuzzing with QEMU and QASan.

![BBs](https://andreafioraldi.github.io/assets/qasan_img3.png)

I triggered also a bug (a NULL ptr deref), probably a known bug because the objdump version is quite old (2.30).

``` sh
andrea@malweisse:~/Desktop/QASAN$ ./qasan --verbose /usr/bin/objdump -g -x crash1
==20993== QEMU-AddressSanitizer (v0.1)
==20993== Copyright (C) 2019 Andrea Fioraldi <andreafioraldi@gmail.com>
==20993== 
==20993== 0x7f3452e67ece: memcpy(0x7f3453a94c10, 0, 4096)
==20993==          = 0x7f3453a94c10
==20993== 0x7f3452e67f03: strlen(0x7f3453a94c10)
==20993==          = 3596
...
...
...
OFFSET   TYPE              VALUE 
00000000 IGNORE            *ABS*
00000000 IGNORE            *ABS*
00000000 IGNORE            *ABS*
==20993== 
==20993== Caught SIGSEGV: pc=0x7ff1224a18c0 addr=0x7900000
==20993== 
```

## Updates

#### January 11, 2020

In addition to the fake syscall path to call QASan actions in QEMU, now QASan implements also a fast path for x86 and x86_64 binaries, the “backdoor”.

Basically, to avoid the use of two dispatchers a new x86 instruction is inserted in the lifter. This backdoor instruction call directly the QASan dispatcher.

The code to call the backdoor for x86_64 is:

``` asm
# void* qasan_backdoor(int, void*, void*, void*)
qasan_backdoor:
  mov rax, rdi # action
  mov rdi, rsi # arg1
  mov rsi, rdx # arg2
  mov rdx, rcx # arg3
  .byte 0x0f
  .byte 0x3a
  .byte 0xf2
  ret
```

The number of parameters are now 3 and not 7 anymore, there aren’t actions that use more than 3 arguments at the moment.

The next features in the roadmap are Stack-Use-After-Return detection and full system QASan.

## References

[1] “Circumventing Fuzzing Roadblocks with Compiler Transformations” https://lafintel.wordpress.com/2016/08/15/circumventing-fuzzing-roadblocks-with-compiler-transformations/

[2] C. Aschermann, S. Schumilo, T. Blazytko, R. Gawlik, and T. Holz, “REDQUEEN: fuzzing with input-to-state correspondence” https://www.ndss-symposium.org/ndss-paper/redqueen-fuzzing-with-input-to-state-correspondence/

[3] “Compare coverage for AFL++ QEMU”, https://andreafioraldi.github.io/articles/2019/07/20/aflpp-qemu-compcov.html
