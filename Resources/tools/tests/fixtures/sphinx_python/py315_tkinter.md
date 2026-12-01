# `tkinter` — Python interface to Tcl/Tk

**Source code:** [Lib/tkinter/\_\_init\_\_.py](https://github.com/python/cpython/tree/3.15/Lib/tkinter/__init__.py)

------------------------------------------------------------------------

> [!NOTE] See also
> - **[TkDocs](https://tkdocs.com/)**
>
>   Extensive tutorial on creating user interfaces with Tkinter. Explains key concepts, and illustrates recommended approaches using the modern API.
>
> - **[Tkinter 8.5 reference: a GUI for Python](https://www.tkdocs.com/shipman/)**
>
>   Reference documentation for Tkinter 8.5 detailing available classes, methods, and options.
>
> Tcl/Tk Resources:
>
> - **[Tk commands](https://www.tcl-lang.org/man/tcl9.0/TkCmd/index.html)**
>
>   Comprehensive reference to each of the underlying Tcl/Tk commands used by Tkinter.
>
> - **[Tcl/Tk Home Page](https://www.tcl.tk)**
>
>   Additional documentation, and links to Tcl/Tk core development.
>
> Books:
>
> - **[Modern Tkinter for Busy Python Developers](https://tkdocs.com/book.html)**
>
>   By Mark Roseman. (ISBN 978-1999149567)
>
> - **[Python GUI programming with Tkinter](https://www.packtpub.com/en-us/product/python-gui-programming-with-tkinter-9781788835886)**
>
>   By Alan D. Moore. (ISBN 978-1788835886)
>
> - **[Programming Python](https://learning-python.com/about-pp4e.html)**
>
>   By Mark Lutz; has excellent coverage of Tkinter. (ISBN 978-0596158101)
>
> - **[Tcl and the Tk Toolkit (2nd edition)](https://www.amazon.com/exec/obidos/ASIN/032133633X)**
>
>   By John Ousterhout, inventor of Tcl/Tk, and Ken Jones; does not cover Tkinter. (ISBN 978-0321336330)

## Tkinter modules

Support for Tkinter is spread across several modules. Most applications will need the main `tkinter` module, as well as the [`tkinter.ttk`](tkinter.ttk.md#module-tkinter.ttk) module, which provides the modern themed widget set and API:

``` python
from tkinter import *
from tkinter import ttk
```

The modules that provide Tk support include:

- **`tkinter`**

  Main Tkinter module.

- **[`tkinter.colorchooser`](tkinter.colorchooser.md#module-tkinter.colorchooser)**

  Dialog to let the user choose a color.

- **[`tkinter.commondialog`](dialog.md#module-tkinter.commondialog)**

  Base class for the dialogs defined in the other modules listed here.

- **[`tkinter.filedialog`](dialog.md#module-tkinter.filedialog)**

  Common dialogs to allow the user to specify a file to open or save.

- **[`tkinter.font`](tkinter.font.md#module-tkinter.font)**

  Utilities to help work with fonts.

- **[`tkinter.messagebox`](tkinter.messagebox.md#module-tkinter.messagebox)**

  Access to standard Tk dialog boxes.

- **[`tkinter.scrolledtext`](tkinter.scrolledtext.md#module-tkinter.scrolledtext)**

  Text widget with a vertical scroll bar built in.

- **[`tkinter.simpledialog`](dialog.md#module-tkinter.simpledialog)**

  Basic dialogs and convenience functions.

- **[`tkinter.ttk`](tkinter.ttk.md#module-tkinter.ttk)**

  Themed widget set introduced in Tk 8.5, providing modern alternatives for many of the classic widgets in the main `tkinter` module.

Additional modules:

- **[`_tkinter`](#module-_tkinter)**

  A binary module that contains the low-level interface to Tcl/Tk. It is automatically imported by the main `tkinter` module, and should never be used directly by application programmers. It is usually a shared library (or DLL), but might in some cases be statically linked with the Python interpreter.

- **[`idlelib`](idle.md#module-idlelib)**

  Python’s Integrated Development and Learning Environment (IDLE). Based on `tkinter`.

- **`tkinter.constants`**

  Symbolic constants that can be used in place of strings when passing various parameters to Tkinter calls. Automatically imported by the main `tkinter` module.

- **[`tkinter.dnd`](tkinter.dnd.md#module-tkinter.dnd)**

  (experimental) Drag-and-drop support for `tkinter`. This will become deprecated when it is replaced with the Tk DND.

- **[`turtle`](turtle.md#module-turtle)**

  Turtle graphics in a Tk window.

## Handy reference

### Setting options

Options control things like the color and border width of a widget. Options can be set in three ways:

- **At object creation time, using keyword arguments**

  ``` python
  fred = Button(self, fg="red", bg="blue")
  ```

- **After object creation, treating the option name like a dictionary index**

  ``` python
  fred["fg"] = "red"
  fred["bg"] = "blue"
  ```

- **Use the config() method to update multiple attrs subsequent to object creation**

  ``` python
  fred.config(fg="red", bg="blue")
  ```

| Index | Meaning                          | Example    |
|-------|----------------------------------|------------|
| 0     | option name                      | `'relief'` |
| 1     | option name for database lookup  | `'relief'` |
| 2     | option class for database lookup | `'Relief'` |
| 3     | default value                    | `'raised'` |
| 4     | current value                    | `'groove'` |

``` python
>>> print(fred.config())
{'relief': ('relief', 'relief', 'Relief', 'raised', 'groove')}
```
