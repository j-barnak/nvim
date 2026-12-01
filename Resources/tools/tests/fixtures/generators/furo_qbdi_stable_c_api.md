# C API

### Options

#### `Options qbdi_getOptions(VMInstanceRef instance)`

Get the current Options

**Parameters:** **instance** – **[in]** VM instance.

**Returns:** The current options of the VM

#### `void qbdi_setOptions(VMInstanceRef instance, Options options)`

Set the Options This method mustn’t be called when the VM runs.

**Parameters:**

- **instance** – **[in]** VM instance.
- **options** – **[in]** The new options of the VM.

## Register state

### `type rword`

An integer of the size of a register

- uint32_t for X86 and ARM
- uint64_t for X86_64 and AARCH64

### `struct GPRState`

General Purpose Register context.

For X86 architecture:

``` c
typedef struct QBDI_ALIGNED(4) {
  rword eax;
  rword ebx;
  rword ecx;
  rword edx;
  rword esi;
  rword edi;
  rword ebp;
  rword esp;
  rword eip;
  rword eflags;
} GPRState;
```

For X86_64 architecture:

``` c
typedef struct QBDI_ALIGNED(8) {
  rword rax;
  rword rbx;
  rword rcx;
  rword rdx;
  rword rsi;
  rword rdi;
  rword r8;
  rword r9;
  rword r10;
  rword r11;
  rword r12;
  rword r13;
  rword r14;
  rword r15;
  rword rbp;
  rword rsp;
  rword rip;
  rword eflags;
  // Only backup and restore with OPT_ENABLE_FS_GS
  rword fs;
  rword gs;
} GPRState;
```

For ARM architecture:

``` c
/*! ARM General Purpose Register context.
 */
typedef struct QBDI_ALIGNED(4) {
  rword r0;
  rword r1;
  rword r2;
  rword r3;
  rword r4;
  rword r5;
  rword r6;
  rword r7;
  rword r8;
  rword r9;
  rword r10;
  rword r11;
  rword r12;
  rword sp;
  rword lr;
  rword pc;
  rword cpsr;

  /* Internal CPU state
   * Local monitor state for exclusive load/store instruction
   */
  struct {
    rword addr;
    rword enable; /* 0=>disable,
                   * 1=>enable by ldrexb,
                   * 2=>enable by ldrexh,
                   * 4=>enable by ldrex,
                   * 8=>enable by ldrexd
                   */
  } localMonitor;

} GPRState;
```

For AARCH64 architecture:

``` c
/*! AARCH64 General Purpose Register context.
 */
typedef struct QBDI_ALIGNED(8) {
  rword x0;
  rword x1;
  rword x2;
  rword x3;
  rword x4;
  rword x5;
  rword x6;
  rword x7;
  rword x8;
  rword x9;
  rword x10;
  rword x11;
  rword x12;
  rword x13;
  rword x14;
  rword x15;
  rword x16;
  rword x17;
  rword x18;
  rword x19;
  rword x20;
  rword x21;
  rword x22;
  rword x23;
  rword x24;
  rword x25;
  rword x26;
  rword x27;
  rword x28;
  rword x29; // FP (x29)
  rword lr;  // LR (x30)

  rword sp;
  rword nzcv;
  rword pc;
  // ? rword daif; ?

  /* Internal CPU state
   * Local monitor state for exclusive load/store instruction
   */
  struct {
    rword addr;
    rword enable; /* 0=>disable, 1=>exclusive state, use a rword to not break
                     align */
  } localMonitor;

} GPRState;
```

### `struct FPControl`

**Public Members**

#### `uint16_t invalid`

#### `uint16_t denorm`

#### `uint16_t zdiv`

#### `uint16_t ovrfl`

#### `uint16_t undfl`

#### `uint16_t precis`

#### `uint16_t __pad0__`

#### `uint16_t pc`

#### `uint16_t rc`

#### `uint16_t __pad1__`

#### `uint16_t __pad2__`

### `REG_RETURN`

### `REG_BP`

### `REG_SP`

### `REG_PC`

### `NUM_GPR`

## MemoryAccess

### `struct MemoryAccess`

Describe a memory access

**Public Members**

#### `rword instAddress`

Address of instruction making the access

#### `rword accessAddress`

Address of accessed memory

#### `rword value`

Value read from / written to memory

#### `uint16_t size`

Size of memory access (in bytes)

#### `MemoryAccessType type`

Memory access type (READ / WRITE)

#### `MemoryAccessFlags flags`

Memory access flags

### `enum MemoryAccessType`

Memory access type (read / write / …)

*Values:*

#### `enumerator QBDI_MEMORY_READ`

Memory read access

#### `enumerator QBDI_MEMORY_WRITE`

Memory write access

#### `enumerator QBDI_MEMORY_READ_WRITE`

Memory read/write access

### `enum MemoryAccessFlags`

Memory access flags

*Values:*

#### `enumerator QBDI_MEMORY_NO_FLAGS`

#### `enumerator QBDI_MEMORY_UNKNOWN_SIZE`

The size of the access isn’t known.

#### `enumerator QBDI_MEMORY_MINIMUM_SIZE`

The given size is a minimum size.

#### `enumerator QBDI_MEMORY_UNKNOWN_VALUE`

The value of the access is unknown or hasn’t been retrived.
