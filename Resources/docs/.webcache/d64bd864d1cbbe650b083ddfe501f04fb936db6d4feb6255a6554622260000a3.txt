# `std::vector`

Defined in header [`<vector>`](https://en.cppreference.com/w/cpp/header/vector.html)

``` cpp
template<
    class T,
    class Allocator = std::allocator<T>
> class vector;  // (1)

namespace pmr {
    template< class T >
    using vector = std::vector<T, std::pmr::polymorphic_allocator<T>>;
}  // (2) (since C++17)
```

- **1)** `std::vector` is a sequence container that encapsulates dynamic size arrays.
- **2)** `std::pmr::vector` is an alias template that uses a [polymorphic allocator](https://en.cppreference.com/w/cpp/memory/polymorphic_allocator.html).

The elements are stored contiguously, which means that elements can be accessed not only through iterators, but also using offsets to regular pointers to elements. This means that a pointer to an element of a vector may be passed to any function that expects a pointer to an element of an array.

The storage of the vector is handled automatically, being expanded as needed. Vectors usually occupy more space than static arrays, because more memory is allocated to handle future growth. This way a vector does not need to reallocate each time an element is inserted, but only when the additional memory is exhausted. The total amount of allocated memory can be queried using [`capacity()`](https://en.cppreference.com/w/cpp/container/vector/capacity.html) function. Extra memory can be returned to the system via a call to [`shrink_to_fit()`](https://en.cppreference.com/w/cpp/container/vector/shrink_to_fit.html)[¹](https://en.cppreference.com/w/cpp/container/vector.html#cite_note-1).

Reallocations are usually costly operations in terms of performance. The [`reserve()`](https://en.cppreference.com/w/cpp/container/vector/reserve.html) function can be used to eliminate reallocations if the number of elements is known beforehand.

The complexity (efficiency) of common operations on vectors is as follows:

- Random access - constant 𝓞(1).
- Insertion or removal of elements at the end - amortized constant 𝓞(1).
- Insertion or removal of elements - linear in the distance to the end of the vector 𝓞(n).

`std::vector` (for `T` other than `bool`) meets the requirements of [Container](https://en.cppreference.com/w/cpp/named_req/Container.html), [AllocatorAwareContainer](https://en.cppreference.com/w/cpp/named_req/AllocatorAwareContainer.html) (since C++11), [SequenceContainer](https://en.cppreference.com/w/cpp/named_req/SequenceContainer.html), [ContiguousContainer](https://en.cppreference.com/w/cpp/named_req/ContiguousContainer.html) (since C++17) and [ReversibleContainer](https://en.cppreference.com/w/cpp/named_req/ReversibleContainer.html).

> **(since C++20)** Member functions of `std::vector` are `constexpr`: it is possible to create and use `std::vector` objects in the evaluation of a constant expression.
>
> However, `std::vector` objects generally cannot be `constexpr`, because any dynamically allocated storage must be released in the same evaluation of constant expression.

1.  In libstdc++, `shrink_to_fit()` is [not available](https://gcc.gnu.org/onlinedocs/libstdc++/manual/strings.html#strings.string.shrink) in C++98 mode.

## Template parameters

- **T** – The type of the elements.

  > **(until C++11)** `T` must meet the requirements of [CopyAssignable](https://en.cppreference.com/w/cpp/named_req/CopyAssignable.html) and [CopyConstructible](https://en.cppreference.com/w/cpp/named_req/CopyConstructible.html).
  >
  > **(since C++11) (until C++17)** The requirements that are imposed on the elements depend on the actual operations performed on the container. Generally, it is required that element type is a complete type and meets the requirements of [Erasable](https://en.cppreference.com/w/cpp/named_req/Erasable.html), but many member functions impose stricter requirements.
  >
  > **(since C++17)** The requirements that are imposed on the elements depend on the actual operations performed on the container. Generally, it is required that element type meets the requirements of [Erasable](https://en.cppreference.com/w/cpp/named_req/Erasable.html), but many member functions impose stricter requirements. This container (but not its members) can be instantiated with an incomplete element type if the allocator satisfies the [allocator completeness requirements](https://en.cppreference.com/w/cpp/named_req/Allocator.html#Allocator_completeness_requirements).
  >
  > | [Feature-test](https://en.cppreference.com/w/cpp/utility/feature_test.html) macro                       | Value     | Std     | Feature |
  > | ---------------------------------------- | --------- | ------- | ------------------------------- |
  > | [`__cpp_lib_incomplete_container_elements`](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_incomplete_container_elements) | [`201505L`](https://en.cppreference.com/w/cpp/compiler_support/17.html#cpp_lib_incomplete_container_elements_201505L) | (C++17) | Minimal incomplete type support |

- **Allocator** – An allocator that is used to acquire/release memory and to construct/destroy the elements in that memory. The type must meet the requirements of [Allocator](https://en.cppreference.com/w/cpp/named_req/Allocator.html). The behavior is undefined (until C++20) The program is ill-formed (since C++20) if `Allocator::value_type` is not the same as `T`.

## Specializations

The standard library provides a specialization of `std::vector` for the type `bool`, which may be optimized for space efficiency.

- [`vector<bool>`](https://en.cppreference.com/w/cpp/container/vector_bool.html) – space-efficient dynamic bitset (class template specialization)

## Iterator invalidation

| Operations                     | Invalidated |
| ------------------------------ | ---------------------------------------------------------------- |
| All read only operations       | Never. |
| [`swap`](https://en.cppreference.com/w/cpp/container/vector/swap.html), [`std::swap`](https://en.cppreference.com/w/cpp/utility/swap.html)            | [`end()`](https://en.cppreference.com/w/cpp/container/vector/end.html) |
| [`clear`](https://en.cppreference.com/w/cpp/container/vector/clear.html), [`operator=`](https://en.cppreference.com/w/cpp/container/vector/operator=.html), [`assign`](https://en.cppreference.com/w/cpp/container/vector/assign.html) | Always. |
| [`reserve`](https://en.cppreference.com/w/cpp/container/vector/reserve.html), [`shrink_to_fit`](https://en.cppreference.com/w/cpp/container/vector/shrink_to_fit.html)     | If the vector changed capacity, all of them. If not, none. |
| [`erase`](https://en.cppreference.com/w/cpp/container/vector/erase.html)                        | Erased elements and all elements after them (including [`end()`](https://en.cppreference.com/w/cpp/container/vector/end.html)). |
| [`push_back`](https://en.cppreference.com/w/cpp/container/vector/push_back.html), [`emplace_back`](https://en.cppreference.com/w/cpp/container/vector/emplace_back.html)    | If the vector changed capacity, all of them. If not, only [`end()`](https://en.cppreference.com/w/cpp/container/vector/end.html). |
| [`insert`](https://en.cppreference.com/w/cpp/container/vector/insert.html), [`emplace`](https://en.cppreference.com/w/cpp/container/vector/emplace.html)            | If the vector changed capacity, all of them. If not, only those at or after the insertion point (including [`end()`](https://en.cppreference.com/w/cpp/container/vector/end.html)). |
| [`resize`](https://en.cppreference.com/w/cpp/container/vector/resize.html)                       | If the vector changed capacity, all of them. If not, only [`end()`](https://en.cppreference.com/w/cpp/container/vector/end.html) and any elements erased. |
| [`pop_back`](https://en.cppreference.com/w/cpp/container/vector/pop_back.html)                     | The element erased and [`end()`](https://en.cppreference.com/w/cpp/container/vector/end.html). |

## Member types

**Member type** – **Definition**

- `value_type` – `T`

- `allocator_type` – `Allocator`

- `size_type` – Unsigned integer type (usually [`std::size_t`](https://en.cppreference.com/w/cpp/types/size_t.html))

- `difference_type` – Signed integer type (usually [`std::ptrdiff_t`](https://en.cppreference.com/w/cpp/types/ptrdiff_t.html))

- `reference` – `value_type&`

- `const_reference` – `const value_type&`

- `pointer` –

  > **(until C++11)** `Allocator::pointer`
  >
  > **(since C++11)** `std::allocator_traits<Allocator>::pointer`

- `const_pointer` –

  > **(until C++11)** `Allocator::const_pointer`
  >
  > **(since C++11)** `std::allocator_traits<Allocator>::const_pointer`

- `iterator` –

  > **(until C++20)** [LegacyRandomAccessIterator](https://en.cppreference.com/w/cpp/named_req/RandomAccessIterator.html) and [LegacyContiguousIterator](https://en.cppreference.com/w/cpp/named_req/ContiguousIterator.html) to `value_type`
  >
  > **(since C++20)** [LegacyRandomAccessIterator](https://en.cppreference.com/w/cpp/named_req/RandomAccessIterator.html), [`contiguous_iterator`](https://en.cppreference.com/w/cpp/iterator/contiguous_iterator.html), and [ConstexprIterator](https://en.cppreference.com/w/cpp/named_req/ConstexprIterator.html) to `value_type`

- `const_iterator` –

  > **(until C++20)** [LegacyRandomAccessIterator](https://en.cppreference.com/w/cpp/named_req/RandomAccessIterator.html) and [LegacyContiguousIterator](https://en.cppreference.com/w/cpp/named_req/ContiguousIterator.html) to `const value_type`
  >
  > **(since C++20)** [LegacyRandomAccessIterator](https://en.cppreference.com/w/cpp/named_req/RandomAccessIterator.html), [`contiguous_iterator`](https://en.cppreference.com/w/cpp/iterator/contiguous_iterator.html), and [ConstexprIterator](https://en.cppreference.com/w/cpp/named_req/ConstexprIterator.html) to `const value_type`

- `reverse_iterator` – `std::reverse_iterator<iterator>`

- `const_reverse_iterator` – `std::reverse_iterator<const_iterator>`

## Member functions

- [(constructor)](https://en.cppreference.com/w/cpp/container/vector/vector.html) – constructs the `vector` (public member function)
- [(destructor)](https://en.cppreference.com/w/cpp/container/vector/~vector.html) – destructs the `vector` (public member function)
- [`operator=`](https://en.cppreference.com/w/cpp/container/vector/operator=.html) – assigns values to the container (public member function)
- [`assign`](https://en.cppreference.com/w/cpp/container/vector/assign.html) – assigns values to the container (public member function)
- [`assign_range`](https://en.cppreference.com/w/cpp/container/vector/assign_range.html) (C++23) – assigns a range of values to the container (public member function)
- [`get_allocator`](https://en.cppreference.com/w/cpp/container/vector/get_allocator.html) – returns the associated allocator (public member function)

### Element access

- [`at`](https://en.cppreference.com/w/cpp/container/vector/at.html) – access specified element with bounds checking (public member function)
- [`operator[]`](https://en.cppreference.com/w/cpp/container/vector/operator_at.html) – access specified element (public member function)
- [`front`](https://en.cppreference.com/w/cpp/container/vector/front.html) – access the first element (public member function)
- [`back`](https://en.cppreference.com/w/cpp/container/vector/back.html) – access the last element (public member function)
- [`data`](https://en.cppreference.com/w/cpp/container/vector/data.html) – direct access to the underlying contiguous storage (public member function)

### Iterators

- [`begin`](https://en.cppreference.com/w/cpp/container/vector/begin.html), [`cbegin`](https://en.cppreference.com/w/cpp/container/vector/begin.html) (C++11) – returns an iterator to the beginning (public member function)
- [`end`](https://en.cppreference.com/w/cpp/container/vector/end.html), [`cend`](https://en.cppreference.com/w/cpp/container/vector/end.html) (C++11) – returns an iterator to the end (public member function)
- [`rbegin`](https://en.cppreference.com/w/cpp/container/vector/rbegin.html), [`crbegin`](https://en.cppreference.com/w/cpp/container/vector/rbegin.html) (C++11) – returns a reverse iterator to the beginning (public member function)
- [`rend`](https://en.cppreference.com/w/cpp/container/vector/rend.html), [`crend`](https://en.cppreference.com/w/cpp/container/vector/rend.html) (C++11) – returns a reverse iterator to the end (public member function)

### Capacity

- [`empty`](https://en.cppreference.com/w/cpp/container/vector/empty.html) – checks whether the container is empty (public member function)
- [`size`](https://en.cppreference.com/w/cpp/container/vector/size.html) – returns the number of elements (public member function)
- [`max_size`](https://en.cppreference.com/w/cpp/container/vector/max_size.html) – returns the maximum possible number of elements (public member function)
- [`reserve`](https://en.cppreference.com/w/cpp/container/vector/reserve.html) – reserves storage (public member function)
- [`capacity`](https://en.cppreference.com/w/cpp/container/vector/capacity.html) – returns the number of elements that can be held in currently allocated storage (public member function)
- [`shrink_to_fit`](https://en.cppreference.com/w/cpp/container/vector/shrink_to_fit.html) (DR*) – reduces memory usage by freeing unused memory (public member function)

### Modifiers

- [`clear`](https://en.cppreference.com/w/cpp/container/vector/clear.html) – clears the contents (public member function)
- [`insert`](https://en.cppreference.com/w/cpp/container/vector/insert.html) – inserts elements (public member function)
- [`insert_range`](https://en.cppreference.com/w/cpp/container/vector/insert_range.html) (C++23) – inserts a range of elements (public member function)
- [`emplace`](https://en.cppreference.com/w/cpp/container/vector/emplace.html) (C++11) – constructs element in-place (public member function)
- [`erase`](https://en.cppreference.com/w/cpp/container/vector/erase.html) – erases elements (public member function)
- [`push_back`](https://en.cppreference.com/w/cpp/container/vector/push_back.html) – adds an element to the end (public member function)
- [`emplace_back`](https://en.cppreference.com/w/cpp/container/vector/emplace_back.html) (C++11) – constructs an element in-place at the end (public member function)
- [`append_range`](https://en.cppreference.com/w/cpp/container/vector/append_range.html) (C++23) – adds a range of elements to the end (public member function)
- [`pop_back`](https://en.cppreference.com/w/cpp/container/vector/pop_back.html) – removes the last element (public member function)
- [`resize`](https://en.cppreference.com/w/cpp/container/vector/resize.html) – changes the number of elements stored (public member function)
- [`swap`](https://en.cppreference.com/w/cpp/container/vector/swap.html) – swaps the contents (public member function)

## Non-member functions

- [`operator==`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html), [`operator!=`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html) (removed in C++20), [`operator<`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html) (removed in C++20), [`operator<=`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html) (removed in C++20), [`operator>`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html) (removed in C++20), [`operator>=`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html) (removed in C++20), [`operator<=>`](https://en.cppreference.com/w/cpp/container/vector/operator_cmp.html) (C++20) – lexicographically compares the values of two `vector`s (function template)
- [`std::swap(std::vector)`](https://en.cppreference.com/w/cpp/container/vector/swap2.html) – specializes the [`std::swap`](https://en.cppreference.com/w/cpp/utility/swap.html) algorithm (function template)
- [`erase(std::vector)`](https://en.cppreference.com/w/cpp/container/vector/erase2.html), [`erase_if(std::vector)`](https://en.cppreference.com/w/cpp/container/vector/erase2.html) (C++20) – erases all elements satisfying specific criteria (function template)

## [Deduction guides](https://en.cppreference.com/w/cpp/container/vector/deduction_guides.html) (since C++17)

## Notes

| [Feature-test](https://en.cppreference.com/w/cpp/utility/feature_test.html) macro            | Value     | Std     | Feature |
| ----------------------------- | --------- | ------- | ---------------------------------------- |
| [`__cpp_lib_containers_ranges`](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_containers_ranges) | [`202202L`](https://en.cppreference.com/w/cpp/compiler_support/23.html#cpp_lib_containers_ranges_202202L) | (C++23) | Ranges construction and insertion for containers |

## Example

``` cpp
#include <iostream>
#include <vector>

int main()
{
    // Create a vector containing integers
    std::vector<int> v = {8, 4, 5, 9};

    // Add two more integers to vector
    v.push_back(6);
    v.push_back(9);

    // Overwrite element at position 2
    v[2] = -1;

    // Print out the vector
    for (int n : v)
        std::cout << n << ' ';
    std::cout << '\n';
}
```

Output:

```
8 4 -1 9 6 9
```

## Defect reports

The following behavior-changing defect reports were applied retroactively to previously published C++ standards.

| DR      | Applied to | Behavior as published                                            | Correct behavior |
| ------- | ---------- | ---------------------------------------------------------------- | ---------------------------------------- |
| [LWG 69](https://cplusplus.github.io/LWG/issue69)  | C++98      | contiguity of the storage for elements of `vector` was not required | required |
| [LWG 230](https://cplusplus.github.io/LWG/issue230) | C++98      | `T` was not required to be [CopyConstructible](https://en.cppreference.com/w/cpp/named_req/CopyConstructible.html) (an element of type `T` might not be able to be constructed) | `T` is also required to be [CopyConstructible](https://en.cppreference.com/w/cpp/named_req/CopyConstructible.html) |
| [LWG 464](https://cplusplus.github.io/LWG/issue464) | C++98      | access to the underlying storage of an empty `vector` resulted in UB | `data` function provided |

## See also

- [`inplace_vector`](https://en.cppreference.com/w/cpp/container/inplace_vector.html) (C++26) – dynamically-resizable, fixed capacity, inplace contiguous array (class template)
- [`array`](https://en.cppreference.com/w/cpp/container/array.html) (C++11) – fixed-sized inplace contiguous array (class template)
- [`deque`](https://en.cppreference.com/w/cpp/container/deque.html) – double-ended queue (class template)
