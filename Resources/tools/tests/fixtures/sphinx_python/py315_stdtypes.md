# Built-in Types

## Boolean Operations — `and`, `or`, `not`

These are the Boolean operations, ordered by ascending priority:

| Operation | Result                                     | Notes |
|-----------|--------------------------------------------|-------|
| `x or y`  | if *x* is true, then *x*, else *y*         | (1)   |
| `x and y` | if *x* is false, then *x*, else *y*        | (2)   |
| `not x`   | if *x* is false, then `True`, else `False` | (3)   |

Notes:

1.  This is a short-circuit operator, so it only evaluates the second argument if the first one is false.
2.  This is a short-circuit operator, so it only evaluates the second argument if the first one is true.
3.  `not` has a lower priority than non-Boolean operators, so `not a == b` is interpreted as `not (a == b)`, and `a == not b` is a syntax error.

## Sequence Types — [`list`](#list), [`tuple`](#tuple), [`range`](#range)

### Mutable Sequence Types

The operations in the following table are defined on mutable sequence types. The [`collections.abc.MutableSequence`](../library/collections.abc.md#collections.abc.MutableSequence) ABC is provided to make it easier to correctly implement these operations on custom sequence types.

In the table *s* is an instance of a mutable sequence type, *t* is any iterable object and *x* is an arbitrary object that meets any type and value restrictions imposed by *s* (for example, [`bytearray`](#bytearray) only accepts integers that meet the value restriction `0 <= x <= 255`).

| Operation | Result | Notes |
|----|----|----|
| `s[i] = x` | item *i* of *s* is replaced by *x* |  |
| `del s[i]` | removes item *i* of *s* |  |
| `s[i:j] = t` | slice of *s* from *i* to *j* is replaced by the contents of the iterable *t* |  |
| `del s[i:j]` | removes the elements of `s[i:j]` from the list (same as `s[i:j] = []`) |  |
| `s[i:j:k] = t` | the elements of `s[i:j:k]` are replaced by those of *t* | (1) |
| `del s[i:j:k]` | removes the elements of `s[i:j:k]` from the list |  |
| `s += t` | extends *s* with the contents of *t* (for the most part the same as `s[len(s):len(s)] = t`) |  |
| `s *= n` | updates *s* with its contents repeated *n* times | (2) |

Notes:

1.  If *k* is not equal to `1`, *t* must have the same length as the slice it is replacing.
2.  The value *n* is an integer, or an object implementing [`__index__()`](../reference/datamodel.md#object.__index__). Zero and negative values of *n* clear the sequence. Items in the sequence are not copied; they are referenced multiple times, as explained for `s * n` under [Common Sequence Operations](#typesseq-common).

**Mutable Sequence Methods**

Mutable sequence types also support the following methods:

#### `sequence.append(value, /)`

Append *value* to the end of the sequence. This is equivalent to writing `seq[len(seq):len(seq)] = [value]`.

#### `sequence.pop(index=-1, /)`

Retrieve the item at *index* and also remove it from *sequence*. By default, the last item in *sequence* is removed and returned.

## Text Sequence Type — [`str`](#str)

### String Methods

#### `str.islower()`

Return `True` if all cased characters [[4]](#id15) in the string are lowercase and there is at least one cased character, `False` otherwise.

## Integer string conversion length limitation

### Recommended configuration

**Footnotes**

[[1](#id1)] Additional information on these special methods may be found in the Python Reference Manual ([Basic customization](../reference/datamodel.md#customization)).

[[2](#id2)] As a consequence, the list `[1, 2]` is considered equal to `[1.0, 2.0]`, and similarly for tuples.

[[3](#id4)] They must have since the parser can’t tell the type of the operands.

[[4](#id6)] Cased characters are those with general category property being one of “Lu” (Letter, uppercase), “Ll” (Letter, lowercase), or “Lt” (Letter, titlecase).

[[5](#id10)] To format only a tuple you should therefore provide a singleton tuple whose only element is the tuple to be formatted.
