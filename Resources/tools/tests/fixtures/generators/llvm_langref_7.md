# LLVM Language Reference Manual

## Abstract

This document is a reference manual for the LLVM assembly language. LLVM is a Static Single Assignment (SSA) based representation that provides type safety, low-level operations, flexibility, and the capability of representing ‘all’ high-level languages cleanly. It is the common code representation used throughout all phases of the LLVM compilation strategy.

### Fast-Math Flags

LLVM IR floating-point operations ([fadd](#i-fadd), [fsub](#i-fsub), [fmul](#i-fmul), [fdiv](#i-fdiv), [frem](#i-frem), [fcmp](#i-fcmp)) and [call](#i-call) may use the following flags to enable otherwise unsafe floating-point transformations.

- **`nnan`**

  No NaNs - Allow optimizations to assume the arguments and result are not NaN. If an argument is a nan, or the result would be a nan, it produces a [poison value](#poisonvalues) instead.

- **`ninf`**

  No Infs - Allow optimizations to assume the arguments and result are not +/-Inf. If an argument is +/-Inf, or the result would be +/-Inf, it produces a [poison value](#poisonvalues) instead.

- **`nsz`**

  No Signed Zeros - Allow optimizations to treat the sign of a zero argument or result as insignificant.

- **`arcp`**

  Allow Reciprocal - Allow optimizations to use the reciprocal of an argument rather than perform division.

- **`contract`**

  Allow floating-point contraction (e.g. fusing a multiply followed by an addition into a fused multiply-and-add).

- **`afn`**

  Approximate functions - Allow substitution of approximate calculations for functions (sin, log, sqrt, etc). See floating-point intrinsic definitions for places where this can apply to LLVM’s intrinsic math functions.

- **`reassoc`**

  Allow reassociation transformations for floating-point instructions. This may dramatically change results in floating-point.

- **`fast`**

  This flag implies all of the others.

### Use-list Order Directives

Use-list directives encode the in-memory order of each use-list, allowing the order to be recreated. `<order-indexes>` is a comma-separated list of indexes that are assigned to the referenced value’s uses. The referenced value’s use-list is immediately sorted by these indexes.

Use-list directives may appear at function scope or global scope. They are not instructions, and have no effect on the semantics of the IR. When they’re at function scope, they must appear after the terminator of the final basic block.

If basic blocks have their address taken via `blockaddress()` expressions, `uselistorder_bb` can be used to reorder their use-lists from outside their function’s scope.

**Syntax:**

```
uselistorder <ty> <value>, { <order-indexes> }
uselistorder_bb @function, %block { <order-indexes> }
```

**Examples:**

```
define void @foo(i32 %arg1, i32 %arg2) {
entry:
  ; ... instructions ...
bb:
  ; ... instructions ...

  ; At function scope.
  uselistorder i32 %arg1, { 1, 0, 2 }
  uselistorder label %bb, { 1, 0 }
}

; At global scope.
uselistorder i32* @global, { 1, 2, 0 }
uselistorder i32 7, { 1, 0 }
uselistorder i32 (i32) @bar, { 1, 0 }
uselistorder_bb @foo, %bb, { 5, 1, 3, 2, 0, 4 }
```

##### Integer Type

**Overview:**

The integer type is a very simple type that simply specifies an arbitrary bit width for the integer type desired. Any bit width from 1 bit to 2²³-1 (about 8 million) can be specified.

**Syntax:**

```
iN
```

The number of bits the integer will occupy is specified by the `N` value.

###### Examples:

|            |                                              |
|------------|----------------------------------------------|
| `i1`       | a single-bit integer.                        |
| `i32`      | a 32-bit integer.                            |
| `i1942652` | a really big integer of over 1 million bits. |

#### ‘`add`’ Instruction

##### Syntax:

```
<result> = add <ty> <op1>, <op2>          ; yields ty:result
<result> = add nuw <ty> <op1>, <op2>      ; yields ty:result
<result> = add nsw <ty> <op1>, <op2>      ; yields ty:result
<result> = add nuw nsw <ty> <op1>, <op2>  ; yields ty:result
```

##### Overview:

The ‘`add`’ instruction returns the sum of its two operands.

##### Arguments:

The two arguments to the ‘`add`’ instruction must be [integer](#t-integer) or [vector](#t-vector) of integer values. Both arguments must have identical types.

##### Semantics:

The value produced is the integer sum of the two operands.

If the sum has unsigned overflow, the result returned is the mathematical result modulo 2^(n), where n is the bit width of the result.

Because LLVM integers use a two’s complement representation, this instruction is appropriate for both signed and unsigned integers.

`nuw` and `nsw` stand for “No Unsigned Wrap” and “No Signed Wrap”, respectively. If the `nuw` and/or `nsw` keywords are present, the result value of the `add` is a [poison value](#poisonvalues) if unsigned and/or signed overflow, respectively, occurs.

##### Example:

``` text
<result> = add i32 4, %var          ; yields i32:result = 4 + %var
```
