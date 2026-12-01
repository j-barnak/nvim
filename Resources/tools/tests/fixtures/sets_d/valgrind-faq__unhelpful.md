# 4.1. The stack traces given by Memcheck (or another tool) aren't helpful. How can I improve them?

If they're not long enough, use `--num-callers` to make them longer.

If they're not detailed enough, make sure you are compiling with `-g` to add debug information. And don't strip symbol tables (programs should be unstripped unless you run 'strip' on them; some libraries ship stripped).

Also, for leak reports involving shared objects, if the shared object is unloaded before the program terminates, Valgrind will discard the debug information and the error message will be full of `???` entries. If you use the option `--keep-debuginfo=yes`, then Valgrind will keep the debug information in order to show the stack traces, at the price of increased memory. An alternate workaround is to avoid calling `dlclose` on these shared objects.

Also, `-fomit-frame-pointer` and `-fstack-check` can make stack traces worse.

Some example sub-traces:

- With debug information and unstripped (best):

  ```
  Invalid write of size 1
     at 0x80483BF: really (malloc1.c:20)
     by 0x8048370: main (malloc1.c:9)
  ```

- With no debug information, unstripped:

  ```
  Invalid write of size 1
     at 0x80483BF: really (in /auto/homes/njn25/grind/head5/a.out)
     by 0x8048370: main (in /auto/homes/njn25/grind/head5/a.out)
  ```

- With no debug information, stripped:

  ```
  Invalid write of size 1
     at 0x80483BF: (within /auto/homes/njn25/grind/head5/a.out)
     by 0x8048370: (within /auto/homes/njn25/grind/head5/a.out)
     by 0x42015703: __libc_start_main (in /lib/tls/libc-2.3.2.so)
     by 0x80482CC: (within /auto/homes/njn25/grind/head5/a.out)
  ```

- With debug information and -fomit-frame-pointer:

  ```
  Invalid write of size 1
     at 0x80483C4: really (malloc1.c:20)
     by 0x42015703: __libc_start_main (in /lib/tls/libc-2.3.2.so)
     by 0x80482CC: ??? (start.S:81)
  ```

- A leak error message involving an unloaded shared object:

  ```
  84 bytes in 1 blocks are possibly lost in loss record 488 of 713
     at 0x1B9036DA: operator new(unsigned) (vg_replace_malloc.c:132)
     by 0x1DB63EEB: ???
     by 0x1DB4B800: ???
     by 0x1D65E007: ???
     by 0x8049EE6: main (main.cpp:24)
  ```
