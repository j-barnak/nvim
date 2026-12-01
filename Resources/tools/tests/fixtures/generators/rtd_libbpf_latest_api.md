# LIBBPF API

## Error Handling

When libbpf is used in “libbpf 1.0 mode”, API functions can return errors in one of two ways.

You can set “libbpf 1.0” mode with the following line:

```
libbpf_set_strict_mode(LIBBPF_STRICT_DIRECT_ERRS | LIBBPF_STRICT_CLEAN_PTRS);
```

If the function returns an error code directly, it uses 0 to indicate success and a negative error code to indicate what caused the error. In this case the error code should be checked directly from the return, you do not need to check errno.

For example:

```
err = some_libbpf_api_with_error_return(...);
if (err < 0) {
    /* Handle error accordingly */
}
```

If the function returns a pointer, it will return NULL to indicate there was an error. In this case errno should be checked for the error code.

For example:

```
ptr = some_libbpf_api_returning_ptr();
if (!ptr) {
    /* note no minus sign for EINVAL and E2BIG below */
    if (errno == EINVAL) {
       /* handle EINVAL error */
    } else if (errno == E2BIG) {
       /* handle E2BIG error */
    }
}
```

## libbpf.h

**Functions**

### `LIBBPF_API __u32 libbpf_major_version (void)`

**libbpf_major_version()** provides the major version of libbpf.

**Returns:** An integer, the major version number

### `LIBBPF_API int libbpf_strerror (int err, char *buf, size_t size)`

**libbpf_strerror()** converts the provided error code into a human-readable string.

**Parameters:**

- **err** – The error code to convert
- **buf** – Pointer to a buffer where the error message will be stored
- **size** – The number of bytes in the buffer

**Returns:** 0, on success; negative error code, otherwise

### `LIBBPF_API int bpf_object__pin_programs (struct bpf_object *obj, const char *path)`

### `LIBBPF_API int libbpf_num_possible_cpus (void)`

**libbpf_num_possible_cpus()** is a helper function to get the number of possible CPUs that the host kernel supports and expects.

Example usage:

```
int ncpus = libbpf_num_possible_cpus();
if (ncpus < 0) {
     // error handling
}
long values[ncpus];
bpf_map_lookup_elem(per_cpu_map_fd, key, values);
```

**Returns:** number of possible CPUs; or error code on failure

**Defines**

### `bpf_object_open_opts__last_field btf_module_allowlist_cnt`

**Enums**

### `enum bpf_prog_load_strategy`

The program load strategy:

- BPF_PROG_LOAD_STRATEGY_DISABLED: the program is not loaded.
- BPF_PROG_LOAD_STRATEGY_AUTO: the program is autoloaded when the bpf_object is loaded.
- BPF_PROG_LOAD_STRATEGY_MANUAL: the program is loaded and attached manually. It is skipped by the skeleton’s auto-attach, whatever its autoattach setting is.

*Values:*

#### `enumerator BPF_PROG_LOAD_STRATEGY_DISABLED = 0`

#### `enumerator BPF_PROG_LOAD_STRATEGY_AUTO`

#### `enumerator BPF_PROG_LOAD_STRATEGY_MANUAL`

## xsk.h

> [!WARNING]
> doxygenfile: Cannot find file “xsk.h
