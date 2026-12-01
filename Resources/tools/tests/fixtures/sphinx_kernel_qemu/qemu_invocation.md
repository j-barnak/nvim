# Invocation

```
qemu-system-x86_64 [options] [disk_image]
```

disk_image is a raw hard disk image for IDE hard disk 0. Some targets do not need a disk image.

When dealing with options parameters as arbitrary strings containing commas, such as in “file=my,file” and “string=a,b”, it’s necessary to double the commas. For instance,”-fw_cfg name=z,string=a,,b” will be parsed as “-fw_cfg name=z,string=a,b”.

## Standard options

### `-h`

Display help and exit

### `-version`

Display version information and exit

### `-device driver[,prop=value[,...]]`

Add device driver. prop=value sets driver properties. Valid properties depend on the driver. To get help on possible drivers and properties, use `-device help` and `-device driver,help`.

Some drivers are:

### `-name name`

Sets the name of the guest. This name will be displayed in the SDL window caption. The name will also be used for the VNC server. Also optionally set the top visible process name in Linux. Naming of individual threads can also be enabled on Linux to aid debugging.

## Block device options

### `-hda file`

### `-hdb file`

### `-hdc file`

### `-hdd file`

Use file as hard disk 0, 1, 2 or 3 image on the default bus of the emulated machine (this is for example the IDE bus on most x86 machines, but it can also be SCSI, virtio or something else on other target architectures). See also the [Disk Images](https://www.qemu.org/docs/master/system/images.html#disk-images) chapter in the System Emulation Users Guide.

## Display options

### `-nographic`

Normally, if QEMU is compiled with graphical window support, it displays output such as guest graphics, guest console, and the QEMU monitor in a window. With this option, you can totally disable graphical output so that QEMU is a simple command line application. The emulated serial port is redirected on the console and muxed with the monitor (unless redirected elsewhere explicitly). Therefore, you can still use QEMU to debug a Linux kernel with a serial console. Use C-a h for help on switching between the console and monitor.

## Debug/Expert options

### `-S`

Do not start CPU at startup (you must type ‘c’ in the monitor).

### `-enable-kvm`

Enable KVM full virtualization support. This option is only available if KVM support is enabled when compiling.

### `-trace [[enable=]pattern][,events=file][,file=file]`

Specify tracing options.

`[enable=]PATTERN`

> Immediately enable events matching *PATTERN* (either event name or a globbing pattern). This option is only available if QEMU has been compiled with the `simple`, `log` or `ftrace` tracing backend. To specify multiple events or patterns, specify the `-trace` option multiple times.
>
> Use `-trace help` to print a list of names of trace points.

`events=FILE`

> Immediately enable events listed in *FILE*. The file must contain one event name (as listed in the `trace-events-all` file) per line; globbing patterns are accepted too. This option is only available if QEMU has been compiled with the `simple`, `log` or `ftrace` tracing backend.

`file=FILE`

> Log output traces to *FILE*. This option is only available if QEMU has been compiled with the `simple` tracing backend.
