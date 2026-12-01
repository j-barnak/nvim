# 1. Command line and environment

## 1.1. Command line

### 1.1.1. Interface options

The interpreter interface resembles that of the UNIX shell, but provides some additional methods of invocation:

- When called with standard input connected to a tty device, it prompts for commands and executes them until an EOF (an end-of-file character, you can produce that with `Ctrl-D` on UNIX or `Ctrl-Z, Enter` on Windows) is read.
- When called with a file name argument or with a file as standard input, it reads and executes a script from that file.
- When called with a directory name argument, it reads and executes an appropriately named script from that directory.
- When called with `-c command`, it executes the Python statement(s) given as *command*. Here *command* may contain multiple statements separated by newlines. Leading whitespace is significant in Python statements!
- When called with `-m module-name`, the given module is located on the Python module path and executed as a script.

#### `-c <command>`

Execute the Python code in *command*. *command* can be one or more statements separated by newlines, with significant leading whitespace as in normal module code.

If this option is given, the first element of [`sys.argv`](../library/sys.md#sys.argv) will be `"-c"` and the current directory will be added to the start of [`sys.path`](../library/sys.md#sys.path) (allowing modules in that directory to be imported as top level modules).

#### `-`

Read commands from standard input ([`sys.stdin`](../library/sys.md#sys.stdin)). If standard input is a terminal, [`-i`](#cmdoption-i) is implied.

If this option is given, the first element of [`sys.argv`](../library/sys.md#sys.argv) will be `"-"` and the current directory will be added to the start of [`sys.path`](../library/sys.md#sys.path).

> [!NOTE] See also
> - **[`runpy.run_path()`](../library/runpy.md#runpy.run_path)**
>
>   Equivalent functionality directly available to Python code

### 1.1.3. Miscellaneous options

#### `-E`

Ignore all `PYTHON*` environment variables, e.g. [`PYTHONPATH`](#envvar-PYTHONPATH) and [`PYTHONHOME`](#envvar-PYTHONHOME), that might be set.

> **New in version 2.2.**

#### `-Q <arg>`

Division control. The argument must be one of the following:

- **`old`**

  division of int/int and long/long return an int or long (*default*)

- **`new`**

  new division semantics, i.e. division of int/int and long/long returns a float

- **`warn`**

  old division semantics with a warning for int/int and long/long

- **`warnall`**

  old division semantics with a warning for all uses of the division operator

> [!NOTE] See also
> - **`Tools/scripts/fixdiv.py`**
>
>   for a use of `warnall`
>
> [**PEP 238**](https://www.python.org/dev/peps/pep-0238) – Changing the division operator

## 1.2. Environment variables

These environment variables influence Python’s behavior, they are processed before the command-line switches other than -E. It is customary that command-line switches override environmental variables where there is a conflict.

### `PYTHONHOME`

Change the location of the standard Python libraries. By default, the libraries are searched in `prefix/lib/pythonversion` and `exec_prefix/lib/pythonversion`, where `prefix` and `exec_prefix` are installation-dependent directories, both defaulting to `/usr/local`.

When [`PYTHONHOME`](#envvar-PYTHONHOME) is set to a single directory, its value replaces both `prefix` and `exec_prefix`. To specify different values for these, set [`PYTHONHOME`](#envvar-PYTHONHOME) to `prefix:exec_prefix`.
