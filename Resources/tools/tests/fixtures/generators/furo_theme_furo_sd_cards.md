# Cards

Cards contain content and actions about a single subject. A card is a flexible and extensible content container, it can be formatted with components including headers and footers, titles and images.

> **Card Title**
>
> Card content

See the [Material Design](https://material.io/components/cards) and [Bootstrap card](https://getbootstrap.com/docs/5.0/layout/grid/) descriptions for further details.

> **Syntax**
>
> **MARKDOWN**
>
> ``` markdown
> :::{card} Card Title
>
> Card content
> :::
> ```
>
> **RST**
>
> ``` rst
> .. card:: Card Title
>
>     Card content
> ```

## Card headers and footers

Add a header and/or footer to a card with the `card-header` and `card-footer` directives. They always render in their slots — the header at the top and the footer at the bottom of the card — regardless of where they appear within the card body (the recommended order is header, then body, then footer):

> Header
>
> **Card Title**
>
> Card content
>
> Footer

## Clickable cards

Using the `link` and `link-type` options, you can turn an entire card into a clickable link. Try hovering over then clicking on the cards below:

> **[Clickable Card (external)](https://example.com)**
>
> The entire card can be clicked to navigate to `https://example.com`.

> **[Clickable Card (external, new tab)](https://example.com)**
>
> The entire card can be clicked to open `https://example.com` in a new tab.

> **[Clickable Card (internal)](#cards-clickable)**
>
> The entire card can be clicked to navigate to the `cards-clickable` reference target.

The **external link** created above is equivalent to using `<https://example.com>` ([https://example.com](https://example.com)), or if the `link-alt` option is provided, `[alt text](https://example.com)` ([alt text](https://example.com)).

The **internal link** created above is equivalent to using `` {ref}`cards-clickable` `` ([Clickable cards](#cards-clickable)), or if the `link-alt` option is provided, `` {ref}`alt text <cards-clickable>` `` ([alt text](#cards-clickable)).
