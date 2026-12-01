# pwntools

`pwntools` is a CTF framework and exploit development library. Written in Python, it is designed for rapid prototyping and development, and intended to make exploit writing as simple as possible.

The primary location for this documentation is at [docs.pwntools.com](https://docs.pwntools.com/en/latest), which uses [readthedocs](https://readthedocs.org). It comes in three primary flavors:

## Getting Started

- [About pwntools](https://docs.pwntools.com/en/stable/about.html)
  - [`pwn` — Toolbox optimized for CTFs](https://docs.pwntools.com/en/stable/about.html#module-pwn)
  - [`pwnlib` — Normal python library](https://docs.pwntools.com/en/stable/about.html#module-pwnlib)
- [Installation](https://docs.pwntools.com/en/stable/install.html)
  - [Prerequisites](https://docs.pwntools.com/en/stable/install.html#prerequisites)
    - [Binutils](https://docs.pwntools.com/en/stable/install/binutils.html)
    - [Python Development Headers](https://docs.pwntools.com/en/stable/install/headers.html)
  - [Released Version](https://docs.pwntools.com/en/stable/install.html#released-version)
    - [Python3](https://docs.pwntools.com/en/stable/install.html#python3)
    - [Python2 (Deprecated)](https://docs.pwntools.com/en/stable/install.html#python2-deprecated)
  - [Command-Line Tools](https://docs.pwntools.com/en/stable/install.html#command-line-tools)
  - [Development](https://docs.pwntools.com/en/stable/install.html#development)
- [Getting Started](https://docs.pwntools.com/en/stable/intro.html)
  - [Tutorials](https://docs.pwntools.com/en/stable/intro.html#tutorials)
  - [Making Connections](https://docs.pwntools.com/en/stable/intro.html#making-connections)
  - [Packing Integers](https://docs.pwntools.com/en/stable/intro.html#packing-integers)
  - [Setting the Target Architecture and OS](https://docs.pwntools.com/en/stable/intro.html#setting-the-target-architecture-and-os)
  - [Setting Logging Verbosity](https://docs.pwntools.com/en/stable/intro.html#setting-logging-verbosity)
  - [Assembly and Disassembly](https://docs.pwntools.com/en/stable/intro.html#assembly-and-disassembly)
  - [Misc Tools](https://docs.pwntools.com/en/stable/intro.html#misc-tools)
  - [ELF Manipulation](https://docs.pwntools.com/en/stable/intro.html#elf-manipulation)
- [`from pwn import *`](https://docs.pwntools.com/en/stable/globals.html)
- [Command Line Tools](https://docs.pwntools.com/en/stable/commandline.html)
  - [pwn](https://docs.pwntools.com/en/stable/commandline.html#pwn)
    - [pwn asm](https://docs.pwntools.com/en/stable/commandline.html#pwn-asm)
    - [pwn checksec](https://docs.pwntools.com/en/stable/commandline.html#pwn-checksec)
    - [pwn constgrep](https://docs.pwntools.com/en/stable/commandline.html#pwn-constgrep)
    - [pwn cyclic](https://docs.pwntools.com/en/stable/commandline.html#pwn-cyclic)
    - [pwn debug](https://docs.pwntools.com/en/stable/commandline.html#pwn-debug)
    - [pwn disablenx](https://docs.pwntools.com/en/stable/commandline.html#pwn-disablenx)
    - [pwn disasm](https://docs.pwntools.com/en/stable/commandline.html#pwn-disasm)
    - [pwn elfdiff](https://docs.pwntools.com/en/stable/commandline.html#pwn-elfdiff)
    - [pwn elfpatch](https://docs.pwntools.com/en/stable/commandline.html#pwn-elfpatch)
    - [pwn errno](https://docs.pwntools.com/en/stable/commandline.html#pwn-errno)
    - [pwn hex](https://docs.pwntools.com/en/stable/commandline.html#pwn-hex)
    - [pwn libcdb](https://docs.pwntools.com/en/stable/commandline.html#pwn-libcdb)
    - [pwn libcdb fetch](https://docs.pwntools.com/en/stable/commandline.html#pwn-libcdb-fetch)
    - [pwn libcdb file](https://docs.pwntools.com/en/stable/commandline.html#pwn-libcdb-file)
    - [pwn libcdb hash](https://docs.pwntools.com/en/stable/commandline.html#pwn-libcdb-hash)
    - [pwn libcdb lookup](https://docs.pwntools.com/en/stable/commandline.html#pwn-libcdb-lookup)
    - [pwn phd](https://docs.pwntools.com/en/stable/commandline.html#pwn-phd)
    - [pwn pwnstrip](https://docs.pwntools.com/en/stable/commandline.html#pwn-pwnstrip)
    - [pwn scramble](https://docs.pwntools.com/en/stable/commandline.html#pwn-scramble)
    - [pwn shellcraft](https://docs.pwntools.com/en/stable/commandline.html#pwn-shellcraft)
    - [pwn template](https://docs.pwntools.com/en/stable/commandline.html#pwn-template)
    - [pwn unhex](https://docs.pwntools.com/en/stable/commandline.html#pwn-unhex)
    - [pwn update](https://docs.pwntools.com/en/stable/commandline.html#pwn-update)
    - [pwn version](https://docs.pwntools.com/en/stable/commandline.html#pwn-version)

## Bytes

The bytes vs text distinction is so important that it even made it to this main page. See the [pwntools-tutorial](https://github.com/Gallopsled/pwntools-tutorial/blob/master/bytes.md) repo for the latest tutorial finally explaining the difference once and for all (hopefully).

# Indices and tables

- [Index](https://docs.pwntools.com/en/stable/genindex.html)
- [Module Index](https://docs.pwntools.com/en/stable/py-modindex.html)
- [Search Page](https://docs.pwntools.com/en/stable/search.html)
