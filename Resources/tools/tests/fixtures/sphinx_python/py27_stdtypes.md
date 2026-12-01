# 5. Built-in Types

## 5.2. Boolean Operations — [`and`](../reference/expressions.md#and), [`or`](../reference/expressions.md#or), [`not`](../reference/expressions.md#not)

These are the Boolean operations, ordered by ascending priority:

| Operation | Result                                     | Notes |
|-----------|--------------------------------------------|-------|
| `x or y`  | if *x* is false, then *y*, else *x*        | (1)   |
| `x and y` | if *x* is false, then *x*, else *y*        | (2)   |
| `not x`   | if *x* is false, then `True`, else `False` | (3)   |

Notes:

1.  This is a short-circuit operator, so it only evaluates the second argument if the first one is false.
2.  This is a short-circuit operator, so it only evaluates the second argument if the first one is true.
3.  `not` has a lower priority than non-Boolean operators, so `not a == b` is interpreted as `not (a == b)`, and `a == not b` is a syntax error.

## 5.6. Sequence Types — [`str`](functions.md#str), [`unicode`](functions.md#unicode), `list`, [`tuple`](functions.md#tuple), [`bytearray`](functions.md#bytearray), [`buffer`](functions.md#buffer), [`xrange`](functions.md#xrange)

### 5.6.1. String Methods

#### `str.islower()`

Return true if all cased characters [[4]](#id15) in the string are lowercase and there is at least one cased character, false otherwise.

For 8-bit strings, this method is locale-dependent.

### 5.6.4. Mutable Sequence Types

List and [`bytearray`](functions.md#bytearray) objects support additional operations that allow in-place modification of the object. Other mutable sequence types (when added to the language) should also support these operations. Strings and tuples are immutable sequence types: such objects cannot be modified once created. The following operations are defined on mutable sequence types (where *x* is an arbitrary object):

| Operation | Result | Notes |
|----|----|----|
| `s[i] = x` | item *i* of *s* is replaced by *x* |  |
| `s[i:j] = t` | slice of *s* from *i* to *j* is replaced by the contents of the iterable *t* |  |
| `del s[i:j]` | same as `s[i:j] = []` |  |
| `s[i:j:k] = t` | the elements of `s[i:j:k]` are replaced by those of *t* | (1) |
| `del s[i:j:k]` | removes the elements of `s[i:j:k]` from the list |  |
| `s.append(x)` | same as `s[len(s):len(s)] = [x]` | (2) |
| `s.extend(t)` or `s += t` | for the most part the same as `s[len(s):len(s)] = t` | (3) |
| `s *= n` | updates *s* with its contents repeated *n* times | (11) |
| `s.count(x)` | return number of *i*’s for which `s[i] == x` |  |
| `s.index(x[, i[, j]])` | return smallest *k* such that `s[k] == x` and `i <= k < j` | (4) |
| `s.insert(i, x)` | same as `s[i:i] = [x]` | (5) |
| `s.pop([i])` | same as `x = s[i]; del s[i]; return x` | (6) |

Notes:

1.  *t* must have the same length as the slice it is replacing.

2.  The C implementation of Python has historically accepted multiple parameters and implicitly joined them into a tuple; this no longer works in Python 2.0. Use of this misfeature has been deprecated since Python 1.4.

3.  *t* can be any iterable object.

## 5.13. Special Attributes

**Footnotes**

[[1](#id1)] Additional information on these special methods may be found in the Python Reference Manual ([Basic customization](../reference/datamodel.md#customization)).

[[2](#id2)] As a consequence, the list `[1, 2]` is considered equal to `[1.0, 2.0]`, and similarly for tuples.

[[3](#id4)] They must have since the parser can’t tell the type of the operands.

[[4](#id6)] Cased characters are those with general category property being one of “Lu” (Letter, uppercase), “Ll” (Letter, lowercase), or “Lt” (Letter, titlecase).

[[5](#id10)] To format only a tuple you should therefore provide a singleton tuple whose only element is the tuple to be formatted.

[[6](#id11)] The advantage of leaving the newline on is that returning an empty string is then an unambiguous EOF indication. It is also possible (in cases where it might matter, for example, if you want to make an exact copy of a file while scanning its lines) to tell whether the last line of a file ended in a newline or not (yes this happens!).
