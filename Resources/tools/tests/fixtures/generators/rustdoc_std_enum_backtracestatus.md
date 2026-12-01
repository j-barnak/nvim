# Enum std::backtrace::BacktraceStatus

[std](https://doc.rust-lang.org/std/index.html)::[backtrace](https://doc.rust-lang.org/std/backtrace/index.html) · 1.65.0 · [Source](https://doc.rust-lang.org/src/std/backtrace.rs.html#117-130)

``` rust
#[non_exhaustive]
pub enum BacktraceStatus {
    Unsupported,
    Disabled,
    Captured,
}
```

The current status of a backtrace, indicating whether it was captured or whether it is empty for some other reason.

## Variants (Non-exhaustive)

> [!NOTE] This enum is marked as non-exhaustive
> Non-exhaustive enums could have additional variants added in future. Therefore, when matching against variants of non-exhaustive enums, an extra wildcard arm must be added to account for any future variants.

### `Unsupported`

Since 1.65.0

Capturing a backtrace is not supported, likely because it’s not implemented for the current platform.

### `Disabled`

Since 1.65.0

Capturing a backtrace has been disabled through either the `RUST_LIB_BACKTRACE` or `RUST_BACKTRACE` environment variables.

### `Captured`

Since 1.65.0

A backtrace has been captured and the `Backtrace` should print reasonable information when rendered.

## Trait Implementations

### `impl Debug for BacktraceStatus`

1.65.0 · [Source](https://doc.rust-lang.org/src/std/backtrace.rs.html#116)

#### `fn fmt(&self, f: &mut Formatter<'_>) -> Result`

[Source](https://doc.rust-lang.org/src/std/backtrace.rs.html#116)

Formats the value using the given formatter. [Read more](https://doc.rust-lang.org/std/fmt/trait.Debug.html#tymethod.fmt)

## Auto Trait Implementations

### `impl Freeze for BacktraceStatus`

## Blanket Implementations

### `impl<T> Any for T where T: 'static + ?Sized,`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#141)

#### `fn type_id(&self) -> TypeId`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#142)

Gets the `TypeId` of `self`. [Read more](https://doc.rust-lang.org/std/any/trait.Any.html#tymethod.type_id)
