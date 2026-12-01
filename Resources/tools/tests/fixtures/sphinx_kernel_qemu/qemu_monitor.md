# QEMU Monitor

The QEMU monitor is used to give complex commands to the QEMU emulator. You can use it to:

- Remove or insert removable media images (such as CD-ROM or floppies).
- Freeze/unfreeze the Virtual Machine (VM) and save or restore its state from a disk file.
- Inspect the VM state without an external debugger.

## Commands

The following commands are available:

- **`help` or `?` [*cmd*]**

  Show the help for all commands or just for command *cmd*.

- **`clear`**

  Clear the monitor screen.

- **`commit`**

  Commit changes to the disk images (if -snapshot is used) or backing files. If the backing file is smaller than the snapshot, then the backing file will be resized to be the same size as the snapshot. If the snapshot is smaller than the backing file, the backing file will not be truncated. If you want the backing file to match the size of the smaller snapshot, you can safely truncate it yourself once the commit operation successfully completes.

- **`quit` or `q`**

  Quit the emulator.

- **`exit_preconfig`**

  This command makes QEMU exit the preconfig state and proceed with VM initialization using configuration data provided on the command line and via the QMP monitor during the preconfig state. The command is only available during the preconfig state (i.e. when the --preconfig command line option was in use).

- **`block_resize`**

  Resize a block image while a guest is running. Usually requires guest action to see the updated size. Resize to a lower size is supported, but should be used with extreme caution. Note that this command only resizes image files, it can not resize block devices like LVM volumes.

- **`block_stream`**

  Copy data from a backing file into a block device.

> - **`info version`**
>
>   Show the version of QEMU.
>
> - **`info network`**
>
>   Show the network state.
>
> - **`info chardev`**
>
>   Show the character devices.
>
> - **`info block`**
>
>   Show info of one block device or all block devices.
>
> - **`info blockstats`**
>
>   Show block device statistics.
>
> - **`info block-jobs`**
>
>   Show progress of ongoing block device operations.
>
> - **`info registers`**
>
>   Show the cpu registers.

## Integer expressions

The monitor understands integers expressions for every integer argument. You can use register names to get the value of specifics CPU registers by prefixing them with *$*.
