# API Reference

## Programs

### `class drgn.Program`

#### `add_type_finder(fn: Callable[[TypeKind, str, Optional[str]], Optional[Type]]) → None`

Deprecated method to register and enable a callback for finding types in the program.

> **Deprecated since version 0.0.27:** Use [`register_type_finder()`](#drgn.Program.register_type_finder) instead.

The differences from [`register_type_finder()`](#drgn.Program.register_type_finder) are:

1.  *fn* is not passed *prog*.
2.  *fn* is passed a [`TypeKind`](#drgn.TypeKind) instead of a [`TypeKindSet`](#drgn.TypeKindSet). If multiple kinds are being searched for, *fn* will be called multiple times.
3.  A name for the finder is generated from *fn*.
4.  The finder is always enabled before any existing finders.

## Objects

### `class drgn.Object`

An `Object` represents a symbol or value in a program. An object may exist in the memory of the program (a *reference*), it may be a constant or temporary computed value (a *value*), or it may be absent entirely (an *absent* object).

All instances of this class have two attributes: [`prog_`](#drgn.Object.prog_), the program that the object is from; and [`type_`](#drgn.Object.type_), the type of the object. Reference objects also have an [`address_`](#drgn.Object.address_) and a [`bit_offset_`](#drgn.Object.bit_offset_). Objects may also have a [`bit_field_size_`](#drgn.Object.bit_field_size_).

#### `Object(prog: Program, type: Union[str, Type], value: Union[IntegerLike, float, bool, Mapping[str, Any], Sequence[Any]], *, bit_field_size: Optional[IntegerLike] = None)`

Create a value object given its type and value.

**Parameters:**

- **prog** – Program to create the object in.
- **type** – Type of the object.
- **value** – Value of the object. See [`value_()`](#drgn.Object.value_).
- **bit_field_size** – Size in bits of the object if it is a bit field. The default is `None`, which means the object is not a bit field.

#### `Object(prog: Program, *, value: Union[int, float, bool])`

Create a value object from a “literal”.

This is used to emulate a literal number in the source code of the program. The type is deduced from *value* according to the language’s rules for literals.

**Parameters:** **value** – Value of the literal.

#### `Object(prog: Program, type: Union[str, Type], *, address: IntegerLike, bit_offset: IntegerLike = 0, bit_field_size: Optional[IntegerLike] = None)`

Create a reference object.

**Parameters:**

- **address** – Address of the object in the program.
- **bit_offset** – Offset in bits from *address* to the beginning of the object.

#### `Object(prog: Program, type: Union[str, Type], *, absence_reason: AbsenceReason = AbsenceReason.OTHER, bit_field_size: Optional[IntegerLike] = None)`

Create an absent object.

#### `prog_: Final[Program]`

Program that this object is from.

#### `__getitem__(i: IntegerLike) → Object`

Implement `self[i]`. Get the array element at the given index.

This is only valid for pointers and arrays.

``` python
>>> print(prog["init_task"].comm[1])
(char)119
```

`[0]` is also the equivalent of the pointer dereference (`*`) operator in C:

``` python
>>> ptr_to_ptr
*(void **)0xffff9b86801e2968 = 0xffff9b86801e2460
>>> print(ptr_to_ptr[0])
(void *)0xffff9b86801e2460
```

> [!NOTE]
> Negative indices are relative to the start of the pointer/array (like in C), not relative to the end (like for Python lists).
>
> ``` python
> >>> ptr[-2].address_of_() == ptr - 2
> True
> ```

**Parameters:** **i** – Index.

**Raises:** [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – if this object is not a pointer or array

#### `__getitem__(s: slice) → Object`

Implement `self[start:stop]`. Get an array [slice](https://docs.python.org/3/glossary.html#term-slice).

This is only valid for pointers and arrays. It creates a new array for the range of elements from the (inclusive) start index to the (exclusive) stop index. The length of the resulting array is therefore the stop index minus the start index, or zero if the stop index is less than the start index.

If the start index is omitted, it defaults to 0. If the stop index is omitted, it defaults to the length of the array (in which case the object must be a complete array).

For example, this can be used to get a subset of an array:

``` python
>>> prog["init_task"].comm[1:3]
(char [2])"wa"
```

Or to get a complete array from a pointer/incomplete array with a separate length:

``` python
>>> poll_list
*(struct poll_list *)0xffffa3d3c126fa70 = {
        .next = (struct poll_list *)0x0,
        .len = (unsigned int)2,
        .entries = (struct pollfd []){},
}
>>> poll_list.entries[:poll_list.len]
(struct pollfd [2]){
        {
                .fd = (int)6,
                .events = (short)1,
                .revents = (short)0,
        },
        {
                .fd = (int)14,
                .events = (short)1,
                .revents = (short)0,
        },
}
```

> [!NOTE]
> Negative indices are relative to the start of the pointer/array (like in C), not relative to the end (like for Python lists).
>
> ``` python
> >>> prog['init_task'].comm[-2:]
> (char [18])""
> >>> prog['init_task'].comm[:-2]
> (char [0]){}
> ```

**Parameters:** **s** – Slice.

**Raises:**

- [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – if this object is not a pointer or array
- [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – if the stop index is omitted and this object is not an array with complete type

## Types

### `class drgn.TypeTemplateParameter`

#### `is_default: Final[bool]`

Whether [`argument`](#drgn.TypeTemplateParameter.argument) is the default for the template parameter.

> [!NOTE]
> There are two ways to interpret this:
>
> > 1.  The argument was omitted entirely and thus defaulted to the default argument.
> > 2.  The (specified or defaulted) argument is the same as the default argument.
>
> Compilers are inconsistent about which interpretation they use.
>
> GCC added this information in version 4.9. Clang added it in version 11 (and only when emitting DWARF version 5). If the program was compiled by an older version, this is always false.
