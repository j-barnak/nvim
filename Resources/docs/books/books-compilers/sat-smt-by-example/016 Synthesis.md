# Synthesis

Synthesis is construction of some structure, according to specification...

## 15.1 Logic circuits synthesis

### 15.1.1 Simple logic synthesis using Z3 and Apollo Guidance Computer

What a smallest possible logic circuit is possible for a given truth table?

Let’s try to define truth tables for inputs and outputs and find smallest circuit. This program is almost the same as I mentioned earlier: 15.2.1, but reworked slightly:

```python
#!/usr/bin/env python3

from z3 import *
import sys

I_AND, I_NAND, I_OR, I_XOR, I_NOT, I_NOR3, I_OR3, I_AND3 = 0,1,2,3,4,5,6,7
op_to_str_tbl=["AND", "NAND", "OR", "XOR", "NOT", "NOR3", "OR3", "AND3"]

# 1-bit NOT
"""
INPUTS=[0b10]
OUTPUTS=[0b01]
BITS=2
add_always_false=False
add_always_true=True
avail=[I_XOR]
#avail=[I_NOR3]
"""

# 2-input AND
"""
INPUTS=[0b1100, 0b1010]
OUTPUTS=[0b1000]
BITS=4
add_always_false=False
add_always_true=False
avail=[I_OR, I_NOT]
#avail=[I_NOR3]
"""

# 2-input XOR
#"""
INPUTS=[0b1100, 0b1010]
OUTPUTS=[0b0110]
BITS=4
add_always_false=False
#add_always_false=True
add_always_true=False
#add_always_true=True
avail=[I_NAND]
#"""

# parity (or popcnt1)
""" TT for parity
000 0
001 1
010 1
011 0
100 1
101 0
110 0
111 1
"""
"""
INPUTS=[0b11110000, 0b11001100, 0b10101010]
OUTPUTS=[0b10010110]
BITS=8
#add_always_false=False
#add_always_true=False
add_always_false=True
add_always_true=True
#avail=[I_AND, I_XOR, I_OR, I_NOT]
#avail=[I_XOR, I_OR, I_NOT]
#avail=[I_AND, I_NAND, I_OR, I_NOT]
avail=[I_AND, I_NAND, I_OR, I_NOT, I_NOR3, I_OR3, I_AND3]
"""

# full-adder
"""
INPUTS=[0b11110000, 0b11001100, 0b10101010]
OUTPUTS=[0b11101000, 0b10010110] # carry-out, sum
BITS=8
add_always_false=False
add_always_true=False
avail=[I_AND, I_OR, I_XOR, I_NOT]
#avail=[I_AND, I_OR, I_NOT]
#avail=[I_NOR3]
"""

# popcnt
""" TT for popcnt

in  HL
000 00
001 01
010 01
011 10
100 01
101 10
110 10
111 11
"""
"""
INPUTS=[0b11110000, 0b11001100, 0b10101010]
OUTPUTS=[0b11101000, 0b10010110] # high, low
BITS=8
add_always_false=False
add_always_true=False
avail=[I_AND, I_OR, I_XOR, I_NOT]
#avail=[I_NOR3]
"""

# majority for 3 bits
""" TT for majority (true if 2 or 3 bits are True)
000 0
001 0
010 0
011 1
100 0
101 1
110 1
111 1
"""
"""
INPUTS=[0b11110000, 0b11001100, 0b10101010]
OUTPUTS=[0b11101000]
BITS=8
add_always_false=False
add_always_true=False
avail=[I_AND, I_OR, I_XOR, I_NOT]
"""

# 2-bit adder:
"""
INPUTS=[0b1111111100000000, 0b1111000011110000, 0b1100110011001100, 0b1010101010101010]
OUTPUTS=[0b1001001101101100, 0b0101101001011010] # high, low
BITS=16
add_always_false=True
add_always_true=True
#add_always_false=False
#add_always_true=False
avail=[I_AND, I_OR, I_XOR, I_NOT]
#avail=[I_NOR3]
"""

"""
#7-segment display
INPUTS=[0b1111111100000000, 0b1111000011110000, 0b1100110011001100, 0b1010101010101010]
# "g" segment, like here: http://www.nutsvolts.com/uploads/wygwam/NV_0501_Marston_Figure02.jpg
OUTPUTS=[0b1110111101111100] # g
BITS=16
add_always_false=False
add_always_true=False
avail=[I_AND, I_OR, I_XOR, I_NOT]
#avail=[I_NOR3]
"""

MAX_STEPS=20

# if additional always-false or always-true must be present:
if add_always_false:
    INPUTS.append(0)
if add_always_true:
    INPUTS.append(2**BITS-1)

# this called during self-testing:
def eval_ins(R, s, m, STEPS, op, op1_reg, op2_reg, op3_reg):
    op_n=m[op[s]].as_long()
    op1_reg_tmp=m[op1_reg[s]].as_long()
    op1_val=R[op1_reg_tmp]
    op2_reg_tmp=m[op2_reg[s]].as_long()
    op3_reg_tmp=m[op3_reg[s]].as_long()

    if op_n in [I_AND, I_NAND, I_OR, I_XOR, I_NOR3, I_OR3, I_AND3]:
        op2_val=R[op2_reg_tmp]

    if op_n in [I_NOR3, I_OR3, I_AND3]:
        op3_val=R[op2_reg_tmp]

    if op_n==I_AND:
        return op1_val&op2_val
    if op_n==I_NAND:
        return ∼(op1_val&op2_val)

    elif op_n==I_OR:
        return op1_val|op2_val

    elif op_n==I_XOR:
        return op1_val^op2_val

    elif op_n==I_NOT:
        return ∼op1_val

    elif op_n==I_OR3:
        op3_val=R[op3_reg_tmp]
        return op1_val|op2_val|op3_val

    elif op_n==I_NOR3:
        op3_val=R[op3_reg_tmp]
        return ∼(op1_val|op2_val|op3_val)

    elif op_n==I_AND3:
        op3_val=R[op3_reg_tmp]
        return op1_val&op2_val&op3_val

    else:
        raise AssertionError

# evaluate program we've got. for self-testing.
def eval_pgm(m, STEPS, op, op1_reg, op2_reg, op3_reg):
    R=[None]*STEPS
    for i in range(len(INPUTS)):
        R[i]=INPUTS[i]

    for s in range(len(INPUTS),STEPS):
        R[s]=eval_ins(R, s, m, STEPS, op, op1_reg, op2_reg, op3_reg)

    return R

# get all states, for self-testing:
def selftest(m, STEPS, op, op1_reg, op2_reg, op3_reg):
    l=eval_pgm(m, STEPS, op, op1_reg, op2_reg, op3_reg)
    print ("simulate:")
    for i in range(len(l)):
        print ("r%d=" % i, format(l[i] & 2**BITS-1, '0'+str(BITS)+'b'))

"""
selector() functions generates expression like:

If(op1_reg_s5 == 0,
   S_s0,
   If(op1_reg_s5 == 1,
      S_s1,
      If(op1_reg_s5 == 2,
         S_s2,
         If(op1_reg_s5 == 3,
            S_s3,
            If(op1_reg_s5 == 4,
               S_s4,
               If(op1_reg_s5 == 5,
                   S_s5,
                  If(op1_reg_s5 == 6,
                      S_s6,
                     If(op1_reg_s5 == 7,
                         S_s7,
                        If(op1_reg_s5 == 8,
                            S_s8,
                           If(op1_reg_s5 == 9,
                               S_s9,
                              If(op1_reg_s5 == 10,
                                  S_s10,
                                 If(op1_reg_s5 == 11,
                                     S_s11,
                                    0))))))))))))
this is like multiplexer or switch()
"""
def selector(R, s):
    t=0 # default value
    for i in range(MAX_STEPS):
        t=If(s==(MAX_STEPS-i-1), R[MAX_STEPS-i-1], t)
    return t

def simulate_op(R, op, op1_reg, op2_reg, op3_reg):
    op1_val=selector(R, op1_reg)
    return If(op==I_AND, op1_val & selector(R, op2_reg),
           If(op==I_NAND, ∼(op1_val & selector(R, op2_reg)),
           If(op==I_OR, op1_val | selector(R, op2_reg),
           If(op==I_XOR, op1_val ^ selector(R, op2_reg),
           If(op==I_NOT, ∼op1_val,
           If(op==I_OR3, op1_val | selector(R, op2_reg) | selector (R, op3_reg),
           If(op==I_NOR3, ∼(op1_val | selector(R, op2_reg) | selector (R, op3_reg)),
           If(op==I_AND3, op1_val & selector(R, op2_reg) & selector (R, op3_reg),
               0)))))))) # default

def print_model(m, R, STEPS, op, op1_reg, op2_reg, op3_reg):
    print ("%d instructions" % (STEPS-len(INPUTS)))
    for s in range(STEPS):
        if s<len(INPUTS):
            t="r%d=input" % s
        else:
            op_n=m[op[s]].as_long()
            op_s=op_to_str_tbl[op_n]
            op1_reg_n=m[op1_reg[s]].as_long()
            op2_reg_n=m[op2_reg[s]].as_long()
            op3_reg_n=m[op3_reg[s]].as_long()
            if op_n in [I_AND, I_NAND, I_OR, I_XOR]:
                t="r%d=%s r%d, r%d" % (s, op_s, op1_reg_n, op2_reg_n)
            elif op_n==I_NOT:
                t="r%d=%s r%d" % (s, op_s, op1_reg_n)
            else: # else NOR3 or OR3 or AND3
                t="r%d=%s r%d, r%d, r%d" % (s, op_s, op1_reg_n, op2_reg_n, op3_reg_n)

        tt=format(m[R[s]].as_long(), '0'+str(BITS)+'b')
        print (t+" "*(25-len(t))+tt)

def attempt(STEPS):
    print (f"attempt, {STEPS=}")
    sl=Solver()

    # state of each register:
    R=[BitVec(('S_s%d' % s), BITS) for s in range(MAX_STEPS)]
    # operation type and operands for each register:
    op=[Int('op_s%d' % s) for s in range(MAX_STEPS)]
    op1_reg=[Int('op1_reg_s%d' % s) for s in range(MAX_STEPS)]
    op2_reg=[Int('op2_reg_s%d' % s) for s in range(MAX_STEPS)]
    op3_reg=[Int('op3_reg_s%d' % s) for s in range(MAX_STEPS)]

    for s in range(len(INPUTS), STEPS):
        # for each step.
        # expression like Or(op[s]==0, op[s]==1, ...) is formed here. values are taken from avail[]
        sl.add(Or(*[op[s]==j for j in avail]))

        # each operand can refer to one of registers BEFORE the current instruction:
        sl.add(And(op1_reg[s]>=0, op1_reg[s]<s))
        sl.add(And(op2_reg[s]>=0, op2_reg[s]<s))
        sl.add(And(op3_reg[s]>=0, op3_reg[s]<s))

    # fill inputs:
    for i in range(len(INPUTS)):
        sl.add(R[i]==INPUTS[i])
    # fill outputs, "must be's"
    for o in range(len(OUTPUTS)):
        sl.add(R[STEPS-(o+1)]==list(reversed(OUTPUTS))[o])

    # connect each register to "simulator":
    for s in range(len(INPUTS), STEPS):
        sl.add(R[s]==simulate_op(R, op[s], op1_reg[s], op2_reg[s], op3_reg[s]))

    tmp=sl.check()
    if tmp==sat:
        print ("sat!")
        m=sl.model()
        #print (m)
        print_model(m, R, STEPS, op, op1_reg, op2_reg, op3_reg)
        selftest(m, STEPS, op, op1_reg, op2_reg, op3_reg)
        exit(0)
    else:
        print (tmp)

for s in range(len(INPUTS)+len(OUTPUTS), MAX_STEPS):
    attempt(s)
```

