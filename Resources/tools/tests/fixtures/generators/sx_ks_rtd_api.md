# API documentation

A domain is a collection of markup, consisting of directives and roles, that describe and link to objects belonging together, such as elements of a programming language.

> [!NOTE] See also
> [Domains](https://www.sphinx-doc.org/en/master/usage/domains/index.html)

The following sections show examples of the built-in domains of Sphinx.

- [Directives in the C domain](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/kitchen-sink/domains/api_c_domain/)
- [Directives in the C++ domain](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/kitchen-sink/domains/api_cpp_domain/)
- [Directives in the JavaScript domain](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/kitchen-sink/domains/api_javascript_domain/)
- [Directives in the Python domain](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/kitchen-sink/domains/api_python_domain/)
- [Directives in the reStructuredText domain](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/kitchen-sink/domains/api_restructuredtext_domain/)

## Using autodoc

Using Sphinx’s [`sphinx.ext.autodoc`](https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#module-sphinx.ext.autodoc) plugin, it is possible to auto-generate documentation of a Python module.

> [!TIP]
> Avoid having in-function-signature type annotations with autodoc, by setting the following options:
>
> ``` python
> # -- Options for autodoc ----------------------------------------------------
> # https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#configuration
>
> # Automatically extract typehints when specified and place them in
> # descriptions of the relevant function/method.
> autodoc_typehints = "description"
>
> # Don't show class signature with the class' name.
> autodoc_class_signature = "separated"
> ```

### The `automodule` Directive with reStructuredText Markup

The following markup is an example of the `automodule` directive. Note that the `currentmodule` directive sets the current module.

``` rst
.. currentmodule:: all_in_one_restructuredtext

.. automodule:: all_in_one_restructuredtext
    :members:
    :member-order: bysource
```

The foregoing markup example renders as shown below.

This is the module-level docstring of the module [`all_in_one_restructuredtext`](#module-all_in_one_restructuredtext).

The module’s docstrings use reStructuredText markup.

#### `class all_in_one_restructuredtext.ParameterT`

Docstring of type [`ParameterT`](#all_in_one_restructuredtext.ParameterT)

alias of TypeVar(‘ParameterT’)

#### `class all_in_one_restructuredtext.ReturnT`

Docstring of type [`ReturnT`](#all_in_one_restructuredtext.ReturnT).

alias of TypeVar(‘ReturnT’)

#### `all_in_one_restructuredtext.MyType`

The docstring of [`MyType`](#all_in_one_restructuredtext.MyType) using an explicit `TypeAlias`.

alias of [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

#### `all_in_one_restructuredtext.my_module_level_variable: list[float] = [0.0, 1.1]`

The docstring of [`my_module_level_variable`](#all_in_one_restructuredtext.my_module_level_variable).

#### `all_in_one_restructuredtext.my_function_pure_sphinx(*args, **kwargs)` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_function_pure_sphinx)

This function accepts any number of arguments and keyword arguments.

> [!NOTE]
> If you do *not* use `sphinx.ext.napoleon`:
>
> In the source code, the docstring for this function is a “raw” docstring using `r"""..."""`, and `*args` and `**kwargs` below are escaped with a backslash (`\*args` and `\*\*kwargs`).
>
> See also [https://github.com/sphinx-doc/sphinx/issues/9893](https://github.com/sphinx-doc/sphinx/issues/9893).

**Parameters:**

- **`*args`** – Variable length argument list.
- **`**kwargs`** – Arbitrary keyword arguments.

**Returns:** None

Text at end of docstring.

#### `all_in_one_restructuredtext.my_function_google_style(*args, **kwargs)` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_function_google_style)

This function accepts any number of arguments and keyword arguments.

> [!NOTE]
> If you do *not* use `sphinx.ext.napoleon`:
>
> In the source code, the docstring for this function is a “raw” docstring using `r"""..."""`, and `*args` and `**kwargs` below are escaped with a backslash (`\*args` and `\*\*kwargs`).
>
> See also [https://github.com/sphinx-doc/sphinx/issues/9893](https://github.com/sphinx-doc/sphinx/issues/9893).

**Parameters:**

- **`*args`** – Variable length argument list.
- **`**kwargs`** – Arbitrary keyword arguments.

**Returns:** None

Text at end of docstring.

#### `all_in_one_restructuredtext.my_function_needs_napoleon(*args, **kwargs)` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_function_needs_napoleon)

This function accepts any number of arguments and keyword arguments.

> [!NOTE]
> If you use `sphinx.ext.napoleon` (and only then), there is no need to escape `*args` and `**kwargs` below.

**Parameters:**

- **`*args`** – Variable length argument list.
- **`**kwargs`** – Arbitrary keyword arguments.

**Returns:** None

Text at end of docstring.

#### `all_in_one_restructuredtext.my_function2(foo: int, bar: str)` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_function2)

A simple function.

**Parameters:**

- **foo** – A regular argument.
- **bar** – Another regular argument.

**Returns:** None

> **Deprecated since version x.y:** (This is an example of a deprecation admonition.) Use [`my_function_pure_sphinx()`](#all_in_one_restructuredtext.my_function_pure_sphinx) instead.

Text at end of docstring.

#### `all_in_one_restructuredtext.my_generator()` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_generator)

A generator.

**Yields:** None

#### `exception all_in_one_restructuredtext.MyException` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#MyException)

Custom exception class.

#### `class all_in_one_restructuredtext.AllInOne` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne)

This is a class that demonstrates various Python features.

It uses Google-style docstrings ([https://www.sphinx-doc.org/en/master/usage/extensions/example_google.html](https://www.sphinx-doc.org/en/master/usage/extensions/example_google.html)).

##### `_my_property`

A private property of the class.

##### `my_method(my_param: ParameterT = 'default_value', /, *, keyword_only_param=None) → ReturnT` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_method)

A normal method.

We are using both positional-only and keyword-only syntax.

Here is some code in a literal block:

```
foo = True  # assign ``True``
```

> [!NOTE]
> Do not include the *self* parameter in the `Args` section.

**Parameters:**

- **my_param** – Documenting *my_param*. This is another sentence on the next docstring line, still belonging to *my_param*.
- **keyword_only_param** – Documenting *keyword_only_param*. This is another sentence on the next docstring line, still belonging to *keyword_only_param*.

**Returns:** The value of the local variable `my_var`.

**Raises:** [**MyException**](#all_in_one_restructuredtext.MyException) – if something went wrong.

**Example**

``` python
>>> retval = my_method()  # doctest format
"return_value"
```

Text at end of docstring.

##### `async my_async_method(my_param: ParameterT = 'default_value') → ReturnT` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_async_method)

An [`async`](https://docs.python.org/3/reference/compound_stmts.html#async) method.

Text at end of docstring.

##### `abstractmethod my_abstractmethod() → ReturnT` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_abstractmethod)

An abstract method.

Text at end of docstring.

##### `classmethod my_classmethod(my_param: ParameterT = 'default_value') → ReturnT` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_classmethod)

A [`classmethod`](https://docs.python.org/3/builtins/functions.html#classmethod).

Text at end of docstring.

##### `static my_staticmethod(my_param: ParameterT = 'default_value') → ReturnT` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_staticmethod)

A [`staticmethod`](https://docs.python.org/3/builtins/functions.html#staticmethod).

Text at end of docstring.

##### `property my_property`

Getter for the private property [`_my_property`](#all_in_one_restructuredtext.AllInOne._my_property).

**Returns:** The value of [`_my_property`](#all_in_one_restructuredtext.AllInOne._my_property).

Text at end of docstring.

##### `my_decorator_method()` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_decorator_method)

A decorator method that wraps the provided method.

**Parameters:** **method** – The method to decorate.

**Returns:** The decorated method.

Text at end of docstring.

##### `my_decorated_method()` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#AllInOne.my_decorated_method)

The decorated method.

#### `final class all_in_one_restructuredtext.MyFinalClass` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#MyFinalClass)

A class that cannot be subclassed.

##### `final my_final_method() → None` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#MyFinalClass.my_final_method)

A method that cannot be overridden by subclasses.

#### `all_in_one_restructuredtext.my_decorator_function(function)` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_decorator_function)

A decorator function that wraps the provided function.

**Parameters:** **function** – The function to decorate.

**Returns:** The decorated function.

Text at end of docstring.

#### `all_in_one_restructuredtext.my_decorated_function()` [source](https://sphinx-themes.org/sample-sites/sphinx-rtd-theme/_modules/all_in_one_restructuredtext/#my_decorated_function)

The decorated function.
