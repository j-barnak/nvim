# Admonitions

In addition to the basic Markdown syntax, we have a special admonitions syntax by wrapping text with a set of 3 colons, followed by a label denoting its type.

Example:

``` md
:::note

Some **content** with _Markdown_ `syntax`. Check [this `api`](#).

:::

:::tip

Some **content** with _Markdown_ `syntax`. Check [this `api`](#).

:::

:::info

Some **content** with _Markdown_ `syntax`. Check [this `api`](#).

:::

:::warning

Some **content** with _Markdown_ `syntax`. Check [this `api`](#).

:::

:::danger

Some **content** with _Markdown_ `syntax`. Check [this `api`](#).

:::
```

> [!NOTE]
> Some **content** with *Markdown* `syntax`. Check [this `api`](#).

> [!TIP]
> Some **content** with *Markdown* `syntax`. Check [this `api`](#).

> [!NOTE]
> Some **content** with *Markdown* `syntax`. Check [this `api`](#).

> [!WARNING]
> Some **content** with *Markdown* `syntax`. Check [this `api`](#).

> [!CAUTION]
> Some **content** with *Markdown* `syntax`. Check [this `api`](#).

## Specifying title

You may also specify an optional title.

``` md
:::note[Your Title **with** some _Markdown_ `syntax`!]

Some **content** with some _Markdown_ `syntax`.

:::
```

> [!NOTE] Your Title with some Markdown syntax!
> Some **content** with some *Markdown* `syntax`.

## Admonitions with MDX

You can use MDX inside admonitions too!

``` jsx
import Tabs from '@theme/Tabs';

import TabItem from '@theme/TabItem';

:::tip[Use tabs in admonitions]

<Tabs>
  <TabItem value="apple" label="Apple">This is an apple 🍎</TabItem>
  <TabItem value="orange" label="Orange">This is an orange 🍊</TabItem>
  <TabItem value="banana" label="Banana">This is a banana 🍌</TabItem>
</Tabs>

:::
```

> [!TIP] Use tabs in admonitions
> **Apple**
>
> This is an apple 🍎
>
> **Orange**
>
> This is an orange 🍊
>
> **Banana**
>
> This is a banana 🍌
