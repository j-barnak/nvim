# Basics

## 2.1 One-hot encoding

Throughout this book, we’ll often use so-called “one-hot encoding”. In short, this is:

|  |  |
|---|---|
| Decimal | One-hot |
| 0 | 00000001 |
| 1 | 00000010 |
| 2 | 00000100 |
| 3 | 00001000 |
| 4 | 00010000 |
| 5 | 00100000 |
| 6 | 01000000 |
| 7 | 10000000 |

Or in reversed form:

|  |  |
|---|---|
| Decimal | One-hot |
| 0 | 10000000 |
| 1 | 01000000 |
| 2 | 00100000 |
| 3 | 00010000 |
| 4 | 00001000 |
| 5 | 00000100 |
| 6 | 00000010 |
| 7 | 00000001 |

It has several advantages and disadvantages as well. See also: <https://en.wikipedia.org/wiki/One-hot>.

It’s worth noting that one-hot encoding is also called “unitary code” in Russian literature.

## 2.2 SMT-solvers

### 2.2.1 School-level system of equations

This is school-level system of equations copy-pasted from Wikipedia ^1:

3x + 2y − z = 1 2x − 2y + 4z = −2

```text
−x + 1         0
     2y −z =
```

Will it be possible to solve it using Z3? Here it is:

```python
#!/usr/bin/python
from z3 import *

x = Real('x')
y = Real('y')
z = Real('z')
s = Solver()
s.add(3*x + 2*y - z == 1)
s.add(2*x - 2*y + 4*z == -2)
s.add(-x + 0.5*y - z == 0)
print s.check()
print s.model()
```

We see this after run:

```
sat
[z = -2, y = -2, x = 1]
```

If we change any equation in some way so it will have no solution, s.check() will return “unsat”.

I’ve used “Real” *sort* (some kind of data type in SMT-solvers) because the last expression equals to ^12, which is, of course, a real number. For the integer system of equations, “Int” *sort* would work fine.

Python (and other high-level PLs like C#) interface is highly popular, because it’s practical, but in fact, there is a standard language for SMT-solvers called SMT-LIB ^2.

Our example rewritten to it looks like this:

```lisp
(declare-const x Real)
(declare-const y Real)
(declare-const z Real)
(assert (=(-(+(* 3 x) (* 2 y)) z) 1))
(assert (=(+(-(* 2 x) (* 2 y)) (* 4 z)) -2))
(assert (=(-(+ (- 0 x) (* 0.5 y)) z) 0))
(check-sat)
(get-model)
```

^1<https://en.wikipedia.org/wiki/System_of_linear_equations> ^2<http://smtlib.cs.uiowa.edu/papers/smt-lib-reference-v2.6-r2017-07-18.pdf>

This language is very close to LISP, but is somewhat hard to read for untrained eyes.

Now we run it:

```lisp
% z3 -smt2 example.smt
sat
(model
  (define-fun z () Real
    (- 2.0))
  (define-fun y () Real
    (- 2.0))
  (define-fun x () Real
    1.0)
)
```

So when you look back to my Python code, you may feel that these 3 expressions could be executed. This is not true: Z3Py API offers overloaded operators, so expressions are constructed and passed into the guts of Z3 without any execution[^3]. I would call it “embedded DSL[^4]”.

Same thing for Z3 C++ API, you may find there “operator+” declarations and many more[^5].

Z3 API[^6]s for Java, ML and .NET are also exist[^7].

Z3Py tutorial: <https://github.com/ericpony/z3py-tutorial>.

Z3 tutorial which uses SMT-LIB language: <http://rise4fun.com/Z3/tutorial/guide>.

### 2.2.2 Another school-level system of equations

I’ve found this somewhere at Facebook:

![Figure 2.1](media/sat-smt-by-example-p023-121-202.jpg)
*Figure 2.1:* System of equations

It’s that easy to solve it in Z3:

```python
#!/usr/bin/python
from z3 import *

circle, square, triangle = Ints('circle square triangle
```

 `'`)

```
s = Solver()
s.add(circle+circle==10)
s.add(circle*square+square==12)
s.add(circle*square-triangle*circle==circle)
print s.check()
print s.model()

sat
[triangle = 1, square = 2, circle = 5]
```

### 2.2.3 Why variables are declared using *declare-fun*?

They mean this is nullary function, only returning a constant, nothing else. SMT-LIB language has no idea about variables.

Can you get rid of variables? For example, in C/C++ you can use this function for Π constant instead of accessing a constant variable or using preprocessor macro:

```c
double PI ()
{
        return 3.1415926;
};
```

In SMT-LIB world, you don’t declare variables, you declare argumentless functions that value is either fixed:

```lisp
...
(declare-fun const1 () (_ BitVec 32))
(assert (= const1 (_ bv214013 32)))
...
```

... or it’s *connected* to another expression/function’s value/etc. This is why variables are declared using `declare-fun` directive. (However, Z3 support `declare-const` directive, which is merely a syntactic sugar.)

One can go further: there are programming languages with no variables, but they are not very practical for our mundane endeavours: <https://en.wikipedia.org/wiki/Lambda_calculus>.

