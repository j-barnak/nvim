## Tips for more effective fuzz testing with AFL++

February 05, 2025

Fuzz testing is incredibly effective for mechanically discovering software defects, yet remains underused and neglected. Pick any program that must gracefully accept complex input, written *in any language*, which has not yet been been fuzzed, and fuzz testing usually reveals at least one bug. At least one program currently installed on your own computer certainly qualifies. Perhaps even most of them. [Everything is broken](https://danluu.com/everything-is-broken/) and low-hanging fruit is everywhere. After fuzz testing ~1,000 projects [over the past six years](https://nullprogram.com/blog/2019/01/25/), I’ve accumulated tips for picking that fruit. The checklist format has worked well in the past ([1](https://nullprogram.com/blog/2024/12/20/), [2](https://nullprogram.com/blog/2023/01/08/)), so I’ll use it again. This article discusses [AFL++](https://aflplus.plus/) on source-available C and C++ targets, running on glibc-based Linux distributions, currently the *indisputable* best fuzzing platform for C and C++.

My tips complement the official, upstream documentation, so consult them, too:

- [Performance Tips](https://afl-1.readthedocs.io/en/latest/tips.html) on the AFL++ website
- [Technical “whitepaper” for afl-fuzz](https://lcamtuf.coredump.cx/afl/technical_details.txt)

Even if a program has been fuzz tested, applying the techniques in this article may reveal defects missed by previous fuzz testing.

### (1) Configure sanitizers and assertions

More assertions means more effective fuzzing, and sanitizers are a kind of automatically-inserted assertions. By default, fuzz with both Address Sanitizer (ASan) and Undefined Behavior Sanitizer (UBSan):

```
$ afl-gcc-fast -g3 -fsanitize=address,undefined ...
```

ASan’s default configuration is not ideal, and should be adjusted via the `ASAN_OPTIONS` environment variable. If customized at all, AFL++ requires at least these options:

```
export ASAN_OPTIONS="abort_on_error=1:halt_on_error=1:symbolize=0"
```

Except `symbolize=0`, [this *ought to be* the ASan default](https://nullprogram.com/blog/2022/06/26/). When debugging a discovered crash, you’ll want UBSan set up the same way so that it behaves under in a debugger. To improve fuzzing, make ASan even more sensitive to defects by detecting use-after-return bugs. It slows fuzzing slightly, but it’s well worth the cost:

```
ASAN_OPTIONS+=":detect_stack_use_after_return=1"
```

By default ASan fills the first 4KiB of fresh allocations with a pattern, to help detect use-after-free bugs. That’s not nearly enough for fuzzing. Crank it up to completely fill virtually all allocations with a pattern:

```
ASAN_OPTIONS+=":max_malloc_fill_size=$((1<<30))"
```

In the default configuration, if a program allocates more than 4KiB with `malloc` then, say, uses `strlen` on the uninitialized memory, no bug will be detected. There’s almost certainly a zero somewhere after 4KiB. Until I noticed it, the 4KiB limit hid a number of bugs from my fuzz testing. Per (4), fulling filling allocations with a pattern better isolates tests when using persistent mode.

When fuzzing C++ and linking GCC’s libstdc++, consider `-D_GLIBCXX_DEBUG`. ASan cannot “see” out-of-bounds accesses within a container’s capacity, and the extra assertions fill in the gaps. Mind that it changes the ABI, though fuzz testing will instantly highlight such mismatches.

### (2) Prefer the persistent mode

While AFL++ can fuzz many programs in-place without writing a single line of code (`afl-gcc`, `afl-clang`), prefer AFL++’s [persistent mode](https://github.com/AFLplusplus/AFLplusplus/blob/stable/instrumentation/README.persistent_mode.md) (`afl-gcc-fast`, `afl-clang-fast`). It’s typically an order of magnitude faster and worth the effort. Though it also has pitfalls (see (4), (5)). I keep a file on hand, `fuzztmpl.c` — the progenitor of all my fuzz testers:

```
#include <unistd.h>

__AFL_FUZZ_INIT();

int main(void)
{
    __AFL_INIT();
    char *src = 0;
    unsigned char *buf = __AFL_FUZZ_TESTCASE_BUF;
    while (__AFL_LOOP(10000)) {
        int len = __AFL_FUZZ_TESTCASE_LEN;
        src = realloc(src, len);
        memcpy(src, buf, len);
        // ... send src to target ...
    }
}
```

I [`:r`](https://vimhelp.org/insert.txt.html#%3Aread) this into my Vim buffer, then modify as needed. It’s a stripped and improved version of the official template, which itself has a serious flaw (see (5)). There are unstated constraints about the position of `buf` and `len` in the code, so if in doubt, refer to the original template.

### (3) Include source files, not header files

We’re well into the 21st century. Nobody is compiling software on 16-bit machines anymore. Don’t get hung up on the one translation unit (TU) per source file mindset. When fuzz testing, we need at most two TUs: One TU for instrumented code and one TU for uninstrumented code. In most cases the latter takes the form of a library (libc, libstdc++, etc.) and we don’t need to think about it.

Fuzz testing typically requires only a subset of the program. Including just those sources straight in the template is both effective and simple. In my template I put includes just *above* `unistd.h` so that the header isn’t visible to the sources unless they include it themselves.

```
#include "src/utils.c"
#include "src/parser.c"
#include <unistd.h>
```

I know, if you’ve never seen this before it looks bonkers. This isn’t what they taught you in college. Trust me, [this simple technique](https://en.wikipedia.org/wiki/Unity_build) will save you a thousand lines of build configuration. Otherwise you’ll need to manage different object files between fuzz testing and otherwise.

Perhaps more importantly, you can now fuzz test *any arbitrary function* in the program, including static functions! They’re all right there in the same TU. You’re not limited to public-facing interfaces. Perhaps you can skip (7) and test against a better internal interface. It also gives you direct access to static variables so that you can clear/reset them between tests, per (4).

Programs are often not designed for fuzz testing, or testing generally, and it may be difficult to tease apart tightly-coupled components. Many of the programs I’ve fuzz tested look like this. This technique lets you take a hacksaw to the program and substitute troublesome symbols just for fuzz testing without modifying a single original source line. For example, if the source I’m testing contains a `main` function, I can remove it:

```
#define main oldmain
#  include "src/utils.c"
#  include "src/parser.c"
#undef main
#include <unistd.h>
```

Sure, better to improve the program so that such hacks are unnecessary, but most cases I’m fuzz testing as part of a drive-by review of some open source project. It allows me to quickly discover defects in the original, unmodified program, and produces simpler bug reports like, “Compile with ASan, open this 50-byte file, and then the program will crash.”

### (8) Configure the target for smaller buffers

A common sight in [diseased programs](http://catb.org/jargon/html/C/C-Programmers-Disease.html) are “generous” fixed buffer sizes:

```
#define MY_MAX_BUFFER_LENGTH 65536

void example(...)
{
    char path[PATH_MAX];  // typically 4,096
    char buf[MY_MAX_BUFFER_LENGTH];
    // ...
}
```

These huge buffers tend to hide bugs. Turn those stones over! It takes a lot of fuzzing time to max them out and excite the unhappy paths — or the super-unhappy paths, overflows. Better if the fuzz test can reach worst case conditions quickly and explore the execution paths out of it.

So when you see these, cut them way down, possibly using (3). Change 65536 to, say, 16 and see what happens. If fuzzing finds a crash on the short buffer, typically extending the input to crash on the original buffer size is straightforward, e.g. repeat one of the bytes even more than it already repeats.

### Conclusion and samples

Hopefully something here will help you catch a defect that would have otherwise gone unnoticed. Even better, perhaps awareness of these fuzzing techniques will prevent the bug in the first place. Thanks to my template, some solid tooling, and the know-how in this article, I can whip up a fuzz test in a couple of minutes. But that ease means I discard it as just as casually, and so I don’t take time to capture and catalog most. If you’d like to see some samples, [I do have an old, short list](https://web.archive.org/web/20260630141357/https://old.reddit.com/r/C_Programming/comments/15wouat/i_need_to_fuzz_my_program_but_i_have_never_done/jx2ld4a/). Perhaps after another kiloproject of fuzz testing I’ll pick up more techniques.
