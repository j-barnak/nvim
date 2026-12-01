# Part I Running tests with litmus7

The above log has been elided for brevity, [complete log](http://diy.inria.fr/doc/kvm-log.txt). We see that the lightweight synchronisation pattern of [**MP-TTD+DMB.ST+DMB.LD**](http://diy.inria.fr/doc/MP-TTD+DMB.ST+DMB.LD.litmus) does not suffice to forbid the non-SC message passing execution, while the heavyweight synchronisation pattern of [**MP-TTD+DMB.ST+DSB-ISB**](http://diy.inria.fr/doc/MP-TTD+DMB.ST+DSB-ISB.litmus) does suffice.

Due to harness structure and kvm-unit-tests limited system support, litmus7 options and runtime controls are restricted. Harness structure is similar to one of [presi mode](#sec%3Apresi), with the noticeable exception that each memory location resides in its own (virtual memory) page, where the memory location of the presi mode reside in cache lines. The following options are worth mentioning:

**`-s <n>` and `-r <n>`**  
Control the size and number of runs. As in presi mode, a run consists in a series of single experiments with a fixed allocation of tests threads to qemu (or harness) threads. The litmus7 tool accepts the long forms (`-size <n>` and `-nruns <n>`) and sets default values that can be changed by giving the same options `-s` and `-r` to test executables.

**`-a <n>`**  
Define the number of cores (or hardware threads) allocated to the qemu virtual machine. The litmus7 tool also accepts the long form `-avail <n>`.

**`-smt <n>` and `smtmode (none|seq|end)`**  
Define (simple) machine topology: threads gather in groups of “close” siblings of size `<n>` and threads of the same group are numbered in sequence (`-smt seq`) or by gaps of size number of threads divided by group size (`end`). For instance, given 6 available threads and a value of 2 for the `smt` parameter, groups are {0,1}, {2,3}, {4,5} in the first case and {0,3}, {1,4}, {2,5} in the second. Those parameters command the possible allocations of test threads to harness threads. Those allocations aim at testing all partitions of test threads among groups. Default is a neutral topology (`-smt 1`) that will result in one single possibility (all test threads in different groups).

It is worth noticing that, once harness threads are selected according to their groups, allocation of test threads to them is performed randomly, unless the test executable is given the `+fix` option. For instance, considering a test with two threads *T*₀ and *T*₁ running on the above described machine, let us further assume the allocation of a test instance to the group {2,5}. Then, the two possible random allocations are { *T*₀ → 2, *T*₁ → 5} and { *T*₀ → 5, *T*₁ → 2}. With option `+fix` one only of those allocations is performed.

**`-barrier (user|userfence|pthread|none|timebase)`**  
Control test thread starting synchronisation. The default and behaviour for all arguments except `timebase` is for test threads to synchronise by using standard [sense-reversing barriers](https://en.wikipedia.org/wiki/Barrier_(computer_science)). Argument `timebase` (which can be abbreviated as `tb`) uses the same synchronisation barrier for threads to agree on starting time based upon the hardware timebase. Timebase offers a finer control on test thread starting time: given a timebase delay (*d*=32 for AArch64) and a a starting “timebase tick time” *t*₀ for the starting time of the test first thread *T*₀, another thread *T*_(*k*) will start at time *t*_(*k*) = *t*₀+(*i*_(*k*)**d*)/8, where *i*_(*k*) is a random integer in the interval [−4..+4]. Test executables accept the option `-tb <n>` for overriding the default value of the timebase delay *d*.

**`-driver (shell|C)`**  
Choose the driver that will run the tests. In the `shell` (and default) mode, each test will be compiled into a `.flat` binary given as argument to qemu. By contrast, in the “`C`” mode, there is only one binary `run.flat` and one call of the qemu virtual machine. As a result, qemu initial runtime costs are amortized for batches of many tests. It is worth noticing that tests are executed by running a shell script called `run.sh` in all modes.

However notice that [parameter statistics](http://diy.inria.fr/doc/statistics) are not collected and thus not printed in `-driver C` mode.

**`-variant (handled|fatal|skip)`**  
When an instruction faults, control is transferred to a *fault handler* that records the fault occurrence and returns to the faulting code. The above three variants control where:

- **`handled`**  
  Attempt to re-execute the faulting instruction. For the test not to loop forever, one of the test threads should supppress the cause of the fault, usually by changing some page table entry. This is the default. Synonymous: `imprecise`, `async` and `asynchronous`.
- **`fatal`**  
  Jump to the end of the thread code. Notice that threads other than the faulting thread are not affected. Synonymous: `precise`, `sync` and `synchronous`.
- **`skip`**  
  Execute the instruction that follows the faulting instruction. Synonymous: `faultToNext`.

Other miscellaneous options are implemented, such as [`-stdio (true|false)`](#opt%3Astdio), [`-hexa`](#opt%3Ahexa), [`-alloc (dynamic|static)`](#opt%3Aalloc), … Non recognised options should be ignored silently.
