# NAME

podman-run - Run a command in a new container

# SYNOPSIS

**podman run** [*options*] *image* [*command* [*arg* …]]

**podman container run** [*options*] *image* [*command* [*arg* …]]

# OPTIONS

## **--cpu-shares**, **-c**=*shares*

CPU shares (relative weight).

By default, all containers get the same proportion of CPU cycles. This proportion can be modified by changing the container’s CPU share weighting relative to the combined weight of all the running containers. Default weight is **1024**.

The proportion only applies when CPU-intensive processes are running. When tasks in one container are idle, other containers can use the left-over CPU time. The actual amount of CPU time varies depending on the number of containers running on the system.

For example, consider three containers, one has a cpu-share of 1024 and two others have a cpu-share setting of 512. When processes in all three containers attempt to use 100% of CPU, the first container receives 50% of the total CPU time. If a fourth container is added with a cpu-share of 1024, the first container only gets 33% of the CPU. The remaining containers receive 16.5%, 16.5% and 33% of the CPU.

On a multi-core system, the shares of CPU time are distributed over all CPU cores. Even if a container is limited to less than 100% of CPU time, it can use 100% of each individual CPU core.

For example, consider a system with more than three cores. If the container *C0* is started with **--cpu-shares=512** running one process, and another container *C1* with **--cpu-shares=1024** running two processes, this can result in the following division of CPU shares:

| PID | container | CPU | CPU share    |
|-----|-----------|-----|--------------|
| 100 | C0        | 0   | 100% of CPU0 |
| 101 | C1        | 1   | 100% of CPU1 |
| 102 | C1        | 2   | 100% of CPU2 |

On some systems, changing the resource limits may not be allowed for non-root users. For more details, see https://github.com/containers/podman/blob/main/troubleshooting.md#26-running-containers-with-resource-limits-fails-with-a-permissions-error

This option is not supported on cgroups V1 rootless systems.

## **--mount**=*type=TYPE,TYPE-SPECIFIC-OPTION[,…]*

Attach a filesystem mount to the container.

Currently supported mount TYPEs are **artifact**, **bind**, **devpts**, **glob**, **image**, **ramfs**, **tmpfs** and **volume**.

Options common to all mount types:

When source globs are specified without the destination directory, the files and directories are mounted with their complete path within the container. When the destination is specified, the files and directories matching the glob on the base file name on the destination directory are mounted. The option `type=glob,src=/foo*,destination=/tmp/bar` tells container engines to mount host files matching /foo* to the /tmp/bar/ directory in the container.

Options specific to type=**artifact**:

The *src* argument contains the name of the artifact, which must already exist locally. The *dst* argument contains the target path, if the path in the container is a directory the blob title (`org.opencontainers.image.title` annotation) will be used as filename and joined to the path. If the annotation does not exist the digest will be used as filename instead. This results in all blobs of the artifact mounted into the container at the given path.

However, if the *dst* path is an existing file in the container, then the blob will be mounted directly on it. This only works when the artifact contains a single blob or when either *digest* or *title* are specified.

If the *dst* path does not already exist in the container then if the artifact contains a single blob it behaves like existing file case and mounts directly to that path. If the artifact has more than one blob it works like the existing directory case and mounts each blob as file within the *dst* path.

Options specific to type=**volume**:

Options specific to type=**image**:

Options specific to **bind** and **glob**:

