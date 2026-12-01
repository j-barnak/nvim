# Equations

## 3.1 SMT-solver as a calculator

It’s important to know that SMT-solver, like almost any PL, can be used as a generic calculator.

*Listing 3.1:* Using Z3Py API

```python
#!/usr/bin/env python3

from z3 import *

s=Solver()
x,y,z=Ints('x y z')
s.add(x==2)
s.add(y==3)
s.add(z==x+y)
print (s.check())
print (s.model())
```

*Listing 3.2:* The result

```
sat
[z = 5, y = 3, x = 2]
```

Or in SMT-LIB 2.0 form:

```lisp
(declare-fun x () (_ BitVec 16))
(declare-fun y () (_ BitVec 16))
(declare-fun z () (_ BitVec 16))

(assert (= x (_ bv2 16)))
(assert (= y (_ bv3 16)))

(assert (= z (bvadd x y)))

(check-sat)
(get-model)
```

*Listing 3.3:* The result

```lisp
 % z3 -smt2 2.smt

sat
(model
  (define-fun z () (_ BitVec 16)
    #x0005)
  (define-fun y () (_ BitVec 16)
    #x0003)
  (define-fun x () (_ BitVec 16)
    #x0002)
)
```

Think about it as about electronic circuit – you can build an adder out from full-adders and logic gates. (We will do this soon: [23.3.1](024%20Toy-level%20solvers.md#section-23.3.1).) Then you turn on your circuit and get the result at the adder’s output.

Now the *inverse calculator*. Can we solve the equation like x + 3 = 17?

```lisp
(declare-fun x () (_ BitVec 16))

(assert (= (bvadd x (_ bv3 16)) (_ bv17 16)))

(check-sat)
(get-model)
```

*Listing 3.4:* The result

```lisp
 % z3 -smt2 3.smt > 3.txt

sat
(model
  (define-fun x () (_ BitVec 16)
    #x000e)
)
```

(0xe is 14.)

## 3.2 Solving XKCD 287

![Figure 3.1](media/sat-smt-by-example-p049-157-120.jpg)
*Figure 3.1:* xkcd #287

( <https://www.xkcd.com/287/> )

The problem is to solve the following equation: 2.15a+2.75b+3.35c+3.55d+ 4.20e + 5.80f == 15.05, where a..f are integers. So this is a linear diophantine equation.

```python
#!/usr/bin/python3

from MK85 import *

s=MK85()
a=s.BitVec("a", 16)
b=s.BitVec("b", 16)
c=s.BitVec("c", 16)
d=s.BitVec("d", 16)
e=s.BitVec("e", 16)
f=s.BitVec("f", 16)

s.add(a<=10)
s.add(b<=10)
s.add(c<=10)
s.add(d<=10)
s.add(e<=10)
s.add(f<=10)

s.add(a*215 + b*275 + c*335 + d*355 + e*420 + f*580 ==
```

 `1505`)

```python
while s.check():
    m=s.model()
    print (m)
    # block current solution and solve again:
    s.add(expr.Not(And(a==m["a"], b==m["b"], c==m["c"], d==m["d"], e==m["e"], f==m["f"])))
```

( The source code: <https://smt.st/current_tree/equations/xkcd287/xkcd287_MK85.py> )

There are just 2 solutions:

```
{'a': 7, 'c': 0, 'b': 0, 'e': 0, 'd': 0, 'f': 0}
{'a': 1, 'c': 0, 'b': 0, 'e': 0, 'd': 2, 'f': 1}
```

Wolfram Mathematica can solve the equation as well:

*Listing 3.5:* Wolfram Mathematica

```
In[]:= FindInstance[2.15 a + 2.75 b + 3.35 c + 3.55 d + 4.20 e+ 5.80 f == 15.05 &&
    a >= 0 && b >= 0 && c >= 0 && d >= 0  && e >= 0 && f >= 0,
    {a, b, c, d, e, f}, Integers, 1000]

Out[]= {{a -> 1, b -> 0, c -> 0, d -> 2, e -> 0, f -> 1},
    {a -> 7, b -> 0, c -> 0, d -> 0, e -> 0, f -> 0}}
```

1000 means “find at most 1000 solutions”, but only 2 are found. See also: <http://reference.wolfram.com/language/ref/FindInstance.html>.

Other ways to solve it: <https://stackoverflow.com/questions/141779/solving-the-np-complete-problem-in-xkcd>, <http://www.explainxkcd.com/wiki/index.php/287:_NP-Complete>.

The solution using Z3: <https://smt.st/current_tree/equations/xkcd287/xkcd287_Z3.py> )

### 3.2.1 Exporting the expression in SMT-LIB 2.x format

Add this:

```
--- xkcd287_Z3.py   2021-02-12 05:12:53.685491965 +0200
+++ xkcd287_Z3_sexpr.py 2021-07-14 02:17:55.920663814
```

 `+0300`

```
@@ -6,6 +6,8 @@
 s = Solver()
 s.add(215*a + 275*b + 335*c + 355*d + 420*e + 580*f ==1505, a>=0, b>=0, c>=0, d>=0, e>=0, f>=0)

+print(s.sexpr())
+
 results=[]

 # enumerate all possible solutions:
```

You’ll get:

```lisp
(declare-fun f () Int)
(declare-fun e () Int)
(declare-fun d () Int)
(declare-fun c () Int)
(declare-fun b () Int)
(declare-fun a () Int)
(assert (= (+ (* 215 a) (* 275 b) (* 335 c) (* 355 d) (*420 e) (* 580 f)) 1505))
(assert (>= a 0))
(assert (>= b 0))
(assert (>= c 0))
(assert (>= d 0))
(assert (>= e 0))
(assert (>= f 0))

[f = 0, b = 0, a = 7, c = 0, d = 0, e = 0]
[f = 1, b = 0, a = 1, c = 0, d = 2, e = 0]
results total= 2
```

That SMT-LIB 2.x code can be feed to another SMT solver, to check its speed, for example...

### 3.2.2 XKCD 287 in SMT-LIB 2.x format

Unlike integer type used before, this one uses bit vector:

```lisp
; tested using MK85
; would work for Z3 if you uncomment "check-sat" and "get-model" and comment "get-all models"

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun a () (_ BitVec 16))
(declare-fun b () (_ BitVec 16))
(declare-fun c () (_ BitVec 16))
(declare-fun d () (_ BitVec 16))
(declare-fun e () (_ BitVec 16))
(declare-fun f () (_ BitVec 16))

(assert (bvult a #x0010))
(assert (bvult b #x0010))
(assert (bvult c #x0010))
(assert (bvult d #x0010))
(assert (bvult e #x0010))
(assert (bvult f #x0010))

(assert
    (=
        (bvadd
            (bvmul (_ bv215 16) a)
            (bvmul (_ bv275 16) b)
            (bvmul (_ bv335 16) c)
            (bvmul (_ bv355 16) d)
            (bvmul (_ bv420 16) e)
            (bvmul (_ bv580 16) f)
        )
        (_ bv1505 16)
    )
)

;(check-sat)
;(get-model)
(get-all-models)

; correct answer:

;(model
;        (define-fun a () (_ BitVec 16) (_ bv7 16)) ; 0x7
;        (define-fun b () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun c () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun d () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun e () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun f () (_ BitVec 16) (_ bv0 16)) ; 0x0
;)
;(model
;        (define-fun a () (_ BitVec 16) (_ bv1 16)) ; 0x1
;        (define-fun b () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun c () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun d () (_ BitVec 16) (_ bv2 16)) ; 0x2
;        (define-fun e () (_ BitVec 16) (_ bv0 16)) ; 0x0
;        (define-fun f () (_ BitVec 16) (_ bv1 16)) ; 0x1
;)
;Model count: 2
```

### 3.2.3 Other solutions

Some other solutions, including the one using Prolog: <https://stackoverflow.com/q/141779>.

### 3.2.4 A real life story

This happened in the middle of the night in Kiev, maybe in the second half of 2010s, in a local mall, that open around clock.

A pack of drunk youngsters heap up all sorts of groceries, beer cans, snacks before clerk and gave her a banknote of 100 Ukrainian hryvnias, asking to pick anything from that heap that they could buy with exactly this banknote, without change. They say that this banknote is all they have.

Surely, they couldn’t realize how hard this problem is, as well as clerk, so they couldn’t solve it without change...

## 3.3 Wood workshop, linear programming and Leonid Kantorovich

Let’s say, you work for a wood workshop. You have a supply of rectangular wood workpieces, 6*13 inches, or meters, or whatever unit you use:

A workpiece (6*13 inches):

*Figure 3.2:* A 6*13 workpiece

You want to produce 800 rectangles of 4\*5 size and 400 rectangles of 2\*3 size:

- (a) Output A (4\*5, we want 800 of these) (b) Output B (2\*3, we want 400 of these)

*Figure 3.3:* Rectangles we want

To cut a piece as A/B rectangles, you can cut a 6\*13 workpiece in 4 ways. Or, to put it in another way, you can place A/B rectangles on 6\*13 rectangle in 4 ways:

![Figure](media/sat-smt-by-example-p053-506-123.png)

(a) Cut A (Output A: 3, Output B: 1) (b) Cut B (Output A: 2, Output B: 6)

![Figure](media/sat-smt-by-example-p053-601-123.png)

(c) Cut C (Output A: 1, Output B: 9) (d) Cut D (Output A: 0, Output B: 13)

*Figure 3.4:* Four ways of cutting the workpiece

Now the problem. Which cuts are most efficient? You want to consume as little workpieces as possible.

This is optimization problem and I can solve it with Z3:

```python
#!/usr/bin/env python3

from z3 import *

s=Optimize()

workpieces_total=Int('workpieces_total')
cut_A, cut_B, cut_C, cut_D=Ints('cut_A cut_B cut_C cut_D
```

 `'`)

```python
out_A, out_B=Ints('out_A out_B')

s.add(workpieces_total==cut_A+cut_B+cut_C+cut_D)

s.add(cut_A>=0)
s.add(cut_B>=0)
s.add(cut_C>=0)
s.add(cut_D>=0)

s.add(out_A==cut_A*3 + cut_B*2 + cut_C*1)
s.add(out_B==cut_A*1 + cut_B*6 + cut_C*9 + cut_D*13)

s.add(out_A==800)
s.add(out_B==400)

s.minimize(workpieces_total)

print (s.check())
print (s.model())

sat
[cut_B = 25,
 cut_D = 0,
 cut_A = 250,
 out_B = 400,
 out_A = 800,
 workpieces_total = 275,
 cut_C = 0]
```

So you want to cut 250 workpieces in A’s way and 25 pieces in B’s way, this is the most optimal way.

Also, the problem is small enough to be solved by my toy bit-blaster MK85, (thanks to the Open-WBO MaxSAT solver):

```lisp
(declare-fun workpieces_total () (_ BitVec 16))
(declare-fun cut_A () (_ BitVec 16))
(declare-fun cut_B () (_ BitVec 16))
(declare-fun cut_C () (_ BitVec 16))
(declare-fun cut_D () (_ BitVec 16))
(declare-fun out_A () (_ BitVec 16))
(declare-fun out_B () (_ BitVec 16))

(assert (bvuge cut_A (_ bv0 16)))
(assert (bvuge cut_B (_ bv0 16)))
(assert (bvuge cut_C (_ bv0 16)))
(assert (bvuge cut_D (_ bv0 16)))

(assert (bvuge out_A (_ bv800 16)))
(assert (bvuge out_B (_ bv400 16)))

(assert (= workpieces_total (bvadd cut_A cut_B cut_Ccut_D)))

(assert (= out_A (bvadd
        (bvmul_no_overflow cut_A (_ bv3 16))
        (bvmul_no_overflow cut_B (_ bv2 16))
        cut_C
        )
    )
)

(assert (= out_B (bvadd
        cut_A
        (bvmul_no_overflow cut_B (_ bv6 16))
        (bvmul_no_overflow cut_C (_ bv9 16))
        (bvmul_no_overflow cut_D (_ bv13 16))
        )
    )
)

(minimize workpieces_total)

(check-sat)
(get-model)
```

*Listing 3.6:* The result

```lisp
sat
(model
    (define-fun cut_A () (_ BitVec 16) (_ bv250 16)) ; 0xfa
    (define-fun cut_B () (_ BitVec 16) (_ bv25 16)) ; 0x19
    (define-fun cut_C () (_ BitVec 16) (_ bv0 16)) ; 0x0
    (define-fun cut_D () (_ BitVec 16) (_ bv0 16)) ; 0x0
    (define-fun out_A () (_ BitVec 16) (_ bv800 16)) ; 0x320
    (define-fun out_B () (_ BitVec 16) (_ bv400 16)) ; 0x190
    (define-fun workpieces_total () (_ BitVec 16) (_ bv275 16)) ; 0x113
)
```

The task I solved I’ve found in Leonid Kantorovich’s book ”The Best Uses of Economic Resources” (1959). And these are 5 pages with the task and solution ^1 (in Russian).

Leonid Kantorovich was indeed consulting plywood factory in 1939 about optimal use of materials. And this is how linear programming (LP) and ILP[^2] has emerged.

See also: <https://en.wikipedia.org/wiki/Guillotine_cutting#Finding_an_optimal_cutting-pattern>.

## 3.4 Puzzle with animals

![Figure 3.5](media/sat-smt-by-example-p056-271-138.jpg)
*Figure 3.5:* Found this elsewhere

This puzzle[^3] can be solved easily, even with my toy MK85 solver:

```
; https://www.bhavinionline.com/2014/10/whatsapp-picture-puzzle-find-weight-rabbit-cat-dog/
```

^1<https://smt.st/current_tree/equations/kantorovich/from_book>

```lisp
(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun dog () (_ BitVec 16))
(declare-fun cat () (_ BitVec 16))
(declare-fun rabbit () (_ BitVec 16))

(assert (= (bvadd rabbit cat) (_ bv10 16)))
(assert (= (bvadd dog rabbit) (_ bv20 16)))
(assert (= (bvadd dog cat) (_ bv24 16)))

(check-sat)
(get-model)
;(get-all-models)

sat
(model
    (define-fun cat () (_ BitVec 16) (_ bv7 16)) ; 0x7
    (define-fun dog () (_ BitVec 16) (_ bv17 16)) ; 0x11
    (define-fun rabbit () (_ BitVec 16) (_ bv3 16)) ; 0
```

 `x3`

```
)
```

However, one can argue that problem like that can be easily solved with bruteforce.

## 3.5 Subset sum

In computer science, the subset sum problem is an important problem in complexity theory and cryptography. The problem is this: given a set (or multiset) of integers, is there a non-empty subset whose sum is zero? For example, given the set {−7, −3, −2, 5, 8}, the answer is yes because the subset {−3, −2, 5} sums to zero.

( <https://en.wikipedia.org/wiki/Subset_sum_problem> )

It’s expressible easily as 0-1 ILP problem:

```python
from z3 import *
set=[-7, -3, -2, 5, 8]
set_len=len(set)
vars=[Int('vars_%d' % i) for i in range(set_len)]
s=Solver()
rt=[]

for i in range(set_len):
    rt.append(vars[i]*set[i])
    s.add(Or(vars[i]==0, vars[i]==1)) # like bools

# rt here is [vars_0*-7, vars_1*-3, vars_2*-2, vars_3*5, vars_4*8]

s.add(sum(rt)==0)
s.add(sum(vars)>=1) # subset must not be empty

if s.check()==False:
    print "unsat"
    exit(0)

m=s.model()

for i in range(set_len):
    if m[vars[i]].as_long()==1:
        print set[i],
print ""
```

*Listing 3.7:* The result

```
-3 -2 5
```

## 3.6 Art of problem solving: 2017 AMC 12A Problems/Problem 2

<http://artofproblemsolving.com/wiki/index.php?title=2017_AMC_12A_Problems/Problem_2>:

The sum of two nonzero real numbers is 4 times their product. What is the sum of the reciprocals of the two numbers?

We’re going to solve this over real numbers:

```python
from z3 import *

x, y = Reals('x y')

s=Solver()

s.add(x>0)
s.add(y>0)
s.add(x+y == 4*x*y)

print s.check()
m=s.model()
print "the model:"
print m
print "the answer:", m.evaluate (1/x + 1/y)
```

Instead of pulling values from the model and then compute the final result

```text
on Python’s side, we can evaluate an expression ( 1 y) inside the model we’ve
                                           x + 1
```

got:

```
sat
the model:
[x = 1, y = 1/3]
the answer: 4
```

## 3.7 Yet another explanation of modulo inverse using SMT-solvers

Untitled collection of math notes^(4)has a part about modulo arithmetics and modulo inverse.

By which constant we must multiply a random number, so that the result would be as if we divided them by 3?

```python
from z3 import *

m=BitVec('m', 32)

s=Solver()

# wouldn't work for 10, etc
divisor=3

# random constant, must be divisible by divisor:
const=(0x1234567*divisor)

s.add(const*m == const/divisor)

print s.check()
print "%x" % s.model()[m].as_long()
```

The magic number is:

```
sat
aaaaaaab
```

^4<https://xn--mxacd.xn--qxam/math-prog.pdf>

Indeed, this is modulo inverse of 3 modulo 2^32: <https://www.wolframalpha.com/input/?i=PowerMod%5B3,-1,2%5E32%5D>.

Let’s check using [my calculator](https://yurichev.com/progcalc/):

```
[3] 123456*0xaaaaaaab
[3] (unsigned) 353492988371136 0x141800000a0c0 0b1010000011000000000000000000000001010000011000000
[4] 123456/3
[4] (unsigned) 41152 0xa0c0 0b1010000011000000
```

The problem is simple enough to be solved using MK85:

```lisp
; find modulo inverse
; checked with Z3 and MK85
(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun m () (_ BitVec 16))
(declare-fun a () (_ BitVec 16))
(declare-fun b () (_ BitVec 16))

(assert (= a (bvudiv #x1236 #x0003)))
(assert (= b (bvmul #x1236 m)))

(assert (= a b))

; without this constraint,
; two results would be generated
; (with MSB=1 and MSB=0),
; but we need only one indeed,
; MSB of m has no effect of multiplication here
; and SMT-solver offers two solutions
(assert (= (bvand m #x8000) #x0000))

(check-sat)
(get-model)
;(get-all-models)

sat
(model
    (define-fun m () (_ BitVec 16) (_ bv10923 16)) ; 0x2aab
    (define-fun a () (_ BitVec 16) (_ bv1554 16)) ; 0x612
    (define-fun b () (_ BitVec 16) (_ bv1554 16)) ; 0x612
)
```

However, it wouldn’t work for 10, because there are no modulo inverse of 10 modulo 2^32, SMT solver would give ”unsat”.

## 3.8 School-level equation: KLEE

Let’s revisit school-level system of equations from ([2.2.2](003%20Basics.md#section-2.2.2)).

We will force KLEE to find a path, where all the constraints are satisfied: <https://smt.st/current_tree/equations/KLEE_eq/klee_eq1.c>

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ klee_eq1.c

...

% time klee --libc=uclibc --optimize --use-query-log=solver:smt2 klee_eq1.bc
KLEE: done: total instructions = 11794
KLEE: done: completed paths = 2
KLEE: done: partially completed paths = 1
KLEE: done: generated tests = 3
```

Let’s find out, where `klee_assert()` has been triggered:

```
% ls klee-last/*err
klee-last/test000001.external.err

% ktest-tool klee-last/test000001.ktest | grep uint
object 0: uint: 5
object 1: uint: 2
object 2: uint: 1
```

This is indeed correct solution to the system of equations.

But 3 tests generated. What are others? Others are *partial* solutions, which leads to one of *return* statements. See explanation: [8.2.2](009%20Recreational%20mathematics%20and%20puzzles.md#section-8.2.2).

KLEE has *intrinsic* `klee_assume()` which tells KLEE to cut path if some constraint is not satisfied. So we can rewrite our example in such cleaner way:

```c
#include <assert.h>
#include "klee.h"

int main()
{
    int circle, square, triangle;

    klee_make_symbolic(&circle, sizeof circle, "circle");
    klee_make_symbolic(&square, sizeof square, "square");
    klee_make_symbolic(&triangle, sizeof triangle, "triangle")
```

 `;`

```c
    klee_assume (circle+circle==10);
    klee_assume (circle*square+square==12);
    klee_assume (circle*square-triangle*circle==circle);

    // all constraints should be satisfied at this point
    // force KLEE to produce .err file:
    assert(0);
};
```

Interestingly, we can dump SMT-LIB 2 file here and see its contents:

```lisp
% time klee --libc=uclibc --optimize \

        --use-query-log=solver:smt2 klee_eq2.bc


KLEE: done: total instructions = 11652

KLEE: done: completed paths = 0

KLEE: done: partially completed paths = 1

KLEE: done: generated tests = 1


; Query 0 -- Type: InitialValues, Instructions: 11628
(set-option :produce-models true)
(set-logic QF_AUFBV )
(declare-fun circle () (Array (_ BitVec 32) (_ BitVec 8) ) )
(assert (=  (_ bv5 32) (concat  (select  circle (_ bv3 32) ) (concat  (select  circle (_ bv2 32) ) (concat  (select  circle (_ bv1 32) ) (select  circle (_ bv0 32) ) ) ) ) ) )
(check-sat)
(get-value ( (select circle (_ bv0 32) ) ) )
(get-value ( (select circle (_ bv1 32) ) ) )
(get-value ( (select circle (_ bv2 32) ) ) )
(get-value ( (select circle (_ bv3 32) ) ) )
(exit)
;   OK -- Elapsed: 2.367557e-03s
;   Solvable: true
;     circle = [5,0,0,0]

; Query 1 -- Type: InitialValues, Instructions: 11638
(set-option :produce-models true)
(set-logic QF_AUFBV )
(declare-fun square () (Array (_ BitVec 32) (_ BitVec 8) ) )
(assert (let ( (?B1 (concat  (select  square (_ bv3 32) ) (concat  (select  square (_ bv2 32) ) (concat  (selectsquare (_ bv1 32) ) (select  square (_ bv0 32) ) ) ) ) ) ) (=  (_ bv12 32) (bvadd  (bvmul  (_ bv5 32) ?B1 ) ?B1 ) ) ) )
(check-sat)
(get-value ( (select square (_ bv0 32) ) ) )
(get-value ( (select square (_ bv1 32) ) ) )
(get-value ( (select square (_ bv2 32) ) ) )
(get-value ( (select square (_ bv3 32) ) ) )
(exit)
;   OK -- Elapsed: 3.219298e-02s
;   Solvable: true
;     square = [2,0,0,0]

; Query 2 -- Type: InitialValues, Instructions: 11651
(set-option :produce-models true)
(set-logic QF_AUFBV )
(declare-fun square () (Array (_ BitVec 32) (_ BitVec 8) ) )
(declare-fun triangle () (Array (_ BitVec 32) (_ BitVec 8) ) )
(assert (let ( (?B1 (concat  (select  square (_ bv3 32) ) (concat  (select  square (_ bv2 32) ) (concat  (selectsquare (_ bv1 32) ) (select  square (_ bv0 32) ) ) ) ) ) ) (and  (=  (_ bv5 32) (bvmul  (_ bv5 32) (bvsub  ?B1 (concat  (select  triangle (_ bv3 32) ) (concat  (select  triangle (_ bv2 32) ) (concat  (select  triangle (_ bv1 32) ) (select  triangle (_ bv0 32) ) ) ) ) ) ) ) (=  (_ bv12 32) (bvadd  (bvmul(_ bv5 32) ?B1 ) ?B1 ) ) ) ) )
(check-sat)
(get-value ( (select square (_ bv0 32) ) ) )
(get-value ( (select square (_ bv1 32) ) ) )
(get-value ( (select square (_ bv2 32) ) ) )
(get-value ( (select square (_ bv3 32) ) ) )
(get-value ( (select triangle (_ bv0 32) ) ) )
(get-value ( (select triangle (_ bv1 32) ) ) )
(get-value ( (select triangle (_ bv2 32) ) ) )
(get-value ( (select triangle (_ bv3 32) ) ) )
(exit)
;   OK -- Elapsed: 1.125595e-02s
;   Solvable: true
;     square = [2,0,0,0]
;     triangle = [1,0,0,0]
```

There are 3 queries, each for each path. I can try them all separately.

*Listing 3.8:* First query

```
 % z3 1.smt2
sat
(((select circle (_ bv0 32) ) #x05))
(((select circle (_ bv1 32) ) #x00))
(((select circle (_ bv2 32) ) #x00))
(((select circle (_ bv3 32) ) #x00))
```

*Listing 3.9:* Second query

```
 % z3 2.smt2
sat
(((select square (_ bv0 32) ) #x02))
(((select square (_ bv1 32) ) #x00))
(((select square (_ bv2 32) ) #x00))
(((select square (_ bv3 32) ) #x00))
```

*Listing 3.10:* Third query

```
% z3 3.smt2
sat
(((select square (_ bv0 32) ) #x02))
(((select square (_ bv1 32) ) #x00))
(((select square (_ bv2 32) ) #x00))
(((select square (_ bv3 32) ) #x00))
(((select triangle (_ bv0 32) ) #x01))
(((select triangle (_ bv1 32) ) #x00))
(((select triangle (_ bv2 32) ) #x00))
(((select triangle (_ bv3 32) ) #x00))
```

Aha, here the solution in surfacing gradually. First, KLEE determines the correct value for ’circle’, then for ’square’, then for ’triangle’. Each 32-bit variable of *integer* type is represented by 4-bytes tuple. Maybe there is some reason for this.

## 3.9 School-level equation: CBMC

Doing this again with CBMC:

```c
#include <assert.h>

int main()
{
    int circle, square, triangle;

    if (circle+circle!=10)
        return 0;
    if (circle*square+square!=12)
        return 0;
    if (circle*square-triangle*circle!=circle)
        return 0;

    // all constraints must be satisfied at this point
    assert(0);
    return 1;
};

% cbmc --trace --function main eq1.c
...
** Results:
eq1.c function main
[main.assertion.1] line 15 assertion 0: FAILURE

Trace for main.assertion.1:

State 21 file eq1.c function main line 5 thread 0
----------------------------------------------------
  circle=5 (00000000 00000000 00000000 00000101)

State 22 file eq1.c function main line 5 thread 0
----------------------------------------------------
  square=-2147483646 (10000000 00000000 0000000000000010)

State 23 file eq1.c function main line 5 thread 0
----------------------------------------------------
  triangle=-2147483647 (10000000 00000000 0000000000000001)
...
```

Ouch! This is correct solution, but for signed integers.

I can fix it:

```c
#include <assert.h>

int main()
{
    int circle, square, triangle;

    if (circle+circle!=10)
        return 0;
    if (circle*square+square!=12)
        return 0;
    if (circle*square-triangle*circle!=circle)
        return 0;
    if (circle<0)
        return 0;
    if (square<0)
        return 0;
    if (triangle<0)
        return 0;

    // all constraints must be satisfied at this point
    assert(0);
    return 1;
};
 % cbmc --trace --function main eq2.c

...

** Results:
eq2.c function main
[main.assertion.1] line 21 assertion 0: FAILURE

Trace for main.assertion.1:

State 21 file eq2.c function main line 5 thread 0
----------------------------------------------------
  circle=5 (00000000 00000000 00000000 00000101)

State 22 file eq2.c function main line 5 thread 0
----------------------------------------------------
  square=2 (00000000 00000000 00000000 00000010)

State 23 file eq2.c function main line 5 thread 0
----------------------------------------------------
  triangle=1 (00000000 00000000 00000000 00000001)

...
```

Or let’s just declare unsigned integers, this will also work:

```c
#include <assert.h>

int main()
{
    unsigned int circle, square, triangle;

    if (circle+circle!=10)
        return 0;
    if (circle*square+square!=12)
        return 0;
    if (circle*square-triangle*circle!=circle)
        return 0;

    // all constraints must be satisfied at this point
    assert(0);
};
```

CBMC can also export SMT-LIB 2 file:

```
% cbmc --trace --function main \
        --smt2 --outfile 1.smt eq3.c
```

The core of it is:

```lisp
; find_symbols
(declare-fun |main::1::circle!0@1#1| () (_ BitVec 32))
; set_to true
(assert (= |goto_symex::&92;guard#1| (not (= (bvadd |main::1::circle!0@1#1| |main::1::circle!0@1#1|) (_ bv10 32))
```

 `)`))

```lisp
; set_to true (equal)
(define-fun |main#return_value!0#1| () (_ BitVec 32) (_ bv0 32))

; find_symbols
(declare-fun |main::1::square!0@1#1| () (_ BitVec 32))
; set_to true
(assert (= |goto_symex::&92;guard#2| (not (= (bvadd (bvmul |main::1::circle!0@1#1| |main::1::square!0@1#1|) |main::1::square!0@1#1|) (_ bv12 32)))))

; set_to true (equal)
(define-fun |main#return_value!0#2| () (_ BitVec 32) (_ bv0 32))

; find_symbols
(declare-fun |main::1::triangle!0@1#1| () (_ BitVec 32))
; set_to true
(assert (= |goto_symex::&92;guard#3| (not (= (bvadd (bvmul |main::1::circle!0@1#1| |main::1::square!0@1#1|) (bvneg (bvmul |main::1::circle!0@1#1| |main::1::triangle!0@1#1|))) |main::1::circle!0@1#1|))))

; set_to true (equal)
(define-fun |main#return_value!0#3| () (_ BitVec 32) (_ bv0 32))

; convert
(define-fun |B9| () Bool (= |main::1::circle!0@1#1| |main::1::circle!0@1#1|))

; convert
(define-fun |B10| () Bool (= |main::1::square!0@1#1| |main::1::square!0@1#1|))

; convert
(define-fun |B11| () Bool (= |main::1::triangle!0@1#1| |main::1::triangle!0@1#1|))

; convert
(define-fun |B12| () Bool (= (bvadd |main::1::circle!0@1#1| |main::1::circle!0@1#1|) (_ bv10 32)))

; convert
(define-fun |B13| () Bool (= (bvadd (bvmul |main::1::circle!0@1#1| |main::1::square!0@1#1|) |main::1::square!0@1#1|) (_ bv12 32)))

; convert
(define-fun |B14| () Bool (= (bvadd (bvmul |main::1::circle!0@1#1| |main::1::square!0@1#1|) (bvneg (bvmul |main::1::circle!0@1#1| |main::1::triangle!0@1#1|))) |main::1::circle!0@1#1|))
```

(Full version: <https://smt.st/current_tree/equations/CBMC_eq/1.smt>.) I can run it separately in SMT solver:

```
...
((|main::1::circle!0@1#1| #x00000005))
((|main::1::square!0@1#1| #x00000002))
((|main::1::triangle!0@1#1| #x00000001))
```

This is the correct solution indeed.

## 3.10 Minesweeper

### 3.10.1 Cracking Minesweeper with SMT solver

For those who are not very good at playing Minesweeper (like me), it’s possible to predict bombs’ placement without touching debugger.

Here is a clicked somewhere and I see revealed empty cells and cells with known number of “neighbours”:

![Figure](media/sat-smt-by-example-p067-121-228.png)

What we have here, actually? Hidden cells, empty cells (where bombs are not present), and empty cells with numbers, which shows how many bombs are placed nearby.

The method

Unlike many other examples, where our goal is to find a solution, here we use the fact that an instance is unsolvable (unsat).

Here is what we can do: we will try to place a bomb to all possible hidden cells and ask Z3 SMT solver, if it can disprove the very fact that the bomb can be placed there.

Take a look at this fragment. ”?” mark is for hidden cell, ”.” is for empty cell, number is a number of neighbours.

|  |  |  |  |
|---|---|---|---|
|  | C1 | C2 | C3 |
| R1 | ? | ? | ? |
| R2 | ? | 3 | . |
| R3 | ? | 1 | . |

So there are 5 hidden cells. We will check each hidden cell by placing a bomb there. Let’s first pick top/left cell:

|  |  |  |  |
|---|---|---|---|
|  | C1 | C2 | C3 |
| R1 | * | ? | ? |
| R2 | ? | 3 | . |
| R3 | ? | 1 | . |

Then we will try to solve the following system of equations (*RrCc* is cell of row r and column c):

- R1C1=1 (because we placed bomb at R1C1)
- R2C1+R2C2+R2C3+R3C1+R3C2+R3C3=1 (because we have ”1” at R3C2)
- R1C1+R1C2+R1C3+R2C1+R2C2+R2C3+R3C1+R3C2+R3C3=3 (because we have ”3” at R2C2)
- R1C2+R1C3+R2C2+R2C3+R3C2+R3C3=0 (because we have ”.” at R2C3)
- R2C2+R2C3+R3C2+R3C3=0 (because we have ”.” at R3C3)

As it turns out, this system of equations is satisfiable, so there could be a bomb at this cell. But this information is not interesting to us, since we want to find cells we can freely click on. And we will try another one. And if the equation will be unsatisfiable, that would imply that a bomb cannot be there and we can click on it.

(This is so called “0-1 integer linear programming”, since unknown variables are limited to 0/1.)

The code

```python
#!/usr/bin/python3

known=[
"01?10001?",
"01?100011",
"011100000",
"000000000",
"111110011",
"????1001?",
"????3101?",
"?????211?",
"?????????"]

from z3 import *
import sys

WIDTH=len(known[0])
HEIGHT=len(known)

print ("WIDTH=", WIDTH, "HEIGHT=", HEIGHT)

def chk_bomb(row, col):

    s=Solver()

    cells=[[Int('r%d_c%d' % (r,c)) for c in range(WIDTH+2)] for r in range(HEIGHT+2)]

    # make border
    for c in range(WIDTH+2):
        s.add(cells[0][c]==0)
        s.add(cells[HEIGHT+1][c]==0)
    for r in range(HEIGHT+2):
        s.add(cells[r][0]==0)
        s.add(cells[r][WIDTH+1]==0)

    for r in range(1,HEIGHT+1):
        for c in range(1,WIDTH+1):
            # otherwise -1 is possible, etc:
            s.add(Or(cells[r][c]==0, cells[r][c]==1))

            t=known[r-1][c-1]
            if t in "012345678":
                s.add(cells[r][c]==0)
                # we need empty border so the following expression would be able to work for all possible cases:
                 expr=cells[r-1][c-1] + cells[r-1][c] + cells[r-1][c+1] + cells[r][c-1] + cells[r][c+1] + cells[r+1][c-1] + cells[r+1][c] + cells[r+1][c+1]==int(t)
                 if False:
                     print (expr)
                s.add(expr)

    # place bomb:
    s.add(cells[row][col]==1)

    if s.check()==unsat:
        print ("row=%d col=%d, unsat!" % (row, col))

# enumerate all hidden cells:
for r in range(1,HEIGHT+1):
    for c in range(1,WIDTH+1):
        if known[r-1][c-1]=="?":
            chk_bomb(r, c)
```

The code is almost self-explanatory. We need a border for the same reason, why Conway’s ”Game of Life” implementations also has a border (to make calculation function simpler). Whenever we know that the cell is free of bomb, we put zero there. Whenever we know number of neighbours, we add a constraint, again, just like in ”Game of Life”: number of neighbours must be equal to the number we have seen in the Minesweeper. Then we place bomb somewhere and check.

Based on map in the example, my script first tries to put a bomb at row=1 col=3 (first ”?”). And this system of equations being generated:

```
r0_c0 + r0_c1 + r0_c2 + r1_c0 + r1_c2 + r2_c0 + r2_c1 + r2_c2 == 0
r0_c1 + r0_c2 + r0_c3 + r1_c1 + r1_c3 + r2_c1 + r2_c2 + r2_c3 == 1
r0_c3 + r0_c4 + r0_c5 + r1_c3 + r1_c5 + r2_c3 + r2_c4 + r2_c5 == 1
r0_c4 + r0_c5 + r0_c6 + r1_c4 + r1_c6 + r2_c4 + r2_c5 + r2_c6 == 0
r0_c5 + r0_c6 + r0_c7 + r1_c5 + r1_c7 + r2_c5 + r2_c6 + r2_c7 == 0
r0_c6 + r0_c7 + r0_c8 + r1_c6 + r1_c8 + r2_c6 + r2_c7 + r2_c8 == 0
r0_c7 + r0_c8 + r0_c9 + r1_c7 + r1_c9 + r2_c7 + r2_c8 + r2_c9 == 1
r1_c0 + r1_c1 + r1_c2 + r2_c0 + r2_c2 + r3_c0 + r3_c1 + r3_c2 == 0
r1_c1 + r1_c2 + r1_c3 + r2_c1 + r2_c3 + r3_c1 + r3_c2 + r3_c3 == 1
r1_c3 + r1_c4 + r1_c5 + r2_c3 + r2_c5 + r3_c3 + r3_c4 + r3_c5 == 1
r1_c4 + r1_c5 + r1_c6 + r2_c4 + r2_c6 + r3_c4 + r3_c5 + r3_c6 == 0
r1_c5 + r1_c6 + r1_c7 + r2_c5 + r2_c7 + r3_c5 + r3_c6 + r3_c7 == 0
r1_c6 + r1_c7 + r1_c8 + r2_c6 + r2_c8 + r3_c6 + r3_c7 + r3_c8 == 0
r1_c7 + r1_c8 + r1_c9 + r2_c7 + r2_c9 + r3_c7 + r3_c8 + r3_c9 == 1
r1_c8 + r1_c9 + r1_c10 + r2_c8 + r2_c10 + r3_c8 + r3_c9 + r3_c10 == 1
r2_c0 + r2_c1 + r2_c2 + r3_c0 + r3_c2 + r4_c0 + r4_c1 + r4_c2 == 0
r2_c1 + r2_c2 + r2_c3 + r3_c1 + r3_c3 + r4_c1 + r4_c2 + r4_c3 == 1
r2_c2 + r2_c3 + r2_c4 + r3_c2 + r3_c4 + r4_c2 + r4_c3 + r4_c4 == 1
r2_c3 + r2_c4 + r2_c5 + r3_c3 + r3_c5 + r4_c3 + r4_c4 + r4_c5 == 1
r2_c4 + r2_c5 + r2_c6 + r3_c4 + r3_c6 + r4_c4 + r4_c5 + r4_c6 == 0
r2_c5 + r2_c6 + r2_c7 + r3_c5 + r3_c7 + r4_c5 + r4_c6 + r4_c7 == 0
r2_c6 + r2_c7 + r2_c8 + r3_c6 + r3_c8 + r4_c6 + r4_c7 + r4_c8 == 0
r2_c7 + r2_c8 + r2_c9 + r3_c7 + r3_c9 + r4_c7 + r4_c8 + r4_c9 == 0
r2_c8 + r2_c9 + r2_c10 + r3_c8 + r3_c10 + r4_c8 + r4_c9 + r4_c10 == 0
r3_c0 + r3_c1 + r3_c2 + r4_c0 + r4_c2 + r5_c0 + r5_c1 + r5_c2 == 0
r3_c1 + r3_c2 + r3_c3 + r4_c1 + r4_c3 + r5_c1 + r5_c2 + r5_c3 == 0
r3_c2 + r3_c3 + r3_c4 + r4_c2 + r4_c4 + r5_c2 + r5_c3 + r5_c4 == 0
r3_c3 + r3_c4 + r3_c5 + r4_c3 + r4_c5 + r5_c3 + r5_c4 + r5_c5 == 0
r3_c4 + r3_c5 + r3_c6 + r4_c4 + r4_c6 + r5_c4 + r5_c5 + r5_c6 == 0
r3_c5 + r3_c6 + r3_c7 + r4_c5 + r4_c7 + r5_c5 + r5_c6 + r5_c7 == 0
r3_c6 + r3_c7 + r3_c8 + r4_c6 + r4_c8 + r5_c6 + r5_c7 + r5_c8 == 0
r3_c7 + r3_c8 + r3_c9 + r4_c7 + r4_c9 + r5_c7 + r5_c8 + r5_c9 == 0
r3_c8 + r3_c9 + r3_c10 + r4_c8 + r4_c10 + r5_c8 + r5_c9 + r5_c10 == 0
r4_c0 + r4_c1 + r4_c2 + r5_c0 + r5_c2 + r6_c0 + r6_c1 + r6_c2 == 1
r4_c1 + r4_c2 + r4_c3 + r5_c1 + r5_c3 + r6_c1 + r6_c2 + r6_c3 == 1
r4_c2 + r4_c3 + r4_c4 + r5_c2 + r5_c4 + r6_c2 + r6_c3 + r6_c4 == 1
r4_c3 + r4_c4 + r4_c5 + r5_c3 + r5_c5 + r6_c3 + r6_c4 + r6_c5 == 1
r4_c4 + r4_c5 + r4_c6 + r5_c4 + r5_c6 + r6_c4 + r6_c5 + r6_c6 == 1
r4_c5 + r4_c6 + r4_c7 + r5_c5 + r5_c7 + r6_c5 + r6_c6 + r6_c7 == 0
r4_c6 + r4_c7 + r4_c8 + r5_c6 + r5_c8 + r6_c6 + r6_c7 + r6_c8 == 0
r4_c7 + r4_c8 + r4_c9 + r5_c7 + r5_c9 + r6_c7 + r6_c8 + r6_c9 == 1
r4_c8 + r4_c9 + r4_c10 + r5_c8 + r5_c10 + r6_c8 + r6_c9 + r6_c10 == 1
r5_c4 + r5_c5 + r5_c6 + r6_c4 + r6_c6 + r7_c4 + r7_c5 + r7_c6 == 1
r5_c5 + r5_c6 + r5_c7 + r6_c5 + r6_c7 + r7_c5 + r7_c6 + r7_c7 == 0
r5_c6 + r5_c7 + r5_c8 + r6_c6 + r6_c8 + r7_c6 + r7_c7 + r7_c8 == 0
r5_c7 + r5_c8 + r5_c9 + r6_c7 + r6_c9 + r7_c7 + r7_c8 + r7_c9 == 1
r6_c4 + r6_c5 + r6_c6 + r7_c4 + r7_c6 + r8_c4 + r8_c5 + r8_c6 == 3
r6_c5 + r6_c6 + r6_c7 + r7_c5 + r7_c7 + r8_c5 + r8_c6 + r8_c7 == 1
r6_c6 + r6_c7 + r6_c8 + r7_c6 + r7_c8 + r8_c6 + r8_c7 + r8_c8 == 0
r6_c7 + r6_c8 + r6_c9 + r7_c7 + r7_c9 + r8_c7 + r8_c8 + r8_c9 == 1
r7_c5 + r7_c6 + r7_c7 + r8_c5 + r8_c7 + r9_c5 + r9_c6 + r9_c7 == 2
r7_c6 + r7_c7 + r7_c8 + r8_c6 + r8_c8 + r9_c6 + r9_c7 + r9_c8 == 1
r7_c7 + r7_c8 + r7_c9 + r8_c7 + r8_c9 + r9_c7 + r9_c8 + r9_c9 == 1
row=1 col=3, unsat!
```

My script tries to solve the equation with no luck (unsat). That means, no bomb can be at that cell.

Now let’s run it for all cells:

```
row=1 col=3, unsat!
row=6 col=2, unsat!
row=6 col=3, unsat!
row=7 col=4, unsat!
row=7 col=9, unsat!
row=8 col=9, unsat!
```

These are cells where I can click safely, so I did:

![Figure](media/sat-smt-by-example-p070-270-228.png)

Now we have more information, so we update input:

```
known=[
"01110001?",
"01?100011",
"011100000",
"000000000",
"111110011",
"?11?1001?",
"???331011",
"?????2110",
"???????10"]
```

I run it again:

```
row=7 col=1, unsat!
row=7 col=2, unsat!
row=7 col=3, unsat!
row=8 col=3, unsat!
row=9 col=5, unsat!
row=9 col=6, unsat!
```

I click on these cells again:

I update it again:

```
known=[
"01110001?",
"01?100011",
"011100000",
"000000000",
"111110011",
"?11?1001?",
"222331011",
"??2??2110",
"????22?10"]

row=8 col=2, unsat!
row=9 col=4, unsat!
```

![Figure](media/sat-smt-by-example-p071-146-229.png)

This is last update:

```
known=[
"01110001?",
"01?100011",
"011100000",
"000000000",
"111110011",
"?11?1001?",
"222331011",
"?22??2110",
"???322?10"]
```

…last result:

![Figure](media/sat-smt-by-example-p072-121-228.png)

```
row=9 col=1, unsat!
row=9 col=2, unsat!
```

Hurrah!

![Figure](media/sat-smt-by-example-p073-121-229.png)

The discussion at HN: <https://news.ycombinator.com/item?id=13797375>.

The files

<https://smt.st/current_tree/equations/minesweeper/1_SMT>.

### 3.10.2 Cracking Minesweeper with SAT solver

Simple *population count* function

First of all, somehow we need to count neighbour bombs. The counting function is similar to *population count* function.

We can try to make CNF expression using Wolfram Mathematica. This will be a function, returning *True* if any of 2 bits of 8 inputs bits are *True* and others are *False*. First, we make truth table of such function:

```
In[]:= tbl2 =
 Table[PadLeft[IntegerDigits[i, 2], 8] ->
   If[Equal[DigitCount[i, 2][[1]], 2], 1, 0], {i, 0, 255}]

Out[]= {{0, 0, 0, 0, 0, 0, 0, 0} -> 0, {0, 0, 0, 0, 0, 0, 0, 1} -> 0,
{0, 0, 0, 0, 0, 0, 1, 0} -> 0, {0, 0, 0, 0, 0, 0, 1, 1} -> 1,
{0, 0, 0, 0, 0, 1, 0, 0} -> 0, {0, 0, 0, 0, 0, 1, 0, 1} -> 1,
{0, 0, 0, 0, 0, 1, 1, 0} -> 1, {0, 0, 0, 0, 0, 1, 1, 1} -> 0,
{0, 0, 0, 0, 1, 0, 0, 0} -> 0, {0, 0, 0, 0, 1, 0, 0, 1} -> 1,
{0, 0, 0, 0, 1, 0, 1, 0} -> 1, {0, 0, 0, 0, 1, 0, 1, 1} -> 0,
...
{1, 1, 1, 1, 1, 0, 1, 0} -> 0, {1, 1, 1, 1, 1, 0, 1, 1} -> 0,
{1, 1, 1, 1, 1, 1, 0, 0} -> 0, {1, 1, 1, 1, 1, 1, 0, 1} -> 0,
{1, 1, 1, 1, 1, 1, 1, 0} -> 0, {1, 1, 1, 1, 1, 1, 1, 1} -> 0}
```

Now we can make CNF expression using this truth table:

```
In[]:= BooleanConvert[
 BooleanFunction[tbl2, {a, b, c, d, e, f, g, h}], "CNF"]

Out[]= (! a || ! b || ! c) && (! a || ! b || ! d) && (! a || !
 b || ! e) && (! a || ! b || ! f) && (! a || ! b || ! g) && (!
 a || ! b || ! h) && (! a || ! c || ! d) && (! a || ! c || !
 e) && (! a || ! c || ! f) && (! a || ! c || ! g) && (! a || !
 c || ! h) && (! a || ! d || ! e) && (! a || ! d || ! f) && (!
 a || ! d || ! g) && (! a || ! d || ! h) && (! a || ! e || !
 f) && (! a || ! e || ! g) && (! a || ! e || ! h) && (! a || !
 f || ! g) && (! a || ! f || ! h) && (! a || ! g || ! h) && (a ||
b || c || d || e || f || g) && (a || b || c || d || e || f ||
h) && (a || b || c || d || e || g || h) && (a || b || c || d || f ||
 g || h) && (a || b || c || e || f || g || h) && (a || b || d ||
e || f || g || h) && (a || c || d || e || f || g ||
h) && (! b || ! c || ! d) && (! b || ! c || ! e) && (! b || !
 c || ! f) && (! b || ! c || ! g) && (! b || ! c || ! h) && (!
 b || ! d || ! e) && (! b || ! d || ! f) && (! b || ! d || !
 g) && (! b || ! d || ! h) && (! b || ! e || ! f) && (! b || !
 e || ! g) && (! b || ! e || ! h) && (! b || ! f || ! g) && (!
 b || ! f || ! h) && (! b || ! g || ! h) && (b || c || d || e ||
f || g ||
h) && (! c || ! d || ! e) && (! c || ! d || ! f) && (! c || !
 d || ! g) && (! c || ! d || ! h) && (! c || ! e || ! f) && (!
 c || ! e || ! g) && (! c || ! e || ! h) && (! c || ! f || !
 g) && (! c || ! f || ! h) && (! c || ! g || ! h) && (! d || !
 e || ! f) && (! d || ! e || ! g) && (! d || ! e || ! h) && (!
 d || ! f || ! g) && (! d || ! f || ! h) && (! d || ! g || !
 h) && (! e || ! f || ! g) && (! e || ! f || ! h) && (! e || !
 g || ! h) && (! f || ! g || ! h)
```

The syntax is similar to C/C++. Let’s check it.

I wrote a Python function to convert Mathematica’s output into CNF file which can be feeded to SAT solver:

```python
#!/usr/bin/python3

import subprocess

def mathematica_to_CNF (s, a):
    s=s.replace("a", a[0]).replace("b", a[1]).replace("c", a[2]).replace("d", a[3])
    s=s.replace("e", a[4]).replace("f", a[5]).replace("g", a[6]).replace("h", a[7])
    s=s.replace("!", "-").replace("||", " ").replace("(", "").replace(")", "")
    s=s.split ("&&")
    return s

def POPCNT2 (a):
    s="(!a||!b||!c)&&(!a||!b||!d)&&(!a||!b||!e)&&(!a||!b||!f)&&(!a||!b||!g)&&(!a||!b||!h)&&(!a||!c||!d)&&" \
      "(!a||!c||!e)&&(!a||!c||!f)&&(!a||!c||!g)&&(!a||!c||!h)&&(!a||!d||!e)&&(!a||!d||!f)&&(!a||!d||!g)&&" \
      "(!a||!d||!h)&&(!a||!e||!f)&&(!a||!e||!g)&&(!a||!e||!h)&&(!a||!f||!g)&&(!a||!f||!h)&&(!a||!g||!h)&&" \
      "(a||b||c||d||e||f||g)&&(a||b||c||d||e||f||h)&&(a||b||c||d||e||g||h)&&(a||b||c||d||f||g||h)&&" \
      "(a||b||c||e||f||g||h)&&(a||b||d||e||f||g||h)&&(a||c||d||e||f||g||h)&&(!b||!c||!d)&&(!b||!c||!e)&&" \
      "(!b||!c||!f)&&(!b||!c||!g)&&(!b||!c||!h)&&(!b||!d||!e)&&(!b||!d||!f)&&(!b||!d||!g)&&(!b||!d||!h)&&" \
      "(!b||!e||!f)&&(!b||!e||!g)&&(!b||!e||!h)&&(!b||!f||!g)&&(!b||!f||!h)&&(!b||!g||!h)&&(b||c||d||e||f||g||h)
```

 `&&" \`

```
      "(!c||!d||!e)&&(!c||!d||!f)&&(!c||!d||!g)&&(!c||!d||!h)&&(!c||!e||!f)&&(!c||!e||!g)&&(!c||!e||!h)&&" \
      "(!c||!f||!g)&&(!c||!f||!h)&&(!c||!g||!h)&&(!d||!e||!f)&&(!d||!e||!g)&&(!d||!e||!h)&&(!d||!f||!g)&&" \
      "(!d||!f||!h)&&(!d||!g||!h)&&(!e||!f||!g)&&(!e||!f||!h)&&(!e||!g||!h)&&(!f||!g||!h)"
    return mathematica_to_CNF(s, a)

clauses=POPCNT2(["1","2","3","4","5","6","7","8"])

f=open("tmp.cnf", "w")
f.write ("p cnf 8 "+str(len(clauses))+"\n")
for c in clauses:
    f.write(c+" 0\n")
f.close()
```

It replaces a/b/c/... variables to the variable names passed (1/2/3...), reworks syntax, etc. Here is a result:

```
p cnf 8 64
-1 -2 -3 0
-1 -2 -4 0
-1 -2 -5 0
-1 -2 -6 0
-1 -2 -7 0
-1 -2 -8 0
-1 -3 -4 0
-1 -3 -5 0
-1 -3 -6 0
-1 -3 -7 0
-1 -3 -8 0
-1 -4 -5 0
-1 -4 -6 0
-1 -4 -7 0
-1 -4 -8 0
-1 -5 -6 0
-1 -5 -7 0
-1 -5 -8 0
-1 -6 -7 0
-1 -6 -8 0
-1 -7 -8 0
1 2 3 4 5 6 7 0
1 2 3 4 5 6 8 0
1 2 3 4 5 7 8 0
1 2 3 4 6 7 8 0
1 2 3 5 6 7 8 0
1 2 4 5 6 7 8 0
1 3 4 5 6 7 8 0
-2 -3 -4 0
-2 -3 -5 0
-2 -3 -6 0
-2 -3 -7 0
-2 -3 -8 0
-2 -4 -5 0
-2 -4 -6 0
-2 -4 -7 0
-2 -4 -8 0
-2 -5 -6 0
-2 -5 -7 0
-2 -5 -8 0
-2 -6 -7 0
-2 -6 -8 0
-2 -7 -8 0
2 3 4 5 6 7 8 0
-3 -4 -5 0
-3 -4 -6 0
-3 -4 -7 0
-3 -4 -8 0
-3 -5 -6 0
-3 -5 -7 0
-3 -5 -8 0
-3 -6 -7 0
-3 -6 -8 0
-3 -7 -8 0
-4 -5 -6 0
-4 -5 -7 0
-4 -5 -8 0
-4 -6 -7 0
-4 -6 -8 0
-4 -7 -8 0
-5 -6 -7 0
-5 -6 -8 0
-5 -7 -8 0
-6 -7 -8 0
```

I can run it:

```
% minisat -verb=0 tst1.cnf results.txt
SATISFIABLE

% cat results.txt
SAT
1 -2 -3 -4 -5 -6 -7 8 0
```

The variable name in results lacking minus sign is *True*. Variable name with minus sign is *False*. We see there are just two variables are *True*: 1 and 8. This is indeed correct: MiniSat solver found a condition, for which our function returns *True*. Zero at the end is just a terminal symbol which means nothing.

We can ask MiniSat for another solution, by adding current solution to the input CNF file, but with all variables negated:

```
...
-5 -6 -8 0
-5 -7 -8 0
-6 -7 -8 0
-1 2 3 4 5 6 7 -8 0
```

In plain English language, this means “give me ANY solution which can satisfy all clauses, but also not equal to the last clause we’ve just added”.

MiniSat, indeed, found another solution, again, with only 2 variables equal to *True*:

```
% minisat -verb=0 tst2.cnf results.txt
SATISFIABLE

% cat results.txt
SAT
1 2 -3 -4 -5 -6 -7 -8 0
```

By the way, *population count* function for 8 neighbours (POPCNT8) in CNF form is simplest:

```
a&&b&&c&&d&&e&&f&&g&&h
```

Indeed: it’s true if all 8 input bits are *True*.

The function for 0 neighbours (POPCNT0) is also simple:

```
!a&&!b&&!c&&!d&&!e&&!f&&!g&&!h
```

It means, it will return *True*, if all input variables are *False*.

By the way, POPCNT1 function is also simple:

```
(!a||!b)&&(!a||!c)&&(!a||!d)&&(!a||!e)&&(!a||!f)&&
(!a||!g)&&(!a||!h)&&(a||b||c||d||e||f||g||h)&&
(!b||!c)&&(!b||!d)&&(!b||!e)&&(!b||!f)&&(!b||!g)&&
(!b||!h)&&(!c||!d)&&(!c||!e)&&(!c||!f)&&(!c||!g)&&
(!c||!h)&&(!d||!e)&&(!d||!f)&&(!d||!g)&&(!d||!h)&&
(!e||!f)&&(!e||!g)&&(!e||!h)&&(!f||!g)&&(!f||!h)&&(!g||!
```

 `h`)

There is just enumeration of all possible pairs of 8 variables (a/b, a/c, a/d, etc), which implies: no two bits must be present simultaneously in each possible pair. And there is another clause: “(a||b||c||d||e||f||g||h)”, which implies: at least one bit must be present among 8 variables.

And yes, you can ask Mathematica for finding CNF expressions for any other truth table.

Minesweeper

Now we can use Mathematica to generate all *population count* functions for 0..8 neighbours.

For 9⋅9 Minesweeper matrix including invisible border, there will be 11⋅11 = 121 variables, mapped to Minesweeper matrix like this:

```
 1    2   3   4   5   6   7   8   9  10  11
12   13  14  15  16  17  18  19  20  21  22
23   24  25  26  27  28  29  30  31  32  33
34   35  36  37  38  39  40  41  42  43  44

...

100 101 102 103 104 105 106 107 108 109 110
111 112 113 114 115 116 117 118 119 120 121
```

Then we write a Python script which stacks all *population count* functions: each function for each known number of neighbours (digit on Minesweeper field). Each POPCNTx() function takes list of variable numbers and outputs list of clauses to be added to the final CNF file.

As of empty cells, we also add them as clauses, but with minus sign, which means, the variable must be *False*. Whenever we try to place bomb, we add its variable as clause without minus sign, this means the variable must be *True*.

Then we execute external minisat process. The only thing we need from it is exit code. If an input CNF is `UNSAT`, it returns 20:

We use here the information from the previous solving of Minesweeper: [3.10.1](#section-3.10.1).

<https://smt.st/current_tree/equations/minesweeper/2_SAT/minesweeper_SAT.py>

The output CNF file can be large, up to ≈ 2000 clauses, or more, here is an example: <https://smt.st/current_tree/equations/minesweeper/2_SAT/sample.cnf>.

Anyway, it works just like my previous Z3Py script:

```
row=1, col=3, unsat!
row=6, col=2, unsat!
row=6, col=3, unsat!
row=7, col=4, unsat!
row=7, col=9, unsat!
row=8, col=9, unsat!
```

…but it runs way faster, even considering overhead of executing external program. Perhaps, Z3Py version could be optimized better?

The files, including Wolfram Mathematica notebook: <https://smt.st/current_tree/equations/minesweeper/2_SAT>.

### 3.10.3 Optimization

A simple observation can help us: there is no need to probe hidden cells in the middle of other hidden cells. In fact, only those hidden cells surrounding digits (known number of bombs) is to be probed: It speeds up everything a little.

```python
...
def get_from_known_or_empty(known, r, c):
    # I'm lazy to do overflow checks
    try:
        return known[r][c]
    except IndexError:
        return ""

def have_neighbour_digit(known, r, c):
    # returns True if neighbour is digit, False otherwise
    digits="0123456789"
    t=[]
    t.append(get_from_known_or_empty(known, r-1, c-1) in digits)
    t.append(get_from_known_or_empty(known, r-1, c) in digits)
    t.append(get_from_known_or_empty(known, r-1, c+1) in digits)
    t.append(get_from_known_or_empty(known, r, c-1) in digits)
    t.append(get_from_known_or_empty(known, r, c+1) in digits)
    t.append(get_from_known_or_empty(known, r+1, c-1) in digits)
    t.append(get_from_known_or_empty(known, r+1, c) in digits)
    t.append(get_from_known_or_empty(known, r+1, c+1) in digits)
    return any(t)

# enumerate all hidden cells:
rt=[]
for r in range(1,HEIGHT+1):
    for c in range(1,WIDTH+1):
        if known[r-1][c-1]=="?" and have_neighbour_digit(known, r-1, c
```

 `-1):`

```
            #print "checking", r, c
            rt.append(chk_bomb(r, c))
return filter(None, rt)
...
```

( <https://smt.st/current_tree/equations/minesweeper/3_SMT_opt/minesweeper_Z3_with_tests.py> )

### 3.10.4 Cracking Minesweeper: Donald Knuth’s version

From Donald Knuth’s TAOCP[^5] Section 7.2.2.2:

![Figure](media/sat-smt-by-example-p079-163-120.png)

And the solution:

![Figure](media/sat-smt-by-example-p080-121-120.png)

### 3.10.5 Cracking Minesweeper with SAT solver and sorting network

The SAT version of this program used Mathematica-generated POPCNT functions: [3.10.2](#section-3.10.2).

Now what if I locked on a desert island again, with no Internet and Wolfram Mathematica?

Here is another way of solving it using SAT solver. The main problem is to count bits around a cell.

Here ([4.8](005%20Proofs.md#section-4.8)) I described sorting networks shortly.

They can be used for sorting boolean values. 01101 will become 00111, 10001 -> 00011, etc. We will count bits using sorting network.

My implementation is a simplest *bubble sort* and not the one the most optimized I described earlier. It’s created recursively, as shown in Wikipedia^6.

![Figure](media/sat-smt-by-example-p081-146-190.png)

The resulting 6-wire network is:

![Figure](media/sat-smt-by-example-p081-355-201.png)

Now the comparator/swapper. How do we compare/swap two boolean variables, A and B?

```
A B out1 out2
0 0     0     0
0 1     0     1
1 0     0     1
1 1     1     1
```

As you can deduce effortlessly, out1 is just an AND, out2 is OR.

And here is all functions creating sorting network in my SAT_lib Python library:

```python
def sort_unit(self, a, b):
```

^6<https://en.wikipedia.org/wiki/Sorting_network>

```
    return self.OR_list([a,b]), self.AND(a,b)

def sorting_network(self, lst:List[int]) -> List[int]:
    lst=copy.deepcopy(lst)
    lst_len=len(lst)
    for i in range(lst_len):
        for j in range((lst_len-i)-1):
            x, y = self.sort_unit(lst[j], lst[j+1])
            lst[j], lst[j+1] = x, y
    return lst
```

( <https://smt.st/current_tree/libs/SAT_lib.py> )

Now if you will look closely on the output of sorting network, it looks like a thermometer, isn’t it? This is indeed *unary coding*, or *thermometer code*, where 1 is encoded as 1, 2 as 11... 4 as 1111, etc. Who need such a wasteful code? For 9 inputs/outputs, we can afford it so far.

In other words, sorting network is a device counting input bits and giving output in unary coding.

Also, we don’t need to add 9 constraints for each variable. Only two will suffice, one False and one True, because we are only interesting in the *level* of a thermometer.

```python
def POPCNT(self, n:int, vars:List[str]):
    sorted=self.sorting_network(vars)
    self.fix_always_false(sorted[n])
    if n!=0:
        self.fix_always_true(sorted[n-1])
```

( <https://smt.st/current_tree/libs/SAT_lib.py> )

And the whole source code:

```python
#!/usr/bin/python3

import SAT_lib
from typing import List

WIDTH=9
HEIGHT=9

known=[
"01?10001?",
"01?100011",
"011100000",
"000000000",
"111110011",
"????1001?",
"????3101?",
"?????211?",
"?????????"]

def chk_bomb(row:int, col:int):
    s=SAT_lib.SAT_lib()
    vars=[[s.create_var() for c in range(WIDTH+2)] for r in range(HEIGHT+2)]

    # make empty border
    # all variables are negated (because they must be False)
    for c in range(WIDTH+2):
        s.fix_always_false(vars[0][c])
        s.fix_always_false(vars[HEIGHT+1][c])
    for r in range(HEIGHT+2):
        s.fix_always_false(vars[r][0])
        s.fix_always_false(vars[r][WIDTH+1])

    for r in range(1,HEIGHT+1):
        for c in range(1,WIDTH+1):
            t=known[r-1][c-1]
            if t in "012345678":
                # cell at r, c is empty (False):
                s.fix_always_false(vars[r][c])
                # we need an empty border so the following expression would work for all possible cells:
                neighbours=[vars[r-1][c-1], vars[r-1][c], vars[r-1][c+1], vars[r][c-1],
                        vars[r][c+1], vars[r+1][c-1], vars[r+1][c], vars[r+1][c+1]]
                s.POPCNT(int(t), neighbours)

    # place a bomb
    s.fix_always_true (vars[row][col])

    if s.solve()==False:
        print ("row=%d, col=%d, unsat!" % (row, col))

for r in range(1,HEIGHT+1):
    for c in range(1,WIDTH+1):
        if known[r-1][c-1]=="?":
            chk_bomb(r, c)
```

As before, this is a list of Minesweeper cells you can safely click on:

```
row=1, col=3, unsat!
row=6, col=2, unsat!
row=6, col=3, unsat!
row=7, col=4, unsat!
row=7, col=9, unsat!
row=8, col=9, unsat!
```

However, it performs several times slower than the version with Mathematica-generated POPCNT functions, which is the fastest version so far...

Nevertheless, sorting networks has important place in SAT/SMT world. By fixing a “level” of a thermometer using a single constraint, it’s possible to add PB (pseudo-boolean) constraints, like, “x>=10” (you need just to force a “level” to be always higher or equal than 10).

### 3.10.6 Cracking Minesweeper: by bruteforce

Now here is a bruteforce solver I wrote for fun: <https://smt.st/current_tree/equations/minesweeper/6_brute/MS.py>.

It doesn’t rely on any external library or solver. However, it’s painfully slow, it takes several minutes to find safe cells on 9*9 field. Still, it can serve as a demonstration.

This is where SAT/SMT solvers excels: they can find faster ways than bruteforce...

### 3.10.7 More theory

In Numb3rs TV series, Dr.Charlie Eppes tried to solve ”Minesweeper game”: <https://en.wikipedia.org/wiki/Uncertainty_Principle_(Numbers)>, <http://pi.math.cornell.edu/~numb3rs/luthy/num104.html>.

What he is tried to do, is to find faster/better way to solve this game, by finding better methods to solve NP-problems in general.

Solving Minesweeper is NP-complete: [1](http://simon.bailey.at/random/kaye.minesweeper.pdf), <https://yurichev.com/mirrors/R.W.Kaye-minesweeper/ASE2003.pdf>, [3](https://yurichev.com/mirrors/R.W.Kaye-minesweeper/kaye.minesweeper.pdf), [4](http://math.oregonstate.edu/~math_reu/proceedings/REU_Proceedings/Proceedings2003/2003MK.pdf).

Our way to solve it is also called ”Minesweeper Consistency Problem”[^7]. We did it using system of integer equation. And solving system of integer equation is NP-complete as well.

Find better way to solve Minesweeper, and you probably will be able to solve other NP-problems!

### 3.10.8 Further reading

Proofsweeper – Play Minesweeper by formally proving your moves in Idris: <https://github.com/A1kmm/proofsweeper>.

Raphaël Collet – Playing the Minesweeper with Constraints: <https://www.info.ucl.ac.be/~pvr/minesweeper.pdf>.

## 3.11 Recalculating micro-spreadsheet using Z3Py

There is a nice exercise[^8]: write a program to recalculate micro-spreadsheet, like this one:

```
1       0       B0+B2           A0*B0*C0
123     10      12               11
667     A0+B1   (C1*A0)*122     A3+C2
```

The result must be:

```
1       0       135     82041
123     10      12      11
667     11      1342    83383
```

As it turns out, though overkill, this can be solved using MK85 with little effort:

<https://smt.st/current_tree/equations/spreadsheet/spreadsheet_MK85.py>

All we do is just creating pack of variables for each cell, named A0, B1, etc, of integer type. All of them are stored in *cells[]* dictionary. Key is a string. Then we parse all the strings from cells, and add to list of constraints *A0=123* (in case of number in cell) or *A0=B1+C2* (in case of expression in cell). There is a slight preparation: string like *A0+B2* becomes *cells[”A0”]+cells[”B2”]*.

Then the string is evaluated using Python *eval()* method, which is highly dangerous[^9]: imagine if end-user could add a string to cell other than expression? Nevertheless, it serves our purposes well, because this is a simplest way to pass a string with expression into MK85.

### 3.11.1 Z3

The source code almost the same:

<https://smt.st/current_tree/equations/spreadsheet/spreadsheet_Z3_1.py>

### 3.11.2 Unsat core

Now the problem: what if there is circular dependency? Like:

```
1       0       B0+B2           A0*B0
123     10      12               11
C1+123  C0*123  A0*122          A3+C2
```

Two first cells of the last row (C0 and C1) are linked to each other. Our program will just tells “unsat”, meaning, it couldn’t satisfy all constraints together. We can’t use this as error message reported to end-user, because it’s highly unfriendly.

Our question now is: which variables ”spoiling” the whole spreadsheet and ”to be dropped” to get everything solvable?

We can fetch *unsat core*, i.e., list of variables which Z3 finds conflicting.

```
...
s=Solver()
s.set(unsat_core=True)
...
        # add constraint:
        s.assert_and_track(e, coord_to_name(cur_R, cur_C
```

 `)`)

```
...
if result=="sat":
...
else:
    print s.unsat_core()
```

( <https://smt.st/current_tree/equations/spreadsheet/spreadsheet_Z3_2.py> )

We must explicitly turn on unsat core support and use *assert_and_track()* instead of *add()* method, because this feature slows down the whole process, and is turned off by default. That works:

```
 % python 2.py test_circular
unsat
[C0, C1]
```

Perhaps, these variables could be removed from the 2D array, marked as *unresolved* and the whole spreadsheet could be recalculated again.

... but. Needless to say, that this is a circular dependency, but not a problem (`C1+123` and `C0-123`):

```
1       0       B0+B2           A0*B0
123     10      12               11
C1+123  C0-123  A0*122          A3+C2
```

My solvers can find at least two (correct) solutions:

```
sat
1       0       135     123
123     10      12      11
0       -123    122     245

sat
1       0       135     123
123     10      12      11
-1      -124    122     245
```

Funny, but Microsoft Excel can’t handle such circular (but correct) dependencies:

![Figure 3.6](media/sat-smt-by-example-p086-156-172.jpg)
*Figure 3.6:* Microsoft Excel

What about LibreOffice Calc?

![Figure 3.7](media/sat-smt-by-example-p086-361-172.jpg)
*Figure 3.7:* LibreOffice Calc

Error 522 is[^10]: “Circular reference”, “Formula refers directly or indirectly to itself and the Iterations option is not set under Tools - Options - LibreOffice Calc - Calculate.”.

OK, I set this option on (to 0) and got Error 523:

“The calculation procedure does not converge”, “Function missed a targeted value, or iterative references do not reach the minimum change within the maximum number of steps set.”

Setting *Iterations* option to 1 seems to solve that problem:

![Figure 3.8](media/sat-smt-by-example-p087-121-172.jpg)
*Figure 3.8:* LibreOffice Calc

### 3.11.3 Stress test

How to generate a large random spreadsheet? What we can do. First, create random DAG^11, like this one:

^11Directed acyclic graph

![Figure 3.9](media/sat-smt-by-example-p088-121-120.jpg)
*Figure 3.9:* Random DAG

Arrows will represent information flow. So a vertex (node) which has no incoming arrows to it (indegree=0), can be set to a random number. Then we use topological sort to find dependencies between vertices. Then we assign spreadsheet cell names to each vertex. Then we generate random expression with random operations/numbers/cells to each cell, with the use of information from topological sorted graph.

```
%\begin{lstlisting}[label=Wolfram Mathematica]
(* Utility functions *)
In[1]:= findSublistBeforeElementByValue[lst_,element_]:=lst[[ 1;;Position[lst, element][[1]][[1]]-1]]

(* Input in 1..∞  range. 1->A0, 2->A1, etc *)
In[2]:= vertexToName[x_,width_]:=StringJoin[FromCharacterCode[ToCharacterCode["A"][[1]]+Floor[(x-1)/width]], ToString[Mod[(x-1),width]]]

In[3]:= randomNumberAsString[]:=ToString[RandomInteger[{1,1000}]]

In[4]:= interleaveListWithRandomNumbersAsStrings[lst_]:=Riffle[lst,Table[randomNumberAsString[],Length[lst]-1]]

(* We omit division operation because micro-spreadsheet evaluator can't handle division by zero *)
In[5]:= interleaveListWithRandomOperationsAsStrings[lst_]:=Riffle[lst,Table[RandomChoice[{"+","-","*"}],Length[lst]-1]]

In[6]:= randomNonNumberExpression[g_,vertex_]:=StringJoin[interleaveListWithRandomOperationsAsStrings[interleaveListWithRandomNumbersAsStrings[Map[vertexToName[#,WIDTH]&,pickRandomNonDependentVertices[g, vertex]]]]]

In[7]:= pickRandomNonDependentVertices[g_,vertex_]:=DeleteDuplicates[RandomChoice[findSublistBeforeElementByValue[TopologicalSort[g],vertex],RandomInteger[{1,5}]]]

In[8]:= assignNumberOrExpr[g_,vertex_]:=If[VertexInDegree[g,vertex]==0,randomNumberAsString[], randomNonNumberExpression[g,vertex]]

(* Main part *)
(* Create random graph *)
In[21]:= WIDTH=7;HEIGHT=8;TOTAL=WIDTH*HEIGHT
Out[21]= 56
In[24]:= g=DirectedGraph[RandomGraph[BernoulliGraphDistribution[TOTAL,0.05]],"Acyclic"];

...

(* Generate random expressions and numbers *)
In[26]:= expressions=Map[assignNumberOrExpr[g,#]&,VertexList[g]];

(* Make 2D table of it *)
In[27]:= t=Partition[expressions,WIDTH];

(* Export as tab-separated values *)
In[28]:= Export["/home/dennis/1.txt",t,"TSV"]
Out[28]= /home/dennis/1.txt

In[29]:= Grid[t,Frame->All,Alignment->Left]
```

Here is an output from *Grid[]*:

![Figure](media/sat-smt-by-example-p089-254-138.png)

Using this script, I can generate random spreadsheet of 26⋅500 = 13000 cells, which seems to be processed by Z3 in couple of seconds.

### 3.11.4 The files

The files, including Mathematica notebook: <https://smt.st/current_tree/equations/spreadsheet>.

## 3.12 Discrete tomography

The following puzzle can be solved using SAT/SMT solvers without effort, you can do this as a homework:

Black Box is an abstract board game for one or two players, which simulates shooting rays into a black box to deduce the locations of ”atoms” hidden inside. It was created by Eric Solomon. The board game was published by Waddingtons from the mid-1970s and by Parker Brothers in the late 1970s. The game can also be played with pen and paper, and there are numerous computer implementations for many different platforms, including one which can be run from the Emacs text editor.

Black Box was inspired by the work of Godfrey Hounsfield who was awarded the 1979 Nobel Prize in Medicine for his invention of the CAT scanner.

( <https://en.wikipedia.org/wiki/Black_Box_(game)> ) How computed tomography (CT scan) actually works? A human body is bombarded by X-rays in various angles by X-ray tube in rotating torus. X-ray detectors are also located in torus, and all the information is recorded.

Many of readers probably have seen CT scan device in dental clinics, like:

![Figure 3.10](media/sat-smt-by-example-p090-121-172.jpg)
*Figure 3.10:* From the <https://endocare.ca/> website

Video: <https://youtu.be/0eoYdtAmr8s?t=114>. It rotates around your head and then returns to initial position. One half of device has something emitting (so far, no matter what is this: X-ray or MRI), another half has an array of detectors.

Here is we can simulate a simple tomograph. An “i” character is rotating and will be “enlighten” at 4 angles. Let’s imagine, character is bombarded by X-ray tube at left. All asterisks in each row is then summed and sum is ”received” by the X-ray detector at the right.

```
WIDTH= 11 HEIGHT= 11
angleπ=(/4)*0
    **      2
    **      2
             0
   ***      3
    **      2
    **      2
    **      2
    **      2
    **      2
   ****     4
             0
[2, 2, 0, 3, 2, 2, 2, 2, 2, 4, 0] ,
angleπ=(/4)*1
             0
             0
  *         1
 **          2
    *       1
    **      2
     **     2
     ****   4
       *    1
      *     1
             0
[0, 0, 1, 2, 1, 2, 2, 4, 1, 1, 0] ,
angleπ=(/4)*2
             0
             0
             0
             0
          *  1
** *******  9
** *******  9
   *     *  2
             0
             0
             0
[0, 0, 0, 0, 1, 9, 9, 2, 0, 0, 0] ,
angleπ=(/4)*3
             0
             0
       *    1
       **   2
      ** *  3
     ***    3
    **      2
             0
  **         2
   *         1
             0
[0, 0, 1, 2, 3, 3, 2, 0, 2, 1, 0] ,
```

( The source code: <https://smt.st/current_tree/equations/tomo/gen.py> )

All we got from our toy-level tomograph is 4 vectors, these are sums of all asterisks in rows for 4 angles:

```
[2, 2, 0, 3, 2, 2, 2, 2, 2, 4, 0] ,
[0, 0, 1, 2, 1, 2, 2, 4, 1, 1, 0] ,
[0, 0, 0, 0, 1, 9, 9, 2, 0, 0, 0] ,
[0, 0, 1, 2, 3, 3, 2, 0, 2, 1, 0] ,
```

How do we recover the original image? We are going to represent 11*11 matrix, where sum of each row must be equal to some value we already know. Then we rotate matrix, and do this again.

For the first matrix, the system of equations looks like that (we put there a values from the first vector):

```
C1,1 + C1,2 + C1,3 + ... + C1,11 =      2
C2,1 + C2,2 + C2,3 + ... + C2,11 =      2

...

C10,1 + C10,2 + C10,3 + ... + C10,11 =  4
C11,1 + C11,2 + C11,3 + ... + C11,11 =  0
```

We also build similar systems of equations for each angle.

The “rotate” function has been taken from the generation program, because, due to the nature of Python’s dynamic type system. it’s not important for the function to what operate on: strings, characters, or Z3 variable instances, so it works very well for all of them.

```python
#!/usr/bin/env python3
#-*- coding: utf-8 -*-

import math, sys
from z3 import *

# https://en.wikipedia.org/wiki/Rotation_matrix
def rotate(pic, angle):
    WIDTH=len(pic[0])
    HEIGHT=len(pic)
    #print WIDTH, HEIGHT
    assert WIDTH==HEIGHT
    ofs=int(WIDTH/2)

    out = [[0 for x in range(WIDTH)] for y in range(HEIGHT)]

    for x in range(-ofs,ofs):
        for y in range(-ofs,ofs):
            newX = int(round(math.cos(angle)*x - math.sin(angle)*y,3))+ofs
            newY = int(round(math.sin(angle)*x + math.cos(angle)*y,3))+ofs
            # clip at boundaries, hence min(..., HEIGHT-1)
            out[min(newX,HEIGHT-1)][min(newY,WIDTH-1)]=pic[x+ofs][y+ofs]
    return out

vectors=[
[2, 2, 0, 3, 2, 2, 2, 2, 2, 4, 0] ,
[0, 0, 1, 2, 1, 2, 2, 4, 1, 1, 0] ,
[0, 0, 0, 0, 1, 9, 9, 2, 0, 0, 0] ,
[0, 0, 1, 2, 3, 3, 2, 0, 2, 1, 0]]

WIDTH = HEIGHT = len(vectors[0])

s=Solver()
cells=[[Int('cell_r=%d_c=%d' % (r,c)) for c in range(WIDTH)] for r in range(HEIGHT)]

# monochrome picture, only 0's or 1's:
for c in range(WIDTH):
    for r in range(HEIGHT):
        s.add(Or(cells[r][c]==0, cells[r][c]==1))

ANGLES=len(vectors)
for a in range(ANGLES):
    angle=a*(math.pi/ANGLES)
    rows=rotate(cells, angle)
    r=0
    for row in rows:
        # sum of row must be equal to the corresponding element of vector:
        s.add(Sum(*row)==vectors[a][r])
        r=r+1

print (s.check())
m=s.model()
for r in range(HEIGHT):
    for c in range(WIDTH):
        if str(m[cells[r][c]])=="1":
            sys.stdout.write("*")
        else:
            sys.stdout.write(" ")
    print ("")
```

( The source code: <https://smt.st/current_tree/equations/tomo/solve.py> )

That works:

```
% python solve.py
sat
    **
    **

   ***
    **
    **
    **
    **
    **
   ****
```

In other words, all SMT-solver does here is solving a system of equations. So, 4 angles are enough. What if we could use only 3 angles?

```
WIDTH= 11 HEIGHT= 11
angleπ=(/3)*0
    **      2
    **      2
             0
   ***      3
    **      2
    **      2
    **      2
    **      2
    **      2
   ****     4
             0
[2, 2, 0, 3, 2, 2, 2, 2, 2, 4, 0] ,
angleπ=(/3)*1
             0
             0
             0
 **          2
 **          2
   ***      3
     ****   4
       **   2
       *    1
             0
             0
[0, 0, 0, 2, 2, 3, 4, 2, 1, 0, 0] ,
angleπ=(/3)*2
             0
             0
             0
       **   2
       **   2
     *****  5
     **       2
 **          2
  *          1
              0
              0
[0, 0, 0, 2, 2, 5, 2, 2, 1, 0, 0] ,
```

No, it’s not enough:

```
% time python solve3.py
sat
 *  *
    **

     * **
   **
   *  *
    **
     *   *
*   *
   ****
```

However, the result is correct, but only 3 vectors allows too many possible “original images”, and Z3 SMT-solver finds first.

Further reading: <https://en.wikipedia.org/wiki/Discrete_tomography>, <https://en.wikipedia.org/wiki/2-satisfiability#Discrete_tomography>, <https://en.wikipedia.org/wiki/Black_Box_(game)>.

## 3.13 Cribbage

I’ve found this problem in the Ronald L. Graham, Donald E. Knuth, Oren Patashnik – “Concrete Mathematics” book:

Cribbage players have long been aware that 15 = 7 + 8 = 4 + 5 + 6 = 1 + 2 + 3 + 4 + 5 . Find the number of ways to represent 1050 as a sum of consecutive positive integers. (The trivial representation ‘1050’ by itself counts as one way; thus there are four, not three, ways to represent 15 as a sum of consecutive positive integers. Incidentally, a knowledge of cribbage rules is of no use in this problem.)

My solution:

```python
#!/usr/bin/env python3
from z3 import *
def attempt(terms, N):
    #print "terms = %d" % terms

    cells=[Int('%d' % i) for i in range(terms)]

    s=Solver()

    for i in range(terms-1):
       s.add(cells[i]+1 == cells[i+1])

    s.add(Sum(cells)==N)

    s.add(cells[0]>0)

    if s.check()==sat:
        m=s.model()
        print ("(%d terms) %d + ... + %d == %d" % (terms, m[cells[0]].as_long(), m[cells[terms-1]].as_long(), N))

#N=15
N=1050

for i in range(2,N):
    attempt(i, N)
```

The result:

```
(3 terms) 349 + ... + 351 == 1050
(4 terms) 261 + ... + 264 == 1050
(5 terms) 208 + ... + 212 == 1050
(7 terms) 147 + ... + 153 == 1050
(12 terms) 82 + ... + 93 == 1050
(15 terms) 63 + ... + 77 == 1050
(20 terms) 43 + ... + 62 == 1050
(21 terms) 40 + ... + 60 == 1050
(25 terms) 30 + ... + 54 == 1050
(28 terms) 24 + ... + 51 == 1050
(35 terms) 13 + ... + 47 == 1050
```

## 3.14 Solving Problem Euler 31: “Coin sums”

In the United Kingdom the currency is made up of pound (£) and pence (p). There are eight coins in general circulation:

1p, 2p, 5p, 10p, 20p, 50p, £1 (100p), and £2 (200p).

It is possible to make £2 in the following way:

1×£1 + 1×50p + 2×20p + 1×5p + 1×2p + 3×1p

How many different ways can £2 be made using any number of coins?

( [Problem Euler 31 — Coin sums](http://projecteuler.net/problem=31) )

Using Z3 for solving this is overkill, and also slow, but nevertheless, it works, showing all possible solutions as well. The piece of code for blocking already found solution and search for next, and thus, counting all solutions, was taken from Stack Overflow answer ^12. This is also called “model counting”. Constraints like “a>=0” must be present, because Z3 solver will find solutions with negative numbers.

```python
#!/usr/bin/python3

from z3 import *

a,b,c,d,e,f,g,h = Ints('a b c d e f g h')
s = Solver()
s.add(1*a + 2*b + 5*c + 10*d + 20*e + 50*f + 100*g +200*h == 200,
   a>=0, b>=0, c>=0, d>=0, e>=0, f>=0, g>=0, h>=0)
result=[]

while True:
    if s.check() == sat:
        m = s.model()
        print (m)
        result.append(m)
        # Create a new constraint the blocks the current
```

```python
          model
    block = []
    for d in m:
        # create a constant from declaration
        c=d()
        block.append(c != m[d])
    s.add(Or(block))
else:
    print (len(result))
    break
```

Works very slow, and this is what it produces:

```
[h = 0, g = 0, f = 0, e = 0, d = 0, c = 0, b = 0, a = 200]
[f = 1, b = 5, a = 0, d = 1, g = 1, h = 0, c = 2, e = 1]
[f = 0, b = 1, a = 153, d = 0, g = 0, h = 0, c = 1, e = 2]
...
[f = 0, b = 31, a = 33, d = 2, g = 0, h = 0, c = 17, e = 0]
```

^12<http://stackoverflow.com/questions/11867611/z3py-checking-all-solutions-for-equation>,

```
another        question:                http://stackoverflow.com/questions/13395391/
```

<http://stackoverflow.com/questions/13395391/z3-finding-all-satisfying-models>

```
[f = 0, b = 30, a = 35, d = 2, g = 0, h = 0, c = 17, e = 0]
[f = 0, b = 5, a = 50, d = 2, g = 0, h = 0, c = 24, e = 0]
```

73682 results in total.

## 3.15 Exercise 15 from TAOCP “7.1.3 Bitwise tricks and techniques”

Page 53 from the fasc1a.ps, or: <http://www.cs.utsa.edu/~wagner/knuth/fasc1a.pdf>

![Figure 3.11](media/sat-smt-by-example-p097-263-120.png)
*Figure 3.11:* Page 53

Soltuion:

```python
#!/usr/bin/env python3

from z3 import *

s=Solver()

a, b=BitVecs('a b', 4)
x, y=BitVecs('x y', 4)

s.add(ForAll(x, ForAll(y,  ((x+a)^b)-a == ((x-a)^b)+a  )
```

 `)`)

```python
# enumerate all possible solutions:
results=[]
while True:
    if s.check() == sat:
        m = s.model()
        print (m)

        results.append(m)
        block = []
        for d in m:
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
        print ("results total=", len(results))
        break
```

For 4-bit bitvectors:

```
...

[b = 7, a = 0]
[b = 6, a = 8]
[b = 7, a = 8]
[b = 6, a = 12]
[b = 7, a = 12]
[b = 12, a = 0]
[b = 13, a = 0]
[b = 12, a = 8]
[b = 13, a = 8]
[b = 12, a = 4]
[b = 13, a = 4]
[b = 12, a = 12]
[b = 13, a = 12]
[b = 14, a = 0]
[b = 15, a = 0]
[b = 14, a = 4]
[b = 15, a = 4]
[b = 14, a = 8]
[b = 15, a = 8]
[b = 14, a = 12]
[b = 15, a = 12]
results total= 128
```

## 3.16 Generating de Bruijn sequences using SMT solver

(Untitled collection of math notes^(13)has a part about de Bruijn sequences.)

The following piece of quite esoteric code calculates number of leading zero bits ^14:

```c
int v[64]=
    { -1,31, 8,30, -1, 7,-1,-1, 29,-1,26, 6, -1,-1, 2,-1,
      -1,28,-1,-1, -1,19,25,-1, 5,-1,17,-1, 23,14, 1,-1,
       9,-1,-1,-1, 27,-1, 3,-1, -1,-1,20,-1, 18,24,15,10,
      -1,-1, 4,-1, 21,-1,16,11, -1,22,-1,12, 13,-1, 0,-1 };

int LZCNT(uint32_t x)
{
    x |= x >> 1;
    x |= x >> 2;
    x |= x >> 4;
    x |= x >> 8;
    x |= x >> 16;
```

^13<https://xn--mxacd.xn--qxam/math-prog.pdf> ^14<https://en.wikipedia.org/wiki/Find_first_set>

```c
    x *= 0x4badf0d;
    return v[x >> 26];
}
```

(This is usually done using simpler algorithm, but it will contain conditional jumps, which is bad for CPUs starting at RISC. There are no conditional jumps in this algorithm.)

The magic number used here is called *de Bruijn sequence*, and I once used bruteforce to find it (one of the results was *0x4badf0d*, which is used here). But what if we need magic number for 64-bit values? Bruteforce is not an option here.

If you already read about these sequences in my blog or in other sources, you can see that the 32-bit magic number is a number consisting of 5-bit overlapping chunks, and all chunks must be unique, i.e., must not be repeating.

For 64-bit magic number, these are 6-bit overlapping chunks.

To find the magic number, one can find a Hamiltonian path of a de Bruijn graph. But I’ve found that Z3 is also can do this, though, overkill, but this is more illustrative.

*Listing 3.11:* Z3Py program

```python
#!/usr/bin/python3

from z3 import *

out = BitVec('out', 64)

tmp=[]
for i in range(64):
    tmp.append((out>>i)&0x3F)

s=Solver()

# all overlapping 6-bit chunks must be distinct:
s.add(Distinct(*tmp))
# MSB must be zero:
s.add((out&0x8000000000000000)==0)

print (s.check())

result=s.model()[out].as_long()
print ("0x%x" % result)

# print overlapping 6-bit chunks:
for i in range(64):
    t=(result>>i)&0x3F
    print (" "*(63-i) + format(t, 'b').zfill(6))
```

We just enumerate all overlapping 6-bit chunks and tell Z3 that they must be unique (see `Distinct`).

*Listing 3.12:* The output

Overlapping chunks are clearly visible. So the magic number is *0x79c52dd0991abf60*. Let’s check:

```c
#include <stdint.h>
#include <stdio.h>
#include <assert.h>

#define MAGIC 0x79c52dd0991abf60

int magic_tbl[64];

// returns single bit position counting from LSB
// not works for i==0
int bitpos (uint64_t i)
{
    return magic_tbl[(MAGIC/i) & 0x3F];
};

// count trailing zeroes
// not works for i==0
int tzcnt (uint64_t i)
{
    uint64_t a=i & (-i);
    return magic_tbl[(MAGIC/a) & 0x3F];
};

int main()
{
    // construct magic table
    // may be omitted in production code
    for (int i=0; i<64; i++)
        magic_tbl[(MAGIC/(1ULL<<i)) & 0x3F]=i;

    // test
    for (int i=0; i<64; i++)
    {
        printf ("input=0x%llx, result=%d\n", 1ULL<<i, bitpos (1ULL<<i));
        assert(bitpos(1ULL<<i)==i);
    };
    assert(tzcnt (0xFFFF0000)==16);
    assert(tzcnt (0xFFFF0010)==4);
};
```

That works!

The problem is easy enough to be tackled MK85, although, it’s not as fast as Z3, of course: [src](https://smt.st/current_tree/equations/de_bruijn_SMT/64_MK85.py), [output](https://smt.st/current_tree/equations/de_bruijn_SMT/64_MK85.txt).

## 3.17 Solving the xy = 19487171 equation

Find x,y for xy = 19487171. The correct result x=11, y=7. It’s like <http://reference.wolfram.com/language/ref/Surd.html>.

The non-standard function `bvmul_no_overflow` is used here. it behaves like bvmul, but high part is forced to be zero. This is not like most programming languages and CPUs do multiplication (the result there is modulo 2^n, where n is width of CPU register). However, thus it’s simpler for me to write this all without adding additional `zero_extend` function.

```lisp
; tested with MK85

(set-logic QF_BV)
(declare-fun x () (_ BitVec 32))
(declare-fun y () (_ BitVec 4))
(declare-fun out () (_ BitVec 32))

; like switch() or if() tree:
(assert (= out
    (ite (= y #x2) (bvmul_no_overflow x x)
    (ite (= y #x3) (bvmul_no_overflow x x x)
    (ite (= y #x4) (bvmul_no_overflow x x x x)
    (ite (= y #x5) (bvmul_no_overflow x x x x x)
    (ite (= y #x6) (bvmul_no_overflow x x x x x x)
    (ite (= y #x7) (bvmul_no_overflow x x x x x x x)
    (_ bv0 32)))))))))

(assert (= out (_ bv19487171 32)))

(check-sat)
(get-model)
```

*Listing 3.13:* The solution

```lisp
(model
    (define-fun x () (_ BitVec 32) (_ bv11 32)) ; 0xb
    (define-fun y () (_ BitVec 4) (_ bv7 4)) ; 0x7
    (define-fun out () (_ BitVec 32) (_ bv19487171 32)); 0x12959c3
)
```

It is important to note that MK85 has no idea about Newton’s method of finding square/cubic/etc roots...

## 3.18 Exercise

As an exercise, try to encode this problem using SMT-LIB 2.0 or Z3Py API:

If a merchant buys 138 yards of cloth, some of which is black and some blue, for 540 roubles, how many yards of each did he buy if the blue cloth cost 5 roubles a yard and the black cloth 3?

( Anton Chekhov - The Tutor[^15]. )

[^2]: Integer Linear Programming
[^3]: <https://www.bhavinionline.com/2014/10/whatsapp-picture-puzzle-find-weight-rabbit-cat-dog/>
[^5]: The Art Of Computer Programming (Donald Knuth’s book)
[^7]: <https://www.claymath.org/sites/default/files/minesweeper.pdf>
[^8]: The blog post in Russian: <http://thesz.livejournal.com/280784.html>
[^9]: [Stack Overflow](http://stackoverflow.com/questions/1832940/is-using-eval-in-python-a-bad-practice)
[^10]: <https://help.libreoffice.org/6.4/en-GB/text/scalc/05/02140000.html>
[^15]: [English translation](https://www.ibiblio.org/eldritch/ac/tutor.htm), [Russian original](https://ilibrary.ru/text/1103/p.1/index.html)
