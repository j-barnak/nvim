# Finding Bugs in Kernel. Part 2: Fuzzing the Actual Kernel

Sun, Nov 17, 2024

![fuzzing-res-blured](https://slavamoskvin.com/finding-bugs-in-kernel.-part-2-fuzzing-the-actual-kernel/syzkaller-TIPC.assets/fuzzing-res-blured.png)

We can use the latter to our advantage to find targets with less-than-ideal coverage. What qualifies as “less than ideal”? I don’t know, but here goes nothing:

- **More than 0%**: If something isn’t covered at all, perhaps there’s a good reason for it—like the subsystem doesn’t directly consume user input or has hardware requirements that are hard to meet in a fuzzing environment.
- **Less than, say, 15–20%**: so it’s not super explored as well.

## Candidates

With that in mind, I started browsing the [syzbot coverage heatmap](https://syzkaller.appspot.com/upstream/graph/coverage_subsystems_heatmap?period=month). The heatmap is a massive web page—128 MB of pure HTML. Parsing it to filter subsystems by coverage would have been a good idea, but it was already too late at night for good ideas. So, I went with the good old “read-it-to-the-end” approach.

![image-20241104223204880](https://slavamoskvin.com/finding-bugs-in-kernel.-part-2-fuzzing-the-actual-kernel/syzkaller-TIPC.assets/image-20241104223204880.png)

Here are some of my notes:

- **jffs2 (~50%)**, **fs/jffs2 (0%)** - A suspicious combination. Perhaps there’s something worth exploring here?
- **bcachefs, fs/bcachefs - 10%**
- **net/atm - 1%**
- **net/dsa - 2%**
- **net/smc - 19%**
- **net/sunrpc - 13%**
- **nfs, fs/nfs - 37k blocks, 1%** - Why so low?
- **net/tipc - 49%** - High coverage, but still interesting due to a [recent UAF found in it](https://sam4k.com/zdi-24-821-a-remote-use-after-free-in-the-kernels-net-tipc/).
- **orangefs - 2%**
- Lots of other *fs subsystems are well under 10%.
- **fs/ubifs - 17k blocks, 0%!**
- **scsi? - 60k blocks, 7%** - Why so low? Is it hardware-dependent?
- **usb - 8%**, **usb-storage - 10%**
- **virt/drivers - 14%**
- **wireless/drivers - 1%** - This will surely require some hacks.

TIPC’s Netlink legacy compatibility layer is initialized in the `tipc_netlink_compat_start` function. This function registers a Generic Netlink family, `tipc_genl_compat_family`, with the operations structure `tipc_genl_compat_ops`:

``` c
static const struct genl_small_ops tipc_genl_compat_ops[] = {
	{
		.cmd		= TIPC_GENL_CMD,
		.validate = GENL_DONT_VALIDATE_STRICT | GENL_DONT_VALIDATE_DUMP,
		.doit		= tipc_nl_compat_recv,
	},
};
```

Here’s how I described it:

```
setsockopt$TIPC_NODELAY(fd sock_tipc, level const[SOL_TIPC], opt const[TIPC_NODELAY], val ptr[in, int32], len bytesize[val])
```

If you’re new in this whole building the kernel thing, check out my [previous post](https://slavamoskvin.com/hunting-bugs-in-linux-kernel-with-kasan-how-to-use-it-whats-the-benefit/). Here, the proccess is the same, we just need to enable TIPC and SMC with a couple of dependencies so they’re built into the kernel.

``` sh
$ make ARCH=arm64 defconfig
$ scripts/config -e KCOV -e KCOV_INSTRUMENT_ALL -e DEBUG_FS -e NET_9P -e NET_9P_VIRTIO -e TIPC -e KCOV_ENABLE_COMPARISONS -e KALLSYMS -e KALLSYMS_ALL -e DEBUG_INFO -e KASAN -d RANDOMIZE_BASE -d RANDOMIZE_MEMORY -e SMC -e INET -e INFINIBAND
```

Then, as usual:

``` sh
$ make ARCH=arm64 oldconfig
$ make ARCH=arm64 -j $(nproc)
```

You’ll notice there are plenty of bug reports on the [syzbot page](https://syzkaller.appspot.com/upstream) marked as `inconclusive`. I guess I can classify my crashes the same way.

![image-20241107235250852](https://slavamoskvin.com/finding-bugs-in-kernel.-part-2-fuzzing-the-actual-kernel/syzkaller-TIPC.assets/image-20241107235250852-1019972.png)

Oh well, time to move on to the next target. But that’s a story for another time.

Thanks for reading, and let’s stay in touch!

If you want to hear more from me, consider subscribing to my [Telegram](https://t.me/vmcybersec) or [WhatsApp](https://www.whatsapp.com/channel/0029VaLUxTc1t90agPp1nt2R) channels.
