# linux-insides

**A book-in-progress about the Linux kernel and its insides.**

![Linux insides — a book-in-progress about the Linux kernel and its insides](media/740c7e887106fdc0e623c874cbdea69de7a1e64f.svg)

## Introduction

`linux-insides` is a book-in-progress about the Linux kernel and its insides. The goal of this project is simple - to share knowledge about the Linux kernel internals and related low-level topics. If you're curious about what's under the hood, see the [Table of Contents](000%20Overview.md#table-of-contents).

### Chapter status (kernel v7.3.0)

> [!IMPORTANT]
> I started writing this series when the latest version of the kernel was `3.18`. A lot has changed since then, and I am in progress of updating the content to reflect modern kernels (v7.3+). I'll continue revising the posts as the kernel evolves.

- [x] Booting (updated for v7.3.0)
- [ ] Initialization (pending v6.18.0 review)
- [ ] Interrupts (pending v6.18.0 review)
- [ ] System calls (pending v6.18.0 review)
- [ ] Timers and time management (pending v6.18.0 review)
- [ ] Synchronization primitives (pending v6.18.0 review)
- [ ] Memory management (pending v6.18.0 review)
- [ ] Cgroups (pending v6.18.0 review)
- [ ] SMP (pending v6.18.0 review)
- [ ] Kernel mechanisms (pending v6.18.0 review)
- [ ] Data Structures in the Linux Kernel (pending v6.18.0 review)
- [ ] x86 fundamentals (pending v6.18.0 review)
- [ ] Toolchain and binaries (pending v6.18.0 review)
- [ ] Initial ram disk (pending v6.18.0 review)
- [ ] Contributing to the Linux kernel (pending v6.18.0 review)

### Requirements

- Prior knowledge about the [Assembly language](https://en.wikipedia.org/wiki/Assembly_language)
- Proficiency with the [C programming language](https://en.wikipedia.org/wiki/C_(programming_language))
- Additionally, you can find lots of useful information about x86_64 processors in [Intel Software Developer Manuals](https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html)

> [!TIP]
> You can get started with Assembler with my other series of posts about the [Assembly programming](https://github.com/0xAX/asm).

### Translations

Thanks to the volunteers, the posts about Linux are translated into different languages.

> [!NOTE]
> The translations may diverge from the original content.

  * [Brazilian Portuguese](https://github.com/mauri870/linux-insides)
  * [Chinese](https://github.com/hust-open-atom-club/linux-insides-zh)
  * [Japanese](https://github.com/tkmru/linux-insides-ja)
  * [Korean](https://github.com/junsooo/linux-insides-ko)
  * [Russian](https://github.com/proninyaroslav/linux-insides-ru)
  * [Spanish](https://github.com/leolas95/linux-insides)
  * [Turkish](https://github.com/ayyucedemirbas/linux-insides_Turkish)

### Contribution

Read the [Contribution guide](https://github.com/0xAX/linux-insides/blob/master/CONTRIBUTING.md) to learn how to contribute to the project. When contributing, make sure to follow the [Code of Conduct](https://github.com/0xAX/linux-insides/blob/master/CODE_OF_CONDUCT.md).

If you have any questions or suggestions, feel free to ping me at Twitter [@0xAX](https://twitter.com/0xAX), add an [issue](https://github.com/0xAX/linux-insides/issues/new), or drop me an [email](mailto:anotherworldofworld@gmail.com).

### Mailing list

There is a Google group mailing list (`kernelhacking@googlegroups.com`) for learning the kernel source code.

To join the group, send an email to `kernelhacking+subscribe@googlegroups.com`. You will receive a confirmation email. After replying to it, you will be added to the mailing list.

> [!TIP]
> If you have a Google account, you can simply open the [archive page](https://groups.google.com/forum/#!forum/kernelhacking) and click **Apply to join group**. You will be approved automatically.

### Sponsors

Thanks to the people supporting this project on [Patreon](https://www.patreon.com/0xAX):

- [Paulo Oliveira](https://www.patreon.com/profile/creators?u=225844623)
- [KD](https://www.patreon.com/profile/creators?u=8478384)

### License

This project is licensed under the [BY-NC-SA Creative Commons](http://creativecommons.org/licenses/by-nc-sa/4.0/).

### Author

The technical content is written by [@0xAX](https://x.com/0xAX).

Additional big thanks to [@klaudiagrz](https://github.com/klaudiagrz) for text improvements.

## Table of Contents

* [Booting](001%20Booting%20-%20Overview.md)
    * [From bootloader to kernel](002%20Booting%20-%20From%20bootloader%20to%20kernel.md)
    * [First steps in the kernel setup code](003%20Booting%20-%20First%20steps%20in%20the%20kernel%20setup%20code.md)
    * [Video mode initialization and transition to protected mode](004%20Booting%20-%20Video%20mode%20initialization%20and%20transition%20to%20protected%20mode.md)
    * [Transition to 64-bit mode](005%20Booting%20-%20Transition%20to%2064-bit%20mode.md)
    * [Kernel decompression](006%20Booting%20-%20Kernel%20decompression.md)
    * [Kernel load address randomization](007%20Booting%20-%20Kernel%20load%20address%20randomization.md)
* [Initialization](008%20Initialization%20-%20Overview.md)
    * [First steps in the kernel](009%20Initialization%20-%20First%20steps%20in%20the%20kernel.md)
    * [Early interrupts handler](010%20Initialization%20-%20Early%20interrupts%20handler.md)
    * [Last preparations before the kernel entry point](011%20Initialization%20-%20Last%20preparations%20before%20the%20kernel%20entry%20point.md)
    * [Kernel entry point](012%20Initialization%20-%20Kernel%20entry%20point.md)
    * [Continue architecture-specific boot-time initializations](013%20Initialization%20-%20Continue%20architecture-specific%20boot-time%20initializations.md)
    * [Architecture-specific initializations, again...](014%20Initialization%20-%20Architecture-specific%20initializations%2C%20again....md)
    * [End of the architecture-specific initializations, almost...](015%20Initialization%20-%20End%20of%20the%20architecture-specific%20initializations%2C%20almost....md)
    * [Scheduler initialization](016%20Initialization%20-%20Scheduler%20initialization.md)
    * [RCU initialization](017%20Initialization%20-%20RCU%20initialization.md)
    * [End of initialization](018%20Initialization%20-%20End%20of%20initialization.md)
* [Interrupts](019%20Interrupts%20-%20Overview.md)
    * [Introduction](020%20Interrupts%20-%20Introduction.md)
    * [Start to dive into interrupts](021%20Interrupts%20-%20Start%20to%20dive%20into%20interrupts.md)
    * [Interrupt handlers](022%20Interrupts%20-%20Interrupt%20handlers.md)
    * [Initialization of non-early interrupt gates](023%20Interrupts%20-%20Initialization%20of%20non-early%20interrupt%20gates.md)
    * [Implementation of some exception handlers](024%20Interrupts%20-%20Implementation%20of%20some%20exception%20handlers.md)
    * [Handling Non-Maskable interrupts](025%20Interrupts%20-%20Handling%20Non-Maskable%20interrupts.md)
    * [Dive into external hardware interrupts](026%20Interrupts%20-%20Dive%20into%20external%20hardware%20interrupts.md)
    * [Initialization of external hardware interrupts structures](027%20Interrupts%20-%20Initialization%20of%20external%20hardware%20interrupts%20structures.md)
    * [Softirq, Tasklets and Workqueues](028%20Interrupts%20-%20Softirq%2C%20Tasklets%20and%20Workqueues.md)
    * [Last part](029%20Interrupts%20-%20Last%20part.md)
* [System calls](030%20System%20calls%20-%20Overview.md)
    * [Introduction to system calls](031%20System%20calls%20-%20Introduction%20to%20system%20calls.md)
    * [How the Linux kernel handles a system call](032%20System%20calls%20-%20How%20the%20Linux%20kernel%20handles%20a%20system%20call.md)
    * [vsyscall and vDSO](033%20System%20calls%20-%20vsyscall%20and%20vDSO.md)
    * [How the Linux kernel runs a program](034%20System%20calls%20-%20How%20the%20Linux%20kernel%20runs%20a%20program.md)
    * [Implementation of the open system call](035%20System%20calls%20-%20Implementation%20of%20the%20open%20system%20call.md)
    * [Limits on resources in Linux](036%20System%20calls%20-%20Limits%20on%20resources%20in%20Linux.md)
* [Timers and time management](037%20Timers%20and%20time%20management%20-%20Overview.md)
    * [Introduction](038%20Timers%20and%20time%20management%20-%20Introduction.md)
    * [Clocksource framework](039%20Timers%20and%20time%20management%20-%20Clocksource%20framework.md)
    * [The tick broadcast framework and dyntick](040%20Timers%20and%20time%20management%20-%20The%20tick%20broadcast%20framework%20and%20dyntick.md)
    * [Introduction to timers](041%20Timers%20and%20time%20management%20-%20Introduction%20to%20timers.md)
    * [Clockevents framework](042%20Timers%20and%20time%20management%20-%20Clockevents%20framework.md)
    * [x86 related clock sources](043%20Timers%20and%20time%20management%20-%20x86%20related%20clock%20sources.md)
    * [Time related system calls](044%20Timers%20and%20time%20management%20-%20Time%20related%20system%20calls.md)
* [Synchronization primitives](045%20Synchronization%20primitives%20-%20Overview.md)
    * [Introduction to spinlocks](046%20Synchronization%20primitives%20-%20Introduction%20to%20spinlocks.md)
    * [Queued spinlocks](047%20Synchronization%20primitives%20-%20Queued%20spinlocks.md)
    * [Semaphores](048%20Synchronization%20primitives%20-%20Semaphores.md)
    * [Mutex](049%20Synchronization%20primitives%20-%20Mutex.md)
    * [Reader/Writer semaphores](050%20Synchronization%20primitives%20-%20Reader-Writer%20semaphores.md)
    * [SeqLock](051%20Synchronization%20primitives%20-%20SeqLock.md)
    * RCU
    * Lockdep
* [Memory management](052%20Memory%20management%20-%20Overview.md)
    * [Memblock](053%20Memory%20management%20-%20Memblock.md)
    * [Fixmaps and ioremap](054%20Memory%20management%20-%20Fixmaps%20and%20ioremap.md)
    * [kmemcheck](055%20Memory%20management%20-%20kmemcheck.md)
* [Cgroups](056%20Cgroups%20-%20Overview.md)
    * [Introduction to Control Groups](057%20Cgroups%20-%20Introduction%20to%20Control%20Groups.md)
* SMP
* [Kernel mechanisms](058%20Kernel%20mechanisms%20-%20Overview.md)
    * [Per-CPU variables](059%20Kernel%20mechanisms%20-%20Per-CPU%20variables.md)
    * [Cpumasks](060%20Kernel%20mechanisms%20-%20Cpumasks.md)
    * [The initcall mechanism](061%20Kernel%20mechanisms%20-%20The%20initcall%20mechanism.md)
    * [Notification Chains](062%20Kernel%20mechanisms%20-%20Notification%20Chains.md)
* [Data Structures in the Linux Kernel](063%20Data%20Structures%20in%20the%20Linux%20Kernel%20-%20Overview.md)
    * [Doubly linked list](064%20Data%20Structures%20in%20the%20Linux%20Kernel%20-%20Doubly%20linked%20list.md)
    * [Bit arrays](065%20Data%20Structures%20in%20the%20Linux%20Kernel%20-%20Bit%20arrays.md)
    * [Radix tree](066%20Data%20Structures%20in%20the%20Linux%20Kernel%20-%20Radix%20tree.md)
    * Data types in the kernel
* [x86 fundamentals](067%20x86%20fundamentals%20-%20Overview.md)
    * [Paging](068%20x86%20fundamentals%20-%20Paging.md)
    * [Interrupt Descriptor Table](069%20x86%20fundamentals%20-%20Interrupt%20Descriptor%20Table.md)
    * Global Descriptor Table
    * CPUID
    * MSR
* [Toolchain and binaries](070%20Toolchain%20and%20binaries%20-%20Overview.md)
    * [How the kernel is compiled](071%20Toolchain%20and%20binaries%20-%20How%20the%20kernel%20is%20compiled.md)
    * [Linkers](072%20Toolchain%20and%20binaries%20-%20Linkers.md)
    * [Executable and Linkable Format](073%20Toolchain%20and%20binaries%20-%20Executable%20and%20Linkable%20Format.md)
    * [Inline assembly](074%20Toolchain%20and%20binaries%20-%20Inline%20assembly.md)
    * [Program startup process in userspace](075%20Toolchain%20and%20binaries%20-%20Program%20startup%20process%20in%20userspace.md)
* Initial ram disk
   * initrd
* [Contributing to the Linux kernel](076%20Contributing%20to%20the%20Linux%20kernel.md)
* [Useful links](077%20Useful%20links.md)
* [Contributors](078%20Contributors.md)
