# Symbolic execution

Untitled collection of math notes^(1)has short intro to symbolic computation.

## 17.1 Symbolic execution

### 17.1.1 Swapping two values using XOR

There is a well-known (but counterintuitive) algorithm for swapping two values in two variables using XOR operation without use of any additional memory/register:

```
X=X^Y
Y=Y^X
X=X^Y
```

How it works? It would be better to construct an expression at each step of execution.

```python
#!/usr/bin/env python3

class Expr:
    def __init__(self,s):
        self.s=s

    def __str__(self):
        return self.s

    def __xor__(self, other):
        return Expr("(" + self.s + "^" + other.s + ")")

def XOR_swap(X, Y):
    X=X^Y
    Y=Y^X
    X=X^Y
    return X, Y
```

^1<https://xn--mxacd.xn--qxam/math-prog.pdf>

```python
new_X, new_Y=XOR_swap(Expr("X"), Expr("Y"))
print ("new_X", new_X)
print ("new_Y", new_Y)
```

It works, because Python is dynamically typed PL, so the function doesn’t care what to operate on, numerical values, or on objects of Expr() class.

Here is result:

```
new_X ((X^Y)^(Y^(X^Y)))
new_Y (Y^(X^Y))
```

You can remove double variables in your mind (since XORing by a value twice will result in nothing). At new_X we can drop two X-es and two Y-es, and single Y will left. At new_Y we can drop two Y-es, and single X will left.

### 17.1.2 Change endianness

What does this code do?

```
mov     eax, ecx
mov     edx, ecx
shl     edx, 16
and     eax, 0000ff00H
or      eax, edx
mov     edx, ecx
and     edx, 00ff0000H
shr     ecx, 16
or      edx, ecx
shl     eax, 8
shr     edx, 8
or      eax, edx
```

In fact, many reverse engineers play shell game a lot, keeping track of what is stored where, at each point of time.

![Figure 17.1](media/sat-smt-by-example-p483-121-120.jpg)
*Figure 17.1:* Hieronymus Bosch – The Conjurer

Again, we can build equivalent function which can take both numerical variables and Expr() objects. We also extend Expr() class to support many arithmetical and boolean operations. Also, Expr() methods would take both Expr() objects on input and integer values.

<https://smt.st/current_tree/symbolic/exec/2_assembly/1.py> I run it:

```
(
    (((initial_ECX&65280)|(initial_ECX<<16))<<8)|
    (((initial_ECX&16711680)|(initial_ECX>>16))>>8)
)
```

Now this is something more readable, however, a bit LISPy at first sight. In fact, this is a function which change endianness in 32-bit word.

