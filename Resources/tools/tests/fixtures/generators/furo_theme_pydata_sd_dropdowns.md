# Dropdowns

Dropdowns can be used to toggle, usually *non-essential*, content and show it only when a user clicks on the header panel.

The dropdown can have a title, as the directive argument, and the `open` option can be used to initialise the dropdown in the open state.

> Dropdown content

> **Dropdown title**
>
> Dropdown content

> **Open dropdown**
>
> Dropdown content

> **Syntax**
>
> **MARKDOWN**
>
> ``` markdown
> :::{dropdown}
> Dropdown content
> :::
>
> :::{dropdown} Dropdown title
> Dropdown content
> :::
>
> :::{dropdown} Open dropdown
> :open:
>
> Dropdown content
> :::
> ```
>
> **RST**
>
> ``` rst
> .. dropdown::
>
>     Dropdown content
>
> .. dropdown:: Dropdown title
>
>     Dropdown content
>
> .. dropdown:: Open dropdown
>     :open:
>
>     Dropdown content
> ```

## More examples

> **Dropdown with icon**
>
> Dropdown content

> **Dropdown with icon and very long title, *lorem ipsum dolor sit amet, consectetur adipiscing elit. Donec auctor, nunc nec fermentum ultricies, nunc sapien ultricies nunc, nec ultricies sapien sapien nec sapien***
>
> Dropdown content

> **Using option `:chevron: down-up`**
>
> Dropdown content
