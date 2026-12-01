# Lambda expressions (since C++11)

Constructs a [closure](https://en.wikipedia.org/wiki/Closure_(computer_science)) (an unnamed function object capable of capturing variables in scope).

### Syntax

#### Lambda expressions without an explicit template parameter list (possibly non-generic)

- **(1)** `[`*captures*`]` *front-attr* (optional) `(`*params*`)` *specs* (optional) *exception* (optional) *back-attr* (optional) *trailing-type* (optional) *requires* (optional) `{` *body* `}`
- **(2)** `[`*captures*`] {` *body* `}` (until C++23)
- **(2)** `[`*captures*`]` *front-attr* (optional) *trailing-type* (optional) `{` *body* `}` (since C++23)
- **(3)** `[`*captures*`]` *front-attr* (optional) *exception* *back-attr* (optional) *trailing-type* (optional) `{` *body* `}` (since C++23)
- **(4)** `[`*captures*`]` *front-attr* (optional) *specs* *exception* (optional) *back-attr* (optional) *trailing-type* (optional) `{` *body* `}` (since C++23)

#### Lambda expressions with an explicit template parameter list (always generic) (since C++20)

- **(1)** `[`*captures*`] <`*tparams*`>` *t-requires* (optional) *front-attr* (optional) `(`*params*`)` *specs* (optional) *exception* (optional) *back-attr* (optional) *trailing-type* (optional) *requires* (optional) `{` *body* `}`
- **(2)** `[`*captures*`] <`*tparams*`>` *t-requires* (optional) `{` *body* `}` (until C++23)
- **(2)** `[`*captures*`] <`*tparams*`>` *t-requires* (optional) *front-attr* (optional) *trailing-type* (optional) `{` *body* `}` (since C++23)
- **(3)** `[`*captures*`] <`*tparams*`>` *t-requires* (optional) *front-attr* (optional) *exception* *back-attr* (optional) *trailing-type* (optional) `{` *body* `}` (since C++23)
- **(4)** `[`*captures*`] <`*tparams*`>` *t-requires* (optional) *front-attr* (optional) *specs* *exception* (optional) *back-attr* (optional) *trailing-type* (optional) `{` *body* `}` (since C++23)

- **1)** The lambda expression with a parameter list.
- **2-4)** The lambda expression without a parameter list.
  - **2)** The simplest syntax. *back-attr* cannot be applied.
  - **3,4)** *back-attr* can only be applied if any of *specs* and *exception* is present.

### Explanation

