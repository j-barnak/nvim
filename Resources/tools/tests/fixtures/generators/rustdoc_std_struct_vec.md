# Struct std::vec::Vec

[std](https://doc.rust-lang.org/std/index.html)::[vec](https://doc.rust-lang.org/std/vec/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#442-445)

``` rust
pub struct Vec<T, A = Global>
where
    A: Allocator,
{ /* private fields */ }
```

A contiguous growable array type, written as `Vec<T>`, short for ‘vector’.

## Examples

``` rust
let mut vec = Vec::new();
vec.push(1);
vec.push(2);

assert_eq!(vec.len(), 2);
assert_eq!(vec[0], 1);

assert_eq!(vec.pop(), Some(2));
assert_eq!(vec.len(), 1);

vec[0] = 7;
assert_eq!(vec[0], 7);

vec.extend([1, 2, 3]);

for x in &vec {
    println!("{x}");
}
assert_eq!(vec, [7, 1, 2, 3]);
```

## Implementations

### `impl<T> Vec<T>`

[Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#454)

#### `pub fn try_with_capacity(capacity: usize) -> Result<Vec<T>, TryReserveError>`

[Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#549)

> [!WARNING]
> This is a nightly-only experimental API. (`try_with_capacity` [#91913](https://github.com/rust-lang/rust/issues/91913))

Constructs a new, empty `Vec<T>` with at least the specified capacity.

The vector will be able to hold at least `capacity` elements without reallocating. This method is allowed to allocate for more elements than `capacity`. If `capacity` is zero, the vector [will not allocate](https://doc.rust-lang.org/std/vec/index.html#memory-layout).

##### Errors

Returns an error if the capacity exceeds `isize::MAX` *bytes*, or if the allocator reports allocation failure.

### `impl<T, A> Vec<T, A> where A: Allocator,`

[Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#878)

#### `pub fn push(&mut self, value: T)`

1.0.0 (const: [unstable](https://github.com/rust-lang/rust/issues/79597)) · [Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#962)

Appends an element to the back of a collection.

##### Panics

Panics if the new capacity exceeds `isize::MAX` *bytes*.

##### Examples

``` rust
let mut vec = vec![1, 2];
vec.push(3);
assert_eq!(vec, [1, 2, 3]);
```

##### Time complexity

Takes amortized *O*(1) time. If the vector’s length would exceed its capacity after the push, *O*(*capacity*) time is taken to copy the vector’s elements to a larger allocation. This expensive operation is offset by the *capacity* *O*(1) insertions it allows.

#### `pub fn drain<R>(&mut self, range: R) -> Drain<'_, T, A> where A: AllocatorNightly, R: RangeBounds<usize>,`

1.6.0 · [Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#2974-2977)

Removes the subslice indicated by the given range from the vector, returning a double-ended iterator over the removed subslice.

If the iterator is dropped before being fully consumed, it drops the remaining removed elements.

The returned iterator keeps a mutable borrow on the vector to optimize its implementation.

##### Panics

Panics if the range has `start_bound > end_bound`, or, if the range is bounded on either end and past the length of the vector.

##### Leaking

If the returned iterator goes out of scope without being dropped (due to [`mem::forget`](https://doc.rust-lang.org/std/mem/fn.forget.html), for example), the vector may have lost and leaked elements arbitrarily, including elements outside the range.

##### Examples

``` rust
let mut v = vec![1, 2, 3];
let u: Vec<_> = v.drain(1..).collect();
assert_eq!(v, &[1]);
assert_eq!(u, &[2, 3]);

// A full range clears the vector, like `clear()` does
v.drain(..);
assert_eq!(v, &[]);
```

## Trait Implementations

### `impl<T, A> Clone for Vec<T, A> where T: Clone, A: Allocator + Clone,`

1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#3832)

#### `fn clone(&self) -> Vec<T, A>`

[Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#3838)

Creates a new `Vec` by deep-copying the contents of an existing `Vec`.

This method will allocate a new `Vec` and `clone` all of `self`’s contents into it. The capacity of the duplicate `Vec` is not forced to match the capacity of the original.

#### `fn clone_from(&mut self, source: &Vec<T, A>)`

[Source](https://doc.rust-lang.org/src/alloc/vec/mod.rs.html#3865)

Overwrites the contents of `self` with a clone of the contents of `source`.

This method is preferred over simply assigning `source.clone()` to `self`, as it avoids reallocation if possible. Additionally, if the element type `T` overrides `clone_from()`, this will reuse the resources of `self`’s elements as well.

##### Examples

``` rust
let x = vec![5, 6, 7];
let mut y = vec![8, 9, 10];
let yp: *const i32 = y.as_ptr();

y.clone_from(&x);

// The value is the same
assert_eq!(x, y);

// And no reallocation occurred
assert_eq!(yp, y.as_ptr());
```

## Auto Trait Implementations

### `impl<T, A> Freeze for Vec<T, A> where A: Freeze,`

## Blanket Implementations

### `impl<T> Any for T where T: 'static + ?Sized,`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#141)

#### `fn type_id(&self) -> TypeId`

[Source](https://doc.rust-lang.org/src/core/any.rs.html#142)

Gets the `TypeId` of `self`. [Read more](https://doc.rust-lang.org/std/any/trait.Any.html#tymethod.type_id)
