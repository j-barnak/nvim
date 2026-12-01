# A Freestanding Rust Binary

Feb 10, 2018

The first step in creating our own operating system kernel is to create a Rust executable that does not link the standard library. This makes it possible to run Rust code on the [bare metal](https://en.wikipedia.org/wiki/Bare_machine) without an underlying operating system.

This blog is openly developed on [GitHub](https://github.com/phil-opp/blog_os). If you have any problems or questions, please open an issue there. You can also leave comments [at the bottom](https://os.phil-opp.com/freestanding-rust-binary/#comments). The complete source code for this post can be found in the [`post-01`](https://github.com/phil-opp/blog_os/tree/post-01) branch.

## Introduction

To write an operating system kernel, we need code that does not depend on any operating system features. This means that we can’t use threads, files, heap memory, the network, random numbers, standard output, or any other features requiring OS abstractions or specific hardware. Which makes sense, since we’re trying to write our own OS and our own drivers.

This means that we can’t use most of the [Rust standard library](https://doc.rust-lang.org/std/), but there are a lot of Rust features that we *can* use. For example, we can use [iterators](https://doc.rust-lang.org/book/ch13-02-iterators.html), [closures](https://doc.rust-lang.org/book/ch13-01-closures.html), [pattern matching](https://doc.rust-lang.org/book/ch06-00-enums.html), [option](https://doc.rust-lang.org/core/option/) and [result](https://doc.rust-lang.org/core/result/), [string formatting](https://doc.rust-lang.org/core/macro.write.html), and of course the [ownership system](https://doc.rust-lang.org/book/ch04-00-understanding-ownership.html). These features make it possible to write a kernel in a very expressive, high level way without worrying about [undefined behavior](https://www.nayuki.io/page/undefined-behavior-in-c-and-cplusplus-programs) or [memory safety](https://tonyarcieri.com/it-s-time-for-a-memory-safety-intervention).

In order to create an OS kernel in Rust, we need to create an executable that can be run without an underlying operating system. Such an executable is often called a “freestanding” or “bare-metal” executable.

This post describes the necessary steps to create a freestanding Rust binary and explains why the steps are needed. If you’re just interested in a minimal example, you can **[jump to the summary](https://os.phil-opp.com/freestanding-rust-binary/#summary)**.

## Disabling the Standard Library

By default, all Rust crates link the [standard library](https://doc.rust-lang.org/std/), which depends on the operating system for features such as threads, files, or networking. It also depends on the C standard library `libc`, which closely interacts with OS services. Since our plan is to write an operating system, we can’t use any OS-dependent libraries. So we have to disable the automatic inclusion of the standard library through the [`no_std` attribute](https://doc.rust-lang.org/1.30.0/book/first-edition/using-rust-without-the-standard-library.html).

We start by creating a new cargo application project. The easiest way to do this is through the command line:

```
cargo new blog_os --bin --edition 2024
```

I named the project `blog_os`, but of course you can choose your own name. The `--bin` flag specifies that we want to create an executable binary (in contrast to a library) and the `--edition 2024` flag specifies that we want to use the [2024 edition](https://doc.rust-lang.org/nightly/edition-guide/rust-2024/index.html) of Rust for our crate. When we run the command, cargo creates the following directory structure for us:

```
blog_os
├── Cargo.toml
└── src
    └── main.rs
```

The `Cargo.toml` contains the crate configuration, for example the crate name, the author, the [semantic version](https://semver.org/) number, and dependencies. The `src/main.rs` file contains the root module of our crate and our `main` function. You can compile your crate through `cargo build` and then run the compiled `blog_os` binary in the `target/debug` subfolder.

### The `no_std` Attribute

Right now our crate implicitly links the standard library. Let’s try to disable this by adding the [`no_std` attribute](https://doc.rust-lang.org/1.30.0/book/first-edition/using-rust-without-the-standard-library.html):

``` rust
// main.rs

#![no_std]

fn main() {
    println!("Hello, world!");
}
```

When we try to build it now (by running `cargo build`), the following error occurs:

```
error: cannot find macro `println!` in this scope
 --> src/main.rs:4:5
  |
4 |     println!("Hello, world!");
  |     ^^^^^^^
```

The reason for this error is that the [`println` macro](https://doc.rust-lang.org/std/macro.println.html) is part of the standard library, which we no longer include. So we can no longer print things. This makes sense, since `println` writes to [standard output](https://en.wikipedia.org/wiki/Standard_streams#Standard_output_.28stdout.29), which is a special file descriptor provided by the operating system.

So let’s remove the printing and try again with an empty main function:

``` rust
// main.rs

#![no_std]

fn main() {}
```

```
> cargo build
error: `#[panic_handler]` function required, but not found
error: unwinding panics are not supported without std
```

Now the compiler is missing a `#[panic_handler]` function and complains that *unwinding* is not possible without the standard library. We look at both errors in the following sections.

On older Rust toolchains, the second error instead reads `language item required, but not found: eh_personality`, which has the same cause as the `unwinding panics are not supported without std` error.

## Panic Implementation

The `panic_handler` attribute defines the function that the compiler should invoke when a [panic](https://doc.rust-lang.org/stable/book/ch09-01-unrecoverable-errors-with-panic.html) occurs. The standard library provides its own panic handler function, but in a `no_std` environment we need to define it ourselves:

``` rust
// in main.rs

use core::panic::PanicInfo;

/// This function is called on panic.
#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    loop {}
}
```

The [`PanicInfo` parameter](https://doc.rust-lang.org/nightly/core/panic/struct.PanicInfo.html) contains the file and line where the panic happened and the optional panic message. The function should never return, so it is marked as a [diverging function](https://doc.rust-lang.org/1.30.0/book/first-edition/functions.html#diverging-functions) by returning the [“never” type](https://doc.rust-lang.org/nightly/std/primitive.never.html) `!`. There is not much we can do in this function for now, so we just loop indefinitely.

## Summary

A minimal freestanding Rust binary looks like this:

`src/main.rs`:

``` rust
#![no_std] // don't link the Rust standard library
#![no_main] // disable all Rust-level entry points

use core::panic::PanicInfo;

#[unsafe(no_mangle)] // don't mangle the name of this function
pub extern "C" fn _start() -> ! {
    // this function is the entry point, since the linker looks for a function
    // named `_start` by default
    loop {}
}

/// This function is called on panic.
#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    loop {}
}
```

`Cargo.toml`:

``` toml
[package]
name = "crate_name"
version = "0.1.0"
authors = ["Author Name <author@example.com>"]

# the profile used for `cargo build`
[profile.dev]
panic = "abort" # disable stack unwinding on panic

# the profile used for `cargo build --release`
[profile.release]
panic = "abort" # disable stack unwinding on panic
```

To build this binary, we need to compile for a bare metal target such as `thumbv7em-none-eabihf`:

```
cargo build --target thumbv7em-none-eabihf
```

Alternatively, we can compile it for the host system by passing additional linker arguments:

``` bash
# Linux
cargo rustc -- -C link-arg=-nostartfiles
# Windows
cargo rustc -- -C link-args="/ENTRY:_start /SUBSYSTEM:console"
# macOS
cargo rustc -- -C link-args="-e __start -static -nostartfiles"
```

Note that this is just a minimal example of a freestanding Rust binary. This binary expects various things, for example, that a stack is initialized when the `_start` function is called. **So for any real use of such a binary, more steps are required**.

## What’s next?

The [next post](https://os.phil-opp.com/minimal-rust-kernel/) explains the steps needed for turning our freestanding binary into a minimal operating system kernel. This includes creating a custom target, combining our executable with a bootloader, and learning how to print something to the screen.
