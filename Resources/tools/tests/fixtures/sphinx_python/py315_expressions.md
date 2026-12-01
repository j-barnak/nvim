# 6. Expressions

## 6.2. Atoms

### 6.2.2. Identifiers (Names)

An identifier occurring as an atom is a name. See section [Names (identifiers and keywords)](lexical_analysis.md#identifiers) for lexical definition and section [Naming and binding](executionmodel.md#naming) for documentation of naming and binding.

When the name is bound to an object, evaluation of the atom yields that object. When a name is not bound, an attempt to evaluate it raises a [`NameError`](../builtins/exceptions.md#NameError) exception.

### 6.2.4. Parenthesized groups

A *parenthesized group* is an expression enclosed in parentheses. The group evaluates to the same value as the expression inside.

Groups are used to override or clarify [operator precedence](#operator-precedence), in the same way as in math notation. For example:

``` python
>>> 3 << 2 | 4
12
>>> 3 << (2 | 4)   # Override precedence of the | (bitwise OR)
192
>>> (3 << 2) | 4   # Same as without parentheses (but more clear)
12
```

Note that not everything in parentheses is a *group*. Specifically, a parenthesized group must include exactly one expression, and cannot end with a comma. See [tuple displays](#tuple-display) and [generator expressions](#genexpr) for other parenthesized forms.

Formally, the syntax for groups is:

```
group: '(' assignment_expression ')'
```

### 6.2.5. Container displays

#### 6.2.5.1. List displays

A *list display* is a possibly empty series of expressions enclosed in square brackets. For example:

``` python
>>> ["one", "two", "three"]
['one', 'two', 'three']
>>> ["one"]  # One-element list
['one']
>>> []       # empty list
[]
```

See [Container displays](#displays) for general information on displays.

The formal grammar for list displays is:

```
list: '[' [flexible_expression_list] ']'
```
