# Vhost-user Protocol

## Backend program conventions

vhost-user back-ends can provide various devices & services and may need to be configured manually depending on the use case. However, it is a good idea to follow the conventions listed here when possible. Users, QEMU or libvirt, can then rely on some common behaviour to avoid heterogeneous configuration and management of the back-end programs and facilitate interoperability.

Each back-end installed on a host system should come with at least one JSON file that conforms to the vhost-user.json schema. Each file informs the management applications about the back-end type, and binary location. In addition, it defines rules for management apps for picking the highest priority back-end when multiple match the search criteria (see `@VhostUserBackend` documentation in the schema file).

If the back-end is not capable of enabling a requested feature on the host (such as 3D acceleration with virgl), or the initialization failed, the back-end should fail to start early and exit with a status != 0. It may also print a message to stderr for further details.

The back-end program must not daemonize itself, but it may be daemonized by the management layer. It may also have a restricted access to the system.

File descriptors 0, 1 and 2 will exist, and have regular stdin/stdout/stderr usage (they may have been redirected to /dev/null by the management layer, or to a log handler).

The back-end program must end (as quickly and cleanly as possible) when the SIGTERM signal is received. Eventually, it may receive SIGKILL by the management layer after a few seconds.

The following command line options have an expected behaviour. They are mandatory, unless explicitly said differently:

- **`--socket-path=PATH`**

  This option specify the location of the vhost-user Unix domain socket. It is incompatible with --fd.

- **`--fd=FDNUM`**

  When this argument is given, the back-end program is started with the vhost-user socket as file descriptor FDNUM. It is incompatible with --socket-path.

- **`--print-capabilities`**

  Output to stdout the back-end capabilities in JSON format, and then exit successfully. Other options and arguments should be ignored, and the back-end program should not perform its normal function. The capabilities can be reported dynamically depending on the host capabilities.

The JSON output is described in the `vhost-user.json` schema, by `` `@VHostUserBackendCapabilities ``. Example:

``` json
{
  "type": "foo",
  "features": [
    "feature-a",
    "feature-b"
  ]
}
```

### vhost-user-input

Command line options:

- **`--evdev-path=PATH`**

  Specify the linux input device.

  (optional)

- **`--no-grab`**

  Do no request exclusive access to the input device.

  (optional)

### vhost-user-gpu

Command line options:

- **`--render-node=PATH`**

  Specify the GPU DRM render node.

  (optional)

- **`--virgl`**

  Enable virgl rendering support.

  (optional)

### vhost-user-blk

Command line options:

- **`--blk-file=PATH`**

  Specify block device or file path.

  (optional)

- **`--read-only`**

  Enable read-only.

  (optional)
