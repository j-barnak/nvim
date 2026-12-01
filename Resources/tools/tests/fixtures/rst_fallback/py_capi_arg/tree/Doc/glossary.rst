.. _glossary:

********
Glossary
********

.. if you add new entries, keep the alphabetical sorting!

.. glossary::

   ``>>>``
      The default Python prompt of the :term:`interactive` shell.  Often
      seen for code examples which can be executed interactively in the
      interpreter.

   ``...``
      Can refer to:

      * The default Python prompt of the :term:`interactive` shell when entering the
        code for an indented code block, when within a pair of matching left and
        right delimiters (parentheses, square brackets, curly braces or triple
        quotes), or after specifying a decorator.

      .. index:: single: ...; ellipsis literal

      * The three dots form of the :ref:`Ellipsis <bltin-ellipsis-object>` object.

   abstract base class
      Abstract base classes complement :term:`duck-typing` by
      providing a way to define interfaces when other techniques like
      :func:`hasattr` would be clumsy or subtly wrong (for example with
      :ref:`magic methods <special-lookup>`).  ABCs introduce virtual
      subclasses, which are classes that don't inherit from a class but are
      still recognized by :func:`isinstance` and :func:`issubclass`; see the
      :mod:`abc` module documentation.  Python comes with many built-in ABCs for
      data structures (in the :mod:`collections.abc` module), numbers (in the
      :mod:`numbers` module), streams (in the :mod:`io` module), import finders
      and loaders (in the :mod:`importlib.abc` module).  You can create your own
      ABCs with the :mod:`abc` module.

   annotate function
      A callable that can be called to retrieve the :term:`annotations <annotation>` of
      an object. Annotate functions are usually :term:`functions <function>`,
      automatically generated as the :attr:`~object.__annotate__` attribute of functions,
      classes, and modules. Annotate functions are a subset of
      :term:`evaluate functions <evaluate function>`.

   annotation
      A label associated with a variable, a class
      attribute or a function parameter or return value,
      used by convention as a :term:`type hint`.

      Annotations of local variables cannot be accessed at runtime, but
      annotations of global variables, class attributes, and functions
      can be retrieved by calling :func:`annotationlib.get_annotations`
      on modules, classes, and functions, respectively.

      See :term:`variable annotation`, :term:`function annotation`, :pep:`484`,
      :pep:`526`, and :pep:`649`, which describe this functionality.
      Also see :ref:`annotations-howto`