(And to extreme minimalism: <https://en.wikipedia.org/wiki/Iota_and_Jot>, <https://en.wikipedia.org/wiki/Unlambda>.)

LISP has borrowed from some features of lambda calculus, while SMT-LIB language is a very simplified LISP.

### 2.2.4 Connection between SAT and SMT solvers

SMT-solvers are frontends to SAT solvers, i.e., they translate inputted SMT expressions into CNF and feed SAT-solver with it. Translation process is sometimes called “bit blasting”. Some SMT-solvers uses external SAT-solver: STP uses MiniSAT or CryptoMiniSAT as backend. Some other SMT-solvers (like Z3) has their own SAT solver.

### 2.2.5 Referential transparency

This is important – a variable can be assigned only once. Like in Verilog/VHDL, Haskell.

Like in SSA[^8]:

One important property that holds for all varieties of SSA, including the simplest definition above, is referential transparency: i.e., since there is only a single definition for each variable in the program text, a variable’s value is independent of its position in the program.

( [Static Single Assignment Book](http://ssabook.gforge.inria.fr/latest/book.pdf) ) This is like immutability.

Hence, the order of variable assignments doesn’t matter at all. You see, how I do this in my MK85 toy solver: 23.3.1 (`add_FA()` function).

Hence, an expression like x = x + 1 wouldn’t work. How can you synthesize it?

![Figure](media/sat-smt-by-example-p025-121-223.png)

You see, such a digital circuit would be senseless.

However, you still can feed this expression to my MK85 toy solver (which is dumb enough to process such an expression) and a circuit like this would be synthesized, but the result would be UNSAT.

Optimization

All this can help in optimization.

For example, in my `SAT_lib.py` Python library I’m using across this book in SAT examples, each gate generated only once for the specific inputs:

```
def AND(self, v1:int, v2:int) -> int:
    if (v1, v2) in self.AND_already_generated:
        return self.AND_already_generated[(v1,v2)]

    out=self.create_var()
    self.AND_Tseitin(v1, v2, out)

    self.AND_already_generated[(v1,v2)]=out
    return out
```

You can use *cache* or *memoization* words here.

In my toy MK85 SMT solver I’m going further: I cache expressions as strings. Maybe this is a crude hack, but it works:

```c
struct ctx
{
...
    std::unordered_map<std::string, struct SMT_var*> gen_cache;
};

...

struct SMT_var* gen(struct ctx* ctx, struct expr* e)
{
...
    std::string tmp=cpp_expr_to_string(e);
    auto tmp2=ctx->gen_cache.find(tmp);

    if (tmp2!=ctx->gen_cache.end())
    {
        if (verbose)
            printf ("found this expression in gen_cache\n");
        return tmp2->second;
    }
    else
    {
        if (verbose)
            printf ("not found this expression in gen_cache\n");
    };

    ...

        case EXPR_BINARY:
            if (verbose)
                printf ("%s:%d (after EXPR_BINARY) end\n", __FUNCTION__, __LINE__);
            rt=gen_binary(ctx, e);
            rt->e=e;
            ctx->gen_cache[tmp]=rt;
            return rt;
...
```

This is like *common subexpression elimination*. It would be way harder doing it in Algol-like programming languages.

I added this optimization to MK85 when it failed to generate the *bit reverse* function ([4.7](005%20Proofs.md#section-4.7)) – because the expression *explode* on each iteration drastically.

### 2.2.6 Theories

QF_S – strings. You may need this to simulate strings to catch bugs like SQL injection. <http://cvc4.cs.stanford.edu/wiki/Strings>.

```
* QF_UF (Uninterpreted Functions): quantifier-free formulas whose
  satisfiability is to be decided modulo the empty theory. Each
  benchmark may introduce its own uninterpreted function and predicate
  symbols.

* QF_IDL (Integer Difference Logic): quantifier-free formulas to be
  tested for satisfiability modulo a background theory of integer
  arithmetic.  The syntax of atomic formulas is restricted to
  difference logic, i.e. x - y op c, where op is either equality or
  inequality and c is an integer constant.

* QF_RDL (Real Difference Logic): this division is like QF_IDL, except
  that the background theory is real arithmetic.

* QF_UFIDL (Integer Difference Logic with Uninterpreted Functions):
  this division contains benchmarks in a logic which is similar to
  QF_IDL, except that it also allows uninterpreted functions and
  predicates.

* QF_LIA (Linear Integer Arithmetic): quantifier-free formulas to be
  tested for satisfiability modulo a background theory of integer
  arithmetic.  The syntax of atomic formulas is restricted to contain
  only linear terms.

* QF_LRA (Linear Real Arithmetic): this division is like QF_LIA,
  except that the background theory is real arithmetic.

* QF_NIA (Nonlinear Integer Arithmetic): quantifier-free formulas to
```

 `be`

```
  tested for satisfiability modulo a background theory of integer
  arithmetic.  There is no restriction to linear terms.

* QF_UFLIA (Linear Integer Arithmetic with Uninterpreted Functions):
  this division contains benchmarks in a logic which is similar to
  QF_LIA, except that it also allows uninterpreted functions and
  predicates.

* QF_UFLRA (Linear Real Arithmetic with Uninterpreted Functions):
  this division is similar to QF_LRA, except that it also allows
  uninterpreted functions and predicates.

* QF_AX (Arrays with Extensionality): quantifier-free formulas to be
  tested for satisfiability modulo a background theory of arrays which
  includes the extensionality axiom.

* QF_AUFLIA (Linear Integer Arithmetic with Uninterpreted Functions
  and Arrays): quantifier-free formulas to be tested for
  satisfiability modulo a background theory combining linear integer
  arithmetic, uninterpreted function and predicate symbols, and
  extensional arrays.

* QF_BV (Fixed-size Bit-vectors): quantifier-free formulas over bit
  vectors of fixed size.

* QF_AUFBV (Bit-vectors with Arrays and Uninterpreted Functions):
  quantifier-free formulas over bit vectors of fixed size, with arrays
  and uninterpreted functions and predicate symbols.

* AUFLIA+p (Linear Integer Arithmetic with Uninterpreted Functions and
  Arrays, with patterns): quantified formulas to be tested for
  satisfiability modulo a background theory combining linear integer
  arithmetic, uninterpreted function and predicate symbols, and
  extensional arrays. Benchmarks include patterns for guiding
  instantiation mechanisms.

* AUFLIA-p (Linear Integer Arithmetic with Uninterpreted Functions and
  Arrays, without patterns): formulas from AUFLIA+p once all patterns
  have been removed.

* AUFLIRA (Arrays, Uninterpreted Functions, and Linear Arithmetic):
  quantifier formulas with arrays of reals indexed by integers
  (Array1), arrays of Array1 indexed by integers (Array2), and linear
  arithmetic over the integers and reals.

* UFNIA+p (Uninterpreted Functions and Nonlinear Arithmetic, patterns
  included): quantifier formulas with uninterpreted functions and
  nonlinear integer arithmetic.

* AUFNIRA (Arrays, Uninterpreted Functions, and Nonlinear Arithmetic):
  quantifier formulas with arrays of reals indexed by integers
  (Array1), arrays of Array1 indexed by integers (Array2), and
  nonlinear arithmetic over the integers and reals.
```

( [src](https://cs.nyu.edu/pipermail/smt-lib/2011/000468.html) ) Nicely commented the `smt_logic_codes.h` file from Yices: <https://smt.st/current_tree/basics/smt_logic_codes.h> What is *theory*?

One can say that a SMT solver is a library of various methods on top of a SAT solver. And sometimes, one *theory*/method can perform better for your problem than another.

You can first start without setting theory explicitly or setting QF_ALL. But then you can experiment trying some of them.

It’s recommended to set a *theory* that has only features you need, nothing else.

And of course, SMT benchmarks for SMT solvers competition are divided by theories: <http://smt-lib.loria.fr/zip>.

### 2.2.7 Modulo *something*

There is an idiom: *modulo errors*.

For example:

More recently, I learned another useful term: ”modulo errors.” This is used, for example, as ”Q.E.D., modulo errors.” One fellow often applied this to his blackboard proofs, meaning: ”This is a representative of an equivalence class of proofs, one of which is correct and all of which look sort of like this one. At least one such proof is correct, but it might not be the one I wrote down.”

( <https://jcdverha.home.xs4all.nl/scijokes/1_7.html> ) Another example:

Exact inference aims at solving the tasks in an exact way, modulo errors of computer floating point arithmetic.

( Foundations of Probabilistic Logic Programming: Languages, Semantics ... — Fabrizio Riguzzi [Google Books](https://books.google.com/books?id=zk-MDwAAQBAJ) )

Donald Knuth uses this term:

But if anybody has a significantly better idea, I’m happy to listen — modulo the situation discussed in [don’t send me email].

( <https://www-cs-faculty.stanford.edu/~knuth/news98.html> ) Also, there is a tool: “MCMT: Model Checker Modulo Theories” ( <http://users.mat.unimi.it/users/ghilardi/mcmt/> ).

Now what about “satisfiability modulo theories”?

Some thinks that means “satisfiability modulo theories [that are supported by solver]” or *limited/adjusted/augmented* by them.

According to one dictionary, ”modulo” means ”correcting or adjusting for something.” This is an appropriate definition for its use in satisfiability modulo theories:

First-order logic defines a notion of satisfiability for arbitrary formulas. In SMT, we use the same definition of satisfiability, but \*adjusted\* by restricting the set of models we consider to those that also satisfy the theories involved.

( Clark Barrett, <https://groups.google.com/u/1/g/smt-lib/c/Jio8V_vc3kU> )

Some early mentions of “SAT Modulo Theories” term are in the following papers:

- “Splitting on Demand in SAT Modulo Theories” ^9 (Clark Barrett, Robert Nieuwenhuis, Albert Oliveras, Cesare Tinelli)
- “Solving SAT and SAT Modulo Theories: from an Abstract Davis-Putnam-Logemann-Loveland Procedure to DPLL(T)” ^10 (Robert Nieuwenhuis, Albert Oliveras, Cesare Tinelli)
- “On SAT Modulo Theories and Optimization Problems” ^11 (Robert Nieuwenhuis, Albert Oliveras)

All three are from the year 2006.

### 2.2.8 Division by 0

How SMT-solvers handles division by zero? They can’t throw exception, like a CPU.

It was decided to *totalize* division operation, i.e., make it producing an output for each input. But which output should be for x

0 ?

One idea was that x0 should be 0, as this is [done](https://cs.nyu.edu/pipermail/smt-lib/2015/000977.html) in theorem-provers. Another idea is to fix x0 to `0b11...11` or `0xff..ff`:

```
From an implementation point of view, the simplest approach is one that
avoids special treatments for division by zero and makes things uniform.

The majority of implementers have chosen (bvudiv x 0) = 11...1 because
that's what you get from a long division algorithm or divider circuit
based on long division, and I guess that's how most of us implement division
in SMT solvers.

It is also reasonable to define:

     (bvurem x y) = x - (bvudiv x y) * y.

This equality is already required by SMT-LIB when y>0. If we require
the equality to also hold for y=0, we have  (bvurem x 0) = x no matter
how we define (bvudiv x 0). This is again consistent with what the
long-division algorithm produces.
```

^9<http://homepage.divms.uiowa.edu/~tinelli/papers/BarNOT-LPAR-06.pdf> ^10<http://homepage.cs.uiowa.edu/~tinelli/papers/NieOT-JACM-06.pdf> ^11<https://www.cs.upc.edu/~oliveras/sat06.pdf> ( [src](https://cs.nyu.edu/pipermail/smt-lib/2017/001163.html) )

This is quite fun, I tried to divide by zero using my toy-blaster MK85, this resulted in `0xff..ff`, since my solver implements a primitive divisor.

See also, [start of discussion](https://cs.nyu.edu/pipermail/smt-lib/2017/001148.html).

From the [SMT-LIB standard](https://smtlib.cs.uiowa.edu/theories-FixedSizeBitVectors.shtml):

```
   [[(bvudiv s t)]] := if bv2nat([[t]]) = 0
                       then λx:[0, m). 1
                       else nat2bv[m](bv2nat([[s]]) div bv2nat([[t]]))


...

 "After extensive discussion, it was decided to fix the value of
   (bvudiv s t) and (bvurem s t) in the case when bv2nat([[t]]) is 0.
   While this solution is not preferred by all users, it has the
   advantage that it simplifies solver implementations.  Furthermore,
   it is straightforward for users to use alternative semantics by
   defining their own version of these operators (using define-fun)
```

 `and`

```
  using ite to insert their own semantics when the second operand is
  0.
"
```

If you want to *disable* division by zero, you can still add a constraint preventing divisor to be zero. And if your equation would *require* to divide by 0, you’ll get *unsat*.

Anyway, you can always add an ITE, that will branch depending on the value of divisor.

### 2.2.9 List of SMT-solvers

- Yices[^12], created by Bruno Dutertre et al. Logics Yices 2.6.2 supports[^13]: ALL, BV, LIA, LRA, QF_ABV, QF_ALIA, QF_ALIRA, QF_AUFBV, QF_AUFLIA, QF_AUFLIRA, QF_BV, QF_IDL, QF_LIA, QF_LIRA, QF_LRA, QF_NIA, QF_NIRA, QF_NRA, QF_RDL, QF_UF, QF_UFBV, QF_UFIDL, QF_UFLIA, QF_UFLRA, QF_UFNIA, QF_UFNRA, UF.
- Z3[^14], developed by Leonardo de Moura, Nikolaj Bjorner, Christoph M. Wintersteiger, Lev Nachmanson. Has its own state-of-art SAT solver. Many examples here uses Python 2.x API for Z3 (AKA Z3Py). Ubuntu 25.04 has z3 package. Or:

```bash
sudo apt-get install python3-pip
sudo pip3 install z3-solver
```

Or compile the latest on Ubuntu:

```bash
git clone https://github.com/Z3Prover/z3.git
cd z3
git tag
git checkout z3-4.14.1  # or newer version
python3 scripts/mk_make.py --python
cd build
make -j8
sudo make install
```

Python modules goes to `/usr/lib/python3.x/site-packages/z3`. If you have trouble with this, you can install Python modules to your `$HOME`:

```console
python3 scripts/mk_make.py \
    --prefix=$HOME \
    --python \
    --pypkgdir=$HOME/.local/lib/python3.8/site-packages
```

(Unofficial) bindings: Haskell[^15], Racket[^16], Rust[^17].

Fun story: [SMT Solving on an iPhone](https://www.cs.utexas.edu/~bornholt/post/z3-iphone.html).

The first version of solver was called ’Zapatho’, the second ’Zap2’, the third ’Z3’[^18] Go figure how the fourth and fifth versions would be called (maybe “4” and “”).

Logics Z3 4.8.x supports[^19]:

ABV, ALL, AUFBV, AUFLIA, AUFNIRA, BV, HORN, LIA, NRA, QF_AUFLIA, QF_AUFLIRA, QF_BV, QF_BVFP, QF_FD, QF_FP, QF_FP, QF_FPA, QF_FPBV, QF_IDL, QF_LIA, QF_LRA, QF_NIA, QF_NRA, QF_NRA, QF_RDL, QF_S, QF_UF, QF_UFBV, QF_UFLIA, UFBV, UFLIA.

- STP[^20], used in KLEE. Logics STP 2.3.3 supports[^21]: QF_ABV, QF_AUFBV, QF_BV.
- CVC3/CVC4[^22]. Newest version is CVC5: <https://github.com/cvc5/cvc5>. Ubuntu 25.04 has cvc5 package. Logics CVC 1.9 supports[^23]: ABV, ALL, ALL_SUPPORTED, ASLIA, AUFBV, AUFBVDTLIRA, AUF-BVDTNIRA, AUFDTLIA, AUFLIA, AUFLIAFS, AUFLIRA, AUFNIA, AUFNIRA, BV, FP, LIA, LIRA, LRA, NIA, NIRA, NIRAT, NRA, QF_ABV, QF_ALIA, QF_ALL, QF_ALL_SUPPORTED, QF_ANIA, QF_AUF, QF_AUFBV, QF_AUFBVLIA, QF_AUFBVLRA, QF_AUFLIA, QF_AUFLIRA, QF_AUFNIA, QF_AUFNIRA, QF_AUFNRA, QF_AX, QF_BV, QF_BVDTLIAFS, QF_BVFP, QF_BVFS, QF_BVLIA, QF_DT, QF_DTLIA, QF_FP, QF_FPLRA, QF_IDL, QF_LIA, QF_LIRA, QF_LIRAFS, QF_LRA, QF_NIA, QF_NIRA, QF_NRA, QF_NRAT, QF_RDL, QF_S, QF_SAT, QF_SEP_LIA, QF_SLIA, QF_UF, QF_UFBV, QF_UFBVFS, QF_UFC, QF_UFDTLIA, QF_UFIDL, QF_UFLIA, QF_UFLIAFS, QF_UFLIRA, QF_UFLIRAFS, QF_UFLRA, QF_UFLRAFS, QF_UFNIA, QF_UFNIRA, QF_UFNRA, QF_UFNRAT, QF_UFSLIA, SAT, SLIA, UF, UFBV, UFC, UFDT, UFDTLIA, UFDTLIRA, UFDTSLIA, UFFS, UFIDL, UFLIA, UFLIRA, UFNIA, UFNIRA, UFNRAT.
- Boolector[^24], developed by Aina Niemetz, Mathias Preiner and Armin Biere. Known as the fastest bitvector solver. Logics Boolector 3.2.1 supports: BV, QF_ABV, QF_AUFBV, QF_BV, QF_UFBV.
- Alt-Ergo[^25], used in Frama-C.
- MathSAT[^26]. Developed by Alberto Griggio, Alessandro Cimatti and Roberto Sebastiani. Logics MathSAT 5.6.5 supports: QF_ABV, QF_ALIA, QF_AUFBV, QF_AUFLIA, QF_AX, QF_BV, QF_BVFP, QF_FP, QF_FPBV, QF_LIA, QF_LRA, QF_UF, QF_UFBV, QF_UFLIA, QF_UFLRA.
- veriT[^27]. Developed by David Déharbe, Pascal Fontaine, Haniel Barbosa. Lacks bitvectors.
- toysolver[^28] by Masahiro Sakai, written in Haskell.
- MK85[^29]. Created by the author, as a toy bit-blaster, supports only booleans and bitvectors.
- dReal: “An SMT Solver for Nonlinear Theories of the Reals”[^30].

Something else:

- PySMT: unified Python interface to many SMT solvers[^31].
- JavaSMT – Unified Java API for SMT solvers: <https://github.com/sosy-lab/java-smt>
- jSMTLIB – Another Java API for SMT solvers: <http://smtlib.github.io/jSMTLIB/>
- SBV: SMT Based Verification in Haskell: <http://leventerkok.github.io/sbv/>

Boolector

Boolector can generate CNF file instead of handing it out to SAT solver:

```
boolector --smt2 --dump-dimacs filename.smt > filename.cnf
```

Just keep in mind that if Boolector calls a SAT solver several times, all these CNFs would be dumped to stdout, like:

```
c CNF dump 1 start
c Boolector version
p cnf 13325 36769
1 0
2 0

...

-13325 0
c CNF dump 1 end
c CNF dump 2 start
c Boolector version
p cnf 15421 40065
1 0
2 0

...

15421 0
c CNF dump 2 end
c CNF dump 3 start
c Boolector version
p cnf 15488 40267
1 0
2 0
...
```

This is useful: you can try other SAT solvers, proof checkers, etc...

### 2.2.10 Z3 specific

The output is not guaranteed to be random. You can randomize it by:

```python
import time
...

s=Solver()
set_param("smt.random_seed", int(time.time()))
```

Or conversely, you may want to reproduce its result each time the same:

```
set_param("smt.random_seed", 1234)
```

## 2.3 SAT-solvers

SMT vs. SAT is like high level PL vs. assembly language. The latter can be much more efficient, but it’s hard to program in it.

SAT is abbreviation of “Boolean satisfiability problem”. The problem is to find such a set of variables, which, if plugged into boolean expression, will result in “true”.

### 2.3.1 CNF form

CNF[^32] is a *normal form*.

Any Boolean expression can be converted to *normal form* and CNF is one of them. The CNF expression is a bunch of clauses (sub-expressions) consisting of terms (variables), ORs and NOTs, all of which are then glued together with AND into a full expression. There is a way to memorize it: CNF is “AND of ORs” (or “product of sums”) and DNF[^33] is “OR of ANDs” (or “sum of products”). Example is: (¬A ∨ B) ∧ (C ∨¬D).

∨ stands for OR (logical disjunction[^34]), “+” sign is also sometimes used for OR.

∧ stands for AND (logical conjunction[^35]). It is easy to memorize: ∧ looks like “A” letter. “⋅” is also sometimes used for AND.

¬ is negation (NOT).

### 2.3.2 Example: 2-bit adder

SAT-solver is merely a solver of huge Boolean equations in CNF form. It just gives the answer, if there is a set of input values which can satisfy CNF expression, and what input values must be.

Here is a 2-bit adder for example:

The adder in its simplest form: it has no carry-in and carry-out, and it has 3 XOR gates and one AND gate. Let’s try to figure out, which sets of input values will force adder to set both two output bits? By doing quick memory calculation, we can see that there are 4 ways to do so: 0 + 3 = 3, 1 + 2 = 3, 2 + 1 = 3, 3 + 0 = 3. Here is also truth table, with these rows highlighted:

![Figure 2.2](media/sat-smt-by-example-p035-121-127.png)
*Figure 2.2:* 2-bit adder circuit

![Figure 2.2](media/sat-smt-by-example-p035-353-174.png)

Let’s find, what SAT-solver can say about it?

First, we should represent our 2-bit adder as CNF expression.

Using Wolfram Mathematica, we can express 1-bit expression for both adder outputs:

```
In[]:=AdderQ0[aL_,bL_]=Xor[aL,bL]
Out[]:=aL ∨ bL

In[]:=AdderQ1[aL_,aH_,bL_,bH_]=Xor[And[aL,bL],
Xor[aH,bH]]
Out[]:=aH ∨ bH ∨ (aL && bL)
```

We need such expression, where both parts will generate 1’s. Let’s use Wolfram Mathematica find all instances of such expression (I glued both parts with And):

```
In[]:=Boole[SatisfiabilityInstances[And[AdderQ0[aL,bL],
AdderQ1[aL,aH,bL,bH]],{aL,aH,bL,bH},4]]
Out[]:={1,1,0,0},{1,0,0,1},{0,1,1,0},{0,0,1,1}
```

Yes, indeed, Mathematica says, there are 4 inputs which will lead to the result we need. So, Mathematica can also be used as SAT solver.

Nevertheless, let’s proceed to CNF form. Using Mathematica again, let’s convert our expression to CNF form:

```
In[]:=cnf=BooleanConvert[And[AdderQ0[aL,bL],AdderQ1[aL,aH,bL,bH]],``CNF'']
Out[]:=(!aH ∥ !bH) && (aH ∥ bH) && (!aL ∥ !bL) && (aL ∥ bL)
```

Looks more complex. The reason of such verbosity is that CNF form doesn’t allow XOR operations.

MiniSat

For starters, we can try MiniSat[^36]. The standard way to encode CNF expression for MiniSat is to enumerate all OR parts at each line. Also, MiniSat doesn’t support variable names, just numbers. Let’s enumerate our variables: 1 will be aH, 2 – aL, 3 – bH, 4 – bL.

Here is what I’ve got when I converted Mathematica expression to the MiniSat input file:

```
p cnf 4 4
-1 -3 0
1 3 0
-2 -4 0
2 4 0
```

Two 4’s at the first lines are number of variables and number of clauses respectively. There are 4 lines then, each for each OR clause. Minus before variable number meaning that the variable is negated. Absence of minus – not negated. Zero at the end is just terminating zero, meaning end of the clause.

In other words, each line is OR-clause with optional negations, and the task of MiniSat is to find such set of input, which can satisfy all lines in the input file.

That file I named as *adder.cnf* and now let’s try MiniSat:

```
% minisat -verb=0 adder.cnf results.txt
SATISFIABLE
```

The results are in *results.txt* file:

```
SAT
-1 -2 3 4 0
```

This means, if the first two variables (aH and aL) will be *false*, and the last two variables (bH and bL) will be set to *true*, the whole CNF expression is satisfiable. Seems to be true: if bH and bL are the only inputs set to *true*, both resulting bits are also has *true* states.

Now how to get other instances? SAT-solvers, like SMT solvers, produce only one solution (or *instance*).

MiniSat uses PRNG[^37] and its initial seed can be set explicitly. I tried different values, but result is still the same. Nevertheless, CryptoMiniSat in this case was able to show all possible 4 instances, in chaotic order, though. So this is not very robust way.

Perhaps, the only known way is to negate solution clause and add it to the input expression. We’ve got `-1 -2 3 4`, now we can negate all values in it (just toggle minuses: `1 2 -3 -4`) and add it to the end of the input file:

```
p cnf 4 5
-1 -3 0
1 3 0
-2 -4 0
2 4 0
1 2 -3 -4
```

Now we’ve got another result:

```
SAT
1 2 -3 -4 0
```

This means, aH and aL must be both *true* and bH and bL must be *false*, to satisfy the input expression. Let’s negate this clause and add it again:

```
p cnf 4 6
-1 -3 0
1 3 0
-2 -4 0
2 4 0
1 2 -3 -4
-1 -2 3 4 0
```

The result is:

```
SAT
-1 2 3 -4 0
```

aH=false, aL=true, bH=true, bL=false. This is also correct, according to our truth table.

Let’s add it again:

```
p cnf 4 7
-1 -3 0
1 3 0
-2 -4 0
2 4 0
1 2 -3 -4
-1 -2 3 4 0
1 -2 -3 4 0

SAT
1 -2 -3 4 0
```

*aH=true, aL=false, bH=false, bL=true.* This is also correct.

This is fourth result. There are shouldn’t be more. What if to add it?

```
p cnf 4 8
-1 -3 0
1 3 0
-2 -4 0
2 4 0
1 2 -3 -4
-1 -2 3 4 0
1 -2 -3 4 0
-1 2 3 -4 0
```

Now MiniSat just says “UNSATISFIABLE” without any additional information in the resulting file.

Our example is tiny, but MiniSat can work with huge CNF expressions.

CryptoMiniSat

XOR operation is absent in CNF form, but crucial in cryptographical algorithms. Simplest possible way to represent single XOR operation in CNF form is: (¬x ∨ ¬y)∧(x∨y) – not that small expression, though, many XOR operations in single expression can be optimized better.

One significant difference between MiniSat and CryptoMiniSat is that the latter supports clauses with XOR operations instead of ORs, because CryptoMiniSat has aim to analyze crypto algorithms[^38]. XOR clauses are handled by CryptoMiniSat in a special way without translating to OR clauses.

You need just to prepend a clause with “x” in CNF file and OR clause is then treated as XOR clause by CryptoMiniSat. As of 2-bit adder, this smallest possible XOR-CNF expression can be used to find all inputs where both output adder bits are set:

(aH ⊕ bH) ∧ (aL ⊕ bL) This is `.cnf` file for CryptoMiniSat:

```
p cnf 4 2
x1 3 0
x2 4 0
```

Now I run CryptoMiniSat with various random values to initialize its PRNG …

```
% cryptominisat4 --verb 0 --random 0 XOR_adder.cnf
s SATISFIABLE
v 1 2 -3 -4 0
% cryptominisat4 --verb 0 --random 1 XOR_adder.cnf
s SATISFIABLE
v -1 -2 3 4 0
% cryptominisat4 --verb 0 --random 2 XOR_adder.cnf
s SATISFIABLE
v 1 -2 -3 4 0
% cryptominisat4 --verb 0 --random 3 XOR_adder.cnf
s SATISFIABLE
v 1 2 -3 -4 0
% cryptominisat4 --verb 0 --random 4 XOR_adder.cnf
s SATISFIABLE
v -1 2 3 -4 0
% cryptominisat4 --verb 0 --random 5 XOR_adder.cnf
s SATISFIABLE
v -1 2 3 -4 0
% cryptominisat4 --verb 0 --random 6 XOR_adder.cnf
s SATISFIABLE
v -1 -2 3 4 0
% cryptominisat4 --verb 0 --random 7 XOR_adder.cnf
s SATISFIABLE
v 1 -2 -3 4 0
% cryptominisat4 --verb 0 --random 8 XOR_adder.cnf
s SATISFIABLE
v 1 2 -3 -4 0
% cryptominisat4 --verb 0 --random 9 XOR_adder.cnf
s SATISFIABLE
v 1 2 -3 -4 0
```

Nevertheless, all 4 possible solutions are:

```
v -1 -2 3 4 0
v -1 2 3 -4 0
v 1 -2 -3 4 0
v 1 2 -3 -4 0
```

…the same as reported by MiniSat.

### 2.3.3 Picosat

At least Picosat can enumerate all possible solutions without crutches I just shown:

```
% picosat --all adder.cnf
s SATISFIABLE
v -1 -2 3 4 0
s SATISFIABLE
v -1 2 3 -4 0
s SATISFIABLE
v 1 2 -3 -4 0
s SATISFIABLE
v 1 -2 -3 4 0
s SOLUTIONS 4
```

### 2.3.4 MaxSAT

MaxSAT problem is a problem where as many clauses should be satisfied, as possible, but maybe not all.

(Usual) clauses which *must* be satisfied, called *hard clauses*. Clauses which *should* be satisfied, called *soft clauses*.

MaxSAT solver tries to satisfy all *hard clauses* and as much *soft clauses*, as possible.

*.wcnf files are used, the format is almost the same as in DIMACS files, like:

```
p wcnf 207 796 208
208 1 0
208 2 0
208 3 0
208 4 0

...

1 -152 0
1 -153 0
1 -154 0
1 155 0
1 -156 0
1 -157 0
```

Each clause is written as in DIMACS file, but the first number if weight. MaxSAT solver tries to maximize clauses with bigger weights first.

If the weight has *top weight*, the clause is *hard clause* and must always be satisfied. *Top weight* is set in header. In our case, it’s 208.

Some well-known MaxSAT solvers are Open-WBO[^39], etc.

### 2.3.5 List of SAT-solvers

- MiniSat[^40] by Niklas Een and Niklas Sörensson, serving as a base for some others. `minisat` Ubuntu package.
- PicoSat, PrecoSat, Lingeling, CaDiCaL[^41]. All created by Armin Biere. Plingeling supports multithreading. `picosat` Ubuntu package is available.
- CryptoMiniSat[^42]. Created by Mate Soos for cryptographical problems exploration. Supports XOR clauses, multithreading. Has Python API. See also: Mate Soos, Karsten Nohl, Claude Castelluccia – Extending SAT Solvers to Cryptographic Problems (LNCS, volume 5584)[^43].
- The Glucose SAT Solver, based on Minisat[^44].
- gophersat, a SAT solver in Go[^45].
- microsat[^46] by Marijn Heule, smallest known CDCL solver, (238 SLOC of pure C).

MaxSAT solvers:

- Open-WBO[^47], by Ruben Martins, Vasco Manquinho, Inês Lynce.

Something else:

- <http://www.satcompetition.org/> — benchmarks, etc.
- PySAT: unified interface to many SAT solvers, in Python[^48].

Lingeling by Armin Biere

<http://fmv.jku.at/lingeling/>.

... can be also used as a preprocessor. For example, this will remove tautological clauses:

```
lingeling -s fname.cnf -o - --clim=0
```

What are tautological clauses? These are clauses like “... X ... -X ...” — they can be satisfied by either X=false or X=true, so such a clause doesn’t affect anything at all and can be removed or ignored.

Donald Knuth’s SAT solvers

For his chapter 7.2.2.2 about SAT solvers [26.2](027%20Further%20reading.md#section-26.2), D.Knuth wrote several SAT solvers:

*Listing 2.1:* From Donald Knuth’s homepage

```
SAT0
    My implementation of Algorithm 7.2.2.2A (very basic SAT solver)
SAT0W
    My implementation of Algorithm 7.2.2.2B (teeny tiny SAT solver)
SAT8
    My implementation of Algorithm 7.2.2.2W (WalkSAT)
SAT9
    My implementation of Algorithm 7.2.2.2S (survey propagation SATsolver)
SAT10
    My implementation of Algorithm 7.2.2.2D (Davis-Putnam SAT solver)
SAT11
    My implementation of Algorithm 7.2.2.2L (lookahead 3SAT solver)
SAT11K
    Change file to adapt SAT11 to clauses of arbitrary length
SAT12 and the companion program SAT12-ERP
    My implementation of a simple preprocessor for SAT
SAT13
    My implementation of Algorithm 7.2.2.2C (conflict-driven clauselearning SAT solver)
```

( [src](https://www-cs-faculty.stanford.edu/~knuth/programs.html) )

They all are to be filtered via [CWEB](https://www-cs-faculty.stanford.edu/~knuth/cweb.html) programs (CWEAVE and CTANGLE). Then you can compile both C and TeX files.

Here I did this for all these programs: <https://smt.st/current_tree/basics/SAT/Knuth>.

You can see that these solvers [require Stanford Graphbase library](https://www-cs-faculty.stanford.edu/~knuth/sgb.html), but this is just `gb_flip.h` module for PRNG. You can safely use srand()/rand(). So far, I rewrote only sat0w solver to down-to-earth C language: [23.2](024%20Toy-level%20solvers.md#section-23.2). Also, D.Knuth’s solver require slightly different input file format (not DIMACS), but the converters are available at the same Knuth’s webpage.

## 2.4 Which SAT/SMT solver I should use?

Unfortunately, the whole field is still in its infancy. Solvers are continuously evolving and nothing stable yet.

A good idea is just try them all. Before using their APIs, first try to encode your problem in CNF or SMT-LIB format and just try all the solvers.

## 2.5 Yet another explanation of NP-problems

Various algorithms works ”slow” or ”fast” depending on the size of the input.

### 2.5.1 Constant time, O(1)

Time isn’t dependent on size of input. This is like `string.size()` in C++ STL, given the fact that the implementation stores current string’s size somewhere.

Good: `.size()` method is fast, O(1), but during any modification of the string, a method(s) must update ”size” field.

### 2.5.2 Linear time, O(n)

Time is dependent on size of input, linearly. (Linear functions are functions which looks as lines on graph plot.) This is search algorithms on linked lists, strings. `strlen()` in C.

### 2.5.3 Hash tables and binary trees

These are used in associative arrays implementations. Using binary trees (`std::map`, `std::set` in C++ STL) is somewhat wasteful: you need too much memory, for each tree node. Also, search speed is a binary logarithm of the size of tree: O(log(n)) (because depth of binary tree is log2(size_of_tree)). Good: keys are stored in sorted order, and you can retrieve them sorted while enumeration, by depth-first search of the binary tree.

Hash tables (`std::unordered_map` and `std::unordered_set` in C++ STL), on contrary, have constant access/insertion/deletion time (O(1)), and uses much less memory. This is because all key/value pairs are stored in a (big) table, and a hashed key is an index inside the table. Hash function should be good to make keys which are close to each other (100,101,102...) distributed uniformly across the table. However, you can’t retrieve all keys from hash table in sorted form. It’s a good idea to use hash tables instead of binary trees, if you don’t need keys sorted.

### 2.5.4 EXPTIME

Time is dependent exponentially on size of input, O(2^(p(n))) or just O(2^n). This is bruteforce. When you try to break some cryptoalgorithm by bruteforcing and trying all possible inputs. For 8 bits of input, there are 2^8 = 256 possible values, etc. Bruteforce can crack any cryptoalgorithm and solve almost any problem, but this is not very interesting, because it’s extremely slow.

### 2.5.5 NP-problems

Finding correct inputs for CNF formula is an NP-problem, but you can also find them using simple bruteforce. In fact, SAT-solvers also do bruteforce, but the resulting search tree is extremely big. And to make search faster, SAT-solvers prune search tree as early as possible, but in unpredictable ways. This makes execution time of SAT-solvers also unpredictable. In fact, this is a problem, to predict how much time it will take to find a solution for CNF formula. No SAT/SMT solvers can say you ETA[^49] of their work.

NP problems has no O-notation, meaning, there is no link between size (and contents) of input and execution time.

In contrast to other problems listed here (constant, linear, logarithmical, exponential), you can predict time of work by observing input values. You can predict, how long it will take to sort items by looking at a list of items to be sorted. This is a problem for NP-problems: you can’t predict it.

Probably, you could devise faster algorithm to solve NP-problems, maybe working 1000 times faster, but still, it will work unpredictably.

Also, both SAT and SMT solvers are very capricious to input data. This is a rare case, when shotgun debugging[^50] is justified!

### 2.5.6 P=NP?

One of the famous problem asking, if it’s possible to solve NP-problems fast.

In other words, a scientist (or anyone else) who will find a way to solve NP-problems in predictable time (but faster than bruteforce/EXPTIME), will make a significant or revolutionary step in computer science.

In popular opinion, this will crack all cryptoalgorithms we currently use. In fact, this is not true. Some scientists, like Donald Knuth, believe, that there may be a way to solve NP-problems in polynomial time, but still too slow to be practical.

However, majority of scientists believe the humankind is not ready for such problems.

A list of many attempts to solve this problem: <https://www.win.tue.nl/~gwoegi/P-versus-NP.htm>.

### 2.5.7 What are SAT/SMT solvers?

To my taste, these are like APIs to NP-problems. Maybe not the best, but good enough. (Other APIs are, at least, CSPLIB, Prolog programming language...)

Because all NP-problems can be reduced (or converted) to SAT problems, or represented as SAT problems.

This is what I do in this book: I’m solving many well-known NP-problems using SAT/SMT solvers.

## 2.6 Origins of Tetris: a hypothesis

I don’t know how Alexey Pajitnov invented Tetris, but here is my hypothesis. There is a class of bin packing problems, see [10.2](011%20Knapsack%20problems.md#section-10.2), [10.3](011%20Knapsack%20problems.md#section-10.3), [22.7](023%20Everything%20else.md#section-22.7).

And pentomino figurines were quite popular as tests for packing problems, see the work of Solomon W. Golomb[^51].

Another variation of bin packing problem is *online bin packing* – an algorithm is blind to the whole input, it only sees the current figurine and maybe the next one. But it have to pack all figurines to some box. *Online* in computer science means that an algorithm must work while observing only a small part of input. Almost like UNIX pipes...

A good example is large-scale parcel packag-ing in modern logistics systems (Figure. 1), where parcels are mostly in regular

cuboid shapes, and we would like to collectively pack them into rectangular bins of the standard dimension. Maximizing the storage use of bins effectively reduces the cost of inventorying, wrapping, transportation, and warehousing.

( <https://arxiv.org/pdf/2006.14978.pdf> ) And this is what Tetris players do all the time: they serve as a robot who take objects/figurines from a conveyor belt and pack them into boxes. A player sees only current object, and maybe a next one.

A player may think that figurines are dropping from the top, but take another look on it: figurines may be moving on conveyor belt from top to down. And not dropping at all, just moving slowly.

And how does the game reward you? When your packing is tight, with no voids (filled rows disappears).

This is what I observe almost daily in my real life near a house where I rent my flat: a backyard of an office of a highly popular Ukrainian delivery company “Nova Poshta”[^52], a guy in a company’s uniform packs all sorts of boxes into a van, when these boxes are coming from a hatch in a wall.

Pajitnov worked for *Dorodnitsyn Computing Centre of the Soviet Academy of Sciences* – not a videogame company. Probably he was busy with such an algorithm?

You may notice that virtually all puzzle games for smartphones that are popular now, are actually NP-problems. Someone can go even further: A human-based computation game or game with a purpose[^53].

## 2.7 Halting problem

Judging by a source code of a function, can you say, will it terminate at some point, or will it spin into an infinite loop? Alan Turing famously proved that this is impossible (*Halting Problem*).

But let’s see...

Let’s say, you have a very basic 8-bit CPU, like 8080 or 6502. Say, there are only 5 8-bit registers, or 2 16-bit registers + one 8-bit register. Not uncommon for cheap CPUs of that era.

And there is no RAM attached. So all memory you can use is 40 bits. This is not uncommon for geeks of the time, when RAM chips were expensive and bought after CPU.

You can simulate such a basic CPU on any decent desktop computer. To track all states, you can use a dictionary. Key = values-from-all-registers-including-PC, value = boolean. The key has a size of 40 bits. The size of the whole dictionary is 2^40 bits or 2^32 bytes (just 4GB of RAM).

Now you can simulate any code running on this toy CPU using your desktop computer and track all states. When the code stops, you stop. When you hit a state that already encountered (checked using the dictionary), you stop and report an infinite loop.

Hence, to tell if the program will stop or not, you just need a computer with bigger RAM. To simulate a program running on your desktop computer with 4GB of RAM, you would need a computer with at least 2^264 bits of RAM. log10(2^264) ≈ 5.55 ⋅ 10^18, but still theoretically possible.

These toy CPUs and computers are in fact LBAs (Linear bounded automaton) – a Turing machine with limited tape (or memory).

While Turing’s Halting Problem is about Turing machine with infinite tape (or RAM).

[^3]: <https://github.com/Z3Prover/z3/blob/6e852762baf568af2aad1e35019fdf41189e4e12/src/api/python/z3.py>
[^4]: Domain-specific language
[^5]: <https://github.com/Z3Prover/z3/blob/6e852762baf568af2aad1e35019fdf41189e4e12/src/api/c%2B%2B/z3%2B%2B.h>
[^6]: Application programming interface
[^7]: <https://github.com/Z3Prover/z3/tree/6e852762baf568af2aad1e35019fdf41189e4e12/src/api>
[^8]: Static single assignment form
[^12]: <http://yices.csl.sri.com/>
[^13]: Grep’ed from its test suite
[^14]: <https://github.com/Z3Prover/z3>
[^15]: <http://hackage.haskell.org/package/z3>, <http://leventerkok.github.io/sbv/>
[^16]: <https://github.com/philnguyen/z3-rkt>, <https://github.com/sunshowers/z3.rkt>
[^17]: <https://github.com/prove-rs/z3.rs>
[^18]: <https://github.com/Z3Prover/z3/issues/2321>, <https://stackoverflow.com/questions/49963012/what-is-the-meaning-of-the-name-of-the-z3-smt-solver>
[^19]: Grep’ed from its test suite
[^20]: <https://github.com/stp/stp>
[^21]: Grep’ed from its test suite
[^22]: <http://cvc4.stanford.edu/> AKA *A Cooperating Validity Checker*, Also available online: <https://cvc4.github.io/app/>, See also: <http://cvc4.cs.stanford.edu/wiki/>.
[^23]: Grep’ed from its test suite
[^24]: <http://fmv.jku.at/boolector/>
[^25]: <https://alt-ergo.ocamlpro.com/>
[^26]: <http://mathsat.fbk.eu/>
[^27]: <http://www.verit-solver.org/>
[^28]: <https://github.com/msakai/toysolver>
[^29]: <https://smt.st/MK85/>
[^30]: <http://dreal.cs.cmu.edu>, <https://github.com/dreal>
[^31]: <https://pysmt.readthedocs.io/en/latest/>, <https://github.com/pysmt/pysmt>, <http://smt2015.csl.sri.com/wp-content/uploads/2015/06/2015-Gario-Micheli-PySMT-a-Solver-Agnostic-Library-for-Fast-Prototyping-of-SMT-Based-Algorithms.pdf> <http://fmv.jku.at/avm15/slides/gario.pdf>
[^32]: <https://en.wikipedia.org/wiki/Conjunctive_normal_form>
[^33]: Disjunctive normal form
[^34]: <https://en.wikipedia.org/wiki/Logical_disjunction>
[^35]: <https://en.wikipedia.org/wiki/Logical_conjunction>
[^36]: <http://minisat.se/MiniSat.html>
[^37]: Pseudorandom number generator
[^38]: <http://www.msoos.org/xor-clauses/>
[^39]: <http://sat.inesc-id.pt/open-wbo>
[^40]: <http://minisat.se/>
[^41]: <https://github.com/arminbiere/cadical>
[^42]: <https://www.msoos.org/wordpress/wp-content/uploads/2010/08/cryptominisat-2.5.1.pdf> <https://github.com/msoos/cryptominisat>
[^43]: <https://doi.org/10.1007/978-3-642-02777-2_24>
[^44]: <http://www.labri.fr/perso/lsimon/glucose/>
[^45]: <https://github.com/crillab/gophersat>
[^46]: <https://github.com/marijnheule/microsat/>
[^47]: <http://sat.inesc-id.pt/open-wbo/>
[^48]: <https://github.com/pysathq/pysat>
[^49]: Estimated time of arrival
[^50]: <http://www.catb.org/jargon/html/S/shotgun-debugging.html> <https://en.wikipedia.org/wiki/Shotgun_debugging>
[^51]: <https://en.wikipedia.org/wiki/Polyominoes:_Puzzles,_Patterns,_Problems,_and_Packings>
[^52]: “New Post”
[^53]: <https://en.wikipedia.org/wiki/Human-based_computation_game>
