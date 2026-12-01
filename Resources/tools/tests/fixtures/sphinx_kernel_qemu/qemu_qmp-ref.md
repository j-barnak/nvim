# QEMU QMP Reference Manual

## Introduction

This manual describes the commands and events supported by the QEMU Monitor Protocol (QMP).

For locating a particular item, please see the [QMP Index](https://www.qemu.org/docs/master/qapi-qmp-index.html).

The following notation is used in examples:

> [!NOTE] Example:
> ``` qmp
> -> ... text sent by client (commands) ...
> <- ... text sent by server (command responses and events) ...
> ```

Example text is formatted for readability. However, in real protocol usage, its commonly emitted as a single line.

Please refer to the [QEMU Machine Protocol Specification](https://www.qemu.org/docs/master/interop/qmp-spec.html) for the general format of commands, responses, and events.

## QMP errors

### `Enum QapiErrorClass (Since: 1.2)`

QEMU error classes

**Values:**

- **GenericError** – this is used for errors that don’t require a specific error class. This should be the default case for most errors
- **CommandNotFound** – the requested command has not been found
- **DeviceNotActive** – a device has failed to be become active
- **DeviceNotFound** – the requested device has not been found
- **KVMMissingCap** – the requested operation can’t be fulfilled because a required KVM capability is missing

## VM run state

### `Object StatusInfo (Since: 0.14)`

Information about VM run state

**Members:**

- **running** (`boolean`) – true if all VCPUs are runnable, false if not runnable
- **status** ([`RunState`](#enum-QMP-run-state.RunState)) – the virtual machine [`RunState`](#enum-QMP-run-state.RunState)

### `Command query-status (Since: 0.14)`

Query the run status of the VM

**Return:** [`StatusInfo`](#object-QMP-run-state.StatusInfo)

> [!NOTE] Example:
> ``` qmp
> -> { "execute": "query-status" }
> <- { "return": { "running": true,
>                  "status": "running" } }
> ```

### `Event SHUTDOWN (Since: 0.12)`

Emitted when the virtual machine has shut down, indicating that QEMU is about to exit.

**Members:**

- **guest** (`boolean`) – If true, the shutdown was triggered by a guest request (such as a guest-initiated ACPI shutdown request or other hardware-specific action) rather than a host request (such as sending QEMU a SIGINT). (since 2.10)
- **reason** ([`ShutdownCause`](#enum-QMP-run-state.ShutdownCause)) – The [`ShutdownCause`](#enum-QMP-run-state.ShutdownCause) which resulted in the [`SHUTDOWN`](#event-QMP-run-state.SHUTDOWN). (since 4.0)

> [!NOTE]
> If the command-line option `-no-shutdown` has been specified, QEMU will not exit, and a [`STOP`](#event-QMP-run-state.STOP) event will eventually follow the [`SHUTDOWN`](#event-QMP-run-state.SHUTDOWN) event.

> [!NOTE] Example:
> ``` qmp
> <- { "event": "SHUTDOWN",
>      "data": { "guest": true, "reason": "guest-shutdown" },
>      "timestamp": { "seconds": 1267040730, "microseconds": 682951 } }
> ```
