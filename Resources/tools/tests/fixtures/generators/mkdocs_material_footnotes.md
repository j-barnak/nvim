# Footnotes

## Usage

### Adding footnote references

A footnote reference must be enclosed in square brackets and must start with a caret `^`, directly followed by an arbitrary identifier, which is similar to the standard Markdown link syntax.

**Text with footnote references**

``` text
Lorem ipsum[^1] dolor sit amet, consectetur adipiscing elit.[^2]
```

Lorem ipsum[^1] dolor sit amet, consectetur adipiscing elit.[^2]

### Adding footnote content

The footnote content must be declared with the same identifier as the reference. It can be inserted at an arbitrary position in the document and is always rendered at the bottom of the page. Furthermore, a backlink to the footnote reference is automatically added.

#### on a single line

Short footnotes can be written on the same line:

**Footnote**

``` text
[^1]: Lorem ipsum dolor sit amet, consectetur adipiscing elit.
```

[Jump to footnote](#fn:1)

#### on multiple lines

Paragraphs can be written on the next line and must be indented by four spaces:

**Footnote**

``` text
[^2]:
    Lorem ipsum dolor sit amet, consectetur adipiscing elit. Nulla et euismod
    nulla. Curabitur feugiat, tortor non consequat finibus, justo purus auctor
    massa, nec semper lorem quam in massa.
```

[Jump to footnote](#fn:2)

[^1]: Lorem ipsum dolor sit amet, consectetur adipiscing elit.

[^2]: Lorem ipsum dolor sit amet, consectetur adipiscing elit. Nulla et euismod nulla. Curabitur feugiat, tortor non consequat finibus, justo purus auctor massa, nec semper lorem quam in massa.
