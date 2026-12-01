# System Requirements

Before installing Cilium, please ensure that your system meets the minimum requirements below. Most modern Linux distributions already do.

## Summary

When running Cilium using the container image `cilium/cilium`, the host system must meet these requirements:

- [Linux kernel](#linux-kernel) >= 4.9.17
- [Key-Value store](#req-kvstore) etcd >= 3.1.0 or consul >= 0.6.4

When running Cilium as a native process on your host (i.e. **not** running the `cilium/cilium` container image) these additional requirements must be met:

- [clang+LLVM](https://llvm.org) >=5.0 (Recommended: >=7.0)
- [iproute2](https://www.kernel.org/pub/linux/utils/net/iproute2/) with BPF templating patches [[1]](#iproute2-foot)

| Requirement | Minimum Version | In cilium container |
|----|----|----|
| [Linux kernel](#linux-kernel) | >= 4.9.17 | no |
| Key-Value store (etcd) | >= 3.1.0 | no |
| Key-Value store (consul) | >= 0.6.4 | no |
| clang+LLVM | >= 5.0.0 | yes |
| iproute2 | >= 5.0.0 [[1]](#iproute2-foot) | yes |

[[1](#id1)] Requires support for BPF templating as documented [below](#iproute2-requirements).

## Linux Kernel

Cilium leverages and builds on the kernel BPF functionality as well as various subsystems which integrate with BPF. Therefore, host systems are required to run Linux kernel version 4.8.0 or later to run a Cilium agent. More recent kernels may provide additional BPF functionality that Cilium will automatically detect and use on agent start.

In order for the BPF feature to be enabled properly, the following kernel configuration options must be enabled. This is typically the case with distribution kernels. When an option can be built as a module or statically linked, either choice is valid.

```
CONFIG_BPF=y
CONFIG_BPF_SYSCALL=y
CONFIG_NET_CLS_BPF=y
CONFIG_BPF_JIT=y
CONFIG_NET_CLS_ACT=y
CONFIG_NET_SCH_INGRESS=y
CONFIG_CRYPTO_SHA1=y
CONFIG_CRYPTO_USER_API_HASH=y
```

> [!NOTE]
> Users running Linux 4.10 or earlier with Cilium CIDR policies may face [Restrictions on unique prefix lengths for CIDR policy rules](https://docs.cilium.io/en/v1.5/install/upgrade/#cidr-limitations).

## iproute2

> [!NOTE]
> iproute2 is only needed if you run `cilium-agent` directly on the host machine. iproute2 is included in the `cilium/cilium` container image.

[iproute2](https://www.kernel.org/pub/linux/utils/net/iproute2/) is a low level tool used to configure various networking related subsystems of the Linux kernel. Cilium uses iproute2 to configure networking and `tc`, which is part of iproute2, to load BPF programs into the kernel.

The version of iproute2 must include the BPF templating patches. See the links in the table below for documentation on how to install the correct version of iproute2 for your distribution.

| Distribution | Link |
|----|----|
| Binary (OpenSUSE) | [Open Build Service](https://build.opensuse.org/package/show/security:netfilter/iproute2) |
| Source | [Cilium iproute2 source](https://github.com/cilium/iproute2/tree/static-data) |
