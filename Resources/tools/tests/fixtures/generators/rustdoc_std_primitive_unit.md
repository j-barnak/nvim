# Primitive Type unit

Since 1.0.0

The `()` type, also called “unit”.

The `()` type has exactly one value `()`, and is used when there is no other meaningful value that could be returned. `()` is most commonly seen implicitly: functions without a `-> ...` implicitly have return type `()`, that is, these are equivalent:

``` rust
fn long() -> () {}

fn short() {}
```

## Trait Implementations

### `impl ConstParamTy_ for ()`

[Source](https://doc.rust-lang.org/src/core/marker.rs.html#1119-1128)

### `impl Debug for ()`

1.0.0 · [Source](https://doc.rust-lang.org/src/core/fmt/mod.rs.html#3133)

#### `fn fmt(&self, f: &mut Formatter<'_>) -> Result<(), Error>`

[Source](https://doc.rust-lang.org/src/core/fmt/mod.rs.html#3135)

Formats the value using the given formatter. [Read more](https://doc.rust-lang.org/std/fmt/trait.Debug.html#tymethod.fmt)

### `impl Default for ()`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/default.rs.html#164)

#### `fn default()`

[Source](https://doc.rust-lang.org/src/core/default.rs.html#164)

Returns the default value of `()`

## Blanket Implementations

### `impl<T> From<T> for T`

[Source](https://doc.rust-lang.org/src/core/convert/mod.rs.html#787)

#### `fn from(t: T) -> T`

[Source](https://doc.rust-lang.org/src/core/convert/mod.rs.html#790)

Returns the argument unchanged.
