# Linux kernel profiling with `perf`

Linux kernel profiling with perf

## Counting with `perf stat`

For any of the supported events, perf can keep a running count during process execution. In counting modes, the occurrences of events are simply aggregated and presented on standard output at the end of an application run. To generate these statistics, use the `stat` command of `perf`. For instance:

```
perf stat -B dd if=/dev/zero of=/dev/null count=1000000

1000000+0 records in
1000000+0 records out
512000000 bytes (512 MB, 488 MiB) copied, 2.14421 s, 239 MB/s

 Performance counter stats for 'dd if=/dev/zero of=/dev/null count=1000000':

               621      context-switches                 #    304.3 cs/sec  
                 7      cpu-migrations                   #      3.4 migrations/sec
                72      page-faults                      #     35.3 faults/sec
          2,040.80 msec task-clock                       #      0.9 CPUs utilized
         6,169,665      cpu_core/branch-misses/          #      0.3 %  branch_miss_rate         (86.46%)
     2,045,176,946      cpu_core/branches/               #   1002.1 M/sec                       (86.46%)
     8,057,111,968      cpu_core/cpu-cycles/             #      3.9 GHz                         (86.46%)
     9,568,892,085      cpu_core/instructions/           #      1.2 instructions  insn_per_cycle  (86.46%)
        12,425,379      cpu_atom/branch-misses/          #      0.3 %  branch_miss_rate         (6.67%)
     3,705,918,977      cpu_atom/branches/               #   1815.9 M/sec                       (6.90%)
     8,044,118,738      cpu_atom/cpu-cycles/             #      3.9 GHz                         (7.10%)
    17,365,600,611      cpu_atom/instructions/           #      2.2 instructions  insn_per_cycle  (6.97%)
             TopdownL1 (cpu_core)                        #      2.8 %  tma_bad_speculation
                                                         #     36.9 %  tma_frontend_bound       (86.46%)
                                                         #     31.1 %  tma_backend_bound
                                                         #     29.1 %  tma_retiring             (86.46%)
             TopdownL1 (cpu_atom)                        #     23.6 %  tma_backend_bound        (7.93%)
                                                         #     21.0 %  tma_frontend_bound       (7.86%)
                                                         #      3.2 %  tma_bad_speculation
                                                         #     52.3 %  tma_retiring             (7.86%)

       2.169885369 seconds time elapsed
```

With no events specified, `perf stat` collects the common events listed above. Some are software events, such as `context-switches`, others are generic hardware events such as `cycles`. After the hash sign, derived metrics may be presented, such as 'IPC' (instructions per cycle).

### Options controlling event selection

It is possible to measure one or more events per run of the `perf` tool. Events are designated using their symbolic names followed by optional unit masks and modifiers. Event names, unit masks, and modifiers are case insensitive.

By default, events are measured at **both** user and kernel levels:

```
perf stat -e cycles dd if=/dev/zero of=/dev/null count=100000
```

To measure only at the user level, it is necessary to pass a modifier:

```
perf stat -e cycles:u dd if=/dev/zero of=/dev/null count=100000
```

To measure both user and kernel (explicitly):

```
perf stat -e cycles:uk dd if=/dev/zero of=/dev/null count=100000
```

#### Modifiers

Events can optionally have a modifier by appending a colon and one or more modifiers. Modifiers allow the user to restrict when events are counted.

To measure a PMU event and pass modifiers:

```
perf stat -e instructions:u dd if=/dev/zero of=/dev/null count=100000
```

In this example, we are measuring the number of instructions at the user level. Note that for actual events, the modifiers depends on the underlying PMU model. All modifiers can be combined at will. Here is a simple table to summarize the most common modifiers for Intel and AMD x86 processors.

| Modifiers | Description | Example |
|----|----|----|
| u | monitor at priv level 3, 2, 1 (user) | event:u |
| k | monitor at priv level 0 (kernel) | event:k |
| h | monitor hypervisor events on a virtualization environment | event:h |
| H | monitor host machine on a virtualization environment | event:H |
| G | monitor guest machine on a virtualization environment | event:G |

All modifiers above are considered as a boolean (flag).

#### multiplexing and scaling events

If there are more events than counters, the kernel uses time multiplexing (switch frequency = `HZ`, generally 100 or 1000) to give each event a chance to access the monitoring hardware. Multiplexing only applies to PMU events. With multiplexing, an event is **not** measured all the time. At the end of the run, the tool **scales** the count based on total time enabled vs time running. The actual formula is:

`final_count = raw_count * time_enabled/time_running`

