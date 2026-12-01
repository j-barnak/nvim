# API Reference

## Symbols

### `class drgn.Symbol`

A `Symbol` represents an entry in the symbol table of a program, i.e., an identifier along with its corresponding address range in the program.

#### `Symbol(name: str, address: int, size: int, binding: SymbolBinding, kind: SymbolKind)`

Create a `Symbol`.

**Parameters:**

- **name** – [`Symbol.name`](#drgn.Symbol.name)
- **address** – [`Symbol.address`](#drgn.Symbol.address)
- **size** – [`Symbol.size`](#drgn.Symbol.size)
- **binding** – [`Symbol.binding`](#drgn.Symbol.binding)
- **kind** – [`Symbol.kind`](#drgn.Symbol.kind)

#### `name: Final[str]`

Name of this symbol.

#### `address: Final[int]`

Start address of this symbol.

#### `size: Final[int]`

Size of this symbol in bytes.

#### `binding: Final[SymbolBinding]`

Linkage behavior and visibility of this symbol.

#### `kind: Final[SymbolKind]`

Kind of entity represented by this symbol.

### `class drgn.SymbolBinding`

Bases: [`enum.Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

A `SymbolBinding` describes the linkage behavior and visibility of a symbol.

#### `UNKNOWN`

Unknown.

#### `LOCAL`

Not visible outside of the object file containing its definition.

#### `GLOBAL`

Globally visible.

#### `WEAK`

Globally visible but may be overridden by a non-weak global symbol.

#### `UNIQUE`

Globally visible even if dynamic shared object is loaded locally. See GCC’s `-fno-gnu-unique` [option](https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html).

### `class drgn.SymbolKind`

Bases: [`enum.Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

A `SymbolKind` describes the kind of entity that a symbol represents.

#### `UNKNOWN`

Unknown or not defined.

#### `OBJECT`

Data object (e.g., variable or array).

#### `FUNC`

Function or other executable code.

#### `SECTION`

Object file section.

#### `FILE`

Source file.

#### `COMMON`

Data object in common block.

#### `TLS`

Thread-local storage entity.

#### `IFUNC`

[Indirect function](https://sourceware.org/glibc/wiki/GNU_IFUNC).

### `class drgn.SymbolIndex`

A `SymbolIndex` contains a static set of symbols and allows efficient lookup by name and address.

With [`Program.register_symbol_finder()`](#drgn.Program.register_symbol_finder), you can add a callback to provide custom symbol finding logic. However, in many cases, all that is necessary is to provide drgn with a list of symbols that you know to be part of the program. This object allows you to do that. It efficiently implements the Symbol Finder API given a static set of symbols. For example:

``` python
>>> prog = drgn.Program()
>>> symbol = drgn.Symbol("foo", 0x123, 1, drgn.SymbolBinding.GLOBAL, drgn.SymbolKind.OBJECT)
>>> finder = drgn.SymbolIndex([symbol])
>>> prog.register_symbol_finder("SymbolIndex", finder, enable_index=0)
>>> prog.symbols()
[Symbol(name='foo', address=0x123, size=0x1, binding=<SymbolBinding.GLOBAL: 2>, kind=<SymbolKind.OBJECT: 1>)]
>>> prog.symbol("bar")
Traceback (most recent call last):
  File "<console>", line 1, in <module>
LookupError: not found
>>> prog.symbol("foo")
Symbol(name='foo', address=0x123, size=0x1, binding=<SymbolBinding.GLOBAL: 2>, kind=<SymbolKind.OBJECT: 1>)
>>> prog.symbol(0x100)
Traceback (most recent call last):
  File "<console>", line 1, in <module>
LookupError: not found
>>> prog.symbol(0x123)
Symbol(name='foo', address=0x123, size=0x1, binding=<SymbolBinding.GLOBAL: 2>, kind=<SymbolKind.OBJECT: 1>)
```

#### `SymbolIndex(symbols: Iterable[Symbol])`

Create a `SymbolIndex` from a sequence of symbols

The returned symbol index satisfies the Symbol Finder API. It supports overlapping symbol address ranges and duplicate symbol names. However, in the case of these sorts of conflicts, it doesn’t provide any guarantee on the order of the results, or which result is returned when a single symbol is requested.

**Parameters:** **symbols** – An iterable of symbols

**Returns:** A callable object suitable to provide to [`Program.register_symbol_finder()`](#drgn.Program.register_symbol_finder).

#### `__call__(prog: Program, name: Optional[str], address: Optional[int], one: bool) → List[Symbol]`

Lookup symbol by name, address, or both.

**Parameters:**

- **prog** – (unused) the program looking up this symbol
- **name** – if given, only return symbols with this name
- **address** – if given, only return symbols spanning this address
- **one** – if given, limit the result to a single symbol

**Returns:** a list of matching symbols (empty if none are found)

## Miscellaneous

### `drgn.sizeof(type_or_obj: Union[Type, Object, str], /) → int`

Get the size of a [`Type`](#drgn.Type) or [`Object`](#drgn.Object) in bytes.

**Parameters:** **type_or_obj** – Entity to get the size of. If given as a string, it is looked up (first as a type, then as an object) in the [default program](#default-program).

**Raises:** [**TypeError**](https://docs.python.org/3/builtins/exceptions.html#TypeError) – if the type does not have a size (e.g., because it is incomplete or void)

### `drgn.execscript(path: str, *args: str, globals: Optional[Dict[str, Any]] = None) → None`

Execute a script.

The script is executed in the same context as the caller: currently defined globals are available to the script, and globals defined by the script are added back to the calling context.

This is most useful for executing scripts from interactive mode. For example, you could have a script named `exe.py`:

``` python
"""Get all tasks executing a given file."""

import sys

from drgn.helpers.linux.fs import d_path
from drgn.helpers.linux.pid import find_task

def task_exe_path(task):
    if task.mm:
        return d_path(task.mm.exe_file.f_path).decode()
    else:
        return None

tasks = [
    task for task in for_each_task()
    if task_exe_path(task) == sys.argv[1]
]
```

Then, you could execute it and use the defined variables and functions:

``` python
>>> execscript('exe.py', '/usr/bin/bash')
>>> tasks[0].pid
(pid_t)358442
>>> task_exe_path(find_task(357954))
'/usr/bin/vim'
```

**Parameters:**

- **path** – File path of the script.
- **args** – Zero or more additional arguments to pass to the script. This is a [variable argument list](https://docs.python.org/3/tutorial/controlflow.html#tut-arbitraryargs).
- **globals** – If provided, globals to use instead of the caller’s.

### `drgn.IntegerLike: TypeAlias = SupportsIndex`

An [`int`](https://docs.python.org/3/builtins/functions.html#int) or integer-like object.

Parameters annotated with this type expect an integer which may be given as a Python [`int`](https://docs.python.org/3/builtins/functions.html#int) or an [`Object`](#drgn.Object) with integer type.

This is equivalent to [`typing.SupportsIndex`](https://docs.python.org/3/library/typing.html#typing.SupportsIndex).

### `drgn.Path: TypeAlias = Union[str, bytes, os.PathLike[str], os.PathLike[bytes]]`

Filesystem path.

Parameters annotated with this type accept a filesystem path as [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes), or [`os.PathLike`](https://docs.python.org/3/library/os.html#os.PathLike).

## Exceptions

### `class drgn.BadDataError`

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Error raised when external data is corrupted, unrecognized, inconsistent, or otherwise invalid.

### `class drgn.FaultError(message: str, address: int)`

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

> Error raised when a bad memory access is attempted (i.e., when accessing a memory address which is not valid in a program).

#### `message: str`

Error message.

#### `address: int`

Address that couldn’t be accessed.

### `class drgn.MissingDebugInfoError`

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Error raised when one or more files in a program do not have debug information.

### `class drgn.ObjectAbsentError`

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Error raised when attempting to use an absent object.

### `class drgn.OutOfBoundsError`

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Error raised when attempting to access beyond the bounds of a value object.

### `class drgn.UnsupportedOperation`

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Error raised when an operation is called on a program or object that can’t support it.

## CLI

Functions for embedding the drgn CLI.

### `drgn.cli.version_header() → str`

Return the version header printed at the beginning of a drgn session.

The [`run_interactive()`](#drgn.cli.run_interactive) function does not include this banner at the beginning of an interactive session. Use this function to retrieve one line of text to add to the beginning of the drgn banner, or print it before calling [`run_interactive()`](#drgn.cli.run_interactive).

### `drgn.cli.default_globals(prog: drgn.Program) → Dict[str, Any]`

Return the default globals for an interactive drgn session

**Parameters:** **prog** – the program which will be debugged

**Returns:** a dict of globals

### `drgn.cli.display_str(tp: Type[T]) → Type[T]`

Decorator for types which should be displayed in the cli using [`str()`](https://docs.python.org/3/builtins/stdtypes.html#str)

Many types, like [`drgn.StackTrace`](#drgn.StackTrace), are formatted in the CLI using [`str()`](https://docs.python.org/3/builtins/stdtypes.html#str) rather than [`repr()`](https://docs.python.org/3/builtins/functions.html#repr). This activates their [`__str__()`](https://docs.python.org/3/reference/datamodel.html#object.__str__) method rather than the more verbose [`__repr__()`](https://docs.python.org/3/reference/datamodel.html#object.__repr__), which results in a more user-friendly output. To achieve this behavior with your own types, apply this decorator:

``` python
>>> @drgn.cli.display_str
... class Task(NamedTuple):
...     pid: int
...     comm: str
...     def __str__(self):
...         return f"PID: {self.pid:6d}  COMM: {self.comm}"
...
>>> print(repr(Task(1, "init")))
Task(pid=1, comm='init')
>>> print(str(Task(1, "init")))
PID:      1  COMM: init
>>> Task(1, "init")
PID:      1  COMM: init
```

**Parameters:** **tp** – type to register for display with [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

**Returns:** the same type

### `drgn.cli.run_interactive(prog: drgn.Program, banner_func: Optional[Callable[[str], str]] = None, globals_func: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None, quiet: bool = False) → None`

Run drgn’s [Interactive Mode](https://drgn.readthedocs.io/en/latest/user_guide.html#interactive-mode) until the user exits.

This function allows your application to embed the same REPL that drgn provides when it is run on the command line in interactive mode.

**Parameters:**

- **prog** – Pre-configured program to run against. Available as a global named `prog` in the CLI.
- **banner_func** – Optional function to modify the printed banner. Called with the default banner, and must return a string to use as the new banner. The default banner does not include the drgn version, which can be retrieved via [`version_header()`](#drgn.cli.version_header).
- **globals_func** – Optional function to modify globals provided to the session. Called with a dictionary of default globals, and must return a dictionary to use instead.
- **quiet** – Ignored. Will be removed in the future.

> [!NOTE]
> This function uses [`readline`](https://docs.python.org/3/library/readline.html#module-readline) and modifies some settings. Unfortunately, it is not possible for it to restore all settings. In particular, it clears the `readline` history and resets the TAB keybinding to the default.
>
> Applications using `readline` should save their history and clear any custom settings before calling this function. After calling this function, applications should restore their history and settings before using `readline`.
