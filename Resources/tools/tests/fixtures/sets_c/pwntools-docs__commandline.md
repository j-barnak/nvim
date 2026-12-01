# Command Line Tools

pwntools comes with a handful of useful command-line utilities which serve as wrappers for some of the internal functionality.

If these tools do not appear to be installed, make sure that you have added `~/.local/bin` to your `$PATH` environment variable.

## pwn

Pwntools Command-line Interface

``` console
usage: pwn [-h]
           {asm,checksec,constgrep,cyclic,debug,disasm,disablenx,elfdiff,elfpatch,errno,hex,libcdb,phd,pwnstrip,scramble,shellcraft,template,unhex,update,version}
           ...
```

### `-h, --help`

show this help message and exit

### pwn asm

Assemble shellcode into bytes

``` console
usage: pwn asm [-h] [-f {raw,hex,string,elf}] [-o file] [-c context]
               [-v AVOID] [-n] [-z] [-d] [-e ENCODER] [-i INFILE] [-r]
               [line ...]
```

#### `line`

Lines to assemble. If none are supplied, use stdin

#### `-h, --help`

show this help message and exit

#### `-f {raw,hex,string,elf}, --format {raw,hex,string,elf}`

Output format (defaults to hex for ttys, otherwise raw)

#### `-o <file>, --output <file>`

Output file (defaults to stdout)

#### `-c {16,32,64,baremetal,freebsd,windows,android,darwin,linux,cgc,powerpc64,aarch64,powerpc,riscv32,riscv64,sparc64,mips64,msp430,alpha,amd64,sparc,thumb,cris,i386,ia64,m68k,mips,s390,none,avr,arm,vax,little,big,be,eb,le,el}, --context {16,32,64,baremetal,freebsd,windows,android,darwin,linux,cgc,powerpc64,aarch64,powerpc,riscv32,riscv64,sparc64,mips64,msp430,alpha,amd64,sparc,thumb,cris,i386,ia64,m68k,mips,s390,none,avr,arm,vax,little,big,be,eb,le,el}`

The os/architecture/endianness/bits the shellcode will run in (default: linux/i386), choose from: [‘16’, ‘32’, ‘64’, ‘baremetal’, ‘freebsd’, ‘windows’, ‘android’, ‘darwin’, ‘linux’, ‘cgc’, ‘powerpc64’, ‘aarch64’, ‘powerpc’, ‘riscv32’, ‘riscv64’, ‘sparc64’, ‘mips64’, ‘msp430’, ‘alpha’, ‘amd64’, ‘sparc’, ‘thumb’, ‘cris’, ‘i386’, ‘ia64’, ‘m68k’, ‘mips’, ‘s390’, ‘none’, ‘avr’, ‘arm’, ‘vax’, ‘little’, ‘big’, ‘be’, ‘eb’, ‘le’, ‘el’]

#### `-v <avoid>, --avoid <avoid>`

Encode the shellcode to avoid the listed bytes (provided as hex)

#### `-n, --newline`

Encode the shellcode to avoid newlines

#### `-z, --zero`

Encode the shellcode to avoid NULL bytes

#### `-d, --debug`

Debug the shellcode with GDB

#### `-e <encoder>, --encoder <encoder>`

Specific encoder to use

#### `-i <infile>, --infile <infile>`

Specify input file

#### `-r, --run`

Run output

### pwn checksec

Check binary security settings

``` console
usage: pwn checksec [-h] [--file [elf ...]] [elf ...]
```

#### `elf`

Files to check

#### `-h, --help`

show this help message and exit

#### `--file <elf>`

File to check (for compatibility with checksec.sh)

### pwn libcdb fetch

Fetch libc database. If no argument passed, it will init and upgrade libc-database repository

``` console
usage: pwn libcdb fetch [-h] [-u update [update ...]] [path]
```

#### `path`

Set libc-database path, If it is empty, the default path will be *context.local_libcdb* (/var/lib/libc-database)

#### `-h, --help`

show this help message and exit

#### `-u {all,ubuntu,debian,rpm,centos,arch,alpine,kali,parrotsec,launchpad}, --update {all,ubuntu,debian,rpm,centos,arch,alpine,kali,parrotsec,launchpad}`

Fetch the desired libc categories

### pwn version

Pwntools version

``` console
usage: pwn version [-h]
```

#### `-h, --help`

show this help message and exit
