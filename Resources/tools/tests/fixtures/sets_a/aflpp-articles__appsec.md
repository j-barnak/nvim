# AFL++

The [AFL++](https://github.com/AFLplusplus/AFLplusplus) fuzzer is a fork from the [AFL](https://github.com/google/AFL) fuzzer. It offers better fuzzing performance and more advanced features while still being a very stable alternative to libFuzzer. A major benefit over libFuzzer is that AFL++ has stable support for running fuzzing campaigns on multiple cores (see [Multi-core fuzzing](#multi-core-fuzzing)).

This section of the Testing Handbook is based on fuzzing binaries written in C/C++ on Ubuntu on x64_64. AFL++ supports different environments like [macOS](https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/INSTALL.md#macos-x-on-x86-and-arm64-m1), but there are caveats. If you only have a macOS computer, we recommend fuzzing on a local x86_64 VM or renting one on DigitalOcean, AWS, Hetzner, etc to simplify the setup.

## Installation

The AFL++ fuzzer has many dependencies, such as LLVM, Python, and Rust. We recommend using a current Debian or Ubuntu distribution for fuzzing with AFL++ because these are thoroughly tested distributions. Note that if you use a precompiled version of AFL++ then you are bound to the Clang and GCC versions that were used during the compilation of AFL++. The following table gives an overview of installation methods along with the supported compiler versions.

|  |  |  |
|----|----|----|
| **Method** | **When should I use it?** | **Supported compiler versions (`afl-clang-fast/afl-gcc --version`)** |
| From Ubuntu/Debian repositories | • You use a recent Ubuntu non-LTS distribution. • You want to use only the basic features of AFL++. | • Ubuntu 23.10: Clang 14 & GCC 13 • Debian 12: Clang 14 & GCC 12 |
| Docker (from Docker Hub) | • You want a specific version of AFL++. • You are running on Apple Silicon and want to fuzz on your device. The Docker image supports `arm64`. • You are aware of potential performance losses when using Docker as outlined in [Fuzzing environments](https://appsec.guide/docs/fuzzing/techniques/environments/). | As of writing for version 4.35c of the image Clang 19 & GCC 11 |
| Docker (from source) | • Same reasons as the row above. • You want to test unreleased features of AFL++. • You want to apply patches to AFL++. • Docker Hub is unavailable. | Configurable in the [Dockerfile](https://github.com/AFLplusplus/AFLplusplus/blob/stable/Dockerfile#L18-L22). |
| From source | • You want to test unreleased features of AFL++. • You want a specific version of AFL++ and apply patches. • You avoid Docker. | Adjustable by setting the environment variable `LLVM_CONFIG` for example to `llvm-config-18`. |

### Ubuntu

If you run a recent Debian or Ubuntu version, the packaged version in the official Ubuntu repositories is an easy choice. At the time of writing, Ubuntu 23.10 packages AFL++ 4.08c and Debian 12 version 4.04c. Note that this will limit you to the Clang version supported by the packaged AFL++ version.

Note: Check which Clang version AFL++ uses on your distribution before installing `lld`. Run `afl-cc --version` to verify, then install the matching `lld` version (e.g., `lld-17`).

``` shell
./afl++ host afl-persistent-config
update-grub
reboot
./afl++ <host/docker> afl-system-config
```

After the reboot check whether the changes performed by `afl-persistent-config` were correctly applied by executing `cat` `/proc/cmdline`. The output should include `mitigations=off`. If not, then the grub bootloader was configured incorrectly: Verify the configuration in the file `/etc/default/grub` and the directory `/etc/default/grub.d/`. If any of the configuration files incorrectly overwrites `GRUB_CMDLINE_LINUX_DEFAULT` then mitigations are potentially not applied. This is for example true for cloud environments that use [cloud-init](https://cloudinit.readthedocs.io/).

> [!CAUTION]
> **The `afl-system-config` and `afl-persistent-config` scripts require root privileges and disable certain operating system security features. So, make sure to review the script and its output. Do not fuzz on a production system or your development environment.** If you want to fuzz on, for example, your laptop, then create a VM. If you fuzz with Docker on Apple Silicon, then you are already running your Docker containers in a VM. Note that on Linux, when using Docker, the settings applied through the `afl-system-config` script leak outside of the container even if the script was executed inside one.

## Compile a fuzz test

Creating a binary that fuzzes the SUT is straightforward. The resulting binary will use the harness and the AFL++ runtime.

The AFL++ fuzzer offers multiple compilation modes, including [LTO](https://github.com/AFLplusplus/AFLplusplus/blob/stable/instrumentation/README.lto.md), [LLVM](https://github.com/AFLplusplus/AFLplusplus/blob/stable/instrumentation/README.llvm.md), and [GCC](https://github.com/AFLplusplus/AFLplusplus/blob/stable/instrumentation/README.gcc_plugin.md). Refer to the linked documentation for more information about each. In order to decide for one, refer to the following figure:

![](https://appsec.guide/docs/fuzzing/c-cpp/aflpp/aflpp-decision.drawio.svg)

Depending on the mode you choose, use a different compilation command: `afl-clang-lto`, `afl-clang-fast`, or `afl-gcc`, respectively. The C++ versions are also available by appending `++`, which gives, e.g., `afl-clang-lto++`. The LTO mode is recommended because it features a better and faster instrumentation of the SUT. However, this depends on your project whether LTO mode works. Give it a try and fall back to the other modes if compilation fails.

If you use the Clang compiler and want to use the LLVM mode, then the following command produces a binary `fuzzer`. Essentially, we are replacing the call to `clang++` with `afl-clang-fast++`. We are reusing the `harness.cc` and `main.cc` from the [introduction](https://appsec.guide/docs/fuzzing/#introduction-to-fuzzers)

``` shell
./afl++ <host/docker> afl-clang-fast++ -DNO_MAIN=1 -O2 -fsanitize=fuzzer harness.cc main.cc -o fuzz
```

If your project depends on the GCC compiler, then consider using the [gcc_plugin](https://github.com/AFLplusplus/AFLplusplus/blob/stable/instrumentation/README.gcc_plugin.md):

``` shell
./afl++ <host/docker> afl-g++-fast -DNO_MAIN=1 -O2 -fsanitize=fuzzer harness.cc main.cc -o fuzz
```

> [!NOTE]
> PRO TIP: The GCC version of your system and the GCC version that was used to compile the AFL++ GCC plugin must match. If they do not match (e.g., if you upgrade GCC), then you will get an error when using the GCC support.

We set the optimization level to `-O2`, which is a reasonable optimization level for fuzzing because it is likely the level used during production. Note that `-g` is not necessary, it is added by default by the AFL++ compilers.

Many things are happening behind the scenes when using AFL++:

- The `afl-clang-fast++` binary is a wrapper script around Clang that enables specific compilation passes and features.
- Coverage instrumentation is applied based on the used mode (i.e., LTO, LLVM, Clang, GCC).
- If you use `-fsanitize=fuzzer`, then AFL++ becomes compatible with libFuzzer harnesses. If you do not use this flag, then AFL++ will fuzz the standard input of the program.

## Standard input (stdin) fuzzing

The AFL++ fuzzer can execute instrumented binaries that take input from the standard input. This method works more slowly than writing a libFuzzer harness (`LLVMFuzzerTestOneInput`), but it can be easier to use because no harness needs to be written. The details for this are outlined in the following tip.

> [!NOTE]
> PRO TIP: AFL++ features several modes of executing the SUT. They differ in the way the target is executed. While this is an internal detail, it is good to keep in mind. A SUT can be executed through sub-processes, a deferred fork server, or persistent mode.
>
> **Sub-processes.** For every test case, a sub-process is created (`execve`). This is required when, for example, SUTs receive input through command-line arguments or standard input. In this case, a new process is started for each invocation. This mode can be enabled by setting the environment variable `AFL_NO_FORKSRV=1`. It is not advised to use this mode due to lower performance, but it may be required if the SUT performs initialization before the main function.
>
> **Fork server.** A sub-process is started for the SUT. The program is executed until the main function. Before starting the actual main function, the process is forked. For every execution, the process is forked from that execution point. This saves and reduces the amount of `execve` system calls, which improves performance. This is available only when fuzzing via standard input.
>
> **Persistent mode.** The fuzzer is running test cases in a single process. When a test case crashes, a parent process restarts the fuzzing loop. This is available when using libFuzzer-style harnesses with `LLVMFuzzerTestOneInput`. Note that it is important that the harness resets the state of the SUT clearly after each execution. Otherwise, executions could influence each other. The persistent mode relates to the `__AFL_FUZZ_INIT()` and `__AFL_FUZZ_TESTCASE_BUF` macros.
>
> **Shared memory fuzzing.** With just persistent mode enabled, test cases are still passed via standard input or read from a file. The shared-memory feature relates to the `__AFL_INIT()` and `__AFL_LOOP(n)` macros. Typically, when encountering an example online about the persistent mode, then shared memory fuzzing is also enabled. The example in [Argument Fuzzing](#argument-fuzzing-argument-fuzzing) enables persistent mode and shared mode. If the fuzzing setup and operating system allow it, coverage information is exchanged using shared memory for all the above cases. This usage of shared memory is not related to the “shared memory” feature of AFL++.
>
> Persistent mode is generally preferred, as it is at least 10 times faster than the forkserver.

Let’s start by rewriting the original example to take input from stdin.

``` cpp
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_BUF_SIZE 100

void check_buf(char *buf, size_t buf_len) {
    if(buf_len > 0 && buf[0] == 'a') {
        if(buf_len > 1 && buf[1] == 'b') {
            if(buf_len > 2 && buf[2] == 'c') {
                abort();
            }
        }
    }
}

int main() {
    char input_buf[MAX_BUF_SIZE];

    if (fgets(input_buf, MAX_BUF_SIZE, stdin) == NULL) {
        return 1;
    }

    size_t len = strlen(input_buf);
    check_buf(input_buf, len);
    return 0;
}
```

main_stdin.cc: Program that takes the input via standard input.

The example above reads now from standard input. It aborts for the input “abc”.

### Optimizing the fuzzer: Enable persistent mode & shared memory

Enabling persistent mode improves fuzzing performance by a factor of 10 to 20 (see the above tip for details about why persistent mode is faster). Note that the initial version we started with already runs in persistent mode because it uses a libFuzzer-style harness. We will also enable shared memory for the fuzzing campaign, which means that test cases are passed from the fuzzer to the SUT via shared memory instead of using standard input, arguments, or reading from files.

If you already use `LLVMFuzzerTestOneInput` with AFL++, then this section is not relevant. This section is relevant if you want to improve your fuzzer that is not yet running in persistent mode. You can search the log output of `afl-fuzz` for “Persistent mode binary detected” to see if you are already using persistent mode.

Enabling persistent mode and shared memory requires adding a few lines of code:

1.  Add `__AFL_FUZZ_INIT();` below the includes of the file where the main function is defined.
2.  Instead of reading from standard input, define a variable that will get filled by AFL++ (if your input buffer comes from some other source like a file, then this example needs to be adjusted).
    ``` cpp
    #ifdef __AFL_COMPILER
        unsigned char *input_buf;
        __AFL_INIT();
        input_buf = __AFL_FUZZ_TESTCASE_BUF;
    #else
        char input_buf[MAX_BUF_SIZE];

        if (fgets(input_buf, MAX_BUF_SIZE, stdin) == NULL) {
            return 1;
        }
    #endif
    ```
3.  Place the target code within a while loop, setting the maximum number of iterations between 1k and 10k. This parameter dictates how many cycles occur before AFL++ restarts the process to manage memory leaks and issues related to global state. Choose smaller values if your fuzz target is unstable (e.g., leaks memory or keeps global state). Choose larger values if you believe your program is stable (e.g. if you are fuzzing a Rust library). Note that the benefit of increasing the value to values like `1000k` or `INT_MAX` does likely not improve the performance by much if the restart time is reasonably small.
    ``` cpp
    while (__AFL_LOOP(1000)) {
        size_t len = strlen(input_buf);
        check_buf(input_buf, len);
    }
    ```

> [!NOTE]
> PRO TIP: Stability is quantified by the percentage of edges in the target that are considered “stable”. If repeatedly sending identical inputs results in the data traversing the same path through the target each time, then the stability is determined to be 100%.
>
> Read [here](https://github.com/AFLplusplus/AFLplusplus/blob/ad0d0c77fb313e6edfee111fecf2bcd16d8f915e/docs/FAQ.md#user-content-why-is-my-stability-below-100percent) more about stability in AFL++ and here on how to [improve stability](https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/best_practices.md#improving-stability).

## AddressSanitizer

ASan helps detect memory errors that may otherwise go unnoticed. For instance, the following heap buffer overflow is usually not detectable without ASan.

``` cpp
void check_buf(char *buf, size_t buf_len) {
    char *last;

    if(buf_len > 0 && buf[0] == 'a') {
        if(buf_len > 1 && buf[1] == 'b') {
            if(buf_len > 2 && buf[2] == 'c') {
                last = (char*)malloc(1 * sizeof(char)); // Allocate memory
                last[0] = 'c'; // Write the character 'c'
                last[1] = '\0'; // Write terminating null byte. A heap-buffer overflow is happening here!
                printf("%s", last); // Print the string
                free(last); // Free allocated memory
            }
        }
    }
}
```

main_asan.cc: Example for a bug detectable by ASan. The program writes out-of-bounds in line 9 because it allocates only a single byte but at least 2 bytes are written.

For a general introduction to ASan, refer to [AddressSanitizer](https://appsec.guide/docs/fuzzing/techniques/asan/).

To enable AddressSanitizer when using AFL++, set the environment variable `AFL_USE_ASAN=1`, which not only enables ASan but also disables [source fortification](https://github.com/AFLplusplus/AFLplusplus/blob/ef706ad668b36e65d24f352f5bcee22957f5f1cc/src/afl-cc.c#L1182) that is incompatible with ASan.
