# Crate clap

[Source](https://docs.rs/clap/4.4.0/src/clap/lib.rs.html#6-120)

> **Command Line Argument Parser for Rust**

Quick Links:

- Derive [tutorial](https://docs.rs/clap/4.4.0/clap/_derive/_tutorial/index.html) and [reference](https://docs.rs/clap/4.4.0/clap/_derive/index.html)
- Builder [tutorial](https://docs.rs/clap/4.4.0/clap/_tutorial/index.html) and [reference](https://docs.rs/clap/4.4.0/clap/index.html)
- [Cookbook](https://docs.rs/clap/4.4.0/clap/_derive/_cookbook/index.html)
- [FAQ](https://docs.rs/clap/4.4.0/clap/_faq/index.html)
- [Discussions](https://github.com/clap-rs/clap/discussions)

### Aspirations

- Out of the box, users get a polished CLI experience
  - Including common argument behavior, help generation, suggested fixes for users, colored output, [shell completions](https://github.com/clap-rs/clap/tree/master/clap_complete), etc
- Flexible enough to port your existing CLI interface
  - However, we won’t necessarily streamline support for each use case
- Reasonable parse performance
- Resilient maintainership, including
  - Willing to break compatibility rather than batching up breaking changes in large releases
  - Leverage feature flags to keep to one active branch
  - Being under [WG-CLI](https://github.com/rust-cli/team/) to increase the bus factor
- We follow semver and will wait about 6-9 months between major breaking changes
- We will support the last two minor Rust releases (MSRV, currently 1.70.0)

While these aspirations can be at odds with fast build times and low binary size, we will still strive to keep these reasonable for the flexibility you get. Check out the [argparse-benchmarks](https://github.com/rust-cli/argparse-benchmarks-rs) for CLI parsers optimized for other use cases.

### Example

Run

``` console
$ cargo add clap --features derive
```

*(See also [feature flag reference](https://docs.rs/clap/4.4.0/clap/_features/index.html))*

Then define your CLI in `main.rs`:

``` rust
use clap::Parser;

/// Simple program to greet a person
#[derive(Parser, Debug)]
#[command(author, version, about, long_about = None)]
struct Args {
    /// Name of the person to greet
    #[arg(short, long)]
    name: String,

    /// Number of times to greet
    #[arg(short, long, default_value_t = 1)]
    count: u8,
}

fn main() {
    let args = Args::parse();

    for _ in 0..args.count {
        println!("Hello {}!", args.name)
    }
}
```

And try it out:

``` console
$ demo --help
A simple to use, efficient, and full-featured Command Line Argument Parser

Usage: demo[EXE] [OPTIONS] --name <NAME>

Options:
  -n, --name <NAME>    Name of the person to greet
  -c, --count <COUNT>  Number of times to greet [default: 1]
  -h, --help           Print help
  -V, --version        Print version

$ demo --name Me
Hello Me!
```

*(version number and `.exe` extension on windows replaced by placeholders)*

See also the derive [tutorial](https://docs.rs/clap/4.4.0/clap/_derive/_tutorial/index.html) and [reference](https://docs.rs/clap/4.4.0/clap/_derive/index.html)

#### Related Projects

Augment clap:

- [wild](https://crates.io/crates/wild) for supporting wildcards (`*`) on Windows like you do Linux
- [argfile](https://crates.io/crates/argfile) for loading additional arguments from a file (aka response files)
- [shadow-rs](https://crates.io/crates/shadow-rs) for generating `Command::long_version`
- [clap_mangen](https://crates.io/crates/clap_mangen) for generating man page source (roff)
- [clap_complete](https://crates.io/crates/clap_complete) for shell completion support

CLI Helpers

- [cio](https://crates.io/crates/clio) for reading/writing to files specified as arguments
- [clap-verbosity-flag](https://crates.io/crates/clap-verbosity-flag)
- [clap-cargo](https://crates.io/crates/clap-cargo)
- [concolor-clap](https://crates.io/crates/concolor-clap)

Testing

- [`trycmd`](https://crates.io/crates/trycmd): Bulk snapshot testing
- [`snapbox`](https://crates.io/crates/snapbox): Specialized snapshot testing
- [`assert_cmd`](https://crates.io/crates/assert_cmd) and [`assert_fs`](https://crates.io/crates/assert_fs): Customized testing

Documentation:

- [Command-line Apps for Rust](https://rust-cli.github.io/book/index.html) book

## Modules

- [_cookbook](https://docs.rs/clap/4.4.0/clap/_cookbook/index.html) (`unstable-doc`): Documentation: Cookbook
- [_derive](https://docs.rs/clap/4.4.0/clap/_derive/index.html) (`unstable-doc`): Documentation: Derive Reference
- [_faq](https://docs.rs/clap/4.4.0/clap/_faq/index.html) (`unstable-doc`): Documentation: FAQ

## Macros

- [arg](https://docs.rs/clap/4.4.0/clap/macro.arg.html): Create an [`Arg`](https://docs.rs/clap/4.4.0/clap/struct.Arg.html) from a usage string.
- [command](https://docs.rs/clap/4.4.0/clap/macro.command.html) (`cargo`): Allows you to build the `Command` instance from your Cargo.toml at compile time.
- [crate_authors](https://docs.rs/clap/4.4.0/clap/macro.crate_authors.html) (`cargo`): Allows you to pull the authors for the command from your Cargo.toml at compile time in the form: `"author1 lastname <author1@example.com>:author2 lastname <author2@example.com>"`

## Structs

- [Arg](https://docs.rs/clap/4.4.0/clap/struct.Arg.html): The abstract representation of a command line argument. Used to set all the options and relationships that define a valid argument for the program.
- [ArgGroup](https://docs.rs/clap/4.4.0/clap/struct.ArgGroup.html): Family of related [arguments](https://docs.rs/clap/4.4.0/clap/struct.Arg.html).
- [ArgMatches](https://docs.rs/clap/4.4.0/clap/struct.ArgMatches.html): Container for parse results.

## Enums

- [ArgAction](https://docs.rs/clap/4.4.0/clap/enum.ArgAction.html): Behavior of arguments when they are encountered while parsing
- [ColorChoice](https://docs.rs/clap/4.4.0/clap/enum.ColorChoice.html): Represents the color preferences for program output
- [ValueHint](https://docs.rs/clap/4.4.0/clap/enum.ValueHint.html): Provide shell with hint on how to complete an argument.

## Traits

- [Args](https://docs.rs/clap/4.4.0/clap/trait.Args.html): Parse a set of arguments into a user-defined container.
- [CommandFactory](https://docs.rs/clap/4.4.0/clap/trait.CommandFactory.html): Create a [`Command`](https://docs.rs/clap/4.4.0/clap/struct.Command.html) relevant for a user-defined container.
- [FromArgMatches](https://docs.rs/clap/4.4.0/clap/trait.FromArgMatches.html): Converts an instance of [`ArgMatches`](https://docs.rs/clap/4.4.0/clap/struct.ArgMatches.html) to a user-defined container.

## Type Definitions

- [Error](https://docs.rs/clap/4.4.0/clap/type.Error.html): Command Line Argument Parser Error
