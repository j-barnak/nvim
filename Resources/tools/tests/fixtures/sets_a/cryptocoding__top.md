# Cryptocoding

This page lists "coding rules" for implementations of cryptographic operations, and more generally for operations involving secret or sensitive values.

The rules on this page are general recommendations and best practices to write safer code, but may not apply to all languages, may not be up-to-date with respect to the latest version of a language, OS, or library, and of course aren't sufficient to write secure code. It's focused on low-level (read: C) implementations—although we recommend against writing your own C cryptography components. Pull requests to improve the current content or to add new "rules" are welcome.

Most of the content comes from the "Crypto coding standard", originally set up by @veorq at cryptocoding.net, and created thanks to many contributors.

# Table of Contents

- [Cryptocoding](#cryptocoding)
  - [Compare secret strings in constant time](#compare-secret-strings-in-constant-time)
    - [Problem](#problem)
    - [Solution](#solution)
  - [Avoid branchings controlled by secret data](#avoid-branchings-controlled-by-secret-data)
    - [Problem](#problem-1)
    - [Solution](#solution-1)
  - [Avoid table look-ups indexed by secret data](#avoid-table-look-ups-indexed-by-secret-data)
    - [Problem](#problem-2)
    - [Solution](#solution-2)
  - [Avoid secret-dependent loop bounds](#avoid-secret-dependent-loop-bounds)
    - [Problem](#problem-3)
    - [Solution](#solution-3)
  - [Prevent compiler interference with security-critical operations](#prevent-compiler-interference-with-security-critical-operations)
    - [Problem](#problem-4)
    - [Solution](#solution-4)
  - [Prevent confusion between secure and insecure APIs](#prevent-confusion-between-secure-and-insecure-apis)
    - [Problem](#problem-5)
    - [Bad Solutions](#bad-solutions)
    - [Solution](#solution-5)
  - [Avoid mixing security and abstraction levels of cryptographic primitives in the same API layer](#avoid-mixing-security-and-abstraction-levels-of-cryptographic-primitives-in-the-same-api-layer)
    - [Problem](#problem-6)
    - [Solution](#solution-6)
      - [Provide high-level APIs](#provide-high-level-apis)
      - [When possible, avoid low-level APIs](#when-possible-avoid-low-level-apis)
      - [Clearly distinguish high-level APIs and low-level APIs](#clearly-distinguish-high-level-apis-and-low-level-apis)
  - [Use unsigned bytes to represent binary data](#use-unsigned-bytes-to-represent-binary-data)
    - [Problem](#problem-7)
    - [Solution](#solution-7)
  - [Clean memory of secret data](#clean-memory-of-secret-data)
    - [Problem](#problem-8)
    - [Solution](#solution-8)
  - [Use strong randomness](#use-strong-randomness)
    - [Problem](#problem-9)
    - [Bad solutions](#bad-solutions-1)
    - [Solution](#solution-9)
  - [Always typecast shifted values](#always-typecast-shifted-values)
    - [Problem](#problem-10)
    - [Solution](#solution-10)

## Compare secret strings in constant time

## Avoid branchings controlled by secret data

### Problem

If a conditional branching (`if`, `switch`, `while`, `for`) depends on secret data then the code executed as well as its execution time depend on the secret data as well.

A classical example is the [timing attack on square-and-multiply](http://users.belgacom.net/dhem/papers/CG1998_1.pdf) exponentiation algorithms (or double-and-add for multiplication in elliptic curve-based cryptosystems).

Secret-dependent loop bounds are a special case of this problem.

### Solution

Timing leaks may be mitigated by introducing dummy operations in branches of the program in order to ensure a constant execution time. It is however more reliable to avoid branchings altogether, for example by implementing the conditional operation as a straight-line program. To select between two inputs `a` and `b` depending on a selection bit `bit`, this can be achieved with the following code:

``` c
/* Conditionally return a or b depending on whether bit is set */
/* Equivalent to: return bit ? a : b */
unsigned select (unsigned a, unsigned b, unsigned bit)
{
        unsigned isnonzero = (bit | -bit) >> (sizeof(unsigned) * CHAR_BIT - 1);
        /* -0 = 0, -1 = 0xff....ff */
        unsigned mask = -isnonzero;
        unsigned ret = mask & (b^a);
        ret = ret ^ b;
        return ret;
}
```

A possibly faster solution on Intel processors involves the [CMOV](http://www.jaist.ac.jp/iscenter-new/mpc/altix/altixdata/opt/intel/vtune/doc/users_guide/mergedProjects/analyzer_ec/mergedProjects/reference_olh/mergedProjects/instructions/instruct32_hh/vc35.htm) conditional move instructions.