I could generate only small circuits maybe up to ≈ 10 gates, but this is interesting nonetheless.

Also, I’ve always wondering how you can do something usable for Apollo Guidance Computer, which had only one single gate: NOR3? See also its schematics: <http://klabs.org/history/ech/agc_schematics/>. The answer is De Morgan’s laws, but this is not obvious.

INPUTS[] has all possible bit combinations for all inputs, or all possible truth tables. OUTPUTS[] has truth table for each output. All the rest is processed in bitsliced manner. Given that, the resulting program will work on 4/8/16- bit CPU and will generate defined OUTPUTS for defined INPUTS. Or, this program can be treated just like a logic circuit.

AND gate

How to build 2-input AND gate using only OR’s and NOT’s?

```
INPUTS=[0b1100, 0b1010]
OUTPUTS=[0b1000]
BITS=4
avail=[I_OR, I_NOT]

...

r0=input                 1100
r1=input                 1010
r2=NOT r1                 0101
r3=NOT r0                 0011
r4=OR r3, r2             0111
r5=NOT r4                 1000
```

This is indeed like stated in De Morgan’s laws: x ∧ y is equivalent to ¬(¬x ∨ ¬y). Can be used for obfuscation?

Now using only NOR3 gate?

```
avail=[I_NOR3]

...

r0=input                 1100
r1=input                 1010
r2=NOR3 r1, r1, r1       0101
r3=NOR3 r2, r0, r0       0010
r4=NOR3 r3, r2, r2       1000
```

XOR gate

How to build 2-input XOR using only OR’s and NOT’s?

```
INPUTS=[0b1100, 0b1010]
OUTPUTS=[0b0110]
BITS=4
avail=[I_OR, I_NOT]

...
7 instructions
r0=input                 1100
r1=input                 1010
r2=OR r1, r0             1110
r3=NOT r2                 0001
r4=OR r0, r3             1101
r5=NOT r4                 0010
r6=OR r1, r3             1011
r7=NOT r6                 0100
r8=OR r5, r7             0110
```

... using only AND’s and NOT’s?

```
avail=[I_AND, I_NOT]
...
r0=input                 1100
r1=input                 1010
r2=NOT r1                 0101
r3=AND r1, r0            1000
r4=NOT r3                 0111
r5=NOT r0                 0011
r6=AND r2, r5            0001
r7=NOT r6                 1110
r8=AND r4, r7            0110
```

... using only NOR3 gates?

```
avail=[I_NOR3]
...
r0=input                 1100
r1=input                 1010
r2=NOR3 r1, r1, r1       0101
r3=NOR3 r0, r0, r1       0001
r4=NOR3 r0, r2, r3       0010
r5=NOR3 r2, r4, r2       1000
r6=NOR3 r3, r5, r3       0110
```

Full-adder

