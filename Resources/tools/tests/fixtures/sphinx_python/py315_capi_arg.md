# Parsing arguments and building values

## Parsing arguments

### Strings and buffers

> [!NOTE]
> On Python 3.12 and older, the macro `PY_SSIZE_T_CLEAN` must be defined before including `Python.h` to use all `#` variants of formats (`s#`, `y#`, etc.) explained below. This is not necessary on Python 3.13 and later.

These formats allow accessing an object as a contiguous chunk of memory. You don’t have to provide raw storage for the returned unicode or bytes area.

Unless otherwise stated, buffers are not NUL-terminated.

There are three ways strings and buffers can be converted to C:

- Formats such as `y*` and `s*` fill a [`Py_buffer`](buffer.md#c.Py_buffer) structure. This locks the underlying buffer so that the caller can subsequently use the buffer even inside a [`Py_BEGIN_ALLOW_THREADS`](threads.md#c.Py_BEGIN_ALLOW_THREADS) block without the risk of mutable data being resized or destroyed. As a result, **you have to call** [`PyBuffer_Release()`](buffer.md#c.PyBuffer_Release) after you have finished processing the data (or in any early abort case).

- The `es`, `es#`, `et` and `et#` formats allocate the result buffer. **You have to call** [`PyMem_Free()`](memory.md#c.PyMem_Free) after you have finished processing the data (or in any early abort case).

- **`s` ([`str`](../builtins/stdtypes.md#str)) [`const char *`]**

  Convert a Unicode object to a C pointer to a character string. A pointer to an existing string is stored in the character pointer variable whose address you pass. The C string is NUL-terminated. The Python string must not contain embedded null code points; if it does, a [`ValueError`](../builtins/exceptions.md#ValueError) exception is raised. Unicode objects are converted to C strings using `'utf-8'` encoding. If this conversion fails, a [`UnicodeError`](../builtins/exceptions.md#UnicodeError) is raised.

  > [!NOTE]
  > This format does not accept [bytes-like objects](../glossary.md#term-bytes-like-object). If you want to accept filesystem paths and convert them to C character strings, it is preferable to use the `O&` format with [`PyUnicode_FSConverter()`](unicode.md#c.PyUnicode_FSConverter) as *converter*.

  > **Changed in version 3.5:** Previously, [`TypeError`](../builtins/exceptions.md#TypeError) was raised when embedded null code points were encountered in the Python string.

- **`s*` ([`str`](../builtins/stdtypes.md#str) or [bytes-like object](../glossary.md#term-bytes-like-object)) [Py_buffer]**

  This format accepts Unicode objects as well as bytes-like objects. It fills a [`Py_buffer`](buffer.md#c.Py_buffer) structure provided by the caller. In this case the resulting C string may contain embedded NUL bytes. Unicode objects are converted to C strings using `'utf-8'` encoding.

- **`s#` ([`str`](../builtins/stdtypes.md#str), read-only [bytes-like object](../glossary.md#term-bytes-like-object)) [`const char *`, [`Py_ssize_t`](intro.md#c.Py_ssize_t)]**

  Like `s*`, except that it provides a [borrowed buffer](#c-arg-borrowed-buffer). The result is stored into two C variables, the first one a pointer to a C string, the second one its length. The string may contain embedded null bytes. Unicode objects are converted to C strings using `'utf-8'` encoding.

- **`z` ([`str`](../builtins/stdtypes.md#str) or `None`) [`const char *`]**

  Like `s`, but the Python object may also be `None`, in which case the C pointer is set to `NULL`.

### Numbers

These formats allow representing Python numbers or single characters as C numbers. Formats that require [`int`](../builtins/functions.md#int), [`float`](../builtins/functions.md#float) or [`complex`](../builtins/functions.md#complex) can also use the corresponding special methods [`__index__()`](../reference/datamodel.md#object.__index__), [`__float__()`](../reference/datamodel.md#object.__float__) or [`__complex__()`](../reference/datamodel.md#object.__complex__) to convert the Python object to the required type.

For signed integer formats, [`OverflowError`](../builtins/exceptions.md#OverflowError) is raised if the value is out of range for the C type. For unsigned integer formats, the most significant bits are silently truncated when the receiving field is too small to receive the value, and [`DeprecationWarning`](../builtins/exceptions.md#DeprecationWarning) is emitted when the value is larger than the maximal value for the C type or less than the minimal value for the corresponding signed integer type of the same size.

- **`b` ([`int`](../builtins/functions.md#int)) [unsigned char]**

  Convert a nonnegative Python integer to an unsigned tiny integer, stored in a C `unsigned char`.

- **`B` ([`int`](../builtins/functions.md#int)) [unsigned char]**

  Convert a Python integer to a tiny integer without overflow checking, stored in a C `unsigned char`. Convert a Python integer to a C `unsigned char`.

- **`h` ([`int`](../builtins/functions.md#int)) [short int]**

  Convert a Python integer to a C `short int`.

> **Deprecated since version 3.15:** For unsigned integer formats `B`, `H`, `I`, `k` and `K`, [`DeprecationWarning`](../builtins/exceptions.md#DeprecationWarning) is emitted when the value is larger than the maximal value for the C type or less than the minimal value for the corresponding signed integer type of the same size.

### API Functions

#### `int PyArg_ParseTuple(PyObject *args, const char *format, ...)`

*Part of the [Stable ABI](stable.md#stable).*

Parse the parameters of a function that takes only positional parameters into local variables. Returns true on success; on failure, it returns false and raises the appropriate exception.

#### `int PyArg_ParseTupleAndKeywords(PyObject *args, PyObject *kw, const char *format, char *const *keywords, ...)`

*Part of the [Stable ABI](stable.md#stable).*

Parse the parameters of a function that takes both positional and keyword parameters into local variables. The *keywords* argument is a `NULL`-terminated array of keyword parameter names specified as null-terminated ASCII or UTF-8 encoded C strings. Empty names denote [positional-only parameters](../glossary.md#positional-only-parameter). Returns true on success; on failure, it returns false and raises the appropriate exception.

> [!NOTE]
> The *keywords* parameter declaration is `char *const*` in C and `const char *const*` in C++. This can be overridden with the [`PY_CXX_CONST`](#c.PY_CXX_CONST) macro.

> **Changed in version 3.6:** Added support for [positional-only parameters](../glossary.md#positional-only-parameter).

> **Changed in version 3.13:** The *keywords* parameter has now type `char *const*` in C and `const char *const*` in C++, instead of `char**`. Added support for non-ASCII keyword parameter names.

#### `PY_CXX_CONST`

The value to be inserted, if any, before `char *const*` in the *keywords* parameter declaration of [`PyArg_ParseTupleAndKeywords()`](#c.PyArg_ParseTupleAndKeywords) and [`PyArg_VaParseTupleAndKeywords()`](#c.PyArg_VaParseTupleAndKeywords). Default empty for C and `const` for C++ (`const char *const*`). To override, define it to the desired value before including `Python.h`.

> **Added in version 3.13.**
