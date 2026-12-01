# Targeting UEFI (Part 1)

Traditionally, booting an operating system on x86/x86_64 hardware has been done using the BIOS. The BIOS has been considered legacy for a long time, and has been replaced by UEFI (Unified Extensible Firmware Interface) on most modern hardware. We no longer have to write a boot sector in assembly and rely on BIOS interrupts to load the OS. In this section we will focus on cross-compiling to UEFI (we'll get to the actual booting part later).

Since there is no OS to target yet, we'll need to cross-compile to a **freestanding** environment (as opposed to an OS hosted environment), where only a subset of the C standard library and runtime is available. That means we can't use features from the standard library that rely on OS support like memory allocation, threads, IO, etc.

> [!TIP] Goal Build a minimal UEFI executable using Nim. The executable should assume a
> freestanding environment and does nothing but return 0 from the entry point.

## Building a PE32+ executable

The first hurdle we have to overcome is that the UEFI firmware expects a PE32+ executable (Portable Executable with 64-bit extension to the standard PE32 format), which is an executable format used by Windows. It also expects the executable to follow the Windows ABI x64 calling convention. But since we're developing on Linux, we'll need a way to cross-compile our bootloader to this format.

Let's forget about Nim for a moment. Can we cross-compile a simple C program to a freestanding PE32+ executable on Linux? This is why we installed `clang` earlier, which supports multiple targets. The target we're interested in is `x86_64-unknown-windows` (the `unknown` part is for the vendor, which is not important in our case). We also need to tell the compiler that we don't have a standard library by passing the `-ffreestanding` flag:

``` c
// main.c

int main() {
    return 0;
}
```

``` sh-session
$ clang -c \
    -target x86_64-unknown-windows \
    -ffreestanding \
    -o build/main.o \
    main.c

$ file build/main.o
build/main.o: Intel amd64 COFF object file, not stripped, 6 sections, symbol offset=0x143, 16 symbols, created Thu Nov 30 02:47:57 2023, 1st section name ".text"
```

We have a COFF object file, which is what PE32+ executables are based on. Now let's link it by telling `clang` to use the `lld-link` linker (which is the `lld` linker flavor that targets Windows):

## Cross-compiling Nim to PE32+

Let's try to do the same thing with Nim. We'll port the C program to Nim:

``` nim
# main.nim

proc main(): int {.exportc.} =
    return 0
```

The `{.exportc.}` pragma tells the Nim compiler to export the function name as is, without any mangling. We do this because we need to pass the entry point name to the linker, and we don't want the compiler to mangle it.

Before we port this to Nim, we need to understand that Nim itself supports multiple targets. There are three arguments that influence the compilation/linking to a specific target:

- `--cpu`(architecture), which defaults to the host architecture (in my case this is `amd64`, i.e. x86_64)
- `--os`(operating system), which defaults to the host operating system (in my case this is `linux`)
- `--cc`(backend compiler), which defaults to `gcc` (on Windows it relies on MinGW, which is a port of GCC to Windows)

Nim does support cross-compiling to Windows using the `-d:mingw` flag. However, while the executable we want is a Windows executable format, the target OS is not Windows, but UEFI. Nim doesn't have a target OS for UEFI, so we'll need to use the `--os:any` flag to tell the compiler to not use any OS-specific code (it only expects a handful of ANSI C library functions to be available).

So, to cross-compile to UEFI, we need to set these three flags to: `--cpu:amd64`, `--os:any`, and `--cc:clang`. We also pass the `clang` flags we used earlier to the compiler and linker using the `--passc` and `--passl` flags respectively.

``` sh-session
$ nim c \
    --nimcache:build \
    --cpu:amd64 \
    --os:any \
    --cc:clang \
    --passc:"-target x86_64-unknown-windows" \
    --passc:"-ffreestanding" \
    --passl:"-fuse-ld=lld-link" \
    --passl:"-nostdlib" \
    --passl:"-Wl,-entry:main" \
    --passl:"-Wl,-subsystem:efi_application" \
    --out:build/main.exe \
    main.nim
.../lib/system/osalloc.nim(218, 10) Error: Port memory manager to your platform
```

The compiler is complaining that it doesn't know how to allocate memory on this platform. This makes sense because we're not targeting any OS. Since we don't have an OS yet, we need a way to provide memory allocation primitives to the Nim compiler. The Nim docs say:

> The `-d:useMalloc` option configures Nim to use only the standard C memory manage primitives `malloc()`, `free()`, `realloc()`. If your platform does not provide these functions it should be trivial to provide an implementation for them and link these to your program.

OK, at least we have a way to provide memory allocation primitives to Nim, instead of assuming they're provided by an existing OS (e.g. `mmap` on Linux or `VirtualAlloc` on Windows). Since we don't have an OS yet, let's implement a simple bump allocator backed by a fixed-size buffer. To keep things simple, we will not worry about freeing memory for now (we'll get to that later when we implement a proper memory manager).

- `memset` and `memcpy` for some memory operations
- `strlen` for string length
- `fwrite` and `fflush` for writing to a file descriptor
- `stderr` for printing to standard error (not a function, but a global variable)
- `signal` for signal handlers
- `exit` for exiting the program

Since our OS won't be a POSIX system, we can disable signals by passing the `-d:noSignalHandler` flag. For the rest of the functions, we'll need to implement them ourselves. Also, Nim includes implementation of some memory functions, which we can leverage by passing the `-d:nimNoLibc` flag.

Before we go any further, let's move the compiler flags to a **nim.cfg** file in the project root, so we don't have to pass them every time we compile:

``` properties
# nim.cfg
--nimcache:build
--noMain:on
-d:useMalloc
-d:nimNoLibc
-d:noSignalHandler
--cpu:amd64
--os:any
--cc:clang
--passc:"-target x86_64-unknown-windows"
--passc:"-ffreestanding"
--passc:"-I/usr/include"
--passl:"-target x86_64-unknown-windows"
--passl:"-fuse-ld=lld-link"
--passl:"-nostdlib"
--passl:"-Wl,-entry:main"
--passl:"-Wl,-subsystem:efi_application"
```
