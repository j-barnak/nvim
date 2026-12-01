# Fuzzing101 with LibAFL - Part I.V: Speed Improvements to Part I

November 11, 2021 • 51 min read

### Updated: Feb 1, 2025 // LibAFL Version 0.15.0

Twitter user [Antonio Morales](https://twitter.com/nosoynadiemas?lang=en) created the [Fuzzing101](https://github.com/antonio-morales/Fuzzing101) repository in August of 2021. In the repo, he has created exercises and solutions meant to teach the basics of fuzzing to anyone who wants to learn how to find vulnerabilities in real software projects. The repo focuses on [AFL++](https://github.com/AFLplusplus/AFLplusplus) usage, but this series of posts aims to solve the exercises using [LibAFL](https://github.com/AFLplusplus/LibAFL) instead. We’ll be exploring the library and writing fuzzers in Rust in order to solve the challenges in a way that closely aligns with the suggested AFL++ usage.

Since this series will be looking at Rust source code and building fuzzers, I’m going to assume a certain level of knowledge in both fields for the sake of brevity. If you need a brief introduction/refresher to/on coverage-guided fuzzing, please take a look [here](https://github.com/antonio-morales/Fuzzing101#what-is-fuzzing). As always, if you have any questions, please don’t hesitate to reach out.

This post will cover a few ways to improve the speed of our fuzzer from [Part I](https://epi052.gitlab.io/notes-to-self/blog/2021-11-01-fuzzing-101-with-libafl/) of this series. The companion code for this exercise can be found at my [fuzzing-101-solutions repository](https://github.com/epi052/fuzzing-101-solutions)

Previous posts:

- [Part I: Fuzzing Xpdf](https://epi052.gitlab.io/notes-to-self/blog/2021-11-01-fuzzing-101-with-libafl/)

------------------------------------------------------------------------

# Quick Reference

This is just a summary of the different components used in the upcoming post. It’s meant to be used later as an easy way of determining which components are used in which posts.

``` json
{
  "Fuzzer": {
    "type": "StdFuzzer",
    "Corpora": {
      "Input": "InMemoryCorpus",
      "Output": "OnDiskCorpus"
    },
    "Input": "BytesInput",
    "Observers": [
      "StdMapObserver": {
        "coverage map": "EDGES_MAP",
      }
      "TimeObserver",
      "HitcountsMapObserver"
    ],
    "Feedbacks": {
      "Pure": ["MaxMapFeedback", "TimeFeedback"],
      "Objectives": ["MaxMapFeedback", "TimeoutFeedback"]
    },
    "State": {
      "StdState"
    },
    "Monitor": "MultiMonitor",
    "EventManager": "LlmpRestartingEventManager",
    "Scheduler": "IndexesLenTimeMinimizerScheduler",
    "Executors": [
      "InProcessExecutor",
    ],
    "Mutators": [
      "StdScheduledMutator": {
        "mutations": "havoc_mutations"
      }
    ],
    "Stages": ["StdMutationalStage"]
  }
}
```

------------------------------------------------------------------------

# Intro

[@domenuk](https://twitter.com/domenuk) made a comment about the first post in this series:

> if you want to be really fast during fuzzing, you generally want the in-process executor instead of a forkserver

- swapping out `afl-clang-fast` for `afl-clang-lto` during compilation
- pass input to the program through shared memory instead of via a file on-disk
- implement an in-process executor instead of a forkserver

# Step 1: Compiler Swap

This section will deal with using `afl-clang-lto` instead of `afl-clang-fast`. But why? I’m glad you asked! Here’s an excerpt from the TL;DR in the [afl++ documentation on afl-clang-lto](https://github.com/AFLplusplus/AFLplusplus/blob/stable/instrumentation/README.lto.md):

> - Use afl-clang-lto/afl-clang-lto++ because it is faster and gives better coverage than anything else that is out there in the AFL world
> - You can use it together with llvm_mode: laf-intel and the instrument file listing features and can be combined with cmplog/Redqueen
> - AUTODICTIONARY feature!

If you’re unfamiliar with adding a dictionary to your fuzzer, here’s another excerpt from the same documentation:

> AUTODICTIONARY feature: While compiling, a dictionary based on string comparisons is automatically generated and put into the target binary. This dictionary is transfered to afl-fuzz on start. This improves coverage statistically by 5-10%

## build.rs

Currently, the build script uses `afl-clang-fast` to instrument Xpdf, so we’ll start making our changes there. Instead of just swapping out the compilers, let’s do two builds of Xpdf, so we can run a comparison on both to see if our change increased our speed.

If you read the first post in the series, you may remember that our build script will perform our `configure`, `make`, and `make install` steps for building Xpdf. All we’re going to do is perform those steps twice, once for each compiler. We’ll then store the builds in separate folders (`built-with-(lto|fast)`).

``` rust
for (build_dir, compiler) in [("fast", "afl-clang-fast"), ("lto", "afl-clang-lto")] {
    // configure with `compiler` and set install directory to ./xpdf/built-with-`build_dir`
    Command::new("./configure")
        .arg(&format!("--prefix={}/built-with-{}", xpdf_dir, build_dir))
        .env("CC", format!("/usr/local/bin/{}", compiler))
        .env("CXX", format!("/usr/local/bin/{}++", compiler))
        .current_dir(&xpdf_dir)
        .status()
        .expect(&format!(
            "Couldn't configure xpdf to build using afl-clang-{}",
            compiler
        ));

    // make && make install
    Command::new("make")
        .current_dir(&xpdf_dir)
        .status()
        .expect("Couldn't make xpdf");

    Command::new("make")
        .arg("install")
        .current_dir(&xpdf_dir)
        .status()
        .expect("Couldn't install xpdf");
}
```

We’ll also need to update our `make clean` command to take care of the new build directories.

``` rust
// clean doesn't know about the built-with-* directories we use to build, remove them as well
Command::new("rm")
    .arg("-r")
    .arg("-f")
    .arg(&format!("{}/built-with-lto", xpdf_dir))
    .arg(&format!("{}/built-with-fast", xpdf_dir))
    .current_dir(&xpdf_dir)
    .status()
    .expect("Couldn't clean xpdf's built-with-* directories");
```

Even though we’re in the main.rs section, we need to add the [clap crate](https://github.com/clap-rs/clap) as a dependency, so let’s make a quick detour and do that.

> exercise-1.5/Cargo.toml

``` toml
-------------8<-------------
[dependencies]
libafl = {version = "0.15.0"}
clap = "3.2"
```

Ok, back to main.rs; let’s write a quick function that will parse either `lto` or `fast` from the command line and returns a the choice as a `String`.

``` rust
use clap::{App, Arg};

-------------8<-------------

/// parse -c/--compiler from cli; return "fast" or "lto"
fn get_compiler_from_cli() -> String {
    let matches = App::new("fuzzer")
        .arg(
            Arg::new("compiler")
                .possible_values(&["fast", "lto"])
                .short('c')
                .long("compiler")
                .value_name("COMPILER")
                .about("choose your afl-clang variant (default: fast)")
                .takes_value(true)
                .default_value("fast"),
        )
        .get_matches();

    String::from(matches.value_of("compiler").unwrap())
}
```
