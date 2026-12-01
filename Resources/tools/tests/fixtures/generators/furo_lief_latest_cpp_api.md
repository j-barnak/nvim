# C++

## Parser

### `class Parser`

Main interface to parse an executable regardless of its format.

Subclassed by [LIEF::ELF::Parser](https://lief.re/doc/latest/formats/elf/cpp.html#classLIEF_1_1ELF_1_1Parser), [LIEF::MachO::BinaryParser](https://lief.re/doc/latest/formats/macho/cpp.html#classLIEF_1_1MachO_1_1BinaryParser), [LIEF::MachO::Parser](https://lief.re/doc/latest/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser), [LIEF::PE::Parser](https://lief.re/doc/latest/formats/pe/cpp.html#classLIEF_1_1PE_1_1Parser)

**Public Static Functions**

#### `static std::unique_ptr<Binary> parse(std::string_view filename)`

Construct an [LIEF::Binary](#classLIEF_1_1Binary) from the given filename.

> [!NOTE] See also
> [LIEF::MachO::Parser::parse](https://lief.re/doc/latest/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser_1a0428b02596087b2f0fa19461c8d9b3b6)

> [!WARNING]
> If the target file is a FAT Mach-O, it will return the **last** one

#### `template<class PathT, enable_if_path_t<PathT> = 0> static inline std::unique_ptr<Binary> parse(const PathT &filename)`

Same as [parse(std::string_view)](#classLIEF_1_1Parser_1a4b77ccf1dc25f20b44a23a010a3e7493) but the file is given as a `std::filesystem::path`.

#### `static std::unique_ptr<Binary> parse(const std::vector<uint8_t> &raw)`

Construct an [LIEF::Binary](#classLIEF_1_1Binary) from the given raw data.

> [!NOTE] See also
> [LIEF::MachO::Parser::parse](https://lief.re/doc/latest/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser_1a0428b02596087b2f0fa19461c8d9b3b6)

> [!WARNING]
> If the target file is a FAT Mach-O, it will return the **last** one

#### `static std::unique_ptr<Binary> parse(std::unique_ptr<BinaryStream> stream)`

Construct an [LIEF::Binary](#classLIEF_1_1Binary) from the given stream.

> [!NOTE] See also
> [LIEF::MachO::Parser::parse](https://lief.re/doc/latest/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Parser_1a0428b02596087b2f0fa19461c8d9b3b6)

> [!WARNING]
> If the target file is a FAT Mach-O, it will return the **last** one

## Binary

### `class Binary : public LIEF::Object`

#### `using functions_t = std::vector<Function>`

#### `using sections_t = std::vector<Section*>`

Internal container.

#### `using it_sections = ref_iterator<sections_t>`

Iterator that outputs [LIEF::Section](#classLIEF_1_1Section)&.

#### `using it_const_sections = const_ref_iterator<sections_t>`

Iterator that outputs const [LIEF::Section](#classLIEF_1_1Section)&.

#### `using symbols_t = std::vector<Symbol*>`

Internal container.

#### `using it_symbols = ref_iterator<symbols_t>`

Iterator that outputs [LIEF::Symbol](#classLIEF_1_1Symbol)&.

#### `using it_const_symbols = const_ref_iterator<symbols_t>`

Iterator that outputs const [LIEF::Symbol](#classLIEF_1_1Symbol)&.

#### `using relocations_t = std::vector<Relocation*>`

Internal container.

#### `using it_relocations = ref_iterator<relocations_t>`

Iterator that outputs [LIEF::Relocation](#classLIEF_1_1Relocation)&.

#### `using it_const_relocations = const_ref_iterator<relocations_t>`

Iterator that outputs const [LIEF::Relocation](#classLIEF_1_1Relocation)&.

#### `using instructions_it = iterator_range<assembly::Instruction::Iterator>`

Instruction iterator.

#### `virtual void patch_address(uint64_t address, const std::vector<uint8_t> &patch_value, VA_TYPES addr_type = VA_TYPES::AUTO) = 0`

Patch the content at virtual address `address` with `patch_value`.

**Parameters:**

- **address** – **[in]** Address to patch
- **patch_value** – **[in]** Patch to apply
- **addr_type** – **[in]** Specify if the address should be used as an absolute virtual address or a RVA

#### `virtual void patch_address(uint64_t address, uint64_t patch_value, size_t size = sizeof(uint64_t), VA_TYPES addr_type = VA_TYPES::AUTO) = 0`

Patch the address with the given value.

**Parameters:**

- **address** – **[in]** Address to patch
- **patch_value** – **[in]** Patch to apply
- **size** – **[in]** Size of the value in **bytes** (1, 2, … 8)
- **addr_type** – **[in]** Specify if the address should be used as an absolute virtual address or an RVA

#### `virtual result<uint64_t> offset_to_virtual_address(uint64_t offset, uint64_t slide = 0) const = 0`

Convert the given offset into a virtual address.

**Parameters:**

- **offset** – **[in]** The offset to convert.
- **slide** – **[in]** If not 0, it will replace the default base address (if any)

#### `DebugInfo *load_debug_info(std::string_view path)`

Load and associate an external debug file (e.g., DWARF or PDB) with this binary.

This method attempts to load the debug information from the file located at the given path, and binds it to the current binary instance. If successful, it returns a pointer to the loaded [DebugInfo](https://lief.re/doc/latest/extended/debug_info/index.html#classLIEF_1_1DebugInfo) object.

> [!NOTE]
> This function does not verify that the debug file matches the binary’s unique identifier (e.g., build ID, GUID).

> [!WARNING]
> It is the caller’s responsibility to ensure that the debug file is compatible with the binary. Incorrect associations may lead to inconsistent or invalid results.

**Parameters:** **path** – Path to the external debug file (e.g., `.dwarf`, `.pdb`)

**Returns:** Pointer to the loaded [DebugInfo](https://lief.re/doc/latest/extended/debug_info/index.html#classLIEF_1_1DebugInfo) object on success, or `nullptr` on failure.

## Relocation

### `class Relocation : public LIEF::Object`

Class which represents an abstracted [Relocation](#classLIEF_1_1Relocation).

Subclassed by [LIEF::COFF::Relocation](https://lief.re/doc/latest/formats/coff/cpp.html#classLIEF_1_1COFF_1_1Relocation), [LIEF::ELF::Relocation](https://lief.re/doc/latest/formats/elf/cpp.html#classLIEF_1_1ELF_1_1Relocation), [LIEF::MachO::Relocation](https://lief.re/doc/latest/formats/macho/cpp.html#classLIEF_1_1MachO_1_1Relocation), [LIEF::PE::RelocationEntry](https://lief.re/doc/latest/formats/pe/cpp.html#classLIEF_1_1PE_1_1RelocationEntry)

**Public Functions**

#### `Relocation() = default`

#### `inline Relocation(uint64_t address, uint8_t size)`

Constructor from a relocation’s address and size.

#### `~Relocation() override = default`

#### `Relocation &operator=(const Relocation&) = default`

#### `Relocation(const Relocation&) = default`

#### `inline void swap(Relocation &other)`

#### `inline virtual uint64_t address() const`

[Relocation](#classLIEF_1_1Relocation)’s address.

#### `inline virtual size_t size() const`

[Relocation](#classLIEF_1_1Relocation) size in **bits**.

#### `inline virtual void address(uint64_t address)`

#### `inline virtual void size(size_t size)`

#### `virtual void accept(Visitor &visitor) const override`

Method so that the `visitor` can visit us.

#### `inline virtual bool operator<(const Relocation &rhs) const`

Comparison based on the [Relocation](#classLIEF_1_1Relocation)’s **address**.

#### `inline virtual bool operator<=(const Relocation &rhs) const`

Comparison based on the [Relocation](#classLIEF_1_1Relocation)’s **address**.

#### `inline virtual bool operator>(const Relocation &rhs) const`

Comparison based on the [Relocation](#classLIEF_1_1Relocation)’s **address**.

#### `inline virtual bool operator>=(const Relocation &rhs) const`

Comparison based on the [Relocation](#classLIEF_1_1Relocation)’s **address**.

**Friends**

#### `friend std::ostream &operator<<(std::ostream &os, const Relocation &entry)`

## Function

### `class Function : public LIEF::Symbol`

Class that represents a function in the binary.

**Public Types**

#### `enum class FLAGS : uint32_t`

Flags used to characterize the semantics of the function.

*Values:*

##### `enumerator NONE = 0`

##### `enumerator CONSTRUCTOR = 1 << 0`

The function acts as a constructor.

Usually this flag is associated with functions that are located in the `.init_array`, `__mod_init_func` or `.tls` sections

##### `enumerator DESTRUCTOR = 1 << 1`

The function acts as a destructor.

Usually this flag is associated with functions that are located in the `.fini_array` or `__mod_term_func` sections

##### `enumerator DEBUG_INFO = 1 << 2`

The function is associated with Debug information.

##### `enumerator EXPORTED = 1 << 3`

The function is exported by the binary and the [address()](#classLIEF_1_1Function_1ae8052f13a117216f5fe7a4935de03876) method returns its virtual address in the binary.

##### `enumerator IMPORTED = 1 << 4`

The function is **imported** by the binary and the [address()](#classLIEF_1_1Function_1ae8052f13a117216f5fe7a4935de03876) should return 0.

**Public Functions**

#### `Function() = default`

#### `inline Function(std::string_view name)`

#### `inline Function(uint64_t address)`

#### `inline Function(std::string_view name, uint64_t address)`

#### `inline Function(std::string_view name, uint64_t address, FLAGS flags)`

#### `Function(const Function&) = default`

#### `Function &operator=(const Function&) = default`

#### `~Function() override = default`

#### `std::vector<FLAGS> flags_list() const`

List of [FLAGS](#classLIEF_1_1Function_1a8a2306e2bd815cc2e65a1caf80db8a9b).

#### `inline FLAGS flags() const`

#### `inline Function &add(FLAGS f)`

Add a flag to the current function.

#### `inline bool has(FLAGS f) const`

Check if the function has the given flag.

#### `inline uint64_t address() const`

Address of the current function. For functions that are set with the [FLAGS::IMPORTED](#classLIEF_1_1Function_1a8a2306e2bd815cc2e65a1caf80db8a9baddd8b20de29f8e61cc02fe0399d80d2f) flag, this value is likely 0.

#### `inline void address(uint64_t address)`

#### `virtual void accept(Visitor &visitor) const override`

**Friends**

#### `friend std::ostream &operator<<(std::ostream &os, const Function &entry)`
