.. _time-complexity:

===============================================
Time complexity of operations on built-in types
===============================================

This page documents the time complexity of various operations on built-in types
in CPython. Other Python implementations may have different performance
characteristics. Additionally, the listed costs assume exact built-in types, as
instances of subclasses may have different costs.

We use |big O notation|_ to describe how the running time of an operation grows
with the size of its inputs. Unless stated otherwise, *n* denotes the number of
elements currently in the container, and *k* is the value of a numeric
parameter, such as an index or a repeat count.

.. |big O notation| replace:: Big *O* notation
.. _big O notation: https://en.wikipedia.org/wiki/Big_O_notation


:class:`!list`
==============

Lists are mutable sequences; for more detail on the implementation see
:ref:`how-are-lists-implemented`. The largest costs come from growing beyond the
current allocation size (because everything must move), or from inserting or
deleting somewhere near the beginning (because everything after that must move).
If you need to add or remove at both ends, consider using a
:class:`collections.deque` instead.

.. list-table::
   :header-rows: 1

   * - Operation
     - Complexity
   * - Copy (``l.copy()``)
     - *O*\ (*n*)
   * - Append (``l.append(x)``) [1]_
     - *O*\ (1)
   * - Pop (``l.pop(k)``) [1]_ [2]_
     - *O*\ (*n* - *k*)
   * - Insert (``l.insert(k, x)``) [1]_ [2]_
     - *O*\ (*n* - *k*)
   * - Get item (``l[k]``)
     - *O*\ (1)
   * - Set item (``l[k] = x``)
     - *O*\ (1)
   * - Delete item (``del l[k]``) [2]_
     - *O*\ (*n* - *k*)
   * - Iteration
     - *O*\ (*n*)
   * - Get slice (``l[i:j]``)
     - *O*\ (*j* - *i*)
   * - Set slice (``l[i:j] = t``) [1]_
     - *O*\ (*j* - *i*) if len(*t*) == *j* - *i*,
       otherwise *O*\ (*n* - *i* + len(*t*))
   * - Delete slice (``del l[i:j]``)
     - *O*\ (*n* - *i*)
   * - Extend (``l.extend(t)``) [1]_ [3]_
     - *O*\ (len(*t*))
