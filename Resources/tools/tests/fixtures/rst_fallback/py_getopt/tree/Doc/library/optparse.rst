:mod:`!optparse` --- Parser for command line options
====================================================

.. module:: optparse
   :synopsis: Command-line option parsing library.

**Source code:** :source:`Lib/optparse.py`

--------------

.. _choosing-an-argument-parser:

Choosing an argument parsing library
------------------------------------

The standard library includes three argument parsing libraries:

* :mod:`getopt`: a module that closely mirrors the procedural C ``getopt`` API.
* :mod:`!optparse`: a declarative replacement for ``getopt`` that
  provides equivalent functionality without requiring each application
  to implement its own procedural option parsing logic.
* :mod:`argparse`: a more opinionated alternative to ``optparse`` that
  provides more functionality by default, at the expense of reduced application
  flexibility in controlling exactly how arguments are processed.

In the absence of more specific argument parsing design constraints, :mod:`argparse`
is the recommended choice for implementing command line applications, as it offers
the highest level of baseline functionality with the least application level code.

:mod:`getopt` is retained almost entirely for backwards compatibility reasons.
However, it also serves a niche use case as a tool for prototyping and testing
command line argument handling in ``getopt``-based C applications.

:mod:`!optparse` should be considered as an alternative to :mod:`argparse` in the
following cases:

* an application is already using :mod:`!optparse` and doesn't want to risk the
  subtle behavioural changes that may arise when migrating to :mod:`argparse`
* the application requires additional control over the way options and
  positional parameters are interleaved on the command line (including
  the ability to disable the interleaving feature completely)
* the application requires additional control over the incremental parsing
  of command line elements (while ``argparse`` does support this, the
  exact way it works in practice is undesirable for some use cases)
* the application requires additional control over the handling of options
  which accept parameter values that may start with ``-`` (such as delegated
  options to be passed to invoked subprocesses)
* the application requires some other command line parameter processing
  behavior which ``argparse`` does not support, but which can be implemented
  in terms of the lower level interface offered by ``optparse``

These considerations also mean that :mod:`!optparse` is likely to provide a
better foundation for library authors writing third party command line
argument processing libraries.

As a concrete example, consider the following two command line argument
parsing configurations, the first using ``optparse``, and the second
using ``argparse``:

.. testcode::
