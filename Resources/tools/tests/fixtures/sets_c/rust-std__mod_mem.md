# Module std::mem

[std](https://doc.rust-lang.org/std/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/core/lib.rs.html#271)

Basic functions for dealing with memory, values, and types.

The contents of this module can be seen as belonging to a few families:

- [`drop`](https://doc.rust-lang.org/std/mem/fn.drop.html), [`replace`](https://doc.rust-lang.org/std/mem/fn.replace.html), [`swap`](https://doc.rust-lang.org/std/mem/fn.swap.html), and [`take`](https://doc.rust-lang.org/std/mem/fn.take.html) are safe functions for moving values in particular ways. They are useful in everyday Rust code.

- [`size_of`](https://doc.rust-lang.org/std/mem/fn.size_of.html), [`size_of_val`](https://doc.rust-lang.org/std/mem/fn.size_of_val.html), [`align_of`](https://doc.rust-lang.org/std/mem/fn.align_of.html), [`align_of_val`](https://doc.rust-lang.org/std/mem/fn.align_of_val.html), and [`offset_of`](https://doc.rust-lang.org/std/mem/macro.offset_of.html) give information about the representation of values in memory.

- [`discriminant`](https://doc.rust-lang.org/std/mem/fn.discriminant.html) allows comparing the variants of [`enum`](https://doc.rust-lang.org/std/keyword.enum.html) values while ignoring their fields.

- [`forget`](https://doc.rust-lang.org/std/mem/fn.forget.html) and [`ManuallyDrop`](https://doc.rust-lang.org/std/mem/struct.ManuallyDrop.html) prevent destructors from running, which is used in certain kinds of ownership transfer. [`needs_drop`](https://doc.rust-lang.org/std/mem/fn.needs_drop.html) tells you whether a type’s destructor even does anything.

- [`transmute`](https://doc.rust-lang.org/std/mem/fn.transmute.html), [`transmute_copy`](https://doc.rust-lang.org/std/mem/fn.transmute_copy.html), and [`MaybeUninit`](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html) convert and construct values in [`unsafe`](https://doc.rust-lang.org/std/keyword.unsafe.html) ways.

See also the [`alloc`](https://doc.rust-lang.org/std/alloc/index.html) and [`ptr`](https://doc.rust-lang.org/std/ptr/index.html) modules for more primitive operations on memory.

## Modules

- [type_info](https://doc.rust-lang.org/std/mem/type_info/index.html) (Experimental): MVP for exposing compile-time information about types in a runtime or const-eval processable way.

## Macros

- [offset_of](https://doc.rust-lang.org/std/mem/macro.offset_of.html): Expands to the offset in bytes of a field from the beginning of the given type.

## Structs

- [Discriminant](https://doc.rust-lang.org/std/mem/struct.Discriminant.html): Opaque type representing the discriminant of an enum.
- [DropGuard](https://doc.rust-lang.org/std/mem/struct.DropGuard.html): Wrap a value and run a closure when dropped.
- [ManuallyDrop](https://doc.rust-lang.org/std/mem/struct.ManuallyDrop.html): A wrapper to inhibit the compiler from automatically calling `T`’s destructor. This wrapper is 0-cost.
- [Alignment](https://doc.rust-lang.org/std/mem/struct.Alignment.html) (Experimental): A type storing a `usize` which is a power of two, and thus represents a possible alignment in the Rust abstract machine.
- [Assume](https://doc.rust-lang.org/std/mem/struct.Assume.html) (Experimental): Configurable proof assumptions of [`TransmuteFrom`](https://doc.rust-lang.org/std/mem/trait.TransmuteFrom.html).
- [MaybeDangling](https://doc.rust-lang.org/std/mem/struct.MaybeDangling.html) (Experimental): Allows wrapped [references](https://doc.rust-lang.org/std/primitive.reference.html) and [boxes](https://doc.rust-lang.org/std/boxed/struct.Box.html) to dangle.

## Traits

- [TransmuteFrom](https://doc.rust-lang.org/std/mem/trait.TransmuteFrom.html) (Experimental): Marks that `Src` is transmutable into `Self`.

## Functions

- [align_of](https://doc.rust-lang.org/std/mem/fn.align_of.html): Returns the [ABI](https://en.wikipedia.org/wiki/Application_binary_interface)-required minimum alignment of a type, in bytes.
- [align_of_val](https://doc.rust-lang.org/std/mem/fn.align_of_val.html): Returns the [ABI](https://en.wikipedia.org/wiki/Application_binary_interface)-required minimum alignment of the type of the value that `val` points to, in bytes.
- [align_of_val_raw](https://doc.rust-lang.org/std/mem/fn.align_of_val_raw.html) (unsafe): Returns the [ABI](https://en.wikipedia.org/wiki/Application_binary_interface)-required minimum alignment of the type of the value that `val` points to, in bytes.
- [conjure_zst](https://doc.rust-lang.org/std/mem/fn.conjure_zst.html) (unsafe): Create a fresh instance of the inhabited ZST type `T`.
- [discriminant](https://doc.rust-lang.org/std/mem/fn.discriminant.html): Returns a value uniquely identifying the enum variant in `v`.
- [drop](https://doc.rust-lang.org/std/mem/fn.drop.html): Disposes of a value.
- [forget](https://doc.rust-lang.org/std/mem/fn.forget.html): Takes ownership and “forgets” about the value **without running its destructor**.
- [min_align_of](https://doc.rust-lang.org/std/mem/fn.min_align_of.html) (Deprecated): Returns the [ABI](https://en.wikipedia.org/wiki/Application_binary_interface)-required minimum alignment of a type in bytes.
- [min_align_of_val](https://doc.rust-lang.org/std/mem/fn.min_align_of_val.html) (Deprecated): Returns the [ABI](https://en.wikipedia.org/wiki/Application_binary_interface)-required minimum alignment of the type of the value that `val` points to in bytes.
- [needs_drop](https://doc.rust-lang.org/std/mem/fn.needs_drop.html): Returns `true` if dropping values of type `T` matters.
- [replace](https://doc.rust-lang.org/std/mem/fn.replace.html): Moves `src` into the referenced `dest`, returning the previous `dest` value.
- [size_of](https://doc.rust-lang.org/std/mem/fn.size_of.html): Returns the size of a type in bytes.
- [size_of_val](https://doc.rust-lang.org/std/mem/fn.size_of_val.html): Returns the size of the pointed-to value in bytes.
- [size_of_val_raw](https://doc.rust-lang.org/std/mem/fn.size_of_val_raw.html) (unsafe): Returns the size of the pointed-to value in bytes.
- [swap](https://doc.rust-lang.org/std/mem/fn.swap.html): Swaps the values at two mutable locations, without deinitializing either one.
- [take](https://doc.rust-lang.org/std/mem/fn.take.html): Replaces `dest` with the default value of `T`, returning the previous `dest` value.
- [transmute](https://doc.rust-lang.org/std/mem/fn.transmute.html) (unsafe): Reinterprets the bits of a value of one type as another type.
- [transmute_copy](https://doc.rust-lang.org/std/mem/fn.transmute_copy.html) (unsafe): Interprets `src` as having type `&Dst`, and then reads `src` without moving the contained value.
- [uninitialized](https://doc.rust-lang.org/std/mem/fn.uninitialized.html) (unsafe) (Deprecated): Bypasses Rust’s normal memory-initialization checks by pretending to produce a value of type `T`, while doing nothing at all.
- [zeroed](https://doc.rust-lang.org/std/mem/fn.zeroed.html) (unsafe): Returns the value of type `T` represented by the all-zero byte-pattern.
- [copy](https://doc.rust-lang.org/std/mem/fn.copy.html) (Experimental): Bitwise-copies a value.
- [forget_unsized](https://doc.rust-lang.org/std/mem/fn.forget_unsized.html) (Experimental): Like [`forget`](https://doc.rust-lang.org/std/mem/fn.forget.html), but also accepts unsized values.
- [transmute_neo](https://doc.rust-lang.org/std/mem/fn.transmute_neo.html) (unsafe) (Experimental): New version of `transmute`, exposed under this name so it can be iterated upon without risking breakage to uses of “real” transmute.
- [transmute_prefix](https://doc.rust-lang.org/std/mem/fn.transmute_prefix.html) (unsafe) (Experimental): Like [`transmute`](https://doc.rust-lang.org/std/mem/fn.transmute.html), but only initializes the “common prefix” of the first `min(size_of::<Src>(), size_of::<Dst>())` bytes of the destination from the corresponding bytes of the source.
- [variant_count](https://doc.rust-lang.org/std/mem/fn.variant_count.html) (Experimental): Returns the number of variants in the enum type `T`.

## Unions

- [MaybeUninit](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html): A wrapper type to construct uninitialized instances of `T`.
