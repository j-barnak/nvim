# CodeQL library for C and C++

When analyzing C or C++ code, you can use the large collection of classes in the CodeQL library for C and C++.

## About the CodeQL library for C and C++

There is an extensive library for analyzing CodeQL databases extracted from C/C++ projects. The classes in this library present the data from a database in an object-oriented form and provide abstractions and predicates to help you with common analysis tasks. The library is implemented as a set of QL modules, that is, files with the extension `.qll`. The module `cpp.qll` imports all the core C/C++ library modules, so you can include the complete library by beginning your query with:

``` ql
import cpp
```

The rest of this topic summarizes the available CodeQL classes and corresponding C/C++ constructs.

## Commonly-used library classes

The most commonly used standard library classes are listed below. The listing is broken down by functionality. Each library class is annotated with a C/C++ construct it corresponds to.

### Declaration classes

This table lists [Declaration](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Declaration.qll/type.Declaration$Declaration.html) classes representing C/C++ declarations.

| Example syntax | CodeQL class | Remarks |
|----|----|----|
| `int` *var* `;` | [GlobalVariable](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Variable.qll/type.Variable$GlobalVariable.html) |  |
| `namespace` *N* `{` … `float` *var* `;` … `}` | [NamespaceVariable](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Variable.qll/type.Variable$NamespaceVariable.html) |  |
| `int` *func* `( void ) {` … `float` *var* `;` … `}` | [LocalVariable](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Variable.qll/type.Variable$LocalVariable.html) | See also [Initializer](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Initializer.qll/type.Initializer$Initializer.html) |
| `class` *C* `{` … `int` *var* `;` … `}` | [MemberVariable](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Variable.qll/type.Variable$MemberVariable.html) |  |
| `int` *func* `(const char` *param* `);` | [Function](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Function.qll/type.Function$Function.html) |  |
| `template < typename` *T* `>` `void` *func* `(` *T* `param);` | [TemplateFunction](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Function.qll/type.Function$TemplateFunction.html) |  |
| `int` *func* `(const char*` *format* `, ...)` `{` … `}` | [FormattingFunction](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/models/interfaces/FormattingFunction.qll/type.FormattingFunction$FormattingFunction.html) |  |
| *func* `< int, float > (` … `);` | [FunctionTemplateInstantiation](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Function.qll/type.Function$FunctionTemplateInstantiation.html) |  |
| `template < typename` *T* `>` *func* `< int,` *T* `> (` … `) {` … `}` | [FunctionTemplateSpecialization](https://codeql.github.com/codeql-standard-libraries/cpp/semmle/code/cpp/Function.qll/type.Function$FunctionTemplateSpecialization.html) |  |

## Further reading

- [CodeQL queries for C and C++](https://github.com/github/codeql/tree/main/cpp/ql/src)
- [Example queries for C and C++](https://github.com/github/codeql/tree/main/cpp/ql/examples)
- [CodeQL library reference for C and C++](https://codeql.github.com/codeql-standard-libraries/cpp/)

- “[QL language reference](https://codeql.github.com/docs/ql-language-reference/#ql-language-reference)”
- “[CodeQL tools](https://codeql.github.com/docs/codeql-overview/codeql-tools/#codeql-tools)”
