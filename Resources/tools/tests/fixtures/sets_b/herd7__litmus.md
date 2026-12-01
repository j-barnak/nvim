# Part I Running tests with litmus7

Traditionally, a *litmus test* is a small parallel program designed to exercise the memory model of a parallel, shared-memory, computer. Given a litmus test in assembler (X86, X86_64, Power, ARM, MIPS, RISC-V), litmus7 runs the test.

Using litmus7 thus requires a parallel machine, which must additionally feature gcc and the pthreads library. Our tool litmus7 has some limitations especially as regards recognised instructions. Nevertheless, litmus7 should accept all tests produced by the companion test generators (see Part [II](http://diy.inria.fr/doc/gen.html#part%3Adiy)) and has been successfully used on Linux, MacOS, AIX and Android.

## 1 A tour of litmus7

### 1.1 A simple run

Consider the following (rather classical, store buffering) [`SB.litmus`](http://diy.inria.fr/doc/SB.litmus) litmus test for X86:

```
X86 SB
"Fre PodWR Fre PodWR"
{ x=0; y=0; }
 P0          | P1          ;
 MOV [x],$1  | MOV [y],$1  ;
 MOV EAX,[y] | MOV EAX,[x] ;

exists (0:EAX=0 /\ 1:EAX=0)
```

A litmus test source has three main sections:

1.  The initial state defines the initial values of registers and memory locations. Initialisation to zero may be omitted.
2.  The code section defines the code to be run concurrently — above there are two threads. Yes we know, our X86 assembler syntax is a mistake.
3.  The final condition applies to the final values of registers and memory locations.

### 2.1 Architecture of tests

Consider a test `a.litmus` designed to run on *t* threads *P*₀,…, *P*_(*t*−1). The structure of the executable `a.exe` that performs the experiment is as follows:

- So as to benefit from parallelism, we run *n* = max(1,*a*/*t*) (integer division) tests concurrently on a machine where *a* logical processors are available.
- Each of these (identical) tests consists in repeating *r* times the following sequence:
  - Fork  *t* (POSIX) threads *T*₀,… *T*_(*t*−1) for executing *P*₀,…, *P*_(*t*−1). Which thread executes which code is either fixed, or changing, controlled by the *launch mode*. In our experience, the launch mode has marginal impact.

    In *cache mode* the *T*_(*k*) threads are re-used. As a consequence, *t* threads only are forked.

  - Each thread *T*_(*k*) executes a loop of size *s*. Loop iteration number *i* executes the code of *P*_(*k*) (in fixed mode) and saves the final contents of its observed registers in some arrays indexed by *i*. Furthermore, still for iteration *i*, memory location *x* is in fact an array cell.

    How this array cell is accessed depends upon the *memory mode*. In *direct mode* the array cell is accessed directly as *x*[*i*]; as a result, cells are accessed sequentially and false sharing effects are likely. In *indirect mode* the array cell is accessed by the means of a shuffled array of pointers; as a result we observed a much greater variability of outcomes. Additionally, the increment of the main loop (of size *s*) can be set to a value or *stride* different from the default of one. Running a test several times with changing the stride value also proved quite effective in favouring outcome variability.

    If the *random preload mode* is enabled, a preliminary loop of size *s* reads a random subset of the memory locations accessed by *P*_(*k*). Preload has a noticeable effect and the random preload mode is enabled by default. Starting from version 5.0, we provide a more precise control over preloading memory locations — See Sec. [3.2](#preload%3Acustom).

    The iterations performed by the different threads *T*_(*k*) may be unsynchronised, exactly synchronised by a pthread based barrier, or approximately synchronised by specific code. Absence of synchronisation may be interesting when *t* exceeds *a*. As a matter of fact, in this situation, any kind of synchronisation leads to prohibitive running times. However, for a large value of parameter *s* and small *t* we have observed spontaneous concurrent execution of some iterations amongst many. Pthread based barriers are exact but they are slow and in fact offers poor synchronisation for short code sequences. The approximate synchronisation is thus the preferred technique.

    Starting from version 5.0, we provide a slightly altered user synchronisation mode: *userfence*, which alters user mode by executing memory fences to speedup write propagation. The new mode features overall better synchronisation, yielding dramatic improvements on some examples. However, outcome variability may suffer from this more accurate synchronisation, hence user mode remains the default.

    More importantly, we provide an additional exact, *timebase* synchronisation technique: test threads will first synchronise using polling synchronisation barrier code, agree on a target timebase[^1] value and then loop reading the timebase until it exceeds the target value. This technique yields very good synchronisation and allows fine synchronisation tuning by assigning different starting delays to different threads — see Sec. [3.1](#timebase). As ARM does not provide timebase counters, notice that “timebase” synchronisation for ARM silently degrades to synchronisation by the means of the polling synchronisation barrier.

  - Wait for the *t* threads to terminate and collect outcomes in some histogram like structure.
- Wait for the *n* tests to terminate and sum their histograms.

As illustrated by the previous example, both the running time and the outcomes of a test are sensitive to affinity settings. We measured running time for increasing values of the affinity increment from 0 (which disables affinity control) to 20, producing the following figure:

![](http://diy.inria.fr/doc/m1l-time.png)

As regards outcome variety, we get all of the 16 possible outcomes only for an affinity increment of 1.

Any executable file produced by litmus7 accepts the following command line options.

**`-v`**  
Be verbose, can be repeated to increase verbosity. Specifying `-v` is a convenient way to look at the default of options.

**`-q`**  
Be quiet.

**`-a <n>`**  
Run maximal number of tests concurrently for *n* available logical processors — parameter *a* in Sec. [2.1](#defa). Notice that if affinity control is enabled (see below), `-a 0` will set parameter *a* to the number of logical processors effectively available.

**`-n <n>`**  
Run *n* tests concurrently — parameter *n* in Sec. [2.1](#defn).

**`-r <n>`**  
Perform *n* runs — parameter *r* in Sec. [2.1](#defr).

**`-fr <f>`**  
Multiply *r* by *f* (*f* is a floating point number).

**`-s <n>`**  
Size of a run — parameter *s* in Sec. [2.1](#defs).

**`-fs <f>`**  
Multiply *s* by *f*.

**`-f <f>`**  
Multiply *s* by *f* and divide *r* by *f*.

The executable `6.SB.exe` accepts two new command line options: `-prf` and `-pra`. Those options takes arguments that describe cache management instructions. The option `-pra` takes one letter that stands for a cache management instruction as we here describe:

`I`: do nothing, `F`: cache flush, `T`: cache touch, `W`: cache touch for a write.

Observe that the rename mapping is applied first. As a result kind or condition change must refer to new names. For instance, we can highlight that a X86 machine is not sequentially consistent by first renaming [**SB**](http://diy.inria.fr/doc/SB.litmus) into **SB+SC**, and then changing the final condition. The new condition expresses that the first instruction (a store) of one of the threads must come first:

[`rename.txt`](http://diy.inria.fr/doc/rename.txt) [`cond.txt`](http://diy.inria.fr/doc/cond.txt)

```
SB SB+SC
```

```
SB+SC "forall (0:EAX=1 \/ 1:EAX=1)"
```

The syntax of configuration files is minimal: lines “*key* `=` *arg*” are interpreted as setting the value of parameter *key* to *arg*. Each parameter has a corresponding option, usually `-`*key*, except for single-letter options:

| *option* | *key*         | *arg*            |
|----------|---------------|------------------|
| `-a`     | avail         | integer          |
| `-s`     | size_of_test  | integer          |
| `-r`     | number_of_run | integer          |
| `-p`     | procs         | list of integers |
| `-l`     | loop          | integer          |

Other miscellaneous options are implemented, such as [`-stdio (true|false)`](#opt%3Astdio), [`-hexa`](#opt%3Ahexa), [`-alloc (dynamic|static)`](#opt%3Aalloc), … Non recognised options should be ignored silently.

------------------------------------------------------------------------

[^1]: Power and x86-based systems provide a user accessible timebase counter that should provide consistent times to all cores and processors.

[^2]: Parameter *A* is not to be confused with *a* of section [2.1](#sec%3Aarch). The former serves to compute logical threads while the latter governs the number of tests that run simultaneously. However parameters *a* will be set to *A* when affinity control is enabled and when *a* value is 0.

[^3]: For backward compatibility, `<n>` being negative or zero is equivalent to `none`.

[^4]: This interface is the one provided for configuring kernel modules at load time.
