# Glossary

- **`>>>`**

  The default Python prompt of the [interactive](#term-interactive) shell. Often seen for code examples which can be executed interactively in the interpreter.

- **`...`**

  Can refer to:

  - The default Python prompt of the [interactive](#term-interactive) shell when entering the code for an indented code block, when within a pair of matching left and right delimiters (parentheses, square brackets, curly braces or triple quotes), or after specifying a decorator.

  - The three dots form of the [Ellipsis](builtins/stdtypes.md#bltin-ellipsis-object) object.

- **abstract base class**

  Abstract base classes complement [duck-typing](#term-duck-typing) by providing a way to define interfaces when other techniques like [`hasattr()`](builtins/functions.md#hasattr) would be clumsy or subtly wrong (for example with [magic methods](reference/datamodel.md#special-lookup)). ABCs introduce [virtual subclasses](#term-virtual-subclass), which are classes that don’t inherit from a class but are still recognized by [`isinstance()`](builtins/functions.md#isinstance) and [`issubclass()`](builtins/functions.md#issubclass); see the [`abc`](library/abc.md#module-abc) module documentation. Python comes with many built-in ABCs for data structures (in the [`collections.abc`](library/collections.abc.md#module-collections.abc) module), numbers (in the [`numbers`](library/numbers.md#module-numbers) module), streams (in the [`io`](library/io.md#module-io) module), import finders and loaders (in the [`importlib.abc`](library/importlib.md#module-importlib.abc) module). You can create your own ABCs with the `abc` module.

- **annotate function**

  A callable that can be called to retrieve the [annotations](#term-annotation) of an object. Annotate functions are usually [functions](#term-function), automatically generated as the [`__annotate__`](reference/datamodel.md#object.__annotate__) attribute of functions, classes, and modules. Annotate functions are a subset of [evaluate functions](#term-evaluate-function).

- **annotation**

  A label associated with a variable, a class attribute or a function parameter or return value, used by convention as a [type hint](#term-type-hint).

  Annotations of local variables cannot be accessed at runtime, but annotations of global variables, class attributes, and functions can be retrieved by calling [`annotationlib.get_annotations()`](library/annotationlib.md#annotationlib.get_annotations) on modules, classes, and functions, respectively.

  See [variable annotation](#term-variable-annotation), [function annotation](#term-function-annotation), [**PEP 484**](https://peps.python.org/pep-0484/), [**PEP 526**](https://peps.python.org/pep-0526/), and [**PEP 649**](https://peps.python.org/pep-0649/), which describe this functionality. Also see [Annotations Best Practices](howto/annotations.md#annotations-howto) for best practices on working with annotations.

- **argument**

  A value passed to a [function](#term-function) (or [method](#term-method)) when calling the function. There are two kinds of argument:

  - *keyword argument*: an argument preceded by an identifier (e.g. `name=`) in a function call or passed as a value in a dictionary preceded by `**`. For example, `3` and `5` are both keyword arguments in the following calls to [`complex()`](builtins/functions.md#complex):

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

  See also the [parameter](#term-parameter) glossary entry, the FAQ question on [the difference between arguments and parameters](faq/programming.md#faq-argument-vs-parameter), and [**PEP 362**](https://peps.python.org/pep-0362/).

- **asynchronous context manager**

  An object which controls the environment seen in an [`async with`](reference/compound_stmts.md#async-with) statement by defining [`__aenter__()`](reference/datamodel.md#object.__aenter__) and [`__aexit__()`](reference/datamodel.md#object.__aexit__) methods. Introduced by [**PEP 492**](https://peps.python.org/pep-0492/).

- **asynchronous generator**

  Informally used to mean either an [asynchronous generator function](#term-asynchronous-generator-function) or an [asynchronous generator iterator](#term-asynchronous-generator-iterator), depending on context. The formal terms asynchronous generator function and asynchronous generator iterator are uncommon in practice; “asynchronous generator” alone is almost always sufficient.
