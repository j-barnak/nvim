# Type Object Structures

## Quick Reference

### “tp slots”

| PyTypeObject Slot [[1]](#slots) | [Type](#slot-typedefs-table) | special methods/attrs | Info [[2]](#cols) O | Info [[2]](#cols) T | Info [[2]](#cols) D | Info [[2]](#cols) I |
|----|----|----|----|----|----|----|
| `<R>` [`tp_name`](#c.PyTypeObject.tp_name) | const char * | `__name__` | X | X |  |  |
| [`tp_basicsize`](#c.PyTypeObject.tp_basicsize) | [`Py_ssize_t`](intro.md#c.Py_ssize_t) |  | X | X |  | X |
| [`tp_itemsize`](#c.PyTypeObject.tp_itemsize) | [`Py_ssize_t`](intro.md#c.Py_ssize_t) |  |  | X |  | X |
| [`tp_dealloc`](#c.PyTypeObject.tp_dealloc) | [`destructor`](#c.destructor) |  | X | X |  | X |
| [`tp_vectorcall_offset`](#c.PyTypeObject.tp_vectorcall_offset) | [`Py_ssize_t`](intro.md#c.Py_ssize_t) |  |  | X |  | X |
| ([`tp_getattr`](#c.PyTypeObject.tp_getattr)) | [`getattrfunc`](#c.getattrfunc) | `__getattribute__`, `__getattr__` |  |  |  | G |
| ([`tp_setattr`](#c.PyTypeObject.tp_setattr)) | [`setattrfunc`](#c.setattrfunc) | `__setattr__`, `__delattr__` |  |  |  | G |
| [`tp_as_async`](#c.PyTypeObject.tp_as_async) | [`PyAsyncMethods`](#c.PyAsyncMethods) * | [sub-slots](#sub-slots) |  |  |  | % |
| [`tp_repr`](#c.PyTypeObject.tp_repr) | [`reprfunc`](#c.reprfunc) | `__repr__` | X | X |  | X |

[[1](#id1)] **()**: A slot name in parentheses indicates it is (effectively) deprecated.

**<>**: Names in angle brackets should be initially set to `NULL` and treated as read-only.

**[]**: Names in square brackets are for internal use only.

**`<R>`** (as a prefix) means the field is required (must be non-`NULL`).

[[2](#id2)] Columns:

**“O”**: set on [`PyBaseObject_Type`](structures.md#c.PyBaseObject_Type)

**“T”**: set on [`PyType_Type`](type.md#c.PyType_Type)

**“D”**: default (if slot is set to `NULL`)

```
X - PyType_Ready sets this value if it is NULL
~ - PyType_Ready always sets this value (it should be NULL)
? - PyType_Ready may set this value depending on other slots

Also see the inheritance column ("I").
```

**“I”**: inheritance

```
X - type slot is inherited via *PyType_Ready* if defined with a *NULL* value
% - the slots of the sub-struct are inherited individually
G - inherited, but only in combination with other slots; see the slot's description
? - it's complicated; see the slot's description
```

Note that some slots are effectively inherited through the normal attribute lookup chain.

### sub-slots

| Slot | [Type](#slot-typedefs-table) | special methods |
|----|----|----|
| [`am_await`](#c.PyAsyncMethods.am_await) | [`unaryfunc`](#c.unaryfunc) | `__await__` |
| [`am_aiter`](#c.PyAsyncMethods.am_aiter) | [`unaryfunc`](#c.unaryfunc) | `__aiter__` |
| [`am_anext`](#c.PyAsyncMethods.am_anext) | [`unaryfunc`](#c.unaryfunc) | `__anext__` |
| [`am_send`](#c.PyAsyncMethods.am_send) | [`sendfunc`](#c.sendfunc) |  |
|  |  |  |
| [`nb_add`](#c.PyNumberMethods.nb_add) | [`binaryfunc`](#c.binaryfunc) | `__add__` `__radd__` |
| [`nb_inplace_add`](#c.PyNumberMethods.nb_inplace_add) | [`binaryfunc`](#c.binaryfunc) | `__iadd__` |
| [`nb_subtract`](#c.PyNumberMethods.nb_subtract) | [`binaryfunc`](#c.binaryfunc) | `__sub__` `__rsub__` |

## PyTypeObject Slots

### `getattrfunc PyTypeObject.tp_getattr`

*The corresponding [slot ID](type.md#c.PyType_Slot) `Py_tp_getattr` is part of the [Stable ABI](stable.md#stable).*

An optional pointer to the get-attribute-string function.

This field is deprecated. When it is defined, it should point to a function that acts the same as the [`tp_getattro`](#c.PyTypeObject.tp_getattro) function, but taking a C string instead of a Python string object to give the attribute name.

**Inheritance:**

Group: [`tp_getattr`](#c.PyTypeObject.tp_getattr), [`tp_getattro`](#c.PyTypeObject.tp_getattro)

This field is inherited by subtypes together with [`tp_getattro`](#c.PyTypeObject.tp_getattro): a subtype inherits both [`tp_getattr`](#c.PyTypeObject.tp_getattr) and `tp_getattro` from its base type when the subtype’s `tp_getattr` and `tp_getattro` are both `NULL`.

### `PyAsyncMethods *PyTypeObject.tp_as_async`

Pointer to an additional structure that contains fields relevant only to objects which implement [awaitable](../glossary.md#term-awaitable) and [asynchronous iterator](../glossary.md#term-asynchronous-iterator) protocols at the C-level. See [Async Object Structures](#async-structs) for details.

> **Added in version 3.5:** Formerly known as `tp_compare` and `tp_reserved`.

**Inheritance:**

The [`tp_as_async`](#c.PyTypeObject.tp_as_async) field is not inherited, but the contained fields are inherited individually.
