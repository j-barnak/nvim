# C++

## Parser

### `class Parser`

Main interface to parse an executable regardless of its format.

Subclassed by [LIEF::ELF::Parser](https://lief.re/doc/stable/formats/elf/cpp.html#classLIEF_1_1ELF_1_1Parser), [LIEF::MachO::BinaryParser](https://lief.re/doc/stable/formats/macho/cpp.html#classLIEF_1_1MachO_1_1BinaryParser), [LIEF::MachO::Parser](https://lief.re/doc/stable/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser), [LIEF::PE::Parser](https://lief.re/doc/stable/formats/pe/cpp.html#classLIEF_1_1PE_1_1Parser)

**Public Static Functions**

#### `static std::unique_ptr<Binary> parse(const std::string &filename)`

Construct an [LIEF::Binary](#classLIEF_1_1Binary) from the given filename.

> [!NOTE] See also
> [LIEF::MachO::Parser::parse](https://lief.re/doc/stable/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser_1afff0664e5914b242acba1d927d63309d)

> [!WARNING]
> If the target file is a FAT Mach-O, it will return the **last** one

#### `static std::unique_ptr<Binary> parse(const std::vector<uint8_t> &raw)`

Construct an [LIEF::Binary](#classLIEF_1_1Binary) from the given raw data.

> [!NOTE] See also
> [LIEF::MachO::Parser::parse](https://lief.re/doc/stable/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser_1afff0664e5914b242acba1d927d63309d)

> [!WARNING]
> If the target file is a FAT Mach-O, it will return the **last** one

#### `static std::unique_ptr<Binary> parse(std::unique_ptr<BinaryStream> stream)`

Construct an [LIEF::Binary](#classLIEF_1_1Binary) from the given stream.

> [!NOTE] See also
> [LIEF::MachO::Parser::parse](https://lief.re/doc/stable/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser_1afff0664e5914b242acba1d927d63309d)

> [!WARNING]
> If the target file is a FAT Mach-O, it will return the **last** one

## Symbol

### `class Symbol : public LIEF::Object`

This class represents a symbol in an executable format.

Subclassed by [LIEF::COFF::Symbol](https://lief.re/doc/stable/formats/coff/cpp.html#classLIEF_1_1COFF_1_1Symbol), [LIEF::ELF::Symbol](https://lief.re/doc/stable/formats/elf/cpp.html#classLIEF_1_1ELF_1_1Symbol), [LIEF::Function](#classLIEF_1_1Function), [LIEF::MachO::Symbol](https://lief.re/doc/stable/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Symbol), [LIEF::PE::DelayImportEntry](https://lief.re/doc/stable/formats/pe/cpp.html#classLIEF_1_1PE_1_1DelayImportEntry), [LIEF::PE::ExportEntry](https://lief.re/doc/stable/formats/pe/cpp.html#classLIEF_1_1PE_1_1ExportEntry), [LIEF::PE::ImportEntry](https://lief.re/doc/stable/formats/pe/cpp.html#classLIEF_1_1PE_1_1ImportEntry)

**Public Functions**

#### `Symbol() = default`

#### `inline Symbol(std::string name)`

#### `inline Symbol(std::string name, uint64_t value)`

#### `inline Symbol(std::string name, uint64_t value, uint64_t size)`

#### `Symbol(const Symbol&) = default`

#### `Symbol &operator=(const Symbol&) = default`

#### `Symbol(Symbol&&) = default`

#### `Symbol &operator=(Symbol&&) = default`

#### `~Symbol() override = default`

#### `void swap(Symbol &other) noexcept`

#### `inline virtual const std::string &name() const`

Return the symbol’s name.

#### `inline virtual std::string &name()`

#### `inline virtual void name(std::string name)`

Set symbol name.

#### `inline virtual uint64_t value() const`

[Symbol](#classLIEF_1_1Symbol)’s value which is usually the **address** of the symbol.

#### `inline virtual void value(uint64_t value)`

#### `inline virtual uint64_t size() const`

The size of the symbol (when applicable).

#### `inline virtual void size(uint64_t value)`

#### `virtual void accept(Visitor &visitor) const override`

Method so that the `visitor` can visit us.

**Friends**

#### `friend std::ostream &operator<<(std::ostream &os, const Symbol &entry)`
