# Four Bytes of Power: Exploiting CVE-2021-26708 in the Linux kernel

Feb 9, 2021

CVE-2021-26708 is assigned to five race condition bugs in the virtual socket implementation of the Linux kernel. I discovered and fixed them in January 2021. In this article I describe how to exploit them for local privilege escalation on Fedora 33 Server for x86_64, bypassing SMEP and SMAP.

Today I gave [a talk at Zer0Con 2021](http://zer0con.org/#speaker-section) on this topic ([slides](https://a13xp0p0v.github.io/img/CVE-2021-26708.pdf)).

I like this exploit. The race condition can be leveraged for very limited memory corruption, which I gradually turn into arbitrary read/write of kernel memory, and ultimately full power over the system. That's why I titled this article "Four Bytes of Power."

Now the PoC demo [video](https://youtu.be/EC8PFOYOUgU):

## Vulnerabilities

These vulnerabilities are race conditions caused by faulty locking in [`net/vmw_vsock/af_vsock.c`](https://elixir.bootlin.com/linux/v5.10/source/net/vmw_vsock/af_vsock.c). The race conditions were implicitly introduced in November 2019 in the commits that added `VSOCK` multi-transport support. These commits were merged into Linux kernel version `5.5-rc1`.

`CONFIG_VSOCKETS` and `CONFIG_VIRTIO_VSOCKETS` are shipped as kernel modules in all major GNU/Linux distributions. The vulnerable modules are automatically loaded when you create a socket for the `AF_VSOCK` domain:

``` c
    vsock = socket(AF_VSOCK, SOCK_STREAM, 0);
```

Fixing this vulnerability is trivial:

``` diff
 	sk = sock->sk;
 	vsk = vsock_sk(sk);
-	transport = vsk->transport;
 
 	lock_sock(sk);
 
+	transport = vsk->transport;
```

## A bit odd vulnerability disclosure

On January 30, after finishing the PoC exploit, I created the fixing patch and made responsible disclosure to `security@kernel.org`. I got very prompt replies from Linus and Greg, and we settled on this procedure:

1.  Sending my patch to the Linux Kernel Mailing List (LKML) in public.
2.  Merging it upstream and backporting to affected stable trees.
3.  Informing distributions about the security relevance of this issue via the `linux-distros` mailing list.
4.  Making disclosure via `oss-security@lists.openwall.com`, when allowed by the distributions.

The first step is questionable. Linus decided to merge my patch right away without any disclosure embargo because the patch "doesn't look all that different from the kinds of patches we do every day." I obeyed and proposed sending it to the LKML in public. Doing so is important because [anybody can find kernel vulnerability fixes](https://arxiv.org/abs/2009.01694) by filtering kernel commits that didn't appear on the mailing lists.

On February 2, the second version of my patch was merged into `netdev/net.git` and then [came to Linus' tree](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=c518adafa39f37858697ac9309c6cf1805581446). On February 4, Greg applied it to the affected stable trees. Then I immediately informed `linux-distros@vs.openwall.org` that the fixed bugs are exploitable and asked how much time the Linux distributions would need before I did public disclosure.

But I got the following reply:

``` plaintext
    If the patch is committed upstream, then the issue is public.

    Please send to oss-security immediately.
```

## Four bytes of power

This time I chose Fedora 33 Server as the exploitation target, with kernel version `5.10.11-200.fc33.x86_64`. From the beginning, I was determined to bypass SMEP and SMAP.

To sum up, **this race condition may cause write-after-free of a 4-byte controlled value to a 64-byte kernel object at offset 40.** That's quite limited memory corruption. I had a hard time turning it into a real weapon. I'm going to describe the exploit based on its development timeline.

![](https://a13xp0p0v.github.io/img/fork_weapon.jpg)

*The photos come from artifacts in the collection of Russia's [State Hermitage Museum](https://www.hermitagemuseum.org/wps/portal/hermitage?lng=en). I love this wonderful museum!*

1.  64-byte iovec is allocated on the kernel stack, not the heap.

2.  Four bytes at offset 40 overwrite `iovec.iov_len` (not `iovec.iov_base`), so the original approach can't work.

3.  This `iovec` exploitation trick has been dead since Linux kernel version `4.13`. Awesome Al Viro killed it with commit [09fc68dc66f7597b](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=09fc68dc66f7597bdc8898c991609a48f061bed5) back in June 2017:

    ``` plaintext
    we have *NOT* done access_ok() recently enough; we rely upon the
    iovec array having passed sanity checks back when it had been created
    and not nothing having buggered it since.  However, that's very much
    non-local, so we'd better recheck that.
    ```

After exhausting experiments with a handful of other kernel objects suitable for heap spraying, I found the [`msgsnd()`](https://man7.org/linux/man-pages/man2/msgsnd.2.html) syscall. It creates `struct msg_msg` in the kernelspace, see the `pahole` output:

``` plaintext
struct msg_msg {
	struct list_head           m_list;               /*     0    16 */
	long int                   m_type;               /*    16     8 */
	size_t                     m_ts;                 /*    24     8 */
	struct msg_msgseg *        next;                 /*    32     8 */
	void *                     security;             /*    40     8 */

	/* size: 48, cachelines: 1, members: 5 */
	/* last cacheline: 48 bytes */
};
```

That is the message header, which is followed by message data. If `struct msgbuf` in the userspace has a 16-byte `mtext`, the corresponding `msg_msg` is created in the `kmalloc-64` slab cache, just like `struct virtio_vsock_sock`. The 4-byte write-after-free can corrupt the `void *security` pointer at offset 40. Using the `security` field to break Linux security: irony itself!

The `msg_msg.security` field points to the kernel data allocated by `lsm_msg_msg_alloc()` and used by SELinux in the case of Fedora. It is freed by `security_msg_msg_free()` when `msg_msg` is received. Hence corrupting the first half of the `security` pointer (least significant bytes on little-endian `x86_64`) provides **arbitrary free**, which is a much stronger exploit primitive.

![](https://a13xp0p0v.github.io/img/crossbow_weapon.jpg)
