# 3. Using and understanding the Valgrind core: Advanced Topics

**Table of Contents**

- [3.1. The Client Request mechanism](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.clientreq)
- [3.2. Debugging your program using Valgrind gdbserver and GDB](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver)
  - [3.2.1. Quick Start: debugging in 3 steps](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-simple)
  - [3.2.2. Valgrind gdbserver overall organisation](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-concept)
  - [3.2.3. Connecting GDB to a Valgrind gdbserver](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-gdb)
  - [3.2.4. Connecting to an Android gdbserver](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-gdb-android)
  - [3.2.5. Monitor command handling by the Valgrind gdbserver](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-commandhandling)
  - [3.2.6. GDB front end commands for Valgrind gdbserver monitor commands](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-gdbmonitorfrontend)
  - [3.2.7. Valgrind gdbserver thread information](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-threads)
  - [3.2.8. Examining and modifying Valgrind shadow registers](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-shadowregisters)
  - [3.2.9. Limitations of the Valgrind gdbserver](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.gdbserver-limitations)
  - [3.2.10. vgdb command line options](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.vgdb)
  - [3.2.11. Valgrind monitor commands](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.valgrind-monitor-commands)
- [3.3. Function wrapping](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping)
  - [3.3.1. A Simple Example](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.example)
  - [3.3.2. Wrapping Specifications](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.specs)
  - [3.3.3. Wrapping Semantics](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.semantics)
  - [3.3.4. Debugging](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.debugging)
  - [3.3.5. Limitations - control flow](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.limitations-cf)
  - [3.3.6. Limitations - original function signatures](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.limitations-sigs)
  - [3.3.7. Examples](https://valgrind.org/docs/manual/manual-core-adv.html#manual-core-adv.wrapping.examples)

This chapter describes advanced aspects of the Valgrind core services, which are mostly of interest to power users who wish to customise and modify Valgrind's default behaviours in certain useful ways. The subjects covered are:

- The "Client Request" mechanism

- Debugging your program using Valgrind's gdbserver and GDB

- Function Wrapping

## 3.1. The Client Request mechanism

Valgrind has a trapdoor mechanism via which the client program can pass all manner of requests and queries to Valgrind and the current tool. Internally, this is used extensively to make various things work, although that's not visible from the outside.

For your convenience, a subset of these so-called client requests is provided to allow you to tell Valgrind facts about the behaviour of your program, and also to make queries. In particular, your program can tell Valgrind about things that it otherwise would not know, leading to better results.

Clients need to include a header file to make this work. Which header file depends on which client requests you use. Some client requests are handled by the core, and are defined in the header file `valgrind/valgrind.h`. Tool-specific header files are named after the tool, e.g. `valgrind/memcheck.h`. Each tool-specific header file includes `valgrind/valgrind.h` so you don't need to include it in your client if you include a tool-specific header. All header files can be found in the `include/valgrind` directory of wherever Valgrind was installed.

The macros in these header files have the magical property that they generate code in-line which Valgrind can spot. However, the code does nothing when not run on Valgrind, so you are not forced to run your program under Valgrind just because you use the macros in this file. Also, you are not required to link your program with any extra supporting libraries.

The code added to your binary has negligible performance impact: on x86, amd64, ppc32, ppc64 and ARM, the overhead is 6 simple integer instructions and is probably undetectable except in tight loops. However, if you really wish to compile out the client requests, you can compile with `-DNVALGRIND` (analogous to `-DNDEBUG`'s effect on `assert`).

You are encouraged to copy the `valgrind/*.h` headers into your project's include directory, so your program doesn't have a compile-time dependency on Valgrind being installed. The Valgrind headers, unlike most of the rest of the code, are under a BSD-style license so you may include them without worrying about license incompatibility.

Here is a brief description of the macros available in `valgrind.h`, which work with more than one tool (see the tool-specific documentation for explanations of the tool-specific macros).

- **`RUNNING_ON_VALGRIND`:**

  Returns 1 if running on Valgrind, 0 if running on the real CPU. If you are running Valgrind on itself, returns the number of layers of Valgrind emulation you're running on.

- **`VALGRIND_DISCARD_TRANSLATIONS`:**

  Discards translations of code in the specified address range. Useful if you are debugging a JIT compiler or some other dynamic code generation system. After this call, attempts to execute code in the invalidated address range will cause Valgrind to make new translations of that code, which is probably the semantics you want. Note that code invalidations are expensive because finding all the relevant translations quickly is very difficult, so try not to call it often. Note that you can be clever about this: you only need to call it when an area which previously contained code is overwritten with new code. You can choose to write code into fresh memory, and just call this occasionally to discard large chunks of old code all at once.

  Alternatively, for transparent self-modifying-code support, use`--smc-check=all`, or run on ppc32/Linux, ppc64/Linux or ARM/Linux.

- **`VALGRIND_REPLACES_MALLOC`:**

  Returns 1 if the tool replaces malloc (e.g., memcheck). Returns 0 if the tool does not replace malloc (e.g., cachegrind and callgrind) or if the executable is not running under VALGRIND.

- **`VALGRIND_GET_TOOLNAME`:**

  Get the running tool name as a string. Takes two arguments, an input buffer pointer and the length of that buffer. Returns the required length (including terminating nul) for the tool name. Returns 0 and the contents supplied buffer are not modified if not running under Valgrind. The provided buffer may be NULL, which can be used to query the required buffer length before making a real request for the tool name. The returned string in the input buffer will be nul terminated. If given length is too small to contain the tool name then the name will be truncated.

- **`VALGRIND_RUNNING_VERSION`:**

  Returns the Valgrind version that this code is running under. Returns 0 if not running on Valgrind. The version number is expressed as a decimal number: Mmm where M is the major and mm the minor version of Valgrind e.g. 328 for version 3.28.

- **`VALGRIND_COUNT_ERRORS`:**

  Returns the number of errors found so far by Valgrind. Can be useful in test harness code when combined with the `--log-fd=-1` option; this runs Valgrind silently, but the client program can detect when errors occur. Only useful for tools that report errors, e.g. it's useful for Memcheck, but for Cachegrind it will always return zero because Cachegrind doesn't report errors.

- **`VALGRIND_MALLOCLIKE_BLOCK`:**

  If your program manages its own memory instead of using the standard `malloc` / `new` / `new[]`, tools that track information about heap blocks will not do nearly as good a job. For example, Memcheck won't detect nearly as many errors, and the error messages won't be as informative. To improve this situation, use this macro just after your custom allocator allocates some new memory. See the comments in `valgrind.h` for information on how to use it.

- **`VALGRIND_FREELIKE_BLOCK`:**

  This should be used in conjunction with `VALGRIND_MALLOCLIKE_BLOCK`. Again, see `valgrind.h` for information on how to use it.

- **`VALGRIND_RESIZEINPLACE_BLOCK`:**

  Informs a Valgrind tool that the size of an allocated block has been modified but not its address. See `valgrind.h` for more information on how to use it.

- **`VALGRIND_CREATE_MEMPOOL`**, **`VALGRIND_DESTROY_MEMPOOL`**, **`VALGRIND_MEMPOOL_ALLOC`**, **`VALGRIND_MEMPOOL_FREE`**, **`VALGRIND_MOVE_MEMPOOL`**, **`VALGRIND_MEMPOOL_CHANGE`**, **`VALGRIND_MEMPOOL_EXISTS`:**

  These are similar to `VALGRIND_MALLOCLIKE_BLOCK` and `VALGRIND_FREELIKE_BLOCK` but are tailored towards code that uses memory pools. See [Memory Pools](https://valgrind.org/docs/manual/mc-manual.html#mc-manual.mempools) for a detailed description.

- **`VALGRIND_NON_SIMD_CALL[0123]`:**

  Executes a function in the client program on the *real* CPU, not the virtual CPU that Valgrind normally runs code on. The function must take an integer (holding a thread ID) as the first argument and then 0, 1, 2 or 3 more arguments (depending on which client request is used). These are used in various ways internally to Valgrind. They might be useful to client programs.

  **Warning:** Only use these if you *really* know what you are doing. They aren't entirely reliable, and can cause Valgrind to crash. See `valgrind.h` for more details.

- **`VALGRIND_PRINTF(format, ...)`:**

  Print a printf-style message to the Valgrind log file. The message is prefixed with the PID between a pair of `**` markers. (Like all client requests, nothing is output if the client program is not running under Valgrind.) Output is not produced until a newline is encountered, or subsequent Valgrind output is printed; this allows you to build up a single line of output over multiple calls. Returns the number of characters output, excluding the PID prefix.

- **`VALGRIND_PRINTF_BACKTRACE(format, ...)`:**

  Like `VALGRIND_PRINTF` (in particular, the return value is identical), but prints a stack backtrace immediately afterwards.

- **`VALGRIND_MONITOR_COMMAND(command)`:**

  Execute the given monitor command (a string). Returns 0 if command is recognised. Returns 1 if command is not recognised. Note that some monitor commands provide access to a functionality also accessible via a specific client request. For example, memcheck leak search can be requested from the client program using VALGRIND_DO_LEAK_CHECK or via the monitor command "leak_search". Note that the syntax of the command string is only verified at run-time. So, if it exists, it is preferable to use a specific client request to have better compile time verifications of the arguments.

- **`VALGRIND_CLO_CHANGE(option)`:**

  Changes the value of a dynamically changeable option (a string). See [Dynamically Change Options](https://valgrind.org/docs/manual/manual-core.html#manual-core.dynopts).

- **`VALGRIND_STACK_REGISTER(start, end)`:**

  Registers a new stack. Informs Valgrind that the memory range between start and end is a unique stack. Returns a stack identifier that can be used with other `VALGRIND_STACK_*` calls.

  Valgrind will use this information to determine if a change to the stack pointer is an item pushed onto the stack or a change over to a new stack. Use this if you're using a user-level thread package and are noticing crashes in stack trace recording or spurious errors from Valgrind about uninitialized memory reads.

  **Warning:** Unfortunately, this client request is unreliable and best avoided.

- **`VALGRIND_STACK_DEREGISTER(id)`:**

  Deregisters a previously registered stack. Informs Valgrind that previously registered memory range with stack id `id` is no longer a stack.

  **Warning:** Unfortunately, this client request is unreliable and best avoided.

- **`VALGRIND_STACK_CHANGE(id, start, end)`:**

  Changes a previously registered stack. Informs Valgrind that the previously registered stack with stack id `id` has changed its start and end values. Use this if your user-level thread package implements stack growth.

  **Warning:** Unfortunately, this client request is unreliable and best avoided.

## 3.2. Debugging your program using Valgrind gdbserver and GDB

A program running under Valgrind is not executed directly by the CPU. Instead it runs on a synthetic CPU provided by Valgrind. This is why a debugger cannot natively debug your program when it runs on Valgrind.

This section describes how GDB can interact with the Valgrind gdbserver to provide a fully debuggable program under Valgrind. Used in this way, GDB also provides an interactive usage of Valgrind core or tool functionalities, including incremental leak search under Memcheck and on-demand Massif snapshot production.

### 3.2.1. Quick Start: debugging in 3 steps

The simplest way to get started is to run Valgrind with the flag `--vgdb-error=0`. Then follow the on-screen directions, which give you the precise commands needed to start GDB and connect it to your program.

Otherwise, here's a slightly more verbose overview.

If you want to debug a program with GDB when using the Memcheck tool, start Valgrind like this:

```
valgrind --vgdb=yes --vgdb-error=0 prog
```

In another shell, start GDB:

```
gdb prog
```

Then give the following command to GDB:

```
(gdb) target remote | vgdb
```

You can now debug your program e.g. by inserting a breakpoint and then using the GDB `continue` command.

This quick start information is enough for basic usage of the Valgrind gdbserver. The sections below describe more advanced functionality provided by the combination of Valgrind and GDB. Note that the command line flag `--vgdb=yes` can be omitted, as this is the default value.

### 3.2.10. vgdb command line options

Usage: `vgdb [OPTION]... [[-c] COMMAND]...`

vgdb ("Valgrind to GDB") is a small program that is used as an intermediary between Valgrind and GDB or a shell. It has three usage modes:

1.  As a standalone utility, it is used from a shell command line to send monitor commands to a process running under Valgrind. For this usage, the vgdb OPTION(s) must be followed by the monitor command to send. To send more than one command, separate them with the `-c` option.

2.  In combination with GDB "target remote |" command, it is used as the relay application between GDB and the Valgrind gdbserver. For this usage, only OPTION(s) can be given, but no COMMAND can be given.

3.  In the `--multi` mode, vgdb uses the extended remote protocol to communicate with GDB. This allows you to view output from both valgrind and GDB in the GDB session. This is accomplished via the "target extended-remote | vgdb --multi". In this mode you no longer need to start valgrind yourself. vgdb will start up valgrind when gdb tells it to run a new program. For this usage, the vgdb OPTIONS(s) can also include `--valgrind` and `--vargs` to describe how valgrind should be started.

`vgdb` accepts the following options:

- **`--pid=<number>`**

  Specifies the PID of the process to which vgdb must connect to. This option is useful in case more than one Valgrind gdbserver can be connected to. If the `--pid` argument is not given and multiple Valgrind gdbserver processes are running, vgdb will report the list of such processes and then exit.

- **`--vgdb-prefix`**

  Must be given to both Valgrind and vgdb if you want to change the default prefix for the FIFOs (named pipes) used for communication between the Valgrind gdbserver and vgdb.

- **`--wait=<number>`**

  Instructs vgdb to search for available Valgrind gdbservers for the specified number of seconds. This makes it possible start a vgdb process before starting the Valgrind gdbserver with which you intend the vgdb to communicate. This option is useful when used in conjunction with a `--vgdb-prefix` that is unique to the process you want to wait for. Also, if you use the `--wait` argument in the GDB "target remote" command, you must set the GDB remotetimeout to a value bigger than the --wait argument value. See option `--max-invoke-ms` (just below) for an example of setting the remotetimeout value.

- **`--max-invoke-ms=<number>`**

  Gives the number of milliseconds after which vgdb will force the invocation of gdbserver embedded in Valgrind. The default value is 100 milliseconds. A value of 0 disables forced invocation. The forced invocation is used when vgdb is connected to a Valgrind gdbserver, and the Valgrind process has all its threads blocked in a system call.

  If you specify a large value, you might need to increase the GDB "remotetimeout" value from its default value of 2 seconds. You should ensure that the timeout (in seconds) is bigger than the `--max-invoke-ms` value. For example, for `--max-invoke-ms=5000`, the following GDB command is suitable:

  ```
      (gdb) set remotetimeout 6
  ```

- **`--cmd-time-out=<number>`**

  Instructs a standalone vgdb to exit if the Valgrind gdbserver it is connected to does not process a command in the specified number of seconds. The default value is to never time out.

- **`--port=<portnr>`**

  Instructs vgdb to use tcp/ip and listen for GDB on the specified port nr rather than to use a pipe to communicate with GDB. Using tcp/ip allows to have GDB running on one computer and debugging a Valgrind process running on another target computer. Example:

  ```
  # On the target computer, start your program under valgrind using
  valgrind --vgdb-error=0 prog
  # and then in another shell, run:
  vgdb --port=1234
  ```

  On the computer which hosts GDB, execute the command:

  ```
  gdb prog
  (gdb) target remote targetip:1234
  ```

  where targetip is the ip address or hostname of the target computer.

- **`--vgdb-multi`**

  Makes vgdb start in extended-remote mode and to wait for gdb to tell us what to run.

- **`--valgrind`**

  The path to valgrind to use, in extended-remote mode. If not specified, the system valgrind will be launched.

- **`--vargs`**

  Options to run valgrind with, in extended-remote mode. For example `-q`. Everything following `--vargs` will be provided as arguments to valgrind as is. This is only for supplying valgrind options. The program executable and its arguments are specified separately by GDB and should NOT be included here.

- **`-c`**

  To give more than one command to a standalone vgdb, separate the commands by an option `-c`. Example:

  ```
  vgdb v.set log_output -c leak_check any
  ```

- **`-l`**

  Instructs a standalone vgdb to report the list of the Valgrind gdbserver processes running and then exit.

- **`-T`**

  Instructs vgdb to add timestamps to vgdb information messages.

- **`-D`**

  Instructs a standalone vgdb to show the state of the shared memory used by the Valgrind gdbserver. vgdb will exit after having shown the Valgrind gdbserver shared memory state.

- **`-d`**

  Instructs vgdb to produce debugging output. Give multiple `-d` args to increase the verbosity. When giving `-d` to a relay vgdb, you better redirect the standard error (stderr) of vgdb to a file to avoid interaction between GDB and vgdb debugging output.

## 3.3. Function wrapping

Valgrind allows calls to some specified functions to be intercepted and rerouted to a different, user-supplied function. This can do whatever it likes, typically examining the arguments, calling onwards to the original, and possibly examining the result. Any number of functions may be wrapped.

Function wrapping is useful for instrumenting an API in some way. For example, Helgrind wraps functions in the POSIX pthreads API so it can know about thread status changes, and the core is able to wrap functions in the MPI (message-passing) API so it can know of memory status changes associated with message arrival/departure. Such information is usually passed to Valgrind by using client requests in the wrapper functions, although the exact mechanism may vary.

### 3.3.1. A Simple Example

Supposing we want to wrap some function

```
int foo ( int x, int y ) { return x + y; }
```

A wrapper is a function of identical type, but with a special name which identifies it as the wrapper for `foo`. Wrappers need to include supporting macros from `valgrind.h`. Here is a simple wrapper which prints the arguments and return value:

```
#include <stdio.h>
#include "valgrind.h"
int I_WRAP_SONAME_FNNAME_ZU(NONE,foo)( int x, int y )
{
   int    result;
   OrigFn fn;
   VALGRIND_GET_ORIG_FN(fn);
   printf("foo's wrapper: args %d %d\n", x, y);
   CALL_FN_W_WW(result, fn, x,y);
   printf("foo's wrapper: result %d\n", result);
   return result;
}
```

To become active, the wrapper merely needs to be present in a text section somewhere in the same process' address space as the function it wraps, and for its ELF symbol name to be visible to Valgrind. In practice, this means either compiling to a `.o` and linking it in, or compiling to a `.so` and `LD_PRELOAD`ing it in. The latter is more convenient in that it doesn't require relinking.

All wrappers have approximately the above form. There are three crucial macros:

`I_WRAP_SONAME_FNNAME_ZU`: this generates the real name of the wrapper. This is an encoded name which Valgrind notices when reading symbol table information. What it says is: I am the wrapper for any function named `foo` which is found in an ELF shared object with an empty ("`NONE`") soname field. The specification mechanism is powerful in that wildcards are allowed for both sonames and function names. The details are discussed below.

`VALGRIND_GET_ORIG_FN`: once in the wrapper, the first priority is to get hold of the address of the original (and any other supporting information needed). This is stored in a value of opaque type `OrigFn`. The information is acquired using `VALGRIND_GET_ORIG_FN`. It is crucial to make this macro call before calling any other wrapped function in the same thread.

`CALL_FN_W_WW`: eventually we will want to call the function being wrapped. Calling it directly does not work, since that just gets us back to the wrapper and leads to an infinite loop. Instead, the result lvalue, `OrigFn` and arguments are handed to one of a family of macros of the form `CALL_FN_*`. These cause Valgrind to call the original and avoid recursion back to the wrapper.
