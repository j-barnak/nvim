## A Basic Just-In-Time Compiler

March 19, 2015

*This article was discussed [on Hacker News](https://news.ycombinator.com/item?id=17747759) and [on reddit](https://web.archive.org/web/20240207195739/https://old.reddit.com/r/programming/comments/akxq8q/a_basic_justintime_compiler/).*

[Monday’s /r/dailyprogrammer challenge](https://web.archive.org/web/20230604104402/https://old.reddit.com/r/dailyprogrammer/comments/2z68di/20150316_challenge_206_easy_recurrence_relations/) was to write a program to read a recurrence relation definition and, through interpretation, iterate it to some number of terms. It’s given an initial term (`u(0)`) and a sequence of operations, `f`, to apply to the previous term (`u(n + 1) = f(u(n))`) to compute the next term. Since it’s an easy challenge, the operations are limited to addition, subtraction, multiplication, and division, with one operand each.

For example, the relation `u(n + 1) = (u(n) + 2) * 3 - 5` would be input as `+2 *3 -5`. If `u(0) = 0` then,

- `u(1) = 1`
- `u(2) = 4`
- `u(3) = 13`
- `u(4) = 40`
- `u(5) = 121`
- …

Rather than write an interpreter to apply the sequence of operations, for [my submission](https://gist.github.com/skeeto/3a1aa3df31896c9956dc) ([mirror](https://nullprogram.com/download/jit.c)) I took the opportunity to write a simple x86-64 Just-In-Time (JIT) compiler. So rather than stepping through the operations one by one, my program converts the operations into native machine code and lets the hardware do the work directly. In this article I’ll go through how it works and how I did it.

**Update**: The [follow-up challenge](https://web.archive.org/web/20230605050128/https://old.reddit.com/r/dailyprogrammer/comments/2zna5q/20140320_challenge_206_hard_recurrence_relations/) uses Reverse Polish notation to allow for more complicated expressions. I wrote another JIT compiler for [my submission](https://gist.github.com/anonymous/f7e4a5086a2b0acc83aa) ([mirror](https://nullprogram.com/download/rpn-jit.c)).

### Allocating Executable Memory

#### An Instruction Buffer

Memory returned by `malloc()` and friends will be writable and readable, but non-executable. If the JIT compiler allocates memory through `malloc()`, fills it with machine instructions, and jumps to it without doing any additional work, there will be a segmentation fault. So some different memory allocation calls will be made instead, with the details hidden behind an `asmbuf` struct.

```
#define PAGE_SIZE 4096

struct asmbuf {
    uint8_t code[PAGE_SIZE - sizeof(uint64_t)];
    uint64_t count;
};
```

[The System V AMD64 ABI calling convention](http://en.wikipedia.org/wiki/X86_calling_conventions#x86-64_calling_conventions) says that the first integer/pointer function argument is passed in the `rdi` register. When our JIT compiled program gets control, that’s where its input will be waiting. According to the ABI, the C program will be expecting the result to be in `rax` when control is returned. If our recurrence relation is merely the identity function (it has no operations), the only thing it will do is copy `rdi` to `rax`.

```
mov   rax, rdi
```

If you want to do this the Right Way, you go download the x86-64 documentation, look up the instructions we’re using, and manually work out the bytes we need and how the operands fit into it. You know, like they used to do [out of necessity](https://nullprogram.com/blog/2016/11/17/) back in the 60’s.

Fortunately there’s a much easier way. We’ll have an actual assembler do it and just copy what it does. Put both of the instructions above in a file `peek.s` and hand it to `nasm`. It will produce a raw binary with the machine code, which we’ll disassemble with `nidsasm` (the NASM disassembler).

```
$ nasm peek.s
$ ndisasm -b64 peek
00000000  4889F8            mov rax,rdi
00000003  C3                ret
```

That’s straightforward. The first instruction is 3 bytes and the return is 1 byte.

```
asmbuf_ins(buf, 3, 0x4889f8);  // mov   rax, rdi
// ... generate code ...
asmbuf_ins(buf, 1, 0xc3);      // ret
```

That’s pretty cool if you ask me! Now this was an extremely simplified situation. There’s no branching, no intermediate values, no function calls, and I didn’t even touch the stack (push, pop). The recurrence relation definition in this challenge is practically an assembly language itself, so after the initial setup it’s a 1:1 translation.

I’d like to build a JIT compiler more advanced than this in the future. I just need to find a suitable problem that’s more complicated than this one, warrants having a JIT compiler, but is still simple enough that I could, on some level, justify not using LLVM.
