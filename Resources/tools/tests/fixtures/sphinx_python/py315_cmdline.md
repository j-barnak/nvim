# 1. Command line and environment

## 1.1. Command line

### 1.1.1. Interface options

The interpreter interface resembles that of the UNIX shell, but provides some additional methods of invocation:

- When called with standard input connected to a tty device, it prompts for commands and executes them until an EOF (an end-of-file character, you can produce that with `Ctrl`-`D` on UNIX or `Ctrl`-`Z,` `Enter` on Windows) is read. For more on interactive mode, see [Interactive Mode](../tutorial/appendix.md#tut-interac).
- When called with a file name argument or with a file as standard input, it reads and executes a script from that file.
- When called with a directory name argument, it reads and executes an appropriately named script from that directory.
- When called with `-c command`, it executes the Python statement(s) given as *command*. Here *command* may contain multiple statements separated by newlines.
- When called with `-m module-name`, the given module is located using the standard import mechanism and executed as a script.

#### `-c <command>`

Execute the Python code in *command*. *command* can be one or more statements separated by newlines, with significant leading whitespace as in normal module code.

If this option is given, the first element of [`sys.argv`](../library/sys.md#sys.argv) will be `"-c"` and the current directory will be added to the start of [`sys.path`](../library/sys.md#sys.path) (allowing modules in that directory to be imported as top level modules).

Raises an [auditing event](../library/sys.md#auditing) `cpython.run_command` with argument `command`.

> **Changed in version 3.14:** *command* is automatically dedented before execution.

#### `-`

Read commands from standard input ([`sys.stdin`](../library/sys.md#sys.stdin)). If standard input is a terminal, [`-i`](#cmdoption-i) is implied.

If this option is given, the first element of [`sys.argv`](../library/sys.md#sys.argv) will be `"-"` and the current directory will be added to the start of [`sys.path`](../library/sys.md#sys.path).

Raises an [auditing event](../library/sys.md#auditing) `cpython.run_stdin` with no arguments.

### 1.1.3. Miscellaneous options

#### `--check-hash-based-pycs default|always|never`

Control the validation behavior of hash-based `.pyc` files. See [Cached bytecode invalidation](../reference/import.md#pyc-invalidation). When set to `default`, checked and unchecked hash-based bytecode cache files are validated according to their default semantics. When set to `always`, all hash-based `.pyc` files, whether checked or unchecked, are validated against their corresponding source file. When set to `never`, hash-based `.pyc` files are not validated against their corresponding source files.

The semantics of timestamp-based `.pyc` files are unaffected by this option.

#### `-E`

Ignore all `PYTHON*` environment variables, e.g. [`PYTHONPATH`](#envvar-PYTHONPATH) and [`PYTHONHOME`](#envvar-PYTHONHOME), that might be set.

See also the [`-P`](#cmdoption-P) and [`-I`](#cmdoption-I) (isolated) options.

#### `-X`

Reserved for various implementation-specific options. CPython currently defines the following possible values:

- `-X faulthandler` to enable [`faulthandler`](../library/faulthandler.md#module-faulthandler). See also [`PYTHONFAULTHANDLER`](#envvar-PYTHONFAULTHANDLER).

  > **Added in version 3.3.**

- `-X showrefcount` to output the total reference count and number of used memory blocks when the program finishes or after each statement in the interactive interpreter. This only works on [debug builds](configure.md#debug-build).

  > **Added in version 3.4.**

- `-X tracemalloc` to start tracing Python memory allocations using the [`tracemalloc`](../library/tracemalloc.md#module-tracemalloc) module. By default, only the most recent frame is stored in a traceback of a trace. Use `-X tracemalloc=NFRAME` to start tracing with a traceback limit of *NFRAME* frames. See [`tracemalloc.start()`](../library/tracemalloc.md#tracemalloc.start) and [`PYTHONTRACEMALLOC`](#envvar-PYTHONTRACEMALLOC) for more information.

  > **Added in version 3.4.**

It also allows passing arbitrary values and retrieving them through the [`sys._xoptions`](../library/sys.md#sys._xoptions) dictionary.

> **Added in version 3.2.**

> **Changed in version 3.9:** Removed the `-X showalloccount` option.

> **Changed in version 3.10:** Removed the `-X oldparser` option.

> **Removed in version 3.14:** `-J` is no longer reserved for use by [Jython](https://www.jython.org/), and now has no special meaning.

## 1.2. Environment variables

These environment variables influence Python’s behavior, they are processed before the command-line switches other than -E or -I. It is customary that command-line switches override environmental variables where there is a conflict.

### `PYTHONHOME`

Change the location of the standard Python libraries. By default, the libraries are searched in `prefix/lib/pythonversion` and `exec_prefix/lib/pythonversion`, where `prefix` and `exec_prefix` are installation-dependent directories, both defaulting to `/usr/local`.

When [`PYTHONHOME`](#envvar-PYTHONHOME) is set to a single directory, its value replaces both `prefix` and `exec_prefix`. To specify different values for these, set `PYTHONHOME` to `prefix:exec_prefix`.

### `PYTHONOPTIMIZE`

If this is set to a non-empty string it is equivalent to specifying the [`-O`](#cmdoption-O) option. If set to an integer, it is equivalent to specifying `-O` multiple times.
