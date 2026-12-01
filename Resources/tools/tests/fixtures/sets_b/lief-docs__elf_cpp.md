# C++

## Parser

### `class Parser : public LIEF::Parser`

Class which parses and transforms an ELF file into a [ELF::Binary](#classLIEF_1_1ELF_1_1Binary) object.

Subclassed by [LIEF::OAT::Parser](https://lief.re/doc/latest/formats/android/oat/cpp.html#classLIEF_1_1OAT_1_1Parser)

**Public Types**

#### `enum ELF_TYPE`

*Values:*

##### `enumerator ELF_UNKNOWN`

##### `enumerator ELF32`

##### `enumerator ELF64`

**Public Functions**

#### `Parser &operator=(const Parser&) = delete`

#### `Parser(const Parser&) = delete`

#### `~Parser()`

**Public Static Functions**

#### `static std::unique_ptr<Binary> parse(std::string_view file, const ParserConfig &conf = ParserConfig::all())`

Parse an ELF file and return a [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary) object.

For weird binaries (e.g. sectionless) you can choose which method to use for counting dynamic symbols

**Parameters:**

- **file** – **[in]** Path to the ELF binary
- **conf** – **[in]** Optional configuration for the parser

**Returns:** [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary) as a `unique_ptr`

#### `template<class PathT, enable_if_path_t<PathT> = 0> static inline std::unique_ptr<Binary> parse(const PathT &file, const ParserConfig &conf = ParserConfig::all())`

Same as [parse(std::string_view, const ParserConfig&)](#classLIEF_1_1ELF_1_1Parser_1a156c6a26865cb80101a1e8997720be5b) but the file is given as a `std::filesystem::path`.

#### `static std::unique_ptr<Binary> parse(const std::vector<uint8_t> &data, const ParserConfig &conf = ParserConfig::all())`

Parse the given raw data as an ELF binary and return a [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary) object.

For weird binaries (e.g. sectionless) you can choose which method to use to count dynamic symbols

**Parameters:**

- **data** – **[in]** Raw ELF as a std::vector of uint8_t
- **conf** – **[in]** Optional configuration for the parser

**Returns:** [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary)

#### `static std::unique_ptr<Binary> parse(std::unique_ptr<BinaryStream> stream, const ParserConfig &conf = ParserConfig::all())`

Parse the ELF binary from the given stream and return a [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary) object.

For weird binaries (e.g. sectionless) you can choose which method to use to count dynamic symbols

**Parameters:**

- **stream** – **[in]** The stream which wraps the ELF binary
- **conf** – **[in]** Optional configuration for the parser

**Returns:** [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary)

#### `static std::unique_ptr<Binary> parse_from_memory(uintptr_t address, const ParserConfig &conf = ParserConfig::all())`

Parse the ELF binary from the given memory address.

**Parameters:**

- **address** – **[in]** Base address of the ELF binary in memory
- **conf** – **[in]** Optional configuration for the parser

**Returns:** [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary)

#### `static std::unique_ptr<Binary> parse_from_memory(uintptr_t address, size_t size, const ParserConfig &conf = ParserConfig::all())`

Parse the ELF binary from the given memory address with the given size.

**Parameters:**

- **address** – **[in]** Base address of the ELF binary in memory
- **size** – **[in]** Size of the memory region
- **conf** – **[in]** Optional configuration for the parser

**Returns:** [LIEF::ELF::Binary](#classLIEF_1_1ELF_1_1Binary)

#### `static std::unique_ptr<Binary> parse_from_dump(std::string_view filepath, uint64_t addr, const ParserConfig &conf = ParserConfig::all())`

Parse an ELF binary from a memory dump located on disk.

A dump is a raw capture of the process memory that was mapped starting at the virtual address `addr`. This is typically used to parse an ELF image that has been dumped from memory (e.g. from a debugger or a runtime hook).

**Parameters:**

- **filepath** – **[in]** Path to the file that contains the memory dump
- **addr** – **[in]** Virtual address at which the dump was mapped
- **conf** – **[in]** Optional configuration for the parser

#### `template<class PathT, enable_if_path_t<PathT> = 0> static inline std::unique_ptr<Binary> parse_from_dump(const PathT &filepath, uint64_t addr, const ParserConfig &conf = ParserConfig::all())`

Same as [parse_from_dump(std::string_view, uint64_t, const ParserConfig&)](#classLIEF_1_1ELF_1_1Parser_1a0d09451198a249a249f05f372c311c8e) but the dump file is given as a `std::filesystem::path`.

#### `static std::unique_ptr<Binary> parse_from_dump(BinaryStream &stream, uint64_t addr, const ParserConfig &conf = ParserConfig::all())`

Same as [parse_from_dump(std::string_view, uint64_t, const ParserConfig&)](#classLIEF_1_1ELF_1_1Parser_1a0d09451198a249a249f05f372c311c8e) but the dump is wrapped in the given **non-owned** stream.

#### `static std::unique_ptr<Binary> parse_from_dump(std::unique_ptr<BinaryStream> stream, uint64_t addr, const ParserConfig &conf = ParserConfig::all())`

Same as [parse_from_dump(std::string_view, uint64_t, const ParserConfig&)](#classLIEF_1_1ELF_1_1Parser_1a0d09451198a249a249f05f372c311c8e) but the dump is wrapped in the given **owned** stream.

**Public Static Attributes**

#### `static constexpr uint32_t NB_MAX_SYMBOLS = 1000000`

#### `static constexpr uint32_t DELTA_NB_SYMBOLS = 3000`

#### `static constexpr uint32_t NB_MAX_BUCKETS = NB_MAX_SYMBOLS`

#### `static constexpr uint32_t NB_MAX_CHAINS = 1000000`

#### `static constexpr uint32_t NB_MAX_SEGMENTS = 10000`

#### `static constexpr uint32_t NB_MAX_SECTION_SEGMENT_LINKS = 1000000`

#### `static constexpr uint32_t NB_MAX_RELOCATIONS = 3000000`

#### `static constexpr uint32_t NB_MAX_DYNAMIC_ENTRIES = 1000`

#### `static constexpr uint32_t MAX_SEGMENT_SIZE = 3_GB`

**Friends**

#### `friend class OAT::Parser`

### `struct ParserConfig`

This structure is used to tweak the ELF [Parser](#classLIEF_1_1ELF_1_1Parser) ([ELF::Parser](#classLIEF_1_1ELF_1_1Parser)).

**Public Types**

#### `enum class DYNSYM_COUNT`

Methods that can be used by the [LIEF::ELF::Parser](#classLIEF_1_1ELF_1_1Parser) to count the number of dynamic symbols.

*Values:*

##### `enumerator AUTO = 0`

Automatic detection.

##### `enumerator SECTION`

Count based on sections (not very reliable).

##### `enumerator HASH`

Count based on hash table (reliable).

##### `enumerator RELOCATIONS`

Count based on PLT/GOT relocations (very reliable but not accurate).

**Public Members**

#### `bool parse_relocations = true`

Whether relocations (including plt-like relocations) should be parsed.

#### `bool parse_dyn_symbols = true`

Whether dynamic symbols (those from `.dynsym`) should be parsed.

#### `bool parse_symtab_symbols = true`

Whether debug symbols (those from `.symtab`) should be parsed.

#### `bool parse_symbol_versions = true`

Whether versioning symbols should be parsed.

#### `bool parse_notes = true`

Whether ELF notes information should be parsed.

#### `bool parse_overlay = true`

Whether the overlay data should be parsed.

#### `DYNSYM_COUNT count_mtd = DYNSYM_COUNT::AUTO`

The method used to count the number of dynamic symbols.

#### `uint64_t page_size = 0`

Memory page size if the binary uses a non-standard value.

For instance, SPARCV9 binary can use page size from 0x2000 to 0x100000.

**Public Static Functions**

#### `static inline ParserConfig all()`

This returns a [ParserConfig](#structLIEF_1_1ELF_1_1ParserConfig) object configured to process all the ELF elements.

------------------------------------------------------------------------

## SYSV Hash table

### `class SysvHash : public LIEF::Object`

Class which represents the SYSV hash for the symbols resolution.

References:

- [http://www.linker-aliens.org/blogs/ali/entry/gnu_hash_elf_sections/](http://www.linker-aliens.org/blogs/ali/entry/gnu_hash_elf_sections/)
- [https://docs.oracle.com/cd/E23824_01/html/819-0690/chapter6-48031.html](https://docs.oracle.com/cd/E23824_01/html/819-0690/chapter6-48031.html)

**Public Functions**

#### `SysvHash() = default`

#### `SysvHash &operator=(const SysvHash &copy) = default`

#### `SysvHash(const SysvHash &copy) = default`

#### `SysvHash &operator=(SysvHash&&) = default`

#### `SysvHash(SysvHash&&) = default`

#### `~SysvHash() override = default`

#### `inline uint32_t nbucket() const`

Return the number of buckets used.

#### `inline uint32_t nchain() const`

Return the number of chain used.

#### `inline const std::vector<uint32_t> &buckets() const`

Buckets values.

#### `inline const std::vector<uint32_t> &chains() const`

Chains values.

#### `inline void nchain(uint32_t nb)`

#### `virtual void accept(Visitor &visitor) const override`

**Friends**

#### `friend std::ostream &operator<<(std::ostream &os, const SysvHash &sysvhash)`

------------------------------------------------------------------------

## Utilities

### `bool LIEF::ELF::check_layout(const Binary &bin, std::string *error_info = nullptr)`

Check that the layout of the given [Binary](#classLIEF_1_1ELF_1_1Binary) is correct.

### `bool LIEF::ELF::is_elf(std::string_view file)`

Check if the given file is an ELF one.

### `bool LIEF::ELF::is_elf(const std::vector<uint8_t> &raw)`

Check if the raw data is an ELF file.
