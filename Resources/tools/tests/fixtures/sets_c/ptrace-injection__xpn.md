# Linux ptrace introduction AKA injecting into sshd for fun

Posted on 19th April 2017

If there is one thing I’ve come to appreciate over this past few weeks, it’s just how much support you are provided from the Win32 API. That being said, I wanted to tackle some Linux process injection, with the aim of loading a shared object into another process address space without having to resort to LD_PRELOAD, or stopping the process.

The goal I set myself was quite simple, could I recover plain text credentials from the sshd process using ptrace. Granted, this is a bit of an arbitrary goal, as there are many other ways to achieve the same result much more effectively (and with much less chance of SEGV), but I thought it would be cool to see this in action.

### What is Ptrace

For anyone who has looked at process injection on Windows, you will probably be familiar with the VirtualAllocEx(), WriteProcessMemory(), ReadProcessMemory(), and CreateRemoteThread() suite of calls. These are the common set of API methods used to allocate and execute a thread in another process. In the Linux world, the kernel exposes ptrace, which offers debuggers the ability to interfere with a running process.

Ptrace offers a number of useful operations for debugging, including:

- PTRACE_ATTACH - Allows one process to attach itself to another for debugging, pausing the remote process.
- PTRACE_PEEKTEXT - Allows the reading of memory from another process address space.
- PTRACE_POKETEXT - Allows the writing of memory to another process address space.
- PTRACE_GETREGS - Reads the current set of processor registers from a process.
- PTRACE_SETREGS - Writes to the current set of processor registers of a process.
- PTRACE_CONT - Resumes the execution of an attached process.

Whilst this isn’t an exhaustive list of ptrace functionality, the difficulty I found coming from a Win32 background was the lack of supporting functions. For example, in Windows you can allocate memory in a process via VirtualAllocEx, in which you are provided with a pointer to a freshly allocated space to write your warez. In ptrace however, this doesn’t appear to exist, which means you have to improvise when wanting to do something like inject code into another process.

That being said, let’s walk through how we can achieve control over another process using ptrace.

### Ptrace Concepts

When beginning a typical session, the first thing that we want to do is attach to the process that we will be targeting. To do this, we call ptrace with the PTRACE_ATTACH parameter:

```
ptrace(PTRACE_ATTACH, pid, NULL, NULL);
```

This call is pretty straight forward, it takes the PID of the process we want to target. When called, a SIGSTOP is sent, resulting in the process pausing its execution.

### Injecting into SSH

*I should probably warn you that there is of course the possibility of crashing sshd for other users, so be careful, and obviously please don’t test this on a live system or a system you are remotely SSH’d into :D*

*Additionally, there are a number of better ways to achieve a similar effect, I illustrate this technique purely as a fun way to show ptrace’s power (and it beats injecting a Hello World ;)*

If you would like to follow along, I would suggest taking a look at the final code [here](https://github.com/xpn/ssh-inject).

So one thing that I wanted to do was to recover username and password combinations from a running sshd process when a user authenticates. Reviewing the sshd source code, we can see the following:

<https://github.com/openssh/openssh-portable/blob/master/auth-passwd.c>

```
/*
 * Tries to authenticate the user using password.  Returns true if
 * authentication succeeds.
 */
 int
 auth_password(Authctxt *authctxt, const char *password)
 {
  ...
 }
```

To make sure we are targeting the child processes of sshd, I settled on a method of scanning the procfs filesystem for the “stats” file holding a PPID of the sshd process. When found, our injector will be run against this new process.

There is actually a benefit of doing our injection in this way. If the worst does happen and your injected code causes a SIGSEGV, you are only killing the child process, and not the main sshd daemon parent process. It’s not much of a consolation, but it makes debugging a whole lot easier :D

### Injector in action

OK, let’s see a demo of this thing in action…

The finished code can be downloaded from github [here](https://github.com/xpn/ssh-inject).

Hopefully this journey gives you enough information to start tackling ptrace yourself. If you have any further comments or questions, you can find me hanging out in the usual places.

I would like to pass my thanks to the following people and sites, which helped me to understand ptrace beyond the wall of text that is the ptrace man pages:

- Gaffe23’s de-facto standard linux inject toolset - <https://github.com/gaffe23/linux-inject>
- EvilSocket’s awesome write-up on process injection - <https://www.evilsocket.net/2015/05/01/dynamically-inject-a-shared-library-into-a-running-process-on-androidarm/>
