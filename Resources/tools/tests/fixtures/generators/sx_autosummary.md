# `sphinx.ext.autosummary` – Generate autodoc summaries

This extension generates function/method/attribute summary lists, similar to those output e.g. by Epydoc and other API doc generation tools. This is especially useful when your docstrings are long and detailed, and putting each one of them on a separate page makes them easier to read.

The [`sphinx.ext.autosummary`](#module-sphinx.ext.autosummary) extension does this in two parts:

1.  There is an [`autosummary`](#directive-autosummary) directive for generating summary listings that contain links to the documented items, and short summary blurbs extracted from their docstrings.

2.  A [`autosummary`](#directive-autosummary) directive also generates short “stub” files for the entries listed in its content. These files by default contain only the corresponding [`sphinx.ext.autodoc`](https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#module-sphinx.ext.autodoc) directive, but can be customized with templates.

    The **sphinx-autogen** script is also able to generate “stub” files from command line.

## `.. autosummary::`

Insert a table that contains links to documented items, and a short summary blurb (the first sentence of the docstring) for each of them.

The [`autosummary`](#directive-autosummary) directive can also optionally serve as a [`toctree`](https://www.sphinx-doc.org/en/master/usage/restructuredtext/directives.html#directive-toctree) entry for the included items. Optionally, stub `.rst` files for these items can also be automatically generated when [`autosummary_generate`](#confval-autosummary_generate) is *True*.

For example,

``` rst
.. currentmodule:: sphinx

.. autosummary::

   environment.BuildEnvironment
   util.relative_uri
```

produces a table like this:

|  |  |
|----|----|
| [`environment.BuildEnvironment`](https://www.sphinx-doc.org/en/master/extdev/envapi.html#sphinx.environment.BuildEnvironment)(app) | The environment in which the ReST files are translated. |
| `util.relative_uri`(base, to) | Return a relative URL from `base` to `to`. |

Autosummary preprocesses the docstrings and signatures with the same [`autodoc-process-docstring`](https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#event-autodoc-process-docstring) and [`autodoc-process-signature`](https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#event-autodoc-process-signature) hooks as [`autodoc`](https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#module-sphinx.ext.autodoc).
