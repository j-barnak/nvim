# The Definitive Guide to Linux Process Injection

![Awareness of the different injection techniques on Linux seems to be relatively low — especially when compared with Windows.](https://www.akamai.com/site/en/images/blog/2024/thumbnails/edge-1080x608-1.png)

Awareness of the different injection techniques on Linux seems to be relatively low — especially when compared with Windows.

## Introduction

Process injection techniques are an important part of an attacker's toolset. They can enable threat actors to run malicious code inside a legitimate process to avoid detection, or to place hooks in remote processes to modify their behavior.

The topic of process injection on Windows machines has been extensively researched, and there is relatively good awareness of it. For Linux machines, this is not exactly the case. Although some great [resources](https://jm33.me/process-injection-on-linux.html) have been [written](https://joev.dev/posts/unprivileged-process-injection-techniques-in-linux) on the [topic](https://www.aon.com/cyber-solutions/aon_cyber_labs/linux-based-inter-process-code-injection-without-ptrace2/), awareness of the different injection techniques on Linux seems to be relatively low — especially when compared with Windows.

We drew inspiration from a [Windows process injection overview](https://i.blackhat.com/USA-19/Thursday/us-19-Kotler-Process-Injection-Techniques-Gotta-Catch-Them-All-wp.pdf?_gl=1*ci4ouq*_gcl_au*MTEyMTMyMTU4NC4xNzMwNjE1NzMw*_ga*MjYwMDA3OTU3LjE2ODk2ODg0MDQ.*_ga_K4JK67TFYV*MTczMDYxNTczMC4yNzQuMC4xNzMwNjE1NzMwLjAuMC4w&_ga=2.239328515.1051314273.1730615731-260007957.1689688404) written by Amit Klein and Itzik Kotler of SafeBreach, and aim to provide a comprehensive documentation of Linux process injection. We will focus on “true process injection” — techniques that target live, running processes. This means we will exclude methods that require [modifying the binary on the disk](https://violentbinary.github.io/posts/1-elf-static-injection-to-load-malicious-dynamic-link-library/), [executing the process with specific environment variables](https://sumit-ghosh.com/posts/hijacking-library-functions-code-injection-ld-preload/), or [abusing the process loading process](https://xavibel.com/2022/09/06/linux-shared-library-hijacking/).

We will describe the OS features that facilitate process injection in Linux, and the different injection primitives they allow. We will cover techniques that have been previously described, and also **highlight injection variants that were previously not documented**. We will conclude by covering detection and mitigation strategies for the highlighted techniques.

In addition to this blog post, we are releasing a GitHub [repository](https://github.com/akamai/Linux-Process-Injection) containing a comprehensive set of proof-of-concept (PoC) code for the different injection primitives described in the post. These benign PoCs are meant to help understand what a malicious implementation of the techniques might look like, which can help you build and test detection capabilities. For additional information, please refer to the project [README](https://github.com/akamai/Linux-Process-Injection/blob/main/README.md).

``` bash
  // Attach to the remote process
  ptrace(PTRACE_ATTACH, pid, NULL, NULL);
  wait(NULL);

  // Get registers state
  struct user_regs_struct regs;
  ptrace(PTRACE_GETREGS, pid, NULL, &regs);
```

Snippet 1: Example use of ptrace to retrieve the registers of a remote process

### procfs

[procfs](https://man7.org/linux/man-pages/man5/proc.5.html) is a special pseudo filesystem that acts as an interface to running processes on the system. It can be accessed through the /proc directory (Figure 1).

![](https://www.akamai.com/site/en/images/blog/2024/the-definitive-guide-to-linux-process-injection-one.jpg)

Fig. 1: A directory listing of the /proc directory on a Linux machine

Each process is represented as a directory, named according to its PID. Under this directory we can find files that provide information about the process. For example, the *cmdline* file holds the process command line, the *environ* file contains the process environment variables, and so forth.

procfs also provides us with the ability to interact with remote process memory. Inside every process directory we will find the *mem* file, a special file that represents the entire address space of the process. Accessing the mem file of a process at a given offset is equivalent to accessing the process memory at the same address.

In the example in Figure 2, we used the xxd utility to read 100 bytes from the process mem file, starting at a specified offset.

![](https://www.akamai.com/site/en/images/blog/2024/the-definitive-guide-to-linux-process-injection-two.jpg)

Fig. 2: Using xxd to read the procfs mem file

**Applicable to**: ptrace, procfs mem, process_vm_writev

As we’ve discussed, both ptrace and procfs mem bypass memory permissions and enable us to write our code to non-writable memory regions. With process_vm_writev, however, this is not the case. process_vm_writev adheres to memory permissions and therefore only allows us to write data to writable memory regions.

Because of this, our only option is to look for writable regions. Not all processes will contain such regions, but we can certainly find ones that do.

The command in Snippet 5 will scan the maps file of all processes on the system and identify regions with write and execute permissions (Figure 6).

``` bash
  find /proc -type f -wholename "*/maps" -exec grep -l "wx" {} +
```

Snippet 5: Using the “find” command to identify processes with write and execute memory regions

![](https://www.akamai.com/site/en/images/blog/2024/the-definitive-guide-to-linux-process-injection-six.jpg)

Fig. 6: Example output of finding processes with WX memory regions

After identifying such a region, we can use process_vm_writev to write our code into it (Snippet 6).

``` bash
  // Initialize local and remote iovec structs used to perform the syscall
  struct iovec local[1];
  struct iovec remote[1];

  // Place our payload in the local iovec 
  local[0].iov_base = payload;
  local[0].iov_len = payload_len;

  // Point the remote iovec to the address of our wx memory region
  remote[0].iov_base = (void *)wx_address;
  remote[0].iov_len = payload_len;

// Write the local data to the remote address
process_vm_writev(pid, local, 1, remote, 1, 0);
```

Snippet 6: Using process_vm_writev to write a payload to a remote WX region

## Hijacking remote execution flow

After writing our code to the remote process memory we will need to execute it. In the upcoming sections, we will describe different techniques we can use to accomplish that.

Our research focused on amd64 machines. Some small differences might apply for other architectures, but the general concepts should remain the same.
