# llvm-objdump - LLVM’s object file dumper

## SYNOPSIS

**llvm-objdump** [*commands*] [*options*] [*filenames…*]

## DESCRIPTION

The **llvm-objdump** utility prints the contents of object files and final linked images named on the command line. If no file name is specified, **llvm-objdump** will attempt to read from *a.out*. If *-* is used as a file name, **llvm-objdump** will process a file on its standard input stream.

## COMMANDS

At least one of the following commands are required, and some commands can be combined with other commands:

### `-a, --archive-headers`

Display the information contained within an archive’s headers.

### `-d, --disassemble`

Disassemble all executable sections found in the input files. On some architectures (AArch64, PowerPC, x86), all known instructions are disassembled by default. On the others, [`--mcpu`](#cmdoption-llvm-objdump-mcpu) or [`--mattr`](#cmdoption-llvm-objdump-mattr) is needed to enable some instruction sets. Disabled instructions are displayed as `<unknown>`.

### `-D, --disassemble-all`

Disassemble all sections found in the input files.

## OPTIONS

### `--adjust-vma=<offset>`

Increase the displayed address in disassembly or section header printing by the specified offset.

### `-M, --disassembler-options=<opt1[,opt2,...]>`

Pass target-specific disassembler options. Available options:

- `reg-names-std`: ARM only (default). Print in ARM ‘s instruction set documentation, with r13/r14/r15 replaced by sp/lr/pc.
- `reg-names-raw`: ARM only. Use r followed by the register number.
- `no-aliases`: AArch64 and RISC-V only. Print raw instruction mnemonic instead of pseudo instruction mnemonic.
- `numeric`: RISC-V only. Print raw register names instead of ABI mnemonic. (e.g. print x1 instead of ra)
- `att`: x86 only (default). Print in the AT&T syntax.
- `intel`: x86 only. Print in the intel syntax.

### `--triple=<string>`

Target triple to disassemble for, see `--version` for available targets.

## BUGS

To report bugs, please visit <[https://github.com/llvm/llvm-project/labels/tools:llvm-objdump/](https://github.com/llvm/llvm-project/labels/tools:llvm-objdump/)>.

## SEE ALSO

*[llvm-nm(1)](https://llvm.org/docs/CommandGuide/llvm-nm.html)*, *[llvm-otool(1)](https://llvm.org/docs/CommandGuide/llvm-otool.html)*, *[llvm-readelf(1)](https://llvm.org/docs/CommandGuide/llvm-readelf.html)*, *[llvm-readobj(1)](https://llvm.org/docs/CommandGuide/llvm-readobj.html)*
