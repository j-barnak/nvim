# Attributes in Clang

## Introduction

This page lists the attributes currently supported by Clang.

## Function Attributes

### _Noreturn

**Supported Syntaxes**

| GNU | C++11 | C2x | __declspec | Keyword | Pragma | Pragma clang attribute |
|-----|-------|-----|------------|---------|--------|------------------------|
|     |       |     |            | X       |        |                        |

A function declared as `_Noreturn` shall not return to its caller. The compiler will generate a diagnostic for a function declared as `_Noreturn` that appears to be capable of returning to its caller.

### abi_tag (gnu::abi_tag)

**Supported Syntaxes**

| GNU | C++11 | C2x | __declspec | Keyword | Pragma | Pragma clang attribute |
|-----|-------|-----|------------|---------|--------|------------------------|
| X   | X     |     |            |         |        | X                      |

The `abi_tag` attribute can be applied to a function, variable, class or inline namespace declaration to modify the mangled name of the entity. It gives the ability to distinguish between different versions of the same entity but with different ABI versions supported. For example, a newer version of a class could have a different set of data members and thus have a different size. Using the `abi_tag` attribute, it is possible to have different mangled names for a global variable of the class type. Therefore, the old code could keep using the old manged name and the new code will use the new mangled name with tags.
