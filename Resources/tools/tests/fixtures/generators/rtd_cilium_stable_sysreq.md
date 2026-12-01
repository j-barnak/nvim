# System Requirements

Before installing Cilium, please ensure that your system meets the minimum requirements below. Most modern Linux distributions already do.

## Summary

When running Cilium using the container image `cilium/cilium`, the host system must meet these requirements:

- Hosts with either AMD64 or AArch64 architecture
- [Linux kernel](#linux-kernel) >= 5.10 or equivalent (e.g., 4.18 on RHEL 8.10)

When running Cilium as a native process on your host (i.e. **not** running the `cilium/cilium` container image) these additional requirements must be met:

- [clang+LLVM](https://llvm.org) >= 18.1

When running Cilium without Kubernetes these additional requirements must be met:

- [Key-Value store](#req-kvstore) etcd >= 3.1.0

| Requirement | Minimum Version | In cilium container |
|----|----|----|
| [Linux kernel](#linux-kernel) | >= 5.10 or >= 4.18 on RHEL 8.10 | no |
| Key-Value store (etcd) | >= 3.1.0 | no |
| clang+LLVM | >= 18.1 | yes |

## Linux Kernel

### Requirements for Tunneling and Routing

Cilium uses tunneling protocols like VXLAN by default for pod-to-pod communication across nodes, as well as policy routing for various traffic management functionality. The following kernel configuration options are required for proper operation:

```
CONFIG_VXLAN=y
CONFIG_GENEVE=y
CONFIG_FIB_RULES=y
CONFIG_NETFILTER_XT_MATCH_ADDRTYPE=m
CONFIG_NETFILTER_XT_TARGET_CT=m
```

> [!NOTE]
> On some embedded or custom Linux systems, especially when cross-compiling for ARM, enabling `CONFIG_FIB_RULES=y` directly in the kernel `.config` is not sufficient, as it depends on other routing-related kernel options to be enabled.
>
> The recommended approach is to use:
>
> ```
> scripts/config --enable CONFIG_FIB_RULES
> make olddefconfig
> ```
>
> The kernel build system uses `Kconfig` logic to validate and manage dependencies, so direct edits to `.config` may be ignored or silently overridden.

### Requirements for L7 and FQDN Policies

L7 proxy redirection currently uses `TPROXY` iptables actions as well as `socket` matches. For L7 redirection to work as intended kernel configuration must include the following modules:

```
CONFIG_NETFILTER_XT_TARGET_TPROXY=m
CONFIG_NETFILTER_XT_TARGET_MARK=m
CONFIG_NETFILTER_XT_TARGET_CT=m
CONFIG_NETFILTER_XT_MATCH_MARK=m
CONFIG_NETFILTER_XT_MATCH_SOCKET=m
```

When `xt_socket` kernel module is missing the forwarding of redirected L7 traffic does not work in non-tunneled datapath modes. Since some notable kernels (e.g., COS) are shipping without `xt_socket` module, Cilium implements a fallback compatibility mode to allow L7 policies and visibility to be used with those kernels. Currently this fallback disables `ip_early_demux` kernel feature in non-tunneled datapath modes, which may decrease system networking performance. This guarantees HTTP redirection works as intended. However, if HTTP enforcement policies are never used, this behavior can be turned off by adding the following to the helm configuration command line:

**Helm Repository**

```
helm install cilium cilium/cilium --version 1.20.5 \
   --namespace kube-system \
   ... \
   --set enableXTSocketFallback=false
```

**OCI Registry**

```
helm install cilium oci://quay.io/cilium/charts/cilium --version 1.20.5 \
   --namespace kube-system \
   ... \
   --set enableXTSocketFallback=false
```

## Mounted eBPF filesystem

> [!NOTE]
> Some distributions mount the bpf filesystem automatically. Check if the bpf filesystem is mounted by running the command.
>
> ``` shell-session
> # mount | grep /sys/fs/bpf
> $ # if present should output, e.g. "none on /sys/fs/bpf type bpf"...
> ```

If the eBPF filesystem is not mounted in the host filesystem, Cilium will automatically mount the filesystem.

Mounting this BPF filesystem allows the `cilium-agent` to persist eBPF resources across restarts of the agent so that the datapath can continue to operate while the agent is subsequently restarted or upgraded.

Optionally it is also possible to mount the eBPF filesystem before Cilium is deployed in the cluster, the following command must be run in the host mount namespace. The command must only be run once during the boot process of the machine.

> ``` shell-session
> # mount bpffs /sys/fs/bpf -t bpf
> ```

A portable way to achieve this with persistence is to add the following line to `/etc/fstab` and then run `mount /sys/fs/bpf`. This will cause the filesystem to be automatically mounted when the node boots.

```
bpffs                      /sys/fs/bpf             bpf     defaults 0 0
```

If you are using systemd to manage the kubelet, see the section [Mounting BPFFS with systemd](https://docs.cilium.io/en/stable/network/kubernetes/configuration/#bpffs-systemd).

## Privileges

The following privileges are required to run Cilium. When running the standard Kubernetes [DaemonSet](https://docs.cilium.io/en/stable/glossary/#term-DaemonSet), the privileges are automatically granted to Cilium.

- Cilium interacts with the Linux kernel to install eBPF program which will then perform networking tasks and implement security rules. In order to install eBPF programs system-wide, `CAP_SYS_ADMIN` privileges are required. These privileges must be granted to `cilium-agent`.

  The quickest way to meet the requirement is to run `cilium-agent` as root and/or as privileged container.

- Cilium requires access to the host networking namespace. For this purpose, the Cilium pod is scheduled to run in the host networking namespace directly.
