# C++ Operator Precedence

The following table lists the precedence and associativity of C++ operators. Operators are listed top to bottom, in descending precedence. `a`, `b` and `c` are operands.

| Precedence | Operator                                 | Description                              | Associativity |
| ---------- | ---------------------------------------- | ---------------------------------------- | --------------- |
| **1**      | `a::b`                                   | [Scope resolution](https://en.cppreference.com/w/cpp/language/name.html#Qualified_identifiers)                         | Left-to-right → |
| **2**      | `a++` `a--`                              | Suffix/postfix [increment and decrement](https://en.cppreference.com/w/cpp/language/operator_incdec.html)   | Left-to-right → |
| **2**      | `type(a)` `type{a}`                      | [Functional cast](https://en.cppreference.com/w/cpp/language/explicit_cast.html)                          | Left-to-right → |
| **2**      | `a()`                                    | [Function call](https://en.cppreference.com/w/cpp/language/operator_other.html#Built-in_function_call_operator)                            | Left-to-right → |
| **2**      | `a[]`                                    | [Subscript](https://en.cppreference.com/w/cpp/language/operator_member_access.html#Built-in_subscript_operator)                                | Left-to-right → |
| **2**      | `a.b` `a->b`                             | [Member access](https://en.cppreference.com/w/cpp/language/operator_member_access.html#Built-in_member_access_operators)                            | Left-to-right → |
| **3**      | `++a` `--a`                              | Prefix [increment and decrement](https://en.cppreference.com/w/cpp/language/operator_incdec.html)           | Right-to-left ← |
| **3**      | `+a` `-a`                                | Unary [plus and minus](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Unary_arithmetic_operators)                     | Right-to-left ← |
| **3**      | `!a` `~a`                                | [Logical NOT](https://en.cppreference.com/w/cpp/language/operator_logical.html) and [bitwise NOT](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Bitwise_logic_operators)              | Right-to-left ← |
| **3**      | `(type)a`                                | [C-style cast](https://en.cppreference.com/w/cpp/language/explicit_cast.html)                             | Right-to-left ← |
| **3**      | `*a`                                     | [Indirection](https://en.cppreference.com/w/cpp/language/operator_member_access.html#Built-in_indirection_operator) (dereference)                | Right-to-left ← |
| **3**      | `&a`                                     | [Address-of](https://en.cppreference.com/w/cpp/language/operator_member_access.html#Built-in_address-of_operator)                               | Right-to-left ← |
| **3**      | [`sizeof`](https://en.cppreference.com/w/cpp/language/sizeof.html)                                 | [Size-of](https://en.cppreference.com/w/cpp/language/sizeof.html)[(note 1)](https://en.cppreference.com/w/cpp/language/operator_precedence.html#cite_note-1)                          | Right-to-left ← |
| **3**      | [`co_await`](https://en.cppreference.com/w/cpp/keyword/co_await.html)                               | [await-expression](https://en.cppreference.com/w/cpp/language/coroutines.html) (C++20)                 | Right-to-left ← |
| **3**      | [`new`](https://en.cppreference.com/w/cpp/language/new.html) – [`new[]`](https://en.cppreference.com/w/cpp/language/new.html) | [Dynamic memory allocation](https://en.cppreference.com/w/cpp/language/new.html)                | Right-to-left ← |
| **3**      | [`delete`](https://en.cppreference.com/w/cpp/language/delete.html) – [`delete[]`](https://en.cppreference.com/w/cpp/language/delete.html) | [Dynamic memory deallocation](https://en.cppreference.com/w/cpp/language/delete.html)              | Right-to-left ← |
| **4**      | `a.*b` `a->*b`                           | [Pointer-to-member](https://en.cppreference.com/w/cpp/language/operator_member_access.html#Built-in_pointer-to-member_access_operators)                        | Left-to-right → |
| **5**      | `a * b` `a / b` `a % b`                  | [Multiplication, division, and remainder](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Multiplicative_operators)  | Left-to-right → |
| **6**      | `a + b` `a - b`                          | [Addition and subtraction](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Additive_operators)                 | Left-to-right → |
| **7**      | `a << b` `a >> b`                        | Bitwise [left shift and right shift](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Bitwise_shift_operators)       | Left-to-right → |
| **8**      | `a <=> b`                                | [Three-way comparison operator](https://en.cppreference.com/w/cpp/language/operator_comparison.html#Three-way_comparison) (since C++20) | Left-to-right → |
| **9**      | `a < b` `a <= b` `a > b` `a >= b`        | For [relational operators](https://en.cppreference.com/w/cpp/language/operator_comparison.html) `<` and `<=` and `>` and `>=` respectively | Left-to-right → |
| **10**     | `a == b` `a != b`                        | For [equality operators](https://en.cppreference.com/w/cpp/language/operator_comparison.html) `=` and `!=` respectively | Left-to-right → |
| **11**     | `a & b`                                  | [Bitwise AND](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Bitwise_logic_operators)                              | Left-to-right → |
| **12**     | `a ^ b`                                  | [Bitwise XOR](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Bitwise_logic_operators) (exclusive or)               | Left-to-right → |
| **13**     | `a \| b`                                 | [Bitwise OR](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html#Bitwise_logic_operators) (inclusive or)                | Left-to-right → |
| **14**     | `a && b`                                 | [Logical AND](https://en.cppreference.com/w/cpp/language/operator_logical.html)                              | Left-to-right → |
| **15**     | `a \|\| b`                               | [Logical OR](https://en.cppreference.com/w/cpp/language/operator_logical.html)                               | Left-to-right → |
| **16**     | `a ? b : c`                              | [Ternary conditional](https://en.cppreference.com/w/cpp/language/operator_other.html#Conditional_operator)[(note 2)](https://en.cppreference.com/w/cpp/language/operator_precedence.html#cite_note-2)              | Right-to-left ← |
| **16**     | [`throw`](https://en.cppreference.com/w/cpp/language/throw.html)                                  | [throw operator](https://en.cppreference.com/w/cpp/language/throw.html)                           | Right-to-left ← |
| **16**     | [`co_yield`](https://en.cppreference.com/w/cpp/keyword/co_yield.html)                               | [yield-expression](https://en.cppreference.com/w/cpp/language/coroutines.html) (C++20)                 | Right-to-left ← |
| **16**     | `a = b`                                  | [Direct assignment](https://en.cppreference.com/w/cpp/language/operator_assignment.html#Builtin_direct_assignment) (provided by default for C++ classes) | Right-to-left ← |
| **16**     | `a += b` `a -= b`                        | [Compound assignment](https://en.cppreference.com/w/cpp/language/operator_assignment.html#Builtin_compound_assignment) by sum and difference | Right-to-left ← |
| **16**     | `a *= b` `a /= b` `a %= b`               | [Compound assignment](https://en.cppreference.com/w/cpp/language/operator_assignment.html#Builtin_compound_assignment) by product, quotient, and remainder | Right-to-left ← |
| **16**     | `a <<= b` `a >>= b`                      | [Compound assignment](https://en.cppreference.com/w/cpp/language/operator_assignment.html#Builtin_compound_assignment) by bitwise left shift and right shift | Right-to-left ← |
| **16**     | `a &= b` `a ^= b` `a \|= b`              | [Compound assignment](https://en.cppreference.com/w/cpp/language/operator_assignment.html#Builtin_compound_assignment) by bitwise AND, XOR, and OR | Right-to-left ← |
| **17**     | `a, b`                                   | [Comma](https://en.cppreference.com/w/cpp/language/operator_other.html#Built-in_comma_operator)                                    | Left-to-right → |

1.  The operand of `sizeof` cannot be a C-style type cast: the expression `sizeof (int) * p` is unambiguously interpreted as `(sizeof(int)) * p`, but not `sizeof((int)*p)`.
2.  The expression in the middle of the conditional operator (between `?` and `:`) is parsed as if parenthesized: its precedence relative to `?:` is ignored.

When parsing an expression, an operator which is listed on some row of the table above with a precedence will be bound tighter (as if by parentheses) to its arguments than any operator that is listed on a row further below it with a lower precedence. For example, the expressions `std::cout << a & b` and `*p++` are parsed as `(std::cout << a) & b` and `*(p++)`, and not as `std::cout << (a & b)` or `(*p)++`.

Operators that have the same precedence are bound to their arguments in the direction of their associativity. For example, the expression `a = b = c` is parsed as `a = (b = c)`, and not as `(a = b) = c` because of right-to-left associativity of assignment, but `a + b - c` is parsed `(a + b) - c` and not `a + (b - c)` because of left-to-right associativity of addition and subtraction.

Associativity specification is redundant for unary operators and is only shown for completeness: unary prefix operators always associate right-to-left (`delete ++*p` is `delete(++(*p))`) and unary postfix operators always associate left-to-right (`a[1][2]++` is `((a[1])[2])++`). Note that the associativity is meaningful for member access operators, even though they are grouped with unary postfix operators: `a.b++` is parsed `(a.b)++` and not `a.(b++)`.

Operator precedence is unaffected by [operator overloading](https://en.cppreference.com/w/cpp/language/operators.html). For example, `std::cout << a ? b : c;` parses as `(std::cout << a) ? b : c;` because the precedence of arithmetic left shift is higher than the conditional operator.

## Notes

Precedence and associativity are compile-time concepts and are independent from [order of evaluation](https://en.cppreference.com/w/cpp/language/eval_order.html), which is a runtime concept.

The standard itself doesn't specify precedence levels. They are derived from the grammar.

[`const_cast`](https://en.cppreference.com/w/cpp/language/const_cast.html), [`static_cast`](https://en.cppreference.com/w/cpp/language/static_cast.html), [`dynamic_cast`](https://en.cppreference.com/w/cpp/language/dynamic_cast.html), [`reinterpret_cast`](https://en.cppreference.com/w/cpp/language/reinterpret_cast.html), [`typeid`](https://en.cppreference.com/w/cpp/language/typeid.html), [`sizeof...`](https://en.cppreference.com/w/cpp/language/sizeof....html), [`noexcept`](https://en.cppreference.com/w/cpp/language/noexcept.html) and [`alignof`](https://en.cppreference.com/w/cpp/language/alignof.html) are not included since they are never ambiguous.

Some of the operators have [alternate spellings](https://en.cppreference.com/w/cpp/language/operator_alternative.html) (e.g., `and` for `&&`, `or` for `||`, `not` for `!`, etc.).

In C, the ternary conditional operator has higher precedence than assignment operators. Therefore, the expression `e = a < d ? a++ : a = d`, which is parsed in C++ as `e = ((a < d) ? (a++) : (a = d))`, will fail to compile in C due to grammatical or semantic constraints in C. See the corresponding C page for details.

## See also

**Common operators**

- [assignment](https://en.cppreference.com/w/cpp/language/operator_assignment.html): `a = b` `a += b` `a -= b` `a *= b` `a /= b` `a %= b` `a &= b` `a |= b` `a ^= b` `a <<= b` `a >>= b`
- [increment decrement](https://en.cppreference.com/w/cpp/language/operator_incdec.html): `++a` `--a` `a++` `a--`
- [arithmetic](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html): `+a` `-a` `a + b` `a - b` `a * b` `a / b` `a % b` `~a` `a & b` `a | b` `a ^ b` `a << b` `a >> b`
- [logical](https://en.cppreference.com/w/cpp/language/operator_logical.html): `!a` `a && b` `a || b`
- [comparison](https://en.cppreference.com/w/cpp/language/operator_comparison.html): `a == b` `a != b` `a < b` `a > b` `a <= b` `a >= b` `a <=> b`
- [member access](https://en.cppreference.com/w/cpp/language/operator_member_access.html): `a[...]` `*a` `&a` `a->b` `a.b` `a->*b` `a.*b`
- [other](https://en.cppreference.com/w/cpp/language/operator_other.html): function call `a(...)`; comma `a, b`; conditional `a ? b : c`

**Special operators**

- [`static_cast`](https://en.cppreference.com/w/cpp/language/static_cast.html) converts one type to another related type
- [`dynamic_cast`](https://en.cppreference.com/w/cpp/language/dynamic_cast.html) converts within inheritance hierarchies
- [`const_cast`](https://en.cppreference.com/w/cpp/language/const_cast.html) adds or removes [cv](https://en.cppreference.com/w/cpp/language/cv.html)-qualifiers
- [`reinterpret_cast`](https://en.cppreference.com/w/cpp/language/reinterpret_cast.html) converts type to unrelated type
- [C-style cast](https://en.cppreference.com/w/cpp/language/explicit_cast.html) converts one type to another by a mix of `static_cast`, `const_cast`, and `reinterpret_cast`
- [`new`](https://en.cppreference.com/w/cpp/language/new.html) creates objects with dynamic storage duration
- [`delete`](https://en.cppreference.com/w/cpp/language/delete.html) destructs objects previously created by the new expression and releases obtained memory area
- [`sizeof`](https://en.cppreference.com/w/cpp/language/sizeof.html) queries the size of a type
- [`sizeof...`](https://en.cppreference.com/w/cpp/language/sizeof....html) queries the size of a [pack](https://en.cppreference.com/w/cpp/language/parameter_pack.html) (since C++11)
- [`typeid`](https://en.cppreference.com/w/cpp/language/typeid.html) queries the type information of a type
- [`noexcept`](https://en.cppreference.com/w/cpp/language/noexcept.html) checks if an expression can throw an exception (since C++11)
- [`alignof`](https://en.cppreference.com/w/cpp/language/alignof.html) queries alignment requirements of a type (since C++11)

- [C documentation](https://en.cppreference.com/w/c/language/operator_precedence.html) for C operator precedence
