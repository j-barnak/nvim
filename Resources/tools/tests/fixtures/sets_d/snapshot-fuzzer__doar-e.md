# Introduction

1.  It is a complex Windows user-mode application,
2.  It parses a bunch of binary files,
3.  The application is heavy and is slow to start. The snapshot approach could help fuzz it faster than traditionally,
4.  It has a [bug bounty](https://hex-rays.com/bugbounty/).

# Architecture

1.  GPA: Guest physical address. This is a physical address inside the guest. The guest is what is run inside the emulator.
2.  GVA: Guest virtual address. This is guest virtual memory.
3.  HVA: Host virtual address. This is virtual memory inside the host. The host is what runs the execution environment.

To register the callback you need to invoke `bochscpu_mem_missing_page`. The callback receives the GPA that is being accessed and you can call `bochscpu_mem_page_insert` to insert an HVA page that backs a GPA into the environment. Yes, all guest physical memory is backed by regular virtual memory that the host allocates. Here is a simple example of what the wtf callback looks like:

```
void StaticGpaMissingHandler(const uint64_t Gpa) {
  const Gpa_t AlignedGpa = Gpa_t(Gpa).Align();
  BochsHooksDebugPrint("GpaMissingHandler: Mapping GPA {:#x} ({:#x}) ..\n",
                       AlignedGpa, Gpa);

  const void *DmpPage =
      reinterpret_cast<BochscpuBackend_t *>(g_Backend)->GetPhysicalPage(
          AlignedGpa);
  if (DmpPage == nullptr) {
    BochsHooksDebugPrint(
        "GpaMissingHandler: GPA {:#x} is not mapped in the dump.\n",
        AlignedGpa);
  }

  uint8_t *Page = (uint8_t *)aligned_alloc(Page::Size, Page::Size);
  if (Page == nullptr) {
    fmt::print("Failed to allocate memory in GpaMissingHandler.\n");
    __debugbreak();
  }

  if (DmpPage) {

    //
    // Copy the dump page into the new page.
    //

    memcpy(Page, DmpPage, Page::Size);

  } else {

    //
    // Fake it 'till you make it.
    //

    memset(Page, 0, Page::Size);
  }

  //
  // Tell bochscpu that we inserted a page backing the requested GPA.
  //

  bochscpu_mem_page_insert(AlignedGpa.U64(), Page);
}
```

Once the hook chain is configured, you start execution of the guest with `bochscpu_cpu_run`:

```
//
// Lift off.
//

bochscpu_cpu_run(Cpu_, HookChain_);
```

I solved this problem for user-mode with [lockmem](https://github.com/0vercl0k/lockmem) which is a small utility that locks all virtual memory ranges into the process working set. As an example, this is the script I used to snapshot IDA and it highlights how I used both [inject](https://github.com/0vercl0k/inject) and [lockmem](https://github.com/0vercl0k/lockmem):

```
set BASE_DIR=C:\Program Files\IDA Pro 7.5
set PLUGINS_DIR=%BASE_DIR%\plugins
set LOADERS_DIR=%BASE_DIR%\loaders
set PROCS_DIR=%BASE_DIR%\procs
set NTSD=C:\Users\over\Desktop\x64\ntsd.exe

REM Remove a bunch of plugins
del "%PLUGINS_DIR%\python.dll"
del "%PLUGINS_DIR%\python64.dll"
[...]
REM Turning on PH
REM 02000000 Enable page heap (full page heap)
reg.exe add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\ida64.exe" /v "GlobalFlag" /t REG_SZ /d "0x2000000" /f
REM This is useful to disable stack-traces
reg.exe add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\ida64.exe" /v "PageHeapFlags" /t REG_SZ /d "0x0" /f

REM History is stored in the registry and so triggers cr3 change (when attaching to Registry process VA)
set IDA_NO_HISTORY=1
REM Set up headless mode and run IDA
set TVHEADLESS=1
REM https://www.hex-rays.com/products/ida/support/idadoc/417.shtml
start /b %NTSD% -d "%BASE_DIR%\ida64.exe" -B wtf_input

REM bp ida64!init_database
REM Bump suspend count: ~0n
REM Detach: qd
REM Find process, set ba e1 on address from kdbg
REM ntsd -pn ida64.exe ; fix suspend count: ~0m
REM should break.

REM Inject the dlls.
inject.exe ida64.exe "%PLUGINS_DIR%"
inject.exe ida64.exe "%LOADERS_DIR%"
inject.exe ida64.exe "%PROCS_DIR%"
inject.exe ida64.exe "%BASE_DIR%\libdwarf.dll"

REM Lock everything
lockmem.exe ida64.exe

REM You can now reattach; and ~0m to bump down the suspend count
%NTSD% -pn ida64.exe
```

For example, below is the V-Tune hotspot analysis report for the below invocation:

```
wtf.exe run --name hevd --backend whv --state targets\hevd\state --runs=100000 --input targets\hevd\crashes\crash-0xfffff764b91c0000-0x0-0xffffbf84fb10e780-0x2-0x0
```

![vtune](https://doar-e.github.io/images/fuzzing_ida/whv.png)

```
bochscpu:
#1 cov: 260546 corp: 0 exec/s: 0.1 lastcov: 0.0s crash: 0 timeout: 0 cr3: 0
#2 cov: 260546 corp: 0 exec/s: 0.1 lastcov: 12.0s crash: 0 timeout: 0 cr3: 0
#3 cov: 260546 corp: 0 exec/s: 0.1 lastcov: 25.0s crash: 0 timeout: 0 cr3: 0
#4 cov: 260546 corp: 0 exec/s: 0.1 lastcov: 38.0s crash: 0 timeout: 0 cr3: 0

whv:
#12 cov: 25521 corp: 0 exec/s: 1.5 lastcov: 6.0s crash: 0 timeout: 0 cr3: 0
#30 cov: 25521 corp: 0 exec/s: 1.5 lastcov: 16.0s crash: 0 timeout: 0 cr3: 0
#48 cov: 25521 corp: 0 exec/s: 1.5 lastcov: 27.0s crash: 0 timeout: 0 cr3: 0
#66 cov: 25521 corp: 0 exec/s: 1.5 lastcov: 37.0s crash: 0 timeout: 0 cr3: 0
#84 cov: 25521 corp: 0 exec/s: 1.5 lastcov: 47.0s crash: 0 timeout: 0 cr3: 0
```

# Wrapping up

In this post we went through the birth of [wtf](https://github.com/0vercl0k/wtf) which is a distributed, code-coverage guided, customizable, cross-platform snapshot-based fuzzer designed for attacking user and/or kernel-mode targets running on Microsoft Windows. It also led to writing and open-sourcing a number of other small projects: [lockmem](https://github.com/0vercl0k/lockmem), [inject](https://github.com/0vercl0k/lockmem), [kdmp-parser](https://github.com/0vercl0k/kdmp-parser) and [symbolizer](https://github.com/0vercl0k/symbolizer).

We went from zero to dozens of unique crashes in various IDA components: `libdwarf64.dll`, `dwarf64.dll`, `elf64.dll` and `pdb64.dll`. The findings were really diverse: null-dereference, stack-overflows, division by zero, infinite loops, use-after-frees, and out-of-bounds accesses. I have compiled all of my findings in the following Github repository: [fuzzing-ida75](https://github.com/0vercl0k/fuzzing-ida75).

![bounty.png](https://doar-e.github.io/images/fuzzing_ida/bounty.png)

I probably fuzzed for an entire month but most of the crashes popped up in the first two weeks. According to [lighthouse](https://github.com/gaasedelen/lighthouse), I managed to cover about 80% of `elf64.dll`, 50% of `dwarf64.dll` and 26% of `libdwarf64.dll` with a minset of about 2.4k files for a total of 17MB.

![elf64.png](https://doar-e.github.io/images/fuzzing_ida/elf64.png)

Before signing out, I wanted to thank the [IDA Hex-Rays](https://hex-rays.com/IDA-pro/) team for handling & fixing my reports at an amazing speed. I would highly recommend for you to try out their bounty as I am sure there's a lot to be found.

Finally big up to my bros [yrp604](https://twitter.com/yrp604) & [__x86](https://twitter.com/__x86) for proofreading this article.
