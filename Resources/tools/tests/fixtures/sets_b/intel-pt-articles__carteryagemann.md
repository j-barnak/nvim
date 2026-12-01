- Feb 24, 2023
- [Security](https://carteryagemann.com/category/security.html)
- [#pt](https://carteryagemann.com/tag/pt.html), [#libipt](https://carteryagemann.com/tag/libipt.html)

Greetings, if you're reading this tutorial, chances are you have some interest in Intel Processor Trace (PT) and how it can improve your debugging or program analysis capabilities, but aren't sure how to get started. This is understandable, given that there aren't many practical tutorials on Intel PT and what documentation is publicly available is scattered across Intel specifications, Linux documentation, and nuggets of text in various smaller projects. The existing text targets a vast range of audiences, ranging from low-level driver developers to experienced software engineers. Most, if not all, of that text is not newcomer friendly and it's easy to spend hours sifting through it only to find your basic questions unanswered.

## Getting Started: Linux Perf

The fastest way to start using Intel PT is to setup a Linux computer with an Intel CPU and install Perf. **Note that at the time of writing, Intel PT does not play nicely with virtual machines or containers, so you'll need a computer that runs Linux as its native operating system.** I'm going to walk through the steps using a Debian system, but the same steps should work for Ubuntu or (with a bit of tweaking) any other Linux system.

**Step 1: Install Perf.** Most Linux distributions include Perf as a package that can be installed via the default package manager. For Debian, you can install it by opening a terminal and running:

```
sudo apt install linux-perf
```

Be aware that since this package installs an additional kernel driver with some beefy startup behaviors, you may need to reboot your system at this point before proceeding.

**Step 2: Verify Intel PT is available.** Once Perf is installed, we should verify that it can access Intel PT. We can check this with the `perf list` command:

```
$ perf list | grep intel_pt
  intel_pt//                                         [Kernel PMU event]
```

If the above command prints no lines, then it means either your CPU doesn't have Intel PT or it provides a very old version that lacks all the features required to work with Perf.

**Step 4: Recording traces.** We can record traces using the `perf record` command. For this tutorial, I'll use `/bin/ls` as my target program. Let's start with the most basic tracing:

```
$ perf record -e intel_pt//u -- /bin/ls
perf.data
[ perf record: Woken up 1 times to write data ]
[ perf record: Captured and wrote 0.043 MB perf.data ]
```

In this example, `perf record` is how I tell Perf I want to record something, `-e intel_pt` specifies that I want to record an Intel PT trace, `//u` specifies that I want to record only the user space portion of the program's execution (Intel PT can also record kernel execution) using the default Intel PT settings (more on this later) and then everything after the `--` is the command that'll be executed and traced.

This script recovers and prints the exact sequence of instructions our target program executed. Specifically, each line has the following format:

```
    ls         832828     [027]      8105202.171292271:     7fa2165d4c22    do_system+0x372 (/usr/lib/x86_64-linux-gnu/libc-2.31.so)    insn: 31 c0
^Executable^ ^Task ID^ ^CPU Core #^ ^Estimated Timestamp^ ^Virtual Address^ ^Symbol Offset^              ^Object^                    ^Instruction Bytes^
```

With this information, we now know the exact order instructions were executed, where those instructions resided in memory, how to map those instruction back to the original program and library files, and more. We can then use this information to, for example, build control flow graphs and other representations for program analysis.

One final useful bit of information I'll point out regarding timing is if we add `-F+ipc` to our `perf script` command, it'll periodically print out fields like `IPC: 4.14 (29/7)`. IPC stands for *instructions per cycle*, and in this example, it's saying that the previous 29 instructions executed in 7 clock cycles. This gives us a bit more insight into how the timestamps are changing.

## Further Reading

This concludes the basics of how to use Intel PT via Perf. From here, there's several documents you can read to gain more technical information:

If you want to know more about the Intel PT specification, including how to program Intel PT with a driver, what all the packets do, and how to perform instruction recovery, check out the [Intel Architectures Software Developer's Manuals](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html) (ASDM). The chapters get shifted around as the manual is updated, but at the time of writing the chapter on Intel PT is located in Volume 3, Chapter 33.

If for some reason you do not want to rely on Perf to decode traces or you want to integrate decoding and recovery directly into your own program, [libipt](https://github.com/intel/libipt) is a good starting point that offers standalone tools and a library for processing Intel PT data.

If you would like to learn more about Perf's Intel PT features, including all the other available command line arguments and other use cases like tracing kernel executions or KVM, see Linux's [documentation](https://github.com/torvalds/linux/blob/master/tools/perf/Documentation/perf-intel-pt.txt).
