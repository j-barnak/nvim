# Struct std::ops::Range

[std](https://doc.rust-lang.org/std/index.html)::[ops](https://doc.rust-lang.org/std/ops/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/core/ops/range.rs.html#86)

``` rust
pub struct Range<Idx> {
    pub start: Idx,
    pub end: Idx,
}
```

A (half-open) range bounded inclusively below and exclusively above (`start..end`).

The range `start..end` contains all values with `start <= x < end`. It is empty if `start >= end`.

Note that this type is not suited to represent all possible ranges. For example, `Range<u8>` cannot represent the range that covers all of `u8`. Use [`(Bound<T>, Bound<T>)`](https://doc.rust-lang.org/std/ops/enum.Bound.html) if you need a type that can store an arbitrary range.

## Examples

The `start..end` syntax is a `Range`:

``` rust
assert_eq!((3..5), std::ops::Range { start: 3, end: 5 });
assert_eq!(3 + 4 + 5, (3..6).sum());
```

``` rust
let arr = [0, 1, 2, 3, 4];
assert_eq!(arr[ ..  ], [0, 1, 2, 3, 4]);
assert_eq!(arr[ .. 3], [0, 1, 2      ]);
assert_eq!(arr[ ..=3], [0, 1, 2, 3   ]);
assert_eq!(arr[1..  ], [   1, 2, 3, 4]);
assert_eq!(arr[1.. 3], [   1, 2      ]); // This is a `Range`
assert_eq!(arr[1..=3], [   1, 2, 3   ]);
```

## Fields

### `start: Idx`

The lower bound of the range (inclusive).

### `end: Idx`

The upper bound of the range (exclusive).

## Implementations

### `impl<Idx> Range<Idx> where Idx: PartialOrd,`

[Source](https://doc.rust-lang.org/src/core/ops/range.rs.html#105)

#### `pub fn contains<U>(&self, item: &U) -> bool where Idx: PartialOrd<U>, U: PartialOrd<Idx> + ?Sized,`

1.35.0 (const: unstable) · [Source](https://doc.rust-lang.org/src/core/ops/range.rs.html#127-130)

Returns `true` if `item` is contained in the range.

##### Examples

``` rust
assert!(!(3..5).contains(&2));
assert!( (3..5).contains(&3));
assert!( (3..5).contains(&4));
assert!(!(3..5).contains(&5));

assert!(!(3..3).contains(&3));
assert!(!(3..2).contains(&3));

assert!( (0.0..1.0).contains(&0.5));
assert!(!(0.0..1.0).contains(&f32::NAN));
assert!(!(0.0..f32::NAN).contains(&0.5));
assert!(!(f32::NAN..1.0).contains(&0.5));
```

## Trait Implementations

### `impl<Idx> Clone for Range<Idx> where Idx: Clone,`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/118304)) · [Source](https://doc.rust-lang.org/src/core/ops/range.rs.html#84)

#### `fn clone(&self) -> Range<Idx>`

[Source](https://doc.rust-lang.org/src/core/ops/range.rs.html#84)

Returns a duplicate of the value. [Read more](https://doc.rust-lang.org/std/clone/trait.Clone.html#tymethod.clone)

## Auto Trait Implementations

### `impl<Idx> Freeze for Range<Idx> where Idx: Freeze,`

## Blanket Implementations

### `impl<T> Any for T where T: 'static + ?Sized,`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#141)

#### `fn type_id(&self) -> TypeId`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#142)

Gets the `TypeId` of `self`. [Read more](https://doc.rust-lang.org/std/any/trait.Any.html#tymethod.type_id)
