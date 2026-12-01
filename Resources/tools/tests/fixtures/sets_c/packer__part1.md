# What's in a Linux executable?

Executables have been fascinating to me ever since I discovered, as a kid, that they were just files. If you renamed a `.exe` to something else, you could open it in notepad! And if you renamed something else to a `.exe`, you’d get a neat error dialog.

Clearly, something was different about these files. Seen from notepad, they were mostly gibberish, but there *had* to be order in that chaos. 12-year-old me knew that, although he didn’t quite know how or where to dig to make sense of it all.

So, this series is dedicated to my past self. In it we’ll attempt to understand how Linux executables are organized, how they are executed, and how to make a program that takes an executable fresh off the linker and compresses it - just because we can.

Since the last big series, [Making our own ping](https://fasterthanli.me/series/making-our-own-ping), was all about Windows, this one will be focused on 64-bit Linux.

## But first, let me write assembly

Throughout the course of this series, we’re definitely going to want to emit our own ELF files, but - just like we did when tackling Ethernet, IPv4 and ICMP, we’re first going to get our hands on a well-formed, fully-working Linux executable, and then poke it with various sticks.

> **Cool Bear's hot tip**
>
> ELF stands for **Executable and Linkable Format**. It was first published in 1983, as part of [SysV 4](https://en.wikipedia.org/wiki/UNIX_System_V#SVR4), and it’s still in use on Linux today, although new sections have been added.

I had to go back to [Reading files the hard way - Part 2](https://fasterthanli.me/series/reading-files-the-hard-way/part-2) to get a quick refresher on nasm - the Netwide Assembler - so I wouldn’t blame you if you had to, too.

In any case, here’s the short version: here’s some code to print “hi there” to the standard output, followed by a newline:

``` x86asm
; in `hello.asm`

        global _start

        section .text

_start: mov rdi, 1      ; stdout fd
        mov rsi, msg
        mov rdx, 9      ; 8 chars + newline
        mov rax, 1      ; write syscall
        syscall

        xor rdi, rdi    ; return code 0
        mov rax, 60     ; exit syscall
        syscall

        section .data

msg:    db "hi there", 10
```

> **Cool Bear's hot tip**
>
> This is a /genuine/ curious, not a “oh god why” curious.
>
> This series is *not* about lamenting the good old days when everything used to fit on a floppy. It’s not about how modern software is bloated and slow. It’s not about to go into a tangent about developers being “lazy” and it “not being that hard if only someone tried”.
>
> We are not developing something *practical* here, we are picking a challenge purely for the sake of learning stuff.
>
> If you need a chunky dose of nostalgia instead, feel free to check out *gestures vaguely at almost all of the internet*.

If we look at an hex dump of `hello`, we see the `ELF` string early on, followed by a bunch of binary data:

``` shell
$ xxd < hello | head
00000000: 7f45 4c46 0201 0100 0000 0000 0000 0000  .ELF............
00000010: 0200 3e00 0100 0000 0010 4000 0000 0000  ..>.......@.....
00000020: 4000 0000 0000 0000 3821 0000 0000 0000  @.......8!......
00000030: 0000 0000 4000 3800 0300 4000 0600 0500  ....@.8...@.....
00000040: 0100 0000 0400 0000 0000 0000 0000 0000  ................
00000050: 0000 4000 0000 0000 0000 4000 0000 0000  ..@.......@.....
00000060: e800 0000 0000 0000 e800 0000 0000 0000  ................
00000070: 0010 0000 0000 0000 0100 0000 0500 0000  ................
00000080: 0010 0000 0000 0000 0010 4000 0000 0000  ..........@.....
00000090: 0010 4000 0000 0000 2500 0000 0000 0000  ..@.....%.......
```

So, here’s what a 64-bit ELF file header looks like:

![elf64-file-header](https://cdn.fasterthanli.me/content/series/making-our-own-executable-packer/part-1/assets/elf64-file-header~28ccf6823a16e33e.svg)

But wait… isn’t `type` a keyword?

``` shell
$ cargo b -q
error: expected identifier, found keyword `type`
  --> src/lib.rs:24:5
   |
24 |     type: Type,
   |     ^^^^ expected identifier, found keyword
   |
help: you can escape reserved keywords to use them as identifiers
   |
24 |     r#type: Type,
   |     ^^^^^^
```

It is! We could use `typ` instead - but just this once, let’s use the escaped form instead, like the compiler suggests.

``` rust
#[derive(Debug)]
pub struct File {
    pub r#type: Type,
    pub machine: Machine,
}
```

And try it. Remember there are two failure modes in `nom`:

- `nom::Err::Error` is recoverable. Maybe another branch will work (if we’re trying several parsers in a row), or maybe we just need to get more input.
- `nom::Err::Failure` is unrecoverable - we’ve tried all the parsers, more input won’t help, something is just plain wrong.

If anything, I have *more* questions now.

- Why is the entry point stored in an ELF file sometimes the same one we see in GDB and sometimes not?
- Why is the entry point a valid offset into the ELF file and sometimes not?
- Why is the entry point always the same in GDB but not when running the executable directly?

Clearly, we have a lot more detective work to do…

> **What did we learn?**
>
> The ELF binary file format is old, but still in use today! It contains information about the Operating System’s Application Binary Interface (OS ABI) and the processor architecture (ie. the `Machine`), among other things.
>
> It is easily parsed with [nom](https://lib.rs/crates/nom). For Rust `enum`s, we can use the [derive-try-from-primitive](https://lib.rs/crates/derive-try-from-primitive) crate to convert back and forth between the integer representation (`u8`, `u16`, `u32`) and the Rust enum variant.
>
> The ELF header also contains the “entry point” for a program - where it should start executing. Although, when we run a program, we sometimes find a different address being executed.
>
> We can use `xxd` to visualize the contents of a binary file - it’s a “hexdump” (hexadecimal.. printer) tool. It accepts options such as: offset, length, endianness, and how many bytes to group together when printing. It does not understand hexadecimal offsets, but we can use shell arithmetic - `$(())` - to do that.
>
> GDB, the GNU debugger, will let us start a program and step through it, even if doesn’t have debug or source information - in that case, it will show us *disassembly* of the program. We can even ask GDB to use Intel syntax when showing assembly. [ugdb](https://lib.rs/crates/ugdb) is a nice text UI frontend to GDB.
