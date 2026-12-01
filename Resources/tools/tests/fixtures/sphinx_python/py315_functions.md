# Built-in functions

The Python interpreter has a number of functions and types built into it that are always available. They are listed here in alphabetical order.

| Built-in Functions |  |  |  |
|----|----|----|----|
| **A** | **E** | **L** | **R** |
| [`abs()`](#abs) | [`enumerate()`](#enumerate) | [`len()`](#len) | [`range()`](#func-range) |
| [`aiter()`](#aiter) | [`eval()`](#eval) | [`list()`](#func-list) | [`repr()`](#repr) |
| [`all()`](#all) | [`exec()`](#exec) | [`locals()`](#locals) | [`reversed()`](#reversed) |
| [`anext()`](#anext) |  |  | [`round()`](#round) |
| [`any()`](#any) | **F** | **M** |  |
| [`ascii()`](#ascii) | [`filter()`](#filter) | [`map()`](#map) | **S** |
|  | [`float()`](#float) | [`max()`](#max) | [`set()`](#func-set) |
| **B** | [`format()`](#format) | [`memoryview()`](#func-memoryview) | [`setattr()`](#setattr) |
| [`bin()`](#bin) | [`frozendict()`](#func-frozendict) | [`min()`](#min) | [`sentinel()`](#sentinel) |
| [`bool()`](#bool) | [`frozenset()`](#func-frozenset) |  | [`slice()`](#slice) |
| [`breakpoint()`](#breakpoint) |  | **N** | [`sorted()`](#sorted) |
| [`bytearray()`](#func-bytearray) | **G** | [`next()`](#next) | [`staticmethod()`](#staticmethod) |
| [`bytes()`](#func-bytes) | [`getattr()`](#getattr) |  | [`str()`](#func-str) |
|  | [`globals()`](#globals) | **O** | [`sum()`](#sum) |
| **C** |  | [`object()`](#object) | [`super()`](#super) |
| [`callable()`](#callable) | **H** | [`oct()`](#oct) |  |
| [`chr()`](#chr) | [`hasattr()`](#hasattr) | [`open()`](#open) | **T** |
| [`classmethod()`](#classmethod) | [`hash()`](#hash) | [`ord()`](#ord) | [`tuple()`](#func-tuple) |
| [`compile()`](#compile) | [`help()`](#help) |  | [`type()`](#type) |
| [`complex()`](#complex) | [`hex()`](#hex) | **P** |  |
|  |  | [`pow()`](#pow) | **V** |
| **D** | **I** | [`print()`](#print) | [`vars()`](#vars) |
| [`delattr()`](#delattr) | [`id()`](#id) | [`property()`](#property) |  |
| [`dict()`](#func-dict) | [`input()`](#input) |  | **Z** |
| [`dir()`](#dir) | [`int()`](#int) |  | [`zip()`](#zip) |
| [`divmod()`](#divmod) | [`isinstance()`](#isinstance) |  |  |
|  | [`issubclass()`](#issubclass) |  | **_** |
|  | [`iter()`](#iter) |  | [`__import__()`](#import__) |

## `abs(number, /)`

Return the absolute value of a number. The argument may be an integer, a floating-point number, or an object implementing [`__abs__()`](../reference/datamodel.md#object.__abs__). If the argument is a complex number, its magnitude is returned.

## `awaitable anext(async_iterator, /)`

## `awaitable anext(async_iterator, default, /)`

When awaited, return the next item from the given [asynchronous iterator](../glossary.md#term-asynchronous-iterator), or *default* if given and the iterator is [exhausted](../glossary.md#term-exhausted).

This is the async variant of the [`next()`](#next) builtin, and behaves similarly.

This calls the [`__anext__()`](../reference/datamodel.md#object.__anext__) method of *async_iterator*, returning an [awaitable](../glossary.md#term-awaitable). Awaiting this returns the next value of the iterator. If *default* is given, it is returned if the iterator is exhausted, otherwise [`StopAsyncIteration`](exceptions.md#StopAsyncIteration) is raised.

> **Added in version 3.10.**

## `class bool(object=False, /)`

Return a Boolean value, i.e. one of `True` or `False`. The argument is converted using the standard [truth testing procedure](stdtypes.md#truth). If the argument is false or omitted, this returns `False`; otherwise, it returns `True`. The `bool` class is a subclass of [`int`](#int) (see [Numeric Types — int, float, complex](stdtypes.md#typesnumeric)). It cannot be subclassed further. Its only instances are `False` and `True` (see [Boolean Type - bool](stdtypes.md#typebool)).

> **Changed in version 3.7:** The parameter is now positional-only.

## `breakpoint(*args, **kws)`

This function drops you into the debugger at the call site. Specifically, it calls [`sys.breakpointhook()`](../library/sys.md#sys.breakpointhook), passing `args` and `kws` straight through. By default, `sys.breakpointhook()` calls [`pdb.set_trace()`](../library/pdb.md#pdb.set_trace) expecting no arguments. In this case, it is purely a convenience function so you don’t have to explicitly import [`pdb`](../library/pdb.md#module-pdb) or type as much code to enter the debugger. However, `sys.breakpointhook()` can be set to some other function and `breakpoint()` will automatically call that, allowing you to drop into the debugger of choice. If `sys.breakpointhook()` is not accessible, this function will raise [`RuntimeError`](exceptions.md#RuntimeError).

By default, the behavior of `breakpoint()` can be changed with the [`PYTHONBREAKPOINT`](../using/cmdline.md#envvar-PYTHONBREAKPOINT) environment variable. See [`sys.breakpointhook()`](../library/sys.md#sys.breakpointhook) for usage details.

Note that this is not guaranteed if [`sys.breakpointhook()`](../library/sys.md#sys.breakpointhook) has been replaced.

Raises an [auditing event](../library/sys.md#auditing) `builtins.breakpoint` with argument `breakpointhook`.

> **Added in version 3.7.**

## `@classmethod`

Transform a method into a class method.

A class method receives the class as an implicit first argument, just like an instance method receives the instance. To declare a class method, use this idiom:

``` python
class C:
    @classmethod
    def f(cls, arg1, arg2): ...
```

The `@classmethod` form is a function [decorator](../glossary.md#term-decorator) – see [Function definitions](../reference/compound_stmts.md#function) for details.

A class method can be called either on the class (such as `C.f()`) or on an instance (such as `C().f()`). The instance is ignored except for its class. If a class method is called for a derived class, the derived class object is passed as the implied first argument.

Class methods are different than C++ or Java static methods. If you want those, see [`staticmethod()`](#staticmethod) in this section. For more information on class methods, see [The standard type hierarchy](../reference/datamodel.md#types).

> **Changed in version 3.9:** Class methods can now wrap other [descriptors](../glossary.md#term-descriptor) such as [`property()`](#property).

> **Changed in version 3.10:** Class methods now inherit the method attributes ([`__module__`](../reference/datamodel.md#function.__module__), [`__name__`](../reference/datamodel.md#function.__name__), [`__qualname__`](../reference/datamodel.md#function.__qualname__), [`__doc__`](../reference/datamodel.md#function.__doc__) and [`__annotations__`](../reference/datamodel.md#function.__annotations__)) and have a new `__wrapped__` attribute.

> **Deprecated since version 3.11, removed in version 3.13:** Class methods can no longer wrap other [descriptors](../glossary.md#term-descriptor) such as [`property()`](#property).

## `enumerate(iterable, start=0)`

Return an enumerate object. *iterable* must be a sequence, an [iterator](../glossary.md#term-iterator), or some other object which supports iteration. The [`__next__()`](stdtypes.md#iterator.__next__) method of the iterator returned by `enumerate()` returns a tuple containing a count (from *start* which defaults to 0) and the values obtained from iterating over *iterable*.

``` python
>>> seasons = ['Spring', 'Summer', 'Fall', 'Winter']
>>> list(enumerate(seasons))
[(0, 'Spring'), (1, 'Summer'), (2, 'Fall'), (3, 'Winter')]
>>> list(enumerate(seasons, start=1))
[(1, 'Spring'), (2, 'Summer'), (3, 'Fall'), (4, 'Winter')]
```

Equivalent to:

``` python
def enumerate(iterable, start=0):
    n = start
    for elem in iterable:
        yield n, elem
        n += 1
```

## `print(*objects, sep=' ', end='\n', file=None, flush=False)`

Print *objects* to the text stream *file*, separated by *sep* and followed by *end*. *sep*, *end*, *file*, and *flush*, if present, must be given as keyword arguments.

All non-keyword arguments are converted to strings like [`str()`](stdtypes.md#str) does and written to the stream, separated by *sep* and followed by *end*. Both *sep* and *end* must be strings; they can also be `None`, which means to use the default values. If no *objects* are given, `print()` will just write *end*.

The *file* argument must be an object with a `write(string)` method; if it is not present or `None`, [`sys.stdout`](../library/sys.md#sys.stdout) will be used. Since printed arguments are converted to text strings, `print()` cannot be used with binary mode file objects. For these, use `file.write(...)` instead.

Output buffering is usually determined by *file*. However, if *flush* is true, the stream is forcibly flushed.

> **Changed in version 3.3:** Added the *flush* keyword argument.

## `class range(stop, /)`

## `class range(start, stop, step=1, /)`

Rather than being a function, [`range`](stdtypes.md#range) is actually an immutable sequence type, as documented in [Ranges](stdtypes.md#typesseq-range) and [Sequence Types — list, tuple, range](stdtypes.md#typesseq).

## `class type(object, /)`

## `class type(name, bases, dict, /, **kwargs)`

With one argument, return the type of an *object*. The return value is a type object and generally the same object as returned by [`object.__class__`](../reference/datamodel.md#object.__class__).

The [`isinstance()`](#isinstance) built-in function is recommended for testing the type of an object, because it takes subclasses into account.

With three arguments, return a new type object. This is essentially a dynamic form of the [`class`](../reference/compound_stmts.md#class) statement. The *name* string is the class name and becomes the [`__name__`](../reference/datamodel.md#type.__name__) attribute. The *bases* tuple contains the base classes and becomes the [`__bases__`](../reference/datamodel.md#type.__bases__) attribute; if empty, [`object`](#object), the ultimate base of all classes, is added. The *dict* dictionary contains attribute and method definitions for the class body; it may be copied or wrapped before becoming the [`__dict__`](../reference/datamodel.md#type.__dict__) attribute. The following two statements create identical `type` objects:

``` python
>>> class X:
...     a = 1
...
>>> X = type('X', (), dict(a=1))
```

See also:

- [Documentation on attributes and methods on classes](../reference/datamodel.md#class-attrs-and-methods).
- [Type Objects](stdtypes.md#bltin-type-objects)

Keyword arguments provided to the three argument form are passed to the appropriate metaclass machinery (usually [`__init_subclass__()`](../reference/datamodel.md#object.__init_subclass__)) in the same way that keywords in a class definition (besides *metaclass*) would.

Unlike a [`class`](../reference/compound_stmts.md#class) statement, the three argument form does not call the metaclass `__prepare__` method (see [Preparing the class namespace](../reference/datamodel.md#prepare)). Use [`types.new_class()`](../library/types.md#types.new_class) to dynamically create a class using the appropriate metaclass.

See also [Customizing class creation](../reference/datamodel.md#class-customization).

> **Changed in version 3.6:** Subclasses of `type` which don’t override `type.__new__` may no longer use the one-argument form to get the type of an object.

> **Changed in version 3.15:** *dict* can now be a [`frozendict`](stdtypes.md#frozendict).

## `__import__(name, globals=None, locals=None, fromlist=(), level=0)`

> [!NOTE]
> This is an advanced function that is not needed in everyday Python programming, unlike [`importlib.import_module()`](../library/importlib.md#importlib.import_module).

This function is invoked by the [`import`](../reference/simple_stmts.md#import) statement. It can be replaced (by importing the [`builtins`](../library/builtins.md#module-builtins) module and assigning to `builtins.__import__`) in order to change semantics of the `import` statement, but doing so is **strongly** discouraged as it is usually simpler to use import hooks (see [**PEP 302**](https://peps.python.org/pep-0302/)) to attain the same goals and does not cause issues with code which assumes the default import implementation is in use. Direct use of `__import__()` is also discouraged in favor of [`importlib.import_module()`](../library/importlib.md#importlib.import_module).

The function imports the module *name*, potentially using the given *globals* and *locals* to determine how to interpret the name in a package context. The *fromlist* gives the names of objects or submodules that should be imported from the module given by *name*. The standard implementation does not use its *locals* argument at all and uses its *globals* only to determine the package context of the [`import`](../reference/simple_stmts.md#import) statement.

*level* specifies whether to use absolute or relative imports. `0` (the default) means only perform absolute imports. For relative imports, `1` refers to the current package, `2` to its parent package, and so on (see [**PEP 328**](https://peps.python.org/pep-0328/) for details).

When the *name* variable is of the form `package.module`, normally, the top-level package (the name up till the first dot) is returned, *not* the module named by *name*. However, when a non-empty *fromlist* argument is given, the module named by *name* is returned.

For example, the statement `import spam` results in bytecode resembling the following code:

``` python
spam = __import__('spam', globals(), locals(), [], 0)
```

The statement `import spam.ham` results in this call:

``` python
spam = __import__('spam.ham', globals(), locals(), [], 0)
```

Note how `__import__()` returns the toplevel module here because this is the object that is bound to a name by the [`import`](../reference/simple_stmts.md#import) statement.

On the other hand, the statement `from spam.ham import eggs, sausage as saus` results in

``` python
_temp = __import__('spam.ham', globals(), locals(), ['eggs', 'sausage'], 0)
eggs = _temp.eggs
saus = _temp.sausage
```

Here, the `spam.ham` module is returned from `__import__()`. From this object, the names to import are retrieved and assigned to their respective names.

If you simply want to import a module (potentially within a package) by name, use [`importlib.import_module()`](../library/importlib.md#importlib.import_module).

> **Changed in version 3.3:** Negative values for *level* are no longer supported (which also changes the default value to 0).

> **Changed in version 3.9:** When the command line options [`-E`](../using/cmdline.md#cmdoption-E) or [`-I`](../using/cmdline.md#cmdoption-I) are being used, the environment variable [`PYTHONCASEOK`](../using/cmdline.md#envvar-PYTHONCASEOK) is now ignored.
