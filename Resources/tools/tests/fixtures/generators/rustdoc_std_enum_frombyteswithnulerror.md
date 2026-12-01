# Enum std::ffi::FromBytesWithNulError

[std](https://doc.rust-lang.org/std/index.html)::[ffi](https://doc.rust-lang.org/std/ffi/index.html) · 1.10.0 · [Source](https://doc.rust-lang.org/src/core/ffi/c_str.rs.html#129)

``` rust
pub enum FromBytesWithNulError {
    InteriorNul {
        position: usize,
    },
    NotNulTerminated,
}
```

An error indicating that a nul byte was not in the expected position.

The slice used to create a [`CStr`](https://doc.rust-lang.org/std/ffi/struct.CStr.html) must have one and only one nul byte, positioned at the end.

This error is created by the [`CStr::from_bytes_with_nul`](https://doc.rust-lang.org/std/ffi/struct.CStr.html#method.from_bytes_with_nul) method. See its documentation for more.

## Examples

``` rust
use std::ffi::{CStr, FromBytesWithNulError};

let _: FromBytesWithNulError = CStr::from_bytes_with_nul(b"f\0oo").unwrap_err();
```

## Variants

### `InteriorNul`

Since 1.64.0

Data provided contains an interior nul byte at byte `position`.

#### Fields

##### `position: usize`

The position of the interior nul byte.

### `NotNulTerminated`

Since 1.64.0

Data provided is not nul terminated.

## Trait Implementations

### `impl Clone for FromBytesWithNulError`

1.64.0 · [Source](https://doc.rust-lang.org/src/core/ffi/c_str.rs.html#127)

#### `fn clone(&self) -> FromBytesWithNulError`

[Source](https://doc.rust-lang.org/src/core/ffi/c_str.rs.html#127)

Returns a duplicate of the value. [Read more](https://doc.rust-lang.org/std/clone/trait.Clone.html#tymethod.clone)

## Auto Trait Implementations

### `impl Freeze for FromBytesWithNulError`

## Blanket Implementations

### `impl<T> Any for T where T: 'static + ?Sized,`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#141)

#### `fn type_id(&self) -> TypeId`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#142)

Gets the `TypeId` of `self`. [Read more](https://doc.rust-lang.org/std/any/trait.Any.html#tymethod.type_id)
