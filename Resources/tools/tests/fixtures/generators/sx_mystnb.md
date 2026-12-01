# Format code cells

## Number source lines

You can control whether the number of source lines is displayed for code cells, globally with `nb_number_source_lines = True`, per-file with `number_source_lines` in the notebook metadata, or per-cell with `number_source_lines` in the cell metadata. For example:

```` markdown
```{code-cell} ipython3
---
mystnb:
  number_source_lines: true
---
a = 1
b = 2
c = 1
```
````

``` python
a = 1
b = 2
c = 1
```

## stdout and stderr outputs

### Remove stdout or stderr

In some cases you may not wish to display stdout/stderr outputs in your final documentation, for example, if they are only for debugging purposes.

You can tell MyST-NB to remove these outputs, per cell, using the `remove-stdout` and `remove-stderr` [cell tags](https://jupyter-notebook.readthedocs.io/en/stable/changelog.html#cell-tags), like so:

```` md
```{code-cell} ipython3
:tags: [remove-input,remove-stdout,remove-stderr]

import pandas, sys
print("this is some stdout")
print("this is some stderr", file=sys.stderr)
# but what I really want to show is:
pandas.DataFrame({"column 1": [1, 2, 3]})
```
````

|     | column 1 |
|-----|----------|
| 0   | 1        |
| 1   | 2        |
| 2   | 3        |

Alternatively, you can configure how stdout is dealt with at a global configuration level, using the `nb_output_stderr` configuration value. This can be set to:

- `"show"` (default): show all stderr (unless a `remove-stderr` tag is present)
- `"remove"`: remove all stderr
- `"remove-warn"`: remove all stderr, but log a warning to sphinx if any found
- `"warn"`, `"error"` or `"severe"`: log to sphinx, at a certain level, if any found.

### Group into single streams

Cells may print multiple things to `stdout` (and/or to `stderr`). For example, if a cell prints status updates throughout its execution, each of these is often printed to `stdout`. By default, these outputs may be split across multiple items, and will be rendered as separate “chunks” in your built documentation.

If you’d like each of the outputs in `stdout` to be merged into a single stream for each, use the following configuration (see [Configuration](https://myst-nb.readthedocs.io/en/latest/configuration.html#config-intro)):

``` python
nb_merge_streams = True
```

This will ensure that all `stdout` outputs are merged into a single group; likewise, all `stderr` outputs will be merged into single (separate) group. This also makes cell outputs more deterministic. Normally, slight differences in timing may result in different orders of `stderr` and `stdout` in the cell output, while this setting will sort them properly.

## Markdown

The format of output `text/markdown` can be specified by `render_markdown_format` configuration:

- `commonmark` (default): Restricted to the [CommonMark specification](https://commonmark.org/).
- `gfm`: Restricted to the [GitHub-flavored markdown](https://github.github.com/gfm/).
  - Note, this requires the installation of the [linkify-it-py package](https://pypi.org/project/linkify-it-py)
- `myst`: Uses [the MyST parser](https://myst-parser.readthedocs.io/en/latest/) with the same configuration as the current document.

CommonMark formatting will output basic Markdown syntax:

``` python
from IPython.display import display, Markdown
display(Markdown('**_some_ markdown** and an [a reference](https://example.com)!'))
```

***some* markdown** and an [a reference](https://example.com)!

and even internal images can be rendered!

``` python
display(Markdown('![figure](../_static/logo-wide.svg)'))
```

![figure](https://myst-nb.readthedocs.io/en/latest/_images/logo-wide.svg)

But setting the Markdown format to `myst` will allow for more advanced formatting, such as including internal references, tables, and even other directives, either using:

- `myst_render_markdown_format = "myst"` in the `conf.py` to set globally, or
- `markdown_format` in the cell metadata to set per-cell.

````` md
````{code-cell} ipython3
---
mystnb:
  markdown_format: myst
---
display(Markdown('**_some_ markdown** and an [internal reference](render/output/markdown)!'))
display(Markdown("""
| a | b | c |
|---|---|---|
| 1 | 2 | 3 |
"""))
display(Markdown("""
```{note}
A note admonition!
```
"""))
````
`````

The parsed Markdown is integrated into the wider documentation, and so it is possible, for example, to include internal references:

```` python
display(Markdown('**_some_ markdown** and an [internal reference](render/output/markdown)!'))
display(Markdown("""
| a | b | c |
|---|---|---|
| 1 | 2 | 3 |
"""))
display(Markdown("""
```{note}
A note admonition!
```
"""))
````

***some* markdown** and an [internal reference](#render-output-markdown)!

| a   | b   | c   |
|-----|-----|-----|
| 1   | 2   | 3   |

> [!NOTE]
> A note admonition!
