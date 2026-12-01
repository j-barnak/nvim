# Untangling Lifetimes

![](https://substackcdn.com/image/fetch/$s_!4EL_!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2F1431532f-af80-4670-9492-f106877b6f34_4096x2048.png)

When I’ve said that I prefer to write my software in C, a common response is raised eyebrows. Dominant memes in software culture make my position unpopular. “Why would you write new code in an unsafe systems language?”, “performance isn’t everything!”, and perhaps the most common, **“why subject yourself to the requirement of manually managing memory?”**.

There exists a prevalent perception that manual memory management is difficult to do, difficult to do *correctly*, and inherently bug-prone and unstable. This way of thinking was repeatedly peddled throughout my university computer science experience. Managing memory manually in C was a temporary endeavor, only to peek under the hood—strictly for academic purposes. The idea that anyone would ever *actually* do manual memory management in C *these days* was just unthinkable—I mean, after all, it’s *current year*!

As I experienced it, education around memory management was for historical understanding. How did the Linux kernel originally do memory management? Let’s do an assignment, so you can see how gross it is! Oh no, a “raw” `malloc`! But don’t worry. Next class, you can return to the padded room, where memory-related bugs and instabilities are “impossible” (or so they claim).

After exposure to the dark underworld of manual memory management, your professor rescues you, and introduces automatic reference counting, RAII, and/or garbage collectors as the “solutions”.

I find this nonsensical. It’s not that “normal” methods of memory management in C are fine—there is an enormous amount of poorly written C code.

My stance, on the other hand, is that programmers are taught to *overcomplicate the problem*. After programming for several years, I’ve seen that almost all memory management problems are *simpler than they first appear*. By taking advantage of a problem’s concrete constraints, memory management can be easy, performant, and flexible.

In this post, I’ll present an alternative to traditional strategies of manual memory management that I’ve had success with. Let’s begin by analyzing “manual memory management in C” as it’s normally presented—the classic `malloc` and `free` interface—and its consequences.

------------------------------------------------------------------------

## `malloc` and `free`

`malloc`—which is short for “**m**emory **alloc**ate”—is an API to which you pass some number of bytes that you need for a dynamic allocation, and returns to you a pointer to a block of memory that supports that many validly-accessible bytes.

The symmetric counterpart to `malloc`, `free`, just expects a pointer that you got from `malloc`, and it guarantees that whatever block of memory that pointer points to will be made available for subsequent calls to `malloc`.

The `malloc` and `free` interface was built to support usage code that wants to dynamically allocate blocks of memory of arbitrarily-different *sizes*, with each allocation having an arbitrarily-different *lifetime*. There is no restriction on either of those two factors, meaning the following usages are all valid:

```
void *p1 = malloc(512);
void *p2 = malloc(64);
void *p3 = malloc(1024*1024);
void *p4 = malloc(7);
free(p1);
free(p2);
free(p3);
free(p4);
```

```
void *p1 = malloc(512);
void *p2 = malloc(64);
void *p3 = malloc(1024*1024);
void *p4 = malloc(7);
free(p4);
free(p3);
free(p2);
free(p1);
```

```
void *p1 = malloc(512);
void *p2 = malloc(64);
void *p3 = malloc(1024*1024);
void *p4 = malloc(7);
// (no freeing whatsoever)
```

```
void *p1 = malloc(512);
free(p1);
void *p2 = malloc(64); // part of p1 used here?
void *p3 = malloc(1024*1024);
free(p2);
free(p3);
void *p4 = malloc(7); // part of p1/p2 used here?
free(p4);
```

The most common (and understandable) criticism of `malloc` and `free`, or what they call “manual memory management in C”, is that using it for granular allocations with varying lifetimes across several layers in a codebase can easily lead to a rat’s nest of complexity. In these rat’s nests, it’s easy to accidentally `free` the same pointer twice, to access memory in a block that has already been `free`’d, to forget to `free` a pointer altogether (causing a leak), or to force your program to suffer computationally because of a need to `free` each small allocation in, for instance, a complex data structure with many nontrivial links between nodes.

The worst of these mistakes can lead to serious security and reliability issues. Imagine that memory is allocated with `malloc`, then freed *once*, then mistakenly freed again. An allocation may occur between the first and second call to `free`, which possibly reuses the already-released (at that point in time) memory. Because the usage rules of `malloc` and `free` have been broken, the allocator’s *implementation* and *user* disagree on an important detail—whether or not the allocation reusing portions of the first is allocated or not.

As I’ll present in this post, these rat’s nests can be avoided. But why, then, are they seemingly so common in C codebases, and why is there a dominant perception that they are unavoidable without more complex compiler and language features?

------------------------------------------------------------------------

### Pattern I: The False Binary of Stack vs. Heap

You’ll notice that—in all conversations about manual memory management in C—the *common case* of memory allocation is never discussed, because it mostly stays in the background, is trivial to use, and more-or-less works correctly and invisibly: the stack.

Sometimes, however, the stack is not an option—I’ll get more into that later. But when `malloc` and `free` (or equivalent) have been adopted as the default memory allocation pattern in a codebase, they are the first choice whenever the stack stops being an option. This is a common pattern in several C codebases in the wild, which—knowingly or not—have been corrupted by object-oriented thinking, even if their writers do not explicitly think that is the style of thinking they are using. When an individual allocation doesn’t work on the stack, for whatever reason, the author of the codebase in question is often taught that the only other option is to use “heap allocation”, which to most people means “use `malloc`”. So, instead of using the *stack allocator*, they will switch to the *extremely generic heap allocator,* often being unaware that these are not the only two choices.

As such, these codebases will have de facto objects, and these objects will generally have some initialization mechanism, and some deinitialization mechanism. If the codebase adopts a rule that suggests these objects may be allocated and deallocated in the same way an individual `malloc` allocation may be allocated and deallocated (which is the natural path of least resistance, which requires the fewest new possibly-bad assumptions), then the object’s interface will *wrap* the `malloc` and `free` interface, and follow the same rules pertaining to lifetimes:

```
struct MyObject
{
  int x; // imagine some heavy weight stuff here!
};

MyObject *MyObjectAlloc(void)
{
  MyObject *obj = malloc(sizeof(MyObject));
  // other important initialization/mallocs happen here!
  return obj;
}

void MyObjectRelease(MyObject *object)
{
  // other important deinit/frees happen here!
  free(object);
}
```

When the above style of interface becomes a *rule* within a codebase, it is frequently built *by default* without accounting for a number of actual constraints which may have otherwise simplified the problem:

- When does usage code actually need a `MyObject`?

- How many of them does it need?

- Is a `MyObject` only required given the presence of another object?

- How easily can you predict how many are needed?

- If multiple, are they freed all at once, or one at a time? In what order?

- How important is it that a `MyObject` is released at all?

- Is it important to be able to keep track of all `MyObject` allocations independently from other allocations?

When such questions are ignored, the above pattern of wrapping a totally-generic allocation/deallocation interface becomes *common parlance* in a codebase, which leads to a proliferation of code that must assume full responsibility for finely-managing the lifetime of any individual object that doesn’t fit stack allocation (either because it has dynamic runtime requirements, `alloca` is not an option, it’s too large, or it doesn’t have lifetime requirements that fit the stack). This leads to this pattern being used even for *very granular “objects”*, which *explodes* the number of actual dynamic allocations and deallocations, and makes it far more likely that a programming mistake occurs. Pairing a single `malloc` with a single `free` is easy—pairing 1,000 `malloc`s with 1,000 `free`s—especially when many of those individual `malloc`s have dependencies on others—is dramatically more difficult to write *once*, and especially more difficult to *maintain overtime*.

## When The Stack Fails

Let’s form an example where the stack would simply not work. Let’s start with the simplest example:

![](https://substackcdn.com/image/fetch/$s_!afkz!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fbucketeer-e05bbc84-baa3-437e-9518-adb32be77984.s3.amazonaws.com%2Fpublic%2Fimages%2F7645f757-da4b-47b6-b700-fa051c3fd0fb_386x209.png)

In the above image, I’m *beginning* a lifetime at the red `{` character, and *ending* that lifetime at the red `}` character. This clearly breaks the rules of the stack, because the lifetime I am attempting to form does not fit within the *parent lifetimes* I am attempting to begin or end the lifetime within.

Note that *this lifetime can still be expressed* in this timeline! I would simply need to begin the lifetime *several ancestor scopes higher*, and end the lifetime at that same level. But, doing that is often *still* not an option, because of *composability*.

In the below picture, the top red rectangle delimits *one layer* of code, and the bottom delimits *another layer* of code. Imagine that the top layer is some high-level application code, and the bottom layer is a helper library for parsing a file format.

![](https://substackcdn.com/image/fetch/$s_!9cQR!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fbucketeer-e05bbc84-baa3-437e-9518-adb32be77984.s3.amazonaws.com%2Fpublic%2Fimages%2Fac7969bb-7204-46da-91b1-1edc93cd52b0_702x194.png)

Memory allocation is almost always coupled with the particular details of a task, and this is especially true in parsing, so in order for the *application code* (top) to call into the *parsing code* (bottom), the *application code* would need to do all of the memory allocation, somehow without doing any of the work involved in usefully using or filling that memory.

While that may be in principle feasible (even though in many practical scenarios, it’s *not* feasible), we can still form a case that is *not* theoretically feasible at all, by introducing another overlapping lifetime:

![](https://substackcdn.com/image/fetch/$s_!DEAv!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fbucketeer-e05bbc84-baa3-437e-9518-adb32be77984.s3.amazonaws.com%2Fpublic%2Fimages%2F9bb24b7d-6cc2-4bd8-b694-858cbb910a82_702x194.png)

In this case, it’s impossible to keep the same order of events, while keeping both lifetimes in the same stack. In cases like this, the stack stops being an option.

------------------------------------------------------------------------

## Closing Thoughts

Learning to use arenas to organize lifetimes revolutionized my experience writing C. I almost never think about memory management anymore. It is not particularly more cumbersome than writing in a garbage-collected scripting language, but it required none of the performance or toolchain complexity costs, and it didn’t require me to sacrifice contact with the details.

Simple memory management doesn’t take a gigantic, complex compiler. It doesn’t take a garbage collector. And it doesn’t require sacrifice of contact with lower level details. Instead, it arises through a *harmony* between lower and higher levels. For this reason, I reject the modern programmer’s conception of “high-level vs. low-level”, and how “lower level details” are considered “gross”, inconvenient, and annoying. Lower level details are nothing to shy away from. They’re a necessary part of the problem’s reality, and by giving them their dues, code can benefit at *both* high and low levels.

------------------------------------------------------------------------

If you enjoyed this post, please consider subscribing. Thanks for reading.

-Ryan
