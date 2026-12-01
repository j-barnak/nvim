# triton::arch::BitsVector Class Reference

This class is used to deal with registers and memory as bits vector.

`#include <bitsVector.hpp>`

## Public Member Functions

- [`TRITON_EXPORT BitsVector()`](#a6e59f2004166a9b50403b0a0486621b1) — Constructor.
- [`TRITON_EXPORT BitsVector(triton::uint32 high, triton::uint32 low)`](#a0937047ae02d329e140ac9c950e278f6) — Constructor.
- [`TRITON_EXPORT BitsVector(const triton::arch::BitsVector &other)`](#a3c35eff024e83dccc930999ca374ccd7) — Constructor by copy.
- [`TRITON_EXPORT BitsVector & operator=(const BitsVector &other)`](#af36a2c2ff0bfcf6551e51d176e6cb924) — Copy a BitsVector.
- [`TRITON_EXPORT triton::uint32 getHigh(void) const`](#a168b86512f2a8bbedbe917ea23d06228) — Returns the highest bit.
- [`TRITON_EXPORT triton::uint32 getLow(void) const`](#a22a5d84ac0f9e161fa5d540975652ad9) — Returns the lower bit.
- [`TRITON_EXPORT triton::uint32 getVectorSize(void) const`](#a20abbce78626391732f80619997653d0) — Returns the size in bits of the vector.
- [`TRITON_EXPORT triton::uint512 getMaxValue(void) const`](#a0073033546435277f1a2e1445968bc67) — Returns the max possible value of the bitvector.
- [`TRITON_EXPORT void setHigh(triton::uint32 v)`](#a48e348cf0eb8b6d7eaf1c6d9813455a1) — Sets the highest bit position.
- [`TRITON_EXPORT void setLow(triton::uint32 v)`](#ae869a9eaea89c716b7ac6549d67940a6) — Sets the lower bit position.
- [`TRITON_EXPORT void setBits(triton::uint32 high, triton::uint32 low)`](#a6848a88840a663cc27c8e0ca4b83ed15) — Sets the bits (high, low) position.

## Protected Attributes

- [`triton::uint32 high`](#aed9ba6855e6e7f3152b3bd6003257a16) — The highest bit of the bitvector.
- [`triton::uint32 low`](#a0f6e03f81edbf975cd6df014841617de) — The lower bit of the bitvector.

## Detailed Description

This class is used to deal with registers and memory as bits vector.

Definition at line [36](https://triton-library.github.io/documentation/doxygen/bitsVector_8hpp_source.html#l00036) of file [bitsVector.hpp](https://triton-library.github.io/documentation/doxygen/bitsVector_8hpp_source.html).

## Constructor & Destructor Documentation

### `triton::arch::BitsVector::BitsVector(triton::uint32 high, triton::uint32 low)`

Constructor.

Definition at line [23](https://triton-library.github.io/documentation/doxygen/bitsVector_8cpp_source.html#l00023) of file [bitsVector.cpp](https://triton-library.github.io/documentation/doxygen/bitsVector_8cpp_source.html).

## Member Function Documentation

### `BitsVector & triton::arch::BitsVector::operator=(const BitsVector &other)`

Copy a [BitsVector](https://triton-library.github.io/documentation/doxygen/classtriton_1_1arch_1_1BitsVector.html).

Definition at line [84](https://triton-library.github.io/documentation/doxygen/bitsVector_8cpp_source.html#l00084) of file [bitsVector.cpp](https://triton-library.github.io/documentation/doxygen/bitsVector_8cpp_source.html).

## Member Data Documentation

### `triton::uint32 triton::arch::BitsVector::high` protected

The highest bit of the bitvector.

Definition at line [39](https://triton-library.github.io/documentation/doxygen/bitsVector_8hpp_source.html#l00039) of file [bitsVector.hpp](https://triton-library.github.io/documentation/doxygen/bitsVector_8hpp_source.html).

------------------------------------------------------------------------

The documentation for this class was generated from the following files:

- /Users/jonathan/Works/Tools/Triton/src/libtriton/includes/triton/[bitsVector.hpp](https://triton-library.github.io/documentation/doxygen/bitsVector_8hpp_source.html)
- /Users/jonathan/Works/Tools/Triton/src/libtriton/arch/[bitsVector.cpp](https://triton-library.github.io/documentation/doxygen/bitsVector_8cpp_source.html)