- ***captures*** – A comma-separated list of zero or more [captures](https://en.cppreference.com/w/cpp/language/lambda.html#Lambda_capture), optionally beginning with a *capture-default*.

  See [below](https://en.cppreference.com/w/cpp/language/lambda.html#Lambda_capture) for the detailed description of captures.

  A lambda expression can use a variable without capturing it if the variable

  - is a non-local variable or has static or thread local [storage duration](https://en.cppreference.com/w/cpp/language/storage_duration.html) (in which case the variable cannot be captured), or
  - is a reference that has been initialized with a [constant expression](https://en.cppreference.com/w/cpp/language/constant_expression.html#Constant_expression).

  A lambda expression can read the value of a variable without capturing it if the variable

  - has const non-volatile integral or enumeration type and has been initialized with a [constant expression](https://en.cppreference.com/w/cpp/language/constant_expression.html#Constant_expression), or
  - is constexpr and has no mutable members.

- ***tparams*** – A non-empty comma-separated list of [template parameters](https://en.cppreference.com/w/cpp/language/template_parameters.html), used to provide names to the template parameters of a generic lambda (see `ClosureType::operator()` below).

- ***t-requires*** – Adds [constraints](https://en.cppreference.com/w/cpp/language/constraints.html) to *tparams*.

  > **(since C++23)** If *t-requires* ends with an attribute specifier sequence, the attributes in the sequence are treated as attributes in *front-attr*.

- ***front-attr*** – (since C++23) An [attribute specifier sequence](https://en.cppreference.com/w/cpp/language/attributes.html) applies to `operator()` of the closure type (and thus the `[[noreturn]]` attribute can be used).

- ***params*** – The [parameter list](https://en.cppreference.com/w/cpp/language/function.html#Parameter_list) of `operator()` of the closure type.

  > **(since C++23)** It can have an [explicit object parameter](https://en.cppreference.com/w/cpp/language/function.html#Parameter_list).

- ***specs*** – A list of the following specifiers, each specifier is allowed at most once in each sequence.

  - **Specifier:** `mutable`
    - **Effect:** Allows *body* to modify the objects captured by copy, and to call their non-const member functions.

      > **(since C++23)**
      >
      > - Cannot be used if an explicit object parameter is present.
  - **Specifier:** `constexpr` (since C++17)
    - **Effect:** Explicitly specifies that `operator()` is a [constexpr function](https://en.cppreference.com/w/cpp/language/constexpr.html#constexpr_function).

      - If `operator()` satisfy all constexpr function requirements, `operator()` will be constexpr even if `constexpr` is not present.
  - **Specifier:** `consteval` (since C++20)
    - **Effect:** Specifies that `operator()` is an [immediate function](https://en.cppreference.com/w/cpp/language/consteval.html).

      - `consteval` and `constexpr` cannot be specified at the same time.
  - **Specifier:** `static` (since C++23)
    - **Effect:** Specifies that `operator()` is a [static member function](https://en.cppreference.com/w/cpp/language/static.html#Static_member_functions).

      - `static` and `mutable` cannot be specified at the same time.
      - Cannot be used if *captures* is not empty, or an explicit object parameter is present.

- ***exception*** – Provides the [dynamic exception specification](https://en.cppreference.com/w/cpp/language/except_spec.html) or (until C++20) the [noexcept specifier](https://en.cppreference.com/w/cpp/language/noexcept_spec.html) for `operator()` of the closure type.

- ***back-attr*** – An [attribute specifier sequence](https://en.cppreference.com/w/cpp/language/attributes.html) applies to the type of `operator()` of the closure type (and thus the `[[noreturn]]` attribute cannot be used).

- ***trailing-type*** – `->` *ret*, where *ret* specifies the return type.

- ***requires*** – (since C++20) Adds [constraints](https://en.cppreference.com/w/cpp/language/constraints.html) to `operator()` of the closure type.

- ***body*** – The function body.

> **(since C++14)** If [`auto`](https://en.cppreference.com/w/cpp/language/auto.html) is used as a type of a parameter or an explicit template parameter list is provided (since C++20), the lambda is a *generic lambda*.

A variable `__func__` is implicitly defined at the beginning of *body*, with semantics as described [here](https://en.cppreference.com/w/cpp/language/function.html#func).

### Closure type

The lambda expression is a prvalue expression of unique unnamed non-[union](https://en.cppreference.com/w/cpp/language/union.html) non-[aggregate](https://en.cppreference.com/w/cpp/language/aggregate_initialization.html) class type, known as *closure type*, which is declared (for the purposes of [ADL](https://en.cppreference.com/w/cpp/language/adl.html)) in the smallest block scope, class scope, or namespace scope that contains the lambda expression.

> **(since C++20)** The closure type is a [structural](https://en.cppreference.com/w/cpp/language/template_parameters.html#Non-type_template_parameter) type if and only if *captures* is empty.

The closure type has the following members, they cannot be [explicitly instantiated](https://en.cppreference.com/w/cpp/language/function_template.html#Explicit_instantiation), [explicitly specialized](https://en.cppreference.com/w/cpp/language/template_specialization.html), or (since C++14) named in a [friend declaration](https://en.cppreference.com/w/cpp/language/friend.html):

## ClosureType::operator()(*params*)

``` cpp
ret operator()(params) { body }  // (static and const may be present, see below)

template<template-params>
ret operator()(params) { body }  // (since C++14) (generic lambda, static and const may be present, see below)
```

Executes the body of the lambda expression, when invoked. When accessing a variable, accesses its captured copy (for the entities captured by copy), or the original object (for the entities captured by reference).

The parameter list of `operator()` is *params* if it is provided, otherwise the parameter list is empty.

The return type of `operator()` is the type specified in *trailing-type*.

If *trailing-type* is not provided, the return type of `operator()` is automatically [deduced](https://en.cppreference.com/w/cpp/language/function.html#Return_type_deduction).[¹](https://en.cppreference.com/w/cpp/language/lambda.html#cite_note-1)

Unless the keyword `mutable` was used in the lambda specifiers, or an explicit object parameter is present (since C++23), the cv-qualifier of `operator()` is `const` and the objects that were captured by copy are non-modifiable from inside this `operator()`. Explicit `const` qualifier is not allowed. `operator()` is never virtual and cannot have the `volatile` qualifier.

> **(since C++17)** `operator()` is always constexpr if it satisfies the requirements of a [constexpr function](https://en.cppreference.com/w/cpp/language/constexpr.html). It is also constexpr if the keyword `constexpr` was used in the lambda specifiers.
>
> **(since C++20)** `operator()` is an [immediate function](https://en.cppreference.com/w/cpp/language/consteval.html) if the keyword `consteval` was used in the lambda specifiers.
>
> **(since C++23)** `operator()` is a [static member function](https://en.cppreference.com/w/cpp/language/static.html#Static_member_functions) if the keyword `static` was used in the lambda specifiers.
>
> `operator()` is an [explicit object member function](https://en.cppreference.com/w/cpp/language/member_functions.html#Explicit_object_member_functions) if *params* contains an explicit object parameter.

> **(since C++14)** For each parameter in *params* whose type is specified as `auto`, an invented template parameter is added to *template-params*, in order of appearance. The invented template parameter may be a [parameter pack](https://en.cppreference.com/w/cpp/language/parameter_pack.html) if the corresponding function member of *params* is a function parameter pack.
>
> ``` cpp
> // generic lambda, operator() is a template with two parameters
> auto glambda = [](auto a, auto&& b) { return a < b; };
> bool b = glambda(3, 3.14); // OK
>
> // generic lambda, operator() is a template with one parameter
> auto vglambda = [](auto printer)
> {
>     return [=](auto&&... ts) // generic lambda, ts is a parameter pack
>     {
>         printer(std::forward<decltype(ts)>(ts)...);
>         // nullary lambda (takes no parameters):
>         return [=] { printer(ts...); };
>     };
> };
>
> auto p = vglambda([](auto v1, auto v2, auto v3)
> {
>     std::cout << v1 << v2 << v3;
> });
>
> auto q = p(1, 'a', 3.14); // outputs 1a3.14
> q();                      // outputs 1a3.14
> ```

> **(since C++20)** If the lambda definition uses an explicit template parameter list, that template parameter list is used with `operator()`. For each parameter in *params* whose type is specified as `auto`, an additional invented template parameter is appended to the end of that template parameter list:
>
> ``` cpp
> // generic lambda, operator() is a template with two parameters
> auto glambda = []<class T>(T a, auto&& b) { return a < b; };
>
> // generic lambda, operator() is a template with one parameter pack
> auto f = []<typename... Ts>(Ts&&... ts)
> {
>     return foo(std::forward<Ts>(ts)...);
> };
> ```

The exception specification *exception* on the lambda expression applies to `operator()`.

For the purpose of [name lookup](https://en.cppreference.com/w/cpp/language/lookup.html), determining the type and value of the [`this` pointer](https://en.cppreference.com/w/cpp/language/this.html) and for accessing non-static class members, the body of the closure type's `operator()` is considered in the context of the lambda expression.

``` cpp
struct X
{
    int x, y;
    int operator()(int);
    void f()
    {
        // the context of the following lambda is the member function X::f
        [=]() -> int
        {
            return operator()(this->x + y); // X::operator()(this->x + (*this).y)
                                            // this has type X*
        };
    }
};
```

### Dangling references

If a non-reference entity is captured by reference, implicitly or explicitly, and `operator()` of the closure object is invoked after the entity's lifetime has ended, undefined behavior occurs. The C++ closures do not extend the lifetimes of objects captured by reference.

Same applies to the lifetime of the current `*this` object captured via `this`.

1.  Although function return type deduction is introduced in C++14, its rule is available for lambda return type deduction in C++11.

## ClosureType::operator *ret*`(*)(`*params*)()

**capture-less non-generic lambda**

``` cpp
using F = ret(*)(params);
operator F() const noexcept;  // (until C++17)

using F = ret(*)(params);
constexpr operator F() const noexcept;  // (since C++17)
```

**capture-less generic lambda**

``` cpp
template<template-params> using fptr_t = /* see below */;
template<template-params>
operator fptr_t<template-params>() const noexcept;  // (since C++14) (until C++17)

template<template-params> using fptr_t = /* see below */;
template<template-params>
constexpr operator fptr_t<template-params>() const noexcept;  // (since C++17)
```

This [user-defined conversion function](https://en.cppreference.com/w/cpp/language/cast_operator.html) is only defined if the capture list of the lambda expression is empty and has no explicit object parameter (since C++23). It is a public, constexpr, (since C++17) non-virtual, non-explicit, const noexcept member function of the closure object.

> **(since C++20)** This function is an [immediate function](https://en.cppreference.com/w/cpp/language/consteval.html) if the function call operator (or specialization, for generic lambdas) is an immediate function.

> **(since C++14)** A generic capture-less lambda has a user-defined conversion function template with the same invented template parameter list as `operator()`.
>
> ``` cpp
> void f1(int (*)(int)) {}
> void f2(char (*)(int)) {}
> void h(int (*)(int)) {}  // #1
> void h(char (*)(int)) {} // #2
>
> auto glambda = [](auto a) { return a; };
> f1(glambda); // OK
> f2(glambda); // error: not convertible
> h(glambda);  // OK: calls #1 since #2 is not convertible
>
> int& (*fpi)(int*) = [](auto* a) -> auto& { return *a; }; // OK
> ```

> **(until C++14)** The value returned by the conversion function is a pointer to a function with C++ [language linkage](https://en.cppreference.com/w/cpp/language/language_linkage.html) that, when invoked, has the same effect as invoking the closure type's function call operator on a default-constructed instance of the closure type.
>
> **(since C++14) (until C++23)** The value returned by the conversion function (template) is a pointer to a function with C++ [language linkage](https://en.cppreference.com/w/cpp/language/language_linkage.html) that, when invoked, has the same effect as:
>
> - for non-generic lambdas, invoking the closure type's `operator()` on a default-constructed instance of the closure type.
> - for generic lambdas, invoking the generic lambda's corresponding `operator()` specialization on a default-constructed instance of the closure type.
>
> **(since C++23)** The value returned by the conversion function (template) is
>
> - if `operator()` is static, a pointer to that `operator()` with C++ [language linkage](https://en.cppreference.com/w/cpp/language/language_linkage.html),
> - otherwise, a pointer to a function with C++ [language linkage](https://en.cppreference.com/w/cpp/language/language_linkage.html) that, when invoked, has the same effect as:
>   - for non-generic lambdas, invoking the closure type's `operator()` on a default-constructed instance of the closure type.
>   - for generic lambdas, invoking the generic lambda's corresponding `operator()` specialization on a default-constructed instance of the closure type.

> **(since C++17)** This function is constexpr if the function call operator (or specialization, for generic lambdas) is constexpr.
>
> ``` cpp
> auto Fwd = [](int(*fp)(int), auto a) { return fp(a); };
> auto C = [](auto a) { return a; };
> static_assert(Fwd(C, 3) == 3);  // OK
>
> auto NC = [](auto a) { static int s; return a; };
> static_assert(Fwd(NC, 3) == 3); // error: no specialization can be
>                                 // constexpr because of static s
> ```
>
> If the closure object's `operator()` has a non-throwing exception specification, then the pointer returned by this function has the type pointer to noexcept function.

## ClosureType::ClosureType()

``` cpp
ClosureType() = default;  // (since C++20) (only if no captures are specified)
ClosureType(const ClosureType&) = default;
ClosureType(ClosureType&&) = default;
```

> **(until C++20)** Closure types are not [DefaultConstructible](https://en.cppreference.com/w/cpp/named_req/DefaultConstructible.html). Closure types have no default constructor.
>
> **(since C++20)** If no *captures* are specified, the closure type has a defaulted default constructor. Otherwise, it has no default constructor (this includes the case when there is a *capture-default*, even if it does not actually capture anything).

The copy constructor and the move constructor are declared as defaulted and may be implicitly-defined according to the usual rules for [copy constructors](https://en.cppreference.com/w/cpp/language/copy_constructor.html) and [move constructors](https://en.cppreference.com/w/cpp/language/move_constructor.html).

## ClosureType::operator=(const ClosureType&)

``` cpp
ClosureType& operator=(const ClosureType&) = delete;  // (until C++20)

ClosureType& operator=(const ClosureType&) = default;
ClosureType& operator=(ClosureType&&) = default;  // (since C++20) (only if no captures are specified)

ClosureType& operator=(const ClosureType&) = delete;  // (since C++20) (otherwise)
```

> **(until C++20)** The copy assignment operator is defined as deleted (and the move assignment operator is not declared). Closure types are not [CopyAssignable](https://en.cppreference.com/w/cpp/named_req/CopyAssignable.html).
>
> **(since C++20)** If no *captures* are specified, the closure type has a defaulted copy assignment operator and a defaulted move assignment operator. Otherwise, it has a deleted copy assignment operator (this includes the case when there is a *capture-default*, even if it does not actually capture anything).

## ClosureType::~ClosureType()

``` cpp
~ClosureType() = default;
```

The destructor is implicitly-declared.

## ClosureType::*Captures*

``` cpp
T1 a;
T2 b;
...
```

If the lambda expression captures anything by copy (either implicitly with capture clause `[=]` or explicitly with a capture that does not include the character &, e.g. `[a, b, c]`), the closure type includes unnamed non-static data members, declared in unspecified order, that hold copies of all entities that were so captured.

Those data members that correspond to captures without initializers are [direct-initialized](https://en.cppreference.com/w/cpp/language/direct_initialization.html) when the lambda expression is evaluated. Those that correspond to captures with initializers are initialized as the initializer requires (could be copy- or direct-initialization). If an array is captured, array elements are direct-initialized in increasing index order. The order in which the data members are initialized is the order in which they are declared (which is unspecified).

The type of each data member is the type of the corresponding captured entity, except if the entity has reference type (in that case, references to functions are captured as lvalue references to the referenced functions, and references to objects are captured as copies of the referenced objects).

For the entities that are captured by reference (with the capture-default `[&]` or when using the character &, e.g. `[&a, &b, &c]`), it is unspecified if additional data members are declared in the closure type, but any such additional members must satisfy [LiteralType](https://en.cppreference.com/w/cpp/named_req/LiteralType.html) (since C++17).

> **(until C++20)**  Lambda expressions are not allowed in [unevaluated expressions](https://en.cppreference.com/w/cpp/language/expressions.html#Unevaluated_expressions), [template arguments](https://en.cppreference.com/w/cpp/language/template_parameters.html), [alias declarations](https://en.cppreference.com/w/cpp/language/type_alias.html), [typedef declarations](https://en.cppreference.com/w/cpp/language/typedef.html), and anywhere in a function (or function template) declaration except the function body and the function's [default arguments](https://en.cppreference.com/w/cpp/language/default_arguments.html).

### Defect reports

The following behavior-changing defect reports were applied retroactively to previously published C++ standards.

- **DR:** [CWG 974](https://cplusplus.github.io/CWG/issues/974.html)
  - **Applied to:** C++11
  - **Behavior as published:** default argument was not allowed in the parameter list of a lambda expression
  - **Correct behavior:** allowed
- **DR:** [CWG 1048](https://cplusplus.github.io/CWG/issues/1048.html) ([N3638](https://wg21.link/N3638))
  - **Applied to:** C++11
  - **Behavior as published:** the return type could only be deduced for lambda bodies containing only one `return` statement
  - **Correct behavior:** improved the return type deduction
- **DR:** [CWG 1249](https://cplusplus.github.io/CWG/issues/1249.html)
  - **Applied to:** C++11
  - **Behavior as published:** it is not clear that whether the captured member of the enclosing non-mutable lambda is considered `const` or not
  - **Correct behavior:** considered `const`
- **DR:** [CWG 1557](https://cplusplus.github.io/CWG/issues/1557.html)
  - **Applied to:** C++11
  - **Behavior as published:** the language linkage of the returned function type of the closure type's conversion function was not specified
  - **Correct behavior:** it has C++ language linkage
- **DR:** [CWG 1607](https://cplusplus.github.io/CWG/issues/1607.html)
  - **Applied to:** C++11
  - **Behavior as published:** lambda expressions could appear in function and function template signatures
  - **Correct behavior:** not allowed
- **DR:** [CWG 1612](https://cplusplus.github.io/CWG/issues/1612.html)
  - **Applied to:** C++11
  - **Behavior as published:** members of anonymous unions could be captured
  - **Correct behavior:** not allowed
- **DR:** [CWG 1722](https://cplusplus.github.io/CWG/issues/1722.html)
  - **Applied to:** C++11
  - **Behavior as published:** the conversion function for capture-less lambdas had unspecified exception specification
  - **Correct behavior:** conversion function is noexcept
- **DR:** [CWG 1772](https://cplusplus.github.io/CWG/issues/1772.html)
  - **Applied to:** C++11
  - **Behavior as published:** the semantic of `__func__` in lambda body was not clear
  - **Correct behavior:** it refers to the closure class's `operator()`
- **DR:** [CWG 1780](https://cplusplus.github.io/CWG/issues/1780.html)
  - **Applied to:** C++14
  - **Behavior as published:** it was unclear whether the members of the closure types of generic lambdas can be explicitly instantiated or explicitly specialized
  - **Correct behavior:** neither is allowed
- **DR:** [CWG 1891](https://cplusplus.github.io/CWG/issues/1891.html)
  - **Applied to:** C++11
  - **Behavior as published:** closure had a deleted default constructor and implicit copy/move constructors
  - **Correct behavior:** no default and defaulted copy/move constructors
- **DR:** [CWG 1937](https://cplusplus.github.io/CWG/issues/1937.html)
  - **Applied to:** C++11
  - **Behavior as published:** as for the effect of invoking the result of the conversion function, it was unspecified on which object calling its `operator()` has the same effect
  - **Correct behavior:** on a default-constructed instance of the closure type
- **DR:** [CWG 1973](https://cplusplus.github.io/CWG/issues/1973.html)
  - **Applied to:** C++11
  - **Behavior as published:** the parameter list of the closure type's `operator()` could refer to the parameter list given in *trailing-type*
  - **Correct behavior:** can only refer to *params*
- **DR:** [CWG 2011](https://cplusplus.github.io/CWG/issues/2011.html)
  - **Applied to:** C++11
  - **Behavior as published:** for a reference captured by reference, it was unspecified which entity the identifier of the capture refers to
  - **Correct behavior:** it refers to the originally referenced entity
- **DR:** [CWG 2095](https://cplusplus.github.io/CWG/issues/2095.html)
  - **Applied to:** C++11
  - **Behavior as published:** the behavior of capturing rvalue references to functions by copy was not clear
  - **Correct behavior:** made clear
- **DR:** [CWG 2211](https://cplusplus.github.io/CWG/issues/2211.html)
  - **Applied to:** C++11
  - **Behavior as published:** the behavior was unspecified if a capture has the same name as a parameter
  - **Correct behavior:** the program is ill-formed in this case
- **DR:** [CWG 2358](https://cplusplus.github.io/CWG/issues/2358.html)
  - **Applied to:** C++14
  - **Behavior as published:** lambda expressions appearing in default arguments had to be capture-less even if all captures are initialized with expressions which can appear in default arguments
  - **Correct behavior:** allow such lambda expressions with captures
- **DR:** [CWG 2509](https://cplusplus.github.io/CWG/issues/2509.html)
  - **Applied to:** C++17
  - **Behavior as published:** each specifier could have multiple occurrences in the specifier sequence
  - **Correct behavior:** each specifier can only appear at most once in the specifier sequence
- **DR:** [CWG 2561](https://cplusplus.github.io/CWG/issues/2561.html)
  - **Applied to:** C++23
  - **Behavior as published:** a lambdas with explicit object parameter could have a conversion function to an undesired function pointer type
  - **Correct behavior:** it does not have such a conversion funtion
- **DR:** [CWG 2881](https://cplusplus.github.io/CWG/issues/2881.html)
  - **Applied to:** C++23
  - **Behavior as published:** `operator()` with explicit parameter could be instantiated for a derived class when the inheritance was not public or ambiguous
  - **Correct behavior:** made ill-formed
- **DR:** [P0588R1](https://wg21.link/P0588R1)
  - **Applied to:** C++11
  - **Behavior as published:** the rule for implicit lambda capture detected odr-use
  - **Correct behavior:** the detection is simplified

### See also

- [`auto` specifier](https://en.cppreference.com/w/cpp/language/auto.html) (C++11) – specifies a type deduced from an expression
- [`function`](https://en.cppreference.com/w/cpp/utility/functional/function.html) (C++11) – copyable wrapper of any copy constructible callable object (class template)
- [`move_only_function`](https://en.cppreference.com/w/cpp/utility/functional/move_only_function.html) (C++23) – move-only wrapper of any callable object that supports qualifiers in a given call signature (class template)
