# `pwnlib.timeout` — Timeout handling

Timeout encapsulation, complete with countdowns and scope managers.

## `class pwnlib.timeout.Maximum(x=0, /)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L60-L62)

### `__repr__()` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L61-L62)

Return repr(self).

### `__weakref__` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py)

list of weak references to the object

## `class pwnlib.timeout.Timeout(timeout=pwnlib.timeout.Timeout.default)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L65-L211)

Implements a basic class which has a timeout, and support for scoped timeout countdowns.

Valid timeout values are:

- `Timeout.default` use the global default value (`context.default`)
- `Timeout.forever` or `None` never time out
- Any positive float, indicates timeouts in seconds

**Example**

``` python
>>> context.timeout = 30
>>> t = Timeout()
>>> t.timeout == 30
True
>>> t = Timeout(5)
>>> t.timeout == 5
True
>>> i = 0
>>> with t.countdown():
...     print(4 <= t.timeout and t.timeout <= 5)
...
True
>>> with t.countdown(0.5):
...     while t.timeout:
...         print(round(t.timeout,1))
...         time.sleep(0.1)
0.5
0.4
0.3
0.2
0.1
>>> print(t.timeout)
5.0
>>> with t.local(0.5):
...     for i in range(5):
...         print(round(t.timeout,1))
...         time.sleep(0.1)
0.5
0.5
0.5
0.5
...
>>> print(t.timeout)
5.0
```

### `__init__(timeout=pwnlib.timeout.Timeout.default)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L129-L131)

### `countdown(timeout=pwnlib.timeout.Timeout.default)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L178-L201)

Scoped timeout setter. Sets the timeout within the scope, and restores it when leaving the scope.

When accessing [`timeout`](#pwnlib.timeout.Timeout.timeout) within the scope, it will be calculated against the time when the scope was entered, in a countdown fashion.

If `None` is specified for `timeout`, then the current timeout is used is made. This allows `None` to be specified as a default argument with less complexity.

### `local(timeout)` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L203-L211)

Scoped timeout setter. Sets the timeout within the scope, and restores it when leaving the scope.

### `timeout_change()` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L172-L176)

Callback for subclasses to hook a timeout change.

### `__weakref__` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py)

list of weak references to the object

### `default = pwnlib.timeout.Timeout.default` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py)

Value indicating that the timeout should not be changed

### `forever = None` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py)

Value indicating that a timeout should not ever occur

### `maximum = pwnlib.timeout.maximum` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py)

Maximum value for a timeout. Used to get around platform issues with very large timeouts.

OSX does not permit setting socket timeouts to 2\*\*22. Assume that if we receive a timeout of 2\*\*21 or greater, that the value is effectively infinite.

### `property timeout` [source](https://github.com/Gallopsled/pwntools/blob/395ddf83d0/pwnlib/timeout.py#L133-L144)

Timeout for obj operations. By default, uses `context.timeout`.
