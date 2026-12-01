# drgn

## Synopsis

**drgn** [*OPTION*…]  
**drgn** [*OPTION*…] *SCRIPT* [*ARGUMENT*…]  
**drgn** [*OPTION*…] **-e** *CODE* [*ARGUMENT*…]

## Description

**drgn** (pronounced “dragon”) is a debugger with an emphasis on programmability. It provides APIs for using the types, variables, and stack traces in a program or core dump from Python, allowing for easy, expressive scripting and more complex debugging.

Full documentation is available online at [https://drgn.readthedocs.io/](https://drgn.readthedocs.io/).

For in-program documentation, try `help(drgn)`.

## Options

If no positional arguments are given (and [`-e`](#cmdoption-drgn-e) is not given), then drgn runs in *interactive mode*: commands are read from the terminal. Relevant helpers are automatically imported. An empty string is prepended to [`sys.path`](https://docs.python.org/3/library/sys.html#sys.path).

If positional arguments are given (and [`-e`](#cmdoption-drgn-e) is not given), then drgn runs in *script mode*: *SCRIPT* is executed with the given *ARGUMENT*s. Nothing is imported automatically. [`sys.argv[0]`](https://docs.python.org/3/library/sys.html#sys.argv) is set to *SCRIPT* and the remaining arguments are added to [`sys.argv`](https://docs.python.org/3/library/sys.html#sys.argv). The parent directory of *SCRIPT* is prepended to [`sys.path`](https://docs.python.org/3/library/sys.html#sys.path).

### Program Selection

One of these options may be given to specify what program to debug.

#### `-k, --kernel`

Debug the running kernel. This is the default.

#### `-c, --core PATH`

Debug the given core dump.

#### `-p, --pid PID`

Debug the running process with the given process ID.

#### `--qemu ADDRESS`

Debug a QEMU guest over the QEMU Machine Protocol (QMP) at the given address, which may be a Unix domain socket path or a TCP address as `host:port`.

### Debugging Symbol Directories

These options correspond to [`drgn.DebugInfoOptions.directories`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.DebugInfoOptions.directories) in the Python API.

#### `--debug-directory PATH`

Search for debugging symbols in the given directory.

By default, these directories are used for searches by build ID, debug link, for supplementary files, and for kernel files.

This option may be given more than once to search in multiple directories.

#### `--no-default-debug-directories`

Don’t search for debugging symbols in the standard directories or those added by plugins.

These options correspond to [`drgn.DebugInfoOptions.debug_link_directories`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.DebugInfoOptions.debug_link_directories) in the Python API.

#### `--debug-link-directory PATH`

Search for debugging symbols by debug link in the given directory.

`$ORIGIN` (or `${ORIGIN}`) is replaced with the absolute path of the directory containing the loaded file.

This option may be given more than once to search in multiple directories.

#### `--no-default-debug-link-directories`

Don’t search for debugging symbols by debug link in the standard directories or those added by plugins.

These options correspond to [`drgn.DebugInfoOptions.kernel_directories`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.DebugInfoOptions.kernel_directories) in the Python API.

#### `--kernel-directory PATH`

Search for the kernel image and loadable kernel modules in the given directory.

This option may be given more than once to search in multiple directories.

#### `--no-default-kernel-directories`

Don’t search for the kernel image and loadable kernel modules in the standard directories or those added by plugins.

### Logging

#### `--log-level {debug,info,warning,error,critical,none}`

Log messages of at least the given level to standard error. The default is *warning*.

#### `-q, --quiet`

Don’t print any logs or download progress. This is equivalent to [`--log-level none`](#cmdoption-drgn-log-level).
