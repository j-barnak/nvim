# Support Matrix

## Architectures

Some features in drgn require architecture-specific support. The current status of this support is:

| Architecture | Linux Kernel Modules [[1]](#id4) | Stack Traces [[2]](#id5) | Virtual Address Translation [[3]](#id6) |
|----|----|----|----|
| x86-64 | ✓ | ✓ | ✓ |
| AArch64 | ✓ | ✓ | ✓ |
| s390x | ✓ | ✓ | ✓ |
| ppc64 | ✓ | ✓ | ✓ |
| i386 | ✓ |  |  |
| Arm | ✓ | ✓ | ✓ |
| RISC-V | ✓ |  |  |
| LoongArch64 |  |  |  |

**Key**

[[1](#id1)] Support for loading debugging symbols for Linux kernel modules.

[[2](#id2)] Support for capturing stack traces ([`drgn.Program.stack_trace()`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.Program.stack_trace), [`drgn.Thread.stack_trace()`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.Thread.stack_trace)).

[[3](#id3)] Support for translating virtual addresses, which is required for reading from vmalloc/vmap and module memory in Linux kernel vmcores and for various helpers in [`drgn.helpers.linux.mm`](https://drgn.readthedocs.io/en/latest/helpers.html#module-drgn.helpers.linux.mm).

The listed architectures are recognized in [`drgn.Architecture`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.Architecture). Other architectures are represented by [`drgn.Architecture.UNKNOWN`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.Architecture.UNKNOWN). Features not mentioned above should work on any architecture, listed or not.

### Cross-Debugging

drgn can debug architectures different from the host. For example, you can debug an AArch64 (kernel or userspace) core dump from an x86-64 machine.

## Linux Kernel Versions

drgn officially supports the current mainline, stable, and longterm kernel releases from [kernel.org](https://www.kernel.org/). (There may be some delay before a new mainline version is fully supported.) End-of-life versions are supported until it becomes too difficult to do so. The kernel versions currently fully supported are:

- 5.10-7.4
- 5.4
- 4.19
- 4.14
- 4.9

Other versions are not tested. They’ll probably mostly work, but support is best-effort.

### Kernel Configuration

drgn supports debugging kernels with various configurations:

- SMP and !SMP.
- Preemptible and non-preemptible.
- SLUB, SLAB, and SLOB allocators.

drgn requires a kernel configured with `CONFIG_PROC_KCORE=y` for live kernel debugging.