According to Wikipedia, [full-adder](https://en.wikipedia.org/wiki/Adder_(electronics%29) can be constructed using two XOR gates, two AND gates and one OR gate. But I had no idea 3 XORs and 2 ANDs can be used instead:

```
INPUTS=[0b11110000, 0b11001100, 0b10101010]
OUTPUTS=[0b11101000, 0b10010110] # carry-out, sum
BITS=8
avail=[I_AND, I_OR, I_XOR, I_NOT]

...

5 instructions
r0=input                 11110000
r1=input                 11001100
r2=input                 10101010
r3=XOR r2, r1            01100110
r4=AND r0, r3            01100000
r5=AND r2, r1            10001000
r6=XOR r4, r5            11101000
r7=XOR r0, r3            10010110
```

... using only NOR3 gates:

```
avail=[I_NOR3]
...
8 instructions
r0=input                 11110000
r1=input                 11001100
r2=input                 10101010
r3=NOR3 r0, r0, r1       00000011
r4=NOR3 r2, r3, r1       00010000
r5=NOR3 r3, r2, r0       00000100
r6=NOR3 r3, r0, r5       00001000
r7=NOR3 r5, r2, r4       01000001
r8=NOR3 r3, r4, r1       00100000
r9=NOR3 r3, r5, r4       11101000
r10=NOR3 r8, r7, r6      10010110
```

POPCNT

Smallest circuit to count bits in 3-bit input, producing 2-bit output:

```
INPUTS=[0b11110000, 0b11001100, 0b10101010]
OUTPUTS=[0b11101000, 0b10010110] # high, low
BITS=8
avail=[I_AND, I_OR, I_XOR, I_NOT]
...
5 instructions
r0=input                 11110000
r1=input                 11001100
r2=input                 10101010
r3=XOR r2, r1            01100110
r4=AND r0, r3            01100000
r5=AND r2, r1            10001000
r6=XOR r4, r5            11101000
r7=XOR r0, r3            10010110
```

... using only NOR3 gates:

```
avail=[I_NOR3]
...
8 instructions
r0=input                 11110000
r1=input                 11001100
r2=input                 10101010
r3=NOR3 r0, r0, r1       00000011
r4=NOR3 r2, r3, r1       00010000
r5=NOR3 r3, r2, r0       00000100
r6=NOR3 r3, r0, r5       00001000
r7=NOR3 r5, r2, r4       01000001
r8=NOR3 r3, r4, r1       00100000
r9=NOR3 r3, r5, r4       11101000
r10=NOR3 r8, r7, r6      10010110
```

Circuit for a central ”g” segment of 7-segment display

![Figure](media/sat-smt-by-example-p405-296-239.png)

(The image taken from [Wikipedia](https://commons.wikimedia.org/wiki/File:7-segment_labeled.svg).)

I couldn’t find a circuit for the all 7 segments, but found for one, a central one (”g”). Yes, encoders like these are usually implemented using a ROM. But I always been wondering, how to do this using only gates.

The truth table for ”g” segment I’ve used from this table:

![Figure](media/sat-smt-by-example-p406-121-120.png)

(The image taken from <http://www.nutsvolts.com>.)

```
INPUTS=[0b1111111100000000, 0b1111000011110000, 0b1100110011001100, 0b1010101010101010]
# "g" segment, like here: http://www.nutsvolts.com/uploads/wygwam/NV_0501_Marston_Figure02.jpg
OUTPUTS=[0b1110111101111100] # g
BITS=16
avail=[I_AND, I_OR, I_XOR, I_NOT]
...
5 instructions
r0=input                 1111111100000000
r1=input                 1111000011110000
r2=input                 1100110011001100
r3=input                 1010101010101010
r4=AND r3, r1            1010000010100000
r5=XOR r4, r0            0101111110100000
r6=XOR r4, r2            0110110001101100
r7=XOR r5, r1            1010111101010000
r8=OR r7, r6             1110111101111100
```

Using only NOR3 gates:

```
avail=[I_NOR3]
...
8 instructions
r0=input                 1111111100000000
r1=input                 1111000011110000
r2=input                 1100110011001100
r3=input                 1010101010101010
r4=NOR3 r1, r1, r1       0000111100001111
r5=NOR3 r3, r3, r4       0101000001010000
r6=NOR3 r2, r0, r0       0000000000110011
r7=NOR3 r6, r6, r5       1010111110001100
r8=NOR3 r4, r0, r7       0000000001110000
r9=NOR3 r8, r7, r2       0001000000000011
r10=NOR3 r0, r8, r4      0000000010000000
r11=NOR3 r9, r10, r10    1110111101111100
```

But what about bruteforce?

Let’s imagine, a program of 5 instructions, each can be one of four (AND/OR/XOR/NOT).

There are can be 4^2 ⋅ 4 first instructions (that is connected to r4). Two operands, each can be connected to one of 4 inputs (r0...r3). Four instructions: 4.

There are can be 5^2 ⋅ 4 second instructions... and 8^2 ⋅ 4 fifth instructions. How many programs there can be?

s+i−1 jo ⋅ m ∏

j=i

*Figure 15.1: The general formula. j = how many inputs available to an instruction at a step; i = total number of inputs of a program (4 in my case); s = total number of instructions in program (steps); o = total number of operands each instruction has; m = how many instructions available to choose from.*

(4^2 ⋅ 4) ⋅ (5^2 ⋅ 4) ⋅ (6^2 ⋅ 4) ⋅ (7^2 ⋅ 4) ⋅ (8^2 ⋅ 4) = 46242201600 And log2(46242201600) ≈ 35 bits. This is feasible on a fast computer. Now what about a program of 8 instructions, where each instruction is always NOR and has 3 inputs/operands? 1st instruction: 4^3 ... 8th instruction: 11^3. How many programs there can be?

4^3⋅5^3⋅6^3⋅7^3⋅8^3⋅9^3⋅10^3⋅11^3 = 294451250429952000000. And log2(294451250429952000000) ≈ 68 bits. Way too much for bruteforce.

### 15.1.2 TAOCP 7.1.1 exercises 4 and 5

Found this exercise in [TAOCP section 7.1.1 (Boolean basics)](http://www.cs.utsa.edu/~wagner/knuth/fasc0b.pdf):

![Figure 15.2: Page 3](media/sat-smt-by-example-p408-121-120.png)

*Figure 15.2: Page 3*

![Figure 15.3: Page 34](media/sat-smt-by-example-p408-413-120.png)

*Figure 15.3: Page 34*

I’m not clever enough to solve this manually (yet), but I could try using logic synthesis, as I did before. As they say, “machines should work; people should think”.

The modified Z3Py script:

<https://smt.st/current_tree/synth/logic/TAOCP_711_4_and_5/logic_for_TAOCP.py>

My solution for NAND:

```
3 instructions for OUTPUTS TT (Knuth's representation)= 0000
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101
r3=NAND r1, r2           1111
r4=NAND r3, r3           0000

4 instructions for OUTPUTS TT (Knuth's representation)= 1000
r0=input                 1100
r1=input                 1010
r2=NAND r0, r0           0011
r3=NAND r1, r1           0101
r4=NAND r2, r3           1110
r5=NAND r4, r4           0001

3 instructions for OUTPUTS TT (Knuth's representation)= 0100
r0=input                 1100
r1=input                 1010
r2=NAND r1, r0           0111
r3=NAND r1, r2           1101
r4=NAND r3, r3           0010

1 instructions for OUTPUTS TT (Knuth's representation)= 1100
r0=input                 1100
r1=input                 1010
r2=NAND r0, r0           0011

3 instructions for OUTPUTS TT (Knuth's representation)= 0010
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101
r3=NAND r0, r2           1011
r4=NAND r3, r3           0100

1 instructions for OUTPUTS TT (Knuth's representation)= 1010
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101

4 instructions for OUTPUTS TT (Knuth's representation)= 0110
r0=input                 1100
r1=input                 1010
r2=NAND r0, r1           0111
r3=NAND r2, r1           1101
r4=NAND r2, r0           1011
r5=NAND r3, r4           0110

1 instructions for OUTPUTS TT (Knuth's representation)= 1110
r0=input                 1100
r1=input                 1010
r2=NAND r0, r1           0111

2 instructions for OUTPUTS TT (Knuth's representation)= 0001
r0=input                 1100
r1=input                 1010
r2=NAND r0, r1           0111
r3=NAND r2, r2           1000

5 instructions for OUTPUTS TT (Knuth's representation)= 1001
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101
r3=NAND r2, r0           1011
r4=NAND r3, r0           0111
r5=NAND r2, r3           1110
r6=NAND r5, r4           1001

2 instructions for OUTPUTS TT (Knuth's representation)= 0101
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101
r3=NAND r2, r2           1010

2 instructions for OUTPUTS TT (Knuth's representation)= 1101
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101
r3=NAND r2, r0           1011

2 instructions for OUTPUTS TT (Knuth's representation)= 0011
r0=input                 1100
r1=input                 1010
r2=NAND r0, r0           0011
r3=NAND r2, r2           1100

2 instructions for OUTPUTS TT (Knuth's representation)= 1011
r0=input                 1100
r1=input                 1010
r2=NAND r0, r1           0111
r3=NAND r1, r2           1101

3 instructions for OUTPUTS TT (Knuth's representation)= 0111
r0=input                 1100
r1=input                 1010
r2=NAND r0, r0           0011
r3=NAND r1, r1           0101
r4=NAND r3, r2           1110

2 instructions for OUTPUTS TT (Knuth's representation)= 1111
r0=input                 1100
r1=input                 1010
r2=NAND r1, r1           0101
r3=NAND r2, r1           1111
```

My solution for NAND with 0/1 constants:

```
1 instructions for OUTPUTS TT (Knuth's representation)= 0000
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r3, r3           0000

4 instructions for OUTPUTS TT (Knuth's representation)= 1000
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r1           0101
r5=NAND r0, r0           0011
r6=NAND r4, r5           1110
r7=NAND r6, r6           0001

3 instructions for OUTPUTS TT (Knuth's representation)= 0100
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r0, r0           0011
r5=NAND r4, r1           1101
r6=NAND r5, r3           0010

1 instructions for OUTPUTS TT (Knuth's representation)= 1100
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r0, r3           0011

3 instructions for OUTPUTS TT (Knuth's representation)= 0010
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r0, r1           0111
r5=NAND r4, r0           1011
r6=NAND r5, r3           0100

1 instructions for OUTPUTS TT (Knuth's representation)= 1010
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r3           0101

4 instructions for OUTPUTS TT (Knuth's representation)= 0110
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r0           0111
r5=NAND r4, r0           1011
r6=NAND r1, r4           1101
r7=NAND r6, r5           0110

1 instructions for OUTPUTS TT (Knuth's representation)= 1110
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r0           0111
2 instructions for OUTPUTS TT (Knuth's representation)= 0001
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r0           0111
r5=NAND r4, r4           1000

5 instructions for OUTPUTS TT (Knuth's representation)= 1001
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r1           0101
r5=NAND r4, r0           1011
r6=NAND r5, r4           1110
r7=NAND r0, r1           0111
r8=NAND r7, r6           1001

2 instructions for OUTPUTS TT (Knuth's representation)= 0101
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r1           0101
r5=NAND r4, r4           1010

2 instructions for OUTPUTS TT (Knuth's representation)= 1101
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r0, r1           0111
r5=NAND r0, r4           1011

2 instructions for OUTPUTS TT (Knuth's representation)= 0011
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r0, r0           0011
r5=NAND r4, r4           1100

2 instructions for OUTPUTS TT (Knuth's representation)= 1011
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r0           0111
r5=NAND r1, r4           1101

3 instructions for OUTPUTS TT (Knuth's representation)= 0111
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r1, r1           0101
r5=NAND r0, r0           0011
r6=NAND r5, r4           1110

1 instructions for OUTPUTS TT (Knuth's representation)= 1111
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=NAND r2, r2           1111
```

My solution for ANDN:

```
1 instructions for OUTPUTS TT (Knuth's representation)= 0000
r0=input                 1100
r1=input                 1010
r2=ANDN r1, r1           0000

1 instructions for OUTPUTS TT (Knuth's representation)= 0100
r0=input                 1100
r1=input                 1010
r2=ANDN r0, r1           0010

1 instructions for OUTPUTS TT (Knuth's representation)= 0010
r0=input                 1100
r1=input                 1010
r2=ANDN r1, r0           0100

2 instructions for OUTPUTS TT (Knuth's representation)= 0001
r0=input                 1100
r1=input                 1010
r2=ANDN r0, r1           0010
r3=ANDN r2, r1           1000

2 instructions for OUTPUTS TT (Knuth's representation)= 0101
r0=input                 1100
r1=input                 1010
r2=ANDN r1, r1           0000
r3=ANDN r2, r1           1010

2 instructions for OUTPUTS TT (Knuth's representation)= 0011
r0=input                 1100
r1=input                 1010
r2=ANDN r0, r1           0010
r3=ANDN r2, r0           1100
```

My solution for ANDN with 0/1 constants:

```
1 instructions for OUTPUTS TT (Knuth's representation)= 0000
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r3, r2           0000

2 instructions for OUTPUTS TT (Knuth's representation)= 1000
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r3           0011
r5=ANDN r1, r4           0001

1 instructions for OUTPUTS TT (Knuth's representation)= 0100
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r1           0010

1 instructions for OUTPUTS TT (Knuth's representation)= 1100
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r3           0011

1 instructions for OUTPUTS TT (Knuth's representation)= 0010
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r1, r0           0100

1 instructions for OUTPUTS TT (Knuth's representation)= 1010
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r1, r3           0101

5 instructions for OUTPUTS TT (Knuth's representation)= 0110
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r3           0011
r5=ANDN r1, r4           0001
r6=ANDN r4, r1           1000
r7=ANDN r6, r3           0111
r8=ANDN r5, r7           0110

3 instructions for OUTPUTS TT (Knuth's representation)= 1110
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r1, r0           0100
r5=ANDN r4, r0           1000
r6=ANDN r5, r3           0111

2 instructions for OUTPUTS TT (Knuth's representation)= 0001
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r1           0010
r5=ANDN r4, r1           1000

4 instructions for OUTPUTS TT (Knuth's representation)= 1001
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r1, r0           0100
r5=ANDN r0, r1           0010
r6=ANDN r4, r3           1011
r7=ANDN r5, r6           1001

1 instructions for OUTPUTS TT (Knuth's representation)= 0101
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r2, r1           1010

2 instructions for OUTPUTS TT (Knuth's representation)= 1101
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r1, r0           0100
r5=ANDN r4, r3           1011

1 instructions for OUTPUTS TT (Knuth's representation)= 0011
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r2, r0           1100

2 instructions for OUTPUTS TT (Knuth's representation)= 1011
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r1           0010
r5=ANDN r4, r3           1101

3 instructions for OUTPUTS TT (Knuth's representation)= 0111
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r0, r3           0011
r5=ANDN r1, r4           0001
r6=ANDN r5, r3           1110

1 instructions for OUTPUTS TT (Knuth's representation)= 1111
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r2, r3           1111
```

Correct answers from TAOCP:

![Figure 15.4: Page 51](media/sat-smt-by-example-p416-306-120.png)

*Figure 15.4: Page 51*

My solutions are slightly different: I haven’t ”pass through” instruction, so sometimes a value is copied from the input to the output using NAND/ANDN. Also, my versions are sometimes different, but correct and has the same length.

What about bruteforce? Bruteforce for each ANDN and NAND instructions and 9 steps requires enumerating of 3 ⋅ 10^11 possible solutions:

*Listing 15.1: small*

```
attempt, STEPS= 9
sat!
5 instructions for OUTPUTS TT (Knuth's representation)=0110
r0=input                 1100
r1=input                 1010
r2=input                 0000
r3=input                 1111
r4=ANDN r1, r0           0100
r5=ANDN r4, r3           1011
r6=ANDN r0, r1           0010
r7=ANDN r6, r5           1001
r8=ANDN r7, r3           0110
```

That’s too much.

## 15.2 Program synthesis

Program synthesis is a process of automatic program generation, in accordance with some specific goals.

### 15.2.1 Synthesis of simple program using Z3 SMT-solver

Sometimes, multiplication operation can be replaced with a several operations of shifting/addition/subtraction. Compilers do so, because pack of instructions can be executed faster.

For example, multiplication by 19 is replaced by GCC 5.4 with a pair of instructions: `lea edx, [eax+eax*8]` and `lea eax, [eax+edx*2]`. This is sometimes also called “superoptimization”.

Let’s see if we can find a shortest possible instructions pack for some specified multiplier.

As I’ve already wrote once, SMT-solver can be seen as a solver of huge systems of equations. The task is to construct such system of equations, which, when solved, could produce a short program. I will use electronics analogy here, it can make things a little simpler.

First of all, what our program will be consisting of? There will be 3 operations allowed: ADD/SUB/SHL. Only registers allowed as operands, except for the second operand of SHL (which could be in 1..31 range). Each register will be assigned only once (as in SSA).

And there will be some “magic block”, which takes all previous register states, it also takes operation type, operands and produces a value of next register’s state.

![Figure](media/sat-smt-by-example-p418-121-172.png)

Now let’s take a look on our schematics on top level:

![Figure](media/sat-smt-by-example-p418-218-120.png)

Each block takes previous state of registers and produces new states. There are two chains. First chain takes 0 as state of R0 at the very beginning, and the chain is supposed to produce 0 at the end (since zero multiplied by any value is still zero). The second chain takes 1 and must produce multiplier as the state of very last register (since 1 multiplied by multiplier must equal to multiplier).

Each block is “controlled” by operation type, operands, etc. For each column, there is each own set.

Now you can view these two chains as two equations. The ultimate goal is to find such state of all operation types and operands, so the first chain will equal to 0, and the second to multiplier.

Let’s also take a look into “magic block” inside:

![Figure](media/sat-smt-by-example-p418-429-172.png)

It’s like ALU.

Each selector can be viewed as a simple multipositional switch. If operation is SHL, a value in range of 1..31 is used as second operand.

So you can imagine this electric circuit and your goal is to turn all switches in such a state, so two chains will have 0 and multiplier on output. This sounds like logic puzzle in some way. Now we will try to use Z3 to solve this puzzle.

First, we define all variables:

```
R=[[BitVec('S_s%d_c%d' % (s, c), 32) for s in range(MAX_STEPS)] for c in range (CHAINS)]
op=[Int('op_s%d' % s) for s in range(MAX_STEPS)]
op1_reg=[Int('op1_reg_s%d' % s) for s in range(MAX_STEPS)]
op2_reg=[Int('op2_reg_s%d' % s) for s in range(MAX_STEPS)]
op2_imm=[BitVec('op2_imm_s%d' % s, 32) for s in range(MAX_STEPS)]
```

R[][] is registers state for each chain and each step.

On contrary, `op`/`op1_reg`/`op2_reg`/`op2_imm` variables are defined for each step, but for both chains, since both chains at each column has the same operation/- operands.

Now we must limit count of operations, and also, register’s number for each step must not be bigger than step number, in other words, instruction at each step is allowed to access only registers which were already set before:

```
for s in range(1, STEPS):
    # for each step
    sl.add(And(op[s]>=0, op[s]<=2))
    sl.add(And(op1_reg[s]>=0, op1_reg[s]<s))
    sl.add(And(op2_reg[s]>=0, op2_reg[s]<s))
    sl.add(And(op2_imm[s]>=1, op2_imm[s]<=31))
```

Fix register of first step for both chains:

```
for c in range(CHAINS):
    # for each chain:
    sl.add(R[c][0]==chain_inputs[c])
    sl.add(R[c][STEPS-1]==chain_inputs[c]*multiplier)
```

Now let’s add “magic blocks”:

```
for s in range(1, STEPS):
    sl.add(R[c][s]==simulate_op(R,c, op[s], op1_reg[s], op2_reg[s], op2_imm[s]))
```

Now how “magic block” is defined?

```python
def selector(R, c, s):
    # for all MAX_STEPS:
    return If(s==0, R[c][0],
            If(s==1, R[c][1],
            If(s==2, R[c][2],
            If(s==3, R[c][3],
            If(s==4, R[c][4],
            If(s==5, R[c][5],
            If(s==6, R[c][6],
            If(s==7, R[c][7],
            If(s==8, R[c][8],
            If(s==9, R[c][9],
                0)))))))))) # default

def simulate_op(R, c, op, op1_reg, op2_reg, op2_imm):
    op1_val=selector(R,c,op1_reg)
    return If(op==0, op1_val + selector(R, c, op2_reg),
           If(op==1, op1_val - selector(R, c, op2_reg),
           If(op==2, op1_val << op2_imm,
               0))) # default
```

This is very important to understand: if the operation is ADD/SUB, `op2_imm`’s value is just ignored. Otherwise, if operation is SHL, value of `op2_reg` is ignored. Just like in case of digital circuit.

The code: <https://smt.st/current_tree/synth/pgm/mult/mult.py> Now let’s see how it works:

```
% ./mult.py 12
multiplier= 12
attempt, STEPS= 2
unsat
attempt, STEPS= 3
unsat
attempt, STEPS= 4
sat!
r1=SHL r0, 2
r2=SHL r1, 1
r3=ADD r1, r2
tests are passed
```

The first step is always a step containing 0/1, or, r0. So when our solver reporting about 4 steps, this means 3 instructions.

Something harder:

```
% ./mult.py 123
multiplier= 123
attempt, STEPS= 2
unsat
attempt, STEPS= 3
unsat
attempt, STEPS= 4
unsat
attempt, STEPS= 5
sat!
r1=SHL r0, 2
r2=SHL r1, 5
r3=ADD r0, r1
r4=SUB r2, r3
tests are passed
```

Now the code multiplying by 1234:

```
r1=SHL r0, 6
r2=ADD r0, r1
r3=ADD r2, r1
r4=SHL r2, 4
r5=ADD r2, r3
r6=ADD r5, r4
```

Looks great, but it took ≈ 23 seconds to find it on my Intel Xeon CPU E3-1220 @ 3.10GHz. I agree, this is far from practical usage. Also, I’m not quite sure that this piece of code will work faster than a single multiplication instruction. But anyway, it’s a good demonstration of SMT solvers capabilities.

The code multiplying by 12345 (≈ 150 seconds):

```
r1=SHL r0, 5
r2=SHL r0, 3
r3=SUB r2, r1
r4=SUB r1, r3
r5=SHL r3, 9
r6=SUB r4, r5
r7=ADD r0, r6
```

Multiplication by 123456 (≈ 17 minutes on old Intel(R) Core(TM) i5-2520M CPU @ 2.50GHz):

```
attempt, STEPS= 8
sat!
r1=SHL r0, 2
r2=SHL r1, 8
r3=SHL r1, 4
r4=SUB r3, r2
r5=SUB r4, r1
r6=SHL r5, 7
r7=SUB r3, r6
tests are passed
```

What multipliers are possible? I tried all multipliers in the [1..2530] range with success. Further work: try more.

Few notes

I’ve removed SHR instruction support, simply because the code multiplying by a constant makes no use of it. Even more: it’s not a problem to add support of constants as second operand for all instructions, but again, you wouldn’t find a piece of code which does this job and uses some additional constants. Or maybe I wrong?

Of course, for another job you’ll need to add support of constants and other operations. But at the same time, it will work slower and slower. So I had to keep ISA[^1] of this toy CPU as compact as possible.

The code

<https://smt.st/current_tree/synth/pgm/mult>

See also

Multiplication using a series of additions also called addition chain. [See Alexander A. Stepanov, Daniel E. Rose – From Mathematics to Generic Programming, section 2.1 Egyptian Multiplication.]

### 15.2.2 Rockey dongle: finding unknown algorithm using only input/output pairs

Some smartcards can execute Java or .NET code - that’s the way to hide your sensitive algorithm into chip that is very hard to break (decapsulate). For example, one may encrypt/decrypt data files by hidden crypto algorithm rendering software piracy of such software close to impossible—an encrypted date file created on software with connected smartcard would be impossible to decrypt on cracked version of the same software. (This leads to many nuisances, though.) That’s what is called black box.

Some software protection dongles offers this functionality too. One example is Rockey 4[^2].

![Figure 15.5: Rockey 4 dongle](media/sat-smt-by-example-p422-206-142.jpg)

*Figure 15.5: Rockey 4 dongle*

This is a small dongle connected via USB. Is contain some user-defined memory but also memory for user algorithms.

The virtual (toy) CPU for these algorithms is very simple: it offer only 8 16- bit registers (however, only 4 can be set and read) and 8 operations (addition, subtraction, cyclic left shifting, multiplication, OR, XOR, AND, negation).

Second instruction argument can be a constant (from 0 to 63) instead of register.

Each algorithm is described by string like `A=A+B, B=C*13, D=D^A, C=B*55, C=C&A, D=D|A, A=A*9, A=A&B`.

There are no memory, stack, conditional/unconditional jumps, etc. Each algorithm, obviously, can’t have side effects, so they are actually pure functions and their results can be memoized.

By the way, as it has been mentioned in Rockey 4 manual, first and last instruction cannot have constants. Maybe that’s because these fields used for some internal data: each algorithm start and end should be marked somehow internally anyway.

Would it be possible to reveal hidden impossible-to-read algorithm only by recording input/output dongle traffic? Common sense tell us “no”. But we can try anyway.

Since, my goal wasn’t to break into some Rockey-protected software, I was interesting only in limits (which algorithms could we find), so I make some things simpler: we will work with only 4 16-bit registers, and there will be only 6 operations (add, subtract, multiply, OR, XOR, AND).

Let’s first calculate, how much information will be used in brute-force case. There are 384 of all possible instructions in `reg=reg,op,reg` format for 4 registers and 6 operations, and also 6144 instructions in `reg=reg,op,constant` format. Remember that constant limited to 63 as maximal value? That help us for a little.

So, there are 6528 of all possible instructions. This mean, there are ≈ 1.1⋅10^19 5-instruction algorithms. That’s too much.

How can we express each instruction as system of equations? While remembering some school mathematics, I wrote this:

```
Function one\_step()=

# Each Bx is integer, but may be only 0 or 1.

# only one of B1..B4 and B5..B9 can be set
reg1=B1*A + B2*B + B3*C + B4*D
reg_or_constant2=B5*A + B6*B + B7*C + B8*D + B9*constant
reg1 should not be equal to reg_or_constant2

# Only one of B10..B15 can be set
result=result+B10*(reg1*reg2)
result=result+B11*(reg1^reg2)
result=result+B12*(reg1+reg2)
result=result+B13*(reg1-reg2)
result=result+B14*(reg1|reg2)
result=result+B15*(reg1&reg2)

B16 - true if register isn't updated in this part
B17 - true if register is updated in this part
(B16 cannot be equal to B17)
A=B16*A + B17*result
B=B18*A + B19*result
C=B20*A + B21*result
D=B22*A + B23*result
```

That’s how we can express each instruction in algorithm.

5-instructions algorithm can be expressed like this:

```
one_step (one_step (one_step (one_step (one_step (input_registers))))).
```

Let’s also add five known input/output pairs and we’ll get system of equations like this:

```
one_step (one_step (one_step (one_step (one_step (input_1)))))==output_1
one_step (one_step (one_step (one_step (one_step (input_2)))))==output_2
one_step (one_step (one_step (one_step (one_step (input_3)))))==output_3
one_step (one_step (one_step (one_step (one_step (input_4)))))==output_4
.. etc
```

So the question now is to find 5 ⋅ 23 Boolean values satisfying known input/output pairs.

I wrote small utility to probe Rockey 4 algorithm with random numbers, it produce results in form:

```
RY_CALCULATE1: (input) p1=30760 p2=18484 p3=41200 p4=61741 (output) p1=49244 p2=11312 p3=27587 p4=12657
RY_CALCULATE1: (input) p1=51139 p2=7852 p3=53038 p4=49378 (output) p1=58991 p2=34134 p3=40662 p4=9869
RY_CALCULATE1: (input) p1=60086 p2=52001 p3=13352 p4=45313 (output) p1=46551 p2=42504 p3=61472 p4=1238
RY_CALCULATE1: (input) p1=48318 p2=6531 p3=51997 p4=30907 (output) p1=54849 p2=20601 p3=31271 p4=44794
```

p1/p2/p3/p4 are just another names for A/B/C/D registers.

Now let’s start with Z3. We will need to express Rockey 4 toy CPU in Z3Py (Z3 Python API) terms.

It can be said, my Python script is divided into two parts:

- constraint definitions (like, output_1 should be n for input_1=m, constant cannot be greater than 63, etc);
- functions constructing system of equations.

This piece of code define some kind of structure consisting of 4 named 16-bit variables, each represent register in our toy CPU.

```
Registers_State=Datatype ('Registers_State')
Registers_State.declare('cons', ('A', BitVecSort(16)), ('B', BitVecSort(16)), ('C', BitVecSort(16)), ('D', BitVecSort(16)))
Registers_State=Registers_State.create()
```

These enumerations define two new types (or sorts in Z3’s terminology):

```
Operation, (OP_MULT, OP_MINUS, OP_PLUS, OP_XOR, OP_OR, OP_AND) = EnumSort('Operation', ('OP_MULT', 'OP_MINUS', 'OP_PLUS', 'OP_XOR', 'OP_OR', 'OP_AND'))

Register, (A, B, C, D) = EnumSort('Register', ('A', 'B', 'C', 'D'))
```

This part is very important, it defines all variables in our system of equations. `op_step` is type of operation in instruction. `reg_or_constant` is selector between register and constant in second argument — False if it’s a register and True if it’s a constant. `reg_step` is a destination register of this instruction. `reg1_step` and `reg2_step` are just registers at arg1 and arg2. `constant_step` is constant (in case it’s used in instruction instead of arg2).

```
op_step=[Const('op_step%s' % i, Operation) for i in range(STEPS)]
reg_or_constant_step=[Bool('reg_or_constant_step%s' % i) for i inrange(STEPS)]
reg_step=[Const('reg_step%s' % i, Register) for i in range(STEPS)]
reg1_step=[Const('reg1_step%s' % i, Register) for i in range(STEPS)]
reg2_step=[Const('reg2_step%s' % i, Register) for i in range(STEPS)]
constant_step = [BitVec('constant_step%s' % i, 16) for i in range(STEPS)]
```

Adding constraints is very simple. Remember, I wrote that each constant cannot be larger than 63?

```
# according to Rockey 4 dongle manual, arg2 in first andlast instructions cannot be a constant
s.add (reg_or_constant_step[0]==False)
s.add (reg_or_constant_step[STEPS-1]==False)

...

for x in range(STEPS):
   s.add (constant_step[x]>=0, constant_step[x]<=63)
```

Known input/output values are added as constraints too.

So far, I used the fact that multiplication by zero results to zero. As Leopold Kronecker said: “God made the integers; all else is the work of man.” This works in place of If ’s, but clumsy.

We can just use “If” operation instead.

Now let’s see how to construct our system of equations:

```
# Register, Registers_State -> int
def register_selector (register, input_registers):
    return If(register==A, Registers_State.A(input_registers),
           If(register==B, Registers_State.B(input_registers),
If(register==C, Registers_State.C(input_registers),
If(register==D, Registers_State.D(input_registers),
                0)))) # default
```

This function returning corresponding register value from structure. Needless to say, the code above is not executed. `If()` is Z3Py function. The code only declares the function, which will be used in another. Expression declaration resembling LISP PL in some way.

Here is another function where `register_selector()` is used:

```
# Bool, Register, Registers_State, int -> int
def register_or_constant_selector (register_or_constant, register, input_registers, constant):
    return If(register_or_constant==False, register_selector(register, input_registers), constant)
```

The code here is never executed too. It only constructs one small piece of very big expression. But for the sake of simplicity, one can think all these functions will be called during bruteforce search, many times, at fastest possible speed.

```
# Operation, Bool, Register, Register, Int, Registers_State -> int
def one_op (op, register_or_constant, reg1, reg2, constant, input_registers):
    arg1=register_selector(reg1, input_registers)
    arg2=register_or_constant_selector (register_or_constant, reg2, input_registers, constant)
    return If(op==OP_MULT,   arg1*arg2,
           If(op==OP_MINUS,  arg1-arg2,
           If(op==OP_PLUS,   arg1+arg2,
           If(op==OP_XOR,    arg1^arg2,
           If(op==OP_OR,     arg1|arg2,
           If(op==OP_AND,    arg1&arg2,
                          0)))))) # default
```

Here is the expression describing each instruction. `new_val` will be assigned to destination register, while all other registers’ values are copied from input registers’ state:

```
# Bool, Register, Operation, Register, Register, Int, Registers_State -> Registers_State
def one_step (register_or_constant, register_assigned_in_this_step, op, reg1, reg2, constant, input_registers):
    new_val=one_op(op, register_or_constant, reg1, reg2, constant, input_registers)
    return If (register_assigned_in_this_step==A, Registers_State.cons (new_val,
                                   Registers_State.B(input_registers),
                                   Registers_State.C(input_registers),
                                   Registers_State.D(input_registers)),
           If (register_assigned_in_this_step==B, Registers_State.cons (Registers_State.A(input_registers),
                                    new_val,
                                   Registers_State.C(input_registers),
                                   Registers_State.D(input_registers)),
           If (register_assigned_in_this_step==C, Registers_State.cons (Registers_State.A(input_registers),
                                   Registers_State.B(input_registers),
                                    new_val,
                                   Registers_State.D(input_registers)),
           If (register_assigned_in_this_step==D, Registers_State.cons (Registers_State.A(input_registers),
                                   Registers_State.B(input_registers),
                                   Registers_State.C(input_registers),
                                   new_val),
                                                  Registers_State.cons(0,0,0,0))))) # default
```

This is the last function describing a whole n-step program:

```python
def program(input_registers, STEPS):
    cur_input=input_registers
    for x in range(STEPS):
        cur_input=one_step (reg_or_constant_step[x], reg_step[x], op_step[x], reg1_step[x], reg2_step[x], constant_step[x], cur_input)
    return cur_input
```

Again, for the sake of simplicity, it can be said, now Z3 will try each possible registers/operations/constants against this expression to find such combination which satisfy all input/output pairs. Sounds absurd, but this is close to reality. SAT/SMT-solvers indeed tries them all. But the trick is to prune search tree as early as possible, so it will work for some reasonable time. And this is hardest problem for solvers.

Now let’s start with very simple 3-step algorithm: `B=A^D, C=D*D, D=A*C`. Please note: register `A` left unchanged. I programmed Rockey 4 dongle with the algorithm, and recorded algorithm outputs are:

```
RY_CALCULATE1: (input) p1=8803 p2=59946 p3=36002 p4=44743 (output) p1=8803 p2=36004 p3=7857 p4=24691
RY_CALCULATE1: (input) p1=5814 p2=55512 p3=52155 p4=55813 (output) p1=5814 p2=52403 p3=33817 p4=4038
RY_CALCULATE1: (input) p1=25206 p2=2097 p3=55906 p4=22705 (output) p1=25206 p2=15047 p3=10849 p4=43702
RY_CALCULATE1: (input) p1=10044 p2=14647 p3=27923 p4=7325 (output) p1=10044 p2=15265 p3=47177 p4=20508
RY_CALCULATE1: (input) p1=15267 p2=2690 p3=47355 p4=56073 (output) p1=15267 p2=57514 p3=26193 p4=53395
```

It took about one second and only 5 pairs above to find algorithm (on my quad-core Xeon E3-1220 3.1GHz, however, Z3 solver working in single-thread mode):

```
B = A ^ D
C = D * D
D = C * A
```

Note the last instruction: `C` and `A` registers are swapped comparing to version I wrote by hand. But of course, this instruction is working in the same way, because multiplication is commutative operation.

Now if I try to find 4-step program satisfying to these values, my script will offer this:

```
B = A ^ D
C = D * D
D = A * C
A = A | A
```

…and that’s really fun, because the last instruction do nothing with value in register `A`, it’s like NOP[^3]—but still, algorithm is correct for all values given.

Here is another 5-step algorithm: `B=B^D, C=A*22, A=B*19, A=A&42, D=B&C` and values:

```
RY_CALCULATE1: (input) p1=61876 p2=28737 p3=28636 p4=50362 (output) p1=32 p2=46331 p3=50552 p4=33912
RY_CALCULATE1: (input) p1=46843 p2=43355 p3=39078 p4=24552 (output) p1=8 p2=63155 p3=47506 p4=45202
RY_CALCULATE1: (input) p1=22425 p2=51432 p3=40836 p4=14260 (output) p1=0 p2=65372 p3=34598 p4=34564
RY_CALCULATE1: (input) p1=44214 p2=45766 p3=19778 p4=59924 (output) p1=2 p2=22738 p3=55204 p4=20608
RY_CALCULATE1: (input) p1=27348 p2=49060 p3=31736 p4=59576 (output) p1=0 p2=22300 p3=11832 p4=1560
```

It took 37 seconds and we’ve got:

```
B = D ^ B
C = A * 22
A = B * 19
A = A & 42
D = C & B
```

`A=A&42` was correctly deduced (look at these five p1’s at output (assigned to output `A` register): 32,8,0,2,0)

6-step algorithm `A=A+B, B=C*13, D=D^A, C=C&A, D=D|B, A=A&B` and values:

```
RY_CALCULATE1: (input) p1=4110 p2=35411 p3=54308 p4=47077 (output) p1=32832 p2=50644 p3=36896 p4=60884
RY_CALCULATE1: (input) p1=12038 p2=7312 p3=39626 p4=47017 (output) p1=18434 p2=56386 p3=2690 p4=64639
RY_CALCULATE1: (input) p1=48763 p2=27663 p3=12485 p4=20563 (output) p1=10752 p2=31233 p3=8320 p4=31449
RY_CALCULATE1: (input) p1=33174 p2=38937 p3=54005 p4=38871 (output) p1=4129 p2=46705 p3=4261 p4=48761
RY_CALCULATE1: (input) p1=46587 p2=36275 p3=6090 p4=63976 (output) p1=258 p2=13634 p3=906 p4=48966
```

90 seconds and we’ve got:

```
A = A + B
B = C * 13
D = D ^ A
D = B | D
C = C & A
A = B & A
```

But that was simple, however. Some 6-step algorithms are not possible to find, for example:

`A=A^B, A=A*9, A=A^C, A=A*19, A=A^D, A=A&B`. Solver was working too long (up to several hours), so I didn’t even know is it possible to find it anyway.

## Conclusion

This is in fact an exercise in program synthesis.

Some short algorithms for tiny CPUs are really possible to find using so small set set of data. Of course it’s still not possible to reveal some complex algorithm, but this method definitely should not be ignored.

The files

Rockey 4 dongle programmer and reader, Rockey 4 manual, Z3Py script for finding algorithms, input/output pairs: <https://smt.st/current_tree/synth/pgm/rockey>

Further work

Perhaps, constructing LISP-like S-expression can be better than a program for toy-level CPU.

It’s also possible to start with smaller constants and then proceed to bigger. This is somewhat similar to increasing password length in password brute-force cracking.

Exercise

<https://challenges.re/25/>.

### 15.2.3 TAOCP 7.1.3 Exercise 198, UTF-8 encoding and program synthesis by sketching

Found this exercise in TAOCP 7.1.3 (Bitwise Tricks and Techniques):

![Figure 15.6: Exercise from TAOCP book](media/sat-smt-by-example-p428-121-120.png)

*Figure 15.6: Exercise from TAOCP book*

This is like program synthesis by sketching: you give a sketch with several “holes” missing and ask some automated software to fill the “holes”. In our case, a, b and c are “holes”.

Let’s find them using Z3:

```python
#!/usr/bin/env python3
from z3 import *

a, b, c=BitVecs('a b c', 22)

s=Solver()

def bytes_in_UTF8_seq(x):
    if (x>>7)==0:
        return 1
    if (x>>5)==0b110:
        return 2
    if (x>>4)==0b1110:
        return 3
    if (x>>3)==0b11110:
        return 4
    # invalid 1st byte
    return None

for x in range(256):
    t=bytes_in_UTF8_seq(x)
    if t!=None:
        s.add(((a >> ((x>>b) & c)) & 3) == (t-1))

# enumerate all solutions:
results=[]
while s.check() == sat:
    m = s.model()

    print ("a,b,c = 0x%x 0x%x 0x%x" % (m[a].as_long(), m[b].as_long(), m[c].as_long()))

    results.append(m)
    block = []
    for d in m:
        t=d()
        block.append(t != m[d])
    s.add(Or(block))

print ("results total=", len(results))
```

I tried various bit widths for a, b and c and found that 22 bits are enough. I’ve lots of results like:

```
...

a,b,c = 0x250100 0x3 0x381416
a,b,c = 0x258100 0x3 0x381416
a,b,c = 0x258900 0x3 0x381416
a,b,c = 0x250900 0x3 0x381416
a,b,c = 0x251100 0x3 0x381416
a,b,c = 0x259100 0x3 0x381416
a,b,c = 0x259100 0x3 0x389416
a,b,c = 0x251100 0x3 0x389416
a,b,c = 0x251100 0x3 0x189416
a,b,c = 0x259100 0x3 0x189416
a,b,c = 0x259100 0x3 0x189016

...
```

It seems that several least significant bits of a and c are not used. After little experimentation, I’ve come to this:

```
...

# make a,c more aesthetically appealing:
s.add((a&0xffff)==0)
s.add((c&0xffff00)==0)

...
```

And the results:

```
a,b,c = 0x250000 0x3 0x36
a,b,c = 0x250000 0x3 0x16
a,b,c = 0x250000 0x3 0x96
a,b,c = 0x250000 0x3 0xd6
a,b,c = 0x250000 0x3 0xf6
a,b,c = 0x250000 0x3 0x76
a,b,c = 0x250000 0x3 0xb6
a,b,c = 0x250000 0x3 0x56
results total= 8
```

Pick any.

But how it works? Its operation is very similar to the bitwise trick related to leading/trailing zero bits counting based on De Bruijn sequences. Read more about it in Untitled collection of math notes[^4].

The problem is small enough to be tackled by MK85: <https://smt.st/current_tree/synth/pgm/TAOCP_713_198/TAOCP_713_198_MK85.py>

Bruteforce is feasible here.

### 15.2.4 TAOCP 7.1.3 Exercise 203, MMIX MOR instruction and program synthesis by sketching

Found this exercise in TAOCP 7.1.3 (Bitwise Tricks and Techniques):

![Figure 15.7: Screenshot from TAOCP book](media/sat-smt-by-example-p430-243-120.png)

*Figure 15.7: Screenshot from TAOCP book*

What is MOR instruction in MMIX?

![Figure 15.8: Screenshot from the MMIX book](media/sat-smt-by-example-p430-389-120.jpg)

*Figure 15.8: Screenshot from the MMIX book*

( <http://mmix.cs.hm.edu/doc/mmix-doc.pdf> ) Let’s try to solve. We create two functions. First has MOR instructions simulation + the program from TAOCP. The second is a naive implementation.

Then we add “forall” quantifier: for all inputs, both functions must produce the same result. But, we don’t know a/b/c/d/e/f and ask Z3 SMT-solver to

```python
#!/usr/bin/env python3
from z3 import *

s=Solver()
set_param("parallel.enable", True)

a, b, c, d, e=BitVecs('a b c d e', 64)

def simulate_MOR(y,z):
     """
    set each bit of 64-bit result, as:

    $x_i_j = y_0_j z_i_0 \vee y_1_j z_i_1 \vee \cdots \vee y_7_j z_i_7$
    https://latexbase.com/d/bf2243f8-5d0b-4231-8891-66fb47d846f0

    IOW:

    x<byte><bit> = (y<0><bit> AND z<byte><0>) OR (y<1><bit> AND z<byte><1>) OR ... OR (y<7><bit> AND z<byte><7>)
     """

    def get_ij(x, i, j):
        return (x>>(i*8+j))&1

    rt=0
    for byte in range(8):
        for bit in range(8):
              t=0
            for i in range(8):
                t|=get_ij(y, i, bit) & get_ij(z, byte, i)

            pos=byte*8+bit
            rt|=t<<pos

    return rt

def simulate_pgm(x):
    t=simulate_MOR(x,a)
    s=t<<4
    t=s^t
    t=t&b
    t=t+c
    s=simulate_MOR(d,t)
    t=t+e
    y=t+s
    return y

def nibble_to_ASCII(x):
    return If(And(x>=0, x<=9), 0x30+x, 0x61+x-10)

def method2(x):
    rt=0
    for i in range(8):
        rt|=nibble_to_ASCII((x >> i*4)&0xf) << i*8
    return rt

#"""
# new version.
# for all possible 32-bit x's, find such a/b/c/d/e, so that these two parts would be equal to each other
# zero extend x to 64-bit value in both cases
x=BitVec('x', 32)
s.add(ForAll([x], simulate_pgm(ZeroExt(32, x))==method2(ZeroExt(32, x))))
#"""

"""
# previous version:
for i in range(5):
    x=random.getrandbits(32)
    t="%08x" % x
    y=int(''.join("%02X" % ord(c) for c in t), 16)
    print ("%x %x" % (x, y))

    s.add(simulate_pgm(x)==y)
"""

# enumerate all solutions:
results=[]
while s.check() == sat:
    m = s.model()

    print ("a,b,c,d,e = %x %x %x %x %x" % (m[a].as_long(), m[b].as_long(), m[c].as_long(), m[d].as_long(), m[e].as_long()))

    results.append(m)
    block = []
    for d1 in m:
        t=d1()
        block.append(t != m[d1])
    s.add(Or(block))

print ("results total=", len(results))
```

Very slow, it takes 30m on Intel Quad-Core Xeon E3-1270 v3 3.50GHz but found at least one solution:

```
a,b,c,d,e = 8000400020001 f0f0f0f0f0f0f0f 56d656d616969616 411a00000000 bf3fbf3fff7f8000
```

…which is correct (I’ve wrote bruteforce checker, here: <https://smt.st/current_tree/synth/pgm/TAOCP_713_203/check.c>.

D.Knuth’s TAOCP also has answers:

![Figure 15.9: Screenshot from TAOCP book](media/sat-smt-by-example-p432-203-120.png)

*Figure 15.9: Screenshot from TAOCP book*

…which are different, but also correct.

What if a==0x0008000400020001 always? I’m adding a new constraint:

```
s.add(a==0x0008000400020001)
```

We’ve getting many results (much faster, and also correct):

```
...

a,b,c,d,e = 8000400020001 7f0fcf0fcf0f7f0f 1616d6d656561656 8680522903020000 eeeda9aa2e2eee2f
a,b,c,d,e = 8000400020001 7f0fcf0fcf0f6f0f 1616d6d656561656 8680522903020000 eeeda9aa2e2eee2f
a,b,c,d,e = 8000400020001 7f0fcf0fdf0f6f0f 1616d6d656561656 8680522903020000 eeeda9aa2e2eee2f
a,b,c,d,e = 8000400020001 5f0fcf0fdf0f6f0f 1616d6d656561656 8680522903020000 eeeda9aa2e2eee2f

...
```

The files: <https://smt.st/current_tree/synth/pgm/TAOCP_713_203> Bruteforce wouldn’t be feasible, unless you’ll guide it using heuristics.

### 15.2.5 Loading a constant into register using ASCII-only x86 code

... this is a task often required when constructing shellcodes. I’m not sure if this is still relevant these days, however, it was fun to do it.

I’ve picked 3 instructions with ASCII-only opcodes:

```
26 25 xx xx xx xx    and     eax, imm32
26 2D xx xx xx xx    sub     eax, imm32
26 35 xx xx xx xx    xor     eax, imm32
```

Will it be possible to generate such a sequence of instructions, so that the arbitrary 32-bit constant would be loaded into EAX register? Given the fact that the initial value of EAX is unknown, because, let’s say, we can’t reset it? Surely, all 32-bit operands must have ASCII-only bytes as well.

The answer is... using Z3 SMT-solver:

```python
#!/usr/bin/env python3

from z3 import *
import sys, random

BIT_WIDTH=32

MAX_STEPS=20

#CONST=0
#CONST=0x12345678
#CONST=0x0badf00d
#CONST=0xffffffff
CONST=random.randint(0,0x100000000)
print ("CONST=0x%x" % CONST)

CHAINS=30

def simulate_op(R, c, op, op1_val, op2_imm, STEPS):
    return If(op==0, op1_val - op2_imm,
           If(op==1, op1_val ^ op2_imm,
           If(op==2, op1_val & op2_imm,
               0))) # default

op_to_str_tbl=["SUB", "XOR", "AND"]
instructions=len(op_to_str_tbl)

def print_model(m, STEPS, op, op2_imm):
    for s in range(1,STEPS):
        op_n=m[op[s]].as_long()
        op_s=op_to_str_tbl[op_n]
        print ("%s EAX, 0x%x" % (op_s, m[op2_imm[s]].as_long()))

def attempt(STEPS):
    print ("attempt, STEPS=", STEPS)
    sl=Solver()

    R=[[BitVec('S_s%d_c%d' % (s, c), BIT_WIDTH) for s in range(MAX_STEPS)] for c in range (CHAINS)]
    op=[Int('op_s%d' % s) for s in range(MAX_STEPS)]
    op2_imm=[BitVec('op2_imm_s%d' % s, BIT_WIDTH) for s in range(MAX_STEPS)]

    for s in range(1, STEPS):
        # for each step, instruction is in 0..2 range:
        sl.add(Or(op[s]==0, op[s]==1, op[s]==2))

        # each 8-bit byte in operand must be in [0x21..0x7e] range:
        # or 0x20, if space character is tolerated...
        for shift_cnt in [0,8,16,24]:
            sl.add(And((op2_imm[s]>>shift_cnt)&0xff>=0x21),(op2_imm[s]>>shift_cnt)&0xff<=0x7e)

         """
        # or use 0..9, a..z, A..Z:
        for shift_cnt in [0,8,16,24]:
            sl.add(Or(
                And((op2_imm[s]>>shift_cnt)&0xff>=ord('0'),(op2_imm[s]>>shift_cnt)&0xff<=ord('9')),
                And((op2_imm[s]>>shift_cnt)&0xff>=ord('a'),(op2_imm[s]>>shift_cnt)&0xff<=ord('z')),
                And((op2_imm[s]>>shift_cnt)&0xff>=ord('A'),(op2_imm[s]>>shift_cnt)&0xff<=ord('Z'))))
         """

    # for all input random numbers, the result must be CONST:
    for c in range(CHAINS):
        sl.add(R[c][0]==random.randint(0,0x100000000))
        sl.add(R[c][STEPS-1]==CONST)

        for s in range(1, STEPS):
            sl.add(R[c][s]==simulate_op(R,c, op[s], R[c][s-1], op2_imm[s], STEPS))

    tmp=sl.check()
    if tmp==sat:
        print ("sat!")
        m=sl.model()
        print_model(m, STEPS, op, op2_imm)
        exit(0)
    else:
        print (tmp)

for s in range(2, MAX_STEPS):
    attempt(s)
```

What it can generate for zero:

```
AND EAX, 0x3e5a3e28
AND EAX, 0x40214040
```

These two instructions clears EAX. You can understand how it works if you’ll see these operands in binary form:

```
0x3e5a3e28 =    111110010110100011111000101000
0x40214040 =   1000000001000010100000001000000
```

It’s best to have a zero bit for both operands, but this is not always possible, because each of 4 bytes in 32-bit operand must be in [0x21..0x7e] range, so Z3 solver find a way to reset other bits using second instruction.

Running it again:

```
AND EAX, 0x3c5e3621
AND EAX, 0x42214850
```

Operands are different, because SAT solver is probably initialized randomly. Now 0x0badf00d:

```
AND EAX, 0x48273048
AND EAX, 0x31504325
XOR EAX, 0x61212251
SUB EAX, 0x55733244
```

First two AND instruction clears EAX, 3th and 4th makes 0x0badf00d value. Now 0x12345678:

```
AND EAX, 0x41212230
XOR EAX, 0x292f2224
AND EAX, 0x365e4048
XOR EAX, 0x323a5678
```

Slightly different, but also correct.

For some constants, more instructions required:

```
CONST=0xf3c37766
...
AND EAX, 0x21283024
AND EAX, 0x58504050
SUB EAX, 0x31377b56
SUB EAX, 0x3f2f3b5e
XOR EAX, 0x7c5a3e2a
```

Now what if, for aesthetical reasons maybe, we would limit all printable characters to 0..9, a..z, A..Z (comment/uncomment corresponding fragments of the source code)? This is not a problem at all.

However, if to limit to a..z, A..Z, it needs more instructions, but this is still correct (8 instructions to clear EAX register):

```
CONST=0x0
...
XOR EAX, 0x43685575
SUB EAX, 0x6c747a6f
XOR EAX, 0x59525541
AND EAX, 0x65755454
XOR EAX, 0x57416643
AND EAX, 0x76767757
SUB EAX, 0x556f7547
AND EAX, 0x42424242
```

However, 7 instructions for 0x12345678 constant:

```
CONST=0x12345678
...
AND EAX, 0x6f77414d
SUB EAX, 0x646b7845
AND EAX, 0x41674a54
SUB EAX, 0x47414744
AND EAX, 0x49486d41
XOR EAX, 0x53757778
AND EAX, 0x7274567a
```

Further work: use ForAll quantifier instead of randomly generated test inputs... also, we could try INC EAX/DEC EAX instructions.

What about bruteforce? Each instruction is at least 32 bits... Not feasible, unless you can find heuristics...

### 15.2.6 Further reading

”A toy code generator” <https://github.com/nickgildea/z3_codegen> — Nick Gildea has introduced a ”set” instruction, loading a value into register.

The “Dragon book” (Alfred V. Aho, Monica S. Lam, Ravi Sethi, Jeffrey D. Ullman – Compilers. Principles, Techniques, and Tools), 2nd ed., 2006, has a part 6.2.3 Triples, which describes the same way of representing programs like I do here is this book.

## 15.3 DFA (Deterministic Finite Automaton) synthesis

### 15.3.1 DFA accepting a 001 substring

This example shows how to design a finite automaton E2 to recognize the regular language of all strings that contain the string 001 as a substring. For example, 0010, 1001, 001, and 11111110011111 are all in the language, but 11 and 0000 are not. How would you recognize this language if you were pretending to be E2?

( M.Sipser — Introduction to the Theory of Computation, 2ed, p43, Example 1.21. )

```python
#!/usr/bin/env python3
from z3 import *
import sys, random, os

state=[[Int('state_%d_%d' % (s, b)) for b in range(2)] for s in range(100)]

INITIAL_STATE=0
INVALID_STATE=999

# construct FA for z3
def transition (STATES, s, i):
    # this is like switch()

    rt=IntVal(INVALID_STATE)
    for j in range(STATES):
        rt=If(And(s==IntVal(j), i==0), state[j][0], rt)
        rt=If(And(s==IntVal(j), i==1), state[j][1], rt)
    return rt

# construct FA for z3
def FA(STATES, input_string):
    s=IntVal(INITIAL_STATE)
    for i in input_string:
        s=transition(STATES, s, int(i))
    return s

def print_model(STATES, m):
    print ("[state, input, new state]")
    for i in range(STATES):
        print ("[%d, \"0\", %d]," % (i, m[state[i][0]].as_long()))
        print ("[%d, \"1\", %d]," % (i, m[state[i][1]].as_long()))

    f=open("1.gv", "wt")
    f.write("digraph finite_state_machine {\n")
    f.write("\trankdir=LR;\n")
    f.write("\tsize=\"8,5\"\n")
    f.write("\tnode [shape = doublecircle]; S_0 S_"+str(STATES-1)+";\n");
    f.write("\tnode [shape = circle];\n");

    FA={}
    for s in range(STATES):
        f.write("\tS_%d -> S_%d [ label = \"0\" ];\n" % (s, m[state[s][0]].as_long()))
        f.write("\tS_%d -> S_%d [ label = \"1\" ];\n" % (s, m[state[s][1]].as_long()))
        FA[s]=(m[state[s][0]].as_long(), m[state[s][1]].as_long())
    f.write("}\n")
    f.close()
    os.system("dot -Tpng 1.gv > 1.png") # run GraphViz

def attempt(STATES):
    print ("STATES=", STATES)
    sl=Solver()
    # Z3 multithreading, starting at 4.8.x:
    set_param("parallel.enable", True)

    for s in range(STATES):
        for b in range(2):
            sl.add(And(state[s][b]>=0, state[s][b]<STATES))

    ACCEPTING_STATE=STATES-1

    for i in range(256):
        b=bin(i)[2:]
        if "001" in b:
            sl.add(FA(STATES, b)==ACCEPTING_STATE)
        else:
            sl.add(FA(STATES, b)!=ACCEPTING_STATE)

    result=[]

    if sl.check() == unsat:
        return
    m = sl.model()
    print_model(STATES, m)
    exit(0)

for i in range(2, 100):
    attempt(i)
```

![Figure](media/sat-smt-by-example-p437-121-120.png)

### 15.3.2 DFA accepting a binary substring divisible by prime number

A problem: construct a regular expression accepting binary number divisible by 3.

”1111011” (123) is, ”101010101011” (2731) is not.

Some discussion and the correct expressions:

- [1](https://stackoverflow.com/questions/7974655/regex-for-binary-multiple-of-3)
- [2](https://stackoverflow.com/questions/844867/check-if-a-number-is-divisible-by-3)
- [3](https://stackoverflow.com/questions/867279/regular-expression-to-define-some-binary-sequence)
- <https://www.regextester.com/96234>

I couldn’t generate RE, but I can generate a minimal DFA:

```python
#!/usr/bin/env python3
from z3 import *
import sys, random, os

state=[[Int('state_%d_%d' % (s, b)) for b in range(2)] for s in range(100)]

INITIAL_STATE=0
INVALID_STATE=999

# construct FA for z3
def transition (STATES, s, i):
    # this is like switch()

    rt=IntVal(INVALID_STATE)
    for j in range(STATES):
        rt=If(And(s==IntVal(j), i==0), state[j][0], rt)
        rt=If(And(s==IntVal(j), i==1), state[j][1], rt)
    return rt

# construct FA for z3
def FA(STATES, input_string):
    s=IntVal(INITIAL_STATE)
    for i in input_string:
        s=transition(STATES, s, int(i))
    return s

# simulate FA for testing purpose:
def simulate_FA(input_, FA):
    s=INITIAL_STATE
    for i in input_:
        if i=='0':
            s=FA[s][0]
        else:
            s=FA[s][1]
    return s

def test_FA (DIVISOR, STATES, FA):
    ACCEPTING_STATE=STATES-1
    for i in range(10000):
        rnd=random.randint(1,100000000000000)
        b=bin(rnd)[2:]
        final_state=simulate_FA(b, FA)
        if (rnd % DIVISOR)==0:
            if final_state!=ACCEPTING_STATE:
                print ("error! FA is invalid")
                exit(0)
        else:
            if final_state==ACCEPTING_STATE:
                print ("error! FA is invalid")
                exit(0)
    print ("test OK")

def print_model(DIVISOR, STATES, m):
    print ("[state, input, new state]")
    for i in range(STATES):
        print ("[%d, \"0\", %d]," % (i, m[state[i][0]].as_long()))
        print ("[%d, \"1\", %d]," % (i, m[state[i][1]].as_long()))

    fname_base="DIVISOR_%d_STATES_%d" % (DIVISOR, STATES)
    f=open(fname_base+".gv", "wt")
    f.write("digraph finite_state_machine {\n")
    f.write("\trankdir=LR;\n")
    f.write("\tsize=\"8,5\"\n")
    f.write("\tnode [shape = doublecircle]; S_0 S_"+str(STATES-1)+";\n");
    f.write("\tnode [shape = circle];\n");

    FA={}
    for s in range(STATES):
        f.write("\tS_%d -> S_%d [ label = \"0\" ];\n" % (s, m[state[s][0]].as_long()))
        f.write("\tS_%d -> S_%d [ label = \"1\" ];\n" % (s, m[state[s][1]].as_long()))
        FA[s]=(m[state[s][0]].as_long(), m[state[s][1]].as_long())
    f.write("}\n")
    f.write("// STATES=%d\n" % STATES)
    f.close()
    os.system("dot -Tpng "+fname_base+".gv > "+fname_base+".png") # run GraphViz
    test_FA (DIVISOR, STATES, FA)

def attempt(DIVISOR, STATES):
    print ("DIVISOR=%d STATES=%d" % (DIVISOR, STATES))
    sl=Solver()
    # Z3 multithreading, starting at 4.8.x:
    set_param("parallel.enable", True)
    #sl.set("timeout", 60*60) # 1h

    for s in range(STATES):
        for b in range(2):
            sl.add(And(state[s][b]>=0, state[s][b]<STATES))

    ACCEPTING_STATE=STATES-1

    # may be lower for low DIVISOR's like 3 or 5.
    # but 256 is safe choice for DIVISOR's up to 9
    #for i in range(256):
    for i in range(512):
        b=bin(i)[2:]
        if (i % DIVISOR)==0:
            sl.add(FA(STATES, b)==ACCEPTING_STATE)
        else:
            sl.add(FA(STATES, b)!=ACCEPTING_STATE)

    result=[]

    if sl.check() == unsat:
        print ("unsat")
        return False
    if sl.check() == unknown:
        print ("unknown")
        return False
    m = sl.model()
    print_model(DIVISOR, STATES, m)
    return True

DIVISOR=int(sys.argv[1])
STATES=int(sys.argv[2])
attempt(DIVISOR, STATES)
```

As you can see, it has testing procedure, which is, in turn, can be used instead of RE matcher, if you really need to match numbers divisible by 3.

States in double circles — initial (`S_0`) and accepting:

![Figure 15.10: DFA for numbers divisible by 3 (4 states) (minimal)](media/sat-smt-by-example-p439-267-120.png)

*Figure 15.10: DFA for numbers divisible by 3 (4 states) (minimal)*

... is almost like the one someone posted [here](https://stackoverflow.com/questions/7974655/regex-for-binary-multiple-of-3), but my solution has two separate states as initial and accepting.

Some of solutions are hard to find manually.

DFAs are bigger for prime numbers, of course, and smaller for even numbers.

![Figure 15.11: DFA for numbers divisible by 2 (2 states) (minimal)](media/sat-smt-by-example-p439-497-120.png)

*Figure 15.11: DFA for numbers divisible by 2 (2 states) (minimal)*

![Figure 15.12: DFA for numbers divisible by 4 (3 states) (minimal)](media/sat-smt-by-example-p440-121-120.png)

*Figure 15.12: DFA for numbers divisible by 4 (3 states) (minimal)*

![Figure 15.13: DFA for numbers divisible by 5 (6 states) (minimal)](media/sat-smt-by-example-p440-374-120.png)

*Figure 15.13: DFA for numbers divisible by 5 (6 states) (minimal)*

![Figure 15.14: DFA for numbers divisible by 6 (4 states) (minimal)](media/sat-smt-by-example-p440-540-120.png)

*Figure 15.14: DFA for numbers divisible by 6 (4 states) (minimal)*

![Figure 15.15: DFA for numbers divisible by 7 (8 states) (minimal)](media/sat-smt-by-example-p441-121-120.png)

*Figure 15.15: DFA for numbers divisible by 7 (8 states) (minimal)*

![Figure 15.16: DFA for numbers divisible by 8 (4 states) (minimal)](media/sat-smt-by-example-p441-259-120.png)

*Figure 15.16: DFA for numbers divisible by 8 (4 states) (minimal)*

![Figure 15.17: DFA for numbers divisible by 9 (10 states) (minimal)](media/sat-smt-by-example-p441-465-120.png)

*Figure 15.17: DFA for numbers divisible by 9 (10 states) (minimal)*

![Figure 15.18: DFA for numbers divisible by 10 (6 states) (minimal)](media/sat-smt-by-example-p442-121-120.png)

*Figure 15.18: DFA for numbers divisible by 10 (6 states) (minimal)*

These DFAs above are guaranteed to be minimal.

The following DFA may not be minimal. I couldn’t find it for 11 states after Z3 working for one hour, but I could find it for 12 states. So it may be minimal, but may be not.

![Figure 15.19: DFA for numbers divisible by 11 (12 states) (may be not minimal)](media/sat-smt-by-example-p442-375-120.png)

*Figure 15.19: DFA for numbers divisible by 11 (12 states) (may be not minimal)*

But this is minimal:

![Figure 15.20: DFA for numbers divisible by 12 (5 states) (minimal)](media/sat-smt-by-example-p442-521-120.png)

*Figure 15.20: DFA for numbers divisible by 12 (5 states) (minimal)*

May not be minimal again. Search failed for 11, 12, 13 states (one hour for each), but found for 14 states:

![Figure 15.21: DFA for numbers divisible by 13 (14 states) (may be not minimal)](media/sat-smt-by-example-p443-159-120.png)

*Figure 15.21: DFA for numbers divisible by 13 (14 states) (may be not minimal)*

![Figure 15.22: DFA for numbers divisible by 14 (8 states) (minimal)](media/sat-smt-by-example-p443-308-120.png)

*Figure 15.22: DFA for numbers divisible by 14 (8 states) (minimal)*

May be not be minimal. Search failed for 10..15 states, but found for 16 states:

![Figure 15.23: DFA for numbers divisible by 15 (16 states) (may be not minimal)](media/sat-smt-by-example-p443-498-120.png)

*Figure 15.23: DFA for numbers divisible by 15 (16 states) (may be not minimal)*

![Figure 15.24: DFA for numbers divisible by 16 (5 states) (minimal)](media/sat-smt-by-example-p444-121-120.png)

*Figure 15.24: DFA for numbers divisible by 16 (5 states) (minimal)*

Further work

Convert DFAs to RE...

What about bruteforce?

For 10 vertices, you have to enumerate (10⋅10)^10 = 10^20 DFAs, or log2(10 ⋅ 10)^10 ≈ 66 bits.

The files

<https://smt.st/current_tree/synth/DFA> A problem from the “Digital Logic RTL & Verilog Interview Questions” book

![Figure 15.25: A problem from the “Digital Logic RTL & Verilog Interview Ques-](media/sat-smt-by-example-p445-163-155.jpg)

*Figure 15.25: A problem from the “Digital Logic RTL & Verilog Interview Questions” book*

I’ve found the problem [here](https://www.facebook.com/yuri.panchul/posts/10159286775398392) (Russian Facebook post). The book is available at amazon[^5]. More information on [its website](http://www.verilogcode.com/).

### 15.3.3 Further reading

<https://en.wikipedia.org/wiki/Induction_of_regular_languages>

### 15.3.4 Food for thought

There is a lot of information about divisibility tests in decimal base: <https://mathworld.wolfram.com/DivisibilityTests.html>.

## 15.4 Other

### 15.4.1 Graph theory: degree sequence problem / graph realization problem

The degree sequence of an undirected graph is the non-increasing sequence of its vertex degrees;[2] for the above graph it is (5, 3, 3, 2, 2, 1, 0). The degree sequence is a graph invariant so isomorphic graphs have the same degree sequence. However, the degree sequence does not, in general, uniquely identify a graph; in some cases, non-isomorphic graphs have the same degree sequence.

The degree sequence problem is the problem of finding some or all graphs with the degree sequence being a given non-increasing sequence of positive integers. (Trailing zeroes may be ignored since they are trivially realized by adding an appropriate number of isolated vertices to the graph.) A sequence which is the degree sequence of some graph, i.e. for which the degree sequence problem has a solution, is called a graphic or graphical sequence. As a consequence of the degree sum formula, any sequence with an odd sum, such as (3, 3, 1), cannot be realized as the degree sequence of a graph. The converse is also true: if a sequence has an even sum, it is the degree sequence of a multigraph. The construction of such a graph is straightforward: connect vertices with odd degrees in pairs by a matching, and fill out the remaining even degree counts by self-loops. The question of whether a given degree sequence can be realized by a simple graph is more challenging. This problem is also called graph realization problem and can either be solved by the Erdős–Gallai theorem or the Havel–Hakimi algorithm. The problem of finding or estimating the number of graphs with a given degree sequence is a problem from the field of graph enumeration.

( <https://en.wikipedia.org/wiki/Degree_(graph_theory)> )

The graph realization problem is a decision problem in graph theory. Given a finite sequence (d1, . . . , dn) of natural numbers, the problem asks whether there is labeled simple graph such that (d1, . . . , dn) is the degree sequence of this graph.

( <https://en.wikipedia.org/wiki/Graph_realization_problem> ) I can solve this using Z3 SMT solver, however, isomorphic graphs are not being weed out... the result is then rendered using GraphViz.

```python
#!/usr/bin/env python3

# "The degree sequence problem is the problem of finding some or all graphs with
# the degree sequence being a given non-increasing sequence of positive integers."
# ( https://en.wikipedia.org/wiki/Degree_(graph_theory) )

from z3 import *
import subprocess

BV_WIDTH=8

# from https://en.wikipedia.org/wiki/Degree_(graph_theory)
#seq=[3, 2, 2, 2, 2, 1, 1, 1]

# from "Pearls in Graph Theory":
#seq=[6,5,5,4,3,3,2,2,2]
#seq=[6,6,6,6,4,3,3,0] # not graphical
#seq=[3,2,1,1,1,1,1]

seq=[8,8,7,7,6,6,4,3,2,1,1,1] # https://math.stackexchange.com/questions/1074651/check-if-sequence-is-graphic-8-8-7-7-6-6-4-3-2-1-1-1

#seq=[1,1]
#seq=[2,2,2]

vertices=len(seq)

if (sum(seq) & 1) == 1:
    print ("not a graphical sequence")
    exit(0)

edges=int(sum(seq)/2)
print ("edges=", edges)

# for each edge, edges_begin[] and edges_end[] pair defines a vertex numbers, which they connect:
edges_begin=[BitVec('edges_begin_%d' % i, BV_WIDTH) for i in range(edges)]
edges_end=[BitVec('edges_end_%d' % i, BV_WIDTH) for i in range(edges)]

# how many times an element encountered in array[]?
def count_elements (array, e):
    rt=[]
    for a in array:
        rt.append(If(a==e, 1, 0))
    return Sum(rt)

s=Solver()

for v in range(vertices):
    #print "vertex %d must be present %d times" % (v, seq[v])
    s.add(count_elements(edges_begin+edges_end, v)==seq[v])

for i in range(edges):
    # no loops must be present
    s.add(edges_begin[i]!=edges_end[i])

    # this is not a multiple graph
    # probably, this is hackish... we say here that each pair of elements (edges_begin[].edges_end[])
    # (where dot is concatenation operation) must not repeat in the arrays, nor in a swapped way
    # this is why edges_[] variables has BitVec type...
    # this can be implemented in other way: a value of edges_begin[]*100+edges_end[] must not appear twice...
    for j in range(edges):
        if i==j:
            continue
        s.add(Concat(edges_begin[i], edges_end[i]) != Concat(edges_begin[j], edges_end[j]))
        s.add(Concat(edges_begin[i], edges_end[i]) != Concat(edges_end[j], edges_begin[j]))

gv_no=0

def print_model(m):
    global gv_no
    gv_no=gv_no+1

    print ("edges_begin/edges_end:")
    for i in range(edges):
        print ("%d - %d" % (m[edges_begin[i]].as_long(), m[edges_end[i]].as_long()))

    f=open(str(gv_no)+".gv", "w")
    f.write("graph G {\n")
    for i in range(edges):
        f.write ("\t%d -- %d;\n" % (m[edges_begin[i]].as_long(), m[edges_end[i]].as_long()))
    f.write("}\n")
    f.close()
    # run graphviz:
    cmd='dot -Tpng '+str(gv_no)+'.gv -o '+str(gv_no)+'.png'
    print ("running", cmd)
    os.system(cmd)

# enumerate all possible solutions:
results=[]
#while True:
for i in range(10): # 10 results
    if s.check() == sat:
    m = s.model()
    print_model(m)
    #exit(0)
    results.append(m)
    block = []
    for d in m:
        c=d()
        block.append(c != m[d])
    s.add(Or(block))
else:
    print ("results total=", len(results))
    if len(results)==0:
        print ("not a graphical sequence")
    break
```

For the [8,8,7,7,6,6,4,3,2,1,1,1] sequence I’ve copypasted from someone’s [home-work](https://math.stackexchange.com/questions/1074651/check-if-sequence-is-graphic-8-8-7-7-6-6-4-3-2-1-1-1)...

![Figure](media/sat-smt-by-example-p449-156-120.png)

Exercise

... from the “Pearls in Graph Theory” book:

1.1.1. Seven students go on vacations. They decide that each will send a postcard to three of the others. Is it possible that every student receives postcards from precisely the three to whom he sent postcards?

No, it’s not possible, because 7*3 is a odd number. However, if you reduce 7 students to 6, this is solvable, the sequence is [3,3,3,3,3,3].

Now the graph of mutual exchanging of postcards between 6 students:

![Figure 15.26: 6 students](media/sat-smt-by-example-p450-121-207.png)

*Figure 15.26: 6 students*

[^1]: Instruction Set Architecture
[^2]: <http://www.rockey.nl/en/rockey.html>
[^3]: No Operation
[^4]: <https://xn--mxacd.xn--qxam/math-prog.pdf>
[^5]: <https://www.amazon.com/Digital-Logic-Verilog-Interview-Questions/dp/1512021466>
