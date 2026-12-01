# `std::formatter`

Defined in header [`<format>`](https://en.cppreference.com/w/cpp/header/format.html)

``` cpp
template< class T, class CharT = char >
struct formatter;  // (since C++20)
```

The enabled specializations of `std::formatter` define formatting rules for a given type. Enabled specializations meet the [BasicFormatter](https://en.cppreference.com/w/cpp/named_req/BasicFormatter.html) requirements, and, unless otherwise specified, also meet the [Formatter](https://en.cppreference.com/w/cpp/named_req/Formatter.html) requirements.

For all types `T` and `CharT` for which no specialization `std::formatter<T, CharT>` is enabled, that specialization is a complete type and is disabled.

Disabled specializations do not meet the [Formatter](https://en.cppreference.com/w/cpp/named_req/Formatter.html) requirements, and the following are all `false`:

- [`std::is_default_constructible_v`](https://en.cppreference.com/w/cpp/types/is_default_constructible.html)
- [`std::is_copy_constructible_v`](https://en.cppreference.com/w/cpp/types/is_copy_constructible.html)
- [`std::is_move_constructible_v`](https://en.cppreference.com/w/cpp/types/is_move_constructible.html)
- [`std::is_copy_assignable_v`](https://en.cppreference.com/w/cpp/types/is_copy_assignable.html)
- [`std::is_move_assignable_v`](https://en.cppreference.com/w/cpp/types/is_move_assignable.html).

## Basic standard specializations

In the following list, `CharT` is either `char` or `wchar_t`, `ArithmeticT` is any cv-unqualified arithmetic type other than `char`, `wchar_t`, `char8_t`, `char16_t`, or `char32_t`:

**Character formatters**

``` cpp
template<>
struct formatter<char, char>;  // (1)

template<>
struct formatter<char, wchar_t>;  // (2)

template<>
struct formatter<wchar_t, wchar_t>;  // (3)
```

**String formatters**

``` cpp
template<>
struct formatter<CharT*, CharT>;  // (4)

template<>
struct formatter<const CharT*, CharT>;  // (5)

template< std::size_t N >
struct formatter<CharT[N], CharT>;  // (6)

template< class Traits, class Alloc >
struct formatter<std::basic_string<CharT, Traits, Alloc>, CharT>;  // (7)

template< class Traits >
struct formatter<std::basic_string_view<CharT, Traits>, CharT>;  // (8)
```

**Arithmetic formatters**

``` cpp
template<>
struct formatter<ArithmeticT, CharT>;  // (9)
```

**Pointer formatters**

``` cpp
template<>
struct formatter<std::nullptr_t, CharT>;  // (10)

template<>
struct formatter<void*, CharT>;  // (11)

template<>
struct formatter<const void*, CharT>;  // (12)
```

Formatters for other pointers and pointers to members are disabled.

Specializations such as `std::formatter<wchar_t, char>` and `std::formatter<const char*, wchar_t>` that would require encoding conversions are disabled.

> **(since C++23)** The following specialization are still disabled in C++23 to avoid formatting some `char` sequences as ranges of `wchar_t`:
>
> **Disabled formatters for `wchar_t`**
>
> ``` cpp
> template<>
> struct formatter<char*, wchar_t>;  // (1)
>
> template<>
> struct formatter<const char*, wchar_t>;  // (2)
>
> template< std::size_t N >
> struct formatter<char[N], wchar_t>;  // (3)
>
> template< class Traits, class Allocator >
> struct formatter<std::basic_string<char, Traits, Allocator>, wchar_t>;  // (4)
>
> template< class Traits >
> struct formatter<std::basic_string_view<char, Traits>, wchar_t>;  // (5)
> ```
>
> A *debug-enabled* formatter specialization additionally provides a public non-static member function `constexpr void set_debug_format();` which modifies the state of the formatter object so that it will format the values as [escaped and quoted](https://en.cppreference.com/w/cpp/utility/format/spec.html#Formatting_escaped_characters_and_strings), as if the *type* of the format specifier parsed by the last call to `parse` were `?`.
>
> Each formatter specialization for string or character type is *debug-enabled*.

## Standard format specification

> This section is incomplete  
> Reason: The standard format specification is moved to a separate [page](https://en.cppreference.com/w/cpp/utility/format/spec.html). The section title is temporarily preserved for links to this section. This section will be removed after all those links are settled.

## Standard specializations for library types

- [`std::formatter<std::chrono::duration>`](https://en.cppreference.com/w/cpp/chrono/duration/formatter.html) (C++20) – formatting support for `duration` (class template specialization)
- [`std::formatter<std::chrono::sys_time>`](https://en.cppreference.com/w/cpp/chrono/system_clock/formatter.html) (C++20) – formatting support for `sys_time` (class template specialization)
- [`std::formatter<std::chrono::utc_time>`](https://en.cppreference.com/w/cpp/chrono/utc_clock/formatter.html) (C++20) – formatting support for `utc_time` (class template specialization)
- [`std::formatter<std::chrono::tai_time>`](https://en.cppreference.com/w/cpp/chrono/tai_clock/formatter.html) (C++20) – formatting support for `tai_time` (class template specialization)
- [`std::formatter<std::chrono::gps_time>`](https://en.cppreference.com/w/cpp/chrono/gps_clock/formatter.html) (C++20) – formatting support for `gps_time` (class template specialization)
- [`std::formatter<std::chrono::file_time>`](https://en.cppreference.com/w/cpp/chrono/file_clock/formatter.html) (C++20) – formatting support for `file_time` (class template specialization)
- [`std::formatter<std::chrono::local_time>`](https://en.cppreference.com/w/cpp/chrono/local_t/formatter.html) (C++20) – formatting support for `local_time` (class template specialization)
- [`std::formatter<std::chrono::day>`](https://en.cppreference.com/w/cpp/chrono/day/formatter.html) (C++20) – formatting support for `day` (class template specialization)
- [`std::formatter<std::chrono::month>`](https://en.cppreference.com/w/cpp/chrono/month/formatter.html) (C++20) – formatting support for `month` (class template specialization)
- [`std::formatter<std::chrono::year>`](https://en.cppreference.com/w/cpp/chrono/year/formatter.html) (C++20) – formatting support for `year` (class template specialization)
- [`std::formatter<std::chrono::weekday>`](https://en.cppreference.com/w/cpp/chrono/weekday/formatter.html) (C++20) – formatting support for `weekday` (class template specialization)
- [`std::formatter<std::chrono::weekday_indexed>`](https://en.cppreference.com/w/cpp/chrono/weekday_indexed/formatter.html) (C++20) – formatting support for `weekday_indexed` (class template specialization)
- [`std::formatter<std::chrono::weekday_last>`](https://en.cppreference.com/w/cpp/chrono/weekday_last/formatter.html) (C++20) – formatting support for `weekday_last` (class template specialization)
- [`std::formatter<std::chrono::month_day>`](https://en.cppreference.com/w/cpp/chrono/month_day/formatter.html) (C++20) – formatting support for `month_day` (class template specialization)
- [`std::formatter<std::chrono::month_day_last>`](https://en.cppreference.com/w/cpp/chrono/month_day_last/formatter.html) (C++20) – formatting support for `month_day_last` (class template specialization)
- [`std::formatter<std::chrono::month_weekday>`](https://en.cppreference.com/w/cpp/chrono/month_weekday/formatter.html) (C++20) – formatting support for `month_weekday` (class template specialization)
- [`std::formatter<std::chrono::month_weekday_last>`](https://en.cppreference.com/w/cpp/chrono/month_weekday_last/formatter.html) (C++20) – formatting support for `month_weekday_last` (class template specialization)
- [`std::formatter<std::chrono::year_month>`](https://en.cppreference.com/w/cpp/chrono/year_month/formatter.html) (C++20) – formatting support for `year_month` (class template specialization)
- [`std::formatter<std::chrono::year_month_day>`](https://en.cppreference.com/w/cpp/chrono/year_month_day/formatter.html) (C++20) – formatting support for `year_month_day` (class template specialization)
- [`std::formatter<std::chrono::year_month_day_last>`](https://en.cppreference.com/w/cpp/chrono/year_month_day_last/formatter.html) (C++20) – formatting support for `year_month_day_last` (class template specialization)
- [`std::formatter<std::chrono::year_month_weekday>`](https://en.cppreference.com/w/cpp/chrono/year_month_weekday/formatter.html) (C++20) – formatting support for `year_month_weekday` (class template specialization)
- [`std::formatter<std::chrono::year_month_weekday_last>`](https://en.cppreference.com/w/cpp/chrono/year_month_weekday_last/formatter.html) (C++20) – formatting support for `year_month_weekday_last` (class template specialization)
- [`std::formatter<std::chrono::hh_mm_ss>`](https://en.cppreference.com/w/cpp/chrono/hh_mm_ss/formatter.html) (C++20) – formatting support for `hh_mm_ss` (class template specialization)
- [`std::formatter<std::chrono::sys_info>`](https://en.cppreference.com/w/cpp/chrono/sys_info/formatter.html) (C++20) – formatting support for `sys_info` (class template specialization)
- [`std::formatter<std::chrono::local_info>`](https://en.cppreference.com/w/cpp/chrono/local_info/formatter.html) (C++20) – formatting support for `local_info` (class template specialization)
- [`std::formatter<std::chrono::zoned_time>`](https://en.cppreference.com/w/cpp/chrono/zoned_time/formatter.html) (C++20) – formatting support for `zoned_time` (class template specialization)
- [`std::formatter<std::basic_stacktrace>`](https://en.cppreference.com/w/cpp/utility/basic_stacktrace/formatter.html) (C++23) – formatting support for `basic_stacktrace` (class template specialization)
- [`std::formatter<std::stacktrace_entry>`](https://en.cppreference.com/w/cpp/utility/stacktrace_entry/formatter.html) (C++23) – formatting support for `stacktrace_entry` (class template specialization)
- [`std::formatter<std::thread::id>`](https://en.cppreference.com/w/cpp/thread/thread/id/formatter.html) (C++23) – formatting support for `thread::id` (class template specialization)
- [`std::formatter<std::vector<bool>::reference>`](https://en.cppreference.com/w/cpp/container/vector_bool/reference.html#Helper_classes) (C++23) – formatting support for `vector<bool>::reference` (class template specialization)
- [`std::formatter<pair-or-tuple>`](https://en.cppreference.com/w/cpp/utility/format/tuple_formatter.html) (C++23) – formatting support for `pair` and `tuple` (class template specialization)
- [`std::formatter<range>`](https://en.cppreference.com/w/cpp/utility/format/ranges_formatter.html) (C++23) – formatting support for ranges (class template specialization)
- [`std::formatter<std::stack>`](https://en.cppreference.com/w/cpp/container/stack/formatter.html) (C++23) – formatting support for `std::stack` (class template specialization)
- [`std::formatter<std::queue>`](https://en.cppreference.com/w/cpp/container/queue/formatter.html) (C++23) – formatting support for `std::queue` (class template specialization)
- [`std::formatter<std::priority_queue>`](https://en.cppreference.com/w/cpp/container/priority_queue/formatter.html) (C++23) – formatting support for `std::priority_queue` (class template specialization)
- [`std::formatter<std::filesystem::path>`](https://en.cppreference.com/w/cpp/filesystem/path/formatter.html) (C++26) – formatting support for `filesystem::path` (class template specialization)

## Example

``` cpp
#include <algorithm>
#include <format>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string_view>

struct QuotableString : std::string_view
{};

template<>
struct std::formatter<QuotableString, char>
{
    bool quoted = false;

    template<class ParseContext>
    constexpr ParseContext::iterator parse(ParseContext& ctx)
    {
        auto it = ctx.begin();
        if (it == ctx.end())
            return it;

        if (*it == '#')
        {
            quoted = true;
            ++it;
        }
        if (it != ctx.end() && *it != '}')
            throw std::format_error("Invalid format args for QuotableString.");

        return it;
    }

    template<class FmtContext>
    FmtContext::iterator format(QuotableString s, FmtContext& ctx) const
    {
        std::ostringstream out;
        if (quoted)
            out << std::quoted(s);
        else
            out << s;

        return std::ranges::copy(std::move(out).str(), ctx.out()).out;
    }
};

int main()
{
    QuotableString a("be"), a2(R"( " be " )");
    QuotableString b("a question");
    std::cout << std::format("To {0} or not to {0}, that is {1}.\n", a, b);
    std::cout << std::format("To {0:} or not to {0:}, that is {1:}.\n", a, b);
    std::cout << std::format("To {0:#} or not to {0:#}, that is {1:#}.\n", a2, b);
}
```

Output:

```
To be or not to be, that is a question.
To be or not to be, that is a question.
To " \" be \" " or not to " \" be \" ", that is "a question".
```

## Defect reports

The following behavior-changing defect reports were applied retroactively to previously published C++ standards.

| DR       | Applied to | Behavior as published                    | Correct behavior |
| -------- | ---------- | ---------------------------------------- | ----------------------------- |
| [LWG 3944](https://cplusplus.github.io/LWG/issue3944) | C++23      | some `char` sequences were formattable as ranges of `wchar_t` | disable specializations added |

## See also

- [`basic_format_context`](https://en.cppreference.com/w/cpp/utility/format/basic_format_context.html) (C++20), [`format_context`](https://en.cppreference.com/w/cpp/utility/format/basic_format_context.html) (C++20), [`wformat_context`](https://en.cppreference.com/w/cpp/utility/format/basic_format_context.html) (C++20) – formatting state, including all formatting arguments and the output iterator (class template)
- [`formattable`](https://en.cppreference.com/w/cpp/utility/format/formattable.html) (C++23) – specifies that a type is formattable, that is, it specializes `std::formatter` and provides member functions `parse` and `format` (concept)
- [`range_formatter`](https://en.cppreference.com/w/cpp/utility/format/range_formatter.html) (C++23) – class template that helps implementing `std::formatter` specializations for range types (class template)
