# All about thread-local storage

Updated in 2026-01.

Thread-local storage (TLS) provides a mechanism allocating distinct objects for different threads. It is the usual implementation for GCC extension `__thread`, C11 `_Thread_local`, and C++11 `thread_local`, which allow the use of the declared name to refer to the entity associated with the current thread. This article will describe thread-local storage on ELF platforms in detail, and touch on other related topics, such as: thread-specific data keys and Windows/macOS TLS.

An example usage of thread-local storage is POSIX `errno`:

> Each thread has its own thread ID, scheduling priority and policy, errno value, floating point environment, thread-specific key/value bindings, and the required system resources to support a flow of control.

Different threads have different `errno` copies. `errno` is typically defined as a function which returns a thread-local variable (e.g. `__errno_location`).

For each architecture, the authoritative ELF ABI document is the processor supplement (psABI) to the System V ABI (generic ABI). These documents usually reference *The ELF Handling for Thread-Local Storage* by Ulrich Drepper. The document, however, mixes general specifications and glibc internals.

## Representation

### Assembler behavior

The compiler usually defines thread-local variables in `.tdata` and `.tbss` sections (which have the section flag `SHF_TLS`). The symbols representing thread-local variables have type `STT_TLS` (representing thread-local storage entities). In GNU as syntax, you can give `a` the type `STT_TLS` with `.type a, @tls_object`. The `st_value` value of a TLS symbols is the offset relative to the defining section.

``` asm
.section .tbss,"awT",@nobits
.globl a, b
.type a, @tls_object
.type b, @tls_object
a:
  .zero 4
  .size a, .-a
b:
  .zero 4
  .size b, .-b
```

## Models

### Local exec TLS model (executable & non-preemptible)

This is the most efficient TLS model. It applies when the TLS symbol is defined in the executable.

The compiler picks this model in `-fno-pic/-fpie` modes if the variable is

- a definition
- or a declaration with a non-default visibility.

The first condition is obvious. The second condition is because a non-default visibility means the variable must be defined by another translation unit in the executable.

``` c
_Thread_local int def;
__attribute__((visibility("hidden"))) extern thread_local int ref;
int foo() { return def + ref; }
```

``` asm
# x86-64
# The segment register %fs holds the thread pointer. The instruction loads an offset relative to the thread pointer.
movl %fs:def@TPOFF, %eax
```

For the static TLS block of the main executable, the TP offset of a TLS symbol is a link-time constant. Here is a list of common relocation types:

- arm: `R_ARM_TLS_LE32`
- aarch64:
  - `-mtls-size=12`: `R_AARCH64_TLSLE_ADD_TPREL_LO12`
  - [-65536,65536) (unavailable in GCC/Clang): `R_AARCH64_TLSLE_MOVW_TPREL_G0`
  - `-mtls-size=24` (default): `R_AARCH64_TLSLE_ADD_TPREL_HI12`, `R_AARCH64_TLSLE_ADD_TPREL_LO12_NC`
  - `-mtls-size=32`: `R_AARCH64_TLSLE_MOVW_TPREL_G1`, `R_AARCH64_TLSLE_MOVW_TPREL_G0_NC`
  - `-mtls-size=48`: `R_AARCH64_TLSLE_MOVW_TPREL_G2`, `R_AARCH64_TLSLE_MOVW_TPREL_G1_NC`, `R_AARCH64_TLSLE_MOVW_TPREL_G0_NC`
- i386: `R_386_TLS_LE`
- x86-64: `R_X86_64_TPOFF32`
- mips: `R_MIPS_TPREL_HI16`, `R_MIPS_TPREL_LO16`
- ppc32: `R_PPC_TPREL_HA`, `R_PPC_TPREL_LO`
- ppc64: `R_PPC64_TPREL_HA`, `R_PPC64_TPREL_LO`
- riscv: `R_RISCV_TPREL_HI20`, `R_RISCV_TPREL_LO12_I`, `R_RISCV_TPREL_LO12_S`

For RISC architectures, because an instruction typically has 4 bytes and cannot encode a 32-bit offset, it usually takes two instructions to materialize a TP offset.

In [https://reviews.llvm.org/D93331](https://reviews.llvm.org/D93331), I patched ld.lld to reject local-exec TLS relocations in `-shared` mode. In GNU ld, at least arm, riscv and x86's ports have the similar diagnostics, but aarch64 and ppc64 do not error.

#### General dynamic TLS model (DSO)

The general dynamic TLS model is the most flexible model. It assumes neither the module ID nor the offset from dtv[m] to the symbol is known at link time. The model is used in `-fpic` mode when the local dynamic TLS model does not apply. The compiler emits code to set up a pointer to the TLSGD entry of the symbol, then arranges for a call to `__tls_get_addr`. The return value will contain the runtime address of the TLS symbol in the current thread. On x86-64, you will notice that the leaq instruction has a data16 prefix and the call instruction has two data16 (0x66) prefixes and one rex64 prefix. This is a deliberate choice to make the total size of leaq+call to be 16, suitable for link-time optimization.

``` asm
data16 leaq def@tlsgd(%rip), %rdi  # R_X86_64_TLSGD
# GNU as does not allow duplicate data16 prefixes, so .value is used here.
.value 0x6666
rex64 call __tls_get_addr@PLT
movl (%rax), %eax
```

(There is an open issue that LLVM disassembler does not display data16 and rex64 prefixes.)

Here is a list of common relocation types. They are called "initial relocations" in *The ELF Handling for Thread-Local Storage*.
