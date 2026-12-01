# PyQBDI API

## Introduction

We offer bindings for Python, the whole C/C++ API is available through them, but they are also backed up by plenty of helpers that fluidify the script writing.

On Linux, macOS and Windows, PyQBDI supports QBDIPreload as [PyQBDIPreload](https://qbdi.readthedocs.io/en/stable/api_pyqbdipreload.html#pyqbdipreload-api).

However, you must be aware that PyQBDI has some limitations:

- The library can handle only one [`VM`](#pyqbdi.VM) at a time.
- The [`VM`](#pyqbdi.VM) must not be used in the `atexit` module.
- 32-bit versions of PyQBDI and Python are needed to instrument 32-bit targets.
- PyQBDI cannot be used to instrument a Python process since both the **host** and the **target** will use the Python runtime.

## VM class

### `class pyqbdi.VM`

#### `__init__(self: pyqbdi.VM, cpu: str = '', mattrs: collections.abc.Sequence[str] = [], options: pyqbdi.Options = <Options.NO_OPT: 0>) → None`

Construct a new VM for a given CPU with specific attributes

#### `property options`

Options of the VM

### State management

#### `pyqbdi.VM.getGPRState(self: pyqbdi.VM) → pyqbdi.GPRState`

Obtain the current general purpose register state.

### Callback management

#### InstCallback

##### `pyqbdi.VM.addCodeCB(self: pyqbdi.VM, pos: pyqbdi.InstPosition, cbk: collections.abc.Callable[[pyqbdi.VM, pyqbdi.GPRState, pyqbdi.FPRState, object], pyqbdi.VMAction], data: object, priority: typing.SupportsInt = <CallbackPriority.PRIORITY_DEFAULT: 0>) → object`

Register a callback event for every instruction executed.

## Register state

This documentation only shows the register for the X86_64 architectures. For ARM and AARCH64, the GPRState and FPRState are similar to the C/C++ [`QBDI::GPRState`](https://qbdi.readthedocs.io/en/stable/api_cpp.html#_CPPv4N4QBDI8GPRStateE) and [`QBDI::FPRState`](https://qbdi.readthedocs.io/en/stable/api_cpp.html#_CPPv4N4QBDI8FPRStateE).

## Callback

### `pyqbdi.InstPosition = <class 'pyqbdi.InstPosition'>`

Position relative to an instruction.

Members:

> PREINST : Positioned before the instruction.
>
> POSTINST : Positioned after the instruction.

## Memory management

### Allocation

#### `pyqbdi.alignedAlloc(size: SupportsInt, align: SupportsInt) → int`

Allocate a block of memory of a specified sized with an aligned base address.

### Exploration

#### `class pyqbdi.MemoryMap`

##### `property name`

Region name (useful when a region is mapping a module).

##### `property range`

A range of memory (region), delimited between a start and an (excluded) end address.

## Other globals

This documentation only shows the options available for the X86_64 architectures. For ARM and AARCH64, refer the C/C++ API [`QBDI::Options`](https://qbdi.readthedocs.io/en/stable/api_cpp.html#_CPPv4N4QBDI7OptionsE).

## Miscellaneous

### Log

#### `pyqbdi.LogPriority = <class 'pyqbdi.LogPriority'>`

Each log has a priority (or level) which can be used to control verbosity In production builds, only Warning and Error logs are kept.

Members:

> DEBUG : Debug logs
>
> INFO : Info logs (default)
>
> WARNING : Warning logs
>
> ERROR : Error logs
>
> DISABLE : Disable logs message

## Memory helpers

### `pyqbdi.readMemory(address: SupportsInt, size: SupportsInt) → bytes`

Read a content from a base address.

**Parameters:**

- **address** – Base address
- **size** – Read size

**Returns:** Bytes of content.

> [!WARNING]
> This API is hazardous as the whole process memory can be read.

## Float helpers

For more conversion utilities, check out the Python’s [struct library](https://docs.python.org/3/library/struct.html).
