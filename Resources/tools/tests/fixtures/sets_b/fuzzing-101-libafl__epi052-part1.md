# Fuzzing101 with LibAFL - Part I: Fuzzing Xpdf

November 2, 2021 • 29 min read

### Updated: Feb 1, 2025 // LibAFL Version 0.15.0

Twitter user [Antonio Morales](https://twitter.com/nosoynadiemas?lang=en) created the [Fuzzing101](https://github.com/antonio-morales/Fuzzing101) repository in August of 2021. In the repo, he has created exercises and solutions meant to teach the basics of fuzzing to anyone who wants to learn how to find vulnerabilities in real software projects. The repo focuses on [AFL++](https://github.com/AFLplusplus/AFLplusplus) usage, but this series of posts aims to solve the exercises using [LibAFL](https://github.com/AFLplusplus/LibAFL) instead. We’ll be exploring the library and writing fuzzers in Rust in order to solve the challenges in a way that closely aligns with the suggested AFL++ usage.

Since this series will be looking at Rust source code and building fuzzers, I’m going to assume a certain level of knowledge in both fields for the sake of brevity. If you need a brief introduction/refresher to/on coverage-guided fuzzing, please take a look [here](https://github.com/antonio-morales/Fuzzing101#what-is-fuzzing). As always, if you have any questions, please don’t hesitate to reach out.

This post will cover fuzzing Xpdf in order to solve [Exercise 1](https://github.com/antonio-morales/Fuzzing101/tree/main/Exercise%201). The companion code for this exercise can be found at my [fuzzing-101-solutions repository](https://github.com/epi052/fuzzing-101-solutions)

Other posts in the series:

- [Part I.V: Speed Improvements to Part I](https://epi052.gitlab.io/notes-to-self/blog/2021-11-07-fuzzing-101-with-libafl-part-1.5/)
- [Part II: Fuzzing libexif](https://epi052.gitlab.io/notes-to-self/blog/2021-11-07-fuzzing-101-with-libafl-part-2/)
- [Part III: Fuzzing tcpdump](https://epi052.gitlab.io/notes-to-self/blog/2021-11-20-fuzzing-101-with-libafl-part-3/)
- [Part IV: Fuzzing libtiff](https://epi052.gitlab.io/notes-to-self/blog/2021-11-26-fuzzing-101-with-libafl-part-4/)
- [Part V: Fuzzing libxml2](https://epi052.gitlab.io/notes-to-self/blog/2022-01-17-fuzzing-101-with-libafl-part-5/)

------------------------------------------------------------------------

------------------------------------------------------------------------

# LibAFL Background

LibAFL, the **Advanced Fuzzing Library**, is a collection of reusable fuzzer components written in Rust. It is fast, multi-platform, no_std compatible, and scales well over cores and machines. LibAFL is written and maintained by [Andrea Fioraldi](https://twitter.com/andreafioraldi), [Dominik Maier](https://twitter.com/domenuk), [s1341](https://twitter.com/srubenst1341), [Dongjia Zhang](https://github.com/tokatoka) and [Addison Crump](https://github.com/addisoncrump). Some of these same folks maintain AFL++! You can learn more about the motivation behind LibAFL and the different components in the [rC3 talk](https://www.youtube.com/watch?v=3RWkT1Q5IV0).

Without further ado, let’s get started.

# Exercise 1 Setup

Our first step is walking through the setup steps for Rust, Xpdf, and AFL++. If you’re wondering why we’ll need AFL++ when we plan to use LibAFL, it’s because we’ll use AFL++‘s compiler for instrumentation once or twice before we try out some different instrumentation backends.

As far as setup, my assumption is that you’re on some flavor of linux. Any linux package manager commands will be given as debian-flavor commands (`apt`).

## Install Rust

This one’s easy.

``` text
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

### Test your installation

``` text
./afl-fuzz -h
════════════════════════════

afl-fuzz++4.31a based on afl by Michal Zalewski and a large online community

afl-fuzz [ options ] -- /path/to/fuzzed_app [ ... ]

Required parameters:
  -i dir        - input directory with test cases (or '-' to resume, also see
                  AFL_AUTORESUME)
  -o dir        - output directory for fuzzer findings

Execution control settings:
  -P strategy   - set fix mutation strategy: explore (focus on new coverage),
                  exploit (focus on triggering crashes). You can also set a
                  number of seconds after without any finds it switches to
                  exploit mode, and back on new coverage (default: 1000)
  -p schedule   - power schedules compute a seed's performance score:
                  explore(default), fast, exploit, seek, rare, mmopt, coe, lin
                  quad -- see docs/FAQ.md for more information
  -f file       - location read by the fuzzed program (default: stdin or @@)
-------------8<-------------
```

## Project Directory Setup

In order to keep us on track for the upcoming rust code/build setup, we’re going to deviate from the directory structure recommended by the Fuzzing101 README. Since we know that we’ll be creating multiple Rust projects (one for each exercise), we’ll start out with a Rust [workspace](https://doc.rust-lang.org/book/ch14-03-cargo-workspaces.html).

The first step in creating a workspace for our Rust project directories is to simply make a directory.

``` text
cd $HOME
mkdir fuzzing-101-solutions
cd fuzzing-101-solutions
```

`fuzzing-101-solutions` will be the top level directory that houses all of our different exercise specific projects. In the top level directory, we need to create a `Cargo.toml` file that tells Rust and cargo that this is a workspace. Since all of our projects in the workspace are going to be fuzzers, we’ll globally modify the release profile settings as well.

> fuzzing-101-solutions/Cargo.toml

``` toml
[workspace]

members = [
    "exercise-1",
]

[profile.release]
lto = true
codegen-units = 1
opt-level = 3
debug = true
```

- `lto=true` :: perform link-time optimizations across all crates within the dependency graph
- `codegen-units=1` :: controls how many “code generation units” a crate will be split into; higher codegen-units **MAY** produce slower code (max value 256)
- `opt-level=3` :: controls the level of optimizations; 3 == “all optimizations”
- `debug=true` :: controls the amount of debug information included in the compiled binary; true == “full debug info”

After that, we can create our first solution project.

``` text
cargo new exercise-1
```

Having run the commands above, we’re left with a directory structure that looks like this.

``` text
fuzzing-101-solutions/
├── Cargo.toml
└── exercise-1
    ├── Cargo.toml
    ├── .git
    │   ├── description
    │   -------------8<-------------
    ├── .gitignore
    └── src
        └── main.rs
```

# Fuzzer Setup

## The Goal

In order to write our fuzzer, we should take a look at our goal.

According to Fuzzing101:

> the goal is to find a crash/PoC for [CVE-2019-13288](https://www.cvedetails.com/cve/CVE-2019-13288/) in XPDF 3.02.
>
> CVE-2019-13288 is a vulnerability that may cause an infinite recursion via a crafted file.
>
> Since each called function in a program allocates a stack frame on the stack, if a function is recursively called so many times it can lead to stack memory exhaustion and program crash.
>
> As a result, a remote attacker can leverage this for a DoS attack.

Alright, we know what we want to accomplish, and have gathered all of the dependencies, let’s go!

## Components: Corpus + Input

References:

- [Corpus Book Entry](https://aflplus.plus/libafl-book/core_concepts/corpus.html)
- [Corpus API Entry](https://docs.rs/libafl/0.15.0/libafl/corpus/trait.Corpus.html)
- [Input Book Entry](https://aflplus.plus/libafl-book/core_concepts/input.html)
- [Input API Entry](https://docs.rs/libafl/0.15.0/libafl/inputs/trait.Input.html)

We’ll start building our fuzzer by creating our corpora (yes, I had to google the plural of corpus, don’t judge me). First up is the input corpus. The input corpus holds all of our current testcases. We’re using an [InMemoryCorpus](https://docs.rs/libafl/0.15.0/libafl/corpus/inmemory/struct.InMemoryCorpus.html) to prevent reads/writes to disk. Keeping our corpus in memory and preventing disk access should improve the speed at which we manipulate testcases.

While creating the input corpus, we need to define the `Input` type. The Input represents data received from some external source. In this case, we’re using the [BytesInput](https://docs.rs/libafl/0.15.0/libafl/inputs/bytes/type.BytesInput.html), which means that our input corpus should contain items that can be represented as arrays of bytes. Those byte arrays will eventually be mutated by the fuzzer before being passed to the program being fuzzed.

``` rust
let corpus_dirs = vec![PathBuf::from("./corpus")];

let input_corpus = InMemoryCorpus::<BytesInput>::new();
```
