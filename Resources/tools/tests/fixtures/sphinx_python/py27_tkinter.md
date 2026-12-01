# 24.1. `Tkinter` — Python interface to Tcl/Tk

The [`Tkinter`](#module-Tkinter) module (“Tk interface”) is the standard Python interface to the Tk GUI toolkit. Both Tk and [`Tkinter`](#module-Tkinter) are available on most Unix platforms, as well as on Windows systems. (Tk itself is not part of Python; it is maintained at ActiveState.)

## 24.1.1. Tkinter Modules

Most of the time, the [`Tkinter`](#module-Tkinter) module is all you really need, but a number of additional modules are available as well. The Tk interface is located in a binary module named `_tkinter`. This module contains the low-level interface to Tk, and should never be used directly by application programmers. It is usually a shared library (or DLL), but might in some cases be statically linked with the Python interpreter.

In addition to the Tk interface module, [`Tkinter`](#module-Tkinter) includes a number of Python modules. The two most important modules are the [`Tkinter`](#module-Tkinter) module itself, and a module called `Tkconstants`. The former automatically imports the latter, so to use Tkinter, all you need to do is to import one module:

### `class Tkinter.Tk(screenName=None, baseName=None, className='Tk', useTk=1)`

The [`Tk`](#Tkinter.Tk) class is instantiated without arguments. This creates a toplevel widget of Tk which usually is the main window of an application. Each instance has its own associated Tcl interpreter.

> **Changed in version 2.4:** The *useTk* parameter was added.

Other modules that provide Tk support include:

- **[`ScrolledText`](scrolledtext.md#module-ScrolledText)**

  Text widget with a vertical scroll bar built in.

- **`tkColorChooser`**

  Dialog to let the user choose a color.

- **`tkCommonDialog`**

  Base class for the dialogs defined in the other modules listed here.

- **`tkFileDialog`**

  Common dialogs to allow the user to specify a file to open or save.

- **`tkFont`**

  Utilities to help work with fonts.

- **`tkMessageBox`**

  Access to standard Tk dialog boxes.

- **`tkSimpleDialog`**

  Basic dialogs and convenience functions.

- **`Tkdnd`**

  Drag-and-drop support for [`Tkinter`](#module-Tkinter). This is experimental and should become deprecated when it is replaced with the Tk DND.

- **[`turtle`](turtle.md#module-turtle)**

  Turtle graphics in a Tk window.

## 24.1.6. Handy Reference

### 24.1.6.1. Setting Options

Options control things like the color and border width of a widget. Options can be set in three ways:

- **At object creation time, using keyword arguments**

  ``` python
  fred = Button(self, fg = "red", bg = "blue")
  ```

- **After object creation, treating the option name like a dictionary index**

  ``` python
  fred["fg"] = "red"
  fred["bg"] = "blue"
  ```

- **Use the config() method to update multiple attrs subsequent to object creation**

  ``` python
  fred.config(fg = "red", bg = "blue")
  ```

| Index | Meaning                          | Example    |
|-------|----------------------------------|------------|
| 0     | option name                      | `'relief'` |
| 1     | option name for database lookup  | `'relief'` |
| 2     | option class for database lookup | `'Relief'` |
| 3     | default value                    | `'raised'` |
| 4     | current value                    | `'groove'` |

``` python
>>> print fred.config()
{'relief': ('relief', 'relief', 'Relief', 'raised', 'groove')}
```
