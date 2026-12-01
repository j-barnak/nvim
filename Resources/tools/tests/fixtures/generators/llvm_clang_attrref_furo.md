# Attributes in Clang

## Introduction

This page lists the attributes currently supported by Clang.

## Function Attributes

### abi_tag

**Supported Syntaxes**

| GNU | C++11 | C23 | `__declspec` | Keyword | `#pragma` | HLSL Annotation | `#pragma clang attribute` |
|----|----|----|----|----|----|----|----|
| `abi_tag` | `gnu::abi_tag` |  |  |  |  |  | Yes |

The `abi_tag` attribute can be applied to a function, variable, class or inline namespace declaration to modify the mangled name of the entity. It gives the ability to distinguish between different versions of the same entity but with different ABI versions supported. For example, a newer version of a class could have a different set of data members and thus have a different size. Using the `abi_tag` attribute, it is possible to have different mangled names for a global variable of the class type. Therefore, the old code could keep using the old mangled name and the new code will use the new mangled name with tags.

### nodiscard, warn_unused_result

**Supported Syntaxes**

| GNU | C++11 | C23 | `__declspec` | Keyword | `#pragma` | HLSL Annotation | `#pragma clang attribute` |
|----|----|----|----|----|----|----|----|
| `warn_unused_result` | `nodiscard` `clang::warn_unused_result` `gnu::warn_unused_result` | `nodiscard` `gnu::warn_unused_result` |  |  |  |  | Yes |

Clang supports the ability to diagnose when the results of a function call expression are discarded under suspicious circumstances. A diagnostic is generated when a function or its return type is marked with `[[nodiscard]]` (or `__attribute__((warn_unused_result))`) and the function call appears as a potentially-evaluated discarded-value expression that is not explicitly cast to `void`.

A string literal may optionally be provided to the attribute, which will be reproduced in any resulting diagnostics. Redeclarations using different forms of the attribute (with or without the string literal or with different string literal contents) are allowed. If there are redeclarations of the entity with differing string literals, it is unspecified which one will be used by Clang in any resulting diagnostics.

``` cpp
struct [[nodiscard]] error_info { /*...*/ };
error_info enable_missile_safety_mode();

void launch_missiles();
void test_missiles() {
  enable_missile_safety_mode(); // diagnoses
  launch_missiles();
}
error_info &foo();
void f() { foo(); } // Does not diagnose, error_info is a reference.
```

Additionally, discarded temporaries resulting from a call to a constructor marked with `[[nodiscard]]` or a constructor of a type marked `[[nodiscard]]` will also diagnose. This also applies to type conversions that use the annotated `[[nodiscard]]` constructor or result in an annotated type.

``` cpp
struct [[nodiscard]] marked_type {/*..*/ };
struct marked_ctor {
  [[nodiscard]] marked_ctor();
  marked_ctor(int);
};

struct S {
  operator marked_type() const;
  [[nodiscard]] operator int() const;
};

void usages() {
  marked_type(); // diagnoses.
  marked_ctor(); // diagnoses.
  marked_ctor(3); // Does not diagnose, int constructor isn't marked nodiscard.

  S s;
  static_cast<marked_type>(s); // diagnoses
  (int)s; // diagnoses
}
```
