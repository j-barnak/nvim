# How to write a JIT compiler

First up, you probably don't want to. JIT, or more accurately "dynamic code generation," is typically not the most effective way to optimize a project, and common techniques end up trading away a lot of portability and require fairly detailed knowledge about processor-level optimization.

That said, though, writing JIT compiler is a lot of fun and a great way to learn stuff. The first thing to do is to write an interpreter.

**NOTE:** If you don't have solid grasp of UNIX system-level programming, you might want to read about [how to write a shell](https://github.com/spencertipping/shell-tutorial), which covers a lot of the fundamentals.

## MandelASM

GPUs are fine for machine learning, but serious fractal enthusiasts design their own processors to generate Mandelbrot sets. And the first step in processor design, of course, is to write an emulator for it. Our emulator will interpret the machine code we want to run and emit an image to stdout.

To keep it simple, our processor has four complex-valued registers called `a`, `b`, `c`, and `d`, and it supports three in-place operations:

- `=ab`: assign register `a` to register `b`
- `+ab`: add register `a` to register `b`
- `*ab`: multiply register `b` by register `a`

For each pixel, the interpreter will zero all of the registers and then set `a` to the current pixel's coordinates. It then iterates the machine code for up to 256 iterations waiting for register `b` to "overflow" (i.e. for its complex absolute value to exceed 2). That means that the code for a standard Mandelbrot set is `*bb+ab`.

### Simple interpreter

Now we can see the results by using `display` from ImageMagick (`apt-get install imagemagick`), or by saving to a file:

``` shell
$ gcc simple.c -o simple
$ ./simple *bb+ab | display -           # imagemagick version
$ ./simple *bb+ab > output.pgm          # save a grayscale PPM image
$ time ./simple *bb+ab > /dev/null      # quick benchmark
real	0m2.369s
user	0m2.364s
sys	0m0.000s
$
```

![image](https://camo.githubusercontent.com/60e3af022de24e4e159ff8a055a78bf37530bc4a7f449601c4ed71d299fc2b3b/687474703a2f2f7370656e63657274697070696e672e636f6d2f6d616e64656c62726f742d6f75747075742e706e67)

The easiest way to start with something like this is probably to emit the assembly for `simple.c` to see how it works:

``` shell
$ gcc -S simple.c
```

Edited/annotated highlights from the assembly `simple.s`, which is much more complicated than what we'll end up generating:

``` asm
interpret:
        // The stack contains local variables referenced to the "base pointer"
        // stored in hardware register %rbp. Here's the layout:
        //
        //   double i  = -8(%rbp)
        //   double r  = -16(%rbp)
        //   src       = -24(%rbp)
        //   dst       = -32(%rbp)
        //   registers = -40(%rbp)      <- comes in as an argument in %rdi
        //   code      = -48(%rbp)      <- comes in as an argument in %rsi

        pushq   %rbp
        movq    %rsp, %rbp              // standard x86-64 function header
        subq    $48, %rsp               // allocate space for six local vars
        movq    %rdi, -40(%rbp)         // registers arg -> local var
        movq    %rsi, -48(%rbp)         // code arg -> local var
        jmp     for_loop_condition      // commence loopage
```

**NOTE:** GCC uses AT&T assembly syntax, whereas the Intel manuals use Intel assembly syntax. An important difference is that AT&T reverses the arguments: `mov %rax, %rbx` (AT&T syntax) assigns to `%rbx`, whereas `mov rax, rbx` (Intel syntax) assigns to `rax`. All of my code examples use AT&T, and none of this will matter once we're working with machine code.

##### Example: the Mandelbrot function `*bb+ab`
