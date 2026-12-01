# C++ API

## Introduction

The C++ API is the primary API of QBDI. The API is compatible with [QBDIPreload](https://qbdi.readthedocs.io/en/stable/api_qbdipreload.html#qbdipreload-api) on Linux and macOS.

## VM class

### `class VM`

**Public Functions**

#### `VM(const std::string &cpu = "", const std::vector<std::string> &mattrs = {}, Options opts = Options::NO_OPT)`

Construct a new [VM](#QBDI_CPPclassQBDI_1_1VM) for a given CPU with specific attributes

**Parameters:**

- **cpu** – **[in]** The name of the CPU
- **mattrs** – **[in]** A list of additional attributes
- **opts** – **[in]** The options to enable in the [VM](#QBDI_CPPclassQBDI_1_1VM)

#### `VM &operator=(VM &&vm)`

Move assignment operator All the cache is keep. All registered callbacks will be called with the new pointer of the [VM](#QBDI_CPPclassQBDI_1_1VM). This operator mustn’t be called when the target [VM](#QBDI_CPPclassQBDI_1_1VM) runs.

**Parameters:** **vm** – **[in]** The [VM](#QBDI_CPPclassQBDI_1_1VM) to move

### Options

#### `Options QBDI::VM::getOptions() const`

Get the current Options of the [VM](#QBDI_CPPclassQBDI_1_1VM)

### Callback management

#### InstCallback

##### `uint32_t QBDI::VM::addCodeCB(InstPosition pos, InstCallback cbk, void *data, int priority = PRIORITY_DEFAULT)`

Register a callback event for every instruction executed.

**Parameters:**

- **pos** – **[in]** Relative position of the event callback (PREINST / POSTINST).
- **cbk** – **[in]** A function pointer to the callback.
- **data** – **[in]** User defined data passed to the callback.
- **priority** – **[in]** The priority of the callback.

**Returns:** The id of the registered instrumentation (or [VMError::INVALID_EVENTID](#QBDI_CPPnamespaceQBDI_1af542e3c827c0dd30da8513e7c77beb9eab5138a412ce66520e31c519ee70cec61) in case of failure).

##### `uint32_t QBDI::VM::addCodeCB(InstPosition pos, InstCbLambda &&cbk, int priority = PRIORITY_DEFAULT)`

##### `uint32_t QBDI::VM::addCodeCB(InstPosition pos, const InstCbLambda &cbk, int priority = PRIORITY_DEFAULT)`

Register a callback event for every instruction executed.

**Parameters:**

- **pos** – **[in]** Relative position of the event callback (PREINST / POSTINST).
- **cbk** – **[in]** A lambda function to the callback
- **priority** – **[in]** The priority of the callback.

**Returns:** The id of the registered instrumentation (or [VMError::INVALID_EVENTID](#QBDI_CPPnamespaceQBDI_1af542e3c827c0dd30da8513e7c77beb9eab5138a412ce66520e31c519ee70cec61) in case of failure).

## Callback

### `using QBDI::VMInstanceRef = VM*`

### `typedef std::function<VMAction(VMInstanceRef vm, GPRState *gprState, FPRState *fprState)> QBDI::InstCbLambda`

Instruction callback lambda type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param gprState:** **[in]** A structure containing the state of the General Purpose Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param fprState:** **[in]** A structure containing the state of the Floating Point Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Return:** The callback result used to signal subsequent actions the [VM](#QBDI_CPPclassQBDI_1_1VM) needs to take.

### `struct InstrRuleDataCBK`

**Public Members**

#### `InstCallback cbk`

Address of the function to call when the instruction is executed.

## Miscellaneous

### Range

#### `template<typename T> class Range`

**Public Functions**

##### `inline Range(const T start, const T end)`

Construct a new range.

**Parameters:**

- **start** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) start value.
- **end** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) end value (excluded).

##### `inline T size() const`

Return the total length of a range.

##### `inline bool operator==(const Range &r) const`

Return True if two ranges are equal (same boundaries).

**Parameters:** **r** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) to check.

**Returns:** True if equal.
