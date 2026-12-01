# Glossary

- **`>>>`**

  The default Python prompt of the interactive shell. Often seen for code examples which can be executed interactively in the interpreter.

- **`...`**

  The default Python prompt of the interactive shell when entering code for an indented code block, when within a pair of matching left and right delimiters (parentheses, square brackets, curly braces or triple quotes), or after specifying a decorator.

- **2to3**

  A tool that tries to convert Python 2.x code to Python 3.x code by handling most of the incompatibilities which can be detected by parsing the source and traversing the parse tree.

  2to3 is available in the standard library as [`lib2to3`](library/2to3.md#module-lib2to3); a standalone entry point is provided as `Tools/scripts/2to3`. See [2to3 - Automated Python 2 to 3 code translation](library/2to3.md#to3-reference).

- **abstract base class**

  Abstract base classes complement [duck-typing](#term-duck-typing) by providing a way to define interfaces when other techniques like [`hasattr()`](library/functions.md#hasattr) would be clumsy or subtly wrong (for example with [magic methods](reference/datamodel.md#new-style-special-lookup)). ABCs introduce virtual subclasses, which are classes that don’t inherit from a class but are still recognized by [`isinstance()`](library/functions.md#isinstance) and [`issubclass()`](library/functions.md#issubclass); see the [`abc`](library/abc.md#module-abc) module documentation. Python comes with many built-in ABCs for data structures (in the [`collections`](library/collections.md#module-collections) module), numbers (in the [`numbers`](library/numbers.md#module-numbers) module), and streams (in the [`io`](library/io.md#module-io) module). You can create your own ABCs with the [`abc`](library/abc.md#module-abc) module.

- **argument**

  A value passed to a [function](#term-function) (or [method](#term-method)) when calling the function. There are two types of arguments:

  - *keyword argument*: an argument preceded by an identifier (e.g. `name=`) in a function call or passed as a value in a dictionary preceded by `**`. For example, `3` and `5` are both keyword arguments in the following calls to [`complex()`](library/functions.md#complex):

    ``` python
    complex(real=3, imag=5)
    complex(**{'real': 3, 'imag': 5})
    ```

  - *positional argument*: an argument that is not a keyword argument. Positional arguments can appear at the beginning of an argument list and/or be passed as elements of an [iterable](#term-iterable) preceded by `*`. For example, `3` and `5` are both positional arguments in the following calls:

    ``` python
    complex(3, 5)
    complex(*(3, 5))
    ```

  Arguments are assigned to the named local variables in a function body. See the [Calls](reference/expressions.md#calls) section for the rules governing this assignment. Syntactically, any expression can be used to represent an argument; the evaluated value is assigned to the local variable.

  See also the [parameter](#term-parameter) glossary entry and the FAQ question on [the difference between arguments and parameters](faq/programming.md#faq-argument-vs-parameter).

- **attribute**

  A value associated with an object which is referenced by name using dotted expressions. For example, if an object *o* has an attribute *a* it would be referenced as *o.a*.

- **BDFL**

  Benevolent Dictator For Life, a.k.a. [Guido van Rossum](https://www.python.org/~guido/), Python’s creator.

- **bytes-like object**

  An object that supports the [buffer protocol](c-api/buffer.md#bufferobjects), like [`str`](library/functions.md#str), [`bytearray`](library/functions.md#bytearray) or [`memoryview`](library/stdtypes.md#memoryview). Bytes-like objects can be used for various operations that expect binary data, such as compression, saving to a binary file or sending over a socket. Some operations need the binary data to be mutable, in which case not all bytes-like objects can apply.
