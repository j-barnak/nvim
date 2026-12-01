# `os` — Miscellaneous operating system interfaces

## File Descriptor Operations

These functions operate on I/O streams referenced using file descriptors.

File descriptors are small integers corresponding to a file that has been opened by the current process. For example, standard input is usually file descriptor 0, standard output is 1, and standard error is 2. Further files opened by a process will then be assigned 3, 4, 5, and so forth. The name “file descriptor” is slightly deceptive; on Unix platforms, sockets and pipes are also referenced by file descriptors.

### `os.close(fd)`

Close file descriptor *fd*.

> [!NOTE]
> This function is intended for low-level I/O and must be applied to a file descriptor as returned by [`os.open()`](#os.open) or [`pipe()`](#os.pipe). To close a “file object” returned by the built-in function [`open()`](../builtins/functions.md#open) or by [`popen()`](#os.popen) or [`fdopen()`](#os.fdopen), use its [`close()`](io.md#io.IOBase.close) method.

### `os.copy_file_range(src, dst, count, offset_src=None, offset_dst=None)`

Copy *count* bytes from file descriptor *src*, starting from offset *offset_src*, to file descriptor *dst*, starting from offset *offset_dst*. If *offset_src* is `None`, then *src* is read from the current position; respectively for *offset_dst*.

In Linux kernel older than 5.3, the files pointed to by *src* and *dst* must reside in the same filesystem, otherwise an [`OSError`](../builtins/exceptions.md#OSError) is raised with [`errno`](../builtins/exceptions.md#OSError.errno) set to [`errno.EXDEV`](errno.md#errno.EXDEV).

This copy is done without the additional cost of transferring data from the kernel to user space and then back into the kernel. Additionally, some filesystems could implement extra optimizations, such as the use of reflinks (i.e., two or more inodes that share pointers to the same copy-on-write disk blocks; supported file systems include btrfs and XFS) and server-side copy (in the case of NFS).

The function copies bytes between two file descriptors. Text options, like the encoding and the line ending, are ignored.

The return value is the amount of bytes copied. This could be less than the amount requested.

> [!NOTE]
> On Linux, `os.copy_file_range()` should not be used for copying a range of a pseudo file from a special filesystem like procfs and sysfs. It will always copy no bytes and return 0 as if the file was empty because of a known Linux kernel issue.

[Availability](intro.md#availability): Linux >= 4.5 with glibc >= 2.27.

> **Added in version 3.8.**

### `os.dup2(fd, fd2, inheritable=True)`

Duplicate file descriptor *fd* to *fd2*, closing the latter first if necessary. Return *fd2*. The new file descriptor is [inheritable](#fd-inheritance) by default or non-inheritable if *inheritable* is `False`.

[Availability](intro.md#availability): not WASI.

> **Changed in version 3.4:** Add the optional *inheritable* parameter.

> **Changed in version 3.7:** Return *fd2* on success. Previously, `None` was always returned.

### `os.fchmod(fd, mode)`

Change the mode of the file given by *fd* to the numeric *mode*. See the docs for [`chmod()`](#os.chmod) for possible values of *mode*. As of Python 3.3, this is equivalent to `os.chmod(fd, mode)`.

Raises an [auditing event](sys.md#auditing) `os.chmod` with arguments `path`, `mode`, `dir_fd`.

[Availability](intro.md#availability): Unix, Windows.

The function is limited on WASI, see [WebAssembly platforms](intro.md#wasm-availability) for more information.

> **Changed in version 3.13:** Added support on Windows.

### `os.SEEK_SET`

### `os.SEEK_CUR`

### `os.SEEK_END`

Parameters to the [`lseek()`](#os.lseek) function and the [`seek()`](io.md#io.IOBase.seek) method on [file-like objects](../glossary.md#term-file-object), for whence to adjust the file position indicator.

- **[`SEEK_SET`](#os.SEEK_SET)**

  Adjust the file position relative to the beginning of the file.

- **[`SEEK_CUR`](#os.SEEK_CUR)**

  Adjust the file position relative to the current file position.

- **[`SEEK_END`](#os.SEEK_END)**

  Adjust the file position relative to the end of the file.

Their values are 0, 1, and 2, respectively.

### `os.RWF_HIPRI`

High priority read/write. Allows block-based filesystems to use polling of the device, which provides lower latency, but may use additional resources.

Currently, on Linux, this feature is usable only on a file descriptor opened using the [`O_DIRECT`](#os.O_DIRECT) flag.

[Availability](intro.md#availability): Linux >= 4.6.

> **Added in version 3.7.**

### `os.sendfile(out_fd, in_fd, offset, count)`

### `os.sendfile(out_fd, in_fd, offset, count, headers=(), trailers=(), flags=0)`

Copy *count* bytes from file descriptor *in_fd* to file descriptor *out_fd* starting at *offset*. Return the number of bytes sent. When EOF is reached return `0`.

The first function notation is supported by all platforms that define `sendfile()`.

On Linux, if *offset* is given as `None`, the bytes are read from the current position of *in_fd* and the position of *in_fd* is updated.

The second case may be used on macOS and FreeBSD where *headers* and *trailers* are arbitrary sequences of buffers that are written before and after the data from *in_fd* is written. It returns the same as the first case.

On macOS and FreeBSD, a value of `0` for *count* specifies to send until the end of *in_fd* is reached.

All platforms support sockets as *out_fd* file descriptor, and some platforms allow other types (e.g. regular file, pipe) as well.

Cross-platform applications should not use *headers*, *trailers* and *flags* arguments.

[Availability](intro.md#availability): Unix, not WASI.

> [!NOTE]
> For a higher-level wrapper of `sendfile()`, see [`socket.socket.sendfile()`](socket.md#socket.socket.sendfile).

> **Added in version 3.3.**

> **Changed in version 3.9:** Parameters *out* and *in* was renamed to *out_fd* and *in_fd*.
