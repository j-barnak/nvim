# First-Order Logic

## 20.1 Exercise 56 from TAOCP “7.1.1 Boolean Basics”, solving it using Z3

Page 41 from fasc0b.ps or <http://www.cs.utsa.edu/~wagner/knuth/fasc0b.pdf>.

![Figure 20.1: Page 41](media/sat-smt-by-example-p538-379-120.png)

*Figure 20.1: Page 41*

For exists/forall/forall:

```lisp
(assert
    (exists ((x Bool)) (forall ((y Bool)) (forall ((zBool))
        (and
            (or x y)
            (or (not x) z)
            (or y (not z))
         )))
     )
)
(check-sat)
```

All the rest: <https://smt.st/current_tree/FOL/TAOCP_7_1_1_exercise_56>.

Results:

```
z3 -smt2 KnuthAAA.smt
z3 -smt2 KnuthAAE.smt
z3 -smt2 KnuthAEA.smt
z3 -smt2 KnuthAEE.smt
z3 -smt2 KnuthEAA.smt
z3 -smt2 KnuthEAE.smt
z3 -smt2 KnuthEEA.smt
z3 -smt2 KnuthEEE.smt

unsat
unsat
unsat
sat
unsat
unsat
sat
sat
```

## 20.2 Exercise 9 from TAOCP “7.1.1 Boolean Basics”, solving it using Z3

Page 34 from fasc0b.ps or <http://www.cs.utsa.edu/~wagner/knuth/fasc0b.pdf>.

![Figure 20.2: Page 34](media/sat-smt-by-example-p539-445-120.png)

*Figure 20.2: Page 34*

For (a):

```lisp
(assert
    (forall ((x Bool) (y Bool) (z Bool))
         (=
            (or (xor x y) z)
            (xor (or x z) (or y z))
         )
     )
)
(check-sat)
```

For (b):

```lisp
(assert
    (forall ((x Bool) (y Bool) (z Bool) (w Bool))
         (=
            (or (xor w x y) z)
            (xor (or w z) (or x z) (or y z))
         )
     )
)
(check-sat)
```

For (c):

```lisp
(assert
    (forall ((x Bool) (y Bool) (z Bool))
         (=
            (or (xor x y) (xor y z))
            (or (xor x z) (xor y z))
         )
     )
)
(check-sat)
```

Results:

```
% z3 -smt2 Knuth_a.smt
unsat
% z3 -smt2 Knuth_b.smt
sat
% z3 -smt2 Knuth_c.smt
sat
```
