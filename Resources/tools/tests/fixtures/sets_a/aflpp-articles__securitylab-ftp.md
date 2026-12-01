This is a two-part series on socket-based fuzzing. The second part is available [here](https://securitylab.github.com/resources/fuzzing-sockets-FreeRDP/), where I delve into [FreeRDP](http://www.freerdp.com/), the widely used open source implementation of the Remote Desktop Protocol (RDP).

In this post, I’ll share the results of the first part of my socket-based fuzzing research. I’ll cover my fuzzing analysis of three widely-used FTP servers as a practical example, and I’ll detail the vulnerabilities that resulted from this effort.

The choice of FTP protocol is based on the following reasons:

- FTP is one of the most widely-used network protocols and has a long history
- It makes use of parallel communication channels (both command and data channels)
- It’s an interactive file server, allowing for file changes on the server-side
- It’s a plain text protocol which isn’t optimal for fuzzing in principle (and I like challenges!)

I ‘ll also include some tips on how to deal with any source code changes to be able to fuzz software that makes uses of sockets using [AFL++](https://github.com/AFLplusplus/AFLplusplus).

## Selected servers and results

To start, I made use of the [SHODAN](https://www.shodan.io/) API to select the most relevant FTP servers from the options of available open source FTP servers. I selected the FTP servers that had the highest number of publicly-exposed instances:

- **[Pure-FTPd](https://www.pureftpd.org/project/pure-ftpd/)**: the most popular Linux ftpd
- **[BFtpd](http://bftpd.sourceforge.net/)**: very popular ftpd for embedded systems
- **[ProFtpd](http://www.proftpd.org/)**: Oldest of the three, but still a popular Linux ftpd

As a result of this effort, I reported the following bugs:

|  |  |  |
|----|----|----|
| Software | CVE | Type |
| Pure-FTPd | CVE-2019-20176 | Stack exhaustion in listdir (remote DoS) |
| Pure-FTPd | CVE-2020-9274 | Uninitialized pointer in diraliases linked-list |
| Pure-FTPd | Not assigned | Broken SQL sanitizer in pw_pgsql_connect |
| Pure-FTPd | CVE-2020-9365 | OOB read in pure_strcmp |
| Bftpd | CVE-2020-6162 | OOB read in in hidegroups_init() |
| Bftpd | CVE-2020-6835 | Multiple int-to-bool casting vulnerabilities, leading to heap overflow |
| ProFTPd | CVE-2020-9272 | OOB read in mod_cap |
| ProFTPd | CVE-2020-9273 | Use-after-free vulnerability in memory pools during data transfer |

## Fuzzing tips

When you want to fuzz software that uses sockets to obtain input, the first step to solving the problem generally involves making some source code changes to facilitate fuzzing. The fuzzing process is usually straightforward when the input is file based, as might be the case with image libraries such as libpng, libjpg, etc. In these cases, few or no changes to the targeted source code are required.

However, when dealing with networked, interactive servers (such as FTP servers), where the requests we send may cause all sorts of system state changes (uploads, downloads, parallel tasks, etc.), the process is not that simple.

A possible approach for such cases would be to make use of something like Preeny. [Preeny](https://github.com/zardus/preeny) is a set of preloaded libraries which help to simplify fuzzing and “pwning” tasks. Among other capabilities, Preeny allows you to **de-socket** software, i.e. redirecting socket data flow from/to `stdin` and `stdout`.

While it’s true that Preeny is a handy tool, its approach to de-socketing can remove the kind of granularity required to address the peculiarities of your fuzzing target. Every piece of software is unique, and we often want a high level of control over how and where to influence input and process state when fuzzing software to ensure we get the required amount of surface coverage. Because of this, I usually choose the manual source modification approach, which gives me greater flexibility in dealing with corner cases.

What follows are some practical tips to help you address common challenges when you start with socket based fuzzing, in the context of our FTP case study.

### Sockets

Our FTP fuzzing will mainly focus on the **command channel**, which is the channel we use for transmitting FTP commands and receiving command responses.

In the Linux case it’s usually very simple to swap a network endpoint backed file descriptor for a file backed file descriptor without having to rewrite too much of the code.

![Changes in ProFTPD code: turning a network file descriptor into a regular file descriptor](https://securitylab.github.com/assets/img/post-images/fuzzingsockets/fs-1.png)

### Bye bye forks

Most Linux network server software uses a multi-process architecture. The parent server process listens for client connections and it forks a child process for each one of these connections. This mechanism also offers an opportunity for privilege separation between a privileged parent process and its child processes, as child processes can drop privileges without affecting the parent process.

However, AFL is unable to handle multi-process applications since it only detects signals generated by the parent process. For this reason, we need to transform our multi-process application into a single-process application. That implies we have to disable any `fork(2)` calls.

In some cases this functionality is already offered by the software itself. For example, here’s a look at the `nofork` option in ProFTPd:

> The `nofork` option prevents `proftpd` from using the `fork(2)` system call turning `proftpd` into a single-process server

``` plaintext
    $ ./configure --enable-devel=coredump:nodaemon:nofork:profile:stacktrace ...
```

In the absence of any such options, to avoid `fork(2)`, we just delete the actual `fork(2)` invocation and hardcode a return value of `0` which will continue down the intended child process execution path:

![Changes in PureFTPd: fork commented](https://securitylab.github.com/assets/img/post-images/fuzzingsockets/fs-16.png)

### `chroot` and permissions

The majority of FTP server attack surface is only available post authentication. For this reason, we must make sure that the fuzzer is authenticating successfully to the target FTP server. For this purpose, I added a `fuzzing` user to the system which is used to authenticate to the target FTP server process and I add this user authentication into my input corpus and my fuzzing dictionary.

Once the user is logged in, the FTP server usually calls `chroot(2)` to change the effective root directory for the process. This presents us with some obstacles as it may prevent our target process from accessing data we want it to be able to access.

For example, the child process path may drop privileges and we may no longer be able to access the AFL `.cur_input` file. To address this, the following is a simple example in which we just set the file world readable/writable/executable:

![Changes in ProFTPd: Changing .cur_input permissions](https://securitylab.github.com/assets/img/post-images/fuzzingsockets/fs-17.png)

## Next stop: FreeRDP

In the [next episode of this research](https://securitylab.github.com/resources/fuzzing-sockets-FreeRDP/), I’ll delve into [FreeRDP](http://www.freerdp.com/), the widely used open source implementation of the Remote Desktop Protocol (RDP).

## Acknowledgments

I want to thank the developers of PureFTPd, BFTPd, and ProFTPD for their close collaboration on addressing these bugs. They fixed these issues in record time and it was a pleasure working with them!

Take a look at the tools and references I used throughout this post for further reading:

- [PureFTPd](https://www.pureftpd.org/project/pure-ftpd/)
- [Bftpd](http://bftpd.sourceforge.net/)
- [ProFTPD](http://www.proftpd.org/)
- [AFL++](https://github.com/AFLplusplus/AFLplusplus)
