# What’s new in Python 3.15

**Editor:** Hugo van Kemenade

This article explains the new features in Python 3.15, compared to 3.14. Python 3.15 was released on 9 October 2026. For full details, see the [changelog](changelog.md#changelog).

> [!NOTE] See also
> [**PEP 790**](https://peps.python.org/pep-0790/) – Python 3.15 release schedule

## Default interactive shell

- Tab completions are now colored by object kind, based on [fancycompleter](https://pypi.org/project/fancycompleter/). Set [`PYTHON_BASIC_COMPLETER`](../using/cmdline.md#envvar-PYTHON_BASIC_COMPLETER) to fall back to [`rlcompleter`](../library/rlcompleter.md#module-rlcompleter). Color can also be controlled by [environment variables](../using/cmdline.md#using-on-controlling-color). (Contributed by Antonio Cuni and Pablo Galindo in [gh-130472](https://github.com/python/cpython/issues/130472).)
- Tab completion now suggests module attributes in `from ... import` statements. Attributes can only be suggested once the module is imported, so [stdlib](../glossary.md#term-stdlib) modules are imported automatically, while for other modules the completer offers to import them when `Tab` is pressed a second time. (Contributed by Loïc Simon and Pablo Galindo in [gh-140870](https://github.com/python/cpython/issues/140870).)

## New modules

### math.integer

This module provides access to the mathematical functions for integer arguments ([**PEP 791**](https://peps.python.org/pep-0791/)). (Contributed by Serhiy Storchaka in [gh-81313](https://github.com/python/cpython/issues/81313).)

## Notable changes in 3.15.2

### importlib

- Threads that simultaneously perform first-time `import package.submodule` imports no longer risk a deadlock or spurious import errors, a regression introduced in 3.15.0 by the fix for [gh-83065](https://github.com/python/cpython/issues/83065). A package’s import lock is now released as soon as its `__init__` returns. [`importlib.import_module()`](../library/importlib.md#importlib.import_module) now returns the partially initialized module in a circular import split across threads, as the [`import`](../reference/simple_stmts.md#import) statement already did, instead of raising `_DeadlockError`. (Contributed by Gregory P. Smith in [gh-159963](https://github.com/python/cpython/issues/159963).)

### ssl

- The [`ssl`](../library/ssl.md#module-ssl) module now rejects TLS certificate chains that contain one of a set of compromised eMudhra intermediate CA certificates. The affected certificates are identified by their public key, so cross-signed copies that reuse the same key are blocked as well. It is a defense-in-depth backstop that applies even when an application supplies its own root CA bundle, and regardless of whether the platform trust store has removed trust. (Contributed by Christian Heimes in [gh-160040](https://github.com/python/cpython/issues/160040) for [**CVE 2026-115557**](https://www.cve.org/CVERecord?id=CVE-2026-115557).)
