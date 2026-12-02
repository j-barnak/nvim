# The C10K problem

[[Help save the best Linux news source on the web -- subscribe to Linux Weekly News!](http://www.lwn.net)]

It's time for web servers to handle ten thousand clients simultaneously, don't you think? After all, the web is a big place now.

And computers are big, too. You can buy a 1000MHz machine with 2 gigabytes of RAM and an 1000Mbit/sec Ethernet card for $1200 or so. Let's see - at 20000 clients, that's 50KHz, 100Kbytes, and 50Kbits/sec per client. It shouldn't take any more horsepower than that to take four kilobytes from the disk and send them to the network once a second for each of twenty thousand clients. (That works out to $0.08 per client, by the way. Those $100/client licensing fees some operating systems charge are starting to look a little heavy!) So hardware is no longer the bottleneck.

In 1999 one of the busiest ftp sites, cdrom.com, actually handled 10000 clients simultaneously through a Gigabit Ethernet pipe. As of 2001, that same speed is now [being offered by several ISPs](http://www.senteco.com/telecom/ethernet.htm), who expect it to become increasingly popular with large business customers.

And the thin client model of computing appears to be coming back in style -- this time with the server out on the Internet, serving thousands of clients.

With that in mind, here are a few notes on how to configure operating systems and write code to support thousands of clients. The discussion centers around Unix-like operating systems, as that's my personal area of interest, but Windows is also covered a bit.

## Contents

- [The C10K problem](#top)
- [Related Sites](#related)
- [Book to Read First](#books)
- [I/O frameworks](#frameworks)
- [I/O Strategies](#strategies)
  1.  [Serve many clients with each thread, and use nonblocking I/O and **level-triggered** readiness notification](#nb)
      - [The traditional select()](#nb.select)
      - [The traditional poll()](#nb.poll)
      - [/dev/poll](#nb./dev/poll) (Solaris 2.7+)
      - [kqueue](#nb.kqueue) (FreeBSD, NetBSD)
  2.  [Serve many clients with each thread, and use nonblocking I/O and readiness **change** notification](#nb.edge)
      - [epoll](#nb.epoll) (Linux 2.6+)
      - [Polyakov's kevent](#nb.kevent) (Linux 2.6+)
      - [Drepper's New Network Interface](#nb.newni) (proposal for Linux 2.6+)
      - [Realtime Signals](#nb.sigio) (Linux 2.4+)
      - [Signal-per-fd](#nb.sigfd)
      - [kqueue](#nb.kqueue) (FreeBSD, NetBSD)
  3.  [Serve many clients with each thread, and use asynchronous I/O and completion notification](#aio)
  4.  [Serve one client with each server thread](#threaded)
      - [LinuxThreads](#threads.linuxthreads) (Linux 2.0+)
      - [NGPT](#threads.ngpt) (Linux 2.4+)
      - [NPTL](#threads.nptl) (Linux 2.6, Red Hat 9)
      - [FreeBSD threading support](#threads.freebsd)
      - [NetBSD threading support](#threads.netbsd)
      - [Solaris threading support](#threads.solaris)
      - [Java threading support in JDK 1.3.x and earlier](#threads.java)
      - [Note: 1:1 threading vs. M:N threading](#1:1)
  5.  [Build the server code into the kernel](#kio)
  6.  [Bring the TCP stack into userspace](#userspace)
- [Comments](#comments)
- [Limits on open filehandles](#limits.filehandles)
- [Limits on threads](#limits.threads)
- [Java issues](#java) [Updated 27 May 2001]
- [Other tips](#tips)
  - [Zero-Copy](#zerocopy)
  - [The sendfile() system call can implement zero-copy networking.](#sendfile)
  - [Avoid small frames by using writev (or TCP_CORK)](#writev)
  - [Some programs can benefit from using non-Posix threads.](#nativethreads)
  - [Caching your own data can sometimes be a win.](#caching)
- [Other limits](#limits.other)
- [Kernel Issues](#kernel)
- [Measuring Server Performance](#benchmarking)
- [Examples](#examples)
  - [Interesting select()-based servers](#examples.nb.select)
  - [Interesting /dev/poll-based servers](#examples.nb./dev/poll)
  - [Interesting epoll-based servers](#examples.nb.epoll)
  - [Interesting kqueue()-based servers](#examples.nb.kqueue)
  - [Interesting realtime signal-based servers](#examples.nb.sigio)
  - [Interesting thread-based servers](#examples.threaded)
  - [Interesting in-kernel servers](#examples.kio)
- [Other interesting links](#links)

## Related Sites

See Nick Black's execellent [Fast UNIX Servers](http://dank.qemfd.net/dankwiki/index.php/Network_servers) page for a circa-2009 look at the situation.

In October 2003, Felix von Leitner put together an excellent [web page](http://bulk.fefe.de/scalability/) and [presentation](http://bulk.fefe.de/scalable-networking.pdf) about network scalability, complete with benchmarks comparing various networking system calls and operating systems. One of his observations is that the 2.6 Linux kernel really does beat the 2.4 kernel, but there are many, many good graphs that will give the OS developers food for thought for some time. (See also the [Slashdot](http://developers.slashdot.org/developers/03/10/19/0130256.shtml?tid=106&tid=130&tid=185&tid=190) comments; it'll be interesting to see whether anyone does followup benchmarks improving on Felix's results.)

## Book to Read First

If you haven't read it already, go out and get a copy of [Unix Network Programming : Networking Apis: Sockets and Xti (Volume 1)](http://www.amazon.com/exec/obidos/ASIN/013490012X/) by the late W. Richard Stevens. It describes many of the I/O strategies and pitfalls related to writing high-performance servers. It even talks about the ['thundering herd'](http://www.citi.umich.edu/projects/linux-scalability/reports/accept.html) problem. And while you're at it, go read [Jeff Darcy's notes on high-performance server design](http://pl.atyp.us/content/tech/servers.html).

(Another book which might be more helpful for those who are \*using\* rather than \*writing\* a web server is [Building Scalable Web Sites](http://www.amazon.com/gp/product/0596102356) by Cal Henderson.)

### I/O frameworks

Prepackaged libraries are available that abstract some of the techniques presented below, insulating your code from the operating system and making it more portable.

- [ACE](http://www.cs.wustl.edu/~schmidt/ACE.html), a heavyweight C++ I/O framework, contains object-oriented implementations of some of these I/O strategies and many other useful things. In particular, his Reactor is an OO way of doing nonblocking I/O, and Proactor is an OO way of doing asynchronous I/O.
- [ASIO](http://asio.sf.net) is an C++ I/O framework which is becoming part of the Boost library. It's like ACE updated for the STL era.
- [libevent](http://monkey.org/~provos/libevent) is a lightweight C I/O framework by Niels Provos. It supports kqueue and select, and soon will support poll and epoll. It's level-triggered only, I think, which has both good and bad sides. Niels has [a nice graph of time to handle one event](http://monkey.org/~provos/libevent/libevent-benchmark.jpg) as a function of the number of connections. It shows kqueue and sys_epoll as clear winners.
- My own attempts at lightweight frameworks (sadly, not kept up to date):
  - [Poller](https://www.kegel.com/dkftpbench/Poller_bench.html) is a lightweight C++ I/O framework that implements a level-triggered readiness API using whatever underlying readiness API you want (poll, select, /dev/poll, kqueue, or sigio). It's useful for [benchmarks that compare the performance of the various APIs.](https://www.kegel.com/dkftpbench/Poller_bench.html) This document links to Poller subclasses below to illustrate how each of the readiness APIs can be used.
  - [rn](https://www.kegel.com/rn/) is a lightweight C I/O framework that was my second try after Poller. It's lgpl (so it's easier to use in commercial apps) and C (so it's easier to use in non-C++ apps). It was used in some commercial products.
- Matt Welsh wrote [a paper](http://www.cs.berkeley.edu/~mdw/papers/events.pdf) in April 2000 about how to balance the use of worker thread and event-driven techniques when building scalable servers. The paper describes part of his Sandstorm I/O framework.
- [Cory Nelson's Scale! library](http://svn.sourceforge.net/viewcvs.cgi/*checkout*/int64/scale/readme.txt) - an async socket, file, and pipe I/O library for Windows
