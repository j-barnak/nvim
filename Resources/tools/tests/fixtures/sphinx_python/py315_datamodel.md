# 3. Data model

## 3.2. The standard type hierarchy

### 3.2.8. Callable types

#### 3.2.8.1. User-defined functions

##### 3.2.8.1.1. Special read-only attributes

| Attribute | Meaning |
|----|----|
| `function.__builtins__` | A reference to the [`dictionary`](../builtins/stdtypes.md#dict) that holds the function’s builtins namespace.<br>**Added in version 3.10.** |
| `function.__globals__` | A reference to the [`dictionary`](../builtins/stdtypes.md#dict) that holds the function’s [global variables](executionmodel.md#naming) – the global namespace of the module in which the function was defined. |
| `function.__closure__` | `None` or a [`tuple`](../builtins/stdtypes.md#tuple) of cells that contain bindings for the names specified in the [`co_freevars`](#codeobject.co_freevars) attribute of the function’s [`code object`](#function.__code__).<br>A cell object has the attribute `cell_contents`. This can be used to get the value of the cell, as well as set the value. |

## 3.3. Special method names

### 3.3.1. Basic customization

#### `object.__init__(self[, ...])`

Called after the instance has been created (by [`__new__()`](#object.__new__)), but before it is returned to the caller. The arguments are those passed to the class constructor expression. If a base class has an `__init__()` method, the derived class’s `__init__()` method, if any, must explicitly call it to ensure proper initialization of the base class part of the instance; for example: `super().__init__([args...])`.

Because [`__new__()`](#object.__new__) and `__init__()` work together in constructing objects (`__new__()` to create it, and `__init__()` to customize it), no non-`None` value may be returned by `__init__()`; doing so will cause a [`TypeError`](../builtins/exceptions.md#TypeError) to be raised at runtime.

#### `object.__lt__(self, other)`

#### `object.__le__(self, other)`

#### `object.__eq__(self, other)`

#### `object.__ne__(self, other)`

#### `object.__gt__(self, other)`

#### `object.__ge__(self, other)`

These are the so-called “rich comparison” methods. The correspondence between operator symbols and method names is as follows: `x<y` calls `x.__lt__(y)`, `x<=y` calls `x.__le__(y)`, `x==y` calls `x.__eq__(y)`, `x!=y` calls `x.__ne__(y)`, `x>y` calls `x.__gt__(y)`, and `x>=y` calls `x.__ge__(y)`.

A rich comparison method may return the singleton [`NotImplemented`](../builtins/constants.md#NotImplemented) if it does not implement the operation for a given pair of arguments. By convention, `False` and `True` are returned for a successful comparison. However, these methods can return any value, so if the comparison operator is used in a Boolean context (e.g., in the condition of an `if` statement), Python will call [`bool()`](../builtins/functions.md#bool) on the value to determine if the result is true or false.

#### `object.__bool__(self)`

Called to implement truth value testing and the built-in operation `bool()`; should return `False` or `True`. When this method is not defined, [`__len__()`](#object.__len__) is called, if it is defined, and the object is considered true if its result is nonzero. If a class defines neither `__len__()` nor `__bool__()` (which is true of the [`object`](../builtins/functions.md#object) class itself), all its instances are considered true.
