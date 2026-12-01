# 6 Basic Rizin Usage

The initial learning curve tends to be relatively steep. However, within an hour of usage, you should grasp the workings of most features and learn how to effectively utilize the different tools provided by `rizin`.

For a quick introduction to basic commands, execute `rizin` on the command line and enter `help` (and press enter) to obtain an overview.

```
[0x00000000]> help
Welcome to Rizin!

Fastest way to help yourself
Type ?** to search all commands' short descriptions.
Type ?*** to search all commands' long descriptions.
Type ?**e to search all settings' descriptions.

Type ? for a list of commands available.
Append ? to any command to get the list of sub-commands or more details about a specific command.
Append ?? to any command to get the full description of a command, e.g. with examples.

Commands output can be redirected as in a regular shell, see >? for more info.
You can grep commands output with the 'internal grep', see ~? for more info.
You can pipe an internal Rizin command to a system program, see |? for more info.

Chain multiple commands with ;.
Temporary modifiers are your friends, see @? for more info, but here some useful ones:
 - @  temporarily switch to a different address
 - @a:<arch> temporarily switch to a different architecture
 - @e:<varname>=<varvalue> temporarily change an eval variable

There are a lot of settings that customize Rizin's behaviour, see them with el. Have a look at e? to know how to interact with them.
You can save your preferred settings in ~/.rizinrc.
```

> [!TIP] Fastest way to find what you need
> - Use `?**` to interactively search all commands and their help messages.
> - Use `?***` to interactively search all commands and their **long** help messages.
> - Use `?**e` to interactively search all settings and their help messages.

**Note**: You have the option to add a `?` after any command to access its help, or for more in depth help (which may include examples) you can append `??`.

Additionally, remember that a comprehensive search for *all* commands, settings, and their descriptions can be performed by typing `?*`.

### 6.0.1 Internal grep, list commands and environment variables

When utilizing the `rizin` command line, the internal grep (line filter) is denoted by the character `~`.

This feature enables users to conveniently locate values, commands, or configurations within Rizin.

An illustrative example of using the internal grep is to identify commands that users might not recall or be aware of.

For instance, the subsequent command displays all the print commands (`p`) and selectively shows only those lines containing the keyword `base64` (case-insensitive):

``` bash
[0x00000000]> ?* p~base64
| p6e      # Base64 encoding
| p6d      # Base64 decoding
```

Is possible to achieve the same outcome by listing all available commands using the `?*` command and then filtering the lines containing a specific keyword using `~`, as previously explained.

The following example lists all the commands and shows only those containing the keyword `summarize` (case-insensitive):

``` bash
?*~summarize
| pds [<n_bytes>]  # Summarize N bytes
| pdsf             # Summarize the current function
| pdsb             # Summarize current block
```

Similarly, you can perform the same action for listing all environment variables and selectively displaying lines that may contain the specified keyword. Use `el*` and apply the `~` filter as previously described.

For example, the following command filters by the lines containing the keyword `color` within the environment variables and values.

``` bash
[0x00000000]> el*~color
e log.colors=false
e scr.color=3
e scr.color.args=true
e scr.color.bytes=true
e scr.color.grep=false
e scr.color.ops=true
e scr.color.pipe=false
```

If you are searching for descriptions of Rizin environment variables and want to display only those lines containing the keyword `color`, you can use the following command:

``` bash
[0x00000000]> el~color
         emu.str.inv: Color-invert emu.str strings
      graph.gv.graph: Graphviz global style attributes. (bgcolor=white)
       graph.gv.node: Graphviz node style. (color=gray, style=filled shape=box)
          log.colors: Should the log output use colors (TODO)
           scr.color: Enable colors (0: none, 1: ansi, 2: 256 colors, 3: truecolor)
      scr.color.args: Colorize arguments and variables of functions
     scr.color.bytes: Colorize bytes that represent the opcodes of the instruction
      scr.color.grep: Enable colors when using ~grep
       scr.color.ops: Colorize numbers and registers in opcodes
      scr.color.pipe: Enable colors when using pipes
     scr.prompt.mode: Set prompt color based on vi mode
         scr.rainbow: Shows rainbow colors depending of address
         scr.randpal: Random color palete or just get the next one from 'eco'
     scr.visual.mode: Visual mode (0: hexdump, 1: disassembly, 2: debug, 3: color blocks, 4: strings)
```

Feel free to explore the rest of this book to gain insights into how certain non-trivial concepts operate and enhance your skills over time.
