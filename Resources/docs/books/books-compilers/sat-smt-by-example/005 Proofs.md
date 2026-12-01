# Proofs

SAT/SMT solvers can’t prove correctness of something, or if the model behaves as the author wanted.

However, it can prove equivalence of two expressions or models.

4.1 Using Z3 theorem prover to prove equivalence of some weird alternative to XOR operation

(The test was first published in my blog at April 2015: <http://blog.yurichev.com/node/86>).

There is a “A Hacker’s Assistant” program[^1] (Aha!) written by Henry Warren, who is also the author of the great “Hacker’s Delight” book.

The Aha! program is essentially superoptimizer[^2], which blindly brute-force a list of some generic RISC CPU instructions to achieve shortest possible (and jumpless or branch-free) CPU code sequence for desired operation. For example, Aha! can find jumpless version of abs() function easily.

Compiler developers use superoptimization to find shortest possible (and/or jumpless) code, but I tried to do otherwise—to find longest code for some primitive operation. I tried Aha! to find equivalent of basic XOR operation without usage of the actual XOR instruction, and the most bizarre example Aha! gave is:

```
Found a 4-operation program:
   add   r1,ry,rx
   and   r2,ry,rx
   mul   r3,r2,-2
   add   r4,r3,r1
   Expr: (((y & x)*-2) + (y + x))
```

And it’s hard to say, why/where we can use it, maybe for obfuscation, I’m not sure. I would call this suboptimization (as opposed to superoptimization). Or maybe superdeoptimization.

But my another question was also, is it possible to prove that this is correct formula at all? The Aha! checking some input/output values against XOR operation, but of course, not all the possible values. It is 32-bit code, so it may take very long time to try all possible 32-bit inputs to test it.

We can try Z3 theorem prover for the job. It’s called prover, after all. So I wrote this:

```python
#!/usr/bin/python
from z3 import *

x = BitVec('x', 32)
y = BitVec('y', 32)
output = BitVec('output', 32)
s = Solver()
s.add(x^y==output)
s.add(((y & x)*0xFFFFFFFE) + (y + x)!=output)
print s.check()
```

In plain English language, this means “are there any case for x and y where x⊕y doesn’t equals to ((y&x)∗−2)+(y +x)?” …and Z3 prints “unsat”, meaning, it can’t find any counterexample to the equation. So this Aha! result is proved to be working just like XOR operation.

Oh, I also tried to extend the formula to 64 bit:

```python
#!/usr/bin/python
from z3 import *

x = BitVec('x', 64)
y = BitVec('y', 64)
output = BitVec('output', 64)
s = Solver()
s.add(x^y==output)
s.add(((y & x)*0xFFFFFFFE) + (y + x)!=output)
print s.check()
```

Nope, now it says “sat”, meaning, Z3 found at least one counterexample. Oops, it’s because I forgot to extend -2 number to 64-bit value:

```python
#!/usr/bin/python
from z3 import *

x = BitVec('x', 64)
y = BitVec('y', 64)
output = BitVec('output', 64)
s = Solver()
s.add(x^y==output)
s.add(((y & x)*0xFFFFFFFFFFFFFFFE) + (y + x)!=output)
print s.check()
```

Now it says “unsat”, so the formula given by Aha! works for 64-bit code as well.

## 4.1.1 In SMT-LIB form

Now we can rephrase our expression to more suitable form: (x+y−((x&y) << 1)). It also works well in Z3Py:

```python
#!/usr/bin/python
from z3 import *

x = BitVec('x', 64)
y = BitVec('y', 64)
output = BitVec('output', 64)
s = Solver()
s.add(x^y==output)
s.add((x + y - ((x & y)<<1)) != output)
print s.check()
```

Here is how to define it in SMT-LIB way:

```lisp
(declare-const x (_ BitVec 64))
(declare-const y (_ BitVec 64))
(assert
    (not
         (=
            (bvsub
                (bvadd x y)
                (bvshl (bvand x y) (_ bv1 64)))
            (bvxor x y)
         )
     )
)
(check-sat)
```

## 4.1.2 Using universal quantifier

Z3 supports universal quantifier `exists`, which is true if at least one set of variables satistfied underlying condition:

```lisp
(declare-const x (_ BitVec 64))
(declare-const y (_ BitVec 64))
(assert
    (exists ((x (_ BitVec 64)) (y (_ BitVec 64)))
        (not (=
            (bvsub
                (bvadd x y)
                (bvshl (bvand x y) (_ bv1 64))
              )
            (bvxor x y)
         ))
     )
)
(check-sat)
```

It returns “unsat”, meaning, Z3 couldn’t find any counterexample of the equation, i.e., it’s not exist.

This is also known as ∃ in mathematical logic lingo.

Z3 also supports universal quantifier `forall`, which is true if the equation is true for all possible values. So we can rewrite our SMT-LIB example as:

```lisp
(declare-const x (_ BitVec 64))
(declare-const y (_ BitVec 64))
(assert
    (forall ((x (_ BitVec 64)) (y (_ BitVec 64)))
         (=
            (bvsub
                (bvadd x y)
                (bvshl (bvand x y) (_ bv1 64))
              )
            (bvxor x y)
         )
     )
)
(check-sat)
```

It returns “sat”, meaning, the equation is correct for all possible 64-bit `x` and `y` values, like them all were checked.

Mathematically speaking: ∀n∈N (x ⊕ y = (x + y − ((x&y) << 1)))[^3]

## 4.1.3 How the expression works

First of all, binary addition can be viewed as binary XORing with carrying (2.3.2). Here is an example: let’s add 2 (10b) and 2 (10b). XORing these two values resulting 0, but there is a carry generated during addition of two second bits. That carry bit is propagated further and settles at the place of the 3rd bit: 100b. 4 (100b) is hence a final result of addition.

If the carry bits are not generated during addition, the addition operation is merely XORing. For example, let’s add 1 (1b) and 2 (10b). 1 + 2 equals to 3, but 1 ⊕ 2 is also 3.

If the addition is XORing plus carry generation and application, we should eliminate effect of carrying somehow here. The first part of the expression (x+y) is addition, the second ((x&y) << 1) is just calculation of every carry bit which was used during addition. If to subtract carry bits from the result of addition, the only XOR effect is left then.

It’s hard to say how Z3 proves this: maybe it just simplifies the equation down to single XOR using simple Boolean algebra rewriting rules?

## 4.2 Proving bizarre XOR alternative using SAT solver

Now let’s try to prove it using SAT.

We would build an electric circuit for x ⊕ y = −2 ∗ (x&y) + (x + y) like that:

![Figure](media/sat-smt-by-example-p108-199-120.png)

And now we can implement EQ block using XOR and OR:

![Figure](media/sat-smt-by-example-p108-335-120.png)

So it has two parts: generic XOR block and a block which must be equivalent to XOR. Then we compare its outputs using XOR and OR. If outputs of these parts are always equal to each other for all possible x and y, output of the whole block must be 0.

I do other way, I’m trying to find such an input pair, for which output will be 1:

```python
def chk1():
    input_bits=8

    s=SAT_lib.SAT_lib()

    x,y=s.alloc_BV(input_bits),s.alloc_BV(input_bits)
    step1=s.BV_AND(x,y)
    minus_2=[s.const_true]*(input_bits-1)+[s.const_false]
    product=s.multiplier(step1,minus_2)[input_bits:]
    result1=s.adder(s.adder(product, x)[0], y)[0]

    result2=s.BV_XOR(x,y)

    s.fix(s.OR_list(s.BV_XOR(result1, result2)), True)

    if s.solve()==False:
        print ("unsat")
        return
print ("sat")
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(x))
print ("x=%x" % tmp)
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(y))
print ("y=%x" % tmp)
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(step1))
print ("step1=%x" % tmp)
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(product))
print ("product=%x" % tmp)
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(result1))
print ("result1=%x" % tmp)
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(result2))
print ("result2=%x" % tmp)
tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(minus_2))
print ("minus_2=%x" % tmp)
```

The full source code: <https://smt.st/current_tree/proofs/XOR_SAT/XOR_SAT.py>.

SAT solver returns ”unsat”, meaning, it couldn’t find such a pair. In other words, it couldn’t find a counterexample. So the circuit always outputs 0, for all possible inputs, meaning, outputs of two parts are always the same. Modify the circuit, and the program will find such a state, and print it. That circuit also called “miter”. According to Google translate, one meaning of the word is:

a joint made between two pieces of wood or other material at an angle of 90°, such that the line of junction bisects this angle.

It’s also slow, because multiplier block is used: so we use small 8-bit x’s and y’s.

But the whole thing can be rewritten: x ⊕ y = x + y − (x&y) << 1. And subtraction is addition, but with one negated operand. So, x ⊕ y = (−(x&y)) << 1 + (x + y) or x ⊕ y = (x&y) ∗ 2 − (x + y).

![Figure](media/sat-smt-by-example-p109-557-120.png)

`NEG` is negation block, in two’s complement system. It just inverts all bits and adds 1:

```python
def BV_NEG(self, x):
    # invert all bits
    tmp=self.BV_NOT(x)
     # add 1
    one=self.alloc_BV(len(tmp))
self.fix_BV(one,n_to_BV(1, len(tmp)))
return self.adder(tmp, one)[0]
```

Shift by one bit does nothing except rewiring.

That works way faster, and can prove correctness for 64-bit x’s and y’s, or for even bigger input values:

```python
def chk2():
    input_bits=64

    s=SAT_lib.SAT_lib()

    x,y=s.alloc_BV(input_bits),s.alloc_BV(input_bits)
    step1=s.BV_AND(x,y)
    step2=s.shift_left_1(s.BV_NEG(step1))

    result1=s.adder(s.adder(step2, x)[0], y)[0]

    result2=s.BV_XOR(x,y)

    s.fix(s.OR_list(s.BV_XOR(result1, result2)), True)

    if s.solve()==False:
        print ("unsat")
        return

    print ("sat")
    tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(x))
    print ("x=%x" % tmp)
    tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(y))
    print ("y=%x" % tmp)
    tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(step1))
    print ("step1=%x" % tmp)
    tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(step2))
    print ("step2=%x" % tmp)
    tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(result1))
    print ("result1=%x" % tmp)
    tmp=SAT_lib.BV_to_number(s.get_BV_from_solution(result2))
    print ("result2=%x" % tmp)
```

The source code: <https://smt.st/current_tree/proofs/XOR_SAT/XOR_SAT.py>.

## 4.3 Dietz’s formula

One of the impressive examples of Aha! work is finding of Dietz’s formula[^4], which is the code of computing average number of two numbers without overflow (which is important if you want to find average number of numbers like 0xFFFFFF00 and so on, using 32-bit registers).

Taking this in input:

```
int userfun(int x, int y) {     // To find Dietz's formula for
                                 // the floor-average of two
                                // unsigned integers.
   return ((unsigned long long)x + (unsigned long long)y) >>
```

 `1;`

```
}
```

…the Aha! gives this:

```
Found a 4-operation program:
   and   r1,ry,rx
   xor   r2,ry,rx
   shrs  r3,r2,1
   add   r4,r3,r1
   Expr: (((y ^ x) >>s 1) + (y & x))
```

And it works correctly[^5]. But how to prove it?

We will place Dietz’s formula on the left side of equation and x + y/2 (or x + y >> 1) on the right side:

∀n ∈ 0..2^64 − 1.(x&y) + (x ⊕ y) >> 1 = x + y >> 1

One important thing is that we can’t operate on 64-bit values on right side, because result will overflow. So we will zero extend inputs on right side by 1 bit (in other words, we will just 1 zero bit before each value). The result of Dietz’s formula will also be extended by 1 bit. Hence, both sides of the equation will have a width of 65 bits:

```lisp
(declare-const x (_ BitVec 64))
(declare-const y (_ BitVec 64))
(assert
    (forall ((x (_ BitVec 64)) (y (_ BitVec 64)))
         (=
            ((_ zero_extend 1)
                (bvadd
                        (bvand x y)
                        (bvlshr (bvxor x y) (_ bv1 64))
                  )
              )
            (bvlshr
                (bvadd ((_ zero_extend 1) x) ((_zero_extend 1) y))
                (_ bv1 65)
              )
         )
     )
)
(check-sat)
```

Z3 says “sat”.

65 bits are enough, because the result of addition of two biggest 64-bit values has width of 65 bits:

```
0xFF...FF + 0xFF...FF = 0x1FF...FE.
```

As in previous example about XOR equivalent, `(not (= ... ))` and `exists` can also be used here instead of `forall`.

## 4.4 XOR swapping algorithm

This is well-known XOR swap algorithm (which don’t use additional variable). How it works?

```
 1  #!/usr/bin/env python3
 2
 3  from z3 import *
 4
 5  init_X, init_Y=BitVecs('init_X init_Y', 32)
 6
 7  X, Y=init_X, init_Y
 8
 9  X=X^Y
10  Y=Y^X
11  X=X^Y
12
13  print ("X=", X)
14  print ("Y=", Y)
15
16  s=Solver()
17
18  s.add(init_X^init_Y != X^Y)
19  print (s.check())
```

Now we see a final states of X/Y variables:

```
X= init_X ^ init_Y ^ init_Y ^ init_X ^ init_Y
Y= init_Y ^ init_X ^ init_Y
unsat
```

Z3 gave ”unsat”, meaning, it can’t find any counterexample to the last equation (line 18). Hence, the equation is correct and so is the whole algorithm. However, these expressions are simple enough to simplify them, using Z3’s simplify facility:

```
1  #!/usr/bin/env python3
2
3  from z3 import *
4
5  init_X, init_Y=BitVecs('init_X init_Y', 32)
 7  X, Y=init_X, init_Y
 8
 9  X=X^Y
10  Y=Y^X
11  X=X^Y
12
13  print ("X=", simplify(X))
14  print ("Y=", simplify(Y))

   X= init_Y
   Y= init_X
```

### 4.4.1 In SMT-LIB form

```lisp
; tested with Z3 and MK85

; prove that XOR swap algorithm is correct.
; https://en.wikipedia.org/wiki/XOR_swap_algorithm

; initial: X1, Y1
;X2 := X1 XOR Y1
;Y3 := Y1 XOR X2
;X4 := X2 XOR Y3
; prove X1=Y3 and Y1=X4 for all

; must be unsat, of course

; needless to say that other SMT solvers may
; use simplification to prove this, MK85 can't do it,
; it "proves" on SAT level,
; by absence of counterexample to the expressions.

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun x1 () (_ BitVec 32))
(declare-fun y1 () (_ BitVec 32))
(declare-fun x2 () (_ BitVec 32))
(declare-fun y3 () (_ BitVec 32))
(declare-fun x4 () (_ BitVec 32))

(assert (= x2 (bvxor x1 y1)))
(assert (= y3 (bvxor y1 x2)))
(assert (= x4 (bvxor x2 y3)))

(assert (not (and (= x4 y1) (= y3 x1))))

(check-sat)
```

Using plus and minus operations instead of XOR (diff):

```lisp
; tested with Z3 and MK85

; prove that XOR swap algorithm
; (using addition/subtraction) is correct.
; https://en.wikipedia.org/wiki/XOR_swap_algorithm

; initial: X1, Y1
;X2 := X1 ADD Y1
;Y3 := X2 SUB Y1
;X4 := X2 SUB Y3
; prove X1=Y3 and Y1=X4 for all

; must be unsat, of course

; needless to say that other SMT solvers may
; use simplification to prove this, MK85 can't do it,
; it "proves" on SAT level,
; by absence of counterexample to the expressions.

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun x1 () (_ BitVec 32))
(declare-fun y1 () (_ BitVec 32))
(declare-fun x2 () (_ BitVec 32))
(declare-fun y3 () (_ BitVec 32))
(declare-fun x4 () (_ BitVec 32))

(assert (= x2 (bvadd x1 y1)))
(assert (= y3 (bvsub x2 y1)))
(assert (= x4 (bvsub x2 y3)))

(assert (not (and (= x4 y1) (= y3 x1))))

(check-sat)
```

And using arbitrary precision integer (`QF_LIA` theory):

```lisp
; tested with Z3

; prove that XOR swap algorithm
; (using addition/subtraction) is correct.
; https://en.wikipedia.org/wiki/XOR_swap_algorithm

; initial: X1, Y1
;X2 := X1 ADD Y1
;Y3 := X2 SUB Y1
;X4 := X2 SUB Y3
; prove X1=Y3 and Y1=X4 for all
; must be unsat, of course

(set-logic QF_LIA)
(set-info :smt-lib-version 2.0)

(declare-fun x1 () Int)
(declare-fun y1 () Int)
(declare-fun x2 () Int)
(declare-fun y3 () Int)
(declare-fun x4 () Int)

(assert (= x2 (+ x1 y1)))
(assert (= y3 (- x2 y1)))
(assert (= x4 (- x2 y3)))

(assert (not (and (= x4 y1) (= y3 x1))))

(check-sat)
```

## 4.5 Simplifying long and messy expressions using Z3

SMT solvers can optimize whatever you give them at input, and the results of that step can be obtained at the API side.

```python
#!/usr/bin/env python3
from z3 import *

x = Int('x')
y = Int('y')
print (simplify(x + y + 2*x + 3))
print (simplify(x < y + x + 2))
print (simplify(And(x + 1 >= 3, x**2 + x**2 + y**2 + 2>= 5)))
```

*Listing 4.1: The result*

```
3 + 3*x + y
Not(y <= -2)
And(x >= 2, 2*x**2 + y**2 >= 3)
```

Sometimes, that step is used by all sorts of code deobfuscation tools... Another interesting tool I used is `BooleanMinimize` function in Wolfram Mathematica[^6].

## 4.6 Simplifying long and messy expressions using Mathematica and Z3

…which can be results of Hex-Rays and/or manual rewriting.

I’ve added to my RE4B book about Wolfram Mathematica capabilities to minimize expressions[^7].

Today I stumbled upon this Hex-Rays output:

```
if ( ( x != 7 || y!=0 ) && (x < 6 || x > 7) )
{
         ...
};
```

Both Mathematica and Z3 (using “simplify” command) can’t make it shorter, but I’ve got that gut feeling there is something redundant.

Let’s take a look at the right part of the expression. If x must be less than 6 OR greater than 7, then it can hold any value except 6 AND 7, right? So I can rewrite this manually:

```
if ( ( x != 7 || y!=0 ) && x != 6 && x != 7) )
{
         ...
};
```

And this is what Mathematica can simplify:

```
In[]:= BooleanMinimize[(x != 7 || y != 0) && (x != 6 && x != 7)]
Out[]:= x != 6 && x != 7
```

y gets reduced.

But am I really right? And why Mathematica and Z3 didn’t simplify this at first place?

I can use Z3 to prove that these expressions are equal to each other:

```python
#!/usr/bin/env python3

from z3 import *

x=Int('x')
y=Int('y')

s=Solver()

exp1=And(Or(x!=7, y!=0), Or(x<6, x>7))
exp2=And(x!=6, x!=7)

s.add(exp1!=exp2)

# no luck, the expression can't be simplified:
print (simplify(exp1))
print (s.check())
#print (s.model())
```

Z3 can’t find counterexample, so it says “unsat”, meaning, these expressions are equivalent to each other. So I’ve rewritten this expression in my code, tests has been passed, etc.

Yes, using both Mathematica and Z3 is overkill, and this is basic boolean algebra, but after ≈ 10 hours of sitting at a front of computer you can make really dumb mistakes, and additional proof that your piece of code is correct is never unwanted.

## 4.7 Bit reverse function

This is quite popular function. Unfortunately, such a hackish code is error-prone, an unnoticed typo can easily creep in.

```
#define __constant_bitrev32(x)    \
({                                     \
    u32 _x = x;                   \
    _x = (_x >> 16) | (_x << 16); \
    _x = ((_x & (u32)0xFF00FF00UL) >> 8) | ((_x & (u32)0x00FF00FFUL) << 8); \
    _x = ((_x & (u32)0xF0F0F0F0UL) >> 4) | ((_x & (u32)0x0F0F0F0FUL) << 4); \
    _x = ((_x & (u32)0xCCCCCCCCUL) >> 2) | ((_x & (u32)0x33333333UL) << 2); \
    _x = ((_x & (u32)0xAAAAAAAAUL) >> 1) | ((_x & (u32)0x55555555UL) << 1); \
    _x;                                                         \
})
```

( <https://github.com/torvalds/linux/blob/master/include/linux/bitrev.h> )

While you can check all possible 32-bit values in brute-force manner, this is infeasible for 64-bit function(s).

As before, I’m not proving here the function is ”correct” in some sense, but I’m proving equivalence of two functions: `bitrev64()` and `bitrev64_unoptimized()`, which uses `bitrev32()`, which in turn uses `bitrev16()`, etc...

```python
#!/usr/bin/python3

from z3 import *

# from Henry Warren's "Hacker's Delight", Chapter 7
# Or: https://github.com/torvalds/linux/blob/master/include/linux/bitrev.h

# default right shift in Z3 is arithmetical,
# so I'm using Z3's LShR() function here, which is logical shift right

def bitrev8(x):
    x = LShR(x, 4) | (x << 4)
    x = LShR(x & 0xCC, 2) | ((x & 0x33) << 2)
    x = LShR(x & 0xAA, 1) | ((x & 0x55) << 1)
    return x

# these "unoptimized" versions are constructed like a Russian doll...

def bitrev16_unoptimized(x):
    return (bitrev8(x & 0xff) << 8) | (bitrev8(LShR(x, 8)))

def bitrev32_unoptimized(x):
    return (bitrev16_unoptimized(x & 0xffff) << 16) | (bitrev16_unoptimized(LShR(x, 16)))

def bitrev32(x):
    x = LShR(x, 16) | (x << 16)
    x = LShR(x & 0xFF00FF00, 8) | ((x & 0x00FF00FF) << 8)
    x = LShR(x & 0xF0F0F0F0, 4) | ((x & 0x0F0F0F0F) << 4)
    x = LShR(x & 0xCCCCCCCC, 2) | ((x & 0x33333333) << 2)
    x = LShR(x & 0xAAAAAAAA, 1) | ((x & 0x55555555) << 1)
    return x

def bitrev64_unoptimized(x):
    # both versions must work:
    return (bitrev32_unoptimized(x & 0xffffffff) << 32) | bitrev32_unoptimized(LShR(x, 32))
    #return (bitrev32(x & 0xffffffff) << 32) | bitrev32(LShR(x, 32))

# copypasted from CADO-NFS 2.3.0, http://cado-nfs.gforge.inria.fr/download.html
def bitrev64 (a):
    a = LShR(a, 32) ^ (a << 32)
    m = 0x0000ffff0000ffff
    a = (LShR(a, 16) & m) ^ ((a << 16) & ∼m)
    m = 0x00ff00ff00ff00ff
    a = (LShR(a, 8) & m) ^ ((a << 8) & ∼m)
    m = 0x0f0f0f0f0f0f0f0f
    a = (LShR(a, 4) & m) ^ ((a << 4) & ∼m)
    m = 0x3333333333333333
    a = (LShR(a, 2) & m) ^ ((a << 2) & ∼m)
    m = 0x5555555555555555
    a = (LShR(a, 1) & m) ^ ((a << 1) & ∼m)
    return a

s=Solver()

x=BitVec('x', 64)

# tests.
# uncomment any.
# must be "unsat" in each case.

s.add(bitrev64(bitrev64_unoptimized(x))!=x)

# these are involutory functions, i.e., f(f(x))=x
#s.add(bitrev64_unoptimized(bitrev64_unoptimized(x))!=x)
#s.add(bitrev64(bitrev64(x))!=x)

# must be "unsat", no counterexample found
print (s.check())
```

The problem is easy enough to be solved using my toy MK85 bitblaster, with only tiny modifications:

```python
#!/usr/bin/python3

from MK85 import *

# MK85 uses logical shift right for Python operator >>,
# so here is it as is...

def bitrev32(x):
    x = (x >> 16) | (x << 16)
    x = ((x & 0xFF00FF00) >> 8) | ((x & 0x00FF00FF) << 8)
    x = ((x & 0xF0F0F0F0) >> 4) | ((x & 0x0F0F0F0F) << 4)
    x = ((x & 0xCCCCCCCC) >> 2) | ((x & 0x33333333) << 2)
    x = ((x & 0xAAAAAAAA) >> 1) | ((x & 0x55555555) << 1)
    return x

def bitrev64_unoptimized(x):
    return (bitrev32(x & 0xffffffff) << 32) | bitrev32(x >>
```

 `32)`

```python
s=MK85(verbose=0)
def bitrev64 (a):
    a = (a >> 32) ^ (a << 32)
    m = 0x0000ffff0000ffff
    a = ((a >> 16) & m) ^ ((a << 16) & ∼m)
    m = 0x00ff00ff00ff00ff
    a = ((a >> 8) & m) ^ ((a << 8) & ∼m)
    m = 0x0f0f0f0f0f0f0f0f
    a = ((a >> 4) & m) ^ ((a << 4) & ∼m)
    m = 0x3333333333333333
    a = ((a >> 2) & m) ^ ((a << 2) & ∼m)
    m = 0x5555555555555555
    a = ((a >> 1) & m) ^ ((a << 1) & ∼m)
    return a

x=s.BitVec('x', 64)
y=s.BitVec('y', 64)

# tests.

# check this:
#s.add(bitrev64_unoptimized(x)!=bitrev64(x))

# or this:
s.add(bitrev64(x)==y)
s.add(bitrev64(y)!=x)

# must be False:
print (s.check())
```

## 4.8 Proving sorting network correctness

Sorting networks are highly popular in electronics, GPGPU and even in SAT encodings: <https://en.wikipedia.org/wiki/Sorting_network>.

Especially bitonic sorters, which are also sorting networks: <https://en.wikipedia.org/wiki/Bitonic_sorter>.

Its popularity is probably related to the fact they can be parallelized easily. They are relatively easy to construct, but, finding a smallest possible is a challenge.

There is small 4-input 5-comparator sorting network I took from the <https://bertdobbelaere.github.io/sorting_networks.html> website:

![Figure 4.1: Small 4-input sorting network](media/sat-smt-by-example-p119-613-240.png)

*Figure 4.1: Small 4-input sorting network*

This is combinatorial circuit, each connection is a comparator+swapper, it swaps if one of input values is bigger and passes output to the next level.

It’s extremely easy to prove its correctness using Z3 SMT solver. We just construct network out of comparators/swappers and asking Z3 to find counterexample, for which the output of the network will not be sorted. And it can’t, meaning, output’s state is always sorted, no matter what values are plugged into inputs.

```python
#!/usr/bin/env python3
from z3 import *

# from https://bertdobbelaere.github.io/sorting_networks
```

 `.html`

```python
data=[
[(0,2),(1,3)],
[(0,1),(2,3)],
[(1,2)]]

order=max(map(max, map(max, data)))+1

s=Solver()

inputs=[Int('input_%d' % i) for i in range(order)]

def Z3_min (a, b):
    return If(a<b, a, b)

def Z3_max (a, b):
    return If(a>b, a, b)

def comparator (a, b):
    return (Z3_min(a, b), Z3_max(a, b))

tmp=inputs
for layer in data:
    for pair in layer:
        x=["|"]*order
        tmp2=tmp
        first, second = pair
        one, two=comparator(tmp[first], tmp[second])
        tmp2[first], tmp2[second]=one, two
        tmp=tmp2
        x[first]=x[second]="+"
        print ("".join(x))

for t in tmp:
    print (t)
    print ("")

# construct expression like
# And(..., k[2]>=k[1], k[1]>=k[0])
expr=[(tmp[k+1]>=tmp[k]) for k in range(order-1)]

# True if everything works correctly:
correct=And(*expr)

# we want to find inputs for which correct==False:
s.add(Not(correct))

print (s.check()) # must be unsat
```

( The full source code: <https://smt.st/current_tree/proofs/sorting_network/4.py>. ) It’s interesting, what Z3Py expression we’ve got at each of 4 outputs:

```
+|+|
|+|+
++||
||++
|++|
If(If(input_0 < input_2, input_0, input_2) <
   If(input_1 < input_3, input_1, input_3),
   If(input_0 < input_2, input_0, input_2),
   If(input_1 < input_3, input_1, input_3))

If(If(If(input_0 < input_2, input_0, input_2) >
      If(input_1 < input_3, input_1, input_3),
      If(input_0 < input_2, input_0, input_2),
      If(input_1 < input_3, input_1, input_3)) <
   If(If(input_0 > input_2, input_0, input_2) <
      If(input_1 > input_3, input_1, input_3),
      If(input_0 > input_2, input_0, input_2),
      If(input_1 > input_3, input_1, input_3)),
   If(If(input_0 < input_2, input_0, input_2) >
      If(input_1 < input_3, input_1, input_3),
      If(input_0 < input_2, input_0, input_2),
      If(input_1 < input_3, input_1, input_3)),
   If(If(input_0 > input_2, input_0, input_2) <
      If(input_1 > input_3, input_1, input_3),
      If(input_0 > input_2, input_0, input_2),
      If(input_1 > input_3, input_1, input_3)))

If(If(If(input_0 < input_2, input_0, input_2) >
      If(input_1 < input_3, input_1, input_3),
      If(input_0 < input_2, input_0, input_2),
      If(input_1 < input_3, input_1, input_3)) >
   If(If(input_0 > input_2, input_0, input_2) <
      If(input_1 > input_3, input_1, input_3),
      If(input_0 > input_2, input_0, input_2),
      If(input_1 > input_3, input_1, input_3)),
   If(If(input_0 < input_2, input_0, input_2) >
      If(input_1 < input_3, input_1, input_3),
      If(input_0 < input_2, input_0, input_2),
      If(input_1 < input_3, input_1, input_3)),
   If(If(input_0 > input_2, input_0, input_2) <
      If(input_1 > input_3, input_1, input_3),
      If(input_0 > input_2, input_0, input_2),
      If(input_1 > input_3, input_1, input_3)))

If(If(input_0 > input_2, input_0, input_2) >
   If(input_1 > input_3, input_1, input_3),
   If(input_0 > input_2, input_0, input_2),
   If(input_1 > input_3, input_1, input_3))

unsat
```

The first and the last are shorter than the 2nd and the 3rd, they are just min(min(min(a,b),c),d) and max(max(max(a,b),c),d).

However, bruteforce is easy too: finding all permutations of [1,2,3,4] range is 4!=24 ways. Checking them all is easy.

Now something serious, from the same source:

![Figure 4.2: 32-input sorting network, 185 comparators](media/sat-smt-by-example-p122-383-120.png)

*Figure 4.2: 32-input sorting network, 185 comparators*

<https://smt.st/current_tree/proofs/sorting_network/32.py> Proving it takes 20m on Intel(R) Core(TM) i7-2760QM CPU @ 2.40GHz Bruteforce is infeasible, 32! ≈ 2.63 ⋅ 10^35.

Another example in this book related to sorting networks: cracking minesweeper with it (3.10.5).

## 4.9 ITE example

From [Daniel Kroening and Ofer Strichman — “Decision Procedures, An Algorithmic Point of View”, 2ed]:

```lisp
Problem 2.3 (modeling: program equivalence).
Show that the two if-then-else expressions below areequivalent:

!(a || b) ? h : !(a == b) ? f : g

!(!a || !b) ? g : (!a && !b) ? h : f

You can assume that the variables have only one bit.

; tested with MK85 and Z3

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun a () Bool)
(declare-fun b () Bool)
(declare-fun f () Bool)
(declare-fun g () Bool)
(declare-fun h () Bool)

(declare-fun out1 () Bool)
(declare-fun out2 () Bool)

(assert (=(ite (not (or a b)) h (ite (not (= a b)) f g))out1))
(assert (=(ite (not (or (not a) (not b))) g (ite (and (not a) (not b)) h f)) out2))

; find counterexample:
(assert (distinct out1 out2))

; must be unsat (no counterexample):
(check-sat)
```

## 4.10 Branchless abs()

Prove that branchless abs() function from the Henry Warren 2ed, ”2-4 Absolute Value Function” is correct:

```lisp
; tested with Z3 and MK85

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)
(declare-fun x () (_ BitVec 32))

; result1=abs(x), my version:
(declare-fun result1 () (_ BitVec 32))

(assert (= result1 (ite (bvslt x #x00000000) (bvneg x) x
```

 `)))`

```lisp
; from Henry Warren book.
; y = x>>s 31
; result2=(x xor y) - y
(declare-fun y () (_ BitVec 32))
(declare-fun result2 () (_ BitVec 32))

(assert (= y (bvashr x (_ bv31 32))))
(assert (= result2 (bvsub (bvxor x y) y)))

(assert (distinct result1 result2))

; must be unsat:
(check-sat)
```

## 4.11 Proving branchless min/max functions are correct

... from <https://graphics.stanford.edu/~seander/bithacks.html#IntegerMinOrMax>. Which are, min(x,y) = y ⊕ ((x ⊕ y) ∧ (−(x < y))) And max(x,y) = x ⊕ ((x ⊕ y) ∧ (−(x < y)))

```lisp
; tested with MK85 and Z3

; unsigned version
(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun x () (_ BitVec 32))
(declare-fun y () (_ BitVec 32))

(declare-fun min1 () (_ BitVec 32))
(declare-fun max1 () (_ BitVec 32))

; this is our min/max functions, "reference" ones:
(assert (= min1 (ite (bvule x y) x y)))
(assert (= max1 (ite (bvuge x y) x y)))

(declare-fun min2 () (_ BitVec 32))
(declare-fun max2 () (_ BitVec 32))
; functions we will "compare" against:

; y ^ ((x ^ y) & -(x < y)); // min(x, y)
(assert (= min2
    (bvxor
         y
        (bvand
            (bvxor x y)
            (bvneg (ite (bvult x y) #x00000001 #x00000000))
         )
     )
))

; x ^ ((x ^ y) & -(x < y)); // max(x, y)
(assert (= max2
    (bvxor
         x
        (bvand
            (bvxor x y)
            (bvneg (ite (bvult x y) #x00000001 #x00000000))
         )
     )
))

; find any set of variables
; for which min1!=min2 or max1!=max2
(assert (or
    (not (= min1 min2))
    (not (= max1 max2))
))

; must be unsat (no counterexample)
(check-sat)

; tested with MK85 and Z3

; signed version
(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun x () (_ BitVec 32))
(declare-fun y () (_ BitVec 32))

(declare-fun min1 () (_ BitVec 32))
(declare-fun max1 () (_ BitVec 32))
; this is our min/max functions, "reference" ones:
(assert (= min1 (ite (bvsle x y) x y)))
(assert (= max1 (ite (bvsge x y) x y)))

(declare-fun min2 () (_ BitVec 32))
(declare-fun max2 () (_ BitVec 32))

; functions we will "compare" against:

; y ^ ((x ^ y) & -(x < y)); // min(x, y)
(assert (= min2
    (bvxor
         y
        (bvand
            (bvxor x y)
            (bvneg (ite (bvslt x y) #x00000001 #x00000000))
         )
     )
))

; x ^ ((x ^ y) & -(x < y)); // max(x, y)
(assert (= max2
    (bvxor
         x
        (bvand
            (bvxor x y)
            (bvneg (ite (bvslt x y) #x00000001 #x00000000))
         )
     )
))

; find any set of variables
; for which min1!=min2 or max1!=max2
(assert (or
    (not (= min1 min2))
    (not (= max1 max2))
))

; must be unsat (no counterexample)
(check-sat)
```

## 4.12 Proving “Determine if a word has a zero byte” bit twiddling hack

... which is:

```
#define haszero(v) (((v) - 0x01010101UL) & ∼(v) & 0x80808080UL)
```

( <https://graphics.stanford.edu/~seander/bithacks.html#ZeroInWord> )

The expression returns zero if there are no zero bytes in 32-bit word, or nonzero, if at least one is present. Here we prove that it’s correct for all possible 32-bit words.

```lisp
; checked with Z3 and MK85

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun v () (_ BitVec 32))
(declare-fun out () (_ BitVec 32))

; (((v) - 0x01010101UL) & ∼(v) & 0x80808080UL)
(assert (= out (bvand
    (bvsub v #x01010101)
    (bvnot v) #x80808080)))

(declare-fun HasZeroByte () Bool)

(assert (= HasZeroByte
     (or
        (= (bvand v #xff000000) #x00000000)
        (= (bvand v #x00ff0000) #x00000000)
        (= (bvand v #x0000ff00) #x00000000)
        (= (bvand v #x000000ff) #x00000000))))

; at least one zero byte must be present
(assert HasZeroByte)

; out==0
(assert (= out #x00000000))

; must be unsat (no counterexample)
(check-sat)
```

## 4.13 Arithmetical shift bit twiddling hack

Prove that `((x+0x80000000) >>u n) - (0x80000000 >>u n)` works like arithmetical shift (`bvashr` function in SMT-LIB or `SAR` x86 instruction).

[See also: Henry Warren 2ed, 2-7 Shift Right Signed from Unsigned.] Also, check if I implemented signed shift right correctly in my MK85: <https://smt.st/current_tree/proofs/bvashr_part.c> In other words, we prove equivalence of the expression above and my implementation.

```lisp
; tested with MK85 and Z3

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun x () (_ BitVec 32))
(declare-fun n () (_ BitVec 32))
(declare-fun result1 () (_ BitVec 32))
(declare-fun result2 () (_ BitVec 32))

(assert (bvule n (_ bv31 32)))

(assert (= result1 (bvashr x n)))

; ((x+0x80000000) >>u n) - (0x80000000 >>u n)
(assert (= result2
    (bvsub
        (bvlshr (bvadd x #x80000000) n)
        (bvlshr #x80000000 n)
     )
))

(assert (distinct result1 result2))

; must be unsat:
(check-sat)
```

## 4.14 Proving several floor()/ceiling() properties using Z3

I’ve found couple problems in [James L. Hein – Discrete Structures, Logic, and Computability]. First is:

Find numbers x and y such that floor(x + y) != floor(x) + floor(y) and ceiling(x + y) != ceiling(x) + ceiling(y).

I can emulate real numbers using fixed point arithmetic over bitvectors. In a 16-bit variable, high 8-bit part will be integer part and low 8-bit part is fractional part. This is also called Q8.8[^8].

floor() function is simple — just zero fractional part (low 8 bits). ceiling() function — if something is present in fractional part (low 8 bits), increment high 8 bits.

```python
#!/usr/bin/env python3
from z3 import *

# Find numbers x and y such that
# floor(x + y) != floor(x) + floor(y) and
# ceiling(x + y) != ceiling(x) + ceiling(y).

def floor(x):
    return x&0xff00

def ceiling(x):
    return If((x&0xff)!=0, (x&0xff00)+0x100, x)

s=Solver()

x,y = BitVecs('x y', 16)

s.add(floor(x+y) != floor(x) + floor(y))
s.add(ceiling(x+y) != ceiling(x) + ceiling(y))

print (s.check())
m=s.model()

_x=m[x].as_long()
_y=m[y].as_long()
print ("x=0x%04x or %f" % (_x, float(_x)/0x100))
print ("y=0x%04x or %f" % (_y, float(_y)/0x100))
```

*Listing 4.2: Output*

```
sat
x=0x03e0 or 3.875000
y=0x3f20 or 63.125000
```

Let’s check this in Wolfram Mathematica:

*Listing 4.3: Output of Wolfram Mathematica*

```
In[]:= x = 3.875;

In[]:= y = 63.125;

In[]:= {Floor[x + y], Floor[x] + Floor[y]}
Out[]= {67, 66}

In[]:= {Ceiling[x + y], Ceiling[x] + Ceiling[y]}
Out[]= {67, 68}
```

The second problem:

```python
#!/usr/bin/env python3
from z3 import *

# Find the values of x that satisfy
# each of the following equations.
# a. ceiling((x - 1)/2) = floor(x/2)
# b. ceiling((x - 1)/3) = floor(x/3)

def floor(x):
    return x&0xff00

def ceiling(x):
    return If((x&0xff)!=0, (x&0xff00)+0x100, x)

s=Solver()

x = BitVec('x', 16)

# 1 in Q8.8 is just 0x0100 or 1<<8
s.add(ceiling((x-0x100)/2) == floor(x/2))
#s.add(ceiling((x-0x100)/3) == floor(x/3))

print (s.check())
m=s.model()

_x=m[x].as_long()
print ("x=0x%04x or %f" % (_x, float(_x)/0x100))
```

*Listing 4.4: Output for (a)*

```
sat
x=0x4000 or 64.000000
```

*Listing 4.5: Output for (b)*

```
sat
x=0x0000 or 0.000000
```

The next problem (unsat for all).

IFF[^9] is just ”==” in Z3, so to find counterexample (if any), we just use ”!=”.

```python
#!/usr/bin/env python3
from z3 import *

"""
Prove each of the following statements about
inequalities with the floor and ceiling,
where x is a real number and n is an integer.
a. floor(x) < n iff x < n.
b. n < ceiling(x) iff n < x.
c. n <= floor(x) iff n <= x.
d. floor(x) <= n iff x <= n.
"""

def floor(x):
    return x&0xff00
def ceiling(x):
    return If((x&0xff)!=0, (x&0xff00)+0x100, x)

s=Solver()

x = BitVec('x', 16)
n = BitVec('n', 16)

# n is always integer, it has no fraction
s.add((n&0xff)==0)

# prevent integer overflow, x and n must be positive
s.add(x<0x8000)
s.add(n<0x8000)

s.add((floor(x) < n) != (x < n)) # a
#s.add((n < ceiling(x)) != (n < x)) # b
#s.add((n <= floor(x)) != (n <= x)) # c
#s.add((floor(x) <= n) != (x <= n)) # d

# must be unsat for a/b/c/d
print (s.check())
```

Problem 4, also unsat for all:

```python
#!/usr/bin/env python3
from z3 import *

"""
Prove each statement, where n is an integer.
a. ceiling(n/2) = floor((n + 1)/2)
b. floor(n/2) = ceiling((n - 1)/2)
"""

def floor(x):
    return x&0xff00

def ceiling(x):
    return If((x&0xff)!=0, (x&0xff00)+0x100, x)

s=Solver()

n = BitVec('n', 16)

# n is always integer, it has no fraction
s.add((n&0xff)==0)

# prevent integer overflow, n is always positive
s.add(n<0x8000)

s.add(ceiling(n/2) != (floor((n+0x100)/2))) # a
#s.add(floor(n/2) != (ceiling((n-0x100)/2))) # b

# must be unsat for a/b
print (s.check())
```

## 4.15 Proving equivalence of two functions using CBMC and Z3 SMT-solver

... while reading the “Beautiful Code” book, the 5th chapter (“... Lessons from Designing XML Verifiers”) by Elliotte Rusty Harold, I’ve found this piece of code (it’s like isdigit() for Unicode):

```
bool isXMLDigit(unsigned int c)
{
    if (c >= 0x0030 && c <= 0x0039) return true; // ASCII
    if (c >= 0x0660 && c <= 0x0669) return true; // arabic
    if (c >= 0x06F0 && c <= 0x06F9) return true; // arabic
    if (c >= 0x0966 && c <= 0x096F) return true; // Devanagari

    if (c >= 0x09E6 && c <= 0x09EF) return true;

    if (c >= 0x0A66 && c <= 0x0A6F) return true; // Gurmukhi?
    if (c >= 0x0AE6 && c <= 0x0AEF) return true;

    if (c >= 0x0B66 && c <= 0x0B6F) return true;
    if (c >= 0x0BE7 && c <= 0x0BEF) return true;
    if (c >= 0x0C66 && c <= 0x0C6F) return true;

    if (c >= 0x0CE6 && c <= 0x0CEF) return true;
    if (c >= 0x0D66 && c <= 0x0D6F) return true;
    if (c >= 0x0E50 && c <= 0x0E59) return true;

    if (c >= 0x0ED0 && c <= 0x0ED9) return true;
    if (c >= 0x0F20 && c <= 0x0F29) return true; // Tibetan?

    return false;
}
```

... which was then optimized by the author:

```
bool isXMLDigit_optimized(unsigned int c)
{
    if (c < 0x0030) return false; if (c <= 0x0039) return true;
    if (c < 0x0660) return false; if (c <= 0x0669) return true;
    if (c < 0x06F0) return false; if (c <= 0x06F9) return true;
    if (c < 0x0966) return false; if (c <= 0x096F) return true;

    if (c < 0x09E6) return false; if (c <= 0x09EF) return true;
    if (c < 0x0A66) return false; if (c <= 0x0A6F) return true;
    if (c < 0x0AE6) return false; if (c <= 0x0AEF) return true;

    if (c < 0x0B66) return false; if (c <= 0x0B6F) return true;
    if (c < 0x0BE7) return false; if (c <= 0x0BEF) return true;
    if (c < 0x0C66) return false; if (c <= 0x0C6F) return true;

    if (c < 0x0CE6) return false; if (c <= 0x0CEF) return true;
    if (c < 0x0D66) return false; if (c <= 0x0D6F) return true;
    if (c < 0x0E50) return false; if (c <= 0x0E59) return true;
    if (c < 0x0ED0) return false; if (c <= 0x0ED9) return true;
    if (c < 0x0F20) return false; if (c <= 0x0F29) return true;

    return false;
}
```

You see, the problem with such hackish solution is that they are prone to bugs. A small unnoticed (for a long period of time) typo can ruin everything.

### 4.15.1 CBMC

I am adding this function:

```c
void check(unsigned int c)
{
    assert (isXMLDigit_optimized(c) == isXMLDigit(c));
};
```

And asking CBMC to find such an input so that assert() would stop:

```console
$ cbmc --trace --function check isXMLdigit.c

...

** Results:
[check.assertion.1] assertion isXMLDigit_optimized(c) ==isXMLDigit(c): SUCCESS

** 0 of 1 failed (1 iteration)
VERIFICATION SUCCESSFUL
```

Try to alter any line or constant in any function and ...

```
** Results:
[check.assertion.1] assertion isXMLDigit_optimized(c) == isXMLDigit(c): FAILURE

Trace for check.assertion.1:

State 17 file isXMLdigit_bug.c line 64 thread 0
----------------------------------------------------
  INPUT c: 2534u (00000000 00000000 00001001 11100110)

State 20 file isXMLdigit_bug.c line 64 thread 0
----------------------------------------------------
  c=2534u (00000000 00000000 00001001 11100110)

State 24 file isXMLdigit_bug.c line 66 function check thread 0
----------------------------------------------------
  c=2534u (00000000 00000000 00001001 11100110)

State 42 file isXMLdigit_bug.c line 66 function check thread 0
----------------------------------------------------
  c=2534u (00000000 00000000 00001001 11100110)

Violated property:
  file isXMLdigit_bug.c line 66 function check
assertion isXMLDigit_optimized(c) == isXMLDigit(c)
return_value_isXMLDigit_optimized == return_value_isXMLDigit
```

c=2534 is an input leading to crash.

### 4.15.2 Z3 SMT-solver

But I also wanted to know if I can convert all this into propositional logic form and check equivalence using SMT solver.

I would add two types of boolean variables. ”c”-variables for conditions. ”p”- variables are like ”points”. Each ”point” is true if execution flow reaches this point for the corresponding input.

```
bool isXMLDigit(unsigned int c)
{
/*p1.1*/ if (/*c1*/ c>=0x0030 && c<=0x0039) /*p1.2*/ return true;/*p1.3*/
/*p2.1*/ if (/*c2*/ c>=0x0660 && c<=0x0669) /*p2.2*/ return true;/*p2.3*/

...

/*p15.1*/if (/*c15*/c>=0x0F20 && c<=0x0F29) /*p15.2*/return true;/*p15.3*/
/*p16*/
return false;
}
```

p1.1 is always true (we get there for any input). p1.2 is true if p1.1 is true AND c1 condition is true. p1.3 is true if p1.1 is true AND p1.2 is false (as if no ”return true” has been executed). On the next line, p2.1 is a synonym for p1.3.

The function returns false IFF p16==true. The function returns true IFF (p1.2 OR p2.2 OR ... OR p15.2).

Here is how I model this using SMT-LIB 2.0 LISPy language:

```lisp
; /*p1.1*/ if (/*c1*/ c>=0x0030 && c<=0x0039) /*p1.2*/ return true;/*p1.3*/

(assert (= f1_p1_1 true)) ; always
(assert (= f1_c1 (and (bvuge f1_c #x0030) (bvule f1_c #x0039))))
(assert (= f1_p1_2 (and f1_p1_1 f1_c1)))
(assert (= f1_p1_3 (and f1_p1_1 (not f1_p1_2))))

; /*p2.1*/ if (/*c2*/ c>=0x0660 && c<=0x0669) /*p2.2*/ return true;/*p2.3*/

(assert (= f1_p2_1 f1_p1_3))
(assert (= f1_c2 (and (bvuge f1_c #x0660) (bvule f1_c #x0669))))
(assert (= f1_p2_2 (and f1_p2_1 f1_c2)))
(assert (= f1_p2_3 (and f1_p2_1 (not f1_p2_2))))

...

; f1() returns false IFF f1_p16
(assert (= f1_returns_false f1_p16))

; f1() return true IFF f1_p1_2 OR f1_p2_2 OR ... OR f1_p15_2
(assert (= f1_returns_true (or f1_p1_2 f1_p2_2 f1_p3_2 f1_p4_2 f1_p5_2 f1_p6_2f1_p7_2 f1_p8_2 f1_p9_2
f1_p10_2 f1_p11_2 f1_p12_2 f1_p13_2 f1_p14_2 f1_p15_2)))
```

Yes, Z3Py could be used, but I chose not to contaminate it by Python syntax yet, to get a clearer representation of propositional logic equation.

The optimized version of the function is a bit more complex:

<https://smt.st/current_tree/proofs/isXML/1.c> How I model it in SMT:

```lisp
; /*p1.1*/ if (/*c1.1*/ c<0x0030) /*p1.2*/ return false; /*p1.3*/ if (/*c1.2*/ c<=0x0039) /*p1.4*/ returntrue;/*p1.5*/

(assert (= f2_p1_1 true)) ; always
(assert (= f2_c1_1 (bvult f2_c #x0030)))
(assert (= f2_p1_2 (and f2_p1_1 f2_c1_1)))
(assert (= f2_p1_3 (and f2_p1_1 (not f2_p1_2))))
(assert (= f2_c1_2 (bvule f2_c #x0039)))
(assert (= f2_p1_4 (and f2_p1_3 f2_c1_2)))
(assert (= f2_p1_5 (and f2_p1_1 (not f2_p1_4))))

; /*p2.1*/ if (/*c2.1*/ c<0x0660) /*p2.2*/ return false; /*p2.3*/ if (/*c2.2*/ c<=0x0669) /*p2.4*/ returntrue;/*p2.5*/

(assert (= f2_p2_1 f2_p1_5))
(assert (= f2_c2_1 (bvult f2_c #x0660)))
(assert (= f2_p2_2 (and f2_p2_1 f2_c2_1)))
(assert (= f2_p2_3 (and f2_p2_1 (not f2_p2_2))))
(assert (= f2_c2_2 (bvule f2_c #x0669)))
(assert (= f2_p2_4 (and f2_p2_3 f2_c2_2)))
(assert (= f2_p2_5 (and f2_p2_1 (not f2_p2_4))))
```

And at the very end, I’m asking for such an input for both function, for which their outputs would differ:

```lisp
(assert (= f1_c f2_c))
(assert (or
    (not (= f1_returns_false f2_returns_false))
    (not (= f1_returns_true f2_returns_true))))
```

No, Z3, CVC4 and Boolector can’t find such an input, giving `unsat`. The problem is small enough to be tackled by my toy-level MK85 bitblaster. Alter any constant, and SMT solver would find such an input.

Perhaps, this is what CBMC doing internally, if I understand all the things correctly.

### 4.15.3 The files

<https://smt.st/current_tree/proofs/isXML/files>

### 4.15.4 But bruteforce?

You see, you can enumerate all 16-bit inputs effortlessly. Yes, but this is a simple example itself.

[^1]: <http://www.hackersdelight.org/>
[^2]: <http://en.wikipedia.org/wiki/Superoptimization>
[^3]: ∀ means equation must be true for all possible values, which are chosen from natural numbers (N).
[^4]: <http://aggregate.org/MAGIC/#Average%20of%20Integers>
[^5]: For those who interesting how it works, its mechanics is closely related to the weird XOR alternative we just saw. That’s why I placed these two pieces of text one after another.
[^6]: <https://reference.wolfram.com/language/ref/BooleanMinimize.html>
[^7]: <https://beginners.re/>: Ctrl-f: “Hex-Rays”
[^8]: <https://en.wikipedia.org/wiki/Fixed-point_arithmetic>
[^9]: If and only if: ⇐⇒
