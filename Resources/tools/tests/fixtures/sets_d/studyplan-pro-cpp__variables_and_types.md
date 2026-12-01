# Variables, Types and Operators

Learn the fundamentals of C++ programming: declaring variables, using built-in data types, and performing operations with operators

This lesson is a quick introductory tour of variables and operators within C++. It is not intended for those who are entirely new to programming. Rather, the people who may find it useful include:

- those who have completed our introductory course, but want a quick review
- those who are already familiar with programming in another language, but are new to C++
- those who have used C++ in the past, but would benefit from a refresher

It summarises several lessons from our introductory course. For more thorough explanations or additional context, consider completing ***Chapter 1*** of the beginner course.

## Comments

In C++, single line comments start with `//` and comment blocks extend from `/*` to `*/`

``` cpp
// This is a single-line comment

/*
This is a multiline
comment
*/
```

### Narrowing Conversions

There are other ways to initialize variables, but ***uniform initialization*** using `{` and `}` is recommended. It includes some safeguards against potential human error.

Most notably, uniform initialization will throw a compiler error if we attempt an implicit ***narrowing conversion*** which would cause data loss.

For example, if we try to store the floating point value `3.14` in an integer, that may be a mistake on our part. Narrowing `3.14` to an integer means we'll be using the value `3`. This will mean future calculations are less accurate, and we may not even notice.

The compiler allows narrowing casts at initialization if we use `=`, but not if we use `{` and `}`:

``` cpp
// Implicit narrowing conversion allowed
int MyNumber1 = 3.14;

// Implicit narrowing conversion disallowed
int MyNumber2{3.14};

// We make it explicit if this was intended
int MyNumber3{static_cast<int>(3.14)};
```

``` text
conversion from 'double' to 'int', possible loss of data
```

## Summary

In this lesson, we took a tour of the fundamental building blocks of C++: variables, primitive data types, and operators. We learned how to declare and initialize variables, work with the built-in types, and perform operations on them. Key takeaways:

- C++ is a statically-typed language, meaning we must declare the type of a variable when we create it
- The basic built-in types are `bool`, `int`, `float`, and `double`
- We can initialize variables using braced initialization with the `{` and `}` syntax
- The `auto` keyword can be used for type deduction, but should be used sparingly for clarity
- C++ provides arithmetic, comparison, and logical operators that work as expected from other languages
- Integer and floating-point division work differently - integer division returns the quotient, while floating-point division returns a precise result
- We can use explicit casts like `static_cast` when we need to convert between types
