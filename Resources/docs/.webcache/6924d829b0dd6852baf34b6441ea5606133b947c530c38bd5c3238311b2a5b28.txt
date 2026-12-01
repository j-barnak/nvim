# Utilities

## Demangling

LIEF exposes a demangling API for the following formats:

**MSVC**

**Input**

``` python
lief.demangle("?h@@YAXH@Z")
```

**Result**

``` text
void __cdecl h(int)
```

**Rust**

**Input**

``` python
lief.demangle("_RNvCskwGfYPst2Cb_3foo16example_function")
```

**Result**

``` text
foo::example_function
```

**Itanium C++**

**Input**

``` python
lief.demangle("_ZTSN3lld13SpecificAllocINS_4coff9TpiSourceEEE")
```

**Result**

``` text
typeinfo name for lld::SpecificAlloc<lld::coff::TpiSource>
```

**Swift/Obj-C**

**Input**

``` python
lief.demangle("_$s10Foundation4DataV15_RepresentationON")
```

**Result**

``` text
type metadata for Foundation.Data._Representation
```

### `result<std::string> LIEF::demangle(std::string_view mangled)`

Demangle the given input.

This function only works with the extended version of LIEF

### `lief.demangle(mangled: str) → str | None`

Demangle the given input.

> [!WARNING]
> This function only works with the extended version of LIEF

[`lief::demangle`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/fn.demangle.html)

## Extended Version

To check if the current build is an [extended](https://lief.re/doc/latest/extended/intro.html#extended-intro) version, you can use:

### `bool LIEF::is_extended()`

Whether this version of LIEF includes extended features.

### `lief._lief.__extended__ = False`

Returns True when the argument is true, False otherwise. The builtins True and False are the only two instances of the class bool. The class bool is a subclass of the class int, and cannot be subclassed.

[`lief::is_extended`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/fn.is_extended.html)

In C++, you can also check if `LIEF_EXTENDED` is defined:

``` cpp
#include <LIEF/config.hpp>

#if defined(LIEF_EXTENDED)
// Extended version
#else
// Regular version
#endif
```

To get details about the version of the current extended build:

### `std::string LIEF::extended_version_info()`

Details about the extended version.

## Android Platform

### `lief.Android.code_name(version: lief.Android.ANDROID_VERSIONS) → str`

Return the Android code associated with a [`ANDROID_VERSIONS`](#lief.Android.ANDROID_VERSIONS).

For example: `Nougat`

### `lief.Android.version_string(version: lief.Android.ANDROID_VERSIONS) → str`

Return the [`ANDROID_VERSIONS`](#lief.Android.ANDROID_VERSIONS) as a string.

For example: `7.0.1`

### `class lief.Android.ANDROID_VERSIONS(*values)`

Bases: `Enum`

#### `UNKNOWN = 0`

#### `VERSION_601 = 1`

#### `VERSION_700 = 2`

#### `VERSION_710 = 3`

#### `VERSION_712 = 4`

#### `VERSION_800 = 5`

#### `VERSION_810 = 6`

#### `VERSION_900 = 7`

#### `from_value(arg: int) → lief.Android.ANDROID_VERSIONS = <nanobind.nb_func object>`

### `const char *LIEF::Android::code_name(ANDROID_VERSIONS version)`

### `const char *LIEF::Android::version_string(ANDROID_VERSIONS version)`

### `enum class LIEF::Android::ANDROID_VERSIONS`

*Values:*

#### `enumerator VERSION_UNKNOWN = 0`

#### `enumerator VERSION_601 = 1`

#### `enumerator VERSION_700 = 2`

#### `enumerator VERSION_710 = 3`

#### `enumerator VERSION_712 = 4`

#### `enumerator VERSION_800 = 5`

#### `enumerator VERSION_810 = 6`

#### `enumerator VERSION_900 = 7`

## Python Leaks

### `lief.disable_leak_warning() → None`

Disable nanobind warnings about leaked objects. For instance:

``` text
nanobind: leaked 45 instances!
nanobind: leaked 25 types!
 - leaked type "lief._lief.FORMATS"
 - ... skipped remainder
nanobind: leaked 201 functions!
 - leaked function ""
 - leaked function "export_symbol"
 - ... skipped remainder
nanobind: this is likely caused by a reference counting issue in the binding code.
```

## Helpers

The `lief.dump()` utility can be used to pretty-print a buffer.

For example:

``` python
pe = lief.PE.parse("some.exe")
assert isinstance(pe, lief.PE.Binary)

text = pe.get_section(".text")
assert isinstance(pe, lief.PE.Section)

print(lief.dump(text.content))
```

### `lief.dump(*args) → str`

### `lief.dump(buffer: bytes, title: str = '', prefix: str = '', limit: int = 0) → str`

Hexdump the provided buffer:

``` text
+---------------------------------------------------------------------+
| 88 56 05 00 00 00 00 00 00 00 00 00 22 58 05 00  | .V.........."X.. |
| 10 71 02 00 78 55 05 00 00 00 00 00 00 00 00 00  | .q..xU.......... |
| 68 5c 05 00 00 70 02 00 00 00 00 00 00 00 00 00  | h\...p.......... |
| 00 00 00 00 00 00 00 00 00 00 00 00              | ............     |
+---------------------------------------------------------------------+
```

### `inline std::string LIEF::dump(const std::vector<uint8_t> &data, std::string_view title = "", std::string_view prefix = "", size_t limit = 0)`

### `std::string LIEF::dump(const uint8_t *buffer, size_t size, std::string_view title = "", std::string_view prefix = "", size_t limit = 0)`

Hexdump the provided buffer.

For instance:

``` text
+---------------------------------------------------------------------+
| 88 56 05 00 00 00 00 00 00 00 00 00 22 58 05 00  | .V.........."X.. |
| 10 71 02 00 78 55 05 00 00 00 00 00 00 00 00 00  | .q..xU.......... |
| 68 5c 05 00 00 70 02 00 00 00 00 00 00 00 00 00  | h\...p.......... |
| 00 00 00 00 00 00 00 00 00 00 00 00              | ............     |
+---------------------------------------------------------------------+
```

### `inline std::string LIEF::dump(span<const uint8_t> data, std::string_view title = "", std::string_view prefix = "", size_t limit = 0)`

- [`lief::dump`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/fn.dump.html)
- [`lief::dump_with_limit`](https://lief-rs.s3.fr-par.scw.cloud/doc/latest/lief/fn.dump_with_limit.html)

In C++, UTF-16 strings (e.g. PE resource names) can be converted to UTF-8 with:

### `result<std::string> LIEF::u16tou8(const char16_t *buffer, size_t size, bool remove_null_char = false)`

Convert a UTF-16 buffer to a UTF-8 string.

If `remove_null_char` is set, the conversion stops at the first null character.

### `inline result<std::string> LIEF::u16tou8(const std::u16string &string, bool remove_null_char = false)`

Convert a UTF-16 string to a UTF-8 one (see the `char16_t*` overload).

These functions fail on an unpaired surrogate, while the lossy versions replace it with `U+FFFD`:

### `std::string LIEF::u16tou8_lossy(const char16_t *buffer, size_t size, bool remove_null_char = false)`

Convert a UTF-16 buffer to a UTF-8 string, replacing each unpaired surrogate with the replacement character (`U+FFFD`).

### `inline std::string LIEF::u16tou8_lossy(const std::u16string &string, bool remove_null_char = false)`

Convert a UTF-16 string to a UTF-8 one, replacing each unpaired surrogate with `U+FFFD`.
