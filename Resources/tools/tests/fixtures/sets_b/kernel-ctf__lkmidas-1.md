# Learning Linux Kernel Exploitation - Part 1

- [Learning Linux Kernel Exploitation - Part 2](https://lkmidas.github.io/posts/20210128-linux-kernel-pwn-part-2/)
- [Learning Linux Kernel Exploitation - Part 3](https://lkmidas.github.io/posts/20210205-linux-kernel-pwn-part-3/)

## Preface

In this series, I’m going to write about some basic stuffs in Linux kernel exploitation that I have learned in the last few weeks: from basic environment setup to some popular Linux kernel mitigations, and their corresponding exploitation techniques.

Back when I first started playing CTF and pwning about 2 years ago, everytime I heard other people talked about kernel exploitation, it was like a very difficult and magical topic to me, I tried to get into it several times, but always didn’t know how to start because I didn’t have the sufficient knowledge about kernels and operating systems at that point. A few weeks earlier, after having learned a lot more about computer science in general and operating systems in particular, I decided to try learning kernel pwning again, from the very basic. I know it’s pretty late for a pwner like me to start learning this subject after so long, but as they always say, it’s better late than never. It turns out that this topic is not as difficult as I have always thought it to be (but for sure it’s not easy, remember that this is just the very basics that I have learned), it just requires a lot more initial in-depth knowledge and setup than normal userspace exploitation does. *Therefore, it requires pwners to be quite comfortable with userland exploitation before getting into kernel exploitation*.

For the learning process, I used the environment provided by a challenge from `hxpCTF 2020` called `kernel-rop` to practice on. *Keep in mind that I only used it as a practice environment, this is not an actual writeup of the challenge itself* (even though the environment configuration in the last post may be the same as the challenge, so you can call that a writeup). The reason I chose this particular challenge is because:

1.  The configuration is quite standard and easy to modify to my practicing needs.
2.  The bug in the kernel module is extremely trivial and basic.
3.  The kernel version is quite new (at the time I wrote this post, of course).

For me, this series serves as a reminder, an exploitation template for me to look back on and reuse in the future, but if it could help someone on their first steps into Linux kernel exploitation for just a little bit, I would be very delighted.

So let’s start the first post of the series, where I demonstrate the most basic way to setup a Linux kernel pwn environment, and the most basic exploitation technique.

> [!NOTE]
> *Use the table of contents on the right to navigate to the section that you are interested in.*

### The kernel

The Linux kernel, which is often given under the name of [vmlinuz](https://lkmidas.github.io/posts/20210123-linux-kernel-pwn-part-1/vmlinuz) or `bzImage`, is the compressed version of the kernel image called `vmlinux`. There can be some different compression schemes that are used like `gzip`, `bzip2`, `lzma`, etc. Here I used a script called [extract-image.sh](https://lkmidas.github.io/posts/20210123-linux-kernel-pwn-part-1/extract-image.sh) to extract the kernel ELF file:

``` bash
$ ./extract-image.sh ./vmlinuz > vmlinux
```

The reason for extracting the kernel image is to find `ROP gadgets` inside it. If you are already familiar with userland pwning, you know what `ROP` is, and in the kernel, it’s not much different (we will see in later posts). I personally prefer using [ROPgadget](https://github.com/JonathanSalwan/ROPgadget) to do the job:

``` bash
$ ROPgadget --binary ./vmlinux > gadgets.txt
```

``` bash
setuidgid 1000 /bin/sh
# Modify it into the following
setuidgid 0 /bin/sh
```

The purpose of this line is to spawn a **non-root shell** with UID `1000` after booting. After modifying the UID to `0`, we will have a **root shell** on startup. You may ask: *why should we do this?* Indeed, this seems quite contradictory, because our goal is to exploit the kernel module to gain root, not to modify the file system (of course we cannot modify the file system on the challenge’s remote server). The ultimate reason here is just to simplify the exploitation process. There are some files that contain useful information for us when developing the exploitation code, but they require root access to read, for example:

- `/proc/kallsyms` lists all the addresses of all symbols loaded into the kernel.
- `/sys/module/core/sections/.text` shows the address of kernel `.text` section, which is also its base address (even though in the case of this challenge, there is no such `/sys` directory, you can still retrieve the base address from `/proc/kallsyms` though).

> [!WARNING]
> *Remember to set this back to `1000` when running the exploitation code, to avoid false positive while exploiting (you may think you have a root shell after exploiting, but you don’t).*

``` bash
qemu-system-x86_64 \
    -m 128M \
    -cpu kvm64,+smep,+smap \
    -kernel vmlinuz \
    -initrd initramfs.cpio.gz \
    -hdb flag.txt \
    -snapshot \
    -nographic \
    -monitor /dev/null \
    -no-reboot \
    -append "console=ttyS0 kaslr kpti=1 quiet panic=1"
```

Some notable flags are:

- `-m` specifies the memory size, if for some reasons you cannot boot the emulator, you can try increase this size.
- `-cpu` specifies the CPU model, here we can add `+smep` and `+smap` for SMEP and SMAP mitigation features (more on this later).
- `-kernel` specifies the compressed kernel image.
- `-initrd` specifies the compressed file system.
- `-append` specifies additional boot options, this is also where we can enable/disable mitigation features.
- All the other options can be found in the [QEMU documentation](https://manpages.debian.org/jessie/qemu-system-x86/qemu-system-x86_64.1.en.html).

> [!NOTE]
> *This challenge uses `-hdb` to put `flag.txt` into `/dev/sda` instead of leaving the `flag.txt` as a normal file in the system. This is maybe to prevent some dirty CTF tricks used by pwners, or maybe just to make the challenge easier to deploy.*

> [!TIP]
> *You might want to disable `peda`, `pwndbg` or `GEF` when debugging remote kernel, because sometimes they might behave weirdly. Simply use `gdb --nx vmlinux`.*

``` c
ssize_t __fastcall hackme_write(file *f, const char *data, size_t size, loff_t *off)
{   
    //...
    int tmp[32];
    //...
    if ( _size > 0x1000 )
    {
        _warn_printk("Buffer overflow detected (%d < %lu)!\n", 4096LL, _size);
        BUG();
    }
    _check_object_size(hackme_buf, _size, 0LL);
    if ( copy_from_user(hackme_buf, data, v5) )
        return -14LL;
    _memcpy(tmp, hackme_buf);
    //...
}

ssize_t __fastcall hackme_read(file *f, char *data, size_t size, loff_t *off)
{   
    //...
    int tmp[32];
    //...
    _memcpy(hackme_buf, tmp);
    if ( _size > 0x1000 )
    {
        _warn_printk("Buffer overflow detected (%d < %lu)!\n", 4096LL, _size);
        BUG();
    }
    _check_object_size(hackme_buf, _size, 1LL);
    v6 = copy_to_user(data, hackme_buf, _size) == 0;
    //...
}
```
