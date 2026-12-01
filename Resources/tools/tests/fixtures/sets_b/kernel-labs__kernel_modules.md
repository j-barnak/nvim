# Kernel modules

## Lab objectives

- creating simple modules
- describing the process of kernel module compilation
- presenting how a module can be used with a kernel
- simple kernel debugging methods

## Kernel Modules Overview

A monolithic kernel, though faster than a microkernel, has the disadvantage of lack of modularity and extensibility. On modern monolithic kernels, this has been solved by using kernel modules. A kernel module (or loadable kernel mode) is an object file that contains code that can extend the kernel functionality at runtime (it is loaded as needed); When a kernel module is no longer needed, it can be unloaded. Most of the device drivers are used in the form of kernel modules.

For the development of Linux device drivers, it is recommended to download the kernel sources, configure and compile them and then install the compiled version on the test /development tool machine.

## An example of a kernel module

Below is a very simple example of a kernel module. When loading into the kernel, it will generate the message `"Hi"`. When unloading the kernel module, the `"Bye"` message will be generated.

``` c
#include <linux/kernel.h>
#include <linux/init.h>
#include <linux/module.h>

MODULE_DESCRIPTION("My kernel module");
MODULE_AUTHOR("Me");
MODULE_LICENSE("GPL");

static int dummy_init(void)
{
        pr_debug("Hi\n");
        return 0;
}

static void dummy_exit(void)
{
        pr_debug("Bye\n");
}

module_init(dummy_init);
module_exit(dummy_exit);
```

The generated messages will not be displayed on the console but will be saved in a specially reserved memory area for this, from where they will be extracted by the logging daemon (syslog). To display kernel messages, you can use the **dmesg** command or inspect the logs:

``` bash
# cat /var/log/syslog | tail -2
Feb 20 13:57:38 asgard kernel: Hi
Feb 20 13:57:43 asgard kernel: Bye

# dmesg | tail -2
Hi
Bye
```

## Compiling kernel modules

Compiling a kernel module differs from compiling an user program. First, other headers should be used. Also, the module should not be linked to libraries. And, last but not least, the module must be compiled with the same options as the kernel in which we load the module. For these reasons, there is a standard compilation method (`kbuild`). This method requires the use of two files: a `Makefile` and a `Kbuild` file.

Below is an example of a `Makefile`:

``` bash
KDIR = /lib/modules/`uname -r`/build

kbuild:
        make -C $(KDIR) M=`pwd`

clean:
        make -C $(KDIR) M=`pwd` clean
```

And the example of a `Kbuild` file used to compile a module:

``` bash
EXTRA_CFLAGS = -Wall -g

obj-m        = modul.o
```

As you can see, calling **make** on the `Makefile` file in the example shown will result in the **make** invocation in the kernel source directory (`` /lib/modules/`uname -r`/build ``) and referring to the current directory (`` M = `pwd` ``). This process ultimately leads to reading the `Kbuild` file from the current directory and compiling the module as instructed in this file.

> [!NOTE]
> For labs we will configure different **KDIR**, according to the virtual machine specifications:
>
> ``` bash
> KDIR = /home/student/src/linux
> [...]
> ```

A `Kbuild` file contains one or more directives for compiling a kernel module. The easiest example of such a directive is `obj-m = module.o`. Following this directive, a kernel module (`ko` - kernel object) will be created, starting from the `module.o` file. `module.o` will be created starting from `module.c` or `module.S`. All of these files can be found in the `Kbuild`'s directory.

An example of a `Kbuild` file that uses several sub-modules is shown below:

``` bash
EXTRA_CFLAGS = -Wall -g

obj-m        = supermodule.o
supermodule-y = module-a.o module-b.o
```

For the example above, the steps to compile are:

> - compile the `module-a.c` and `module-b.c` sources, resulting in module-a.o and module-b.o objects
> - `module-a.o` and `module-b.o` will then be linked in `supermodule.o`
> - from `supermodule.o` will be created `supermodule.ko` module

The suffix of targets in `Kbuild` determines how they are used, as follows:

> - M (modules) is a target for loadable kernel modules
> - Y (yes) represents a target for object files to be compiled and then linked to a module (`$(mode_name)-y`) or within the kernel (`obj-y`)
> - any other target suffix will be ignored by `Kbuild` and will not be compiled

