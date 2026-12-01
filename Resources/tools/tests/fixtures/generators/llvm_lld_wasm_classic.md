# WebAssembly lld port

The WebAssembly version of lld takes WebAssembly binaries as inputs and produces a WebAssembly binary as its output. For the most part it tries to mimic the behaviour of traditional ELF linkers and specifically the ELF lld port. Where possible the command line flags and the semantics should be the same.

## Usage

The WebAssembly version of lld is installed as **wasm-ld**. It shared many common linker flags with **ld.lld** but also includes several WebAssembly-specific options:

### `--no-entry`

Don’t search for the entry point symbol (by default `_start`).

### `--export-table`

Export the function table to the environment.

### `--import-table`

Import the function table from the environment.

### `--export-all`

Export all symbols (normally combined with --no-gc-sections)

Note that this will not export linker-generated mutable globals unless the resulting binaryen already includes the ‘mutable-globals’ features since that would otherwise create and invalid binaryen.

By default the function table is neither imported nor exported, but defined for internal use only.

## Behaviour

In general, where possible, the WebAssembly linker attempts to emulate the behaviour of a traditional ELF linker, and in particular the ELF port of lld. For more specific details on how this is achieved see the tool conventions on [linking](https://github.com/WebAssembly/tool-conventions/blob/main/Linking.md).

### Function Signatures

One way in which the WebAssembly linker differs from traditional native linkers is that function signature checking is strict in WebAssembly. It is a validation error for a module to contain a call site that doesn’t agree with the target signature. Even though this is undefined behaviour in C/C++, it is not uncommon to find this in real-world C/C++ programs. For example, a call site in one compilation unit which calls a function defined in another compilation unit but with too many arguments.

In order not to generate such invalid modules, lld has two modes of handling such mismatches: it can simply error-out or it can create stub functions that will trap at runtime (functions that contain only an `unreachable` instruction) and use these stub functions at the otherwise invalid call sites.

The default behaviour is to generate these stub function and to produce a warning. The `--fatal-warnings` flag can be used to disable this behaviour and error out if mismatched are found.

### Exports

When building a shared library any symbols marked as `visibility=default` will be exported.

When building an executable, only the entry point (`_start`) and symbols with the `WASM_SYMBOL_EXPORTED` flag are exported by default. In LLVM the `WASM_SYMBOL_EXPORTED` flag is set by the `wasm-export-name` attribute which in turn can be set using `__attribute__((export_name))` clang attribute.

In addition, symbols can be exported via the linker command line using `--export` (which will error if the symbol is not found) or `--export-if-defined` (which will not).

Finally, just like with native ELF linker the `--export-dynamic` flag can be used to export symbols in the executable which are marked as `visibility=default`.
