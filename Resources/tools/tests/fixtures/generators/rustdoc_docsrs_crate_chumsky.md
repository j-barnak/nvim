# Crate chumsky

[Source](https://docs.rs/chumsky/latest/src/chumsky/lib.rs.html#1-4493)

[![crates.io](https://img.shields.io/crates/v/chumsky.svg)](https://crates.io/crates/chumsky) [![License](https://img.shields.io/crates/l/chumsky.svg)](https://codeberg.org/zesterer/chumsky) [![crates.io](https://docs.rs/chumsky/badge.svg)](https://docs.rs/chumsky) ![actions-badge](https://codeberg.org/zesterer/chumsky/badges/workflows/rust.yml/badge.svg?branch=main)

### Example

See [`examples/brainfuck.rs`](https://codeberg.org/zesterer/chumsky/src/branch/main/examples/brainfuck.rs) for a full [Brainfuck](https://en.wikipedia.org/wiki/Brainfuck) interpreter (`cargo run --example brainfuck -- examples/sample.bf`).

``` rust
use chumsky::prelude::*;

/// An AST (Abstract Syntax Tree) for Brainfuck instructions
#[derive(Clone)]
enum Instr {
    Left, Right,
    Incr, Decr,
    Read, Write,
    Loop(Vec<Self>), // In Brainfuck, `[...]` loop instructions contain any number of instructions
}

/// A function that generates a Brainfuck parser
fn brainfuck<'a>() -> impl Parser<'a, &'a str, Vec<Instr>> {
    // Brainfuck syntax is recursive: each instruction can contain many sub-instructions (via `[...]` loops)
    recursive(|bf| choice((
        // All of the basic instructions are just single characters
        just('<').to(Instr::Left),
        just('>').to(Instr::Right),
        just('+').to(Instr::Incr),
        just('-').to(Instr::Decr),
        just(',').to(Instr::Read),
        just('.').to(Instr::Write),
        // Loops are strings of Brainfuck instructions, delimited by square brackets
        bf.delimited_by(just('['), just(']')).map(Instr::Loop),
    ))
        // Brainfuck instructions appear sequentially, so parse as many as we need
        .repeated()
        .collect())
}

// Parse some Brainfuck with our parser
brainfuck().parse("--[>--->->->++>-<<<<<-------]>--.>---------.>--..+++.>----.>+++++++++.<<.+++.------.<-.>>+.")
```

### Performance

| Ranking | Library | Time (smaller is better) | Throughput |
|----|----|----|----|
| 1 | `chumsky` (check-only) | 140.77 µs | 797 MB/s |
| 2 | [`winnow`](https://github.com/winnow-rs/winnow) | 178.91 µs | 627 MB/s |
| 3 | `chumsky` | 210.43 µs | 533 MB/s |
| 4 | [`sn`](https://github.com/Jacherr/sn) (hand-written) | 237.94 µs | 472 MB/s |
| 5 | [`serde_json`](https://github.com/serde-rs/json) | 477.41 µs | 235 MB/s |
| 6 | [`nom`](https://github.com/rust-bakery/nom) | 526.52 µs | 213 MB/s |
| 7 | [`pest`](https://github.com/pest-parser/pest) | 1.9706 ms | 57 MB/s |
| 8 | [`pom`](https://github.com/J-F-Liu/pom) | 13.730 ms | 8 MB/s |

## Modules

- [combinator](https://docs.rs/chumsky/latest/chumsky/combinator/index.html): Combinators that allow combining and extending existing parsers.
- [container](https://docs.rs/chumsky/latest/chumsky/container/index.html): TODO
- [debug](https://docs.rs/chumsky/latest/chumsky/debug/index.html) (`debug`): Unstable utilities for debugging in-development parsers.

## Macros

- [select](https://docs.rs/chumsky/latest/chumsky/macro.select.html): Create a parser that selects one or more input patterns and map them to an output value.
- [select_ref](https://docs.rs/chumsky/latest/chumsky/macro.select_ref.html): A version of [`select!`](https://docs.rs/chumsky/latest/chumsky/macro.select.html) that selects on token by reference instead of by value.
