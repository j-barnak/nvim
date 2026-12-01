# ELF

**API**

- [C++](https://lief.re/doc/latest/formats/elf/cpp.html)
- [Python](https://lief.re/doc/latest/formats/elf/python.html)
- [Rust](https://lief.re/doc/latest/formats/elf/rust.html)

## Introduction

ELF binaries can be parsed with LIEF using the `lief.ELF.parse()` ([`lief::elf::Binary::parse`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html#method.parse), [`lief.ELF.parse()`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.parse), [`LIEF::ELF::Parser::parse()`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF6Parser5parseENSt11string_viewERK12ParserConfig)) function:

**Python**

``` python
import lief

# Using filepath
elf: lief.ELF.Binary | None = lief.ELF.parse("/bin/ls")

# Using a Path from pathlib
elf: lief.ELF.Binary | None = lief.ELF.parse(pathlib.Path(r"C:\Users\test.elf"))

# Using an io object
with open("/bin/ssh", "rb") as f:
    elf: lief.ELF.Binary | None = lief.ELF.parse(f)
```

**C++**

``` cpp
#include <LIEF/ELF.hpp>

// Using a file path as a std::string
std::unique_ptr<LIEF::ELF::Binary> elf = LIEF::ELF::Parser::parse("/bin/ls");

// Using a vector
std::vector<uint8_t> my_raw_elf;
elf = LIEF::ELF::Parser::parse(my_raw_elf);
```

**Rust**

``` rust
let elf: lief::elf::Binary = lief::elf::Binary::parse("/bin/ls").unwrap();
```

> [!NOTE]
> In Python, you can also use [`lief.parse()`](https://lief.re/doc/latest/api/binary_abstraction/python.html#lief.parse), which returns a [`lief.ELF.Binary`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.Binary) object.

With the parsed ELF binary, you can use the `lief.ELF.Binary` ([`lief::elf::Binary`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html), [`lief.ELF.Binary`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.Binary), [`LIEF::ELF::Binary`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF6BinaryE)) API to inspect or modify the binary itself.

**Python**

``` python
elf: lief.ELF.Binary

print(elf.header.entrypoint)

for section in elf.sections:
    print(section.name, len(section.content))
```

**C++**

``` cpp
std::unique_ptr<LIEF::ELF::Binary> elf;

std::cout << elf->header().entrypoint();

for (const LIEF::ELF::Section& section : elf->sections()) {
  std::cout << section.name() << section.content().size() << '\n';
}
```

**Rust**

``` rust
let elf: &lief::elf::Binary = some_elf;

println!("{}", elf.header().entrypoint());

for section in elf.sections() {
    println!("{} {}", section.name(), section.content().len());
}
```

After modifying a `lief.ELF.Binary` ([`lief::elf::Binary`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html), [`lief.ELF.Binary`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.Binary), [`LIEF::ELF::Binary`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF6BinaryE)) object, you can use the `lief.ELF.Binary.write()` ([`lief::elf::Binary::write`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html#method.write), [`lief::elf::Binary::write_with_config`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html#method.write_with_config), [`lief.ELF.Binary.write()`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.Binary.write), [`LIEF::ELF::Binary::write()`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF6Binary5writeERKNSt6stringE)) method to write it back to a raw ELF file.

**Python**

``` python
elf: lief.ELF.Binary

elf.add_library("libdemo.so")
elf.write("new.elf")
```

**C++**

``` cpp
std::unique_ptr<LIEF::ELF::Binary> elf;

elf->add_library("libdemo.so");
elf->write("new.elf");
```

**Rust**

``` rust
let elf: &mut lief::elf::Binary = some_elf;

elf.add_library("libdemo.so");
elf.write("new.elf");
```

> [!NOTE] See also
> [Binary Abstraction](https://lief.re/doc/latest/api/binary_abstraction/index.html#binary-abstraction)

You can also use `lief.ELF.Binary.write_to_bytes()` ([`lief::elf::Binary::write_to_bytes`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html#method.write_to_bytes), [`lief::elf::Binary::write_to_bytes_with_config`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/elf/struct.Binary.html#method.write_to_bytes_with_config), [`lief.ELF.Binary.write_to_bytes()`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.Binary.write_to_bytes), [`std::unique_ptr<Builder> LIEF::ELF::Binary::write(std::ostream &)`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF6Binary5writeERNSt7ostreamE), [`std::unique_ptr<Builder> LIEF::ELF::Binary::write(std::ostream &, const Builder::config_t &)`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF6Binary5writeERNSt7ostreamERKN7Builder8config_tE)) to get the new ELF binary as a buffer of bytes:

> [!NOTE]
> This API can also take an extra `lief.ELF.Builder.config_t` ([`lief.ELF.Builder.config_t`](https://lief.re/doc/latest/formats/elf/python.html#lief.ELF.Builder.config_t), [`LIEF::ELF::Builder::config_t`](https://lief.re/doc/latest/formats/elf/cpp.html#_CPPv4N4LIEF3ELF7Builder8config_tE)) parameter.

**Python**

``` python
elf: lief.ELF.Binary

new_elf: bytes = elf.write_to_bytes()
```

**C++**

``` cpp
std::unique_ptr<LIEF::ELF::Binary> elf;

std::ostringstream os;
elf->write(os);
std::string buffer = os.str();

const auto* start = reinterpret_cast<const uint8_t*>(buffer.data());
size_t size = buffer.size();
```

**Rust**

``` rust
let elf: &mut lief::elf::Binary = some_elf;

let bytes: Vec<u8> = elf.write_to_bytes();
```

## R[UN]PATH Modification

LIEF provides comprehensive facilities for manipulating a binary’s RPATH/RUNPATH.

> [!TIP] DT_RPATH vs DT_RUNPATH
> `DT_RPATH` and `DT_RUNPATH` are both dynamic tags used to specify runtime library search paths.
>
> `DT_RPATH` is now considered legacy because it does not respect the precedence of the `LD_LIBRARY_PATH` environment variable. This means that if `LD_LIBRARY_PATH` is set to a valid directory where the library can be found, it will be ignored in favor of the `DT_RPATH` value. Therefore, the `DT_RUNPATH` tag should be preferred over `DT_RPATH`.
>
> Note that if both tags are present, the loader will use the `DT_RUNPATH` entry over the legacy `DT_RPATH`.

The RPATH/RUNPATH modifications supported by LIEF include:

**Adding a new entry**

**Changing an entry**

**Removing entries**

You can also check the [lief-patchelf](https://lief.re/doc/latest/tools/lief-patchelf/index.html#tools-lief-patchelf) section for a command-line interface.
