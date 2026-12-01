# `argparse` — Parser for command-line options, arguments and subcommands

> **Added in version 3.2.**

**Source code:** [Lib/argparse.py](https://github.com/python/cpython/tree/3.15/Lib/argparse.py)

> [!NOTE]
> While `argparse` is the default recommended standard library module for implementing basic command line applications, authors with more exacting requirements for exactly how their command line applications behave may find it doesn’t provide the necessary level of control. Refer to [Choosing an argument parsing library](optparse.md#choosing-an-argument-parser) for alternatives to consider when `argparse` doesn’t support behaviors that the application requires (such as entirely disabling support for interspersed options and positional arguments, or accepting option parameter values that start with `-` even when they correspond to another defined option).

------------------------------------------------------------------------

> **Tutorial**
> This page contains the API reference information. For a more gentle introduction to Python command-line parsing, have a look at the [argparse tutorial](../howto/argparse.md#argparse-tutorial).

The `argparse` module makes it easy to write user-friendly command-line interfaces. The program defines what arguments it requires, and `argparse` will figure out how to parse those out of [`sys.argv`](sys.md#sys.argv). The `argparse` module also automatically generates help and usage messages. The module will also issue errors when users give the program invalid arguments.

## The add_argument() method

### `ArgumentParser.add_argument(name or flags..., *[, action][, nargs][, const][, default][, type][, choices][, required][, help][, metavar][, dest][, deprecated])`

Define how a single command-line argument should be parsed. Each parameter has its own more detailed description below, but in short they are:

- [name or flags](#name-or-flags) - Either a name or a list of option strings, e.g. `'foo'` or `'-f', '--foo'`.
- [action](#action) - The basic type of action to be taken when this argument is encountered at the command line.
- [nargs](#nargs) - The number of command-line arguments that should be consumed.
- [const](#const) - A constant value required by some [action](#action) and [nargs](#nargs) selections.
- [default](#default) - The value produced if the argument is absent from the command line and if it is absent from the namespace object.
- [type](#type) - The type to which the command-line argument should be converted.
- [choices](#choices) - A sequence of the allowable values for the argument.
- [required](#required) - Whether or not the command-line option may be omitted (optionals only).
- [help](#help) - A brief description of what the argument does.
- [metavar](#metavar) - A name for the argument in usage messages.
- [dest](#dest) - The name of the attribute to be added to the object returned by [`parse_args()`](#argparse.ArgumentParser.parse_args).
- [deprecated](#deprecated) - Whether or not use of the argument is deprecated.

The method returns an [`Action`](#argparse.Action) object representing the argument.

### `action`

[`ArgumentParser`](#argparse.ArgumentParser) objects associate command-line arguments with actions. These actions can do just about anything with the command-line arguments associated with them, though most actions simply add an attribute to the object returned by [`parse_args()`](#argparse.ArgumentParser.parse_args). The `action` keyword argument specifies how the command-line arguments should be handled. The supplied actions are:

- `'store'` - This just stores the argument’s value. This is the default action.

- `'store_const'` - This stores the value specified by the [const](#const) keyword argument; note that the [const](#const) keyword argument defaults to `None`. The `'store_const'` action is most commonly used with optional arguments that specify some sort of flag. For example:

  ``` python
  >>> parser = argparse.ArgumentParser()
  >>> parser.add_argument('--foo', action='store_const', const=42)
  >>> parser.parse_args(['--foo'])
  Namespace(foo=42)
  ```

- `'store_true'` and `'store_false'` - These are special cases of `'store_const'` that respectively store the values `True` and `False` with default values of `False` and `True`:

  ``` python
  >>> parser = argparse.ArgumentParser()
  >>> parser.add_argument('--foo', action='store_true')
  >>> parser.add_argument('--bar', action='store_false')
  >>> parser.add_argument('--baz', action='store_false')
  >>> parser.parse_args('--foo --bar'.split())
  Namespace(foo=True, bar=False, baz=True)
  ```

  These defaults apply when the options are absent. They can be overridden by [default](#default) or [argument_default](#argument-default).
