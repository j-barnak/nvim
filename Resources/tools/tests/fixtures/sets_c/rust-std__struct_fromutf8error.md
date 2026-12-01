# Struct std::string::FromUtf8Error

[std](https://doc.rust-lang.org/std/index.html)::[string](https://doc.rust-lang.org/std/string/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/string.rs.html#391)

``` rust
pub struct FromUtf8Error { /* private fields */ }
```

A possible error value when converting a `String` from a UTF-8 byte vector.

This type is the error type for the [`from_utf8`](https://doc.rust-lang.org/std/string/struct.String.html#method.from_utf8) method on [`String`](https://doc.rust-lang.org/std/string/struct.String.html). It is designed in such a way to carefully avoid reallocations: the [`into_bytes`](https://doc.rust-lang.org/std/string/struct.FromUtf8Error.html#method.into_bytes) method will give back the byte vector that was used in the conversion attempt.

The [`Utf8Error`](https://doc.rust-lang.org/std/str/struct.Utf8Error.html) type provided by [`std::str`](https://doc.rust-lang.org/core/str/index.html) represents an error that may occur when converting a slice of [`u8`](https://doc.rust-lang.org/std/primitive.u8.html)s to a [`&str`](https://doc.rust-lang.org/std/primitive.str.html). In this sense, it’s an analogue to `FromUtf8Error`, and you can get one from a `FromUtf8Error` through the [`utf8_error`](https://doc.rust-lang.org/std/string/struct.FromUtf8Error.html#method.utf8_error) method.

## Examples

``` rust
// some invalid bytes, in a vector
let bytes = vec![0, 159];

let value = String::from_utf8(bytes);

assert!(value.is_err());
assert_eq!(vec![0, 159], value.unwrap_err().into_bytes());
```

## Implementations

### `impl FromUtf8Error`

[Source](https://doc.rust-lang.org/src/alloc/string.rs.html#2268)

#### `pub fn as_bytes(&self) -> &[u8]`

1.26.0 · [Source](https://doc.rust-lang.org/src/alloc/string.rs.html#2283)

Returns a slice of [`u8`](https://doc.rust-lang.org/std/primitive.u8.html)s bytes that were attempted to convert to a `String`.

##### Examples

``` rust
// some invalid bytes, in a vector
let bytes = vec![0, 159];

let value = String::from_utf8(bytes);

assert_eq!(&[0, 159], value.unwrap_err().as_bytes());
```

#### `pub fn utf8_error(&self) -> Utf8Error`

1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/string.rs.html#2397)

Fetch a `Utf8Error` to get more details about the conversion failure.

The [`Utf8Error`](https://doc.rust-lang.org/std/str/struct.Utf8Error.html) type provided by [`std::str`](https://doc.rust-lang.org/core/str/index.html) represents an error that may occur when converting a slice of [`u8`](https://doc.rust-lang.org/std/primitive.u8.html)s to a [`&str`](https://doc.rust-lang.org/std/primitive.str.html). In this sense, it’s an analogue to `FromUtf8Error`. See its documentation for more details on using it.

##### Examples

``` rust
// some invalid bytes, in a vector
let bytes = vec![0, 159];

let error = String::from_utf8(bytes).unwrap_err().utf8_error();

// the first byte is invalid here
assert_eq!(1, error.valid_up_to());
```

## Trait Implementations

### `impl Clone for FromUtf8Error`

1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/string.rs.html#389)

#### `fn clone(&self) -> FromUtf8Error`

[Source](https://doc.rust-lang.org/src/alloc/string.rs.html#389)

Returns a duplicate of the value. [Read more](https://doc.rust-lang.org/std/clone/trait.Clone.html#tymethod.clone)

#### `fn clone_from(&mut self, source: &Self)`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/142757)) · [Source](https://doc.rust-lang.org/src/core/clone.rs.html#245-247)

Performs copy-assignment from `source`. [Read more](https://doc.rust-lang.org/std/clone/trait.Clone.html#method.clone_from)

### `impl Eq for FromUtf8Error`

1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/string.rs.html#390)

### `impl Error for FromUtf8Error`

1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/string.rs.html#2421)

#### `fn source(&self) -> Option<&(dyn Error + 'static)>`

1.30.0 · [Source](https://doc.rust-lang.org/src/core/error.rs.html#111)

Returns the lower-level source of this error, if any. [Read more](https://doc.rust-lang.org/std/error/trait.Error.html#method.source)

#### `fn description(&self) -> &str`

1.0.0 · [Source](https://doc.rust-lang.org/src/core/error.rs.html#137)

> [!WARNING]
> Deprecated since 1.42.0: use the Display impl or to_string()

[Read more](https://doc.rust-lang.org/std/error/trait.Error.html#method.description)

#### `fn cause(&self) -> Option<&dyn Error>`

1.0.0 · [Source](https://doc.rust-lang.org/src/core/error.rs.html#147)

> [!WARNING]
> Deprecated since 1.33.0: replaced by Error::source, which can support downcasting

#### `fn provide<'a>(&'a self, request: &mut Request<'a>)`

[Source](https://doc.rust-lang.org/src/core/error.rs.html#260)

> [!WARNING]
> This is a nightly-only experimental API. (`error_generic_member_access` [#99301](https://github.com/rust-lang/rust/issues/99301))

Provides type-based access to context intended for error reports. [Read more](https://doc.rust-lang.org/std/error/trait.Error.html#method.provide)

## Auto Trait Implementations

### `impl Freeze for FromUtf8Error`

### `impl RefUnwindSafe for FromUtf8Error`

### `impl Send for FromUtf8Error`

### `impl Sync for FromUtf8Error`

### `impl Unpin for FromUtf8Error`

### `impl UnsafeUnpin for FromUtf8Error`

### `impl UnwindSafe for FromUtf8Error`

## Blanket Implementations

### `impl<T> Any for T where T: 'static + ?Sized,`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#141)

#### `fn type_id(&self) -> TypeId`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#142)

Gets the `TypeId` of `self`. [Read more](https://doc.rust-lang.org/std/any/trait.Any.html#tymethod.type_id)

### `impl<T> CloneToUninit for T where T: Clone,`

[Source](https://doc.rust-lang.org/src/core/clone.rs.html#648)

#### `unsafe fn clone_to_uninit(&self, dest: *mut u8)`

[Source](https://doc.rust-lang.org/src/core/clone.rs.html#650)

> [!WARNING]
> This is a nightly-only experimental API. (`clone_to_uninit` [#126799](https://github.com/rust-lang/rust/issues/126799))

Performs copy-assignment from `self` to `dest`. [Read more](https://doc.rust-lang.org/std/clone/trait.CloneToUninit.html#tymethod.clone_to_uninit)

### `impl<T, U> Into<U> for T where U: From<T>,`

[Source](https://doc.rust-lang.org/src/core/convert/mod.rs.html#769-771)

#### `fn into(self) -> U`

[Source](https://doc.rust-lang.org/src/core/convert/mod.rs.html#779)

Calls `U::from(self)`.

That is, this conversion is whatever the implementation of [`From<T> for U`](https://doc.rust-lang.org/std/convert/trait.From.html) chooses to do.
