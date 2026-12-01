# 2. Built-in Functions

The Python interpreter has a number of functions built into it that are always available. They are listed here in alphabetical order.

|  |  | Built-in Functions |  |  |
|----|----|----|----|----|
| [`abs()`](#abs) | [`divmod()`](#divmod) | [`input()`](#input) | [`open()`](#open) | [`staticmethod()`](#staticmethod) |
| [`all()`](#all) | [`enumerate()`](#enumerate) | [`int()`](#int) | [`ord()`](#ord) | [`str()`](#str) |
| [`any()`](#any) | [`eval()`](#eval) | [`isinstance()`](#isinstance) | [`pow()`](#pow) | [`sum()`](#sum) |
| [`basestring()`](#basestring) | [`execfile()`](#execfile) | [`issubclass()`](#issubclass) | [`print()`](#print) | [`super()`](#super) |
| [`bin()`](#bin) | [`file()`](#file) | [`iter()`](#iter) | [`property()`](#property) | [`tuple()`](#tuple) |
| [`bool()`](#bool) | [`filter()`](#filter) | [`len()`](#len) | [`range()`](#range) | [`type()`](#type) |
| [`bytearray()`](#bytearray) | [`float()`](#float) | [`list()`](#func-list) | [`raw_input()`](#raw_input) | [`unichr()`](#unichr) |
| [`callable()`](#callable) | [`format()`](#format) | [`locals()`](#locals) | [`reduce()`](#reduce) | [`unicode()`](#unicode) |
| [`chr()`](#chr) | [`frozenset()`](#func-frozenset) | [`long()`](#long) | [`reload()`](#reload) | [`vars()`](#vars) |
| [`classmethod()`](#classmethod) | [`getattr()`](#getattr) | [`map()`](#map) | [`repr()`](#func-repr) | [`xrange()`](#xrange) |
| [`cmp()`](#cmp) | [`globals()`](#globals) | [`max()`](#max) | [`reversed()`](#reversed) | [`zip()`](#zip) |
| [`compile()`](#compile) | [`hasattr()`](#hasattr) | [`memoryview()`](#func-memoryview) | [`round()`](#round) | [`__import__()`](#__import__) |
| [`complex()`](#complex) | [`hash()`](#hash) | [`min()`](#min) | [`set()`](#func-set) |  |
| [`delattr()`](#delattr) | [`help()`](#help) | [`next()`](#next) | [`setattr()`](#setattr) |  |
| [`dict()`](#func-dict) | [`hex()`](#hex) | [`object()`](#object) | [`slice()`](#slice) |  |
| [`dir()`](#dir) | [`id()`](#id) | [`oct()`](#oct) | [`sorted()`](#sorted) |  |

In addition, there are other four built-in functions that are no longer considered essential: [`apply()`](#apply), [`buffer()`](#buffer), [`coerce()`](#coerce), and [`intern()`](#intern). They are documented in the [Non-essential Built-in Functions](#non-essential-built-in-funcs) section.

## `abs(x)`

Return the absolute value of a number. The argument may be a plain or long integer or a floating point number. If the argument is a complex number, its magnitude is returned.

## `class bool([x])`

Return a Boolean value, i.e. one of `True` or `False`. *x* is converted using the standard truth testing procedure. If *x* is false or omitted, this returns [`False`](constants.md#False); otherwise it returns [`True`](constants.md#True). [`bool`](#bool) is also a class, which is a subclass of [`int`](#int). Class [`bool`](#bool) cannot be subclassed further. Its only instances are [`False`](constants.md#False) and [`True`](constants.md#True).

> **New in version 2.2.1.**

> **Changed in version 2.3:** If no argument is given, this function returns [`False`](constants.md#False).

## `classmethod(function)`

Return a class method for *function*.

A class method receives the class as implicit first argument, just like an instance method receives the instance. To declare a class method, use this idiom:

``` python
class C(object):
    @classmethod
    def f(cls, arg1, arg2, ...):
        ...
```

The `@classmethod` form is a function [decorator](../glossary.md#term-decorator) – see [Function definitions](../reference/compound_stmts.md#function) for details.

A class method can be called either on the class (such as `C.f()`) or on an instance (such as `C().f()`). The instance is ignored except for its class. If a class method is called for a derived class, the derived class object is passed as the implied first argument.

Class methods are different than C++ or Java static methods. If you want those, see [`staticmethod()`](#staticmethod).

For more information on class methods, see [The standard type hierarchy](../reference/datamodel.md#types).

> **New in version 2.2.**

> **Changed in version 2.4:** Function decorator syntax added.

## `enumerate(sequence, start=0)`

Return an enumerate object. *sequence* must be a sequence, an [iterator](../glossary.md#term-iterator), or some other object which supports iteration. The `next()` method of the iterator returned by [`enumerate()`](#enumerate) returns a tuple containing a count (from *start* which defaults to 0) and the values obtained from iterating over *sequence*:

``` python
>>> seasons = ['Spring', 'Summer', 'Fall', 'Winter']
>>> list(enumerate(seasons))
[(0, 'Spring'), (1, 'Summer'), (2, 'Fall'), (3, 'Winter')]
>>> list(enumerate(seasons, start=1))
[(1, 'Spring'), (2, 'Summer'), (3, 'Fall'), (4, 'Winter')]
```

Equivalent to:

``` python
def enumerate(sequence, start=0):
    n = start
    for elem in sequence:
        yield n, elem
        n += 1
```

> **New in version 2.3.**

> **Changed in version 2.6:** The *start* parameter was added.

## `print(*objects, sep=' ', end='\n', file=sys.stdout)`

Print *objects* to the stream *file*, separated by *sep* and followed by *end*. *sep*, *end* and *file*, if present, must be given as keyword arguments.

All non-keyword arguments are converted to strings like [`str()`](#str) does and written to the stream, separated by *sep* and followed by *end*. Both *sep* and *end* must be strings; they can also be `None`, which means to use the default values. If no *objects* are given, [`print()`](#print) will just write *end*.

The *file* argument must be an object with a `write(string)` method; if it is not present or `None`, [`sys.stdout`](sys.md#sys.stdout) will be used. Output buffering is determined by *file*. Use `file.flush()` to ensure, for instance, immediate appearance on a screen.

> [!NOTE]
> This function is not normally available as a built-in since the name `print` is recognized as the [`print`](../reference/simple_stmts.md#print) statement. To disable the statement and use the [`print()`](#print) function, use this future statement at the top of your module:
>
> ``` python
> from __future__ import print_function
> ```

> **New in version 2.6.**

## `range(stop)`

## `range(start, stop[, step])`

This is a versatile function to create lists containing arithmetic progressions. It is most often used in [`for`](../reference/compound_stmts.md#for) loops. The arguments must be plain integers. If the *step* argument is omitted, it defaults to `1`. If the *start* argument is omitted, it defaults to `0`. The full form returns a list of plain integers `[start, start + step, start + 2 * step, ...]`. If *step* is positive, the last element is the largest `start + i * step` less than *stop*; if *step* is negative, the last element is the smallest `start + i * step` greater than *stop*. *step* must not be zero (or else [`ValueError`](exceptions.md#exceptions.ValueError) is raised). Example:

``` python
>>> range(10)
[0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
>>> range(1, 11)
[1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
>>> range(0, 30, 5)
[0, 5, 10, 15, 20, 25]
>>> range(0, 10, 3)
[0, 3, 6, 9]
>>> range(0, -10, -1)
[0, -1, -2, -3, -4, -5, -6, -7, -8, -9]
>>> range(0)
[]
>>> range(1, 0)
[]
```

## `class type(object)`

## `class type(name, bases, dict)`

With one argument, return the type of an *object*. The return value is a type object. The [`isinstance()`](#isinstance) built-in function is recommended for testing the type of an object.

With three arguments, return a new type object. This is essentially a dynamic form of the [`class`](../reference/compound_stmts.md#class) statement. The *name* string is the class name and becomes the [`__name__`](stdtypes.md#definition.__name__) attribute; the *bases* tuple itemizes the base classes and becomes the [`__bases__`](stdtypes.md#class.__bases__) attribute; and the *dict* dictionary is the namespace containing definitions for class body and becomes the [`__dict__`](stdtypes.md#object.__dict__) attribute. For example, the following two statements create identical [`type`](#type) objects:

``` python
>>> class X(object):
...     a = 1
...
>>> X = type('X', (object,), dict(a=1))
```

> **New in version 2.2.**

## `__import__(name[, globals[, locals[, fromlist[, level]]]])`

> [!NOTE]
> This is an advanced function that is not needed in everyday Python programming, unlike [`importlib.import_module()`](importlib.md#importlib.import_module).

This function is invoked by the [`import`](../reference/simple_stmts.md#import) statement. It can be replaced (by importing the [`__builtin__`](__builtin__.md#module-__builtin__) module and assigning to `__builtin__.__import__`) in order to change semantics of the [`import`](../reference/simple_stmts.md#import) statement, but nowadays it is usually simpler to use import hooks (see [**PEP 302**](https://www.python.org/dev/peps/pep-0302)). Direct use of [`__import__()`](#__import__) is rare, except in cases where you want to import a module whose name is only known at runtime.

The function imports the module *name*, potentially using the given *globals* and *locals* to determine how to interpret the name in a package context. The *fromlist* gives the names of objects or submodules that should be imported from the module given by *name*. The standard implementation does not use its *locals* argument at all, and uses its *globals* only to determine the package context of the [`import`](../reference/simple_stmts.md#import) statement.

*level* specifies whether to use absolute or relative imports. The default is `-1` which indicates both absolute and relative imports will be attempted. `0` means only perform absolute imports. Positive values for *level* indicate the number of parent directories to search relative to the directory of the module calling [`__import__()`](#__import__).

When the *name* variable is of the form `package.module`, normally, the top-level package (the name up till the first dot) is returned, *not* the module named by *name*. However, when a non-empty *fromlist* argument is given, the module named by *name* is returned.

For example, the statement `import spam` results in bytecode resembling the following code:

``` python
spam = __import__('spam', globals(), locals(), [], -1)
```

The statement `import spam.ham` results in this call:

``` python
spam = __import__('spam.ham', globals(), locals(), [], -1)
```

Note how [`__import__()`](#__import__) returns the toplevel module here because this is the object that is bound to a name by the [`import`](../reference/simple_stmts.md#import) statement.

On the other hand, the statement `from spam.ham import eggs, sausage as saus` results in

``` python
_temp = __import__('spam.ham', globals(), locals(), ['eggs', 'sausage'], -1)
eggs = _temp.eggs
saus = _temp.sausage
```

Here, the `spam.ham` module is returned from [`__import__()`](#__import__). From this object, the names to import are retrieved and assigned to their respective names.

If you simply want to import a module (potentially within a package) by name, use [`importlib.import_module()`](importlib.md#importlib.import_module).

> **Changed in version 2.5:** The level parameter was added.

> **Changed in version 2.5:** Keyword support for parameters was added.

# 3. Non-essential Built-in Functions

**Footnotes**

[[1](#id1)] It is used relatively rarely so does not warrant being made into a statement.

[[2](#id2)] Specifying a buffer size currently has no effect on systems that don’t have `setvbuf()`. The interface to specify the buffer size is not done using a method that calls `setvbuf()`, because that may dump core when called after any I/O has been performed, and there’s no reliable way to determine whether this is the case.

[3] In the current implementation, local variable bindings cannot normally be affected this way, but variables retrieved from other scopes (such as modules) can be. This may change.
