# Diagram gallery

Each example shows its source and the rendered diagram. Both read the same `.mmd` file, so you can copy the source into a `mermaid` directive or fence as-is.

## Flowchart

A flowchart with a frontmatter title.

``` text
---
title: Publishing a page
---
flowchart LR
    Draft[Write a draft] --> Review{Review}
    Review -->|Changes| Draft
    Review -->|Approved| Build[sphinx-build]
    Build --> Publish((Publish))
```

``` mermaid
---
title: Publishing a page
---
flowchart LR
    Draft[Write a draft] --> Review{Review}
    Review -->|Changes| Draft
    Review -->|Approved| Build[sphinx-build]
    Build --> Publish((Publish))
```

## Sequence diagram

``` text
sequenceDiagram
    participant Reader
    participant Browser
    participant Server
    Reader->>Browser: Open page
    Browser->>Server: GET /index.html
    Server-->>Browser: HTML and assets
    Browser->>Browser: Render diagrams
    Browser-->>Reader: Page with diagrams
```

``` mermaid
sequenceDiagram
    participant Reader
    participant Browser
    participant Server
    Reader->>Browser: Open page
    Browser->>Server: GET /index.html
    Server-->>Browser: HTML and assets
    Browser->>Browser: Render diagrams
    Browser-->>Reader: Page with diagrams
```

## Class diagram

``` text
classDiagram
    class Directive {
        +run() list
    }
    class Mermaid {
        +get_mm_code() str
    }
    class MermaidClassDiagram
    Directive <|-- Mermaid
    Mermaid <|-- MermaidClassDiagram
```

``` mermaid
classDiagram
    class Directive {
        +run() list
    }
    class Mermaid {
        +get_mm_code() str
    }
    class MermaidClassDiagram
    Directive <|-- Mermaid
    Mermaid <|-- MermaidClassDiagram
```
