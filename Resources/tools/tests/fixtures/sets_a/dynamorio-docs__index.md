# Home

DynamoRIO is a runtime code manipulation system that supports code transformations on any part of a program, while it executes. DynamoRIO exports an interface for building dynamic tools for a wide variety of uses: program analysis and understanding, profiling, instrumentation, optimization, translation, etc. Unlike many dynamic tool systems, DynamoRIO is not limited to insertion of callouts/trampolines and allows arbitrary modifications to application instructions via a powerful IA-32/AMD64/ARM/AArch64 instruction manipulation library. DynamoRIO provides efficient, transparent, and comprehensive manipulation of unmodified applications running on stock operating systems (Windows, Linux, or Android, with experimental Mac support) and commodity IA-32, AMD64, ARM, and AArch64 hardware.

# User Journey

The recommended reading order is an end-to-end flow from obtaining DynamoRIO to validating deployment.

- **Get and Build DynamoRIO**: Obtain the source or release package and produce your first DynamoRIO build by following [Building from Source](https://dynamorio.org/page_building.html).
- **Install (Optional)**: Create a local install tree and understand build versus install outputs using [Install and Build Outputs](https://dynamorio.org/page_building.html#sec_build_install).
- **Run**: Choose how to launch a target under DynamoRIO using [Choosing a Launch Method](https://dynamorio.org/page_deploy.html#sec_deploy_launch_models).
- **Deploy**: Follow OS-specific deployment steps in [How to Run](https://dynamorio.org/page_deploy.html).
- **Troubleshoot**: Diagnose issues using runtime options and diagnostics in [DynamoRIO Runtime Options](https://dynamorio.org/page_deploy.html#sec_options).

# Existing DynamoRIO-based tools

DynamoRIO is the basis for some well-known external tools:

- The [Arm Instruction Emulator (ArmIE)](https://developer.arm.com/Tools%20and%20Software/Arm%20Instruction%20Emulator)
- [WinAFL](https://github.com/googleprojectzero/winafl), the Windows fuzzing tool, as an instrumentation and code coverage engine
- The fine-grained profiler for ARM [DrCCTProf](https://xl10.github.io/blog/drcctprof.html)
- The portable and efficient framework for fine-grained value profilers [VClinic](https://github.com/VClinic/VClinic)
- The sampling-based sanitizer framework [GWPSan](https://github.com/google/gwpsan)

Tools built on DynamoRIO and available in the [release package](https://dynamorio.org/page_download.html) include:

- The memory debugging tool [Dr. Memory](http://drmemory.org)
- The tracing and analysis framework [drmemtrace](https://dynamorio.org/page_drcachesim.html) which can target instruction and memory address traces such as:
  - [Google data center workload traces](https://dynamorio.org/google_workload_traces.html) for public analysis in the [drmemtrace](https://dynamorio.org/page_drcachesim.html) format.
- The [drmemtrace](https://dynamorio.org/page_drcachesim.html) framework includes multiple tools that operate on both online (with multi-process support) and offline instruction and memory address traces (such as the Google data center workload traces listed above):
  - The cache simulator [drcachesim](https://dynamorio.org/sec_drcachesim_tools.html#sec_tool_cache_sim)
  - [TLB simulation](https://dynamorio.org/sec_drcachesim_tools.html#sec_tool_TLB_sim)
  - [Reuse distance](https://dynamorio.org/sec_drcachesim_tools.html#sec_tool_reuse_distance)
  - [Reuse time](https://dynamorio.org/sec_drcachesim_tools.html#sec_tool_reuse_time)
  - [Opcode mix](https://dynamorio.org/sec_drcachesim_tools.html#sec_tool_opcode_mix)
  - [Function call tracing](https://dynamorio.org/sec_drcachesim_tools.html#sec_tool_func_view)
- The legacy processor emulator [drcpusim](https://dynamorio.org/page_drcpusim.html)
- The "strace for Windows" tool [drstrace](http://drmemory.org/strace_for_windows.html)
- The code coverage tool [drcov](https://dynamorio.org/page_drcov.html)
- The DrPoints tool to compute BBV [drpoints](https://dynamorio.org/page_drpoints.html)
- The library tracing tool [drltrace](http://dynamorio.org/page_drltrace.html)
- The memory address tracing tool [memtrace](https://github.com/DynamoRIO/dynamorio/blob/master/api/samples/memtrace_x86.c) ([drmemtrace](https://dynamorio.org/page_drcachesim.html)'s offline traces are faster with more surrounding infrastructure, but this is a simpler starting point for customized memory address tracing)
- The memory value tracing tool [memval](https://github.com/DynamoRIO/dynamorio/blob/master/api/samples/memval_simple.c)
- The instruction tracing tool [instrace](https://github.com/DynamoRIO/dynamorio/blob/master/api/samples/instrace_x86.c) ([drmemtrace](https://dynamorio.org/page_drcachesim.html)'s offline traces are faster with more surrounding infrastructure, but this is a simpler starting point for customized instruction tracing)
- The basic block tracing tool [bbbuf](https://github.com/DynamoRIO/dynamorio/blob/master/api/samples/bbbuf.c)
- The instruction counting tool [inscount](https://github.com/DynamoRIO/dynamorio/blob/master/api/samples/inscount.c)
- The dynamic fuzz testing tool [Dr. Fuzz](http://drmemory.org/page_drfuzz.html)
- The disassembly tool [drdisas](https://dynamorio.org/page_drdisas.html)
- And more, including opcode counts, branch instrumentation, etc.: see [Sample Tools](https://dynamorio.org/API_samples.html).

# Building Your Own Custom Tools

DynamoRIO's powerful API abstracts away the details of the underlying infrastructure and allows the tool builder to concentrate on analyzing or modifying the application's runtime code stream. API documentation is included [in the release package](https://dynamorio.org/page_user_docs.html) and can also be [browsed online](https://dynamorio.org/page_user_docs.html). [Slides from our past tutorials](https://dynamorio.org/page_slides.html) are also available.

# Downloading DynamoRIO

DynamoRIO is available free of charge as a [binary package for both Windows and Linux](https://dynamorio.org/page_download.html). DynamoRIO's [source code is available](https://dynamorio.org/page_source_code.html) under a BSD license.

# Obtaining Help

Use the [discussion list](http://groups.google.com/group/DynamoRIO-Users) to ask questions.

To report a bug, use the [issue tracker](https://github.com/DynamoRIO/dynamorio/issues).

# Contributing

For information on how to contribute to the DynamoRIO project, see [Contributing to DynamoRIO](https://dynamorio.org/page_contributing.html).

# Origins

You can read about where the name DynamoRIO came from in the [History of DynamoRIO](https://dynamorio.org/page_history.html).
