# kAFL/Nyx Hypercall API

For fuzzing in kAFL/Nyx, the guest VM issues special hypercalls to bootstrap and coordinate the execution of the fuzzing harness with the fuzzer frontend.

This approach offers a minimal low-level interface that can be used to take control and start injecting inputs at any point in VM guest execution.

The hypercall API can be found in the [nyx_api.h](https://github.com/IntelLabs/kafl.targets/blob/master/nyx_api.h) C header.

The following hypercalls should be prefixed by `HYPERCALL_KAFL_`.

## Essential hypercalls

### `ACQUIRE` / `RELEASE`

They are used to:

- enable / disable feedback collection
- perform the initial handshake with the host frontend

**Example**

``` c
// 🤝 kAFL handshake 
kAFL_hypercall(HYPERCALL_KAFL_ACQUIRE, 0);
kAFL_hypercall(HYPERCALL_KAFL_RELEASE, 0);
// kAFL configuration, filters, etc...
// 🟢 Enable feedback collection
kAFL_hypercall(KAFL_HYPERCALL_ACQUIRE);
// ⚡call target func ...
// ⚪ Disable feedback collection
kAFL_hypercall(KAFL_HYPERCALL_RELEASE);
```

> [!NOTE]
> - The `ACQUIRE` hypercall generally mark the start and stop of a single execution.
> - Reaching `RELEASE` generally means the execution is done with no errors.
> - In the newer Nyx backend, reaching the `RELEASE` hypercall will automatically restore a guest snapshot.

### `GET_PAYLOAD`

This hypercall is not actually getting the payload but instead telling Qemu where to write the payload by providing it the payload’s guest address.

Qemu will `mmap()` this buffer to make it shared with the fuzzer frontend.

> [!WARNING]
> - The guest must take care to allocate a sufficiently large buffer and make it page-aligned.
> - The guest must make sure the page is located in resident memory (no pagefaults required).

**Linux**

**Example**

``` c
#include <unistd.h>
#include <stdlib.h>
#include <sys/mman.h>

// allocate page aligned 64KB buffer
long page_size = sysconf(_SC_PAGESIZE);
size_t buffer_size = 64 * 1024;
kAFL_payload *payload_buffer = aligned_alloc((size_t)page_size, buffer_size);
// ensure in resident memory
mlock(payload_buffer, buffer_size);
// ↔️ mmap shared buffer between QEMU and the fuzzer
kAFL_hypercall(HYPERCALL_KAFL_GET_PAYLOAD, (uintptr_t)payload_buffer);
```

**Windows**

**Example**

``` c
#include <windows.h>

// allocate page aligned 64KB buffer
// VirtualAlloc garantees a page aligned allocation
SIZE_T buffer_size = 64 * 1024;
kAFL_payload *payload_buffer  = VirtualAlloc(NULL, buffer_size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
// ensure in resident memory
VirtualLock(payload_buffer, buffer_size);
// ↔️ mmap shared buffer between QEMU and the fuzzer
kAFL_hypercall(HYPERCALL_KAFL_GET_PAYLOAD, (uintptr_t)payload_buffer);
```

**kAFL_payload struct**

``` c
typedef struct {
  int32_t size;
  uint8_t data[];
} kAFL_payload;
```

### `SET_AGENT_CONFIG`

Tells QEMU about capabilities of the agent harness and set custom tracing options.

**Example**

``` c
agent_config_t agent_config = {
    .agent_magic = NYX_AGENT_MAGIC,
    .agent_version = NYX_AGENT_VERSION,
    // customize agent tracing options
    .agent_non_reload_mode = 1,
};
kAFL_hypercall(HYPERCALL_KAFL_SET_AGENT_CONFIG, (uintptr_t)&agent_config);
```

**agent_config_t struct**

``` c
typedef struct {
  // TODO
  uint32_t agent_magic;
  // TODO
  uint32_t agent_version;
  // TODO
  uint8_t agent_timeout_detection;
  // The agent will perform the tracing. Disable host Intel-PT tracing.
  uint8_t agent_tracing;
  // TODO
  uint8_t agent_ijon_tracing;
  // Disable [`reload`](fuzzer_configuration.md#reload) mode
  uint8_t agent_non_reload_mode;
  // When using software instrumentation, define our own bitmap
  uint64_t trace_buffer_vaddr;
  // TODO
  uint64_t ijon_trace_buffer_vaddr;
  // TODO
  uint32_t coverage_bitmap_size;
  // TODO
  uint32_t input_buffer_size;
  // TODO
  uint8_t dump_payloads; /* set by hypervisor */
} agent_config_t;
```

> [!IMPORTANT]
> This call is required as part of the kAFL initialization protocol.
>
> Otherwise you will get this error: `Guest ABORT: KVM_EXIT_KAFL_SET_AGENT_CONFIG was not called`

## Utility functions

A set of additional utility functions have been built on top of kAFL hypercalls and made available in the [`nyx_api.h`](https://github.com/IntelLabs/kafl.targets/blob/master/nyx_api.h) for convenience.

### `habort`

**Definition**

``` c
static void habort(char* msg);
```

Convenience function to abort execution.

**Example**

``` c
habort("Host payload size too large!");
```

### `hprintf`

**Definition**

``` c
static void hprintf(const char * format, ...);
```

This function is the equivalent of [`printf`](https://cplusplus.com/reference/cstdio/printf/), accepting with variadic arguments, but using the [`KAFL_HYPERCALL_PRINTF`](#printf) as printing backend.

**Example**

``` c
hprintf("kAFL: Address of payload buffer %lp...\n", payload_buffer);
```

## Untested and not fully integrated

- `PANIC_EXTENDED` – a mix of PANIC and HPRINTF, raises a bug while also forwarding a pointer to a C string. Untested.
- `CREATE_TMP_SNAPSHOT` – create an incremental snapshot and continue fuzzing from current position. Frontend and harness have to support this.
- `DEBUG_TMP_SNAPSHOT` – debug version of incremental snapshot
- `NESTED_*` - roughly equivalent hypercalls for use with nested virtualization (when agent is a L2 guest)

## Deprecated

- `GET_PROGRAM` / `GET_ARGV`: was using to send a host target into the guest to be executed. Replaced by the more flexible kAFL `sharedir` feature.
- `INFO`: was used to dump and push guest information to the host. Replaced by [`PRINTF`](#printf).
- `PRINTK_ADDR` / `PRINTK`: submit the pointer of a `printk()`-like logging function. Qemu will rewrite this with a `PRINTK` hypercall which can interpret `printk()` args.
- `TIMEOUT`: TODO
