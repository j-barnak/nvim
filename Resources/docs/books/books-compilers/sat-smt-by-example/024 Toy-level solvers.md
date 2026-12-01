# Toy-level solvers

... which has been written by me and serves as a demonstration and playground.

## 23.1 Simplest SAT solver in ~120 lines

This is simplest possible backtracking SAT solver written in Python (not a DPLL[^1] one). It uses the same backtracking algorithm you can find in many simple Sudoku and 8 queens solvers. It works significantly slower, but due to its extreme simplicity, it can also count solutions. For example, it can count all solutions of 8 queens problem ([8.4](009%20Recreational%20mathematics%20and%20puzzles.md#section-8.4)).

Also, there are 70 solutions for POPCNT4 function[^2] (the function is true if any 4 of its input 8 variables are true):

```
SAT
-1 -2 -3 -4 5 6 7 8 0
SAT
-1 -2 -3 4 -5 6 7 8 0
SAT
-1 -2 -3 4 5 -6 7 8 0
SAT
-1 -2 -3 4 5 6 -7 8 0
...

SAT
1 2 3 -4 -5 6 -7 -8 0
SAT
1 2 3 -4 5 -6 -7 -8 0
SAT
1 2 3 4 -5 -6 -7 -8 0
UNSAT
solutions= 70
```

It was also tested on my SAT-based Minesweeper cracker ([3.10.2](004%20Equations.md#section-3.10.2)), and finishes in reasonable time (though, slower than MiniSat by a factor of ~10).

On bigger CNF instances, it gets stuck, though.

The source code:

<https://smt.st/current_tree/solvers/backtrack/SAT_backtrack.py> As you can see, all it does is enumerate all possible solutions, but prunes search tree as early as possible. This is backtracking.

Worst time of execution is EXPTIME.

The files: <https://smt.st/current_tree/solvers/backtrack>.

Some comments: <https://www.reddit.com/r/compsci/comments/6jn3th/simplest_sat_solver_in_120_lines/>.

## 23.2 SAT solvers with watched literals/lists

These are couple of my remakes of Donald Knuth’s SAT0W SAT solver[^3], [CWEBfile](https://www-cs-faculty.stanford.edu/~knuth/programs/sat0w.w) on his website which is very basic and only serves as a demonstration of watch lists. Read more about it in TAOCP 7.2.2.2[26.2](027%20Further%20reading.md#section-26.2) (algorithm B, pp. 30-31).

In short:

- A variable is what you see in the DIMACS CNF file. A number. Can be positive or negative. 1234 and −1234 are the same variable.
- Literal is a variable plus sign. 1234 and −1234 are two different literals for the same variable. A clause consists of literals. A CNF instance consists of clauses.
- We need to find an assignment for all SAT variables so that all clauses in CNF would be satisfied.
- We don’t need to take into account all variables in each clause. Only one literal in each clause must be true to satisfy the whole CNF instance — keep in mind that fact.
- A literal of our current focus in each clause is called *watched literal* or *watchee*. Each *watchee* is connected to a literal in a database, forming a *watch list*. Default *watchee* is a first literal of a clause.
- *Assignment* is a goal of a SAT solver: a list of false/true variables. *Partial assignment* is an assignment of several variables, not all of them. During solving, each *watchee* is either connected to a literal in a partial assignment, or to (yet) unassigned literal.
- When we switch a variable from false to true (or back) in a partial assignment, a watch list connected to a false literal is to be *disemboweled*: all clauses in watch list are to be reconnected to other literals, either under partial assignment, or *shoved* into yet unassigned literals (in other words, postponed to future). Reconnecting involves finding another *watchee* to be picked from literals in a clause. If you can’t find another *watchee*, either switch to another alternative for this variable (false/true) or backtrack.
- Several books and articles says that in this scheme, all clauses are always satisfied, this is like invariant. In my opinion, this is not correct. All clauses connected to watch lists under partial assignment during solving are satisfied, so far. While we can’t say this about other clauses connected to watch lists behind partial assignment: they are to be processed in future.
- Essentially, the whole process of SAT solving in this tiny SAT solver is moving clauses from one *watch list* to another.

[The Python source code, 190 SLOC](https://smt.st/current_tree/solvers/SAT_WL/SAT_WL.py) It can solve many tiny SAT instances^4 such as queens on a 10*10 chess board, etc.

Now my second solver in C/C++, which works almost like Donald Knuth’s SAT0W. My goal was to remake it precisely, so that I can be sure I understood everything well. To be run fast, there is no recursion.

[615 SLOC of C/C++](https://smt.st/current_tree/solvers/SAT_WL/SAT0W_remake.cc) Also, as we may notice, clauses are not to be added to a watch list or removed. They are rather *moved*. Also, order of clauses in watch list is not important at all. Hence, by moving a clause from one watch list to another, we can add it to the front of destination watch list.

My solution is single-linked lists, but with no pointers. Rather, indices are stored (and -1 is a terminating value). Like Donald Knuth’s SAT0W, my solver can even factorize small 8-bit numbers.

Needless to say, an order of variables influences the process drastically. Hence, my solver can behave differently if it reads DIMACS CNF file or Knuthstyle SAT file (where variable names are used instead of numbers). However, finding a best order of variables is a problem comparable to SAL solving itself.

Also, here is reworked C-source code of D.Knuth’s sat0w.w program: [480 SLOC of low-level D.Knuth’s pure C](https://smt.st/current_tree/solvers/SAT_WL/sat0w.w-reworked) I used it for testing, etc...

## 23.3 MK85 toy-level SMT-solver

Thanks to PicoSAT SAT solver, its performance on small and simple bitvector examples is comparable to Z3. In many cases, it’s used instead of Z3, whenever you see `from MK85 import *` in Python file.

### 23.3.1 Simple adder in SAT/SMT

Let’s solve the following equation a + b = 4 ≡ 2^4 on the 4-bit CPU (hence, modulo 2^4):

```lisp
(declare-fun a () (_ BitVec 4))
(declare-fun b () (_ BitVec 4))

(assert (= (bvadd a b) #x4))

; find a, b:
```

^4<https://smt.st/current_tree/solvers/SAT_WL/tests/tests>

```
(get-all-models)
```

There are 16 possible solutions (easy to check even by hand):

```lisp
(model
    (define-fun a () (_ BitVec 4) (_ bv0 4)) ; 0x0
    (define-fun b () (_ BitVec 4) (_ bv4 4)) ; 0x4
)
(model
    (define-fun a () (_ BitVec 4) (_ bv12 4)) ; 0xc
    (define-fun b () (_ BitVec 4) (_ bv8 4)) ; 0x8
)

...

(model
    (define-fun a () (_ BitVec 4) (_ bv9 4)) ; 0x9
    (define-fun b () (_ BitVec 4) (_ bv11 4)) ; 0xb
)
Model count: 16
```

How I implemented this in my toy-level SMT solver?

First, we need an electronic adder, like it’s implemented in digital circuits. Take a look at a full adder: **??**.

And this is how full adders gathered together to form a simple 4-bit carryripple adder: **??**.

More info from wikipedia: <https://en.wikipedia.org/wiki/Adder_(electronics)>. I’m implementing full-adder like this:

```c
void add_Tseitin_XOR(int v1, int v2, int v3)
{
    add_comment ("%s %d=%d^%d", __FUNCTION__, v3, v1, v2);
    add_clause3 (-v1, -v2, -v3);
    add_clause3 (v1, v2, -v3);
    add_clause3 (v1, -v2, v3);
    add_clause3 (-v1, v2, v3);
};

void add_Tseitin_OR2(int v1, int v2, int var_out)
{
    add_comment ("%s %d=%d|%d", __FUNCTION__, var_out, v1, v2)
```

 `;`

```c
    add_clause("%d %d -%d", v1, v2, var_out);
    add_clause2(-v1, var_out);
    add_clause2(-v2, var_out);
};

void add_Tseitin_AND(int a, int b, int out)
{
    add_comment ("%s %d=%d&%d", __FUNCTION__, out, a, b);
    add_clause3 (-a, -b, out);
    add_clause2 (a, -out);
    add_clause2 (b, -out);
};

void add_FA(int a, int b, int cin, int s, int cout)
{
    add_comment("%s inputs=%d, %d, cin=%d, s=%d, cout=%d", __FUNCTION__, a, b, cin, s, cout);
    // allocate 3 "joint" variables:
    int XOR1_out=next_var_no++;
    int AND1_out=next_var_no++;
    int AND2_out=next_var_no++;
    // add gates and connect them.
    // order doesn't matter, BTW:
    add_Tseitin_XOR(a, b, XOR1_out);
    add_Tseitin_XOR(XOR1_out, cin, s);
    add_Tseitin_AND(XOR1_out, cin, AND1_out);
    add_Tseitin_AND(a, b, AND2_out);
    add_Tseitin_OR2(AND1_out, AND2_out, cout);
};
```

( <https://smt.st/MK85> ) |add_Tseitin*()| functions makes logic gates in CNF form: <https://en.wikipedia.org/wiki/Tseytin_transformation>. Then I connect logic gates to make full-adder.

Then I connect full-adders to create a n-bit adder:

```c
void generate_adder(struct variable* a, struct variable* b, struct variable *carry_in, // inputs
    struct variable** sum, struct variable** carry_out) // outputs
    {

    ...

    *sum=create_internal_variable("adder_sum", TY_BITVEC, a->width);

    int carry=carry_in->var_no;

    // the first full-adder could be half-adder, but we make things simple here
    for (int i=0; i<a->width; i++)
    {
        *carry_out=create_internal_variable("adder_carry", TY_BOOL, 1);
        add_FA(a->var_no+i, b->var_no+i, carry, (*sum)->var_no+i, (*carry_out)->var_no);
        // newly created carry_out is a carry_in for the next full-adder:
        carry=(*carry_out)->var_no;
    };
};
```

( <https://smt.st/MK85> )

Let’s take a look on output CNF file:

```
p cnf 40 114
c always false
-1 0
c always true
2 0
c generate_adder
c add_FA inputs=3, 7, cin=1, s=11, cout=15
c add_Tseitin_XOR 16=3^7
-3 -7 -16 0
3 7 -16 0
3 -7 16 0
-3 7 16 0
c add_Tseitin_XOR 11=16^1
-16 -1 -11 0
16 1 -11 0
16 -1 11 0
-16 1 11 0
c add_Tseitin_AND 17=16&1
-16 -1 17 0
16 -17 0
1 -17 0
c add_Tseitin_AND 18=3&7
-3 -7 18 0
3 -18 0
7 -18 0
c add_Tseitin_OR2 15=17|18
17 18 -15 0
-17 15 0
-18 15 0
c add_FA inputs=4, 8, cin=15, s=12, cout=19
c add_Tseitin_XOR 20=4^8
-4 -8 -20 0
4 8 -20 0
4 -8 20 0
-4 8 20 0
c add_Tseitin_XOR 12=20^15
-20 -15 -12 0
20 15 -12 0
20 -15 12 0
-20 15 12 0
c add_Tseitin_AND 21=20&15
-20 -15 21 0
20 -21 0
15 -21 0
c add_Tseitin_AND 22=4&8
-4 -8 22 0
4 -22 0
8 -22 0
c add_Tseitin_OR2 19=21|22
21 22 -19 0
-21 19 0
-22 19 0
c add_FA inputs=5, 9, cin=19, s=13, cout=23
c add_Tseitin_XOR 24=5^9
-5 -9 -24 0
5 9 -24 0
5 -9 24 0
-5 9 24 0
c add_Tseitin_XOR 13=24^19
-24 -19 -13 0
24 19 -13 0
24 -19 13 0
-24 19 13 0
c add_Tseitin_AND 25=24&19
-24 -19 25 0
24 -25 0
19 -25 0
c add_Tseitin_AND 26=5&9
-5 -9 26 0
5 -26 0
9 -26 0
c add_Tseitin_OR2 23=25|26
25 26 -23 0
-25 23 0
-26 23 0
c add_FA inputs=6, 10, cin=23, s=14, cout=27
c add_Tseitin_XOR 28=6^10
-6 -10 -28 0
6 10 -28 0
6 -10 28 0
-6 10 28 0
c add_Tseitin_XOR 14=28^23
-28 -23 -14 0
28 23 -14 0
28 -23 14 0
-28 23 14 0
c add_Tseitin_AND 29=28&23
-28 -23 29 0
28 -29 0
23 -29 0
c add_Tseitin_AND 30=6&10
-6 -10 30 0
6 -30 0
10 -30 0
c add_Tseitin_OR2 27=29|30
29 30 -27 0
-29 27 0
-30 27 0
c generate_const(val=4, width=4). var_no=[31..34]
-31 0
-32 0
33 0
-34 0
c generate_EQ for two bitvectors, v1=[11...14], v2=[31...34]
c generate_BVXOR v1=[11...14] v2=[31...34]
c add_Tseitin_XOR 35=11^31
-11 -31 -35 0
11 31 -35 0
11 -31 35 0
-11 31 35 0
c add_Tseitin_XOR 36=12^32
-12 -32 -36 0
12 32 -36 0
12 -32 36 0
-12 32 36 0
c add_Tseitin_XOR 37=13^33
-13 -33 -37 0
13 33 -37 0
13 -33 37 0
-13 33 37 0
c add_Tseitin_XOR 38=14^34
-14 -34 -38 0
14 34 -38 0
14 -34 38 0
-14 34 38 0
c generate_OR_list(var=35, width=4) var out=39
c add_Tseitin_OR_list(var=35, width=4, var_out=39)
35 36 37 38 -39 0
-35 39 0
-36 39 0
-37 39 0
-38 39 0
c generate_NOT id=internal!8 var=39, out id=internal!9out var=40
-40 -39 0
40 39 0
c create_assert() id=internal!9 var=40
40 0
```

Filter out comments:

```
c always false
c always true
c generate_adder
c add_FA inputs=3, 7, cin=1, s=11, cout=15
c add_Tseitin_XOR 16=3^7
c add_Tseitin_XOR 11=16^1
c add_Tseitin_AND 17=16&1
c add_Tseitin_AND 18=3&7
c add_Tseitin_OR2 15=17|18
c add_FA inputs=4, 8, cin=15, s=12, cout=19
c add_Tseitin_XOR 20=4^8
c add_Tseitin_XOR 12=20^15
c add_Tseitin_AND 21=20&15
c add_Tseitin_AND 22=4&8
c add_Tseitin_OR2 19=21|22
c add_FA inputs=5, 9, cin=19, s=13, cout=23
c add_Tseitin_XOR 24=5^9
c add_Tseitin_XOR 13=24^19
c add_Tseitin_AND 25=24&19
c add_Tseitin_AND 26=5&9
c add_Tseitin_OR2 23=25|26
c add_FA inputs=6, 10, cin=23, s=14, cout=27
c add_Tseitin_XOR 28=6^10
c add_Tseitin_XOR 14=28^23
c add_Tseitin_AND 29=28&23
c add_Tseitin_AND 30=6&10
c add_Tseitin_OR2 27=29|30
c generate_const(val=4, width=4). var_no=[31..34]
c generate_EQ for two bitvectors, v1=[11...14], v2=[31...34]
c generate_BVXOR v1=[11...14] v2=[31...34]
c add_Tseitin_XOR 35=11^31
c add_Tseitin_XOR 36=12^32
c add_Tseitin_XOR 37=13^33
c add_Tseitin_XOR 38=14^34
c generate_OR_list(var=35, width=4) var out=39
c add_Tseitin_OR_list(var=35, width=4, var_out=39)
c generate_NOT id=internal!8 var=39, out id=internal!9out var=40
c create_assert() id=internal!9 var=40
```

I make these functions add variable numbers to comments. And you can see how all the signals are routed inside each full-adder.

|generate_EQ()| function makes two bitvectors equal by XOR-ing two bitvectors. Resulting bitvector is then OR-ed, and result must be zero.

Again, this SAT instance is small enough to be handled by my simple SAT backtracking solver:

```
SAT
-1 2 -3 -4 -5 -6 -7 -8 9 -10 -11 -12 13 -14 -15 -16
-17 -18 -19 -20 -21 -22 -23 24 -25 -26 -27 -28 -29
-30 -31 -32 33 -34 -35 -36
-37 -38 -39 40 0
SAT
-1 2 -3 -4 -5 6 -7 -8 9 10 -11 -12 13 -14 -15 -16
-17 -18 -19 -20 -21 -22 -23 24 -25 -26 27 -28 -29
30 -31 -32 33 -34 -35 -36 -37
-38 -39 40 0

...

SAT
-1 2 3 4 5 -6 7 -8 9 10 -11 -12 13 -14 15 -16 -17
18 19 20 21 -22 23 -24 -25 26 27 28 29 -30 -31 -32
33 -34 -35 -36 -37 -38 -39 40 0
SAT
-1 2 3 4 5 6 7 -8 9 -10 -11 -12 13 -14 15 -16 -17
18 19 20 21 -22 23 -24 -25 26 27 28 29 -30 -31 -32
33 -34 -35 -36 -37 -38 -39 40 0
UNSAT
solutions= 16
```

### 23.3.2 Combinatorial optimization

This is minimize/maximize commands in SMT-LIB. See simple example on GCD: [14.4.1](015%20MaxSAT-MaxSMT.md#section-14.4.1).

It was surprisingly easy to add support of it to MK85. First, we take MaxSAT/WBO solver Open-WBO^5. It supports both hard and soft clauses. Hard are clauses which are *must* be satisfied. Soft are *should* be satisfied, but they are also weighted. The task of MaxSAT solver is to find such an assignment for variables, so the sum of weights of soft clauses would be *maximized*. This is GCD example rewritten to SMT-LIB format:

<https://smt.st/current_tree/GCD_BV2.smt> We are going to find such an assignment, for which GCD variable will be as big as possible (that would not break *hard* constraints, of course).

Whenever my MK85 encounters *minimize/maximize* command, the following function is called:

```c
void create_min_max (struct expr* e, bool min_max)
{
    ...

    struct SMT_var* v=generate(e);

    // if "minimize", negate input value:
    if (min_max==false)
        v=generate_BVNEG(v);

    assert (v->type==TY_BITVEC);
    add_comment ("%s(min_max=%d) id=%s var=%d", __FUNCTION__, min_max, v->id, v->SAT_var);

    // maximize always. if we need to minimize, $v$ is negatedat this point:
    for (int i=0; i<v->width; i++)
        add_soft_clause1(/* weight */ 1<<i, v->SAT_var+i);

    ...
};
```

( <https://smt.st/MK85> ) Lowest bit of variable to maximize receives weight 1. Second bit receives weight 2. Then 4, 8, 16, etc. Hence, MaxSAT solver, in order to maximize weights of soft clauses, would maximize the binary variable as well!

What is in the WCNF file for the GCD example?

```
...
```

^5<http://sat.inesc-id.pt/open-wbo/>

```
c create_min_max(min_max=1) id=GCD var=51
1 51 0
2 52 0
4 53 0
8 54 0
16 55 0
32 56 0
64 57 0
128 58 0
256 59 0
512 60 0
1024 61 0
2048 62 0
4096 63 0
8192 64 0
16384 65 0
32768 66 0
```

Weights from 1 to 32768 to be assigned to specific bits of GCD variable. Minimization works just as the same, but the input value is negated. Now some practical examples MK85 can already solve: Assignment problem: [14.5](015%20MaxSAT-MaxSMT.md#section-14.5), Finding minimum of function: [14.9](015%20MaxSAT-MaxSMT.md#section-14.9), Minimizing cost[10.1](011%20Knapsack%20problems.md#section-10.1).

### 23.3.3 Making (almost) barrel shifter in my toy-level SMT solver

…so the functions `bvshl` and `bvlshr` (logical shift right) would be supported.

We will simulate barrel shifter, a device which can shift a value by several bits in one cycle.

![Figure 23.1](media/sat-smt-by-example-p625-121-152.png)
*Figure 23.1:* A nice illustration of barrel shifter

See also: <https://en.wikipedia.org/wiki/Barrel_shifter> So we have a pack of multiplexers. A tier of them for each bit in cnt variable (number of bits to shift).

First, I define functions which do *rewiring* rather than shifting, it’s just another name. Part of input is *connected* to output bits, other bits are fixed to zero:

```c
// "cnt" is not a SMT variable!
struct SMT_var* generate_shift_left(struct SMT_var* X, unsigned int cnt)
{
    int w=X->width;

    struct SMT_var* rt=create_internal_variable("shifted_left", TY_BITVEC, w);

    fix_BV_to_zero(rt->SAT_var, cnt);

    add_Tseitin_EQ_bitvecs(w-cnt, rt->SAT_var+cnt, X->SAT_var);

    return rt;
};

// cnt is not a SMT variable!
struct SMT_var* generate_shift_right(struct SMT_var* X, unsigned int cnt)
{
    ... likewise
};
```

It can be said, the |cnt| variable would be set during SAT instance creation, but it cannot be changed during solving.

Now let’s create a *real* shifter. Now for 8-bit left shifter, I’m generating the following (long) expression:

```
X=ITE(cnt&1, X<<1, X)
X=ITE((cnt>>1)&1, X<<2, X)
X=ITE((cnt>>2)&1, X<<4, X)
```

I.e., if a specific bit is set in |cnt|, shift X by that number of bits, or do nothing otherwise. `ITE()` is a if-then-else gate, works for bitvectors as well. Glueing all this together:

<https://smt.st/current_tree/solvers/MK85/2.c> Now the puzzle. `a>>b` must be equal to `0x12345678`, while several bits in a must be reset, like `(a&0xf1110100)==0`. Find a, b:

```lisp
(declare-fun a () (_ BitVec 32))
(declare-fun b () (_ BitVec 32))

(assert (= (bvand a #xf1110100) #x00000000))

(assert (= (bvshl a b) #x12345678))

(check-sat)
(get-model)
```

The solution:

```lisp
sat
(model
        (define-fun a () (_ BitVec 32) (_ bv38177487 32)) ; 0x2468acf
        (define-fun b () (_ BitVec 32) (_ bv3 32)) ; 0x3
)
```

### 23.3.4 A poor man’s MaxSMT

First, what is incremental SAT? When a SAT-solver is *warmed up*, and you want only to alter list of clauses slightly by adding one, why to reset it? In my toy SMT solver, I use incremental SAT for model counting, or getting all models: see the [picosat_get_all_models()](https://smt.st/MK85) function.

Also, many SAT solvers supports *assumptions*. That is you supply a list of clauses + *temporary* clauses that will be dropped each time.

Now a digression: this is my own binary search implementation:

<https://smt.st/current_tree/solvers/MK85/MaxSMT/binsearch.c> You wouldn’t use it, but I wrote it because it’s fits so nicely on SAT. To solve an optimization problem, you want to find some *optimum* variable, that is minimized or maximized. Like in my implementation of binary search in MK85, I can try bit by bit, but these are added as assumptions.

<https://smt.st/current_tree/solvers/MK85/MaxSMT/1.c> For the popsicle problem ([10.1](011%20Knapsack%20problems.md#section-10.1)):

```
idx=15 trying true
got UNSAT
idx=15 trying false
got SAT
idx=14 trying true
got UNSAT
idx=14 trying false
got SAT
idx=13 trying true
got UNSAT
idx=13 trying false
got SAT
idx=12 trying true
got UNSAT
idx=12 trying false
got SAT
idx=11 trying true
got UNSAT
idx=11 trying false
got SAT
idx=10 trying true
got UNSAT
idx=10 trying false
got SAT
idx=9 trying true
got UNSAT
idx=9 trying false
got SAT
idx=8 trying true
got UNSAT
idx=8 trying false
got SAT
idx=7 trying true
got UNSAT
idx=7 trying false
got SAT
idx=6 trying true
got UNSAT
idx=6 trying false
got SAT
idx=5 trying true
got UNSAT
idx=5 trying false
got SAT
idx=4 trying true
got UNSAT
idx=4 trying false
got SAT
idx=3 trying true
got SAT
idx=2 trying true
got SAT
idx=1 trying true
got UNSAT
idx=1 trying false
got SAT
idx=0 trying true
got SAT
...
run_poor_mans_MaxSMT() begin -> true, val=13
```

It works slower than if using Open-WBO, but sometimes even faster than Z3!

This is as well: [14.9](015%20MaxSAT-MaxSMT.md#section-14.9).

And this is close to LEXSAT, see exercise and solution from the TAOCP, section 7.2.2.2:

![Figure 23.2](media/sat-smt-by-example-p628-333-120.png)
*Figure 23.2:* The exercise

![Figure 23.3](media/sat-smt-by-example-p628-409-120.png)
*Figure 23.3:* The solution

[^1]: Davis–Putnam–Logemann–Loveland
[^2]: <https://smt.st/current_tree/solvers/backtrack/POPCNT4.cnf>
[^3]: <https://smt.st/current_tree/solvers/SAT_WL/sat0w.pdf>
