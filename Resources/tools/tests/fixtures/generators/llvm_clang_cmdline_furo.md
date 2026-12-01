# Clang command line argument reference

## Introduction

This page lists the command line arguments currently supported by the GCC-compatible `clang` and `clang++` drivers.

### `-B<prefix>, --prefix <arg>, --prefix=<arg>`

Search `$prefix$file` for executables, libraries, and data files. If `$prefix` is a directory, search `$prefix/$file`

### `-F<arg>`

Add directory to framework include search path

### `-K`

### `-rtlib=<arg>, --rtlib=<arg>, --rtlib <arg>`

Compiler runtime library to use

## Actions

The action to perform on the input.

### `-E, --preprocess`

Only run the preprocessor

### `-S, --assemble`

Only run preprocess and compilation steps

## Compilation options

Flags controlling the behavior of Clang during compilation. These flags have no effect during actions that do not perform compilation.

### `-std=<arg>, --std=<arg>, --std <arg>`

Language standard to compile for

### Preprocessor options

#### Include path management

Flags controlling how `#include`s are resolved to files.

##### `-I<dir>, --include-directory <arg>, --include-directory=<arg>`

Add directory to include search path. For C++ inputs, if there are multiple -I options, these directories are searched in the order they are given before the standard system directories are searched. If the same directory is in the SYSTEM include search paths, for example if also specified with -isystem, the -I option will be ignored

##### `-cxx-isystem<directory>`

Add directory to the C++ SYSTEM include search path

### Target-independent compilation options

#### `-ffp-contract=<arg>`

Form fused FP ops (e.g. FMAs): fast (fuses across statements disregarding pragmas) | on (only fuses in the same statement unless dictated by pragmas) | off (never fuses) | fast-honor-pragmas (fuses across statements unless dictated by pragmas). Default is ‘fast’ for CUDA, ‘fast-honor-pragmas’ for HIP, and ‘on’ otherwise. `<arg>` must be ‘fast’, ‘on’, ‘off’ or ‘fast-honor-pragmas’.

### Sanitizer Coverage options

#### `-fsanitize-coverage=<arg1>,<arg2>..., -fno-sanitize-coverage=<arg1>,<arg2>...`

Specify the type of coverage instrumentation for Sanitizers
