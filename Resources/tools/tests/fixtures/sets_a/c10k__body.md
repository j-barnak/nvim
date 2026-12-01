### 2. Serve many clients with each thread, and use nonblocking I/O and readiness **change** notification

Readiness change notification (or edge-triggered readiness notification) means you give the kernel a file descriptor, and later, when that descriptor transitions from *not ready* to *ready*, the kernel notifies you somehow. It then assumes you know the file descriptor is ready, and will not send any more readiness notifications of that type for that file descriptor until you do something that causes the file descriptor to no longer be ready (e.g. until you receive the EWOULDBLOCK error on a send, recv, or accept call, or a send or recv transfers less than the requested number of bytes).

When you use readiness change notification, you must be prepared for spurious events, since one common implementation is to signal readiness whenever any packets are received, regardless of whether the file descriptor was already ready.

This is the opposite of "[level-triggered](#nb)" readiness notification. It's a bit less forgiving of programming mistakes, since if you miss just one event, the connection that event was for gets stuck forever. Nevertheless, I have found that edge-triggered readiness notification made programming nonblocking clients with OpenSSL easier, so it's worth trying.

[[Banga, Mogul, Drusha '99]](http://www.cs.rice.edu/~druschel/usenix99event.ps.gz) described this kind of scheme in 1999.

There are several APIs which let the application retrieve 'file descriptor became ready' notifications:

- **kqueue()** This is the recommended edge-triggered poll replacement for FreeBSD (and, soon, NetBSD).

  FreeBSD 4.3 and later, and [NetBSD-current as of Oct 2002](http://kerneltrap.org/node.php?id=472), support a generalized alternative to poll() called [kqueue()/kevent()](http://www.FreeBSD.org/cgi/man.cgi?query=kqueue&apropos=0&sektion=0&manpath=FreeBSD+5.0-current&format=html); it supports both edge-triggering and level-triggering. (See also [Jonathan Lemon's page](http://people.freebsd.org/~jlemon/) and his [BSDCon 2000 paper on kqueue()](http://people.freebsd.org/~jlemon/papers/kqueue.pdf).)

  Like /dev/poll, you allocate a listening object, but rather than opening the file /dev/poll, you call kqueue() to allocate one. To change the events you are listening for, or to get the list of current events, you call kevent() on the descriptor returned by kqueue(). It can listen not just for socket readiness, but also for plain file readiness, signals, and even for I/O completion.

  **Note:** as of October 2000, the threading library on FreeBSD does not interact well with kqueue(); evidently, when kqueue() blocks, the entire process blocks, not just the calling thread.

  See [Poller_kqueue](https://www.kegel.com/dkftpbench/doc/Poller_kqueue.html) ([cc](https://www.kegel.com/dkftpbench/dkftpbench-0.44/Poller_kqueue.cc), [h](https://www.kegel.com/dkftpbench/dkftpbench-0.44/Poller_kqueue.h), [benchmarks](https://www.kegel.com/dkftpbench/Poller_bench.html)) for an example of how to use kqueue() interchangeably with many other readiness notification schemes.

  Examples and libraries using kqueue():

  - [PyKQueue](http://people.freebsd.org/~dwhite/PyKQueue/) -- a Python binding for kqueue()
  - [Ronald F. Guilmette's example echo server](http://www.monkeys.com/kqueue/echo.c); see also [his 28 Sept 2000 post on freebsd.questions](http://groups.yahoo.com/group/freebsd-questions/message/223580).

- **epoll**  
  This is the recommended edge-triggered poll replacement for the 2.6 Linux kernel.

  On 11 July 2001, Davide Libenzi proposed an alternative to realtime signals; his patch provides what he now calls [/dev/epoll www.xmailserver.org/linux-patches/nio-improve.html](http://www.xmailserver.org/linux-patches/nio-improve.html). This is just like the realtime signal readiness notification, but it coalesces redundant events, and has a more efficient scheme for bulk event retrieval.

  Epoll was merged into the 2.5 kernel tree as of 2.5.46 after its interface was changed from a special file in /dev to a system call, sys_epoll. A patch for the older version of epoll is available for the 2.4 kernel.

  There was a lengthy debate about [unifying epoll, aio, and other event sources](http://marc.theaimsgroup.com/?l=linux-kernel&m=103607925020720&w=2) on the linux-kernel mailing list around Halloween 2002. It may yet happen, but Davide is concentrating on firming up epoll in general first.

- Polyakov's kevent (Linux 2.6+) News flash: On 9 Feb 2006, and again on 9 July 2006, Evgeniy Polyakov posted patches which seem to unify epoll and aio; his goal is to support network AIO. See:
  - [the LWN article about kevent](http://lwn.net/Articles/172844/)
  - [his July announcement](http://lkml.org/lkml/2006/7/9/82)
  - [his kevent page](http://tservice.net.ru/~s0mbre/old/?section=projects&item=kevent)
  - [his naio page](http://tservice.net.ru/~s0mbre/old/?section=projects&item=naio)
  - [some recent discussion](http://thread.gmane.org/gmane.linux.network/37595/focus=37673)

- Drepper's New Network Interface (proposal for Linux 2.6+)  
  At OLS 2006, Ulrich Drepper proposed a new high-speed asynchronous networking API. See:
  - his paper, "[The Need for Asynchronous, Zero-Copy Network I/O](http://people.redhat.com/drepper/newni.pdf)"
  - [his slides](http://people.redhat.com/drepper/newni-slides.pdf)
  - [LWN article from July 22](http://lwn.net/Articles/192410/)

- **Realtime Signals**  
  This is the recommended edge-triggered poll replacement for the 2.4 Linux kernel.

  The 2.4 linux kernel can deliver socket readiness events via a particular realtime signal. Here's how to turn this behavior on:

  ```
  /* Mask off SIGIO and the signal you want to use. */
  sigemptyset(&sigset);
  sigaddset(&sigset, signum);
  sigaddset(&sigset, SIGIO);
  sigprocmask(SIG_BLOCK, &m_sigset, NULL);
  /* For each file descriptor, invoke F_SETOWN, F_SETSIG, and set O_ASYNC. */
  fcntl(fd, F_SETOWN, (int) getpid());
  fcntl(fd, F_SETSIG, signum);
  flags = fcntl(fd, F_GETFL);
  flags |= O_NONBLOCK|O_ASYNC;
  fcntl(fd, F_SETFL, flags);
  ```

  This sends that signal when a normal I/O function like read() or write() completes. To use this, write a normal poll() outer loop, and inside it, after you've handled all the fd's noticed by poll(), you loop calling [sigwaitinfo()](http://www.opengroup.org/onlinepubs/007908799/xsh/sigwaitinfo.html).  
  If sigwaitinfo or sigtimedwait returns your realtime signal, siginfo.si_fd and siginfo.si_band give almost the same information as pollfd.fd and pollfd.revents would after a call to poll(), so you handle the i/o, and continue calling sigwaitinfo().  
  If sigwaitinfo returns a traditional SIGIO, the signal queue overflowed, so you [flush the signal queue by temporarily changing the signal handler to SIG_DFL](http://www.cs.helsinki.fi/linux/linux-kernel/Year-1999/1999-41/0644.html), and break back to the outer poll() loop.

  See [Poller_sigio](https://www.kegel.com/dkftpbench/doc/Poller_sigio.html) ([cc](https://www.kegel.com/dkftpbench/dkftpbench-0.44/Poller_sigio.cc), [h](https://www.kegel.com/dkftpbench/dkftpbench-0.44/Poller_sigio.h)) for an example of how to use rtsignals interchangeably with many other readiness notification schemes.

  See [Zach Brown's phhttpd](#phhttpd) for example code that uses this feature directly. (Or don't; phhttpd is a bit hard to figure out...)

  [[Provos, Lever, and Tweedie 2000](http://www.citi.umich.edu/techreports/reports/citi-tr-00-7.ps.gz)] describes a recent benchmark of phhttpd using a variant of sigtimedwait(), sigtimedwait4(), that lets you retrieve multiple signals with one call. Interestingly, the chief benefit of sigtimedwait4() for them seemed to be it allowed the app to gauge system overload (so it could [behave appropriately](#overload)). (Note that poll() provides the same measure of system overload.)

- **Signal-per-fd**  
  Chandra and Mosberger proposed a modification to the realtime signal approach called "signal-per-fd" which reduces or eliminates realtime signal queue overflow by coalescing redundant events. It doesn't outperform epoll, though. Their paper ( [www.hpl.hp.com/techreports/2000/HPL-2000-174.html](http://www.hpl.hp.com/techreports/2000/HPL-2000-174.html)) compares performance of this scheme with select() and /dev/poll.

  [Vitaly Luban announced a patch implementing this scheme on 18 May 2001](http://boudicca.tux.org/hypermail/linux-kernel/2001week20/1353.html); his patch lives at [www.luban.org/GPL/gpl.html](http://www.luban.org/GPL/gpl.html). (Note: as of Sept 2001, there may still be stability problems with this patch under heavy load. [dkftpbench](https://www.kegel.com/dkftpbench) at about 4500 users may be able to trigger an oops.)

  See [Poller_sigfd](https://www.kegel.com/dkftpbench/doc/Poller_sigfd.html) ([cc](https://www.kegel.com/dkftpbench/dkftpbench-0.44/Poller_sigfd.cc), [h](https://www.kegel.com/dkftpbench/dkftpbench-0.44/Poller_sigfd.h)) for an example of how to use signal-per-fd interchangeably with many other readiness notification schemes.

#### NGPT: Next Generation Posix Threads for Linux

[NGPT](http://www-124.ibm.com/pthreads/) is a project started by IBM to bring good Posix-compliant thread support to Linux. It's at stable version 2.2 now, and works well... but the NGPT team has [announced](http://www-124.ibm.com/pthreads/docs/announcement) that they are putting the NGPT codebase into support-only mode because they feel it's "the best way to support the community for the long term". The NGPT team will continue working to improve Linux thread support, but now focused on improving NPTL. (Kudos to the NGPT team for their good work and the graceful way they conceded to NPTL.)

#### FreeBSD threading support

FreeBSD supports both LinuxThreads and a userspace threading library. Also, a M:N implementation called KSE was introduced in FreeBSD 5.0. For one overview, see [www.unobvious.com/bsd/freebsd-threads.html](http://www.unobvious.com/bsd/freebsd-threads.html).

On 25 Mar 2003, [Jeff Roberson posted on freebsd-arch](http://docs.freebsd.org/cgi/getmsg.cgi?fetch=121207+0+archive/2003/freebsd-arch/20030330.freebsd-arch):

> *... Thanks to the foundation provided by Julian, David Xu, Mini, Dan Eischen, and everyone else who has participated with KSE and libpthread development Mini and I have developed a 1:1 threading implementation. This code works in parallel with KSE and does not break it in any way. It actually helps bring M:N threading closer by testing out shared bits. ...*

And in July 2006, [Robert Watson proposed that the 1:1 threading implementation become the default in FreeBsd 7.x](http://marc.theaimsgroup.com/?l=freebsd-threads&m=115191979412894&w=2):

> *I know this has been discussed in the past, but I figured with 7.x trundling forward, it was time to think about it again. In benchmarks for many common applications and scenarios, libthr demonstrates significantly better performance over libpthread... libthr is also implemented across a larger number of our platforms, and is already libpthread on several. The first recommendation we make to MySQL and other heavy thread users is "Switch to libthr", which is suggestive, also! ... So the strawman proposal is: make libthr the default threading library on 7.x.*

## Limits on open filehandles

- Any Unix: the limits set by ulimit or setrlimit.

- Solaris: see [the Solaris FAQ, question 3.46](http://www.wins.uva.nl/pub/solaris/solaris2/Q3.46.html) (or thereabouts; they renumber the questions periodically).

- FreeBSD:

  Edit /boot/loader.conf, add the line

  ```
  set kern.maxfiles=XXXX
  ```

  where XXXX is the desired system limit on file descriptors, and reboot. Thanks to an anonymous reader, who wrote in to say he'd achieved far more than 10000 connections on FreeBSD 4.3, and says

  > "FWIW: You can't actually tune the maximum number of connections in FreeBSD trivially, via sysctl.... You have to do it in the /boot/loader.conf file.  
  > The reason for this is that the zalloci() calls for initializing the sockets and tcpcb structures zones occurs very early in system startup, in order that the zone be both type stable and that it be swappable.  
  > You will also need to set the number of mbufs much higher, since you will (on an unmodified kernel) chew up one mbuf per connection for tcptempl structures, which are used to implement keepalive."

  Another reader says

  > "As of FreeBSD 4.4, the tcptempl structure is no longer allocated; you no longer have to worry about one mbuf being chewed up per connection."

  See also:

  - [the FreeBSD handbook](http://www.freebsd.org/doc/en_US.ISO8859-1/books/handbook/configtuning-kernel-limits.html)
  - [SYSCTL TUNING](http://www.freebsd.org/cgi/man.cgi?query=tuning#SYSCTL+TUNING), [LOADER TUNABLES](http://www.freebsd.org/cgi/man.cgi?query=tuning#LOADER+TUNABLES), and [KERNEL CONFIG TUNING](http://www.freebsd.org/cgi/man.cgi?query=tuning#KERNEL+CONFIG+TUNING) in 'man tuning'
  - [The Effects of Tuning a FreeBSD 4.3 Box for High Performance](http://www.daemonnews.org/200108/benchmark.html), Daemon News, Aug 2001
  - [postfix.org tuning notes](http://www.postfix.org/faq.html#moby-freebsd), covering FreeBSD 4.2 and 4.4
  - [the Measurement Factory's notes](http://www.measurement-factory.com/docs/FreeBSD/), circa FreeBSD 4.3

- OpenBSD: A reader says

  > "In OpenBSD, an additional tweak is required to increase the number of open filehandles available per process: the openfiles-cur parameter in [/etc/login.conf](http://www.freebsd.org/cgi/man.cgi?query=login.conf&manpath=OpenBSD+3.1) needs to be increased. You can change kern.maxfiles either with sysctl -w or in sysctl.conf but it has no effect. This matters because as shipped, the login.conf limits are a quite low 64 for nonprivileged processes, 128 for privileged."

- Linux: See [Bodo Bauer's /proc documentation](http://asc.di.fct.unl.pt/~jml/mirror/Proc/). On 2.4 kernels:

  ```
  echo 32768 > /proc/sys/fs/file-max
  ```

  increases the system limit on open files, and

  ```
  ulimit -n 32768
  ```

  increases the current process' limit.

  On 2.2.x kernels,

  ```
  echo 32768 > /proc/sys/fs/file-max
  echo 65536 > /proc/sys/fs/inode-max
  ```

  increases the system limit on open files, and

  ```
  ulimit -n 32768
  ```

  increases the current process' limit.

  I verified that a process on Red Hat 6.0 (2.2.5 or so plus patches) can open at least 31000 file descriptors this way. Another fellow has verified that a process on 2.2.12 can open at least 90000 file descriptors this way (with appropriate limits). The upper bound seems to be available memory.  
  Stephen C. Tweedie [posted](http://www.linuxhq.com/lnxlists/linux-kernel/lk_9909_02/msg01092.html) about how to set ulimit limits globally or per-user at boot time using initscript and pam_limit.  
  In older 2.2 kernels, though, the number of open files per process is still limited to 1024, even with the above changes.  
  See also [Oskar's 1998 post](http://www.dejanews.com/getdoc.xp?AN=313316592), which talks about the per-process and system-wide limits on file descriptors in the 2.0.36 kernel.

## Kernel Issues

For Linux, it looks like kernel bottlenecks are being fixed constantly. See [Linux Weekly News](http://lwn.net), [Kernel Traffic](http://www.kt.opensrc.org/), [the Linux-Kernel mailing list](http://marc.theaimsgroup.com/?l=linux-kernel), and [my Mindcraft Redux page](https://www.kegel.com/mindcraft_redux.html).

In March 1999, Microsoft sponsored a benchmark comparing NT to Linux at serving large numbers of http and smb clients, in which they failed to see good results from Linux. See also [my article on Mindcraft's April 1999 Benchmarks](https://www.kegel.com/mindcraft_redux.html) for more info.

See also [The Linux Scalability Project](http://www.citi.umich.edu/projects/citi-netscape/). They're doing interesting work, including [Niels Provos' hinting poll patch](http://linuxwww.db.erau.edu/mail_archives/linux-kernel/May_99/4105.html), and some work on the [thundering herd problem](http://www.citi.umich.edu/projects/linux-scalability/reports/accept.html).

See also [Mike Jagdis' work on improving select() and poll()](http://www.purplet.demon.co.uk/linux/select/); here's [Mike's post](http://www.linuxhq.com/lnxlists/linux-kernel/lk_9909_01/msg00964.html) about it.

[Mohit Aron (aron@cs.rice.edu) writes that rate-based clocking in TCP can improve HTTP response time over 'slow' connections by 80%.](http://www.linuxhq.com/lnxlists/linux-kernel/lk_9910_02/msg00889.html)

## Translations

[Belorussian translation](http://ucallweconn.net/be/c10k-be) provided by Patric Conrad at [Ucallweconn](http://ucallweconn.net/)

------------------------------------------------------------------------

## Changelog

```
2011/07/21
Added nginx.org

$Log: c10k.html,v $
Revision 1.212  2006/09/02 14:52:13  dank
added asio

Revision 1.211  2006/07/27 10:28:58  dank
Link to Cal Henderson's book.

Revision 1.210  2006/07/27 10:18:58  dank
Listify polyakov links, add Drepper's new proposal, note that FreeBSD 7 might move to 1:1

Revision 1.209  2006/07/13 15:07:03  dank
link to Scale! library, updated Polyakov links

Revision 1.208  2006/07/13 14:50:29  dank
Link to Polyakov's patches

Revision 1.207  2003/11/03 08:09:39  dank
Link to Linus's message deprecating the idea of aio_open

Revision 1.206  2003/11/03 07:44:34  dank
link to userver

Revision 1.205  2003/11/03 06:55:26  dank
Link to Vivek Pei's new Flash paper, mention great specweb99 score
```

------------------------------------------------------------------------

*Copyright 1999-2018 Dan Kegel*  
dank@kegel.com  
Last updated: 5 February 2014  
(minor correction: 28 May 2019)  
[[Return to www.kegel.com]](http://www.kegel.com)
