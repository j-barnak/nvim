# [corCTF 2021] Wall Of Perdition: Utilizing msg_msg Objects For Arbitrary Read And Arbitrary Write In The Linux Kernel

Wall of Perdition is the second and harder part of a two part series of kernel exploitation challenges designed by [FizzBuzz101](https://www.willsroot.io/) and me for [corCTF 2021](https://ctftime.org/event/1364). You can find the writeup for the first part, [Fire of Salvation](https://www.willsroot.io/2021/08/corctf-2021-fire-of-salvation-writeup.html), on his blog. Unfortunately, both challenges during competition remained unsolved. Wall of Perdition consists of a vulnerable Linux Kernel Module, the bug is a 0x30 bytes Use After Free Write in kmalloc-64. With this challenge, we present a new approach to transform the Linux kernel’s IPC mechanism, more specifically, message operations, in an exploitation toolkit. Let’s get started!

## Overview

For this challenge, we decided to write a kernel firewall, based on [NetFilter](https://linux-kernel-labs.github.io/refs/heads/master/labs/networking.html#netfilter), controllable from user space via [ioctl()](https://linux.die.net/man/2/ioctl). A user can `add rules`, `edit rules`, `delete rules` and `duplicate rules` (from inbound list to outbound list and vice versa).

The firewall is based on NetFilter and it is using two [NetFilter hooks](https://wiki.nftables.org/wiki-nftables/index.php/Netfilter_hooks), a `prerouting hook` to filter incoming packets ([line 104](#hl-0-104)) and a `postrouting hook` to filter outgoing packets ([line 111](#hl-0-111)). For this reason in the source code there are two lists of pointers to rules, `firewall_rules_in` ([line 86](#hl-0-86)) and `firewall_rules_out`. ([line 87](#hl-0-87)) Each list can contain up to 128 pointers to rules.

![debug](https://syst3mfailure.io/wall-of-perdition/assets/images/nf_hooks.png)

The request format to interact with the firewall is defined by the type `user_rule_t` ([line 69](#hl-0-69)). IP address and Netmask are sent to the kernel in character buffers and are subsequently converted to integers in kernel space as we can see in `add_rule()` ([line 209](#hl-0-209), [217](#hl-0-217)) and `edit_rule()` ([line 270](#hl-0-270), [276](#hl-0-276)).

The kernel offers two syscalls to perform Inter Process Communication using messages, [msgsnd()](https://linux.die.net/man/2/msgsnd) and [msgrcv()](https://linux.die.net/man/2/msgrcv), respectively used to send messages to, and receive messages from a message queue.

A message in kernel space is composed by two parts, a message header, described by the structure [msg_msg](https://elixir.bootlin.com/linux/v5.8/source/include/linux/msg.h#L9) and message data, following immediately afterwards. Here is the `msg_msg` structure:

``` c
struct msg_msg {
    struct list_head m_list;
    long m_type;
    size_t m_ts;      /* message text size */
    struct msg_msgseg *next;
    void *security;
    /* the actual message follows immediately */
};
```

Of course in our case, we only have a single segment, so its pointer to the next segment will be NULL.

Here is our message in kernel memory:

![debug](https://syst3mfailure.io/wall-of-perdition/assets/images/msg_msg.png)

And here is the corresponding segment:

![debug](https://syst3mfailure.io/wall-of-perdition/assets/images/msg_msgseg.png)

Now let’s see what happens when we use `msgrcv()` to receive the message:

``` c
void *memdump = malloc(0x1fc8);
msgrcv(qid, memdump, 0x1fc8, 1, IPC_NOWAIT | MSG_NOERROR);
```

First, the kernel calls [do_msgrcv()](https://elixir.bootlin.com/linux/v5.8/source/ipc/msg.c#L1090), setting its sixth argument, the `msg_handler()` function pointer, to [do_msg_fill()](https://elixir.bootlin.com/linux/v5.8/source/ipc/msg.c#L1018) as we can see in [ksys_msgrcv()](https://elixir.bootlin.com/linux/v5.8/source/ipc/msg.c#L1256):

``` c
long ksys_msgrcv(int msqid, struct msgbuf __user *msgp, size_t msgsz,
            long msgtyp, int msgflg)
{
    return do_msgrcv(msqid, msgp, msgsz, msgtyp, msgflg, do_msg_fill);
}
```