> [!NOTE]
> These suffixes are used to easily configure the kernel by running the **make menuconfig** command or directly editing the `.config` file. This file sets a series of variables that are used to determine which features are added to the kernel at build time. For example, when adding BTRFS support with **make menuconfig**, add the line `CONFIG_BTRFS_FS = y` to the `.config` file. The BTRFS kbuild contains the line `obj-$(CONFIG_BTRFS_FS):= btrfs.o`, which becomes `obj-y:= btrfs.o`. This will compile the `btrfs.o` object and will be linked to the kernel. Before the variable was set, the line became `obj:=btrfs.o` and so it was ignored, and the kernel was build without BTRFS support.

For more details, see the `Documentation/kbuild/makefiles.txt` and `Documentation/kbuild/modules.txt` files within the kernel sources.

## Exercises

> [!IMPORTANT]
> We strongly encourage you to use the setup from [this repository](https://gitlab.cs.pub.ro/so2/so2-labs).
>
> - **To solve exercises, you need to perform these steps:**
>
>   - prepare skeletons from templates
>   - build modules
>   - start the VM and test the module in the VM.
>
> The current lab name is kernel_modules. See the exercises for the task name.
>
> The skeleton code is generated from full source examples located in `tools/labs/templates`. To solve the tasks, start by generating the skeleton code for a complete lab:
>
> ``` shell
> tools/labs $ make clean
> tools/labs $ LABS=<lab name> make skels
> ```
>
> You can also generate the skeleton for a single task, using
>
> ``` shell
> tools/labs $ LABS=<lab name>/<task name> make skels
> ```
>
> Once the skeleton drivers are generated, build the source:
>
> ``` shell
> tools/labs $ make build
> ```
>
> Then, start the VM:
>
> ``` shell
> tools/labs $ make console
> ```
>
> The modules are placed in /home/root/skels/kernel_modules/<task_name>.
>
> You DO NOT need to STOP the VM when rebuilding modules! The local *skels* directory is shared with the VM.
>
> Review the [Exercises](#exercises) section for more detailed information.

> [!WARNING]
> Before starting the exercises or generating the skeletons, please run **git pull** inside the Linux repo, to make sure you have the latest version of the exercises.
>
> If you have local changes, the pull command will fail. Check for local changes using `git status`. If you want to keep them, run `git stash` before `pull` and `git stash pop` after. To discard the changes, run `git reset --hard master`.
>
> If you already generated the skeleton before `git pull` you will need to generate it again.

### 0. Intro

Using **cscope** or [LXR](http://elixir.free-electrons.com/linux/latest/source) find the definitions of the following symbols in the Linux kernel source code:

- `module_init()` and `module_exit()`
  - what do the two macros do? What is `init_module` and `cleanup_module`?
- `ignore_loglevel`
  - What is this variable used for?

> [!WARNING]
> If you have problems using **cscope**, it is possible that the database is not generated. To generate it, use the following command in the kernel directory:
>
> ``` bash
> make ARCH=x86 cscope
> ```

> [!NOTE]
> When searching for a structure using **cscope**, use only the structure name (without `struct`). So, to search for the structure `struct module`, you will use the command
>
> > ``` bash
> > vim -t module
> > ```
>
> or, in **vim**, the command
>
> > ``` bash
> > :cs f g module
> > ```

> [!NOTE]
> For more info on using **cscope**, read the [cscope section](https://linux-kernel-labs.github.io/refs/heads/master/so2/lab1-intro.html#cscope-intro) in the previous lab.

### 1. Kernel module

To work with the kernel modules, we will follow the steps described [above](https://linux-kernel-labs.github.io/refs/heads/master/so2/lab1-intro.html#exercises-summary).

- **Generate the skeleton for the task named 1-2-test-mod then build the module,**

  by running the following command in `tools/labs`.

``` bash
$ LABS=kernel_modules make skels
$ make build
```

These command will build all the modules in the current lab skeleton.

> [!WARNING]
> Until after solving exercise 3, you will get a compilation error for `3-error-mod`. To avoid this issue, remove the directory `skels/kernel_modules/3-error-mod/` and remove the corresponding line from `skels/Kbuild`.

Start the VM using **make console**, and perform the following tasks:

- load the kernel module.
- list the kernel modules and check if current module is present
- unload the kernel module
- view the messages displayed at loading/unloading the kernel module using **dmesg** command

> [!NOTE]
> Read [Loading/unloading a kernel module](#loading-unloading-a-kernel-module) section. When unloading a kernel module, you can specify only the module name (without extension).

### 2. Printk

Watch the virtual machine console. Why were the messages displayed directly to the virtual machine console?

Configure the system such that the messages are not displayed directly on the serial console, and they can only be inspected using `dmesg`.

> [!TIP]
> One option is to set the console log level by writting the desired level to `/proc/sys/kernel/printk`. Use a value smaller than the level used for the prints in the source code of the module.

Load/unload the module again. The messages should not be printed to the virtual machine console, but they should be visible when running `dmesg`.

### 3. Error

Generate the skeleton for the task named **3-error-mod**. Compile the sources and get the corresponding kernel module.

Why have compilation errors occurred? **Hint:** How does this module differ from the previous module?

Modify the module to solve the cause of those errors, then compile and test the module.

### 4. Sub-modules

Inspect the C source files `mod1.c` and `mod2.c` in `4-multi-mod/`. Module 2 contains only the definition of a function used by module 1.

Change the `Kbuild` file to create the `multi_mod.ko` module from the two C source files.

> [!TIP]
> Read the [Compiling kernel modules](#compiling-kernel-modules) section of the lab.

Compile, copy, boot the VM, load and unload the kernel module. Make sure messages are properly displayed on the console.

### 5. Kernel oops

Enter the directory for the task **5-oops-mod** and inspect the C source file. Notice where the problem will occur. Add the compilation flag `-g` in the Kbuild file.

> [!TIP]
> Read [Compiling kernel modules](#compiling-kernel-modules) section of the lab.

Compile the corresponding module and load it into the kernel. Identify the memory address at which the oops appeared.

> [!TIP]
> Read `Debugging`_ section of the lab. To identify the address, follow the oops message and extract the value of the instructions pointer (`EIP`) register.

Determine which instruction has triggered the oops.

> [!TIP]
> Use the `proc/modules` information to get the load address of the kernel module. Use, on the physical machine, objdump and/or addr2line . Objdump needs debugging support for compilation! Read the lab's [objdump](#objdump) and [addr2line](#addr2line) sections.

Try to unload the kernel module. Notice that the operation does not work because there are references from the kernel module within the kernel since the oops; Until the release of those references (which is almost impossible in the case of an oops), the module can not be unloaded.

### 6. Module parameters

Enter the directory for the task **6-cmd-mod** and inspect the C `cmd_mod.c` source file. Compile and copy the associated module and load the kernel module to see the printk message. Then unload the module from the kernel.

Without modifying the sources, load the kernel module so that the message shown is `Early bird gets tired`.

> [!TIP]
> The str variable can be changed by passing a parameter to the module. Find more information [here](http://tldp.org/LDP/lkmpg/2.6/html/x323.html).

### 7. Proc info

Check the skeleton for the task named **7-list-proc**. Add code to display the Process ID (`PID`) and the executable name for the current process.

Follow the commands marked with `TODO`. The information must be displayed both when loading and unloading the module.

> [!NOTE]
> - In the Linux kernel, a process is described by the `struct task_struct`. Use [LXR](http://elixir.free-electrons.com/linux/latest/source) or `cscope` to find the definition of `struct task_struct`.
> - To find the structure field that contains the name of the executable, look for the "executable" comment.
> - The pointer to the structure of the current process running at a given time in the kernel is given by the `current` variable (of the type `struct task_struct*`).

> [!TIP]
> To use `current` you'll need to include the header in which the `struct task_struct` is defined, i.e `linux/sched.h`.

Compile, copy, boot the VM and load the module. Unload the kernel module.

Repeat the loading/unloading operation. Note that the PIDs of the displayed processes differ. This is because a process is created from the executable `/sbin/insmod` when the module is loaded and when the module is unloaded a process is created from the executable `/sbin/rmmod`.
