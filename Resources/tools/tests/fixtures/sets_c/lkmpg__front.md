# The Linux Kernel Module Programming Guide

Peter Jay Salzman, Michael Burian, Ori Pomerantz, Bob Mottram, Jim Huang

September 7, 2026

![PIC](https://sysprog21.github.io/lkmpg/assets/cover-with-names.png)

## Chapter 1 Getting Started

This chapter introduces the guide, outlines the basic development environment, and builds up from the first loadable module. The emphasis is on getting a working workflow in place before moving on to the broader kernel interfaces used by more capable modules.

Prerequisites. The kernel and BusyBox builds require a Linux host (or a Linux environment such as Docker or [Lima](https://lima-vm.io/) on macOS). QEMU itself runs natively on Linux and macOS.

```
# Debian/Ubuntu: install the build toolchain and QEMU
sudo apt-get install build-essential flex bison bc libelf-dev libssl-dev cpio qemu-system-x86

# macOS: install QEMU (kernel build runs inside Lima or Docker)
brew install qemu
```

And finally, just run `make` directly.

```
make
```

If there is no `PWD := $(CURDIR)` statement in the Makefile, then it may not compile correctly with `sudo make`. This is because some environment variables are specified by the security policy and cannot be inherited. The default security policy is `sudoers`. In the `sudoers` security policy, `env_reset` is enabled by default, which restricts environment variables. Specifically, path variables are not retained from the user environment; they are set to default values (for more information, see: [sudoers manual](https://www.sudo.ws/docs/man/sudoers.man/)). You can see the environment variable settings by:

```
$ sudo -s
# sudo -V
```

However, there are three ways to solve this problem.

1.  You can use the `-E` flag to temporarily preserve them.

    ```
    $ sudo -E make -p | grep PWD
    PWD = /home/ubuntu/temp
    OLDPWD = /home/ubuntu
    echo $(PWD)
    ```

2.  You can disable `env_reset` by editing `/etc/sudoers` as root using `visudo`.

    ```
    ## sudoers file.
    ##
    ...
    Defaults env_reset
    ## Change env_reset to !env_reset in previous line to keep all environment variables
    ```

    Then execute `env` and `sudo env` individually.

    ```
    # disable the env_reset
    echo "user:" > non-env_reset.log; env >> non-env_reset.log
    echo "root:" >> non-env_reset.log; sudo env >> non-env_reset.log
    # enable the env_reset
    echo "user:" > env_reset.log; env >> env_reset.log
    echo "root:" >> env_reset.log; sudo env >> env_reset.log
    ```

    You can view and compare these logs to find differences between `env_reset` and `!env_reset`.

3.  You can preserve environment variables by appending them to `env_keep` in `/etc/sudoers`.

    ```
    Defaults env_keep += "PWD"
    ```

    After applying the above change, you can check the environment variable settings by:

    ```
    $ sudo -s
    # sudo -V
    ```

If all goes smoothly you should then find that you have a compiled `hello-1.ko` module. You can find info on it with the command:
