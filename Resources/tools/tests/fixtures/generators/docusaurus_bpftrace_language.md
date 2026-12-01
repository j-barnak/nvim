# The bpftrace Language (0.27)

The `bpftrace` (`bt`) language is inspired by the D language used by `dtrace` and uses a similar program structure. Each section is optional but must appear in this order:

1.  **[C Definitions](#structs)** — `#include` directives, `#define` macros, and `struct`/`union`/`enum` type definitions. Must come before everything else (aside from a shebang line).
2.  **[Config Block](#config-block) and [Imports](#imports)** — a `config` block and any `import` statements. These can appear in any order relative to each other, but must appear after C definitions and before action blocks, map declarations, and macros.
3.  **[Action Blocks](#action-blocks), [Macros](#macros), and [Map Declarations](#map-declarations)** — the main body of the script. These can appear in any order relative to each other.

For example:

``` text
#include <linux/socket.h>
#define RED "\033[31m"

struct S {
  int x;
}

config = {
    stack_mode=perf
}

let @a = lruhash(100);

macro greet { print("hi"); }

kprobe:do_nanosleep { greet!(); }
```

## Arrays

bpftrace supports accessing one-dimensional arrays like those found in `C`.

Constructing arrays from scratch, like `int a[] = {1,2,3}` in `C`, is not supported. They can only be read into a variable from a pointer.

The `[]` operator is used to access elements.

``` text
struct MyStruct {
  int y[4];
}

kprobe:dummy {
  $s = (struct MyStruct *) arg0;
  print($s.y[0]);
}
```

### Unroll

Loop unrolling is also supported with the `unroll` statement.

``` text
unroll(n) {
  block;
}
```

The compiler will evaluate the block `n` times and generate the BPF code for the block `n` times. As this happens at compile time `n` must be a constant greater than 0 (`n > 0`).

The following two probes compile into the same code:

``` text
interval:s:1 {
  unroll(3) {
    print("Unrolled")
  }
}

interval:s:1 {
  print("Unrolled")
  print("Unrolled")
  print("Unrolled")
}
```

### Arithmetic Operators

The following operators are available for integer arithmetic:

|     |                        |
|-----|------------------------|
| +   | integer addition       |
| -   | integer subtraction    |
| *   | integer multiplication |
| /   | integer division       |
| %   | integer modulo         |

Operations between a signed and an unsigned integer are allowed providing bpftrace can statically prove a safe conversion is possible. If safe conversion is not guaranteed, the operation is undefined behavior.

If the two operands are different size, the smaller integer is implicitly promoted to the size of the larger one. Sign is preserved in the promotion. For example, `(uint32)5 + (uint8)3` is converted to `(uint32)5 + (uint32)3` which results in `(uint32)8`.

Subtraction (as well as decrement below) always yields a signed integer type as this is equivalent to addition with a signed (negative) integer, e.g. these two assignments yield the same type (`int64`): `$a = (uint64)1 - (uint64)2; $b = (uint64)1 + (-2)`. To maintain an unsigned type, cast the result, e.g. `$a = (uint64)((uint64)1 - (uint64)2);`.

Pointers may be used with arithmetic operators but only for addition and subtraction. For subtraction, the pointer must appear on the left side of the operator. Pointers may also be used with logical operators; they are considered true when non-null.
