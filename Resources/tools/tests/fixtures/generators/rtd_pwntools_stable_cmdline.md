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

### pwn cyclic

Cyclic pattern creator/finder

``` console
usage: pwn cyclic [-h] [-a alphabet] [-n length] [-c context]
                  [-l lookup_value]
                  [count]
```

#### `count`

Number of characters to print

#### `-h, --help`

show this help message and exit

#### `-a <alphabet>, --alphabet <alphabet>`

The alphabet to use in the cyclic pattern (defaults to all lower case letters)

#### `-n <length>, --length <length>`

Size of the unique subsequences (defaults to 4).

#### `-c {16,32,64,baremetal,freebsd,windows,android,darwin,linux,cgc,powerpc64,aarch64,powerpc,riscv32,riscv64,sparc64,mips64,msp430,alpha,amd64,sparc,thumb,cris,i386,ia64,m68k,mips,s390,none,avr,arm,vax,little,big,be,eb,le,el}, --context {16,32,64,baremetal,freebsd,windows,android,darwin,linux,cgc,powerpc64,aarch64,powerpc,riscv32,riscv64,sparc64,mips64,msp430,alpha,amd64,sparc,thumb,cris,i386,ia64,m68k,mips,s390,none,avr,arm,vax,little,big,be,eb,le,el}`

The os/architecture/endianness/bits the shellcode will run in (default: linux/i386), choose from: [‘16’, ‘32’, ‘64’, ‘baremetal’, ‘freebsd’, ‘windows’, ‘android’, ‘darwin’, ‘linux’, ‘cgc’, ‘powerpc64’, ‘aarch64’, ‘powerpc’, ‘riscv32’, ‘riscv64’, ‘sparc64’, ‘mips64’, ‘msp430’, ‘alpha’, ‘amd64’, ‘sparc’, ‘thumb’, ‘cris’, ‘i386’, ‘ia64’, ‘m68k’, ‘mips’, ‘s390’, ‘none’, ‘avr’, ‘arm’, ‘vax’, ‘little’, ‘big’, ‘be’, ‘eb’, ‘le’, ‘el’]

#### `-l <lookup_value>, -o <lookup_value>, --offset <lookup_value>, --lookup <lookup_value>`

Do a lookup instead printing the alphabet
