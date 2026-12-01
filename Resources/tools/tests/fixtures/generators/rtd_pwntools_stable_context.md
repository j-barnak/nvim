# [`pwnlib.context`](#module-pwnlib.context) — Setting runtime variables

## Module Members

### `class pwnlib.context.ContextType(**kwargs)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L277-L1663)

#### `class Thread(*args, **kwargs)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L183-L256)

##### `_bootstrap()` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L242-L255)

- **Implementation Details:**

  This only works because the class is named `Thread`. If its name is changed, we have to implement this hook differently.

#### `clear(*a, **kw)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L673-L699)

Clears the contents of the context. All values are set to their defaults.

**Parameters:**

- **a** – Arguments passed to `update`
- **kw** – Arguments passed to `update`

**Examples**

``` python
>>> # Default value
>>> context.clear()
>>> context.arch == 'i386'
True
>>> context.arch = 'arm'
>>> context.arch == 'i386'
False
>>> context.clear()
>>> context.arch == 'i386'
True
```

#### `property arch` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L172-L173)

Target binary architecture.

Allowed values are listed in [`pwnlib.context.ContextType.architectures`](#pwnlib.context.ContextType.architectures).

Side Effects:

> If an architecture is specified which also implies additional attributes (e.g. ‘amd64’ implies 64-bit words, ‘powerpc’ implies big-endian), these attributes will be set on the context if a user has not already set a value.
>
> The following properties may be modified.
>
> - [`bits`](#pwnlib.context.ContextType.bits)
> - [`endian`](#pwnlib.context.ContextType.endian)

**Raises:** [**AttributeError**](https://docs.python.org/3/builtins/exceptions.html#AttributeError) – An invalid architecture was specified

**Examples**

``` python
>>> context.clear()
>>> context.arch == 'i386' # Default architecture
True
```

``` python
>>> context.arch = 'mips'
>>> context.arch == 'mips'
True
```

``` python
>>> context.arch = 'doge'
Traceback (most recent call last):
 ...
AttributeError: arch must be one of ['aarch64', ..., 'thumb']
```

``` python
>>> context.arch = 'ppc'
>>> context.arch == 'powerpc' # Aliased architecture
True
```

``` python
>>> context.clear()
>>> context.bits == 32 # Default value
True
>>> context.arch = 'amd64'
>>> context.bits == 64 # New value
True
```

Note that expressly setting [`bits`](#pwnlib.context.ContextType.bits) means that we use that value instead of the default

``` python
>>> context.clear()
>>> context.bits = 32
>>> context.arch = 'amd64'
>>> context.bits == 32
True
```

Setting the architecture can override the defaults for both [`endian`](#pwnlib.context.ContextType.endian) and [`bits`](#pwnlib.context.ContextType.bits)

``` python
>>> context.clear()
>>> context.arch = 'powerpc64'
>>> vars(context) == {'arch': 'powerpc64', 'bits': 64, 'endian': 'big'}
True
```

#### `property cache_dir` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L1392-L1460)

Directory used for caching data.

> [!NOTE]
> May be either a path string, or `None`. Set to `None` to disable caching. Set to `True` to generate the default cache directory path based on [`cache_dir_base`](#pwnlib.context.ContextType.cache_dir_base) again.

**Example**

``` python
>>> cache_dir = context.cache_dir
>>> cache_dir is not None
True
>>> os.chmod(cache_dir, 0o000)
>>> context.cache_dir = True
>>> context.cache_dir is None
True
>>> os.chmod(cache_dir, 0o755)
>>> cache_dir == context.cache_dir
True
>>> context.cache_dir = None
>>> context.cache_dir is None
True
>>> context.cache_dir = True
>>> context.cache_dir is not None
True
```

#### `property rename_corefiles` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py#L172-L173)

Whether pwntools automatically renames corefiles.

This is useful for two things:

- Prevent corefiles from being overwritten, if `kernel.core_pattern` is something simple like `"core"`.
- Ensure corefiles are generated, if `kernel.core_pattern` uses `apport`, which refuses to overwrite any existing files.

This only affects corefiles accessed via [`process.corefile`](https://docs.pwntools.com/en/stable/tubes/processes.html#pwnlib.tubes.process.process.corefile).

Default value is `True`.

### `pwnlib.context.context = ContextType()` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/context.py)

Global [`ContextType`](#pwnlib.context.ContextType) object, used to store commonly-used pwntools settings.

In most cases, the context is used to infer default variables values. For example, [`asm()`](https://docs.pwntools.com/en/stable/asm.html#pwnlib.asm.asm) can take an `arch` parameter as a keyword argument.

If it is not supplied, the `arch` specified by `context` is used instead.

Consider it a shorthand to passing `os=` and `arch=` to every single function call.
