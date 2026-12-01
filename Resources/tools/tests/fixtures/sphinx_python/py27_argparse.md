# 15.4. `argparse` — Parser for command-line options, arguments and sub-commands

> **New in version 2.7.**

**Source code:** [Lib/argparse.py](https://github.com/python/cpython/tree/2.7/Lib/argparse.py)

------------------------------------------------------------------------

> **Tutorial**
> This page contains the API reference information. For a more gentle introduction to Python command-line parsing, have a look at the [argparse tutorial](../howto/argparse.md#id1).

The [`argparse`](#module-argparse) module makes it easy to write user-friendly command-line interfaces. The program defines what arguments it requires, and [`argparse`](#module-argparse) will figure out how to parse those out of [`sys.argv`](sys.md#sys.argv). The [`argparse`](#module-argparse) module also automatically generates help and usage messages and issues errors when users give the program invalid arguments.

## 15.4.3. The add_argument() method

### `ArgumentParser.add_argument(name or flags...[, action][, nargs][, const][, default][, type][, choices][, required][, help][, metavar][, dest])`

Define how a single command-line argument should be parsed. Each parameter has its own more detailed description below, but in short they are:

- [name or flags](#name-or-flags) - Either a name or a list of option strings, e.g. `foo` or `-f, --foo`.
- [action](#action) - The basic type of action to be taken when this argument is encountered at the command line.
- [nargs](#nargs) - The number of command-line arguments that should be consumed.
- [const](#const) - A constant value required by some [action](#action) and [nargs](#nargs) selections.
- [default](#default) - The value produced if the argument is absent from the command line.
- [type](#type) - The type to which the command-line argument should be converted.
- [choices](#choices) - A container of the allowable values for the argument.
- [required](#required) - Whether or not the command-line option may be omitted (optionals only).
- [help](#help) - A brief description of what the argument does.
- [metavar](#metavar) - A name for the argument in usage messages.
- [dest](#dest) - The name of the attribute to be added to the object returned by [`parse_args()`](#argparse.ArgumentParser.parse_args).

### 15.4.3.2. action

[`ArgumentParser`](#argparse.ArgumentParser) objects associate command-line arguments with actions. These actions can do just about anything with the command-line arguments associated with them, though most actions simply add an attribute to the object returned by [`parse_args()`](#argparse.ArgumentParser.parse_args). The `action` keyword argument specifies how the command-line arguments should be handled. The supplied actions are:

- `'store'` - This just stores the argument’s value. This is the default action. For example:

  ``` python
  >>> parser = argparse.ArgumentParser()
  >>> parser.add_argument('--foo')
  >>> parser.parse_args('--foo 1'.split())
  Namespace(foo='1')
  ```

- `'store_const'` - This stores the value specified by the [const](#const) keyword argument. The `'store_const'` action is most commonly used with optional arguments that specify some sort of flag. For example:

  ``` python
  >>> parser = argparse.ArgumentParser()
  >>> parser.add_argument('--foo', action='store_const', const=42)
  >>> parser.parse_args(['--foo'])
  Namespace(foo=42)
  ```

- `'store_true'` and `'store_false'` - These are special cases of `'store_const'` using for storing the values `True` and `False` respectively. In addition, they create default values of `False` and `True` respectively. For example:

  ``` python
  >>> parser = argparse.ArgumentParser()
  >>> parser.add_argument('--foo', action='store_true')
  >>> parser.add_argument('--bar', action='store_false')
  >>> parser.add_argument('--baz', action='store_false')
  >>> parser.parse_args('--foo --bar'.split())
  Namespace(bar=False, baz=True, foo=True)
  ```
