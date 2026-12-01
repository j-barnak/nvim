# `struct` — Interpret bytes as packed binary data

## Format Strings

### Byte Order, Size, and Alignment

By default, C types are represented in the machine’s native format and byte order, and properly aligned by skipping pad bytes if necessary (according to the rules used by the C compiler). This behavior is chosen so that the bytes of a packed struct correspond exactly to the memory layout of the corresponding C struct. Whether to use native byte ordering and padding or standard formats depends on the application.

Alternatively, the first character of the format string can be used to indicate the byte order, size and alignment of the packed data, according to the following table:

| Character | Byte order             | Size     | Alignment |
|-----------|------------------------|----------|-----------|
| `@`       | native                 | native   | native    |
| `=`       | native                 | standard | none      |
| `<`       | little-endian          | standard | none      |
| `>`       | big-endian             | standard | none      |
| `!`       | network (= big-endian) | standard | none      |

If the first character is not one of these, `'@'` is assumed.

### Type Codes

Type codes (or format codes) have the following meaning; the conversion between C and Python values should be obvious given their types. The ‘Standard size’ column refers to the size of the packed value in bytes when using standard size; that is, when the format string starts with one of `'<'`, `'>'`, `'!'` or `'='`. When using native size, the size of the packed value is platform-dependent.

| Format | C Type           | Python type       | Standard size | Notes |
|--------|------------------|-------------------|---------------|-------|
| `x`    | pad byte         | no value          |               | (7)   |
| `c`    | `char`           | bytes of length 1 | 1             |       |
| `b`    | `signed char`    | int               | 1             | (2)   |
| `B`    | `unsigned char`  | int               | 1             | (2)   |
| `?`    | `_Bool`          | bool              | 1             | (1)   |
| `h`    | `short`          | int               | 2             | (2)   |
| `H`    | `unsigned short` | int               | 2             | (2)   |
| `i`    | `int`            | int               | 4             | (2)   |
| `I`    | `unsigned int`   | int               | 4             | (2)   |

> **Changed in version 3.3:** Added support for the `'n'` and `'N'` formats.

> **Changed in version 3.6:** Added support for the `'e'` format.

> **Changed in version 3.14:** Added support for the `'F'` and `'D'` formats.

> **Changed in version 3.15:** Added support for the `'Zf'` and `'Zd'` formats. `'F'` and `'D'` formats are [soft deprecated](../glossary.md#term-soft-deprecated).

> [!NOTE] See also
> The [`array`](array.md#module-array) and [ctypes](ctypes.md#ctypes-fundamental-data-types) modules, as well as third-party modules like [numpy](https://numpy.org/doc/stable/reference/arrays.interface.html#object.__array_interface__), use similar – but slightly different – type codes.

Notes:

1.  The `'?'` conversion code corresponds to the `_Bool` type defined by C standards since C99. In standard mode, it is represented by one byte.

2.  When attempting to pack a non-integer using any of the integer conversion codes, if the non-integer has a [`__index__()`](../reference/datamodel.md#object.__index__) method then that method is called to convert the argument to an integer before packing.

    > **Changed in version 3.2:** Added use of the [`__index__()`](../reference/datamodel.md#object.__index__) method for non-integers.

3.  The `'n'` and `'N'` conversion codes are only available for the native size (selected as the default or with the `'@'` byte order character). For the standard size, you can use whichever of the other integer formats fits your application.
