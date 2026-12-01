# 15.1. `os` — Miscellaneous operating system interfaces

## 15.1.3. File Descriptor Operations

These functions operate on I/O streams referenced using file descriptors.

File descriptors are small integers corresponding to a file that has been opened by the current process. For example, standard input is usually file descriptor 0, standard output is 1, and standard error is 2. Further files opened by a process will then be assigned 3, 4, 5, and so forth. The name “file descriptor” is slightly deceptive; on Unix platforms, sockets and pipes are also referenced by file descriptors.

### `os.close(fd)`

Close file descriptor *fd*.

Availability: Unix, Windows.

> [!NOTE]
> This function is intended for low-level I/O and must be applied to a file descriptor as returned by [`os.open()`](#os.open) or [`pipe()`](#os.pipe). To close a “file object” returned by the built-in function [`open()`](functions.md#open) or by [`popen()`](#os.popen) or [`fdopen()`](#os.fdopen), use its [`close()`](io.md#io.IOBase.close) method.

### `os.closerange(fd_low, fd_high)`

Close all file descriptors from *fd_low* (inclusive) to *fd_high* (exclusive), ignoring errors. Equivalent to:

``` python
for fd in xrange(fd_low, fd_high):
    try:
        os.close(fd)
    except OSError:
        pass
```

Availability: Unix, Windows.

> **New in version 2.6.**

### `os.fchmod(fd, mode)`

Change the mode of the file given by *fd* to the numeric *mode*. See the docs for [`chmod()`](#os.chmod) for possible values of *mode*.

Availability: Unix.

> **New in version 2.6.**

### `os.SEEK_SET`

### `os.SEEK_CUR`

### `os.SEEK_END`

Parameters to the [`lseek()`](#os.lseek) function. Their values are 0, 1, and 2, respectively.

Availability: Windows, Unix.

> **New in version 2.5.**

### `os.open(file, flags[, mode])`

Open the file *file* and set various flags according to *flags* and possibly its mode according to *mode*. The default *mode* is `0777` (octal), and the current umask value is first masked out. Return the file descriptor for the newly opened file.

For a description of the flag and mode values, see the C run-time documentation; flag constants (like [`O_RDONLY`](#os.O_RDONLY) and [`O_WRONLY`](#os.O_WRONLY)) are defined in this module too (see [open() flag constants](#open-constants)). In particular, on Windows adding [`O_BINARY`](#os.O_BINARY) is needed to open files in binary mode.

Availability: Unix, Windows.

> [!NOTE]
> This function is intended for low-level I/O. For normal usage, use the built-in function [`open()`](functions.md#open), which returns a “file object” with [`read()`](stdtypes.md#file.read) and [`write()`](stdtypes.md#file.write) methods (and many more). To wrap a file descriptor in a “file object”, use [`fdopen()`](#os.fdopen).

### `os.read(fd, n)`

Read at most *n* bytes from file descriptor *fd*. Return a string containing the bytes read. If the end of the file referred to by *fd* has been reached, an empty string is returned.

Availability: Unix, Windows.

> [!NOTE]
> This function is intended for low-level I/O and must be applied to a file descriptor as returned by [`os.open()`](#os.open) or [`pipe()`](#os.pipe). To read a “file object” returned by the built-in function [`open()`](functions.md#open) or by [`popen()`](#os.popen) or [`fdopen()`](#os.fdopen), or [`sys.stdin`](sys.md#sys.stdin), use its [`read()`](stdtypes.md#file.read) or [`readline()`](stdtypes.md#file.readline) methods.
