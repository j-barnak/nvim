## Shared Memory Fuzzing

Shared memory fuzzing is a way to make fuzzing even faster. Typically, the target binary will read from stdin or from a file passed in as a command line argument. However, this can be slow as it requires a read system call. So, how do we make this faster?

The answer is shared memory fuzzing. In the same way that the coverage map is shared memory, we also make the input shared memory. This allows `afl-fuzz` to write the input test cases to a shared memory buffer instead of a file.

To facilitate shared memory fuzzing, we need to modify the source code a bit. Consider the code snippet below:

``` c
#include "what_you_need_for_your_target.h"
__AFL_FUZZ_INIT();
main() {
  // anything else here, e.g. command line arguments, initialization, etc.
  unsigned char *buf = __AFL_FUZZ_TESTCASE_BUF;  // must be after __AFL_INIT
                                                 // and before __AFL_LOOP!
  while (__AFL_LOOP(10000)) {
    int len = __AFL_FUZZ_TESTCASE_LEN;  // don't use the macro directly in a
                                        // call!
    if (len < 8) continue;  // check for a required/useful minimum input length
    /* Setup function call, e.g. struct target *tmp = libtarget_init() */
    /* Call function to be fuzzed, e.g.: */
    target_function(buf, len);
    /* Reset state. e.g. libtarget_free(tmp) */
  }
  return 0;
}
```

In the above source code, we have enabled shared memory fuzzing. Our `__AFL_FUZZ_TESTCASE_BUF` is the actual testcase buffer. This buffer points to a shared memory region. This memory region is updated between loops. `__AFL_FUZZ_TESTCASE_LEN` is the actual length of the data within the shared memory region. To understand shared memory fuzzing, it is also helpful to look at the initialization process.

