# seL4 API Reference

This is the C API reference for the seL4 kernel, available in the library `libsel4`.

## General System Calls

### Send

`LIBSEL4_INLINE_FUNC void seL4_Send`

Send to a capability.

| Type                 | Name      | Description                            |
|----------------------|-----------|----------------------------------------|
| `seL4_CPtr`          | `dest`    | The capability to be invoked.          |
| `seL4_MessageInfo_t` | `msgInfo` | The messageinfo structure for the IPC. |

**Return value:** This method does not return anything.

### Recv

`LIBSEL4_INLINE_FUNC seL4_MessageInfo_t seL4_Recv`

Block until a message is received on an endpoint.

| Type | Name | Description |
|----|----|----|
| `seL4_CPtr` | `src` | The capability to be invoked. |
| `seL4_Word *` | `sender` | The address to write sender information to. The sender information is the badge of the endpoint capability that was invoked by the sender, or the notification word of the notification object that was signalled. This parameter is ignored if `NULL`. |

**Return value:** A `seL4_MessageInfo_t` structure

### Signal

`LIBSEL4_INLINE_FUNC void seL4_Signal`

Signal a notification.

| Type        | Name   | Description                   |
|-------------|--------|-------------------------------|
| `seL4_CPtr` | `dest` | The capability to be invoked. |

**Return value:** This method does not return anything.

**Description:** This is not a proper system call known by the kernel. Rather, it is a convenience wrapper which calls [`seL4_Send`](#send). It is useful for signalling a notification.

## X86 System Calls

### VM Enter

`LIBSEL4_INLINE_FUNC seL4_Word seL4_VMEnter`

Change current thread to execute from its bound VCPU.

| Type | Name | Description |
|----|----|----|
| `seL4_Word *` | `sender` | The address to write sender information to. If the syscall returns due to receiving a notification on the bound notification then the sender information is the badge of the notification capability that was invoked. This parameter is ignored if `NULL`. |

**Return value:** `SEL4_VMENTER_RESULT_NOTIF` if a notification was received or `SEL4_VMENTER_RESULT_FAULT` if the guest mode execution faulted for any reason

**Description:** Changes the execution mode of the current thread from normal TCB execution, to guest execution using its bound VCPU.

Invoking `seL4_VMEnter` is similar to replying to a fault in that updates to the registers can be given in the message, but unlike a fault no message info is sent as the registers are not optional and the number that must be sent is fixed. The mapping of hardware register to message register is

- `SEL4_VMENTER_CALL_EIP_MR` Address to start executing instructions at in the guest mode
- `SEL4_VMENTER_CALL_CONTROL_PPC_MR` New value for the Primary Processor Based VM Execution Controls
- `SEL4_VMENTER_CALL_INTERRUPT_INFO_MR` New value for the VM Entry Interruption-Information

On return these same three message registers will be filled with the values at the point that the privileged mode ceased executing. If this function returns with `SEL4_VMENTER_RESULT_FAULT` then the following additional message registers will be filled out

- `SEL4_VMENTER_FAULT_REASON_MR`
- `SEL4_VMENTER_FAULT_QUALIFICATION_MR`
- `SEL4_VMENTER_FAULT_INSTRUCTION_LEN_MR`
- `SEL4_VMENTER_FAULT_GUEST_PHYSICAL_MR`
- `SEL4_VMENTER_FAULT_RFLAGS_MR`
- `SEL4_VMENTER_FAULT_GUEST_INT_MR`
- `SEL4_VMENTER_FAULT_CR3_MR`
- `SEL4_VMENTER_FAULT_EAX`
- `SEL4_VMENTER_FAULT_EBX`
- `SEL4_VMENTER_FAULT_ECX`
- `SEL4_VMENTER_FAULT_EDX`
- `SEL4_VMENTER_FAULT_ESI`
- `SEL4_VMENTER_FAULT_EDI`
- `SEL4_VMENTER_FAULT_EBP`

## Architecture-Independent Object Methods

### seL4_CNode

#### Cancel Badged Sends

`static inline int seL4_CNode_CancelBadgedSends`

The cancel badged sends method is intended to allow for the reuse of badges by an authority. When used with a badged endpoint capability it will cancel any outstanding send operations for that endpoint and badge. This operation has no effect on un-badged or other objects.

| Type | Name | Description |
|----|----|----|
| `seL4_CNode` | `_service` | CPtr to the CNode at the root of the CSpace where the capability will be found. Must be at a depth equivalent to the wordsize. |
| `seL4_Word` | `index` | CPtr to the capability. Resolved from the root of the _service parameter. |
| `seL4_Uint8` | `depth` | Number of bits of index to resolve to find the capability being operated on. |

**Return value:** A return value of `0` indicates success. A non-zero value indicates that an error occurred.

| Error Code | Possible Cause |
|----|----|
| `seL4_FailedLookup` | The `index` or `depth` is invalid . |
| `seL4_IllegalOperation` | The `_service` is a CPtr to a capability of the wrong type. Or, the capability does not have full rights to the Endpoint . |
| `seL4_InvalidCapability` | The `_service` is a CPtr to a capability of the wrong type. |
| `seL4_RangeError` | The `depth` is invalid . |

#### Copy

`static inline int seL4_CNode_Copy`

Copy a capability, setting its access rights whilst doing so

| Type | Name | Description |
|----|----|----|
| `seL4_CNode` | `_service` | CPtr to the CNode that forms the root of the destination CSpace. Must be at a depth equivalent to the wordsize. |
| `seL4_Word` | `dest_index` | CPtr to the destination slot. Resolved from the root of the destination CSpace. |
| `seL4_Uint8` | `dest_depth` | Number of bits of dest_index to resolve to find the destination slot. |
| `seL4_CNode` | `src_root` | CPtr to the CNode that forms the root of the source CSpace. Must be at a depth equivalent to the wordsize. |
| `seL4_Word` | `src_index` | CPtr to the source slot. Resolved from the root of the source CSpace. |
| `seL4_Uint8` | `src_depth` | Number of bits of src_index to resolve to find the source slot. |
| `seL4_CapRights_t` | `rights` | The rights inherited by the new capability. |

**Return value:** A return value of `0` indicates success. A non-zero value indicates that an error occurred.

| Error Code | Possible Cause |
|----|----|
| `seL4_DeleteFirst` | The destination slot contains a capability. |
| `seL4_FailedLookup` | The index or depth of the source or destination is invalid . Or, `src_root` is a CPtr to a capability of the wrong type. Or, the source slot is empty. |
| `seL4_IllegalOperation` | The `_service` is a CPtr to a capability of the wrong type. Or, the source capability cannot be derived . |
| `seL4_InvalidCapability` | The `_service` is a CPtr to a capability of the wrong type. |
| `seL4_RangeError` | The `dest_depth` or `src_depth` is invalid . |
| `seL4_RevokeFirst` | The source capability cannot be derived . |
