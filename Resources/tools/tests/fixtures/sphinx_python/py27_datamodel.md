# 3. Data model

## 3.4. Special method names

### 3.4.1. Basic customization

#### `object.__init__(self[, ...])`

Called after the instance has been created (by [`__new__()`](#object.__new__)), but before it is returned to the caller. The arguments are those passed to the class constructor expression. If a base class has an [`__init__()`](#object.__init__) method, the derived class’s [`__init__()`](#object.__init__) method, if any, must explicitly call it to ensure proper initialization of the base class part of the instance; for example: `BaseClass.__init__(self, [args...])`.

Because [`__new__()`](#object.__new__) and [`__init__()`](#object.__init__) work together in constructing objects ([`__new__()`](#object.__new__) to create it, and [`__init__()`](#object.__init__) to customise it), no non-`None` value may be returned by [`__init__()`](#object.__init__); doing so will cause a [`TypeError`](../library/exceptions.md#exceptions.TypeError) to be raised at runtime.

#### `object.__lt__(self, other)`

#### `object.__le__(self, other)`

#### `object.__eq__(self, other)`

#### `object.__ne__(self, other)`

#### `object.__gt__(self, other)`

#### `object.__ge__(self, other)`

> **New in version 2.1.**

These are the so-called “rich comparison” methods, and are called for comparison operators in preference to [`__cmp__()`](#object.__cmp__) below. The correspondence between operator symbols and method names is as follows: `x<y` calls `x.__lt__(y)`, `x<=y` calls `x.__le__(y)`, `x==y` calls `x.__eq__(y)`, `x!=y` and `x<>y` call `x.__ne__(y)`, `x>y` calls `x.__gt__(y)`, and `x>=y` calls `x.__ge__(y)`.

#### `object.__rcmp__(self, other)`

> **Changed in version 2.1:** No longer supported.
