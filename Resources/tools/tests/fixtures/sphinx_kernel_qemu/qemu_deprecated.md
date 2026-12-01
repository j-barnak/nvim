# Deprecated features

In general features are intended to be supported indefinitely once introduced into QEMU. In the event that a feature needs to be removed, it will be listed in this section. The feature will remain functional for the release in which it was deprecated and one further release. After these two releases, the feature is liable to be removed. Deprecated features may also generate warnings on the console when QEMU starts up, or if activated via a monitor command, however, this is not a mandatory requirement.

As a special exception to this general timeframe, rather than have an indefinite lifetime, versioned machine types are only intended to be supported for a period of 6 years, equivalent to 18 QEMU releases. All versioned machine types will be automatically marked deprecated after an initial 3 years (9 QEMU releases) has passed, and will then be deleted after a further 3 year period has passed. It is recommended that a deprecated machine type is only used for incoming migrations and restore of saved state, for pre-existing VM deployments. They should be scheduled for updating to a newer machine type during an appropriate service window. Newly deployed VMs should exclusively use a non-deprecated machine type, with use of the most recent version highly recommended. Non-versioned machine types follow the general feature deprecation policy.

What follows is a list of all features currently marked as deprecated.

## System emulator command line arguments

### Short-form boolean options (since 6.0)

Boolean options such as `share=on`/`share=off` could be written in short form as `share` and `noshare`. This is now deprecated and will cause a warning.

### `delay` option for socket character devices (since 6.0)

The replacement for the `nodelay` short-form boolean option is `nodelay=on` rather than `delay=off`.

### Plugin argument passing through `arg=<string>` (since 6.1)

Passing TCG plugins arguments through `arg=` is redundant is makes the command-line less readable, especially when the argument itself consist of a name and a value, e.g. `-plugin plugin_name,arg="arg_name=arg_value"`. Therefore, the usage of `arg` is redundant. Single-word arguments are treated as short-form boolean values, and passed to plugins as `arg_name=on`. However, short-form booleans are deprecated and full explicit `arg_name=on` form is preferred.

### `debug-threads` option for `-name` (since 11.0)

The `debug-threads` option of the `-name` argument is now ignored. Thread naming is unconditionally enabled for all platforms where it is supported.

### `-mon` option (since 11.1)

The `-mon` option was the generic mechanism for creating monitor objects if the convenience `-qmp` or `-monitor` options were not flexible enough. The monitor objects have been converted to QOM, so `-mon mode=readline` is replaced by `-object monitor-hmp` and `-mon mode=control` is replaced by `-object monitor-qmp`. The short convenience options are not deprecated, only `-mon`.

### `script=no` and `downscript=no` for `-netdev tap` (since 11.2)

The special value `"no"` for the `script` and `downscript` parameters of `-netdev tap` disables script execution. This special treatment of `"no"` is deprecated. Use an empty string (`script=` or `downscript=`) to disable script execution instead. In a future version, `"no"` will be treated as a plain file name.

## QEMU Machine Protocol (QMP) commands

### `eject` argument `device` (since 2.8)

Use argument `id` instead.
