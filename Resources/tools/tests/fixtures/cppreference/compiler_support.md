# C++ compiler support

> This page is maintained as best-effort and may lag behind most recent compiler releases. If you see something is out-of-date, please help us by updating it!

The following tables present compiler support for new C++ features. These include accepted revisions to the standard, as well as various technical specifications:

- [C++26/2c core language features](https://en.cppreference.com/w/cpp/compiler_support.html#cpp26)
- [C++26/2c library features](https://en.cppreference.com/w/cpp/compiler_support.html#C.2B.2B26_library_features)
- [C++23 core language features](https://en.cppreference.com/w/cpp/compiler_support.html#cpp23)
- [C++23 library features](https://en.cppreference.com/w/cpp/compiler_support.html#C.2B.2B23_library_features)
- [C++20 core language features](https://en.cppreference.com/w/cpp/compiler_support.html#cpp20)
- [C++20 library features](https://en.cppreference.com/w/cpp/compiler_support.html#C.2B.2B20_library_features)
- [Older standards](https://en.cppreference.com/w/cpp/compiler_support.html#Older_standards)
- [Vendor compatibility checklists](https://en.cppreference.com/w/cpp/compiler_support/vendors.html)

#### Notes

`*` - hover over a cell marked with the star `*` to see additional pop-up notes.  
DR*nn* - the number *nn* after "DR" denotes target C++ revision the Defect Report is applied to, e.g., DR20 → C++20.

## C++26 features

Note that this list may change, as the draft C++26/2c standard evolves.

### C++26 core language features

| C++26 feature                                         | Paper(s) | GCC | Clang           | MSVC | Apple Clang | EDG eccp | Intel C++ | Nvidia HPC C++ (ex PGI)* | Nvidia nvcc | Cray |
| ----------------------------------------------------- | -------- | --- | --------------- | ---- | ----------- | -------- | --------- | ------------------------ | ----------- | ---- |
| DR98: Removing undefined behavior from lexing         | [P2621R3](https://wg21.link/P2621R3)  | Yes | 3.3             |      | 16.0.0*     |          |           |                          |             | |
| DR98: Making non-encodable string literals ill-formed | [P1854R4](https://wg21.link/P1854R4)  | 14  | 14              |      | 16.0.0*     |          |           |                          |             | |
| [Unevaluated strings](https://en.cppreference.com/w/cpp/language/string_literal.html#Unevaluated_strings)                                   | [P2361R6](https://wg21.link/P2361R6)  | 14  | 17 (partial)* 18 |      | 16.0.0*     |          |           |                          |             | |
| Adding `@`, `$`, and `` ` `` to the [basic character set](https://en.cppreference.com/w/cpp/language/charset.html#Basic_character_set) | [P2558R2](https://wg21.link/P2558R2)  | 15  | Yes             |      | 16.0.0*     |          |           |                          |             | |
| `constexpr` cast from `void*` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_constexpr))*                  | [P2738R1](https://wg21.link/P2738R1)  | 14  | 17              |      |             |          |           |                          |             | |
| DR20: On the ignorability of standard attributes      | [P2552R3](https://wg21.link/P2552R3)  | 15  | Yes             |      |             |          |           |                          |             | |
| DR11: Static storage for braced initializers          | [P2752R3](https://wg21.link/P2752R3)  | 14  |                 |      |             |          |           |                          |             | |
| User-generated [`static_assert`](https://en.cppreference.com/w/cpp/language/static_assert.html) messages ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_static_assert))*        | [P2741R3](https://wg21.link/P2741R3)  | 14  | 17              |      |             |          |           |                          |             | |
| [Placeholder variables with no name](https://en.cppreference.com/w/cpp/language/conflicting_declarations.html#Potentially-conflict_declarations) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_placeholder_variables))*             | [P2169R4](https://wg21.link/P2169R4)  | 14  | 18              |      |             |          |           |                          |             | |
| [Pack indexing](https://en.cppreference.com/w/cpp/language/pack_indexing.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_pack_indexing))*                                  | [P2662R3](https://wg21.link/P2662R3)  | 15  | 19              |      |             |          |           |                          |             | |
| Removing deprecated arithmetic conversion on enumerations | [P2864R2](https://wg21.link/P2864R2)  | 14  | 18              |      |             |          |           |                          |             | |
| DR11/20: Template parameter initialization            | [P2308R1](https://wg21.link/P2308R1)  |     | 18              |      |             |          |           |                          |             | |
| Disallow binding a returned reference to a [temporary](https://en.cppreference.com/w/cpp/language/reference_initialization.html#Lifetime_of_a_temporary)  | [P2748R5](https://wg21.link/P2748R5)  | 14  | 19              |      |             |          |           |                          |             | |
| Attributes for [structured bindings](https://en.cppreference.com/w/cpp/language/structured_binding.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_structured_bindings))*             | [P0609R3](https://wg21.link/P0609R3)  | 15  | 19              |      |             |          |           |                          |             | |
| Erroneous behavior for [uninitialized reads](https://en.cppreference.com/w/cpp/language/default_initialization.html#Read_from_an_indeterminate_byte), `[[indeterminate]]` attribute | [P2795R5](https://wg21.link/P2795R5)  |     |                 |      |             |          |           |                          |             | |
| `= delete("reason");` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_deleted_function))*                          | [P2573R2](https://wg21.link/P2573R2)  | 15  | 19              |      |             |          |           |                          |             | |
| [Variadic](https://en.cppreference.com/w/cpp/language/parameter_pack.html) [friends](https://en.cppreference.com/w/cpp/language/friend.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_variadic_friend))*                               | [P2893R3](https://wg21.link/P2893R3)  | 15  | 20              |      |             |          |           |                          |             | |
| DR98: Clarifying rules for brace elision in [aggregate initialization](https://en.cppreference.com/w/cpp/language/aggregate_initialization.html) | [P3106R1](https://wg21.link/P3106R1)  | Yes | 17              |      |             |          |           |                          |             | |
| DR20: Disallow module declarations to be macros       | [P3034R1](https://wg21.link/P3034R1)  | 15  |                 |      |             |          |           |                          |             | |
| DR11: Trivial infinite loops are not undefined behavior | [P2809R3](https://wg21.link/P2809R3)  | 14  | 19              |      |             |          |           |                          |             | |
| `constexpr` placement new ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_constexpr))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constexpr_new))*               | [P2747R2](https://wg21.link/P2747R2)  | 15  | 20              |      |             |          |           |                          |             | |
| Structured binding declaration as a condition ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_structured_bindings))*  | [P0963R3](https://wg21.link/P0963R3)  | 15  | 6 (partial)*    |      |             |          |           |                          |             | |
| Ordering of [constraints](https://en.cppreference.com/w/cpp/language/constraints.html) involving [fold expressions](https://en.cppreference.com/w/cpp/language/fold.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_fold_expressions))* | [P2963R3](https://wg21.link/P2963R3)  |     | 19              |      |             |          |           |                          |             | |
| [Deleting](https://en.cppreference.com/w/cpp/language/delete.html) a pointer to an incomplete type should be ill-formed | [P3144R2](https://wg21.link/P3144R2)  | 15  | 19              |      |             | 6.7      |           |                          |             | |
| [Structured bindings](https://en.cppreference.com/w/cpp/language/structured_binding.html) can introduce a [pack](https://en.cppreference.com/w/cpp/language/parameter_pack.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_structured_bindings))*       | [P1061R10](https://wg21.link/P1061R10) |     |                 |      |             |          |           |                          |             | |
| `constexpr` structured bindings and references to `constexpr` variables | [P2686R5](https://wg21.link/P2686R5)  |     |                 |      |             | 6.7      |           |                          |             | |
| `constexpr` [exceptions](https://en.cppreference.com/w/cpp/language/exceptions.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_constexpr_exceptions))*                         | [P3068R6](https://wg21.link/P3068R6)  |     |                 |      |             |          |           |                          |             | |
| Oxford variadic comma                                 | [P3176R1](https://wg21.link/P3176R1)  | 15  | 20              |      |             |          |           |                          |             | |
| Removing deprecated array comparisons                 | [P2865R6](https://wg21.link/P2865R6)  | 15  |                 |      |             |          |           |                          |             | |

- `Nvidia HPC C++ (ex PGI)*` – ex Portland Group/PGI
- `16.0.0*` – Xcode 16.0 (16A242d), 16.1 (16B40), 16.2 (16C5032a)
- `17 (partial)*` – Attributes arguments don't yet parse as unevaluated string literals.
- constexpr cast from void* – Feature-testing macro: __cpp_constexpr = 202306L
- User-generated static_assert messages – Feature-testing macro: __cpp_static_assert = 202306L
- Placeholder variables with no name – Feature-testing macro: __cpp_placeholder_variables = 202306L
- Pack indexing – Feature-testing macro: __cpp_pack_indexing = 202311L
- Attributes for structured bindings – Feature-testing macro: __cpp_structured_bindings = 202403L
- = delete("reason"); – Feature-testing macro: __cpp_deleted_function = 202403L
- Variadic friends – Feature-testing macro: __cpp_variadic_friend = 202403L
- constexpr placement new – Feature-testing macro: __cpp_constexpr = 202406L
- constexpr placement new – Feature-testing macro: __cpp_lib_constexpr_new = 202406L
- Structured binding declaration as a condition – Feature-testing macro: __cpp_structured_bindings = 202406L
- `(partial)*` – Supported as an extension, not fully conforming to standardized version.
- Ordering of constraints involving fold expressions – Feature-testing macro: __cpp_fold_expressions = 202406L
- Structured bindings can introduce a pack – Feature-testing macro: __cpp_structured_bindings = 202411L
- constexpr exceptions – Feature-testing macro: __cpp_constexpr_exceptions = 202411L

### C++26 library features

| C++26 feature                                                    | Paper(s) | GCC libstdc++ | Clang libc++ | MSVC STL | Apple Clang* |
| ---------------------------------------------------------------- | -------- | --- | ------ | ---- | ------------ |
| Testing for success or failure of [`<charconv>`](https://en.cppreference.com/w/cpp/header/charconv.html) functions ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_to_chars))*  | [P2497R0](https://wg21.link/P2497R0)  | 14  | 18     |      | 16.0.0* |
| `std::text_encoding`: text encodings identification ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_text_encoding))*       | [P1885R12](https://wg21.link/P1885R12) [P2862R1](https://wg21.link/P2862R1) | 14  |        |      | |
| Arithmetic overloads of [`std::to_string`](https://en.cppreference.com/w/cpp/string/basic_string/to_string.html) and [`std::to_wstring`](https://en.cppreference.com/w/cpp/string/basic_string/to_wstring.html) use [`std::format`](https://en.cppreference.com/w/cpp/utility/format/format.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_to_string))* | [P2587R3](https://wg21.link/P2587R3)  | 14  |        |      | |
| Type checking format args ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_format))*                                 | [P2757R3](https://wg21.link/P2757R3)  | 15  |        |      | |
| Formatting pointers ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_format))*                                       | [P2510R3](https://wg21.link/P2510R3)  | 14* | 17*    | 19.40* * | |
| [Hashing](https://en.cppreference.com/w/cpp/utility/hash.html) support for [`std::chrono`](https://en.cppreference.com/w/cpp/chrono.html) value classes ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_chrono))*           | [P2592R3](https://wg21.link/P2592R3)  |     |        |      | |
| [`<rcu>`](https://en.cppreference.com/w/cpp/header/rcu.html): [Read-Copy Update](https://en.cppreference.com/w/cpp/atomic.html#Read-Copy-Update_Mechanism) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_rcu))*                                 | [P2545R4](https://wg21.link/P2545R4)  |     |        |      | |
| [`<hazard_pointer>`](https://en.cppreference.com/w/cpp/header/hazard_pointer.html): [Hazard Pointers](https://en.cppreference.com/w/cpp/atomic.html#Hazard_Pointers) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_hazard_pointer))*                       | [P2530R3](https://wg21.link/P2530R3)  |     |        |      | |
| ADL-proof [`std::projected`](https://en.cppreference.com/w/cpp/iterator/projected.html)                                       | [P2538R1](https://wg21.link/P2538R1)  | 14* | 18*    | 19.38* * | 16.0.0* |
| `constexpr` stable sorting ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constexpr_algorithms))*                                | [P2562R1](https://wg21.link/P2562R1)  |     |        |      | |
| Member [`std::basic_format_arg::visit()`](https://en.cppreference.com/w/cpp/utility/format/basic_format_arg.html#visit) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_format))*                   | [P2637R3](https://wg21.link/P2637R3)  | 15  | 19     |      | |
| Member [`std::variant::visit()`](https://en.cppreference.com/w/cpp/utility/variant/visit.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_variant))*                            | [P2637R3](https://wg21.link/P2637R3)  | 15  | 18     |      | |
| `std::is_within_lifetime` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_is_within_lifetime))*                                 | [P2641R4](https://wg21.link/P2641R4)  |     |        |      | |
| Extending associative containers with the remaining heterogeneous overloads ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_associative_heterogeneous_insertion))* | [P2363R5](https://wg21.link/P2363R5)  |     |        |      | |
| Enabling the use of [`std::weak_ptr`](https://en.cppreference.com/w/cpp/memory/weak_ptr.html) as keys in unordered associative containers ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_smart_ptr_owner_equality))* | [P1901R2](https://wg21.link/P1901R2)  |     |        |      | |
| Native handles in file streams ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_fstream_native_handle))*                            | [P1759R6](https://wg21.link/P1759R6)  | 14  | 18     |      | 16.0.0* |
| Interfacing string streams with [`std::string_view`](https://en.cppreference.com/w/cpp/string/basic_string_view.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_sstream_from_string_view))*        | [P2495R3](https://wg21.link/P2495R3)  |     | 19     |      | |
| Interfacing [`std::bitset`](https://en.cppreference.com/w/cpp/utility/bitset.html) with [`std::string_view`](https://en.cppreference.com/w/cpp/string/basic_string_view.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_bitset))*         | [P2697R1](https://wg21.link/P2697R1)  |     | 18     |      | 16.0.0* |
| More `constexpr` for [`<cmath>`](https://en.cppreference.com/w/cpp/header/cmath.html) and [`<complex>`](https://en.cppreference.com/w/cpp/header/complex.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constexpr_cmath))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constexpr_complex))*     | [P1383R2](https://wg21.link/P1383R2)  | 4.6 (partial)* |        |      | |
| Adding the new 2022 SI prefixes on ratios: `std::quecto`, `std::ronto`, `std::ronna`, and `std::quetta` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_ratio))* | [P2734R0](https://wg21.link/P2734R0)  | 14  | 17     |      | |
| `std::function_ref`: type-erased callable reference ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_function_ref))*       | [P0792R14](https://wg21.link/P0792R14) |     |        |      | |
| `std::copyable_function` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_copyable_function))*                                  | [P2548R6](https://wg21.link/P2548R6)  |     |        |      | |
| [`std::bind_front`](https://en.cppreference.com/w/cpp/utility/functional/bind_front.html), [`std::bind_back`](https://en.cppreference.com/w/cpp/utility/functional/bind_front.html), and [`std::not_fn`](https://en.cppreference.com/w/cpp/utility/functional/not_fn.html) to NTTP callables ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_bind_front))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_bind_back))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_not_fn))* | [P2714R1](https://wg21.link/P2714R1)  |     |        |      | |
| `std::submdspan()` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_submdspan))*                                        | [P2630R4](https://wg21.link/P2630R4) [P3355R1](https://wg21.link/P3355R1) |     |        |      | |
| Freestanding Language: Optional [`::operator new`](https://en.cppreference.com/w/cpp/memory/new/operator_new.html)                 | [P2013R5](https://wg21.link/P2013R5)  |     |        | N/A  | |
| Freestanding [`std::char_traits`](https://en.cppreference.com/w/cpp/string/char_traits.html), [`std::errc`](https://en.cppreference.com/w/cpp/error/errc.html) and facilities in: [`<charconv>`](https://en.cppreference.com/w/cpp/header/charconv.html), [`<cstdlib>`](https://en.cppreference.com/w/cpp/header/cstdlib.html), [`<cstring>`](https://en.cppreference.com/w/cpp/header/cstring.html), [`<cwchar>`](https://en.cppreference.com/w/cpp/header/cwchar.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_char_traits))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_charconv))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_cstdlib))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_cstring))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_cwchar))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_errc))* | [P2338R4](https://wg21.link/P2338R4)  |     |        | N/A  | |
| More freestanding facilities ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_feature_test_macros))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_functional))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_iterator))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_memory))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_ranges))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_ratio))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_tuple))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_utility))* | [P2198R7](https://wg21.link/P2198R7)  |     |        | N/A  | |
| [Saturation Arithmetic](https://en.cppreference.com/w/cpp/numeric.html#Saturation_arithmetic_.28since_C.2B.2B26.29) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_saturation_arithmetic))*                                     | [P0543R3](https://wg21.link/P0543R3)  | 14  | 18     |      | 16.0.0* |
| [`<debugging>`](https://en.cppreference.com/w/cpp/header/debugging.html): [Debugging support](https://en.cppreference.com/w/cpp/utility.html#Debugging_support) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_debugging))*                          | [P2546R5](https://wg21.link/P2546R5) [P2810R4](https://wg21.link/P2810R4) |     |        |      | |
| [`<linalg>`](https://en.cppreference.com/w/cpp/header/linalg.html): A free function linear algebra interface based on the BLAS ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_linalg))* | [P1673R13](https://wg21.link/P1673R13) [P3050R2](https://wg21.link/P3050R2) [P3222R0](https://wg21.link/P3222R0) |     |        |      | |
| Making [`assert()`](https://en.cppreference.com/w/cpp/error/assert.html) macro user friendly                            | [P2264R7](https://wg21.link/P2264R7)  |     |        |      | |
| Runtime format strings ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_format))*                                    | [P2918R2](https://wg21.link/P2918R2)  | 14  | 18     |      | 16.0.0* |
| `std::span` over an initializer list ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_span_initializer_list))*                      | [P2447R6](https://wg21.link/P2447R6)  |     | 18     |      | 16.0.0* |
| `std::span::at()` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_span))*                                         | [P2821R5](https://wg21.link/P2821R5)  | 14  | 18     |      | 16.0.0* |
| Added tuple protocol to [`std::complex`](https://en.cppreference.com/w/cpp/numeric/complex.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_tuple_like))*                    | [P2819R2](https://wg21.link/P2819R2)  |     | 19     |      | |
| A new specification for [`std::generate_canonical`](https://en.cppreference.com/w/cpp/numeric/random/generate_canonical.html)                | [P0952R2](https://wg21.link/P0952R2)  |     |        | 19.42* | |
| Removing deprecated typedef `std::allocator::is_always_equal`    | [P2868R3](https://wg21.link/P2868R3)  | 15  | 18     |      | 16.0.0* |
| Removing function overload of [`std::basic_string::reserve()`](https://en.cppreference.com/w/cpp/string/basic_string/reserve.html) that takes no argument | [P2870R3](https://wg21.link/P2870R3)  |     | 18     |      | 16.0.0* |
| Removing deprecated Unicode conversion facets ([`<codecvt>`](https://en.cppreference.com/w/cpp/header/codecvt.html))      | [P2871R3](https://wg21.link/P2871R3)  |     | 18     |      | 16.0.0* |
| Freestanding: removing [`std::strtok`](https://en.cppreference.com/w/cpp/string/byte/strtok.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_cstring))*                      | [P2937R0](https://wg21.link/P2937R0)  | 14  |        | 19.40* | |
| Freestanding Library: Partial Classes ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_algorithm))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_array))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_optional))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_string_view))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_variant))* | [P2407R5](https://wg21.link/P2407R5)  | 14  |        | 19.42* | |
| Freestanding Library: `std::inout`, `std::expected`, `std::span` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_expected))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_freestanding_mdspan))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_out_ptr))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_span))* | [P2833R2](https://wg21.link/P2833R2)  | 14  |        | 19.42* | |
| DR23: `std::basic_const_iterator` should follow its underlying type’s convertibility ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_ranges_as_const))* | [P2836R1](https://wg21.link/P2836R1) [P2950R0](https://wg21.link/P2950R0) | 14  |        | 19.40* | |
| DR20: [`std::make_format_args`](https://en.cppreference.com/w/cpp/utility/format/make_format_args.html) now accepts only lvalue references instead of forwarding references | [P2905R2](https://wg21.link/P2905R2)  | 14  | 18     | 19.40* | 16.0.0* |
| DR20: Fix formatting of code units as integers ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_format_uchar))*            | [P2909R4](https://wg21.link/P2909R4)  | 13.3 | 18     | 19.40* | 16.0.0* |
| `views::concat` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_ranges_concat))*                                           | [P2542R8](https://wg21.link/P2542R8)  | 15  |        |      | |
| Concatenation of [strings](https://en.cppreference.com/w/cpp/string/basic_string.html) and [string views](https://en.cppreference.com/w/cpp/string/basic_string_view.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_string_view))*                 | [P2591R5](https://wg21.link/P2591R5)  | 15  | 19     |      | |
| Enabling list-initialization for [algorithms](https://en.cppreference.com/w/cpp/algorithm.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_algorithm_default_value_type))*               | [P2248R8](https://wg21.link/P2248R8) [P3217R0](https://wg21.link/P3217R0) | 15  |        |      | |
| `std::ranges::generate_random` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_ranges_generate_random))*                            | [P1068R11](https://wg21.link/P1068R11) |     |        |      | |
| [Comparisons](https://en.cppreference.com/w/cpp/utility/functional/reference_wrapper/operator_cmp.html) for [`std::reference_wrapper`](https://en.cppreference.com/w/cpp/utility/functional/reference_wrapper.html), and constraints for comparisons of [`std::pair`](https://en.cppreference.com/w/cpp/utility/pair/operator_cmp.html), [`std::tuple`](https://en.cppreference.com/w/cpp/utility/tuple/operator_cmp.html), [`std::optional`](https://en.cppreference.com/w/cpp/utility/optional/operator_cmp.html), and [`std::variant`](https://en.cppreference.com/w/cpp/utility/variant/operator_cmp.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constrained_equality))* ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_reference_wrapper))* | [P2944R3](https://wg21.link/P2944R3)  | 14  | 19 (partial)* |      | |
| Padded mdspan layouts ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_submdspan))*                                     | [P2642R6](https://wg21.link/P2642R6)  |     |        |      | |
| New CTAD for `std::span` and `std::mdspan` with integral constants | [P3029R1](https://wg21.link/P3029R1)  |     | 19     |      | |
| Atomic maximum and minimum ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_atomic_min_max))*                                | [P0493R5](https://wg21.link/P0493R5)  |     |        |      | |
| `std::formatter<std::filesystem::path>` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_format_path))*                   | [P2845R8](https://wg21.link/P2845R8)  |     |        |      | |
| Printing Blank Lines with `std::println()` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_print))*                | [P3142R0](https://wg21.link/P3142R0)  | 14* | 19*    | 19.41* * | |
| Undeprecate `std::polymorphic_allocator::destroy`                | [P2875R4](https://wg21.link/P2875R4)  |     | 15     | 19.41* | |
| Removing deprecated strstreams                                   | [P2867R2](https://wg21.link/P2867R2)  |     | 19     |      | |
| Removing deprecated [`std::shared_ptr`](https://en.cppreference.com/w/cpp/memory/shared_ptr.html) Atomic Access APIs         | [P2869R4](https://wg21.link/P2869R4)  |     |        |      | |
| Removing [`std::wstring_convert`](https://en.cppreference.com/w/cpp/locale/wstring_convert.html)                                  | [P2872R3](https://wg21.link/P2872R3)  |     | 19     |      | |
| DR23: Permit an efficient implementation of `std::print` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_print))*  | [P3107R5](https://wg21.link/P3107R5) [P3235R3](https://wg21.link/P3235R3) |     |        | 19.43* | |
| [Execution library](https://en.cppreference.com/w/cpp/experimental/execution.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_senders))*                                         | [P2300R10](https://wg21.link/P2300R10) [P3396R0](https://wg21.link/P3396R0) |     |        |      | |
| `std::inplace_vector`: dynamically-resizable vector with fixed capacity ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_inplace_vector))* | [P0843R14](https://wg21.link/P0843R14) |     |        |      | |
| `std::philox_engine`: counter-based random number engine ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_philox_engine))*  | [P2075R6](https://wg21.link/P2075R6)  |     |        |      | |
| [`std::optional`](https://en.cppreference.com/w/cpp/utility/optional.html) range support ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_optional_range_support))*                             | [P3168R2](https://wg21.link/P3168R2)  |     |        |      | |
| `std::is_virtual_base_of`: type trait for detecting virtual base classes ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_is_virtual_base_of))* | [P2985R0](https://wg21.link/P2985R0)  | 15  | 20     |      | |
| `std::dims` for `std::mdspan` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_mdspan))*                             | [P2389R2](https://wg21.link/P2389R2)  |     | 19     |      | |
| DR11: Formal specification of the type of [`std::ignore`](https://en.cppreference.com/w/cpp/utility/tuple/ignore.html)          | [P2968R2](https://wg21.link/P2968R2)  | 15  | 19     | 19.42* | |
| DR20: Removing the common reference requirement from the indirectly invocable concepts ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_ranges))* | [P2997R1](https://wg21.link/P2997R1)  | 15  | 19     | 19.42* | |
| Deprecating [`std::is_trivial`](https://en.cppreference.com/w/cpp/types/is_trivial.html) and [`std::is_trivial_v`](https://en.cppreference.com/w/cpp/types/is_trivial.html)            | [P3247R2](https://wg21.link/P3247R2)  | 15  |        |      | |
| DR20: Algorithm function objects                                 | [P3136R1](https://wg21.link/P3136R1)  | Yes | Yes    | 19.39* | Yes |
| `std::ranges::cache_latest_view` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_ranges_cache_latest))*                          | [P3138R5](https://wg21.link/P3138R5)  |     |        |      | |
| Constraining `std::expected` [equality operators](https://en.cppreference.com/w/cpp/utility/expected/operator_cmp.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constrained_equality))*           | [P3379R0](https://wg21.link/P3379R0)  | 15  |        |      | |
| `std::aligned_accessor`: an `std::mdspan` accessor expressing pointer over-alignment ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_aligned_accessor))* | [P2897R7](https://wg21.link/P2897R7)  |     |        |      | |
| `std::is_sufficiently_aligned`: checks a pointer’s alignment precondition ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_is_sufficiently_aligned))* | [P2897R7](https://wg21.link/P2897R7)  |     |        |      | |
| `std::atomic_ref::address()` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_atomic_ref))*                              | [P2835R7](https://wg21.link/P2835R7)  |     |        |      | |
| DR11/20: cv-qualified types in [`std::atomic`](https://en.cppreference.com/w/cpp/atomic/atomic.html) and `std::atomic_ref` | [P3323R1](https://wg21.link/P3323R1)  |     |        |      | |
| `constexpr` [`std::atomic`](https://en.cppreference.com/w/cpp/atomic/atomic.html) and `std::atomic_ref` ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constexpr_atomic))*           | [P3309R3](https://wg21.link/P3309R3)  |     |        |      | |
| `constexpr` for [specialized memory algorithms](https://en.cppreference.com/w/cpp/memory.html#Uninitialized_memory_algorithms) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_raw_memory_algorithms))*             | [P3508R0](https://wg21.link/P3508R0) [P3369R0](https://wg21.link/P3369R0) |     |        |      | |
| Added new library headers from C23                               | [P3370R1](https://wg21.link/P3370R1)  |     |        |      | |
| [`<simd>`](https://en.cppreference.com/w/cpp/header/simd.html): [data-parallel types](https://en.cppreference.com/w/cpp/numeric/simd.html) ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_simd))*                             | [P1928R15](https://wg21.link/P1928R15) |     |        |      | |
| A utility for creating [execution environments](https://en.cppreference.com/w/cpp/experimental/execution.html#Environments)                    | [P3325R5](https://wg21.link/P3325R5)  |     |        |      | |
| `constexpr` for exception types, e.g. [`std::bad_alloc`](https://en.cppreference.com/w/cpp/memory/new/bad_alloc.html), [`std::bad_cast`](https://en.cppreference.com/w/cpp/types/bad_cast.html) etc. ([FTM](https://en.cppreference.com/w/cpp/feature_test.html#cpp_lib_constexpr_exceptions))* | [P3068R6](https://wg21.link/P3068R6)  |     |        |      | |

- `Apple Clang*` – C++ Standard Library
- Testing for success or failure of `<charconv>` functions – Feature-testing macro: __cpp_lib_to_chars = 202306L
- `16.0.0*` – Xcode 16.0 (16A242d), 16.1 (16B40), 16.2 (16C5032a)
- std::text_encoding: text encodings identification – Feature-testing macro: __cpp_lib_text_encoding = 202306L
- Arithmetic overloads of std::to_string and std::to_wstring use std::format – Feature-testing macro: __cpp_lib_to_string = 202306L
- Type checking format args – Feature-testing macro: __cpp_lib_format = 202305L
- Formatting pointers – Feature-testing macro: __cpp_lib_format = 202304L
- Formatting pointers – Treated as a defect report against C++20.
- `19.40*` – VS 2022 17.10
- Hashing support for std::chrono value classes – Feature-testing macro: __cpp_lib_chrono = 202306L
- `<rcu>`: Read-Copy Update – Feature-testing macro: __cpp_lib_rcu = 202306L
- `<hazard_pointer>`: Hazard Pointers – Feature-testing macro: __cpp_lib_hazard_pointer = 202306L
- ADL-proof std::projected – Treated as a defect report against C++20.
- `19.38*` – VS 2022 17.8
- constexpr stable sorting – Feature-testing macro: __cpp_lib_constexpr_algorithms = 202306L
- Member std::basic_format_arg::visit() – Feature-testing macro: __cpp_lib_format = 202306L
- Member std::variant::visit() – Feature-testing macro: __cpp_lib_variant = 202306L
- std::is_within_lifetime – Feature-testing macro: __cpp_lib_is_within_lifetime = 202306L
- Extending associative containers with the remaining heterogeneous overloads – Feature-testing macro: __cpp_lib_associative_heterogeneous_insertion = 202306L
- Enabling the use of std::weak_ptr as keys in unordered associative containers – Feature-testing macro: __cpp_lib_smart_ptr_owner_equality = 202306L
- Native handles in file streams – Feature-testing macro: __cpp_lib_fstream_native_handle = 202306L
- Interfacing string streams with std::string_view – Feature-testing macro: __cpp_lib_sstream_from_string_view = 202306L
- Interfacing std::bitset with std::string_view – Feature-testing macro: __cpp_lib_bitset = 202306L
- More constexpr for `<cmath>` and `<complex>` – Feature-testing macro: __cpp_lib_constexpr_cmath = 202306L
- More constexpr for `<cmath>` and `<complex>` – Feature-testing macro: __cpp_lib_constexpr_complex = 202306L
- `4.6 (partial)*` – implemented in C++11 mode, for functions in `<cmath>` except for three-dimensional std::hypot
- Adding the new 2022 SI prefixes on ratios: std::quecto, std::ronto, std::ronna, and std::quetta – Feature-testing macro: __cpp_lib_ratio = 202306L
- std::function_ref: type-erased callable reference – Feature-testing macro: __cpp_lib_function_ref = 202306L
- std::copyable_function – Feature-testing macro: __cpp_lib_copyable_function = 202306L
- std::bind_front, std::bind_back, and std::not_fn to NTTP callables – Feature-testing macro: __cpp_lib_bind_front = 202306L
- std::bind_front, std::bind_back, and std::not_fn to NTTP callables – Feature-testing macro: __cpp_lib_bind_back = 202306L
- std::bind_front, std::bind_back, and std::not_fn to NTTP callables – Feature-testing macro: __cpp_lib_not_fn = 202306L
- std::submdspan() – Feature-testing macro: __cpp_lib_submdspan = 202306L
- Freestanding std::char_traits, std::errc and facilities in: `<charconv>`, `<cstdlib>`, `<cstring>`, `<cwchar>` – Feature-testing macro: __cpp_lib_freestanding_char_traits = 202306L
- Freestanding std::char_traits, std::errc and facilities in: `<charconv>`, `<cstdlib>`, `<cstring>`, `<cwchar>` – Feature-testing macro: __cpp_lib_freestanding_charconv = 202306L
- Freestanding std::char_traits, std::errc and facilities in: `<charconv>`, `<cstdlib>`, `<cstring>`, `<cwchar>` – Feature-testing macro: __cpp_lib_freestanding_cstdlib = 202306L
- Freestanding std::char_traits, std::errc and facilities in: `<charconv>`, `<cstdlib>`, `<cstring>`, `<cwchar>` – Feature-testing macro: __cpp_lib_freestanding_cstring = 202306L
- Freestanding std::char_traits, std::errc and facilities in: `<charconv>`, `<cstdlib>`, `<cstring>`, `<cwchar>` – Feature-testing macro: __cpp_lib_freestanding_cwchar = 202306L
- Freestanding std::char_traits, std::errc and facilities in: `<charconv>`, `<cstdlib>`, `<cstring>`, `<cwchar>` – Feature-testing macro: __cpp_lib_freestanding_errc = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_feature_test_macros = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_functional = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_iterator = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_memory = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_ranges = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_ratio = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_tuple = 202306L
- More freestanding facilities – Feature-testing macro: __cpp_lib_freestanding_utility = 202306L
- Saturation Arithmetic – Feature-testing macro: __cpp_lib_saturation_arithmetic = 202311L
- `<debugging>`: Debugging support – Feature-testing macro: __cpp_lib_debugging = 202311L __cpp_lib_debugging = 202403L
- `<linalg>`: A free function linear algebra interface based on the BLAS – Feature-testing macro: __cpp_lib_linalg = 202311L
- Runtime format strings – Feature-testing macro: __cpp_lib_format = 202311L
- std::span over an initializer list – Feature-testing macro: __cpp_lib_span_initializer_list = 202311L
- std::span::at() – Feature-testing macro: __cpp_lib_span = 202311L
- Added tuple protocol to std::complex – Feature-testing macro: __cpp_lib_tuple_like = 202311L
- `19.42*` – VS 2022 17.12
- Freestanding: removing std::strtok – Feature-testing macro: __cpp_lib_freestanding_cstring = 202311L
- Freestanding Library: Partial Classes – Feature-testing macro: __cpp_lib_freestanding_algorithm = 202311L
- Freestanding Library: Partial Classes – Feature-testing macro: __cpp_lib_freestanding_array = 202311L
- Freestanding Library: Partial Classes – Feature-testing macro: __cpp_lib_freestanding_optional = 202311L
- Freestanding Library: Partial Classes – Feature-testing macro: __cpp_lib_freestanding_string_view = 202311L
- Freestanding Library: Partial Classes – Feature-testing macro: __cpp_lib_freestanding_variant = 202311L
- Freestanding Library: std::inout, std::expected, std::span – Feature-testing macro: __cpp_lib_freestanding_expected = 202311L
- Freestanding Library: std::inout, std::expected, std::span – Feature-testing macro: __cpp_lib_freestanding_mdspan = 202311L
- Freestanding Library: std::inout, std::expected, std::span – Feature-testing macro: __cpp_lib_out_ptr = 202311L
- Freestanding Library: std::inout, std::expected, std::span – Feature-testing macro: __cpp_lib_span = 202311L
- DR23: std::basic_const_iterator should follow its underlying type’s convertibility – Feature-testing macro: __cpp_lib_ranges_as_const = 202311L
- DR20: Fix formatting of code units as integers – Feature-testing macro: __cpp_lib_format_uchar = 202311L
- views::concat – Feature-testing macro: __cpp_lib_ranges_concat = 202403L
- Concatenation of strings and string views – Feature-testing macro: __cpp_lib_string_view = 202403L
- Enabling list-initialization for algorithms – Feature-testing macro: __cpp_lib_algorithm_default_value_type = 202403L
- std::ranges::generate_random – Feature-testing macro: __cpp_lib_ranges_generate_random = 202403L
- Comparisons for std::reference_wrapper, and constraints for comparisons of std::pair, std::tuple, std::optional, and std::variant – Feature-testing macro: __cpp_lib_constrained_equality = 202403L
- Comparisons for std::reference_wrapper, and constraints for comparisons of std::pair, std::tuple, std::optional, and std::variant – Feature-testing macro: __cpp_lib_reference_wrapper = 202403L
- Comparisons for std::reference_wrapper, and constraints for comparisons of std::pair, std::tuple, std::optional, and std::variant – Constrained equality is not implemented
- Padded mdspan layouts – Feature-testing macro: __cpp_lib_submdspan = 202403L
- Atomic maximum and minimum – Feature-testing macro: __cpp_lib_atomic_min_max = 202403L
- `std::formatter<std::filesystem::path>` – Feature-testing macro: __cpp_lib_format_path = 202403L
- Printing Blank Lines with std::println() – Feature-testing macro: __cpp_lib_print = 202403L
- Printing Blank Lines with std::println() – Treated as a defect report against C++23.
- `19.41*` – VS 2022 17.11
- DR23: Permit an efficient implementation of std::print – Feature-testing macro: __cpp_lib_print = 202403L
- `19.43*` – VS 2022 17.13
- Execution library – Feature-testing macro: __cpp_lib_senders = 202406L
- std::inplace_vector: dynamically-resizable vector with fixed capacity – Feature-testing macro: __cpp_lib_inplace_vector = 202406L
- std::philox_engine: counter-based random number engine – Feature-testing macro: __cpp_lib_philox_engine = 202406L
- std::optional range support – Feature-testing macro: __cpp_lib_optional_range_support = 202406L
- std::is_virtual_base_of: type trait for detecting virtual base classes – Feature-testing macro: __cpp_lib_is_virtual_base_of = 202406L
- std::dims for std::mdspan – Feature-testing macro: __cpp_lib_mdspan = 202406L
- DR20: Removing the common reference requirement from the indirectly invocable concepts – Feature-testing macro: __cpp_lib_ranges = 202406L
- `19.39*` – VS 2022 17.9
- std::ranges::cache_latest_view – Feature-testing macro: __cpp_lib_ranges_cache_latest = 202411L
- Constraining std::expected equality operators – Feature-testing macro: __cpp_lib_constrained_equality = 202411L
- std::aligned_accessor: an std::mdspan accessor expressing pointer over-alignment – Feature-testing macro: __cpp_lib_aligned_accessor = 202411L
- std::is_sufficiently_aligned: checks a pointer’s alignment precondition – Feature-testing macro: __cpp_lib_is_sufficiently_aligned = 202411L
- std::atomic_ref::address() – Feature-testing macro: __cpp_lib_atomic_ref = 202411L
- constexpr std::atomic and std::atomic_ref – Feature-testing macro: __cpp_lib_constexpr_atomic = 202411L
- constexpr for specialized memory algorithms – Feature-testing macro: __cpp_lib_raw_memory_algorithms = 202411L
- `<simd>`: data-parallel types – Feature-testing macro: __cpp_lib_simd = 202411L
- constexpr for exception types, e.g. std::bad_alloc, std::bad_cast etc. – Feature-testing macro: __cpp_lib_constexpr_exceptions = 202411L
