# contents - arch-x86_64 - Xen public headers

## Starting points

- [List of hypercalls](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,xen.h.html#incontents_hcalls)
- [Event Channels](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,event_channel.h.html#incontents_evtchn)
- [Grant Tables](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,grant_table.h.html#incontents_gnttab)

## Functions

- [HYPERVISOR_console_io()](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,xen.h.html#Func_HYPERVISOR_console_io)
- [HYPERVISOR_dm_op()](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,hvm,dm_op.h.html#Func_HYPERVISOR_dm_op)
- [HYPERVISOR_event_channel_op()](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,event_channel.h.html#Func_HYPERVISOR_event_channel_op)

## Structs

- [struct arch_shared_info](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,arch-x86,xen.h.html#Struct_arch_shared_info)
- [struct arch_vcpu_info](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,arch-x86,xen-x86_64.h.html#Struct_arch_vcpu_info)
- [struct blkif_request](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,io,blkif.h.html#Struct_blkif_request)

## Enums and sets of #defines

- [errnoval](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,errno.h.html#Enum_errnoval)
- [event_channel_op](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,event_channel.h.html#Enum_event_channel_op)
- [grant_status](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,grant_table.h.html#Enum_grant_status)

## Typedefs

- [typedef TPMIF_RING_IDX](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,io,tpmif.h.html#Typedef_TPMIF_RING_IDX)
- [typedef XENCONS_RING_IDX](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,io,console.h.html#Typedef_XENCONS_RING_IDX)
- [typedef XENSTORE_RING_IDX](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,io,xs_wire.h.html#Typedef_XENSTORE_RING_IDX)

## Enum values and individual #defines

- [EVTCHNOP_alloc_unbound](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,event_channel.h.html#EnumVal_EVTCHNOP_alloc_unbound)
- [EVTCHNOP_bind_interdomain](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,event_channel.h.html#EnumVal_EVTCHNOP_bind_interdomain)
- [EVTCHNOP_bind_ipi](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,event_channel.h.html#EnumVal_EVTCHNOP_bind_ipi)

## Files

- [include/public/arch-x86/cpufeatureset.h](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,arch-x86,cpufeatureset.h.html)
- [include/public/arch-x86/cpuid.h](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,arch-x86,cpuid.h.html)
- [include/public/arch-x86/guest-acpi.h](https://xenbits.xen.org/docs/unstable/hypercall/x86_64/include,public,arch-x86,guest-acpi.h.html)
