# Container Data Structures

## Macros

- [`#define DRTABLE_INVALID_INDEX ((ptr_uint_t) - 1)`](https://dynamorio.org/group__drcontainers.html#gaeaba87af31694a825496218053177d64)

## Enumerations

- [`enum drtable_flags_t { DRTABLE_MEM_REACHABLE = 0x1, DRTABLE_MEM_32BIT = 0x2, DRTABLE_ALLOC_COMPACT = 0x4 }`](https://dynamorio.org/group__drcontainers.html#gabdc8e2396ab8607a7e4c1e5f05c588c3)
- [`enum hash_type_t { HASH_INTPTR, HASH_STRING, HASH_STRING_NOCASE, HASH_CUSTOM }`](https://dynamorio.org/group__drcontainers.html#ga2cde78f27c3374749c462a5d58a5e38e)
- [`enum hasthable_persist_flags_t { DR_HASHPERS_PAYLOAD_IS_POINTER = 0x0001, DR_HASHPERS_CLONE_PAYLOAD = 0x0002, DR_HASHPERS_REBASE_KEY = 0x0004, DR_HASHPERS_ONLY_IN_RANGE = 0x0008, DR_HASHPERS_ONLY_PERSISTED = 0x0010 }`](https://dynamorio.org/group__drcontainers.html#gae4d7584cf61da0c9d25d40a2cbdbb4f5)

## Macro Definition Documentation

### `#define DRTABLE_INVALID_INDEX ((ptr_uint_t) - 1)`

Invalid index of drtable

## Enumeration Type Documentation

### `enum drtable_flags_t`

Flags used for drtable_create

**Enumerator:**

- `DRTABLE_MEM_REACHABLE`: allocated table entries must be reachable from code cache
- `DRTABLE_MEM_32BIT`: Allocates table entries from the addresss space that can be converted to a 32-bit int.
- `DRTABLE_ALLOC_COMPACT`: Allocates table entries as compactly as possible, which may return indics in a random order.

## Function Documentation

### `void* drtable_create(ptr_uint_t capacity, size_t entry_size, uint flags, bool synch, void(*)(ptr_uint_t idx, void *entry, void *user_data) free_entry_func)`

Creates a drtable with the given parameters.

**Parameters:**

- [in] `capacity`: The approximate number of entries for the table. The capacity is only a suggestion for better memory usage.
- [in] `entry_size`: The size of each table entry, which should be greater than 0 and smaller than USHRT_MAX (65535).
- [in] `flags`: The flags to specify the features of the table.
- [in] `synch`: Whether to synchronize each operation. Even when `synch` is false, the table's lock is initialized and can be used via [drtable_lock()](https://dynamorio.org/group__drcontainers.html#gad164ad428e8e5d8927cd6ff0bb5566b5) and [drtable_unlock()](https://dynamorio.org/group__drcontainers.html#gab138f40390422527895eda77fb2d2dbb), allowing the caller to extend synchronization beyond just the operation in question.
- [in] `free_entry_func`: The callback for freeing each table entry. Leave it NULL if no callback is needed.

### `bool drvector_append(drvector_t *vec, void *data)`

Adds a new entry to the end of the vector, resizing it if necessary. If [drvector_set_entry()](https://dynamorio.org/group__drcontainers.html#ga70494a642307dd41ad8b6a754fcea9c8) has been called, this will add to the index beyond the last index passed to [drvector_set_entry()](https://dynamorio.org/group__drcontainers.html#ga70494a642307dd41ad8b6a754fcea9c8).

### `bool hashtable_add(hashtable_t *table, void *key, void *payload)`

Adds a new entry. Returns false if an entry for `key` already exists.

> [!NOTE]
> Never use NULL as a payload as that is used for a lookup failure.
