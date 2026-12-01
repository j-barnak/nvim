# Adventures in JIT compilation: Part 2 - an x64 JIT

March 22, 2017 at 06:32 Tags [Compilation](https://eli.thegreenplace.net/tag/compilation) , [Code generation](https://eli.thegreenplace.net/tag/code-generation) , [Assembly](https://eli.thegreenplace.net/tag/assembly)

In the [first part of the series](https://eli.thegreenplace.net/2017/adventures-in-jit-compilation-part-1-an-interpreter/) I've briefly introduced the BF source language and went on to present four interpreters with increasing degree of optimization. That post should serve as a good backgroud before diving into actual JIT-ing.

## Compilers, assemblers and instruction encoding

Traditionally, compilation was divided into several stages. The actual source language compiler would translate some higher-level language to target-specific assembly; then, an assembler would translate assembly to actual machine code [[1]](#footnote-1). There's a number of important benefits assembly language provides over raw machine code. Salient examples include:

- Instruction encoding: it's certainly nicer to write `inc %r13` to increment the contents of register `r13` than to write `0x49, 0xFF, 0xC5`. Instruction encoding for the popular architectures is [notoriously complicated](http://ref.x86asm.net/).
- Naming labels and procedures for jumps/calls: it's easier to write `jl loop` than to figure out the encoding for the instruction, along with the relative position of the `loop` label and encoding the delta to it (not to mention this delta changes every time we add instructions in between and needs to be recomputed). Similarly for functions, `call foo` instead of doing it by address.

One of my guiding principles through the field of programming is that before diving into the possible solutions for a problem (for example, some library for doing X) it's worth working through the problem manually first (doing X by hand, without libraries). Grinding your teeth over issues for a while is the best way to appreciate what the shrinkwrapped solution/library does for you.

In this spirit, our first JIT is going to be completely hand-written.

## How does it perform?

It's time to measure the performance of our JIT against the interpreters from part 1. `optinterp3` was about 10x faster than the naive interpreter - how will this JIT measure up? Note that it has no optimizations (except not having to recompute the jump destination for every loop iteration as the naive interpreter did). Can you guess? The results may surprise you...

The simple JIT runs `mandelbrot` in 2.89 seconds, and `factor` in 0.94 seconds - much faster still than `opt3interp`; here's the comparison plot (omitting the slower interpreters since they skew the scale):

![BF opt3 vs simplejit](https://eli.thegreenplace.net/images/2017/bf-runtime-vs-simplejit.png)

Why is this so? `opt3interp` is heavily optimized - it folds entire loops into a single operation; `simplejit` does none of this - we've just seen the embarrassing sequence of `addb`s it emits for a long sequence of `+`s.

The reason is that the *baseline* performance of the JIT is vastly better. I've mentioned this briefly in part 1 - imagine what's needed to interpret a single instruction in the fastest interpreter.

1.  Advance `pc` and compare it to program size.
2.  Grab the instruction at `pc`.
3.  Switch on the value of the instruction to the right `case`.
4.  Execute the `case`.

This requires a whole sequence of machine instructions, with at least two branches (one for the loop, one for the `switch`). On the other hand, the JIT just emits a *single instruction* - no branches. I would say that - depending on what the compiler did while compiling the interpreter - the JIT is between 4 and 8 times faster at running any given BF operation. It has to run many more BF operations because it doesn't optimize, but this difference is insufficient to close the huge baseline gap. Later in this post we're going to see an optimized JIT which performs even better.

But first, let's talk about this painful instruction encoding business.

## simpleasmjit - JIT with sane instruction encoding

Enter [simpleasmjit.cpp](https://github.com/eliben/code-for-blog/blob/main/2017/bfjit/simpleasmjit.cpp) - the same simple JIT (no optimizations) as `simplejit`, but using `asmjit` for the instruction encoding, labels and so on. Just for fun, we'll mix things up a bit. First, we'll change the JITed function signature from `void ``(*)(void)` to `void ``(*)(uint64_t)`; the address of the BF memory buffer will be passed as argument into the JITed function rather than hard-coded into it.

Second, we'll use actual C functions to emit / input characters, rather than system calls. Moreover, since `putchar` and `getchar` may be macros on some systems, taking their address can be unsafe. So we'll wrap them in actual C++ functions, whose address it *is* safe to take in emitted code:

```
void myputchar(uint8_t c) {
  putchar(c);
}

uint8_t mygetchar() {
  return getchar();
}
```

`simpleasmjit` starts by initializing an `asmjit` runtime, code holder and assembler [[3]](#footnote-3):

```
asmjit::JitRuntime jit_runtime;
asmjit::CodeHolder code;
code.init(jit_runtime.getCodeInfo());
asmjit::X86Assembler assm(&code);
```

Next, we'll give a mnemonic name to our data pointer, and emit a copy of the address of the memory buffer into it (it's in `rdi` initially, as the first function argument in the x64 ABI):

```
// We pass the data pointer as an argument to the JITed function, so it's
// expected to be in rdi. Move it to r13.
asmjit::X86Gp dataptr = asmjit::x86::r13;
assm.mov(dataptr, asmjit::x86::rdi);
```

Then we get to the usual BF processing loop that emits code for every BF op:

```
for (size_t pc = 0; pc < p.instructions.size(); ++pc) {
  char instruction = p.instructions[pc];
  switch (instruction) {
  case '>':
    // inc %r13
    assm.inc(dataptr);
    break;
  case '<':
    // dec %r13
    assm.dec(dataptr);
    break;
  case '+':
    // addb $1, 0(%r13)
    assm.add(asmjit::x86::byte_ptr(dataptr), 1);
    break;
  case '-':
    // subb $1, 0(%r13)
    assm.sub(asmjit::x86::byte_ptr(dataptr), 1);
    break;
```

Notice the difference! No more obscure hex codes - `assm.inc(dataptr)` is so much nicer than `0x49, 0xFF, 0xC5`, isn't it?

For input and output we emit calls to our wrapper functions:

```
case '.':
  // call myputchar [dataptr]
  assm.movzx(asmjit::x86::rdi, asmjit::x86::byte_ptr(dataptr));
  assm.call(asmjit::imm_ptr(myputchar));
  break;
case ',':
  // [dataptr] = call mygetchar
  // Store only the low byte to memory to avoid overwriting unrelated data.
  assm.call(asmjit::imm_ptr(mygetchar));
  assm.mov(asmjit::x86::byte_ptr(dataptr), asmjit::x86::al);
  break;
```

The magic is in the `imm_ptr` modifier, which places the address of the function in the emitted code.

Finally, the code handling `[` and `]` is also much simpler due to asmjit's *labels*, which can be used before they're actually emitted:

```
case '[': {
  assm.cmp(asmjit::x86::byte_ptr(dataptr), 0);
  asmjit::Label open_label = assm.newLabel();
  asmjit::Label close_label = assm.newLabel();

  // Jump past the closing ']' if [dataptr] = 0; close_label wasn't bound
  // yet (it will be bound when we handle the matching ']'), but asmjit lets
  // us emit the jump now and will handle the back-patching later.
  assm.jz(close_label);

  // open_label is bound past the jump; all in all, we're emitting:
  //
  //    cmpb 0(%r13), 0
  //    jz close_label
  // open_label:
  //    ...
  assm.bind(open_label);

  // Save both labels on the stack.
  open_bracket_stack.push(BracketLabels(open_label, close_label));
  break;
}
case ']': {
  if (open_bracket_stack.empty()) {
    DIE << "unmatched closing ']' at pc=" << pc;
  }
  BracketLabels labels = open_bracket_stack.top();
  open_bracket_stack.pop();

  //    cmpb 0(%r13), 0
  //    jnz open_label
  // close_label:
  //    ...
  assm.cmp(asmjit::x86::byte_ptr(dataptr), 0);
  assm.jnz(labels.open_label);
  assm.bind(labels.close_label);
  break;
}
```

We just have to remember which label we used for the jump and emit the exact same `Label` object - `asmjit` handles the backpatching on its own! Moreover, all the jump offset computations are performed automatically.

Finally, after emitting the code we can call it:

```
using JittedFunc = void (*)(uint64_t);

JittedFunc func;
asmjit::Error err = jit_runtime.add(&func, &code);
// [...]
// Call it, passing the address of memory as a parameter.
func((uint64_t)memory.data());
```

That's it. This JIT emits virtually the same exact code as `simplejit`, and thus we don't expect it to perform any differently. The main point of this exercise is to show how much simpler and more pleasant emitting code is with a library like `asmjit`. It hides all the icky encoding and offset computations, letting us focus on what's actually unique for our program - the sequence of instructions emitted.

## JITs are fun!

I find writing JITs lots of fun. It's really nice to be able to hand-craft every instruction emitted by the compiler. While this is quite painful to do without any encoding help, libraries like `asmjit` make the process much more pleasant.

We've done quite a bit in this part of the series. `optasmjit` is a genuine optimizing JIT for BF! It:

- Parses BF source
- Translates it to a sequence of higher-level ops
- Optimizes these ops
- Compiles the ops to tight x64 assembly in memory and runs them

Let's connect these steps to some real compiler jargon. `BfOpKind` ops can be seen as the [compiler IR](https://en.wikipedia.org/wiki/Intermediate_representation). Translation of human-readable source code to IR is often the first step in compilation (though it in itself is sometimes divided into multiple steps for realistic languages). The translation/compilation of ops to assembly is often called "lowering"; in some compilers this involves multiple steps and intermediate IRs.

I left a lot of code out of the blog post - otherwise it would be huge! I encourage you to go back through the full source files discussed here and understand what's going on - every JIT is a single standalone C++ file.

------------------------------------------------------------------------

Links to all posts in this series:

- [Part 1 - an interpreter](https://eli.thegreenplace.net/2017/adventures-in-jit-compilation-part-1-an-interpreter/)
- [Part 2 - an x64 JIT](https://eli.thegreenplace.net/2017/adventures-in-jit-compilation-part-2-an-x64-jit/)
- [Part 3 - LLVM](https://eli.thegreenplace.net/2017/adventures-in-jit-compilation-part-3-llvm/)
- [Part 4 - Python](https://eli.thegreenplace.net/2017/adventures-in-jit-compilation-part-4-in-python/)

------------------------------------------------------------------------

[[1](#footnote-reference-1)] I said *traditionally* because many modern compilers no longer work this way. For example, LLVM compiles IR to another, much lower-level IR that represents machine-code level instructions; assembly can be emitted from this IR, but also machine code directly - so the assembler is integrated into the compiler.

[[2](#footnote-reference-2)] Some compilers would do two passes; this is similar to our first interpreter optimization in part 1: the first pass collects information (such as location of all matching `]`s), so the second pass already knows what offsets to emit.

[[3](#footnote-reference-3)] Please refer to asmjit's documentation for the full scoop. I'll also mention that asmjit has a "compiler" layer which does more sophisticated things like register allocation; in this post I'm only using the base assembly layer.

[[4](#footnote-reference-4)] Wondering whether we could have just used `add 1` instead of `inc` in the first place? Certainly! In fact, while there probably used to be a good reason for a separate `inc` instruction, in these days of complex multi-port pipelined x64 CPUs, it's not clear which one is faster. I just wanted to show both for diversity.
