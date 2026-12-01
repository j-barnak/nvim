# What’s New in Python 2.7

**Author:** A.M. Kuchling (amk at amk.ca)

This article explains the new features in Python 2.7. Python 2.7 was released on July 3, 2010.

Numeric handling has been improved in many ways, for both floating-point numbers and for the [`Decimal`](../library/decimal.md#decimal.Decimal) class. There are some useful additions to the standard library, such as a greatly enhanced [`unittest`](../library/unittest.md#module-unittest) module, the [`argparse`](../library/argparse.md#module-argparse) module for parsing command-line options, convenient [`OrderedDict`](../library/collections.md#collections.OrderedDict) and [`Counter`](../library/collections.md#collections.Counter) classes in the [`collections`](../library/collections.md#module-collections) module, and many other improvements.

## PEP 378: Format Specifier for Thousands Separator

To make program output more readable, it can be useful to add separators to large numbers, rendering them as 18,446,744,073,709,551,616 instead of 18446744073709551616.

The fully general solution for doing this is the [`locale`](../library/locale.md#module-locale) module, which can use different separators (“,” in North America, “.” in Europe) and different grouping sizes, but [`locale`](../library/locale.md#module-locale) is complicated to use and unsuitable for multi-threaded applications where different threads are producing output for different locales.

Therefore, a simple comma-grouping mechanism has been added to the mini-language used by the [`str.format()`](../library/stdtypes.md#str.format) method. When formatting a floating-point number, simply include a comma between the width and the precision:

``` python
>>> '{:20,.2f}'.format(18446744073709551616.0)
'18,446,744,073,709,551,616.00'
```

When formatting an integer, include the comma after the width:

``` python
>>> '{:20,d}'.format(18446744073709551616)
'18,446,744,073,709,551,616'
```

This mechanism is not adaptable at all; commas are always used as the separator and the grouping is always into three-digit groups. The comma-formatting mechanism isn’t as general as the [`locale`](../library/locale.md#module-locale) module, but it’s easier to use.

> [!NOTE] See also
> - **[PEP 378](https://www.python.org/dev/peps/pep-0378) - Format Specifier for Thousands Separator**
>
>   PEP written by Raymond Hettinger; implemented by Eric Smith.
