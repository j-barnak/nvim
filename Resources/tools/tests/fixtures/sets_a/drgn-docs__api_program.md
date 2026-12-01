# API Reference

## Programs

### `class drgn.Program`

A `Program` represents a crashed or running program. It can be used to lookup type definitions, access variables, and read arbitrary memory.

The main functionality of a `Program` is looking up objects (i.e., variables, constants, or functions). This is usually done with the [`[]`](#drgn.Program.__getitem__) operator.

#### `Program(platform: Optional[Platform] = None, *, vmcoreinfo: Union[bytes, str, None] = None)`

Create a `Program` with no target program. It is usually more convenient to use one of the [Program Constructors](#api-program-constructors).

**Parameters:**

- **platform** – The platform of the program, or `None` if it should be determined automatically when a core dump or symbol file is added.
- **vmcoreinfo** – Optionally provide the `VMCOREINFO` note data for Linux kernel core dumps, which will override any detected data. When not provided or `None`, automatically detect the info.

#### `flags: ProgramFlags`

Flags which apply to this program.

#### `platform: Optional[Platform]`

Platform that this program runs on, or `None` if it has not been determined yet.

#### `add_type_finder(fn: Callable[[TypeKind, str, Optional[str]], Optional[Type]]) → None`

Deprecated method to register and enable a callback for finding types in the program.

> **Deprecated since version 0.0.27:** Use [`register_type_finder()`](#drgn.Program.register_type_finder) instead.

The differences from [`register_type_finder()`](#drgn.Program.register_type_finder) are:

1.  *fn* is not passed *prog*.
2.  *fn* is passed a [`TypeKind`](#drgn.TypeKind) instead of a [`TypeKindSet`](#drgn.TypeKindSet). If multiple kinds are being searched for, *fn* will be called multiple times.
3.  A name for the finder is generated from *fn*.
4.  The finder is always enabled before any existing finders.

#### `add_object_finder(fn: Callable[[Program, str, FindObjectFlags, Optional[str]], Optional[Object]]) → None`

Deprecated method to register and enable a callback for finding objects in the program.

> **Deprecated since version 0.0.27:** Use [`register_object_finder()`](#drgn.Program.register_object_finder) instead.

The differences from [`register_object_finder()`](#drgn.Program.register_object_finder) are:

1.  A name for the finder is generated from *fn*.
2.  The finder is always enabled before any existing finders.

#### `set_qemu_qmp(address: Union[str, int]) → None`

Set the program to a QEMU guest over the QEMU Machine Protocol (QMP).

This does not load any debugging symbols; see [`load_default_debug_info()`](#drgn.Program.load_default_debug_info).

> [!TIP]
> Prefer using a Unix domain socket (e.g., run QEMU with `-qmp unix:/path/to/sock,server=on,wait=off`). When connected over a Unix domain socket, drgn can read memory much faster (as long as it has `PTRACE_MODE_ATTACH_REALCREDS` access to the QEMU process).
>
> When connected over a Unix domain socket, drgn can also automatically identify Linux kernel guests, provided that you also:
>
> 1.  Use a Linux kernel version >= 4.17 in the guest.
> 2.  Run QEMU with `-device vmcoreinfo`.
> 3.  Set `CONFIG_KEXEC=y` and `CONFIG_FW_CFG_SYSFS=y` in the guest kernel’s configuration. (Alternatively, you can use `CONFIG_FW_CFG_SYSFS=m` and ensure that the `qemu_fw_cfg` kernel module is loaded.)
>
> Otherwise, you may need to pass *vmcoreinfo* explicitly to [`Program()`](#drgn.Program).

**Parameters:**

**address** –

QMP socket address or file descriptor. If the address is in the format `host:port`, where `host` is a hostname, IP address, or empty (for localhost) and `port` is a valid port number (decimal integer 1-65535), then it is interpreted as a TCP address. Otherwise, it is interpreted as a Unix domain socket path.

Note that hostnames may not begin with `/` or `.`, so a Unix domain socket path containing `:` may be prefixed with one of those to disambiguate it.
