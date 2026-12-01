# API Reference

## Project

### `angr.project.load_shellcode(shellcode, arch, start_offset=0, load_address=0, thumb=False, **kwargs)` [source](https://docs.angr.io/en/v9.2.100/_modules/angr/project.html#load_shellcode)

Load a new project based on a snippet of assembly or bytecode.

**Parameters:**

- **shellcode** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bytes`](https://docs.python.org/3/library/stdtypes.html#bytes), [`str`](https://docs.python.org/3/library/stdtypes.html#str)]) – The data to load, as either a bytestring of instructions or a string of assembly text
- **arch** – The name of the arch to use, or an archinfo class
- **start_offset** – The offset into the data to start analysis (default 0)
- **load_address** – The address to place the data in memory (default 0)
- **thumb** – Whether this is ARM Thumb shellcode

### `class angr.project.Project(thing, default_analysis_mode=None, ignore_functions=None, use_sim_procedures=True, exclude_sim_procedures_func=None, exclude_sim_procedures_list=(), arch=None, simos=None, engine=None, load_options=None, translation_cache=True, selfmodifying_code=False, support_selfmodifying_code=None, store_function=None, load_function=None, analyses_preset=None, concrete_target=None, eager_ifunc_resolution=None, **kwargs)` [source](https://docs.angr.io/en/v9.2.100/_modules/angr/project.html#Project)

#### `hook(addr, hook=None, length=0, kwargs=None, replace=False)` [source](https://docs.angr.io/en/v9.2.100/_modules/angr/project.html#Project.hook)

Hook a section of code with a custom function. This is used internally to provide symbolic summaries of library functions, and can be used to instrument execution or to modify control flow.

When hook is not specified, it returns a function decorator that allows easy hooking. Usage:

```
# Assuming proj is an instance of angr.Project, we will add a custom hook at the entry
# point of the project.
@proj.hook(proj.entry)
def my_hook(state):
    print("Welcome to execution!")
```

**Parameters:**

- **addr** – The address to hook.
- **hook** – A `angr.project.Hook` describing a procedure to run at the given address. You may also pass in a SimProcedure class or a function directly and it will be wrapped in a Hook object for you.
- **length** – If you provide a function for the hook, this is the number of bytes that will be skipped by executing the hook by default.
- **kwargs** – If you provide a SimProcedure for the hook, these are the keyword arguments that will be passed to the procedure’s *run* method eventually.
- **replace** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/library/functions.html#bool)]) – Control the behavior on finding that the address is already hooked. If true, silently replace the hook. If false (default), warn and do not replace the hook. If none, warn and replace the hook.

## Simulation Engines

### `angr.engines.pcode.lifter.lift(data, addr, arch, max_bytes=None, max_inst=None, bytes_offset=0, opt_level=1, traceflags=0, strict_block_end=True, inner=False, skip_stmts=False, collect_data_refs=False)` [source](https://docs.angr.io/en/v9.2.100/_modules/angr/engines/pcode/lifter.html#lift)

Lift machine code in *data* to a P-code IRSB.

If a lifter raises a LiftingException on the data, it is skipped. If it succeeds and returns a block with a jumpkind of Ijk_NoDecode, all of the lifters are tried on the rest of the data and if they work, their output is appended to the first block.

**Parameters:**

- **arch** ([`Arch`](https://docs.angr.io/projects/archinfo/en/latest/api.html#archinfo.arch.Arch)) – The arch to lift the data as.
- **addr** ([`int`](https://docs.python.org/3/library/functions.html#int)) – The starting address of the block. Effects the IMarks.
- **data** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/library/stdtypes.html#str), [`bytes`](https://docs.python.org/3/library/stdtypes.html#bytes), [`None`](https://docs.python.org/3/library/constants.html#None)]) – The bytes to lift as either a python string of bytes or a cffi buffer object.
- **max_bytes** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/library/functions.html#int)]) – The maximum number of bytes to lift. If set to None, no byte limit is used.
- **max_inst** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/library/functions.html#int)]) – The maximum number of instructions to lift. If set to None, no instruction limit is used.
- **bytes_offset** ([`int`](https://docs.python.org/3/library/functions.html#int)) – The offset into *data* to start lifting at.
- **opt_level** ([`int`](https://docs.python.org/3/library/functions.html#int)) – Unused by P-Code lifter
- **traceflags** ([`int`](https://docs.python.org/3/library/functions.html#int)) – Unused by P-Code lifter
- **strict_block_end** ([*bool*](https://docs.python.org/3/library/functions.html#bool)) –
- **inner** ([*bool*](https://docs.python.org/3/library/functions.html#bool)) –
- **skip_stmts** ([*bool*](https://docs.python.org/3/library/functions.html#bool)) –
- **collect_data_refs** ([*bool*](https://docs.python.org/3/library/functions.html#bool)) –

**Return type:** [`IRSB`](#angr.engines.pcode.lifter.IRSB)

> [!NOTE]
> Explicitly specifying the number of instructions to lift (*max_inst*) may not always work exactly as expected. For example, on MIPS, it is meaningless to lift a branch or jump instruction without its delay slot. VEX attempts to Do The Right Thing by possibly decoding fewer instructions than requested. Specifically, this means that lifting a branch or jump on MIPS as a single instruction (*max_inst=1*) will result in an empty IRSB, and subsequent attempts to run this block will raise *SimIRSBError(‘Empty IRSB passed to SimIRSB.’)*.

> [!NOTE]
> If no instruction and byte limit is used, the lifter will continue lifting the block until the block ends properly or until it runs out of data to lift.

## Knowledge Base

### `class angr.knowledge_plugins.functions.function.Function(function_manager, addr, name=None, syscall=None, is_simprocedure=None, binary_name=None, is_plt=None, returning=None, alignment=False)` [source](https://docs.angr.io/en/v9.2.100/_modules/angr/knowledge_plugins/functions/function.html#Function)

#### `get_unambiguous_name(display_name=None)` [source](https://docs.angr.io/en/v9.2.100/_modules/angr/knowledge_plugins/functions/function.html#Function.get_unambiguous_name)

Get a disambiguated function name.

**Parameters:** **display_name** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/library/stdtypes.html#str)]) – Name to display, otherwise the function name.

**Return type:** [`str`](https://docs.python.org/3/library/stdtypes.html#str)

**Returns:**

The function name in the form: `::<name>` when the function binary is the main object. `::<obj>::<name>` when the function binary is not the main object. `::<addr>::<name>` when the function binary is an unnamed non-main object, or when multiple functions with

> the same name are defined in the function binary.
