# Basic Fuzzing of Native Programs

### Introduction to LibAFL

LibAFL is a modern, high-performance fuzzing framework written in Rust. Instead of being a single “one size fits all” tool like AFL++ or libFuzzer, it’s built as a set of reusable components (Rust crates) that you can mix and match.Because of that modular design, security researchers can assemble fuzzers that fit a specific target and workflow whether that means snapshot-based fuzzing, custom coverage or crash feedback, or even combining fuzzing with symbolic execution without needing to fork and heavily modify a huge C codebase.

[https://github.com/AFLplusplus/LibAFL](https://github.com/AFLplusplus/LibAFL)

Please follow below url for installing Dependencies for Libafl  
[https://github.com/AFLplusplus/LibAFL?tab=readme-ov-file#building-and-installing](https://github.com/AFLplusplus/LibAFL?tab=readme-ov-file#building-and-installing)

Here is a high-level overview of how the architecture interacts:![](https://lwfiles.mycourse.app/63942c32c9a203516ce07c09-public/3d9439570f44eeacabf92886de992725.png)

### What are the advantages of using LibAFL?

- **Extreme Customizability**:You build your fuzzer out of blocks (fuzzer, Schedulers, Observers, Feedbacks). If you need a custom mutation strategy, you simply write a Rust function and plug it in. [https://docs.rs/libafl/0.15.3/libafl/#modules](https://docs.rs/libafl/0.15.3/libafl/#modules)
- **Speed**:  Written in Rust with minimal overhead, allowing for execution speeds that often beat traditional C fuzzers.
- **Rust Safety:** Fuzzer development is prone to bugs. Rust's memory safety guarantees eliminate a huge class of common errors when building custom fuzzing harnesses.
- **Multi-Platform / Multi-Architecture**: Out-of-the-box support for Windows, Linux, Android, and macOS, alongside powerful dynamic binary instrumentation (DBI) backends like Frida and QEMU

#### **What is LibAFL QEMU Mode?**

LibAFL QEMU mode integrates the legendary QEMU emulation engine natively within LibAFL. Specifically, using QEMU User-Mode emulation, it allows you to run binaries compiled for a different architecture (e.g., AArch64 Android) directly on your host machine  
The big win is speed and feedback: instead of launching a fresh QEMU process for every single test case (which is painfully slow), LibAFL keeps the emulator running and drives executions from within the fuzzing loop. Under the hood, QEMU’s dynamic translation engine (TCG) tracks which blocks/edges run, and LibAFL hooks that coverage directly into its observer maps so your fuzzer can make smart, coverage-guided decisions.

#### **Overview**

You’ll usually see three chunks in a LibAFL QEMU setup:

- Target library (libfuzzkit.so): the thing you want to fuzz
- Harness(AArch64 ELF): calls into the library and exports `LLVMFuzzerTestOneInput`
- Host fuzzer (Rust, native on Linux): drives QEMU user‑mode + coverage feedback

#### **The Target Library**

For this blogpost , we will be fuzzing a custom library called **libfuzzkit.so**. Written in C++, this library parses structured Run-Length Encoded (RLE) payloads using the exposed function:

``` c
int process_blob(const uint8_t *data, size_t size);
```

A common issue in C++ data parsers are **Heap Buffer Overflows**. To demonstrate a successful fuzzer, our library contains an intentional classic vulnerability: when a specific sequence occurs, it allocates a fixed 4-byte buffer but copies up to 127 bytes into it without bounds checking. Because this is an Android target, we compile this library to a native AArch64 shared object (`.so`) using the Android NDK.  
[↓ Download **libfuzzkit.so**target library · AArch64 shared object](https://www.mobilehackinglab.com/assets/blog/libafl/libfuzzkit.so) ![](https://lwfiles.mycourse.app/63942c32c9a203516ce07c09-public/e228292a77a1ffa4f23f6d20f1195fc6.png)

#### **Creating the Harness**

A "harness" is a small wrapper program that takes input from the fuzzer and feeds it to our target library function.  
We will write a C harness (`harness.c`) that exposes the standard `LLVMFuzzerTestOneInput` function. LibAFL will dynamically locate this symbol and hook it.

``` c
#include <stddef.h>
#include <stdint.h>
#include <signal.h>  

extern int process_blob(const uint8_t *data, size_t size);


__attribute__((visibility("default"), used, noinline))
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
process_blob(data, size);
return 0;
}


// Dummy main so the binary links into an executable

int main(void) {
const uint8_t dummy[] = {0};
LLVMFuzzerTestOneInput(dummy, sizeof(dummy));
return 0;
}
```

The fuzzer doesn't actually use `main` to loop. Instead, LibAFL will use QEMU to execute up to `LLVMFuzzerTestOneInput`, place a hook there, and repeatedly inject mutated inputs directly into guest memory!

  Build the harness

``` bash
aarch64-linux-android31-clang -DLIBAFL_QEMU_HARNESS \
    $ASAN_FLAGS -rdynamic -L. -lfuzzkit \
    harness.c -o harness_aarch64
```

### Implementing the Fuzzer, Step-by-Step

Here is structure of code   
host_fuzzer/src/main.rs    → small Linux-only entrypointhost_fuzzer/src/fuzzer_impl.rs → the real fuzzer logic  
host_fuzzer/cargo.toml → crates and dependencies

#### **The fuzzer entrypoint (main.rs):**

main.rs is intentionally minimal:

``` rust
#[cfg(target_os = "linux")]
mod fuzzer_impl;

#[cfg(target_os = "linux")]
fn main() {
    env_logger::init();
    if let Err(e) = fuzzer_impl::run() {
        eprintln!("[!] Fatal: {e}");
        std::process::exit(1);
    }
}

#[cfg(not(target_os = "linux"))]
fn main() {
    eprintln!("libafl_qemu only works on Linux");
    std::process::exit(1);
}
```

This does two things:

- ensures we only run this on Linux (QEMU backend expectation)
- moves everything “interesting” into `fuzzer_impl.rs`

#### **The real fuzzer: walking through `fuzzer_impl.rs`**

This section follows the code structure in `fuzzer_impl.rs`. If you’re new to LibAFL, don’t worry about the names focus on the roles:

- Observer = “what we measure”
- Feedback = “how we decide an input is interesting”
- Objective = “what we save as a special finding (crash/hang)”
- Scheduler = “which input do we mutate next”
- Stage = “how we mutate / execute”
- Executor = “how we run the target”
- Fuzzer = "Main Fuzzing Engine"

- Corpus: trait for “a place to store testcases”.
- InMemoryOnDiskCorpus: keeps metadata in RAM but stores actual inputs on disk (fast + persistent).
- OnDiskCorpus: pure on-disk storage (commonly used for crashes/).

**Events + monitor output**

- SimpleEventManager: handles communication between fuzzer components; for single-process fuzzing it’s the simplest option.
- SimpleMonitor: prints stats (execs/sec, corpus size, crashes).

This line looks scary but conceptually it’s simple: “make an observer that watches the global edges map”. You can think of the edges map as “a giant bitmap of where we’ve been”. This is the QEMU side: it tells libafl_qemu, “when you translate/execute blocks, update `_this_` observer’s map".Then we build the emulator: Conceptually: Now every fuzz iteration can be: This is basically your “checkpoint”.  Before every run you restore PC/SP/LR (return address), then set function arguments. If your fuzzing loop “doesn’t do anything”, this is the first place I look: Once your loop is stable, you can layer structured mutations, dictionary mutations, cmp-log, etc.

![](https://lwfiles.mycourse.app/63942c32c9a203516ce07c09-public/b279449d59849fd543e9bac1d641054f.png)

## Conclusion

In this blog post, we built a simple and practical workflow for fuzzing AArch64 Android binaries using LibAFL in QEMU user-mode. We started by understanding how LibAFL works with its modular design and how QEMU helps us run binaries from a different architecture while still getting useful coverage feedback. Then we brought everything together—writing a basic harness, targeting a custom native library, and connecting the core LibAFL components that make the fuzzing loop run.  
After getting the fuzzer running, we focused on what really matters: analyzing the results. By going through the objectives and replaying crashes using the harness, we were able to verify and better understand the issues we found. This gives us a complete, end-to-end setup—from taking an Android .so file to actually finding and confirming crashes—without needing to run a full Android system.  
In the next blog post, we’ll go one step further by fuzzing a real-world Android library using LibAFL in Frida mode, where we can work directly with live processes and explore deeper, more realistic execution paths.
