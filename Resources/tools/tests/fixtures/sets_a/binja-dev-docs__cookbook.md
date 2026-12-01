# Cookbook

One of the best ways to learn a complicated API is to simply find the right example! First, here's a huge number of other sources of larger programs if you don't find what you're looking for in the below simple examples:

- [Official Plugins](https://github.com/vector35/official-plugins): Official Plugins written and maintained by Vector 35
- [Community Plugins](https://github.com/vector35/community-plugins): Over 100 plugins contributed by the Binary Ninja community
- [Gist Collection](https://gist.github.com/psifertex/6fbc7532f536775194edd26290892ef7): Jordan's collection of python examples usually created for (or contributed by) customers
- [Offline examples](https://github.com/Vector35/binaryninja-api/tree/dev/python/examples): These examples are especially useful because they're included in your offline install as well, just look in the examples/python subfolder wherever Binary Ninja installed

That said, most of those examples tend to be more complex and so the following recipes are meant to be simple but useful building-blocks with which to learn useful techniques. Many of them also make use of the built-in Python console's [magic variables](https://docs.binary.ninja/guide/index.html#magic-console-variables):

## Loading Files & Databases

When scripting from the Binary Ninja UI, the `bv` magic variable is already defined and available in the Python console or scripts loaded via `File -> Run Script...`. You can directly use `bv` to access the currently open binary.

If you have Binary Ninja Commercial and above (Commercial, Ultimate, and Enterprise), you can also use Binary Ninja headlessly as a library. This allows you to write standalone scripts that load and analyze files without the UI.

> [!NOTE] Headless Usage Requirement
> Using Binary Ninja as a library (headlessly) is only available in Binary Ninja Commercial and above. This feature is not available in the Personal edition.

### Basic file loading

```
from binaryninja import load

# Using context manager (recommended)
with load('/bin/ls') as bv:
    if bv is not None:
        print(f"{bv.arch.name}: {hex(bv.entry_point)}")

# Without context manager - must close manually
bv = load('/bin/ls')
if bv is not None:
    print(f"Loaded {bv.file.filename}")
    bv.file.close()  # Important: prevents memory leaks
```

### Loading with options

```
from binaryninja import load

bv = load('/bin/ls', options={
    'loader.imageBase': 0xfffffff0000,
    'loader.macho.processFunctionStarts': False,
    'analysis.mode': 'basic'
})
```

### Loading a database

```
from binaryninja import load

# .bndb files use the same API
bv = load('/path/to/analysis.bndb')
```

### Controlling analysis

```
from binaryninja import load

# Load without running analysis
bv = load('/bin/ls', update_analysis=False)
if bv is not None:
    bv.update_analysis_and_wait()  # Run analysis manually
    bv.file.close()
```
