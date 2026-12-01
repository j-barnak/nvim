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

See the [Installation](https://drgn.readthedocs.io/en/latest/installation.html) instructions. Then, start with the [User Guide](https://drgn.readthedocs.io/en/latest/user_guide.html).

## Getting Help

- The [GitHub issue tracker](https://github.com/osandov/drgn/issues) is the preferred method to report issues.
- There is also a [Linux Kernel Debuggers Matrix room](https://matrix.to/#/#linux-debuggers:matrix.org) and a [linux-debuggers mailing list](https://lore.kernel.org/linux-debuggers/) on [vger](https://subspace.kernel.org/vger.kernel.org.html).

## License

Copyright (c) Meta Platforms, Inc. and affiliates.

drgn is licensed under the [LGPLv2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html) or later.

## Acknowledgements

drgn is named after [this](https://giraffesgiraffes.bandcamp.com/track/drgnfkr-2) because dragons eat [dwarves](http://dwarfstd.org/).

## Table of Contents

**Using drgn**

- [Installation](https://drgn.readthedocs.io/en/latest/installation.html)
  - [Dependencies](https://drgn.readthedocs.io/en/latest/installation.html#dependencies)
  - [Installation](https://drgn.readthedocs.io/en/latest/installation.html#id1)
    - [Package Manager](https://drgn.readthedocs.io/en/latest/installation.html#package-manager)
    - [pip](https://drgn.readthedocs.io/en/latest/installation.html#pip)
    - [From Source](https://drgn.readthedocs.io/en/latest/installation.html#from-source)
    - [Virtual Environment](https://drgn.readthedocs.io/en/latest/installation.html#virtual-environment)
  - [Running Locally](https://drgn.readthedocs.io/en/latest/installation.html#running-locally)
- [User Guide](https://drgn.readthedocs.io/en/latest/user_guide.html)
  - [Quick Start](https://drgn.readthedocs.io/en/latest/user_guide.html#quick-start)
  - [Core Concepts](https://drgn.readthedocs.io/en/latest/user_guide.html#core-concepts)
    - [Programs](https://drgn.readthedocs.io/en/latest/user_guide.html#programs)
    - [Objects](https://drgn.readthedocs.io/en/latest/user_guide.html#objects)
    - [Helpers](https://drgn.readthedocs.io/en/latest/user_guide.html#helpers)
  - [Other Concepts](https://drgn.readthedocs.io/en/latest/user_guide.html#other-concepts)
    - [Threads](https://drgn.readthedocs.io/en/latest/user_guide.html#threads)
    - [Stack Traces](https://drgn.readthedocs.io/en/latest/user_guide.html#stack-traces)
    - [Symbols](https://drgn.readthedocs.io/en/latest/user_guide.html#symbols)
    - [Types](https://drgn.readthedocs.io/en/latest/user_guide.html#types)
    - [Modules](https://drgn.readthedocs.io/en/latest/user_guide.html#modules)
    - [Platforms](https://drgn.readthedocs.io/en/latest/user_guide.html#platforms)
  - [Command Line Interface](https://drgn.readthedocs.io/en/latest/user_guide.html#command-line-interface)
    - [Script Mode](https://drgn.readthedocs.io/en/latest/user_guide.html#script-mode)
    - [Interactive Mode](https://drgn.readthedocs.io/en/latest/user_guide.html#interactive-mode)
  - [Next Steps](https://drgn.readthedocs.io/en/latest/user_guide.html#next-steps)
- [Advanced Usage](https://drgn.readthedocs.io/en/latest/advanced_usage.html)
  - [Modules and Debugging Symbols](https://drgn.readthedocs.io/en/latest/advanced_usage.html#modules-and-debugging-symbols)
    - [Loading Debugging Symbols From Non-Standard Locations](https://drgn.readthedocs.io/en/latest/advanced_usage.html#loading-debugging-symbols-from-non-standard-locations)
    - [Loading Debugging Symbols For Specific Modules](https://drgn.readthedocs.io/en/latest/advanced_usage.html#loading-debugging-symbols-for-specific-modules)
    - [Loading Additional Debugging Symbols](https://drgn.readthedocs.io/en/latest/advanced_usage.html#loading-additional-debugging-symbols)
    - [Listing Modules](https://drgn.readthedocs.io/en/latest/advanced_usage.html#listing-modules)
    - [Overriding Modules](https://drgn.readthedocs.io/en/latest/advanced_usage.html#overriding-modules)
    - [Debugging Information Finders](https://drgn.readthedocs.io/en/latest/advanced_usage.html#debugging-information-finders)
  - [Writing Plugins](https://drgn.readthedocs.io/en/latest/advanced_usage.html#writing-plugins)
  - [Library](https://drgn.readthedocs.io/en/latest/advanced_usage.html#library)
  - [C Library](https://drgn.readthedocs.io/en/latest/advanced_usage.html#c-library)
  - [Custom Programs](https://drgn.readthedocs.io/en/latest/advanced_usage.html#custom-programs)
  - [Environment Variables](https://drgn.readthedocs.io/en/latest/advanced_usage.html#environment-variables)
  - [Linux Kernel Special Objects](https://drgn.readthedocs.io/en/latest/advanced_usage.html#linux-kernel-special-objects)
- [Getting Debugging Symbols](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html)
  - [Building With Debugging Symbols](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#building-with-debugging-symbols)
  - [Debugging Symbols for Linux Distribution Packages](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#debugging-symbols-for-linux-distribution-packages)
    - [Debuginfod](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#debuginfod)
    - [Fedora](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#fedora)
    - [CentOS Stream](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#centos-stream)
    - [Debian](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#debian)
    - [Ubuntu](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#ubuntu)
    - [Arch Linux](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#arch-linux)
    - [openSUSE](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#opensuse)
    - [Oracle Linux](https://drgn.readthedocs.io/en/latest/getting_debugging_symbols.html#oracle-linux)

**Tutorials**

- [Tutorials](https://drgn.readthedocs.io/en/latest/tutorials.html)
  - [Stack Traces and Mystery Addresses (blk-rq-qos Crash)](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html)
    - [Setup](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#setup)
    - [Starting With Dmesg](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#starting-with-dmesg)
    - [Stack Trace in drgn](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#stack-trace-in-drgn)
    - [Tracing Local Variables](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#tracing-local-variables)
    - [Identifying Mystery Addresses](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#identifying-mystery-addresses)
    - [Other Stacks](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#other-stacks)
    - [Analysis](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#analysis)
    - [The Fix](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#the-fix)
    - [Conclusion](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#conclusion)
    - [Bonus Challenge: Reading File Pages](https://drgn.readthedocs.io/en/latest/tutorials/blk_rq_qos_crash.html#bonus-challenge-reading-file-pages)
- [Case Studies](https://drgn.readthedocs.io/en/latest/case_studies.html)
  - [Recovering a dm-crypt Encryption Key](https://drgn.readthedocs.io/en/latest/case_studies/dm_crypt_key.html)
    - [Setup](https://drgn.readthedocs.io/en/latest/case_studies/dm_crypt_key.html#setup)
    - [Getting from Device Mapper to the Crypto API](https://drgn.readthedocs.io/en/latest/case_studies/dm_crypt_key.html#getting-from-device-mapper-to-the-crypto-api)
    - [Descending Down the Crypto API](https://drgn.readthedocs.io/en/latest/case_studies/dm_crypt_key.html#descending-down-the-crypto-api)
    - [Extracting the AES Key](https://drgn.readthedocs.io/en/latest/case_studies/dm_crypt_key.html#extracting-the-aes-key)
    - [Conclusion](https://drgn.readthedocs.io/en/latest/case_studies/dm_crypt_key.html#conclusion)
  - [Using Stack Trace Variables to Find a Kyber Bug](https://drgn.readthedocs.io/en/latest/case_studies/kyber_stack_trace.html)
