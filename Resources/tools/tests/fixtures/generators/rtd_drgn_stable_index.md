# drgn

drgn (pronounced “dragon”) is a debugger with an emphasis on programmability. drgn exposes the types and variables in a program for easy, expressive scripting in Python. For example, you can debug the Linux kernel:

``` python
>>> from drgn.helpers.linux import list_for_each_entry
>>> for mod in list_for_each_entry('struct module',
...                                prog['modules'].address_of_(),
...                                'list'):
...    if mod.refcnt.counter > 10:
...        print(mod.name)
...
(char [56])"snd"
(char [56])"evdev"
(char [56])"i915"
```

Although other debuggers like [GDB](https://www.gnu.org/software/gdb/) have scripting support, drgn aims to make scripting as natural as possible so that debugging feels like coding. This makes it well-suited for introspecting the complex, inter-connected state in large programs.

Additionally, drgn is designed as a library that can be used to build debugging and introspection tools; see the official [tools](https://github.com/osandov/drgn/tree/main/tools).

drgn was developed at [Meta](https://opensource.fb.com/) for debugging the Linux kernel (as an alternative to the [crash](https://crash-utility.github.io/) utility), but it can also debug userspace programs written in C. C++ support is in progress.

In addition to the main Python API, an experimental C library, `libdrgn`, is also available.

See the [Installation](https://drgn.readthedocs.io/en/stable/installation.html) instructions. Then, start with the [User Guide](https://drgn.readthedocs.io/en/stable/user_guide.html).

## License

Copyright (c) Meta Platforms, Inc. and affiliates.

drgn is licensed under the [LGPLv2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html) or later.

## Table of Contents

**Using drgn**

- [Installation](https://drgn.readthedocs.io/en/stable/installation.html)
  - [Dependencies](https://drgn.readthedocs.io/en/stable/installation.html#dependencies)
  - [Installation](https://drgn.readthedocs.io/en/stable/installation.html#id1)
    - [Package Manager](https://drgn.readthedocs.io/en/stable/installation.html#package-manager)
    - [pip](https://drgn.readthedocs.io/en/stable/installation.html#pip)
    - [From Source](https://drgn.readthedocs.io/en/stable/installation.html#from-source)
    - [Virtual Environment](https://drgn.readthedocs.io/en/stable/installation.html#virtual-environment)
  - [Running Locally](https://drgn.readthedocs.io/en/stable/installation.html#running-locally)
- [User Guide](https://drgn.readthedocs.io/en/stable/user_guide.html)
- [Advanced Usage](https://drgn.readthedocs.io/en/stable/advanced_usage.html)
- [Getting Debugging Symbols](https://drgn.readthedocs.io/en/stable/getting_debugging_symbols.html)

**Tutorials**

- [Tutorials](https://drgn.readthedocs.io/en/stable/tutorials.html)
- [Case Studies](https://drgn.readthedocs.io/en/stable/case_studies.html)

**Reference**

- [API Reference](https://drgn.readthedocs.io/en/stable/api_reference.html)
- [Helpers](https://drgn.readthedocs.io/en/stable/helpers.html)
- [Commands](https://drgn.readthedocs.io/en/stable/commands.html)
- [Crash Compatibility](https://drgn.readthedocs.io/en/stable/crash_compatibility.html)
- [Man Pages](https://drgn.readthedocs.io/en/stable/man_pages.html)
  - [drgn](https://drgn.readthedocs.io/en/stable/man/drgn.html)
    - [Synopsis](https://drgn.readthedocs.io/en/stable/man/drgn.html#synopsis)
    - [Description](https://drgn.readthedocs.io/en/stable/man/drgn.html#description)
    - [Options](https://drgn.readthedocs.io/en/stable/man/drgn.html#options)
  - [drgn-crash](https://drgn.readthedocs.io/en/stable/man/drgn-crash.html)
    - [Synopsis](https://drgn.readthedocs.io/en/stable/man/drgn-crash.html#synopsis)
    - [Description](https://drgn.readthedocs.io/en/stable/man/drgn-crash.html#description)
    - [Options](https://drgn.readthedocs.io/en/stable/man/drgn-crash.html#options)
- [Support Matrix](https://drgn.readthedocs.io/en/stable/support_matrix.html)
- [Release Highlights](https://drgn.readthedocs.io/en/stable/release_highlights.html)
