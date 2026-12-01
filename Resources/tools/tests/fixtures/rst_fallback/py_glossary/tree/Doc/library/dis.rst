:mod:`!dis` --- Disassembler for Python bytecode
================================================

.. module:: dis
   :synopsis: Disassembler for Python bytecode.

**Source code:** :source:`Lib/dis.py`

.. testsetup::

   import dis
   def myfunc(alist):
       return len(alist)

--------------

The :mod:`!dis` module supports the analysis of CPython :term:`bytecode` by
disassembling it. The CPython bytecode which this module takes as an input is
defined in the file :file:`Include/opcode.h` and used by the compiler and the
interpreter.

.. impl-detail::

   Bytecode is an implementation detail of the CPython interpreter.  No
   guarantees are made that bytecode will not be added, removed, or changed
   between versions of Python.  Use of this module should not be considered to
   work across Python VMs or Python releases.

   .. versionchanged:: 3.6
      Use 2 bytes for each instruction. Previously the number of bytes varied
      by instruction.

   .. versionchanged:: 3.10
      The argument of jump, exception handling and loop instructions is now
      the instruction offset rather than the byte offset.

   .. versionchanged:: 3.11
      Some instructions are accompanied by one or more inline cache entries,
      which take the form of :opcode:`CACHE` instructions. These instructions
      are hidden by default, but can be shown by passing ``show_caches=True`` to
      any :mod:`!dis` utility. Furthermore, the interpreter now adapts the
      bytecode to specialize it for different runtime conditions. The
      adaptive bytecode can be shown by passing ``adaptive=True``.

   .. versionchanged:: 3.12
      The argument of a jump is the offset of the target instruction relative
      to the instruction that appears immediately after the jump instruction's
      :opcode:`CACHE` entries.

      As a consequence, the presence of the :opcode:`CACHE` instructions is
      transparent for forward jumps but needs to be taken into account when
      reasoning about backward jumps.

   .. versionchanged:: 3.13
      The output shows logical labels rather than instruction offsets
      for jump targets and exception handlers. The ``-O`` command line
      option and the ``show_offsets`` argument were added.

   .. versionchanged:: 3.14
      The :option:`-P <dis --show-positions>` command-line option
