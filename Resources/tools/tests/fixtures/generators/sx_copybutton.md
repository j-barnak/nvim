# Sphinx-copybutton

[![Documentation](https://readthedocs.org/projects/sphinx-copybutton/badge/?version=latest)](https://sphinx-copybutton.readthedocs.io/en/latest/?badge=latest) [![PyPi page](https://img.shields.io/pypi/v/sphinx-copybutton.svg)](https://pypi.org/project/sphinx_copybutton) [![Conda Version](https://img.shields.io/conda/vn/conda-forge/sphinx-copybutton.svg)](https://anaconda.org/conda-forge/sphinx-copybutton)

Sphinx-copybutton does one thing: add a little “copy” button to the right of your code blocks. That’s it! It is a lightweight wrapper around the excellent (and also lightweight) Javascript library [ClipboardJS](https://clipboardjs.com/).

**Here’s an example**

![Copy Button Demo](https://user-images.githubusercontent.com/1839645/150200219-73663c59-08fd-4185-b157-62f3769c02ac.gif)

And here’s a code block, note the copy button to the right!

``` bash
copy me!
```

If the code block overlaps to the right of the text area, you can just click the button to get the whole thing.

``` bash
123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789123456789
```

You can configure `sphinx-copybutton` to detect *input prompts* in code cells, and then both remove these prompts before copying, as well as skip lines that *don’t* start with prompts (in case they are output lines).

For example, this site has been configured to strip Python prompts (“>>> “) and output lines. Try copy-pasting the code block below.

``` python
>>> a = 2
>>> print(a)
2
>>>
>>> b = 'wow'
>>> print(b)
wow
```

## Install

You can install `sphinx-copybutton` with `pip`:

``` bash
pip install sphinx-copybutton
```

Or with `conda` via `conda-forge`:

``` bash
conda install -c conda-forge sphinx-copybutton
```

[Here’s a link to the sphinx-copybutton GitHub repository](https://github.com/ExecutableBookProject/sphinx-copybutton).

## Use

In your `conf.py` configuration file, add `sphinx_copybutton` to your extensions list. E.g.:

``` python
extensions = [
    ...
    'sphinx_copybutton'
    ...
]
```

When you build your site, your code blocks should now have little copy buttons to their right. Clicking the button will copy the code inside!

See [Use and customize](https://sphinx-copybutton.readthedocs.io/en/latest/use.html) for more information about how to use `sphinx-copybutton`.

- [Use and customize](https://sphinx-copybutton.readthedocs.io/en/latest/use.html)
  - [Automatic exclusion of prompts from the copies](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#automatic-exclusion-of-prompts-from-the-copies)
  - [Strip and configure input prompts for code cells](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#strip-and-configure-input-prompts-for-code-cells)
  - [Keep *empty* lines](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#keep-empty-lines)
  - [Multi-line snippets](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#multi-line-snippets)
  - [Change the copy button image](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#change-the-copy-button-image)
  - [Add or remove copy buttons to any element with a CSS selector](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#add-or-remove-copy-buttons-to-any-element-with-a-css-selector)
  - [Modify the copy button’s style with CSS](https://sphinx-copybutton.readthedocs.io/en/latest/use.html#modify-the-copy-button-s-style-with-css)
- [Contribute](https://sphinx-copybutton.readthedocs.io/en/latest/contribute/index.html)
  - [code style](https://sphinx-copybutton.readthedocs.io/en/latest/contribute/index.html#code-style)
  - [JavaScript unit testing](https://sphinx-copybutton.readthedocs.io/en/latest/contribute/index.html#javascript-unit-testing)
  - [Documentation builds](https://sphinx-copybutton.readthedocs.io/en/latest/contribute/index.html#documentation-builds)
- [Reference examples](https://sphinx-copybutton.readthedocs.io/en/latest/reference/example.html)
  - [Code Cells](https://sphinx-copybutton.readthedocs.io/en/latest/reference/example.html#code-cells)
  - [Tables](https://sphinx-copybutton.readthedocs.io/en/latest/reference/example.html#tables)
  - [MyST Notebook Cells](https://sphinx-copybutton.readthedocs.io/en/latest/reference/example.html#myst-notebook-cells)
  - [Rough edges](https://sphinx-copybutton.readthedocs.io/en/latest/reference/example.html#rough-edges)
- [Changelog](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html)
  - [v0.5.2 - 2022-11-15](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#v0-5-2-2022-11-15)
  - [v0.5.1 - 2022-11-15](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#v0-5-1-2022-11-15)
  - [0.5.0 - 2022-02-05](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#id1)
  - [0.4.0 - 2021-07-03](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#id2)
  - [0.3.2 - 2021-06-11](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#id4)
  - [0.3.1 - 2020-11-02](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#id6)
  - [0.3.0 - 2020-07-25](https://sphinx-copybutton.readthedocs.io/en/latest/changelog.html#id7)

## Inspiration

The UI and design elements of `sphinx-copybutton` are heavily inspired by [GitHub’s design choices](https://primer.style). The icon we use is from [Tabler’s icons set](https://tablericons.com/).
