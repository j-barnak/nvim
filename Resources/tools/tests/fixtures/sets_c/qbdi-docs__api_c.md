# C API

## Introduction

The C API offers bindings over the C++ API. The VM class’ methods are replaced by C functions that receive an object of type `VMInstanceRef` as a first parameter.

This API is compatible with [QBDIPreload](https://qbdi.readthedocs.io/en/stable/api_qbdipreload.html#qbdipreload-api) on Linux and macOS.

## VM object

### `type VMInstanceRef`

An abstract pointer to the VM object.

### `void qbdi_initVM(VMInstanceRef *instance, const char *cpu, const char **mattrs, Options opts)`

Create and initialize a VM instance.

**Parameters:**

- **instance** – **[out]** VM instance created.
- **cpu** – **[in]** A C string naming the CPU model to use. If NULL, the default architecture CPU model is used (see LLVM documentation for more details).
- **mattrs** – **[in]** A NULL terminated array of C strings specifying the attributes of the cpu model. If NULL, no additional features are specified.
- **opts** – **[in]** The options to enable in the VM

### Run

#### `bool qbdi_run(VMInstanceRef instance, rword start, rword stop)`

Start the execution by the DBI from a given address (and stop when another is reached). This method mustn’t be called when the VM already runs.

**Parameters:**

- **instance** – **[in]** VM instance.
- **start** – **[in]** Address of the first instruction to execute.
- **stop** – **[in]** Stop the execution when this instruction is reached.

**Returns:** True if at least one block has been executed.

#### `bool qbdi_call(VMInstanceRef instance, rword *retval, rword function, uint32_t argNum, ...)`

Call a function using the DBI (and its current state). This method mustn’t be called when the VM already runs.

Example:

``` c
// perform (with QBDI) a call similar to (*funcPtr)(42);
uint8_t *fakestack = NULL;
VMInstanceRef vm;
qbdi_initVM(&vm, NULL, NULL);
GPRState* gprState = qbdi_getGPRState(vm);
qbdi_allocateVirtualStack(gprState, 0x1000000, &fakestack);
qbdi_addInstrumentedModuleFromAddr(vm, funcPtr);
rword retVal;
qbdi_call(vm, &retVal, funcPtr, 1, 42);
qbdi_alignedFree(fakestack);
```

**Parameters:**

- **instance** – **[in]** VM instance.
- **[retval]** – **[in]** Pointer to the returned value (optional).
- **function** – **[in]** Address of the function start instruction.
- **argNum** – **[in]** The number of arguments in the variadic list.
- **...** – **[in]** A variadic list of arguments.

**Returns:** True if at least one block has been executed.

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

### `struct MMSTReg`

**Public Members**

#### `char reg[10]`

#### `char rsrv[6]`

### `struct FPControl`

**Public Members**

#### `uint16_t invalid`

#### `uint16_t __pad0__`

### `REG_RETURN`

### `REG_PC`

## Callback

### `typedef VMAction (*InstCallback)(VMInstanceRef vm, GPRState *gprState, FPRState *fprState, void *data)`

Instruction callback function type.

**Param vm:** **[in]** VM instance of the callback.

**Param gprState:** **[in]** A structure containing the state of the General Purpose Registers. Modifying it affects the VM execution accordingly.

**Param fprState:** **[in]** A structure containing the state of the Floating Point Registers. Modifying it affects the VM execution accordingly.

**Param data:** **[in]** User defined data which can be defined when registering the callback.

**Return:** The callback result used to signal subsequent actions the VM needs to take.

### `type InstrRuleDataVec`

An abstract type to append InstCallback for the current instruction

### `enum CallbackPriority`

Priority of callback

A callback with an higher priority will be call before a callback with a lower priority.

ie:

1.  CBpre(p = 10)
2.  CBpre(p = 0)
3.  CBpre(p = -10)
4.  instrumented instruction
5.  CBpost(p = 10)
6.  CBpost(p = 0)
7.  CBpost(p = -10)

When the [MemoryAccess](#QBDI_CstructMemoryAccess) API is used in a callback, the priority of the callback must not be greater than PRIORITY_MEMACCESS_LIMIT

*Values:*

#### `enumerator QBDI_PRIORITY_DEFAULT`

Default priority for callback

#### `enumerator QBDI_PRIORITY_MEMACCESS_LIMIT`

Maximum priority if getInstMemoryAccess is used in the callback

### `enum VMAction`

The callback results.

*Values:*

#### `enumerator QBDI_CONTINUE`

The execution of the basic block continues.

#### `enumerator QBDI_STOP`

Stops the execution of the program. This causes the run function to return early.

## Miscellaneous

### Version

#### `const char *qbdi_getVersion(uint32_t *version)`

Return QBDI version.

**Parameters:** **version** – **[out]** QBDI version encoded as an unsigned integer (0xMMmmpp).

**Returns:** QBDI version as a string (major.minor.patch).
