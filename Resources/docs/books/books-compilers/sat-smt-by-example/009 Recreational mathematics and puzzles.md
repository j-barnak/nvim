# Recreational mathematics and puzzles

Chapter 8

Recreational mathematics and puzzles

## 8.1 Sudoku

Sudoku puzzle is a 9*9 grid with some cells filled with values, some are empty:

|  |  |  |  |  |  |  |  |  |
|---|---|---|---|---|---|---|---|---|
|  |  | 5 | 3 |  |  |  |  |  |
| 8 |  |  |  |  |  |  | 2 |  |
|  | 7 |  |  | 1 |  | 5 |  |  |
| 4 |  |  |  |  | 5 | 3 |  |  |
|  | 1 |  |  | 7 |  |  |  | 6 |
|  |  | 3 | 2 |  |  |  | 8 |  |
|  | 6 |  | 5 |  |  |  |  | 9 |
|  |  | 4 |  |  |  |  | 3 |  |
|  |  |  |  |  | 9 | 7 |  |  |

Unsolved Sudoku

Numbers of each row must be unique, i.e., it must contain all 9 numbers in range of 1..9 without repetition. Same story for each column and also for each 3*3 square.

This puzzle is good candidate to try SMT solver on, because it’s essentially an unsolved system of equations.

### 8.1.1 Simple sudoku in SMT

The first idea

The only thing we must decide is that how to determine in one expression, if the input 9 variables has all 9 unique numbers? They are not ordered or sorted, after all.

From the school-level arithmetic, we can devise this idea:

```text
10i1 + 10i2 + ⋯+ 10i9 = 1111111110            (8.1)
         9
```

Take each input variable, calculate 10^i and sum them all. If all input values are unique, each will be settled at its own place. Even more than that: there will be no holes, i.e., no skipped values. So, in case of Sudoku, 1111111110 number will be final result, indicating that all 9 input values are unique, in range of 1..9.

Exponentiation is heavy operation, can we use binary operations? Yes, just replace 10 with 2:

```text
2i1 + 2i2 + ⋯+ 2i9 = 11111111102             (8.2)
        9
```

The effect is just the same, but the final value is in base 2 instead of 10. Now a working example:

<https://smt.st/current_tree/puzzles/sudoku/1/sudoku_plus_Z3.py>

```
% time python sudoku_plus_Z3.py
1 4 5 3 2 7 6 9 8
8 3 9 6 5 4 1 2 7
6 7 2 9 1 8 5 4 3
4 9 6 1 8 5 3 7 2
2 1 8 4 7 3 9 5 6
7 5 3 2 9 6 4 8 1
3 6 7 5 4 2 8 1 9
9 8 4 7 6 1 2 3 5
5 2 1 8 3 9 7 6 4

real    0m11.717s
user    0m10.896s
sys     0m0.068s
```

Even more, we can replace summing operation to logical OR:

```text
2i1 ∨2i2 ∨⋯∨2i9 = 11111111102               (8.3)
```

```
9
```

<https://smt.st/current_tree/puzzles/sudoku/1/sudoku_or_Z3.py> Now it works much faster. Z3 handles OR operation over bit vectors better than addition?

```
% time python sudoku_or_Z3.py
1 4 5 3 2 7 6 9 8
8 3 9 6 5 4 1 2 7
6 7 2 9 1 8 5 4 3
4 9 6 1 8 5 3 7 2
2 1 8 4 7 3 9 5 6
7 5 3 2 9 6 4 8 1
3 6 7 5 4 2 8 1 9
9 8 4 7 6 1 2 3 5
5 2 1 8 3 9 7 6 4

real    0m1.429s
user    0m1.393s
sys     0m0.036s
```

The puzzle I used as example is dubbed as one of the hardest known[^1] (well, for humans). It took ≈ 1.4 seconds on my Intel Core i3-3110M 2.4GHz notebook to solve it.

The second idea

My first approach is far from effective, I did what first came to my mind and worked. Another approach is to use `distinct` command from SMT-LIB, which tells Z3 that some variables must be distinct (or unique). This command is also available in Z3 Python interface.

I’ve rewritten my first Sudoku solver, now it operates over *Int sort*, it has `distinct` commands instead of bit operations, and now also other constraint added: each cell value must be in 1..9 range, because, otherwise, Z3 will offer (although correct) solution with too big and/or negative numbers.

<https://smt.st/current_tree/puzzles/sudoku/1/sudoku2_Z3.py>

```
% time python sudoku2_Z3.py
1 4 5 3 2 7 6 9 8
8 3 9 6 5 4 1 2 7
6 7 2 9 1 8 5 4 3
4 9 6 1 8 5 3 7 2
2 1 8 4 7 3 9 5 6
7 5 3 2 9 6 4 8 1
3 6 7 5 4 2 8 1 9
9 8 4 7 6 1 2 3 5
5 2 1 8 3 9 7 6 4

real    0m0.382s
user    0m0.346s
sys     0m0.036s
```

That’s much faster.

## Conclusion

SMT-solvers are so helpful, is that our Sudoku solver has nothing else, we have just defined relationships between variables (cells).

Homework