The initialization for shared memory fuzzing begins at a function called [`__afl_map_shm_fuzz`](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/instrumentation/afl-compiler-rt.o.c#L214). This function is called from `__afl_start_forkserver` whenever shared memory fuzzing is detected ([Source](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/instrumentation/afl-compiler-rt.o.c#L1070)). Shared memory fuzzing is detected via the variable `__afl_sharedmem_fuzzing` which is set to `1` whenever shared memory is used. This variable is set to `1` when the macro `__AFL_FUZZ_INIT()` is used ([Source](https://github.com/AFLplusplus/AFLplusplus/blob/ef706ad668b36e65d24f352f5bcee22957f5f1cc/src/afl-cc.c#L1311)).

`__afl_map_shm_fuzz` works in a very similar manner to `__afl_map_shm`. It get’s the shmem ID from the environment variable `__AFL_SHM_FUZZ_ID` - often aliased to `SHM_FUZZ_ENV_VAR` ([Source](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/instrumentation/afl-compiler-rt.o.c#L216)). It then runs a `shmat` to map the shared memory region to the process ([Source](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/instrumentation/afl-compiler-rt.o.c#L247)).

After the region is mapped, we then set `__afl_fuzz_len` and `__afl_fuzz_ptr` (Aliased to `__AFL_FUZZ_TESTCASE_LEN` and `__AFL_FUZZ_TESTCASE_BUF` respectively) like so:

```
__afl_fuzz_len = (u32 *)map;
__afl_fuzz_ptr = map + sizeof(u32);
```

[Source](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/instrumentation/afl-compiler-rt.o.c#L261)

Notice how `__afl_fuzz_len` is actually a `u32*` as the first 4 bytes of the map are actually the size of the written data.

If you’re interested in learning more about how both shared memory fuzzing and persistent mode fuzzing work, I highly suggest compiling and analyzing the demo code found [here](https://github.com/AFLplusplus/AFLplusplus/blob/7101192865893e00b9029d0cb898a3ca3015d50b/utils/persistent_mode/persistent_demo_new.c) in a debugger or a diassembler like Ghidra.

## Sanitizers

Many might ask what about memory errors (i.e. buffer overflow, heap overflow, use-after-free, etc.)? How can coverage instrumentation help detect those. Unfortunately, coverage-based fuzzing cannot detect memory errors. Instead, we must use what is called a sanitizer.

There are many kinds of sanitizers all dedicated to detecting different kinds of errors including invalid memory accesses (i.e. UAF), uninitialized memory use, and undefined behavior.

Because of how complicated some of them can get, I’m not going to explain them here. For more information, Google has published a fantastic wiki describing each sanitizer and its implementation [here](https://github.com/google/sanitizers/wiki).

## In-Depth: `afl-fuzz` initialization and runtime processes

### Initializing `afl-fuzz`

To understand how AFL++ fuzzes, it is useful to look at the source code of `afl_fuzz` - the main function can be found [here](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/src/afl-fuzz.c#L501).

There are 2 key structures that we will be paying attention to: [`afl_state_t`](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/include/afl-fuzz.h#L427) and [`afl_forkserver_t`](https://github.com/AFLplusplus/AFLplusplus/blob/ea14f3fd40e32234989043a525e3853fcb33c1b6/include/forkserver.h#L80).

`afl_state_t` is the structure that manages the fuzzer and many of its parameters including mutator parameters, the observers, feedbacks, and more.

## In-Depth: Coverage Instrumentation and LLVM Hell

### `afl-cc`

So, how does coverage instrumentation actually work?

To understand how instrumentation actually works, it is important to understand the compiler wrapper `afl-cc`. `afl-cc` is a C wrapper for the actual compiler (Either `clang` or `gcc`) and sets up all the necessary arguments to perform the instrumentation. The source for `afl-cc` can be found [here](https://github.com/AFLplusplus/AFLplusplus/blob/stable/src/afl-cc.c).

Do note that when you’re using an AFL compiler, you’re likely not using `afl-cc`, but rather `afl-clang-fast`, `afl-clang-lto`, `afl-gcc-fast`, etc. These are actually all symlinks to `afl-cc`. `afl-cc` does all the main handling and differentiates between the compilers.

Anyway, when compiling for AFL, we can use many forms of instrumentation all of which are explained well [here](https://github.com/AFLplusplus/AFLplusplus/blob/stable/docs/env_variables.md#2-settings-for-llvm-and-lto-afl-clang-fast--afl-clang-fast--afl-clang-lto--afl-clang-lto). In this article, we will focus on 2 kinds of instrumentation: PCGUARD instrumentation and LTO instrumentation. PCGUARD intrumentation can be accessed via the `afl-clang-fast` compiler, while LTO instrumentation can be accessed via the `afl-clang-lto` compiler.

Let’s get into the source code of `afl-cc`.

In `afl-cc`, there are three variables we actually care about:

- `compiler_mode`: are we using gcc of LLVM? What kind of LLVM are we using?
- `instrument_mode`: what kind of instrumentation are we using?
- `lto_mode`: are we using LTO mode?

In our case, `compiler_mode` is always `LLVM` or `LTO` as demonstrated here:

``` c
char *callname = argv[0]
...
if (strncmp(callname, "afl-clang-fast", 14) == 0) {

compiler_mode = LLVM;

} else if (strncmp(callname, "afl-clang-lto", 13) == 0 ||

strncmp(callname, "afl-lto", 7) == 0) {

compiler_mode = LTO;

...
```

[Source](https://github.com/AFLplusplus/AFLplusplus/blob/2ff0ff7a903c57f9df5ed1e97370c187ec45a31e/src/afl-cc.c#L1390)

The above snippet checks `argv[0]` to see if it equals `afl-clang-fast` or `afl-clang-lto` and sets the `compiler_mode` accordingly. Note that because we are focusing on LLVM, these are the only 2 options we will consider. Also note that compiler mode can also be set according to the environment variable `AFL_CC_COMPILER`.

## Conclusion

Fuzzing is awesome. There are so many capabilities of AFL++ here I haven’t covered like QEMU cross-arch fuzzing, frida fuzzing, LibAFL, and more I probably don’t even know about. If you are interested in this kind of technology, I cannot recommend the [Awesome Fuzzing Discord](https://discord.gg/Kd86WEEr) and the AFL++ documentation enough.

If there are any mistakes or improvements that can be made here, absolutely do not hesitate to email me at sharad@mineo333.dev I would love to hear your thoughts, comments, or questions.

Happy hacking!

## Acknowledgements

Huge thanks to vanhauser-thc (Marc Heuse) for answering my various questions on the AFL implementation.
