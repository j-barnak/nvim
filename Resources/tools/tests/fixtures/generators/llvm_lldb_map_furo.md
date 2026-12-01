# GDB to LLDB command map

Below is a table of GDB commands with their LLDB counterparts. The built in GDB-compatibility aliases in LLDB are also listed. The full lldb command names are often long, but any unique short form can be used. Instead of “**breakpoint set**”, “**br se**” is also acceptable.

## Execution Commands

### Launch a process no arguments

``` shell
(gdb) run
(gdb) r
```

``` shell
(lldb) process launch
(lldb) run
(lldb) r
```

### Launch a process with arguments `<args>`

``` shell
(gdb) run <args>
(gdb) r <args>
```

``` shell
(lldb) process launch -- <args>
(lldb) run <args>
(lldb) r <args>
```

### Set environment variables for process before launching

``` shell
(gdb) set env DEBUG 1
```

``` shell
(lldb) settings set target.env-vars DEBUG=1
(lldb) set se target.env-vars DEBUG=1
(lldb) env DEBUG=1
```

### Attach to the process with process ID 123

``` shell
(gdb) attach 123
```

``` shell
(lldb) process attach --pid 123
(lldb) attach -p 123
```
