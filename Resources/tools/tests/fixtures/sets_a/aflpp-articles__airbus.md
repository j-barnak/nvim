# Advanced binary fuzzing using AFL++-QEMU and libprotobuf: a practical case of grammar-aware in-memory persistent fuzzing

Imagine you identified a function that may be vulnerable in a binary for which you do **not have the source code**. To help you identify vulnerabilities, you want to **fuzz it with the most relevant AFL++ configuration possible**. However, as implementing such tooling in practice is not trivial, we decided to summarize our experience and approach in a blog post to help future endeavors.

This blog post describes how to **benefit from advanced features** of AFL++-QEMU to start grammar-aware in-memory persistent fuzzing on **a practical case** step by step. We provide all scripts and data (as well as an ELF target) to follow along as you read this post by experimenting on your own. Though encouraged, it is entirely optional; you can also enjoy this post by simply reading through, and we hope you’ll still learn from it!

![Illustrated command line](https://airbus-seclab.github.io/AFLplusplus-blogpost/img/basic-fuzzing.png)

With QEMU mode, different aspects are configurable to optimize fuzzing performance and coverage. The [official documentation](https://github.com/AFLplusplus/AFLplusplus/blob/stable/qemu_mode/README.md) describes all the features available. Among them:

- Instrumentation and coverage:
  - `AFL_INST_LIBS`
  - `AFL_QEMU_INST_RANGES`
- Mutations:
  - `AFL_CUSTOM_MUTATOR_LIBRARY`
  - `AFL_CUSTOM_MUTATOR_ONLY`
- Execution:
  - `AFL_ENTRYPOINT`
  - `AFL_QEMU_PERSISTENT_ADDR`/`AFL_QEMU_PERSISTENT_ADDR_RET`
  - `AFL_QEMU_PERSISTENT_HOOK`
  - `AFL_DISABLE_TRIM`
  - `AFL_DEBUG`/`AFL_DEBUG_CHILD`.

Though some tools (such as [fuzzable](https://github.com/ex0dus-0x/fuzzable)) exist to help with some of these steps, they most often remain a required, tedious, and manual part of fuzzing binary targets.

Since our example is straightforward, it should not take you too long to find the vulnerable code, the call trace, and to **identify the function of interest**: `parse_cert_buf`.

``` asm
00000000000013d4 <parse_cert_buf>:
    13d4: 55                    push   rbp
    13d5: 48 89 e5              mov    rbp,rsp
    13d8: 53                    push   rbx
    13d9: 48 83 ec 68           sub    rsp,0x68
...
    1473: 48 89 d6              mov    rsi,rdx
    1476: 48 89 c7              mov    rdi,rax
    1479: e8 92 fc ff ff        call   1110 <strcpy@plt>
...
    14d9: b8 00 00 00 00        mov    eax,0x0
    14de: 48 8b 5d f8           mov    rbx,QWORD PTR [rbp-0x8]
    14e2: c9                    leave
    14e3: c3                    ret
```

**Note:** The addresses you obtain might change depending on your compiler, its version, the options used etc. As long as they are consistent, don’t worry about it!

## Corpus

### Collecting inputs

Before anything, we need to collect sample input files to build a corpus. Indeed, the [AFL++ documentation](https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/fuzzing_in_depth.md#a-collecting-inputs) states that:

> To operate correctly, the fuzzer requires one or more starting files that contain a good example of the input data normally expected by the targeted application.

In our case, since the target parses certificates, we simply generate one using openssl:

``` sh
$ openssl req -nodes -new -x509 -keyout key.pem -out cert.pem
```

To make things simpler, we already provide one in the [corpus](https://github.com/airbus-seclab/AFLplusplus-blogpost/tree/main/step0/corpus) folder.

## Instrumentation

AFL++ is a “coverage-guided” fuzzer, meaning that the mutation strategy takes code coverage of previous executions into account to generate new inputs. To build coverage information, AFL++-QEMU needs to know which basic blocks have been reached. This is achieved by instrumenting each basic block to track when it is hit.

### Default setup ([step0](https://github.com/airbus-seclab/AFLplusplus-blogpost/tree/main/step0))

By launching AFL++-QEMU by default, as in the [step0](https://github.com/airbus-seclab/AFLplusplus-blogpost/tree/main/step0), **all the basic blocks of the target** are instrumented, and shared libraries are **not** included in the instrumentation.

### Impact on performance

Running the fuzzer lets us see the avantage of adjusting the `AFL_ENTRYPOINT`:

- with the default `AFL_ENTRYPOINT`:

  ``` plaintext
  exec speed : 18.24/sec (zzzz...)
  ```

- after having adjusted the `AFL_ENTRYPOINT` (in order to skip the `init` phase):

  ``` plaintext
  exec speed : 1038/sec
  ```

This illustrates that **the choice of `AFL_ENTRYPOINT` is crucial** for the maximization of the number of tests per second the fuzzer can execute.

### Multi-device setup

For larger fuzzing campaigns, you may use several hosts, each running multiple fuzzer processes. This setup is actually fairly simple, and is well covered in the [official documentation](https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/fuzzing_in_depth.md#d-using-multiple-machines-for-fuzzing). For the sake of simplicity and reproducibility, we did not use multiple machines in the context of this post.

### Applied to our example

From the start of this blogpost, the input format and target function changed. You can find a summary of these changes in the following table:

| Configuration      | Targeted function  | Expected input format |
|--------------------|--------------------|-----------------------|
| Default entrypoint | `main()`           | `base64(ASN.1)`       |
| Custom entrypoint  | `main()`           | `base64(ASN.1)`       |
| In-memory fuzzing  | `parse_cert_buf()` | `ASN.1 / DER`         |
| Custom mutator     | `parse_cert_buf()` | `protobuf`->`ASN.1`   |

In this step, we run an instance with our custom mutator, and several instances without this mutator. Thus, we need one corpus in ASN.1 (`corpus_unique`), and one in protobuf (`corpus_protobuf_unique`), with separate output directories.

### Monitoring a campaign

AFL++ provides the following tools to monitor running instances’ status:

- `afl-whatsup`, which shows the status of instances of the fuzzer running in the background:

  ``` bash
  $ afl-whatsup -s output
  Summary stats
  =============
         Fuzzers alive : 4
        Total run time : 4 minutes, 0 seconds
           Total execs : 1 millions, 849 thousands
      Cumulative speed : 30829 execs/sec
         Average speed : 7707 execs/sec
         Pending items : 0 faves, 0 total
    Pending per fuzzer : 0 faves, 0 total (on average)
         Crashes saved : 3
  Cycles without finds : 204/26/1066/264
    Time without finds : 1 minutes, 26 seconds
  ```

- `afl-plot`, which can plot the evolution of a specific instance’s metrics over time:

  ``` bash
  $ afl-plot output/afl-main /tmp/plot
  ```

  ![Example afl-plot output](https://airbus-seclab.github.io/AFLplusplus-blogpost/img/afl-plot.png)

### Measuring coverage

## Bibliography

### Tools

- AFL++ - <https://github.com/AFLplusplus/AFLplusplus>
- QEMU - <https://gitlab.com/qemu-project/qemu>
- Grammar Mutator, AFL++ grammar-based custom mutator - <https://github.com/AFLplusplus/Grammar-Mutator>
- Nautilus, grammar-based fuzzer with AFL-QEMU support - <https://github.com/nautilus-fuzz/nautilus>
- AFL++ protobuf mutator skeleton - <https://github.com/P1umer/AFLplusplus-protobuf-mutator>

### Papers

- AFL++ documentation - <https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/fuzzing_in_depth.md>
- AFL++ documentation on binary-only fuzzing - <https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/fuzzing_binary-only_targets.md>
- Series of posts about QEMU internals - <https://airbus-seclab.github.io/qemu_blog>
- Seed Selection for Successful Fuzzing - <https://hexhive.epfl.ch/publications/files/21ISSTA2.pdf>
- Fuzz Testing: Choosing a Seed File for AFL - <https://medium.com/fuzzstation/fuzz-testing-choosing-a-seed-file-for-afl-fee4a09753c2>
- What Applications Should Be Fuzz Tested? - <https://medium.com/fuzzstation/what-applications-should-be-fuzz-tested-e83c77aec84a>
- Preparing an Application for AFL-Fuzz - <https://medium.com/fuzzstation/preparing-an-application-for-afl-fuzz-a2a838c949cb>
- AFL Mutation Graph tool - <https://github.com/adrianherrera/afl-mutation-graph>
- The Fuzzing Book: Greybox Fuzzing - <https://www.fuzzingbook.org/html/GreyboxFuzzer.html>
- AFL++: Combining Incremental Steps of Fuzzing Research, a great explanation of AFL++ concepts (e.g. the fork server) - <https://www.usenix.org/system/files/woot20-paper-fioraldi.pdf>
- How Fuzzing with QEMU (and AFL) Works - <https://galtashma.com/posts/how-fuzzing-with-qemu-and-afl-work>