This provides an **estimate** of what the count would have been, had the event been measured during the entire run. It is **very** important to understand this is an **estimate** not an actual count. Depending on the workload, there will be blind spots which can introduce errors during scaling.

Events are currently managed in round-robin fashion. Therefore each event will eventually get a chance to run. If there are N counters, then up to the first N events on the round-robin list are programmed into the PMU. In certain situations it may be less than that because some events may not be measured together or they compete for the same counter. Furthermore, the perf_events interface allows multiple tools to measure the same thread or CPU at the same time. Each event is added to the same round-robin list. There is no guarantee that all events of a tool are stored sequentially in the list.

To avoid scaling (in the presence of only one active perf_event user), one can try and reduce the number of events. The following table provides the number of counters for a few common processors:

| Processor | Generic counters | Fixed counters |
|----|----|----|
| [AMD Athlon / Phenom](https://en.wikipedia.org/wiki/Athlon) | 4 | 0 |
| [AMD Family 15h (Bulldozer)](https://en.wikipedia.org/wiki/Bulldozer_(microarchitecture)) | 6 | 0 |
| [AMD Zen 1-5](https://en.wikipedia.org/wiki/List_of_AMD_CPU_microarchitectures) | 6 | 0 |
| [ARM Cortex-A / X series](https://en.wikipedia.org/wiki/List_of_ARM_processors) | 6 | 0 |
| [ARM Neoverse N1 / N2](https://developer.arm.com/) | 6 | 0 |
| [Qualcomm Kryo / Oryon](https://en.wikipedia.org/wiki/Qualcomm_Kryo) | 6 | 0 |
| [Alpha 21264](https://en.wikipedia.org/wiki/Alpha_21264) | 2 | 0 |
| [IBM POWER (Modern)](https://en.wikipedia.org/wiki/IBM_POWER_microprocessors) | 6 | 0 |
| [Intel Pentium / Pentium MMX](https://en.wikipedia.org/wiki/Pentium) | 2 | 0 |
| [Intel Pentium Pro / II / III](https://en.wikipedia.org/wiki/Pentium_Pro) | 2 | 0 |
| [Intel Pentium 4](https://en.wikipedia.org/wiki/Pentium_4) | 18 | 0 |
| [Intel Pentium M](https://en.wikipedia.org/wiki/Pentium_M) | 2 | 0 |
| [Intel Core (Legacy)](https://en.wikipedia.org/wiki/Intel_Core_(microarchitecture)) | 2 | 3 |
| [Intel Nehalem](https://en.wikipedia.org/wiki/Nehalem_(microarchitecture)) | 4 | 3 |
| [Intel Skylake](https://en.wikipedia.org/wiki/Skylake_(microarchitecture)) | 4 | 3 |
| [Intel Sunny Cove to Lion Cove (P-Cores)](https://en.wikipedia.org/wiki/Golden_Cove) | 8 | 5 |
| [Intel Gracemont to Skymont (E-Cores)](https://en.wikipedia.org/wiki/List_of_Intel_CPU_microarchitectures) | 6 | 3 |

Generic counters can measure any events. Fixed counters can only measure one event. Some counters may be reserved for special purposes, such as a watchdog timer.

> [!NOTE]
> Advanced sampling features like **Intel PT**, **AMD IBS**, and **ARM SPE** operate independently of the general-purpose performance counters and do not consume them. These features provide precise sampling or instruction tracing capabilities without competing for the standard counters, helping to avoid multiplexing.

The following examples show the effect of scaling:

```
perf stat -B -e cycles,cycles ./noploop 1

 Performance counter stats for './noploop 1':

    2,812,305,464 cycles
    2,812,304,340 cycles

       1.302481065  seconds time elapsed
```

Here, there is no multiplexing and thus no scaling. Let's add one more event:

```
perf stat -B -e cycles,cycles,cycles ./noploop 1

 Performance counter stats for './noploop 1':

    2,809,725,593 cycles                    (scaled from 74.98%)
    2,810,797,044 cycles                    (scaled from 74.97%)
    2,809,315,647 cycles                    (scaled from 75.09%)

       1.295007067  seconds time elapsed
```

There was multiplexing and thus scaling. It can be interesting to try and pack events in a way that guarantees that event A and B are always measured together. Although the perf_events kernel interface provides support for event grouping, the current `perf` tool does **not**.

This guide is adapted from a tutorial by Stephane Eranian at Google, with contributions from Eric Gouriou, Tipp Moseley and Willem de Bruijn. The original content imported into wiki.perf.google.com is made available under the [CreativeCommons attribution sharealike 3.0 license](http://creativecommons.org/licenses/by-sa/3.0/).
