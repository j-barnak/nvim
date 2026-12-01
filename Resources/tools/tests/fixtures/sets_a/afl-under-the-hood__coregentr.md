## AFL Internals - Instrumentation

### Introduction

[American Fuzzy Lop](https://github.com/google/AFL) is a fuzzer developed by lcamtuf and many others joined him to make it better. For example, a forkserver is designed by J. Horn for faster target executions. Also, the pre-assembly pass has been replaced by a proper LLVM pass written by L. Szekeres. In this article, I’m going to give a shot to explain the internals since it is almost always pleasant to follow brilliant people’s work.

### The Macro Perspective

There are severals components that make up AFL. Three most important programs are:

- afl-gcc - The GCC front-end that is basically a replacement for gcc as in `CC=afl-gcc` (though it calls & needs gcc),

- afl-as - The assembler that modifies the assembly code before piping it to the GNU assembler, adds instrumentation,

- afl-fuzz - The executable that generates the inputs, executes the binary, tracks the progress and finally maintains & classifies the outputs.

Compilation of AFL is pretty straightforward. The Makefile does say it all:

``` makefile
afl-gcc: afl-gcc.c $(COMM_HDR) | test_x86
    $(CC) $(CFLAGS) $@.c -o $@ $(LDFLAGS)
    set -e;for i in afl-g++ afl-clang afl-clang++; do ln -sf afl-gcc $$i; done
afl-as: afl-as.c afl-as.h $(COMM_HDR) | test_x86
    $(CC) $(CFLAGS) $@.c -o $@ $(LDFLAGS)
    ln -sf afl-as as
afl-fuzz: afl-fuzz.c $(COMM_HDR) | test_x86
    $(CC) $(CFLAGS) $@.c -o $@ $(LDFLAGS)
```

The same binary is used for all other front-ends: `afl-g++`, `afl-clang`, `afl-clang++` and decision is based on `argv[0]`. For the curious, in a Makefile, the following variables are defined in a target context:

- `$@`: the target, left-hand side of the semicolon, usually the binary,
- `$<`: first prerequisite, first token just after the semicolon, usually the source file,
- `$^`: all prerequisites, all after the semicolon.

### afl-gcc

The entrypoint is pretty basic:

``` c
/* Main entry point */
int main(int argc, char** argv) {
  if (isatty(2) && !getenv("AFL_QUIET")) {
    SAYF(cCYA "afl-cc " cBRI VERSION cRST " by <lcamtuf@google.com>\n");
  } else be_quiet = 1;
                                                                                           
  if (argc < 2) {
    SAYF("\n"
        ... removed for the sake brevity ...
        );
    exit(1);
  }
                                                                                           
  find_as(argv[0]);
  edit_params(argc, argv);
  execvp(cc_params[0], (char**)cc_params);
  FATAL("Oops, failed to execute '%s' - check your PATH", cc_params[0]);
  return 0;
}
```

When `argc < 2`, it shows a help message that says just replace your usual `CC=gcc` (`CC=clang`) with `CC=afl-gcc` (`CC=afl-clang`) depending on you toolchain. The result is saved in the global `static u8* as_path;`.

The program starts with locating the afl-as either in the same directory as afl-gcc or in the one defined by `getenv("AFL_PATH")`. Then, `edit_params()` is called that prepares the parameters for the execution of the real C compiler on the next line.

Recall that `execvp()` replaces the current process (see `execvp(3)`) so `FATAL()` will never be reached unless it fails to execute the compiler.

``` c
    cc_params[cc_par_cnt++] = "-B";
    cc_params[cc_par_cnt++] = as_path;
```

In `edit_params()`, the assembler path is added to parameters with a `-B` switch. In this directory, gcc will look for the binary called as and since we know from the *Makefile* that afl-as is symbolically linked to as, it will use *afl-as* as an assembler.

### afl-as

The core of the compiler front-end is *afl-as.c*. The entrypoint is as follows:

``` c
/* Main entry point */
int main(int argc, char** argv) {

  s32 pid;
  u32 rand_seed;
  int status;
  u8* inst_ratio_str = getenv("AFL_INST_RATIO");

  struct timeval tv;
  struct timezone tz;

  clang_mode = !!getenv(CLANG_ENV_VAR);

  if (isatty(2) && !getenv("AFL_QUIET")) {
    SAYF(cCYA "afl-as " cBRI VERSION cRST " by <lcamtuf@google.com>\n");
  } else be_quiet = 1;

  if (argc < 2) {
    SAYF("\n"
    ... removed for the sake of brevity ...
    exit(1);
  }

  gettimeofday(&tv, &tz);
  rand_seed = tv.tv_sec ^ tv.tv_usec ^ getpid();
  srandom(rand_seed);
  edit_params(argc, argv);
  if (inst_ratio_str) {
    if (sscanf(inst_ratio_str, "%u", &inst_ratio) != 1 || inst_ratio > 100)
      FATAL("Bad value of AFL_INST_RATIO (must be between 0 and 100)");
  }

  if (getenv(AS_LOOP_ENV_VAR))
    FATAL("Endless loop when calling 'as' (remove '.' from your PATH)");

  setenv(AS_LOOP_ENV_VAR, "1", 1);

/* When compiling with ASAN, we don't have a particularly elegant way to skip
   ASAN-specific branches. But we can probabilistically compensate for
   that... */

  if (getenv("AFL_USE_ASAN") || getenv("AFL_USE_MSAN")) {
    sanitizer = 1;
    inst_ratio /= 3;
  }

  if (!just_version) add_instrumentation();

  if (!(pid = fork())) {
    execvp(as_params[0], (char**)as_params);
    FATAL("Oops, failed to execute '%s' - check your PATH", as_params[0]);
  }

  if (pid < 0) PFATAL("fork() failed");
  if (waitpid(pid, &status, 0) <= 0) PFATAL("waitpid() failed");
  if (!getenv("AFL_KEEP_ASSEMBLY")) unlink(modified_file);
  exit(WEXITSTATUS(status));
}
```

Similary, there are two interesting functions called by `main()`. The first one is `edit_params()`. Basically, it copies most of the arguments to a new array for GNU as invocation. The last argument is the input file and this argument is saved in global as in `static u8* input_file = argv[argc-1];`. Instead of the input file, as the last argument, an output file, allocated in a temporary directory, is passed.

``` c
  modified_file = alloc_printf("%s/.afl-%u-%u.s", tmp_dir, getpid(),
                               (u32)time(NULL));

wrap_things_up:

  as_params[as_par_cnt++] = modified_file;
  as_params[as_par_cnt]   = NULL;
```

Next call is `add_instrumentation()` that does the heavy lifting. After the input file is modified by this function, `fork()` is called. In the child (`0 == fork()`), the assembler is invoked with the new parameters while the parent (`0 != child_pid = fork()`) waits for the child to conclude.

``` c
$ ls -alt /tmp/.afl*
total 64
drwxr-xr-x 13 user  users  4096 May 14 19:37 ..
drwxr-xr-x  2 user  users  4096 May 14 18:36 .
-rw-------  1 user  users 27195 May 14 18:36 .afl-269117-1652542607.s
-rw-------  1 user  users 27195 May 14 18:35 .afl-269063-1652542539.s
```

Setting the environment variable `AFL_KEEP_ASSEMBLY` to a nonzero value is useful to keep the instrumented assembly files. It is possible to observe these files under the temporary directory after compilation.

### Enrichment

So what is the idea here? Or better, what does `afl-as` is trying to achieve? Basically, AFL aims to find particular inputs that reach every edge that resulted in branching in the target code. However, unless an emulator is used, there is no way to signal the top-level runner in which edge the code is currently on. This problem is solved by instrumentation.

Let’s see how void `add_instrumentation()` works.

``` c
/* Process input file, generate modified_file. Insert instrumentation in all
   the appropriate places. */
static void add_instrumentation(void) {
  static u8 line[MAX_LINE];

  FILE* inf;
  FILE* outf;
  s32 outfd;
  u32 ins_lines = 0;

  u8  instr_ok = 0, skip_csect = 0, skip_next_label = 0,
      skip_intel = 0, skip_app = 0, instrument_next = 0;

  if (input_file) {
    inf = fopen(input_file, "r");
    if (!inf) PFATAL("Unable to read '%s'", input_file);
  } else inf = stdin;

  outfd = open(modified_file, O_WRONLY | O_EXCL | O_CREAT, 0600);
  if (outfd < 0) PFATAL("Unable to write to '%s'", modified_file);
  outf = fdopen(outfd, "w");
  if (!outf) PFATAL("fdopen() failed");
```

First of all, input assembly file is opened as `FILE *inf;` and temporary output file `s32 outfd;`. The function also defines several flags:

- `instr_ok`: Nonzero when we are in a text section,
- `skip_csect`: Skip 32bit code when compiling 64bit code,
- `skip_next_label`: Skip labels likes .LBB0,
- `skip_intel`: Skip Intel style assembly, matches *.intel_syntax",
- `skip_app`: Skip code between lines starting with #APP and #NO_APP,
- `instrument_next`: Add instrumentation code before the next instruction.

### Instrumentation

In this section, I’ll try to explain how adding `trampoline_fmt_{32,64}` and `main_payload_{32,64}` allows it to signal the fuzzer. They are both defined in afl-as.h. For the sake of simplicity, I’ll follow the 32bit version. Let’s start with `trampoline_fmt_32`.

``` asm
static const u8* trampoline_fmt_32 =
  "\n" 
  "/* --- AFL TRAMPOLINE (32-BIT) --- */\n"
  "\n"                                     
  ".align 4\n"                             
  "\n"                                     
  "leal -16(%%esp), %%esp\n"               
  "movl %%edi,  0(%%esp)\n"                
  "movl %%edx,  4(%%esp)\n"                
  "movl %%ecx,  8(%%esp)\n"                
  "movl %%eax, 12(%%esp)\n"                
  "movl $0x%08x, %%ecx\n"                  
  "call __afl_maybe_log\n"                 
  "movl 12(%%esp), %%eax\n"                
  "movl  8(%%esp), %%ecx\n"                
  "movl  4(%%esp), %%edx\n"                
  "movl  0(%%esp), %%edi\n"                
  "leal 16(%%esp), %%esp\n"                
  "\n"                                     
  "/* --- END --- */\n"                    
  "\n";
```

Recall this code block is added to every edge of the program. Basically, it loads the address `%esp-16` (space for 4 32bit registers) to `%esp` and saves registers `%edi`, `%edx`, `%ecx`, `%eax` in that location and calls `__afl_maybe_log` with the parameter in %ecx. The value of this parameter is `R(MAP_SIZE)`. `MAP_SIZE` is defined in *config.h* as `(1 << MAP_SIZE_POW2)` where `MAP_SIZE_POW2` is 16. `R()` picks a random number and it is defined in *types.h* as follows:

``` c
#define R(x) (random() % (x))
```

Therefore instrumentation code tags every edge with a random number between 0 and 64k. If your code has more edges than 64k, try increasing this value. After the call, registers are restored as well as the stack pointer `%esp`.

### The Fuzzing Loop

The main fuzzing loop appears in *afl-fuzz.c* as follows:

``` c
while (1) {
  u8 skipped_fuzz;
  cull_queue();
                                                                   
  if (!queue_cur) {
    queue_cycle++;
    current_entry     = 0;
    cur_skipped_paths = 0;
    queue_cur         = queue;
                                                                   
    while (seek_to) {
      current_entry++;
      seek_to--;
      queue_cur = queue_cur->next;
    }
                                                                   
    show_stats();
                                                                   
    if (not_on_tty) {
      ACTF("Entering queue cycle %llu.", queue_cycle);
      fflush(stdout);
    }
                                                                   
    /* If we had a full queue cycle with no new finds, try
       recombination strategies next. */
    if (queued_paths == prev_queued) {
      if (use_splicing) cycles_wo_finds++; else use_splicing = 1;
    } else cycles_wo_finds = 0;
                                                                   
    prev_queued = queued_paths;
    if (sync_id && queue_cycle == 1 && getenv("AFL_IMPORT_FIRST")) 
      sync_fuzzers(use_argv);
  }
  skipped_fuzz = fuzz_one(use_argv);
  if (!stop_soon && sync_id && !skipped_fuzz) {
    if (!(sync_interval_cnt++ % SYNC_INTERVAL))
      sync_fuzzers(use_argv);
  }
  if (!stop_soon && exit_1) stop_soon = 2;
  if (stop_soon) break;
                                                                   
  queue_cur = queue_cur->next;
  current_entry++;
}
```

Loop body starts with `cull_queue()` that basically selects the testcase to run. `sync_fuzzers()` synchronizes this instance among other instances if there are any (ie. multi-core fuzzing). The main fuzzing function is naturally `fuzz_one()`. Exit from this infinite loop is controlled by the variable `stop_soon`.

### static u8 fuzz_one(char **argv);

`fuzz_one()` starts with variable definitions. Then, it looks for one in the queue and maps the test data into memory pointed by `in_buf`. This buffer is then copied into `out_buf` which will be the input for the target.

``` c
static u8 fuzz_one(char** argv) {
  s32 len, fd, temp_len, i, j;
  u8  *in_buf, *out_buf, *orig_in, *ex_tmp, *eff_map = 0;
  u64 havoc_queued,  orig_hit_cnt, new_hit_cnt;
  u32 splice_cycle = 0, perf_score = 100, orig_perf, prev_cksum, eff_cnt = 1;
  u8  ret_val = 1, doing_det = 0;
  u8  a_collect[MAX_AUTO_EXTRA];
  u32 a_len = 0;

  .. skipped for brevity ..

  /* Map the test case into memory. */
  fd = open(queue_cur->fname, O_RDONLY);
  if (fd < 0) PFATAL("Unable to open '%s'", queue_cur->fname);
  len = queue_cur->len;
  orig_in = in_buf = mmap(0, len, PROT_READ | PROT_WRITE, MAP_PRIVATE, fd, 0);
  if (orig_in == MAP_FAILED) PFATAL("Unable to mmap '%s'", queue_cur->fname);
  close(fd);
 /* We could mmap() out_buf as MAP_PRIVATE, but we end up clobbering every
    single byte anyway, so it wouldn't give us any performance or memory usage
    benefits. */
  out_buf = ck_alloc_nozero(len);
  subseq_tmouts = 0;
  cur_depth = queue_cur->depth;
  /*******************************************
   * CALIBRATION (only if failed earlier on) *

  .. skipped for brevity ..
  memcpy(out_buf, in_buf, len);
  .. skipped for brevity ..
```

### Conclusion

In this article, I’ve tried to go over the details of the instrumentation of a target by AFL Fuzzer. The instrumentation code is injected in the pre-assembly phase by an assembly text parser. Edges are instrumented at runtime by injecting a call to the a function that flips the bits in a memory region shared with the runner thereby increasing the hitcount. This allows fuzzer to achieve code coverage and guides it to the depths of the branches.

To make the process execution fast, a forkserver is designed that basically stops at the entrypoint and clones the image when a signal is sent by the server. High execution speeds are achieved through this mechanism.

Fuzzer stages are located in `fuzz_one()` and this is a huge function with all fuzzer stages are executed sequentially. However, I was only able to show a sample bitflip stage in this article.

Until next time!
