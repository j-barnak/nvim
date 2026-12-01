![](https://xairy.io/images/content/syzkaller-external-network/cover.png)

How would an attacker remotely take over a personal Linux or Android device? Send a malicious link and get code execution through the browser? Or target a messenger or an email client? Well, how about sending a series of network packets and owning the kernel directly 😋

This article covers my experience with fuzzing the Linux kernel externally over the network. I’ll explain how I extended a kernel fuzzer called [syzkaller](https://github.com/google/syzkaller) for this purpose and show off the found bugs. The article also includes an introduction to syzkaller and its advanced feature — pseudo-syscalls.

Sadly, to find that one bug to take over the Internet — I failed. But I did manage to find a one-shot RCE in a non-public kernel flavor.

## 🎬 Introduction

### 🖼 Background

> I’ll be calling remotely-triggerable bugs simply “remote” for the rest of the article.

Let’s start with a bit of background information on remotely-triggerable bugs, fuzzing, and syzkaller.

**Remote bugs**. Whenever a Linux machine receives a packet over the network, it needs to understand what to do with it. For example, for a TCP packet, the machine needs to know to which application the packet should be delivered. This is done by the kernel: it parses the packet and deals with it accordingly. For the TCP packet, the kernel routes it to the application listening on the port specified inside the packet.

If there’s a bug in the kernel code that parses network packets, this bug can be triggered by a remote attacker. It can be as simple as sending a specially-crafted packet to the machine.

> See [A Guide to Kernel Exploitation: Attacking the Core](https://www.goodreads.com/book/show/9224826-a-guide-to-kernel-exploitation) for the exploit details.

### 🧅 About TUN/TAP

> TUN/TAP provides packet reception and transmission for userspace programs. It can be seen as a simple Point-to-Point or Ethernet device, which, instead of receiving packets from physical media, receives them from a userspace program and, instead of sending packets via physical media, writes them to the userspace program.
>
> [Universal TUN/TAP device driver](https://www.kernel.org/doc/html/latest/networking/tuntap.html), Linux kernel documentation

This sounded exactly like what I needed.

TUN/TAP acts as a virtual Network Interface Card (NIC). Compared to a real NIC, instead of getting packets from the hardware, TUN/TAP gets them from a userspace app. Then, these packets are parsed by the kernel. In the same way, as if they had been received from the hardware.

**OpenVPN**. A widely-known user of TUN/TAP is [OpenVPN](https://github.com/OpenVPN/openvpn).

> Picture redrawn from [IPSec and OpenVPN worked-out examples](http://ipseclab.eit.lth.se/tiki-index.php?page=6.+OpenVPN).

![](https://xairy.io/images/content/syzkaller-external-network/openvpn.svg)

``` c
#define IFACE "syz_tun"

int tun = open("/dev/net/tun", O_RDWR | O_NONBLOCK);

struct ifreq ifr;
memset(&ifr, 0, sizeof(ifr));
// Specify the interface name:
strncpy(ifr.ifr_name, IFACE, IFNAMSIZ);
// Specify the raw TAP mode:
ifr.ifr_flags = IFF_TAP | IFF_NO_PI;

// Set the interface name and mode.
ioctl(tun, TUNSETIFF, &ifr);
```

> `IFF_TAP` turns on the TAP mode, which makes the device operate on raw Ethernet frames instead of higher-level protocol frames. `IFF_NO_PI` instructs the kernel to not prepend a protocol information [header](https://elixir.bootlin.com/linux/latest/C/ident/tun_pi) to packets delivered to userspace. This header includes the IP version, which is duplicated in the packet anyway. It also includes an indicator of whether the received packet fits within the provided buffer. This indicator doesn’t have much use for fuzzing.

**Unions**. In turn, `ipv4_addr` is [defined](https://github.com/google/syzkaller/blob/faabdb8662cdd4c886f2229ac917ae0b8a311943/sys/linux/vnet.txt#L260) as a union of a few IPv4 addresses:

```
ipv4_addr [
# Random public addresses 100.1.1.[0-2]:
	rand_addr	int32be[0x64010100:0x64010102]
# 0.0.0.0:
	empty		const[0x0, int32be]
# LOCAL_IPV4/REMOTE_IPV4/DEV_IPV4 in executor/common_linux.h:
	local		ipv4_addr_t[const[170, int8]]
	remote		ipv4_addr_t[const[187, int8]]
	dev		ipv4_addr_t[netdev_addr_id]
	initdev		ipv4_addr_initdev
# 127.0.0.1:
	loopback	const[0x7f000001, int32be]
# 224.0.0.1:
	multicast1	const[0xe0000001, int32be]
# 224.0.0.2:
	multicast2	const[0xe0000002, int32be]
# 255.255.255.255:
	broadcast	const[0xffffffff, int32be]
# 10.1.1.[0-2] can be used for custom things within the image:
	private		int32be[0xa010100:0xa010102]
] [size[4]]
```

> All coverage reports in the article were generated on a newer kernel than the one I was using. Nevertheless, the described concepts stand.

![](https://xairy.io/images/content/syzkaller-external-network/coverage-length.svg)

> Bold black lines correspond to covered [basic blocks](https://en.wikipedia.org/wiki/Basic_block) and red lines — to non-covered ones.

> `mac_addr_t[LAST]` is a template. When used like `mac_addr_t[const[0xaa, int8]]`, syzlang compiler creates an instance of `mac_addr_t` structure with `LAST` replaced with `const[0xaa, int8]`. This instance is then used in place of `mac_addr_t[LAST]`.

> **Question**. How was the fuzzer previously able to reach the IP header checks in `ip_rcv_core()` with packets consisting of random bytes? Did it guess the `LOCAL_MAC` address of the TUN/TAP interface?
>
> **Answer**. It generated a [multicast MAC address](https://en.wikipedia.org/wiki/Multicast_address#Ethernet). This was not hard: the fuzzer only had to use `1` in the least-significant bit of the first octet of the MAC address. The `skb` was then marked as `PACKET_MULTICAST` and thus didn’t get immediately dropped by `ip_rcv_core()`.

The same thing happened here. Fuzzing the kernel packet parsing code over TUN/TAP uncovered several bugs in TUN/TAP:

| Bug | Fix |
|----|----|
| [KASAN: wild-memory-access Read in skb_copy_ubufs](https://syzkaller.appspot.com/bug?id=88def480f8ec3781fb39b776b256fbb75b9e97d4) | [tun: make tun_build_skb() thread safe](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=0bbd7dad34f81e5e724cb08252160a1796c388b2) |
| [WARNING in tun_get_user](https://syzkaller.appspot.com/bug?id=fbdd184fa117ff48a7928f7b3d8d30792c8e4ba8) | [net-backports: tun: relax check on eth_get_headlen() return value](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=010f245b9dd734adda6386c494a4ace953ea8dc4) |
| [WARNING in xdp_rxq_info_unreg](https://syzkaller.appspot.com/bug?id=4f32ed6daf43670024f14827ebfd333cff8334da) | [tun: avoid calling xdp_rxq_info_unreg() twice](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=c13da21cdb8085f1d9a53463c88a4d3967fe90fd) |
| [WARNING: lock held when returning to user space in tun_get_user](https://syzkaller.appspot.com/bug?id=cc7bc687e2a27a595a9e5a86e0f820f3d06b74a3) | [tun: add a missing rcu_read_unlock() in error path](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=9180bb4f046064dfa4541488102703b402bb04e1) |
| [KASAN: use-after-free Read in eth_type_trans](https://syzkaller.appspot.com/bug?id=7646a2204f385fb619275e834be62c2a4c422f13) | [tun: correct header offsets in napi frags mode](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=96aa1b22bd6bb9fccf62f6261f390ed6f3e7967f) |

### 🥈 Remote bugs

**Remote exploit**. If you are interested in reading about exploiting a remote network bug, I’ll once again refer you to [A Guide to Kernel Exploitation: Attacking the Core](https://www.goodreads.com/book/show/9224826-a-guide-to-kernel-exploitation) — one of the two books on Linux kernel security [known to me](https://github.com/xairy/linux-kernel-exploitation#books).

Also, check out the list of resources about remote exploitation that I [collected](https://github.com/xairy/linux-kernel-exploitation#rce).

**Acknowledgements**. Many thanks to [Dmitry Vyukov](https://twitter.com/dvyukov), Eric Dumazet, and many kernel maintainers and developers who helped me while I was working on this project. I appreciate your support!

> Dmitry is the original author of syzkaller, and he supervised this work. Eric tremendously helped by answering my questions about the network subsystem. He also fixed a huge portion of the bugs I reported and today holds the record as the number one bug-fixer for syzbot-reported bugs.

All in all, externally fuzzing the network subsystem was a mere stretching before taking on the task of targeting [the USB stack](https://docs.google.com/presentation/d/1z-giB9kom17Lk21YEjmceiNUVYeI6yIaG5_gZ3vKC-M/edit?usp=sharing). But that is a story for another time.

### 💜 Thank you for reading!

### 🐵 About me

I’m a security researcher and a software engineer focusing on the Linux kernel.

I contributed to several security-related Linux kernel subsystems and tools, including [KASAN](https://www.kernel.org/doc/html/latest/dev-tools/kasan.html) — a fast dynamic bug detector, [syzkaller](https://github.com/google/syzkaller) — a production-grade kernel fuzzer, and [Arm Memory Tagging Extension](https://docs.google.com/presentation/d/1IpICtHR1T3oHka858cx1dSNRu2XcT79-RCRPgzCuiRk/edit?usp=sharing) — an exploit mitigation. I also wrote a few Linux kernel [exploits](https://github.com/xairy/kernel-exploits) for the bugs I found.

Occasionally, I’m having fun with [hardware](https://github.com/xairy/usb-hacking) [hacking](https://github.com/xairy/dma-attacks), [teaching](https://github.com/xairy/mipt-ctf), and [other](https://github.com/xairy/easy-linux-pwn) [random](https://github.com/xairy/raw-gadget) [stuff](https://github.com/xairy/unlockdown).

Follow me [@andreyknvl](https://x.com/andreyknvl) on X, [@andreyknvl.bsky.social](https://bsky.app/profile/andreyknvl.bsky.social) on Bluesky, [@xairy@infosec.exchange](https://infosec.exchange/@xairy) on Mastodon, or [@xairy](https://www.linkedin.com/in/xairy) on LinkedIn for notifications about new [articles](https://xairy.io/articles/), [talks](https://xairy.io/talks/), and [training sessions](https://xairy.io/trainings/).
