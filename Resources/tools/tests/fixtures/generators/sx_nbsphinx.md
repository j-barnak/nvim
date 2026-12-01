# Code Cells

## Code, Output, Streams

An empty code cell:

In [ ]:

``` python
```

Two empty lines:

In [ ]:

``` python
```

Leading/trailing empty lines:

In [1]:

``` python
# 2 empty lines before, 1 after
```

A simple output:

In [2]:

``` python
6 * 7
```

Out[2]:

```
42
```

The standard output stream:

In [3]:

``` python
print('Hello, world!')
```

```
Hello, world!
```

Normal output + standard output

In [4]:

``` python
print('Hello, world!')
6 * 7
```

```
Hello, world!
```

Out[4]:

```
42
```

The standard error stream is highlighted and displayed just below the code cell. The standard output stream comes afterwards (with no special highlighting). Finally, the “normal” output is displayed.

In [5]:

``` python
import sys

print("I'll appear on the standard error stream", file=sys.stderr)
print("I'll appear on the standard output stream")
"I'm the 'normal' output"
```

```
I'll appear on the standard output stream
```

```
I'll appear on the standard error stream
```

Out[5]:

```
"I'm the 'normal' output"
```

> [!NOTE]
> Using the IPython kernel, the order is actually mixed up, see [https://github.com/ipython/ipykernel/issues/280](https://github.com/ipython/ipykernel/issues/280).

### Math

In [12]:

``` python
from IPython.display import Math
eq = Math(r'\int\limits_{-\infty}^\infty f(x) \delta(x - x_0) dx = f(x_0)')
eq
```

Out[12]:

$\displaystyle \int\limits_{-\infty}^\infty f(x) \delta(x - x_0) dx = f(x_0)$

In [13]:

``` python
display(eq)
```

$\displaystyle \int\limits_{-\infty}^\infty f(x) \delta(x - x_0) dx = f(x_0)$

In [14]:

``` python
from IPython.display import Latex
Latex(r'This is a \LaTeX{} equation: $a^2 + b^2 = c^2$')
```

Out[14]:

This is a \LaTeX{} equation: $a^2 + b^2 = c^2$

In [15]:

``` latex
%%latex
\begin{equation}
\int\limits_{-\infty}^\infty f(x) \delta(x - x_0) dx = f(x_0)
\end{equation}
```

\begin{equation} \int\limits_{-\infty}^\infty f(x) \delta(x - x_0) dx = f(x_0) \end{equation}

### Pandas Dataframes

[Pandas dataframes](https://pandas.pydata.org/pandas-docs/stable/user_guide/dsintro.html#dataframe) should be displayed as nicely formatted HTML tables (if you are using HTML output).

In [24]:

``` python
import numpy as np
import pandas as pd
```

In [25]:

``` python
df = pd.DataFrame(np.random.randint(0, 100, size=[10, 4]),
                  columns=[r'$\alpha$', r'$\beta$', r'$\gamma$', r'$\delta$'])
df
```

Out[25]:

|     | $\alpha$ | $\beta$ | $\gamma$ | $\delta$ |
|-----|----------|---------|----------|----------|
| 0   | 69       | 79      | 99       | 55       |
| 1   | 15       | 48      | 61       | 79       |
| 2   | 9        | 77      | 83       | 80       |
| 3   | 2        | 49      | 0        | 55       |
| 4   | 27       | 74      | 47       | 83       |
| 5   | 62       | 51      | 90       | 84       |
| 6   | 93       | 78      | 7        | 83       |
| 7   | 30       | 55      | 85       | 97       |
| 8   | 31       | 74      | 63       | 40       |
| 9   | 29       | 63      | 41       | 42       |
