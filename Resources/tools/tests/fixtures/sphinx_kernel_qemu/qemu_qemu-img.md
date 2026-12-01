# QEMU disk image utility

## Synopsis

**qemu-img** [*standard options*] *command* [*command options*]

## Description

qemu-img allows you to create, convert and modify images offline. It can handle all image formats supported by QEMU.

**Warning:** Never use qemu-img to modify images in use by a running virtual machine or any other process; this may destroy the image. Also, be aware that querying an image that is being modified by another process may encounter inconsistent state.

## Options

Standard options:

### `-h, --help`

Display this help and exit

### `-V, --version`

Display version information and exit

### `-T, --trace [[enable=]PATTERN][,events=FILE][,file=FILE]`

Specify tracing options.

`[enable=]PATTERN`

> Immediately enable events matching *PATTERN* (either event name or a globbing pattern). This option is only available if QEMU has been compiled with the `simple`, `log` or `ftrace` tracing backend. To specify multiple events or patterns, specify the `-trace` option multiple times.
>
> Use `-trace help` to print a list of names of trace points.

`events=FILE`

> Immediately enable events listed in *FILE*. The file must contain one event name (as listed in the `trace-events-all` file) per line; globbing patterns are accepted too. This option is only available if QEMU has been compiled with the `simple`, `log` or `ftrace` tracing backend.

`file=FILE`

> Log output traces to *FILE*. This option is only available if QEMU has been compiled with the `simple` tracing backend.
