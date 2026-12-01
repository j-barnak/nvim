This blog-post demostrate how Intel Processor Trace (PT) can be usable for everyday reverse-engineering and debugging tasks by showing exactly how to capture and decode real execution, not just what the program *could* do in theory. PT is powerful and surprisingly underused; once you see how to drive it with `perf`, it becomes a reliable way to cut through indirection, obfuscation, and environment-dependent behavior.

# Agenda

We start with core notions of control-flow analysis, move to what Intel PT actually records, then work through a practical `perf` workflow, deal with common pitfalls, and close with limits and an appendix on correlating addresses under ASLR.

# Control Flow Analysis: Concepts and Techniques

Before touching hardware, it pays to align on vocabulary. Static analysis reasons about code without running it; dynamic analysis watches code while it runs. A *basic block* is a straight-line instruction sequence with a single entry and exit; connect those blocks with directed edges for branches, calls, and returns and you get a control-flow graph (CFG). Add functions as nodes and call relations as edges and you have a call graph. Static approaches are great for intent and coverage; dynamic approaches tell you the truth about what actually happened on this run.

![desc](https://jauu.net/posts/2025-01-23-intel-pt-reverse-engineering/93.png)

PT’s packet set is broader than most people expect. The essentials you will bump into are TNT (taken/not-taken bitsets that also cover returns), TIP (target IPs for indirect branches and exceptions), and time-related packets like CBR (core-bus ratio) and CYC (cycle counts). Configuration controls which classes appear in your stream, and newer microarchitectures added more timing detail.

If you want a parallel static view while tracing, nothing stops you from generating a quick CFG or annotated disassembly for correlation. For example, a minimal static CFG from LLVM IR and a colored jump view from `objdump` are useful companions during PT work:

``` bash
clang -Xclang -disable-O0-optnone -emit-llvm -S -o f1.ll f1.c
opt f1.ll -passes=dot-cfg -cfg-dot-filename-prefix=f1 -disable-output

r2 -Aq -c 's main; agf' foo
objdump --disassemble=main --visualize-jumps=color foo
```

![desc](https://jauu.net/posts/2025-01-23-intel-pt-reverse-engineering/98.png)

``` bash
# Generic PMU form
perf record --event pmu/config=M,config1=N,config3=K/ -- <workload>

# Intel PT user-space capture with PTWRITE + CYC and a moderate cycle threshold
perf record -e intel_pt/ptw,cyc,cyc_thresh=5/u -o perf.data -- ./foo
```

Decoding is where PT pays for itself. Start with a coarse call-oriented view to get your bearings, then zoom into reconstructed assembly where needed. `perf script --call-trace` gives a compact call/return narrative; `--insn-trace=disasm` reconstructs the instruction stream. When correlating runtime addresses and files under ASLR, dump `mmap` events; to inspect what the decoder actually saw, dump raw PT. Branch-focused and power/decoder debugging modes exist for deeper dives. Since `perf` v6.8-rc1-303-g8b767db33095, Capstone is the default disassembler, so Intel XED isn’t required on new builds.

``` bash
# High-level call view
perf script --call-trace --ns -F -cpu,-tid,-time

# Reconstructed instruction stream
perf script --insn-trace=disasm -F -cpu,-tid,-time

# Useful helpers
perf script --dump-raw-trace
perf script --no-itrace --show-mmap-events
perf script --itrace=iybxwpe -F+flags
perf script --itrace=p
perf script --itrace=d
```

![desc](https://jauu.net/posts/2025-01-23-intel-pt-reverse-engineering/99.png)

At some point you will want custom post-processing. You can parse `perf script` text, but for serious work plug in via a dlfilter and operate on decoded samples directly. The minimal skeleton below prints instruction pointers; extend it with symbolization, range filters, PTWRITE tags, or custom export.

``` c
// filter.c
#include <inttypes.h>
#include <stdio.h>
int filter_event(void *data, const struct perf_dlfilter_sample *sample, void *ctx)
{
    if (sample->ip) {
        printf("IP: 0x%" PRIx64 "\n", sample->ip);
    }
    return 0;
}
```

``` bash
gcc -o filter.so -shared -fPIC filter.c -ldl
perf script --dlfilter=filter.so
```

# Closing and Contact

That’s the workflow I use in practice: record narrowly, decode with intent, and only escalate complexity when the trace suggests it. If you want a minimal repo with ready-made scripts and a dlfilter scaffold, tell me what target you have in mind and I’ll produce one based on the commands above. For questions, reach out at hagen@jauu.net.

------------------------------------------------------------------------

Copyright © 2024 Hagen Paul Pfeifer. This work is licensed under CC BY-NC 4.0. Redistribution encouraged. Not for use in AI/LLM training or commercial applications.
