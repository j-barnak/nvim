# Trait std::default::Default

[std](https://doc.rust-lang.org/std/index.html)::[default](https://doc.rust-lang.org/std/default/index.html) · 1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/default.rs.html#107)

``` rust
pub trait Default: Sized {
    // Required method
    fn default() -> Self;
}
```

A trait for giving a type a useful default value.

Sometimes, you want to fall back to some kind of default value, and don’t particularly care what it is. This comes up often with `struct`s that define a set of options:

``` rust
struct SomeOptions {
    foo: i32,
    bar: f32,
}
```

How can we define some default values? You can use `Default`:

``` rust
#[derive(Default)]
struct SomeOptions {
    foo: i32,
    bar: f32,
}

fn main() {
    let options: SomeOptions = Default::default();
}
```

Now, you get all of the default values. Rust implements `Default` for various primitive types.

If you want to override a particular option, but still retain the other defaults:

``` rust
fn main() {
    let options = SomeOptions { foo: 42, ..Default::default() };
}
```

### Derivable

This trait can be used with `#[derive]` if all of the type’s fields implement `Default`. When `derive`d, it will use the default value for each field’s type.

#### `enum`s

When using `#[derive(Default)]` on an `enum`, you need to choose which unit variant will be default. You do this by placing the `#[default]` attribute on the variant.

``` rust
#[derive(Default)]
enum Kind {
    #[default]
    A,
    B,
    C,
}
```

You cannot use the `#[default]` attribute on non-unit or non-exhaustive variants.

The `#[default]` attribute was stabilized in Rust 1.62.0.

### How can I implement `Default`?

Provide an implementation for the `default()` method that returns the value of your type that should be the default:

``` rust
enum Kind {
    A,
    B,
    C,
}

impl Default for Kind {
    fn default() -> Self { Kind::A }
}
```

## Examples

``` rust
#[derive(Default)]
struct SomeOptions {
    foo: i32,
    bar: f32,
}
```

## Required Methods

#### `fn default() -> Self`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/default.rs.html#139)

Returns the “default value” for a type.

Default values are often some kind of initial value, identity value, or anything else that may make sense as a default.

##### Examples

Using built-in default values:

``` rust
let i: i8 = Default::default();
let (x, y): (Option<String>, f64) = Default::default();
let (a, b, (c, d)): (i32, u32, (bool, bool)) = Default::default();
```

Making your own:

``` rust
enum Kind {
    A,
    B,
    C,
}

impl Default for Kind {
    fn default() -> Self { Kind::A }
}
```

## Dyn Compatibility

This trait is **not** [dyn compatible](https://doc.rust-lang.org/1.100.1/reference/items/traits.html#dyn-compatibility).

*In older versions of Rust, dyn compatibility was called "object safety".*

## Implementors

### `impl Default for &CStr`

1.10.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/ffi/c_str.rs.html#182)

### `impl Default for &OsStr`

1.9.0 · [Source](https://doc.rust-lang.org/src/std/ffi/os_str.rs.html#1541-1547)

### `impl Default for &mut str`

1.28.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/str/mod.rs.html#3295)

### `impl Default for &str`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/str/mod.rs.html#3285)

### `impl Default for ()`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/143894)) · [Source](https://doc.rust-lang.org/src/core/default.rs.html#164)

### `impl Default for Abi`

[Source](https://doc.rust-lang.org/src/core/mem/type_info.rs.html#240)

### `impl<'a, K, V> Default for std::collections::btree_map::Iter<'a, K, V> where K: 'a, V: 'a,`

1.70.0 · [Source](https://doc.rust-lang.org/src/alloc/collections/btree/map.rs.html#387)

### `impl<'a, K, V> Default for std::collections::btree_map::IterMut<'a, K, V> where K: 'a, V: 'a,`

1.70.0 · [Source](https://doc.rust-lang.org/src/alloc/collections/btree/map.rs.html#425)
