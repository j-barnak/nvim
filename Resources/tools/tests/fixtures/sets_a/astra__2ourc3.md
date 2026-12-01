![](https://2ourc3.com/posts/astra/header.png)

Fuzzing is one of the rare automated vulnerability techniques that proved its efficiency for the past decades. This article aims to explain how to design and write a modern unix-compatible fuzzer, comparable to [AFL++](https://github.com/AFLplusplus/AFLplusplus), [libFuzzer](https://llvm.org/docs/LibFuzzer.html) or [LibAFL](https://github.com/AFLplusplus/LibAFL), from scratch. It’s assumed the reader knows Rust and has a basic understanding of what a fuzzer is.

Today I’m releasing [Astra](https://github.com/20urc3/Astra), a Rust fuzzer made from scratch. This work wouldn’t have been possible without the excellent work of peers that published papers about novel approaches, developed, maintained and documented great open-source fuzzers. Open-source projects are often taken for granted, but in reality they exist because a small community is dedicating their time and efforts for everyone. Feel free to contribute in your way, resolve a `good first issue` on [AFL++](https://github.com/AFLplusplus/AFLplusplus) or [LibAFL](https://github.com/AFLplusplus/LibAFL), donate a coffee to the AFLplusplus organization, write documentation or simply use and share their work.

A special thanks to the community of Awesome Fuzzing discord, and particularly to @eqv @tokka @vanhauser-thc @domenukk @addisson for answering my innumerable (sometimes silly) questions.

## Understanding fuzzer design: AFL.

Most modern fuzzers share common features: they execute a program under test, feed them mutated inputs and observe the result of their execution. The ideal beginning point to understand fuzzer design is to start by reading the [afl technical whitepaper](http://lcamtuf.coredump.cx/afl/technical_details.txt) and the [historical notes](https://github.com/google/AFL/blob/master/docs/historical_notes.txt). In these documents, the author describes their desire to make a fuzzer that will be: **fast**, **simple** to use, **reliable**, and **chainable**.

1.  If the testcase produces a crash it will keep any tweak that still produces the crash.
2.  If not, then it will run the instrumented program under test and keep only the tweaks that produce exactly the same execution path.

The fuzzing strategies, ergo which mutations are interesting or not, are detailed in the blogpost: [binary fuzzing strategies: what works, what doesn’t](https://lcamtuf.blogspot.com/2014/08/binary-fuzzing-strategies-what-works.html). The feedback (code-coverage) provided by the instrumentation makes it easy to understand the value of various fuzzing strategies. AFL starts by a series of deterministic mutation strategies:

1.  **Walking bit flips:** the first and most rudimentary strategy, it involves performing sequential, ordered bit flips. The stepover is always one bit, the number of bits flipped in a row varies from one to four. Across a large and diverse corpus of input files, the observed yields are:

    1.  Flipping a single bit: ~70 new paths per one million generated inputs
    2.  Flipping two bits in a row: ~20 additional paths per million generated inputs
    3.  Flipping four bits in a row: ~10 additional paths per million inputs.

2.  **Walking byte flips:** a natural extension of the walking bit flip approach, this method relies on `8-`, `16-`, or `32-bit` wide bitflips with a constant stepover of one byte.

    1.  This strategy discovers around ~30 additional paths per million inputs, on top of what could have been triggered with shorter bit flips.

3.  **Simple arithmetics:** to trigger more complex conditions in a deterministic fashion, the third stage attempts to subtly increment or decrement existing integer values in the input file, this is done with a stepover of one byte.

4.  **Known integers**: the last deterministic approach employed by afl relies on a hardcoded set of integers chosen for their demonstrably elevated likelihood of triggering edge conditions in typical code (e.g., `-1`, `256`, `1024`, `MAX_INT-1`, `MAX_INT`). The fuzzer uses a stepover of one byte to sequentially overwrite existing data in the input file with one of the approximately two dozen “interesting” values, using both endians (the writes are `8`, `16`, and `32-bit` wide).

5.  **Stacked tweaks:** with deterministic strategies exhausted for a particular input file, the fuzzer continues with a never-ending loop of randomized operations that consist of a stacked sequence of:

    1.  Single-bit flips
    2.  Attempts to set “interesting” bytes, words, or dwords (both endians)
    3.  Addition or subtraction of small integers to bytes, words, or dwords (both endians)
    4.  Completely random single-byte sets
    5.  Block deletion
    6.  Block duplication via overwrite or insertion
    7.  Block memset

From the feedback obtained by the instrumentation it’s easy to identify syntax tokens, the detailed approach is detailed in the blogpost: [afl-fuzz: making up grammar with a dictionary in hand](https://lcamtuf.blogspot.com/2015/01/afl-fuzz-making-up-grammar-with.html). In essence mutation strategies are efficient for binary format but perform poorly when it comes to highly structured input such as text, messages or language. The algorithm can identify a syntax token by piggybacking on top of the deterministic, sequential bit flips that are already being performed across the entire file.

## Designing a fuzzer architecture: Astra.

The main goal of Astra is to provide a **simple** to use and **reliable** fuzzer. For these reasons, and because it is objectively the best language in the world, this fuzzer will be written in Rust. It should be able to run on any UNIX distribution that supports Rust, provide a clear interface to the user and produce interesting results. The design is greatly inspired from AFL but for different reasons some choices differ from the old AFL version.

From the analysis of AFL architecture we can retain a few core concepts: corpus minimization, instrumentation - code-coverage, determinism, parallelization, mutation engine and fuzzing strategies, target observation and reporting. This constitutes a solid foundational design for the fuzzer, Astra is to be composed of multiple modules, each one designed to achieve a specific task.

- **CLI:** Command-line interface allowing the user to set some parameters to the fuzzer.
- **Collector**: Collects corpus and transforms it into a memory-efficient collection.
- **Instrumentation engine**: Transform the program under test into an observable target that returns coverage per execution.
- **Monitor**: Monitor the state of the program under test after each run.
- **Observer**: Observe the coverage achieved by each input fed to the program under test.
- **Mutator**: Mutate inputs to achieve better coverage.
- **Reporter**: Report the statistics gathered by the observer and the monitor.
- **Runner**: Run the program under test and feed them a mutated input.

To understand a bit better how to design Astra, it is important to describe the workflow the fuzzer should follow to effectively stress a program under test. The first step is to instrument our program under test in order to observe code-coverage feedback during its fuzz execution, this is achieved by AFL with a custom compiler that injects custom assembly in the program under test, Astra will skip this step and let the user directly instrument their target with `sancov`.

The second step is to gather the corpus, the initial valid files we provide the fuzzer with, and transform them into mutable format, so that our third step, the mutation engine, can perform mutation on the testcases. The mutation engine will, based on deterministics or random approach, fuzz interesting (or not) testcases, the runner will then take a testcase candidate and run it against the target. After that the observer and the monitor will work in parallel to return precious information to the fuzzer: whether or not this testcases produced a crash OR interesting results.

The graphical interface, in our case the TUI, will display these results to the user. This loops until the user decides to end the fuzzing campaign and voila! In summary, we can view the fuzzing process like this:

```
      Target instrumentation                       
                 |                                 
                 |                                 
                 v                                 
  Corpus collection and Transformation             
                 |                                 
                 |                                 
                 |                                 
                 v                                 
+-----------------------------------------------+  
|             Fuzzing LOOP                      |  
|                                               |  
| Mutation engine   |                           |  
|         ^         +--------->  Runner         |  
|         |                        |            |  
|         |                        |            |  
|         |                        |            |  
|         |                        v            |  
|         |                                     |  
|         +---------------------Observer        |  
|                                   |           |  
|                                   |           |  
|                                   |           |  
|              Reporter  <----------+           |  
|                                               |  
|                                               |  
+-----------------------------------------------+  
```

Astra needs to be compatible with Linux and Mac. The fuzzer logic is to be compiled into a static library, linked to the target program, that will feed inputs, monitor execution and perform reporting.

One hacky way to achieve this is to take the user target program as a `PathBuf` from the CLI, transform it into a string and use it as an argument to spawn a process with `Command::new`. After that we can add a simple `Command` spawn and give it the correct instructions. Cargo will compile the custom `sancov` implementation into a static library and link it to the user provided target.

The way AFL tracked code coverage was rather trivial but efficient, it starts by assigning a random ID to the edge, then performing an exclusive or on `last_basicblock` and `current_basicblock` to obtain a pseudo-random edge id, that is incremented by one. Basically the idea is that it allows to track edge coverage with minimum collision with a good performance.

``` c
cur_location = <COMPILE_TIME_RANDOM>;  
shared_mem[cur_location ^ prev_location]++;  
prev_location = cur_location >> 1;  
```

The custom `sancov` implementation that allows to track edge-coverage is statistically linked to the user target binary, how does it write to the edge-map the fuzzer uses to collect coverage? Here comes in place the concepts of `shared_memory` and `mmap`.

[Wikipedia](https://en.wikipedia.org/wiki/Shared_memory) defines shared memory as:

> a memory that may be simultaneously accessed by multiple programs with an intent to provide communication among them or avoid redundant copies.

and the [AFL’s documentation](https://afl-1.readthedocs.io/en/latest/about_afl.html) states that:

> The `shared_mem[]` array is a 64 kB SHM region passed to the instrumented binary by the caller. Every byte set in the output map can be thought of as a hit for a particular (branch_src, branch_dst) tuple in the instrumented code.

### Installer

In a real-world scenario the user will desire to use the fuzzer against existing software that probably uses compiling systems such as Makefile, Just, Ninja, and so on. For this purpose it’s very convenient to have the static library `libastra_sancov.a` on the user’s system.

The first step is to actually distribute Astra and its components properly to the host system, there are plenty of interesting but rather complex projects to do that in Rust such as `dist` (formerly `cargo-dist`), `cargo-bundle` and so on. For simplicity, we’ll use a good ol’ bash script that, when executed, will compile the project, save the static library `libastra_sancov.so` in the right folder and install the `astra` package on the system. You can check this script at this commit: `8ab0255d3b9f96dcfa9325ad9220253a207f6d24` in this file: `utils/install.sh`.

It is now possible to instrument any target with the following command: `CC=clang CFLAGS=” -fsanitize-coverage=trace-pc-guard -fsanitize=address” LD=clang LDFLAGS=”-lastra_sancov -fsanitize=address`.

``` bash
#!/bin/bash

# If no argument is provided, run cargo build and call this script again
if [ -z "$1" ]; then
    echo "Building project in release mode..."
    cargo build --release || { echo "Build failed"; exit 1; }

    # Find libsancov.a
    LIB_PATH=$(find target/release -name "libastra_sancov.a" | head -n 1)

    if [ -z "$LIB_PATH" ]; then
        echo "libsancov.a not found"
        exit 1
    fi

    echo "Re-running installer with library path: $LIB_PATH"
    exec "$0" "$LIB_PATH"
fi

# installer logic
LIBRARY_PATH=$1

# Detect OS
if [[ "$OSTYPE" == "darwin"* ]]; then
    INSTALL_PATH="/usr/local/lib"
    echo "macOS detected, installing to $INSTALL_PATH"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    INSTALL_PATH="/usr/lib"
    echo "Linux detected, installing to $INSTALL_PATH"
else
    echo "Unsupported OS"
    exit 1
fi

# Copy the library
sudo cp "$LIBRARY_PATH" "$INSTALL_PATH" && echo "Library installed successfully!" || {
    echo "Failed to install library"
    exit 1
}

# refreshing ldconfig
sudo ldconfig || {
    echo "Failed to refresh LDCONFIG"
    exit1
}

# Install binaries
cargo install --path crates/astra_fuzz || {
    echo "Failed to install astra binary"
    exit 1
}

cargo install --path crates/astra_cc || {
    echo "Failed to install astra_cc"
    exit1
}

cargo install --path crates/astra_cxx || {
    echo "Failed to install astra_cxx"
    exit1
}

echo "Astra and dependencies are installed successfully!"
```

### Making a `cc` and `cxx` wrapper

![](https://2ourc3.com/posts/astra/image2.png)

You can find an example at `astra_worker/src/worker.rs` at this checkout: `9c05b4f5ef2e3adfba21d094ee347f92a7a5645f`

> **Note:** the timeout is defaulted to 10ms in the CLI in this example.

Voila! Astra is now essentially a rudimentary but complete fuzzer!

## Conclusion

Astra shows that building a modern fuzzer isn’t magic: it’s a set of simple mechanisms engineered carefully. By combining fast coverage feedback, a shared map, a basic corpus loop, and aggressive mutations, we already get something surprisingly effective and scalable. This project is intentionally educational, so there’s still a lot to improve: scheduling, minimization, and deeper heuristics, but the foundation is solid.

If you want to truly understand fuzzing, **writing one is the fastest path.**
