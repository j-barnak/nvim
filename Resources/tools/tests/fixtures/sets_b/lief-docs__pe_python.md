# Python

## Parser

### `lief.PE.parse(obj: str | io.IOBase | os.PathLike | bytes | list[int], config: lief.PE.ParserConfig) → lief.PE.Binary | None`

Parse the PE binary from the given parameter and return a [`lief.PE.Binary`](#lief.PE.Binary) object

### `lief.PE.parse_from_dump(obj: str | io.IOBase | os.PathLike | bytes | list[int], addr: int, config: lief.PE.ParserConfig) → lief.PE.Binary | None`

Parse the PE binary from a memory dump given in the first parameter.

A dump is a raw capture of the process’ memory that was mapped starting at the virtual address given in the second parameter.

### `class lief.PE.ParserConfig(self)`

Bases: `object`

This class is used to configure the behavior of the PE Parser ([`lief.PE.parse()`](#lief.PE.parse))

#### `all = <lief._lief.PE.ParserConfig object>`

#### `default_conf = <lief._lief.PE.ParserConfig object>`

#### `property parse_arm64x_binary → bool`

Whether to parse nested ARM64X binaries.

This option is disabled by default because it can introduce significant parsing overhead.

#### `property parse_exceptions → bool`

Whether to parse in-depth exception metadata.

This option is disabled by default because it can introduce significant parsing overhead.

#### `property parse_exports → bool`

Whether to parse the PE Export Directory.

#### `property parse_imports → bool`

Whether to parse the PE Import Directory.

#### `property parse_reloc → bool`

Whether to parse PE relocations.

#### `property parse_rsrc → bool`

Whether to parse the PE resources tree.

#### `property parse_signature → bool`

Whether to parse the PE Authenticode signature.

#### `property rebase → int | None`

If set, this value holds the original image base from which the binary should be rebased. This is used to *undo* relocations and IAT bindings when parsing a PE loaded in memory.

## Import

### `class lief.PE.Import(self)`

### `class lief.PE.Import(self, library_name: str)`

Bases: `Object`

Class that represents a PE import

Overloaded function.

1.  `__init__(self) -> None`

Default constructor

2.  `__init__(self, library_name: str) -> None`

Constructor from a library name

#### `add_entry(self, entry: lief._lief.PE.ImportEntry) → lief._lief.PE.ImportEntry`

#### `add_entry(self, function_name: str) → lief._lief.PE.ImportEntry`

Add an [`ImportEntry`](#lief.PE.ImportEntry) (function) to the current import

#### `property directory → lief.PE.DataDirectory | None`

Return the [`DataDirectory`](#lief.PE.DataDirectory) associated with this import.

It should be the one at index [`lief.PE.DataDirectory.TYPES.IMPORT_TABLE`](#lief.PE.DataDirectory.TYPES.IMPORT_TABLE). It can return None if the Import directory can’t be resolved.

#### `property entries → lief.PE.Import.it_entries`

Iterator over the [`ImportEntry`](#lief.PE.ImportEntry) (functions)

#### `property forwarder_chain → int`

The index of the first forwarder reference

#### `get_entry(self, function_name: str) → lief._lief.PE.ImportEntry | None`

Return the [`ImportEntry`](#lief.PE.ImportEntry) with the given name or None if not found

#### `get_function_rva_from_iat(self, function_name: str) → int | lief._lief.lief_errors`

Return the relative virtual address of the given function within the *Import Address Table*

#### `property iat_directory → lief.PE.DataDirectory | None`

Return the [`DataDirectory`](#lief.PE.DataDirectory) associated with the `IAT` table.

It should be the one at index [`lief.PE.DataDirectory.TYPES.IAT`](#lief.PE.DataDirectory.TYPES.IAT). It can return None if the IAT directory can’t be resolved.

#### `property import_address_table_rva → int`

The RVA of the import address table (`IAT`). The content of this table is **identical** to the content of the Import Lookup Table (`ILT`) until the image is bound.

> [!WARNING]
> This address could change when re-building the binary

#### `property import_lookup_table_rva → int`

The RVA of the import lookup table. This table contains the [`name`](#lief.PE.ImportEntry.name) or the [`ordinal`](#lief.PE.ImportEntry.ordinal) for all the imports.

#### `property name → str | bytes`

Library name (e.g. `kernel32.dll`)

#### `property name_rva → int`

The original name rva

#### `remove_entry(self, name: str) → bool`

#### `remove_entry(self, ord: int) → bool`

Overloaded function.

1.  `remove_entry(self, name: str) -> bool`

    > Remove the import entry with the given name.
    >
    > Return True if the deletion succeeds, False otherwise

2.  `remove_entry(self, ord: int) -> bool`

    > Remove the import entry with the given ordinal number
    >
    > Return True if the deletion succeeds, False otherwise

#### `property timedatestamp → int`

The stamp that is set to zero until the image is bound.

After the image is bound, this field is set to the time/data stamp of the DLL

------------------------------------------------------------------------

## Import Entry

![Inheritance diagram](https://lief.re/doc/latest/_images/inheritance-0d8847179a2a8791a1abb018ab960e38abe26ede.png)

### `class lief.PE.ImportEntry(self)`

### `class lief.PE.ImportEntry(self, import_name: str)`

### `class lief.PE.ImportEntry(self, data: int, type: lief._lief.PE.PE_TYPE)`

Bases: [`Symbol`](https://lief.re/doc/latest/api/binary_abstraction/python.html#lief.Symbol)

Class that represents an entry (i.e. an import) in the import table ([`Import`](#lief.PE.Import)).

It extends the [`lief.Symbol`](https://lief.re/doc/latest/api/binary_abstraction/python.html#lief.Symbol) generic class that provides the [`lief.Symbol.name`](https://lief.re/doc/latest/api/binary_abstraction/python.html#lief.Symbol.name) and [`lief.Symbol.value`](https://lief.re/doc/latest/api/binary_abstraction/python.html#lief.Symbol.value)

Overloaded function.

1.  `__init__(self) -> None`
2.  `__init__(self, import_name: str) -> None`

Constructor from a [`name`](#lief.PE.ImportEntry.name)

3.  `__init__(self, data: int, type: lief._lief.PE.PE_TYPE) -> None`

#### `copy(self) → lief._lief.PE.ImportEntry`

Duplicate the current instance of this object

#### `property data → int`

Raw value

#### `property demangled_name → str`

Demangled representation of the symbol or an empty string if it can’t be demangled.

#### `property hint → int`

Index into the [`lief.PE.Export.entries`](#lief.PE.Export.entries) that is used to speed-up the symbol resolution

#### `property iat_address → int`

**Original** address of the entry in the Import Address Table

#### `property iat_value → int`

Value of the current entry in the Import Address Table. It should match the lookup table value.

#### `property ilt_value → int`

Original value in the import lookup table.

This value should match the [`iat_value`](#lief.PE.ImportEntry.iat_value)

#### `property is_ordinal → bool`

`True` if it is an import by ordinal

#### `property name → str | bytes`

Import name if not ordinal

#### `property ordinal → int`

Ordinal value (if any). See: [`is_ordinal`](#lief.PE.ImportEntry.is_ordinal)

------------------------------------------------------------------------

## Utilities

### `lief.PE.check_layout(binary: lief.PE.Binary) → tuple[bool, str]`

Check that the layout of the given binary is correct from the Windows loader perspective.

### `lief.is_pe(*args) → bool`

### `lief.is_pe(raw: collections.abc.Sequence[int]) → bool`

Overloaded function.

1.  `is_pe(file: Union[str | os.PathLike]) -> bool`

Check if the given file is a `PE`

2.  `is_pe(raw: collections.abc.Sequence[int]) -> bool`

Check if the given raw data is a `PE`

### `lief.PE.get_type(*args) → lief.PE.PE_TYPE | lief.lief_errors`

### `lief.PE.get_type(raw: collections.abc.Sequence[int]) → lief._lief.PE.PE_TYPE | lief._lief.lief_errors`

Overloaded function.

1.  `get_type(file: Union[str | os.PathLike]) -> Union[lief._lief.PE.PE_TYPE, lief._lief.lief_errors]`

    > If the input file is a valid `PE`, return the [`PE_TYPE`](#lief.PE.PE_TYPE). Otherwise, return a [`lief.lief_errors`](https://lief.re/doc/latest/api/error_handling/index.html#lief.lief_errors).

2.  `get_type(raw: collections.abc.Sequence[int]) -> Union[lief._lief.PE.PE_TYPE, lief._lief.lief_errors]`

### `lief.PE.get_imphash(binary: lief.PE.Binary, mode: lief.PE.IMPHASH_MODE) → str`

Compute the hash of imported functions

Properties of the hash generated:

> - Order agnostic
> - Case agnostic
> - Ordinal (**in some extent**) agnostic

If one needs the same output as Virus Total (i.e. pefile), you can use [`PEFILE`](#lief.PE.IMPHASH_MODE.PEFILE) as second parameter.

> [!WARNING]
> The algorithm used to compute the *imphash* value has some variations compared to Yara, pefile, VT implementation

> [!NOTE] See also
> [https://www.fireeye.com/blog/threat-research/2014/01/tracking-malware-import-hashing.html](https://www.fireeye.com/blog/threat-research/2014/01/tracking-malware-import-hashing.html)

### `class lief.PE.IMPHASH_MODE(*values)`

Bases: `Enum`

Enum to define the behavior of [`get_imphash()`](#lief.PE.get_imphash)

#### `DEFAULT = 0`

#### `LIEF = 0`

#### `PEFILE = 1`

#### `VT = 1`

### `lief.PE.resolve_ordinals(imp: lief.PE.Import, strict: bool, use_std: bool) → lief.PE.Import | lief.lief_errors`

Take a [`Import`](#lief.PE.Import) as input and try to resolve its ordinal imports.

If the `strict` boolean parameter is set, a [`lief.lief_errors.not_found`](https://lief.re/doc/latest/api/error_handling/index.html#lief.lief_errors.not_found) error is returned upon the first non-resolvable ordinal.
