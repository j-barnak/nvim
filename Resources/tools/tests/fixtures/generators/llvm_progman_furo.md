# LLVM Programmer’s Manual

> [!WARNING]
> This is always a work in progress.

### The `isa<>`, `cast<>` and `dyn_cast<>` templates

The LLVM source-base makes extensive use of a custom form of RTTI. These templates have many similarities to the C++ `dynamic_cast<>` operator, but they don’t have some drawbacks (primarily stemming from the fact that `dynamic_cast<>` only works on classes that have a v-table). Because they are used so often, you must know what they do and how they work. All of these templates are defined in the `llvm/Support/Casting.h` ([doxygen](https://llvm.org/doxygen/Casting_8h_source.html)) file (note that you very rarely have to include this file directly).

`isa<>`: The `isa<>` operator works exactly like the Java “`instanceof`” operator. It returns `true` or `false` depending on whether a reference or pointer points to an instance of the specified class. This can be very useful for constraint checking of various sorts (example below). It’s a variadic operator, so you can specify more than one class to check if the reference or pointer points to an instance of one of the classes specified.

`cast<>`: The `cast<>` operator is a “checked cast” operation. It converts a pointer or reference from a base class to a derived class, causing an assertion failure if it is not really an instance of the right type. This should be used in cases where you have some information that makes you believe that something is of the right type. An example of the `isa<>` and `cast<>` template is:

``` cpp
static bool isLoopInvariant(const Value *V, const Loop *L) {
  if (isa<Constant>(V) || isa<Argument>(V) || isa<GlobalValue>(V))
    return true;

  // Alternate, more compact form.
  if (isa<Constant, Argument, GlobalValue>(V))
    return true;

  // Otherwise, it must be an instruction.
  return !L->contains(cast<Instruction>(V)->getParent());
}
```

Note that you should **not** use an `isa<>` test followed by a `cast<>`; for that use the `dyn_cast<>` operator.

`dyn_cast<>`: The `dyn_cast<>` operator is a “checking cast” operation. It checks to see if the operand is of the specified type, and if so, returns a pointer to it (this operator does not work with references). If the operand is not of the correct type, a null pointer is returned. Thus, this works very much like the `dynamic_cast<>` operator in C++, and should be used in the same circumstances. Typically, the `dyn_cast<>` operator is used in an `if` statement or some other flow control statement like this:

``` cpp
if (auto *AI = dyn_cast<AllocationInst>(Val)) {
  // ...
}
```

This form of the `if` statement effectively combines together a call to `isa<>` and a call to `cast<>` into one statement, which is very convenient.

Note that the `dyn_cast<>` operator, like C++’s `dynamic_cast<>` or Java’s `instanceof` operator, can be abused. In particular, you should not use big chained `if/then/else` blocks to check for lots of different variants of classes. If you find yourself wanting to do this, it is much cleaner and more efficient to use the `InstVisitor` class to dispatch over the instruction type directly.

`isa_and_present<>`: The `isa_and_present<>` operator works just like the `isa<>` operator, except that it allows for a null pointer as an argument (which it then returns `false`). This can sometimes be useful, allowing you to combine several null checks into one. Similar to `isa<>` operator, you can specify more than one class to check.

`cast_if_present<>`: The `cast_if_present<>` operator works just like the `cast<>` operator, except that it allows for a null pointer as an argument (which it then propagates). This can sometimes be useful, allowing you to combine several null checks into one.

`dyn_cast_if_present<>`: The `dyn_cast_if_present<>` operator works just like the `dyn_cast<>` operator, except that it allows for a null pointer as an argument (which it then propagates). This can sometimes be useful, allowing you to combine several null checks into one.

These five templates can be used with any classes, whether they have a v-table or not. If you want to add support for these templates, see the document [How to set up LLVM-style RTTI for your class hierarchy](https://llvm.org/docs/HowToSetUpLLVMStyleRTTI.html)

#### llvm/ADT/SmallVector.h

`SmallVector<Type, N>` is a simple class that looks and smells just like `vector<Type>`: it supports efficient iteration, lays out elements in memory order (so you can do pointer arithmetic between elements), supports efficient `push_back`/`pop_back` operations, supports efficient random access to its elements, etc.

The main advantage of `SmallVector` is that it allocates space for some number of elements (N) **in the object itself**. Because of this, if the `SmallVector` is dynamically smaller than N, no malloc is performed. This can be a big win in cases where the malloc/free call is far more expensive than the code that fiddles around with the elements.

This is good for vectors that are “usually small” (e.g., the number of predecessors/successors of a block is usually less than 8). On the other hand, this makes the size of the `SmallVector` itself large, so you don’t want to allocate lots of them (doing so will waste a lot of space). As such, SmallVectors are most useful when on the stack.

In the absence of a well-motivated choice for the number of inlined elements `N`, it is recommended to use `SmallVector<T>` (that is, omitting the `N`). This will choose a default number of inlined elements reasonable for allocation on the stack (for example, trying to keep `sizeof(SmallVector<T>)` around 64 bytes).

`SmallVector` also provides a nice portable and efficient replacement for `alloca`.

`SmallVector` has grown a few other minor advantages over `std::vector`, causing `SmallVector<Type, 0>` to be preferred over `std::vector<Type>`.

1.  `std::vector` is exception-safe, and some implementations have pessimizations that copy elements when `SmallVector` would move them.
2.  `SmallVector` understands `std::is_trivially_copyable<Type>` and uses realloc aggressively.
3.  Many LLVM APIs take a `SmallVectorImpl` as an out parameter (see the note below).
4.  `SmallVector` with N equal to 0 is smaller than `std::vector` on 64-bit platforms, since it uses `unsigned` (instead of `void*`) for its size and capacity.

> [!NOTE]
> Prefer to use `ArrayRef<T>` or `SmallVectorImpl<T>` as a parameter type.
>
> It’s rarely appropriate to use `SmallVector<T, N>` as a parameter type. If an API only reads from the vector, it should use [ArrayRef](#dss-arrayref). Even if an API updates the vector the “small size” is unlikely to be relevant; such an API should use the `SmallVectorImpl<T>` class, which is the “vector header” (and methods) without the elements allocated after it. Note that `SmallVector<T, N>` inherits from `SmallVectorImpl<T>` so the conversion is implicit and costs nothing. E.g.
>
> ``` cpp
> // DISCOURAGED: Clients cannot pass e.g., raw arrays.
> hardcodedContiguousStorage(const SmallVectorImpl<Foo> &In);
> // ENCOURAGED: Clients can pass any contiguous storage of Foo.
> allowsAnyContiguousStorage(ArrayRef<Foo> In);
>
> void someFunc1() {
>   Foo Vec[] = { /* ... */ };
>   hardcodedContiguousStorage(Vec); // Error.
>   allowsAnyContiguousStorage(Vec); // Works.
> }
>
> // DISCOURAGED: Clients cannot pass e.g., SmallVector<Foo, 8>.
> hardcodedSmallSize(SmallVector<Foo, 2> &Out);
> // ENCOURAGED: Clients can pass any SmallVector<Foo, N>.
> allowsAnySmallSize(SmallVectorImpl<Foo> &Out);
>
> void someFunc2() {
>   SmallVector<Foo, 8> Vec;
>   hardcodedSmallSize(Vec); // Error.
>   allowsAnySmallSize(Vec); // Works.
> }
> ```
>
> Even though it has “`Impl`” in the name, SmallVectorImpl is widely used and is no longer “private to the implementation”. A name like `SmallVectorHeader` might be more appropriate.
