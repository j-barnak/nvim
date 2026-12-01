## The Solid-State Register Allocator

I recently found myself needing a *very fast* register allocator for very simple code. There's a huge amount of academic research on the subject, dating back decades, and just as many published implementations; my specific implementation – while not *fundamentally novel* – landed in an interesting-enough part of configuration space that it seemed worth writing up.

The system has one big limitation: it only works on straight-line code, without any jumps or branches. On the upside, it has a handful of desirable properties:

- About **100× faster than Clang**, and 300× faster than GCC.
- Runs in a single pass over the input code
- Uses **one weird trick** to avoid calculating liveness ranges  
  (compiler writers *hate* him!)
- Is almost free of allocation at runtime

My specific implementation of register allocation is written in Rust with very few moving parts, so I've nicknamed it the "solid-state register allocator" (or "SSRA" for short).

Before we get started, you can take a peek at the finished system with this demo, configured for a fictional machine with *only two* registers. Edit the text on the left; it's interactive!

```
x = VAR_X()
y = VAR_Y()
a = ADD(x, y)
b = SUB(x, y)
out = DIV(a, b)
```

Imagine a toy language with only two operations:

- `FOO`, which takes two arguments
- `BAR`, taking no arguments

A simple chunk of code looks something like this:

```
$0 = BAR()
$1 = BAR()
$2 = FOO($0, $1)
$3 = FOO($2, $1)
```

Incoming variables are prefixed with the dollar sign `$`; SSA form means that operations are only allowed to use variables that have already been defined and cannot write an existing variable.

```
                    $0  $1  $2  $3  $4
$0 = BAR()           ↑
$1 = BAR()           |   ↑
$2 = FOO($0, $1)     |   |   ↑
$3 = FOO($2, $1)     |   ↓   ↓   ↑
$4 = FOO($0, $3)     ↓           ↓   ↑
                                     ↓
```

Interestingly, this gives us an intuition for why we can't fit the program into two registers: on the third operation, we have **three** live values.

In conventional [linear scan allocation](http://web.cs.ucla.edu/%7Epalsberg/course/cs132/linearscan.pdf) (PDF), these liveness ranges are critical! Here's the pseudocode from that paper:

![Pseudocode from the "Linear Scan Register Allocation" paper, Fig. 1](https://www.mattkeeter.com/blog/2022-10-04-ssra/pseudocode.png)

### The One Weird Trick

The "one weird trick" to avoid all this bookkeeping is simple:

> **Do register allocation in reverse.**
