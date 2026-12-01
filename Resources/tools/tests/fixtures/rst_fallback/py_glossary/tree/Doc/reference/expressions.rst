
.. _expressions:

***********
Expressions
***********

.. index:: expression, BNF

This chapter explains the meaning of the elements of expressions in Python.

**Syntax Notes:** In this and the following chapters,
:ref:`grammar notation <notation>` will be used to describe syntax,
not lexical analysis.

When (one alternative of) a syntax rule has the form:

.. productionlist:: python-grammar
   name: othername

and no semantics are given, the semantics of this form of ``name`` are the same
as for ``othername``.


.. _conversions:

Arithmetic conversions
======================

.. index:: pair: arithmetic; conversion

When a description of an arithmetic operator below uses the phrase "the numeric
arguments are converted to a common real type", this means that the operator
implementation for built-in numeric types works as described in the
:ref:`Numeric Types <stdtypes-mixed-arithmetic>` section of the standard
library documentation.

Some additional rules apply for certain operators and non-numeric operands
(for example, a string as a left argument to the ``%`` operator).
Extensions must define their own conversion behavior.


.. _atoms:

Atoms
=====

.. index:: atom

Atoms are the most basic elements of expressions.
The simplest atoms are :ref:`builtin constants <atom-singletons>`,
:ref:`names <identifiers>` and :ref:`literals <atom-literals>`.
More complex atoms are enclosed in paired delimiters:

- ``()`` (parentheses): :ref:`groups <parenthesized>`,
  :ref:`tuple displays <tuple-display>`,
  :ref:`yield atoms <yieldexpr>`, and
  :ref:`generator expressions <genexpr>`;
- ``[]`` (square brackets): :ref:`list displays <lists>`;
- ``{}`` (curly braces): :ref:`dictionary <dict>` and :ref:`set <set>` displays.
