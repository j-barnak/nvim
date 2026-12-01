# Programming FAQ

## Core Language

### Why am I getting an UnboundLocalError when the variable has a value?

It can be a surprise to get the UnboundLocalError in previously working code when it is modified by adding an assignment statement somewhere in the body of a function.

This code:

``` python
>>> x = 10
>>> def bar():
...     print x
>>> bar()
10
```

works, but this code:

``` python
>>> x = 10
>>> def foo():
...     print x
...     x += 1
```

results in an UnboundLocalError:

### Is there an equivalent of C’s “?:” ternary operator?

Yes, this feature was added in Python 2.5. The syntax would be as follows:

``` python
[on_true] if [expression] else [on_false]

x, y = 50, 25

small = x if x < y else y
```

For versions previous to 2.5 the answer would be ‘No’.
