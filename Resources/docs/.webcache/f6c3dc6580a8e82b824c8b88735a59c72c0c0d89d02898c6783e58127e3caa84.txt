# `std::chrono::duration`

Defined in header [`<chrono>`](https://en.cppreference.com/w/cpp/header/chrono.html)

``` cpp
template<
    class Rep,
    class Period = std::ratio<1>
> class duration;  // (since C++11)
```

Class template `std::chrono::duration` represents a time interval.

It consists of a count of ticks of type `Rep` and a tick period, where the tick period is a compile-time rational [`fraction`](https://en.cppreference.com/w/cpp/numeric/ratio/ratio.html) representing the time in seconds from one tick to the next.

The only data stored in a `duration` is a tick count of type `Rep`. If `Rep` is floating point, then the `duration` can represent fractions of ticks. `Period` is included as part of the duration's type, and is only used when converting between different durations.

## Member types

**Member type** – **Definition**

- `rep` – `Rep`, an arithmetic type, or a class emulating an arithmetic type, representing the number of ticks
- `period` – `Period` (until C++17) `typename Period::type` (since C++17), a [`std::ratio`](https://en.cppreference.com/w/cpp/numeric/ratio/ratio.html) representing the tick period (i.e. the number of second's fractions per tick)

## Member functions

- [(constructor)](https://en.cppreference.com/w/cpp/chrono/duration/duration.html) – constructs new duration (public member function)
- [`operator=`](https://en.cppreference.com/w/cpp/chrono/duration/operator=.html) – assigns the contents (public member function)
- [`count`](https://en.cppreference.com/w/cpp/chrono/duration/count.html) – returns the count of ticks (public member function)
- [`zero`](https://en.cppreference.com/w/cpp/chrono/duration/zero.html) [static] – returns the special duration value zero (public static member function)
- [`min`](https://en.cppreference.com/w/cpp/chrono/duration/min.html) [static] – returns the special duration value min (public static member function)
- [`max`](https://en.cppreference.com/w/cpp/chrono/duration/max.html) [static] – returns the special duration value max (public static member function)
- [`operator+`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith.html), [`operator-`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith.html) – implements unary + and unary - (public member function)
- [`operator++`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith2.html), [`operator++(int)`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith2.html), [`operator--`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith2.html), [`operator--(int)`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith2.html) – increments or decrements the tick count (public member function)
- [`operator+=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith3.html), [`operator-=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith3.html), [`operator*=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith3.html), [`operator/=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith3.html), [`operator%=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith3.html) – implements compound assignment between two durations (public member function)

## Non-member functions

- [`operator+`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith4.html), [`operator-`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith4.html), [`operator*`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith4.html), [`operator/`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith4.html), [`operator%`](https://en.cppreference.com/w/cpp/chrono/duration/operator_arith4.html) (C++11) – implements arithmetic operations with durations as arguments (function template)
- [`operator==`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++11), [`operator!=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++11) (removed in C++20), [`operator<`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++11), [`operator<=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++11), [`operator>`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++11), [`operator>=`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++11), [`operator<=>`](https://en.cppreference.com/w/cpp/chrono/duration/operator_cmp.html) (C++20) – compares two durations (function template)
- [`duration_cast`](https://en.cppreference.com/w/cpp/chrono/duration/duration_cast.html) (C++11) – converts a duration to another, with a different tick interval (function template)
- [`floor(std::chrono::duration)`](https://en.cppreference.com/w/cpp/chrono/duration/floor.html) (C++17) – converts a duration to another, rounding down (function template)
- [`ceil(std::chrono::duration)`](https://en.cppreference.com/w/cpp/chrono/duration/ceil.html) (C++17) – converts a duration to another, rounding up (function template)
- [`round(std::chrono::duration)`](https://en.cppreference.com/w/cpp/chrono/duration/round.html) (C++17) – converts a duration to another, rounding to nearest, ties to even (function template)
- [`abs(std::chrono::duration)`](https://en.cppreference.com/w/cpp/chrono/duration/abs.html) (C++17) – obtains the absolute value of the duration (function template)
- [`operator<<`](https://en.cppreference.com/w/cpp/chrono/duration/operator_ltlt.html) (C++20) – performs stream output on a `duration` (function template)
- [`from_stream`](https://en.cppreference.com/w/cpp/chrono/duration/from_stream.html) (C++20) – parses a `duration` from a stream according to the provided format (function template)

## Helper types

A type `/* intXX */` used in the table below means a signed integer type of at least XX bits.

**Type** – **Definition**

- `std::chrono::nanoseconds` – `std::chrono::duration</* int64 */, std::nano>`
- `std::chrono::microseconds` – `std::chrono::duration</* int55 */, std::micro>`
- `std::chrono::milliseconds` – `std::chrono::duration</* int45 */, std::milli>`
- `std::chrono::seconds` – `std::chrono::duration</* int35 */>`
- `std::chrono::minutes` – `std::chrono::duration</* int29 */, std::ratio<60>>`
- `std::chrono::hours` – `std::chrono::duration</* int23 */, std::ratio<3600>>`
- `std::chrono::days` (since C++20) – `std::chrono::duration</* int25 */, std::ratio<86400>>`
- `std::chrono::weeks` (since C++20) – `std::chrono::duration</* int22 */, std::ratio<604800>>`
- `std::chrono::months` (since C++20) – `std::chrono::duration</* int20 */, std::ratio<2629746>>`
- `std::chrono::years` (since C++20) – `std::chrono::duration</* int17 */, std::ratio<31556952>>`

Note: each of the predefined duration types up to `hours` covers a range of at least ±292 years.

> **(since C++20)** Each of the predefined duration types `days`, `weeks`, `months` and `years` covers a range of at least ±40000 years. `years` is equal to 365.2425 `days` (the average length of a Gregorian year). `months` is equal to 30.436875 `days` (exactly 1/12 of `years`).

## Helper classes

- [`std::common_type<std::chrono::duration>`](https://en.cppreference.com/w/cpp/chrono/duration/common_type.html) (C++11) – specializes the [`std::common_type`](https://en.cppreference.com/w/cpp/types/common_type.html) trait (class template specialization)
- [`treat_as_floating_point`](https://en.cppreference.com/w/cpp/chrono/treat_as_floating_point.html) (C++11) – indicates that a duration is convertible to duration with different tick period (class template)
- [`duration_values`](https://en.cppreference.com/w/cpp/chrono/duration_values.html) (C++11) – constructs zero, min, and max values of a tick count of given type (class template)
- [`std::formatter<std::chrono::duration>`](https://en.cppreference.com/w/cpp/chrono/duration/formatter.html) (C++20) – formatting support for `duration` (class template specialization)
- [`std::hash<std::chrono::duration>`](https://en.cppreference.com/w/cpp/chrono/duration/hash.html) (C++26) – hash support for **`std::chrono::duration`** (class template specialization)

## Helper specializations

``` cpp
template< class Rep, class Period >
constexpr bool enable_nonlocking_formatter_optimization<chrono::duration<Rep, Period>>
    = enable_nonlocking_formatter_optimization<Rep>;  // (since C++23)
```

This specialization of [`std::enable_nonlocking_formatter_optimization`](https://en.cppreference.com/w/cpp/utility/format/enable_nonlocking_formatter_optimization.html) enables efficient implementation of [`std::print`](https://en.cppreference.com/w/cpp/io/print.html) and [`std::println`](https://en.cppreference.com/w/cpp/io/println.html) for printing a `chrono::duration` object when the template parameter `Rep` enables it.

## Literals

**Defined in inline namespace `std::literals::chrono_literals`**

- [`operator""h`](https://en.cppreference.com/w/cpp/chrono/operator_q__q_h.html) (C++14) – a `std::chrono::duration` literal representing hours (function)
- [`operator""min`](https://en.cppreference.com/w/cpp/chrono/operator_q__q_min.html) (C++14) – a `std::chrono::duration` literal representing minutes (function)
- [`operator""s`](https://en.cppreference.com/w/cpp/chrono/operator_q__q_s.html) (C++14) – a `std::chrono::duration` literal representing seconds (function)
- [`operator""ms`](https://en.cppreference.com/w/cpp/chrono/operator_q__q_ms.html) (C++14) – a `std::chrono::duration` literal representing milliseconds (function)
- [`operator""us`](https://en.cppreference.com/w/cpp/chrono/operator_q__q_us.html) (C++14) – a `std::chrono::duration` literal representing microseconds (function)
- [`operator""ns`](https://en.cppreference.com/w/cpp/chrono/operator_q__q_ns.html) (C++14) – a `std::chrono::duration` literal representing nanoseconds (function)

> **(since C++20)** Note: the literal suffixes `d` and `y` do not refer to `days` and `years` but to [`day`](https://en.cppreference.com/w/cpp/chrono/day.html) and [`year`](https://en.cppreference.com/w/cpp/chrono/year.html), respectively.

## Notes

The actual time interval (in seconds) that is held by a duration object `d` is roughly equal to `d.count() * D::period::num / D::period::den`, where `D` is of type `chrono::duration<>` and `d` is an object of such type.

| [Feature-test](https://en.cppreference.com/w/cpp/utility/feature_test.html) macro      | Value     | Std     | Feature |
| ----------------------- | --------- | ------- | ------------------------------------ |
| [`__cpp_lib_chrono_udls`](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_chrono_udls) | [`201304L`](https://en.cppreference.com/w/cpp/compiler_support/14.html#cpp_lib_chrono_udls_201304L) | (C++14) | [User-defined literals for time types](https://en.cppreference.com/w/cpp/chrono/duration.html#Literals) |

## Example

This example shows how to define several custom duration types and convert between types:

``` cpp
#include <chrono>
#include <iostream>

using namespace std::chrono_literals;

template<typename T1, typename T2>
using mul = std::ratio_multiply<T1, T2>;

int main()
{
    using microfortnights = std::chrono::duration<float,
        mul<mul<std::ratio<2>, std::chrono::weeks::period>, std::micro>>;
    using nanocenturies = std::chrono::duration<float,
        mul<mul<std::hecto, std::chrono::years::period>, std::nano>>;
    using fps_24 = std::chrono::duration<double, std::ratio<1, 24>>;

    std::cout << "1 second is:\n";

    // integer scale conversion with no precision loss: no cast
    std::cout << std::chrono::milliseconds(1s).count() << " milliseconds\n"
              << std::chrono::microseconds(1s).count() << " microseconds\n"
              << std::chrono::nanoseconds(1s).count() << " nanoseconds\n";

    // integer scale conversion with precision loss: requires a cast
    std::cout << std::chrono::duration_cast<std::chrono::minutes>(1s).count()
              << " minutes\n";
    // alternative to duration_cast:
    std::cout << 1s / 1min << " minutes\n";

    // floating-point scale conversion: no cast
    std::cout << microfortnights(1s).count() << " microfortnights\n"
              << nanocenturies(1s).count() << " nanocenturies\n"
              << fps_24(1s).count() << " frames at 24fps\n";
}
```

Output:

```
1 second is:
1000 milliseconds
1000000 microseconds
1000000000 nanoseconds
0 minutes
0 minutes
0.82672 microfortnights
0.316887 nanocenturies
24 frames at 24fps
```
