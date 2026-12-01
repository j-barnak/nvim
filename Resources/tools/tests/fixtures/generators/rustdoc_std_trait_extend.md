# Trait std::iter::Extend

[std](https://doc.rust-lang.org/std/index.html)::[iter](https://doc.rust-lang.org/std/iter/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/core/iter/traits/collect.rs.html#397)

``` rust
pub trait Extend<T> {
    // Required method
    fn extend<I>(&mut self, iter: I)
       where I: IntoIterator<Item = T>;

    // Provided methods
    fn extend_one(&mut self, item: T) { ... }
    fn extend_reserve(&mut self, additional: usize) { ... }
}
```

Extend a collection with the contents of an iterator.

Iterators produce a series of values, and collections can also be thought of as a series of values. The `Extend` trait bridges this gap, allowing you to extend a collection by including the contents of that iterator. When extending a collection with an already existing key, that entry is updated or, in the case of collections that permit multiple entries with equal keys, that entry is inserted.

## Required Methods

#### `fn extend<I>(&mut self, iter: I) where I: IntoIterator<Item = T>,`

1.0.0 · [Source](https://doc.rust-lang.org/src/core/iter/traits/collect.rs.html#416)

Extends a collection with the contents of an iterator.

As this is the only required method for this trait, the [trait-level](https://doc.rust-lang.org/std/iter/trait.Extend.html) docs contain more details.

##### Examples

``` rust
// You can extend a String with some chars:
let mut message = String::from("abc");

message.extend(['d', 'e', 'f'].iter());

assert_eq!("abcdef", &message);
```

## Provided Methods

#### `fn extend_one(&mut self, item: T)`

[Source](https://doc.rust-lang.org/src/core/iter/traits/collect.rs.html#420)

> [!WARNING]
> This is a nightly-only experimental API. (`extend_one` [#72631](https://github.com/rust-lang/rust/issues/72631))

Extends a collection with exactly one element.

## Dyn Compatibility

This trait is **not** [dyn compatible](https://doc.rust-lang.org/1.100.1/reference/items/traits.html#dyn-compatibility).

*In older versions of Rust, dyn compatibility was called "object safety".*

## Implementors

### `impl Extend<()> for ()`

1.28.0 · [Source](https://doc.rust-lang.org/src/core/iter/traits/collect.rs.html#454)

### `impl Extend<AsciiChar> for String`

[Source](https://doc.rust-lang.org/src/alloc/string.rs.html#2657)

### `impl Extend<OsString> for OsString`

1.52.0 · [Source](https://doc.rust-lang.org/src/std/ffi/os_str.rs.html#1817-1824)
