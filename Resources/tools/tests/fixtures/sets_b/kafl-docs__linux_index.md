# Linux Target

This section features 2 targets:

- Damn Vulnerable Kernel Module (DVKM)
- Linux kernel boot sequence fuzzing

Too get started with kAFL, we recommend following the [DVKM](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/index.html) tutorial. This tutorial offers step-by-step explanations and covers foundational concepts for beginnners.

> [!NOTE]
> The Linux kernel serves as an excellent candidate for fuzzing with kAFL for two key reasons:
>
> 1.  Access to source code: inserting hypercalls at critical kernel locations is straightforward
> 2.  Sanitizers available: the kernel can be compiled with ([`KASAN`](https://www.kernel.org/doc/html/v4.14/dev-tools/kasan.html)), significantly aiding in the identification of crash locations and faulty lines of code.

**Fuzzing on Linux**

- [DVKM](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/index.html)
  - [1 - Target analysis](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/target.html)
  - [2 - kAFL workflow](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/workflow.html)
  - [3 - Building the agent](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/agent.html)
  - [4 - Fuzzing campaign](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/fuzzing.html)
  - [5 - Exploring campaign results](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/results.html)
  - [6 - Improvements: KASAN](https://intellabs.github.io/kAFL/tutorials/linux/dvkm/improvements.html)
- [Linux Kernel target](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html)
  - [1. Download patched Linux kernel (or port to your preferred kernel)](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#download-patched-linux-kernel-or-port-to-your-preferred-kernel)
  - [2. Configure and build target kernel](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#configure-and-build-target-kernel)
  - [3. Start fuzzing!](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#start-fuzzing)
  - [4. GUI](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#gui)
  - [5. Coverage](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#coverage)
  - [6. Next Steps](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#next-steps)
  - [7) Known Issues](https://intellabs.github.io/kAFL/tutorials/linux/fuzzing_linux_kernel.html#known-issues)
