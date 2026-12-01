# User Guide

## Core Concepts

The most important interfaces in drgn are *programs*, *objects*, and *helpers*.

### Helpers

Some programs have common data structures that you may want to examine. For example, consider linked lists in the Linux kernel:

``` c
struct list_head {
    struct list_head *next, *prev;
};

#define list_for_each(pos, head) \
    for (pos = (head)->next; pos != (head); pos = pos->next)
```

When working with these lists, you’d probably want to define a function:

``` python
def list_for_each(head):
    pos = head.next
    while pos != head:
        yield pos
        pos = pos.next
```

Then, you could use it like so for any list you need to look at:

``` python
>>> for pos in list_for_each(head):
...     do_something_with(pos)
```

Of course, it would be a waste of time and effort for everyone to have to define these helpers for themselves, so drgn includes a collection of helpers for many use cases. See [Helpers](https://drgn.readthedocs.io/en/latest/helpers.html).

## Other Concepts

### Modules

drgn tracks executables, shared libraries, loadable kernel modules, and other binary files used by a program with the [`drgn.Module`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.Module) class. Modules store their name, identifying information, load address, and debugging symbols.

**Linux kernel example**

``` python
>>> for module in prog.modules():
...     print(module)
...
prog.main_module(name='kernel')
prog.relocatable_module(name='rng_core', address=0xffffffffc0400000)
prog.relocatable_module(name='virtio_rng', address=0xffffffffc0402000)
prog.relocatable_module(name='binfmt_misc', address=0xffffffffc0401000)
>>> prog.main_module().debug_file_path
'/usr/lib/modules/6.13.0-rc1-vmtest34.1default/build/vmlinux'
```

**Userspace example**

``` python
>>> for module in prog.modules():
...     print(module)
...
prog.main_module(name='/usr/bin/grep')
prog.shared_library_module(name='/lib64/ld-linux-x86-64.so.2', dynamic_address=0x7f51772b6e68)
prog.shared_library_module(name='/lib64/libc.so.6', dynamic_address=0x7f51771af960)
prog.shared_library_module(name='/lib64/libpcre2-8.so.0', dynamic_address=0x7f5177258c68)
prog.vdso_module(name='linux-vdso.so.1', dynamic_address=0x7f51772803e0)
>>> prog.main_module().loaded_file_path
'/usr/bin/grep'
>>> prog.main_module().debug_file_path
'/usr/lib/debug/usr/bin/grep-3.11-7.fc40.x86_64.debug'
```

drgn normally initializes the appropriate modules and loads their debugging symbols automatically. Advanced use cases can create or modify modules and load debugging symbols manually; see the [advanced usage guide](https://drgn.readthedocs.io/en/latest/advanced_usage.html#advanced-modules).

## Command Line Interface

The drgn CLI is basically a wrapper around the drgn library which automatically creates a [`drgn.Program`](https://drgn.readthedocs.io/en/latest/api_reference.html#drgn.Program). The CLI can be run in interactive mode or script mode.

### Script Mode

Script mode is useful for reusable scripts. Simply pass the path to the script along with any arguments:

``` console
$ cat script.py
import sys
from drgn.helpers.linux import find_task

pid = int(sys.argv[1])
uid = find_task(pid).cred.uid.val.value_()
print(f"PID {pid} is being run by UID {uid}")
$ sudo drgn script.py 601
PID 601 is being run by UID 1000
```

It’s even possible to run drgn scripts directly with the proper [shebang](https://en.wikipedia.org/wiki/Shebang_(Unix)):

``` python
$ cat script2.py
#!/usr/bin/env drgn

mounts = prog["init_task"].nsproxy.mnt_ns.mounts.value_()
print(f"You have {mounts} filesystems mounted")
$ sudo ./script2.py
You have 36 filesystems mounted
```
