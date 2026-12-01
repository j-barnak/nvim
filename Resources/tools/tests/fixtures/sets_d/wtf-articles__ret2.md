# All Your Base Are [Still] Belong To Us

## Fuzzing Modern UDP Game Protocols With Snapshot-based Fuzzers

July 21, 2021 / [Markus Gaasedelen](https://twitter.com/gaasedelen)

------------------------------------------------------------------------

Axel ‘[0vercl0k](https://twitter.com/0vercl0k)’ Souchet recently open-sourced a promising new snapshot-based fuzzer. In his own words: *”[**what the fuzz**](https://github.com/0vercl0k/wtf) or **wtf** is a distributed, code-coverage guided, customizable, cross-platform snapshot-based fuzzer designed for attacking user and or kernel-mode targets running on Microsoft Windows.”*

In this post we will walk through the process of creating a fuzzer module for ***what the fuzz***, allowing us to fuzz the packet parsing code of a popular triple-A multiplayer game title enjoyed by millions of active players. Complemented by [Tenet](https://blog.ret2.io/2021/04/20/tenet-trace-explorer/), we show how these two technologies can be used to discover and then analyze critical real-world vulnerabilities.

![](https://blog.ret2.io/assets/img/wtf_title_fuzzing.gif)

Fuzzing using what the fuzz, a snapshot-based fuzzer for Windows

## Snapshot-based Fuzzers

![](https://blog.ret2.io/assets/img/wtf_hook_process_message.png)

Identifying a point of interest that would be useful to snapshot, and fuzz forward from

By taking a snapshot of the system at the start of `ProcessMessages(...)`, our fuzzer will be able to inject mangled packet data and begin executing forward into the 50+ message parsers called by this function.

Following the [instructions](https://github.com/0vercl0k/wtf#how-does-it-work) included with ***what the fuzz***, we use WinDbg on a Hyper-V VM configured for [kernel debugging](https://docs.microsoft.com/en-us/windows-hardware/drivers/debugger/setting-up-network-debugging-of-a-virtual-machine-host) and a tight 4gb of RAM. After hitting our chosen breakpoint in the game process, we use [bdump.js](https://github.com/yrp604/bdump) per the instructions to create a ‘snapshot’ of the system at this exact moment:

```
...
kd> !bdump "C:\\fuzz\\dump"
[bdump] creating dir...
[bdump] saving regs...
[bdump] register fixups...
[bdump] don't know how to get mxcsr_mask or fpop, setting to zero...
[bdump]
[bdump] don't know how to get avx registers, skipping...
[bdump]
[bdump] tr.base is not cannonical...
[bdump] old tr.base: 0x7fe30000
[bdump] new tr.base: 0xfffff8067fe30000
[bdump]
[bdump] setting flag 0x2000 on cs.attr...
[bdump] old cs.attr: 0x29b
[bdump] new cs.attr: 0x229b
[bdump]
[bdump] saving mem, get a coffee or have a smoke, this will probably take around 10-15 minutes...
[bdump] Creating C:\fuzz\dump\mem.dmp - Active kernel and user memory bitmap dump
[bdump] Collecting pages to write to the dump. This may take a while.
[bdump] 0% written.
[bdump] 5% written. 42 sec remaining.
[bdump] 10% written. 45 sec remaining.
- snip -
[bdump] 95% written. 2 sec remaining.
[bdump] Wrote 2.9 GB in 39 sec.
[bdump] The average transfer rate was 74.4 MB/s.
[bdump] Dump successfully written
[bdump] done!
@$bdump("C:\\fuzz\\dump")
```

Having collected a full system snapshot with the game sitting at the entry point of `ProcessMessages(...)`, we no longer need the ‘live’ (Hyper-V guest) system. The actual fuzzing will take place ‘offline’ in an emulated environment managed by the snapshot-based fuzzer.

## Snapshot Harnessing

The next step will be to create a fuzzer module (or harness) for our snapshot. In this context, a harness is the code that we must write to tell the fuzzer how to initialize our snapshot, where it should inject fuzzed testcases for each execution, and what types of events it can ignore while fuzzing.

We can start by making a copy of [`fuzzer_hevd.cc`](https://github.com/0vercl0k/wtf/blob/580ed5404f64aea062a0fe6e551c2e2717c26818/src/wtf/fuzzer_hevd.cc), an example harness that comes with the fuzzer. Working out of our own copy called `fuzzer_game.cc`, there are three main interfaces that will need to be filled in:

- `Init(Options, CpuState)` – Perform any one-time mem/reg tweaks to the emulated system, define ‘goals’
- `InsertTestcase(FuzzedData, Size)` – Inject the generated testcase (FuzzedData) into the emulated system
- `Restore()` – Restore any ‘external’ state implemented by the harness after executing each testcase

To implement the `Init(...)` interface for our harness, we first want to define a ‘stopping point’ for the fuzzer to halt execution and restore. Reaching the return instruction of `ParseMessages(...)` without crashing is a good place to stop execution as we assume the fuzzed message was handled ‘correctly’:

``` cpp
bool Init(const Options_t &Opts, const CpuState_t &CpuState) {

  // stop execution if we reach the ret instruction in ParseMessages(...)
  if (!g_Backend->SetBreakpoint(Gva_t(0x1401F66C5), [](Backend_t *Backend) { 
          DebugPrint("Reached function end\n");
          Backend->Stop(Ok_t());
      })) 
  {
    return false;
  }

  // Instrument the Windows user-mode exception dispatcher to catch access violations
  SetupUsermodeCrashDetectionHooks();

  return true;
}
```

Of these folders, we must populate the following two:

- `/state` – The snapshot files generated by WinDbg, i.e. `mem.dmp`, `regs.json`, `symbol-store.json`
- `/inputs` – Sample testcases for the fuzzer to mutate outwards from

Since I am fuzzing the game’s network message parser, I use dynamic binary instrumentation to sniff and dump messages that flow into our target `ParseMessages(...)` during normal gameplay. Providing ‘good’ testcases will naturally help the fuzzer achieve better coverage of the target.

For convenience, I created two `.bat` files to make it easier to start/configure the `master` (server) and `fuzz` (worker) nodes of the fuzzer. First we launch the `master.bat` to start the fuzzing server:

```
C:\fuzz\src\build\RelWithDebInfo\wtf.exe ^
    master ^
    --max_len 1024 ^
    --runs=10000000 ^
    --target C:\fuzz\targets\game
```

Then we can launch several of the client `fuzz` nodes:

```
C:\fuzz\src\build\RelWithDebInfo\wtf.exe ^
    fuzz ^
    --name GameFuzz ^
    --backend=bochscpu ^
    --max_len 1024 ^
    --limit 500000 ^
    --target C:\fuzz\targets\game
```

## Conclusion

In this post, we demonstrated how to harness and fuzz the packet parsing code of a contemporary PC game using ***what the fuzz***, a new open source snapshot-based fuzzer for Windows software. Over the course of three hours, the fuzzer discovered several unique crashes with concerning levels of severity.

By [extending](https://github.com/0vercl0k/wtf/pull/12) the snapshot-based fuzzer to generate [Tenet](https://github.com/gaasedelen/tenet) traces, we performed root cause analysis on just one of the crashes, confirming its impact as a critical remote code execution vulnerability in the game client.
