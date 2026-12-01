# 7.3. `struct` — Interpret strings as packed binary data

## 7.3.2. Format Strings

### 7.3.2.1. Byte Order, Size, and Alignment

By default, C types are represented in the machine’s native format and byte order, and properly aligned by skipping pad bytes if necessary (according to the rules used by the C compiler).

Alternatively, the first character of the format string can be used to indicate the byte order, size and alignment of the packed data, according to the following table:

| Character | Byte order             | Size     | Alignment |
|-----------|------------------------|----------|-----------|
| `@`       | native                 | native   | native    |
| `=`       | native                 | standard | none      |
| `<`       | little-endian          | standard | none      |
| `>`       | big-endian             | standard | none      |
| `!`       | network (= big-endian) | standard | none      |

If the first character is not one of these, `'@'` is assumed.

### 7.3.2.2. Format Characters

Format characters have the following meaning; the conversion between C and Python values should be obvious given their types. The ‘Standard size’ column refers to the size of the packed value in bytes when using standard size; that is, when the format string starts with one of `'<'`, `'>'`, `'!'` or `'='`. When using native size, the size of the packed value is platform-dependent.

| Format | C Type           | Python type        | Standard size | Notes |
|--------|------------------|--------------------|---------------|-------|
| `x`    | pad byte         | no value           |               |       |
| `c`    | `char`           | string of length 1 | 1             |       |
| `b`    | `signed char`    | integer            | 1             | (3)   |
| `B`    | `unsigned char`  | integer            | 1             | (3)   |
| `?`    | `_Bool`          | bool               | 1             | (1)   |
| `h`    | `short`          | integer            | 2             | (3)   |
| `H`    | `unsigned short` | integer            | 2             | (3)   |
| `i`    | `int`            | integer            | 4             | (3)   |
| `I`    | `unsigned int`   | integer            | 4             | (3)   |

Notes:

1.  The `'?'` conversion code corresponds to the `_Bool` type defined by C99. If this type is not available, it is simulated using a `char`. In standard mode, it is always represented by one byte.

    > **New in version 2.6.**

2.  The `'q'` and `'Q'` conversion codes are available in native mode only if the platform C compiler supports C `long long`, or, on Windows, `__int64`. They are always available in standard modes.

    > **New in version 2.2.**

3.  When attempting to pack a non-integer using any of the integer conversion codes, if the non-integer has a [`__index__()`](../reference/datamodel.md#object.__index__) method then that method is called to convert the argument to an integer before packing. If no [`__index__()`](../reference/datamodel.md#object.__index__) method exists, or the call to [`__index__()`](../reference/datamodel.md#object.__index__) raises [`TypeError`](exceptions.md#exceptions.TypeError), then the [`__int__()`](../reference/datamodel.md#object.__int__) method is tried. However, the use of [`__int__()`](../reference/datamodel.md#object.__int__) is deprecated, and will raise [`DeprecationWarning`](exceptions.md#exceptions.DeprecationWarning).

    > **Changed in version 2.7:** Use of the [`__index__()`](../reference/datamodel.md#object.__index__) method for non-integers is new in 2.7.

    > **Changed in version 2.7:** Prior to version 2.7, not all integer conversion codes would use the [`__int__()`](../reference/datamodel.md#object.__int__) method to convert, and [`DeprecationWarning`](exceptions.md#exceptions.DeprecationWarning) was raised only for float arguments.
