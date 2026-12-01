# Kernel Fuzzing in Userspace with LKL

In this article we'll explore the Linux Kernel Library (LKL), diving into its functionality, how it operates, and its use in fuzzing kernel components from userspace with tools like libFuzzer. We'll examine how LKL emulates a kernel environment and enables access to kernel functions from a userspace application. Jul 10

## LKL

The [Linux Kernel Library](https://github.com/lkl/linux) (LKL) transforms the Linux kernel into a userspace library, enabling kernel code such as drivers, filesystems, or networking stacks to run as part of a standard process without requiring a full operating system or hardware. By compiling the kernel into a shared object (e.g., liblkl.so), LKL allows developers to call kernel functions directly from userspace, bypassing the need for root access, virtual machines, or complex kernel module loading. This makes it an ideal tool for testing, debugging, and fuzzing kernel components in a controlled, lightweight environment.

### How LKL Works

LKL emulates a virtual kernel environment by providing a minimal, self-contained runtime that mimics core kernel subsystems. Here's how it operates at a high level:Initialization: The lkl_init function loads the LKL library, and lkl_start_kernel sets up a virtual kernel with a specified memory limit (e.g., 50MB). This initializes essential components like memory management, interrupt handling, and a simplified scheduler.

**Syscall Mapping**: LKL provides wrappers (e.g., lkl_sys_open, lkl_sys_read) that map POSIX syscalls to their kernel equivalents (e.g., sys_open, sys_read) via the lkl_host_ops structure. These wrappers translate userspace calls into kernel operations, allowing seamless interaction with kernel code.

**Virtual Subsystems**: LKL supports virtual filesystems (e.g., sysfs, proc, dev) and basic kernel facilities like virtual IRQs and timers. This creates a sandboxed environment where kernel objects, such as device nodes or files, can be accessed.

**Component Integration**: Kernel components (e.g., drivers or filesystems) are compiled into the LKL image and initialized during boot, behaving as they would in a real kernel but within the userspace process.

**Single-Threaded Execution**: Unlike a full kernel, LKL typically runs in a single-threaded context, relying on a custom scheduler to manage tasks, which simplifies execution but limits concurrency compared to a real kernel.

LKL creates a Virtual Kernel Environment, a self-contained runtime that emulates the Linux kernel's core subsystems (e.g., memory management, VFS, interrupts) within a userspace process, isolated from the host kernel. It shows how a userspace application interacts with the LKL library, which sets up the Virtual Kernel Environment, routes syscalls through wrappers, and executes kernel components.![](https://lwfiles.mycourse.app/63942c32c9a203516ce07c09-public/f86083ac0a7104e0d35d6c89d72ecd9d.png)

LKL's versatility supports a wide range of applications:

**Driver Testing**  
Test kernel drivers (e.g., char devices, block devices) in isolation, debugging without risking a live kernel crash.

**Fuzzing**  
Feed inputs to kernel components to uncover vulnerabilities like buffer overflows or memory errors, leveraging sanitizers like ASan or UBSan.

**Filesystem Development**  
Test new filesystems or modifications in userspace before deploying to a real kernel.Cross-Platform Kernel Code: Run Linux kernel code on non-Linux systems (e.g., Windows, with tweaks).

### Accessing Syscalls and Kernel Space from Userspace with LKL

LKL bridges userspace and kernel space by providing a syscall interface that mimics standard POSIX calls but executes within the virtual kernel. Here's how it works:  
**Syscall Wrappers**  
Userspace programs call functions like lkl_sys_open or lkl_sys_write, defined in lkl.h. These wrappers, implemented via lkl_host_ops, invoke the corresponding kernel syscall handlers (e.g., sys_open, sys_write).

**Kernel Space Access**  
By initializing LKL, the program creates a virtual kernel environment where kernel objects (e.g., device nodes like /dev/mydevice or files in /proc) are accessible. For example, opening /dev/mydevice with lkl_sys_open triggers the driver's open function in kernel space.

**Virtual Filesystems**  
LKL's lkl_mount_fs function sets up sysfs, proc, or dev, allowing access to kernel data structures (e.g., /proc/devices lists registered drivers major numbers).

**Direct Interaction**: Userspace programs can manipulate kernel objects by passing data through syscalls, which LKL routes to the appropriate kernel functions, such as a driver's read or write handlers.  
For example, to interact with a char device driver:

- Initialize LKL with lkl_init and lkl_start_kernel.
- Mount proc and read /proc/devices to find the driver's major number.
- Create a device node (e.g., /dev/mydevice) with lkl_sys_mknodat.
- Use lkl_sys_open, lkl_sys_read, or lkl_sys_write to call driver functions.

  This approach allows precise, controlled access to kernel space, making LKL ideal for targeted testing and fuzzing.

let's apply LKL to a specific case: a custom char device driver (driver.c) named mobilehackinglab with intentional vulnerabilities to demonstrate fuzzing potential.  
The driver has:

**Write Vulnerability**: Copies user data to a 512-byte stack buffer via copy_from_user without size checks inputs larger than 512 bytes cause stack overflows.  
**Read Vulnerability**: Copies from a 16-byte tmp buffer to a 500-byte buffer via memcpy, then to user lengths over 16 bytes overflow the source, and over 500 bytes risk destination issues.  
Here's the driver code, built into an LKL-enabled Android kernel (add to drivers/char/Kconfig and Makefile as built-in):

### Accessing the custom kernel wth lkl

![](https://lwfiles.mycourse.app/63942c32c9a203516ce07c09-public/f16d182a1e88f9cef09dab8404c763b3.png)

To interact with our mobilehackinglab driver, we use a userspace program (mhl_driver.c) that initializes LKL, starts the virtual kernel, mounts sysfs, proc, and dev, finds the driver's major number (e.g., 254) in /proc/devices, creates /dev/mobilehackinglab, and performs open, write, read, and close. We use small lengths (35 bytes for write, 10 bytes for read) to avoid crashes, but you can increase them to demonstrate the vulnerabilities (e.g., write_len > 512 for stack overflow, read_len > 16 for memcpy overflow).

### LKL Fuzzing vs. Other Kernel Fuzzers

**LKL Fuzzing**

- Mechanism: Runs kernel as a userspace library, targeting specific components via syscalls.
- Use Case: Ideal for isolated drivers or subsystems (e.g., char devices, filesystems).
- Integration: Works with libFuzzer or AFL++ for coverage-guided fuzzing.

**kAFL**

- Mechanism: Uses hardware-assisted virtualization (Intel PT or KVM) to fuzz full kernels in a VM, capturing coverage at the hardware level.Use Case: Broad kernel fuzzing, including syscalls, drivers, and core logic.
- Integration: Pairs with AFL-style fuzzers, using VM snapshots.
