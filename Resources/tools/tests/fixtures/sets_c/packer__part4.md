# ELF relocations

The last article, [Position-independent code](https://fasterthanli.me/articles/position-independent-code), was a mess. But who could blame us? We looked at the world, and found it to be a chaotic and seemingly nonsensical place. So, in order to blend in, we had to let go of a little bit of sanity.

The time has come to reclaim it.

Short of faulty memory sticks, memory locations don’t *magically* turn from `0x0` into valid addresses. Someone is doing the turning, and we’re going to find out who, if it takes the rest of the series.

Let’s back up a bit.

## Where did it all go wrong

The executable we ended up loading and running successfully had roughly this assembly code:

This [document about ELF-64](https://uclibc.org/docs/elf-64-gen.pdf) from the uClibc website says the following:

> Dynamically-bound object files will have a PT_DYNAMIC program header entry. This program header entry refers to a segment containing the .dynamic section, whose contents are an array of Elf64_Dyn structures.

The `Elf64_Dyn` structure in question looks like:

> **Cool Bear's hot tip**
>
> Spoiler alert: that’s not all of them.

Now that we have our data types all set up, let’s adjust our parser to build them:

## The System V ABI for x86-64

To figure that out… we need to take a look a the System V ABI (Application Binary Interface) for the AMD64 Architecture. That’s right! There’s different relocation types for different processors, because they each have different instructions, and thus, different needs.

The most up-to-date source I’ve been able to find is [hjl-tools/x86-psABI](https://github.com/hjl-tools/x86-psABI/wiki/X86-psABI), which contains links to PDFs. Those won’t display in a browser, they’ll download. If you need a slightly older one, in a pinch, [the uClibc website](https://uclibc.org/docs/psABI-x86_64.pdf) has you covered.

That document just so happens to have a table called “Relocation types”, reproduced below:

| Name      | Value | Field     | Calculation |
|-----------|-------|-----------|-------------|
| None      | 0     | none      | none        |
| 64        | 1     | word64    | S + A       |
| PC32      | 2     | word32    | S + A - P   |
| GOT32     | 3     | word32    | G + A       |
| PLT32     | 4     | word32    | L + A - P   |
| COPY      | 5     | none      | none        |
| GLOB_DAT  | 6     | wordclass | S           |
| JUMP_SLOT | 7     | wordclass | S           |
| RELATIVE  | 8     | wordclass | B + A       |

The table keeps going for a while, but for the purpose of this series, we should be all good with the those relocation types. In fact, I’m going to decide we only need three, and stick to that.

Now that we know what the possible values for the `type` field of the `Rela` struct are, let’s turn it from an `u32` into a proper `enum`:

``` rust
// in `delf/src/lib.rs`

#[derive(Debug, TryFromPrimitive, Clone, Copy, PartialEq, Eq)]
#[repr(u32)]
pub enum RelType {
    GlobDat = 6,
    JumpSlot = 7,
    Relative = 8,
}

impl_parse_for_enum!(RelType, le_u32);

#[derive(Debug)]
pub struct Rela {
    pub offset: Addr,
    // was: `r#type: u32`
    pub r#type: RelType,
    pub sym: u32,
    pub addend: Addr,
}

impl Rela {
    pub fn parse(i: parse::Input) -> parse::Result<Self> {
        use nom::{combinator::map, number::complete::le_u32, sequence::tuple};
        map(
            // was: `(Addr::parse, le_u32`
            tuple((Addr::parse, RelType::parse, le_u32, Addr::parse)),
            |(offset, r#type, sym, addend)| Rela {
                offset,
                r#type,
                sym,
                addend,
            },
        )(i)
    }
}
```

``` shell
$ # in `elk/`
$ cargo b -q
$ ./target/debug/elk ./samples/hello-mov-pie
(cut)
Rela {
    offset: 00001007,
    type: Relative,
    sym: 0,
    addend: 00003000,
}
... for file 00001000..00001025 | mem 00001000..00001025 | align 00001000 | R.X Load
```

So, our Rela entry is of type `Relative` (which I’m sure you’d already figured out). And the table above gives us a calculation of `B + A`, where `A` is the addend (already a field of the `Rela` struct), and `B` is… the base address?

Which base address? This base address!

``` rust
// in `elk/src/main.rs`
// in `main`

    let base = 0x400000_usize;

    println!("Mapping {:?} in memory...", input_path);
    // (cut)
```

Let’s back up. In order to execute `samples/hello-pie` correctly, we have to:

- Open it (done)
- Read it to memory (done)
- Parse it to make sense of it, find and parse program headers (done)
- Find and parse all relocation entries (done)
- Map memory regions as specified by `Load` segments, although, with an offset, because mapping `0x0` doesn’t work too well (done)
- Apply relocations (to do)
- Adjust memory regions’ protection levels so that some are no longer writable, and some become executable (done)
- Jump to the entry point (adjusted for base address - done)

…and then we should be good to go!

Oh bother.

We’re not done yet, are we.

> **What did we learn?**
>
> Along with some machine code (in the R+X segment) and some data (in R+W and R segments), ELF-64 files contain a dynamic segment - which is a subslice of one of the Load segments.
>
> Dynamic entries are either addresses or 64-bit numbers. One of them indicates the address of a relocation table. That table contains entries that describe *exactly* how to patch the machine code so that it runs with a given base address.
>
> “Relative” relocations are rather simple to apply. But apparently, there’s other kinds. Oh no. Is it too late to change subjects? How about a series on plants? Plants are nice. They relocate a lot more easily. Let’s talk about plants next time. No? Alright then.
