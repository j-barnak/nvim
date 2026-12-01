# `sphinx.ext.inheritance_diagram` – Include inheritance diagrams

> **Added in version 0.6.**

This extension allows you to include inheritance diagrams, rendered via the [`Graphviz extension`](https://www.sphinx-doc.org/en/master/usage/extensions/graphviz.html#module-sphinx.ext.graphviz).

It adds this directive:

## `.. inheritance-diagram::`

This directive has one or more arguments, each giving a module or class name. Class names can be unqualified; in that case they are taken to exist in the currently described module (see [`py:module`](https://www.sphinx-doc.org/en/master/usage/domains/python.html#directive-py-module)).

For each given class, and each class in each given module, the base classes are determined. Then, from all classes and their base classes, a graph is generated which is then rendered via the graphviz extension to a directed graph.

This directive supports an option called `parts` that, if given, must be an integer, advising the directive to keep that many dot-separated parts in the displayed names (from right to left). For example, `parts=1` will only display class names, without the names of the modules that contain them.

> **Changed in version 2.0:** The value of for `parts` can also be negative, indicating how many parts to drop from the left. For example, if all your class names start with `lib.`, you can give `:parts: -1` to remove that prefix from the displayed node names.

The directive also supports a `private-bases` flag option; if given, private base classes (those whose name starts with `_`) will be included.

You can use `caption` option to give a caption to the diagram.

> **Changed in version 1.1:** Added `private-bases` option; previously, all bases were always included.

> **Changed in version 1.5:** Added `caption` option

It also supports a `top-classes` option which requires one or more class names separated by comma. If specified inheritance traversal will stop at the specified class names. Given the following Python module:

``` rst
"""
       A
      / \
     B   C
    / \ / \
   E   D   F
"""

class A:
    pass

class B(A):
    pass

class C(A):
    pass

class D(B, C):
    pass

class E(B):
    pass

class F(C):
    pass
```

If you have specified a module in the inheritance diagram like this:

``` rst
.. inheritance-diagram:: dummy.test
   :top-classes: dummy.test.B, dummy.test.C
```

any base classes which are ancestors to `top-classes` and are also defined in the same module will be rendered as stand alone nodes. In this example class A will be rendered as stand alone node in the graph. This is a known issue due to how this extension works internally.

If you don’t want class A (or any other ancestors) to be visible then specify only the classes you would like to generate the diagram for like this:

``` rst
.. inheritance-diagram:: dummy.test.D dummy.test.E dummy.test.F
   :top-classes: dummy.test.B, dummy.test.C
```

> **Changed in version 1.7:** Added `top-classes` option to limit the scope of inheritance graphs.

### `:include-subclasses: (no value)`

> **Added in version 8.2.**

If given, any subclass of the classes will be added to the diagram too.

Given the Python module from above, you can specify your inheritance diagram like this:

``` rst
.. inheritance-diagram:: dummy.test.A
   :include-subclasses:
```

This will include the classes A, B, C, D, E and F in the inheritance diagram but no other classes in the module `dummy.test`.

## Examples

The following are different inheritance diagrams for the internal `InheritanceDiagram` class that implements the directive.

With full names:

``` rst
.. inheritance-diagram:: sphinx.ext.inheritance_diagram.InheritanceDiagram
```

![Inheritance diagram](https://www.sphinx-doc.org/en/master/_images/inheritance-da890d2a33b99fdbbfa01edd1c3f81440120ec53.png)

Showing class names only:

``` rst
.. inheritance-diagram:: sphinx.ext.inheritance_diagram.InheritanceDiagram
   :parts: 1
```

![Inheritance diagram](https://www.sphinx-doc.org/en/master/_images/inheritance-a014b3e35c601d0641890df126db27c181074aed.png)

Stopping the diagram at [`sphinx.util.docutils.SphinxDirective`](https://www.sphinx-doc.org/en/master/extdev/utils.html#sphinx.util.docutils.SphinxDirective) (the highest superclass still part of Sphinx), and dropping the common left-most part (`sphinx`) from all names:

``` rst
.. inheritance-diagram:: sphinx.ext.inheritance_diagram.InheritanceDiagram
   :top-classes: sphinx.util.docutils.SphinxDirective
   :parts: -1
```

![Inheritance diagram](https://www.sphinx-doc.org/en/master/_images/inheritance-db919451f4f8492c66ccf0e8784241ad72311b89.png)

### `class sphinx.ext.inheritance_diagram.InheritanceDiagram`

The internal class that implements the `inheritance-diagram` directive.
