# Function std::mem::uninitialized

[std](https://doc.rust-lang.org/std/index.html)::[mem](https://doc.rust-lang.org/std/mem/index.html) · 1.0.0 · [Source](https://doc.rust-lang.org/src/core/mem/mod.rs.html#794)

``` rust
pub unsafe fn uninitialized<T>() -> T
```

> [!WARNING]
> Deprecated since 1.39.0: use `mem::MaybeUninit` instead

Bypasses Rust’s normal memory-initialization checks by pretending to produce a value of type `T`, while doing nothing at all.

**This function is deprecated.** Use [`MaybeUninit<T>`](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html) instead. It also might be slower than using `MaybeUninit<T>` due to mitigations that were put in place to limit the potential harm caused by incorrect use of this function in legacy code.

The reason for deprecation is that the function basically cannot be used correctly: it has the same effect as [`MaybeUninit::uninit().assume_init()`](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html#method.uninit). As the [`assume_init` documentation](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html#method.assume_init) explains, [the Rust compiler assumes](https://doc.rust-lang.org/std/mem/union.MaybeUninit.html#initialization-invariant) that values are properly initialized.

Truly uninitialized memory like what gets returned here is special in that the compiler knows that it does not have a fixed value. This makes it undefined behavior to have uninitialized data in a variable even if that variable has an integer type.

Therefore, it is immediate undefined behavior to call this function on nearly all types, including integer types and arrays of integer types, and even if the result is unused.
