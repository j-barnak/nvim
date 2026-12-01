# Grids

## Introduction

Grids are based on a 12 column system, which can adapt to the size of the viewing screen.

A `grid` directive can be set with the number of default columns (1 to 12); either a single number for all screen sizes, or four numbers for extra-small (<576px), small (768px), medium (992px) and large screens (>1200px), then child `grid-item` directives should be set for each item.

Note, a single number **fixes** the number of columns for all screen sizes, whereas four numbers allow the layout to adapt responsively to the screen size, as in the example below.

Try re-sizing the screen to see the number of columns change:

A

B

C

D

> **Syntax**
>
> **MARKDOWN**
>
> ``` markdown
> ::::{grid} 1 2 3 4
> :outline:
>
> :::{grid-item}
> A
> :::
> :::{grid-item}
> B
> :::
> :::{grid-item}
> C
> :::
> :::{grid-item}
> D
> :::
> ::::
> ```
>
> **RST**
>
> ``` rst
> .. grid:: 1 2 3 4
>     :outline:
>
>     .. grid-item::
>
>         A
>
>     .. grid-item::
>
>         B
>
>     .. grid-item::
>
>         C
>
>     .. grid-item::
>
>         D
> ```

You can also use the `auto` value for the column width(s), to size columns based on the natural width of their content.

short text content

some longer text content

short text content

## Nesting grids

Grids can be nested in other grids to create complex, adaptive layouts:

> **Item 1.1**
>
> Multi-line
>
> content

> **Item 1.2**
>
> Content

> **Item 2.1**
>
> Content

> **Item 2.2**
>
> Content

> **Item 2.3**
>
> Content

> **Syntax**
>
> **MARKDOWN**
>
> ``` markdown
> ::::::{grid} 1 1 2 2
> :gutter: 1
>
> :::::{grid-item}
>
> ::::{grid} 1 1 1 1
> :gutter: 1
>
> :::{grid-item-card} Item 1.1
>
> Multi-line
>
> content
>
> :::
>
> :::{grid-item-card} Item 1.2
>
> Content
>
> :::
>
> ::::
>
> :::::
>
> :::::{grid-item}
>
> ::::{grid} 1 1 1 1
> :gutter: 1
>
> :::{grid-item-card} Item 2.1
>
> Content
>
> :::
>
> :::{grid-item-card} Item 2.2
>
> Content
>
> :::
>
> :::{grid-item-card} Item 2.3
>
> Content
>
> :::
>
> ::::
>
> :::::
>
> ::::::
> ```
>
> **RST**
>
> ``` rst
> .. grid:: 1 1 2 2
>     :gutter: 1
>
>     .. grid-item::
>
>         .. grid:: 1 1 1 1
>             :gutter: 1
>
>             .. grid-item-card:: Item 1.1
>
>                 Multi-line
>
>                 content
>
>             .. grid-item-card:: Item 1.2
>
>                 Content
>
>     .. grid-item::
>
>         .. grid:: 1 1 1 1
>             :gutter: 1
>
>             .. grid-item-card:: Item 2.1
>
>                 Content
>
>             .. grid-item-card:: Item 2.2
>
>                 Content
>
>             .. grid-item-card:: Item 2.3
>
>                 Content
> ```

See the [Bootstrap Grid system](https://getbootstrap.com/docs/5.0/layout/grid/) for further details.
