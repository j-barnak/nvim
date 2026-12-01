### 2.1. Sorts

Generally, SMT-LIB2 formulas use a finite set of simple sorts. It includes the built-in sort `Bool`, and supported theories define their own sorts, noteworthy `Int`, `Real`, bit-vectors `(_ BitVec n)` for every positive bit-width *n*, arrays  
`(Array Index Elem)` for every sort *Index* and *Elem*, `String` and sequences `(Seq S)` for every sort *S*. It is also possible to declare new sorts. Their domains may never be empty. Thus, the formula

``` python
 S = DeclareSort('S')
 s = Const('s', S)
 solve(ForAll(s, s != s))
```

is unsatisfiable.

### 1.1. Resources

The main point of reference for Z3 is the GitHub repository

[https://github.com/z3prover/z3](https://github.com/z3prover/z3)

Examples from this tutorial that are executable can be found on

[https://github.com/Z3Prover/doc/tree/master/programmingz3/code](https://github.com/Z3Prover/doc/tree/master/programmingz3/code)

There are several systems that program with Z3. They use a variety of front-ends, some use OCaml, others C++, and others use the SMT-LIB2 text interfaces. A few instances that use the Python front-end include

- Dennis Yurichev assembled a significant number of case studies drawn from puzzles and code analysis and presents many of the examples using the Python front-end [https://yurichev.com/writings/SAT_SMT_by_example.pdf](https://yurichev.com/writings/SAT_SMT_by_example.pdf).

- The Ivy system is written in Python and uses Z3

  [https://github.com/Microsoft/ivy](https://github.com/Microsoft/ivy).

- The binary analysis kit Angr system is written in Python and uses Z3

  [https://docs.angr.io/](https://docs.angr.io/).

- There was an online interactive Python tutorial. It is discontinued as it ended up being a target for hacks. A snapshot of the web pages, including the non-interactive examples can be found at

  [http://www.cs.tau.ac.il/~msagiv/courses/asv/z3py](http://www.cs.tau.ac.il/~msagiv/courses/asv/z3py).