By the way, my Toy Decompiler can do this job as well, but operates on AST instead of plain strings: [16](017%20Toy%20decompiler.md#toy-decompiler).

A real life story

In past, before Hex-Rays decompiler was available, the author reversed a lot of x86 code simply by rewriting it in the text editor, in the very same manner as I’ve shown here.

Maybe it was primitive, but easier that trying to guess what is stored in which register at the each moment.

An example of this method: [19.2.7](020%20%28Amateur%29%20cryptography.md#section-19.2.7).

### 17.1.3 Fast Fourier transform

I’ve found one of the smallest possible FFT implementations on <https://www.reddit.com/r/Python/comments/1la4jp/understanding_the_fft_algorithm_with_python/>:

```python
#!/usr/bin/env python3

from cmath import exp,pi

def FFT(X):
    n = len(X)
    w = exp(-2*pi*1j/n)
    if n > 1:
        X = FFT(X[::2]) + FFT(X[1::2])
        for k in range(int(n/2)):
            xk = X[k]
            X[k] = xk + w**k*X[int(k+n/2)]
            X[int(k+n/2)] = xk - w**k*X[int(k+n/2)]
    return X

print (FFT([1,2,3,4,5,6,7,8]))
```

Just interesting, what value has each element on output?

<https://smt.st/current_tree/symbolic/exec/3_FFT/FFT_symb.py> FFT() function left almost intact, the only thing I added: complex value is converted into string and then Expr() object is constructed.

<https://smt.st/current_tree/symbolic/exec/3_FFT/res1.txt> We can see subexpressions in form like x^0 and x^1. We can eliminate them, since x^0 = 1 and x^1 = x. Also, we can reduce subexpressions like x ⋅ 1 to just x.

```python
def __mul__(self, other):
    op1=self.s
    op2=self.convert_to_Expr_if_int(other).s

    if op1=="1":
        return Expr(op2)
    if op2=="1":
        return Expr(op1)

    return Expr("(" + op1 + "*" + op2 + ")")

def __pow__(self, other):
    op2=self.convert_to_Expr_if_int(other).s
    if op2=="0":
        return Expr("1")
    if op2=="1":
        return Expr(self.s)

    return Expr("(" + self.s + "**" + op2 + ")")
```

<https://smt.st/current_tree/symbolic/exec/3_FFT/res2.txt>

### 17.1.4 Cyclic redundancy check

I’ve always been wondering, which input bit affects which bit in the final CRC32 value.

From the CRC theory (good and concise introduction: <http://web.archive.org/web/20161220015646/http://www.hackersdelight.org/crc.pdf> ) we know that CRC is shifting register with taps.

We will track each bit rather than byte or word, which is highly inefficient, but serves our purpose better:

```python
#!/usr/bin/env python3

import sys

class Expr:
    def __init__(self,s):
        self.s=s

    def convert_to_Expr_if_int(self, n):
        if isinstance(n, int):
            return Expr(str(n))
        if isinstance(n, Expr):
            return n
        raise AssertionError # unsupported type

    def __str__(self):
        return self.s

    def __xor__(self, other):
        return Expr("(" + self.s + "^" + self.convert_to_Expr_if_int(other).s + ")")

BYTES=1

def crc32(buf):
    #state=[Expr("init_%d" % i) for i in range(32)]
    state=[Expr("1") for i in range(32)]
    for byte in buf:
        for n in range(8):
            bit=byte[n]
            to_taps=bit^state[31]
            state[31]=state[30]
            state[30]=state[29]
            state[29]=state[28]
            state[28]=state[27]
            state[27]=state[26]
            state[26]=state[25]^to_taps
            state[25]=state[24]
            state[24]=state[23]
            state[23]=state[22]^to_taps
            state[22]=state[21]^to_taps
            state[21]=state[20]
            state[20]=state[19]
            state[19]=state[18]
            state[18]=state[17]
            state[17]=state[16]
            state[16]=state[15]^to_taps
            state[15]=state[14]
            state[14]=state[13]
            state[13]=state[12]
            state[12]=state[11]^to_taps
            state[11]=state[10]^to_taps
            state[10]=state[9]^to_taps
            state[9]=state[8]
            state[8]=state[7]^to_taps
            state[7]=state[6]^to_taps
            state[6]=state[5]
            state[5]=state[4]^to_taps
            state[4]=state[3]^to_taps
            state[3]=state[2]
            state[2]=state[1]^to_taps
            state[1]=state[0]^to_taps
            state[0]=to_taps

    for i in range(32):
        print ("state %d=%s" % (i, state[31-i]))

buf=[[Expr("in_%d_%d" % (byte, bit)) for bit in range(8)] for byte in range(BYTES)]
crc32(buf)
```

Here are expressions for each CRC32 bit for 1-byte buffer:

<https://smt.st/current_tree/symbolic/exec/4_CRC/1byte.txt> For larger buffer, expressions gets increasing exponentially. This is 0th bit of the final state for 4-byte buffer:

```
state 0=((((((((((((((in_0_0^1)^(in_0_1^1))^(in_0_2^1))^(in_0_4^1))^(in_0_5^1))^(in_0_7^(1^(in_0_1^1))))^
(in_1_0^(1^(in_0_2^1))))^(in_1_2^(((1^(in_0_0^1))^(in_0_1^1))^(in_0_4^1))))^(in_1_3^(((1^(in_0_1^1))^
(in_0_2^1))^(in_0_5^1))))^(in_1_4^(((1^(in_0_2^1))^(in_0_3^1))^(in_0_6^(1^(in_0_0^1))))))^(in_2_0^((((1^
(in_0_0^1))^(in_0_6^(1^(in_0_0^1))))^(in_0_7^(1^(in_0_1^1))))^(in_1_2^(((1^(in_0_0^1))^(in_0_1^1))^(in_0_4^
1))))))^(in_2_6^(((((((1^(in_0_0^1))^(in_0_1^1))^(in_0_2^1))^(in_0_6^(1^(in_0_0^1))))^(in_1_4^(((1^(in_0_2
```

 `^1))^`

```
(in_0_3^1))^(in_0_6^(1^(in_0_0^1))))))^(in_1_5^(((1^(in_0_3^1))^(in_0_4^1))^(in_0_7^(1^(in_0_1^1))))))^
(in_2_0^((((1^(in_0_0^1))^(in_0_6^(1^(in_0_0^1))))^(in_0_7^(1^(in_0_1^1))))^(in_1_2^(((1^(in_0_0^1))^(in_0_1^1))^
(in_0_4^1))))))))^(in_2_7^(((((((1^(in_0_1^1))^(in_0_2^1))^(in_0_3^1))^(in_0_7^(1^(in_0_1^1))))^(in_1_5^(((1^
(in_0_3^1))^(in_0_4^1))^(in_0_7^(1^(in_0_1^1))))))^(in_1_6^(((1^(in_0_4^1))^(in_0_5^1))^(in_1_0^(1^(in_0_2^
1))))))^(in_2_1^((((1^(in_0_1^1))^(in_0_7^(1^(in_0_1^1))))^(in_1_0^(1^(in_0_2^1))))^(in_1_3^(((1^(in_0_1
```

 `^1))^`

```
(in_0_2^1))^(in_0_5^1))))))))^(in_3_2^(((((((((1^(in_0_1^1))^(in_0_2^1))^(in_0_4^1))^(in_0_5^1))^(in_0_6
```

 `^(1^`

```
(in_0_0^1))))^(in_1_2^(((1^(in_0_0^1))^(in_0_1^1))^(in_0_4^1))))^(in_2_0^((((1^(in_0_0^1))^(in_0_6^(1^(in_0_0^
1))))^(in_0_7^(1^(in_0_1^1))))^(in_1_2^(((1^(in_0_0^1))^(in_0_1^1))^(in_0_4^1))))))^(in_2_1^((((1^(in_0_1
```

 `^1))^`

```
(in_0_7^(1^(in_0_1^1))))^(in_1_0^(1^(in_0_2^1))))^(in_1_3^(((1^(in_0_1^1))^(in_0_2^1))^(in_0_5^1))))))^(in_2_4^
(((((1^(in_0_0^1))^(in_0_4^1))^(in_1_2^(((1^(in_0_0^1))^(in_0_1^1))^(in_0_4^1))))^(in_1_3^(((1^(in_0_1^1)
```

 `)^`

```
(in_0_2^1))^(in_0_5^1))))^(in_1_6^(((1^(in_0_4^1))^(in_0_5^1))^(in_1_0^(1^(in_0_2^1))))))))))
```

Expression for the 0th bit of the final state for 8-byte buffer has length of ≈ 350KiB, which is, of course, can be reduced significantly (because this expression is basically XOR tree), but you can feel the weight of it.

Now we can process this expressions somehow to get a smaller picture on what is affecting what. Let’s say, if we can find “in_2_3” substring in expression, this means that 3rd bit of 2nd byte of input affects this expression. But even more than that: since this is XOR tree (i.e., expression consisting only of XOR operations), if some input variable is occurring twice, it’s *annihilated*, since x ⊕ x = 0. More than that: if a variable occurred even number of times (2, 4, 8, etc), it’s annihilated, but left if it’s occurred odd number of times (1, 3, 5, etc).

```
for i in range(32):
    #print "state %d=%s" % (i, state[31-i])
    sys.stdout.write ("state %02d: " % i)
    for byte in range(BYTES):
        for bit in range(8):
            s="in_%d_%d" % (byte, bit)
            if str(state[31-i]).count(s) & 1:
                sys.stdout.write ("*")
            else:
            sys.stdout.write (" ")
sys.stdout.write ("\n")
```

( <https://smt.st/current_tree/symbolic/exec/4_CRC/2.py> ) Now this how each bit of 1-byte input buffer affects each bit of the final CRC32 state:

```
state 00:   *
state 01: *  *
state 02: **  *
state 03:  **  *
state 04: * **  *
state 05:  * **  *
state 06:     **
state 07: *    **
state 08:  *    **
state 09:        *
state 10:   *
state 11:    *
state 12: *   *
state 13: **   *
state 14:  **   *
state 15:   **   *
state 16: * ***
state 17: ** ***
state 18: *** ***
state 19:  *** ***
state 20:    ** **
state 21:   * ** *
state 22:   ** **
state 23:    ** **
state 24: * * ** *
state 25: **** **
state 26: ***** **
state 27:  * *** *
state 28: *   ***
state 29: **   ***
state 30: **    **
state 31:  *     *
```

This is 8*8=64 bits of 8-byte input buffer:

```
state 00:  * ** *  ***  * ** **      *  * ***** ***       *   * **  *
state 01: * * ** *  ***  * ** **      *  * ***** ***       *   * **  *
state 02: ** * ** *  ***  * ** **      *  * ***** ***       *   * **  *
state 03: *** * ** *  ***  * ** **      *  * ***** ***       *   * **  *
state 04: **** * ** *  ***  * ** **      *  * ***** ***       *   * **  *
state 05:  **** * ** *  ***  * ** **      *  * ***** ***       *   * **  *
state 06:  **  ***   ** **   *  ** ***  * * **     ** *** *   *  *    **
state 07: * **  ***   ** **   *  ** ***  * * **     ** *** *   *  *    **
state 08:  * **  ***   ** **   *  ** ***  * * **     ** *** *   *  *    **
state 09:  *** ** *  *   ** *** *  *****  * * ** **   ** * * ** *        *
state 10:  **    *  *** *      * *  * **  * * ** * *   **   *  **   *
state 11:   **    *  *** *      * *  * **  * * ** * *   **   *  **   *
state 12:    **    *  *** *      * *  * **  * * ** * *   **   *  **   *
state 13:     **    *  *** *      * *  * **  * * ** * *   **   *  **   *
state 14:      **    *  *** *      * *  * **  * * ** * *   **   *  **   *
state 15:       **    *  *** *      * *  * **  * * ** * *   **   *  **   *
state 16:  * ** ****** **   **         **  *  *  *  ** * **  *  *** ***
state 17: * * ** ****** **   **         **  *  *  *  ** * **  *  *** ***
state 18:  * * ** ****** **   **         **  *  *  *  ** * **  *  *** ***
state 19: * * * ** ****** **   **         **  *  *  *  ** * **  *  *** ***
state 20:     ******  ** ** *** **   *  * *  *****   *  **** *  *    ** **
state 21: ** *** **  * *       * **  ** *** ** *      *  * **   *   * ** *
state 22:   ** *  * ***   ** ** * ** *****  *    **    *    *** *   ** **
state 23: *  ** *  * ***   ** ** * ** *****  *    **    *    *** *   ** **
state 24:    * *** * ***  *** *** * *  * *  **  *****    **    * ** * ** *
state 25:  * *   *** ***  * * **** *       **   *  ***     *  *  ***** **
state 26: * * *   *** ***  * * **** *       **   *  ***     *  *  ***** **
state 27: *   ***      * *****  ****    * ***   **   ***  *  **  * * *** *
state 28:    *** * ***      *    *****  ***   * *     *** **   ****   ***
state 29:     *** * ***      *    *****  ***   * *     *** **   ****   ***
state 30: ** *** *  * *** ** *     ** ***    **  *      **  *** * **    **
state 31: * ** *  ***  * ** **      *  * ***** ***       *   * **  *     *
```

### 17.1.5 Linear congruential generator

This is popular PRNG from OpenWatcom CRT[^2] library: <https://github.com/open-watcom/open-watcom-v2/blob/d468b609ba6ca61eeddad80dd2485e3256fc5261/bld/clib/math/c/rand.c>.

What expression it generates on each step?

<https://smt.st/current_tree/symbolic/exec/5_LCG/LCG.py> <https://smt.st/current_tree/symbolic/exec/5_LCG/1.txt> Now if we once got several values from this PRNG, like 4583, 16304, 14440, 32315, 28670, 12568..., how would we recover the initial seed? The problem in fact is solving a system of equations:

```
((((initial_seed*1103515245)+12345)>>16)&32767)==4583
((((((initial_seed*1103515245)+12345)*1103515245)+12345)>>16)&32767)==16304
((((((((initial_seed*1103515245)+12345)*1103515245)+12345)*1103515245)+12345)
        >>16)&32767)==14440
((((((((((initial_seed*1103515245)+12345)*1103515245)+12345)*1103515245)+12345)*
        1103515245)+12345)>>16)&32767)==32315
```

As it turns out, Z3 can solve this system correctly using only two equations:

```python
#!/usr/bin/env python3

from z3 import *

s=Solver()

x=BitVec("x",32)

a=1103515245
c=12345
s.add((((x*a)+c)>>16)&32767==4583)
s.add((((((x*a)+c)*a)+c)>>16)&32767==16304)
#s.add((((((((x*a)+c)*a)+c)*a)+c)>>16)&32767==14440)
#s.add((((((((((x*a)+c)*a)+c)*a)+c)*a)+c)>>16)&32767==32315)
s.check()
print (s.model())

[x = 11223344]
```

(Though, it takes ≈ 20 seconds on my ancient Intel Atom netbook.)

### 17.1.6 Path constraint

Example 1

How to get weekday from UNIX timestamp?

```python
#!/usr/bin/env python

input=...
SECS_DAY=24*60*60
dayno = input / SECS_DAY
wday = (dayno + 4) % 7
if wday==5:
    print "Thanks God, it's Friday!"
```

Let’s say, we should find a way to run the block with print() call in it. What input value should be?

First, let’s build expression of wday variable:

<https://smt.st/current_tree/symbolic/exec/6_TGIF/TGIF1.py>

```
cond: ((((input/86400)+4)%7)==5)
```

In order to execute the block, we should solve this equation: (( input

86400 +4) ≡ 5

mod 7.

So far, this is easy task for Z3:

```python
#!/usr/bin/env python3

from z3 import *

s=Solver()

x=Int("x")
s.add(x>0)

dayno=Int("dayno")
s.add(dayno==x/86400)
s.add((dayno+4)%7==5) # must be Friday

s.check()
print (s.model())

[x = 86400, dayno = 1]
```

This is indeed correct UNIX timestamp for Friday:

```
% date -d @86400 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 1970-01-02 00:00:00
```

Though the date back in year 1970, but it’s still correct!

This is also called “path constraint”, i.e., what constraint must be satisfied to execute specific block? Several tools has “path” in their names, like “pathgrind”, [Symbolic PathFinder](http://babelfish.arc.nasa.gov/trac/jpf/wiki/projects/jpf-symbc), CodeSurfer Path Inspector, etc.

Like the shell game, this task is also often encounters in practice. You can see that something dangerous can be executed inside some basic block and you’re trying to deduce, what input values can cause execution of it. It may be buffer overflow, etc. Such input values are sometimes also called “inputs of death”.

Many crackmes are solved in this way, all you need is find a path into block which prints “key is correct” or something like that.

We can extend this tiny example:

```
input=...
SECS_DAY=24*60*60
dayno = input / SECS_DAY
wday = (dayno + 4) % 7
print wday
if wday==5:
    print "Thanks God, it's Friday!"
else:
    print "Got to wait a little"
```

Now we have two blocks: for the first we should solve this equation: (( input

86400 +

4. ≡ 5 mod 7. But for the second we should solve inverted equation: (( input

86400 +

4. ≡/ 5 mod 7. By solving these equations, we will find two paths into both

blocks.

KLEE (or similar tool) tries to find path to each [basic] block and produces “ideal” unit test. Hence, KLEE can find a path into the block which crashes everything, or reporting about correctness of the input key/license, etc. Surprisingly, KLEE can find backdoors in the very same manner.

KLEE is also called “KLEE Symbolic Virtual Machine” – by that its creators mean that the KLEE is VM[^3] which executes a code symbolically rather than numerically (like usual CPU).

How KLEE would handle this example?

```c
#include <stdint.h>
#include <assert.h>

int is_it_friday(uint32_t input)
{
        uint32_t SECS_DAY=24*60*60;
        uint32_t dayno = input / SECS_DAY;
        uint32_t wday = (dayno + 4) % 7;
        if (wday==5)
                return 1; // friday
        else
                return 0;
};

int main()
{
    uint32_t input;
    klee_make_symbolic(&input, sizeof input, "input");
    if (is_it_friday(input))
            klee_assert (0);
};
```

KLEE found two inputs, the one for ’return 1’ and the second for ’return 0’: <https://smt.st/current_tree/symbolic/exec/6_TGIF/TGIF_KLEE1.txt> So two inputs: 0 and 86400. One for not-Friday, another is for Friday:

```
% date -d @86400 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 1970-01-02 00:00:00

% date -d @0 -u "+%a %Y-%m-%d %H:%M:%S"
Thu 1970-01-01 00:00:00
```

KLEE can produce SMT-LIB file for SMT-solver, if the ’–use-query-log=solver:smt2’ option supplied: ’solver-queries.smt2’. This is excerpt:

```lisp
; Query 1 -- Type: InitialValues, Instructions: 11658
(set-option :produce-models true)
(set-logic QF_AUFBV )
(declare-fun input () (Array (_ BitVec 32) (_ BitVec 8)
```

 `)`)

```lisp
(assert (=  (_ bv5 32) (bvurem  (bvadd  (_ bv4 32) (bvudiv  (concat  (select  input (_ bv3 32) ) (concat  (select  input (_ bv2 32) ) (concat  (select  input (_ bv1 32) ) (select  input (_ bv032) ) ) ) ) (_ bv86400 32) )
) (_ bv7 32) ) ) )
(check-sat)
(get-value ( (select input (_ bv0 32) ) ) )
(get-value ( (select input (_ bv1 32) ) ) )
(get-value ( (select input (_ bv2 32) ) ) )
(get-value ( (select input (_ bv3 32) ) ) )
```

It divided 32-bit uint to 4 bytes. Let’s run this in Z3:

```
z3 -smt2 solver-queries.smt2_excerpt
sat
(((select input (_ bv0 32) ) #x80))
(((select input (_ bv1 32) ) #xc6))
(((select input (_ bv2 32) ) #x41))
(((select input (_ bv3 32) ) #xc8))
```

0xc841c680=3359753856.

It’s still friday, but in future:

```
% date -d @3359753856 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 2076-06-19 00:57:36
```

And CBMC?

```c
#include <stdint.h>
#include <assert.h>

int is_it_friday(uint32_t input)
{
        uint32_t SECS_DAY=24*60*60;
        uint32_t dayno = input / SECS_DAY;
        uint32_t wday = (dayno + 4) % 7;
        if (wday==5)
                return 1; // friday
        else
                return 0;
};

void check(uint64_t input)
{
        assert (is_it_friday(input)==0);
};
```

I’ll ask CBMC to find such an input so that assert() would trigger:

```
% cbmc --trace --function check TGIF_CBMC1.c

...

State 21 file TGIF_CBMC1.c function __CPROVER__startline 15 thread 0
----------------------------------------------------
  INPUT input: 86401ul (00000000 00000000 0000000000000000 00000000 00000001 01010001 10000001)

...

Violated property:
  file TGIF_CBMC1.c function check line 17 thread 0
  assertion is_it_friday(input)==0
  return_value_is_it_friday == 0
```

This value is for Friday again:

```
% date -d @86401 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 1970-01-02 00:00:01
```

CBMC can also produce an SMT-LIB 2.x file for a SMT solver, with this problem converted to SMT-LIB 2.x:

```
% cbmc --smt2 --outfile TGIF_CBMC1_dest.smt \
--trace --function check TGIF_CBMC1.c
```

It’s not very verbose, thanks to the tiny size of our problem:

*Listing 17.1:* Excerpt

```lisp
; set_to true (equal)
(define-fun |is_it_friday::1::SECS_DAY!0@1#2| () (_ BitVec 32)(_ bv86400 32))

; set_to true (equal)
(define-fun |is_it_friday::1::dayno!0@1#2| () (_ BitVec 32)
(bvudiv |is_it_friday::input!0@1#1| (_ bv86400 32)))

; set_to true (equal)
(define-fun |is_it_friday::1::wday!0@1#2| () (_ BitVec 32)
(bvurem (bvadd (_ bv4 32) |is_it_friday::1::dayno!0@1#2|) (_bv7 32)))
```

Full version: <https://smt.st/current_tree/symbolic/exec/6_TGIF/TGIF_CBMC1_dest.smt>.

I can’t stand the urge and I’ll execute this using Z3:

```
% z3 -smt2 TGIF_CBMC1_dest.smt
```

<https://smt.st/current_tree/symbolic/exec/6_TGIF/TGIF_CBMC1_dest.smt.result>

This is the computed input value:

```
...
((|__CPROVER__start::input!0@1#2| #x00000000b1796100))
...
```

0xb1796100=2977521920 Still, this is Friday, but the Year is 2064:

```
% date -d @2977521920 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 2064-05-09 01:25:20
```

By the way, if the ’–z3’ option used with CBMC, it will spawn Z3 with that file.

Example 2

Let’s make our example more realistic. We can go to beer pub within some time range, say, between 18:00 and 00:00.

<https://smt.st/current_tree/symbolic/exec/6_TGIF/TGIF2.py> Now we have 3 conditions in system of equations:

```
cond1: ((((input/86400)+4)%7)==5)
cond2: (((input%86400)/3600)>=18)
cond3: (((input%86400)/3600)<=23)
```

It’s an easy problem for Z3:

```python
#!/usr/bin/env python3

from z3 import *

s=Solver()

x=Int("x")
s.add(x>0)

# 1st constraint:
dayno=Int("dayno")
s.add(dayno==x/86400)
s.add((dayno+4)%7==5) # must be Friday

# 2nd constraint:
hour=Int("hour")
s.add(hour==(x%86400)/3600) # get hour (UTC time)
s.add(hour>=18)
s.add(hour<=23)

s.check()
print (s.model())

[x = 154799, hour = 18, dayno = 1]
```

UTC time, but correct:

```
% date -d @154799 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 1970-01-02 18:59:59
```

Reworked KLEE example:

```c
#include <stdint.h>
#include <assert.h>

int lets_party(uint32_t input)
{
        uint32_t SECS_HOUR=60*60;
        uint32_t SECS_DAY=24*SECS_HOUR;
        uint32_t dayno = input / SECS_DAY;
        uint32_t wday = (dayno + 4) % 7;
        if (wday==5)
        {
                // friday

                uint32_t hour=(input % SECS_DAY) /SECS_HOUR;

                if (hour>=18 && hour<=23)
                        return 1;
                 else
                        return 0;
        }
        else
                return 0;
};

int main()
{
    uint32_t input;
    klee_make_symbolic(&input, sizeof input, "input");
    if (lets_party(input))
            klee_assert (0);
};
```

KLEE finds 3 paths:

```
% time klee --libc=uclibc --optimize --use-query-log=solver:smt2 TGIF_KLEE2.bc

...
KLEE: done: total instructions = 11820
KLEE: done: completed paths = 2
KLEE: done: partially completed paths = 1
KLEE: done: generated tests = 3
...

% ls klee-last/*
klee-last/assembly.ll
klee-last/info
klee-last/messages.txt
klee-last/run.istats
klee-last/run.stats
klee-last/solver-queries.smt2
klee-last/test000001.external.err
klee-last/test000001.kquery
klee-last/test000001.ktest
klee-last/test000002.ktest
klee-last/test000003.ktest
klee-last/warnings.txt

% ktest-tool klee-last/test000001.ktest | grep uint
object 0: uint: 159744

% ktest-tool klee-last/test000002.ktest | grep uint
object 0: uint: 0

% ktest-tool klee-last/test000003.ktest | grep uint
object 0: uint: 86400
```

So there are 3 values KLEE suggests:

- 0 (not friday)
- 86400 (just friday)
- 159744 (friday plus hour in needed range)

```
% date -d @159744 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 1970-01-02 20:22:24
```

What SMT file KLEE prepares? Now it consists of two SMT queries. First for first ’if’ statement, second is for second:

```lisp
; Query 1 -- Type: InitialValues, Instructions: 11656
(set-option :produce-models true)
(set-logic QF_AUFBV )
(declare-fun input () (Array (_ BitVec 32) (_ BitVec 8) ) )
(assert (=  (_ bv5 32) (bvurem  (bvadd  (_ bv4 32) (bvudiv  (concat  (select  input (_ bv3 32) ) (concat  (selectinput (_ bv2 32) ) (concat  (select  input (_ bv1 32) )(select  input (_ bv0 32) ) ) ) ) (_ bv86400 32) ) ) (_bv7 32) ) ) )
(check-sat)
(get-value ( (select input (_ bv0 32) ) ) )
(get-value ( (select input (_ bv1 32) ) ) )
(get-value ( (select input (_ bv2 32) ) ) )
(get-value ( (select input (_ bv3 32) ) ) )
(exit)
;   OK -- Elapsed: 2.303087e-02s
;   Solvable: true
;     input = [128,81,1,0]

; Query 2 -- Type: InitialValues, Instructions: 11676
(set-option :produce-models true)
(set-logic QF_AUFBV )
(declare-fun input () (Array (_ BitVec 32) (_ BitVec 8) ) )
(assert (let ( (?B1 (concat  (select  input (_ bv3 32) ) (concat  (select  input (_ bv2 32) ) (concat  (selectinput (_ bv1 32) ) (select  input (_ bv0 32) ) ) ) ) ) )(and  (bvult  (_ bv64799 32) (bvurem  ?B1 (_ bv8640032) ) ) (=  (_ bv5 32) (bvurem  (bvadd  (_ bv4 32) (bvudiv  ?B1 (_ bv86400 32) ) ) (_ bv7 32) ) ) ) ) )
(check-sat)
(get-value ( (select input (_ bv0 32) ) ) )
(get-value ( (select input (_ bv1 32) ) ) )
(get-value ( (select input (_ bv2 32) ) ) )
(get-value ( (select input (_ bv3 32) ) ) )
(exit)
;   OK -- Elapsed: 2.374635e-02s
;   Solvable: true
;     input = [0,112,2,0]
```

Now reworked example for CBMC:

```c
#include <stdint.h>
#include <assert.h>
int is_it_friday(uint32_t input)
{
        uint32_t SECS_DAY=24*60*60;
        uint32_t dayno = input / SECS_DAY;
        uint32_t wday = (dayno + 4) % 7;
        if (wday==5)
                return 1; // friday
        else
                return 0;
};


void check(uint64_t input)
{
        assert (is_it_friday(input)==0);
};


% cbmc --trace --function check TGIF_CBMC2.c

...

** Results:
TGIF_CBMC2.c function check
[check.assertion.1] line 27 assertion lets_party(input)==0: FAILURE

Trace for check.assertion.1:

State 21 file TGIF_CBMC2.c function __CPROVER__start line 25 thread 0
----------------------------------------------------
  INPUT input: 165600ul (00000000 00000000 00000000 00000000 0000000000000010 10000110 11100000)
...


% date -d @165600 -u "+%a %Y-%m-%d %H:%M:%S"
Fri 1970-01-02 22:00:00
```

The SMT-LIB file generated by CBMC:

*Listing 17.2:* Excerpt

```lisp
; set_to true (equal)
(define-fun |lets_party::1::SECS_HOUR!0@1#2| () (_ BitVec 32) (_ bv3600 32))

; set_to true (equal)
(define-fun |lets_party::1::SECS_DAY!0@1#2| () (_ BitVec 32) (_ bv86400 32))

; set_to true (equal)
(define-fun |lets_party::1::dayno!0@1#2| () (_ BitVec 32)
(bvudiv |lets_party::input!0@1#1| (_ bv86400 32)))

; set_to true (equal)
(define-fun |lets_party::1::wday!0@1#2| () (_ BitVec 32)
(bvurem (bvadd (_ bv4 32) |lets_party::1::dayno!0@1#2|) (_ bv7 32)))

; set_to true (equal)
(define-fun |lets_party::1::1::hour!0@1#2| () (_ BitVec 32)
(bvudiv (bvurem |lets_party::input!0@1#1| (_ bv86400 32)) (_ bv3600 32)))
```

## Summary

In short, this is how KLEE and CBMC work. They construct a system of equations for each basic block and then ask SMT solver to find correct inputs.

### 17.1.7 Division by zero

If division by zero is unwrapped by sanitizing check, and exception isn’t caught, it can crash process.

x

```text
Let’s calculate simple expression       We can add a warning into
                               2y+4z−12.
```

`__div__` method:

<https://smt.st/current_tree/symbolic/exec/7_div/1.py> …so it will report about dangerous states and conditions:

```
warning: division by zero if (((y*2)+(z*4))-12)==0
(x/(((y*2)+(z*4))-12))
```

This equation is easy to solve, let’s try Wolfram Mathematica this time:

```
In[]:= FindInstance[{(y*2 + z*4) - 12 == 0},
        {y, z}, Integers]
Out[]= {{y -> 0, z -> 3}}
```

These values for y and z can also be called “inputs of death”.

### 17.1.8 Merge sort

How merge sort works? I have copypasted Python code from rosettacode.com almost intact:

<https://smt.st/current_tree/symbolic/exec/8_sorting/1.py> But here is a function which compares elements. Obviously, it wouldn’t work correctly without it.

So we can track both expression for each element and numerical value. Both will be printed finally. But whenever values are to be compared, only numerical parts will be used.

Result:

<https://smt.st/current_tree/symbolic/exec/8_sorting/result.txt>

### 17.1.9 Extending Expr class

This is somewhat senseless, nevertheless, it’s easy task to extend my Expr class to support AST instead of plain strings. It’s also possible to add folding steps (like I demonstrated in Toy Decompiler: [16](017%20Toy%20decompiler.md#toy-decompiler)). Maybe someone will want to do this as an exercise. By the way, the toy decompiler can be used as a simple symbolic engine as well, just feed all the instructions to it and it will track contents of each register.

### 17.1.10 Conclusion

For the sake of demonstration, I made things plain, as simple as possible. But reality is always harsh and inconvenient, so all this shouldn’t be taken as a silver bullet.

The files used in this part: <https://smt.st/current_tree/symbolic/exec>.

## 17.2 Further reading

- Robert W. Floyd — Assigning meaning to programs[^4].
- James C. King — Symbolic Execution and Program Testing[^5].
- History of symbolic execution (as well as SAT/SMT solving, fuzzing, and taint data tracking)[^6].

## 17.3 Tools

- <http://angr.io> - static and dynamic symbolic (”concolic”) analysis.

## 17.4 Examples

- <https://fevral.github.io/2017/08/13/flareon2015-2.html> – using angr.io.
- Breaking Kryptonite’s obfuscation: a static analysis approach relying on symbolic execution[^7].
- Sean Heelan – Anatomy of a Symbolic Emulator[^8]

[^2]: C runtime library
[^3]: Virtual Machine
[^4]: <https://classes.soe.ucsc.edu/cmps290g/Fall09/Papers/AssigningMeanings1967.pdf>
[^5]: <https://yurichev.com/mirrors/king76symbolicexecution.pdf>
[^6]: <https://github.com/enzet/symbolic-execution>
[^7]: <https://doar-e.github.io/blog/2013/09/16/breaking-kryptonites-obfuscation-with-symbolic-execution/>
[^8]: <https://sean.heelan.io/2012/03/23/anatomy-of-a-symbolic-emulator-part-1-trace-generation/>, <https://sean.heelan.io/2012/03/23/anatomy-of-a-symbolic-emulator-part-2-introducing-symbolic-data/>, <https://sean.heelan.io/2012/03/23/anatomy-of-a-symbolic-emulator-part-3-processing-symbolic-data-generating-new-inputs/>
