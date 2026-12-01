# Module std::vec

[std](https://doc.rust-lang.org/std/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/alloc/lib.rs.html#268)

A contiguous growable array type with heap-allocated contents, written `Vec<T>`.

Vectors have *O*(1) indexing, amortized *O*(1) push (to the end) and *O*(1) pop (from the end).

Vectors ensure they never allocate more than `isize::MAX` bytes.

## Examples

You can explicitly create a [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html) with [`Vec::new`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.new):

``` rust
let v: Vec<i32> = Vec::new();
```

…or by using the [`vec!`](https://doc.rust-lang.org/std/macro.vec.html) macro:

``` rust
let v: Vec<i32> = vec![];

let v = vec![1, 2, 3, 4, 5];

let v = vec![0; 10]; // ten zeroes
```

You can [`push`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.push) values onto the end of a vector (which will grow the vector as needed):

``` rust
let mut v = vec![1, 2];

v.push(3);
```

Popping values works in much the same way:

``` rust
let mut v = vec![1, 2];

let two = v.pop();
```

Vectors also support indexing (through the [`Index`](https://doc.rust-lang.org/std/ops/trait.Index.html) and [`IndexMut`](https://doc.rust-lang.org/std/ops/trait.IndexMut.html) traits):

``` rust
let mut v = vec![1, 2, 3];
let three = v[2];
v[1] = v[1] + 5;
```

## Memory layout

A [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html) conceptually consists of a raw pointer `ptr` to the start of the allocation, a length `len`, a capacity `cap`, and an allocator `alloc`. While the exact fields and their order are not specified, a [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html) can be converted to and from these parts using [`Vec::into_raw_parts_with_allocator`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.into_raw_parts_with_allocator), [`Vec::from_raw_parts_in`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.from_raw_parts_in), [`Vec::into_raw_parts`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.into_raw_parts), and [`Vec::from_raw_parts`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.from_raw_parts), as well as their [`NonNull`](https://doc.rust-lang.org/std/ptr/struct.NonNull.html)-based versions.

The parts of a [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html) have the following invariants:

- If [`size_of::<T>()`](https://doc.rust-lang.org/std/mem/fn.size_of.html) and `cap` are non-zero, then:

  - `ptr` must point to the start of a memory block [*currently allocated*](https://doc.rust-lang.org/std/alloc/trait.Allocator.html#currently-allocated-memory) via `alloc`.
  - [`Layout::array::<T>(cap)`](https://doc.rust-lang.org/std/alloc/struct.Layout.html#method.array) must [*fit*](https://doc.rust-lang.org/std/alloc/trait.Allocator.html#memory-fitting) the memory block of `ptr`. In particular,
    - `T` must have the same alignment as the [`Layout`](https://doc.rust-lang.org/std/alloc/struct.Layout.html) `ptr` was allocated with, and
    - `size_of::<T>() * cap` must be at least the size of the [`Layout`](https://doc.rust-lang.org/std/alloc/struct.Layout.html) `ptr` was allocated with, and at most the size of the allocation returned the allocator.
  - `size_of::<T>() * cap` must be at most [`isize::MAX`](https://doc.rust-lang.org/std/primitive.isize.html#associatedconstant.MAX). See the safety documentation of [`pointer::offset`](https://doc.rust-lang.org/std/primitive.pointer.html#method.offset).

- If [`size_of::<T>()`](https://doc.rust-lang.org/std/mem/fn.size_of.html) or `cap` is zero, then `ptr` must be any sufficiently aligned non-null pointer.

  NOTE: `ptr` will not be passed to the allocator for deallocation by the destructor of [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html) in this case. Thus, it is unwise to use a pointer acquired from the allocator for this, as overallocated memory may end up being leaked. Use [`ptr::dangling`](https://doc.rust-lang.org/std/ptr/fn.dangling.html) instead.

- The following must always be satisfied:

  - `len` needs to be less than or equal to `cap`.
  - At `ptr`, there are at least `len` valid values of type `T`, laid out contiguously (like an array). These values are considered owned by the [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html).

It is sound to create a [`Vec`](https://doc.rust-lang.org/std/vec/struct.Vec.html) from parts that satisfy these invariants.

Conversely, the memory backing `ptr` obtained from [`Vec::as_mut_ptr`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.as_mut_ptr) or [`Vec::into_raw_parts_with_allocator`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.into_raw_parts_with_allocator)-like methods may be deallocated using the allocator, with layout [`Layout::array::<T>(cap)`](https://doc.rust-lang.org/std/alloc/struct.Layout.html#method.array), provided that [`size_of::<T>()`](https://doc.rust-lang.org/std/mem/fn.size_of.html) or `cap` is non-zero. To automatically handle the case where the allocation is zero-sized, it is recommended to use [`Vec::from_raw_parts_in`](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.from_raw_parts_in), instead of manually deallocating.

## Structs

- [Drain](https://doc.rust-lang.org/std/vec/struct.Drain.html): A draining iterator for `Vec<T>`.
- [ExtractIf](https://doc.rust-lang.org/std/vec/struct.ExtractIf.html): An iterator which uses a closure to determine if an element should be removed.
- [IntoIter](https://doc.rust-lang.org/std/vec/struct.IntoIter.html): An iterator that moves out of a vector.
- [Splice](https://doc.rust-lang.org/std/vec/struct.Splice.html): A splicing iterator for `Vec`.
- [Vec](https://doc.rust-lang.org/std/vec/struct.Vec.html): A contiguous growable array type, written as `Vec<T>`, short for ‘vector’.
- [PeekMut](https://doc.rust-lang.org/std/vec/struct.PeekMut.html) (Experimental): Structure wrapping a mutable reference to the last item in a `Vec`.
