# C++ API

## Callback

### `using QBDI::VMInstanceRef = VM*`

### `typedef VMAction (*QBDI::InstCallback)(VMInstanceRef vm, GPRState *gprState, FPRState *fprState, void *data)`

Instruction callback function type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param gprState:** **[in]** A structure containing the state of the General Purpose Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param fprState:** **[in]** A structure containing the state of the Floating Point Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param data:** **[in]** User defined data which can be defined when registering the callback.

**Return:** The callback result used to signal subsequent actions the [VM](#QBDI_CPPclassQBDI_1_1VM) needs to take.

### `typedef std::function<VMAction(VMInstanceRef vm, GPRState *gprState, FPRState *fprState)> QBDI::InstCbLambda`

Instruction callback lambda type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param gprState:** **[in]** A structure containing the state of the General Purpose Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param fprState:** **[in]** A structure containing the state of the Floating Point Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Return:** The callback result used to signal subsequent actions the [VM](#QBDI_CPPclassQBDI_1_1VM) needs to take.

### `typedef VMAction (*QBDI::VMCallback)(VMInstanceRef vm, const VMState *vmState, GPRState *gprState, FPRState *fprState, void *data)`

[VM](#QBDI_CPPclassQBDI_1_1VM) callback function type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param vmState:** **[in]** A structure containing the current state of the [VM](#QBDI_CPPclassQBDI_1_1VM).

**Param gprState:** **[in]** A structure containing the state of the General Purpose Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param fprState:** **[in]** A structure containing the state of the Floating Point Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param data:** **[in]** User defined data which can be defined when registering the callback.

**Return:** The callback result used to signal subsequent actions the [VM](#QBDI_CPPclassQBDI_1_1VM) needs to take.

### `typedef std::function<VMAction(VMInstanceRef vm, const VMState *vmState, GPRState *gprState, FPRState *fprState)> QBDI::VMCbLambda`

[VM](#QBDI_CPPclassQBDI_1_1VM) callback lambda type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param vmState:** **[in]** A structure containing the current state of the [VM](#QBDI_CPPclassQBDI_1_1VM).

**Param gprState:** **[in]** A structure containing the state of the General Purpose Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Param fprState:** **[in]** A structure containing the state of the Floating Point Registers. Modifying it affects the [VM](#QBDI_CPPclassQBDI_1_1VM) execution accordingly.

**Return:** The callback result used to signal subsequent actions the [VM](#QBDI_CPPclassQBDI_1_1VM) needs to take.

### `typedef std::vector<InstrRuleDataCBK> (*QBDI::InstrRuleCallback)(VMInstanceRef vm, const InstAnalysis *inst, void *data)`

Instrumentation rule callback function type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param inst:** **[in]** AnalysisType of the current instrumented Instruction.

**Param data:** **[in]** User defined data which can be defined when registering the callback.

**Return:** Return cbk to call when this instruction is run.

### `typedef std::function<std::vector<InstrRuleDataCBK>(VMInstanceRef vm, const InstAnalysis *inst)> QBDI::InstrRuleCbLambda`

Instrumentation rule callback lambda type.

**Param vm:** **[in]** [VM](#QBDI_CPPclassQBDI_1_1VM) instance of the callback.

**Param inst:** **[in]** AnalysisType of the current instrumented Instruction.

**Return:** Return cbk to call when this instruction is run.

### `struct InstrRuleDataCBK`

**Public Members**

#### `InstPosition position`

Relative position of the event callback (PREINST / POSTINST).

#### `InstCallback cbk`

Address of the function to call when the instruction is executed.

#### `void *data`

User defined data which will be forward to cbk

#### `InstCbLambda lambdaCbk`

Lambda callback. Replace cbk and data if not nullptr

#### `int priority`

Priority of the callback

### `enum QBDI::InstPosition`

Position relative to an instruction.

*Values:*

#### `enumerator PREINST`

Positioned before the instruction.

#### `enumerator POSTINST`

Positioned after the instruction.

### `enum QBDI::CallbackPriority`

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

When the [MemoryAccess](#QBDI_CPPstructQBDI_1_1MemoryAccess) API is used in a callback, the priority of the callback must not be greater than PRIORITY_MEMACCESS_LIMIT

*Values:*

#### `enumerator PRIORITY_DEFAULT`

Default priority for callback

#### `enumerator PRIORITY_MEMACCESS_LIMIT`

Maximum priority if getInstMemoryAccess is used in the callback

### `enum QBDI::VMAction`

The callback results.

*Values:*

#### `enumerator CONTINUE`

The execution of the basic block continues.

#### `enumerator SKIP_INST`

Available only with PREINST InstCallback. The instruction and the remained PREINST callbacks are skip. The execution continue with the POSTINST instruction.

We recommand to used this result with a low priority PREINST callback in order to emulate the instruction without skipping the POSTINST callback.

#### `enumerator SKIP_PATCH`

Available only with InstCallback. The current instruction and the reminding callback (PRE and POST) are skip. The execution continues to the next instruction.

For instruction that change the instruction pointer (jump/call/ret), BREAK_TO_VM must be used insted of SKIP.

SKIP can break the record of [MemoryAccess](#QBDI_CPPstructQBDI_1_1MemoryAccess) for the current instruction.

#### `enumerator BREAK_TO_VM`

The execution breaks and returns to the [VM](#QBDI_CPPclassQBDI_1_1VM) causing a complete reevaluation of the execution state. A BREAK_TO_VM is needed to ensure that modifications of the Program Counter or the program code are taken into account.

#### `enumerator STOP`

Stops the execution of the program. This causes the run function to return early.

### Version

#### `inline const char *QBDI::getVersion(uint32_t *version)`

Return QBDI version.

**Parameters:** **version** – **[out]** QBDI version encoded as an unsigned integer (0xMMmmpp).

**Returns:** QBDI version as a string (major.minor.patch).

### Range

#### `template<typename T> class Range`

**Public Functions**

##### `inline T start() const`

##### `inline T end() const`

##### `inline void setStart(const T start)`

##### `inline void setEnd(const T end)`

##### `inline Range(const T start, const T end, const real_addr_t&)`

Construct a new range from not authenticated pointer.

**Parameters:**

- **start** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) start value.
- **end** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) end value (excluded).
- **mark** – **[in]** Real address mark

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

##### `inline bool contains(const T t) const`

Return True if an value is inside current range boundaries.

**Parameters:** **t** – **[in]** Value to check.

**Returns:** True if contained.

##### `inline bool contains(const Range<T> &r) const`

Return True if a range is inside current range boundaries.

**Parameters:** **r** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) to check.

**Returns:** True if contained.

##### `inline bool overlaps(const Range<T> &r) const`

Return True if a range is overlapping current range lower or/and upper boundary.

**Parameters:** **r** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) to check.

**Returns:** True if overlapping.

##### `inline void display(std::ostream &os) const`

Pretty print a range

**Parameters:** **os** – **[in]** An output stream.

##### `inline Range<T> intersect(const Range<T> &r) const`

Return the intersection of two ranges.

**Parameters:** **r** – **[in]** [Range](#QBDI_CPPclassQBDI_1_1Range) to intersect with current range.

**Returns:** A new range.

#### `template<typename T> class RangeSet`

**Public Functions**

##### `inline RangeSet()`

##### `inline const std::vector<Range<T>> &getRanges() const`

##### `inline T size() const`

##### `inline const Range<T> *getElementRange(const T &t) const`

##### `inline bool contains(const T &t) const`

##### `inline bool contains(const Range<T> &t) const`

##### `inline bool overlaps(const Range<T> &t) const`

##### `inline void add(const Range<T> &t)`

##### `inline void add(const RangeSet<T> &t)`

##### `inline void remove(const Range<T> &t)`

##### `inline void remove(const RangeSet<T> &t)`

##### `inline void intersect(const RangeSet<T> &t)`

##### `inline void intersect(const Range<T> &t)`

##### `inline void clear()`

##### `inline void display(std::ostream &os) const`

##### `inline bool operator==(const RangeSet &r) const`
