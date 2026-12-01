### 9.8 Summary of Options

Here is a table of all the options `make` understands:

- **‘`-b`’**

  **‘`-m`’**

  These options are ignored for compatibility with other versions of `make`.

- **‘`-B`’**

  **‘`--always-make`’**

  Consider all targets out-of-date. GNU `make` proceeds to consider targets and their prerequisites using the normal algorithms; however, all targets so considered are always remade regardless of the status of their prerequisites. To avoid infinite recursion, if `MAKE_RESTARTS` (see [Other Special Variables](https://www.gnu.org/software/make/manual/html_node/Special-Variables.html)) is set to a number greater than 0 this option is disabled when considering whether to remake makefiles (see [How Makefiles Are Remade](https://www.gnu.org/software/make/manual/html_node/Remaking-Makefiles.html)).

- **‘`-C dir`’**

  **‘`--directory=dir`’**

  Change to directory `dir` before reading the makefiles. If multiple ‘`-C`’ options are specified, each is interpreted relative to the previous one: ‘`-C / -C etc`’ is equivalent to ‘`-C /etc`’. This is typically used with recursive invocations of `make` (see [Recursive Use of `make`](https://www.gnu.org/software/make/manual/html_node/Recursion.html)).

- **‘`-d`’**

  Print debugging information in addition to normal processing. The debugging information says which files are being considered for remaking, which file-times are being compared and with what results, which files actually need to be remade, which implicit rules are considered and which are applied—everything interesting about how `make` decides what to do. The `-d` option is equivalent to ‘`--debug=a`’ (see below).

- **‘`--debug[=options]`’**

  Print debugging information in addition to normal processing. Various levels and types of output can be chosen. With no arguments, print the “basic” level of debugging. Possible arguments are below; only the first character is considered, and values must be comma- or space-separated.

  - **`a (all)`**

    All types of debugging output are enabled. This is equivalent to using ‘`-d`’.

  - **`b (basic)`**

    Basic debugging prints each target that was found to be out-of-date, and whether the build was successful or not.

  - **`v (verbose)`**

    A level above ‘`basic`’; includes messages about which makefiles were parsed, prerequisites that did not need to be rebuilt, etc. This option also enables ‘`basic`’ messages.

  - **`i (implicit)`**

    Prints messages describing the implicit rule searches for each target. This option also enables ‘`basic`’ messages.

  - **`j (jobs)`**

    Prints messages giving details on the invocation of specific sub-commands.

  - **`m (makefile)`**

    By default, the above messages are not enabled while trying to remake the makefiles. This option enables messages while rebuilding makefiles, too. Note that the ‘`all`’ option does enable this option. This option also enables ‘`basic`’ messages.

  - **`p (print)`**

    Prints the recipe to be executed, even when the recipe is normally silent (due to `.SILENT` or ‘`@`’). Also prints the makefile name and line number where the recipe was defined.

  - **`w (why)`**

    Explains why each target must be remade by showing which prerequisites are more up to date than the target.

  - **`n (none)`**

    Disable all debugging currently enabled. If additional debugging flags are encountered after this they will still take effect.
