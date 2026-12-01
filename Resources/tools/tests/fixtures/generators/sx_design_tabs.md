# Tabs

**Label1**

Content 1

**Label2**

Content 2

## Tabbed code examples

The `tab-set-code` directive provides a shorthand for synced code examples. You can place any directives in a `tab-set-code` that produce a `literal_block` node with a `language` attribute, for example `code`, `code-block` and `literalinclude`. Tabs will be labelled and synchronised by the `language` attribute (in upper-case).

> **Added in version 0.6.0:** You can also add an [HTML query string](https://en.wikipedia.org/wiki/Query_string) to the end of the page’s URL, to automatically select a tab with a specific code across all tab-sets of the group, for example:
>
> - [`?code=markdown#tabbed-code-examples`](https://sphinx-design.readthedocs.io/en/latest/tabs.html?code=markdown#tabbed-code-examples)
> - [`?code=rst#tabbed-code-examples`](https://sphinx-design.readthedocs.io/en/latest/tabs.html?code=rst#tabbed-code-examples)

**Markdown**

````` markdown
````{tab-set-code}

```{literalinclude} ./snippet.py
:language: python
```

```{code-block} javascript
a = 1;
```

````
`````

**RST**

``` rst
.. tab-set-code::

    .. literalinclude:: ./snippet.py
        :language: python

    .. code-block:: javascript

        a = 1;
```
