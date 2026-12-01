# `pwnlib.gdb` — Working with GDB

During exploit development, it is frequently useful to debug the target binary under GDB.

Pwntools makes this easy-to-do with a handful of helper routines, designed to make your exploit-debug-update cycles much faster.

## Useful Functions

- [`attach()`](#pwnlib.gdb.attach) - Attach to an existing process
- [`debug()`](#pwnlib.gdb.debug) - Start a new process under a debugger, stopped at the first instruction
- [`debug_shellcode()`](#pwnlib.gdb.debug_shellcode) - Build a binary with the provided shellcode, and start it under a debugger

## Debugging Tips

The [`attach()`](#pwnlib.gdb.attach) and [`debug()`](#pwnlib.gdb.debug) functions will likely be your bread and butter for debugging.

Both allow you to provide a script to pass to GDB when it is started, so that it can automatically set your breakpoints.

### Using GDB Python API

GDB provides Python API, which is documented at [https://sourceware.org/gdb/onlinedocs/gdb/Python-API.html](https://sourceware.org/gdb/onlinedocs/gdb/Python-API.html). Pwntools allows you to call it right from the exploit, without having to write a gdbscript. This is useful for inspecting program state, e.g. asserting that leaked values are correct, or that certain packets trigger a particular code path or put the heap in a desired state.

Pass `api=True` to [`attach()`](#pwnlib.gdb.attach) or [`debug()`](#pwnlib.gdb.debug) in order to enable GDB Python API access. Pwntools will then connect to GDB using RPyC library: [https://rpyc.readthedocs.io/en/latest/](https://rpyc.readthedocs.io/en/latest/).

At the moment this is an experimental feature with the following limitations:

- Only Python 3 is supported.

  Well, technically that’s not quite true. The real limitation is that your GDB’s Python interpreter major version should be the same as that of Pwntools. However, most GDBs use Python 3 nowadays.

  Different minor versions are allowed as long as no incompatible values are sent in either direction. See [https://rpyc.readthedocs.io/en/latest/install.html#cross-interpreter-compatibility](https://rpyc.readthedocs.io/en/latest/install.html#cross-interpreter-compatibility) for more information.

  Use

  ```
  $ gdb -batch -ex 'python import sys; print(sys.version)'
  ```

  in order to check your GDB’s Python version.

- If your GDB uses a different Python interpreter than Pwntools (for example, because you run Pwntools out of a virtualenv), you should install `rpyc` package into its `sys.path`. Use

  ```
  $ gdb -batch -ex 'python import rpyc'
  ```

  in order to check whether this is necessary.

- Only local processes are supported.

- It is not possible to tell whether `gdb.execute('continue')` will be executed synchronously or asynchronously (in gdbscripts it is always synchronous). Therefore it is recommended to use either the explicitly synchronous [`pwnlib.gdb.Gdb.continue_and_wait()`](#pwnlib.gdb.Gdb.continue_and_wait) or the explicitly asynchronous [`pwnlib.gdb.Gdb.continue_nowait()`](#pwnlib.gdb.Gdb.continue_nowait) instead.

## Tips and Troubleshooting

### Kernel Yama ptrace_scope

The Linux kernel v3.4 introduced a security mechanism called `ptrace_scope`, which is intended to prevent processes from debugging eachother unless there is a direct parent-child relationship.

This causes some issues with the normal Pwntools workflow, since the process hierarchy looks like this:

```
python ---> target
       `--> gdb
```

Note that `python` is the parent of `target`, not `gdb`.

In order to avoid this being a problem, Pwntools uses the function `prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY)`. This disables Yama for any processes launched by Pwntools via [`process`](https://docs.pwntools.com/en/stable/tubes/processes.html#pwnlib.tubes.process.process) or via [`ssh.process()`](https://docs.pwntools.com/en/stable/tubes/ssh.html#pwnlib.tubes.ssh.ssh.process).

Older versions of Pwntools did not perform the `prctl` step, and required that the Yama security feature was disabled systemwide, which requires `root` access.

#### Member Documentation

## `class pwnlib.gdb.Breakpoint(conn, *args, **kwargs)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L770-L822)

Mirror of `gdb.Breakpoint` class.

See [https://sourceware.org/gdb/onlinedocs/gdb/Breakpoints-In-Python.html](https://sourceware.org/gdb/onlinedocs/gdb/Breakpoints-In-Python.html) for more information.

Do not create instances of this class directly.

Use `pwnlib.gdb.Gdb.Breakpoint` instead.

### `__getattr__(item)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L790-L803)

Return attributes of the real breakpoint.

### `__weakref__` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py)

list of weak references to the object

## `pwnlib.gdb._execve_script(argv, executable, env, ssh) → str` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L249-L282)

Returns the filename of a python script that calls execve the specified program with the specified arguments. This script is suitable to call with gdbservers `--wrapper` option, so we have more control over the environment of the debugged process.

**Parameters:**

- **argv** ([*list*](https://docs.python.org/3/builtins/stdtypes.html#list)) – List of arguments to pass to the program
- **executable** ([*bytes*](https://docs.python.org/3/builtins/stdtypes.html#bytes)) – Path to the program to run
- **env** ([*dict*](https://docs.python.org/3/builtins/stdtypes.html#dict)) – Environment variables to pass to the program
- **ssh** ([*ssh*](https://docs.pwntools.com/en/stable/tubes/ssh.html#pwnlib.tubes.ssh.ssh)) – SSH connection to use if we are debugging a remote process

**Returns:** The filename of the created script.

## `pwnlib.gdb.binary() → str` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L737-L768)

**Returns:** *str* – Path to the appropriate `gdb` binary to use.

**Example**

``` python
>>> gdb.binary()
'/usr/bin/gdb'
```

## `pwnlib.gdb.corefile(process)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L1490-L1552)

Drops a core file for a running local process.

> [!NOTE]
> You should use [`process.corefile()`](https://docs.pwntools.com/en/stable/tubes/processes.html#pwnlib.tubes.process.process.corefile) instead of using this method directly.

**Parameters:** **process** – Process to dump

**Returns:** `Core` – The generated core file

**Example**

``` python
>>> io = process('bash')
>>> core = gdb.corefile(io)
>>> core.exe.name
'.../bin/bash'
```

## `pwnlib.gdb.debug(args, gdbscript=None, gdb_args=None, exe=None, ssh=None, env=None, port=0, gdbserver_args=None, sysroot=None, api=False, **kwargs)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L420-L723)

Launch a GDB server with the specified command line, and launches GDB to attach to it.

**Parameters:**

- **args** ([*list*](https://docs.python.org/3/builtins/stdtypes.html#list)) – Arguments to the process, similar to [`process`](https://docs.pwntools.com/en/stable/tubes/processes.html#pwnlib.tubes.process.process).
- **gdbscript** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – GDB script to run.
- **gdb_args** ([*list*](https://docs.python.org/3/builtins/stdtypes.html#list)) – List of additional arguments to pass to GDB.
- **exe** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the executable on disk
- **env** ([*dict*](https://docs.python.org/3/builtins/stdtypes.html#dict)) – Environment to start the binary in
- **ssh** ([`ssh`](https://docs.pwntools.com/en/stable/tubes/ssh.html#pwnlib.tubes.ssh.ssh)) – Remote ssh session to use to launch the process.
- **port** ([*int*](https://docs.python.org/3/builtins/functions.html#int)) – Gdb port to use, default: random
- **gdbserver_args** ([*list*](https://docs.python.org/3/builtins/stdtypes.html#list)) – List of additional arguments to pass to gdbserver
- **sysroot** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Set an alternate system root. The system root is used to load absolute shared library symbol files. This is useful to instruct gdb to load a local version of binaries/libraries instead of downloading them from the gdbserver, which is faster
- **api** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool)) – Enable access to GDB Python API.

**Returns:** [`process`](https://docs.pwntools.com/en/stable/tubes/processes.html#pwnlib.tubes.process.process) or [`ssh_channel`](https://docs.pwntools.com/en/stable/tubes/ssh.html#pwnlib.tubes.ssh.ssh_channel) – A tube connected to the target process. When `api=True`, `gdb` member of the returned object contains a [`Gdb`](#pwnlib.gdb.Gdb) instance.

**Notes**

The debugger is attached automatically, and you can debug everything from the very beginning. This requires that both `gdb` and `gdbserver` are installed on your machine.

When GDB opens via [`debug()`](#pwnlib.gdb.debug), it will initially be stopped on the very first instruction of the dynamic linker (`ld.so`) for dynamically-linked binaries.

Only the target binary and the linker will be loaded in memory, so you cannot set breakpoints on shared library routines like `malloc` since `libc.so` has not even been loaded yet.

There are several ways to handle this:

1.  **Set a breakpoint on the executable’s entry point (generally, `_start`)**
    - This is only invoked after all of the required shared libraries are loaded.
    - You can generally get the address via the GDB command `info file`.
2.  **Use pending breakpoints via `set breakpoint pending on`**
    - This has the side-effect of setting breakpoints for **every** function which matches the name. For `malloc`, this will generally set a breakpoint in the executable’s PLT, in the linker’s internal `malloc`, and eventaully in `libc`’s malloc.
3.  **Wait for libraries to be loaded with `set stop-on-solib-event 1`**
    - There is no way to stop on any specific library being loaded, and sometimes multiple libraries are loaded and only a single breakpoint is issued.
    - Generally, you just add a few `continue` commands until things are set up the way you want it to be.

**Examples**

Create a new process, and stop it at ‘main’

``` python
>>> io = gdb.debug('bash', '''
... break main
... continue
... ''')
```

Send a command to Bash

``` python
>>> io.sendline(b"echo hello")
>>> io.recvline()
b'hello\n'
```

Using SSH:

> You can use [`debug()`](#pwnlib.gdb.debug) to spawn new processes on remote machines as well, by using the `ssh=` keyword to pass in your [`ssh`](https://docs.pwntools.com/en/stable/tubes/ssh.html#pwnlib.tubes.ssh.ssh) instance.
>
> Connect to the SSH server and start a process on the server
>
> ``` python
> >>> shell = ssh('travis', 'example.pwnme', password='demopass')
> >>> io = gdb.debug(['whoami'],
> ...                 ssh = shell,
> ...                 gdbscript = '''
> ... break main
> ... continue
> ... ''')
> ```

## `pwnlib.gdb.find_module_addresses(binary, ssh=None, ulimit=False)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L1366-L1488)

Cheat to find modules by using GDB.

We can’t use `/proc/$pid/map` since some servers forbid it. This breaks `info proc` in GDB, but `info sharedlibrary` still works. Additionally, `info sharedlibrary` works on FreeBSD, which may not have procfs enabled or accessible.

The output looks like this:

```
info proc mapping
process 13961
warning: unable to open /proc file '/proc/13961/maps'

info sharedlibrary
From        To          Syms Read   Shared Object Library
0xf7fdc820  0xf7ff505f  Yes (*)     /lib/ld-linux.so.2
0xf7fbb650  0xf7fc79f8  Yes         /lib32/libpthread.so.0
0xf7e26f10  0xf7f5b51c  Yes (*)     /lib32/libc.so.6
(*): Shared library is missing debugging information.
```

Note that the raw addresses provided by `info sharedlibrary` are actually the address of the `.text` segment, not the image base address.

This routine automates the entire process of:

1.  Downloading the binaries from the remote server
2.  Scraping GDB for the information
3.  Loading each library into an ELF
4.  Fixing up the base address vs. the `.text` segment address

**Parameters:**

- **binary** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the binary on the remote server
- **ssh** (*pwnlib.tubes.tube*) – SSH connection through which to load the libraries. If left as `None`, will use a [`pwnlib.tubes.process.process`](https://docs.pwntools.com/en/stable/tubes/processes.html#pwnlib.tubes.process.process).
- **ulimit** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool)) – Set to `True` to run “ulimit -s unlimited” before GDB.

**Returns:** A list of pwnlib.elf.ELF objects, with correct base addresses.

Example:

``` python
>>> with context.local(log_level=9999):
...     shell =  ssh(host='example.pwnme', user='travis', password='demopass')
...     bash_libs = gdb.find_module_addresses('/bin/bash', shell)
>>> os.path.basename(bash_libs[0].path)
'libc.so.6'
>>> hex(bash_libs[0].symbols['system'])
'0x7ffff7634660'
```

## `pwnlib.gdb.version(program='gdb')` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/gdb.py#L1554-L1578)

Gets the current GDB version.

> [!NOTE]
> Requires that GDB version meets the following format:
>
> `GNU gdb (GDB) 7.12`

**Returns:** *tuple* – A tuple containing the version numbers

**Example**

``` python
>>> (7,0) <= gdb.version() <= (19,0)
True
```
