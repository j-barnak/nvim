# Content tabs

### Grouping other content

When a content tab contains more than one code block, it is rendered with horizontal spacing. Vertical spacing is never added, but can be achieved by nesting tabs in other blocks:

**Content tabs**

``` text
=== "Unordered list"

    * Sed sagittis eleifend rutrum
    * Donec vitae suscipit est
    * Nulla tempor lobortis orci

=== "Ordered list"

    1. Sed sagittis eleifend rutrum
    2. Donec vitae suscipit est
    3. Nulla tempor lobortis orci
```

**Unordered list**

- Sed sagittis eleifend rutrum
- Donec vitae suscipit est
- Nulla tempor lobortis orci

**Ordered list**

1.  Sed sagittis eleifend rutrum
2.  Donec vitae suscipit est
3.  Nulla tempor lobortis orci

### Embedded content

When [SuperFences](https://squidfunk.github.io/mkdocs-material/setup/extensions/python-markdown-extensions/#superfences) is enabled, content tabs can contain arbitrary nested content, including further content tabs, and can be nested in other blocks like [admonitions](https://squidfunk.github.io/mkdocs-material/reference/admonitions/) or blockquotes:

**Content tabs in admonition**

```` text
!!! example

    === "Unordered List"

        ``` markdown
        * Sed sagittis eleifend rutrum
        * Donec vitae suscipit est
        * Nulla tempor lobortis orci
        ```

    === "Ordered List"

        ``` markdown
        1. Sed sagittis eleifend rutrum
        2. Donec vitae suscipit est
        3. Nulla tempor lobortis orci
        ```
````

> [!NOTE] Example
> **Unordered List**
>
> ``` markdown
> * Sed sagittis eleifend rutrum
> * Donec vitae suscipit est
> * Nulla tempor lobortis orci
> ```
>
> **Ordered List**
>
> ``` markdown
> 1. Sed sagittis eleifend rutrum
> 2. Donec vitae suscipit est
> 3. Nulla tempor lobortis orci
> ```
