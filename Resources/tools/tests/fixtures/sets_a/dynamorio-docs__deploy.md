# How to Run

DynamoRIO can be run from a build tree, an install tree created via [Install and Build Outputs](https://dynamorio.org/page_building.html#sec_build_install), or a release package (see [Distribution Contents](https://dynamorio.org/release_notes.html#sec_package)). See [Building from Source](https://dynamorio.org/page_building.html) for build steps. Once one of these layouts is available, configuration and execution of applications under DynamoRIO is handled by a set of libraries and tools. Helper tools such as `drrun` reside under architecture-specific subdirectories like `bin32/` or `bin64/` in each layout. The relative subdirectory is consistent, while the absolute path depends on whether DynamoRIO is used from a build tree, install tree, or release package. On Windows, the tools are `drconfig.exe`, `drrun.exe`, and `drinject.exe`. The corresponding libraries (whose APIs are exposed by the tools) are `drconfiglib.dll` and `drinjectlib.dll` with header files [`dr_config.h`](https://dynamorio.org/dr__config_8h.html) and [`dr_inject.h`](https://dynamorio.org/dr__inject_8h.html). On Linux, the tools are named `drconfig`, `drrun`, and `drinject`, and the libraries are `libdrconfiglib.a` and `libdrinjectlib.a`.

When using DynamoRIO as a third-party disassembly library (see [Disassembly Library](https://dynamorio.org/page_standalone.html)), no deployment is needed, as DynamoRIO does not control a target application when used as a regular library.

# Choosing a Launch Method

# Windows Deployment

There are two methods for running a process under DynamoRIO: the one-time configure-and-run, and the two-step separate configuration and execution. The `drrun.exe` tool supports the first, simpler model, while the `drconfig.exe` and `drinject.exe` tools support the second, more powerful model. The `drconfig.exe` tool, or the corresponding the `drconfiglib.dll` library, can also be used to [nudge](https://dynamorio.org/using.html#sec_comm) running processes.

As an example, assume you have unpacked the DynamoRIO distribution and your current directory is its base directory. Run `notepad.exe` with the bbsize sample client using the following configure-and-run command:

```
bin32/drrun.exe -c samples/bin32/bbsize.dll -- notepad
```

Alternatively, you can first run `notepad.exe`, and then use `drrun` to attach to it, but please note that attaching is an experimental feature and is not yet as well-supported as launching a new process:

```
bin32/drrun.exe -attach <notepad_pid> -c samples/bin32/bbsize.dll
```

By default, DynamoRIO follows into all child processes, with the parent's settings inherited by the child if there is no configuration set up ahead of time for the child application. To instead only follow children that are configured (via `drconfig.exe`), use the [-no_follow_children](https://dynamorio.org/page_deploy.html#op_children) runtime option.

To ensure a client is loaded into a child process of a different bitwidth (i.e., a 32-bit child created by a 64-bit parent), use the `-c32` and `-c64` options to `drconfig` or `drrun`, with `–` ending the first client's options:

bin32/drrun.exe -c32 samples/bin32/bbsize.dll – -c64 samples/bin64/bbsize.dll – notepad

The order matters: `-c32` must come first.

To [nudge](https://dynamorio.org/using.html#sec_comm) all instances of `notepad.exe` running under DynamoRIO with argument "5", use:

```
bin32/drconfig.exe -nudge notepad.exe 0 5
```

This will result in a nudge event with argument=5 delivered to the client callback registered with [dr_register_nudge_event()](https://dynamorio.org/dr__events_8h.html#a03da807cdb97ec8d0db68b6d24974ea4) in all `notepad.exe` processes running under DynamoRIO. The third argument, 0, is an ID supplied at registration which uniquely identifies the target client (see dr_deploy.h for details).

To view 32-bit or WOW64 processes running under DynamoRIO the `drview.exe` tool can be used. The bin64 version will display both 32-bit and 64-bit processes and will indicate which are 32-bit. The bin32 version will display 64-bit processes but is unable to determine whether DynamoRIO is present.

> [!WARNING]
> Note that on Windows NT a reboot is required after using -syswide_on or -syswide_off.

DynamoRIO uses the `\HKLM\SOFTWARE\Microsoft\Windows\Windows NT\CurrentVersion\AppInit_DLLs` key (for 32-bit on 64-bit Windows (WOW64), `\HKLM\SOFTWARE\Wow6432Node\Microsoft\Windows NT\CurrentVersion\Windows\AppInit_DLLs`) for -syswide_on to inject into new processes without having to directly launch them `drrun.exe` or `drinject.exe`. For injection to work, the registered process must statically link to user32.dll (only a few small non-graphical windows applications don't link user32.dll). If a target application does not link to user32.dll, DynamoRIO can still inject if the process is launched with `drinject.exe` or if the parent process (usually cmd.exe or explorer.exe for user launched processes) is running under DynamoRIO. The drinject.exe tool uses the configuration information set by `drconfig.exe` for the target application.

> [!WARNING]
> The -syswide_on, -syswide_off, use of global configuration files, and nudging certain processes may require administrative privileges. On Windows Vista or higher, if UAC is enabled, use an elevated (runas admin) process. When using `drconfig.exe` and `drrun.exe` in these scenarios, be sure that the cmd shell being used was started with elevated permissions.

An alternative method to run an application under DynamoRIO is the [app_start()/app_stop()](https://dynamorio.org/page_deploy.html#sec_startstop) interface, which requires modifying application source code.

# Linux Deployment

Once DynamoRIO has been unpacked, the same set of helper binaries as on Windows provide flexibility in configuring and executing applications.

There are two methods for invoking an application under DynamoRIO:

1.  Configure and launch in one step via `drrun`
2.  Configure via `drconfig` and launch via `drinject`

As an example of the simpler method, the following command runs `ls` under DynamoRIO with the bbsize sample client:

```
% bin64/drrun -c samples/bin64/libbbsize.so -- ls
```
