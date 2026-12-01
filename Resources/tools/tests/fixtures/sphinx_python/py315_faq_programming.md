# Programming FAQ

## Core language

### Why am I getting an UnboundLocalError when the variable has a value?

It can be a surprise to get the [`UnboundLocalError`](../builtins/exceptions.md#UnboundLocalError) in previously working code when it is modified by adding an assignment statement somewhere in the body of a function.

This code:

``` python
>>> x = 10
>>> def bar():
...     print(x)
...
>>> bar()
10
```

works, but this code:

``` python
>>> x = 10
>>> def foo():
...     print(x)
...     x += 1
```

results in an `UnboundLocalError`:

``` python
>>> foo()
Traceback (most recent call last):
  ...
UnboundLocalError: cannot access local variable 'x' where it is not associated with a value
```

### Is there an equivalent of C’s “?:” ternary operator?

Yes, there is. The syntax is as follows:

``` python
[on_true] if [expression] else [on_false]

x, y = 50, 25
small = x if x < y else y
```

Before this syntax was introduced in Python 2.5, a common idiom was to use logical operators:

``` python
[expression] and [on_true] or [on_false]
```

However, this idiom is unsafe, as it can give wrong results when *on_true* has a false boolean value. Therefore, it is always better to use the `... if ... else ...` form.