As it seems, true Sudoku puzzle is the one which has only one solution. The piece of code I’ve included here shows only the first one. Using the method described earlier ([3.14](004%20Equations.md#section-3.14), also called “model counting”), try to find more solutions, or prove that the solution you have just found is the only one possible.

Further reading

<http://www.norvig.com/sudoku.html>

Sudoku as a SAT problem

It’s also possible to represent Sudoku puzzle as a huge CNF equation and use SAT-solver to find solution, but it’s just trickier.

Some articles about it: *Building a Sudoku Solver with SAT*[^2], Tjark Weber, *A SAT-based Sudoku Solver*[^3], Ines Lynce, Joel Ouaknine, *Sudoku as a SAT Problem*[^4], Gihwon Kwon, Himanshu Jain, *Optimized CNF Encoding for Sudoku Puzzles*[^5].

SMT-solver can also use SAT-solver in its core, so it does all mundane translating work. As a “compiler”, it may not do this in the most efficient way, though.

### 8.1.2 Simple sudoku in SMT using functions and array

Surely, you may want to use functions and arrays, like you would do in any PL.

Arrays in SMT are immutable of course. You can’t modify them. (There is nothing to modify.) You can create a new array with a new element stored at some index, or replaced.

But here we will use only *select* operation on arrays.

Also, functions in SMT are more like macros.

<https://smt.st/current_tree/puzzles/sudoku/2/sudoku_array.smt> Let’s see how different SMT solvers produce results, dumping array’s content:

*Listing 8.1:* STP

```
(model
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x70 #x5 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x62 #x1 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x38 #x2 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x28 #x3 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x85 #x4 )

...

( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x40 #x9 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x84 #x9 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x66 #x8 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x21 #x7 )
( define-fun |cells|  (_ BitVec 8) (_ BitVec 4) #x63 #x5 )
)
```

Some SMT solvers dumps a function that create an array using *store* operations:

*Listing 8.2:* Z3

```lisp
(
  (define-fun cells () (Array (_ BitVec 8) (_ BitVec 4))
    (let ((a!1 (store (store (store ((as const (Array (_ BitVec 8) (_ BitVec 4))
```

 `)`

```
                                 #x1)
                                 #x07
                                #x7)
                          #x18
                         #x3)
                  #x71
                  #x9)))
(let ((a!2 (store (store (store (store a!1 #x38 #x2) #x45 #x3) #x60 #x7)
                  #x65
                  #x8)))
(let ((a!3 (store (store (store (store a!2 #x50 #x6) #x43 #x8) #x12 #x9)
                  #x28
                  #x8)))

...

(let ((a!18 (store (store (store (store a!17 #x21 #x7) #x17 #x2) #x10 #x8)
                   #x03
                   #x3)))
  (store a!18 #x02 #x5))))))))))))))))))))
)
```

Some other SMT solvers create an ITE-tree, that will behave exactly like the array filled with correct values. In fact, you can copy and paste this output and use it as a function in your SMT code: Unlike Z3, CVC5 dumps a function that constructs array without using *let*, but again, using nested *store* operations: Yices does something slightly different:

*Listing 8.3:* Boolector

```lisp
(
  (define-fun cells (
   (cells_x0 (_ BitVec 8))) (_ BitVec 4)
    (ite (= cells_x0 (_ bv8 8)) (_ bv4 4)
    (ite (= cells_x0 (_ bv7 8)) (_ bv7 4)
    (ite (= cells_x0 (_ bv6 8)) (_ bv6 4)
    (ite (= cells_x0 (_ bv5 8)) (_ bv9 4)
    (ite (= cells_x0 (_ bv4 8)) (_ bv8 4)
    (ite (= cells_x0 (_ bv3 8)) (_ bv3 4)

...

    (ite (= cells_x0 (_ bv131 8)) (_ bv1 4)
    (ite (= cells_x0 (_ bv130 8)) (_ bv8 4)
    (ite (= cells_x0 (_ bv128 8)) (_ bv2 4)
    (ite (= cells_x0 (_ bv129 8)) (_ bv3 4)
      (_ bv0 4)))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))
)
```

*Listing 8.4:* Bitwuzla

```lisp
(
  (define-fun cells ((@x0 (_ BitVec 8))) (_ BitVec 4)
    (ite (= @x0 (_ bv8 8)) (_ bv8 4)
    (ite (= @x0 (_ bv7 8)) (_ bv7 4)
    (ite (= @x0 (_ bv6 8)) (_ bv6 4)
    (ite (= @x0 (_ bv5 8)) (_ bv9 4)
    (ite (= @x0 (_ bv4 8)) (_ bv2 4)
    (ite (= @x0 (_ bv3 8)) (_ bv3 4)
...
    (ite (= @x0 (_ bv131 8)) (_ bv1 4)
    (ite (= @x0 (_ bv130 8)) (_ bv8 4)
    (ite (= @x0 (_ bv128 8)) (_ bv3 4)
    (ite (= @x0 (_ bv129 8)) (_ bv2 4)
      (_ bv0 4)))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))))
)
```

*Listing 8.5:* CVC5

```lisp
(
(define-fun cells () (Array (_ BitVec 8) (_ BitVec 4)) (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store (store (store (store (store (store (store (store (store (store (store
(store ((as const (Array (_ BitVec 8) (_ BitVec 4))) #b0000) #b00000010 #b0101)
#b00000011 #b0011) #b00010000 #b1000) #b00010111 #b0010) #b00100001 #b0111)
#b00100100 #b0001) #b00100110 #b0101) #b00110000 #b0100) #b00110101 #b0101)
#b00110110 #b0011) #b01000001 #b0001) #b01000100 #b0111) #b01001000 #b0110)
#b01010010 #b0011) #b01010011 #b0010) #b01010111 #b1000) #b01100001 #b0110)
#b01100011 #b0101) #b01101000 #b1001) #b01110010 #b0100) #b01110111 #b0011)
#b10000100 #b1001) #b10000110 #b0111) #b00000000 #b0001) #b00000001 #b0100)
#b00000100 #b0010) #b00000101 #b1001) #b00000110 #b0110) #b00000111 #b0111)
#b00001000 #b1000) #b00010001 #b0011) #b00010010 #b1001) #b00010011 #b0110)
#b00010100 #b0101) #b00010101 #b0111) #b00010110 #b0001) #b00011000 #b0100)
#b00100000 #b0010) #b00100010 #b0110) #b00100011 #b0100) #b00100101 #b1000)
#b00100111 #b1001) #b00101000 #b0011) #b00110001 #b1000) #b00110010 #b0111)
#b00110011 #b1001) #b00110100 #b0110) #b00110111 #b0001) #b00111000 #b0010)
#b01000000 #b1001) #b01000010 #b0010) #b01000011 #b1000) #b01000101 #b0011)
#b01000110 #b0100) #b01000111 #b0101) #b01010000 #b0110) #b01010001 #b0101)
#b01010100 #b0100) #b01010101 #b0001) #b01010110 #b1001) #b01011000 #b0111)
#b01100000 #b0111) #b01100010 #b0001) #b01100100 #b0011) #b01100101 #b0010)
#b01100110 #b1000) #b01100111 #b0100) #b01110000 #b0101) #b01110001 #b1001)
#b01110011 #b0111) #b01110100 #b1000) #b01110101 #b0110) #b01110110 #b0010)
#b01111000 #b0001) #b10000000 #b0011) #b10000001 #b0010) #b10000010 #b1000)
#b10000011 #b0001) #b10000101 #b0100) #b10000111 #b0110) #b10001000 #b0101))
)
```

*Listing 8.6:* Yices

```
(= cells @fun_172)
(function @fun_172
 (type (Array (_ BitVec 8) (_ BitVec 4)))
 (= (@fun_172 #b00000011) #b0011)
 (= (@fun_172 #b00010000) #b1000)
 (= (@fun_172 #b00010111) #b0010)
 (= (@fun_172 #b00100001) #b0111)
 (= (@fun_172 #b00100100) #b0001)

...
(= (@fun_172 #b10000101) #b0100)
(= (@fun_172 #b10000111) #b0110)
(default #b0101))
```

### 8.1.3 Greater Than Sudoku

I’ve found this on <http://www.killersudokuonline.com>:

![Figure 8.1](media/sat-smt-by-example-p220-238-120.png)
*Figure 8.* 1

It can be solved easily with Z3. I’ve took the same piece of code I used for the usual Sudoku: [8.1.1](#section-8.1.1).

... and added this:

```
...

"""
Subsquares:

------------------------------
         |          |
 1,1     | 1,2      | 1,3
         |          |
------------------------------
         |          |
 2,1     | 2,2      | 2,3
         |          |
------------------------------
         |          |
 3,1     | 3,2      | 3,3
         |          |
------------------------------
"""

# from http://www.killersudokuonline.com/puzzles/2017/puzzle-GD4hzi164344.pdf

# subsquare 1,1:
s.add(cells[0][0]>cells[0][1])
s.add(cells[1][0]>cells[1][1])
s.add(cells[2][0]<cells[2][1])

s.add(cells[0][1]<cells[0][2])
s.add(cells[0][2]<cells[1][2])

# subsquare 1,2:
s.add(cells[0][4]>cells[1][4])
s.add(cells[1][3]>cells[2][3])
s.add(cells[1][4]>cells[2][4])
s.add(cells[1][5]>cells[2][5])

# subsquare 1,3:
s.add(cells[0][6]>cells[0][7])
s.add(cells[0][7]<cells[0][8])
s.add(cells[0][6]<cells[1][6])
s.add(cells[1][7]<cells[1][8])
s.add(cells[1][6]>cells[2][6])
s.add(cells[1][7]>cells[2][7])
s.add(cells[1][8]>cells[2][8])

# subsquare 2,1:
s.add(cells[3][0]<cells[4][0])
s.add(cells[4][0]<cells[5][0])
s.add(cells[4][1]<cells[4][2])
s.add(cells[4][0]<cells[5][0])
s.add(cells[4][1]>cells[5][1])
s.add(cells[4][2]<cells[5][2])

# subsquare 2,2:
s.add(cells[3][4]>cells[4][4])
s.add(cells[3][4]<cells[3][5])
s.add(cells[4][3]<cells[4][4])
s.add(cells[4][3]<cells[5][3])

# subsquare 2,3:
s.add(cells[3][6]>cells[3][7])
s.add(cells[3][7]>cells[3][8])
s.add(cells[3][6]>cells[4][6])
s.add(cells[4][6]<cells[4][7])
s.add(cells[4][7]<cells[4][8])
s.add(cells[5][7]<cells[5][8])

# subsquare 3,1:
s.add(cells[6][0]>cells[6][1])
s.add(cells[6][1]<cells[6][2])
s.add(cells[6][1]>cells[7][1])
s.add(cells[7][0]<cells[7][1])
s.add(cells[7][0]>cells[8][0])
s.add(cells[7][2]>cells[8][2])

# subsquare 3,2:
s.add(cells[6][3]>cells[6][4])
s.add(cells[6][4]>cells[6][5])
s.add(cells[7][3]>cells[7][4])
s.add(cells[7][4]<cells[7][5])
s.add(cells[8][3]>cells[8][4])
s.add(cells[8][4]<cells[8][5])
s.add(cells[7][4]>cells[8][4])

# subsquare 3,3:
s.add(cells[6][7]>cells[6][8])
s.add(cells[6][7]>cells[7][7])
s.add(cells[7][7]>cells[8][7])
s.add(cells[8][7]>cells[8][8])

...
```

( The full file: <https://smt.st/current_tree/puzzles/sudoku/GT/sudoku_GT.py> )

The puzzle marked as “Outrageous” (for humans?), however it took ≈ 30 seconds on my old Intel Xeon E3-1220 3.10GHz to solve it:

```
7 3 4 6 9 2 5 1 8
2 1 5 8 3 7 9 4 6
6 8 9 5 1 4 7 2 3
1 7 3 2 8 9 6 5 4
5 4 6 1 7 3 2 8 9
9 2 8 4 5 6 1 3 7
8 6 7 3 2 1 4 9 5
4 5 2 9 6 8 3 7 1
3 9 1 7 4 5 8 6 2
```

### 8.1.4 Solving Killer Sudoku

I’ve found this on <https://krazydad.com/killersudoku/sfiles/KD_Killer_ST16_8_v52.pdf>:

![Figure 8.2](media/sat-smt-by-example-p223-284-124.jpg)
*Figure 8.* 2

There are “cages”, each cage must have distinct digits, and its sum must be equal to the number written there in a manner of crossword. See also: <https://en.wikipedia.org/wiki/Killer_sudoku>.

This is also piece of cake for Z3. I’ve took the same piece of code I used for usual Sudoku ([8.1.1](#section-8.1.1)).

```
...

cage=[cells[0][0], cells[1][0]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==13)

cage=[cells[0][1], cells[1][1]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==5)

cage=[cells[0][2], cells[0][3], cells[0][4], cells[0][5]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==14)

cage=[cells[0][6], cells[1][6]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==15)

cage=[cells[0][7], cells[0][8], cells[1][7], cells[1][8], cells[2][7], cells[2][8], cells[3][7]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==34)

cage=[cells[1][2], cells[2][2], cells[2][3]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==16)

cage=[cells[1][3], cells[1][4]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==10)

cage=[cells[1][5], cells[2][4], cells[2][5]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==17)

cage=[cells[2][6], cells[3][5], cells[3][6], cells[4][5], cells[4][6]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==28)

cage=[cells[3][2], cells[3][3]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==7)

cage=[cells[3][4], cells[4][4], cells[5][4]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==16)

cage=[cells[3][8], cells[4][7], cells[4][8]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==11)

cage=[cells[4][0], cells[4][1], cells[5][0]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==11)

cage=[cells[4][2], cells[4][3], cells[5][2], cells[5][3], cells[6][2]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==25)

cage=[cells[5][1], cells[6][0], cells[6][1], cells[7][0], cells[7][1], cells[8][0], cells[8][1]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==40)

cage=[cells[5][5], cells[5][6]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==13)

cage=[cells[5][7], cells[6][7]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==7)

cage=[cells[5][8], cells[6][8]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==16)

cage=[cells[6][3], cells[6][4], cells[7][3]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==22)

cage=[cells[6][5], cells[6][6], cells[7][6]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==6)

cage=[cells[7][2], cells[8][2]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==11)

cage=[cells[7][4], cells[7][5]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==8)

cage=[cells[7][7], cells[8][7]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==10)

cage=[cells[7][8], cells[8][8]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==12)

cage=[cells[8][3], cells[8][4], cells[8][5], cells[8][6]]
s.add(Distinct(*cage))
s.add(Sum(*cage)==17)

...
```

( The full file: <https://smt.st/current_tree/puzzles/sudoku/killer/killer_sudoku.py> )

The puzzle marked as “Super-Tough Killer Sudoku Puzzle” (again, for humans?), however it took ≈ 30 seconds on my old Intel Xeon E3-1220 3.10GHz to solve it:

```
5 3 4 7 1 2 8 9 6
8 2 1 4 6 9 7 5 3
9 6 7 8 3 5 4 2 1
2 4 6 1 9 7 3 8 5
7 1 9 3 5 8 6 4 2
3 8 5 6 2 4 9 1 7
4 7 2 5 8 3 1 6 9
6 5 8 9 7 1 2 3 4
1 9 3 2 4 6 5 7 8
```

### 8.1.5 KLEE

(All timings are when KLEE 3.0 running on AMD Ryzen 5 3600.)

I’ve also rewritten Sudoku example ([8.1.1](#section-8.1.1)) for KLEE:

```c
#include <stdint.h>
#include <assert.h>

#include "klee.h"

/*
coordinates:
------------------------------
00 01 02 | 03 04 05 | 06 07 08
10 11 12 | 13 14 15 | 16 17 18
20 21 22 | 23 24 25 | 26 27 28
------------------------------
30 31 32 | 33 34 35 | 36 37 38
40 41 42 | 43 44 45 | 46 47 48
50 51 52 | 53 54 55 | 56 57 58
------------------------------
60 61 62 | 63 64 65 | 66 67 68
70 71 72 | 73 74 75 | 76 77 78
80 81 82 | 83 84 85 | 86 87 88
------------------------------
*/

uint8_t cells[9][9];

// http://www.norvig.com/sudoku.html
// http://www.mirror.co.uk/news/weird-news/worlds-hardest-sudoku-can-you-242294
char *puzzle=
"..53....."
"8......2."
".7..1.5.."
"4....53.."
".1..7...6"
"..32...8."
".6.5....9"
"..4....3."
".....97..";

int main()
{
    klee_make_symbolic(cells, sizeof cells, "cells");

    // process text line:
    for (int row=0; row<9; row++)
        for (int column=0; column<9; column++)
        {
```

46 47 48 49 50 51 52 53 54 55

```c
56
57          };
58
59
char c=puzzle[row*9 + column];
if (c!='.')
{
    if (cells[row][column]!=c-'0') return 0;
}
else
{
    // limit cells values to 1..9:
    if (cells[row][column]<1) return 0;
    if (cells[row][column]>9) return 0;
};
// for all 9 rows
```

60

```c
for (int row=0; row<9; row++)
61       {
62
63
if (((1<<cells[row][0]) |
```

64 65 66 67 68 69 70 71

```c
72
73      };
74
75
(1<<cells[row][1]) |
(1<<cells[row][2]) |
(1<<cells[row][3]) |
(1<<cells[row][4]) |
(1<<cells[row][5]) |
(1<<cells[row][6]) |
(1<<cells[row][7]) |
(1<<cells[row][8]))!=0x3FE ) return 0;
// 0x3FE = 0b 11 1111 1110
// for all 9 columns
```

76

```c
for (int c=0; c<9; c++)
77       {
78
if (((1<<cells[0][c]) |
```

79 80 81 82 83 84 85 86

```c
87
88      };
89
90
(1<<cells[1][c]) |
(1<<cells[2][c]) |
(1<<cells[3][c]) |
(1<<cells[4][c]) |
(1<<cells[5][c]) |
(1<<cells[6][c]) |
(1<<cells[7][c]) |
(1<<cells[8][c]))!=0x3FE ) return 0;
// 0x3FE = 0b 11 1111 1110
// enumerate all 9 squares
```

91

```
for (int r=0; r<9; r+=3)
```

92

```c
for (int c=0; c<9; c+=3)
93           {
94
95
// add constraints for each 3*3 square:
if ((1<<cells[r+0][c+0] |
 96                  1<<cells[r+0][c+1] |
 97                  1<<cells[r+0][c+2] |
 98                  1<<cells[r+1][c+0] |
 99                  1<<cells[r+1][c+1] |
100                  1<<cells[r+1][c+2] |
101                  1<<cells[r+2][c+0] |
102                  1<<cells[r+2][c+1] |
103                  1<<cells[r+2][c+2])!=0x3FE ) return 0;
104                  // 0x3FE = 0b 11 1111 1110
105          };
106
107      // at this point, all constraints must be satisfied
108      assert(0);
109  };
```

Let’s run it:

```
% clang -emit-llvm -c -g -O0 -Xclang -disable-O0-optnone-I /tmp/klee_src/include/klee/ klee_sudoku_or1.c

...

% time klee --libc=uclibc --optimize klee_sudoku_or1.bc
...
KLEE: ERROR: klee_sudoku_or1.c:96: ASSERTION FAIL: 0
KLEE: NOTE: now ignoring this error at this location

KLEE: done: total instructions = 23675
KLEE: done: completed paths = 102
KLEE: done: partially completed paths = 1
KLEE: done: generated tests = 103

real    6m4.584s
user    6m3.999s
```

Now this is really slower (on AMD Ryzen 5 3600) in comparison to Z3Py solution ([8.1.1](#section-8.1.1)).

But the answer is correct:

*Listing 8.7:* I formatted the output manually, to make square

```
% ls klee-last/*err
klee-last/test000103.external.err

% ktest-tool klee-last/test000103.ktest
ktest file : 'klee-last/test000103.ktest'
args       : ['klee_sudoku_or1.bc']
num objects: 1
object 0: name: 'cells'
object 0: size: 81
object 0: data: b'
\x01\x04\x05\x03\x02\x07\x06\t\x08
\x08\x03\t\x06\x05\x04\x01\x02\x07
\x06\x07\x02\t\x01\x08\x05\x04\x03
\x04\t\x06\x01\x08\x05\x03\x07\x02
\x02\x01\x08\x04\x07\x03\t\x05\x06
\x07\x05\x03\x02\t\x06\x04\x08\x01
\x03\x06\x07\x05\x04\x02\x08\x01\t
\t\x08\x04\x07\x06\x01\x02\x03\x05
\x05\x02\x01\x08\x03\t\x07\x06\x04'
...
```

Character `\t` has code of 9 in C/C++, and KLEE prints byte array as a C/C++ string, so it shows some values in such way. We can just keep in mind that there is 9 at the each place where we see `\t`.

By the way, at lines 45 and 46 you may see how we tell to KLEE that all array elements must be within some limits. If we comment these lines out, we’ve got this:

```
...
KLEE: ERROR: klee_sudoku_or1.c:54: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:55: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:58: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:59: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:60: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:61: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:62: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:56: overshift error
KLEE: NOTE: now ignoring this error at this location
KLEE: ERROR: klee_sudoku_or1.c:57: overshift error
KLEE: NOTE: now ignoring this error at this location
...
```

KLEE warns us that shift value at lines 54...62 is too big. Indeed, KLEE may try all byte values up to 255 (0xFF), which are pointless to use there, and may be a symptom of error or bug, so KLEE warns about it.

Now let’s use `klee_assume()` again:

```c
#include <stdint.h>
#include <assert.h>

#include "klee.h"

/*
coordinates:
------------------------------
00 01 02 | 03 04 05 | 06 07 08
10 11 12 | 13 14 15 | 16 17 18
20 21 22 | 23 24 25 | 26 27 28
------------------------------
30 31 32 | 33 34 35 | 36 37 38
40 41 42 | 43 44 45 | 46 47 48
50 51 52 | 53 54 55 | 56 57 58
------------------------------
60 61 62 | 63 64 65 | 66 67 68
70 71 72 | 73 74 75 | 76 77 78
80 81 82 | 83 84 85 | 86 87 88
------------------------------
 */

uint8_t cells[9][9];

// http://www.norvig.com/sudoku.html
// http://www.mirror.co.uk/news/weird-news/worlds-hardest-sudoku-can-you-242294
char *puzzle=
"..53....."
"8......2."
".7..1.5.."
"4....53.."
".1..7...6"
"..32...8."
".6.5....9"
"..4....3."
".....97..";

int main()
{
    klee_make_symbolic(cells, sizeof cells, "cells");

    // process text line:
    for (int row=0; row<9; row++)
        for (int column=0; column<9; column++)
        {
            char c=puzzle[row*9 + column];
            if (c!='.')
                klee_assume (cells[row][column]==c-'0');
            else
            {
                klee_assume (cells[row][column]>=1);
                klee_assume (cells[row][column]<=9);
            };
        };


    // for all 9 rows
for (int row=0; row<9; row++)
{

    klee_assume (((1<<cells[row][0]) |
                (1<<cells[row][1]) |
                (1<<cells[row][2]) |
                (1<<cells[row][3]) |
                (1<<cells[row][4]) |
                (1<<cells[row][5]) |
                (1<<cells[row][6]) |
                (1<<cells[row][7]) |
                (1<<cells[row][8]))==0x3FE );
                 // 0x3FE = 0b 11 1111 1110
};

// for all 9 columns
for (int c=0; c<9; c++)
{
    klee_assume (((1<<cells[0][c]) |
                (1<<cells[1][c]) |
                (1<<cells[2][c]) |
                (1<<cells[3][c]) |
                (1<<cells[4][c]) |
                (1<<cells[5][c]) |
                (1<<cells[6][c]) |
                (1<<cells[7][c]) |
                (1<<cells[8][c]))==0x3FE );
                 // 0x3FE = 0b 11 1111 1110
};


// enumerate all 9 squares
for (int r=0; r<9; r+=3)
    for (int c=0; c<9; c+=3)
    {
        // add constraints for each 3*3 square:
        klee_assume ((1<<cells[r+0][c+0] |
                    1<<cells[r+0][c+1] |
                    1<<cells[r+0][c+2] |
                    1<<cells[r+1][c+0] |
                    1<<cells[r+1][c+1] |
                    1<<cells[r+1][c+2] |
                    1<<cells[r+2][c+0] |
                    1<<cells[r+2][c+1] |
                    1<<cells[r+2][c+2])==0x3FE );
                     // 0x3FE = 0b 11 1111 1110
    };

// at this point, all constraints must be satisfied
assert(0);
};

...
KLEE: ERROR: klee_sudoku_or2.c:96: ASSERTION FAIL: 0
KLEE: NOTE: now ignoring this error at this location

KLEE: done: total instructions = 16739
KLEE: done: completed paths = 0
KLEE: done: partially completed paths = 1
KLEE: done: generated tests = 1

real    0m18.663s
user    0m18.409s
...
```

That works much faster: because only one path to explore. And, as we see, the only one path has been found (one we actually interesting in it) instead of 161.

It’s still much slower than Z3Py solution, though.

### 8.1.6 Sudoku in SAT

One might think that we can encode each 1..9 number in binary form: 5 bits or variables would be enough. But there is even simpler way: allocate 9 bits, where only one bit will be *True*. The number 1 can be encoded as [1, 0, 0, 0, 0, 0, 0, 0, 0], the number 3 as [0, 0, 1, 0, 0, 0, 0, 0, 0], etc. Seems uneconomical? Yes, but other operations would be simpler.

First of all, we’ll reuse important `POPCNT1` function I’ve described earlier: [8.4.1](#section-8.4.1).

The second important operation we need to invent is making 9 numbers unique. If each number is encoded as 9-bits vector, 9 numbers can form a matrix, like:

```
0 0 0 0 0 0 1 0 0 <- 1st number
0 0 0 0 0 1 0 0 0 <- 2nd number
0 1 0 0 0 0 0 0 0 <- ...
0 0 1 0 0 0 0 0 0 <- ...
0 0 0 0 0 0 0 0 1 <- ...
0 0 0 0 1 0 0 0 0 <- ...
0 0 0 0 0 0 0 1 0 <- ...
1 0 0 0 0 0 0 0 0 <- ...
0 0 0 1 0 0 0 0 0 <- 9th number
```

Now we will use a `POPCNT1` function to make each row in the matrix to contain only one *True* bit, that will preserve consistency in encoding, since no vector can contain more than 1 *True* bit, or no *True* bits at all. Then we will use a `POPCNT1` function again to make all columns in the matrix to have only one single *True* bit. That will make all rows in matrix unique, in other words, all 9 encoded numbers will always be unique.

After applying `POPCNT1` function 9+9=18 times we’ll have 9 unique numbers in 1..9 range.

Using that operation we can make each row of Sudoku puzzle unique, each column unique and also each 3 ⋅ 3 = 9 box.

<https://smt.st/current_tree/puzzles/sudoku/SAT/sudoku_SAT.py> The `make_distinct_bits_in_vector()` function preserves consistency of encoding.

The `make_distinct_vectors()` function makes 9 numbers unique.

The `cvt_vector_to_number()` decodes vector to number.

The `number_to_vector()` encodes number to vector.

The `main()` function has all necessary calls to make rows/columns/3 ⋅ 3 boxes unique.

That works:

```
% python sudoku_SAT.py
len(clauses)= 12195
1 4 5 3 2 7 6 9 8
8 3 9 6 5 4 1 2 7
6 7 2 9 1 8 5 4 3
4 9 6 1 8 5 3 7 2
2 1 8 4 7 3 9 5 6
7 5 3 2 9 6 4 8 1
3 6 7 5 4 2 8 1 9
9 8 4 7 6 1 2 3 5
5 2 1 8 3 9 7 6 4
```

Same solution as earlier: [8.1.1](#section-8.1.1).

Picosat tells this SAT instance has only one solution. Indeed, as they say, true Sudoku puzzle can have only one solution.

Measuring puzzle’s hardness using MiniSat

Various puzzles printed in newspapers are divided by ”hardness” or number of clues. Let’s see, how we can measure ”hardness”. SAT solver’s clock time is not an options, because this is too easy problem for them. However, MiniSat can give other statistics:

35 clues, ”Easy” level from <https://www.websudoku.com/?level=1>:

```
8.4.3.1.7
72.54.9..
..1.7....
.39.....5
.7.469.1.
1.....79.
....2.4..
..5.93.71
9.3.8.5.6

restarts          : 1
conflicts         : 0   (0 /sec)
decisions         : 1   (0.00 % random) (99 /sec)
propagations      : 729 (72221 /sec)
conflict literals : 0   (-nan % deleted)
```

29 clues, ”Medium” level from <https://www.websudoku.com/?level=2>:

```
2......56
.4..2.7.1
.6.9..2..
....6..1.
..35784..
.9..3....
..4..7.6.
3.9.5..2.
17......4

restarts          : 1
conflicts         : 0   (0 /sec)
decisions         : 1   (0.00 % random) (117 /sec)
propagations      : 729 (84945 /sec)
conflict literals : 0   (-nan % deleted)
```

26 clues, ”Hard” level from <https://www.websudoku.com/?level=3>:

```
..62..48.
3..8....7
.4..5....
....451..
...9.2...
..963....
....1..2.
2....8..6
.75..98..

restarts          : 1
conflicts         : 0   (0 /sec)
decisions         : 1   (0.00 % random) (120 /sec)
propagations      : 729 (87431 /sec)
conflict literals : 0   (-nan % deleted)
```

26 clues, ”Evil” level from <https://www.websudoku.com/?level=4>:

```
.......2.
.23..6..4
79.5.....
3..6.45..
...2.9...
..73.5..6
.....2.31
8..7..46.
.1.......

restarts          : 1
conflicts         : 1   (275 /sec)
decisions         : 2   (0.00 % random) (550 /sec)
propagations      : 810 (222711 /sec)
conflict literals : 1   (0.00 % deleted)
```

23 clues, from <http://www.norvig.com/sudoku.html>, <http://www.mirror.co.uk/news/weird-news/worlds-hardest-sudoku-can-you-242294>:

```
..53.....
8......2.
.7..1.5..
4....53..
.1..7...6
..32...8.
.6.5....9
..4....3.
.....97..

restarts          : 1
conflicts         : 22   (2281 /sec)
decisions         : 30   (0.00 % random) (3110 /sec)
propagations      : 2516 (260861 /sec)
conflict literals : 156  (21.61 % deleted)
```

These are ”conflicts”, ”decisions”, ”propagations”, ”conflict literals”.

Using this method, I could sort various Sudoku puzzles by hardness. And of course, number of clues is also to be taken into account.

Getting rid of one POPCNT1 function call

To make 9 unique 1..9 numbers we can use `POPCNT1` function to make each row in matrix be unique and use *OR* boolean operation for all columns. That will have merely the same effect: all rows has to be unique to make each column to be evaluated to *True* if all variables in column are OR’ed. (I will do this in the next example: [8.2.4](#section-8.2.4).)

That will make 3447 clauses instead of 12195, but somehow, SAT solvers works slower. No idea why.

## 8.2 Zebra puzzle (AKA Einstein puzzle)

### 8.2.1 SMT

Zebra puzzle is a popular puzzle, defined as follows:

1.There are five houses.

2.The Englishman lives in the red house.

3.The Spaniard owns the dog.

4.Coffee is drunk in the green house.

5.The Ukrainian drinks tea.

6.The green house is immediately to the right of the ivory

house.

7.The Old Gold smoker owns snails.

8.Kools are smoked in the yellow house.

9.Milk is drunk in the middle house.

10.The Norwegian lives in the first house.

11.The man who smokes Chesterfields lives in the house next to the man with the fox.

12.Kools are smoked in the house next to the house where the horse is kept.

13.The Lucky Strike smoker drinks orange juice.

14.The Japanese smokes Parliaments.

15.The Norwegian lives next to the blue house.

Now, who drinks water? Who owns the zebra?

In the interest of clarity, it must be added that each of the five houses is painted a different color, and their inhabitants are of different national extractions, own different pets, drink different beverages and smoke different brands of American cigarets [sic]. One other thing: in statement 6, right means your right.

( <https://en.wikipedia.org/wiki/Zebra_Puzzle> )

It’s a very good example of CSP[^6].

We would encode each entity as integer variable, representing number of house.

Then, to define that Englishman lives in red house, we will add this constraint: `Englishman == Red`, meaning that number of a house where English-men resides and which is painted in red is the same.

To define that Norwegian lives next to the blue house, we don’t really know, if it is at left side of blue house or at right side, but we know that house numbers are different by just 1. So we will define this constraint: `Norwegian==Blue-1 OR Norwegian==Blue+1`.

We will also need to limit all house numbers, so they will be in range of 1..5. We will also use `Distinct` to show that all various entities of the same type are all has different house numbers.

```python
#!/usr/bin/env python3

from z3 import *

Yellow, Blue, Red, Ivory, Green=Ints('Yellow Blue Red Ivory Green')
Norwegian, Ukrainian, Englishman, Spaniard, Japanese=Ints('Norwegian Ukrainian Englishman Spaniard Japanese')
Water, Tea, Milk, OrangeJuice, Coffee=Ints('Water Tea Milk OrangeJuice Coffee')
Kools, Chesterfield, OldGold, LuckyStrike, Parliament=Ints('Kools Chesterfield OldGold LuckyStrike Parliament')
Fox, Horse, Snails, Dog, Zebra=Ints('Fox Horse Snails Dog Zebra')

s = Solver()

# colors are distinct for all 5 houses:
s.add(Distinct(Yellow, Blue, Red, Ivory, Green))

# all nationalities are living in different houses:
s.add(Distinct(Norwegian, Ukrainian, Englishman, Spaniard, Japanese))
# so are beverages:
s.add(Distinct(Water, Tea, Milk, OrangeJuice, Coffee))

# so are cigarettes:
s.add(Distinct(Kools, Chesterfield, OldGold, LuckyStrike, Parliament))

# so are pets:
s.add(Distinct(Fox, Horse, Snails, Dog, Zebra))

# limits.
# adding two constraints at once (separated by comma) is the same
# as adding one And() constraint with two subconstraints
s.add(Yellow>=1, Yellow<=5)
s.add(Blue>=1, Blue<=5)
s.add(Red>=1, Red<=5)
s.add(Ivory>=1, Ivory<=5)
s.add(Green>=1, Green<=5)

s.add(Norwegian>=1, Norwegian<=5)
s.add(Ukrainian>=1, Ukrainian<=5)
s.add(Englishman>=1, Englishman<=5)
s.add(Spaniard>=1, Spaniard<=5)
s.add(Japanese>=1, Japanese<=5)

s.add(Water>=1, Water<=5)
s.add(Tea>=1, Tea<=5)
s.add(Milk>=1, Milk<=5)
s.add(OrangeJuice>=1, OrangeJuice<=5)
s.add(Coffee>=1, Coffee<=5)

s.add(Kools>=1, Kools<=5)
s.add(Chesterfield>=1, Chesterfield<=5)
s.add(OldGold>=1, OldGold<=5)
s.add(LuckyStrike>=1, LuckyStrike<=5)
s.add(Parliament>=1, Parliament<=5)

s.add(Fox>=1, Fox<=5)
s.add(Horse>=1, Horse<=5)
s.add(Snails>=1, Snails<=5)
s.add(Dog>=1, Dog<=5)
s.add(Zebra>=1, Zebra<=5)

# main constraints of the puzzle:

# 2.The Englishman lives in the red house.
s.add(Englishman==Red)

# 3.The Spaniard owns the dog.
s.add(Spaniard==Dog)

# 4.Coffee is drunk in the green house.
s.add(Coffee==Green)

# 5.The Ukrainian drinks tea.
s.add(Ukrainian==Tea)

# 6.The green house is immediately to the right of the ivory house.
s.add(Green==Ivory+1)

# 7.The Old Gold smoker owns snails.
s.add(OldGold==Snails)

# 8.Kools are smoked in the yellow house.
s.add(Kools==Yellow)

# 9.Milk is drunk in the middle house.
s.add(Milk==3) # i.e., 3rd house

# 10.The Norwegian lives in the first house.
s.add(Norwegian==1)

# 11.The man who smokes Chesterfields lives in the house next to the man with the fox.
s.add(Or(Chesterfield==Fox+1, Chesterfield==Fox-1)) # left or right

# 12.Kools are smoked in the house next to the house where the horse is kept.
s.add(Or(Kools==Horse+1, Kools==Horse-1)) # left or right

# 13.The Lucky Strike smoker drinks orange juice.
s.add(LuckyStrike==OrangeJuice)

# 14.The Japanese smokes Parliaments.
s.add(Japanese==Parliament)

# 15.The Norwegian lives next to the blue house.
s.add(Or(Norwegian==Blue+1, Norwegian==Blue-1)) # left or right

r=s.check()
print (r)
if r==unsat:
    exit(0)
m=s.model()
print(m)
```

When we run it, we got correct result:

```
sat
[Snails = 3,
 Blue = 2,
 Ivory = 4,
 OrangeJuice = 4,
 Parliament = 5,
 Yellow = 1,
 Fox = 1,
 Zebra = 5,
 Horse = 2,
 Dog = 4,
 Tea = 2,
 Water = 1,
 Chesterfield = 2,
 Red = 3,
 Japanese = 5,
 LuckyStrike = 4,
 Norwegian = 1,
 Milk = 3,
 Kools = 1,
 OldGold = 3,
 Ukrainian = 2,
 Coffee = 5,
 Green = 5,
 Spaniard = 4,
 Englishman = 3]
```

### 8.2.2 KLEE

We just define all variables and add constraints:

```c
#include "klee.h"

int main()
{
    int Yellow, Blue, Red, Ivory, Green;
    int Norwegian, Ukrainian, Englishman, Spaniard, Japanese;
    int Water, Tea, Milk, OrangeJuice, Coffee;
    int Kools, Chesterfield, OldGold, LuckyStrike, Parliament;
    int Fox, Horse, Snails, Dog, Zebra;

    klee_make_symbolic(&Yellow, sizeof(int), "Yellow");
    klee_make_symbolic(&Blue, sizeof(int), "Blue");
    klee_make_symbolic(&Red, sizeof(int), "Red");
    klee_make_symbolic(&Ivory, sizeof(int), "Ivory");
    klee_make_symbolic(&Green, sizeof(int), "Green");

    klee_make_symbolic(&Norwegian, sizeof(int), "Norwegian");
    klee_make_symbolic(&Ukrainian, sizeof(int), "Ukrainian");
    klee_make_symbolic(&Englishman, sizeof(int), "Englishman");
    klee_make_symbolic(&Spaniard, sizeof(int), "Spaniard");
    klee_make_symbolic(&Japanese, sizeof(int), "Japanese");

    klee_make_symbolic(&Water, sizeof(int), "Water");
    klee_make_symbolic(&Tea, sizeof(int), "Tea");
    klee_make_symbolic(&Milk, sizeof(int), "Milk");
    klee_make_symbolic(&OrangeJuice, sizeof(int), "OrangeJuice");
    klee_make_symbolic(&Coffee, sizeof(int), "Coffee");

    klee_make_symbolic(&Kools, sizeof(int), "Kools");
    klee_make_symbolic(&Chesterfield, sizeof(int), "Chesterfield");
    klee_make_symbolic(&OldGold, sizeof(int), "OldGold");
    klee_make_symbolic(&LuckyStrike, sizeof(int), "LuckyStrike");
    klee_make_symbolic(&Parliament, sizeof(int), "Parliament");

    klee_make_symbolic(&Fox, sizeof(int), "Fox");
    klee_make_symbolic(&Horse, sizeof(int), "Horse");
    klee_make_symbolic(&Snails, sizeof(int), "Snails");
    klee_make_symbolic(&Dog, sizeof(int), "Dog");
    klee_make_symbolic(&Zebra, sizeof(int), "Zebra");
    // limits.
    if (Yellow<1 || Yellow>5) return 0;
    if (Blue<1 || Blue>5) return 0;
    if (Red<1 || Red>5) return 0;
    if (Ivory<1 || Ivory>5) return 0;
    if (Green<1 || Green>5) return 0;

    if (Norwegian<1 || Norwegian>5) return 0;
    if (Ukrainian<1 || Ukrainian>5) return 0;
    if (Englishman<1 || Englishman>5) return 0;
    if (Spaniard<1 || Spaniard>5) return 0;
    if (Japanese<1 || Japanese>5) return 0;

    if (Water<1 || Water>5) return 0;
    if (Tea<1 || Tea>5) return 0;
    if (Milk<1 || Milk>5) return 0;
    if (OrangeJuice<1 || OrangeJuice>5) return 0;
    if (Coffee<1 || Coffee>5) return 0;

    if (Kools<1 || Kools>5) return 0;
    if (Chesterfield<1 || Chesterfield>5) return 0;
    if (OldGold<1 || OldGold>5) return 0;
    if (LuckyStrike<1 || LuckyStrike>5) return 0;
    if (Parliament<1 || Parliament>5) return 0;

    if (Fox<1 || Fox>5) return 0;
    if (Horse<1 || Horse>5) return 0;
    if (Snails<1 || Snails>5) return 0;
    if (Dog<1 || Dog>5) return 0;
    if (Zebra<1 || Zebra>5) return 0;

    // colors are distinct for all 5 houses:
    if (((1<<Yellow) | (1<<Blue) | (1<<Red) | (1<<Ivory) | (1<<Green))!=0x3E) return 0; // 111110

    // all nationalities are living in different houses:
    if (((1<<Norwegian) | (1<<Ukrainian) | (1<<Englishman) | (1<<Spaniard) | (1<<Japanese))!=0x3E) return 0; //111110

    // so are beverages:
    if (((1<<Water) | (1<<Tea) | (1<<Milk) | (1<<OrangeJuice) | (1<<Coffee))!=0x3E) return 0; // 111110

    // so are cigarettes:
    if (((1<<Kools) | (1<<Chesterfield) | (1<<OldGold) | (1<<LuckyStrike) | (1<<Parliament))!=0x3E) return 0; //111110

    // so are pets:
    if (((1<<Fox) | (1<<Horse) | (1<<Snails) | (1<<Dog) | (1<<Zebra))!=0x3E) return 0; // 111110

    // main constraints of the puzzle:

    // 2.The Englishman lives in the red house.
    if (Englishman!=Red) return 0;

    // 3.The Spaniard owns the dog.
    if (Spaniard!=Dog) return 0;

    // 4.Coffee is drunk in the green house.
    if (Coffee!=Green) return 0;

    // 5.The Ukrainian drinks tea.
    if (Ukrainian!=Tea) return 0;

    // 6.The green house is immediately to the right of the ivory house.
    if (Green!=Ivory+1) return 0;

    // 7.The Old Gold smoker owns snails.
    if (OldGold!=Snails) return 0;

    // 8.Kools are smoked in the yellow house.
    if (Kools!=Yellow) return 0;

    // 9.Milk is drunk in the middle house.
    if (Milk!=3) return 0; // i.e., 3rd house

    // 10.The Norwegian lives in the first house.
    if (Norwegian!=1) return 0;

    // 11.The man who smokes Chesterfields lives in the house next to the man with the fox.
    if (Chesterfield!=Fox+1 && Chesterfield!=Fox-1) return 0; // left or right

    // 12.Kools are smoked in the house next to the house where the horse is kept.
    if (Kools!=Horse+1 && Kools!=Horse-1) return 0; // left or right

    // 13.The Lucky Strike smoker drinks orange juice.
    if (LuckyStrike!=OrangeJuice) return 0;

    // 14.The Japanese smokes Parliaments.
    if (Japanese!=Parliament) return 0;

    // 15.The Norwegian lives next to the blue house.
    if (Norwegian!=Blue+1 && Norwegian!=Blue-1) return 0; // left or right

    // all constraints are satisfied at this point
    // force KLEE to produce .err file:
    klee_assert(0);

    return 0;
};
```

I force KLEE to find distinct values for colors, nationalities, cigarettes, etc, in the same way as I did for Sudoku earlier ([8.1.1](#section-8.1.1)).

Let’s run it:

```
% clang -emit-llvm -c -g -O0 -Xclang \
        -disable-O0-optnone \
        -I /tmp/klee_src/include/klee/ klee_zebra1.c
...

% time klee --libc=uclibc --optimize \
        klee_zebra1.bc
KLEE: done: total instructions = 15399
KLEE: done: completed paths = 42
KLEE: done: partially completed paths = 1
KLEE: done: generated tests = 43
```

It works for ≈ 7 seconds on my Intel Core i3-3110M 2.4GHz notebook. Let’s find out path, where `klee_assert()` has been executed:

```
% ls klee-last/*err
klee-last/test000037.external.err

% ktest-tool klee-last/test000037.ktest
ktest file : 'klee-last/test000037.ktest'
args       : ['klee_zebra1.bc']
num objects: 25
object  0: name: 'Yellow'
object  0: size: 4
object  0: data: b'\x01\x00\x00\x00'
object  0: hex : 0x01000000
object  0: int : 1
object  0: uint: 1
object  0: text: ....
object  1: name: 'Blue'
object  1: size: 4
object  1: data: b'\x02\x00\x00\x00'
object  1: hex : 0x02000000
object  1: int : 2
object  1: uint: 2
object  1: text: ....
object  2: name: 'Red'
object  2: size: 4
object  2: data: b'\x03\x00\x00\x00'
object  2: hex : 0x03000000
object  2: int : 3
object  2: uint: 3
object  2: text: ....

...
object 23: name: 'Dog'
object 23: size: 4
object 23: data: b'\x04\x00\x00\x00'
object 23: hex : 0x04000000
object 23: int : 4
object 23: uint: 4
object 23: text: ....
object 24: name: 'Zebra'
object 24: size: 4
object 24: data: b'\x05\x00\x00\x00'
object 24: hex : 0x05000000
object 24: int : 5
object 24: uint: 5
object 24: text: ....
```

This is indeed the correct solution. How many tests are there?

```
% ls -la klee-last/*.ktest | wc -l
43
```

This is because KLEE found a test for each path, till each *return*. How many *return* statement our program has, after all? Almost 43:

```
 % cat klee_zebra1.c| grep return | wc -l
45
```

`klee_assume()` also can be used:

```c
#include "klee.h"

int main()
{
    int Yellow, Blue, Red, Ivory, Green;
    int Norwegian, Ukrainian, Englishman, Spaniard, Japanese;
    int Water, Tea, Milk, OrangeJuice, Coffee;
    int Kools, Chesterfield, OldGold, LuckyStrike, Parliament;
    int Fox, Horse, Snails, Dog, Zebra;

    klee_make_symbolic(&Yellow, sizeof(int), "Yellow");
    klee_make_symbolic(&Blue, sizeof(int), "Blue");
    klee_make_symbolic(&Red, sizeof(int), "Red");
    klee_make_symbolic(&Ivory, sizeof(int), "Ivory");
    klee_make_symbolic(&Green, sizeof(int), "Green");

    klee_make_symbolic(&Norwegian, sizeof(int), "Norwegian");
    klee_make_symbolic(&Ukrainian, sizeof(int), "Ukrainian");
    klee_make_symbolic(&Englishman, sizeof(int), "Englishman");
    klee_make_symbolic(&Spaniard, sizeof(int), "Spaniard");
    klee_make_symbolic(&Japanese, sizeof(int), "Japanese");

    klee_make_symbolic(&Water, sizeof(int), "Water");
    klee_make_symbolic(&Tea, sizeof(int), "Tea");
    klee_make_symbolic(&Milk, sizeof(int), "Milk");
    klee_make_symbolic(&OrangeJuice, sizeof(int), "OrangeJuice");
    klee_make_symbolic(&Coffee, sizeof(int), "Coffee");

    klee_make_symbolic(&Kools, sizeof(int), "Kools");
    klee_make_symbolic(&Chesterfield, sizeof(int), "Chesterfield");
    klee_make_symbolic(&OldGold, sizeof(int), "OldGold");
    klee_make_symbolic(&LuckyStrike, sizeof(int), "LuckyStrike");
    klee_make_symbolic(&Parliament, sizeof(int), "Parliament");

    klee_make_symbolic(&Fox, sizeof(int), "Fox");
    klee_make_symbolic(&Horse, sizeof(int), "Horse");
    klee_make_symbolic(&Snails, sizeof(int), "Snails");
    klee_make_symbolic(&Dog, sizeof(int), "Dog");
    klee_make_symbolic(&Zebra, sizeof(int), "Zebra");

    // limits.
    klee_assume (Yellow>=1 && Yellow<=5);
    klee_assume (Blue>=1 && Blue<=5);
    klee_assume (Red>=1 && Red<=5);
    klee_assume (Ivory>=1 && Ivory<=5);
    klee_assume (Green>=1 && Green<=5);

    klee_assume (Norwegian>=1 && Norwegian<=5);
    klee_assume (Ukrainian>=1 && Ukrainian<=5);
    klee_assume (Englishman>=1 && Englishman<=5);
    klee_assume (Spaniard>=1 && Spaniard<=5);
    klee_assume (Japanese>=1 && Japanese<=5);

    klee_assume (Water>=1 && Water<=5);
    klee_assume (Tea>=1 && Tea<=5);
    klee_assume (Milk>=1 && Milk<=5);
    klee_assume (OrangeJuice>=1 && OrangeJuice<=5);
    klee_assume (Coffee>=1 && Coffee<=5);

    klee_assume (Kools>=1 && Kools<=5);
    klee_assume (Chesterfield>=1 && Chesterfield<=5);
    klee_assume (OldGold>=1 && OldGold<=5);
    klee_assume (LuckyStrike>=1 && LuckyStrike<=5);
    klee_assume (Parliament>=1 && Parliament<=5);

    klee_assume (Fox>=1 && Fox<=5);
    klee_assume (Horse>=1 && Horse<=5);
    klee_assume (Snails>=1 && Snails<=5);
    klee_assume (Dog>=1 && Dog<=5);
    klee_assume (Zebra>=1 && Zebra<=5);

    // colors are distinct for all 5 houses:
    klee_assume (((1<<Yellow) | (1<<Blue) | (1<<Red) | (1<<Ivory) | (1<<Green))==0x3E); // 111110

    // all nationalities are living in different houses:
    klee_assume (((1<<Norwegian) | (1<<Ukrainian) | (1<<Englishman) | (1<<Spaniard) | (1<<Japanese))==0x3E); //111110

    // so are beverages:
    klee_assume (((1<<Water) | (1<<Tea) | (1<<Milk) | (1<<OrangeJuice) | (1<<Coffee))==0x3E); // 111110

    // so are cigarettes:
    klee_assume (((1<<Kools) | (1<<Chesterfield) | (1<<OldGold) | (1<<LuckyStrike) | (1<<Parliament))==0x3E); //111110

    // so are pets:
    klee_assume (((1<<Fox) | (1<<Horse) | (1<<Snails) | (1<<Dog) | (1<<Zebra))==0x3E); // 111110

    // main constraints of the puzzle:

    // 2.The Englishman lives in the red house.
    klee_assume (Englishman==Red);

    // 3.The Spaniard owns the dog.
    klee_assume (Spaniard==Dog);

    // 4.Coffee is drunk in the green house.
    klee_assume (Coffee==Green);

    // 5.The Ukrainian drinks tea.
    klee_assume (Ukrainian==Tea);

    // 6.The green house is immediately to the right of the ivory house.
    klee_assume (Green==Ivory+1);

    // 7.The Old Gold smoker owns snails.
    klee_assume (OldGold==Snails);

    // 8.Kools are smoked in the yellow house.
    klee_assume (Kools==Yellow);

    // 9.Milk is drunk in the middle house.
    klee_assume (Milk==3); // i.e., 3rd house

    // 10.The Norwegian lives in the first house.
    klee_assume (Norwegian==1);

    // 11.The man who smokes Chesterfields lives in the house next to the man with the fox.
    klee_assume (Chesterfield==Fox+1 || Chesterfield==Fox-1); // left or right

    // 12.Kools are smoked in the house next to the house where the horse is kept.
    klee_assume (Kools==Horse+1 || Kools==Horse-1); // left or right

    // 13.The Lucky Strike smoker drinks orange juice.
    klee_assume (LuckyStrike==OrangeJuice);

    // 14.The Japanese smokes Parliaments.
    klee_assume (Japanese==Parliament);

    // 15.The Norwegian lives next to the blue house.
    klee_assume (Norwegian==Blue+1 || Norwegian==Blue-1); // left or right

    // all constraints are satisfied at this point
    // force KLEE to produce .err file:
    klee_assert(0);
};
% time klee --libc=uclibc --optimize klee_zebra2.bc
...
KLEE: done: total instructions = 12304
KLEE: done: completed paths = 0
KLEE: done: partially completed paths = 1
KLEE: done: generated tests = 1

% ls -1 klee-last/
assembly.ll
info
messages.txt
run.istats
run.stats
solver-queries.smt2
test000001.external.err
test000001.kquery
test000001.ktest
warnings.txt
```

…and this version works slightly faster (≈ 5 seconds). Faster, because KLEE has to find only one path, till the end of the function. Hence, here is only one test generated.

### 8.2.3 CBMC

CBMC solution is simpler, we don’t define, which variables are subject to search.

```c
#include <assert.h>

int check()
{
    int Yellow, Blue, Red, Ivory, Green;
    int Norwegian, Ukrainian, Englishman, Spaniard, Japanese;
    int Water, Tea, Milk, OrangeJuice, Coffee;
    int Kools, Chesterfield, OldGold, LuckyStrike, Parliament;
    int Fox, Horse, Snails, Dog, Zebra;

    // limits.
    if (Yellow<1 || Yellow>5) return 0;
    if (Blue<1 || Blue>5) return 0;
    if (Red<1 || Red>5) return 0;
    if (Ivory<1 || Ivory>5) return 0;
    if (Green<1 || Green>5) return 0;

    if (Norwegian<1 || Norwegian>5) return 0;
    if (Ukrainian<1 || Ukrainian>5) return 0;
    if (Englishman<1 || Englishman>5) return 0;
    if (Spaniard<1 || Spaniard>5) return 0;
    if (Japanese<1 || Japanese>5) return 0;

    if (Water<1 || Water>5) return 0;
    if (Tea<1 || Tea>5) return 0;
    if (Milk<1 || Milk>5) return 0;
    if (OrangeJuice<1 || OrangeJuice>5) return 0;
    if (Coffee<1 || Coffee>5) return 0;

    if (Kools<1 || Kools>5) return 0;
    if (Chesterfield<1 || Chesterfield>5) return 0;
    if (OldGold<1 || OldGold>5) return 0;
    if (LuckyStrike<1 || LuckyStrike>5) return 0;
    if (Parliament<1 || Parliament>5) return 0;

    if (Fox<1 || Fox>5) return 0;
    if (Horse<1 || Horse>5) return 0;
    if (Snails<1 || Snails>5) return 0;
    if (Dog<1 || Dog>5) return 0;
    if (Zebra<1 || Zebra>5) return 0;

    // colors are distinct for all 5 houses:
    if (((1<<Yellow) | (1<<Blue) | (1<<Red) | (1<<Ivory) | (1<<Green))!=0x3E) return 0; // 111110

    // all nationalities are living in different houses:
    if (((1<<Norwegian) | (1<<Ukrainian) | (1<<Englishman) | (1<<Spaniard) | (1<<Japanese))!=0x3E) return 0; //111110

    // so are beverages:
    if (((1<<Water) | (1<<Tea) | (1<<Milk) | (1<<OrangeJuice) | (1<<Coffee))!=0x3E) return 0; // 111110

    // so are cigarettes:
    if (((1<<Kools) | (1<<Chesterfield) | (1<<OldGold) | (1<<LuckyStrike) | (1<<Parliament))!=0x3E) return 0; //111110

    // so are pets:
    if (((1<<Fox) | (1<<Horse) | (1<<Snails) | (1<<Dog) | (1<<Zebra))!=0x3E) return 0; // 111110

    // main constraints of the puzzle:

    // 2.The Englishman lives in the red house.
    if (Englishman!=Red) return 0;

    // 3.The Spaniard owns the dog.
    if (Spaniard!=Dog) return 0;

    // 4.Coffee is drunk in the green house.
    if (Coffee!=Green) return 0;

    // 5.The Ukrainian drinks tea.
    if (Ukrainian!=Tea) return 0;

    // 6.The green house is immediately to the right of the ivory house.
    if (Green!=Ivory+1) return 0;

    // 7.The Old Gold smoker owns snails.
    if (OldGold!=Snails) return 0;

    // 8.Kools are smoked in the yellow house.
    if (Kools!=Yellow) return 0;

    // 9.Milk is drunk in the middle house.
    if (Milk!=3) return 0; // i.e., 3rd house

    // 10.The Norwegian lives in the first house.
    if (Norwegian!=1) return 0;

    // 11.The man who smokes Chesterfields lives in the house next to the man with the fox.
    if (Chesterfield!=Fox+1 && Chesterfield!=Fox-1) return 0; // left or right

    // 12.Kools are smoked in the house next to the house where the horse is kept.
    if (Kools!=Horse+1 && Kools!=Horse-1) return 0; // left or right

    // 13.The Lucky Strike smoker drinks orange juice.
    if (LuckyStrike!=OrangeJuice) return 0;

    // 14.The Japanese smokes Parliaments.
    if (Japanese!=Parliament) return 0;

    // 15.The Norwegian lives next to the blue house.
    if (Norwegian!=Blue+1 && Norwegian!=Blue-1) return 0; // left or right

    // all constraints are satisfied at this point
        assert(0);

    return 0;
};


% cbmc --trace --function check CBMC_zebra.c


. . .


** Results:

CBMC_zebra.c function check

[check.assertion.1] line 102 assertion 0: FAILURE


Trace for check.assertion.1:


State 21 file CBMC_zebra.c function check line 5 thread 0

----------------------------------------------------

  Yellow=1 (00000000 00000000 00000000 00000001)


State 22 file CBMC_zebra.c function check line 5 thread 0

----------------------------------------------------

  Blue=2 (00000000 00000000 00000000 00000010)


State 23 file CBMC_zebra.c function check line 5 thread 0
----------------------------------------------------
  Red=3 (00000000 00000000 00000000 00000011)

State 24 file CBMC_zebra.c function check line 5 thread 0
----------------------------------------------------
  Ivory=4 (00000000 00000000 00000000 00000100)

State 25 file CBMC_zebra.c function check line 5 thread 0
----------------------------------------------------
  Green=5 (00000000 00000000 00000000 00000101)

State 26 file CBMC_zebra.c function check line 6 thread 0
----------------------------------------------------
  Norwegian=1 (00000000 00000000 00000000 00000001)

State 27 file CBMC_zebra.c function check line 6 thread 0
----------------------------------------------------
  Ukrainian=2 (00000000 00000000 00000000 00000010)

State 28 file CBMC_zebra.c function check line 6 thread 0
----------------------------------------------------
  Englishman=3 (00000000 00000000 00000000 00000011)

State 29 file CBMC_zebra.c function check line 6 thread 0
----------------------------------------------------
  Spaniard=4 (00000000 00000000 00000000 00000100)

State 30 file CBMC_zebra.c function check line 6 thread 0
----------------------------------------------------
  Japanese=5 (00000000 00000000 00000000 00000101)

State 31 file CBMC_zebra.c function check line 7 thread 0
----------------------------------------------------
  Water=1 (00000000 00000000 00000000 00000001)

State 32 file CBMC_zebra.c function check line 7 thread 0
----------------------------------------------------
  Tea=2 (00000000 00000000 00000000 00000010)

State 33 file CBMC_zebra.c function check line 7 thread 0
----------------------------------------------------
  Milk=3 (00000000 00000000 00000000 00000011)

State 34 file CBMC_zebra.c function check line 7 thread 0
----------------------------------------------------
  OrangeJuice=4 (00000000 00000000 00000000 00000100)

State 35 file CBMC_zebra.c function check line 7 thread 0
----------------------------------------------------
  Coffee=5 (00000000 00000000 00000000 00000101)

State 36 file CBMC_zebra.c function check line 8 thread 0
----------------------------------------------------
  Kools=1 (00000000 00000000 00000000 00000001)
State 37 file CBMC_zebra.c function check line 8 thread 0
----------------------------------------------------
  Chesterfield=2 (00000000 00000000 00000000 00000010)

State 38 file CBMC_zebra.c function check line 8 thread 0
----------------------------------------------------
  OldGold=3 (00000000 00000000 00000000 00000011)

State 39 file CBMC_zebra.c function check line 8 thread 0
----------------------------------------------------
  LuckyStrike=4 (00000000 00000000 00000000 00000100)

State 40 file CBMC_zebra.c function check line 8 thread 0
----------------------------------------------------
  Parliament=5 (00000000 00000000 00000000 00000101)

State 41 file CBMC_zebra.c function check line 9 thread 0
----------------------------------------------------
  Fox=1 (00000000 00000000 00000000 00000001)

State 42 file CBMC_zebra.c function check line 9 thread 0
----------------------------------------------------
  Horse=2 (00000000 00000000 00000000 00000010)

State 43 file CBMC_zebra.c function check line 9 thread 0
----------------------------------------------------
  Snails=3 (00000000 00000000 00000000 00000011)

State 44 file CBMC_zebra.c function check line 9 thread 0
----------------------------------------------------
  Dog=4 (00000000 00000000 00000000 00000100)

State 45 file CBMC_zebra.c function check line 9 thread 0
----------------------------------------------------
  Zebra=5 (00000000 00000000 00000000 00000101)

Violated property:
  file CBMC_zebra.c function check line 102 thread 0
  assertion 0
  0 != 0


** 1 of 1 failed (2 iterations)
VERIFICATION FAILED
```

The solution is no different, of course.

### 8.2.4 Zebra puzzle as a SAT problem

I would define each variable as vector of 5 variables, as I did before in Sudoku solver: [8.1.6](#section-8.1.6).

I also use `POPCNT1` function, but unlike previous example, I used Wolfram Mathematica to generate it in CNF form:

```c
In[]:= tbl1=Table[PadLeft[IntegerDigits[i,2],5] ->If[Equal[DigitCount[i,2][[1]],1],1,0],{i,0,63}]
Out[]= {{0,0,0,0,0}->0,
{0,0,0,0,1}->1,
{0,0,0,1,0}->1,
{0,0,0,1,1}->0,
{0,0,1,0,0}->1,
{0,0,1,0,1}->0,

...

{1,1,1,1,0}->0,
{1,1,1,1,1}->0}

In[]:= BooleanConvert[BooleanFunction[tbl1,{a,b,c,d,e}],"CNF"]
Out[]= (!a||!b)&&(!a||!c)&&(!a||!d)&&(!a||!e)&&(a||b||c||d||e)&&(!b||!c)&&(!b||!d)&&(!b||!e)&&(!c||!d)&&(!c||!e)&&(!d||!e)
```

Also, as I suggested before ([8.1.6](#section-8.1.6)), I used *OR* operation as the second step.

```python
def mathematica_to_CNF (s, d):
    for k in d.keys():
        s=s.replace(k, d[k])
    s=s.replace("!", "-").replace("||", " ").replace("(", "").replace(")", "")
    s=s.split ("&&")
    return s

def add_popcnt1(v1, v2, v3, v4, v5):
    global clauses
    s="(!a||!b)&&" \
      "(!a||!c)&&" \
      "(!a||!d)&&" \
      "(!a||!e)&&" \
      "(!b||!c)&&" \
      "(!b||!d)&&" \
      "(!b||!e)&&" \
      "(!c||!d)&&" \
      "(!c||!e)&&" \
      "(!d||!e)&&" \
      "(a||b||c||d||e)"

    clauses=clauses+mathematica_to_CNF(s, {"a":v1, "b":v2, "c":v3, "d":v4, "e":v5})

...

# k=tuple: ("high-level" variable name, number of bit (0..4))
# v=variable number in CNF
vars={}
vars_last=1

...

def alloc_distinct_variables(names):
    global vars
    global vars_last
    for name in names:
        for i in range(5):
            vars[(name,i)]=str(vars_last)
            vars_last=vars_last+1

        add_popcnt1(vars[(name,0)], vars[(name,1)], vars[(name,2)], vars[(name,3)], vars[(name,4)])

    # make them distinct:
    for i in range(5):
        clauses.append(vars[(names[0],i)] + " " + vars[(names[1],i)] + " " + vars[(names[2],i)] + " " + vars[(names[3],i)] + " " + vars[(names[4],i)])

...

alloc_distinct_variables(["Yellow", "Blue", "Red", "Ivory", "Green"])
alloc_distinct_variables(["Norwegian", "Ukrainian", "Englishman", "Spaniard", "Japanese"])
alloc_distinct_variables(["Water", "Tea", "Milk", "OrangeJuice", "Coffee"])
alloc_distinct_variables(["Kools", "Chesterfield", "OldGold", "LuckyStrike", "Parliament"])
alloc_distinct_variables(["Fox", "Horse", "Snails", "Dog", "Zebra"])

...
```

Now we have 5 boolean variables for each *high-level* variable, and each group of variables will always have distinct values.

Now let’s reread puzzle description: “2.The Englishman lives in the red house.”. That’s easy. In my Z3 and KLEE examples I just wrote “Englishman==Red”. Same story here: we just add a clauses showing that 5 boolean variables for “Englishman” must be equal to 5 booleans for “Red”.

On a lowest CNF level, if we want to say that two variables must be equal to each other, we add two clauses:

(var1 ∨¬var2) ∧ (¬var1 ∨ var2) That means, both *var1* and *var2* values must be *False* or *True*, but they cannot be different.

```python
def add_eq_clauses(var1, var2):
    global clauses
    clauses.append(var1 + " -" + var2)
    clauses.append("-"+var1 + " " + var2)

def add_eq (n1, n2):
    for i in range(5):
        add_eq_clauses(vars[(n1,i)], vars[(n2, i)])

...

# 2.The Englishman lives in the red house.
add_eq("Englishman","Red")

# 3.The Spaniard owns the dog.
add_eq("Spaniard","Dog")

# 4.Coffee is drunk in the green house.
add_eq("Coffee","Green")

...
```

Now the next conditions: “9.Milk is drunk in the middle house.” (i.e., 3rd house), “10.The Norwegian lives in the first house.” We can just assign boolean values directly:

```
# n=1..5
def add_eq_var_n (name, n):
    global clauses
    global vars
    for i in range(5):
        if i==n-1:
            clauses.append(vars[(name,i)]) # always True
        else:
            clauses.append("-"+vars[(name,i)]) # always
```

 `False`

```
...

# 9.Milk is drunk in the middle house.
add_eq_var_n("Milk",3) # i.e., 3rd house
# 10.The Norwegian lives in the first house.
add_eq_var_n("Norwegian",1)
```

For “Milk” we will have “0 0 1 0 0” value, for “Norwegian”: “1 0 0 0 0”. What to do with this? “6.The green house is immediately to the right of the ivory house.” I can construct the following condition:

```
    Ivory      Green
AND(1 0 0 0 0  0 1 0 0 0)
.. OR ..
AND(0 1 0 0 0  0 0 1 0 0)
.. OR ..
AND(0 0 1 0 0  0 0 0 1 0)
.. OR ..
AND(0 0 0 1 0  0 0 0 0 1)
```

There is no “0 0 0 0 1” for “Ivory”, because it cannot be the last one. Now I can convert these conditions to CNF using Wolfram Mathematica:

```
In[]:= BooleanConvert[
(a1&& !b1&&!c1&&!d1&&!e1&&!a2&& b2&&!c2&&!d2&&!e2) ||
(!a1&& b1&&!c1&&!d1&&!e1&&!a2&& !b2&&c2&&!d2&&!e2) ||
(!a1&& !b1&&c1&&!d1&&!e1&&!a2&& !b2&&!c2&&d2&&!e2) ||
(!a1&& !b1&&!c1&&d1&&!e1&&!a2&& !b2&&!c2&&!d2&&e2) ,"CNF"]

Out[]= (!a1||!b1)&&(!a1||!c1)&&(!a1||!d1)&&(a1||b1||c1||d1)&&
!a2&&(!b1||!b2)&&(!b1||!c1)&&(!b1||!d1)&&(b1||b2||c1||d1)&&
(!b2||!c1)&&(!b2||!c2)&&(!b2||!d1)&&(!b2||!d2)&&(!b2||!e2)&&
(b2||c1||c2||d1)&&(b2||c2||d1||d2)&&(b2||c2||d2||e2)&&
(!c1||!c2)&&(!c1||!d1)&&(!c2||!d1)&&(!c2||!d2)&&(!c2||!e2)&&
(!d1||!d2)&&(!d2||!e2)&&!e1
```

And here is a piece of my Python code:

```
def add_right (n1, n2):
    global clauses
    s="(!a1||!b1)&&(!a1||!c1)&&(!a1||!d1)&&(a1||b1||c1||d1)&&" \
      "!a2&&(!b1||!b2)&&(!b1||!c1)&&(!b1||!d1)&&" \
      "(b1||b2||c1||d1)&&(!b2||!c1)&&(!b2||!c2)&&(!b2||!d1)&&" \
      "(!b2||!d2)&&(!b2||!e2)&&(b2||c1||c2||d1)&&" \
      "(b2||c2||d1||d2)&&(b2||c2||d2||e2)&&(!c1||!c2)&&" \
      "(!c1||!d1)&&(!c2||!d1)&&(!c2||!d2)&&(!c2||!e2)&&" \
      "(!d1||!d2)&&(!d2||!e2)&&!e1"

    clauses=clauses+mathematica_to_CNF(s, {
        "a1": vars[(n1,0)], "b1": vars[(n1,1)],
        "c1": vars[(n1,2)], "d1": vars[(n1,3)], "e1": vars[(n1,4)],
        "a2": vars[(n2,0)], "b2": vars[(n2,1)],
        "c2": vars[(n2,2)], "d2": vars[(n2,3)], "e2": vars[(n2,4)]})

...

# 6.The green house is immediately to the right of the ivory house.
add_right("Ivory", "Green")
```

What we will do with that? “11.The man who smokes Chesterfields lives in the house next to the man with the fox.” “12.Kools are smoked in the house next to the house where the horse is kept.”

We don’t know side, left or right, but we know that they are differ in one. Here is a clauses I would add:

```
    Chesterfield  Fox
AND(0 0 0 0 1     0 0 0 1 0)
.. OR ..
AND(0 0 0 1 0     0 0 0 0 1)
AND(0 0 0 1 0     0 0 1 0 0)
.. OR ..
AND(0 0 1 0 0     0 1 0 0 0)
AND(0 0 1 0 0     0 0 0 1 0)
.. OR ..
AND(0 1 0 0 0     1 0 0 0 0)
AND(0 1 0 0 0     0 0 1 0 0)
.. OR ..
AND(1 0 0 0 0     0 1 0 0 0)
```

I can convert this into CNF using Mathematica again:

```
In[]:= BooleanConvert[(a1&& !b1&&!c1&&!d1&&!e1&&!a2&& b2&&!c2&&!d2&&!e2) ||

(!a1&& b1&&!c1&&!d1&&!e1&&a2&& !b2&&!c2&&!d2&&!e2) ||
(!a1&& b1&&!c1&&!d1&&!e1&&!a2&& !b2&&c2&&!d2&&!e2) ||

(!a1&& !b1&&c1&&!d1&&!e1&&!a2&& b2&&!c2&&!d2&&!e2) ||
(!a1&& !b1&&c1&&!d1&&!e1&&!a2&& !b2&&!c2&&d2&&!e2) ||

(!a1&& !b1&&!c1&&d1&&!e1&&!a2&& !b2&&c2&&!d2&&!e2) ||
(!a1&& !b1&&!c1&&d1&&!e1&&!a2&& !b2&&!c2&&!d2&&e2) ||

(!a1&& !b1&&!c1&&!d1&&e1&&!a2&& !b2&&!c2&&d2&&!e2) ,"CNF"]

Out[]= (!a1||!b1)&&(!a1||!c1)&&(!a1||!d1)&&(!a1||!e1)&&(a1||b1||c1||d1||e1)&&(!a2||b1)&&(!a2||!b2)&&
(!a2||!c2)&&(!a2||!d2)&&(!a2||!e2)&&(a2||b2||c1||c2||d1||e1)&&(a2||b2||c2||d1||d2)&&(a2||b2||c2||d2||e2)&&
(!b1||!b2)&&(!b1||!c1)&&(!b1||!d1)&&(!b1||!e1)&&(b1||b2||c1||d1||e1)&&(!b2||!c2)&&(!b2||!d1)&&(!b2||!d2)&&
(!b2||!e1)&&(!b2||!e2)&&(!c1||!c2)&&(!c1||!d1)&&(!c1||!e1)&&(!c2||!d2)&&(!c2||!e1)&&(!c2||!e2)&&
(!d1||!d2)&&(!d1||!e1)&&(!d2||!e2)
```

And here is my code:

```
def add_right_or_left (n1, n2):
    global clauses
    s="(!a1||!b1)&&(!a1||!c1)&&(!a1||!d1)&&(!a1||!e1)&&" \
      "(a1||b1||c1||d1||e1)&&(!a2||b1)&&" \
      "(!a2||!b2)&&(!a2||!c2)&&(!a2||!d2)&&(!a2||!e2)&&" \
      "(a2||b2||c1||c2||d1||e1)&&(a2||b2||c2||d1||d2)&&" \
       "(a2||b2||c2||d2||e2)&&(!b1||!b2)&&(!b1||!c1)&&" \
       "(!b1||!d1)&&(!b1||!e1)&&(b1||b2||c1||d1||e1)&&" \
       "(!b2||!c2)&&(!b2||!d1)&&(!b2||!d2)&&(!b2||!e1)&&" \
       "(!b2||!e2)&&(!c1||!c2)&&(!c1||!d1)&&(!c1||!e1)&&" \
       "(!c2||!d2)&&(!c2||!e1)&&(!c2||!e2)&&(!d1||!d2)&&" \
       "(!d1||!e1)&&(!d2||!e2)"

    clauses=clauses+mathematica_to_CNF(s, {
        "a1": vars[(n1,0)], "b1": vars[(n1,1)], "c1": vars[(n1,2)],
        "d1": vars[(n1,3)], "e1": vars[(n1,4)],
        "a2": vars[(n2,0)], "b2": vars[(n2,1)], "c2": vars[(n2,2)],
        "d2": vars[(n2,3)], "e2": vars[(n2,4)]})

...

# 11.The man who smokes Chesterfields lives in the house next to theman with the fox.
add_right_or_left("Chesterfield","Fox") # left or right

# 12.Kools are smoked in the house next to the house where the horseis kept.
add_right_or_left("Kools","Horse") # left or right
```

This is it! The full source code: <https://smt.st/current_tree/puzzles/zebra/SAT/zebra_SAT.py>.

Resulting CNF instance has 125 boolean variables and 511 clauses: <https://smt.st/current_tree/puzzles/zebra/SAT/1.cnf>. It is a piece of cake for any SAT solver. Even my toy-level SAT-solver ([23.1](024%20Toy-level%20solvers.md#section-23.1)) can solve it in ~1 second on my ancient Intel Atom netbook.

And of course, there is only one possible solution, what is acknowledged by Picosat.

```
% python zebra_SAT.py
Yellow 1
Blue 2
Red 3
Ivory 4
Green 5
Norwegian 1
Ukrainian 2
Englishman 3
Spaniard 4
Japanese 5
Water 1
Tea 2
Milk 3
OrangeJuice 4
Coffee 5
Kools 1
Chesterfield 2
OldGold 3
LuckyStrike 4
Parliament 5
Fox 1
Horse 2
Snails 3
Dog 4
Zebra 5
```

## 8.3 Solving pipe puzzle using Z3 SMT-solver

“Pipe puzzle” is a popular puzzle (just google “pipe puzzle” and look at images).

This is how shuffled puzzle looks like:

![Figure 8.3](media/sat-smt-by-example-p252-121-194.png)
*Figure 8.3:* Shuffled puzzle

…and solved:

![Figure 8.4](media/sat-smt-by-example-p252-377-195.png)
*Figure 8.4:* Solved puzzle

Let’s try to find a way to solve it.

### 8.3.1 Generation

First, we need to generate it. Here is my quick idea on it. Take 8*16 array of cells. Each cell may contain some type of block. There are joints between cells:

![Figure](media/sat-smt-by-example-p253-205-124.png)

Blue lines are horizontal joints, red lines are vertical joints. We just set each joint to 0/false (absent) or 1/true (present), randomly.

Once set, it’s now easy to find type for each cell. There are:

![Figure](media/sat-smt-by-example-p253-433-189.png)

*Dangling* joints can be preset at a first stage (i.e., cell with only one joint), but they are removed recursively, these cells are transforming into empty cells. Hence, at the end, all cells has at least two joints, and the whole plumbing system has no connections with outer world—I hope this would make things clearer.

The C source code of generator is here: <https://smt.st/current_tree/puzzles/pipe/generator>. All horizontal joints are stored in the global array *hjoints[]* and vertical in *vjoints[]*.

The C program generates ANSI-colored output like it has been showed above ([8.3](#fig-8.3), [8.4](#fig-8.4)) plus an array of types, with no angle information about each cell:

```
[
["0", "0", "2b", "3", "2a", "2a", "2a", "3", "3", "2a", "3", "2b", "2b", "2b", "0", "0"],
["2b", "2b", "3", "2b", "0", "0", "2b", "3", "3", "3", "3", "3", "4", "2b", "0", "0"],
["3", "4", "2b", "0", "0", "0", "3", "2b", "2b", "4", "2b", "3", "4", "2b", "2b", "2b"],
["2b", "4", "3", "2a", "3", "3", "3", "2b", "2b", "3", "3", "3", "2a", "2b", "4", "3"],
["0", "2b", "3", "2b", "3", "4", "2b", "3", "3", "2b", "3", "3", "3", "0", "2a", "2a"],
["0", "0", "2b", "2b", "0", "3", "3", "4", "3", "4", "3", "3", "3", "2b", "3", "3"],
["0", "2b", "3", "2b", "0", "3", "3", "4", "3", "4", "4", "3", "0", "3", "4", "3"],
["0", "2b", "3", "3", "2a", "3", "2b", "2b", "3", "3", "3", "3", "2a", "3", "3", "2b"],
]
```

### 8.3.2 Solving

First of all, we would think about 8*16 array of cells, where each has four bits: “T” (top), “B” (bottom), “L” (left), “R” (right). Each bit represents half of joint.

|  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [0, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [1, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [2, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [3, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [4, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [5, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [6, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |
|  |  | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T | T |
| [7, …] | L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R L | R |
|  |  | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B | B |

Now we define arrays of each of four half-joints + angle information:

```
HEIGHT=8
WIDTH=16

# if T/B/R/L is Bool instead of Int, Z3 solver will work faster
T=[[Bool('cell_%d_%d_top' % (r, c)) for c in range(WIDTH)] for r in range(HEIGHT)]
B=[[Bool('cell_%d_%d_bottom' % (r, c)) for c in range(WIDTH)] for r in range(HEIGHT)]
R=[[Bool('cell_%d_%d_right' % (r, c)) for c in range(WIDTH)] for r in range(HEIGHT)]
L=[[Bool('cell_%d_%d_left' % (r, c)) for c in range(WIDTH)] for r in range(HEIGHT)]
A=[[Int('cell_%d_%d_angle' % (r, c)) for c in range(WIDTH)] for r in range(HEIGHT)]
```

We know that if each of half-joints is present, corresponding half-joint must be also present, and vice versa. We define this using these constraints:

```
# shorthand variables for True and False:
t=True
f=False

# "top" of each cell must be equal to "bottom" of the cell above
# "bottom" of each cell must be equal to "top" of the cell below
# "left" of each cell must be equal to "right" of the cell at left
# "right" of each cell must be equal to "left" of the cell at right
for r in range(HEIGHT):
    for c in range(WIDTH):
        if r!=0:
            s.add(T[r][c]==B[r-1][c])
        if r!=HEIGHT-1:
            s.add(B[r][c]==T[r+1][c])
        if c!=0:
            s.add(L[r][c]==R[r][c-1])
        if c!=WIDTH-1:
            s.add(R[r][c]==L[r][c+1])

# "left" of each cell of first column shouldn't have any connection
# so is "right" of each cell of the last column
for r in range(HEIGHT):
    s.add(L[r][0]==f)
    s.add(R[r][WIDTH-1]==f)

# "top" of each cell of the first row shouldn't have any connection
# so is "bottom" of each cell of the last row
for c in range(WIDTH):
    s.add(T[0][c]==f)
    s.add(B[HEIGHT-1][c]==f)
```

Now we’ll enumerate all cells in the initial array ([8.3.1](#section-8.3.2)). First two cells are empty there. And the third one has type “2b”. This is “ ” and it can be oriented in 4 possible ways. And if it has angle 0○, bottom and right half-joints are present, others are absent. If it has angle 90○, it looks like “ ”, and bottom and left half-joints are present, others are absent.

In plain English: “if cell of this type has angle 0○, these half-joints must be present **OR** if it has angle 90○, these half-joints must be present, **OR**, etc, etc.”

Likewise, we define all these rules for all types and all possible angles:

```
for r in range(HEIGHT):
    for c in range(WIDTH):
        ty=cells_type[r][c]

        if ty=="0":
            s.add(A[r][c]==f)
            s.add(T[r][c]==f, B[r][c]==f, L[r][c]==f, R[r][c]==f)

        if ty=="2a":
            s.add(Or(And(A[r][c]==0, L[r][c]==f, R[r][c]==f, T[r][c]==t, B[r][c]==t),   #
                    And(A[r][c]==90, L[r][c]==t, R[r][c]==t, T[r][c]==f, B[r][c]==f)))  #

        if ty=="2b":
            s.add(Or(And(A[r][c]==0, L[r][c]==f, R[r][c]==t, T[r][c]==f, B[r][c]==t),   #
                    And(A[r][c]==90, L[r][c]==t, R[r][c]==f, T[r][c]==f, B[r][c]==t),   #
                    And(A[r][c]==180, L[r][c]==t, R[r][c]==f, T[r][c]==t, B[r][c]==f),  #
                    And(A[r][c]==270, L[r][c]==f, R[r][c]==t, T[r][c]==t, B[r][c]==f))) #

        if ty=="3":
            s.add(Or(And(A[r][c]==0, L[r][c]==f, R[r][c]==t, T[r][c]==t, B[r][c]==t),   #
                    And(A[r][c]==90, L[r][c]==t, R[r][c]==t, T[r][c]==f, B[r][c]==t),   #
                    And(A[r][c]==180, L[r][c]==t, R[r][c]==f, T[r][c]==t, B[r][c]==t),  #
                    And(A[r][c]==270, L[r][c]==t, R[r][c]==t, T[r][c]==t, B[r][c]==f))) #

        if ty=="4":
            s.add(A[r][c]==0)
            s.add(T[r][c]==t, B[r][c]==t, L[r][c]==t, R[r][c]==t) #
```

Full source code is here: <https://smt.st/current_tree/puzzles/pipe/solver/solve_pipe_puzzle1.py>.

It produces this result (prints angle for each cell and (pseudo)graphical representation):

![Figure 8.5](media/sat-smt-by-example-p256-121-120.png)
*Figure 8.5:* Solver script output

It worked ≈ 4 seconds on my old and slow Intel Atom N455 1.66GHz. Is it fast? I don’t know, but again, what is really cool, we do not know about any mathematical background of all this, we just defined cells, (half-)joints and defined relations between them.

Now the next question is, how many solutions are possible? Using method described earlier ([3.14](004%20Equations.md#section-3.14)), I’ve altered solver script[^7] and solver said two solutions are possible.

Let’s compare these two solutions using gvimdiff:

![Figure 8.6](media/sat-smt-by-example-p256-525-120.png)
*Figure 8.6:* gvimdiff output (pardon my red cursor at left pane at left-top corner)

4 cells in the middle can be orientated differently. Perhaps, other puzzles may produce different results.

P.S. *Half-joint* is defined as boolean type. But in fact, the first version of the solver has been written using integer type for half-joints, and 0 was used for False and 1 for True. I did it so because I wanted to make source code tidier and narrower without using long words like “False” and “True”. And it worked, but slower. Perhaps, Z3 handles boolean data types faster? Better? Anyway, I writing this to note that integer type can also be used instead of boolean, if needed.

## 8.4 Eight queens problem (SAT)

Eight queens is a very popular problem and often used for measuring performance of SAT solvers. The problem is to place 8 queens on chess board so they will not attack each other. For example:

```
| | | |*| | | | |
| | | | | | |*| |
| | | | |*| | | |
| |*| | | | | | |
| | | | | |*| | |
|*| | | | | | | |
| | |*| | | | | |
| | | | | | | |*|
```

Let’s try to figure out how to solve it.

### 8.4.1 make_one_hot

One important function we will (often) use is `make_one_hot`. This is a function which returns *True* if one single of inputs is *True* and others are *False*. It will return *False* otherwise.

In my other examples, I’ve used Wolfram Mathematica to generate CNF clauses for it, for example: [3.10.2](004%20Equations.md#section-3.10.2). What expression Mathematica offers as `make_one_hot` function with 8 inputs?

```
(!a||!b)&&(!a||!c)&&(!a||!d)&&(!a||!e)&&(!a||!f)&&
(!a||!g)&&(!a||!h)&&(a||b||c||d||e||f||g||h)&&
(!b||!c)&&(!b||!d)&&(!b||!e)&&(!b||!f)&&(!b||!g)&&
(!b||!h)&&(!c||!d)&&(!c||!e)&&(!c||!f)&&(!c||!g)&&
(!c||!h)&&(!d||!e)&&(!d||!f)&&(!d||!g)&&(!d||!h)&&
(!e||!f)&&(!e||!g)&&(!e||!h)&&(!f||!g)&&(!f||!h)&&(!g||!
```

 `h`)

We can clearly see that the expression consisting of all possible variable pairs (negated) plus enumeration of all variables (non-negated). In plain English terms, this means: “no pair can be equal to two *True*’s *AND* at least one *True* must be present among all variables”.

This is how it works: if two variables will be *True*, negated they will be both *False*, and this clause will not be evaluated to *True*, which is our ultimate goal. If one of variables is *True*, both negated will produce one *True* and one *False* (fine). If both variables are False, both negated will produce two *True’s* (again, fine).

Here is how I can generate clauses for the function using *itertools* module from Python, which provides many important functions from combinatorics:

```python
# naive/pairwise encoding
def AtMost1(self, lst):
    for pair in itertools.combinations(lst, r=2):
        self.add_clause([self.neg(pair[0]), self.neg(pair[1])])

# make one-hot (AKA unitary) variable
def make_one_hot(self, lst):
    self.AtMost1(lst)
    self.OR_always(lst)
```

`AtMost1()` function enumerates all possible pairs using *itertools* function *combinations()*.

`make_one_hot()` function does the same, but also adds a final clause, which forces at least one *True* variable to be present.

What clauses will be generated for 5 variables (1..5)?

```
p cnf 5 11
-2 -5 0
-2 -4 0
-4 -5 0
-2 -3 0
-1 -4 0
-1 -5 0
-1 -2 0
-1 -3 0
-3 -4 0
-3 -5 0
1 2 3 4 5 0
```

Yes, these are all possible pairs of 1..5 numbers + all 5 numbers. We can get all solutions using Picosat:

```
% picosat --all popcnt1.cnf

s SATISFIABLE
v -1 -2 -3 -4 5 0
s SATISFIABLE
v -1 -2 -3 4 -5 0
s SATISFIABLE
v -1 -2 3 -4 -5 0
s SATISFIABLE
v -1 2 -3 -4 -5 0
s SATISFIABLE
v 1 -2 -3 -4 -5 0
s SOLUTIONS 5
```

5 possible solutions indeed.

### 8.4.2 Eight queens

Now let’s get back to eight queens.

We can assign 64 variables to 8 ⋅ 8 = 64 cells. Cell occupied with queen will be *True*, vacant cell will be *False*.

The problem of placing non-attacking (each other) queens on chess board (of any size) can be stated in plain English like this:

- one single queen must be present at each row;
- one single queen must be present at each column;
- zero or one queen must be present at each diagonal (empty diagonals can be present in valid solution).

These rules can be translated like that:

- make_one_hot(each row)==*True*
- make_one_hot(each column)==*True*
- AtMost1(each diagonal)==*True*

Now all we need is to enumerate rows, columns and diagonals and gather all clauses:

<https://smt.st/current_tree/puzzles/8queens/8queens.py> Perhaps, `gen_diagonal()` function is not very aesthetically appealing: it enumerates also subdiagonals of already enumerated longer diagonals. To prevent presence of duplicate clauses, *clauses* global variable is not a list, rather set, which allows only unique data to be present there.

Also, I’ve used `AtMost1` for each column, this will help to produce slightly lower number of clauses. Each column will have a queen anyway, this is implied from the first rule (`make_one_hot` for each row).

After running, we got CNF file with 64 variables and 736 clauses (<https://smt.st/current_tree/puzzles/8queens/8queens.cnf>). Here is one solution:

```
% python 8queens.py
len(clauses)= 736
| | | |*| | | | |
| | | | | | |*| |
| | | | |*| | | |
| |*| | | | | | |
| | | | | |*| | |
|*| | | | | | | |
| | |*| | | | | |
| | | | | | | |*|
```

How many possible solutions are there? Picosat tells 92, which is indeed correct number of solutions (<https://oeis.org/A000170>).

Performance of Picosat is not impressive, probably because it has to output all the solutions. It took 34 seconds on my ancient Intel Atom 1.66GHz netbook to enumerate all solutions for 11 ⋅ 11 chess board (2680 solutions), which is way slower than my straight brute-force program: <https://yurichev.com/blog/8queens/>. Nevertheless, it’s lighting fast (as other SAT solvers) in finding first solution.

The SAT instance is also small enough to be easily solved by my simplest possible backtracking SAT solver: [23.1](024%20Toy-level%20solvers.md#section-23.1).

### 8.4.3 Counting all solutions

We get a solution, negate it and add as a new constraint. In plain English language this sounds “find a solution, which is also can’t be equal to the recently found/added”. We add them consequently and the process is slowing—just because a problem (*instance*) is growing and SAT solver experience hard times in find yet another solution.

### 8.4.4 Skipping symmetrical solutions

We can also add rotated and reflected (horizontally) solution, so to skip symmetrical solutions. By doing so, we’re getting 12 solutions for 8\*8 board, 46 for 9\*9 board, etc. This is <https://oeis.org/A002562>.

## 8.5 Solving pocket Rubik’s cube (`2*2*2`) using Z3

![Figure 8.7](media/sat-smt-by-example-p260-429-241.jpg)
*Figure 8.7:* Pocket cube

( The image has been taken [from Wikipedia](https://en.wikipedia.org/wiki/Pocket_Cube). )

Solving Rubik’s cube is not a problem, finding shortest solution is.

### 8.5.1 Intro

First, a bit of terminology. There are 6 colors we have: white, green, blue, orange, red, yellow. We also have 6 sides: front, up, down, left, right, back.

This is how we will name all facelets:

```
 U1 U2
 U3 U4

-------
L1 L2 | F1 F2 | R1 R2 | B1 B2
L3 L4 | F3 F4 | R3 R4 | B3 B4
       -------

         D1 D2
         D3 D4
```

Colors on a solved cube are:

```
     G G
     G G
     ---
R R|W W|O O|Y Y
R R|W W|O O|Y Y
     ---
     B B
     B B
```

There are 6 possible turns: front, left, right, back, up, down. But each turn can be clockwise, counterclockwise and half-turn (equal to two CW or two CCW). Each CW is equal to 3 CCW and vice versa. Hence, there are 6*3=18 possible turns.

It is known, that 11 turns (including half-turns) are enough to solve any pocket cube ([God’s algorithm](https://en.wikipedia.org/wiki/Optimal_solutions_for_Rubik%27s_Cube)). This means, [graph has a diameter](http://mathworld.wolfram.com/GraphDiameter.html) of 11. For `3*3*3` cube one need 20 turns (<http://www.cube20.org/>). See also: <https://en.wikipedia.org/wiki/Rubik%27s_Cube_group>.

### 8.5.2 Z3

There are 6 sides and 4 facelets on each, hence, 6*4=24 variables we need to define a state.

Then we define how state is transformed after each possible turn:

```python
FACE_F, FACE_U, FACE_D, FACE_R, FACE_L, FACE_B = 0,1,2,3,4,5

def rotate_FCW(s):
    return [
        [ s[FACE_F][2], s[FACE_F][0], s[FACE_F][3], s[FACE_F][1] ],   # for F
        [ s[FACE_U][0], s[FACE_U][1], s[FACE_L][3], s[FACE_L][1] ],   # for U
        [ s[FACE_R][2], s[FACE_R][0], s[FACE_D][2], s[FACE_D][3] ],   # for D
        [ s[FACE_U][2], s[FACE_R][1], s[FACE_U][3], s[FACE_R][3] ],   # for R
        [ s[FACE_L][0], s[FACE_D][0], s[FACE_L][2], s[FACE_D][1] ],   # for L
        [ s[FACE_B][0], s[FACE_B][1], s[FACE_B][2], s[FACE_B][3] ] ]  # for B

def rotate_FH(s):
    return [
        [ s[FACE_F][3], s[FACE_F][2], s[FACE_F][1], s[FACE_F][0] ],
        [ s[FACE_U][0], s[FACE_U][1], s[FACE_D][1], s[FACE_D][0] ],
        [ s[FACE_U][3], s[FACE_U][2], s[FACE_D][2], s[FACE_D][3] ],
        [ s[FACE_L][3], s[FACE_R][1], s[FACE_L][1], s[FACE_R][3] ],
        [ s[FACE_L][0], s[FACE_R][2], s[FACE_L][2], s[FACE_R][0] ],
        [ s[FACE_B][0], s[FACE_B][1], s[FACE_B][2], s[FACE_B][3] ] ]

...
```

Then we define a function, which takes turn number and transforms a state:

```python
# op is turn number
def rotate(turn, state, face, facelet):
    return If(op==0,  rotate_FCW (state)[face][facelet],
           If(op==1,  rotate_FCCW(state)[face][facelet],
           If(op==2,  rotate_UCW (state)[face][facelet],
           If(op==3,  rotate_UCCW(state)[face][facelet],
           If(op==4,  rotate_DCW (state)[face][facelet],

...

           If(op==17, rotate_BH  (state)[face][facelet],
                      0))))))))))))))))))
```

Now set ”solved” state, initial state and connect everything:

```python
move_names=["FCW", "FCCW", "UCW", "UCCW", "DCW", "DCCW", "RCW", "RCCW", "LCW", "LCCW", "BCW", "BCCW", "FH", "UH", "DH", "RH", "LH", "BH"]

def colors_to_array_of_ints(s):
    return [{"W":0, "G":1, "B":2, "O":3, "R":4, "Y":5}[c] for c in s]

def set_current_state (d):
    F=colors_to_array_of_ints(d["FACE_F"])
    U=colors_to_array_of_ints(d["FACE_U"])
    D=colors_to_array_of_ints(d["FACE_D"])
    R=colors_to_array_of_ints(d["FACE_R"])
    L=colors_to_array_of_ints(d["FACE_L"])
    B=colors_to_array_of_ints(d["FACE_B"])
    return F,U,D,R,L,B # return tuple

# 4
init_F, init_U, init_D, init_R, init_L, init_B=set_current_state({"FACE_F":"RYOG", "FACE_U":"YRGO", "FACE_D":"WRBO", "FACE_R":"GYWB", "FACE_L":"BYWG", "FACE_B":"BOWR"})

...

for TURNS in range(1,12): # 1..11
    print "turns=", TURNS

    s=Solver()

    state=[[[Int('state%d_%d_%d' % (n, side, i)) for i in range(FACELETS)] for side in range(FACES)] for n inrange(TURNS+1)]
    op=[Int('op%d' % n) for n in range(TURNS+1)]

    for i in range(FACELETS):
        s.add(state[0][FACE_F][i]==init_F[i])
        s.add(state[0][FACE_U][i]==init_U[i])
        s.add(state[0][FACE_D][i]==init_D[i])
        s.add(state[0][FACE_R][i]==init_R[i])
        s.add(state[0][FACE_L][i]==init_L[i])
        s.add(state[0][FACE_B][i]==init_B[i])

    # solved state
    for face in range(FACES):
        for facelet in range(FACELETS):
            s.add(state[TURNS][face][facelet]==face)

    # turns:
    for turn in range(TURNS):
        for face in range(FACES):
            for facelet in range(FACELETS):
                s.add(state[turn+1][face][facelet]==rotate(op[turn], state[turn], face, facelet))

    if s.check()==sat:
        print "sat"
        m=s.model()
        for turn in range(TURNS):
            print move_names[int(str(m[op[turn]]))]
        exit(0)
```

( The full source code: <https://smt.st/current_tree/puzzles/rubik2/failed_SMT/rubik2_z3.py> ) That works:

```
turns= 1
turns= 2
turns= 3
turns= 4
sat
RCW
UCW
DCW
RCW
```

...but very slow. It takes up to 1 hours to find a path of 8 turns, which is not enough, we need 11.

Nevertheless, I decided to include Z3 solver as a demonstration.

## 8.6 Pocket Rubik’s Cube (`2*2*2`) and SAT solver

.

I had success with my SAT-based solver, which can find an 11-turn path for a matter of 10-20 minutes on my old Intel Xeon E3-1220 3.10GHz.

First, we will encode each color as 3-bit bit vector. Then we can build electronic circuit, which will take initial state of cube and output final state. It can have switches for each turn on each state.

![Figure](media/sat-smt-by-example-p263-328-120.png)

You set all turns and the device ”calculates” final state.

Each ”blk” can be consisted of 24 multiplexers (MUX), each for each facelet. Each MUX is controlled by 5-bit command (turn number). Depending on command, MUX takes 3-bit color from a facelet from a previous state.

Here is a table: the first column is a ”destination” facelet, then a list of ”source” facelets for each turn:

```
#      dst,  FCW  FH   FCCW UCW  UH   UCCW DCW  DH   DCCW RCW  RH   RCCW LCW  LH   LCCW BCW  BH   BCCW
add_r("F1",["F3","F4","F2","R1","B1","L1","F1","F1","F1","F1","F1","F1","U1","B4","D1","F1","F1","F1"])
add_r("F2",["F1","F3","F4","R2","B2","L2","F2","F2","F2","D2","B3","U2","F2","F2","F2","F2","F2","F2"])
add_r("F3",["F4","F2","F1","F3","F3","F3","L3","B3","R3","F3","F3","F3","U3","B2","D3","F3","F3","F3"])
add_r("F4",["F2","F1","F3","F4","F4","F4","L4","B4","R4","D4","B1","U4","F4","F4","F4","F4","F4","F4"])
add_r("U1",["U1","U1","U1","U3","U4","U2","U1","U1","U1","U1","U1","U1","B4","D1","F1","R2","D4","L3"])
add_r("U2",["U2","U2","U2","U1","U3","U4","U2","U2","U2","F2","D2","B3","U2","U2","U2","R4","D3","L1"])
add_r("U3",["L4","D2","R1","U4","U2","U1","U3","U3","U3","U3","U3","U3","B2","D3","F3","U3","U3","U3"])
add_r("U4",["L2","D1","R3","U2","U1","U3","U4","U4","U4","F4","D4","B1","U4","U4","U4","U4","U4","U4"])
add_r("D1",["R3","U4","L2","D1","D1","D1","D3","D4","D2","D1","D1","D1","F1","U1","B4","D1","D1","D1"])
add_r("D2",["R1","U3","L4","D2","D2","D2","D1","D3","D4","B3","U2","F2","D2","D2","D2","D2","D2","D2"])
add_r("D3",["D3","D3","D3","D3","D3","D3","D4","D2","D1","D3","D3","D3","F3","U3","B2","L1","U2","R4"])
add_r("D4",["D4","D4","D4","D4","D4","D4","D2","D1","D3","B1","U4","F4","D4","D4","D4","L3","U1","R2"])
add_r("R1",["U3","L4","D2","B1","L1","F1","R1","R1","R1","R3","R4","R2","R1","R1","R1","R1","R1","R1"])
add_r("R2",["R2","R2","R2","B2","L2","F2","R2","R2","R2","R1","R3","R4","R2","R2","R2","D4","L3","U1"])
add_r("R3",["U4","L2","D1","R3","R3","R3","F3","L3","B3","R4","R2","R1","R3","R3","R3","R3","R3","R3"])
add_r("R4",["R4","R4","R4","R4","R4","R4","F4","L4","B4","R2","R1","R3","R4","R4","R4","D3","L1","U2"])
add_r("L1",["L1","L1","L1","F1","R1","B1","L1","L1","L1","L1","L1","L1","L3","L4","L2","U2","R4","D3"])
add_r("L2",["D1","R3","U4","F2","R2","B2","L2","L2","L2","L2","L2","L2","L1","L3","L4","L2","L2","L2"])
add_r("L3",["L3","L3","L3","L3","L3","L3","B3","R3","F3","L3","L3","L3","L4","L2","L1","U1","R2","D4"])
add_r("L4",["D2","R1","U3","L4","L4","L4","B4","R4","F4","L4","L4","L4","L2","L1","L3","L4","L4","L4"])
add_r("B1",["B1","B1","B1","L1","F1","R1","B1","B1","B1","U4","F4","D4","B1","B1","B1","B3","B4","B2"])
add_r("B2",["B2","B2","B2","L2","F2","R2","B2","B2","B2","B2","B2","B2","D3","F3","U3","B1","B3","B4"])
add_r("B3",["B3","B3","B3","B3","B3","B3","R3","F3","L3","U2","F2","D2","B3","B3","B3","B4","B2","B1"])
add_r("B4",["B4","B4","B4","B4","B4","B4","R4","F4","L4","B4","B4","B4","D1","F1","U1","B2","B1","B3"])
```

Each MUX has 32 inputs, each has width of 3 bits: colors from ”source” facelets. It has 3-bit output (color for ”destination” facelet). It has 5-bit selector, for 18 turns. Other selector values (32-18=14 values) are not used at all.

The whole problem is to build a circuit and then ask SAT solver to set ”switches” to such a state, when input and output are determined (by us).

Now the problem is to represent MUX in CNF terms.

From EE[^8] courses we can remember about a simple if-then-else (ITE) gate, it takes 3 inputs (”selector”, ”true” and ”false”) and it has 1 output. Depending on ”selector” input it ”connects” output with ”true” or ”false” input. Using tree of ITE gates we first can build 32-to-1 MUX, then wide 32*3-to-3 MUX.

I once have written small utility to search for shortest possible CNF formula for a specific function, in a bruteforce manner (<https://smt.st/current_tree/puzzles/rubik2/SAT/XOR_CNF_bf.c>). It was inspired by ”aha! hacker assistant” by Henry Warren. So here is a function:

```c
bool func(bool v[VARIABLES])
{
        // ITE:

        bool tmp;
        if (v[0]==0)
                tmp=v[1];
        else
                tmp=v[2];

        return tmp==v[3];
}
```

A shortest CNF for it:

```
try_all_CNFs_of_len(1)
try_all_CNFs_of_len(2)
try_all_CNFs_of_len(3)
try_all_CNFs_of_len(4)
found a CNF:
p cnf 4 4
-1 3 -4 0
1 2 -4 0
-1 -3 4 0
1 -2 4 0
```

1st variable is ”select”, 2nd is ”false”, 3rd is ”true”, 4th is ”output”. ”output” is an additional variable, added just like in Tseitin transformations.

Hence, CNF formula is:

```
(!select OR true OR !output)
AND
(select OR false OR !output)
AND
(!select OR !true OR output)
AND
(select OR !false OR output)
```

It assures that the ”output” will always be equal to one of inputs depending on ”select”.

Now we can build a tree of ITE gates:

```python
def create_ITE(s,f,t):
    x=create_var()

    clauses.append([neg(s),t,neg(x)])
    clauses.append([s,f,neg(x)])
    clauses.append([neg(s),neg(t),x])
    clauses.append([s,neg(f),x])

    return x

# ins=16 bits
# sel=4 bits
def create_MUX(ins, sel):
    t0=create_ITE(sel[0],ins[0],ins[1])
    t1=create_ITE(sel[0],ins[2],ins[3])
    t2=create_ITE(sel[0],ins[4],ins[5])
    t3=create_ITE(sel[0],ins[6],ins[7])
    t4=create_ITE(sel[0],ins[8],ins[9])
    t5=create_ITE(sel[0],ins[10],ins[11])
    t6=create_ITE(sel[0],ins[12],ins[13])
    t7=create_ITE(sel[0],ins[14],ins[15])

    y0=create_ITE(sel[1],t0,t1)
    y1=create_ITE(sel[1],t2,t3)
    y2=create_ITE(sel[1],t4,t5)
    y3=create_ITE(sel[1],t6,t7)

    z0=create_ITE(sel[2],y0,y1)
    z1=create_ITE(sel[2],y2,y3)

    return create_ITE(sel[3], z0, z1)
```

This is my old MUX I wrote for 16 inputs and 4-bit selector, but you’ve got the idea: this is 4-tier tree. It has 15 ITE gates or 15*4=60 clauses.

Now the question, is it possible to make it smaller? I’ve tried to use Mathematica. First I’ve built truth table for 4-bit selector:

```
...
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 0 1 1     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 0 1 1     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 0 0     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 0 0     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 0 1     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 0 1     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 1 0     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 1 0     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 1 1     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 0 1 1 1 1 1     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 0 0     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 0 0     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 0 1     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 0 1     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 1 0     0     0
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 1 0     1     1
1 1 1 1      1 1 1 1 1 1 0 1 0 1 1 0 0 0 1 1     0     0
...
```

First 4 bits is selector, then 16 bits of input. Then the possible output and the bit, indicating, if the output bit equals to one of the inputs.

Then I load this table to Mathematica and make CNF expression out of truth table:

```c
arr=Import["/home/dennis/P/Rubik/TT","Table"]
{{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,1},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,1},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,1,0},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,0,0},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,1,1},
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,1},
...2097135... ,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0,0,0},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0,1,1},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,1,0,0},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,1,1,1},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0,0},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,1,1},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0},
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1}}


TT=(Most[#]->Last[#])&/@arr
{{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0}->1,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1}->0,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0}->0,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1}->1,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0}->1,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,1}->0,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,0}->0,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,1}->1,
{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0}->1,
...2097135... ,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0,0}->0,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0,1}->1,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,1,0}->0,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,1,1}->1,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,0}->0,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0,1}->1,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0}->0,
{1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1}->1}


BooleanConvert[BooleanFunction[TT,{s3,s2,s1,s0, i15,i14,i13,i12,i11,i10,i9,i8,i7,i6,i5,i4,i3, i2, i1, i0,x}],"CNF
```

 `"]`

```
(!i0||s0||s1||s2||s3||x)&&(i0||s0||s1||s2||s3||!x)&&(!i1||!s0||s1||s2||s3||x)&&(i1||!s0||s1||s2||s3||!x)&&(!i10||s0||!s1||s2||!s3||x)&&
(i10||s0||!s1||s2||!s3||!x)&&(!i11||!s0||!s1||s2||!s3||x)&&(i11||!s0||!s1||s2||!s3||!x)&&(!i12||s0||s1||!s2||!s3||x)&&(i12||s0||s1||!s2||!s3||!x)&&
(!i13||!s0||s1||!s2||!s3||x)&&(i13||!s0||s1||!s2||!s3||!x)&&(!i14||s0||!s1||!s2||!s3||x)&&(i14||s0||!s1||!s2||!s3||!x)&&
(!i15||!s0||!s1||!s2||!s3||x)&&(i15||!s0||!s1||!s2||!s3||!x)&&(!i2||s0||!s1||s2||s3||x)&&(i2||s0||!s1||s2||s3||!x)&&(!i3||!s0||!s1||s2||s3||x)&&
(i3||!s0||!s1||s2||s3||!x)&&(!i4||s0||s1||!s2||s3||x)&&(i4||s0||s1||!s2||s3||!x)&&(!i5||!s0||s1||!s2||s3||x)&&(i5||!s0||s1||!s2||s3||!x)&&
(!i6||s0||!s1||!s2||s3||x)&&(i6||s0||!s1||!s2||s3||!x)&&(!i7||!s0||!s1||!s2||s3||x)&&(i7||!s0||!s1||!s2||s3||!x)&&(!i8||s0||s1||s2||!s3||x)&&
(i8||s0||s1||s2||!s3||!x)&&(!i9||!s0||s1||s2||!s3||x)&&(i9||!s0||s1||s2||!s3||!x)
```

Look closer to CNF expression:

```
(!i0|   |s0||s1||s2|| s3|| x)&&
( i0||  s0|| s1||s2|| s3||!x)&&
(!i1||! s0|| s1||s2|| s3|| x)&&
( i1||! s0|| s1||s2|| s3||!x)&&
(!i10|| s0||!s1||s2||!s3|| x)&&
( i10|| s0||!s1||s2||!s3||!x)&&
(!i11||!s0||!s1||s2||!s3|| x)&&
( i11||!s0||!s1||s2||!s3||!x)&&
...

(!i8|| s0||s1||s2||!s3|| x)&&
( i8|| s0||s1||s2||!s3||!x)&&
(!i9||!s0||s1||s2||!s3|| x)&&
( i9||!s0||s1||s2||!s3||!x)
```

It has simple structure and there are 32 clauses, against 60 in my previous attempt. Will it work faster? No, as my experience shows, it doesn’t speed up anything. Anyway, I used the latter idea to make MUX.

The following function makes pack of MUXes for each state, based on what I’ve got from Mathematica:

```python
def create_MUX(self, ins, sels):
    assert 2**len(sels)==len(ins)
    x=self.create_var()
    for sel in range(len(ins)): # 32 for 5-bit selector
        tmp=[self.neg_if((sel>>i)&1==1, sels[i]) for i inrange(len(sels))] # 5 for 5-bit selector

        self.add_clause([self.neg(ins[sel])] + tmp + [x])
        self.add_clause([ins[sel]] + tmp + [self.neg(x)])
    return x

def create_wide_MUX (self, ins, sels):
    out=[]
    for i in range(len(ins[0])):
        inputs=[x[i] for x in ins]
        out.append(self.create_MUX(inputs, sels))
    return out
```

Now the function that glues all together:

```python
# src=list of 18 facelets
def add_r(dst, src):
    global facelets, selectors, s
    t=s.create_var()
    s.fix(t,True)
    for state in range(STATES-1):
        src_vectors=[]
        for tmp in src:
            src_vectors.append(facelets[state][tmp])

        # padding: there are 18 used MUX inputs, so add 32-18=14 for padding
        for i in range(32-18):
            src_vectors.append([t,t,t])

        dst_vector=s.create_wide_MUX (src_vectors, selectors[state])
        s.fix_BV_EQ(dst_vector,facelets[state+1][dst])

...

    #      dst,  FCW  FH   FCCW UCW  UH   UCCW DCW  DH   DCCW RCW  RH   RCCW LCW  LH   LCCW BCW  BH   BCCW
    add_r("F1",["F3","F4","F2","R1","B1","L1","F1","F1","F1","F1","F1","F1","U1","B4","D1","F1","F1","F1"])
    add_r("F2",["F1","F3","F4","R2","B2","L2","F2","F2","F2","D2","B3","U2","F2","F2","F2","F2","F2","F2"])
    add_r("F3",["F4","F2","F1","F3","F3","F3","L3","B3","R3","F3","F3","F3","U3","B2","D3","F3","F3","F3"])
    add_r("F4",["F2","F1","F3","F4","F4","F4","L4","B4","R4","D4","B1","U4","F4","F4","F4","F4","F4","F4"])
    add_r("U1",["U1","U1","U1","U3","U4","U2","U1","U1","U1","U1","U1","U1","B4","D1","F1","R2","D4","L3"])
...
```

Now the full source code: <https://smt.st/current_tree/puzzles/rubik2/SAT/solver.py>. I tried to make it as concise as possible. It requires minisat to be installed.

And it works up to 11 turns, starting at 11, then decreasing number of turns. Here is an output for a state which can be solved with 4 turns:

```
set_state(0,
  {"F":"RYOG", "U":"YRGO", "D":"WRBO",
   "R":"GYWB", "L":"BYWG", "B":"BOWR"})

TURNS= 11
sat!
RCW
DH
BCW
UCW
UH
DCCW
FH
BH
BH
FH
UH

TURNS= 10
sat!
RCCW
UCCW
UCW
RCW
RCW
UH
FCW
UCCW
DCCW
DH

TURNS= 9
sat!
BCCW
LH
RH
BCW
RCW
RCCW
DCW
FH
LCW

TURNS= 8
sat!
RCW
UH
BCW
UCCW
LCW
LH
RCW
FCW

TURNS= 7
sat!
DCCW
DH
UH
UCW
BCW
UH
RCW

TURNS= 6
sat!
RCW
UCCW
DCCW
LCW
UH
DH

TURNS= 5
sat!
LCW
FCW
BCW
RH
LCCW

TURNS= 4
sat!
RCW
DCW
UCW
RCW

TURNS= 3
unsat!
```

Even on my relic Intel Atom 1.5GHz netbook it takes just 20s. You can find redundant turns in 11-turn solution, like double UH turns. Of course, two UH turns returns the cube to the previous state. So these ”annihilating turns” are added if the final solution can be shorter. Why the solver added it? There is no ”no operation” turn. And the solver is forced to fit into 11 turns. Hence, it do what it can to produce correct solution.

Now a hard example:

```
set_state(0,
  {"F":"RORW", "U":"BRBB", "D":"GOOR",
   "R":"WYGY", "L":"OWYW", "B":"BYGG"})

TURNS= 11
sat!
UCW
BCW
LCCW
BH
DCW
RH
DCCW
FCW
UH
LCW
RCW

TURNS= 10
sat!
RH
BCCW
LCCW
RH
BCCW
LH
BCW
DH
BCW
LCCW

...
```

( ≈ 5 minutes on my old Intel Xeon E3-1220 3.10GHz. ) I couldn’t find a pure ”11-turn state” which is ”unsat” for 10-turn, it seems, these are rare. According to <https://en.wikipedia.org/wiki/Pocket_Cube>, there are just 0.072% of these states. Like ”20-turn states” for `3*3*3` cube, which are also rare.

### 8.6.1 Several solutions

According to picosat (–all option to get all possible solutions), the 4-turn example we just saw has 2 solutions. Indeed, two consequent turns UCW and DCW can be interchanged, they do not conflict with each other.

### 8.6.2 Other (failed) ideas

Pocket cube (`2*2*2`) has no central facelets, so to solve it, you don’t need to stick each color to each face. Rather, you can define a constraint so that a colors on each face must be equal to each other. Somehow, this slows down drastically my both Z3 and SAT-based solvers.

Also, to prevent ”annihilating” turns, we can set a constraint so that each state cannot be equal to any of previous states, i.e., states cannot repeat. This also slows down my both solvers.

### 8.6.3 `3*3*3` cube

`3*3*3` cube requires much more turns (20), so I couldn’t solve it with my methods. I have success to solve maybe 10 or 11 turns. But some people do all 20 turns: [Jingchao Chen](https://arxiv.org/pdf/1105.1436.pdf).

However, you can use `3*3*3` cube to play, because it can act as `2*2*2` cube: just use corners and ignore edge and center cubes. Here is mine I used, you can see that corners are correctly solved:

![Figure 8.8](media/sat-smt-by-example-p271-276-142.jpg)
*Figure 8.8:* Solved Rubik’s cube as a pocket cube

### 8.6.4 Some discussion

<https://news.ycombinator.com/item?id=15214439>, <https://www.reddit.com/r/compsci/comments/6zb34i/solving_pocket_rubiks_cube_222_using_z3_and_sat/>, <https://www.reddit.com/r/Cubers/comments/6ze3ua/theory_dennis_yurichev_solving_pocket_rubiks_cube/>.

## 8.7 Rubik’s cube (`3*3*3`) and Z3 SMT-solver

As I wrote before, I couldn’t solve even `2*2*2` pocket cube with Z3 ([8.5](#section-8.5)), but I wanted to play with it further, and found that it’s still possible to solve one face instead of all 6.

I tried to model color of each facelet using integer sort (type), but now I can use bool: white facelet is True and all other non-white is False. I can encode state of Rubik’s cube like that: ”W” for white facelet, ”.” for other.

Now the process of solving is a matter of minutes on a decent computer, or faster.

```python
#!/usr/bin/env python

from z3 import *

FACES=6
FACELETS=9

def rotate_FCW(s):
    return [
        [ s[0][6], s[0][3], s[0][0], s[0][7], s[0][4], s[0][1], s[0][8], s[0][5], s[0][2], ],  # new F
        [ s[1][0], s[1][1], s[1][2], s[1][3], s[1][4], s[1][5], s[4][8], s[4][5], s[4][2], ],  # new U
        [ s[3][6], s[3][3], s[3][0], s[2][3], s[2][4], s[2][5], s[2][6], s[2][7], s[2][8], ],  # new D
        [ s[1][6], s[3][1], s[3][2], s[1][7], s[3][4], s[3][5], s[1][8], s[3][7], s[3][8], ],  # new R
        [ s[4][0], s[4][1], s[2][0], s[4][3], s[4][4], s[2][1], s[4][6], s[4][7], s[2][2], ],  # new L
        [ s[5][0], s[5][1], s[5][2], s[5][3], s[5][4], s[5][5], s[5][6], s[5][7], s[5][8], ] ] # new B

def rotate_FH(s):
    return [
        [ s[0][8], s[0][7], s[0][6], s[0][5], s[0][4], s[0][3], s[0][2], s[0][1], s[0][0], ],
        [ s[1][0], s[1][1], s[1][2], s[1][3], s[1][4], s[1][5], s[2][2], s[2][1], s[2][0], ],
        [ s[1][8], s[1][7], s[1][6], s[2][3], s[2][4], s[2][5], s[2][6], s[2][7], s[2][8], ],
        [ s[4][8], s[3][1], s[3][2], s[4][5], s[3][4], s[3][5], s[4][2], s[3][7], s[3][8], ],
        [ s[4][0], s[4][1], s[3][6], s[4][3], s[4][4], s[3][3], s[4][6], s[4][7], s[3][0], ],
        [ s[5][0], s[5][1], s[5][2], s[5][3], s[5][4], s[5][5], s[5][6], s[5][7], s[5][8], ] ]


...

def rotate(op, st, side, j):
    return If(op==0, rotate_FCW(st)[side][j],
        If(op==1, rotate_FCCW(st)[side][j],
        If(op==2, rotate_UCW(st)[side][j],
        If(op==3, rotate_UCCW(st)[side][j],
        If(op==4, rotate_DCW(st)[side][j],
        If(op==5, rotate_DCCW(st)[side][j],
        If(op==6, rotate_RCW(st)[side][j],
        If(op==7, rotate_RCCW(st)[side][j],
        If(op==8, rotate_LCW(st)[side][j],
        If(op==9, rotate_LCCW(st)[side][j],
        If(op==10, rotate_BCW(st)[side][j],
        If(op==11, rotate_BCCW(st)[side][j],
        If(op==12, rotate_FH(st)[side][j],
        If(op==13, rotate_UH(st)[side][j],
        If(op==14, rotate_DH(st)[side][j],
        If(op==15, rotate_RH(st)[side][j],
        If(op==16, rotate_LH(st)[side][j],
        If(op==17, rotate_BH(st)[side][j],
                rotate_BH(st)[side][j], # default
                ))))))))))))))))))

move_names=["FCW", "FCCW", "UCW", "UCCW", "DCW", "DCCW", "RCW", "RCCW", "LCW", "LCCW", "BCW", "BCCW", "FH", "UH", "DH", "RH", "LH", "BH"]

def colors_to_array_of_ints(s):
    rt=[]
    for c in s:
        if c=='W':
            rt.append(True)
        else:
            rt.append(False)
    return rt

def set_current_state (d):
    F=colors_to_array_of_ints(d["F"])
    U=colors_to_array_of_ints(d["U"])
    D=colors_to_array_of_ints(d["D"])
    R=colors_to_array_of_ints(d["R"])
    L=colors_to_array_of_ints(d["L"])
    B=colors_to_array_of_ints(d["B"])
    return F,U,D,R,L,B # return tuple

init_F, init_U, init_D, init_R, init_L, init_B=set_current_state({"F":"....W..W.", "U":"...W...W.", "D":".......W.", "R":"..W...W..", "L":"......W..", "B":"..W......"})

for STEPS in range(1, 20):
    print "trying %d steps" % STEPS

    s=Solver()
state=[[[Bool('state%d_%d_%d' % (n, side, i)) for i in range(FACELETS)] for side in range(FACES)] for n inrange(STEPS+1)]

op=[Int('op%d' % n) for n in range(STEPS+1)]

# initial state
for i in range(FACELETS):
    s.add(state[0][0][i]==init_F[i])
    s.add(state[0][1][i]==init_U[i])
    s.add(state[0][2][i]==init_D[i])
    s.add(state[0][3][i]==init_R[i])
    s.add(state[0][4][i]==init_L[i])
    s.add(state[0][5][i]==init_B[i])

# "must be" state for one (front/white) face
for j in range(FACELETS):
    s.add(state[STEPS][0][j]==True)

for n in range(STEPS):
    for side in range(FACES):
        for j in range(FACELETS):
            s.add(state[n+1][side][j]==rotate(op[n], state[n], side, j))

if s.check()==sat:
    print "sat"
    m=s.model()
    for n in range(STEPS):
        print move_names[int(str(m[op[n]]))]
    exit(0)
```

( The full source code: <https://smt.st/current_tree/puzzles/rubik3/one_face_SMT/rubik3_z3.py> )

```
trying 1 steps
trying 2 steps
trying 3 steps
trying 4 steps
trying 5 steps
trying 6 steps
trying 7 steps
trying 8 steps
sat
LCW
UCCW
BCW
LCW
RCCW
BCCW
UCW
LCCW
```

Now the fun statistics. Using random walk I collected 928 states and then I tried to solve one (white/front) face for each state.

```
  1 turns= 4
  5 turns= 5
 57 turns= 6
307 turns= 7
501 turns= 8
 56 turns= 9
  1 turns= 10
```

It seems that majority of all states can be solved for 7-8 half turns (half-turn is one of 18 turns we used here). But there is at least one state which must be solved with 10 half turns. Maybe 10 is a ”[god’s number](http://www.cube20.org/)” for one face, like 20 for all 6 faces?

## 8.8 Numberlink

### 8.8.1 Numberlink (AKA Flow Free) puzzle (Z3Py)

You probably saw Flow Free puzzle:

![Figure 8.9](media/sat-smt-by-example-p274-189-235.png)
*Figure 8.* 9

I’ll stick to Numberlink version of the puzzle. This is the example puzzle from Wikipedia:

![Figure 8.10](media/sat-smt-by-example-p274-415-229.png)
*Figure 8.* 10

This is solved: See also: <https://en.wikipedia.org/wiki/Numberlink>, <https://en.wikipedia.org/wiki/Flow_Free>.

![Figure 8.11](media/sat-smt-by-example-p275-121-229.png)
*Figure 8.* 11

The code:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from z3 import *

puzzle=["   4   ",
" 3  25 ",
"   31  ",
"   5   ",
"       ",
"  1    ",
"2   4  "]

width=len(puzzle[0])
height=len(puzzle)

# number for each cell:
cells=[[Int('cell_r%d_c%d' % (r,c)) for c in range(width)] for r in range(height)]

# connections between cells. L means the cell has connection with cell at left, etc:
L=[[Bool('L_r%d_c%d' % (r,c)) for c in range(width)] for r in range(height)]
R=[[Bool('R_r%d_c%d' % (r,c)) for c in range(width)] for r in range(height)]
U=[[Bool('U_r%d_c%d' % (r,c)) for c in range(width)] for r in range(height)]
D=[[Bool('D_r%d_c%d' % (r,c)) for c in range(width)] for r in range(height)]

s=Solver()

# U for a cell must be equal to D of the cell above, etc:
for r in range(height):
    for c in range(width):
        if r!=0:
            s.add(U[r][c]==D[r-1][c])
        if r!=height-1:
            s.add(D[r][c]==U[r+1][c])
        if c!=0:
            s.add(L[r][c]==R[r][c-1])
        if c!=width-1:
            s.add(R[r][c]==L[r][c+1])

# yes, I know, we have 4 bools for each cell at this point, and we can half this number,
# but anyway, for the sake of simplicity, this could be better.

for r in range(height):
    for c in range(width):
        t=puzzle[r][c]
        if t==' ':
            # puzzle has space, so degree=2, IOW, this cell must have 2 connections, no more, no less.
            # enumerate all possible L/R/U/D booleans. two of them must be True, others are False.
            t=[]
            t.append(And(L[r][c], R[r][c], Not(U[r][c]), Not(D[r][c])))
            t.append(And(L[r][c], Not(R[r][c]), U[r][c], Not(D[r][c])))
            t.append(And(L[r][c], Not(R[r][c]), Not(U[r][c]), D[r][c]))
            t.append(And(Not(L[r][c]), R[r][c], U[r][c], Not(D[r][c])))
            t.append(And(Not(L[r][c]), R[r][c], Not(U[r][c]), D[r][c]))
            t.append(And(Not(L[r][c]), Not(R[r][c]), U[r][c], D[r][c]))
            s.add(Or(*t))
        else:
            # puzzle has number, add it to cells[][] as a constraint:
            s.add(cells[r][c]==int(t))
            # cell has degree=1, IOW, this cell must have 1 connection, no more, no less
            # enumerate all possible ways:
            t=[]
            t.append(And(L[r][c], Not(R[r][c]), Not(U[r][c]), Not(D[r][c])))
            t.append(And(Not(L[r][c]), R[r][c], Not(U[r][c]), Not(D[r][c])))
            t.append(And(Not(L[r][c]), Not(R[r][c]), U[r][c], Not(D[r][c])))
            t.append(And(Not(L[r][c]), Not(R[r][c]), Not(U[r][c]), D[r][c]))
            s.add(Or(*t))

        # if L[][]==True, cell's number must be equal to the number of cell at left, etc:
        if c!=0:
            s.add(If(L[r][c], cells[r][c]==cells[r][c-1], True))
        if c!=width-1:
            s.add(If(R[r][c], cells[r][c]==cells[r][c+1], True))
        if r!=0:
            s.add(If(U[r][c], cells[r][c]==cells[r-1][c], True))
        if r!=height-1:
            s.add(If(D[r][c], cells[r][c]==cells[r+1][c], True))

# L/R/U/D at borders sometimes must be always False:
for r in range(height):
    s.add(L[r][0]==False)
    s.add(R[r][width-1]==False)

for c in range(width):
    s.add(U[0][c]==False)
    s.add(D[height-1][c]==False)

# print solution:

print (s.check())
m=s.model()

print ("")

for r in range(height):
    for c in range(width):
        print (m[cells[r][c]],end=' ')
    print ("")

print ("")

for r in range(height):
    for c in range(width):
        t=""
        t=t+("L" if str(m[L[r][c]])=="True" else " ")
        t=t+("R" if str(m[R[r][c]])=="True" else " ")
        t=t+("U" if str(m[U[r][c]])=="True" else " ")
        t=t+("D" if str(m[D[r][c]])=="True" else " ")
        print (t+"|",end=' ')
    print ("")

print ("")

for r in range(height):
    row=""
    for c in range(width):
        t=puzzle[r][c]
        if t==' ':
            tl=(True if str(m[L[r][c]])=="True" else False)
            tr=(True if str(m[R[r][c]])=="True" else False)
            tu=(True if str(m[U[r][c]])=="True" else False)
            td=(True if str(m[D[r][c]])=="True" else False)

            if tu and td:
                row=row+"┃"
            if tr and td:
                row=row+"┏"
            if tr and tu:
                row=row+"┗"
            if tl and td:
                row=row+"┓"
            if tl and tu:
                row=row+"┛"
            if tl and tr:
                row=row+"━"
        else:
            row=row+t
    print (row)
```

The solution:

```
sat

2 2 2 4 4 4 4
2 3 2 2 2 5 4
2 3 3 3 1 5 4
2 5 5 5 1 5 4
2 5 1 1 1 5 4
2 5 1 5 5 5 4
2 5 5 5 4 4 4
R D| LR  | L  D|  R  | LR  | LR  | L  D|
 UD|    D|  RU | LR  | L   |    D|   UD|
 UD|  RU | LR  | L   |    D|   UD|   UD|
 UD|  R D| LR  | L   |   UD|   UD|   UD|
 UD|   UD|  R D| LR  | L U |   UD|   UD|
 UD|   UD|   U |  R D| LR  | L U |   UD|
 U |  RU | LR  | L U |  R  | LR  | L U |
```

![Figure 8.12](media/sat-smt-by-example-p277-229-232.png)
*Figure 8.12:* The solution

### 8.8.2 Numberlink (AKA Flow Free) puzzle as a MaxSAT problem + toy PCB router

Let’s revisit my solution for Numberlink (AKA Flow Free) puzzle written for Z3Py.

What if holes in the puzzle exist? Can we make all paths as short as possible? I’ve rewritten the puzzle solver using my own SAT library and now I use [Open-WBO MaxSAT solver](http://sat.inesc-id.pt/open-wbo/), see the source code, which is almost the same: <https://smt.st/current_tree/puzzles/numberlink/MaxSAT/numberlink_WBO.py>.

But now we “maximize” number of empty cells:

![Figure 8.13](media/sat-smt-by-example-p278-121-249.png)
*Figure 8.* 13

This is a solution with shortest possible paths. Others are possible, but their sum wouldn’t be shorter. This is like toy PCB routing.

What if we comment the `s.fix_soft_always_true(cell_is_empty[r][c],`

1. line and set `maxsat=True`?

![Figure 8.14](media/sat-smt-by-example-p278-379-249.png)
*Figure 8.* 14

Lines 2 and 3 “roaming” chaotically, but the solution is correct, under given constraints.

The files: <https://smt.st/current_tree/puzzles/numberlink/MaxSAT>.

## 8.9 1959 AHSME Problems, Problem 19

From <http://artofproblemsolving.com/wiki/index.php?title=1959_AHSME_Problems>:

With the use of three different weights, namely 1 lb., 3 lb., and 9 lb., how many objects of different weights can be weighed, if the objects is to be weighed and the given weights may be placed in either pan of the scale? (A) 15 (B) 13 (C) 11 (D) 9 (E) 7

This is fun!

```python
from z3 import *

# 0 - weight absent, 1 - on left pan, 2 - on right pan:
w1, w3, w9, obj = Ints('w1 w3 w9 obj')

obj_w = Int('obj_w')

s=Solver()

s.add(And(w1>=0, w1<=2))
s.add(And(w3>=0, w3<=2))
s.add(And(w9>=0, w9<=2))

# object is always on left or right pan:
s.add(And(obj>=1, obj<=2))

# object must weight something:
s.add(obj_w>0)

left, right = Ints('left right')

# left pan is a sum of weights/object, if they are present on pan:
s.add(left  == If(w1==1, 1, 0) + If(w3==1, 3, 0) + If(w9==1, 9, 0) + If(obj==1, obj_w, 0))
# same for right pan:
s.add(right == If(w1==2, 1, 0) + If(w3==2, 3, 0) + If(w9==2, 9, 0) + If(obj==2, obj_w, 0))

# both pans must weight something:
s.add(left>0)
s.add(right>0)

# pans must have equal weights:
s.add(left==right)

# get all results:
results=[]
while True:
    if s.check() == sat:
        m = s.model()
        #print m
        print "left: ",
        print ("w1" if m[w1].as_long()==1 else "  "),
        print ("w3" if m[w3].as_long()==1 else "  "),
        print ("w9" if m[w9].as_long()==1 else "  "),
        print (("obj_w=%2d" % m[obj_w].as_long()) if m[obj].as_long()==1 else "        "),

        print "    | right: ",
        print ("w1" if m[w1].as_long()==2 else "  "),
        print ("w3" if m[w3].as_long()==2 else "  "),
        print ("w9" if m[w9].as_long()==2 else "  "),
        print (("obj_w=%2d" % m[obj_w].as_long()) if m[obj].as_long()==2 else "        "),
        print ""

        results.append(m)
        block = []
        for d in m:
            # skip internal variables, do not add them to blocking constraint:
            if str(d).startswith ("z3name"):
                 continue
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
        print "total results", len(results)
        break
```

*Listing 8.8:* Output

```
left:     w3                 | right:  w1       obj_w= 2
left:     w3    obj_w= 7     | right:  w1    w9
left:     w3 w9              | right:  w1       obj_w=11
left:     w3    obj_w= 6     | right:        w9
left:  w1 w3    obj_w= 5     | right:        w9
left:     w3 w9              | right:           obj_w=12
left:  w1 w3 w9              | right:           obj_w=13
left:  w1 w3                 | right:           obj_w= 4
left:     w3                 | right:           obj_w= 3
left:           obj_w= 4     | right:  w1 w3
left:           obj_w=13     | right:  w1 w3 w9
left:           obj_w= 3     | right:     w3
left:  w1       obj_w= 2     | right:     w3
left:  w1       obj_w=11     | right:     w3 w9
left:           obj_w=12     | right:     w3 w9
left:  w1                    | right:           obj_w= 1
left:        w9              | right:  w1       obj_w= 8
left:        w9              | right:           obj_w= 9
left:  w1    w9              | right:           obj_w=10
left:  w1    w9              | right:     w3    obj_w= 7
left:        w9              | right:  w1 w3    obj_w= 5
left:        w9              | right:     w3    obj_w= 6
left:           obj_w= 9     | right:        w9
left:           obj_w=10     | right:  w1    w9
left:           obj_w= 1     | right:  w1
left:  w1       obj_w= 8     | right:        w9
total results 26
```

There are 13 distinct `obj_w` values. So this is the answer.

By the way, an interesting problem I’ve found in the Simon Singh — Fermat’s Last Theorem (1997) book:

The *Arithmetica* which inspired Fermat was a Latin translation made by Claude Gaspar Bachet de Méziriac, reputedly the most learned man in all of France. As well as being a brilliant linguist, poet and classics scholar, Bachet had a passion for mathematical puzzles. His first publication was a compilation of puzzles entitled *Problemes plaisans et délectables qui se font par les nombres*, which included river-crossing problems, a liquid-pouring problem and several think-of-a-number tricks. One of the questions posed was a problem about weights:

What is the least number of weights that can be used on a set of scales to weigh any whole number of kilograms from 1 to 40

Bachet had a cunning solution which shows that it is possible to achieve this task with only four weights...

...

In order to weigh any whole number of kilograms from 1 to 40 most people will suggest that six weights are required: 1, 2, 4, 8, 16, 32 kg. In this way, all the weights can easily be achieved by placing the following combinations in one pan:

1 kg = 1, 2 kg = 2, 3 kg = 2 + 1, 4 kg = 4, 5 kg = 4 + 1, ...

40 kg = 32 + 8.

However, by placing weights in both pans, such that weights are also allowed to sit alongside the object being weighed, Bachet could complete the task with only four weights: 1, 3, 9, 27 kg. A weight placed in the same pan as the object being weighed effectively assumes a negative value. Thus, the weights can be achieved as follows:

1 kg = 1, 2 kg = 3 - 1, 3 kg = 3, 4 kg = 3 + 1, 5 kg = 9 - 3 - 1, ...

40 kg = 27 + 9 + 3 + 1.

## 8.10 Alphametics

According to Donald Knuth, the term “Alphametics” was coined by J. A. H. Hunter. This is a puzzle: what decimal digits in 0..9 range must be assigned to each letter, so the following equation will be true?

```
  SEND
+ MORE
 -----
 MONEY
```

So is easy for Z3:

```python
#!/usr/bin/env python3
from z3 import *

# SEND+MORE=MONEY

D, E, M, N, O, R, S, Y = Ints('D, E, M, N, O, R, S, Y')

s=Solver()

s.add(Distinct(D, E, M, N, O, R, S, Y))
s.add(And(D>=0, D<=9))
s.add(And(E>=0, E<=9))
s.add(And(M>=0, M<=9))
s.add(And(N>=0, N<=9))
s.add(And(O>=0, O<=9))
s.add(And(R>=0, R<=9))
s.add(And(S>=0, S<=9))
s.add(And(Y>=0, Y<=9))

s.add(1000*S+100*E+10*N+D + 1000*M+100*O+10*R+E ==10000*M+1000*O+100*N+10*E+Y)

print (s.check())
print (s.model())
```

Output:

```
sat
[E, = 5,
 S, = 9,
 M, = 1,
 N, = 6,
 D, = 7,
 R, = 8,
 O, = 0,
 Y = 2]
```

Another one, also from TAOCP volume IV (<http://www-cs-faculty.stanford.edu/~uno/fasc2b.ps.gz>):

```python
#!/usr/bin/env python3
from z3 import *

# VIOLIN+VIOLIN+VIOLA = TRIO+SONATA

A, I, L, N, O, R, S, T, V = Ints('A, I, L, N, O, R, S, T
```

 `, V'`)

```python
s=Solver()

s.add(Distinct(A, I, L, N, O, R, S, T, V))
s.add(And(A>=0, A<=9))
s.add(And(I>=0, I<=9))
s.add(And(L>=0, L<=9))
s.add(And(N>=0, N<=9))
s.add(And(O>=0, O<=9))
s.add(And(R>=0, R<=9))
s.add(And(S>=0, S<=9))
s.add(And(T>=0, T<=9))
s.add(And(V>=0, V<=9))
VIOLIN, VIOLA, SONATA, TRIO = Ints('VIOLIN, VIOLA, SONATA, TRIO')

s.add(VIOLIN==100000*V+10000*I+1000*O+100*L+10*I+N)
s.add(VIOLA==10000*V+1000*I+100*O+10*L+A)
s.add(SONATA==100000*S+10000*O+1000*N+100*A+10*T+A)
s.add(TRIO==1000*T+100*R+10*I+O)

s.add(VIOLIN+VIOLIN+VIOLA == TRIO+SONATA)

print (s.check())
print (s.model())

sat
[L, = 6,
 S, = 7,
 N, = 2,
 T, = 1,
 I, = 5,
 V = 3,
 A, = 8,
 R, = 9,
 O, = 4,
 TRIO = 1954,
 SONATA, = 742818,
 VIOLA, = 35468,
 VIOLIN, = 354652]
```

This puzzle I’ve found in pySMT examples^9:

```python
#!/usr/bin/env python3
from z3 import *

# H+E+L+L+O = W+O+R+L+D = 25

H, E, L, O, W, R, D = Ints ('H E L O W R D')

s=Solver()

s.add(Distinct(H, E, L, O, W, R, D))
s.add(And(H>=1, H<=9))
s.add(And(E>=1, E<=9))
s.add(And(L>=1, L<=9))
s.add(And(O>=1, O<=9))
s.add(And(W>=1, W<=9))
s.add(And(R>=1, R<=9))
s.add(And(D>=1, D<=9))

s.add(H+E+L+L+O == 25)
```

^9<http://pysmt.readthedocs.io/en/latest/getting_started.html>

```python
s.add(W+O+R+L+D == 25)

print (s.check())
print (s.model())

sat
[D = 5, R = 4, O = 3, E = 8, L = 6, W = 7, H = 2]
```

This is an exercise Q209 from the [Companion to the Papers of Donald Knuth]^10.

```
 KNIFE
  FORK
 SPOON
  SOUP
------
SUPPER
```

I’ve added a helper function (list_to_expr()) to make things simpler:

```python
#!/usr/bin/env python3
from z3 import *

# KNIFE+FORK+SPOON+SOUP = SUPPER

E, F, I, K, N, O, P, R, S, U = Ints('E F I K N O P R S U')

s=Solver()

s.add(Distinct(E, F, I, K, N, O, P, R, S, U))
s.add(And(E>=0, E<=9))
s.add(And(F>=0, F<=9))
s.add(And(I>=0, I<=9))
s.add(And(K>=0, K<=9))
s.add(And(N>=0, N<=9))
s.add(And(O>=0, O<=9))
s.add(And(P>=0, P<=9))
s.add(And(R>=0, R<=9))
s.add(And(S>=0, S<=9))
s.add(And(U>=0, U<=9))

#s.add(S!=0)

KNIFE, FORK, SPOON, SOUP, SUPPER = Ints('KNIFE FORK SPOON SOUPSUPPER')

# construct expression in form like:
# 10000000*L+1000000*U+100000*N+10000*C+1000*H+100*E+10*O+N
def list_to_expr(lst):
    coeff=1
    _sum=0
    for var in lst[::-1]:
```

^10<http://www-cs-faculty.stanford.edu/~knuth/cp.html>

```python
        _sum=_sum+var*coeff
        coeff=coeff*10
    return _sum

s.add(KNIFE==list_to_expr([K,N,I,F,E]))
s.add(FORK==list_to_expr([F,O,R,K]))
s.add(SPOON==list_to_expr([S,P,O,O,N]))
s.add(SOUP==list_to_expr([S,O,U,P]))
s.add(SUPPER==list_to_expr([S,U,P,P,E,R]))

s.add(KNIFE+FORK+SPOON+SOUP == SUPPER)

print (s.check())
print (s.model())


sat
[K = 7,
 N = 4,
 R = 9,
 I = 1,
 E = 6,
 S = 0,
 O = 3,
 F = 5,
 U = 8,
 P = 2,
 SUPPER = 82269,
 SOUP = 382,
 SPOON = 2334,
 FORK = 5397,
 KNIFE = 74156]
```

S is zero, so SUPPER value is starting with leading (removed) zero. Let’s say, we don’t like it. Add this to resolve it:

```
s.add(S!=0)

sat
[K = 8,
 N = 4,
 R = 3,
 I = 7,
 E = 6,
 S = 1,
 O = 9,
 F = 2,
 U = 0,
 P = 5,
 SUPPER = 105563,
 SOUP = 1905,
 SPOON = 15994,
FORK = 2938,
KNIFE = 84726]
```

... but. How hard it is just to bruteforce? Not so hard: 10! = 3628800 possible ways to assign 10 digits to 10 characters.

See also: [Cryptarithmetic Puzzle Solver](https://tamura70.gitlab.io/web-puzzle/cryptarithm/).

### 8.10.1 The files

<https://smt.st/current_tree/puzzles/alphametics>.

## 8.11 2015 AIME II Problems/Problem 12

[Source](http://artofproblemsolving.com/wiki/index.php?title=2015_AIME_II_Problems/Problem_12):

There are 2^10 = 1024 possible 10-letter strings in which each letter is either an A or a B. Find the number of such strings that do not have more than 3 adjacent letters that are identical.

We just find all 10-bit numbers, which don’t have 4-bit runs of zeros or ones:

```python
from z3 import *

a = BitVec('a', 10)

s=Solver()

for i in range(10-4+1):
    s.add(((a>>i)&15)!=0)
    s.add(((a>>i)&15)!=15)

results=[]
while True:
    if s.check() == sat:
        m = s.model()
        print "0x%x" % m[a].as_long()

        results.append(m)
        block = []
        for d in m:
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
        print "total results", len(results)
        break
```

It’s 548.

## 8.12 Fred puzzle

Found this:

Three fellows accused of stealing CDs make the following statements:

1. Ed: “Fred did it, and Ted is innocent.” (2) Fred: “If Ed is guilty,

then so is Ted.” (3) Ted: “I’m innocent, but at least one of the others is guilty.”

If the innocent told the truth and the guilty lied, who is guilty? (Remember that false statements imply anything).

I think Ed and Ted are innocent and Fred is guilty. Is it in contradiction with statement 2.

What do you say?

( [source](https://math.stackexchange.com/questions/15199/implication-of-three-statements) ) And how to convert this into logic statements:

Let us write the following propositions:

Fg means Fred is guilty, and Fi means Fred is innocent, Tg and Ti for Ted and Eg and Ei for Ed.

1. Ed says: Fg ∧ Ti 2. Fred says: Eg → Tg 3. Ted says: Ti ∧ (Fg ∨

Eg) We know that the guilty is lying and the innocent tells the truth. ...

This is how I can implement it using Z3Py:

```python
#!/usr/bin/env python3

from z3 import *

fg, fi, tg, ti, eg, ei = Bools('fg fi tg ti eg ei')

s=Solver()

s.add(fg!=fi)
s.add(tg!=ti)
s.add(eg!=ei)

s.add(ei==And(fg, ti))

s.add(fi==Implies(eg, tg))
#s.add(fi==Or(Not(eg), tg)) # Or(-x, y) is the same asImplies
s.add(ti==And(ti, Or(fg, eg)))

print (s.check())
print (s.model())
```

The result:

```
sat
[fg = False,
 ti = False,
 tg = True,
 eg = True,
 ei = False,
 fi = True]
```

(Fred is innocent, others are guilty.) (`Implies` can be replaced with `Or(Not(x), y)`.) Now in SMT-LIB v2 form:

```lisp
; tested with Z3 and MK85:

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun fg () Bool)
(declare-fun fi () Bool)
(declare-fun tg () Bool)
(declare-fun ti () Bool)
(declare-fun eg () Bool)
(declare-fun ei () Bool)

(assert (not (= fg fi)))
(assert (not (= tg ti)))
(assert (not (= eg ei)))

(assert (= ei (and fg ti)))

; Or(-x, y) is the same as Implies
(assert (= fi (or (not eg) tg)))

(assert (= ti (and ti (or fg eg))))

(check-sat)
(get-model)
```

Again, it’s small enough to be solved by MK85:

```lisp
$ MK85 --dump-internal-variables fred.smt2
sat
(model
    (define-fun always_false () Bool false) ; var_no=1
    (define-fun always_true () Bool true) ; var_no=2
    (define-fun fg () Bool false) ; var_no=3
    (define-fun fi () Bool true) ; var_no=4
    (define-fun tg () Bool true) ; var_no=5
    (define-fun ti () Bool false) ; var_no=6
    (define-fun eg () Bool true) ; var_no=7
    (define-fun ei () Bool false) ; var_no=8
    (define-fun internal!1 () Bool true) ; var_no=9
    (define-fun internal!2 () Bool false) ; var_no=10
    (define-fun internal!3 () Bool true) ; var_no=11
    (define-fun internal!4 () Bool true) ; var_no=12
    (define-fun internal!5 () Bool false) ; var_no=13
    (define-fun internal!6 () Bool true) ; var_no=14
    (define-fun internal!7 () Bool true) ; var_no=15
    (define-fun internal!8 () Bool false) ; var_no=16
    (define-fun internal!9 () Bool true) ; var_no=17
    (define-fun internal!10 () Bool false) ; var_no=18
    (define-fun internal!11 () Bool false) ; var_no=19
    (define-fun internal!12 () Bool true) ; var_no=20
    (define-fun internal!13 () Bool false) ; var_no=21
    (define-fun internal!14 () Bool true) ; var_no=22
    (define-fun internal!15 () Bool false) ; var_no=23
    (define-fun internal!16 () Bool true) ; var_no=24
    (define-fun internal!17 () Bool true) ; var_no=25
    (define-fun internal!18 () Bool false) ; var_no=26
    (define-fun internal!19 () Bool false) ; var_no=27
    (define-fun internal!20 () Bool true) ; var_no=28
)
```

What is in the CNF file generated by MK85?

```
p cnf 28 64
-1 0
2 0
c generate_EQ id1=fg, id2=fi, var1=3, var2=4
c generate_XOR id1=fg id2=fi var1=3 var2=4 out id=internal!1 out var=9
-3 -4 -9 0
3 4 -9 0
3 -4 9 0
-3 4 9 0
c generate_NOT id=internal!1 var=9, out id=internal!2 out var=10
-10 -9 0
10 9 0
c generate_NOT id=internal!2 var=10, out id=internal!3 out var=11
-11 -10 0
11 10 0
c create_assert() id=internal!3 var=11
11 0
c generate_EQ id1=tg, id2=ti, var1=5, var2=6
c generate_XOR id1=tg id2=ti var1=5 var2=6 out id=internal!4 out var=12
-5 -6 -12 0
5 6 -12 0
5 -6 12 0
-5 6 12 0
c generate_NOT id=internal!4 var=12, out id=internal!5 out var=13
-13 -12 0
13 12 0
c generate_NOT id=internal!5 var=13, out id=internal!6 out var=14
-14 -13 0
14 13 0
c create_assert() id=internal!6 var=14
14 0
c generate_EQ id1=eg, id2=ei, var1=7, var2=8
c generate_XOR id1=eg id2=ei var1=7 var2=8 out id=internal!7 out var=15
-7 -8 -15 0
7 8 -15 0
7 -8 15 0
-7 8 15 0
c generate_NOT id=internal!7 var=15, out id=internal!8 out var=16
-16 -15 0
16 15 0
c generate_NOT id=internal!8 var=16, out id=internal!9 out var=17
-17 -16 0
17 16 0
c create_assert() id=internal!9 var=17
17 0
c generate_AND id1=fg id2=ti var1=3 var2=6 out id=internal!10 out var=18
-3 -6 18 0
3 -18 0
6 -18 0
c generate_EQ id1=ei, id2=internal!10, var1=8, var2=18
c generate_XOR id1=ei id2=internal!10 var1=8 var2=18 out id=internal!11 out var=19
-8 -18 -19 0
8 18 -19 0
8 -18 19 0
-8 18 19 0
c generate_NOT id=internal!11 var=19, out id=internal!12 out var=20
-20 -19 0
20 19 0
c create_assert() id=internal!12 var=20
20 0
c generate_NOT id=eg var=7, out id=internal!13 out var=21
-21 -7 0
21 7 0
c generate_OR id1=internal!13 id2=tg var1=21 var2=5 out id=internal!14 out var=22
21 5 -22 0
-21 22 0
-5 22 0
c generate_EQ id1=fi, id2=internal!14, var1=4, var2=22
c generate_XOR id1=fi id2=internal!14 var1=4 var2=22 out id=internal!15 out var=23
-4 -22 -23 0
4 22 -23 0
4 -22 23 0
-4 22 23 0
c generate_NOT id=internal!15 var=23, out id=internal!16 out var=24
-24 -23 0
24 23 0
c create_assert() id=internal!16 var=24
24 0
c generate_OR id1=fg id2=eg var1=3 var2=7 out id=internal!17 out var=25
3 7 -25 0
-3 25 0
-7 25 0
c generate_AND id1=ti id2=internal!17 var1=6 var2=25 out id=internal!18 out var=26
-6 -25 26 0
6 -26 0
25 -26 0
c generate_EQ id1=ti, id2=internal!18, var1=6, var2=26
c generate_XOR id1=ti id2=internal!18 var1=6 var2=26 out id=internal!19 out var=27
-6 -26 -27 0
6 26 -27 0
6 -26 27 0
-6 26 27 0
c generate_NOT id=internal!19 var=27, out id=internal!20 out var=28
-28 -27 0
28 27 0
c create_assert() id=internal!20 var=28
28 0
```

Let’s filter out comments:

```
c generate_EQ id1=fg, id2=fi, var1=3, var2=4
c generate_XOR id1=fg id2=fi var1=3 var2=4 out id=internal!1 out var=9
c generate_NOT id=internal!1 var=9, out id=internal!2 out var=10
c generate_NOT id=internal!2 var=10, out id=internal!3 out var=11
c create_assert() id=internal!3 var=11
c generate_EQ id1=tg, id2=ti, var1=5, var2=6
c generate_XOR id1=tg id2=ti var1=5 var2=6 out id=internal!4 out var=12
c generate_NOT id=internal!4 var=12, out id=internal!5 out var=13
c generate_NOT id=internal!5 var=13, out id=internal!6 out var=14
c create_assert() id=internal!6 var=14
c generate_EQ id1=eg, id2=ei, var1=7, var2=8
c generate_XOR id1=eg id2=ei var1=7 var2=8 out id=internal!7 out var=15
c generate_NOT id=internal!7 var=15, out id=internal!8 out var=16
c generate_NOT id=internal!8 var=16, out id=internal!9 out var=17
c create_assert() id=internal!9 var=17
c generate_AND id1=fg id2=ti var1=3 var2=6 out id=internal!10 out var=18
c generate_EQ id1=ei, id2=internal!10, var1=8, var2=18
c generate_XOR id1=ei id2=internal!10 var1=8 var2=18 out id=internal!11 out var=19
c generate_NOT id=internal!11 var=19, out id=internal!12 out var=20
c create_assert() id=internal!12 var=20
c generate_NOT id=eg var=7, out id=internal!13 out var=21
c generate_OR id1=internal!13 id2=tg var1=21 var2=5 out id=internal!14 out var=22
c generate_EQ id1=fi, id2=internal!14, var1=4, var2=22
c generate_XOR id1=fi id2=internal!14 var1=4 var2=22 out id=internal!15 out var=23
c generate_NOT id=internal!15 var=23, out id=internal!16 out var=24
c create_assert() id=internal!16 var=24
c generate_OR id1=fg id2=eg var1=3 var2=7 out id=internal!17 out var=25
c generate_AND id1=ti id2=internal!17 var1=6 var2=25 out id=internal!18 out var=26
c generate_EQ id1=ti, id2=internal!18, var1=6, var2=26
c generate_XOR id1=ti id2=internal!18 var1=6 var2=26 out id=internal!19 out var=27
c generate_NOT id=internal!19 var=27, out id=internal!20 out var=28
c create_assert() id=internal!20 var=28
```

Again, this instance is small enough to be solved by small backtracking SAT-solver:

```console
$ python SAT_backtrack.py tmp.cnf
SAT
-1 2 -3 4 5 -6 7 -8 9 -10 11 12 -13 14 15 -16 17
-18 -19 20 -21 22 -23 24 25 -26 -27 28 0
UNSAT
solutions= 1
```

See also: solving *Fred puzzle* using regex matcher: [22.2](023%20Everything%20else.md#section-22.2).

## 8.13 Multiple choice logic puzzle

The source of this puzzle is probably Ross Honsberger’s “More Mathematical Morsels (Dolciani Mathematical Expositions)” book:

```
A certain question has the following possible answers.

    a. All of the below
    b. None of the below
    c. All of the above
    d. One of the above
    e. None of the above
    f. None of the above

Which answer is correct?
```

Cited from: <https://www.johndcook.com/blog/2015/07/06/multiple-choice/>. This problem can be easily represented as a system of boolean equations. Let’s try to solve it using Z3. Each bool represents if the specific sentence is true.

```python
#!/usr/bin/env python3

from z3 import *

a, b, c, d, e, f = Bools('a b c d e f')

s=Solver()

s.add(a==And(b,c,d,e,f))
s.add(b==And(Not(c),Not(d),Not(e),Not(f)))
s.add(c==And(a,b))
s.add(d==Or(And(a,Not(b),Not(c)), And(Not(a),b,Not(c)), And(Not(a),Not(b),c)))
s.add(e==And(Not(a),Not(b),Not(c),Not(d)))
s.add(f==And(Not(a),Not(b),Not(c),Not(d), Not(e)))

print (s.check())
print (s.model())
```

The answer:

```
sat
[f = False,
 b = False,
 a = False,
 c = False,
 d = False,
 e = True]
```

I can also rewrite this in SMT-LIB v2 form:

```lisp
; tested with Z3 and MK85

(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun a () Bool)
(declare-fun b () Bool)
(declare-fun c () Bool)
(declare-fun d () Bool)
(declare-fun e () Bool)
(declare-fun f () Bool)

(assert (= a (and b c d e f)))
(assert (= b (and (not c) (not d) (not e) (not f))))
(assert (= c (and a b)))
(assert (= d (or
    (and a (not b) (not c))
    (and (not a) b (not c))
    (and (not a) (not b) c)
    )))
(assert (= e (and (not a) (not b) (not c) (not d))))
(assert (= f (and (not a) (not b) (not c) (not d) (not e
```

 `)`)))

```lisp
(check-sat)
(get-model)
```

The problem is easy enough to be solved using MK85:

```lisp
sat
(model
    (define-fun a () Bool false)
    (define-fun b () Bool false)
    (define-fun c () Bool false)
    (define-fun d () Bool false)
    (define-fun e () Bool true)
    (define-fun f () Bool false)
)
```

Now let’s have fun and see how my toy SMT solver tackles this example. What internal variables it creates?

```lisp
$ ./MK85 --dump-internal-variables mc.smt2

sat
(model
    (define-fun always_false () Bool false) ; var_no=1
    (define-fun always_true () Bool true) ; var_no=2
    (define-fun a () Bool false) ; var_no=3
    (define-fun b () Bool false) ; var_no=4
    (define-fun c () Bool false) ; var_no=5
    (define-fun d () Bool false) ; var_no=6
    (define-fun e () Bool true) ; var_no=7
    (define-fun f () Bool false) ; var_no=8
    (define-fun internal!1 () Bool false) ; var_no=9
    (define-fun internal!2 () Bool false) ; var_no=10
    (define-fun internal!3 () Bool false) ; var_no=11
    (define-fun internal!4 () Bool false) ; var_no=12
    (define-fun internal!5 () Bool false) ; var_no=13
    (define-fun internal!6 () Bool true) ; var_no=14
    (define-fun internal!7 () Bool true) ; var_no=15
    (define-fun internal!8 () Bool true) ; var_no=16
    (define-fun internal!9 () Bool true) ; var_no=17
    (define-fun internal!10 () Bool false) ; var_no=18
    (define-fun internal!11 () Bool false) ; var_no=19
    (define-fun internal!12 () Bool true) ; var_no=20
    (define-fun internal!13 () Bool false) ; var_no=21
    (define-fun internal!14 () Bool false) ; var_no=22
    (define-fun internal!15 () Bool true) ; var_no=23
    (define-fun internal!16 () Bool false) ; var_no=24
    (define-fun internal!17 () Bool false) ; var_no=25
    (define-fun internal!18 () Bool true) ; var_no=26
    (define-fun internal!19 () Bool true) ; var_no=27
    (define-fun internal!20 () Bool false) ; var_no=28
    (define-fun internal!21 () Bool true) ; var_no=29
    (define-fun internal!22 () Bool false) ; var_no=30
    (define-fun internal!23 () Bool true) ; var_no=31
    (define-fun internal!24 () Bool false) ; var_no=32
    (define-fun internal!25 () Bool true) ; var_no=33
    (define-fun internal!26 () Bool false) ; var_no=34
    (define-fun internal!27 () Bool false) ; var_no=35
    (define-fun internal!28 () Bool true) ; var_no=36
    (define-fun internal!29 () Bool true) ; var_no=37
    (define-fun internal!30 () Bool true) ; var_no=38
    (define-fun internal!31 () Bool false) ; var_no=39
    (define-fun internal!32 () Bool false) ; var_no=40
    (define-fun internal!33 () Bool false) ; var_no=41
    (define-fun internal!34 () Bool true) ; var_no=42
    (define-fun internal!35 () Bool true) ; var_no=43
    (define-fun internal!36 () Bool true) ; var_no=44
    (define-fun internal!37 () Bool true) ; var_no=45
    (define-fun internal!38 () Bool true) ; var_no=46
    (define-fun internal!39 () Bool true) ; var_no=47
    (define-fun internal!40 () Bool true) ; var_no=48
    (define-fun internal!41 () Bool true) ; var_no=49
    (define-fun internal!42 () Bool false) ; var_no=50
    (define-fun internal!43 () Bool true) ; var_no=51
    (define-fun internal!44 () Bool true) ; var_no=52
    (define-fun internal!45 () Bool true) ; var_no=53
    (define-fun internal!46 () Bool true) ; var_no=54
    (define-fun internal!47 () Bool true) ; var_no=55
    (define-fun internal!48 () Bool true) ; var_no=56
    (define-fun internal!49 () Bool true) ; var_no=57
    (define-fun internal!50 () Bool true) ; var_no=58
    (define-fun internal!51 () Bool false) ; var_no=59
    (define-fun internal!52 () Bool false) ; var_no=60
    (define-fun internal!53 () Bool false) ; var_no=61
    (define-fun internal!54 () Bool true) ; var_no=62
)
```

What is in resulting CNF file to be fed into the external picosat SAT-solver? <https://smt.st/current_tree/puzzles/alphametics/puzzles/MC/tmp.cnf>

Here are comments (starting with “c ” prefix), and my SMT-solver indicate, how each low-level logical gate is added, its inputs (variable IDs and numbers) and outputs.

Let’s filter comments:

<https://smt.st/current_tree/puzzles/alphametics/puzzles/MC/tmp.cnf.comments>

Now you can juxtapose list of internal variables and comments in CNF file. For example, equality gate is generated as NOT(XOR(a,b)).

create_assert() function fixes a bool variable to be always True.

Other (internal) variables are added by SMT solver as “joints” to connect logic gates with each other.

Hence, my SMT solver constructing a digital circuit based on the input SMT file. Logic gates are then converted into CNF form using Tseitin transformations. The task of SAT solver is then to find such an assignment, for which CNF expression would be true. In other words, its task is to find such inputs/outputs for which this “virtual” digital circuit would work without contradictions.

The SAT instance is also small enough to be solved using my simplest backtracking SAT solver written:

```console
$ ./SAT_backtrack.py tmp.cnf

SAT
-1 2 -3 -4 -5 -6 7 -8 -9 -10 -11 -12 -13 14 15 16 17
-18 -19 20 -21 -22 23 -24 -25 26 27 -28 29 -30 31 -32
33 -34 -35 36 37 38 -39 -40 -41 42 43 44 45 46 47 48
49 -50 51 52 53 54 55 56 57 58 -59 -60 -61 62 0
UNSAT
solutions= 1
```

You can juxtapose variables from solver’s result and variable numbers from MK85 listing. Therefore, MK85 + my small SAT solver is standalone program under 3000 SLOC, which still can solve such (simple enough) system of boolean equations, without external aid like minisat/picosat.

Among [comments](https://www.johndcook.com/blog/2015/07/06/multiple-choice/) at the John D. Cook’s blog, there is also a solution by Aaron Meurer, using SymPy, which also has SAT-solver inside:

```
7 July 2015 at 01:34

Decided to run this through ’SymPys SAT solver.

In [1]: var‘(a b c d e ’f)
Out[1]: (a, b, c, d, e, f)

In [2]: facts = [
Equivalent(a, (b & c & d & e & f)),
Equivalent(b, (∼c & ∼d & ∼e & ∼f)),
Equivalent(c, a & b),
Equivalent(d, ((a & ∼b & ∼c) | (∼a & b & ∼c) | (∼a & ∼b & c))),
Equivalent(e, (∼a & ∼b & ∼c & ∼d)),
```

`Equivalent(f, (`∼`a &` ∼`b &` ∼`c &` ∼`d &` ∼`e)),`

```
]

In [3]: list(satisfiable(And(*facts), all_models=True))
Out[3]: [{e: True, c: False, b: False, a: False, f: False, d: False}]

So it seems e is the only answer, assuming I got the facts correct. And it is
important to use Equivalent (a bidirectional implication) rather than just
Implies. If you only use -> (which I guess would mean that an answer not being
chosen ’doesnt necessarily mean that it ’isnt true), then ‘’none, b, and f are
also “”solutions.

Also, if I replace the d fact with Equivalent(d, a | b | c), the result is the
same. So it seems that the interpretation of “”one both in terms of choice d
and in terms of how many choices there are is irrelevant.

Thanks for the fun problem. I hope others took the time to solve this in their
head before reading the comments.
```

## 8.14 Art of problem solving: Mock AIME 2 2006-2007 Problems/Problem 8

[Source](http://artofproblemsolving.com/wiki/index.php?title=Mock_AIME_2_2006-2007_Problems/Problem_8):

The positive integers x1,x2,...,x7 satisfy x6 = 144 and xn+3 = xn+2(xn+1 + xn) for n = 1, 2, 3, 4. Find the last three digits of x7.

This is it:

```python
from z3 import *

s=Solver()

x1, x2, x3, x4, x5, x6, x7=Ints('x1 x2 x3 x4 x5 x6 x7')

s.add(x1>=0)
s.add(x2>=0)
s.add(x3>=0)
s.add(x4>=0)
s.add(x5>=0)
s.add(x6>=0)
s.add(x7>=0)

s.add(x6==144)

s.add(x4==x3*(x2+x1))
s.add(x5==x4*(x3+x2))
s.add(x6==x5*(x4+x3))
s.add(x7==x6*(x5+x4))

# get all results:

results=[]
while True:
    if s.check() == sat:
        m = s.model()
        print m

        results.append(m)
        block = []
        for d in m:
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
        print "total results", len(results)
        break
```

Two solutions possible, but in both x7 is ending by 456:

```
[x2 = 1,
 x3 = 1,
 x1 = 7,
 x4 = 8,
 x5 = 16,
 x7 = 3456,
 x6 = 144]
[x3 = 2,
 x2 = 1,
 x1 = 2,
 x6 = 144,
 x4 = 6,
 x5 = 18,
 x7 = 3456]
total results 2
```

## 8.15 2012 AIME I Problems/Problem 1

[Source](http://artofproblemsolving.com/wiki/index.php?title=2012_AIME_I_Problems/Problem_1).

Find the number of positive integers with three not necessarily distinct digits, abc, with a ≠ 0 and c ≠ 0 such that both abc and cba are multiples of 4.

```python
from z3 import *

a, b, c = Ints('a b c')

s=Solver()

s.add(a>0)
s.add(b>=0)
s.add(c>0)

s.add(a<=9)
s.add(b<=9)
s.add(c<=9)

s.add((a*100 + b*10 + c) % 4 == 0)
s.add((c*100 + b*10 + a) % 4 == 0)

results=[]
while True:
    if s.check() == sat:
        m = s.model()
        print m

        results.append(m)
        block = []
        for d in m:
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
print "total results", len(results)
break
```

Let’s see:

```
[c = 4, b = 0, a = 4]
[b = 1, c = 2, a = 2]
[b = 6, c = 4, a = 4]
[b = 4, c = 4, a = 4]
[b = 2, c = 4, a = 4]
[b = 4, c = 4, a = 8]
[b = 8, c = 4, a = 4]
[b = 6, c = 4, a = 8]
[b = 8, c = 4, a = 8]
[b = 0, c = 4, a = 8]
[b = 2, c = 4, a = 8]
[b = 8, c = 8, a = 8]
[b = 9, c = 6, a = 6]
[b = 2, c = 8, a = 8]
[b = 2, c = 8, a = 4]
[b = 4, c = 8, a = 4]
[b = 4, c = 8, a = 8]
[b = 8, c = 8, a = 4]
[b = 6, c = 8, a = 4]
[b = 6, c = 8, a = 8]
[b = 0, c = 8, a = 4]
[b = 0, c = 8, a = 8]
[b = 7, c = 6, a = 6]
[b = 7, c = 2, a = 6]
[b = 7, c = 6, a = 2]
[b = 7, c = 2, a = 2]
[b = 9, c = 2, a = 6]
[b = 9, c = 2, a = 2]
[b = 9, c = 6, a = 2]
[b = 5, c = 6, a = 2]
[b = 1, c = 6, a = 2]
[b = 3, c = 6, a = 2]
[b = 5, c = 2, a = 2]
[b = 3, c = 2, a = 2]
[b = 5, c = 6, a = 6]
[b = 5, c = 2, a = 6]
[b = 3, c = 2, a = 6]
[b = 1, c = 2, a = 6]
[b = 1, c = 6, a = 6]
[b = 3, c = 6, a = 6]
total results 40
```

My toy-level SMT-solver MK85 can enumerate all solutions as well:

```lisp
(set-logic QF_BV)
(set-info :smt-lib-version 2.0)
(declare-fun a () (_ BitVec 8))
(declare-fun b () (_ BitVec 8))
(declare-fun c () (_ BitVec 8))

(assert (bvugt a #x00))
(assert (bvuge b #x00))
(assert (bvugt c #x00))

(assert (bvule a #x09))
(assert (bvule b #x09))
(assert (bvule c #x09))

; slower:
;(assert (= (bvurem (bvadd (bvmul a (_ bv100 8))
(bvmul b (_ bv00 8)) c) #x04) #x00))
;(assert (= (bvurem (bvadd (bvmul c (_ bv100 8))
(bvmul b (_ bv00 8)) a) #x04) #x00))

; faster:
(assert (= (bvand (bvadd (bvmul a (_ bv100 8))
(bvmul b (_ bv00 8)) c) #x03) #x00))
(assert (= (bvand (bvadd (bvmul c (_ bv100 8))
(bvmul b (_ bv00 8)) a) #x03) #x00))

;(check-sat)
;(get-model)
(get-all-models)
;(count-models)
```

Faster version doesn’t find remainder, it just isolates two last bits.

## 8.16 Recreational math, calculator’s keypad and divisibility

I’ve once read about this puzzle. Imagine calculator’s keypad:

If you form any rectangle or square out of keys, like:

```
 7 8 9
+---+
|4 5|6
|1 2|3
+---+
```

The number is 4521. Or 2145, or 5214. All these numbers are divisible by 11, 111 and 1111. One explanation: <https://files.eric.ed.gov/fulltext/EJ891796.pdf>.

However, I could try to prove that all these numbers are indeed divisible.

```python
from z3 import *

"""
We will keep track on numbers using row/col representation:

 |0 1 2 <-col
-|- - -
0|7 8 9
1|4 5 6
2|1 2 3
^
|
row

"""

# map coordinates to number on keypad:
def coords_to_num (r, c):
    return If(And(r==0, c==0), 7,
    If(And(r==0, c==1), 8,
    If(And(r==0, c==2), 9,
    If(And(r==1, c==0), 4,
    If(And(r==1, c==1), 5,
    If(And(r==1, c==2), 6,
    If(And(r==2, c==0), 1,
    If(And(r==2, c==1), 2,
    If(And(r==2, c==2), 3, 9999)))))))))

s=Solver()

# coordinates of upper left corner:
from_r, from_c = Ints('from_r from_c')
# coordinates of bottom right corner:
to_r, to_c = Ints('to_r to_c')

# all coordinates are in [0..2]:
s.add(And(from_r>=0, from_r<=2, from_c>=0, from_c<=2))
s.add(And(to_r>=0, to_r<=2, to_c>=0, to_c<=2))

# bottom-right corner is always under left-upper corner, or equal toit, or to the right of it:
s.add(to_r>=from_r)
s.add(to_c>=from_c)

# numbers on keypads for all 4 corners:
LT, RT, BL, BR = Ints('LT RT BL BR')

# ... which are:
s.add(LT==coords_to_num(from_r, from_c))
s.add(RT==coords_to_num(from_r, to_c))
s.add(BL==coords_to_num(to_r, from_c))
s.add(BR==coords_to_num(to_r, to_c))

# 4 possible 4-digit numbers formed by passing by 4 corners:
n1, n2, n3, n4 = Ints('n1 n2 n3 n4')

s.add(n1==LT*1000 + RT*100 + BR*10 + BL)
s.add(n2==RT*1000 + BR*100 + BL*10 + LT)
s.add(n3==BR*1000 + BL*100 + LT*10 + RT)
s.add(n4==BL*1000 + LT*100 + RT*10 + BR)

# what we're going to do?
prove=False
enumerate_rectangles=True

assert prove != enumerate_rectangles

if prove:
    # prove by finding counterexample.
    # find any variable state for which remainder will be non-zero:
    s.add(And((n1%11) != 0), (n1%111) != 0, (n1%1111) != 0)
    s.add(And((n2%11) != 0), (n2%111) != 0, (n2%1111) != 0)
    s.add(And((n3%11) != 0), (n3%111) != 0, (n3%1111) != 0)
    s.add(And((n4%11) != 0), (n4%111) != 0, (n4%1111) != 0)

    # this is impossible, we're getting unsat here, because nocounterexample exist:
    print s.check()

# ... or ...

if enumerate_rectangles:
    # enumerate all possible solutions:
    results=[]
    while True:
        if s.check() == sat:
            m = s.model()
            #print_model(m)
            print m
            print m[n1]
            print m[n2]
            print m[n3]
            print m[n4]
            results.append(m)
            block = []
            for d in m:
                c=d()
                block.append(c != m[d])
            s.add(Or(block))
        else:
            print "results total=", len(results)
            break
```

Enumeration: only 36 rectangles exist on 3*3 keypad:

```
[n1 = 7821,
 BL = 1,
 n2 = 8217,
 to_r = 2,
 LT = 7,
 RT = 8,
 BR = 2,
 n4 = 1782,
 from_r = 0,
 n3 = 2178,
 from_c = 0,
 to_c = 1]
7821
8217
2178
1782
[n1 = 7931,
 BL = 1,
 n2 = 9317,
 to_r = 2,
 LT = 7,
 RT = 9,
 BR = 3,
 n4 = 1793,
 from_r = 0,
 n3 = 3179,
 from_c = 0,
 to_c = 2]
7931
9317
3179
1793

...

[n1 = 5522,
 BL = 2,
 n2 = 5225,
 to_r = 2,
 LT = 5,
 RT = 5,
 BR = 2,
 n4 = 2552,
 from_r = 1,
 n3 = 2255,
 from_c = 1,
 to_c = 1]
5522
5225
2255
2552
results total= 36
```

## 8.17 Crossword generator

We assign an integer to each character in crossword, it reflects ASCII code of it.

Then we enumerate all possible horizontal/vertical “sticks” longer than 1 and assign words to them.

For example, there is a horizontal stick of length 3. And we have such 3-letter words in our dictionary: “the”, “she”, “xor”.

We add the following constraint:

```
Or(
    And(chars[X][Y]=='t', chars[X][Y+1]=='h', chars[X][Y+2]=='e'),
    And(chars[X][Y]=='s', chars[X][Y+1]=='h', chars[X][Y+2]=='e'),
    And(chars[X][Y]=='x', chars[X][Y+1]=='o', chars[X][Y+2]=='r'))
```

One of these words would be chosen automatically. Index of each word is also considered, because duplicates are not allowed. Sample pattern:

```
**** **********
 * * *  * * * *
***************
 * * *  * * * *
********* *****
 * * * * * *  *
****** ********
   * * * * *
******** ******
*  * * * * * *
***** *********
* * * *  * * *
***************
* * * *  * * *
********** ****
```

Sample result:

```
spur stimulated
 r e c  i a h e
congratulations
 m u t  a i s c
violation niece
 s a e p e n  n
rector penitent
   i i o c e
accounts herald
s  n g e a r o
press edinburgh
e x e n  t p i
characteristics
t c l r  n e a
satisfying dull

horizontal:
((0, 0), (0, 3)) spur
((0, 5), (0, 14)) stimulated
((2, 0), (2, 14)) congratulations
((4, 0), (4, 8)) violation
((4, 10), (4, 14)) niece
((6, 0), (6, 5)) rector
((6, 7), (6, 14)) penitent
((8, 0), (8, 7)) accounts
((8, 9), (8, 14)) herald
((10, 0), (10, 4)) press
((10, 6), (10, 14)) edinburgh
((12, 0), (12, 14)) characteristics
((14, 0), (14, 9)) satisfying
((14, 11), (14, 14)) dull
vertical:
((8, 0), (14, 0)) aspects
((0, 1), (6, 1)) promise
((10, 2), (14, 2)) exact
((0, 3), (10, 3)) regulations
((10, 4), (14, 4)) seals
((0, 5), (9, 5)) scattering
((10, 6), (14, 6)) entry
((4, 7), (10, 7)) opposed
((0, 8), (4, 8)) milan
((5, 9), (14, 9)) enchanting
((0, 10), (4, 10)) latin
((4, 11), (14, 11)) interrupted
((0, 12), (4, 12)) those
((8, 13), (14, 13)) logical
((0, 14), (6, 14)) descent
```

*Unsat* is possible if the dictionary is too small or have no words of length present in pattern.

Constructing a crossword puzzle by bruteforce is not feasible, especially in the presence of big dictionary.

The source code:

```python
#!/usr/bin/env python3

from z3 import *
import sys

"""
# https://commons.wikimedia.org/wiki/File:Khachbar-1.jpg
pattern=[
"*****",
"* * *",
"* ***",
"*** *",
"* ***",
"* * *",
"*****"]
"""

"""
# https://commons.wikimedia.org/wiki/File:Khachbar-4.jpg
pattern=[
"*******",
"* * * *",
"*******",
"* * * *",
"*******",
"* * * *",
"*******"]
"""

#"""
# https://commons.wikimedia.org/wiki/File:British_crossword.svg
pattern=[
"**** **********",
" * * *  * * * *",
"***************",
" * * *  * * * *",
"********* *****",
" * * * * * *  *",
"****** ********",
"   * * * * *   ",
"******** ******",
"*  * * * * * * ",
"***** *********",
"* * * *  * * * ",
"***************",
"* * * *  * * * ",
"********** ****"]
#"""

HEIGHT=len(pattern)
WIDTH=len(pattern[0])

# scan pattern[] and find all "sticks" longer than 1 and collect its coordinates:

horizontal=[]

in_the_middle=False
for r in range(HEIGHT):
    for c in range(WIDTH):
        if pattern[r][c]=='*' and in_the_middle==False:
            in_the_middle=True
            start=(r,c)
        elif pattern[r][c]==' ' and in_the_middle==True:
            if c-start[1]>1:
                horizontal.append ((start, (r, c-1)))
            in_the_middle=False
    if in_the_middle:
        if c-start[1]>1:
            horizontal.append ((start, (r, c)))
        in_the_middle=False

vertical=[]

in_the_middle=False
for c in range(WIDTH):
    for r in range(HEIGHT):
        if pattern[r][c]=='*' and in_the_middle==False:
            in_the_middle=True
            start=(r,c)
        elif pattern[r][c]==' ' and in_the_middle==True:
            if r-start[0]>1:
                vertical.append ((start, (r-1, c)))
            in_the_middle=False
    if in_the_middle:
        if r-start[0]>1:
            vertical.append ((start, (r, c)))
        in_the_middle=False

# for the first simple pattern, we will have such coordinates of "sticks":
# horizontal=[((0, 0), (0, 4)), ((2, 2), (2, 4)), ((3, 0), (3, 2)), ((4, 2), (4, 4)), ((6, 0), (6, 4))]
# vertical=[((0, 0), (6, 0)), ((0, 2), (6, 2)), ((0, 4), (6, 4))]

# the list in this file is assumed to not have duplicates, otherwise duplicates can be present in the finalresulting crossword:
with open("words.txt") as f:
    content = f.readlines()
words = [x.strip() for x in content]

# FIXME: slow, called too often
def find_words_len(l):
    rt=[]
    i=0
    for word in words:
        if len(word)==l:
            rt.append ((i, word))
        i=i+1
    return rt

# 2D array of ASCII codes of all characters:
chars=[[Int('chars_%d_%d' % (r, c)) for c in range(WIDTH)] for r in range(HEIGHT)]
# indices of horizontal words:
horizontal_idx=[Int('horizontal_idx_%d' % i) for i in range(len(horizontal))]
# indices of vertical words:
vertical_idx=[Int('vertical_idx_%d' % i) for i in range(len(vertical))]

s=Solver()
set_param("parallel.enable", True)

# this function takes coordinates, word length and word itself
# for "hello", it returns array like:
# [chars[0][0]==ord('h'), chars[0][1]==ord('e'), chars[0][2]==ord('l'), chars[0][3]==ord('l'), chars[0][4]==ord('
```

 `o')]`

```python
def form_H_expr(r, c, l, w):
    return [chars[r][c+i]==ord(w[i]) for i in range(l)]

# now we find all horizonal "sticks", we find all possible words of corresponding length...
for i in range(len(horizontal)):
    h=horizontal[i]
    _from=h[0]
    _to=h[1]
    l=_to[1]-_from[1]+1
    list_of_ANDs=[]
    for idx, word in find_words_len(l):
        # at this point, we form expression like:
        # And(chars[0][0]==ord('h'), chars[0][1]==ord('e'), chars[0][2]==ord('l'), chars[0][3]==ord('l'), chars[0][4]==ord('o'), horizontal_idx[]==...)
        list_of_ANDs.append(And(form_H_expr(_from[0], _from[1], l, word)+[horizontal_idx[i]==idx]))
    # at this point, we form expression like:
    # Or(And(chars...==word1), And(chars...==word2), And(chars...==word3))
    s.add(Or(*list_of_ANDs))

# same for vertical "sticks":
def form_V_expr(r, c, l, w):
    return [chars[r+i][c]==ord(w[i]) for i in range(l)]

for i in range(len(vertical)):
    v=vertical[i]
    _from=v[0]
    _to=v[1]
    l=_to[0]-_from[0]+1
    list_of_ANDs=[]
    for idx, word in find_words_len(l):
        list_of_ANDs.append(And(form_V_expr(_from[0], _from[1], l, word)+[vertical_idx[i]==idx]))
    s.add(Or(*list_of_ANDs))

# we collected indices of horizonal/vertical words to make sure they will not be duplicated on resultingcrossword:
s.add(Distinct(*(horizontal_idx+vertical_idx)))

def print_model (m):
    print ("")
    for r in range(HEIGHT):
        for c in range(WIDTH):
            if pattern[r][c]=='*':
                sys.stdout.write(chr(m[chars[r][c]].as_long()))
            else:
                sys.stdout.write(' ')
        print ("")
    print ("")

    print ("horizontal:")
    for i in range(len(horizontal)):
        print (horizontal[i], words[m[horizontal_idx[i]].as_long()])

    print ("vertical:")
    for i in range(len(vertical)):
        print (vertical[i], words[m[vertical_idx[i]].as_long()])

N=10
# get 10 results:
results=[]
for i in range(N):
    if s.check() == sat:
        m = s.model()
        print_model(m)
        results.append(m)
        block = []
        for d in m:
            c=d()
            block.append(c != m[d])
        s.add(Or(block))
    else:
        print ("total results", len(results))
        break
```

The files, including my dictionary: <https://smt.st/current_tree/puzzles/cross>.

Further work: rewrite it to SAT, because it’s too slow.

## 8.18 Almost recreational math: missing operation(s) puzzle

The equation:

```
1 ? 2 ? 3 ? 4 ? 5 ? 6 ? 7 ? 8 ? 9 = 0
```

Fill ? with -, + or * operation, and find such a sequence, so that the equation would be true. This is tricky, because of operator precedence, multiplication must be handled at first. Brackets are also possible.

See also: <https://www.dcode.fr/missing-operators-equation-solver>, <https://brilliant.org/wiki/arithmetic-puzzles-operator-search/>.

To solve this, I just enumerate all possible ordered binary search tree of 9 elements, which are almost the same as expression with 9 terms and all possible variations of brackets.

Then we try each expression...

```python
#!/usr/bin/env python3
from z3 import *

CONST=1234
TOTAL=9

# prepare a list in form: [(1,"1"),(2,"2"),(3,"3")...]
# rationale: enum_ordered() yields both expression tree and expression as a string...
input_values=[]
for i in range(TOTAL):
    input_values.append((i+1, str(i+1)))

OPS=TOTAL-1

ops=[Int('op_%d' % i) for i in range(OPS)]

# this is a hack... operation number. resetting after each tree:
n=-1

# select operation...
def op(l, r, n):
    return If(ops[n]==0, l+r,
        If(ops[n]==1, l-r,
        If(ops[n]==2, l*r,
        0))) # default

# enumerate all possible ordered binary search trees
# copypasted from https://stackoverflow.com/questions/14900693/enumerate-all-full-labeled-binary-tree
# this generator yields both expression and string

# expression may have form like (please note, many constants are optimized/folded):

# If(op_1 == 0,
#    1 +
#    If(op_0 == 0, 5, If(op_0 == 1, -1, If(op_0 == 2, 6, 0))),
#    If(op_1 == 1,
#       1 -
#       If(op_0 == 0,
#          5,
#          If(op_0 == 1, -1, If(op_0 == 2, 6, 0))),
#       If(op_1 == 2,
#          1*
#          If(op_0 == 0,
#             5,
#             If(op_0 == 1, -1, If(op_0 == 2, 6, 0))),
#          0)))

# string is like "(1 op1 (2 op0 3))", opX substring will be replaced by operation name after (-, +, *)

def enum_ordered(labels):
    global n
    if len(labels) == 1:
        yield (labels[0][0], labels[0][1])
    else:
        for i in range(1, len(labels)):
            for left in enum_ordered(labels[:i]):
                 for right in enum_ordered(labels[i:]):
                    n=n+1
                    yield (op(left[0], right[0], n), "("+left[1]+" op"+str(n)+" "+right[1]+")")

for tree in enum_ordered(input_values):
    s=Solver()
    # operations in 0..2 range...
    for i in range(OPS):
        s.add(And(ops[i]>=0, ops[i]<=2))
    s.add(tree[0]==CONST)
    if s.check()==sat:
        m=s.model()
        tmp=tree[1]
        for i in range(OPS):
            op_s=["+", "-", "*"][m[ops[i]].as_long()]
            tmp=tmp.replace("op"+str(i), op_s)
        print (tmp, "=", eval(tmp))
    n=-1
```

For 9 terms, there are 1430 binary trees, or expressions (9th *Catalan number*).

For 0, there are 1391 solutions, some of them:

```
(1 + (2 + (3 + (4 + (5 * (6 - (7 - (8 - 9)))))))) = 0
(1 + (2 + (3 + (4 + (5 * (6 - ((7 - 8) + 9))))))) = 0
(1 + (2 + (3 + (4 + (5 * ((6 - 7) + (8 - 9))))))) = 0
(1 + (2 + (3 - (4 + (5 - ((6 * (7 - 8)) + 9)))))) = 0
(1 + (2 + (3 + (4 + (5 * (((6 - 7) + 8) - 9)))))) = 0
(1 - (2 + (3 + (4 + ((5 - 6) + (7 * (8 - 9))))))) = 0
(1 - (2 + (3 + (4 + ((5 - 6) * ((7 - 8) + 9)))))) = 0
...

((((((1 - (2 - 3)) * (4 - 5)) - 6) + 7) - 8) + 9) = 0
(((((((1 - 2) + 3) + (4 - 5)) * 6) - 7) - 8) + 9) = 0
((((((1 + (2 * (3 * 4))) + 5) - 6) - 7) - 8) - 9) = 0
((((((1 * ((2 + 3) + 4)) - 5) + 6) + 7) - 8) - 9) = 0
(((((((1 + 2) - (3 + 4)) + 5) + 6) - 7) * 8) * 9) = 0
(((((((1 * (2 - 3)) * 4) + 5) * 6) - 7) - 8) + 9) = 0
((((((((1 - 2) + 3) + 4) * 5) - 6) - 7) - 8) - 9) = 0
```

There are no solutions for 5432. But for 5430:

```
(1 + (2 + (3 * ((4 * (5 * (6 * (7 + 8)))) + 9)))) = 5430
(1 + (2 + (3 * ((4 * ((5 * 6) * (7 + 8))) + 9)))) = 5430
(1 + (2 + (3 * (((4 * 5) * (6 * (7 + 8))) + 9)))) = 5430
(1 + (2 + (3 * (((4 * (5 * 6)) * (7 + 8)) + 9)))) = 5430
(1 + (2 + (3 * ((((4 * 5) * 6) * (7 + 8)) + 9)))) = 5430
((1 + 2) + (3 * ((4 * (5 * (6 * (7 + 8)))) + 9))) = 5430
```

Surely, several of these expressions are equivalent to each other, due to associative property of multiplication and addition.

For 1234:

```
(1 * (2 * (((3 - (4 - ((5 + 6) * 7))) * 8) + 9))) = 1234
(1 + (2 + ((((3 * ((4 + 5) * 6)) - 7) * 8) - 9))) = 1234
(1 + (2 + (((((3 * (4 + 5)) * 6) - 7) * 8) - 9))) = 1234
(1 + ((2 + (3 * ((4 + 5) * (6 + (7 - 8))))) * 9)) = 1234
(1 + ((2 + (3 * ((4 + 5) * ((6 + 7) - 8)))) * 9)) = 1234
(1 + ((2 + (3 * ((4 + (5 - 6)) * (7 + 8)))) * 9)) = 1234
(1 + ((2 + (3 * (((4 + 5) - 6) * (7 + 8)))) * 9)) = 1234
(1 + ((2 + (3 * (((4 * (5 + 6)) - 7) + 8))) * 9)) = 1234
(1 + ((2 + ((3 * (4 + 5)) * (6 + (7 - 8)))) * 9)) = 1234
(1 - ((2 - (((3 + 4) * 5) + ((6 + 7) * 8))) * 9)) = 1234
(1 + ((2 + ((3 * (4 + (5 - 6))) * (7 + 8))) * 9)) = 1234
(1 + ((2 + ((3 * ((4 + 5) - 6)) * (7 + 8))) * 9)) = 1234
(1 + ((2 - (((3 * (4 - 5)) - 6) * (7 + 8))) * 9)) = 1234
(1 - ((2 + ((3 * ((4 - (5 + 6)) * 7)) + 8)) * 9)) = 1234
(1 - ((2 + ((3 * (((4 - 5) - 6) * 7)) + 8)) * 9)) = 1234
(1 - ((2 + (((3 * (4 - (5 + 6))) * 7) + 8)) * 9)) = 1234
(1 - ((2 + (((3 * ((4 - 5) - 6)) * 7) + 8)) * 9)) = 1234
(1 - ((2 - ((((3 * (4 + 5)) - 6) * 7) - 8)) * 9)) = 1234
(1 - (((2 - ((3 + 4) * 5)) - ((6 + 7) * 8)) * 9)) = 1234
(1 - (((2 - ((3 + (4 * 5)) * 6)) + (7 - 8)) * 9)) = 1234
(1 + (((2 + (3 - (4 * (5 - (6 * 7))))) * 8) + 9)) = 1234
(1 + (((2 + (3 + (4 * ((5 * 6) + 7)))) * 8) + 9)) = 1234
(1 - (((2 + (3 * ((4 - (5 + 6)) * 7))) + 8) * 9)) = 1234
(1 - (((2 + (3 * (((4 - 5) - 6) * 7))) + 8) * 9)) = 1234
(1 - (((2 + ((3 * (4 - (5 + 6))) * 7)) + 8) * 9)) = 1234
(1 - (((2 + ((3 * ((4 - 5) - 6)) * 7)) + 8) * 9)) = 1234
(1 - (((2 - (((3 + (4 * 5)) * 6) - 7)) - 8) * 9)) = 1234
(1 + ((((2 + 3) - (4 * (5 - (6 * 7)))) * 8) + 9)) = 1234
(1 - ((((2 - (3 * ((4 + 5) * 6))) + 7) * 8) - 9)) = 1234
(1 - ((((2 - ((3 + (4 * 5)) * 6)) + 7) - 8) * 9)) = 1234
((1 + 2) + ((((3 * ((4 + 5) * 6)) - 7) * 8) - 9)) = 1234
((1 + 2) + (((((3 * (4 + 5)) * 6) - 7) * 8) - 9)) = 1234
((1 + (2 + (((3 * ((4 + 5) * 6)) - 7) * 8))) - 9) = 1234
((1 + (2 + ((((3 * (4 + 5)) * 6) - 7) * 8))) - 9) = 1234
((1 + ((2 + (3 - (4 * (5 - (6 * 7))))) * 8)) + 9) = 1234
((1 + ((2 + (3 + (4 * ((5 * 6) + 7)))) * 8)) + 9) = 1234
((1 - ((2 - ((3 * ((4 + 5) * 6)) - 7)) * 8)) + 9) = 1234
((1 - ((2 - (((3 * (4 + 5)) * 6) - 7)) * 8)) + 9) = 1234
((1 + (((2 + 3) - (4 * (5 - (6 * 7)))) * 8)) + 9) = 1234
((1 - (((2 - (3 * ((4 + 5) * 6))) + 7) * 8)) + 9) = 1234
((1 - (((2 - ((3 * (4 + 5)) * 6)) + 7) * 8)) + 9) = 1234
(((1 + 2) + (((3 * ((4 + 5) * 6)) - 7) * 8)) - 9) = 1234
(((1 + 2) + ((((3 * (4 + 5)) * 6) - 7) * 8)) - 9) = 1234
```

The problem is easy enough to be solved using my toy-level MK85 SMT-solver:

```python
#!/usr/bin/env python3
from MK85 import *

n=-1

CONST=13

#TOTAL=9
TOTAL=7

BIT_WIDTH=8

s=MK85(verbose=0)

input_values=[]
for i in range(TOTAL):
    input_values.append((s.BitVecConst(i+1, BIT_WIDTH), str(i+1)))

OPS=TOTAL-1

ops=[s.BitVec('op_%d' % i,2) for i in range(OPS)]

for i in range(OPS):
    s.add(And(ops[i]>=0, ops[i]<=2))

def op(l, r, n):
    return s.If(ops[n]==s.BitVecConst(0, 2), l+r,
        s.If(ops[n]==s.BitVecConst(1, 2), l-r,
        s.If(ops[n]==s.BitVecConst(2, 2), l*r,
            s.BitVecConst(0, BIT_WIDTH))))

def enum_ordered(labels):
    global n
    if len(labels) == 1:
        yield (labels[0][0], labels[0][1])
    else:
        for i in range(1, len(labels)):
            for left in enum_ordered(labels[:i]):
                for right in enum_ordered(labels[i:]):
                    n=n+1
                    yield (op(left[0], right[0], n), "("+left[1]+" op"+str(n)+" "+right[1]+")")

for tree in enum_ordered(input_values):
    s.add(tree[0]==CONST)

    for i in range(OPS):
        s.add(ops[i]!=3)

    if s.check():
        m=s.model()
        #print ("sat", tree[1])
        tmp=tree[1]
        for i in range(OPS):
            op_s=["+", "-", "*"][m['op_%d' % i]]
            tmp=tmp.replace("op"+str(i), op_s)
        print (tmp, "=", eval(tmp))
        # show only first solution...
        exit(0)
```

## 8.19 Nonogram puzzle solver

This is a sample one, from Wikipedia:

![Listing 8.9](media/sat-smt-by-example-p311-121-120.png)
*Listing 8.9:* Partial listing

```python
#!/usr/bin/env python3
from z3 import *

...

# https://en.wikipedia.org/wiki/File:Nonogram_wiki.svg
rows=[[8,7,5,7], [5,4,3,3], [3,3,2,3], [4,3,2,2], [3,3,2,2], [3,4,2,2],
[4,5,2], [3,5,1], [4,3,2], [3,4,2], [4,4,2], [3,6,2], [3,2,3,1], [4,3,4,2],
[3,2,3,2], [6,5], [4,5], [3,3], [3,3], [1,1]]
cols=[[1], [1], [2], [4], [7], [9], [2,8], [1,8], [8], [1,9], [2,7], [3,4],
[6,4], [8,5], [1,11], [1,7], [8], [1,4,8], [6,8], [4,7], [2,4], [1,4], [5],
[1,4], [1,5], [7], [5], [3], [1], [1]]

...

WIDTH=len(cols)
HEIGHT=len(rows)

s=Solver()

# part I, for all rows:
row_islands=[[BitVec('row_islands_%d_%d' % (j, i), WIDTH) for i in range(len(rows[j]))] for j in range(HEIGHT)]
row_island_shift=[[BitVec('row_island_shift_%d_%d' % (j, i), WIDTH) for i in range(len(rows[j]))] for j in range(HEIGHT)]
# this is a bitvector representing final image, for all rows:
row_merged_islands=[BitVec('row_merged_islands_%d' % j, WIDTH) for j in range(HEIGHT)]

for j in range(HEIGHT):
    q=rows[j]
    for i in range(len(q)):
        s.add(row_island_shift[j][i] >= 0)
        s.add(row_island_shift[j][i] <= WIDTH-q[i])
        s.add(row_islands[j][i]==(2**q[i]-1) << row_island_shift[j][i])

    # must be an empty cell(s) between islands:
    for i in range(len(q)-1):
        s.add(row_island_shift[j][i+1] > row_island_shift[j][i]+q[i])

    s.add(row_island_shift[j][len(q)-1]<WIDTH)

    # OR all islands into one:
    expr=row_islands[j][0]
    for i in range(len(q)-1):
        expr=expr | row_islands[j][i+1]
    s.add(row_merged_islands[j]==expr)

# similar part, for all columns:
col_islands=[[BitVec('col_islands_%d_%d' % (j, i), HEIGHT) for i in range(len(cols[j]))] for j in range(WIDTH)]
col_island_shift=[[BitVec('col_island_shift_%d_%d' % (j, i), HEIGHT) for i in range(len(cols[j]))] for j in range(WIDTH)]
# this is a bitvector representing final image, for all columns:
col_merged_islands=[BitVec('col_merged_islands_%d' % j, HEIGHT) for j in range(WIDTH)]

for j in range(WIDTH):
    q=cols[j]
    for i in range(len(q)):
        s.add(col_island_shift[j][i] >= 0)
        s.add(col_island_shift[j][i] <= HEIGHT-q[i])
        s.add(col_islands[j][i]==(2**q[i]-1) << col_island_shift[j][i])

    # must be an empty cell(s) between islands:
    for i in range(len(q)-1):
        s.add(col_island_shift[j][i+1] > col_island_shift[j][i]+q[i])

    s.add(col_island_shift[j][len(q)-1]<HEIGHT)

    # OR all islands into one:
    expr=col_islands[j][0]
    for i in range(len(q)-1):
        expr=expr | col_islands[j][i+1]
    s.add(col_merged_islands[j]==expr)

###

# make "merged" vectors equal to each other:
for r in range(HEIGHT):
    for c in range(WIDTH):
        # lowest bits must be equal to each other:
        s.add(Extract(0,0,row_merged_islands[r]>>c) == Extract(0,0,col_merged_islands[c]>>r))

def print_model(m):
    for r in range(HEIGHT):
        rt=""
        for c in range(WIDTH):
            if (m[row_merged_islands[r]].as_long()>>c)&1==1:
                rt=rt+"*"
            else:
                rt=rt+" "
        print (rt)

print (s.check())
m=s.model()
print_model(m)
exit(0)

# ... or ...

# enumerate all solutions (it's usually a single one):
...
```

( Full listing: <https://smt.st/current_tree/puzzles/nonogram/nonogram_solver.py>

The result:

```
sat
******** ******* ***** *******
  *****   ****    ***    ***
   ***     ***    **     ***
   ****     ***   **     **
    ***     ***  **      **
    ***     **** **     **
    ****     *****      **
     ***     *****      *
     ****     ***      **
      ***     ****     **
      ****    ****    **
       ***   ******   **
       ***   ** ***   *
       **** *** **** **
        *** **   *** **
        ******   *****
         ****    *****
         ***      ***
         ***      ***
          *        *
```

How it works (briefly). Given a row of width 8 and input (or *clue*) like [3,2], we create two *islands* of two bitstrings of corresponding lengths:

```
00000111
00000011
```

The whole length of each bitvector/bitstring is 8 (width of row).

We then define another variable: `island_shift`, for each *island*, which defines a count, on which a bitstring is shifted left. We also calculate limits for each *island*: position of each one must not be lower/equal then the position of the previous *island*.

All islands are then merged into one (`merged_islands[]`) using OR operation:

```
11100000
00001100

->

11101100
```

`merged_islands[]` is a final representation of row — how it will be printed. Now repeat this all for all rows and all columns.

The final step: make corresponding bits in `XXX_merged_islands[]` of each row and column to be equal to each other. In other words, `col_merged_islands[]` must be equal to `row_merged_islands[]`, but rotated by 90°.

The solver is surprisingly fast even on hard puzzles.

Further work: colored nonograms.

## 8.20 ”Feed the kids” puzzle

There is a basket containing an apple, a banana, a cherry and a date. Four children named Erica, Frank, Greg and Hank are each to be given a piece of the fruit. Erica likes cherries and dates; Frank likes apples and cherries; Greg likes bananas and cherries; and Hank likes apples, bananas, and dates. Figure 1.1.1 describes the situation. The problem is to give each child a piece of fruit that he or she likes.

( von Nora Hartsfield, Gerhard Ringel – Pearls in Graph Theory: A Comprehensive Introduction )

There are only 3 ways to allocate food to kids. The problem is also small enough to be solved using my toy-level MK85 SMT-solver...

```python
(set-logic QF_BV)
(set-info :smt-lib-version 2.0)

(declare-fun E () (_ BitVec 2))
(declare-fun F () (_ BitVec 2))
(declare-fun G () (_ BitVec 2))
(declare-fun H () (_ BitVec 2))

; apples = 0
; bananas = 1
; cherries = 2
; dates = 3

; children's preferences:

(assert
    (or
        (= E (_ bv2 2))
        (= E (_ bv3 2))
    )
)

(assert
    (or
        (= F (_ bv0 2))
        (= F (_ bv2 2))
    )
)

(assert
    (or
        (= G (_ bv1 2))
        (= G (_ bv2 2))
    )
)

(assert
    (or
        (= H (_ bv0 2))
        (= H (_ bv2 2))
        (= H (_ bv3 2))
    )
)

; each child must get a food of one type:

(assert (distinct E F G H))

; enumerate all possible solutions:

(get-all-models)

;(model
;        (define-fun E () (_ BitVec 2) (_ bv2 2)) ; 0x2
;        (define-fun F () (_ BitVec 2) (_ bv0 2)) ; 0x0
;        (define-fun G () (_ BitVec 2) (_ bv1 2)) ; 0x1
;        (define-fun H () (_ BitVec 2) (_ bv3 2)) ; 0x3
;)
;(model
;        (define-fun E () (_ BitVec 2) (_ bv3 2)) ; 0x3
;        (define-fun F () (_ BitVec 2) (_ bv2 2)) ; 0x2
;        (define-fun G () (_ BitVec 2) (_ bv1 2)) ; 0x1
;        (define-fun H () (_ BitVec 2) (_ bv0 2)) ; 0x0
;)
;(model
;        (define-fun E () (_ BitVec 2) (_ bv3 2)) ; 0x3
;        (define-fun F () (_ BitVec 2) (_ bv0 2)) ; 0x0
;        (define-fun G () (_ BitVec 2) (_ bv1 2)) ; 0x1
;        (define-fun H () (_ BitVec 2) (_ bv2 2)) ; 0x2
;)
;Model count: 3

#!/usr/bin/env python3
from z3 import *

# apples = 0
# bananas = 1
# cherries = 2
# dates = 3

E, F, G, H = Ints('E F G H')

s=Solver()

# children's preferences:
s.add(Or(E==2, E==3))
s.add(Or(F==0, F==2))
s.add(Or(G==1, G==2))
s.add(Or(H==0, H==1, H==3))

# each child must get a food of one type:
s.add(Distinct(E,F,G,H))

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
"""
There are only 3 ways to allocate food to kids:

[G = 1, F = 2, E = 3, H = 0]
[G = 2, F = 0, E = 3, H = 1]
[G = 1, F = 0, E = 2, H = 3]
results total= 3
"""
```

## 8.21 CSPLIB problem 018

<https://github.com/csplib/csplib/blob/master/Problems/prob018/specification.md>:

You are given an 8 pint bucket of water, and two empty buckets which can contain 5 and 3 pints respectively. You are required to divide the water into two by pouring water between buckets (that is, to end up with 4 pints in the 8 pint bucket, and 4 pints in the 5 pint bucket).

What is the minimum number of transfers of water between buckets? The challenge is to solve this as a planning problem (encoded into satisfiability or constraint satisfaction) with an efficiency approaching (or exceeding) a simple enumeration.

I’ve reworked the Prolog code ( <https://github.com/csplib/csplib/blob/master/Problems/prob018/models/enumerate.pl> ) into this...

For another solution, see also: <https://github.com/YosysHQ/SymbiYosys/blob/master/docs/examples/puzzles/pour_853_to_4.sv>.

<https://smt.st/current_tree/puzzles/pour.py>

```
state 0, 8-0-0
op_0 = A->B
state 1, 3-5-0
op_1 = B->C
state 2, 3-2-3
op_2 = C->A
state 3, 6-2-0
op_3 = B->C
state 4, 6-0-2
op_4 = A->B
state 5, 1-5-2
op_5 = B->C
state 6, 1-4-3
op_6 = C->A
state 7, 4-4-0
```

## 8.22 Something else

[SAT-based solver for the Hexiom logic puzzle](https://github.com/hugomg/hexiom)

[Couple puzzles in F# for Z3](https://github.com/cgravill/FSharpSMTExamples)

[^1]: <http://www.mirror.co.uk/news/weird-news/worlds-hardest-sudoku-can-you-242294>
[^2]: <https://dspace.mit.edu/bitstream/handle/1721.1/106923/6-005-fall-2011/contents/assignments/MIT6_005F11_ps4.pdf>
[^3]: <https://www.lri.fr/~conchon/mpri/weber.pdf>
[^4]: <http://sat.inesc-id.pt/~ines/publications/aimath06.pdf>
[^5]: <http://www.cs.cmu.edu/~hjain/papers/sudoku-as-SAT.pdf>
[^6]: Constraint satisfaction problem
[^7]: <https://smt.st/current_tree/puzzles/pipe/solver/solve_pipe_puzzle2.py>
[^8]: Electrical engineering
