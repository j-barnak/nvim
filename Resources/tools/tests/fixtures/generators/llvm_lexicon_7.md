# The LLVM Lexicon

> [!NOTE]
> This document is a work in progress!

## Definitions

### A

- **ADCE**

  Aggressive Dead Code Elimination

- **AST**

  Abstract Syntax Tree.

  Due to Clang’s influence (mostly the fact that parsing and semantic analysis are so intertwined for C and especially C++), the typical working definition of AST in the LLVM community is roughly “the compiler’s first complete symbolic (as opposed to textual) representation of an input program”. As such, an “AST” might be a more general graph instead of a “tree” (consider the symbolic representation for the type of a typical “linked list node”). This working definition is closer to what some authors call an “annotated abstract syntax tree”.

  Consult your favorite compiler book or search engine for more details.

### B

- **BB Vectorization**

  Basic-Block Vectorization

- **BDCE**

  Bit-tracking dead code elimination. Some bit-wise instructions (shifts, ands, ors, etc.) “kill” some of their input bits – that is, they make it such that those bits can be either zero or one without affecting control or data flow of a program. The BDCE pass removes instructions that only compute these dead bits.

- **BURS**

  Bottom Up Rewriting System — A method of instruction selection for code generation. An example is the [BURG](http://www.program-transformation.org/Transform/BURG) tool.
