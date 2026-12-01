# opt - LLVM optimizer

## SYNOPSIS

**opt** [*options*] [*filename*]

## DESCRIPTION

The **opt** command is the modular LLVM optimizer and analyzer. It takes LLVM source files as input, runs the specified optimizations or analyses on it, and then outputs the optimized file or the analysis results. The function of **opt** depends on whether the *-analyze* option is given.

## OPTIONS

### `-f`

Enable binary output on terminals. Normally, **opt** will refuse to write raw bitcode output if the output stream is a terminal. With this option, **opt** will write raw bitcode regardless of the output device.

### `-help`

Print a summary of command line options.

### `-o <filename>`

Specify the output filename.

### `-S`

Write output in LLVM intermediate language (instead of bitcode).

### `-profile-info-file <filename>`

Specify the name of the file loaded by the `-profile-loader` option.

### `-stats`

Print statistics.

## EXIT STATUS

If **opt** succeeds, it will exit with 0. Otherwise, if an error occurs, it will exit with a non-zero value.
