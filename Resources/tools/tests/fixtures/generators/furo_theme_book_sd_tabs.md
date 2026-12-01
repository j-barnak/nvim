# Tabs

Tabs organize and allow navigation between groups of content that are related and at the same level of hierarchy. Each tab should contain content that is distinct from other tabs in a set.

**Label1**

Content 1

**Label2**

Content 2

See the [Material Design](https://material.io/components/tabs) description for further details.

## Tabbed code examples

The `tab-set-code` directive provides a shorthand for synced code examples. You can place any directives in a `tab-set-code` that produce a `literal_block` node with a `language` attribute, for example `code`, `code-block` and `literalinclude`. Tabs will be labelled and synchronised by the `language` attribute (in upper-case).

> **Added in version 0.6.0:** You can also add an [HTML query string](https://en.wikipedia.org/wiki/Query_string) to the end of the page’s URL, to automatically select a tab with a specific code across all tab-sets of the group, for example:
>
> - [`?code=markdown#tabbed-code-examples`](https://sphinx-design.readthedocs.io/en/sbt-theme/tabs.html?code=markdown#tabbed-code-examples)
> - [`?code=rst#tabbed-code-examples`](https://sphinx-design.readthedocs.io/en/sbt-theme/tabs.html?code=rst#tabbed-code-examples)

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

## `tab-set` options

- **orientation**

  `horizontal` (default) or `vertical`, see [Vertical Tabs](#tabs-vertical).

- **sync-group**

  A group name for synchronised tab sets (default `tab`).

- **class**

  Additional CSS classes for the container element.

## `tab-item` options

- **selected**

  a flag indicating whether the tab should be selected by default.

- **sync**

  A key that is used to sync the selected tab across multiple tab-sets.

- **name**

  Set a reference-able name for the dropdown container.

- **class-container**

  Additional CSS classes for the container element.

- **class-label**

  Additional CSS classes for the label element.

- **class-content**

  Additional CSS classes for the content element.