- *ro*, *readonly*: *true* or *false* (default if unspecified: *false*).
- *bind-propagation*: *shared*, *slave*, *private*, *unbindable*, *rshared*, *rslave*, *runbindable*, or **rprivate** (default).[[1]](#Footnote1) See also mount(2).

## **--read-only-tmpfs**

When running --read-only containers, mount a read-write tmpfs on */dev*, */dev/shm*, */run*, */tmp*, and */var/tmp*. The default is **true**.

| --read-only | --read-only-tmpfs | /   | /run, /tmp, /var/tmp |
|-------------|-------------------|-----|----------------------|
| true        | true              | r/o | r/w                  |
| true        | false             | r/o | r/o                  |
| false       | false             | r/w | r/w                  |
| false       | true              | r/w | r/w                  |

When **--read-only=true** and **--read-only-tmpfs=true** additional tmpfs are mounted on the /tmp, /run, and /var/tmp directories.

When **--read-only=true** and **--read-only-tmpfs=false** /dev and /dev/shm are marked Read/Only and no tmpfs are mounted on /tmp, /run and /var/tmp. The directories are exposed from the underlying image, meaning they are read-only by default. This makes the container totally read-only. No writable directories exist within the container. In this mode writable directories need to be added via external volumes or mounts.

By default, when **--read-only=false** , the /dev and /dev/shm are read/write, and the /tmp, /run, and /var/tmp are read/write directories from the container image.

## **--ulimit**=*option*

Ulimit options. Sets the ulimit values inside the container.

--ulimit with a soft and hard limit in the format =[:]. For example:

$ podman run --ulimit nofile=1024:1024 --rm ubi9 ulimit -n 1024

Here is the list of the different resources and the limits’ units:

| Type | Unit of the value given to --ulimit |
|----|----|
| core, fsize | bytes |
| data, memlock, rss, stack | bytes |
| msgqueue | bytes |
| rttime | microseconds |
| cpu | seconds |
| locks, nice, nofile, nproc, rtprio, sigpending | count |

For example, a locked memory limit given in bytes is reported in kbytes:

$ podman run --ulimit memlock=4096 --rm ubi9 ulimit -l 4

Unit suffixes such as *k* or *m* are not accepted.

Set -1 for the soft or hard limit to set the limit to the maximum limit of the current process. In rootful mode this is often unlimited.

If nofile is unset, a default value of 1048576 will be used, unless overridden in containers.conf(5). However, if the default value exceeds the hard limit for the current rootless user, the current hard limit will be applied instead.

Use **host** to copy the current configuration from the host.

Don’t use nproc with the ulimit flag as Linux uses nproc to set the maximum number of processes available to a user, not to a container.

Use the --pids-limit option to modify the cgroup control to limit the number of processes within a container.

# Exit Status

The exit code from **podman run** gives information about why the container failed to run or why it exited. When **podman run** exits with a non-zero code, the exit codes follow the **chroot**(1) standard, see below:

**125** The error is with Podman itself

```
$ podman run --foo busybox; echo $?
Error: unknown flag: --foo
125
```

**126** The *contained command* cannot be invoked

```
$ podman run busybox /etc; echo $?
Error: container_linux.go:346: starting container process caused "exec: \"/etc\": permission denied": OCI runtime error
126
```

**127** The *contained command* cannot be found

```
$ podman run busybox foo; echo $?
Error: container_linux.go:346: starting container process caused "exec: \"foo\": executable file not found in $PATH": OCI runtime error
127
```

**Exit code** *contained command* exit code

```
$ podman run busybox /bin/sh -c 'exit 3'; echo $?
3
```

# SEE ALSO

**[podman(1)](https://docs.podman.io/en/latest/markdown/podman.1.html)**, **[podman-save(1)](https://docs.podman.io/en/latest/markdown/podman-save.1.html)**, **[podman-ps(1)](https://docs.podman.io/en/latest/markdown/podman-ps.1.html)**, **[podman-attach(1)](https://docs.podman.io/en/latest/markdown/podman-attach.1.html)**, **[podman-pod-create(1)](https://docs.podman.io/en/latest/markdown/podman-pod-create.1.html)**, **[podman-port(1)](https://docs.podman.io/en/latest/markdown/podman-port.1.html)**, **[podman-start(1)](https://docs.podman.io/en/latest/markdown/podman-start.1.html)**, **[podman-kill(1)](https://docs.podman.io/en/latest/markdown/podman-kill.1.html)**, **[podman-stop(1)](https://docs.podman.io/en/latest/markdown/podman-stop.1.html)**, **[podman-generate-systemd(1)](https://docs.podman.io/en/latest/markdown/podman-generate-systemd.1.html)**, **[podman-rm(1)](https://docs.podman.io/en/latest/markdown/podman-rm.1.html)**, **[subgid(5)](https://www.unix.com/man-page/linux/5/subgid)**, **[subuid(5)](https://www.unix.com/man-page/linux/5/subuid)**, **[containers.conf(5)](https://github.com/containers/container-libs/blob/main/common/docs/containers.conf.5.md)**, **[podman-systemd.unit(5)](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html)**, **[setsebool(8)](https://man7.org/linux/man-pages/man8/setsebool.8.html)**, **[pasta(1)](https://passt.top/builds/latest/web/passt.1.html)**, **[fuse-overlayfs(1)](https://github.com/containers/fuse-overlayfs/blob/main/fuse-overlayfs.1.md)**, **proc(5)**, **[conmon(8)](https://github.com/containers/conmon/blob/main/docs/conmon.8.md)**, **personality(2)**

# FOOTNOTES

1: The Podman project is committed to inclusivity, a core value of open source. The `master` and `slave` mount propagation terminology used here is problematic and divisive, and needs to be changed. However, these terms are currently used within the Linux kernel and must be used as-is at this time. When the kernel maintainers rectify this usage, Podman will follow suit immediately.
