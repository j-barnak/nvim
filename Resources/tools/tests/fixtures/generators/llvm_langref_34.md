# LLVM Language Reference Manual

### Type Classifications

The types fall into a few useful classifications:

| Classification | Types |
|----|----|
| [*integer*](#t-integer) | `i1`, `i2`, `i3`, ... `i8`, ... `i16`, ... `i32`, ... `i64`, ... |
| [*floating point*](#t-floating) | `half`, `float`, `double`, `x86_fp80`, `fp128`, `ppc_fp128` |
| first class | [*integer*](#t-integer), [*floating point*](#t-floating), [*pointer*](#t-pointer), [*vector*](#t-vector), [*structure*](#t-struct), [*array*](#t-array), [*label*](#t-label), [*metadata*](#t-metadata). |
| [*primitive*](#t-primitive) | [*label*](#t-label), [*void*](#t-void), [*integer*](#t-integer), [*floating point*](#t-floating), [*x86mmx*](#t-x86mmx), [*metadata*](#t-metadata). |
| [*derived*](#t-derived) | [*array*](#t-array), [*function*](#t-function), [*pointer*](#t-pointer), [*structure*](#t-struct), [*vector*](#t-vector), [*opaque*](#t-opaque). |

The [*first class*](#t-firstclass) types are perhaps the most important. Values of these types are the only ones which can be produced by instructions.

## Module Flags Metadata

Information about the module as a whole is difficult to convey to LLVM’s subsystems. The LLVM IR isn’t sufficient to transmit this information. The `llvm.module.flags` named metadata exists in order to facilitate this. These flags are in the form of key / value pairs — much like a dictionary — making it easy for any subsystem who cares about a flag to look it up.

The `llvm.module.flags` metadata contains a list of metadata triplets. Each triplet has the following form:

- The first element is a *behavior* flag, which specifies the behavior when two (or more) modules are merged together, and it encounters two (or more) metadata with the same ID. The supported behaviors are described below.
- The second element is a metadata string that is a unique ID for the metadata. Each module may only have one flag entry for each unique ID (not including entries with the **Require** behavior).
- The third element is the value of the flag.

When two (or more) modules are merged together, the resulting `llvm.module.flags` metadata is the union of the modules’ flags. That is, for each unique metadata ID string, there will be exactly one entry in the merged modules `llvm.module.flags` metadata table, and the value for that entry will be determined by the merge behavior flag, as described below. The only exception is that entries with the *Require* behavior are always preserved.

The following behaviors are supported:

| Value | Behavior |
|----|----|
| 1 | **Error** Emits an error if two values disagree, otherwise the resulting value is that of the operands. |
| 2 | **Warning** Emits a warning if two values disagree. The result value will be the operand for the flag from the first module being linked. |
| 3 | **Require** Adds a requirement that another module flag be present and have a specified value after linking is performed. The value must be a metadata pair, where the first element of the pair is the ID of the module flag to be restricted, and the second element of the pair is the value the module flag should be restricted to. This behavior can be used to restrict the allowable results (via triggering of an error) of linking IDs with the **Override** behavior. |
| 4 | **Override** Uses the specified value, regardless of the behavior or value of the other module. If both modules specify **Override**, but the values differ, an error will be emitted. |
| 5 | **Append** Appends the two values, which are required to be metadata nodes. |
| 6 | **AppendUnique** Appends the two values, which are required to be metadata nodes. However, duplicate entries in the second list are dropped during the append operation. |

It is an error for a particular unique flag ID to have multiple behaviors, except in the case of **Require** (which adds restrictions on another metadata value) or **Override**.

An example of module flags:

``` llvm
!0 = metadata !{ i32 1, metadata !"foo", i32 1 }
!1 = metadata !{ i32 4, metadata !"bar", i32 37 }
!2 = metadata !{ i32 2, metadata !"qux", i32 42 }
!3 = metadata !{ i32 3, metadata !"qux",
  metadata !{
    metadata !"foo", i32 1
  }
}
!llvm.module.flags = !{ !0, !1, !2, !3 }
```

- Metadata `!0` has the ID `!"foo"` and the value ‘1’. The behavior if two or more `!"foo"` flags are seen is to emit an error if their values are not equal.

- Metadata `!1` has the ID `!"bar"` and the value ‘37’. The behavior if two or more `!"bar"` flags are seen is to use the value ‘37’.

- Metadata `!2` has the ID `!"qux"` and the value ‘42’. The behavior if two or more `!"qux"` flags are seen is to emit a warning if their values are not equal.

- Metadata `!3` has the ID `!"qux"` and the value:

  ```
  metadata !{ metadata !"foo", i32 1 }
  ```

  The behavior is to emit an error if the `llvm.module.flags` does not contain a flag with the ID `!"foo"` that has the value ‘1’ after linking is performed.

#### ‘`select`‘ Instruction

##### Syntax:

```
<result> = select selty <cond>, <ty> <val1>, <ty> <val2>             ; yields ty

selty is either i1 or {<N x i1>}
```

##### Overview:

The ‘`select`‘ instruction is used to choose one value based on a condition, without branching.

##### Arguments:

The ‘`select`‘ instruction requires an ‘i1’ value or a vector of ‘i1’ values indicating the condition, and two values of the same [*first class*](#t-firstclass) type. If the val1/val2 are vectors and the condition is a scalar, then entire vectors are selected, not individual elements.

##### Semantics:

If the condition is an i1 and it evaluates to 1, the instruction returns the first value argument; otherwise, it returns the second value argument.

If the condition is a vector of i1, then the value arguments must be vectors of the same size, and the selection is done element by element.

##### Example:

``` llvm
%X = select i1 true, i8 17, i8 42          ; yields i8:17
```
